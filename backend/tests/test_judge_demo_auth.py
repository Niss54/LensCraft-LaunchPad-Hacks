"""End-to-end integration checks for Judge Demo passcode access and public legal routes."""

from io import BytesIO
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.api import deps, legal, main
from app.config import settings
from app.domain.entities import RecordMode
from app.infra import repository as repo
from app.infra.bus import InProcessBus
from app.infra.storage import LocalBlobStore
from app.infra.store import InMemoryStore
from app.services.context import Context


def _ctx(tmp_path: Path) -> Context:
    return Context(
        store=InMemoryStore(),
        blobs=LocalBlobStore(tmp_path / "blobs"),
        bus=InProcessBus(),
        drive=None,
        tokens=None,
    )


async def test_judge_login_flow_and_isolation(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path)
    monkeypatch.setattr(settings, "allow_dev_login", False)
    monkeypatch.setattr(settings, "judge_access_code", "")
    monkeypatch.setattr(settings, "google_client_id", "test-google-client-id")

    main.app.dependency_overrides[deps.get_context] = lambda: ctx
    try:
        with TestClient(main.app) as client:
            cfg_off = client.get("/auth/config")
            assert cfg_off.status_code == 200
            assert cfg_off.json() == {"google": True, "dev_login": False, "judge_demo": False}

            disabled = client.post("/auth/judge-login", json={"passcode": "anything"})
            assert disabled.status_code == 404

            monkeypatch.setattr(settings, "judge_access_code", "LensJudge-2026")
            cfg_on = client.get("/auth/config")
            assert cfg_on.status_code == 200
            assert cfg_on.json()["judge_demo"] is True
            assert "LensJudge-2026" not in cfg_on.text

            bad = client.post("/auth/judge-login", json={"passcode": "wrong-code"})
            assert bad.status_code == 403
            assert client.get("/auth/me").status_code == 401

            ok = client.post("/auth/judge-login", json={"passcode": "LensJudge-2026"})
            assert ok.status_code == 200, ok.text
            assert ok.json()["id"] == "judge-demo"
            assert ok.json()["email"] == "judge@lenscraft.demo"

            me = client.get("/api/me")
            assert me.status_code == 200, me.text
            assert me.json()["record_mode"] == "real"

            snapshot = client.get("/api/mobile/snapshot")
            assert snapshot.status_code == 200, snapshot.text

            pair = client.post("/api/pair")
            assert pair.status_code == 200, pair.text
            assert len(pair.json()["code"]) == 6

            buf = BytesIO()
            Image.new("RGB", (64, 64), color=(180, 140, 90)).save(buf, format="JPEG")
            upload = client.post(
                "/api/ingress/shots",
                files={"file": ("judge_sample.jpg", buf.getvalue(), "image/jpeg")},
                data={"source_id": "judge_web_upload_1"},
            )
            assert upload.status_code == 200, upload.text
            assert upload.json()["shot_id"]
    finally:
        main.app.dependency_overrides.clear()

    saved = await repo.find_user(ctx.store, "judge-demo")
    assert saved is not None
    assert saved.record_mode is RecordMode.REAL


async def test_android_judge_session_flow_and_revocation(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path)
    monkeypatch.setattr(settings, "judge_access_code", "")

    main.app.dependency_overrides[deps.get_context] = lambda: ctx
    try:
        with TestClient(main.app) as client:
            disabled = client.post(
                "/auth/android/judge-session",
                json={"passcode": "anything", "device": "Pixel"},
            )
            assert disabled.status_code == 404

            monkeypatch.setattr(settings, "judge_access_code", "LensJudge-2026")
            bad = client.post(
                "/auth/android/judge-session",
                json={"passcode": "wrong", "device": "Pixel"},
            )
            assert bad.status_code == 403

            ok = client.post(
                "/auth/android/judge-session",
                json={"passcode": "LensJudge-2026", "device": "Samsung SM-M127G"},
            )
            assert ok.status_code == 201, ok.text
            payload = ok.json()
            assert payload["user"]["id"] == "judge-demo"
            headers = {"Authorization": f"Bearer {payload['token']}"}

            snap = client.get("/api/mobile/snapshot", headers=headers)
            assert snap.status_code == 200, snap.text

            revoke = client.delete("/api/devices/current", headers=headers)
            assert revoke.status_code == 204
            assert client.get("/api/mobile/snapshot", headers=headers).status_code == 401
    finally:
        main.app.dependency_overrides.clear()


def test_legal_pages_render_even_when_spa_catch_all_is_mounted(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>SPA SHELL</body></html>", encoding="utf-8")

    app = FastAPI()
    app.include_router(legal.router)
    main.mount_frontend(app, dist=dist)

    with TestClient(app) as client:
        privacy = client.get("/privacy")
        assert privacy.status_code == 200
        assert "text/html" in privacy.headers["content-type"]
        assert "Privacy Policy" in privacy.text
        assert "SPA SHELL" not in privacy.text

        terms = client.get("/terms")
        assert terms.status_code == 200
        assert "Terms of Service" in terms.text
        assert "SPA SHELL" not in terms.text

        spa_route = client.get("/login")
        assert spa_route.status_code == 200
        assert "SPA SHELL" in spa_route.text


def test_google_site_verification_file_and_meta_injection(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(
        "<html><head><title>LensCraft</title></head><body>SPA SHELL</body></html>",
        encoding="utf-8",
    )

    monkeypatch.setattr(settings, "google_site_verification", "googleabc987xyz.html")
    app = FastAPI()
    app.include_router(legal.router)
    main.mount_frontend(app, dist=dist)

    with TestClient(app) as client:
        file_hit = client.get("/googleabc987xyz.html")
        assert file_hit.status_code == 200
        assert file_hit.text == "google-site-verification: googleabc987xyz.html"

        wrong = client.get("/googleother.html")
        assert wrong.status_code == 404

        page = client.get("/")
        assert page.status_code == 200
        assert '<meta name="google-site-verification" content="abc987xyz" />' in page.text


def test_static_google_site_verification_files_work_without_env_override(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><head></head><body>SPA</body></html>", encoding="utf-8")

    monkeypatch.setattr(settings, "google_site_verification", "")
    app = FastAPI()
    app.include_router(legal.router)
    main.mount_frontend(app, dist=dist)

    with TestClient(app) as client:
        for filename in ("google0646ce9fd1b84e8e.html", "googled13b0fb0fda0b2f7.html"):
            resp = client.get(f"/{filename}")
            assert resp.status_code == 200
            assert resp.text == f"google-site-verification: {filename}"


def test_checked_in_search_console_tokens_are_present():
    root = Path(__file__).resolve().parents[2]
    for filename in ("google0646ce9fd1b84e8e.html", "googled13b0fb0fda0b2f7.html"):
        html_file = root / "frontend" / "public" / filename
        assert html_file.read_text(encoding="utf-8").strip() == (
            f"google-site-verification: {filename}"
        )
    index_html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    assert 'content="YusDe5N1bpUAsYYRE9VIsbGm_ywrAf4daWEa4QtejhE"' in index_html
    assert 'content="qjj19rkpYn7Ytr2t1MvtqRcEosQex3Xs0GXr2vY-w9I"' in index_html
