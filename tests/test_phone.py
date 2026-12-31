from test_design import read


def test_phone_bar_labels_fit_and_the_slider_is_touchable():
    css = read("style.css")
    assert "#rail .railbtn,#rail .rail-new{flex:1 0 auto}" in css
    assert "input[type=range]{min-height:32px}" in css
