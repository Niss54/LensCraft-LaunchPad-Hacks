"""Unit and integration tests for Firebase AI Logic hybrid inference support."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import deps, main
from app.api.auth import current_user
from app.domain import hybrid as hybrid_domain
from app.domain.entities import (
    Analysis,
    HybridOverallMode,
    HybridQuickRead,
    InferenceSource,
    Shot,
    ShotKind,
    ShotSource,
    ShotStatus,
    TechniqueEvidence,
    User,
)
from app.infra import repository as repo
from app.infra.bus import InProcessBus
from app.infra.store import InMemoryStore
from app.services import account as account_service
from app.services.context import Context


def test_normalize_inference_source_handles_sdk_and_legacy_variants():
    assert hybrid_domain.normalize_inference_source("on_device") is InferenceSource.ON_DEVICE
    assert hybrid_domain.normalize_inference_source("on-device") is InferenceSource.ON_DEVICE
    assert hybrid_domain.normalize_inference_source("gemini_nano") is InferenceSource.ON_DEVICE
    assert hybrid_domain.normalize_inference_source("in_cloud") is InferenceSource.IN_CLOUD
    assert hybrid_domain.normalize_inference_source("cloud") is InferenceSource.IN_CLOUD
    assert hybrid_domain.normalize_inference_source("other") is InferenceSource.UNKNOWN


def test_sanitize_quick_read_techniques_enforces_taxonomy_and_cap():
    kept, dropped = hybrid_domain.sanitize_quick_read_techniques(
        [
            "rule_of_thirds",
            "invented_technique",
            "pan",  # video-only dropped for still shots
            "Golden Hour",
            "backlight",
            "low_key",
        ]
    )
    assert kept == ["rule_of_thirds", "golden_hour", "backlight"]
    assert dropped == ["invented_technique", "pan"]

    video_kept, video_dropped = hybrid_domain.sanitize_quick_read_techniques(
        ["pan", "not_real"],
        allow_video=True,
    )
    assert video_kept == ["pan"]
    assert video_dropped == ["not_real"]


def test_classify_hybrid_mode_distinguishes_on_device_cloud_and_hybrid():
    on_device = HybridQuickRead(
        shot_id="s1",
        user_id="u1",
        inference_source=InferenceSource.ON_DEVICE,
    )
    in_cloud = HybridQuickRead(
        shot_id="s1",
        user_id="u1",
        inference_source=InferenceSource.IN_CLOUD,
    )

    assert hybrid_domain.classify_hybrid_mode(on_device, True) is HybridOverallMode.HYBRID
    assert hybrid_domain.classify_hybrid_mode(on_device, False) is HybridOverallMode.ON_DEVICE
    assert hybrid_domain.classify_hybrid_mode(in_cloud, True) is HybridOverallMode.CLOUD
    assert hybrid_domain.classify_hybrid_mode(None, True) is HybridOverallMode.CLOUD
    assert hybrid_domain.classify_hybrid_mode(None, False) is HybridOverallMode.UNKNOWN


@pytest.fixture
def client():
    ctx = Context(store=InMemoryStore(), blobs=None, bus=InProcessBus(), drive=None, tokens=None)
    main.app.dependency_overrides[deps.get_context] = lambda: ctx
    main.app.dependency_overrides[current_user] = lambda: {"id": "u1", "email": "u1@example.test"}
    with TestClient(main.app) as test_client:
        test_client.ctx = ctx
        yield test_client
    main.app.dependency_overrides.clear()


async def test_hybrid_quick_read_persists_drops_unknown_techniques_and_joins_shot_view(client):
    await repo.put_user(client.ctx.store, User(id="u1", email="u1@example.test"))
    await repo.put_shot(
        client.ctx.store,
        Shot(
            id="shot_hybrid_1",
            user_id="u1",
            kind=ShotKind.PHOTO,
            source=ShotSource.ANDROID,
            filename="sunset.jpg",
            mime_type="image/jpeg",
            status=ShotStatus.NEW,
        ),
    )

    before = client.get("/api/hybrid/status/shot_hybrid_1")
    assert before.status_code == 200
    assert before.json()["quick_read"]["recorded"] is False
    assert before.json()["overall_mode"] == "unknown"

    created = client.post(
        "/api/hybrid/quick-read",
        json={
            "shot_id": "shot_hybrid_1",
            "impression": "Warm side light separates the walker from the dark street.",
            "techniques": ["golden_hour", "not_a_real_technique", "backlight"],
            "mood": "calm",
            "inference_source": "on_device",
            "model": "gemini-nano",
            "latency_ms": 420,
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["overall_mode"] == "on_device"
    assert body["quick_read"]["recorded"] is True
    assert body["quick_read"]["inference_source"] == "on_device"
    assert [t["technique_id"] for t in body["quick_read"]["techniques"]] == [
        "golden_hour",
        "backlight",
    ]

    # Cloud Analyst panel completes later -> overall_mode becomes "hybrid"
    await repo.put_analysis(
        client.ctx.store,
        Analysis(
            shot_id="shot_hybrid_1",
            user_id="u1",
            model="gemini-3.7-flash",
            techniques=[TechniqueEvidence(technique_id="backlight", confidence=0.88, agreement=2)],
        ),
    )
    shot = await repo.get_shot(client.ctx.store, "shot_hybrid_1")
    shot.status = ShotStatus.ANALYZED
    await repo.put_shot(client.ctx.store, shot)

    after = client.get("/api/hybrid/status/shot_hybrid_1")
    assert after.status_code == 200
    assert after.json()["overall_mode"] == "hybrid"
    assert after.json()["deep_analysis"]["complete"] is True
    assert after.json()["deep_analysis"]["corroborated_count"] == 1

    # ShotView surfaces the persisted quick_read without scores
    shot_view = client.get("/api/shots/shot_hybrid_1")
    assert shot_view.status_code == 200
    assert shot_view.json()["quick_read"]["inference_source"] == "on_device"
    assert "score" not in shot_view.text

    # ActivityEvent trail recorded the quick_read
    events = await repo.list_events(client.ctx.store, "u1")
    assert any(event.agent == "hybrid_reader" and event.stage == "quick_read" for event in events)


async def test_hybrid_endpoints_reject_missing_or_other_users_shot():
    ctx = Context(store=InMemoryStore(), blobs=None, bus=InProcessBus(), drive=None, tokens=None)
    await repo.put_user(ctx.store, User(id="u_other", email="other@example.test"))
    await repo.put_shot(
        ctx.store,
        Shot(
            id="shot_other",
            user_id="u_other",
            kind=ShotKind.PHOTO,
            source=ShotSource.WEB_UPLOAD,
            filename="other.jpg",
            mime_type="image/jpeg",
        ),
    )
    main.app.dependency_overrides[deps.get_context] = lambda: ctx
    main.app.dependency_overrides[current_user] = lambda: {"id": "u1", "email": "u1@example.test"}
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app),
            base_url="http://test",
        ) as async_client:
            missing = await async_client.get("/api/hybrid/status/does_not_exist")
            other = await async_client.post(
                "/api/hybrid/quick-read",
                json={"shot_id": "shot_other", "impression": "nope"},
            )
    finally:
        main.app.dependency_overrides.clear()

    assert missing.status_code == 404
    assert other.status_code == 404


async def test_account_deletion_removes_hybrid_quick_reads():
    store = InMemoryStore()
    await repo.put_user(store, User(id="u_del", email="del@example.test"))
    await repo.put_hybrid_read(
        store,
        HybridQuickRead(
            shot_id="shot_del",
            user_id="u_del",
            inference_source=InferenceSource.ON_DEVICE,
            impression="Backlit shape",
        ),
    )
    await repo.delete_user_records(store, "u_del")
    assert await repo.find_hybrid_read(store, "shot_del") is None
    assert account_service is not None
