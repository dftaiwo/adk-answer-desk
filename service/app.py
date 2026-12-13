"""HTTP front door for the desk: POST /ask, plus a small page at /.

Set LAB_STORE to switch on the public-demo limits (see service/guard.py):
a shared daily budget and a per-visitor allowance. Without it, as when you
run the repo yourself, there are no limits.
"""

import asyncio
import os
from pathlib import Path
from typing import Literal

import markdown
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from harborline_desk.agent import MODEL
from harborline_desk.desk import answer
from service.guard import DemoPaused, Guard, Usage, VisitorLimit, client_ip

app = FastAPI(title="Harborline answer desk")

if os.environ.get("HARBORLINE_APIS_IN_PROCESS"):
    # One container (Cloud Run): serve the fictional APIs in-process
    # instead of over the network, exactly as the tests do.
    import httpx

    from harborline_apis.app import app as api_app
    from harborline_desk import tools

    tools.use_transport(httpx.ASGITransport(app=api_app))
guard = (
    Guard.from_env("harborline", per_visitor=10)
    if os.environ.get("LAB_STORE")
    else None
)
DEADLINE = float(os.environ.get("HARBORLINE_DEADLINE", 90))


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    format: Literal["auto", "table", "brief", "email", "json"] = "auto"


class AskResponse(BaseModel):
    format: str
    answer: str | dict
    answer_html: str | None = None
    tool_calls: list[str]
    total_tokens: int
    seconds: float
    cost_usd: float | None = None
    remaining_today: int | None = None


def to_html(text: str) -> str:
    """Markdown to HTML with raw HTML dropped: answers are model output."""
    md = markdown.Markdown(extensions=["tables"])
    md.preprocessors.deregister("html_block")
    md.inlinePatterns.deregister("html")
    return md.convert(text)


@app.post("/ask")
async def ask(req: AskRequest, request: Request) -> AskResponse:
    remaining = None
    if guard:
        ip = client_ip(
            dict(request.headers),
            request.client.host if request.client else None,
        )
        try:
            remaining = await guard.admit(ip)
        except DemoPaused:
            raise HTTPException(
                503,
                "The demo has used today's budget. "
                "It reopens at midnight UTC.",
            )
        except VisitorLimit:
            raise HTTPException(
                429,
                f"You've asked today's {guard.per_visitor} questions. Come "
                "back tomorrow, or run the code yourself from GitHub.",
            )
    try:
        async with asyncio.timeout(DEADLINE):
            result = await answer(req.question, req.format)
    except TimeoutError:
        raise HTTPException(504, "The desk took too long. Try again.")
    usage = result.pop("usage")
    if guard:
        result["cost_usd"] = round(
            await guard.charge(
                MODEL, Usage(usage["input"], usage["output"], usage["thinking"])
            ),
            5,
        )
    result["remaining_today"] = remaining
    if isinstance(result["answer"], str):
        result["answer_html"] = to_html(result["answer"])
    return AskResponse(**result)


@app.get("/status")
async def status() -> dict:
    if not guard:
        return {"limits": False, "open": True}
    s = await guard.status()
    return {
        "limits": True,
        "open": s["open"],
        "per_visitor": guard.per_visitor,
        "model": MODEL,
    }


@app.get("/", include_in_schema=False)
def desk_page() -> FileResponse:
    return FileResponse(Path(__file__).parent / "static" / "index.html")
