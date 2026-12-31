from test_design import read


def test_notifications_stack_have_tones_and_can_be_dismissed():
    js, css = read("app.js"), read("style.css")
    assert "function note(text, tone" in js and "'Dismiss'" in js
    assert "note(error.message, 'error')" in js
    for rule in (".toast.error", ".toast.success", "#toasts"):
        assert rule in css, rule
