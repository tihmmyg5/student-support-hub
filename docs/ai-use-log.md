# AI usage log

Module: Secure Software Development (COM7033)
Tool: Claude (Anthropic), with the desktop application Claude

Every time I utilise AI, I document it here along with the date, my questions, and my own actions.
Important dialogue screenshots are stored in docs/ai-evidence/ (not public).

| Date | What I asked Claude | What Claude produced | What I did myself |
|---|---|---|---|
| 2026-11-02 | Plan the architecture and milestones for my design | Build plan, reference code built and tested by Claude | Select one SQLite database per role, SQLite only, dev/production split(My Idea) |
| 2026-11-03 | Draw the architecture; explain HTTPS-only sessions and timeouts | docs/architecture.drawio; explanations | help decision in selecting a 20-minute idle timeout and deciding to go with HTTPs(secure) as against the HTTP claude originally gave me; |
| 2026-11-04 | Explain base.html and home.html line by line, and show which code makes which part of the page | Line-by-line explanations, annotated code-to-design page snapshots, suggested comments and plain-language trust-strip wording | Pasted the templates, studied them line by line, chose and reworded the comments; changed the fonts to Atkinson Hyperlegible (body) and Plus Jakarta Sans (headings) for readability and accessibility; revamped the trust-strip wording so it is understandable by everyone |
| 2026-11-04 | Update the plan to match the assessment brief, explain the test file line by line, summarise style.css and suggest sample cases for the home page | Architecture diagram v2, an updated Study Lab and reference milestones, a line-by-line explanation of tests/test_app.py, accessibility advice for the timeline (WCAG 1.4.1), three sample-case options and a report template | Typed tests/test_app.py and wrote my own comments; copied style.css from the reference milestone; fixed a closing tag in home.html; chose and edited the sample case (Deferral of the COM7033 assessment); updated docs/architecture.drawio to v2 |