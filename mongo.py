"""
mongo.py - shared, non-personal data in MongoDB Atlas (the cloud database).

Data classification: everything about a person (accounts, cases, notes and the
audit log) stays in the SQLite files (db.py). MongoDB only holds information
that anyone may see, such as help articles and useful support links (SR24).
The connection string contains a password, so it is read from the MONGODB_URI
environment variable and never written in the code.
"""
from datetime import datetime, timezone

import click
from bson import ObjectId
from flask import current_app
from flask.cli import with_appcontext
from pymongo import ASCENDING, MongoClient

CATEGORIES = ("Academic", "Financial", "Wellbeing", "Disability", "Accommodation", "Other")

# Starter resources for "flask --app app seed-resources": public pages only, no personal data
STARTER_RESOURCES = [
    {"title": "Student finance", "category": "Financial",
     "summary": "Loans, grants and how to apply.", "url": "https://www.gov.uk/student-finance"},
    {"title": "Disabled Students' Allowance", "category": "Disability",
     "summary": "Extra support for study costs linked to a disability or health condition.",
     "url": "https://www.gov.uk/disabled-students-allowance-dsa"},
    {"title": "NHS mental health services", "category": "Wellbeing",
     "summary": "Where to find mental health help, including urgent support.",
     "url": "https://www.nhs.uk/mental-health/"},
    {"title": "Shelter housing advice", "category": "Accommodation",
     "summary": "Advice on renting, deposits and housing problems.",
     "url": "https://england.shelter.org.uk/"},
]

def get_mongo():
        """Return the shared MongoDB database. A single client is utilised across the entire application."""
        client = current_app.extensions.get("mongo_client")
        if client is None:
                uri = current_app.config.get("MONGODB_URI")
                if not uri:
                        raise RuntimeError ("Set MONGODB_URI (your Atlas connection string) to use MongoDB.")
                # mongodb+srv:// connections use TLS automatically; give up after 5 seconds, not 30
                client = MongoClient(uri, serverSelectionTimeoutMS=5000, appname="student-support-hub")
                current_app.extensions["mongo_client"] = client
        return client[current_app.config["MONGODB_DB"]]


def clean_text(value, field, max_length):
    """Only plain text is passed to MongoDB. A dictionary like {"$ne": ""} or any value
        starting with $ may be interpreted as a query operator (NoSQL injection), so both are
        rejected (SR24)."""
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text.")
    value = value.strip()
    if not value or len(value) > max_length:
        raise ValueError(f"{field} must be 1-{max_length} characters.")
    if value.startswith("$"):
        raise ValueError(f"{field} cannot start with $.")
    return value


def list_resources(category=None):
    """Return every help resource, or only those in one category. The search filter is
    built by the app itself, never directly from what the user typed."""

    query = {"category": category} if category in CATEGORIES else {}
    rows = get_mongo().resources.find(query, {"title": 1, "category": 1, "summary": 1, "url": 1})
    return [dict(row, id=str(row["_id"])) for row in rows.sort([("category", ASCENDING), ("title", ASCENDING)])]
            

def add_resource(title, category, summary, url):
    """Validate, then insert one resource. Returns the new id as text."""
    if category not in CATEGORIES:
        raise ValueError("Choose a category from the list.")
    url = clean_text(url, "Link", 300)
    if not url.startswith("https://"):
        raise ValueError("Links must start with https://")
    resource = {"title": clean_text(title, "Title", 100), "category": category,
                "summary": clean_text(summary, "Summary", 300), "url": url,
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    return str(get_mongo().resources.insert_one(resource).inserted_id)


def delete_resource(resource_id):
    """Delete by id. An id that is not a valid ObjectId is refused, not passed to MongoDB."""
    if not ObjectId.is_valid(resource_id):
        return False
    return get_mongo().resources.delete_one({"_id": ObjectId(resource_id)}).deleted_count == 1


@click.command("seed-resources")
@with_appcontext
def seed_resources_command():
    """Add the starter resources once (does nothing if resources already exist)."""
    resources = get_mongo().resources
    resources.create_index([("category", ASCENDING)])
    if resources.count_documents({}) == 0:
        for item in STARTER_RESOURCES:
            add_resource(**item)
    click.echo(f"MongoDB resources: {resources.count_documents({})}.")


def init_app(app):
    app.cli.add_command(seed_resources_command)