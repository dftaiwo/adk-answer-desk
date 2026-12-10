"""Tools: what the model sees, and how failures come back."""

import httpx
from google.adk.tools.function_tool import FunctionTool

from harborline_desk import tools


def test_declarations_come_from_signatures_and_docstrings():
    decl = FunctionTool(tools.quote_demurrage)._get_declaration()
    params = decl.parameters_json_schema or decl.parameters.model_dump()
    assert decl.name == "quote_demurrage"
    assert "never estimate" in decl.description
    assert set(params["properties"]) == {
        "port_code",
        "dwell_days",
        "container_type",
    }
    assert params["required"] == ["port_code", "dwell_days"]


async def test_tools_call_the_apis(api):
    shipments = await tools.list_shipments(destination_port="NGLOS")
    assert shipments["count"] == 4
    conditions = await tools.get_port_conditions("NGLOS")
    assert conditions["customs_clearance_days"]["pending"] == 9


async def test_api_errors_come_back_as_data(api):
    result = await tools.get_port_conditions("XXABC")
    assert result == {
        "error": "Unknown port 'XXABC'. Known: GHTEM, KEMBA, NGLOS"
    }


async def test_unreachable_api_comes_back_as_data():
    def refuse(request):
        raise httpx.ConnectError("connection refused")

    tools.use_transport(httpx.MockTransport(refuse))
    try:
        result = await tools.list_shipments()
    finally:
        tools.use_transport(None)
    assert result["error"].startswith("Harborline API unreachable")
