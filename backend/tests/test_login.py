import pytest
from website import open_site

from app import login
from app.login import NotSignedIn, check_google_token


async def test_the_token_must_be_made_for_our_site(monkeypatch):
    seen = []

    def verify(token, request, audience):
        seen.append(audience)
        return {"sub": "123", "email": "asha@example.org", "name": "Asha"}

    monkeypatch.setattr(login.id_token, "verify_oauth2_token", verify)
    account = await check_google_token("token", "our-client")
    assert (account.google_id, account.name) == ("123", "Asha")
    assert seen == ["our-client"]
    with pytest.raises(NotSignedIn):
        await check_google_token("token", "")
    assert len(seen) == 1


async def test_a_made_up_token_is_refused(database_url):
    async with open_site(database_url, google_client_id="our-client") as site:
        visitor = await site.visitor()
        response = await visitor.post("/api/login", json={"credential": "a.b.c"})
        assert (response.status_code, response.json()["code"]) == (401, "not_signed_in")
        assert await site.sql("select count(*) from users") == [(0,)]


async def test_signing_in_twice_is_one_user_and_signing_out_works(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        await site.sign_in(user, "asha")
        assert await site.sql("select count(*) from users") == [(1,)]
        assert (await user.get("/api/me")).json()["email"] == "asha@example.org"
        await user.post("/api/logout")
        assert (await user.get("/api/me")).status_code == 401


async def test_a_changed_cookie_is_worth_nothing(database_url):
    async with open_site(database_url) as site:
        user = await site.visitor("asha")
        cookie = user.cookies["session"]
        user.cookies.clear()
        user.cookies.set("session", "x" + cookie[1:])
        assert (await user.get("/api/me")).status_code == 401


async def test_the_cookie_is_only_for_https_on_a_public_site(database_url):
    public = {
        "site_url": "https://research.example.org",
        "session_secret": "x" * 32,
        "google_client_id": "client",
    }
    async with open_site(database_url, **public) as site:
        visitor = await site.visitor()
        await site.sign_in(visitor, "asha")
        flags = visitor.cookies.jar
        assert all(cookie.secure for cookie in flags)
        assert (await visitor.get("/openapi.json")).status_code == 404


async def test_the_developer_login_exists_only_when_it_is_on(database_url):
    async with open_site(database_url) as site:
        assert (await (await site.visitor()).post("/api/dev-login")).status_code == 404
    async with open_site(database_url, dev_login=True) as site:
        visitor = await site.visitor()
        assert (await visitor.post("/api/dev-login")).status_code == 204
        assert (await visitor.get("/api/me")).status_code == 200


async def test_health_needs_no_login(database_url):
    async with open_site(database_url) as site:
        assert (await (await site.visitor()).get("/api/health")).json() == {
            "status": "ok",
            "commit": "dev",
        }
