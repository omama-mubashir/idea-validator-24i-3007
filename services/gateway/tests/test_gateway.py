"""Unit tests for M1 API Gateway (auth enforcement, input validation, rate limiting, proxy)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from services.gateway.src.main import app, rate_limiter


def test_gateway_auth_and_validation() -> None:
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/profile").status_code == 401
    # Too short password rejected by input validation
    r = client.post("/auth/register", json={"email": "a@b.com", "password": "12"})
    assert r.status_code == 422


def test_gateway_rate_limiter() -> None:
    limiter = SlidingWindowRateLimiter_test_helper()
    assert limiter.check("1.2.3.4") is True
    assert limiter.check("1.2.3.4") is True
    assert limiter.check("1.2.3.4") is False


def SlidingWindowRateLimiter_test_helper():
    from services.gateway.src.main import SlidingWindowRateLimiter

    return SlidingWindowRateLimiter(max_requests=2, window_sec=60.0)


def test_gateway_uses_runtime_limiter_attribute() -> None:
    assert rate_limiter.max_requests >= 60
