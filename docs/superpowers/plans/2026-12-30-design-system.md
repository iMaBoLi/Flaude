# Design System Implementation Plan

**Goal:** Same brand and content, on semantic tokens, an 8-point scale, a ratio 1.2 type scale and a 12-column grid.

**Architecture:** CSS only (`static/style.css`), pinned by `tests/test_design.py`.

- [x] Failing tests: raw colors, state contrast (AA), spacing, type scale, grid, layers, breakpoints
- [x] Tokens: color, space, type, radius, elevation, z-index, motion
- [x] Grid and breakpoints: phone <=760, tablet 761-1100, desktop >=1101
- [x] Browser check at 1280, 900 and 390 wide, dark and light
