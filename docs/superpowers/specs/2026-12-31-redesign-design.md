# Flaude redesign: design

Source: WORKS.md. The owner asked to carry it out directly, one pushed change at a time, without tests.

## Intent
Flaude is an operator's desk for the Railway Agent: ask, watch it work, keep an eye on accounts and spend.

## Approaches
1. Restyle in place. Cheapest, rejected by WORKS.md section 12.
2. Rewrite in a framework. Adds a build step and dependencies, rejected by section 10.
3. Rebuild structure in the existing vanilla HTML, CSS and JS, keeping element ids and API calls. Chosen.

## Direction: "the desk"
- Navigation: a narrow spine on the left, the chat library beside it, work on the right. Bottom bar on phones.
- Chat: a document, not bubbles. Questions are headings, answers are prose, live work sits in a side inspector.
- Accounts: a priority queue of lanes with details on demand, not a card grid.
- Costs: a ledger with one large total, a wide chart and a table.
- Appearance: controls beside a preview that stays in view.
- Shape: square 4px surfaces, one pill (the composer). Flat, ruled, little shadow.
- Color: ultraviolet ink on cool white; six themes, each with its own spine and page tint.
- Type: Vazirmatn (already bundled, covers Persian), weight 900 for display, tabular numbers.
