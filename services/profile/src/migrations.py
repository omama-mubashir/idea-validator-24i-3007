"""Idempotent SQL migrations for Postgres (and SQLite test fallback) matching Guide Fig 1."""

from __future__ import annotations

MIGRATIONS_POSTGRES: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS profiles (
        user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        skills_json TEXT NOT NULL,
        hours_per_week REAL NOT NULL,
        weeks_available INTEGER NOT NULL,
        team_size INTEGER NOT NULL,
        compute TEXT NOT NULL,
        goal TEXT NOT NULL,
        interests_json TEXT NOT NULL,
        profile_version INTEGER NOT NULL DEFAULT 1,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS ideas (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        source TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS idea_versions (
        id TEXT PRIMARY KEY,
        idea_id TEXT NOT NULL REFERENCES ideas(id) ON DELETE CASCADE,
        version INTEGER NOT NULL,
        text TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(idea_id, version)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS verdicts (
        id TEXT PRIMARY KEY,
        version_id TEXT NOT NULL REFERENCES idea_versions(id) ON DELETE CASCADE,
        run_id TEXT NOT NULL,
        verdict TEXT NOT NULL,
        stability TEXT NOT NULL,
        score REAL NOT NULL,
        confidence REAL NOT NULL,
        payload_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS dimension_scores (
        id TEXT PRIMARY KEY,
        verdict_id TEXT NOT NULL REFERENCES verdicts(id) ON DELETE CASCADE,
        dimension TEXT NOT NULL,
        score REAL NOT NULL,
        conf REAL NOT NULL,
        evidence_json TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS approvals (
        id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL,
        action TEXT NOT NULL,
        decision TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS traces_index (
        run_id TEXT PRIMARY KEY,
        cost REAL NOT NULL DEFAULT 0.0,
        latency_ms REAL NOT NULL DEFAULT 0.0,
        status TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS conversations (
        id TEXT PRIMARY KEY,
        idea_id TEXT NOT NULL REFERENCES ideas(id) ON DELETE CASCADE,
        turns_json TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
)
