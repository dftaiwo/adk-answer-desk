"""The fictional APIs: the business rules the agent relies on."""

from fastapi.testclient import TestClient

from harborline_apis.app import app

client = TestClient(app)


def quote(dwell, kind="dry", port="NGLOS"):
    params = {"dwell_days": dwell, "container_type": kind}
    return client.get(f"/ports/{port}/demurrage/quote", params=params).json()


def test_within_free_days_costs_nothing():
    q = quote(7)
    assert (q["chargeable_days"], q["cost_usd"], q["risk_level"]) == (
        0,
        0,
        "none",
    )


def test_pending_docs_in_lagos_cost_six_days():
    assert quote(13)["cost_usd"] == 6 * 85
    assert quote(13, "reefer")["cost_usd"] == 6 * 140
    assert quote(13)["risk_level"] == "high"


def test_second_tier_rate_applies_after_tier_one():
    # 7 free days, then 7 days at $85, then $160 a day.
    assert quote(16)["cost_usd"] == 7 * 85 + 2 * 160


def test_unknown_port_is_a_404_with_a_helpful_message():
    r = client.get("/ports/XXABC/conditions")
    assert r.status_code == 404
    assert "Known: GHTEM, KEMBA, NGLOS" in r.json()["detail"]


def test_shipments_filter_by_port_and_status():
    body = client.get("/shipments", params={"destination_port": "nglos"})
    ids = [s["container_id"] for s in body.json()["shipments"]]
    assert len(ids) == 4
    assert "HLFU 099876-4" not in ids  # delivered, filtered out


def test_fx_convert():
    r = client.get(
        "/fx/convert",
        params={"amount": 510, "from_currency": "USD", "to_currency": "NGN"},
    ).json()
    assert r["converted"] == 748807.5
