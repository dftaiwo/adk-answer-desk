"""Harborline Freight's internal APIs (fictional, synthetic data).

Four small services behind one FastAPI app, so the article's agent has
something real to call over HTTP:

  GET /shipments                       shipments, filterable
  GET /ports/{code}/conditions         berth wait, customs, weather
  GET /ports/{code}/demurrage/quote    cost of N days in port
  GET /fx/convert                      currency conversion
"""

from typing import Literal

from fastapi import FastAPI, HTTPException, Query

from .data import AS_OF, DEMURRAGE, FX_PER_USD, PORTS, SHIPMENTS

app = FastAPI(title="Harborline Freight APIs (fictional)")


def _port(code: str) -> dict:
    port = PORTS.get(code.upper())
    if port is None:
        known = ", ".join(sorted(PORTS))
        raise HTTPException(404, f"Unknown port {code!r}. Known: {known}")
    return port


@app.get("/shipments")
def list_shipments(
    destination_port: str | None = None,
    customer: str | None = None,
    status: str = "in_transit",
):
    rows = [s for s in SHIPMENTS if s["status"] == status]
    if destination_port:
        rows = [
            s for s in rows if s["destination_port"] == destination_port.upper()
        ]
    if customer:
        rows = [s for s in rows if customer.lower() in s["customer"].lower()]
    return {"as_of": AS_OF, "count": len(rows), "shipments": rows}


@app.get("/ports/{code}/conditions")
def port_conditions(code: str):
    return {"as_of": AS_OF, **_port(code)}


@app.get("/ports/{code}/demurrage/quote")
def demurrage_quote(
    code: str,
    dwell_days: int = Query(ge=0, le=120),
    container_type: Literal["dry", "reefer"] = "dry",
):
    _port(code)
    terms = DEMURRAGE[code.upper()]
    tier1_usd, tier2_usd = terms[container_type]
    chargeable = max(0, dwell_days - terms["free_days"])
    tier1 = min(chargeable, terms["tier1_days"])
    tier2 = chargeable - tier1
    cost = tier1 * tier1_usd + tier2 * tier2_usd
    risk = (
        "none" if chargeable == 0 else "medium" if chargeable <= 3 else "high"
    )
    return {
        "port_code": code.upper(),
        "container_type": container_type,
        "dwell_days": dwell_days,
        "free_days": terms["free_days"],
        "clock_starts": "vessel_arrival",
        "chargeable_days": chargeable,
        "cost_usd": cost,
        "risk_level": risk,
        "per_container": True,
    }


@app.get("/fx/convert")
def convert(amount: float, from_currency: str, to_currency: str):
    src, dst = from_currency.upper(), to_currency.upper()
    for c in (src, dst):
        if c not in FX_PER_USD:
            raise HTTPException(404, f"No rate for {c}")
    rate = FX_PER_USD[dst] / FX_PER_USD[src]
    return {
        "as_of": AS_OF,
        "from": src,
        "to": dst,
        "rate": round(rate, 6),
        "amount": amount,
        "converted": round(amount * rate, 2),
    }
