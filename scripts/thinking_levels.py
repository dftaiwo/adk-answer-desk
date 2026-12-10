"""Measure the table writer alone at each thinking level, same input.

uv run --env-file .env python scripts/thinking_levels.py 3
"""

import statistics
import sys
import time

from google import genai
from google.genai import types

from harborline_desk.agent import MODEL, table_writer

FACT_SHEET = """\
HLFU 204417-3 | Adeyemi Foods | NGLOS | dry | pending | 2026-12-15 | 13 | 7 | 6 | 510 | 748807.50 NGN | high
HLFU 204452-8 | Adeyemi Foods | NGLOS | dry | pre_lodged | 2026-12-15 | 7 | 7 | 0 | 0 | 0 NGN | none
HLFU 311908-1 | Kanem Pharma | NGLOS | reefer | pending | 2026-12-17 | 13 | 7 | 6 | 840 | 1233330.00 NGN | high
HLFU 118230-5 | Obi Textiles | NGLOS | dry | pending | 2026-12-17 | 13 | 7 | 6 | 510 | 748807.50 NGN | high
NGLOS | berth wait 4 | customs pending 9 / pre_lodged 3 | yard 91% | gate congestion after scanner outage 11 Dec
Total: 1860 USD = 2730945.00 NGN at 1468.25 NGN/USD | as_of 2026-12-14
"""
QUESTION = (
    "Which of our Lagos-bound containers are at risk of demurrage this week?"
)


def measure(client, system: str, level: str) -> tuple[float, int]:
    thinking = (
        None
        if level == "DEFAULT"
        else types.ThinkingConfig(thinking_level=level)
    )
    start = time.perf_counter()
    resp = client.models.generate_content(
        model=MODEL,
        contents=FACT_SHEET,
        config=types.GenerateContentConfig(
            system_instruction=system, thinking_config=thinking
        ),
    )
    return (
        time.perf_counter() - start,
        resp.usage_metadata.thoughts_token_count or 0,
    )


def main(runs: int, levels: list[str]) -> None:
    client = genai.Client()
    system = table_writer.instruction.replace("{question}", QUESTION)
    print(f"model={MODEL} runs={runs} per level")
    for level in levels:
        try:
            results = [measure(client, system, level) for _ in range(runs)]
        except genai.errors.ClientError as exc:
            print(f"{level:8} error: {exc.message}")
            continue
        secs = statistics.median(s for s, _ in results)
        print(
            f"{level:8} median {secs:5.1f}s  "
            f"thinking tokens {[t for _, t in results]}"
        )


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2:] or ["DEFAULT", "LOW", "MINIMAL"])
