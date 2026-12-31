import re
import subprocess

from test_design import read


def test_the_home_screen_greets_by_time_of_day():
    helper = re.search(r"^const greeting = .*$", read("app.js"), re.M).group(0)
    code = helper + "\nconsole.log([3, 9, 14, 20].map(greeting).join('|'))"
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout.strip()
    assert out == "Working late|Good morning|Good afternoon|Good evening"


def test_long_chat_lists_come_in_pages_and_offer_the_last_chat():
    script = read("app.js")
    assert "const PAGE = 30" in script and "Show older chats" in script and "Continue where you left off" in script
