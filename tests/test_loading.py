from test_design import read


def test_opening_a_chat_shows_a_skeleton_until_it_arrives():
    body = read("app.js").split("function openChat(id) {", 1)[1].split("\n}", 1)[0]
    assert "skeletons(" in body and "drawn = ''" in body
    assert "#log>.skeleton" in read("style.css")
