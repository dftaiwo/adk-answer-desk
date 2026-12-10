"""The HTTP service, end to end with scripted models."""

from fastapi.testclient import TestClient

from service.app import app

client = TestClient(app)


def test_ask_returns_answer_html_and_trace(models):
    r = client.post("/ask", json={"question": "Lagos?", "format": "table"})
    assert r.status_code == 200
    body = r.json()
    assert body["format"] == "table"
    assert body["answer"] == "| table |"
    assert body["answer_html"].startswith("<p>")
    assert body["tool_calls"] == []


def test_unknown_format_is_rejected_before_any_model_call():
    r = client.post("/ask", json={"question": "Lagos?", "format": "pdf"})
    assert r.status_code == 422


def test_desk_page_is_served():
    assert "Harborline answer desk" in client.get("/").text
