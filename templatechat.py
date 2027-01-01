"""The second way to chat: the agent of Railway's template editor, with a choice of models.

Each account gets one empty template. A chat here is a chat thread of that template, so the
same Railway agent answers as in the editor on railway.com. Nothing is deployed.
The dashboard's GraphQL endpoint is used, because the public one has no chat.
"""
import asyncio
import json
import time

import aiohttp

import agent
import railway
from railway import RailwayError, gql, why

INTERNAL = railway.API.replace("/graphql/v2", "/graphql/internal")
TEMPLATE_NAME = "Flaude Chat"
TEMPLATE_URL = "https://railway.com/workspace/templates/"
PROVIDER = "RAILWAY"
DEFAULT_MODEL = "claude-haiku-5-5"
# The list of Railway's own chat in the dashboard.
MODELS = (("claude-haiku-5-5", "Claude Haiku 5.5"), ("claude-sonnet-5-6", "Claude Sonnet 5.6"),
          ("claude-sonnet-5-5", "Claude Sonnet 5.5"), ("claude-opus-5-6", "Claude Opus 5.6"),
          ("claude-opus-5-5", "Claude Opus 5.5"), ("claude-fable-5-2", "Claude Fable 5.2"))
QUIET_LIMIT = 2 * 60  # a silent stream is replaced by reading the saved messages
POLL_SECONDS = 3
STILL_POLLS = 10  # an answer that stays the same this many reads is finished

LIST = """query($id: String!) {
  workspaceTemplates(workspaceId: $id, first: 100) { edges { node { id name } } }
}"""
EXISTS = "query($id: String!) { template(id: $id) { id } }"
CREATE = "mutation($input: TemplateCreateV2Input!) { templateCreateV2(input: $input) { id } }"
SEND = """mutation($workspaceId: String!, $message: String!, $threadId: String, $templateId: String,
    $attachments: [ChatAttachmentInput!], $modelProvider: String, $model: String) {
  chatSendMessage(workspaceId: $workspaceId, message: $message, threadId: $threadId, templateId: $templateId,
    attachments: $attachments, modelProvider: $modelProvider, model: $model) { streamId threadId }
}"""
APPROVE = """mutation($threadId: String!, $toolCallId: String!, $runId: String, $approved: Boolean!) {
  chatApproveToolCall(threadId: $threadId, toolCallId: $toolCallId, runId: $runId, approved: $approved) {
    streamId threadId
  }
}"""
MESSAGES = """query($threadId: String!) {
  chatMessages(threadId: $threadId, limit: 50) { role content parts { __typename
    ... on ChatMessageToolCallPart { toolName result isError }
    ... on ChatMessageToolApprovalPart { id runId toolName args }
  } }
}"""
STREAM = """subscription($streamId: String!) {
  chatStream(streamId: $streamId) { __typename
    ... on AgentChunkEvent { id text }
    ... on AgentStepFinishEvent { id }
    ... on AgentCompletedEvent { id result { text } }
    ... on AgentErrorEvent { id error }
    ... on AgentAbortedEvent { id reason }
    ... on AgentToolExecutionStartEvent { id toolCallId toolName }
    ... on AgentToolExecutionCompleteEvent { id toolCallId toolName isError }
    ... on AgentToolCallApprovalEvent { id agentRunId toolCallId toolName args }
    ... on AgentWorkflowCompletedEvent { id }
  }
}"""

NETWORK_ERRORS = (aiohttp.ClientError, asyncio.TimeoutError, ValueError, TypeError)


async def _call(token, query, variables):
    try:
        return await gql(token, query, variables, url=INTERNAL)
    except RailwayError as exc:
        if "not authorized" in str(exc).casefold():
            raise RailwayError("Railway did not accept this account token for the template agent "
                               "(Not Authorized). Use the Railway Agent for this account.") from exc
        raise


def models():
    """The models in the shape of the Railway Agent's list."""
    return {"models": [{"id": i, "displayName": name, "provider": PROVIDER, "reasoningEfforts": []}
                       for i, name in MODELS],
            "defaultModel": DEFAULT_MODEL, "defaultReasoningEffort": "", "error": ""}


# ---------------------------------------------------------------- the empty template

async def _template(db, name):
    """(workspace id, template id) of the account's empty template. Created once, then reused."""
    account = agent.accounts(db)[name]
    token, saved = account["token"], account.get("template")
    if saved:
        try:
            await gql(token, EXISTS, {"id": saved["id"]})
            return saved["workspace"], saved["id"]
        except RailwayError as exc:
            if "not found" not in str(exc).casefold():
                raise
    spaces = [ws["id"] for ws in (await gql(token, railway.WORKSPACES))["me"]["workspaces"]]
    if not spaces:
        raise RailwayError("This account has no workspace")
    found = None
    for workspace in spaces:
        try:
            rows = (await gql(token, LIST, {"id": workspace}))["workspaceTemplates"]["edges"]
        except RailwayError:
            continue
        found = next(((workspace, e["node"]["id"]) for e in rows if e["node"]["name"] == TEMPLATE_NAME), None)
        if found:
            break
    if not found:
        error = None
        for workspace in spaces:  # a workspace may refuse, e.g. for a member without the right
            try:
                data = await _call(token, CREATE, {"input": {
                    "metadata": {"name": TEMPLATE_NAME}, "serializedConfig": {}, "workspaceId": workspace}})
                found = (workspace, data["templateCreateV2"]["id"])
                break
            except RailwayError as exc:
                error = exc
        if not found:
            raise error
    agent.update_account(db, name, template={"workspace": found[0], "id": found[1]})
    return found


# ---------------------------------------------------------------- a request

def _first_text(db, cid, prompt):
    """A new thread is told what a new Railway Agent is told: history, saved text and rules."""
    prefs = agent.settings(db, cid)
    note = prefs["note"]
    parts = []
    if prefs["handoff"] != "prompt":
        rows = agent._handoff(db, cid)
        if len(rows) > 1:
            parts.append("\n\n".join(row["text"] for row in rows))
    if note and note != prompt:
        parts.append(agent.NOTE_INTRO + note)
    parts.append(prompt)
    rules = [text for key, text in agent.SAVERS.items()
             if prefs.get(key) and key not in agent.skills.overridden(prefs)]
    if prefs["words"]:
        rules.append(f"answer in at most {prefs['words']} words, code not counted")
    if rules:
        parts.append(f"(Keep the cost low: {'; '.join(rules)}.)")
    guide = agent.skills.instruction(prefs)
    if guide:
        parts.append(guide)
    return "\n\n".join(parts)


async def turn(db, cid, name, prompt, images=()):
    """Send one message to the template agent of this account and wait for the answer."""
    token = agent.accounts(db)[name]["token"]
    live = agent.LIVE.get(cid)
    if live:
        live.update(account=name, where="Template agent", phase="Opening the template")
    workspace, template = await _template(db, name)
    saved = agent.chat_of(db, cid).get("tpl") or {}
    thread = saved.get("thread") if (saved.get("account"), saved.get("template")) == (name, template) else None
    if not thread:
        prompt = _first_text(db, cid, prompt)
    wanted = agent.settings(db, cid)["template_model"]
    labels = dict(MODELS)
    model = wanted if wanted in labels else DEFAULT_MODEL
    data = {"workspaceId": workspace, "templateId": template, "message": prompt,
            "modelProvider": PROVIDER, "model": model}
    if thread:
        data["threadId"] = thread
    if images:
        data["attachments"] = [{"name": i["filename"], "mimeType": i["mediaType"],
                                "content": f"data:{i['mediaType']};base64,{i['data']}"} for i in images]
    start = await railway.agent_cents(token)
    sent = (await _call(token, SEND, data))["chatSendMessage"]
    if not thread:
        agent.add_log(db, cid, "system", "Chatting with the agent of your empty template: "
                      + TEMPLATE_URL + template)
    saved = {"account": name, "template": template, "thread": sent["threadId"], "started": int(time.time()),
             "model": labels[model], "cents": start, "answered": saved.get("answered", []) if thread else [],
             "done": False}
    # "stale": a later Railway Agent turn starts a new session that reads this answer in its history.
    agent.set_chat(db, cid, account=name, project=TEMPLATE_NAME, env="template", tpl=saved, engine="template",
                   stale=True, task_id=None, pending=[], asked=[], run=None, choose=None)
    agent.update_account(db, name, last_used=int(time.time()),
                         requests=agent.accounts(db)[name].get("requests", 0) + 1)
    await follow(db, cid, token, sent["streamId"])


class _Answer:
    """What the agent has done so far in this turn."""

    def __init__(self):
        self.text, self.final, self.error = "", "", ""
        self.steps, self.running, self.tools, self.asks = 0, {}, [], []
        self.done = False

    def add(self, event):
        kind = event.get("__typename")
        if kind == "AgentChunkEvent":
            self.text += event.get("text") or ""
        elif kind == "AgentStepFinishEvent":
            self.steps += 1
            self.text += "\n\n" if self.text and not self.text.endswith("\n\n") else ""
        elif kind == "AgentToolExecutionStartEvent":
            self.running[event["toolCallId"]] = event["toolName"]
            self.tools.append(event["toolName"])
        elif kind == "AgentToolExecutionCompleteEvent":
            self.running.pop(event["toolCallId"], None)
        elif kind == "AgentToolCallApprovalEvent":
            self.asks.append({"template": True, "requestId": event["toolCallId"], "runId": event.get("agentRunId"),
                              "tool": event.get("toolName"), "args": event.get("args")})
        elif kind == "AgentCompletedEvent":
            self.final = (event.get("result") or {}).get("text") or self.final
        elif kind == "AgentErrorEvent":
            self.error, self.done = str(event.get("error") or "no reason given"), True
        elif kind in ("AgentAbortedEvent", "AgentWorkflowCompletedEvent"):
            self.done = True

    def show(self, cid):
        agent._progress(cid, {"status": "RUNNING", "text": self.text.strip(), "progress": {
            "steps": self.steps, "tools": list(self.running.values()), "todos": None}})


async def _stream(token, stream_id, answer, cid):
    """Read the live events. Returns False when the stream ended before the answer did."""
    seen = set()
    headers = {"Authorization": f"Bearer {token}", "User-Agent": "Flaude"}
    async with aiohttp.ClientSession(headers=headers) as session:
        async with session.ws_connect(INTERNAL.replace("http", "ws", 1), protocols=("graphql-transport-ws",),
                                      heartbeat=30, max_msg_size=0) as socket:
            await socket.send_json({"type": "connection_init", "payload": {}})
            quiet = time.monotonic()
            while not answer.done:
                # After a request for approval, other requests of the same step arrive at once.
                wait = 3 if answer.asks else max(quiet + QUIET_LIMIT - time.monotonic(), 1)
                try:
                    message = await socket.receive(timeout=wait)
                except asyncio.TimeoutError:
                    return bool(answer.asks)
                if message.type != aiohttp.WSMsgType.TEXT:
                    return bool(answer.asks or answer.final)
                data = json.loads(message.data)
                kind = data.get("type")
                if kind == "connection_ack":
                    await socket.send_json({"id": "1", "type": "subscribe", "payload": {
                        "query": STREAM, "variables": {"streamId": stream_id}}})
                elif kind == "ping":
                    await socket.send_json({"type": "pong"})
                elif kind == "error":
                    return False
                elif kind == "complete":
                    return bool(answer.asks or answer.final or answer.text)
                elif kind == "next":
                    quiet = time.monotonic()
                    event = ((data.get("payload") or {}).get("data") or {}).get("chatStream")
                    if event and event.get("id") not in seen:
                        seen.add(event.get("id"))
                        answer.add(event)
                        answer.show(cid)
    return True


async def _poll(db, cid, token, answer):
    """Read the saved messages of the thread until the answer stops changing."""
    saved = agent.chat_of(db, cid)["tpl"]
    until = time.monotonic() + agent.WAIT_LIMIT
    last, still, failures = None, 0, 0
    while time.monotonic() < until:
        try:
            rows = (await _call(token, MESSAGES, {"threadId": saved["thread"]}))["chatMessages"]
            failures = 0
        except (RailwayError, KeyError, *NETWORK_ERRORS) as exc:
            failures += 1
            if failures >= 5:
                raise RailwayError(f"Lost contact with Railway: {why(exc)}. Use Check result later.") from exc
            await asyncio.sleep(POLL_SECONDS)
            continue
        asked = max((i for i, row in enumerate(rows) if row["role"] == "user"), default=-1)
        replies = [row for row in rows[asked + 1:] if row["role"] == "assistant"]
        parts = [part for row in replies for part in row.get("parts") or []]
        calls = [p for p in parts if p["__typename"] == "ChatMessageToolCallPart"]
        answer.text = "\n\n".join(row["content"] for row in replies if row.get("content"))
        answer.steps, answer.tools = len(calls), [p["toolName"] for p in calls]
        answer.running = {i: p["toolName"] for i, p in enumerate(calls) if p.get("result") is None}
        answer.asks = [{"template": True, "requestId": p["id"], "runId": p.get("runId"),
                        "tool": p.get("toolName"), "args": p.get("args")} for p in parts
                       if p["__typename"] == "ChatMessageToolApprovalPart" and p["id"] not in saved["answered"]]
        answer.show(cid)
        if answer.asks:
            return True
        current = (answer.text, len(parts), len(answer.running))
        still = still + 1 if current == last else 0
        last = current
        if answer.text and not answer.running and still >= STILL_POLLS:
            return True
        await asyncio.sleep(POLL_SECONDS)
    return False


async def follow(db, cid, token, stream_id=None):
    """Wait for the answer: live when there is a stream, from the saved messages otherwise."""
    live = agent.LIVE.get(cid)
    if live:
        live.update(account=agent.chat_of(db, cid)["tpl"]["account"], where="Template agent",
                    phase="Following the agent")
    answer = _Answer()
    try:
        streamed = False
        if stream_id:
            try:
                streamed = await asyncio.wait_for(_stream(token, stream_id, answer, cid), agent.WAIT_LIMIT)
            except (KeyError, *NETWORK_ERRORS):
                pass
        if not streamed:
            agent._event(cid, "No live progress, reading the saved messages", "warn")
            if not await _poll(db, cid, token, answer):
                agent.add_log(db, cid, "system", "Still working. Use Check result later to get the answer.")
                return
    except asyncio.CancelledError:
        if answer.text.strip():
            agent.add_log(db, cid, "agent", answer.text.strip())
        raise
    await _finish(db, cid, token, answer)


async def _finish(db, cid, token, answer):
    saved = agent.chat_of(db, cid)["tpl"]
    text = answer.text.strip() or answer.final.strip()
    if answer.asks and not answer.error:
        lines = [f"- {a['tool']}: {json.dumps(a['args'], ensure_ascii=False)[:300]}" for a in answer.asks]
        text = (text + "\n\n" if text else "") + ("The agent wants your approval:\n" + "\n".join(lines)
                                                  + "\n\nUse Allow or Deny below.")
        agent.set_chat(db, cid, pending=answer.asks)
        agent.add_log(db, cid, "agent", text)
        return
    if saved["done"]:
        return
    now = await railway.agent_cents(token)
    cents = now - saved["cents"] if now is not None and saved["cents"] is not None else None
    meta = {"account": saved["account"], "model": saved["model"], "effort": "",
            "seconds": int(time.time()) - saved["started"], "steps": answer.steps,
            "cents": cents or None, "shared": False}
    live = agent.LIVE.get(cid)
    if live:
        meta["activity"] = {"steps": live["steps"], "events": live["events"], "todos": live["todos"],
                            "tools": list(dict.fromkeys(answer.tools))}
    if text or not answer.error:
        agent.add_log(db, cid, "agent", text or "(no response)", meta)
    if answer.error:
        agent.add_log(db, cid, "system", "The agent failed: " + answer.error)
    costs = db.get("RAILWAY_COSTS", []) + [{**{k: v for k, v in meta.items() if k != "activity"},
                                            "cents": cents, "ts": int(time.time()),
                                            "title": agent.chat_of(db, cid)["title"]}]
    db.set("RAILWAY_COSTS", costs[-agent.COST_ROWS:])
    agent.set_chat(db, cid, tpl={**saved, "done": True}, pending=[])


def _connect(db, cid):
    """(token, thread record) of the chat."""
    saved = agent.chat_of(db, cid).get("tpl")
    account = agent.accounts(db).get((saved or {}).get("account"))
    if not account:
        raise RailwayError("The account of this chat was removed")
    return account["token"], saved


async def check(db, cid):
    token, saved = _connect(db, cid)
    if saved["done"]:
        agent.add_log(db, cid, "system", "The last answer is already shown.")
        return
    await follow(db, cid, token)


async def decide(db, cid, pending, allow):
    token, saved = _connect(db, cid)
    stream = None
    for item in pending:
        data = (await _call(token, APPROVE, {"threadId": saved["thread"], "toolCallId": item["requestId"],
                                             "runId": item.get("runId"), "approved": allow}))
        stream = data["chatApproveToolCall"]["streamId"]
        saved = {**saved, "answered": saved["answered"] + [item["requestId"]]}
        agent.set_chat(db, cid, tpl=saved)
        agent.add_log(db, cid, "system", ("Approved: " if allow else "Rejected: ") + str(item.get("tool")))
    await follow(db, cid, token, stream)
