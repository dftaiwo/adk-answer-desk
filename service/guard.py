"""Spending and fairness limits for the public demos on notes.dftaiwo.com.

One daily budget is shared by every demo. Before a model call, `admit()`
checks the budget and the visitor's daily allowance; after it, `charge()`
adds the real cost from the token counts. When the day's spend reaches the
cap, every demo pauses until midnight UTC.

Visitors are never stored by IP: the key is a salted hash that changes
every day, and records carry an `expires_at` for Firestore's TTL policy.

The cap is checked before a call and charged after it, so concurrent calls
can overshoot by the cost of the calls in flight (cents, with Cloud Run
max-instances kept small). The billing budget alert is the backstop.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import os
from dataclasses import dataclass

# USD per million tokens, Gemini paid tier. Thinking tokens bill as output.
# (model, first day the price applies) -> (input, output)
PRICES = {
    ("gemini-3.5-flash-lite", "2026-01-01"): (0.30, 2.50),
    ("gemini-3.8-flash", "2026-01-01"): (0.75, 3.75),
    ("gemini-3.8-flash", "2027-01-01"): (1.50, 7.50),
    ("gemini-4-hydrogen", "2026-01-01"): (1.50, 7.50),
    ("gemini-embedding-2", "2026-01-01"): (0.20, 0.0),
}


class DemoPaused(Exception):
    """Today's shared budget is spent."""


class VisitorLimit(Exception):
    """This visitor has used today's allowance for this demo."""


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.thinking_tokens + other.thinking_tokens,
        )


def price(model: str, day: dt.date) -> tuple[float, float]:
    """The price in force for `model` on `day`. Unknown models raise."""
    best = None
    for (name, since), rates in PRICES.items():
        if name == model and dt.date.fromisoformat(since) <= day:
            if best is None or since > best[0]:
                best = (since, rates)
    if best is None:
        raise KeyError(f"no price for {model}; add it to PRICES")
    return best[1]


def cost_usd(model: str, usage: Usage, day: dt.date) -> float:
    rate_in, rate_out = price(model, day)
    out = usage.output_tokens + usage.thinking_tokens
    return (usage.input_tokens * rate_in + out * rate_out) / 1e6


def today() -> dt.date:
    return dt.datetime.now(dt.timezone.utc).date()


def client_ip(headers: dict, peer: str | None) -> str:
    """Rightmost X-Forwarded-For entry: the address Google's front end saw.

    Entries to its left are whatever the client chose to send.
    """
    forwarded = headers.get("x-forwarded-for", "")
    hops = [h.strip() for h in forwarded.split(",") if h.strip()]
    return hops[-1] if hops else (peer or "unknown")


def visitor_key(ip: str, day: dt.date, salt: str) -> str:
    msg = f"{day.isoformat()}|{ip}".encode()
    return hmac.new(salt.encode(), msg, hashlib.sha256).hexdigest()[:24]


# ------------------------------------------------------------- storage


class MemoryStore:
    """For tests and local runs."""

    def __init__(self):
        self.data: dict[str, float] = {}

    async def get(self, key: str) -> float:
        return self.data.get(key, 0)

    async def add(self, key: str, amount: float, expires: dt.datetime):
        self.data[key] = self.data.get(key, 0) + amount


class FirestoreStore:
    """Counters as single-field documents in one collection."""

    def __init__(self, collection: str = "lab_counters"):
        from google.cloud import firestore  # imported only in production

        self.fs = firestore
        self.col = firestore.AsyncClient().collection(collection)

    async def get(self, key: str) -> float:
        snap = await self.col.document(key).get()
        return (snap.to_dict() or {}).get("value", 0) if snap.exists else 0

    async def add(self, key: str, amount: float, expires: dt.datetime):
        await self.col.document(key).set(
            {"value": self.fs.Increment(amount), "expires_at": expires},
            merge=True,
        )


# --------------------------------------------------------------- guard


class Guard:
    def __init__(
        self,
        app: str,
        store,
        cap_usd: float,
        per_visitor: int,
        salt: str,
    ):
        self.app, self.store = app, store
        self.cap_usd, self.per_visitor, self.salt = cap_usd, per_visitor, salt

    @classmethod
    def from_env(cls, app: str, per_visitor: int) -> Guard:
        """LAB_STORE=firestore in production; memory otherwise."""
        store = (
            FirestoreStore()
            if os.environ.get("LAB_STORE") == "firestore"
            else MemoryStore()
        )
        return cls(
            app,
            store,
            cap_usd=float(os.environ.get("LAB_DAILY_CAP_USD", "5")),
            per_visitor=int(
                os.environ.get("LAB_PER_VISITOR", str(per_visitor))
            ),
            salt=os.environ.get("LAB_SALT", "local-only-salt"),
        )

    def _keys(self, ip: str, day: dt.date) -> tuple[str, str]:
        spend = f"spend-{day.isoformat()}"
        visits = f"visits-{self.app}-{visitor_key(ip, day, self.salt)}"
        return spend, visits

    @staticmethod
    def _expiry(day: dt.date) -> dt.datetime:
        midnight = dt.datetime.combine(day, dt.time(), dt.timezone.utc)
        return midnight + dt.timedelta(days=2)

    async def status(self) -> dict:
        day = today()
        spent = await self.store.get(f"spend-{day.isoformat()}")
        return {
            "open": spent < self.cap_usd,
            "spent_usd": round(spent, 4),
            "cap_usd": self.cap_usd,
        }

    async def admit(self, ip: str) -> int:
        """Count one use for this visitor; return how many remain today."""
        day = today()
        spend_key, visits_key = self._keys(ip, day)
        if await self.store.get(spend_key) >= self.cap_usd:
            raise DemoPaused
        used = await self.store.get(visits_key)
        if used >= self.per_visitor:
            raise VisitorLimit
        await self.store.add(visits_key, 1, self._expiry(day))
        return int(self.per_visitor - used - 1)

    async def charge(self, model: str, usage: Usage) -> float:
        day = today()
        usd = cost_usd(model, usage, day)
        await self.store.add(f"spend-{day.isoformat()}", usd, self._expiry(day))
        return usd
