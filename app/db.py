"""Free CRM — a free, local CRM. Original code, not affiliated with HubSpot."""
import csv
import io
import os
import sqlite3
from datetime import date

DB_PATH = os.environ.get("CRM_DB", os.path.join(os.path.dirname(__file__), "..", "data", "crm.db"))

STAGES = ["Lead", "Contacted", "Proposal", "Negotiation", "Won", "Lost"]
OPEN_STAGES = ["Lead", "Contacted", "Proposal", "Negotiation"]


def connect(db_path=None):
    path = db_path or DB_PATH
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path=None):
    conn = connect(db_path)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            industry TEXT DEFAULT '',
            website TEXT DEFAULT '',
            city TEXT DEFAULT '',
            created_at TEXT DEFAULT (date('now'))
        );
        CREATE TABLE IF NOT EXISTS contacts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT DEFAULT '',
            company_id INTEGER REFERENCES companies(id) ON DELETE SET NULL,
            job_title TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT (date('now'))
        );
        CREATE TABLE IF NOT EXISTS deals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            contact_id INTEGER REFERENCES contacts(id) ON DELETE SET NULL,
            company_id INTEGER REFERENCES companies(id) ON DELETE SET NULL,
            value REAL NOT NULL DEFAULT 0,
            currency TEXT DEFAULT 'USD',
            stage TEXT NOT NULL DEFAULT 'Lead',
            expected_close TEXT DEFAULT '',
            created_at TEXT DEFAULT (date('now'))
        );
        CREATE TABLE IF NOT EXISTS activities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            subject TEXT NOT NULL,
            notes TEXT DEFAULT '',
            contact_id INTEGER REFERENCES contacts(id) ON DELETE CASCADE,
            deal_id INTEGER REFERENCES deals(id) ON DELETE CASCADE,
            happened_on TEXT DEFAULT (date('now'))
        );
        """
    )
    conn.commit()
    conn.close()


def row_to_dict(row):
    return dict(row) if row is not None else None


def seed(db_path=None):
    """Seed with 15 contacts, 8 companies, 10 deals and activities."""
    init_db(db_path)
    conn = connect(db_path)
    if conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]:
        conn.close()
        return
    companies = [
        ("BrightSmile Dental", "Healthcare", "brightsmile.example", "Chicago"),
        ("Canterbury Bakery", "Food & Drink", "canterburybakery.example", "Canterbury"),
        ("Northwind Traders", "Retail", "northwind.example", "Leeds"),
        ("PixelForge Studio", "Design", "pixelforge.example", "Manchester"),
        ("GreenLeaf Fitness", "Fitness", "greenleaf.example", "Bristol"),
        ("Harbour Hotels", "Hospitality", "harbourhotels.example", "Brighton"),
        ("SwiftLogistics Ltd", "Logistics", "swiftlogistics.example", "Birmingham"),
        ("Bloom & Co Florists", "Retail", "bloomco.example", "Maidstone"),
    ]
    comp_ids = {}
    for c in companies:
        cur = conn.execute(
            "INSERT INTO companies (name, industry, website, city) VALUES (?,?,?,?)", c
        )
        comp_ids[c[0]] = cur.lastrowid
    contacts = [
        ("Asha Verma", "asha@brightsmile.example", "+1 312 555 0142", "BrightSmile Dental", "Practice Manager", "dentist,hot"),
        ("Peter Jordan", "peter@northwind.example", "+44 113 555 0180", "Northwind Traders", "Owner", "plumbing,lead"),
        ("Mina Das", "mina@pixelforge.example", "+44 161 555 0117", "PixelForge Studio", "Creative Director", "design,hot"),
        ("Ravi Kumar", "ravi@greenleaf.example", "+44 117 555 0129", "GreenLeaf Fitness", "Founder", "fitness"),
        ("Sarah Collins", "sarah@harbourhotels.example", "+44 1273 555 0164", "Harbour Hotels", "Marketing Lead", "hospitality,hot"),
        ("Tom Baker", "tom@swiftlogistics.example", "+44 121 555 0133", "SwiftLogistics Ltd", "Operations Manager", "logistics"),
        ("Emma Wilson", "emma@bloomco.example", "+44 1622 555 0151", "Bloom & Co Florists", "Owner", "florist"),
        ("James Carter", "james@canterburybakery.example", "+44 1227 555 0172", "Canterbury Bakery", "Owner", "bakery,hot"),
        ("Priya Nair", "priya@brightsmile.example", "+1 312 555 0143", "BrightSmile Dental", "Reception Lead", "dentist"),
        ("David Osei", "david@northwind.example", "+44 113 555 0181", "Northwind Traders", "Sales Manager", "retail"),
        ("Laura Chen", "laura@pixelforge.example", "+44 161 555 0118", "PixelForge Studio", "Project Manager", "design"),
        ("Omar Haddad", "omar@harbourhotels.example", "+44 1273 555 0165", "Harbour Hotels", "General Manager", "hospitality"),
        ("Grace Patel", "grace@greenleaf.example", "+44 117 555 0130", "GreenLeaf Fitness", "Head Coach", "fitness"),
        ("Ben Wright", "ben@swiftlogistics.example", "+44 121 555 0134", "SwiftLogistics Ltd", "Fleet Manager", "logistics"),
        ("Nina Rossi", "nina@bloomco.example", "+44 1622 555 0152", "Bloom & Co Florists", "Events Lead", "florist"),
    ]
    contact_ids = {}
    for name, email, phone, company, title, tags in contacts:
        cur = conn.execute(
            "INSERT INTO contacts (name, email, phone, company_id, job_title, tags) VALUES (?,?,?,?,?,?)",
            (name, email, phone, comp_ids[company], title, tags),
        )
        contact_ids[name] = cur.lastrowid
    deals = [
        ("Website + booking tool", "Asha Verma", "BrightSmile Dental", 3500, "Won", "2026-11-20"),
        ("Bakery promo video", "James Carter", "Canterbury Bakery", 1200, "Won", "2026-11-28"),
        ("New store website", "Peter Jordan", "Northwind Traders", 2800, "Negotiation", "2026-12-15"),
        ("Brand redesign", "Mina Das", "PixelForge Studio", 4500, "Proposal", "2026-12-20"),
        ("Member app", "Ravi Kumar", "GreenLeaf Fitness", 5200, "Contacted", "2027-01-10"),
        ("Booking system", "Sarah Collins", "Harbour Hotels", 6800, "Proposal", "2026-12-18"),
        ("Fleet dashboard", "Tom Baker", "SwiftLogistics Ltd", 7400, "Lead", "2027-01-25"),
        ("Wedding season campaign", "Emma Wilson", "Bloom & Co Florists", 950, "Contacted", "2026-12-12"),
        ("Online ordering", "James Carter", "Canterbury Bakery", 1800, "Lost", "2026-11-15"),
        ("Loyalty programme", "Omar Haddad", "Harbour Hotels", 3100, "Lead", "2027-01-05"),
    ]
    deal_ids = {}
    for title, contact, company, value, stage, close in deals:
        cur = conn.execute(
            "INSERT INTO deals (title, contact_id, company_id, value, stage, expected_close) VALUES (?,?,?,?,?,?)",
            (title, contact_ids[contact], comp_ids[company], value, stage, close),
        )
        deal_ids[title] = cur.lastrowid
    activities = [
        ("call", "Intro call — booking tool", "Asha wants online booking for patients.", "Asha Verma", "Website + booking tool"),
        ("email", "Sent proposal", "Sent the £90 mockup proposal.", "Peter Jordan", "New store website"),
        ("meeting", "Design review", "Reviewed homepage mockups with Mina.", "Mina Das", "Brand redesign"),
        ("call", "Follow-up — member app", "Ravi asked for a quote by Friday.", "Ravi Kumar", "Member app"),
        ("email", "Sent demo link", "Sent the booking bot demo to Sarah.", "Sarah Collins", "Booking system"),
        ("call", "Discovery call", "Tom described the fleet tracking problem.", "Tom Baker", "Fleet dashboard"),
        ("meeting", "Bakery shoot planning", "Planned the promo video shoot.", "James Carter", "Bakery promo video"),
        ("email", "Thank-you note", "Thanked Emma for the referral.", "Emma Wilson", "Wedding season campaign"),
    ]
    for kind, subject, notes, contact, deal in activities:
        conn.execute(
            "INSERT INTO activities (kind, subject, notes, contact_id, deal_id) VALUES (?,?,?,?,?)",
            (kind, subject, notes, contact_ids[contact], deal_ids[deal]),
        )
    conn.commit()
    conn.close()


def export_csv(table, db_path=None):
    conn = connect(db_path)
    rows = conn.execute(f"SELECT * FROM {table}").fetchall()
    conn.close()
    buf = io.StringIO()
    if rows:
        writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        for r in rows:
            writer.writerow(dict(r))
    return buf.getvalue()
