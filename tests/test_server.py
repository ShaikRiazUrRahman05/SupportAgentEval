import pytest
from fastapi.testclient import TestClient

from server.config import Settings
from server.main import create_app


@pytest.fixture
def client(tmp_path):
    cfg = Settings(database_url=f"sqlite:///{tmp_path / 't.db'}", jwt_secret="test-secret-" + "x" * 32, cookie_secure=False,
                   llm_provider="mock", daily_triage_limit=3, demo_daily_triage_limit=2, demo_ttl_hours=24)
    return TestClient(create_app(cfg))


def signup(c, email="a@example.com"):
    return c.post("/api/auth/signup", json={"name": "A", "email": email, "password": "correct horse"})


def test_signup_login_logout_me(client):
    assert client.get("/api/auth/me").status_code == 401
    r = signup(client)
    assert r.status_code == 201 and client.get("/api/auth/me").json()["email"] == "a@example.com"
    assert signup(client).status_code == 409
    client.post("/api/auth/logout", json={})
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong pass"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "A@example.com", "password": "correct horse"}).status_code == 200


def test_short_password_and_bad_email_rejected(client):
    assert client.post("/api/auth/signup", json={"name": "A", "email": "x@y.z", "password": "short"}).status_code == 422
    assert client.post("/api/auth/signup", json={"name": "A", "email": "nope", "password": "longenough"}).status_code == 422


def test_writes_must_be_json(client):
    assert client.post("/api/auth/demo", content="x", headers={"content-type": "text/plain"}).status_code == 415


def test_demo_account_gets_private_samples(client):
    r = client.post("/api/auth/demo", json={})
    assert r.status_code == 201 and r.json()["is_demo"]
    tickets = client.get("/api/tickets").json()
    assert len(tickets) >= 10 and {t["status"] for t in tickets} == {"needs_human", "auto_answered"}
    other = TestClient(client.app)
    signup(other, "b@example.com")
    assert other.get("/api/tickets").json() == []                 # demo data is private
    assert other.get(f"/api/tickets/{tickets[0]['id']}").status_code == 404


def test_create_ticket_runs_triage_and_respects_limit(client):
    signup(client)
    r = client.post("/api/tickets", json={"text": "Tracking says delivered but it never arrived, I will sue"})
    assert r.status_code == 201
    t = r.json()
    assert t["status"] == "needs_human" and t["ai_reason"] == "legal_or_safety" and t["ai_layer"] == 1 and t["draft"]
    client.post("/api/tickets", json={"text": "where is my parcel"})
    client.post("/api/tickets", json={"text": "where is my parcel please"})
    assert client.post("/api/tickets", json={"text": "one more"}).status_code == 429


def test_actions_and_override_stats(client):
    client.post("/api/auth/demo", json={})
    tickets = client.get("/api/tickets").json()
    esc = [t for t in tickets if t["status"] == "needs_human"]
    auto = [t for t in tickets if t["status"] == "auto_answered"]
    r = client.post(f"/api/tickets/{esc[0]['id']}/actions", json={"kind": "send_draft"})
    assert r.status_code == 201 and r.json()["status"] == "resolved" and r.json()["final_reply"]
    assert client.post(f"/api/tickets/{esc[0]['id']}/actions", json={"kind": "send_draft"}).status_code == 409
    assert client.post(f"/api/tickets/{esc[1]['id']}/actions", json={"kind": "send_edited"}).status_code == 409
    client.post(f"/api/tickets/{esc[1]['id']}/actions", json={"kind": "not_needed_human"})
    r = client.post(f"/api/tickets/{auto[0]['id']}/actions", json={"kind": "should_have_escalated", "note": "angry"})
    assert r.json()["status"] == "needs_human" and r.json()["overridden"]
    s = client.get("/api/stats").json()
    assert s["reviewed"] == 3 and s["overrides"] == 2 and abs(s["override_rate"] - 2 / 3) < 1e-9
    assert s["total"] == len(tickets) and s["auto"] + s["escalated"] == s["total"]
    assert client.get("/api/tickets?status=resolved").json()[0]["status"] == "resolved"
    assert client.get("/api/tickets?status=bogus").status_code == 422


def test_old_demo_accounts_are_cleaned_up(client):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import func, select

    from server.models import Ticket, User
    client.post("/api/auth/demo", json={})
    db = next(client.app.state.db.session())
    old = db.scalar(select(User))
    old_email = old.email
    old.created_at = datetime.now(timezone.utc) - timedelta(hours=48)
    db.commit()
    db.close()
    TestClient(client.app).post("/api/auth/demo", json={})
    fresh = next(client.app.state.db.session())
    # SQLite may reuse the id for the new demo user, so check by email and by ticket count
    assert fresh.scalar(select(User).where(User.email == old_email)) is None
    assert fresh.scalar(select(func.count()).select_from(User)) == 1
    from server.services import _samples
    assert fresh.scalar(select(func.count()).select_from(Ticket)) == len(_samples())  # old demo's tickets gone
