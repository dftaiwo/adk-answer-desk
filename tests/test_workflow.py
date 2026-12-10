"""The graph: routing and hand-offs, with scripted models (no API key)."""

from harborline_desk import agent as desk_agent
from harborline_desk.desk import answer
from tests.conftest import FACTS, REPORT


async def test_explicit_format_skips_the_detector(models):
    result = await answer("Lagos risk?", "table")
    assert result["format"] == "table"
    assert result["answer"] == "| table |"
    assert models["format_detector"].requests == []


async def test_writer_gets_the_fact_sheet_and_the_question(models):
    await answer("Lagos risk?", "brief")
    request = models["brief_writer"].requests[0]
    assert FACTS in request.contents[-1].parts[0].text
    assert 'question: "Lagos risk?"' in request.config.system_instruction


async def test_auto_asks_the_detector_then_routes(models):
    result = await answer("Write to Kanem about the delay", "auto")
    assert result["format"] == "email"
    assert result["answer"] == "Subject: email"
    assert len(models["format_detector"].requests) == 1


async def test_json_format_returns_a_dict(models):
    result = await answer("Lagos risk?", "json")
    assert result["answer"] == REPORT


def test_workflow_holds_copies_of_its_agents():
    """Why the fixture patches graph nodes: edits after construction to
    the module-level agents never reach the running graph."""
    nodes = {n.name: n for n in desk_agent.root_agent.graph.nodes}
    assert nodes["researcher"] is not desk_agent.researcher
    assert nodes["researcher"].instruction == desk_agent.researcher.instruction
