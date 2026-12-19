from sqlalchemy import select

from app.models import AuthToken, User, UserSession


def test_register_login_logout_flow(client):
    user = client.register()
    assert user["email"] == "ada@example.com"
    assert "learner" in user["roles"]
    assert client.get("/api/v1/auth/me").status_code == 200

    r = client.post("/api/v1/auth/logout")
    assert r.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

    r = client.post("/api/v1/auth/login", json={"email": "ADA@example.com", "password": "Str0ng-Passw0rd!"})
    assert r.status_code == 200
    client.csrf = r.json()["csrf_token"]
    assert client.get("/api/v1/auth/me").json()["name"] == "Ada Learner"


def test_password_is_hashed_with_argon2(client, db):
    client.register()
    user = db.scalar(select(User))
    assert user.password_hash.startswith("$argon2id$")
    assert "Str0ng" not in user.password_hash


def test_session_token_stored_hashed(client, db):
    client.register()
    token = client.c.cookies.get("pp_session")
    session = db.scalar(select(UserSession))
    assert token and session.token_hash != token and len(session.token_hash) == 64


def test_duplicate_email_rejected(client):
    client.register()
    r = client.post("/api/v1/auth/register", json={"name": "X", "email": "ada@example.com", "password": "Str0ng-Passw0rd!"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "email_taken"


def test_weak_password_rejected(client):
    r = client.post("/api/v1/auth/register", json={"name": "X", "email": "x@example.com", "password": "alllowercase"})
    assert r.status_code == 422


def test_wrong_password(client):
    client.register()
    client.post("/api/v1/auth/logout")
    r = client.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "wrong-password"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"
    r = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"})
    assert r.status_code == 401


def test_csrf_required_for_mutations(client):
    client.register()
    saved = client.csrf
    client.csrf = None
    assert client.post("/api/v1/auth/logout").status_code == 403
    client.csrf = "forged-value"
    assert client.post("/api/v1/auth/logout").status_code == 403
    client.csrf = saved
    assert client.post("/api/v1/auth/logout").status_code == 200


def test_email_verification(client, db, monkeypatch):
    captured = {}

    def fake_send(to, subject, body):
        captured["body"] = body
        return True

    monkeypatch.setattr("app.services.auth_service.send_email", fake_send)
    client.register()
    token = captured["body"].split("token=")[1].split()[0]
    r = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 200
    assert client.get("/api/v1/auth/me").json()["email_verified"] is True
    # single use
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 422


def test_password_reset_revokes_sessions(client, db, monkeypatch):
    captured = {}
    monkeypatch.setattr("app.services.auth_service.send_email", lambda to, s, b: captured.update(body=b) or True)
    client.register()
    r = client.post("/api/v1/auth/forgot-password", json={"email": "ada@example.com"})
    assert r.status_code == 200
    token = captured["body"].split("token=")[1].split()[0]
    r = client.post("/api/v1/auth/reset-password", json={"token": token, "password": "N3w-Str0ng-Pass!"})
    assert r.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401  # old session revoked
    r = client.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "N3w-Str0ng-Pass!"})
    assert r.status_code == 200
    assert db.scalar(select(AuthToken).where(AuthToken.used_at.is_(None), AuthToken.purpose == "reset_password")) is None


def test_forgot_password_does_not_reveal_accounts(client):
    r = client.post("/api/v1/auth/forgot-password", json={"email": "ghost@example.com"})
    assert r.status_code == 200


def test_session_management(make_client):
    a = make_client()
    a.register()
    b = make_client()
    r = b.post("/api/v1/auth/login", json={"email": "ada@example.com", "password": "Str0ng-Passw0rd!"})
    b.csrf = r.json()["csrf_token"]
    sessions = a.get("/api/v1/auth/sessions").json()
    assert len(sessions) == 2
    assert sum(s["current"] for s in sessions) == 1
    assert a.post("/api/v1/auth/sessions/revoke-others").status_code == 200
    assert b.get("/api/v1/auth/me").status_code == 401
    assert a.get("/api/v1/auth/me").status_code == 200


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"
    r = client.get("/api/health/ready")
    assert r.status_code == 200
    assert r.json()["checks"]["database"] == "ok"
