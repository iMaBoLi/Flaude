# Flaude update: redesign and new features

**Approved:** full visual redesign, plus the features below. Each task: failing test first, then code, then push.

**Design:** Flaude is a signal box for a Railway agent. Ink blue and signal amber replace black and lime;
Vazirmatn everywhere (Persian first); the agent's work is drawn as a line with stations. No external fonts,
visible focus, 44px touch targets, reduced motion respected, light and dark.

1. pytest setup; lock a username for 15 minutes after 5 wrong passwords.
2. Redesign (static/).
3. Cost dashboard: `GET /api/costs` from the saved request costs.
4. Chats: send again, edit, archive.
5. Command palette (Ctrl+K).
6. Encrypt Railway tokens when `TOKEN_KEY` is set.

**Review focus:** old saved data keeps working; a wrong or lost `TOKEN_KEY` must not erase tokens; one user
never sees another's costs; Persian text stays right to left; phones keep the bottom bar.
