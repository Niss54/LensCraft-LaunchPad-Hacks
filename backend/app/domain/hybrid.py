"""Pure domain helpers for Firebase AI Logic hybrid inference accounting.

No I/O, no SDK imports, no scores. Keeps Technique ids inside the finite
taxonomy and distinguishes on-device Gemini Nano quick reads from cloud
fallback and the backend three-lens Analyst panel.
"""

from __future__ import annotations

from app.domain import taxonomy
from app.domain.entities import HybridOverallMode, HybridQuickRead, InferenceSource

MAX_QUICK_READ_TECHNIQUES = 3


def normalize_inference_source(value: str) -> InferenceSource:
    """Normalize client-reported Firebase AI Logic InferenceSource strings."""
    cleaned = (value or "").strip().lower().replace("-", "_")
    if cleaned in {"on_device", "ondevice", "gemini_nano", "nano", "local"}:
        return InferenceSource.ON_DEVICE
    if cleaned in {"in_cloud", "incloud", "cloud"}:
        return InferenceSource.IN_CLOUD
    return InferenceSource.UNKNOWN


def sanitize_quick_read_techniques(
    raw_ids: list[str],
    *,
    allow_video: bool = False,
) -> tuple[list[str], list[str]]:
    """Keep only valid taxonomy ids (max 3), returning ``(kept, dropped)``.

    Golden rule 2: the model never emits a Technique id outside
    ``domain/taxonomy.py``. Unknown ids are dropped and logged by the caller.
    """
    kept: list[str] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for raw in raw_ids:
        candidate = (raw or "").strip().lower().replace(" ", "_").replace("-", "_")
        if not candidate:
            continue
        technique = taxonomy.BY_ID.get(candidate)
        if technique is None or (technique.video_only and not allow_video):
            dropped.append(raw)
            continue
        if candidate in seen:
            continue
        seen.add(candidate)
        kept.append(candidate)
        if len(kept) >= MAX_QUICK_READ_TECHNIQUES:
            break
    return kept, dropped


def classify_hybrid_mode(
    quick_read: HybridQuickRead | None,
    analysis_complete: bool,
) -> HybridOverallMode:
    """Determine the combined execution mode for one Shot."""
    source = quick_read.inference_source if quick_read is not None else InferenceSource.UNKNOWN
    if source is InferenceSource.ON_DEVICE and analysis_complete:
        return HybridOverallMode.HYBRID
    if source is InferenceSource.ON_DEVICE:
        return HybridOverallMode.ON_DEVICE
    if analysis_complete or source is InferenceSource.IN_CLOUD:
        return HybridOverallMode.CLOUD
    return HybridOverallMode.UNKNOWN
