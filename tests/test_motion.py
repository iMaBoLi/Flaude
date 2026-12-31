from test_design import read


def test_overlays_and_menus_fade_out_and_theme_changes_crossfade():
    css, js = read("style.css"), read("themes.js")
    assert "@starting-style" in css and "allow-discrete" in css
    assert ".advanced::details-content" in css
    assert "startViewTransition" in js and "prefers-reduced-motion" in js
