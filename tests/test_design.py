import re
from pathlib import Path

STATIC = Path(__file__).parents[1] / "static"


def read(name):
    return (STATIC / name).read_text(encoding="utf-8")


def tokens(selector):
    block = read("style.css").split(selector + "{", 1)[1].split("}", 1)[0]
    return dict(re.findall(r"--([\w-]+):(#[0-9a-f]{6})\b", block))


def contrast(a, b):
    def light(color):
        parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b_ = [p / 12.92 if p <= .04045 else ((p + .055) / 1.055) ** 2.4 for p in parts]
        return .2126 * r + .7152 * g + .0722 * b_
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + .05) / (low + .05)


def test_text_is_readable_in_both_modes():
    base = tokens(":root")
    for theme in (base, {**base, **tokens(":root[data-theme=dark]")}):
        for surface in ("bg", "panel", "card"):
            for ink in ("text", "muted"):
                assert contrast(theme[ink], theme[surface]) >= 4.5, (ink, surface)


def test_signal_amber_is_the_default_accent():
    assert tokens(":root")["a1"] == "#ffb224"
    assert "flaude: ['#ffb224'" in read("themes.js")


def test_no_outside_fonts_and_no_emoji_icons():
    assert "fonts.googleapis" not in read("style.css") + read("index.html")
    assert not re.findall("[💰🧠⏱📌📎❌⚪✅⏳]", read("app.js").replace("startsWith('📎 ')", ""))
