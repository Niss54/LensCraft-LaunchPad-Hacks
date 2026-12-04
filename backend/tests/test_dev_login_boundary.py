"""Real HTTP checks: file-backed hosting must never enable email-only login."""

from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.api import auth, deps, pairing
from app.config import Settings
from app.infra import repository as repo
from app.infra.bus import InProcessBus
from app.infra.storage import LocalBlobStore
from app.infra.store import InMemoryStore
from app.services.context import Context


@pytest.mark.parametrize(
    "overrides,allowed",
    [
        ({}, True),
        ({"allow_dev_login": False}, False),
        ({"frontend_origin": "http://127.0.0.1:5173"}, True),
        ({"frontend_origin": "http://[::1]:5173"}, True),
        ({"frontend_origin": "https://demo.example.com"}, False),
        ({"frontend_origin": "http://localhost.evil.example"}, False),
        ({"frontend_origin": "http://[broken"}, False),
        ({"oauth_redirect_uri": "https://demo.example.com/auth/callback"}, False),
        ({"railway_public_domain": "demo.up.railway.app"}, False),
        ({"railway_static_url": "https://demo.up.railway.app"}, False),
        ({"railway_environment_id": "test-environment"}, False),
        ({"railway_volume_mount_path": "/data"}, False),
        ({"render_external_url": "https://demo.onrender.com"}, False),
        ({"k_service": "cloud-run-service"}, False),
        ({"session_https_only": True}, False),
        ({"cloud_state": True}, False),
        ({"gcs_bucket": "test-bucket"}, False),
    ],
)
async def test_dev_login_http_boundary(tmp_path, monkeypatch, overrides, allowed):
    # Explicit values keep the test independent of the developer's local .env.
    values = dict(
        allow_dev_login=True,
        cloud_state=False,
        gcs_bucket="",
        frontend_origin="http://localhost:5173",
        oauth_redirect_uri="http://localhost:8000/auth/callback",
        railway_public_domain="",
        railway_static_url="",
        railway_environment_id="",
        railway_volume_mount_path="",
        render_external_url="",
        k_service="",
        session_https_only=False,
    )
    cfg = Settings(_env_file=None, **(values | overrides))
    monkeypatch.setattr(auth, "settings", cfg)
    ctx = Context(
        store=InMemoryStore(),
        blobs=LocalBlobStore(tmp_path),
        bus=InProcessBus(),
        drive=None,
        tokens=None,
    )
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="isolated-test-session")
    app.include_router(auth.router)
    app.include_router(pairing.router)
    app.dependency_overrides[deps.get_context] = lambda: ctx

    @app.get("/protected")
    async def protected(user: Annotated[dict, Depends(auth.current_user)]) -> dict:
        return user

    with TestClient(app) as client:
        assert client.get("/auth/config").json()["dev_login"] is allowed
        result = client.post("/auth/dev-login", json={"email": "reviewer@example.com"})
        assert result.status_code == (200 if allowed else 404)
        if not allowed:
            assert "session=" not in result.headers.get("set-cookie", "")
        else:
            assert client.get("/auth/me").status_code == 200
            assert client.get("/protected").status_code == 200
            token = "isolated-local-device-token"
            await repo.put_device(
                ctx.store, pairing.token_fingerprint(token), result.json()["id"], "test device"
            )
            pending = client.post("/api/pair").json()["code"]
            cfg.railway_environment_id = "now-hosted"
            assert client.post("/api/pair").status_code == 401
            assert client.post("/api/pair/claim", json={"code": pending}).status_code == 401
            assert client.get("/auth/me").status_code == 401
            assert client.get("/protected").status_code == 401
            client.cookies.clear()
            assert (
                client.get("/protected", headers={"Authorization": f"Bearer {token}"}).status_code
                == 401
            )
