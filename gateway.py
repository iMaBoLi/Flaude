"""Claude Code gateway: an Anthropic-compatible /v1 API over the signed-in user's AI keys.

A gateway key belongs to one site user and reaches only that user's AI keys.
It gives no access to the site itself or to any Railway account.
"""
import asyncio
import hashlib
import json
import logging
import re
import secrets
import time

import aiohttp
from aiohttp import web

import ai
import translate
import users
from api import body, db_of, done, fail, routes
from railway import why

log = logging.getLogger("webrailway")
MAX_BODY = 32 * 1024 * 1024
MAX_KEYS = 20
PING_SECONDS = 15
LOG_ROWS = 100
STAT_DAYS = 30
CONTEXT = re.compile(r"context.{0,20}(length|window)|maximum context|prompt is too long|too many tokens|"
                     r"reduce the length|request too large", re.I)
BILLING = re.compile(r"credit balance|insufficient|quota|billing", re.I)


class Refused(Exception):
    def __init__(self, status, kind, message, retry=None):
        super().__init__(message)
        self.status, self.kind, self.retry = status, kind, retry

    def response(self):
        return web.json_response({"type": "error", "error": {"type": self.kind, "message": str(self)}},
                                 status=self.status,
                                 headers={"Retry-After": str(self.retry)} if self.retry else None)


# ---------------------------------------------------------------- keys and settings

def _digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


def _keys(base):
    return base.get("GATEWAY_KEYS", {})


def settings(db):
    empty = {"pid": "auto", "model": ""}
    found = db.get("GATEWAY", {})
    return {"main": {**empty, **found.get("main", {})}, "small": {"pid": "", "model": "", **found.get("small", {})},
            "fallback": found.get("fallback", True)}


def authorize(request):
    """The store of the user who owns the key of this request."""
    key = request.headers.get("x-api-key", "")
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        key = auth[7:]
    base, digest = request.app["db"], _digest(key.strip())
    rows = _keys(base)
    row = rows.get(digest)
    if not row or not users.find(base, row["uid"]):
        raise Refused(401, "authentication_error", "Invalid gateway key. Create one on the Claude Code page.")
    if time.time() - row.get("used", 0) > 60:
        rows[digest]["used"] = int(time.time())
        base.set("GATEWAY_KEYS", rows)
    request["gateway_key"] = row["id"]
    return users.UserStore(base, row["uid"])


# ---------------------------------------------------------------- routing

def _split(db, model):
    """"provider" or "provider/model" as (provider id, model); None for any other name."""
    pid, _, rest = model.partition("/")
    if any(p["id"] == pid for p in ai.providers(db)):
        return pid, rest
    return None


def plan(db, requested):
    """[(provider id or None for every provider, model or "")] in the order to try."""
    if requested.endswith("[1m]"):
        requested = requested[:-4]
    named = _split(db, requested)
    if named:
        return [named]
    chosen = settings(db)
    route = chosen["small"] if "haiku" in requested and chosen["small"]["pid"] else chosen["main"]
    if route["pid"] == "auto" or not route["pid"]:
        return [(None, "")]
    steps = [(route["pid"], route["model"])]
    return steps + [(None, "")] if chosen["fallback"] else steps


def candidates(db, requested):
    """Every (provider, key, model) to try; model is "" for the provider's own default."""
    seen = set()
    for pid, model in plan(db, requested):
        rows = list(ai.slots(db, pid))
        if pid is None and requested.startswith("claude"):
            rows.sort(key=lambda row: row[0]["id"] != "anthropic")  # real Claude first
        for provider, key in rows:
            slot = (provider["id"], key["id"])
            if slot not in seen:
                seen.add(slot)
                yield provider, key, model


def _pause(status, text, retry_after):
    """Seconds to pause a key, or 0 when the request was at fault and the key is fine."""
    if status in (400, 404, 405, 413, 415, 422) and not BILLING.search(text):
        return 0
    if status == 403:
        return 600
    return ai._pause(status, text, retry_after)


class Upstream:
    """An accepted upstream response, ready to be read."""

    def __init__(self, session, response, provider, key, model, first=b""):
        self.session, self.response, self.first = session, response, first
        self.provider, self.key, self.model = provider, key, model

    async def close(self):
        self.response.close()
        await self.session.close()


async def _post(url, headers, payload):
    session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, sock_connect=30, sock_read=300),
                                    headers={"User-Agent": "WebRailway", **headers})
    try:
        return session, await session.post(url, json=payload)
    except BaseException:
        await session.close()
        raise


def _stream_error(chunk):
    """The message of an error sent with status 200 as the first event of a stream."""
    match = re.search(rb"^data:\s*(\{.*\})\s*$", chunk, re.M)
    try:
        data = json.loads(match.group(1)) if match else {}
    except ValueError:
        return None
    return json.dumps(data["error"])[:300] if data.get("error") else None


async def _try(provider, key, model, url, data, client_headers):
    """(upstream, None) or (None, (status, message, retry_after))."""
    native = provider["id"] == "anthropic"
    headers = {"Authorization": f"Bearer {key['key']}"}
    if native:
        headers = {"x-api-key": key["key"], "anthropic-version": "2023-06-01"}
        if client_headers.get("anthropic-beta"):
            headers["anthropic-beta"] = client_headers["anthropic-beta"]
        payload = {**data, "model": model}
    else:
        payload = translate.to_openai(data, model, provider["id"])
        if data.get("stream"):
            payload.update(stream=True, stream_options={"include_usage": True})
    for _ in range(3):
        session = None
        try:
            session, response = await _post(url, headers, payload)
            if response.status < 400:
                first = await response.content.readany() if data.get("stream") else b""
                error = _stream_error(first) if first else None
                if not error:
                    return Upstream(session, response, provider, key, model, first), None
                status, text = 502, error
            else:
                status, text = response.status, (await response.text())[:600]
            retry_after = response.headers.get("Retry-After")
            response.close()
            await session.close()
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            if session:
                await session.close()
            return None, (0, why(exc), None)
        # Some services refuse optional fields: drop the one they name and ask again.
        dropped = [name for name in ("stream_options", "max_tokens", "max_completion_tokens", "temperature",
                                     "top_p", "parallel_tool_calls")
                   if status in (400, 422) and not native and name in payload and name in text]
        if not dropped or CONTEXT.search(text):
            break
        for name in dropped:
            del payload[name]
    return None, (status, text, retry_after)


async def connect(db, data, client_headers, count=False):
    """The first key that accepts the request. Keys that fail are paused like in the site's chats."""
    requested = str(data.get("model", ""))
    soonest, errors, bad, too_long = None, [], 0, None
    for provider, key, chosen in candidates(db, requested):
        pid, native = provider["id"], provider["id"] == "anthropic"
        if count and not native:
            continue  # anyone else would answer it as a real request
        until, error = key.get("blocked_until", 0), key.get("error", "")
        if until > time.time():
            soonest = min(soonest or until, until)
            errors.append(f"{provider['name']}: {error}")
            continue
        try:
            if native:
                model = chosen or (requested if requested.startswith("claude") else await ai.model_of(db, provider))
                options = [(model, provider["base"] + "/messages" + ("/count_tokens" if count else ""))]
            else:
                model = chosen or await ai.model_of(db, provider)
                options = [(model, provider["base"] + "/chat/completions")]
        except Exception as exc:
            errors.append(f"{provider['name']}: {why(exc)}")
            continue
        pause = 0
        for model, url in options:
            upstream, failed = await _try(provider, key, model, url, data, client_headers)
            if upstream:
                return upstream
            status, text, retry_after = failed
            errors.append(f"{provider['name']} {model}: HTTP {status} {text[:250]}")
            if CONTEXT.search(text) and status in (400, 413, 422):
                too_long = text[:300]
            seconds = _pause(status, text, retry_after)
            bad += not seconds
            pause = max(pause, seconds)
        if pause:
            ai.block(db, provider, key, pause, errors[-1])
            soonest = min(soonest or time.time() + pause, time.time() + pause)
    detail = " | ".join(errors[-3:])[:900]
    if too_long:
        raise Refused(400, "invalid_request_error", f"prompt is too long: {too_long}")
    if soonest:
        wait = max(1, min(60, int(soonest - time.time()) + 1))
        raise Refused(429, "rate_limit_error", f"Every key is paused or rate limited. {detail}", wait)
    if bad:
        raise Refused(400, "invalid_request_error", f"The provider refused the request. {detail}")
    if errors:
        raise Refused(502, "api_error", detail)
    raise Refused(400, "invalid_request_error",
                  "No provider can be used. Add an AI key under Providers on the Claude Code page.")


# ---------------------------------------------------------------- answering

def _record(db, request, requested, started, upstream=None, usage=None, error=""):
    """One finished request: the recent list, the daily totals and the provider's own counters."""
    usage = usage or {}
    used = [int(usage.get(k) or 0) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                             "cache_creation_input_tokens")]
    provider = upstream.provider["name"] if upstream else ""
    model = upstream.model if upstream else requested[:80]
    seconds = round(time.time() - started, 1)
    if upstream and not error:
        ai._count(db, upstream.provider, upstream.key, {"total_tokens": sum(used)}, upstream.response.headers)
    rows = db.get("GATEWAY_LOG", [])
    rows.append({"ts": int(time.time()), "asked": requested[:80], "provider": provider, "model": model,
                 "input": used[0], "output": used[1], "cache": used[2] + used[3], "seconds": seconds,
                 "error": error[:300]})
    db.set("GATEWAY_LOG", rows[-LOG_ROWS:])
    stats = db.get("GATEWAY_STATS", {})
    day = stats.setdefault(ai.today(), {"models": {}, "keys": {}})
    # [requests, errors, input, output, cache, seconds]
    add = [1, int(bool(error)), used[0], used[1], used[2] + used[3], seconds]
    for group, name in (("models", f"{provider or 'No provider'} · {model}"), ("keys", request["gateway_key"])):
        day[group][name] = [a + b for a, b in zip(day[group].get(name, [0] * len(add)), add)]
    db.set("GATEWAY_STATS", {d: stats[d] for d in sorted(stats)[-STAT_DAYS:]})


async def _chunks(upstream):
    """The upstream body piece by piece; None while it stays silent."""
    if upstream.first:
        yield upstream.first
    task = None
    try:
        while True:
            task = task or asyncio.ensure_future(upstream.response.content.readany())
            finished, _ = await asyncio.wait({task}, timeout=PING_SECONDS)
            if not finished:
                yield None
                continue
            chunk, task = task.result(), None
            if not chunk:
                return
            yield chunk
    finally:
        if task:
            task.cancel()


async def _lines(upstream):
    rest = b""
    async for chunk in _chunks(upstream):
        if chunk is None:
            yield None
            continue
        *lines, rest = (rest + chunk).split(b"\n")
        for line in lines:
            yield line.rstrip(b"\r")
    if rest:
        yield rest


async def _relay(upstream, response, usage):
    """A real Anthropic stream goes on unchanged; only its usage is read."""
    async for line in _lines(upstream):
        if line is None:
            continue  # Anthropic sends its own pings
        await response.write(line + b"\n")
        if line.startswith(b"data:") and b'"usage"' in line:
            try:
                data = json.loads(line[5:])
            except ValueError:
                continue
            found = data.get("usage") or (data.get("message") or {}).get("usage") or {}
            usage.update({k: v for k, v in found.items() if k.endswith("_tokens") and isinstance(v, int) and v})


async def _translate(upstream, response, answer):
    await response.write(answer.start())
    complete = False
    if "json" in upstream.response.headers.get("Content-Type", ""):  # asked for a stream, got one answer
        raw = upstream.first + await upstream.response.content.read()
        for event in answer.add(json.loads(raw)):
            await response.write(event)
        complete = True
    else:
        async for line in _lines(upstream):
            if line is None:
                await response.write(translate.sse("ping", {}))
                continue
            if not line.startswith(b"data:"):
                continue
            text = line[5:].strip()
            if text == b"[DONE]":
                complete = True
                break
            try:
                data = json.loads(text)
            except ValueError:
                continue
            if data.get("error"):
                raise aiohttp.ClientError(json.dumps(data["error"])[:300])
            for event in answer.add(data):
                await response.write(event)
    if not (complete or answer.finish):
        raise aiohttp.ClientError("The provider closed the stream early")
    for event in answer.end():
        await response.write(event)


async def reply(request, db, data):
    requested, started = str(data.get("model", "")), time.time()
    try:
        upstream = await connect(db, data, request.headers)
    except Refused as exc:
        _record(db, request, requested, started, error=str(exc))
        raise
    try:
        native = upstream.provider["id"] == "anthropic"
        answer = translate.Answer(requested, translate.estimate(data))
        if not data.get("stream"):
            try:
                result = await upstream.response.json(content_type=None)
                if not native:
                    answer.add(result)
                    if not (answer.text or answer.calls):
                        raise ValueError("empty answer")
                    result = answer.message()
            except (ValueError, TypeError, AttributeError, aiohttp.ClientError, asyncio.TimeoutError) as exc:
                message = f"{upstream.provider['name']} gave no usable answer: {why(exc)}"
                _record(db, request, requested, started, upstream, error=message)
                raise Refused(502, "api_error", message)
            _record(db, request, requested, started, upstream, result.get("usage"))
            return web.json_response(result)
        response = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache",
                                               "X-Accel-Buffering": "no"})
        await response.prepare(request)
        usage = {}
        try:
            if native:
                await _relay(upstream, response, usage)
            else:
                await _translate(upstream, response, answer)
                usage = answer.tokens()
            _record(db, request, requested, started, upstream, usage)
            await response.write_eof()
        except ConnectionResetError:
            pass  # Claude Code went away (Esc)
        except (ValueError, aiohttp.ClientError, asyncio.TimeoutError) as exc:
            log.warning("gateway stream from %s failed: %s", upstream.provider["id"], why(exc))
            _record(db, request, requested, started, upstream, usage, why(exc))
            await response.write(translate.sse("error", {"error": {"type": "overloaded_error", "message": why(exc)}}))
        return response
    finally:
        await upstream.close()


async def _payload(request):
    raw = bytearray()
    async for chunk in request.content.iter_any():
        raw += chunk
        if len(raw) > MAX_BODY:
            raise Refused(413, "request_too_large", "The request is larger than 32 MB")
    try:
        data = json.loads(bytes(raw))
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        raise Refused(400, "invalid_request_error", "Send a JSON object with a messages list")
    return data


async def _guarded(request, work):
    try:
        return await work(authorize(request))
    except Refused as exc:
        return exc.response()
    except ConnectionResetError:
        raise
    except Exception as exc:
        log.warning("gateway %s failed: %s", request.path, why(exc))
        return Refused(500, "api_error", why(exc)).response()


@routes.post("/v1/messages")
async def messages(request):
    async def work(db):
        return await reply(request, db, await _payload(request))
    return await _guarded(request, work)


@routes.post("/v1/messages/count_tokens")
async def count_tokens(request):
    async def work(db):
        data = await _payload(request)
        first = next(iter(candidates(db, str(data.get("model", "")))), None)
        if first and first[0]["id"] == "anthropic":
            data.pop("stream", None)
            try:
                upstream = await connect(db, data, request.headers, count=True)
            except Refused:
                pass  # estimate instead
            else:
                try:
                    return web.json_response(await upstream.response.json(content_type=None))
                finally:
                    await upstream.close()
        return web.json_response({"input_tokens": translate.estimate(data)})
    return await _guarded(request, work)


def _usable(db):
    return [p for p in ai.providers(db) if ai.config(db, p["id"])["enabled"] and ai.keys(db, p["id"])]


@routes.get("/v1/models")
async def models(request):
    async def work(db):
        rows = [("auto", "Auto")]
        for p in _usable(db):
            model = ai.config(db, p["id"])["model"] or p["model"]
            rows.append((f"{p['id']}/{model}" if model else p["id"], f"{p['name']} {model}".strip()))
        data = [{"type": "model", "id": mid, "display_name": name, "created_at": "2025-01-01T00:00:00Z"}
                for mid, name in rows]
        return web.json_response({"data": data, "has_more": False, "first_id": data[0]["id"],
                                  "last_id": data[-1]["id"]})
    return await _guarded(request, work)


# ---------------------------------------------------------------- the Claude Code page

@routes.get("/api/gateway")
async def page(request):
    db, base, uid = db_of(request), request.app["db"], request["user"]["id"]
    scheme = request.headers.get("X-Forwarded-Proto", request.scheme).split(",")[0].strip()
    mine = [{k: row.get(k) for k in ("id", "name", "tail", "created", "used", "key")}
            for row in _keys(base).values() if row["uid"] == uid]
    providers = [{"id": p["id"], "name": p["name"], "model": ai.config(db, p["id"])["model"] or p["model"]}
                 for p in _usable(db)]
    return web.json_response({"url": f"{scheme}://{request.host}", "keys": mine, "settings": settings(db),
                              "providers": providers, "log": db.get("GATEWAY_LOG", [])[::-1],
                              "stats": db.get("GATEWAY_STATS", {}), "today": ai.today()})


@routes.post("/api/gateway")
async def change(request):
    db, base, uid, data = db_of(request), request.app["db"], request["user"]["id"], await body(request)
    rows = _keys(base)
    if "create" in data:
        if sum(row["uid"] == uid for row in rows.values()) >= MAX_KEYS:
            return fail(f"At most {MAX_KEYS} keys. Delete one first.")
        key = "wr-" + secrets.token_urlsafe(32)
        rows[_digest(key)] = {"uid": uid, "key": key, "id": secrets.token_hex(4), "tail": key[-4:], "created": int(time.time()),
                              "name": " ".join(str(data["create"]).split())[:60] or "Claude Code", "used": 0}
        base.set("GATEWAY_KEYS", rows)
        return done("Key created.", key=key)
    if data.get("revoke"):
        base.set("GATEWAY_KEYS", {d: r for d, r in rows.items() if (r["uid"], r["id"]) != (uid, data["revoke"])})
        return done("Key deleted.")
    if isinstance(data.get("settings"), dict):
        current = settings(db)
        for name in ("main", "small"):
            route = data["settings"].get(name)
            if isinstance(route, dict):
                current[name] = {"pid": str(route.get("pid", ""))[:80], "model": str(route.get("model", "")).strip()[:150]}
        if "fallback" in data["settings"]:
            current["fallback"] = data["settings"]["fallback"] is True
        db.set("GATEWAY", current)
        return done("Saved.")
    if data.get("test") in ("main", "small"):
        probe = {"model": "claude-haiku-test" if data["test"] == "small" else "claude-test", "max_tokens": 200,
                 "messages": [{"role": "user", "content": "Reply with the word OK."}]}
        try:
            upstream = await connect(db, probe, {})
        except Refused as exc:
            return fail(str(exc))
        try:
            return done(f"Works: {upstream.provider['name']} · {upstream.model}")
        finally:
            await upstream.close()
    return fail("Nothing to do")
