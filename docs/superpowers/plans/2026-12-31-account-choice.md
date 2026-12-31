# Account choice implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.

**Goal:** the user picks the account; one chat per account; retry before calling it a limit.
**Architecture:** `agent.py` owns the rules, `api.py` exposes them, `static/` shows the picker.
**Tech Stack:** aiohttp, plain JavaScript.
**Spec:** ../specs/2026-12-31-account-choice-design.md

## Global Constraints
- No tests written or run; `python -m py_compile` and `node --check` only. One push per task, to `main`, as iMaBoLi.

## Review Focus
- Two sends at once for one account: the second is refused (the account is reserved before the first await).
- Stop during a retry wait: nothing is sent again.
- A removed account named by an old chat: the user is asked to choose.
- Restart while waiting for a choice: the choice is saved on the chat.
- Attachments: a continued request keeps its images and files.

### Task 1: One chat per account
- [ ] `agent.holder(db, name, cid) -> chat | None`; `spawn(db, cid, work, account="")` reserves the account in `LIVE`.
- [ ] `ask`, `decide`, `check` and account switching skip or refuse held accounts; the account list disables them.

### Task 2: Retry before a limit counts
- [ ] `RETRY_DELAYS = (15, 45)`; `_send` retries the same account, reading `usage(token, fresh=True)` after an error.
- [ ] `stop` cancels a waiting retry.

### Task 3: The user chooses after a limit
- [ ] Chat field `choose = {"failed": name, "resume": bool}`; `agent.proceed(db, cid, name)`; `POST /api/choose {chat, account}`.
- [ ] Remove `block`, `blocked_until`; accounts get `limited: bool`.
- [ ] Picker above the composer (`#picker`): name, money left, state.

### Task 4: Remove Auto
- [ ] Remove `pick`, the `auto` field, "Auto account", "Auto switch", "Next for new chats".
- [ ] `/api/ask` needs an account; a new chat shows the picker; nothing is preselected.
