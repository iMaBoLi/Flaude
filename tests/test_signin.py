from conftest import signup


def test_five_wrong_passwords_lock_the_username(run):
    async def work(site):
        await signup(site)
        wrong = {"username": "demo", "password": "nope-nope"}
        for _ in range(5):
            assert (await site.post("/api/signin", json=wrong)).status == 401
        right = {"username": "DEMO", "password": "password123"}
        assert (await site.post("/api/signin", json=right)).status == 429
    run(work)


def test_a_right_password_clears_the_failures(run):
    async def work(site):
        await signup(site)
        for _ in range(2):
            for _ in range(4):
                await site.post("/api/signin", json={"username": "demo", "password": "nope-nope"})
            good = await site.post("/api/signin", json={"username": "demo", "password": "password123"})
            assert good.status == 200
    run(work)
