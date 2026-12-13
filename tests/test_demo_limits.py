"""The public-demo limits: off by default, enforced when switched on."""

import pytest
from fastapi.testclient import TestClient

import service.app as svc
from service.guard import Guard, MemoryStore, Usage

client = TestClient(svc.app)


async def fake_answer(question, answer_format="auto"):
    return {
        "format": "brief",
        "answer": "Two containers.<script>alert(1)</script> <b>bold</b>",
        "tool_calls": ["list_shipments()"],
        "total_tokens": 7000,
        "usage": {"input": 6000, "output": 800, "thinking": 200},
        "seconds": 9.0,
    }


@pytest.fixture
def demo(monkeypatch):
    g = Guard(
        "harborline", MemoryStore(), cap_usd=0.01, per_visitor=2, salt="t"
    )
    monkeypatch.setattr(svc, "guard", g)
    monkeypatch.setattr(svc, "answer", fake_answer)
    monkeypatch.setattr(svc, "MODEL", "gemini-3.5-flash-lite")
    return g


def ask(ip="203.0.113.9"):
    return client.post(
        "/ask",
        json={"question": "Lagos risk?", "format": "brief"},
        headers={"x-forwarded-for": ip},
    )


def test_limits_are_off_when_you_run_the_repo(monkeypatch):
    monkeypatch.setattr(svc, "answer", fake_answer)
    assert svc.guard is None  # LAB_STORE is unset in tests
    assert client.get("/status").json() == {"limits": False, "open": True}
    for _ in range(5):
        assert ask().status_code == 200


def test_visitor_allowance_and_cost(demo):
    first = ask().json()
    assert first["remaining_today"] == 1
    assert first["cost_usd"] == pytest.approx((6000 * 0.30 + 1000 * 2.50) / 1e6)
    assert ask().status_code == 200
    r = ask()
    assert r.status_code == 429
    assert "2 questions" in r.json()["detail"]
    assert ask("198.51.100.4").status_code == 200  # someone else


def test_cap_pauses_the_demo(demo):
    import asyncio

    asyncio.run(demo.charge("gemini-3.5-flash-lite", Usage(40_000, 0, 0)))
    r = ask()
    assert r.status_code == 503
    assert "midnight UTC" in r.json()["detail"]
    assert client.get("/status").json()["open"] is False


def test_model_output_cannot_inject_html(demo):
    html = ask().json()["answer_html"]
    assert "<script>" not in html and "<b>" not in html


def test_question_length_is_capped(demo):
    r = client.post("/ask", json={"question": "x" * 301})
    assert r.status_code == 422
