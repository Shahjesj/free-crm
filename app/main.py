"""Free CRM — FastAPI app. Original code, not affiliated with HubSpot."""
import csv
import io
import os
import sqlite3

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field

from app.db import STAGES, connect, export_csv, init_db, row_to_dict, seed

app = FastAPI(title="Free CRM", description="Free, local CRM — contacts, companies, deals, activities.")

STATIC_DIR = os.path.join(os.path.dirname(__file__), "..", "static")


@app.on_event("startup")
def startup():
    init_db()
    seed()


def _get_or_404(table, item_id):
    conn = connect()
    row = conn.execute(f"SELECT * FROM {table} WHERE id=?", (item_id,)).fetchone()
    conn.close()
    if row is None:
        raise HTTPException(404, f"{table[:-1]} not found")
    return row_to_dict(row)


# ---------- models ----------
class CompanyIn(BaseModel):
    name: str
    industry: str = ""
    website: str = ""
    city: str = ""


class ContactIn(BaseModel):
    name: str
    email: EmailStr
    phone: str = ""
    company_id: int | None = None
    job_title: str = ""
    tags: str = ""
    notes: str = ""


class DealIn(BaseModel):
    title: str
    contact_id: int | None = None
    company_id: int | None = None
    value: float = Field(ge=0, default=0)
    currency: str = "USD"
    stage: str = "Lead"
    expected_close: str = ""


class ActivityIn(BaseModel):
    kind: str
    subject: str
    notes: str = ""
    contact_id: int | None = None
    deal_id: int | None = None
    happened_on: str = ""


# ---------- helpers ----------
def _insert(table, data):
    cols = ", ".join(data.keys())
    marks = ", ".join("?" * len(data))
    conn = connect()
    cur = conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(data.values()))
    conn.commit()
    row = conn.execute(f"SELECT * FROM {table} WHERE id=?", (cur.lastrowid,)).fetchone()
    conn.close()
    return row_to_dict(row)


def _update(table, item_id, data):
    _get_or_404(table, item_id)
    sets = ", ".join(f"{k}=?" for k in data)
    conn = connect()
    conn.execute(f"UPDATE {table} SET {sets} WHERE id=?", (*data.values(), item_id))
    conn.commit()
    row = conn.execute(f"SELECT * FROM {table} WHERE id=?", (item_id,)).fetchone()
    conn.close()
    return row_to_dict(row)


def _delete(table, item_id):
    _get_or_404(table, item_id)
    conn = connect()
    conn.execute(f"DELETE FROM {table} WHERE id=?", (item_id,))
    conn.commit()
    conn.close()
    return {"deleted": item_id}


# ---------- pages / health ----------
@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def home():
    with open(os.path.join(STATIC_DIR, "index.html")) as f:
        return f.read()


# ---------- dashboard ----------
@app.get("/api/dashboard")
def dashboard():
    conn = connect()
    deals = conn.execute("SELECT stage, value FROM deals").fetchall()
    contacts = conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
    companies = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    recent = conn.execute(
        "SELECT * FROM activities ORDER BY id DESC LIMIT 8"
    ).fetchall()
    conn.close()
    by_stage = {s: {"count": 0, "value": 0.0} for s in STAGES}
    pipeline = 0.0
    won = lost = 0
    for d in deals:
        by_stage[d["stage"]]["count"] += 1
        by_stage[d["stage"]]["value"] += d["value"]
        if d["stage"] in ("Lead", "Contacted", "Proposal", "Negotiation"):
            pipeline += d["value"]
        elif d["stage"] == "Won":
            won += 1
        elif d["stage"] == "Lost":
            lost += 1
    closed = won + lost
    return {
        "total_contacts": contacts,
        "total_companies": companies,
        "total_deals": len(deals),
        "pipeline_value": round(pipeline, 2),
        "won_value": round(by_stage["Won"]["value"], 2),
        "win_rate": round(100 * won / closed, 1) if closed else 0.0,
        "deals_by_stage": by_stage,
        "recent_activity": [row_to_dict(r) for r in recent],
    }


# ---------- contacts ----------
@app.get("/api/contacts")
def list_contacts(q: str = Query(""), tag: str = Query("")):
    conn = connect()
    rows = conn.execute(
        "SELECT c.*, co.name AS company_name FROM contacts c "
        "LEFT JOIN companies co ON c.company_id = co.id ORDER BY c.name"
    ).fetchall()
    conn.close()
    out = [row_to_dict(r) for r in rows]
    if q:
        ql = q.lower()
        out = [c for c in out if ql in c["name"].lower() or ql in c["email"].lower()
               or ql in (c.get("company_name") or "").lower()]
    if tag:
        out = [c for c in out if tag.lower() in (c.get("tags") or "").lower()]
    return out


@app.post("/api/contacts", status_code=201)
def create_contact(body: ContactIn):
    return _insert("contacts", body.model_dump())


@app.get("/api/contacts/{contact_id}")
def get_contact(contact_id: int):
    return _get_or_404("contacts", contact_id)


@app.put("/api/contacts/{contact_id}")
def update_contact(contact_id: int, body: ContactIn):
    return _update("contacts", contact_id, body.model_dump())


@app.delete("/api/contacts/{contact_id}")
def delete_contact(contact_id: int):
    return _delete("contacts", contact_id)


@app.get("/api/contacts/{contact_id}/activities")
def contact_activities(contact_id: int):
    _get_or_404("contacts", contact_id)
    conn = connect()
    rows = conn.execute(
        "SELECT * FROM activities WHERE contact_id=? ORDER BY id DESC", (contact_id,)
    ).fetchall()
    conn.close()
    return [row_to_dict(r) for r in rows]


# ---------- companies ----------
@app.get("/api/companies")
def list_companies():
    conn = connect()
    rows = conn.execute("SELECT * FROM companies ORDER BY name").fetchall()
    conn.close()
    return [row_to_dict(r) for r in rows]


@app.post("/api/companies", status_code=201)
def create_company(body: CompanyIn):
    return _insert("companies", body.model_dump())


@app.get("/api/companies/{company_id}")
def get_company(company_id: int):
    return _get_or_404("companies", company_id)


# ---------- deals ----------
@app.get("/api/deals")
def list_deals(stage: str = Query("")):
    conn = connect()
    rows = conn.execute(
        "SELECT d.*, c.name AS contact_name, co.name AS company_name FROM deals d "
        "LEFT JOIN contacts c ON d.contact_id = c.id "
        "LEFT JOIN companies co ON d.company_id = co.id ORDER BY d.value DESC"
    ).fetchall()
    conn.close()
    out = [row_to_dict(r) for r in rows]
    if stage:
        out = [d for d in out if d["stage"] == stage]
    return out


@app.post("/api/deals", status_code=201)
def create_deal(body: DealIn):
    if body.stage not in STAGES:
        raise HTTPException(400, f"stage must be one of {STAGES}")
    return _insert("deals", body.model_dump())


@app.get("/api/deals/{deal_id}")
def get_deal(deal_id: int):
    return _get_or_404("deals", deal_id)


@app.put("/api/deals/{deal_id}")
def update_deal(deal_id: int, body: DealIn):
    if body.stage not in STAGES:
        raise HTTPException(400, f"stage must be one of {STAGES}")
    return _update("deals", deal_id, body.model_dump())


@app.delete("/api/deals/{deal_id}")
def delete_deal(deal_id: int):
    return _delete("deals", deal_id)


# ---------- activities ----------
@app.get("/api/activities")
def list_activities(contact_id: int | None = None, deal_id: int | None = None):
    conn = connect()
    sql = "SELECT * FROM activities"
    params = []
    where = []
    if contact_id is not None:
        where.append("contact_id=?")
        params.append(contact_id)
    if deal_id is not None:
        where.append("deal_id=?")
        params.append(deal_id)
    if where:
        sql += " WHERE " + " AND ".join(where)
    rows = conn.execute(sql + " ORDER BY id DESC", params).fetchall()
    conn.close()
    return [row_to_dict(r) for r in rows]


@app.post("/api/activities", status_code=201)
def create_activity(body: ActivityIn):
    if body.kind not in ("call", "email", "meeting", "note"):
        raise HTTPException(400, "kind must be call, email, meeting or note")
    data = body.model_dump()
    if not data["happened_on"]:
        from datetime import date

        data["happened_on"] = date.today().isoformat()
    return _insert("activities", data)


# ---------- CSV import / export ----------
@app.get("/api/export/{table}", response_class=PlainTextResponse)
def export_table(table: str):
    if table not in ("contacts", "companies", "deals", "activities"):
        raise HTTPException(400, "unknown table")
    return export_csv(table)


@app.post("/api/import/contacts")
async def import_contacts(file: UploadFile = File(...)):
    text = (await file.read()).decode("utf-8", errors="ignore")
    reader = csv.DictReader(io.StringIO(text))
    added = 0
    for row in reader:
        name = (row.get("name") or "").strip()
        email = (row.get("email") or "").strip()
        if not name or not email:
            continue
        conn = connect()
        exists = conn.execute("SELECT id FROM contacts WHERE email=?", (email,)).fetchone()
        conn.close()
        if exists:
            continue
        _insert("contacts", {
            "name": name, "email": email,
            "phone": (row.get("phone") or "").strip(),
            "company_id": None,
            "job_title": (row.get("job_title") or "").strip(),
            "tags": (row.get("tags") or "").strip(),
            "notes": "",
        })
        added += 1
    return {"imported": added}
