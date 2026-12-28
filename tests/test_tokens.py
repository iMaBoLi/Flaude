import pytest

import railway
import users
from store import Store

ROWS = {"a": {"token": "secret-token"}}


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("TOKEN_KEY", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    return Store()


def token(db):
    return users.UserStore(db, 1).get("RAILWAY_ACCOUNTS")["a"]["token"]


def save(db, rows):
    users.UserStore(db, 1).set("RAILWAY_ACCOUNTS", rows)


def test_tokens_are_encrypted_in_the_database_when_a_key_is_set(db, monkeypatch):
    db.set("USERS", {"demo": {"id": 1}})
    save(db, ROWS)  # saved before there was a key
    monkeypatch.setenv("TOKEN_KEY", "a long secret")
    assert token(db) == "secret-token"
    users.encrypt_saved(db)
    assert "secret-token" not in db.cache["u1:RAILWAY_ACCOUNTS"]
    assert token(db) == "secret-token" and ROWS["a"]["token"] == "secret-token"


@pytest.mark.parametrize("wrong", [None, "another key"])
def test_a_lost_or_wrong_key_never_erases_a_token(db, monkeypatch, wrong):
    monkeypatch.setenv("TOKEN_KEY", "a long secret")
    save(db, ROWS)
    if wrong:
        monkeypatch.setenv("TOKEN_KEY", wrong)
    else:
        monkeypatch.delenv("TOKEN_KEY")
    locked = users.UserStore(db, 1).get("RAILWAY_ACCOUNTS")
    assert locked["a"]["token"].startswith("enc:")
    save(db, locked)  # any later change of the account
    monkeypatch.setenv("TOKEN_KEY", "a long secret")
    assert token(db) == "secret-token"


def test_a_locked_token_is_not_sent_to_railway():
    import asyncio
    with pytest.raises(railway.RailwayError, match="TOKEN_KEY"):
        asyncio.run(railway.gql("enc:abc", "query { me { id } }"))
