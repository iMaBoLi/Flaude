"""Anthropic Messages API <-> OpenAI Chat Completions, for the Claude Code gateway."""
import hashlib
import json
import uuid

# Gemini wants the "thought signature" of a tool call back; Claude Code cannot carry it, so it is kept here.
_EXTRA = {}
_GEMINI_DROP = ("$schema", "$id", "additionalProperties", "propertyNames", "exclusiveMinimum",
                "exclusiveMaximum", "patternProperties", "const", "$defs", "$ref")


def _text(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


def _image(block):
    source = block.get("source") or {}
    url = source.get("url") or f"data:{source.get('media_type', 'image/png')};base64,{source.get('data', '')}"
    return {"type": "image_url", "image_url": {"url": url}}


def _clean(schema):
    """A tool schema without the keywords Gemini refuses. Property names are left alone."""
    if isinstance(schema, list):
        return [_clean(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    out = {}
    for key, value in schema.items():
        if key == "properties" and isinstance(value, dict):
            out[key] = {name: _clean(row) for name, row in value.items()}
        elif key == "format" and value not in ("date-time", "enum"):
            continue
        elif key not in _GEMINI_DROP:
            out[key] = _clean(value)
    return out


def _call_id(pid, value):
    # Mistral accepts only 9 letters and digits.
    return hashlib.sha256(value.encode()).hexdigest()[:9] if pid == "mistral" else value


def _user(content, pid):
    """A user turn: tool results first (they must follow the call), then the rest."""
    if isinstance(content, str):
        return [{"role": "user", "content": content}]
    results, parts = [], []
    for block in content or []:
        kind = block.get("type")
        if kind == "tool_result":
            inner = block.get("content")
            text = _text(inner)
            if block.get("is_error"):
                text = "Error: " + text
            results.append({"role": "tool", "tool_call_id": _call_id(pid, block.get("tool_use_id", "")),
                            "content": text or "(no output)"})
            if isinstance(inner, list):
                parts += [_image(b) for b in inner if b.get("type") == "image"]
        elif kind == "text":
            parts.append({"type": "text", "text": block.get("text", "")})
        elif kind == "image":
            parts.append(_image(block))
        elif kind == "document":
            source = block.get("source") or {}
            parts.append({"type": "text", "text": source.get("data", "") if source.get("type") == "text"
                          else "[A document was attached that this model cannot read]"})
    if parts:
        if all(p["type"] == "text" for p in parts):
            results.append({"role": "user", "content": "\n".join(p["text"] for p in parts)})
        else:
            results.append({"role": "user", "content": parts})
    return results


def _assistant(content, pid):
    if isinstance(content, str):
        return {"role": "assistant", "content": content}
    calls = []
    for block in content or []:
        if block.get("type") != "tool_use":
            continue
        call = {"id": _call_id(pid, block["id"]), "type": "function",
                "function": {"name": block["name"], "arguments": json.dumps(block.get("input") or {})}}
        if pid == "gemini" and block["id"] in _EXTRA:
            call["extra_content"] = _EXTRA[block["id"]]
        calls.append(call)
    text = _text(content)
    if calls:
        return {"role": "assistant", "content": text or None, "tool_calls": calls}
    return {"role": "assistant", "content": text} if text else None


def _answered(messages):
    """Every tool call needs an answer right after it, or the request is refused."""
    out, waiting = [], []
    for message in messages:
        if message["role"] == "tool":
            if message["tool_call_id"] not in waiting:
                continue
            waiting.remove(message["tool_call_id"])
        else:
            out += [{"role": "tool", "tool_call_id": cid, "content": "(no result)"} for cid in waiting]
            waiting = [c["id"] for c in message.get("tool_calls", [])]
        out.append(message)
    return out + [{"role": "tool", "tool_call_id": cid, "content": "(no result)"} for cid in waiting]


def to_openai(request, model, pid):
    system = request.get("system") or ""
    if isinstance(system, list):
        system = "\n\n".join(b.get("text", "") for b in system
                             if not b.get("text", "").startswith("x-anthropic-billing-header"))
    shape = ((request.get("output_config") or {}).get("format") or {}).get("schema")
    if shape:
        system += "\n\nAnswer with only a JSON object matching this schema, no other text:\n" + json.dumps(shape)
    messages = [{"role": "system", "content": system}] if system else []
    for message in request.get("messages") or []:
        role, content = message.get("role"), message.get("content")
        if role == "assistant":
            turn = _assistant(content, pid)
            messages += [turn] if turn else []
        elif role == "system":
            messages.append({"role": "system", "content": _text(content)})
        else:
            messages += _user(content, pid)
    out = {"model": model, "messages": _answered(messages)}
    tools = []
    for tool in request.get("tools") or []:
        if tool.get("type") not in (None, "custom"):
            continue  # tools Anthropic runs itself (web search, ...) do not exist elsewhere
        schema = tool.get("input_schema") or {"type": "object", "properties": {}}
        tools.append({"type": "function", "function": {
            "name": tool["name"], "description": tool.get("description", ""),
            "parameters": _clean(schema) if pid == "gemini" else schema}})
    if tools:
        out["tools"] = tools
        choice = request.get("tool_choice") or {}
        if choice.get("type") == "tool":
            out["tool_choice"] = {"type": "function", "function": {"name": choice.get("name")}}
        elif choice.get("type") in ("auto", "any", "none"):
            out["tool_choice"] = "required" if choice["type"] == "any" else choice["type"]
        if choice.get("disable_parallel_tool_use") and pid == "openai":
            out["parallel_tool_calls"] = False
    if request.get("max_tokens"):
        out["max_completion_tokens" if pid == "openai" else "max_tokens"] = request["max_tokens"]
    for name in ("temperature", "top_p"):
        if request.get(name) is not None:
            out[name] = request[name]
    if request.get("stop_sequences"):
        out["stop"] = request["stop_sequences"][:4]
    return out


def estimate(request):
    """A rough token count: about four characters each, a fixed cost for every image."""
    images = 0

    def size(value):
        nonlocal images
        if isinstance(value, str):
            return len(value)
        if isinstance(value, list):
            return sum(size(v) for v in value)
        if isinstance(value, dict):
            if value.get("type") == "image":
                images += 1
                return 0
            return sum(size(v) for v in value.values())
        return 4

    chars = sum(size(request.get(k) or "") for k in ("system", "messages", "tools"))
    return chars // 4 + images * 1600 + 1


def sse(name, data):
    return f"event: {name}\ndata: {json.dumps({'type': name, **data})}\n\n".encode()


class Answer:
    """Collects an OpenAI answer; text is streamed on, tool calls are sent whole at the end."""

    def __init__(self, model, input_tokens):
        self.model, self.input = model, input_tokens
        self.id = "msg_" + uuid.uuid4().hex
        self.text, self.calls, self.finish, self.usage = "", [], None, None

    def start(self):
        message = {"id": self.id, "type": "message", "role": "assistant", "model": self.model, "content": [],
                   "stop_reason": None, "stop_sequence": None,
                   "usage": {"input_tokens": self.input, "output_tokens": 0}}
        return sse("message_start", {"message": message})

    def _call(self, part):
        index, cid = part.get("index"), part.get("id")
        for call in reversed(self.calls):
            same = call["index"] == index if index is not None else (not cid or call["id"] == cid)
            if same and not (cid and call["id"] and call["id"] != cid):
                return call
        call = {"index": index, "id": cid, "name": "", "arguments": "", "extra": None}
        self.calls.append(call)
        return call

    def add(self, data):
        """Take one chunk (or a whole answer); returns the events it causes."""
        events = []
        self.usage = data.get("usage") or (data.get("x_groq") or {}).get("usage") or self.usage
        for choice in (data.get("choices") or [])[:1]:
            delta = choice.get("delta") or choice.get("message") or {}
            text = delta.get("content")
            if isinstance(text, list):
                text = _text(text)
            if text:
                if not self.text:
                    events.append(sse("content_block_start",
                                      {"index": 0, "content_block": {"type": "text", "text": ""}}))
                self.text += text
                events.append(sse("content_block_delta",
                                  {"index": 0, "delta": {"type": "text_delta", "text": text}}))
            for part in delta.get("tool_calls") or []:
                call, function = self._call(part), part.get("function") or {}
                call["id"] = part.get("id") or call["id"]
                call["name"] = function.get("name") or call["name"]
                args = function.get("arguments")
                call["arguments"] += json.dumps(args) if isinstance(args, dict) else args or ""
                call["extra"] = part.get("extra_content") or call["extra"]
            self.finish = choice.get("finish_reason") or self.finish
        return events

    def _tools(self):
        for call in self.calls:
            if not call["name"]:
                continue
            cid = call["id"]
            if not cid or len(cid) < 9:
                cid = "toolu_" + uuid.uuid4().hex[:24]
            if call["extra"]:
                _EXTRA[cid] = call["extra"]
                while len(_EXTRA) > 2000:
                    del _EXTRA[next(iter(_EXTRA))]
            try:
                value = json.loads(call["arguments"] or "{}")
            except ValueError:
                value = {}
            yield cid, call["name"], value if isinstance(value, dict) else {}

    def tokens(self):
        used = self.usage or {}
        output = used.get("completion_tokens") or (len(self.text) + sum(len(c["arguments"]) for c in self.calls)) // 4
        return {"input_tokens": used.get("prompt_tokens") or self.input, "output_tokens": output}

    def _reason(self, tools):
        return "tool_use" if tools else "max_tokens" if self.finish == "length" else "end_turn"

    def end(self):
        events, index, tools = [], 0, list(self._tools())
        if self.text:
            events.append(sse("content_block_stop", {"index": 0}))
            index = 1
        for cid, name, value in tools:
            events += [sse("content_block_start", {"index": index, "content_block": {
                           "type": "tool_use", "id": cid, "name": name, "input": {}}}),
                       sse("content_block_delta", {"index": index, "delta": {
                           "type": "input_json_delta", "partial_json": json.dumps(value)}}),
                       sse("content_block_stop", {"index": index})]
            index += 1
        events.append(sse("message_delta", {"delta": {"stop_reason": self._reason(tools), "stop_sequence": None},
                                            "usage": self.tokens()}))
        events.append(sse("message_stop", {}))
        return events

    def message(self):
        tools = list(self._tools())
        content = [{"type": "text", "text": self.text}] if self.text else []
        content += [{"type": "tool_use", "id": cid, "name": name, "input": value} for cid, name, value in tools]
        return {"id": self.id, "type": "message", "role": "assistant", "model": self.model, "content": content,
                "stop_reason": self._reason(tools), "stop_sequence": None, "usage": self.tokens()}
