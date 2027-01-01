# Message boxes, theme backgrounds and more skills: design

Intent: tell the two sides of a chat apart at a glance, give each theme its own quiet identity,
and offer more skills to the agent.

## Decided
1. Each side has its own box. The user's is on the right, tinted with the theme color (or "My message color").
   Flaude's is on the left, on the card color with a border.
2. Both sides use the same text size and weight, following the Text size setting.
3. Each theme has a faint CSS background: Lajvard eight-point stars, Firuze waves, Anar seeds,
   Pesteh leaves, Zaferan threads, Graphite squared paper. Both modes, tinted by the theme color.
4. Four skills under Savings, pinned to a commit, off by default: use-railway, Web App Testing,
   MCP Builder, Postgres Best Practices.

## Approaches
- Boxes on two sides (chosen): quickest to tell apart.
- Full-width boxes that differ only in color: keeps the document layout, harder to scan.

## Constraints
No tests are written or run (owner's instruction); only syntax checks. No new files to download for backgrounds.
