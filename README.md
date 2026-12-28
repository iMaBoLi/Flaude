# WebRailway

Railway Agent chat in the browser.

## Features

- Sign up and sign in: every user has their own Railway accounts, chats, theme and settings.
- Add a Railway account by pasting its account token.
- Accounts dashboard: several accounts, remaining credits and agent usage, used in the order they were added, auto switch on limits.
- At a limit the next account continues the unfinished work instead of starting it again.
- Chats run in parallel, each on its own account; history and progress are handed over when the account changes.
- Enter sends (on phones it adds a new line), Persian text is shown right to left, English interface.
- Attach images (up to 4) and text files to a message.
- Live activity while the agent works: steps, running tools, task list, timeline.
- Model and reasoning effort picker, Max saver / Balanced / Full presets, handoff size levels.
- Model, effort, history level and a saved text for new agents, kept separately for each chat.
- Cost of every request, live while it runs and per chat.
- Light and dark theme, accent colors, message color and text size.
- Options that lower usage: shorter answers, fewer tools and checks, fresh sessions, a cost limit per request,
  smaller images.
- Approvals, stop, check result, reply quoting, rename, delete, search, export.

## Variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Production | PostgreSQL URL; without it a local SQLite file is used |
| `PORT` | No | Default 8080 |

Run one replica only.
