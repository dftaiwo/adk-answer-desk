"""HTTP front door for the desk: POST /ask, plus a small page at /."""

from pathlib import Path
from typing import Literal

import markdown
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from harborline_desk.desk import answer

app = FastAPI(title="Harborline answer desk")


class AskRequest(BaseModel):
    question: str
    format: Literal["auto", "table", "brief", "email", "json"] = "auto"


class AskResponse(BaseModel):
    format: str
    answer: str | dict
    answer_html: str | None = None
    tool_calls: list[str]
    total_tokens: int
    seconds: float


@app.post("/ask")
async def ask(req: AskRequest) -> AskResponse:
    result = await answer(req.question, req.format)
    if isinstance(result["answer"], str):
        result["answer_html"] = markdown.markdown(
            result["answer"], extensions=["tables"]
        )
    return AskResponse(**result)


@app.get("/", include_in_schema=False)
def desk_page() -> FileResponse:
    return FileResponse(Path(__file__).parent / "static" / "index.html")
