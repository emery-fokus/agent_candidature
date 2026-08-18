"""État local (SQLite) : dédup des mails traités + suivi des candidatures.

Le Google Sheet est le journal visible par l'utilisateur ; cette base locale
est la source de vérité opérationnelle utilisée par l'agent pour retrouver
quelle ligne du Sheet correspond à quelle candidature.
"""
from __future__ import annotations

import os
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone


def normalize(text: str | None) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def init_db(path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS processed_emails (
            message_id TEXT PRIMARY KEY,
            email_type TEXT,
            processed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT,
            company_norm TEXT,
            role TEXT,
            role_norm TEXT,
            status TEXT,
            sheet_row INTEGER,
            offer_link TEXT,
            cv_path TEXT,
            created_at TEXT,
            updated_at TEXT
        );
        """
    )
    conn.commit()
    return conn


def is_email_processed(conn: sqlite3.Connection, message_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM processed_emails WHERE message_id = ?", (message_id,)
    ).fetchone()
    return row is not None


def mark_email_processed(conn: sqlite3.Connection, message_id: str, email_type: str) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO processed_emails (message_id, email_type, processed_at) "
        "VALUES (?, ?, ?)",
        (message_id, email_type, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()


def find_existing_application(
    conn: sqlite3.Connection, company: str, role: str, statuses: list[str]
) -> sqlite3.Row | None:
    """Match exact/quasi-exact local, utilisé pour éviter les doublons d'offres."""
    company_norm = normalize(company)
    role_norm = normalize(role)
    placeholders = ",".join("?" for _ in statuses)
    rows = conn.execute(
        f"SELECT * FROM applications WHERE status IN ({placeholders})", statuses
    ).fetchall()
    for row in rows:
        if row["company_norm"] == company_norm and row["role_norm"] == role_norm:
            return row
    return None


def find_candidate_applications(
    conn: sqlite3.Connection, statuses: list[str], limit: int = 30
) -> list[sqlite3.Row]:
    placeholders = ",".join("?" for _ in statuses)
    return conn.execute(
        f"SELECT * FROM applications WHERE status IN ({placeholders}) "
        "ORDER BY updated_at DESC LIMIT ?",
        (*statuses, limit),
    ).fetchall()


def add_application(
    conn: sqlite3.Connection,
    company: str,
    role: str,
    status: str,
    sheet_row: int,
    offer_link: str | None,
    cv_path: str | None,
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    cur = conn.execute(
        "INSERT INTO applications "
        "(company, company_norm, role, role_norm, status, sheet_row, offer_link, cv_path, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            company,
            normalize(company),
            role,
            normalize(role),
            status,
            sheet_row,
            offer_link,
            cv_path,
            now,
            now,
        ),
    )
    conn.commit()
    return cur.lastrowid


def update_application_status(conn: sqlite3.Connection, app_id: int, status: str) -> None:
    conn.execute(
        "UPDATE applications SET status = ?, updated_at = ? WHERE id = ?",
        (status, datetime.now(timezone.utc).isoformat(), app_id),
    )
    conn.commit()
