import re
import subprocess

from test_design import STATIC, contrast, read

THEMES = ("lajvard", "firuze", "anar", "pesteh", "zaferan", "graphite")
SURFACES = ("bg", "panel", "card", "card2")


def block(selector):
    css = read("style.css")
    body = css.split("\n" + selector + "{", 1)[1].split("}", 1)[0]
    return dict(re.findall(r"--([\w-]+):(#[0-9a-f]{6})\b", body))


def themes():
    base, dark = block(":root"), block(":root[data-theme=dark]")
    for name in THEMES:
        light = {**base, **block(f":root[data-palette={name}]")}
        yield name + " light", light
        yield name + " dark", {**light, **dark, **block(f":root[data-palette={name}][data-theme=dark]")}


def test_every_theme_is_readable_in_both_modes():
    for name, t in themes():
        for surface in SURFACES:
            for ink in ("text", "muted", "a1", "success", "warning", "danger"):
                assert contrast(t[ink], t[surface]) >= 4.5, (name, ink, surface)
        assert contrast(t["on"], t["a1"]) >= 4.5, (name, "on")


def test_every_theme_can_be_picked():
    script = read("themes.js")
    for name in THEMES:
        assert re.search(rf"\b{name}: \[", script), name


def test_a_custom_color_is_made_readable_and_system_mode_follows_the_device():
    source = (STATIC / "themes.js").read_text(encoding="utf-8")
    helpers = source.split("/* pure:start */", 1)[1].split("/* pure:end */", 1)[0]
    code = helpers + """
console.log(readable('#ffff00', '#ffffff'), readable('#000044', '#0d0f22'), readable('#3446c8', '#ffffff'),
  modeOf('system', true), modeOf('system', false), modeOf('light', true), modeOf(undefined, false))"""
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout.split()
    assert contrast(out[0], "#ffffff") >= 4.5 and contrast(out[1], "#0d0f22") >= 4.5
    assert out[2:] == ["#3446c8", "dark", "light", "light", "light"]
