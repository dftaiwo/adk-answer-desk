"""Shared fixtures: the APIs in-process, and a scripted stand-in model."""

import json
from typing import AsyncGenerator

import httpx
import pytest
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from harborline_apis.app import app as api_app
from harborline_desk import agent as desk_agent
from harborline_desk import tools


@pytest.fixture
def api():
    """Route tool HTTP calls to the FastAPI app in-process (no server)."""
    tools.use_transport(httpx.ASGITransport(app=api_app))
    yield
    tools.use_transport(None)


class ScriptedLlm(BaseLlm):
    """Replies with a fixed text and records what it was asked."""

    model: str = "scripted"
    reply: str
    requests: list[LlmRequest] = []

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self.requests.append(llm_request)
        yield LlmResponse(
            content=types.Content(
                role="model", parts=[types.Part.from_text(text=self.reply)]
            )
        )


FACTS = "HLFU 311908-1 | Kanem Pharma | NGLOS | reefer | 840 USD | high"
REPORT = {
    "as_of": "2026-12-14",
    "question": "q",
    "containers": [],
    "total_exposure_usd": 840,
    "summary": "One reefer at risk.",
}


@pytest.fixture
def models(monkeypatch):
    """Swap every agent's model for a scripted one; return them by name."""
    scripted = {
        "researcher": ScriptedLlm(reply=FACTS, requests=[]),
        "format_detector": ScriptedLlm(
            reply='{"format": "email"}', requests=[]
        ),
        "table_writer": ScriptedLlm(reply="| table |", requests=[]),
        "brief_writer": ScriptedLlm(reply="**brief**", requests=[]),
        "email_writer": ScriptedLlm(reply="Subject: email", requests=[]),
        "json_writer": ScriptedLlm(reply=json.dumps(REPORT), requests=[]),
    }
    # Workflow copies the agents in its edges, so patch the graph's nodes;
    # format_detector runs via ctx.run_node, so patch the module's agent.
    nodes = {n.name: n for n in desk_agent.root_agent.graph.nodes}
    for name, llm in scripted.items():
        target = nodes.get(name) or getattr(desk_agent, name)
        monkeypatch.setattr(target, "model", llm)
    return scripted
