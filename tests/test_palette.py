import re
import subprocess
from pathlib import Path


STATIC = Path(__file__).parents[1] / "static"


def test_the_palette_finds_commands_by_any_word_in_any_order():
    helper = re.search(r"^const matches = .*$", (STATIC / "palette.js").read_text(encoding="utf-8"), re.M).group(0)
    code = helper + "\nconsole.log(matches('chat NEW', 'New chat'), matches('cost', 'New chat'), matches('', 'x'))"
    done = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True)
    assert done.stdout.split() == ["true", "false", "true"]


def test_the_page_loads_the_palette_with_its_version(run):
    async def work(site):
        assert "/static/palette.js?v=" in await (await site.get("/")).text()
    run(work)
