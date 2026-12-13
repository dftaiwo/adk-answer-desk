import asyncio
import datetime as dt

import pytest

from service import guard
from service.guard import (
    DemoPaused,
    Guard,
    MemoryStore,
    Usage,
    VisitorLimit,
    client_ip,
    cost_usd,
    visitor_key,
)


def make(cap=5.0, per_visitor=3):
    return Guard("t", MemoryStore(), cap, per_visitor, salt="s")


def test_prices_change_on_the_first_of_january():
    u = Usage(input_tokens=1_000_000)
    assert cost_usd("gemini-3.8-flash", u, dt.date(2026, 12, 31)) == 0.75
    assert cost_usd("gemini-3.8-flash", u, dt.date(2027, 1, 1)) == 1.50


def test_thinking_tokens_bill_as_output():
    u = Usage(output_tokens=500_000, thinking_tokens=500_000)
    day = dt.date(2026, 12, 13)
    assert cost_usd("gemini-3.5-flash-lite", u, day) == 2.50


def test_unknown_model_refuses_rather_than_charging_nothing():
    with pytest.raises(KeyError):
        cost_usd("gemini-unknown", Usage(1), dt.date(2026, 12, 13))


def test_visitor_allowance():
    g = make(per_visitor=2)
    assert asyncio.run(g.admit("1.2.3.4")) == 1
    assert asyncio.run(g.admit("1.2.3.4")) == 0
    with pytest.raises(VisitorLimit):
        asyncio.run(g.admit("1.2.3.4"))
    assert asyncio.run(g.admit("5.6.7.8")) == 1  # others unaffected


def test_cap_pauses_every_visitor():
    g = make(cap=0.01)
    asyncio.run(g.admit("1.2.3.4"))
    asyncio.run(g.charge("gemini-3.8-flash", Usage(20_000, 0, 0)))
    with pytest.raises(DemoPaused):
        asyncio.run(g.admit("9.9.9.9"))
    assert asyncio.run(g.status())["open"] is False


def test_cap_overshoot_is_bounded_by_calls_in_flight():
    """A burst admitted together overshoots by at most the burst's cost."""
    g = make(cap=0.05, per_visitor=1000)
    per_call = Usage(10_000, 1_000, 0)  # about 1.1 cents on 3.8-flash
    one = cost_usd("gemini-3.8-flash", per_call, guard.today())

    async def visitor(i):
        try:
            await g.admit(f"10.0.0.{i}")
        except DemoPaused:
            return 0
        await asyncio.sleep(0)  # the model call
        await g.charge("gemini-3.8-flash", per_call)
        return 1

    async def waves():
        served = 0
        for _ in range(20):  # 20 waves of 5 concurrent visitors
            served += sum(await asyncio.gather(*(visitor(i) for i in range(5))))
        return served

    served = asyncio.run(waves())
    spent = asyncio.run(g.status())["spent_usd"]
    assert spent >= 0.05
    assert spent <= 0.05 + 5 * one + 1e-9
    assert served == round(spent / one)


def test_rightmost_forwarded_address_wins():
    h = {"x-forwarded-for": "6.6.6.6, 203.0.113.7"}
    assert client_ip(h, "10.0.0.1") == "203.0.113.7"
    assert client_ip({}, "10.0.0.1") == "10.0.0.1"


def test_visitor_key_is_salted_and_daily():
    d1, d2 = dt.date(2026, 12, 13), dt.date(2026, 12, 14)
    assert visitor_key("1.2.3.4", d1, "a") != visitor_key("1.2.3.4", d2, "a")
    assert visitor_key("1.2.3.4", d1, "a") != visitor_key("1.2.3.4", d1, "b")
    assert "1.2.3.4" not in visitor_key("1.2.3.4", d1, "a")
