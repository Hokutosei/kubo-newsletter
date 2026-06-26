"""
One-time migration script: Import JSON history files to PostgreSQL database.
Run this after init_db() to migrate existing JSON files.
Does NOT delete the original JSON files (kept as backup).
"""
import os
import sys
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

from database import init_db, save_history

HISTORY_DIR = Path(__file__).parent / "history"


def migrate():
    """Import all JSON history files into the database."""
    # First, ensure DB and table exist
    init_db()

    if not HISTORY_DIR.exists():
        print("No history directory found. Nothing to migrate.")
        return

    json_files = list(HISTORY_DIR.glob("*.json"))
    if not json_files:
        print("No JSON files found in history/. Nothing to migrate.")
        return

    print(f"Found {len(json_files)} JSON file(s) to migrate...")
    migrated = 0
    errors = 0

    for filepath in json_files:
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                entry = json.load(f)
            save_history(
                entry_id=entry["id"],
                subject=entry["subject"],
                campaign_name=entry["campaign_name"],
                body_markdown=entry["body_markdown"],
                body_html=entry["body_html"],
                image_paths=entry.get("image_paths", []),
            )
            migrated += 1
            print(f"  Migrated: {entry['id']} — {entry['subject'][:50]}")
        except Exception as e:
            errors += 1
            print(f"  ERROR migrating {filepath.name}: {e}")

    print(f"\nMigration complete: {migrated} succeeded, {errors} failed.")
    print("Original JSON files are preserved in history/ as backup.")


if __name__ == "__main__":
    migrate()
