"""Password reset + email verification endpoints: token issuance,
dev_token delivery, single-use semantics, and cross-user isolation."""
import os
import sys
import tempfile

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["JWT_SECRET"] = "test-secret-key-that-is-long-enough-32chars"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def _register(email, password="password123"):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": password,
        "name": email.split("@")[0], "role": "candidate",
    })
    assert r.status_code == 200, r.text
    return r.json()


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_forgot_password_unknown_email_still_200():
    # Enumeration-safe: always 200, no dev_token when user unknown
    r = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@nowhere.com"})
    assert r.status_code == 200
    assert r.json() == {"ok": True}


def test_forgot_password_issues_token_and_reset_works():
    body = _register("reset-me@t.com")
    r = client.post("/api/v1/auth/forgot-password", json={"email": "reset-me@t.com"})
    assert r.status_code == 200
    token = r.json().get("dev_token")
    assert token

    # Wrong token rejected
    bad = client.post("/api/v1/auth/reset-password", json={
        "token": "bogus-token-that-is-long-enough", "password": "newpass456"})
    assert bad.status_code == 400

    # Correct token works; old password dies, new password logs in
    ok = client.post("/api/v1/auth/reset-password", json={
        "token": token, "password": "newpass456"})
    assert ok.status_code == 200, ok.text
    assert client.post("/api/v1/auth/login", json={
        "email": "reset-me@t.com", "password": "password123"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": "reset-me@t.com", "password": "newpass456"}).status_code == 200

    # Token is single-use
    again = client.post("/api/v1/auth/reset-password", json={
        "token": token, "password": "another789"})
    assert again.status_code == 400


def test_verify_email_flow():
    body = _register("verify-me@t.com")
    me = client.get("/api/v1/auth/me", headers=_auth(body["token"]))
    assert me.json()["user"]["email_verified"] is False

    # Send requires auth
    assert client.post("/api/v1/auth/verify-email/send").status_code in (401, 403)

    # Re-issue verification email
    r = client.post("/api/v1/auth/verify-email/send", headers=_auth(body["token"]))
    assert r.status_code == 200
    token = r.json().get("dev_token")
    assert token

    bad = client.post("/api/v1/auth/verify-email/confirm", json={"token": "bogus-token-that-is-long-enough"})
    assert bad.status_code == 400
    ok = client.post("/api/v1/auth/verify-email/confirm", json={"token": token})
    assert ok.status_code == 200, ok.text
    assert ok.json()["verified"] is True

    me = client.get("/api/v1/auth/me", headers=_auth(body["token"]))
    assert me.json()["user"]["email_verified"] is True

    # Single-use
    reuse = client.post("/api/v1/auth/verify-email/confirm", json={"token": token})
    assert reuse.status_code == 400


def test_reset_token_cannot_affect_other_user():
    _register("victim@t.com")
    _register("attacker@t.com")
    r = client.post("/api/v1/auth/forgot-password", json={"email": "victim@t.com"})
    token = r.json().get("dev_token")
    client.post("/api/v1/auth/reset-password", json={
        "token": token, "password": "hacked999"})
    # Attacker's credentials untouched
    assert client.post("/api/v1/auth/login", json={
        "email": "attacker@t.com", "password": "password123"}).status_code == 200
    # Victim can now log in with the new password only
    assert client.post("/api/v1/auth/login", json={
        "email": "victim@t.com", "password": "password123"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": "victim@t.com", "password": "hacked999"}).status_code == 200
