import asyncio

import agent
from conftest import signup


def test_cached_usage_does_not_delay_a_send(monkeypatch):
    """Accounts with a known usage are refreshed behind the request, not before it."""
    async def work():
        slow = asyncio.Event()

        async def usage(token, fresh=False):
            await slow.wait()
        monkeypatch.setattr(agent, "usage", usage)
        monkeypatch.setattr(agent, "cached_usage", lambda token: [{}])
        monkeypatch.setattr(agent, "accounts", lambda db: {"a": {"token": "t"}})
        await asyncio.wait_for(agent.refresh_usage(None), 0.5)
        slow.set()
    asyncio.run(work())


def test_api_answers_are_compressed_and_an_account_can_be_moved_first(run):
    async def work(site):
        await signup(site)
        site.app["db"].set("u1:RAILWAY_ACCOUNTS", {n: {"token": n} for n in "abc"})
        answer = await site.post("/api/account", json={"name": "c", "move": 0}, headers={"Accept-Encoding": "gzip"})
        assert answer.headers.get("Content-Encoding") == "gzip"
        assert list(agent.accounts(__import__("users").UserStore(site.app["db"], 1))) == ["c", "a", "b"]
    run(work)
