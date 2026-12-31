from test_design import read


def test_accounts_show_skeletons_and_an_error_with_retry_in_a_card_grid():
    script = read("app.js")
    assert "skeleton" in script and "function failed(" in script and "Try again" in script
    assert ".acclist{display:grid" in read("style.css")
