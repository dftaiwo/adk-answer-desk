"""Live: real Gemini, real APIs (in-process). Run with: pytest -m live

These pin the article's claims. Model output varies, so assert on the
facts that must hold, not on wording.
"""

import os

import pytest

from harborline_desk.agent import RiskReport
from harborline_desk.desk import answer

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not (
            os.getenv("GOOGLE_API_KEY")
            or os.getenv("GOOGLE_GENAI_USE_ENTERPRISE")
        ),
        reason="needs GOOGLE_API_KEY or Vertex AI settings",
    ),
]

LAGOS = (
    "Which of our Lagos-bound containers are at risk of demurrage this week?"
)


def names(result):
    return {call.split("(")[0] for call in result["tool_calls"]}


async def test_table_mixes_three_apis(api):
    result = await answer(LAGOS, "table")
    assert {"list_shipments", "get_port_conditions", "quote_demurrage"} <= (
        names(result)
    )
    table = result["answer"]
    assert table.lstrip().startswith("|")
    assert "HLFU 311908-1" in table and "840" in table
    assert "1,860" in table or "1860" in table


async def test_json_matches_the_schema_and_the_apis(api):
    result = await answer(LAGOS, "json")
    report = RiskReport.model_validate(result["answer"])
    assert report.total_exposure_usd == 1860
    by_id = {c.container_id: c for c in report.containers}
    assert by_id["HLFU 311908-1"].exposure_usd == 840
    assert by_id["HLFU 204452-8"].risk == "none"  # docs pre-lodged


async def test_auto_detects_email_and_keeps_to_one_customer(api):
    result = await answer(
        "Draft a note to Kanem Pharma about their Lagos container.", "auto"
    )
    assert result["format"] == "email"
    email = result["answer"]
    assert "840" in email and "NGN" in email
    assert "Adeyemi" not in email and "Obi Textiles" not in email
