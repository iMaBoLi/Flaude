# Flaude

Flaude: chat with the Railway Agent in the browser, with your own Railway accounts.

## Features

### Users
- Sign up and sign in: every user has their own Railway accounts, chats, theme and settings.
- Change password, browser notifications, export of chats.

### Chat
- Chats grouped by date, run in parallel, each on its own account (an account runs one chat at a time); rename, delete, search and export.
- Attach images (up to 4) and text files. Quote a message to reply to it.
- Live activity while the agent works: steps, running tools, task list, timeline.
- Approvals, stop and check result.
- Every chat keeps its own unsent message, saved in the browser until you send or erase it.
- Enter sends (on phones it adds a new line). Persian text is shown right to left.
- Cost of every request, live while it runs and per chat.
- The Chats button opens the chat list from any page.
- Send an earlier message again, or edit it into a new one. Attached files must be attached again.
- Archive a chat to hide it from the list without deleting it.
- Ctrl+K (Cmd+K) opens a palette of pages, actions and chats.
- Press ? for keyboard shortcuts; right-click a chat in the list for its actions.
- Notifications stack in the corner and can be dismissed.

### Two agents
A switch under the message box chooses who answers, per chat:

- **Railway**: the Railway Agent, as before.
- **OpenCode**: the [OpenCode](https://opencode.ai) agent, deployed from the Railway template `opencode-cloud`
  into the "Flaude Agent" project of the chosen account (the first message sets it up; it takes a few minutes).
  The model and effort are chosen in Chat settings. Free models work with no key; keys for OpenRouter,
  Anthropic, OpenAI or Google can be added there and stay in your service.

OpenCode runs as a service in your account, so it uses Railway compute while it runs, and it needs at least
1 GB of memory. To stop paying for it, delete the service on railway.com. The image is pinned by digest and
the server password is read from Railway when needed, never saved by this site.

### Costs
Spending of the last 30 days, by UTC day and by account (from the latest saved requests).

### Sign-in protection
Five wrong passwords lock a username for 15 minutes.

### Railway accounts
- Add an account by pasting its account token in the form on the accounts page.
- Remaining credits and agent usage per account.
- A limit error is checked first: the usage is read again and the same account is tried twice more.
- A new chat asks which account to use. There is no automatic account.
- If it still fails, you choose which account continues the unfinished work, including the same one.
  The app never moves to another account by itself.

### Chat settings
One page, saved separately for each chat.
- Model, reasoning effort and account.
- A standing instruction sent to every new agent.

### Usage savings
Opened from the spine, used in all chats.
- Presets: Max saver, Balanced, Full power.
- History sent to a new agent session, fresh sessions, and a cost limit per request.
- Low reasoning effort, unless a chat has its own level.
- A fresh agent session after an idle hour.
- Longest answer in words.
- Answers: short, changed lines only, no repeating, no progress text, English.
- Work: fewer tools, smallest change, ask first, stop after two failures, no checks, no deploy watching,
  no extra agents.
- Reading: only what is needed, short logs, no web search, no git history.
- Attachments: shrink images, trim long text files.

The answer and work options are instructions to the agent, so it follows them as well as it can.
They are sent once per agent session and again only when they change. In a running session, quotes
longer than 600 characters are shortened.

### Skills
They have their own page, opened with the Skills button (or G then S). On by default: Superpowers, Frontend Design, UI/UX Pro Max, Agent Browser and
Find Skills. Off by default: Use Railway, Web App Testing, MCP Builder, Postgres Best Practices, React Best Practices,
Skill Creator, Security Review, Dependency Audit, Sharp Edges and Modern Python. The agent is asked to read them from GitHub at the commits pinned in `skills.py` when a task
matches, and to end its answer with the skills it used. While Superpowers is on, "skip builds and tests" and
"no progress text" are not sent; Agent Browser and Web App Testing also turn off the first.

### Appearance
- Six themes, each with its own faint background drawing, light, dark and system modes, your own accent and message colors, text size and animations.
- A spine to move between pages, a chat library and the work itself on desktop; a bottom bar on phones. Vazirmatn is
  served by the site.
- The chat reads as a document, with the running work in a side panel and an outline of your questions.
- G then C, A, O, S or P jumps to the chat, accounts, costs, skills or appearance.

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
| `TOKEN_KEY` | Recommended | Long random secret; Railway account tokens are then encrypted in the database. Keep it: with a lost or changed key the accounts must be added again |

Run one replica only.

## Tests

```sh
pip install -r requirements-dev.txt
pytest
```

The tests also need `node`.

Use only accounts you are allowed to use: Railway's terms forbid extra accounts made to get around limits.
