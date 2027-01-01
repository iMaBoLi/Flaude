"""HTTP API: users, conversations and accounts."""
import asyncio
import hashlib
import logging
import re
import time
from pathlib import Path

from aiohttp import web

import agent
import box
import railway
import render
import users
from railway import RailwayError, gql, why

log = logging.getLogger("flaude")
STATIC = Path(__file__).with_name("static")
COOKIE = "rw_session"
NAME_RULE = r"[A-Za-z][A-Za-z0-9_-]{0,31}"  # names made from the email
# Railway takes up to 4 images, and a request to it must stay under 1 MB.
IMAGE_TYPES = ("image/png", "image/jpeg", "image/gif", "image/webp")
MAX_IMAGES, MAX_IMAGE_CHARS, MAX_TEXT_CHARS = 4, 700_000, 60_000
routes = web.RouteTableDef()
MAX_FAILURES, LOCK_SECONDS = 5, 15 * 60
_FAILED = {}  # (site, username) -> times of the latest wrong passwords


def fail(message, status=400):
    return web.json_response({"error": message}, status=status)


def done(note="", **extra):
    return web.json_response({"note": note, **extra})


PUBLIC = ("/api/signin", "/api/signup", "/api/signout")


@web.middleware
async def guard(request, handler):
    if request.path.startswith("/api/"):
        # A custom header cannot be sent cross-site without a CORS preflight.
        if request.method != "GET" and request.headers.get("X-Requested-With") != "railway-web":
            return fail("Bad request", 403)
        if request.path not in PUBLIC:
            base = request.app["db"]
            user = users.from_session(base, request.cookies.get(COOKIE, ""))
            if not user:
                return fail("Sign in first", 401)
            request["user"], request["db"] = user, users.UserStore(base, user["id"])
    try:
        response = await handler(request)
        if request.path.startswith("/api/"):
            response.enable_compression()
        else:
            # Without this a browser mixes cached files of an older version with new ones.
            response.headers["Cache-Control"] = "no-cache"
        return response
    except web.HTTPException:
        raise
    except RailwayError as exc:
        return fail(why(exc))
    except Exception as exc:
        log.warning("%s failed: %s", request.path, why(exc))
        return fail(why(exc), 500)


async def body(request):
    data = await request.json()
    if not isinstance(data, dict):
        raise web.HTTPBadRequest()
    return data


def db_of(request):
    """The signed-in user's own data."""
    return request["db"]


def _page():
    """index.html with a content hash on each asset, so an update is never read from an old cache."""
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    for name in ("app.js", "themes.js", "style.css", "ui.js", "features.js", "fx.js", "palette.js", "studio.js"):
        version = hashlib.sha256((STATIC / name).read_bytes()).hexdigest()[:10]
        page = page.replace(f"/static/{name}", f"/static/{name}?v={version}")
    return page


@routes.get("/")
async def index(request):
    return web.Response(text=_page(), content_type="text/html")


@routes.get("/health")
async def health(request):
    return web.Response(text="ok")


# ---------------------------------------------------------------- site users

PREF_KEYS = ("theme", "accent", "look", "folded", "progress", "pins", "prompts")


def _secure(request):
    return request.headers.get("X-Forwarded-Proto", request.scheme).startswith("https")


def _signed_in(request, user, note=""):
    response = done(note)
    response.set_cookie(COOKIE, users.session(request.app["db"], user), max_age=users.SESSION_SECONDS,
                        httponly=True, samesite="Strict", secure=_secure(request))
    return response


async def _denied(message):
    await asyncio.sleep(1)  # slows down password guessing; the caller holds the lock
    return fail(message, 401)


@routes.post("/api/signup")
async def signup(request):
    db, data = request.app["db"], await body(request)
    name, password = str(data.get("username", "")).strip(), str(data.get("password", ""))[:200]
    async with request.app["signin_lock"]:
        try:
            user = await users.create(db, name, password)
        except ValueError as exc:
            return fail(str(exc))
    return _signed_in(request, user)


@routes.post("/api/signin")
async def signin(request):
    data = await body(request)
    name, password = str(data.get("username", "")).strip(), str(data.get("password", ""))[:200]
    key = (id(request.app), name.casefold()[:64])
    async with request.app["signin_lock"]:
        now = time.time()
        failed = [t for t in _FAILED.get(key, []) if now - t < LOCK_SECONDS]
        if len(failed) >= MAX_FAILURES:
            return fail("Too many wrong passwords. Try again in 15 minutes.", 429)
        user = await users.check(request.app["db"], name, password)
        if not user:
            if len(_FAILED) > 10_000:  # made-up names must not fill the memory
                _FAILED.clear()
            _FAILED[key] = failed + [now]
            return await _denied("Wrong username or password")
        _FAILED.pop(key, None)
    return _signed_in(request, user)


@routes.post("/api/signout")
async def signout(request):
    response = done()
    response.del_cookie(COOKIE)
    return response


@routes.get("/api/me")
async def me(request):
    db, user = db_of(request), request["user"]
    return web.json_response({
        "username": user["name"], "created": user["created"], "prefs": db.get("PREFS", {}),
        "counts": {"accounts": len(agent.accounts(db)), "chats": len(agent.chats(db))}})


@routes.post("/api/prefs")
async def save_prefs(request):
    data = await body(request)
    db_of(request).set("PREFS", {k: data[k][:2000] for k in PREF_KEYS if isinstance(data.get(k), str)})
    return done()


@routes.post("/api/password")
async def change_password(request):
    db, data = request.app["db"], await body(request)
    async with request.app["signin_lock"]:
        if not await users.check(db, request["user"]["name"], str(data.get("old", ""))[:200]):
            await asyncio.sleep(1)
            return fail("The current password is wrong")
        try:
            await users.set_password(db, request["user"]["id"], str(data.get("new", ""))[:200])
        except ValueError as exc:
            return fail(str(exc))
    return _signed_in(request, users.find(db, request["user"]["id"]), "Password changed.")


# ---------------------------------------------------------------- conversations

def _cid(value):
    return int(value) if str(value).isdigit() else None


def _chat_or_404(db, value):
    chat = agent.chat_of(db, _cid(value))
    if not chat:
        raise web.HTTPNotFound(text='{"error": "No such conversation"}', content_type="application/json")
    return chat


def _idle(db, value):
    chat = _chat_or_404(db, value)
    if chat["id"] in agent.LIVE:
        raise web.HTTPConflict(text='{"error": "Wait for the current answer, or stop it"}',
                               content_type="application/json")
    return chat


def _holder(db, name, cid):
    other = agent.holder(db, name, cid)
    return (other["title"] or "New chat") if other else ""


@routes.get("/api/state")
async def state(request):
    db = db_of(request)
    chat = agent.chat_of(db, _cid(request.query.get("chat")))
    current = None
    if chat:
        cid = chat["id"]
        current = {
            "id": cid, "title": chat["title"], "account": chat["account"], "pin": chat.get("pin"),
            "project": chat["project"], "env": chat["env"], "pending": bool(chat["pending"]),
            "has_task": bool(chat["task_id"] or chat.get("box")), "choose": chat.get("choose"), "live": agent.LIVE.get(cid),
            "messages": [{"role": r["role"], "ts": r["ts"], "text": r["text"],
                          "html": render.markup(r["text"]), "meta": r.get("meta")} for r in agent.history(db, cid)]}
    return web.json_response({
        "chats": [{"id": c["id"], "title": c["title"], "account": c["account"], "busy": c["id"] in agent.LIVE,
                   "created": c["created"], "has_task": bool(c["task_id"] or c.get("box")),
                   "archived": bool(c.get("archived"))}
                  for c in agent.chats(db)],
        "accounts": [{"name": name, "limited": bool(a.get("limited")),
                      "busy": _holder(db, name, chat and chat["id"])}
                     for name, a in agent.accounts(db).items()],
        "current": current,
        "settings": agent.settings(db, chat and chat["id"]),
    })


def _files(rows):
    """Split uploaded files into (name, content) texts and image attachments."""
    texts, images = [], []
    for row in rows if isinstance(rows, list) else []:
        name = " ".join(str(row.get("name") or "file").split())[:100]
        if "text" in row:
            texts.append((name, str(row["text"])))
        elif row.get("type") in IMAGE_TYPES and re.fullmatch(r"[A-Za-z0-9+/]+=*", str(row.get("data") or "")):
            images.append({"filename": name, "mediaType": row["type"], "data": row["data"]})
        else:
            raise RailwayError(f"This file cannot be sent: {name}")
    if len(images) > MAX_IMAGES:
        raise RailwayError(f"Send at most {MAX_IMAGES} images")
    if sum(len(i["data"]) for i in images) > MAX_IMAGE_CHARS:
        raise RailwayError("The images are too large")
    if sum(len(content) for _, content in texts) > MAX_TEXT_CHARS:
        raise RailwayError(f"Text files may have {MAX_TEXT_CHARS} characters in total")
    return texts, images


@routes.post("/api/ask")
async def ask(request):
    db, data = db_of(request), await body(request)
    prompt = str(data.get("text", "")).strip()
    context = str(data.get("quote") or "")[:6000] or None
    if not prompt and context:
        prompt, context = context, None
    texts, images = _files(data.get("files"))
    if not prompt and (texts or images):
        prompt = "See the attached files."
    if not prompt:
        return fail("Write a message")
    rows = agent.accounts(db)
    if not rows:
        return fail("Add a Railway account on the Accounts page first")
    # Checked before a chat is created, so a refused message stays in the box.
    old = agent.chat_of(db, _cid(data.get("chat"))) or {}
    pin = data.get("account") or old.get("pin") or old.get("account")
    if pin not in rows:
        return fail("Choose an account for this chat")
    agent.require_free(db, pin, old.get("id"))
    sent = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    sent = {k: v for k, v in sent.items() if k not in agent.SHARED}  # saved when they are changed
    if data.get("chat"):
        chat = _idle(db, data["chat"])
        # The saved text is only written by its Save button.
        agent.save_settings(db, {k: v for k, v in sent.items() if k != "note"}, chat["id"])
    else:
        prefs = agent.save_settings(db, sent)
        chat = agent.new_chat(db)
        agent.set_chat(db, chat["id"], prefs=prefs)
        db.set("RAILWAY_DRAFT", None)
    agent.set_chat(db, chat["id"], pin=pin)
    agent.ask(db, chat["id"], prompt, context, texts, images)
    return done(chat=chat["id"])


@routes.post("/api/continue")
async def continue_chat(request):
    db = db_of(request)
    previous = _chat_or_404(db, (await body(request)).get("chat"))
    parent = previous["id"] if agent.history(db, previous["id"]) else previous.get("parent")
    chat = agent.new_chat(db, parent)
    return done("New conversation that remembers the previous one.", chat=chat["id"])


@routes.post("/api/choose")
async def choose(request):
    db, data = db_of(request), await body(request)
    agent.proceed(db, _idle(db, data.get("chat"))["id"], data.get("account"))
    return done()


@routes.post("/api/decide")
async def decide(request):
    db, data = db_of(request), await body(request)
    agent.decide(db, _idle(db, data.get("chat"))["id"], data.get("allow") is True)
    return done()


@routes.post("/api/stop")
async def stop(request):
    db = db_of(request)
    await agent.stop(db, _chat_or_404(db, (await body(request)).get("chat"))["id"])
    return done("Stop requested.")


@routes.post("/api/last")
async def last(request):
    db = db_of(request)
    agent.check(db, _idle(db, (await body(request)).get("chat"))["id"])
    return done()


@routes.post("/api/rename")
async def rename(request):
    db, data = db_of(request), await body(request)
    chat = _chat_or_404(db, data.get("chat"))
    title = " ".join(str(data.get("title", "")).split())[:80]
    if not title:
        return fail("Write a title")
    agent.set_chat(db, chat["id"], title=title)
    return done("Renamed.")


@routes.post("/api/archive")
async def archive(request):
    db, data = db_of(request), await body(request)
    chat = _chat_or_404(db, data.get("chat"))
    archived = data.get("archived") is True
    agent.set_chat(db, chat["id"], archived=archived)
    return done("Archived." if archived else "Back in the list.")


@routes.post("/api/delete-chat")
async def delete_chat(request):
    db = db_of(request)
    chat = _idle(db, (await body(request)).get("chat"))
    rows = [c for c in agent.chats(db) if c["id"] != chat["id"]]
    for other in rows:  # keep the memory chain intact around the removed link
        if other.get("parent") == chat["id"]:
            other["parent"] = chat.get("parent")
    db.set("RAILWAY_CHATS", rows)
    db.set(f"RAILWAY_LOG_{chat['id']}", [])
    db.set(f"RAILWAY_REQUEST_{chat['id']}", None)
    return done("Deleted.")


@routes.get("/api/search")
async def search(request):
    db = db_of(request)
    query = request.query.get("q", "").strip().casefold()
    hits = []
    for chat in reversed(agent.chats(db)) if query else []:
        for row in agent.history(db, chat["id"]):
            at = row["text"].casefold().find(query)
            if at >= 0:
                hits.append({"id": chat["id"], "title": chat["title"],
                             "snippet": row["text"][max(at - 40, 0):at + 80]})
                break
    return web.json_response({"hits": hits})


def _download(name, text, content_type):
    return web.Response(text=text, content_type=content_type,
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})


@routes.get("/api/export")
async def export(request):
    db = db_of(request)
    kind = request.query.get("format")
    chats = agent.chats(db)
    if not request.query.get("all"):
        chats = [_chat_or_404(db, request.query.get("chat"))]
    pairs = [(c, agent.history(db, c["id"])) for c in chats]
    pairs = [pair for pair in pairs if pair[1]]
    if not pairs:
        return web.Response(text="There is no history to export.", status=404)
    if kind == "md":
        parts = []
        for chat, rows in pairs:
            parts.append(f"# {chat['title'] or 'Conversation'}")
            parts += [f"## {agent.WHO.get(r['role'], 'System')} "
                      f"({time.strftime('%Y-%m-%d %H:%M', time.gmtime(r['ts']))} UTC)\n\n{r['text']}"
                      for r in rows]
        return _download("conversation.md", "\n\n".join(parts) + "\n", "text/markdown")
    return _download(f"flaude-chat-{int(time.time())}.html", render.page("Flaude", pairs), "text/html")


# ---------------------------------------------------------------- models and cost

@routes.get("/api/models")
async def models(request):
    """The models of the chosen account. Never creates a project."""
    db = db_of(request)
    rows = agent.accounts(db)
    name = request.query.get("account")
    empty = {"models": [], "defaultModel": "", "defaultReasoningEffort": "", "error": ""}
    if name not in rows:
        return web.json_response({**empty, "error": "Choose an account to see its models." if rows else ""})
    account = rows[name]
    try:
        if request.query.get("engine") == "opencode":
            return web.json_response(await box.models(account["token"]))
        target = (account.get("project_id"), account.get("env_id"))
        if not all(target):
            found = await railway.projects(account["token"])
            if not found:
                return web.json_response({**empty, "error": "Models appear after the first message."})
            target = (found[0]["id"], found[0]["envs"][0]["id"])
        return web.json_response({**empty, **await railway.models(account["token"], *target)})
    except Exception as exc:
        return web.json_response({**empty, "error": why(exc)})


@routes.post("/api/box")
async def change_box(request):
    """Set up OpenCode in an account, or give it a provider key."""
    db, data = db_of(request), await body(request)
    account = agent.accounts(db).get(data.get("account"))
    if not account:
        return fail("Choose an account first")
    if data.get("provider"):
        key = str(data.get("key", "")).strip()[:500]
        if not key:
            return fail("Paste the key")
        await box.add_key(account["token"], data["provider"], key)
        return done("Key added. Its models are now in the list.")
    state, _ = await box.find(account["token"], create=True)
    return done("OpenCode is ready." if state == "ready" else "Setting up OpenCode. It takes a few minutes.",
                state=state)


@routes.post("/api/settings")
async def change_settings(request):
    db, data = db_of(request), await body(request)
    cid = _chat_or_404(db, data["chat"])["id"] if data.get("chat") else None
    if cid and "pin" in data:
        agent.set_chat(db, cid, pin=data["pin"] if data["pin"] in agent.accounts(db) else None)
    return done(settings=agent.save_settings(db, data, cid))


@routes.get("/api/costs")
async def costs(request):
    """What the finished requests of the last 7 or 30 days cost, by day (UTC) and by account."""
    today = int(time.time()) // 86400
    span = 7 if request.query.get("days") == "7" else 30
    days = {day: 0 for day in range(today - span + 1, today + 1)}
    accounts, requests, unknown, recent = {}, 0, 0, []
    for row in db_of(request).get("RAILWAY_COSTS", []):
        day = row.get("ts", 0) // 86400
        if day not in days:
            continue
        cents = row.get("cents") or 0
        days[day] += cents
        requests += 1
        unknown += row.get("cents") is None
        found = accounts.setdefault(row["account"], {"account": row["account"], "cents": 0, "requests": 0})
        found["cents"] += cents
        found["requests"] += 1
        recent.append({"ts": row["ts"], "title": row.get("title") or "New chat", "account": row["account"],
                       "cents": row.get("cents")})
    return web.json_response({
        "recent": recent[::-1][:100],
        "cents": sum(days.values()), "requests": requests, "unknown": unknown,
        "days": [{"day": time.strftime("%Y-%m-%d", time.gmtime(d * 86400)), "cents": c} for d, c in days.items()],
        "accounts": sorted(accounts.values(), key=lambda a: -a["cents"])})


# ---------------------------------------------------------------- accounts dashboard

@routes.get("/api/accounts")
async def accounts_list(request):
    db = db_of(request)
    fresh = bool(request.query.get("fresh"))
    rows = agent.accounts(db)

    async def one(name, account):
        row = {"name": name, "email": account.get("email"), "project": account.get("project"),
               "env": account.get("env"),
               "label": account.get("label", ""), "note": account.get("note", ""),
               "limited": bool(account.get("limited")), "last_error": account.get("last_error", ""),
               "full_name": account.get("full_name"), "added": account.get("added"),
               "last_used": account.get("last_used"), "requests": account.get("requests", 0),
               "chats": sum(c["account"] == name for c in agent.chats(db)), "exhausted": False,
               "running": sum(c["account"] == name and c["id"] in agent.LIVE for c in agent.chats(db)),
               "workspaces": [], "error": ""}
        try:
            row["workspaces"] = await railway.usage(account["token"], fresh)
        except Exception as exc:
            row["error"] = why(exc)
        row["exhausted"] = agent.exhausted(account)
        return row

    found = await asyncio.gather(*(one(n, a) for n, a in rows.items()))
    return web.json_response({"accounts": found})


def _save_account(db, token, me):
    """Add or update the account of this email. Returns its name."""
    rows = agent.accounts(db)
    name = next((n for n, a in rows.items() if a.get("email") == me["email"]), None)
    if not name:  # named after the email
        base = re.sub(r"[^A-Za-z0-9_-]", "", me["email"].split("@")[0])[:28]
        base = base if re.fullmatch(NAME_RULE, base) else "account"
        name, number = base, 2
        while name in rows:
            name, number = f"{base}{number}", number + 1
    rows[name] = {**rows.get(name, {}), "token": token, "email": me["email"],
                  "full_name": me.get("name"), "added": rows.get(name, {}).get("added") or int(time.time()),
                  "limited": False, "last_error": ""}
    db.set("RAILWAY_ACCOUNTS", rows)
    return name


@routes.post("/api/accounts")
async def add_account(request):
    db, data = db_of(request), await body(request)
    token = str(data.get("token", "")).strip()
    if not token or token.startswith("oauth:"):
        return fail("Enter a token")
    try:
        me = (await gql(token, railway.ME))["me"]
    except Exception as exc:
        return fail(f"Login failed: {why(exc)}. Use an account token (no workspace selected) "
                    "from railway.com/account/tokens")
    name = _save_account(db, token, me)
    return done(f"Added {name} ({me['email']}).")


@routes.post("/api/account")
async def change_account(request):
    db, data = db_of(request), await body(request)
    rows = agent.accounts(db)
    name = data.get("name")
    if name not in rows:
        return fail("No such account")
    if data.get("delete") is True:
        del rows[name]
        db.set("RAILWAY_ACCOUNTS", rows)
        return done(f"Removed {name}. Its chat history is kept.")
    for key, size in (("label", 40), ("note", 300)):
        if key in data:
            rows[name][key] = str(data[key]).strip()[:size]
    if data.get("move") in (-1, 0, 1):  # the order of the lists; 0 puts it first
        names = list(rows)
        at = names.index(name)
        to = min(max(at + data["move"], 0), len(names) - 1) if data["move"] else 0
        names.insert(to, names.pop(at))
        rows = {n: rows[n] for n in names}
    if data.get("unblock") is True:
        rows[name].update(limited=False, last_error="")
    db.set("RAILWAY_ACCOUNTS", rows)
    return done("Saved.")
