"""Function tools: thin, typed wrappers over Harborline's HTTP APIs.

ADK reads each function's name, type hints and docstring to build the
declaration the model sees. The docstring is the tool's real interface.
"""

import os

import httpx

API_URL = os.getenv("HARBORLINE_API_URL", "http://127.0.0.1:8100")
_transport: httpx.AsyncBaseTransport | None = None  # tests swap this


def use_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    """Route tool traffic through a custom transport (used by tests)."""
    global _transport
    _transport = transport


async def _get(path: str, params: dict | None = None) -> dict:
    """GET a Harborline endpoint; turn failures into data, not exceptions."""
    params = {k: v for k, v in (params or {}).items() if v is not None}
    async with httpx.AsyncClient(
        base_url=API_URL, transport=_transport, timeout=10
    ) as client:
        try:
            resp = await client.get(path, params=params)
        except httpx.HTTPError as exc:
            return {"error": f"Harborline API unreachable: {exc}"}
    if resp.status_code != 200:
        return {"error": resp.json().get("detail", resp.text)}
    return resp.json()


async def list_shipments(
    destination_port: str | None = None,
    customer: str | None = None,
    status: str = "in_transit",
) -> dict:
    """Lists Harborline containers, optionally filtered.

    Args:
      destination_port: UN/LOCODE of the destination, e.g. "NGLOS" (Lagos),
        "GHTEM" (Tema), "KEMBA" (Mombasa). Omit for all ports.
      customer: Part of the customer's name, case-insensitive.
      status: "in_transit" (default) or "delivered".

    Returns:
      A dict with "shipments": one entry per container, with container_id,
      customer, vessel, eta (YYYY-MM-DD), cargo, cargo_value_usd,
      container_type ("dry" or "reefer") and customs_docs ("pre_lodged"
      or "pending").
    """
    return await _get(
        "/shipments",
        {
            "destination_port": destination_port,
            "customer": customer,
            "status": status,
        },
    )


async def get_port_conditions(port_code: str) -> dict:
    """Gets today's operating conditions at a port.

    Args:
      port_code: UN/LOCODE, e.g. "NGLOS".

    Returns:
      berth_wait_days, customs_clearance_days (a dict keyed by the
      container's customs_docs status), yard_occupancy_pct,
      weather_alerts, notes and the local currency code.
    """
    return await _get(f"/ports/{port_code}/conditions")


async def quote_demurrage(
    port_code: str, dwell_days: int, container_type: str = "dry"
) -> dict:
    """Prices demurrage for ONE container that stays dwell_days in port.

    Harborline's free-day clock starts at vessel arrival, so expected
    dwell is berth_wait_days plus the customs_clearance_days that match
    the container's customs_docs status. Always use this tool for costs;
    never estimate.

    Args:
      port_code: UN/LOCODE, e.g. "NGLOS".
      dwell_days: Days from vessel arrival until the container leaves.
      container_type: "dry" or "reefer"; reefers cost more per day.

    Returns:
      free_days, chargeable_days, cost_usd and risk_level ("none",
      "medium" or "high") for one container.
    """
    return await _get(
        f"/ports/{port_code}/demurrage/quote",
        {"dwell_days": dwell_days, "container_type": container_type},
    )


async def convert_currency(
    amount: float, from_currency: str, to_currency: str
) -> dict:
    """Converts an amount between currencies at today's rate.

    Args:
      amount: The amount in from_currency.
      from_currency: ISO code, e.g. "USD".
      to_currency: ISO code, e.g. "NGN", "GHS", "KES", "EUR".

    Returns:
      rate, converted amount and the as_of date of the rate.
    """
    return await _get(
        "/fx/convert",
        {
            "amount": amount,
            "from_currency": from_currency,
            "to_currency": to_currency,
        },
    )


ALL_TOOLS = [
    list_shipments,
    get_port_conditions,
    quote_demurrage,
    convert_currency,
]
