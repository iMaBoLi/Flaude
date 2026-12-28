"""Anthropic-compatible API, so Claude Desktop (third-party inference) can use these chats."""
import asyncio
import hashlib
import hmac
import json
import re
import secrets

from aiohttp import web

import agent
import api
import users

routes = web.RouteTableDef()
DEFAULT_MODEL = "claude-railway-default"  # leaves the choice to Railway
PING_SECONDS = 10
ALLOW = ("allow", "yes", "تایید", "بله")
DENY = ("deny", "no", "رد", "نه")


def api_key(base, user):
    """Derived from the password hash, so changing the password revokes it."""
    sig = hmac.new(base.get("SESSION_SECRET").encode(), f"api.{user['id']}.{user['hash']}".encode(),
                   hashlib.sha256).hexdigest()
    return f"flaude-{user['id']}-{sig}"


def _db(request):
    base = request.app["db"]
    key = request.headers.get("x-api-key") or request.headers.get("Authorization", "").removeprefix("Bearer ")
    part = key.split("-")
    user = users.find(base, int(part[1])) if len(part) == 3 and part[1].isdigit() else None
    if not user or not hmac.compare_digest(key.encode(), api_key(base, user).encode()):
        raise web.HTTPUnauthorized(text=json.dumps(_error("authentication_error", "Wrong API key")),
                                   content_type="application/json")
    return users.UserStore(base, user["id"])


def _error(kind, message):
    return {"type": "error", "error": {"type": kind, "message": message}}


@routes.get("/api/key")
async def show_key(request):
    return web.json_response({"api_key": api_key(request.app["db"], request["user"])})


async def _models(db):
    """The Claude models of the account a new request would use."""
    rows = agent.accounts(db)
    account = rows.get(agent.pick(db, {}) or next(iter(rows), None))
    if not account or not account.get("env_id"):
        return []
    try:
        offer = await api.railway.models(account["token"], account["project_id"], account["env_id"])
    except Exception:
        return []
    return [m for m in offer["models"] if "claude" in m["id"]]


@routes.get("/v1/models")
async def list_models(request):
    found = [{"id": DEFAULT_MODEL, "displayName": "Railway Agent"}] + await _models(_db(request))
    data = [{"type": "model", "id": m["id"], "display_name": m["displayName"],
             "created_at": "2025-01-01T00:00:00Z"} for m in found]
    return web.json_response({"data": data, "has_more": False,
                              "first_id": data[0]["id"], "last_id": data[-1]["id"]})


@routes.post("/v1/messages/count_tokens")
async def count_tokens(request):
    _db(request)
    return web.json_response({"input_tokens": len(await request.text()) // 4})


def _blocks(message):
    content = message.get("content")
    return [{"type": "text", "text": content}] if isinstance(content, str) else content or []


def _text(message):
    """What the person wrote, without the notes the client adds."""
    text = "\n".join(b.get("text", "") for b in _blocks(message) if b.get("type") == "text")
    return re.sub(r"<system-reminder>.*?</system-reminder>", "", text, flags=re.S).strip()


def _images(message):
    found = [b.get("source") or {} for b in _blocks(message) if b.get("type") == "image"]
    return api._files([{"name": f"image{i}", "type": s.get("media_type"), "data": s.get("data")}
                       for i, s in enumerate(found, 1)])[1]


def _hash(texts):
    return hashlib.sha256(json.dumps(texts).encode()).hexdigest()


def _start(db, data):
    """Send the newest message to its chat. Returns (chat id, number of rows before the answer)."""
    messages = data.get("messages") or []
    if not messages or messages[-1].get("role") != "user":
        raise ValueError("The last message must be from the user")
    said = [_text(m) for m in messages if m.get("role") == "user" and _text(m)]
    prompt, images = _text(messages[-1]), _images(messages[-1])
    if not prompt and not images:
        raise ValueError("Write a message")
    if not agent.accounts(db):
        raise ValueError("Add a Railway account on the Accounts page of Flaude first")
    known = db.get("GATEWAY_CHATS", {})
    before = said[:-1] if prompt else said
    chat = agent.chat_of(db, known.get(_hash(before))) if before else None
    if chat and chat["id"] in agent.LIVE:
        raise ValueError("Wait for the current answer")
    if not chat:
        chat = agent.new_chat(db)
        for message in messages[:-1]:
            if _text(message):
                agent.add_log(db, chat["id"], "user" if message["role"] == "user" else "agent", _text(message))
    cid = chat["id"]
    known[_hash(said)] = cid
    db.set("GATEWAY_CHATS", dict(list(known.items())[-500:]))
    model = data.get("model", "")
    agent.save_settings(db, {"model": "" if model == DEFAULT_MODEL else model}, cid)
    start = len(agent.history(db, cid))
    word = prompt.strip(" .!").casefold()
    if agent.chat_of(db, cid)["pending"] and word in ALLOW + DENY:
        agent.decide(db, cid, word in ALLOW)
    else:
        agent.ask(db, cid, prompt or "See the attached files.", images=images)
        start += 1  # the message itself
    return cid, start


def _answer(db, cid, start):
    rows = agent.history(db, cid)[start:]
    text = "\n\n".join(r["text"] for r in rows if r["role"] == "agent")
    if not text:
        text = "\n\n".join(r["text"] for r in rows) or "(no response)"
    if agent.chat_of(db, cid)["pending"]:
        text += "\n\nReply with allow or deny."
    return text


def _message(model, content, stop):
    return {"id": "msg_" + secrets.token_hex(12), "type": "message", "role": "assistant", "model": model,
            "content": content, "stop_reason": stop, "stop_sequence": None,
            "usage": {"input_tokens": 0, "output_tokens": 0}}


def _local(data):
    """An answer for the client's own requests (connection test, chat title), which must cost nothing."""
    messages = data.get("messages") or [{}]
    if (data.get("max_tokens") or 1000) <= 16:
        return "OK"
    system = json.dumps(data.get("system") or "")
    if not data.get("tools") and len(system) < 4000 and re.search(r"\btitle\b", system, re.I):
        return " ".join(_text(messages[-1]).split()[:6]) or "Chat"
    return None


@routes.post("/v1/messages")
async def create_message(request):
    db, data = _db(request), await request.json()
    model = data.get("model") or DEFAULT_MODEL
    cid, start, text = None, 0, _local(data)
    if text is None:
        try:
            cid, start = _start(db, data)
        except Exception as exc:
            return web.json_response(_error("invalid_request_error", str(exc)), status=400)

    if not data.get("stream"):
        while cid in agent.LIVE:
            await asyncio.sleep(1)
        text = _answer(db, cid, start) if cid else text
        return web.json_response(_message(model, [{"type": "text", "text": text}], "end_turn"))

    response = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache"})
    await response.prepare(request)

    async def send(kind, **fields):
        await response.write(f"event: {kind}\ndata: {json.dumps({'type': kind, **fields})}\n\n".encode())

    try:
        await send("message_start", message=_message(model, [], None))
        await send("content_block_start", index=0, content_block={"type": "text", "text": ""})
        async def write(piece):
            await send("content_block_delta", index=0, delta={"type": "text_delta", "text": piece})

        if cid:  # something to read at once: the agent can take minutes
            await write("› Sent to the Railway Agent…\n")
        waited, last = 0, None
        while cid in agent.LIVE:
            events = agent.LIVE[cid]["events"]
            new = events[events.index(last) + 1 if last in events else 0:]
            if new:
                last = new[-1]
                await write("".join(f"› {e['text']}\n" for e in new))
            await asyncio.sleep(1)
            waited += 1
            if not waited % PING_SECONDS:
                await send("ping")
        await write("\n" + _answer(db, cid, start) if cid else text)
        await send("content_block_stop", index=0)
        await send("message_delta", delta={"stop_reason": "end_turn", "stop_sequence": None},
                   usage={"output_tokens": 0})
        await send("message_stop")
    except ConnectionError:  # the person pressed stop
        if cid in agent.LIVE:
            await agent.stop(db, cid)
    return response
