# Screenshots

All captured from the running code by `scripts/screenshots/article.py`
(Playwright 1.55.0, Chromium, 2x scale). Fictional company, synthetic data.

| File | What it shows | Used in |
|---|---|---|
| `adk-web-graph.png` | `adk web` Agent Structure view of `root_agent`: START, take_request, researcher (+4 tools), choose_format with table/brief/email/json/__DEFAULT__ routes, END | Figure 2 |
| `adk-web-events.png` | `adk web` event stream for "Draft a note to Kanem Pharma about their Lagos container.": fact sheet saved to `findings`, detector's `{"format":"email"}`, `route: email`, the email; mini-graph with the taken path highlighted | Figure 4 |
| `desk-table.png` | Desk page, Lagos question, Table format: table, totals, 8 API calls listed | Figure 3 |
| `desk-email-auto.png` | Desk page, Kanem question, Auto format: detector chose email; 4 API calls | Figure 5 |
