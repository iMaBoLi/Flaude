"""The AI providers behind the Claude Code gateway: the user's own API keys, key pools and pauses."""
import re
import time
import uuid

import aiohttp


def _p(pid, name, base, model="", url=""):
    return {"id": pid, "name": name, "base": base, "model": model, "url": url}


PROVIDERS = [
    _p("openai", "OpenAI", "https://api.openai.com/v1", "",
       url="https://platform.openai.com/api-keys"),
    _p("anthropic", "Anthropic Claude", "https://api.anthropic.com/v1", "",
       url="https://console.anthropic.com/settings/keys"),
    _p("gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "",
       url="https://aistudio.google.com/apikey"),
    _p("xai", "xAI Grok", "https://api.x.ai/v1", "",
       url="https://console.x.ai"),
    _p("deepseek", "DeepSeek", "https://api.deepseek.com/v1", "deepseek-chat",
       url="https://platform.deepseek.com/api_keys"),
    _p("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "",
       url="https://openrouter.ai/keys"),
    _p("groq", "Groq", "https://api.groq.com/openai/v1", "",
       url="https://console.groq.com/keys"),
    _p("cerebras", "Cerebras", "https://api.cerebras.ai/v1", "",
       url="https://cloud.cerebras.ai"),
    _p("mistral", "Mistral", "https://api.mistral.ai/v1", "",
       url="https://console.mistral.ai/api-keys"),
    _p("qwen", "Alibaba Qwen", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "qwen-plus",
       url="https://bailian.console.alibabacloud.com"),
    _p("moonshot", "Moonshot Kimi", "https://api.moonshot.ai/v1", "",
       url="https://platform.moonshot.ai"),
    _p("zai", "Z.ai GLM", "https://api.z.ai/api/paas/v4", "",
       url="https://z.ai"),
    _p("minimax", "MiniMax", "https://api.minimax.io/v1", "",
       url="https://platform.minimax.io"),
    _p("perplexity", "Perplexity", "https://api.perplexity.ai", "sonar",
       url="https://www.perplexity.ai/settings/api"),
    _p("cohere", "Cohere", "https://api.cohere.ai/compatibility/v1", "",
       url="https://dashboard.cohere.com/api-keys"),
    _p("nvidia", "NVIDIA NIM", "https://integrate.api.nvidia.com/v1", "",
       url="https://build.nvidia.com"),
    _p("sambanova", "SambaNova", "https://api.sambanova.ai/v1", "",
       url="https://cloud.sambanova.ai"),
    _p("together", "Together AI", "https://api.together.xyz/v1", "",
       url="https://api.together.ai"),
    _p("fireworks", "Fireworks AI", "https://api.fireworks.ai/inference/v1", "",
       url="https://fireworks.ai"),
    _p("deepinfra", "DeepInfra", "https://api.deepinfra.com/v1/openai", "",
       url="https://deepinfra.com"),
    _p("huggingface", "Hugging Face", "https://router.huggingface.co/v1", "",
       url="https://huggingface.co/settings/tokens"),
    _p("siliconflow", "SiliconFlow", "https://api.siliconflow.com/v1", "",
       url="https://siliconflow.com"),
    _p("novita", "Novita AI", "https://api.novita.ai/v3/openai", "",
       url="https://novita.ai"),
    _p("hyperbolic", "Hyperbolic", "https://api.hyperbolic.xyz/v1", "",
       url="https://app.hyperbolic.ai"),
    _p("nebius", "Nebius", "https://api.studio.nebius.com/v1", "",
       url="https://studio.nebius.com"),
    _p("chutes", "Chutes", "https://llm.chutes.ai/v1", "",
       url="https://chutes.ai"),
    _p("scaleway", "Scaleway", "https://api.scaleway.ai/v1", "",
       url="https://console.scaleway.com"),
    _p("ai21", "AI21", "https://api.ai21.com/studio/v1", "jamba-large",
       url="https://studio.ai21.com"),
    _p("upstage", "Upstage Solar", "https://api.upstage.ai/v1", "solar-pro2",
       url="https://console.upstage.ai"),
    _p("vercel", "Vercel AI Gateway", "https://ai-gateway.vercel.sh/v1", "",
       url="https://vercel.com/ai-gateway"),
    _p("aimlapi", "AI/ML API", "https://api.aimlapi.com/v1", "",
       url="https://aimlapi.com"),
    _p("venice", "Venice", "https://api.venice.ai/api/v1", "",
       url="https://venice.ai"),
]
PREFERRED = ("coder", "gpt-oss-120b", "llama-3.3-70b", "deepseek", "qwen", "gpt-4.1", "sonnet", "flash",
             "large")
NOT_CHAT = re.compile(r"embed|guard|whisper|tts|rerank|image|audio|vision|moderation|ocr", re.I)


class AIError(Exception):
    pass


def providers(db):
    custom = [_p(c["id"], c["name"], c["base"], url=c["base"])
              for c in db.get("AI_CUSTOM", [])]
    return custom + PROVIDERS


def config(db, pid):
    return {"enabled": True, "model": "", **db.get("AI_CONFIG", {}).get(pid, {})}


def set_config(db, pid, **fields):
    rows = db.get("AI_CONFIG", {})
    rows[pid] = {**rows.get(pid, {}), **fields}
    db.set("AI_CONFIG", rows)


def keys(db, pid):
    return db.get("AI_KEYS", {}).get(pid, [])


def set_keys(db, pid, rows):
    found = db.get("AI_KEYS", {})
    found[pid] = rows
    db.set("AI_KEYS", found)


def today():
    return time.strftime("%Y-%m-%d", time.gmtime())


def add_keys(db, pid, text, label=""):
    rows = keys(db, pid)
    known = {row["key"] for row in rows}
    new = [key for key in dict.fromkeys(text.split()) if key not in known]
    set_keys(db, pid, rows + [{"id": uuid.uuid4().hex[:8], "key": key, "label": label, "blocked_until": 0, "error": ""}
                              for key in new])
    return len(new)


def _state(db):
    return db.get("AI_STATE", {})


def _update_state(db, slot, **fields):
    rows = _state(db)
    rows[slot] = {**rows.get(slot, {}), **fields}
    db.set("AI_STATE", rows)


def block(db, provider, key, seconds, error):
    until = time.time() + seconds
    set_keys(db, provider["id"], [{**row, "blocked_until": until, "error": error[:300]}
                                  if row["id"] == key["id"] else row for row in keys(db, provider["id"])])


def unblock(db, pid):
    _update_state(db, pid, blocked_until=0, error="")
    set_keys(db, pid, [{**row, "blocked_until": 0, "error": ""} for row in keys(db, pid)])


def slots(db, only=None):
    """Every (provider, key) that may be used, in the order to try them."""
    for provider in providers(db):
        if only in (None, provider["id"]) and config(db, provider["id"])["enabled"]:
            for key in keys(db, provider["id"]):
                yield provider, key


def _session(key, seconds, provider):
    headers = {"User-Agent": "WebRailway"}
    if key:
        headers["Authorization"] = f"Bearer {key['key']}"
        if provider["id"] == "anthropic":
            headers.update({"x-api-key": key["key"], "anthropic-version": "2023-06-01"})
    return aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=seconds), headers=headers)


async def list_models(db, provider):
    key = next(iter(keys(db, provider["id"])), None)
    url = provider["base"] + "/models"
    async with _session(key, 30, provider) as session:
        async with session.get(url) as response:
            data = await response.json(content_type=None)
    rows = data.get("data", data.get("models", [])) if isinstance(data, dict) else data
    names = [str(row.get("id") or row.get("name")).removeprefix("models/") for row in rows
             if isinstance(row, dict)]
    return [name for name in names if not NOT_CHAT.search(name)]


async def model_of(db, provider):
    chosen = config(db, provider["id"])["model"] or provider["model"]
    if chosen:
        return chosen
    names = await list_models(db, provider)
    if not names:
        raise AIError("No model found; set one on the Claude Code page")
    found = next((name for want in PREFERRED for name in names if want in name.lower()), names[0])
    set_config(db, provider["id"], model=found)
    return found


def _pause(status, text, retry_after):
    """How long to leave a key alone after a failure."""
    if status in (401, 403):
        return 24 * 3600
    if status == 402 or re.search(r"per day|daily|quota|insufficient|credit", text, re.I):
        return 6 * 3600
    if status == 429:
        return int(retry_after) if str(retry_after or "").isdigit() else 65
    return 60 if status >= 500 or status == 0 else 600


def _count(db, provider, key, usage, headers):
    day, pid = today(), provider["id"]
    tokens = int((usage or {}).get("total_tokens") or 0)
    history = db.get("AI_USAGE", {})
    row = history.setdefault(day, {}).setdefault(pid, {"requests": 0, "tokens": 0})
    row["requests"] += 1
    row["tokens"] += tokens
    db.set("AI_USAGE", {d: history[d] for d in sorted(history)[-14:]})
    set_keys(db, pid, [{**k, "requests": k.get("requests", 0) + 1, "tokens": k.get("tokens", 0) + tokens,
                        "blocked_until": 0, "error": ""} if k["id"] == key["id"] else k
                       for k in keys(db, pid)])
    left = {name.lower().removeprefix("x-ratelimit-remaining").strip("-") or "requests": value
            for name, value in headers.items() if name.lower().startswith("x-ratelimit-remaining")}
    _update_state(db, pid, day=day, remaining=left)
