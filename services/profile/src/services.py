"""Service layer for M2 Profile, Session & Cache (auth, profiles, ideas, cache keys)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from prometheus_client import Counter

from shared.schemas import StudentProfile, VerdictResult

from .repositories import CacheRepository, DatabaseRepository

CACHE_HITS = Counter("m2_cache_hits_total", "M2 cache hits", ["kind"])
CACHE_MISSES = Counter("m2_cache_misses_total", "M2 cache misses", ["kind"])


class ProfileService:
    """Business logic for auth, student profiles, ideas, versions, and versioned verdict caching."""

    def __init__(self, db: DatabaseRepository, cache: CacheRepository) -> None:
        self.db = db
        self.cache = cache
        self.ph = PasswordHasher()
        self.jwt_secret = os.getenv("JWT_SECRET", "dev_secret_change_me_at_least_32_bytes_long")

    def _issue_token(self, user_id: str, email: str) -> str:
        payload = {
            "sub": user_id,
            "email": email,
            "exp": datetime.now(timezone.utc) + timedelta(hours=24),
        }
        return jwt.encode(payload, self.jwt_secret, algorithm="HS256")

    def decode_token(self, token: str) -> dict[str, Any]:
        return dict(jwt.decode(token, self.jwt_secret, algorithms=["HS256"]))

    def register(self, email: str, password: str) -> dict[str, Any]:
        if self.db.get_user_by_email(email):
            raise ValueError("Email already registered")
        pw_hash = self.ph.hash(password)
        user = self.db.create_user(email, pw_hash)
        token = self._issue_token(user["id"], user["email"])
        return {"user": user, "access_token": token, "token_type": "bearer"}

    def login(self, email: str, password: str) -> dict[str, Any]:
        row = self.db.get_user_by_email(email)
        if not row:
            raise PermissionError("Invalid credentials")
        try:
            self.ph.verify(row["password_hash"], password)
        except VerifyMismatchError as exc:
            raise PermissionError("Invalid credentials") from exc
        token = self._issue_token(row["id"], row["email"])
        return {
            "user": {"id": row["id"], "email": row["email"], "created_at": row["created_at"]},
            "access_token": token,
            "token_type": "bearer",
        }

    def get_profile(self, user_id: str) -> StudentProfile:
        prof = self.db.get_profile(user_id)
        if not prof:
            raise KeyError("Profile not found")
        return prof

    def update_profile(self, user_id: str, profile: StudentProfile) -> StudentProfile:
        fixed = profile.model_copy(update={"user_id": user_id})
        return self.db.upsert_profile(fixed)

    def get_cached_verdict(
        self,
        idea_text: str,
        profile: StudentProfile,
        rubric_version: str = "r1",
        weights_version: str = "w1",
    ) -> tuple[dict[str, Any] | None, str]:
        key = self.cache.build_verdict_key(idea_text, profile, rubric_version, weights_version)
        val = self.cache.get(key)
        if val is not None:
            CACHE_HITS.labels(kind="verdict").inc()
            return val, key
        CACHE_MISSES.labels(kind="verdict").inc()
        return None, key

    def set_cached_verdict(
        self,
        idea_text: str,
        profile: StudentProfile,
        verdict: VerdictResult,
        rubric_version: str = "r1",
        weights_version: str = "w1",
    ) -> str:
        key = self.cache.build_verdict_key(idea_text, profile, rubric_version, weights_version)
        self.cache.set(key, verdict.model_dump())
        return key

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
        return self.db.save_idea_verdict(
            user_id=user_id,
            idea_id=idea_id,
            title=title,
            text=text,
            source=source,
            verdict=verdict,
        )

    def list_ideas(self, user_id: str) -> list[dict[str, Any]]:
        return self.db.list_ideas(user_id)

    def get_idea_versions(self, idea_id: str) -> list[dict[str, Any]]:
        return self.db.get_idea_versions(idea_id)

    def compare_ideas(self, left_id: str, right_id: str) -> dict[str, Any]:
        left_vers = self.db.get_idea_versions(left_id)
        right_vers = self.db.get_idea_versions(right_id)
        if not left_vers or not right_vers:
            raise KeyError("One or both ideas not found")
        return {
            "left": left_vers[-1],
            "right": right_vers[-1],
        }
