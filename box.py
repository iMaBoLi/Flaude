"""The second way to chat: an OpenCode agent deployed from a Railway template into the user's account.

The first message deploys the template into the "Flaude Agent" project of the chosen account.
After that the chat talks to the OpenCode server over HTTPS, so any of its models can be used.
The server password is read from Railway when needed and is never saved by this site.
"""
import asyncio
import time

import aiohttp

import agent
from railway import RailwayError, gql, projects, why

TEMPLATE = "opencode-cloud"
# Pinned by digest: a later change of the template cannot put other software into your account.
REPOSITORY = "ghcr.io/two-workspaces/opencode"
IMAGE = REPOSITORY + "@sha256:f453f6507de9ed89d234690e18c014ed19a7bb3951188b7dd81200aba3280add"  # 14210ef
PASSWORD_VARIABLE = "OPENCODE_SERVER_PASSWORD"
PROVIDERS = ("openrouter", "anthropic", "openai", "google")  # keys that can be added from the site
BOOT_LIMIT = 10 * 60
POLL_SECONDS = 2

TEMPLATE_QUERY = "query($code: String!) { template(code: $code) { id serializedConfig } }"
DEPLOY = """mutation($input: TemplateDeployV2Input!) {
  templateDeployV2(input: $input) { projectId workflowId }
}"""
SERVICES = """query($id: String!) {
  project(id: $id) { workspaceId services { edges { node { id serviceInstances { edges { node {
    environmentId source { image } domains { serviceDomains { domain } } latestDeployment { status }
  } } } } } } }
}"""
VARIABLES = """query($projectId: String!, $environmentId: String!, $serviceId: String) {
  variables(projectId: $projectId, environmentId: $environmentId, serviceId: $serviceId)
}"""
DOMAIN = """mutation($input: ServiceDomainCreateInput!) {
  serviceDomainCreate(input: $input) { domain }
}"""

NETWORK_ERRORS = (aiohttp.ClientError, asyncio.TimeoutError, ValueError)

_LOCKS = {}
_PLACES = {}  # token -> (project, environment)
_STARTED = {}  # (token, environment) -> when the template was deployed
_BOXES = {}  # (token, environment) -> Box


class Box:
    """One deployed OpenCode server."""

    def __init__(self, url, password):
        self.url, self.password = url, password

    async def call(self, method, path, **options):
        timeout = aiohttp.ClientTimeout(total=60)
        auth = aiohttp.BasicAuth("opencode", self.password)
        async with aiohttp.ClientSession(timeout=timeout, auth=auth) as session:
            async with session.request(method, self.url + path, **options) as response:
                if response.status >= 400:
                    text = (await response.text())[:300]
                    raise RailwayError(f"OpenCode returned HTTP {response.status}: {text}")
                if response.status == 204:
                    return {}
                return await response.json(content_type=None)

    async def ready(self):
        try:
            return isinstance((await self.call("GET", "/api/model")).get("data"), list)
        except (RailwayError, AttributeError, *NETWORK_ERRORS):
            return False


# ---------------------------------------------------------------- the deployment

async def _place(token, create):
    """The project and environment the server lives in. None when there is none and create is off."""
    if token in _PLACES:
        return _PLACES[token]
    found = await projects(token)
    project = next((p for p in found if p["name"] in (agent.PROJECT_NAME, agent.OLD_PROJECT_NAME)), None)
    if not project:
        if not create:
            return None
        try:
            project = await agent._create_agent_project(token)
        except RailwayError:
            if not found:
                raise
            project = found[0]  # e.g. the plan allows no more projects
    env = next((e for e in project["envs"] if e["name"].casefold() == "production"), project["envs"][0])
    _PLACES[token] = (project, env)
    return project, env


async def _service(token, project_id, env_id):
    """(workspace id, the server's instance or None)."""
    data = (await gql(token, SERVICES, {"id": project_id}))["project"]
    for service in data["services"]["edges"]:
        for edge in service["node"]["serviceInstances"]["edges"]:
            node = edge["node"]
            image = (node.get("source") or {}).get("image") or ""
            if node["environmentId"] == env_id and image.startswith(REPOSITORY):
                return data["workspaceId"], {**node, "id": service["node"]["id"]}
    return data["workspaceId"], None


async def _deploy(token, workspace_id, project_id, env_id):
    template = (await gql(token, TEMPLATE_QUERY, {"code": TEMPLATE}))["template"]
    config = template["serializedConfig"]
    for service in config["services"].values():
        service["source"] = {"image": IMAGE}
        variables = {}
        for key, variable in (service.get("variables") or {}).items():
            value = variable.get("defaultValue") or ""
            if value:  # empty provider keys are left out
                variables[key] = {**variable, "value": value}
        service["variables"] = variables
    await gql(token, DEPLOY, {"input": {
        "templateId": template["id"], "serializedConfig": config, "projectId": project_id,
        "environmentId": env_id, "workspaceId": workspace_id}})


async def find(token, create=False):
    """(state, box). The state is "missing", "starting" or "ready".

    With create, a missing server is deployed; it is then "starting" for a few minutes.
    """
    async with _LOCKS.setdefault(token, asyncio.Lock()):
        place = await _place(token, create)
        if not place:
            return "missing", None
        project, env = place
        key = (token, env["id"])
        box = _BOXES.get(key)
        if box and await box.ready():
            return "ready", box
        _BOXES.pop(key, None)
        try:
            workspace_id, node = await _service(token, project["id"], env["id"])
        except RailwayError:
            _PLACES.pop(token, None)  # the project may have been removed
            raise
        if not node:
            if time.time() - _STARTED.get(key, 0) < BOOT_LIMIT:
                return "starting", None
            if not create:
                return "missing", None
            await _deploy(token, workspace_id, project["id"], env["id"])
            _STARTED[key] = time.time()
            return "starting", None
        status = (node.get("latestDeployment") or {}).get("status")
        if status in ("FAILED", "CRASHED"):
            raise RailwayError(f"The OpenCode service in project {project['name']} has {status.lower()}. "
                               "Open it on railway.com to see its logs, or delete it to set it up again.")
        domains = (node.get("domains") or {}).get("serviceDomains") or []
        if domains:
            domain = domains[0]["domain"]
        else:
            domain = (await gql(token, DOMAIN, {"input": {
                "environmentId": env["id"], "serviceId": node["id"], "targetPort": 8080}}
            ))["serviceDomainCreate"]["domain"]
        variables = (await gql(token, VARIABLES, {
            "projectId": project["id"], "environmentId": env["id"], "serviceId": node["id"]}))["variables"]
        password = (variables or {}).get(PASSWORD_VARIABLE)
        if not password:
            return "starting", None
        box = Box("https://" + domain, password)
        if not await box.ready():
            return "starting", None
        _BOXES[key] = box
        return "ready", box


async def wait_ready(token, progress):
    """The box, deploying it first when the account has none."""
    until = time.monotonic() + BOOT_LIMIT
    state, box = await find(token, create=True)
    if state != "ready":
        progress("Setting up OpenCode in your account (a few minutes the first time)")
    while state != "ready":
        if time.monotonic() > until:
            raise RailwayError("OpenCode did not start in time. Open the Flaude Agent project on "
                               "railway.com and check the service (it needs at least 1 GB of memory).")
        await asyncio.sleep(5)
        state, box = await find(token)
        if state == "missing":
            raise RailwayError("The OpenCode service was not created")
    return box


# ---------------------------------------------------------------- models and keys

async def models(token):
    """The models in the shape of the Railway Agent's list, plus the state of the server."""
    state, box = await find(token)
    empty = {"models": [], "defaultModel": "", "defaultReasoningEffort": "", "state": state, "error": ""}
    if state != "ready":
        return empty
    rows = (await box.call("GET", "/api/model"))["data"]
    default = (await box.call("GET", "/api/model/default")).get("data") or {}
    return {**empty,
            "defaultModel": f"{default['providerID']}/{default['id']}" if default else "",
            "models": [{"id": f"{m['providerID']}/{m['id']}", "displayName": m.get("name") or m["id"],
                        "provider": m["providerID"],
                        "reasoningEfforts": [v["id"] for v in m.get("variants") or []]}
                       for m in rows if m.get("enabled", True)]}


async def add_key(token, provider, key):
    """Give a provider key to the server. It stays there; this site does not keep it."""
    if provider not in PROVIDERS:
        raise RailwayError("Unknown provider")
    state, box = await find(token)
    if state != "ready":
        raise RailwayError("Set up OpenCode on this account first")
    await box.call("POST", f"/api/integration/{provider}/connect/key", json={"key": key})


# ---------------------------------------------------------------- a request

def _first_text(db, cid, prompt):
    """A new session is told what a new Railway Agent is told: history, saved text and rules."""
    prefs = agent.settings(db, cid)
    note = prefs["note"]
    if prefs["handoff"] == "prompt":
        parts = []
    else:
        rows = agent._handoff(db, cid)
        parts = ["\n\n".join(row["text"] for row in rows)] if len(rows) > 1 else []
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
    """Send one message to the server of this account and wait for the answer."""
    account = agent.accounts(db)[name]
    live = agent.LIVE.get(cid)
    if live:
        live.update(account=name, where="OpenCode", phase="Connecting")

    def progress(text):
        if live:
            live["phase"] = text
        agent._event(cid, text)

    if live:
        live["retrying"] = True  # Stop may cancel the wait: nothing has been sent yet
    box = await wait_ready(account["token"], progress)
    if live:
        live["retrying"] = False
    chat = agent.chat_of(db, cid)
    saved = chat.get("box") or {}
    session = saved.get("session") if (saved.get("account"), saved.get("url")) == (name, box.url) else None
    prefs = agent.settings(db, cid)
    if not session:
        prompt = _first_text(db, cid, prompt)
        session = (await box.call("POST", "/api/session", json={}))["data"]["id"]

    offer = await models(account["token"])
    by_id = {m["id"]: m for m in offer["models"]}
    wanted = prefs["box_model"] if prefs["box_model"] in by_id else offer["defaultModel"]
    if prefs["box_model"] and wanted != prefs["box_model"]:
        agent.add_log(db, cid, "system", f"Model {prefs['box_model']} is not available; the default is used.")
    model = by_id.get(wanted)
    effort = prefs["box_effort"] if model and prefs["box_effort"] in model["reasoningEfforts"] else ""
    if model:
        provider, model_id = wanted.split("/", 1)
        ref = {"providerID": provider, "id": model_id, **({"variant": effort} if effort else {})}
        await box.call("POST", f"/api/session/{session}/model", json={"model": ref})

    newest = (await box.call("GET", f"/api/session/{session}/message", params={"limit": "1"}))["data"]
    data = {"text": prompt}
    if images:
        data["files"] = [{"uri": f"data:{i['mediaType']};base64,{i['data']}", "name": i["filename"]}
                         for i in images]
    saved = {"account": name, "url": box.url, "session": session, "started": int(time.time()),
             "mark": newest[0]["id"] if newest else None, "done": False,
             "model": model["displayName"] if model else "default model", "effort": effort}
    # "stale": a later Railway Agent turn starts a new session that reads this answer in its history.
    agent.set_chat(db, cid, account=name, project="OpenCode", env="agent", box=saved, engine="opencode",
                   stale=True, task_id=None, pending=[], asked=[], run=None, choose=None)
    await box.call("POST", f"/api/session/{session}/prompt", json=data)
    agent.update_account(db, name, last_used=int(time.time()),
                         requests=agent.accounts(db)[name].get("requests", 0) + 1)
    await follow(db, cid, box)


def _collect(messages, mark):
    """The messages of the current turn, oldest first. The server lists the newest first."""
    turn_rows = []
    for message in messages:
        if message["id"] == mark:
            break
        turn_rows.append(message)
    return turn_rows[::-1]


def _read(rows):
    """Text, tool names running now, task list, steps and cost (dollars) of a turn."""
    texts, running, todos, steps, dollars = [], [], [], 0, 0.0
    for row in rows:
        if row.get("type") != "assistant":
            continue
        steps += 1
        dollars += row.get("cost") or 0
        for part in row.get("content") or []:
            if part.get("type") == "text" and part.get("text"):
                texts.append(part["text"])
            elif part.get("type") == "tool":
                state = part.get("state") or {}
                if state.get("status") in ("streaming", "running"):
                    running.append(part.get("name") or "tool")
                given = state.get("input")
                if isinstance(given, dict) and isinstance(given.get("todos"), list):
                    todos = given["todos"]
    return "\n\n".join(texts), running, todos, steps, dollars


async def follow(db, cid, box):
    """Poll the session until the turn ends or needs the user."""
    saved = agent.chat_of(db, cid)["box"]
    session = saved["session"]
    path = f"/api/session/{session}"
    live = agent.LIVE.get(cid)
    if live:
        live.update(account=saved["account"], where="OpenCode")
    until = time.monotonic() + agent.WAIT_LIMIT
    failures, capped = 0, False
    while True:
        try:
            rows = _collect((await box.call("GET", path + "/message", params={"limit": "200"}))["data"],
                            saved["mark"])
            asks = (await box.call("GET", path + "/permission"))["data"]
            forms = (await box.call("GET", path + "/form"))["data"]
            failures = 0
        except (RailwayError, KeyError, *NETWORK_ERRORS) as exc:
            failures += 1
            agent._event(cid, f"Could not read the progress, trying again ({failures}/5)", "warn")
            if failures >= 5:
                agent.add_log(db, cid, "system", "Lost contact with OpenCode: " + why(exc)
                              + ". Use Check result later.")
                return
            await asyncio.sleep(POLL_SECONDS)
            continue
        text, running, todos, steps, dollars = _read(rows)
        idle = next((row for row in rows if row.get("type") == "idle"), None)
        agent._progress(cid, {"status": "RUNNING", "text": text,
                              "progress": {"steps": steps, "tools": running, "todos": todos}})
        if live and dollars:
            live["cents"] = round(dollars * 100)
        if idle or asks or forms:
            break
        cap = agent.settings(db, cid)["cap"]
        if cap and dollars * 100 >= cap and not capped:
            capped = True
            await box.call("POST", path + "/interrupt")
            agent.add_log(db, cid, "system", f"Stopping: this request passed ${cap / 100:.2f}.")
        if time.monotonic() > until:
            agent.add_log(db, cid, "system", "Still working. Use Check result later to get the answer.")
            return
        await asyncio.sleep(POLL_SECONDS)

    if asks and not idle:
        lines = [f"- {a.get('message') or a['action']}: {', '.join(a.get('resources') or [])}" for a in asks]
        answer = (text + "\n\n" if text else "") + ("The agent wants your approval:\n" + "\n".join(lines)
                                                    + "\n\nUse Allow or Deny below.")
        agent.set_chat(db, cid, pending=[{"box": True, "requestId": a["id"]} for a in asks])
        agent.add_log(db, cid, "agent", answer)
        return
    if forms and not idle:
        # A question of the agent is shown as its answer; the reply is the next message.
        questions = []
        for form in forms:
            questions.append(form.get("title") or "A question")
            for field in form.get("fields") or []:
                label = field.get("description") or field.get("title") or ""
                options = ", ".join(str(o.get("label") or o.get("value")) for o in field.get("options") or [])
                questions.append("- " + label + (f" ({options})" if options else ""))
            await box.call("DELETE", f"{path}/form/{form['id']}",
                           params={"message": "The user will answer in the next message."})
        await box.call("POST", path + "/interrupt")
        text = (text + "\n\n" if text else "") + "\n".join(questions)

    if saved["done"]:
        return
    outcome = (idle or {}).get("outcome") or "succeeded"
    live = agent.LIVE.get(cid)
    cents = round(dollars * 100)
    meta = {"account": saved["account"], "model": saved["model"], "effort": saved["effort"],
            "seconds": int(time.time()) - saved["started"], "steps": steps, "cents": cents or None,
            "free": dollars == 0, "shared": False}
    if live:
        meta["activity"] = {"steps": live["steps"], "events": live["events"], "todos": live["todos"],
                            "tools": []}
    if text:
        agent.add_log(db, cid, "agent", text, meta)
    if outcome == "failed":
        error = ((idle.get("error") or {}).get("message")) or "no reason given"
        agent.add_log(db, cid, "system", "The agent failed: " + error)
    elif outcome == "interrupted" and not forms:
        agent.add_log(db, cid, "system", "Stopped.")
    elif not text:
        agent.add_log(db, cid, "agent", "(no response)", meta)
    costs = db.get("RAILWAY_COSTS", []) + [{**{k: v for k, v in meta.items() if k != "activity"},
                                            "cents": cents, "ts": int(time.time()),
                                            "title": agent.chat_of(db, cid)["title"]}]
    db.set("RAILWAY_COSTS", costs[-agent.COST_ROWS:])
    agent.set_chat(db, cid, box={**saved, "done": True}, pending=[])


async def _connect(db, cid):
    chat = agent.chat_of(db, cid)
    account = agent.accounts(db).get((chat.get("box") or {}).get("account"))
    if not account:
        raise RailwayError("The account of this chat was removed")
    state, box = await find(account["token"])
    if state != "ready" or box.url != chat["box"]["url"]:
        raise RailwayError("The OpenCode server of this chat is not available")
    return box


async def stop(db, cid):
    box = await _connect(db, cid)
    await box.call("POST", f"/api/session/{agent.chat_of(db, cid)['box']['session']}/interrupt")


async def check(db, cid):
    await follow(db, cid, await _connect(db, cid))


async def decide(db, cid, pending, allow):
    box = await _connect(db, cid)
    session = agent.chat_of(db, cid)["box"]["session"]
    for item in pending:
        await box.call("POST", f"/api/session/{session}/permission/{item['requestId']}/reply",
                       json={"decision": "once" if allow else "reject"})
    agent.add_log(db, cid, "system", "Approved." if allow else "Rejected.")
    await follow(db, cid, box)
