"""Hybrid inference API: stores client-side quick reads alongside backend analysis.

The client (Android or Chrome) runs Firebase AI Logic hybrid inference
(``PREFER_ON_DEVICE`` -> Gemini Nano on-device when available, falling back to
cloud Gemini through Firebase App Check). The backend runs the three-lens
Analyst panel in the cloud and persists both records for auditability.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.auth import current_user
from app.api.deps import get_context
from app.config import settings
from app.domain import hybrid as hybrid_domain
from app.domain import taxonomy
from app.domain.entities import (
    Analysis,
    HybridOverallMode,
    HybridQuickRead,
    InferenceSource,
    ShotKind,
)
from app.infra import repository as repo
from app.services.context import Context

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/hybrid", tags=["hybrid-inference"])


class QuickReadIn(BaseModel):
    """Client-submitted quick read from Firebase AI Logic (on-device or cloud)."""

    shot_id: str = Field(min_length=1, max_length=200)
    impression: str = Field(default="", max_length=600)
    techniques: list[str] = Field(default_factory=list, max_length=10)
    mood: str = Field(default="", max_length=64)
    inference_source: str = Field(default="unknown", max_length=32)
    model: str = Field(default="", max_length=120)
    latency_ms: int | None = Field(default=None, ge=0, le=300_000)


class HybridTechniqueItem(BaseModel):
    technique_id: str
    name: str


class QuickReadStatusView(BaseModel):
    recorded: bool
    inference_source: InferenceSource
    model: str = ""
    impression: str = ""
    techniques: list[HybridTechniqueItem] = Field(default_factory=list)
    mood: str = ""
    latency_ms: int | None = None


class DeepAnalysisStatusView(BaseModel):
    complete: bool
    model: str = ""
    corroborated_count: int = 0


class HybridStatusResponse(BaseModel):
    """Combined hybrid inference status for one Shot."""

    shot_id: str
    quick_read: QuickReadStatusView
    deep_analysis: DeepAnalysisStatusView
    overall_mode: HybridOverallMode


def _build_status(
    shot_id: str,
    quick_read: HybridQuickRead | None,
    analysis: Analysis | None,
) -> HybridStatusResponse:
    overall = hybrid_domain.classify_hybrid_mode(quick_read, analysis is not None)
    techniques = [
        HybridTechniqueItem(
            technique_id=tid,
            name=(
                taxonomy.BY_ID[tid].name if tid in taxonomy.BY_ID else tid.replace("_", " ").title()
            ),
        )
        for tid in (quick_read.techniques if quick_read else [])
    ]
    return HybridStatusResponse(
        shot_id=shot_id,
        quick_read=QuickReadStatusView(
            recorded=quick_read is not None,
            inference_source=(
                quick_read.inference_source if quick_read else InferenceSource.UNKNOWN
            ),
            model=quick_read.model if quick_read else "",
            impression=quick_read.impression if quick_read else "",
            techniques=techniques,
            mood=quick_read.mood if quick_read else "",
            latency_ms=quick_read.latency_ms if quick_read else None,
        ),
        deep_analysis=DeepAnalysisStatusView(
            complete=analysis is not None,
            model=analysis.model if analysis else settings.model_flash,
            corroborated_count=(
                sum(1 for item in analysis.techniques if item.agreement >= 2) if analysis else 0
            ),
        ),
        overall_mode=overall,
    )


@router.post("/quick-read", response_model=HybridStatusResponse, status_code=201)
async def record_quick_read(
    payload: QuickReadIn,
    session_user: dict[str, str] = Depends(current_user),
    ctx: Context = Depends(get_context),
) -> HybridStatusResponse:
    """Persist a client-side quick read alongside the Shot's cloud Run."""
    user_id = session_user["id"]
    shot = await repo.find_shot(ctx.store, payload.shot_id)
    if shot is None or shot.user_id != user_id or shot.superseded_by_inspiration_id:
        raise HTTPException(404, "shot not found")

    source = hybrid_domain.normalize_inference_source(payload.inference_source)
    kept, dropped = hybrid_domain.sanitize_quick_read_techniques(
        payload.techniques,
        allow_video=shot.kind is ShotKind.VIDEO,
    )
    if dropped:
        logger.warning(
            "hybrid quick-read dropped unknown technique ids for %s: %s",
            shot.id,
            dropped,
        )

    model_name = payload.model.strip() or (
        "gemini-nano" if source is InferenceSource.ON_DEVICE else settings.hybrid_client_model
    )
    quick_read = HybridQuickRead(
        shot_id=shot.id,
        user_id=user_id,
        inference_source=source,
        model=model_name,
        impression=payload.impression.strip(),
        techniques=kept,
        mood=payload.mood.strip(),
        latency_ms=payload.latency_ms,
    )
    await repo.put_hybrid_read(ctx.store, quick_read)
    await repo.record(
        ctx.store,
        user_id,
        "hybrid_reader",
        "quick_read",
        {
            "inference_source": source.value,
            "model": model_name,
            "techniques": kept,
            "latency_ms": payload.latency_ms,
        },
        shot_id=shot.id,
    )
    analysis = await repo.find_analysis(ctx.store, shot.id)
    return _build_status(shot.id, quick_read, analysis)


@router.get("/status/{shot_id}", response_model=HybridStatusResponse)
async def hybrid_status(
    shot_id: str,
    session_user: dict[str, str] = Depends(current_user),
    ctx: Context = Depends(get_context),
) -> HybridStatusResponse:
    """Return the stored hybrid inference status (on-device + cloud) for a Shot."""
    user_id = session_user["id"]
    shot = await repo.find_shot(ctx.store, shot_id)
    if shot is None or shot.user_id != user_id or shot.superseded_by_inspiration_id:
        raise HTTPException(404, "shot not found")

    quick_read = await repo.find_hybrid_read(ctx.store, shot.id)
    analysis = await repo.find_analysis(ctx.store, shot.id)
    return _build_status(shot.id, quick_read, analysis)
