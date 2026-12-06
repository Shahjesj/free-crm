"""Seed the CRM database with sample data."""
import sys

from app.db import seed

if __name__ == "__main__":
    seed()
    print("Seeded: 15 contacts, 8 companies, 10 deals, 8 activities.")
