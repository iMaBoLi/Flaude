from test_design import read


def test_sign_in_fields_have_visible_labels_and_the_password_can_be_shown():
    form = read("index.html").split('<form id="signin"', 1)[1].split("</form>", 1)[0]
    for field in ("username", "password", "password2"):
        assert f'<label for="{field}">' in form, field
    assert 'id="showpass"' in form and "showpass" in read("app.js")
    assert 'id="authtitle"' in form and "Create your account" in read("app.js")
