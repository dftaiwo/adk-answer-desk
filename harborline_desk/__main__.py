"""CLI: uv run python -m harborline_desk "question" [format]"""

import asyncio
import json
import sys

from .desk import answer


def main() -> None:
    question = sys.argv[1]
    answer_format = sys.argv[2] if len(sys.argv) > 2 else "auto"
    result = asyncio.run(answer(question, answer_format))
    body = result.pop("answer")
    for call in result.pop("tool_calls"):
        print("tool  ", call)
    print("trace ", json.dumps(result))
    print()
    print(json.dumps(body, indent=2) if isinstance(body, dict) else body)


if __name__ == "__main__":
    main()
