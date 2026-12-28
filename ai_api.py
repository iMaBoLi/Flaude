"""Routes for the AI providers of the Claude Code gateway: keys, models and pauses."""
import time

from aiohttp import web

import ai
from api import body, db_of, done, fail, routes
from railway import why


def _provider(db, pid):
    return next((p for p in ai.providers(db) if p["id"] == pid), None)


@routes.get("/api/ais")
async def ais(request):
    db = db_of(request)
    state, now, rows = db.get("AI_STATE", {}), time.time(), []
    today = ai.today()
    fresh_usage = db.get("AI_USAGE", {}).get(today, {})
    for p in ai.providers(db):
        cfg, used = ai.config(db, p["id"]), state.get(p["id"], {})
        keys = [{"id": k["id"], "tail": k["key"][-4:], "label": k.get("label", ""),
                 "requests": k.get("requests", 0), "tokens": k.get("tokens", 0),
                 "blocked_until": k["blocked_until"], "error": k["error"]} for k in ai.keys(db, p["id"])]
        fresh = fresh_usage.get(p["id"], {})
        rows.append({"id": p["id"], "name": p["name"], "url": p["url"], "custom": p["id"].startswith("custom-"),
                     "enabled": cfg["enabled"], "model": cfg["model"] or p["model"], "keys": keys,
                     "ready": sum(k["blocked_until"] <= now for k in keys),
                     "requests": fresh.get("requests", 0), "tokens": fresh.get("tokens", 0),
                     "remaining": used.get("remaining", {}) if used.get("day") == today else {}})
    return web.json_response({"providers": rows})


@routes.post("/api/ai")
async def change_ai(request):
    db, data = db_of(request), await body(request)
    p = _provider(db, data.get("id"))
    if not p:
        return fail("No such provider")
    pid = p["id"]
    if data.get("delete") is True and pid.startswith("custom-"):
        db.set("AI_CUSTOM", [c for c in db.get("AI_CUSTOM", []) if c["id"] != pid])
        ai.set_keys(db, pid, [])
        return done("Removed.")
    if "enabled" in data:
        ai.set_config(db, pid, enabled=data["enabled"] is True)
    if "model" in data:
        ai.set_config(db, pid, model=str(data["model"]).strip()[:150])
        ai.unblock(db, pid)
    if data.get("add"):
        label = " ".join(str(data.get("label", "")).split())[:60]
        return done(f"Added {ai.add_keys(db, pid, str(data['add']), label)} key(s).")
    if data.get("remove"):
        ai.set_keys(db, pid, [k for k in ai.keys(db, pid) if k["id"] != data["remove"]])
    if data.get("unblock") is True:
        ai.unblock(db, pid)
    return done("Saved.")


@routes.get("/api/ai-models")
async def ai_models(request):
    db = db_of(request)
    p = _provider(db, request.query.get("id"))
    if not p:
        return fail("No such provider")
    try:
        return web.json_response({"models": await ai.list_models(db, p)})
    except Exception as exc:
        return fail(f"Could not list the models: {why(exc)}")
