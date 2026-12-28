# Flaude

Flaude: chat with the Railway Agent in the browser, with your own Railway accounts.

## Features

### Users
- Sign up and sign in: every user has their own Railway accounts, chats, theme and settings.
- Change password, browser notifications, export of chats.

### Chat
- Chats grouped by date, run in parallel; rename, delete, search and export.
- Attach images (up to 4) and text files. Quote a message to reply to it.
- Live activity while the agent works: steps, running tools, task list, timeline.
- Approvals, stop and check result.
- Every chat keeps its own unsent message, saved in the browser until you send or erase it.
- Enter sends (on phones it adds a new line). Persian text is shown right to left.
- Cost of every request, live while it runs and per chat.

### Railway accounts
- Add an account by pasting its account token in the form on the accounts page.
- Remaining credits and agent usage per account.
- Accounts are used in the order they were added. At a limit, the next one continues the unfinished work.

### Chat settings
One page, saved separately for each chat.
- Model, reasoning effort and account.
- A standing instruction sent to every new agent.

### Usage savings
Opened from the side rail, used in all chats.
- Presets: Max saver, Balanced, Full power.
- History sent to a new agent session, fresh sessions, and a cost limit per request.
- Longest answer in words.
- Answers: short, changed lines only, no repeating, no progress text, English.
- Work: fewer tools, smallest change, ask first, stop after two failures, no checks, no deploy watching,
  no extra agents.
- Reading: only what is needed, short logs, no web search, no git history.
- Attachments: shrink images, trim long text files.

The answer and work options are instructions to the agent, so it follows them as well as it can.

### Appearance
- Console-style layout: side rail on desktop, bottom dock on phones.
- Light and dark theme, accent colors, message color, text size and animations.

## Run locally

```sh
pip install -r requirements.txt
python app.py
```

Then open http://localhost:8080. A `Dockerfile` is included.

## Variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Production | PostgreSQL URL; without it a local SQLite file is used |
| `PORT` | No | Default 8080 |

Run one replica only.

Use only accounts you are allowed to use: Railway's terms forbid extra accounts made to get around limits.

## Claude Desktop

1. Sign in to the site, open `/api/key` and copy the key.
2. In Claude Desktop: Help → Troubleshooting → Enable Developer Mode, then Developer → Configure third-party inference.
3. Choose Gateway, set the base URL to the site address (HTTPS, without `/v1`), paste the key, apply and restart.

Only text and images go to the Railway Agent; the client's own tools are not used.
When the agent asks for approval, reply `allow` or `deny`.
