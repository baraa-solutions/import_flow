"""Unit & API tests for the server-side AI Assistant module (Gap G-26 / W1.4)."""

import json
import logging
from typing import Any, Dict, List

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import modules.auth.permissions as auth_permissions
import settings
from database.database import Base, get_db
from modules.ai_assistant.rate_limiter import AiAssistantRateLimiter, ai_assistant_limiter
from modules.ai_assistant.router import router as ai_assistant_router
from modules.ai_assistant.service import AiAssistantService, get_ai_assistant_service
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.users.model import Permission, Role, RolePermission, User


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    invalidate_permission_cache()
    yield factory
    invalidate_permission_cache()
    engine.dispose()


@pytest.fixture
def db(session_factory):
    session = session_factory()
    seed_rbac(session)
    yield session
    session.close()


def _make_user(db, username: str, role_code: str) -> User:
    role = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@test.com",
        full_name=username,
        hashed_password=hash_password("Password123"),
        role=role.role_code,
        role_id=role.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _bearer(user: User) -> Dict[str, str]:
    token = create_access_token(
        {"sub": str(user.user_id), "role": user.role, "token_version": user.token_version}
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def operator(db):
    return _make_user(db, "ai_operator", "LOGISTICS_OPERATOR")


@pytest.fixture
def other_operator(db):
    return _make_user(db, "ai_operator_2", "LOGISTICS_OPERATOR")


@pytest.fixture
def restricted_user(db):
    """Creates a user whose role lacks import_files.view."""
    role = Role(
        role_code="RESTRICTED_NO_IMPORT_VIEW",
        name_en="Restricted",
        name_ar="مقيد",
        is_system_role=False,
    )
    db.add(role)
    db.flush()
    perm = db.query(Permission).filter(Permission.permission_code == "audit_logs.view").one()
    db.add(RolePermission(role_id=role.role_id, permission_id=perm.permission_id))
    db.commit()
    return _make_user(db, "ai_restricted", "RESTRICTED_NO_IMPORT_VIEW")


@pytest.fixture
def app_and_requests(session_factory, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    ai_assistant_limiter.reset_all()

    captured_requests: List[httpx.Request] = []
    handler_state: Dict[str, Any] = {
        "responses": [
            httpx.Response(
                200,
                json={
                    "candidates": [
                        {"content": {"parts": [{"text": "تم فحص الشحنة بنجاح."}]}}
                    ]
                },
            )
        ]
    }

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        queue = handler_state["responses"]
        return queue.pop(0) if len(queue) > 1 else queue[0]

    service = AiAssistantService(
        api_key="server-secret-test-key-do-not-leak",  # guardrails: allow-secret
        transport=httpx.MockTransport(_mock_handler),
    )

    app = FastAPI()
    app.include_router(ai_assistant_router)

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_ai_assistant_service] = lambda: service
    client = TestClient(app, raise_server_exceptions=False)
    yield client, service, captured_requests, handler_state
    ai_assistant_limiter.reset_all()


# ─── Auth & RBAC ─────────────────────────────────────────────────────────────


def test_ai_assistant_requires_authentication(app_and_requests):
    client, _svc, _reqs, _state = app_and_requests
    assert client.get("/api/v1/ai-assistant/status").status_code == 401
    assert client.post("/api/v1/ai-assistant/chat", json={"message": "مرحبا"}).status_code == 401


def test_ai_assistant_enforces_rbac_import_files_view(app_and_requests, restricted_user):
    client, _svc, _reqs, _state = app_and_requests
    headers = _bearer(restricted_user)
    assert client.get("/api/v1/ai-assistant/status", headers=headers).status_code == 403
    resp = client.post(
        "/api/v1/ai-assistant/chat",
        headers=headers,
        json={"message": "مرحبا"},
    )
    assert resp.status_code == 403


# ─── Status & Missing Key Handling ───────────────────────────────────────────


def test_status_never_exposes_key_and_reflects_configuration(app_and_requests, operator, monkeypatch):
    client, service, _reqs, _state = app_and_requests

    resp = client.get("/api/v1/ai-assistant/status", headers=_bearer(operator))
    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is True
    assert "server-secret-test-key" not in resp.text

    service._api_key_override = None
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    resp_unconfigured = client.get("/api/v1/ai-assistant/status", headers=_bearer(operator))
    assert resp_unconfigured.status_code == 200
    assert resp_unconfigured.json()["configured"] is False


def test_chat_returns_503_when_server_api_key_missing(app_and_requests, operator, monkeypatch):
    client, service, reqs, _state = app_and_requests
    service._api_key_override = None
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    resp = client.post(
        "/api/v1/ai-assistant/chat",
        headers=_bearer(operator),
        json={"message": "ما حالة الشحنة؟"},
    )
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "AI_PROVIDER_NOT_CONFIGURED"
    assert reqs == []


# ─── Mocked Gemini Call, Context, Tool Round-Trip & Session Isolation ────────


def test_chat_forwards_context_uses_server_key_and_handles_tool_roundtrip(
    app_and_requests, operator, other_operator
):
    client, _svc, reqs, handler_state = app_and_requests
    handler_state["responses"] = [
        httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": "update_container_allocation",
                                        "args": {"import_file_id": 42, "container_no": "MSCU1234567"},
                                    }
                                }
                            ]
                        }
                    }
                ]
            },
        ),
        httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "تم تحديث الحاوية بنجاح ✅"}]}}]},
        ),
    ]

    resp1 = client.post(
        "/api/v1/ai-assistant/chat",
        headers=_bearer(operator),
        json={
            "message": "سجل رقم الحاوية",
            "shipment_context": {
                "shipment_id": 42,
                "file_code": "IMP-2026-0042",
                "shipment_name": "PET Resin",
                "client_name": "Sorour Trading",
                "step_id": 5,
                "step_name": "Container Allocation",
                "live_data": "ACID=123456789",
                "language": "ar",
            },
        },
    )
    assert resp1.status_code == 200
    data1 = resp1.json()
    session_id = data1["session_id"]
    assert data1["did_perform_write"] is True
    assert data1["tool_calls"] == [
        {"name": "update_container_allocation", "args": {"import_file_id": 42, "container_no": "MSCU1234567"}}
    ]

    # Verify API key sent strictly via header, never in URL, and shipment context included
    assert len(reqs) == 1
    assert reqs[0].headers["x-goog-api-key"] == "server-secret-test-key-do-not-leak"
    assert "key=" not in str(reqs[0].url)
    sent_payload = json.loads(reqs[0].content.decode("utf-8"))
    sent_text = sent_payload["contents"][0]["parts"][0]["text"]
    assert "IMP-2026-0042" in sent_text
    assert "ACID=123456789" in sent_text

    # Cross-user session isolation: another user cannot submit tool_responses to operator's session
    cross_resp = client.post(
        "/api/v1/ai-assistant/chat",
        headers=_bearer(other_operator),
        json={
            "session_id": session_id,
            "tool_responses": [{"name": "update_container_allocation", "response": {"verified": True}}],
        },
    )
    assert cross_resp.status_code == 400
    assert cross_resp.json()["detail"]["code"] == "AI_INVALID_SESSION"

    # Same operator submits tool_responses -> receives final reply
    resp2 = client.post(
        "/api/v1/ai-assistant/chat",
        headers=_bearer(operator),
        json={
            "session_id": session_id,
            "tool_responses": [{"name": "update_container_allocation", "response": {"verified": True}}],
        },
    )
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["reply"] == "تم تحديث الحاوية بنجاح ✅"
    assert data2["did_perform_write"] is False


def test_chat_rejects_unknown_tool_and_invalid_session_id(app_and_requests, operator):
    client, _svc, _reqs, _state = app_and_requests

    bad_session = client.post(
        "/api/v1/ai-assistant/chat",
        headers=_bearer(operator),
        json={"message": "hello", "session_id": "bad session!"},
    )
    assert bad_session.status_code == 400
    assert bad_session.json()["detail"]["code"] == "AI_INVALID_SESSION"

    bad_tool = client.post(
        "/api/v1/ai-assistant/chat",
        headers=_bearer(operator),
        json={
            "session_id": "valid_session_123",
            "tool_responses": [{"name": "drop_database", "response": {}}],
        },
    )
    assert bad_tool.status_code == 400
    assert bad_tool.json()["detail"]["code"] == "AI_INVALID_TOOL"


# ─── Model Fallback & Safe Logging ───────────────────────────────────────────


def test_model_fallback_and_safe_logging(app_and_requests, operator, caplog):
    client, _svc, reqs, handler_state = app_and_requests
    handler_state["responses"] = [
        httpx.Response(503, json={"error": {"message": "overloaded"}}),
        httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "fallback ok"}]}}]}),
    ]

    secret_prompt = "SENSITIVE_PROMPT_SECRET_999"
    secret_live = "SENSITIVE_LIVE_SHIPMENT_DATA_888"

    with caplog.at_level(logging.INFO, logger="ai_assistant"):
        resp = client.post(
            "/api/v1/ai-assistant/chat",
            headers=_bearer(operator),
            json={
                "message": secret_prompt,
                "shipment_context": {"live_data": secret_live, "language": "en"},
            },
        )

    assert resp.status_code == 200
    assert resp.json()["reply"] == "fallback ok"
    assert len(reqs) == 2  # Retried on second model

    log_text = caplog.text
    assert "server-secret-test-key" not in log_text
    assert secret_prompt not in log_text
    assert secret_live not in log_text


def test_provider_failure_returns_502_without_leaking_details(app_and_requests, operator):
    client, _svc, _reqs, handler_state = app_and_requests
    handler_state["responses"] = [httpx.Response(400, json={"error": "bad upstream"})]

    resp = client.post(
        "/api/v1/ai-assistant/chat",
        headers=_bearer(operator),
        json={"message": "test"},
    )
    assert resp.status_code == 502
    assert resp.json()["detail"]["code"] == "AI_PROVIDER_ERROR"


# ─── Rate Limiter ────────────────────────────────────────────────────────────


def test_rate_limiter_enforces_per_user_quota_and_recovers_after_window():
    now = [1000.0]
    limiter = AiAssistantRateLimiter(max_requests=2, window_seconds=60, clock=lambda: now[0])

    limiter.check(1)
    limiter.check(1)
    # Different user still has quota
    limiter.check(2)

    with pytest.raises(Exception) as exc_info:
        limiter.check(1)
    exc = exc_info.value
    assert exc.status_code == 429
    assert exc.detail["code"] == "AI_RATE_LIMIT_EXCEEDED"
    assert int(exc.headers["Retry-After"]) >= 59

    # Advance past window -> quota resets
    now[0] += 61.0
    limiter.check(1)


def test_chat_endpoint_returns_429_when_rate_limited(app_and_requests, operator, monkeypatch):
    client, _svc, _reqs, _state = app_and_requests
    monkeypatch.setattr(ai_assistant_limiter, "max_requests", 1)

    r1 = client.post("/api/v1/ai-assistant/chat", headers=_bearer(operator), json={"message": "one"})
    assert r1.status_code == 200

    r2 = client.post("/api/v1/ai-assistant/chat", headers=_bearer(operator), json={"message": "two"})
    assert r2.status_code == 429
    assert r2.json()["detail"]["code"] == "AI_RATE_LIMIT_EXCEEDED"
    assert "Retry-After" in r2.headers
