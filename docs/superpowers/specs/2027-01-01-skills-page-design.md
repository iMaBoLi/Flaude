# Message color, a Skills page, more skills and clearer buttons: design

## Decided
1. "My message color" fills the whole message box; its text turns black or white, whichever reads better.
2. Skills leave Usage savings. A Skills button in the spine opens their own page, one card and switch each.
3. Six more skills, pinned and off by default: React Best Practices, Skill Creator, Security Review,
   Dependency Audit, Sharp Edges and Modern Python.
4. The jump button and the buttons on messages and code get their own colored surface.

## Approaches
- Skills on a page (chosen): room for a growing list.
- Skills in a drawer like Usage savings: less change, crowded with fifteen entries.

## Cause of the color bug
The chosen color only reached the box at 14% strength, and the text color computed for it was never used.

## Constraints
No tests are written or run (owner's instruction); only syntax checks.
