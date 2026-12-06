"""M2 Profile, Session & Cache FastAPI application."""

from __future__ import annotations

from typing import Any

from shared.service_base import create_service_app

from .repositories import CacheRepository, DatabaseRepository
from .routes import build_router
from .services import ProfileService

db_repo = DatabaseRepository()
cache_repo = CacheRepository()
profile_service = ProfileService(db=db_repo, cache=cache_repo)


async def _readiness() -> tuple[bool, dict[str, Any]]:
    db_ok = db_repo.health_check()
    redis_ok = cache_repo.is_redis_connected()
    return db_ok, {"postgres": db_ok, "redis": redis_ok}


app = create_service_app(service_name="profile", readiness_check=_readiness)
app.include_router(build_router(profile_service))
