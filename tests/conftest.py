import asyncio
import sys
from pathlib import Path

import pytest
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).parents[1]))
import app as flaude  # noqa: E402

HEADERS = {"X-Requested-With": "railway-web"}


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Run an async scenario against a fresh site: run(lambda site: ...)."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))

    def scenario(work):
        async def main():
            async with TestClient(TestServer(flaude.create_app()), headers=HEADERS) as site:
                return await work(site)
        return asyncio.run(main())
    return scenario


async def signup(site, name="demo"):
    answer = await site.post("/api/signup", json={"username": name, "password": "password123"})
    assert answer.status == 200
