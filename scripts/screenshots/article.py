"""Screenshots for the article: the desk page in two formats, and the
workflow graph and event stream in ADK's dev UI (adk web).

  uv run --with playwright==1.55.0 python scripts/screenshots/article.py
"""

import sys

from capture import browser_page, free_port, serve, shot, wait_until_stable

LAGOS = (
    "Which of our Lagos-bound containers are at risk of demurrage this week?"
)
KANEM = "Draft a note to Kanem Pharma about their Lagos container."


def ask(page, question: str, answer_format: str) -> None:
    page.fill("#q", question)
    page.click(f"label[for=f-{answer_format}]")
    page.click("#ask")
    page.wait_for_selector("#answer.done", timeout=240_000)
    # Fit the viewport to the content so the shot has no empty band.
    height = page.evaluate("document.querySelector('main').scrollHeight")
    page.set_viewport_size({"width": 1360, "height": height + 70})


def capture_adk_web(api_port: int) -> None:
    adk = [
        "env",
        f"HARBORLINE_API_URL=http://127.0.0.1:{api_port}",
        "uv", "run", "--env-file", ".env",
        "adk", "web", "--port", "{port}", ".",
    ]  # fmt: skip
    with serve(adk) as base, browser_page(1440, 900) as page:
        page.goto(f"{base}/dev-ui/?app=harborline_desk")
        wait_until_stable(page, settle_ms=2000, timeout_s=60)
        graph_button = "button:has(mat-icon:text-is('account_tree'))"
        page.locator(graph_button).first.click()
        page.wait_for_timeout(2500)
        shot(page, "adk-web-graph.png")
        page.locator("mat-icon:text-is('close')").first.click()
        page.wait_for_timeout(1000)

        page.fill("textarea", KANEM)
        page.keyboard.press("Enter")
        page.wait_for_timeout(5000)
        wait_until_stable(page, settle_ms=8000, timeout_s=240)
        page.mouse.move(400, 600)  # no hover tooltips in the shot
        page.wait_for_timeout(800)
        shot(page, "adk-web-events.png")


def main() -> None:
    api_port = free_port()
    apis = ["uv", "run", "uvicorn", "harborline_apis.app:app"]
    with serve(apis + ["--port", str(api_port)]):
        capture_adk_web(api_port)
        if "--adk-only" in sys.argv:
            return
        desk = [
            "env",
            f"HARBORLINE_API_URL=http://127.0.0.1:{api_port}",
            "uv", "run", "--env-file", ".env",
            "uvicorn", "service.app:app", "--port", "{port}",
        ]  # fmt: skip
        with serve(desk) as base, browser_page(1360, 720) as page:
            page.goto(base)
            ask(page, LAGOS, "table")
            shot(page, "desk-table.png")

            page.goto(base)
            ask(page, KANEM, "auto")
            shot(page, "desk-email-auto.png")


if __name__ == "__main__":
    main()
