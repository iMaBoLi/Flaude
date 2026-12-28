import json
import re
import subprocess
from pathlib import Path

from conftest import signup


def test_a_chat_can_be_archived_and_brought_back(run):
    async def work(site):
        await signup(site)
        db = site.app["db"]
        db.set("u1:RAILWAY_CHATS", [{"id": 1, "title": "t", "created": 0, "account": None, "task_id": None}])
        for wanted in (True, False):
            assert (await site.post("/api/archive", json={"chat": 1, "archived": wanted})).status == 200
            chats = (await (await site.get("/api/state")).json())["chats"]
            assert chats[0]["archived"] is wanted
    run(work)


def test_sending_again_leaves_out_the_names_of_the_attached_files():
    source = (Path(__file__).parents[1] / "static" / "app.js").read_text(encoding="utf-8")
    helper = re.search(r"^const plainRequest = .*$", source, re.M).group(0)
    done = subprocess.run(["node", "-e", helper + "\nconsole.log(JSON.stringify(plainRequest('hi\\nthere\\n📎 a.txt')))"],
                          capture_output=True, text=True, check=True)
    assert json.loads(done.stdout) == "hi\nthere"
