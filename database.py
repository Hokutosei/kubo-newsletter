"""
Database module for Kubo Newsletter Generator.
Uses psycopg2 to connect to Citus (PostgreSQL) for persistent history storage.
All DDL uses IF NOT EXISTS to avoid destructive actions.
"""
import os
import json
import psycopg2
from psycopg2.extras import Json


def _get_connection_params():
    """Get DB connection parameters from environment."""
    return {
        "host": os.getenv("DB_HOST", "192.168.10.20"),
        "port": int(os.getenv("DB_PORT", "30526")),
        "dbname": os.getenv("DB_NAME", "kubo_newsletter"),
        "user": os.getenv("DB_USER", "citus"),
        "password": os.getenv("DB_PASSWORD", "citus-test-pass"),
        "sslmode": os.getenv("DB_SSLMODE", "disable"),
    }


def _get_admin_connection():
    """Connect to the default 'citus' database for admin operations (CREATE DATABASE)."""
    params = _get_connection_params()
    params["dbname"] = "citus"  # Connect to default DB for admin
    conn = psycopg2.connect(**params)
    conn.autocommit = True  # Required for CREATE DATABASE
    return conn


def _get_connection():
    """Connect to the kubo_newsletter database."""
    params = _get_connection_params()
    return psycopg2.connect(**params)


def init_db():
    """
    Initialize the database:
    1. Create the kubo_newsletter database if it doesn't exist.
    2. Create the newsletter_history table if it doesn't exist.
    Non-destructive: never drops existing databases or tables.
    """
    db_name = os.getenv("DB_NAME", "kubo_newsletter")

    # Step 1: Create database if not exists
    admin_conn = _get_admin_connection()
    try:
        cur = admin_conn.cursor()
        # Check if DB exists
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
        if not cur.fetchone():
            cur.execute(f'CREATE DATABASE "{db_name}"')
            print(f"Database '{db_name}' created.")
        else:
            print(f"Database '{db_name}' already exists.")
        cur.close()
    finally:
        admin_conn.close()

    # Step 2: Create table if not exists
    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS newsletter_history (
                id              VARCHAR(32) PRIMARY KEY,
                timestamp       TIMESTAMP NOT NULL DEFAULT NOW(),
                subject         TEXT NOT NULL,
                campaign_name   VARCHAR(255) NOT NULL,
                body_markdown   TEXT NOT NULL,
                body_html       TEXT NOT NULL,
                image_paths     JSONB NOT NULL DEFAULT '[]'::jsonb
            )
        """)
        conn.commit()
        print("Table 'newsletter_history' ready.")
        cur.close()
    finally:
        conn.close()


def save_history(entry_id: str, subject: str, campaign_name: str,
                 body_markdown: str, body_html: str, image_paths: list):
    """Save or update a newsletter generation in history."""
    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO newsletter_history (id, subject, campaign_name, body_markdown, body_html, image_paths)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                subject = EXCLUDED.subject,
                campaign_name = EXCLUDED.campaign_name,
                body_markdown = EXCLUDED.body_markdown,
                body_html = EXCLUDED.body_html,
                image_paths = EXCLUDED.image_paths
        """, (entry_id, subject, campaign_name, body_markdown, body_html, Json(image_paths)))
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return {
        "id": entry_id,
        "subject": subject,
        "campaign_name": campaign_name,
        "body_markdown": body_markdown,
        "body_html": body_html,
        "image_paths": image_paths,
    }


def load_history_list():
    """Load all history entries sorted by timestamp descending (lightweight — no body fields)."""
    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, timestamp, subject, campaign_name, image_paths
            FROM newsletter_history
            ORDER BY timestamp DESC
        """)
        rows = cur.fetchall()
        entries = []
        for row in rows:
            entries.append({
                "id": row[0],
                "timestamp": row[1].isoformat() if row[1] else "",
                "subject": row[2],
                "campaign_name": row[3],
                "image_paths": row[4] if row[4] else [],
            })
        cur.close()
        return entries
    finally:
        conn.close()


def load_history_entry(entry_id: str):
    """Load a single history entry by ID (full row including body fields)."""
    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, timestamp, subject, campaign_name, body_markdown, body_html, image_paths
            FROM newsletter_history
            WHERE id = %s
        """, (entry_id,))
        row = cur.fetchone()
        cur.close()
        if not row:
            return None
        return {
            "id": row[0],
            "timestamp": row[1].isoformat() if row[1] else "",
            "subject": row[2],
            "campaign_name": row[3],
            "body_markdown": row[4],
            "body_html": row[5],
            "image_paths": row[6] if row[6] else [],
        }
    finally:
        conn.close()


def delete_history_entry(entry_id: str):
    """Delete a history entry by ID."""
    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM newsletter_history WHERE id = %s", (entry_id,))
        conn.commit()
        cur.close()
    finally:
        conn.close()


def check_db_health():
    """Quick health check — returns True if DB is reachable."""
    try:
        conn = _get_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1")
        cur.close()
        conn.close()
        return True
    except Exception:
        return False
