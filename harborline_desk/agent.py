"""Harborline answer desk: one question in, the right format out.

The graph:

  START -> take_request -> researcher -> choose_format --table--> table_writer
                                                       --brief--> brief_writer
                                                       --email--> email_writer
                                                       --json---> json_writer
                                                       --other--> brief_writer
"""

import os
from typing import Literal

from google.adk import Agent, Context, Event, Workflow
from google.adk.workflow import DEFAULT_ROUTE, START, node
from google.genai import types
from pydantic import BaseModel, Field

from .tools import ALL_TOOLS

MODEL = os.getenv("HARBORLINE_MODEL", "gemini-3.8-flash")
TODAY = os.getenv("HARBORLINE_TODAY", "2026-12-14")
FORMATS = ("table", "brief", "email", "json")

# Formatting is not a reasoning problem. Without this, the table writer
# spent 45 s and 5,682 thinking tokens laying out nine columns.
LIGHT_THINKING = types.GenerateContentConfig(
    thinking_config=types.ThinkingConfig(thinking_level="LOW")
)


# --- 1. Capture the request -------------------------------------------------
def take_request(ctx: Context, node_input: str) -> str:
    """Store the question so later steps can quote it."""
    ctx.state["question"] = node_input
    ctx.state["today"] = TODAY
    return node_input


# --- 2. Research: the model plans which APIs to call ------------------------
researcher = Agent(
    name="researcher",
    model=MODEL,
    description="Gathers facts from Harborline's APIs.",
    instruction="""\
You are the research step of Harborline Freight's operations desk.
Today is {today}. Answer the question in the user message by calling the
tools. You only gather facts; another step writes the final answer.

Rules:
- Get every number from a tool. Never estimate costs, delays or FX rates.
- Expected dwell = the port's berth_wait_days + the customs_clearance_days
  for that container's customs_docs status. A container is at risk of
  demurrage when expected dwell exceeds the port's free days. Price each
  container with quote_demurrage, passing its container_type.
- When money matters to the reader, also convert totals to the
  destination port's local currency with convert_currency.
- Call independent tools in parallel when you can.

Reply with a compact FACT SHEET and nothing else:
- one line per container: id | customer | port | type | docs | ETA |
  dwell | free days | chargeable days | USD | local amount | risk_level
- one line per port with its conditions and alerts
- the totals, the FX rate used and the as_of date, once each
Include containers that are not at risk, with zero exposure.
""",
    tools=ALL_TOOLS,
    output_key="findings",
)


# --- 3. Pick the output format ---------------------------------------------
class FormatChoice(BaseModel):
    format: Literal["table", "brief", "email", "json"]


format_detector = Agent(
    name="format_detector",
    model=MODEL,
    generate_content_config=LIGHT_THINKING,
    instruction="""\
Which answer format does this request want? table = rows to compare;
brief = a short summary for a manager; email = a message to a customer;
json = data for a program or dashboard. If nothing is implied, choose brief.
""",
    output_schema=FormatChoice,
)


@node(rerun_on_resume=True)
async def choose_format(
    ctx: Context, node_input: str, answer_format: str = "auto"
):
    """Route to a writer. Only ask the model when the caller didn't say."""
    if answer_format not in FORMATS:
        choice = await ctx.run_node(
            format_detector, node_input=ctx.state["question"]
        )
        answer_format = FormatChoice.model_validate(choice).format
    yield Event(
        output=node_input,  # the fact sheet travels on to the writer
        route=answer_format,
        state={"answer_format": answer_format},
    )


# --- 4. Writers: same facts, different shapes -------------------------------
WRITER_RULES = """\
The user message is a fact sheet gathered from Harborline's APIs for this
question: "{question}". Use only facts from the sheet; never invent
numbers. If the sheet lacks something the question needs, say so.
"""

table_writer = Agent(
    name="table_writer",
    model=MODEL,
    generate_content_config=LIGHT_THINKING,
    instruction=WRITER_RULES
    + """
Write a Markdown table with one row per relevant container: container,
customer, port, ETA, expected dwell, chargeable days, exposure (USD),
exposure (local currency) and risk (risk_level from the sheet). Sort by
exposure, highest first. Under the table add one line with the totals.
No other text.""",
)

brief_writer = Agent(
    name="brief_writer",
    model=MODEL,
    generate_content_config=LIGHT_THINKING,
    instruction=WRITER_RULES
    + """
Write an operations brief for a manager: a bold one-line headline, then at
most three bullets (what is at risk, why, what to do today). Under 90
words. Lead with the money.""",
)

email_writer = Agent(
    name="email_writer",
    model=MODEL,
    generate_content_config=LIGHT_THINKING,
    instruction=WRITER_RULES
    + """
Write a short, warm email from Harborline's operations desk to the
customer the question is about. Explain the expected delay in plain
words, the possible demurrage charge in USD and in their local currency,
and one thing they can do now to reduce it (for example, pre-lodging
customs documents). Plain text, no Markdown: the first line is
"Subject: ...". Do not mention other customers or internal notes. Sign
off as "Harborline Operations".""",
)


class ContainerRisk(BaseModel):
    container_id: str
    customer: str
    port_code: str
    eta: str = Field(description="YYYY-MM-DD")
    expected_dwell_days: int
    chargeable_days: int
    exposure_usd: float
    local_currency: str
    exposure_local: float | None = None
    risk: Literal["high", "medium", "none"]


class RiskReport(BaseModel):
    as_of: str
    question: str
    containers: list[ContainerRisk]
    total_exposure_usd: float
    summary: str = Field(description="One sentence.")


json_writer = Agent(
    name="json_writer",
    model=MODEL,
    generate_content_config=LIGHT_THINKING,
    instruction=WRITER_RULES
    + "\nReturn the facts as a RiskReport. One entry per container.",
    output_schema=RiskReport,
)


# --- 5. Wire it together -----------------------------------------------------
root_agent = Workflow(
    name="harborline_desk",
    description="Answers ops questions from Harborline's APIs, any format.",
    edges=[
        (START, take_request, researcher, choose_format),
        (
            choose_format,
            {
                "table": table_writer,
                "brief": brief_writer,
                "email": email_writer,
                "json": json_writer,
                DEFAULT_ROUTE: brief_writer,  # any other route value
            },
        ),
    ],
)
