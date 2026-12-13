"""Run the desk workflow for one question and collect a tidy result."""

import time
import uuid

from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .agent import root_agent

runner = Runner(
    node=root_agent,
    app_name="harborline_desk",
    session_service=InMemorySessionService(),
)


async def answer(question: str, answer_format: str = "auto") -> dict:
    """Ask the desk one question; return the answer plus a short trace."""
    started = time.perf_counter()
    session = await runner.session_service.create_session(
        app_name="harborline_desk",
        user_id="ops-desk",
        session_id=uuid.uuid4().hex,
        state={"answer_format": answer_format},
    )
    tool_calls, output, tokens = [], None, 0
    usage = {"input": 0, "output": 0, "thinking": 0}
    async for event in runner.run_async(
        user_id="ops-desk",
        session_id=session.id,
        new_message=types.Content(
            role="user", parts=[types.Part.from_text(text=question)]
        ),
    ):
        for call in event.get_function_calls():
            tool_calls.append(f"{call.name}({_args(call.args)})")
        if meta := event.usage_metadata:
            tokens += meta.total_token_count or 0
            usage["input"] += meta.prompt_token_count or 0
            usage["output"] += meta.candidates_token_count or 0
            usage["thinking"] += meta.thoughts_token_count or 0
        if _is_workflow_output(event):
            output = event.output
            if output is None:  # an LlmAgent's text reply is the output
                output = "".join(p.text or "" for p in event.content.parts)
    final = await runner.session_service.get_session(
        app_name="harborline_desk", user_id="ops-desk", session_id=session.id
    )
    return {
        "format": final.state.get("answer_format"),
        "answer": output,
        "tool_calls": tool_calls,
        "total_tokens": tokens,
        "usage": usage,
        "seconds": round(time.perf_counter() - started, 1),
    }


def _is_workflow_output(event) -> bool:
    """True for the event carrying the whole workflow's output.

    output_for lists every node path the event is the output of; the
    workflow's own path is the one without a "/" in it.
    """
    paths = (event.node_info.output_for if event.node_info else None) or []
    return any("/" not in path for path in paths)


def _args(args: dict | None) -> str:
    return ", ".join(f"{k}={v!r}" for k, v in (args or {}).items())
