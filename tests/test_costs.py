import time

from conftest import signup


def test_costs_are_added_up_by_day_and_account_for_one_user_only(run):
    async def work(site):
        await signup(site, "first")
        db, now = site.app["db"], int(time.time())
        db.set("u1:RAILWAY_COSTS", [{"account": "a", "cents": 12, "ts": now}, {"account": "a", "cents": None, "ts": now},
                                    {"account": "b", "cents": 30, "ts": now - 86400},
                                    {"account": "b", "cents": 99, "ts": now - 40 * 86400}])
        data = await (await site.get("/api/costs")).json()
        assert (data["cents"], data["requests"], data["unknown"]) == (42, 3, 1)
        assert [d["cents"] for d in data["days"][-2:]] == [30, 12] and len(data["days"]) == 30
        assert data["accounts"] == [{"account": "b", "cents": 30, "requests": 1},
                                    {"account": "a", "cents": 12, "requests": 2}]
        await signup(site, "second")
        assert (await (await site.get("/api/costs")).json())["requests"] == 0
    run(work)
