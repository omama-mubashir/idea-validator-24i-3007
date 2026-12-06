"""Repository layer for M2 (Postgres primary, SQLite fallback for isolated tests) + Redis cache."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
import uuid
from typing import Any

import psycopg
import redis

from shared.schemas import StudentProfile, VerdictResult, utc_now_iso

from .migrations import MIGRATIONS_POSTGRES


class CacheRepository:
    """Redis cache keyed with profile_version + rubric_version + weights_version."""

    def __init__(self, redis_url: str | None = None) -> None:
        self.redis_url = (redis_url if redis_url is not None else os.getenv("REDIS_URL", "")).strip()
        self._client: redis.Redis | None = None
        self._mem: dict[str, tuple[float, str]] = {}
        if self.redis_url:
            try:
                self._client = redis.Redis.from_url(self.redis_url, decode_responses=True, socket_timeout=1.5)
                self._client.ping()
            except Exception:
                self._client = None

    def is_redis_connected(self) -> bool:
        if not self._client:
            return False
        try:
            return bool(self._client.ping())
        except Exception:
            return False

    @staticmethod
    def build_verdict_key(
        idea_text: str,
        profile: StudentProfile,
        rubric_version: str = "r1",
        weights_version: str = "w1",
    ) -> str:
        sig = json.dumps(
            {
                "idea": idea_text.strip().lower(),
                "profile_version": profile.profile_version,
                "goal": profile.goal,
                "total_hours": profile.total_hours,
                "skills": sorted(profile.skills),
                "compute": profile.compute,
                "rubric": rubric_version,
                "weights": weights_version,
            },
            sort_keys=True,
        )
        digest = hashlib.sha256(sig.encode("utf-8")).hexdigest()[:16]
        return f"verdict:{digest}:pv{profile.profile_version}:{rubric_version}:{weights_version}"

    def get(self, key: str) -> dict[str, Any] | None:
        if self._client:
            try:
                raw = self._client.get(key)
                if not isinstance(raw, (str, bytes, bytearray)):
                    return None
                return dict(json.loads(raw))
            except Exception:
                pass
        entry = self._mem.get(key)
        if not entry:
            return None
        exp, raw = entry
        if time.time() > exp:
            self._mem.pop(key, None)
            return None
        return dict(json.loads(raw))

    def set(self, key: str, value: dict[str, Any], ttl_sec: int = 900) -> None:
        raw = json.dumps(value)
        if self._client:
            try:
                self._client.setex(key, ttl_sec, raw)
                return
            except Exception:
                pass
        self._mem[key] = (time.time() + ttl_sec, raw)


class DatabaseRepository:
    """Data access layer for users, profiles, ideas, versions, verdicts, approvals, traces_index."""

    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = (
            database_url if database_url is not None else os.getenv("DATABASE_URL", "")
        ).strip()
        self._sqlite_conn: sqlite3.Connection | None = None
        if not self.database_url or self.database_url.startswith("sqlite"):
            self._sqlite_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._sqlite_conn.row_factory = sqlite3.Row
        self.run_migrations()

    def _pg_conn(self) -> psycopg.Connection[Any]:
        return psycopg.connect(self.database_url, autocommit=True)

    def _exec(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        if self._sqlite_conn is not None:
            q = sql.replace("%s", "?")
            self._sqlite_conn.execute(q, params)
            self._sqlite_conn.commit()
            return
        with self._pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)

    def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        if self._sqlite_conn is not None:
            q = sql.replace("%s", "?")
            row = self._sqlite_conn.execute(q, params).fetchone()
            return dict(row) if row else None
        with self._pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
                if not row or not cur.description:
                    return None
                cols = [d.name for d in cur.description]
                return dict(zip(cols, row, strict=False))

    def _fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        if self._sqlite_conn is not None:
            q = sql.replace("%s", "?")
            rows = self._sqlite_conn.execute(q, params).fetchall()
            return [dict(r) for r in rows]
        with self._pg_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
                if not cur.description:
                    return []
                cols = [d.name for d in cur.description]
                return [dict(zip(cols, r, strict=False)) for r in rows]

    def run_migrations(self) -> None:
        for ddl in MIGRATIONS_POSTGRES:
            self._exec(ddl)

    def health_check(self) -> bool:
        row = self._fetchone("SELECT 1 AS ok")
        return bool(row and row.get("ok") == 1)

    # Users & Profiles
    def create_user(self, email: str, password_hash: str) -> dict[str, Any]:
        uid = f"u_{uuid.uuid4().hex[:8]}"
        now = utc_now_iso()
        self._exec(
            "INSERT INTO users (id, email, password_hash, created_at) VALUES (%s, %s, %s, %s)",
            (uid, email.lower(), password_hash, now),
        )
        default_profile = StudentProfile(user_id=uid)
        self.upsert_profile(default_profile)
        return {"id": uid, "email": email.lower(), "created_at": now}

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        return self._fetchone("SELECT * FROM users WHERE email = %s", (email.lower(),))

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        return self._fetchone("SELECT id, email, created_at FROM users WHERE id = %s", (user_id,))

    def get_profile(self, user_id: str) -> StudentProfile | None:
        row = self._fetchone("SELECT * FROM profiles WHERE user_id = %s", (user_id,))
        if not row:
            return None
        return StudentProfile(
            user_id=row["user_id"],
            skills=json.loads(row["skills_json"]),
            hours_per_week=float(row["hours_per_week"]),
            weeks_available=int(row["weeks_available"]),
            team_size=int(row["team_size"]),
            compute=row["compute"],
            goal=row["goal"],
            interests=json.loads(row["interests_json"]),
            profile_version=int(row["profile_version"]),
        )

    def upsert_profile(self, profile: StudentProfile) -> StudentProfile:
        existing = self.get_profile(profile.user_id)
        next_ver = (existing.profile_version + 1) if existing else 1
        now = utc_now_iso()
        if existing:
            self._exec(
                """
                UPDATE profiles
                SET skills_json = %s, hours_per_week = %s, weeks_available = %s,
                    team_size = %s, compute = %s, goal = %s, interests_json = %s,
                    profile_version = %s, updated_at = %s
                WHERE user_id = %s
                """,
                (
                    json.dumps(profile.skills),
                    profile.hours_per_week,
                    profile.weeks_available,
                    profile.team_size,
                    profile.compute,
                    profile.goal,
                    json.dumps(profile.interests),
                    next_ver,
                    now,
                    profile.user_id,
                ),
            )
        else:
            self._exec(
                """
                INSERT INTO profiles (
                    user_id, skills_json, hours_per_week, weeks_available,
                    team_size, compute, goal, interests_json, profile_version, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    profile.user_id,
                    json.dumps(profile.skills),
                    profile.hours_per_week,
                    profile.weeks_available,
                    profile.team_size,
                    profile.compute,
                    profile.goal,
                    json.dumps(profile.interests),
                    next_ver,
                    now,
                ),
            )
        return profile.model_copy(update={"profile_version": next_ver})

    # Ideas, Versions & Verdicts
    def save_idea_verdict(
        self,
        *,
        user_id: str,
        idea_id: str | None,
        title: str,
        text: str,
        source: str,
        verdict: VerdictResult,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        iid = idea_id or verdict.idea_id or f"idea_{uuid.uuid4().hex[:8]}"
        existing_idea = self._fetchone("SELECT * FROM ideas WHERE id = %s", (iid,))
        if not existing_idea:
            self._exec(
                "INSERT INTO ideas (id, user_id, title, source, created_at) VALUES (%s, %s, %s, %s, %s)",
                (iid, user_id, title, source, now),
            )

        ver_num = int(verdict.version)
        existing_ver = self._fetchone(
            "SELECT id FROM idea_versions WHERE idea_id = %s AND version = %s", (iid, ver_num)
        )
        if existing_ver:
            row_max = self._fetchone(
                "SELECT COALESCE(MAX(version), 0) AS mx FROM idea_versions WHERE idea_id = %s", (iid,)
            )
            ver_num = int((row_max or {}).get("mx", 0)) + 1
            verdict = verdict.model_copy(update={"idea_id": iid, "version": ver_num})
        else:
            verdict = verdict.model_copy(update={"idea_id": iid})

        vid = f"ver_{uuid.uuid4().hex[:10]}"
        self._exec(
            "INSERT INTO idea_versions (id, idea_id, version, text, created_at) VALUES (%s, %s, %s, %s, %s)",
            (vid, iid, ver_num, text, now),
        )

        verdict_id = f"vrd_{uuid.uuid4().hex[:10]}"
        self._exec(
            """
            INSERT INTO verdicts (id, version_id, run_id, verdict, stability, score, confidence, payload_json, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                verdict_id,
                vid,
                verdict.run_id,
                verdict.verdict,
                verdict.stability,
                verdict.score,
                verdict.confidence,
                verdict.model_dump_json(),
                now,
            ),
        )
        for ds in verdict.scores:
            self._exec(
                """
                INSERT INTO dimension_scores (id, verdict_id, dimension, score, conf, evidence_json)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    f"ds_{uuid.uuid4().hex[:10]}",
                    verdict_id,
                    ds.dimension,
                    ds.score,
                    ds.confidence,
                    json.dumps(ds.evidence_ids),
                ),
            )
        return {"idea_id": iid, "version": ver_num, "verdict_id": verdict_id, "verdict": verdict.model_dump()}

    def list_ideas(self, user_id: str) -> list[dict[str, Any]]:
        rows = self._fetchall(
            """
            SELECT i.id, i.title, i.source, i.created_at,
                   v.version, vr.verdict, vr.stability, vr.score, vr.confidence, vr.payload_json
            FROM ideas i
            LEFT JOIN idea_versions v ON v.idea_id = i.id
            LEFT JOIN verdicts vr ON vr.version_id = v.id
            WHERE i.user_id = %s
            ORDER BY i.created_at DESC, v.version DESC
            """,
            (user_id,),
        )
        seen: set[str] = set()
        out: list[dict[str, Any]] = []
        for r in rows:
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            payload = json.loads(r["payload_json"]) if r.get("payload_json") else None
            out.append(
                {
                    "idea_id": r["id"],
                    "title": r["title"],
                    "source": r["source"],
                    "created_at": r["created_at"],
                    "latest_version": r["version"],
                    "verdict": r["verdict"],
                    "stability": r["stability"],
                    "score": r["score"],
                    "confidence": r["confidence"],
                    "latest_payload": payload,
                }
            )
        return out

    def get_idea_versions(self, idea_id: str) -> list[dict[str, Any]]:
        rows = self._fetchall(
            """
            SELECT i.title, i.source, i.user_id, v.version, v.text, v.created_at, vr.payload_json
            FROM ideas i
            JOIN idea_versions v ON v.idea_id = i.id
            LEFT JOIN verdicts vr ON vr.version_id = v.id
            WHERE i.id = %s
            ORDER BY v.version ASC
            """,
            (idea_id,),
        )
        out = []
        for r in rows:
            out.append(
                {
                    "idea_id": idea_id,
                    "title": r["title"],
                    "source": r["source"],
                    "user_id": r["user_id"],
                    "version": r["version"],
                    "text": r["text"],
                    "created_at": r["created_at"],
                    "verdict": json.loads(r["payload_json"]) if r.get("payload_json") else None,
                }
            )
        return out

    def save_approval(self, run_id: str, action: str, decision: str) -> None:
        self._exec(
            "INSERT INTO approvals (id, run_id, action, decision, created_at) VALUES (%s, %s, %s, %s, %s)",
            (f"app_{uuid.uuid4().hex[:8]}", run_id, action, decision, utc_now_iso()),
        )

    def upsert_trace_index(self, run_id: str, cost: float, latency_ms: float, status: str) -> None:
        now = utc_now_iso()
        existing = self._fetchone("SELECT run_id FROM traces_index WHERE run_id = %s", (run_id,))
        if existing:
            self._exec(
                "UPDATE traces_index SET cost = %s, latency_ms = %s, status = %s, updated_at = %s WHERE run_id = %s",
                (cost, latency_ms, status, now, run_id),
            )
        else:
            self._exec(
                "INSERT INTO traces_index (run_id, cost, latency_ms, status, updated_at) VALUES (%s, %s, %s, %s, %s)",
                (run_id, cost, latency_ms, status, now),
            )
