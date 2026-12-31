from test_design import read


def test_right_click_opens_chat_actions_and_question_mark_lists_shortcuts():
    assert "oncontextmenu" in read("app.js")
    js = read("palette.js")
    assert "'Keyboard shortcuts'" in js and "e.key === '?'" in js
