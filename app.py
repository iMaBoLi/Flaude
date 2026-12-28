"""Flaude: Railway Agent chat in the browser. Run one replica."""
import asyncio
import logging
import os

from aiohttp import web

import api
import gateway
import users
from store import Store


def create_app():
    app = web.Application(middlewares=[api.guard], client_max_size=32 * 1024 ** 2)
    app["db"] = Store()
    users.prepare(app["db"])
    app["signin_lock"] = asyncio.Lock()
    app.add_routes(api.routes)
    app.add_routes(gateway.routes)
    app.router.add_static("/static/", api.STATIC)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    web.run_app(create_app(), host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
