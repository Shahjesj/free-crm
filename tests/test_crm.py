"""Tests for Free CRM. Uses a temp SQLite DB via CRM_DB env var."""
import os
import tempfile

import pytest
from fastapi.testclient import TestClient

tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
tmp.close()
os.environ["CRM_DB"] = tmp.name

from app.db import init_db, seed  # noqa: E402
from app.main import app  # noqa: E402

init_db(tmp.name)
seed(tmp.name)

client = TestClient(app)


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_seed_counts():
    assert len(client.get("/api/contacts").json()) == 15
    assert len(client.get("/api/companies").json()) == 8
    assert len(client.get("/api/deals").json()) == 10


def test_dashboard_pipeline_and_win_rate():
    d = client.get("/api/dashboard").json()
    # Open deals: 2800+4500+5200+6800+7400+950+3100 = 30,750
    assert d["pipeline_value"] == 30750
    # Won 2, Lost 1 -> 2/3 = 66.7%
    assert d["win_rate"] == 66.7
    assert d["won_value"] == 4700
    assert d["total_contacts"] == 15
    assert d["deals_by_stage"]["Proposal"]["count"] == 2


def test_contact_search_and_tag_filter():
    assert len(client.get("/api/contacts?q=asha").json()) == 1
    assert len(client.get("/api/contacts?tag=hot").json()) == 4
    assert client.get("/api/contacts?q=zzz-no-such-name").json() == []


def test_contact_crud():
    r = client.post("/api/contacts", json={"name": "Test Person", "email": "test@example.com", "phone": "123"})
    assert r.status_code == 201
    cid = r.json()["id"]
    assert client.get(f"/api/contacts/{cid}").json()["name"] == "Test Person"
    r = client.put(f"/api/contacts/{cid}", json={"name": "Test Person", "email": "test@example.com", "job_title": "CTO"})
    assert r.json()["job_title"] == "CTO"
    assert client.delete(f"/api/contacts/{cid}").json()["deleted"] == cid
    assert client.get(f"/api/contacts/{cid}").status_code == 404


def test_invalid_email_rejected():
    assert client.post("/api/contacts", json={"name": "Bad", "email": "not-an-email"}).status_code == 422


def test_deal_stage_validation_and_move():
    r = client.post("/api/deals", json={"title": "Bad stage", "value": 100, "stage": "Dreaming"})
    assert r.status_code == 400
    deal = client.get("/api/deals?stage=Lead").json()[0]
    r = client.put(f"/api/deals/{deal['id']}", json={**deal, "stage": "Won"})
    assert r.json()["stage"] == "Won"
    # move it back so other tests keep seed values
    client.put(f"/api/deals/{deal['id']}", json={**deal, "stage": "Lead"})


def test_deal_filter_by_stage():
    assert len(client.get("/api/deals?stage=Won").json()) == 2
    assert len(client.get("/api/deals?stage=Lost").json()) == 1


def test_company_crud():
    r = client.post("/api/companies", json={"name": "Acme Ltd", "industry": "Tech", "city": "London"})
    assert r.status_code == 201
    assert client.get(f"/api/companies/{r.json()['id']}").json()["name"] == "Acme Ltd"


def test_activities_logged_and_listed():
    contact = client.get("/api/contacts?q=asha").json()[0]
    r = client.post("/api/activities", json={"kind": "call", "subject": "Demo call", "contact_id": contact["id"]})
    assert r.status_code == 201
    acts = client.get(f"/api/activities?contact_id={contact['id']}").json()
    assert any(a["subject"] == "Demo call" for a in acts)
    assert client.post("/api/activities", json={"kind": "smoke-signal", "subject": "x"}).status_code == 400


def test_csv_export():
    r = client.get("/api/export/contacts")
    assert r.status_code == 200
    assert "asha@brightsmile.example" in r.text
    assert r.text.splitlines()[0].startswith("id,name,email")


def test_csv_import_skips_duplicates():
    csv_text = "name,email,phone,job_title,tags\nNew Person,new@example.com,555,Manager,lead\nAsha Verma,asha@brightsmile.example,555,,hot\n"
    r = client.post("/api/import/contacts", files={"file": ("contacts.csv", csv_text, "text/csv")})
    assert r.json()["imported"] == 1
    assert len(client.get("/api/contacts?q=new@example.com").json()) == 1


def test_homepage_renders():
    r = client.get("/")
    assert r.status_code == 200
    assert "Free CRM" in r.text
    assert "Pipeline" in r.text
