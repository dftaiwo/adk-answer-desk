"""Print when each workflow event arrives, with token and thinking counts.

uv run --env-file .env python scripts/time_steps.py "question" table
"""

import asyncio
import sys
import time
import uuid

from google.genai import types

from harborline_desk.desk import runner


async def main(question: str, answer_format: str) -> None:
    session = await runner.session_service.create_session(
        app_name="harborline_desk",
        user_id="timing",
        session_id=uuid.uuid4().hex,
        state={"answer_format": answer_format},
    )
    start = last = time.perf_counter()
    message = types.Content(
        role="user", parts=[types.Part.from_text(text=question)]
    )
    async for event in runner.run_async(
        user_id="timing", session_id=session.id, new_message=message
    ):
        now = time.perf_counter()
        usage = event.usage_metadata
        calls = [c.name for c in event.get_function_calls()]
        if usage or calls:
            print(
                f"{now - start:5.1f}s (+{now - last:4.1f}s) "
                f"{event.author:13} tokens={usage.total_token_count:<5} "
                f"thinking={usage.thoughts_token_count or 0:<5} {calls or ''}"
            )
        last = now


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
