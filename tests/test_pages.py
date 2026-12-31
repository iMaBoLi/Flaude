from test_design import read


def test_accounts_show_skeletons_and_an_error_with_retry_in_a_card_grid():
    script = read("app.js")
    assert "skeleton" in script and "function failed(" in script and "Try again" in script
    assert ".acclist{display:grid" in read("style.css")


def test_costs_have_a_period_switch_and_a_sortable_table_of_requests(run):
    from conftest import signup

    async def work(site):
        await signup(site)
        data = await (await site.get("/api/costs?days=7")).json()
        assert len(data["days"]) == 7 and data["recent"] == []
        assert len((await (await site.get("/api/costs?days=999")).json())["days"]) == 30
    run(work)
    page, script = read("index.html"), read("app.js")
    assert 'data-days="7"' in page and 'data-days="30"' in page
    assert "costtable" in script and "aria-sort" in script


def test_appearance_is_its_own_page_with_a_preview():
    page = read("index.html")
    assert 'id="page-style"' in page and 'href="#style" data-page="style"' in page
    assert "themepreview" in read("themes.js")
    assert "'themes'" not in read("a11y.js")
