import re

from test_design import read


def test_the_sidebar_names_every_destination():
    nav = read("index.html").split('<nav id="rail"', 1)[1].split("</nav>", 1)[0]
    for label in ("New chat", "Search", "Chat", "Accounts", "Costs", "Savings", "Appearance"):
        assert f"<span>{label}</span>" in nav, label
    assert 'id="palettebutton"' in nav and "openPalette" in read("palette.js")


def test_shared_components_have_every_state():
    css = read("style.css")
    for rule in ("button:disabled", "button[aria-busy=true]", ":focus-visible", "[data-tip]:hover::after",
                 ".badge", ".skeleton", ".empty-state", ".error-state"):
        assert rule in css, rule
