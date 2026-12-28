"""WebRailway: Railway Agent chat in the browser. Run one replica."""
import asyncio
import logging
import os

from aiohttp import web

import ai_api  # noqa: F401  (registers its routes on api.routes)
import api
import gateway  # noqa: F401  (registers the Claude Code API on api.routes)
import users
from store import Store


def create_app():
    app = web.Application(middlewares=[api.guard])
    app["db"] = Store()
    users.prepare(app["db"])
    app["signin_lock"] = asyncio.Lock()
    app.add_routes(api.routes)
    app.router.add_static("/static/", api.STATIC)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    web.run_app(create_app(), host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
