# WebRailway

Railway Agent chat in the browser.

## Features

- Sign up and sign in: every user has their own Railway accounts, chats, AI keys, theme and settings.
- Add a Railway account by pasting its account token.
- Accounts dashboard: several accounts, remaining credits and agent usage, used in the order they were added, auto switch on limits.
- At a limit the next account continues the unfinished work instead of starting it again.
- Chats run in parallel, each on its own account; history and progress are handed over when the account changes.
- Enter sends (on phones it adds a new line), Persian text is shown right to left, English interface, light and dark theme.
- Attach images (up to 4) and text files to a message.
- Live activity while the agent works: steps, running tools, task list, timeline.
- Model and reasoning effort picker, Saver / Balanced / Full presets, handoff size levels.
- Model, effort, history level and a saved text for new agents, kept separately for each chat.
- Cost of every request, live while it runs and per chat.
- A separate AIs page for free and key-based providers: own chats per AI, several keys with automatic switching,
  limits and usage in their own panel. Chats keep their history when the model changes. No GitHub access.
- ChatGPT Free (no key): OpenAI's open-weight gpt-oss models through anonymous services, with failover between them.
- Claude Code provider: an Anthropic-compatible API over your own AI keys (see below).
- Color themes.
- Approvals, stop, check result, reply quoting, rename, delete, search, export.

## Claude Code

Open the **Claude Code** page, create a key, then:

```sh
export ANTHROPIC_BASE_URL="https://your-site.example"
export ANTHROPIC_AUTH_TOKEN="wr-..."
claude
```

- Endpoints: `POST /v1/messages` (streaming, tools, images), `POST /v1/messages/count_tokens`, `GET /v1/models`.
- Anthropic keys are passed through unchanged; other providers are translated from/to the OpenAI format.
- A key belongs to one site user and reaches only that user's AI keys and the no-key services.
  Keys are saved and shown in full on the page. Changing the password does not revoke them; delete them on the page.
- `--model provider/model` picks one AI; otherwise the choice on the page is used.
- Thinking blocks and Anthropic server tools (web search) work only with an Anthropic key.

## Variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Production | PostgreSQL URL; without it a local SQLite file is used |
| `PORT` | No | Default 8080 |

Run one replica only.
