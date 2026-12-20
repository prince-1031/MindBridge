import hashlib

import auth
import db
from conftest import LOGIN, SETUP


def test_private_before_setup_and_after_logout(client):
    assert client.get("/api/auth/session").json()["needs_setup"]
    assert client.get("/health").is_success
    headers = {"Authorization": "Bearer " + SETUP["setup_code"]}
    for path in ["dashboard", "documents", "jobs", "traces", "conversations"]:
        assert client.get("/api/" + path, headers=headers).status_code == 401
    for path in ["jobs", "chat", "search", "documents"]:
        assert client.post("/api/" + path, json={}).status_code == 401
    assert client.put("/api/skills/study?enabled=false").status_code == 401
    assert client.delete("/api/documents/test").status_code == 401
    wrong = dict(SETUP, setup_code="invalid")
    assert client.post("/api/auth/setup", json=wrong).status_code == 403
    reply = client.post("/api/auth/setup", json=SETUP)
    assert reply.status_code == 201
    assert reply.json()["username"] == LOGIN["username"]
    cookie = reply.headers["set-cookie"].lower()
    assert (
        "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie
    )
    assert (
        client.post("/api/auth/setup", json=dict(SETUP, username="another")).status_code
        == 409
    )
    raw = client.cookies[auth.COOKIE]
    assert raw not in reply.text and LOGIN["password"] not in reply.text
    with db.Session() as s:
        assert LOGIN["password"] not in s.get(db.User, 1).password_hash
        assert (
            s.query(db.LoginSession).one().token_hash
            == hashlib.sha256(raw.encode()).hexdigest()
        )
    assert client.get("/api/dashboard").is_success
    assert client.post("/api/auth/logout").is_success
    assert not client.cookies.get(auth.COOKIE)
    assert (
        client.get(
            "/api/dashboard", headers={"Cookie": f"{auth.COOKIE}={raw}"}
        ).status_code
        == 401
    )
    assert not client.get("/api/auth/session").json()["needs_setup"]
    assert client.get("/api/dashboard", headers=headers).status_code == 401


def test_validation_no_password_echo_and_forgery(client):
    for fields in [
        dict(SETUP, username=" a"),
        dict(SETUP, password="shortpw"),
        dict(SETUP, extra="value"),
    ]:
        r = client.post("/api/auth/setup", json=fields)
        assert r.status_code == 422
        assert fields["password"] not in r.text and SETUP["setup_code"] not in r.text
    for headers in [{"X-MindBridge": ""}, {"Sec-Fetch-Site": "cross-site"}]:
        assert (
            client.post("/api/auth/setup", json=SETUP, headers=headers).status_code
            == 403
        )
    assert client.get("http://public.example/api/auth/session").status_code == 403
    res = client.post("https://public.example/api/auth/setup", json=SETUP)
    assert "secure" in res.headers["set-cookie"].lower()


def test_password_login_refresh_expiry_and_reset(api, monkeypatch):
    api.post("/api/auth/logout")
    for fields in [
        dict(LOGIN, username="wrong"),
        dict(LOGIN, password="incorrect password"),
    ]:
        assert api.post("/api/auth/login", json=fields).status_code == 401
    response = api.post("/api/auth/login", json=LOGIN)
    assert (
        response.is_success and api.get("/api/auth/session").json() == response.json()
    )
    with db.Session.begin() as s:
        s.query(db.LoginSession).update({"expires_at": db.now() - 1})
    assert api.get("/api/dashboard").status_code == 401
    assert api.post("/api/auth/login", json=LOGIN).is_success
    monkeypatch.setattr(auth, "getpass", lambda _: "new-test-only-secret")
    auth.reset_password()
    assert api.get("/api/dashboard").status_code == 401
    assert api.post("/api/auth/login", json=LOGIN).status_code == 401
    assert api.post(
        "/api/auth/login", json=dict(LOGIN, password="new-test-only-secret")
    ).is_success


def test_auth_throttling(client, monkeypatch):
    import main

    monkeypatch.setattr(main.time, "time", lambda: 1728000000)
    for _ in range(10):
        assert (
            client.post(
                "/api/auth/setup", json=dict(SETUP, setup_code="bad")
            ).status_code
            == 403
        )
    assert client.post("/api/auth/login", json=LOGIN).status_code == 429


def test_logout_only_revokes_one_browser_and_reset_revokes_all(api, monkeypatch):
    first = api.cookies[auth.COOKIE]
    # A fresh cookie jar simulates a second browser sharing the same workspace.
    api.cookies.clear()
    assert api.post("/api/auth/login", json=LOGIN).is_success
    second = api.cookies[auth.COOKIE]
    assert first != second

    def status(token):
        return api.get(
            "/api/dashboard", headers={"Cookie": f"{auth.COOKIE}={token}"}
        ).status_code

    assert api.post("/api/auth/logout").is_success
    assert status(second) == 401
    assert status(first) == 200
    assert api.post("/api/auth/login", json=LOGIN).is_success
    third = api.cookies[auth.COOKIE]
    assert status(third) == 200
    monkeypatch.setattr(auth, "getpass", lambda _: "another-test-only-password")
    auth.reset_password()
    assert status(first) == status(third) == 401
