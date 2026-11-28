"""Scribe on a real store, real blobs and a real folder on disk."""

import tempfile
from pathlib import Path

from PIL import Image

from app.domain.entities import (
    Analysis,
    Composition,
    Criteria,
    ExifRule,
    Experiment,
    GridSpec,
    Move,
    Shot,
    ShotKind,
    ShotStatus,
    TechniqueEvidence,
    User,
    Verdict,
)
from app.domain.grid import Grid
from app.imaging import canvas
from app.infra import repository as repo
from app.infra.bus import InProcessBus
from app.infra.drive import LocalDriveClient
from app.infra.secrets import LocalTokenStore
from app.infra.storage import ANNOTATED, LocalBlobStore, blob_path
from app.infra.store import InMemoryStore
from app.services import scribe
from app.services.context import Context


async def seed(folder: str, with_verdict: bool) -> Context:
    ctx = Context(
        store=InMemoryStore(),
        blobs=LocalBlobStore(folder),
        bus=InProcessBus(),
        drive=LocalDriveClient(folder),
        tokens=LocalTokenStore(folder),
    )
    await repo.put_user(ctx.store, User(id="u1", email="u@x", drive_folder_id="local"))
    shot = Shot(
        id="shot_1",
        user_id="u1",
        drive_file_id="f1",
        filename="bike.jpg",
        mime_type="image/jpeg",
        kind=ShotKind.PHOTO,
        status=ShotStatus.ANALYZED,
        grid=GridSpec(cols=8, rows=6, width=800, height=600),
        experiment_id="experiment_1" if with_verdict else "",
    )
    frame = Image.new("RGB", (800, 600), (30, 90, 140))
    shot.blobs[ANNOTATED] = await ctx.blobs.write(
        blob_path("u1", shot.id, ANNOTATED, "jpg"), canvas.to_jpeg_bytes(frame), "image/jpeg"
    )
    await repo.put_shot(ctx.store, shot)
    await repo.put_analysis(
        ctx.store,
        Analysis(
            shot_id="shot_1",
            user_id="u1",
            model="m",
            techniques=[TechniqueEvidence(technique_id="panning", confidence=0.9, note="blur")],
            composition=Composition(
                moves=[Move(what="rider", from_cells=["C3"], to_cells=["E3"], reason="lead room")]
            ),
            critique="Background streaks well; the rider is too central.",
            score=7,
        ),
    )
    if with_verdict:
        await repo.put_experiment(
            ctx.store,
            Experiment(
                id="experiment_1",
                user_id="u1",
                technique_id="panning",
                title="Follow the rider",
                brief="1. Pan.",
                why_now="",
                criteria=Criteria(exif=ExifRule(), vision=["panning"], text=["streaks"]),
                verdicts=[
                    Verdict(
                        shot_id="shot_1",
                        criteria_met=True,
                        feedback="Clean pan. Next: slower.",
                    )
                ],
            ),
        )
    return ctx


async def test_review_lands_in_the_folder_with_caption_and_verdict():
    with tempfile.TemporaryDirectory() as folder:
        ctx = await seed(folder, with_verdict=True)
        publisher = scribe.LocalReviewPublisher(folder)
        file_id = await scribe.write_review(ctx, {"shot_id": "shot_1"}, publisher)
        assert file_id == "Reviewed/✔ bike — panning.jpg"
        path = Path(folder) / file_id
        assert path.exists()
        with Image.open(path) as image:
            assert image.height > 600  # the caption band was added
        sidecar = path.with_suffix(".txt").read_text(encoding="utf-8")
        assert sidecar.startswith("MATCHED · Follow the rider")
        # Places, not coordinates: the reader has no grid in front of them.
        assert "rider: the left of the frame → the centre of the frame" in sidecar
        assert "Clean pan." in sidecar and "C3" not in sidecar

        shot = await repo.get_shot(ctx.store, "shot_1")
        assert shot.drive_review_id == file_id and shot.drive_review_url.endswith(file_id)
        user = await repo.get_user(ctx.store, "u1")
        assert user.drive_review_folder_id == "Reviewed"
        stages = [e.stage for e in await repo.list_events(ctx.store, "u1")]
        assert stages == ["reviewed"]

        # Redelivery updates in place, no second file.
        again = await scribe.write_review(ctx, {"shot_id": "shot_1"}, publisher)
        assert again == file_id
        assert len(list((Path(folder) / "Reviewed").glob("*.jpg"))) == 1


async def test_review_without_experiment_has_no_mark():
    with tempfile.TemporaryDirectory() as folder:
        ctx = await seed(folder, with_verdict=False)
        file_id = await scribe.write_review(
            ctx, {"shot_id": "shot_1"}, scribe.LocalReviewPublisher(folder)
        )
        assert file_id == "Reviewed/bike — panning.jpg"
        text = (Path(folder) / file_id).with_suffix(".txt").read_text(encoding="utf-8")
        assert text.startswith("Panning")


async def test_unanalysed_shot_is_skipped():
    with tempfile.TemporaryDirectory() as folder:
        ctx = await seed(folder, with_verdict=False)
        shot = await repo.get_shot(ctx.store, "shot_1")
        shot.status = ShotStatus.INGESTED
        await repo.put_shot(ctx.store, shot)
        assert (
            await scribe.write_review(
                ctx, {"shot_id": "shot_1"}, scribe.LocalReviewPublisher(folder)
            )
            is None
        )


# --- praise first, with proof; then the finding, with its figure ------------------


GRID = Grid(cols=8, rows=6, width=800, height=600)


def analysis_with(techniques=(), finding=False, abstained=""):
    from app.domain.entities import Analysis, Finding, TechniqueEvidence

    return Analysis(
        shot_id="s1",
        user_id="u1",
        model="test",
        techniques=[
            TechniqueEvidence(technique_id=tid, confidence=0.9, agreement=agreement)
            for tid, agreement in techniques
        ],
        findings=(
            [
                Finding(
                    finding_id="blown_highlights",
                    what="the sky is gone",
                    why="3.1% of the frame",
                )
            ]
            if finding
            else []
        ),
        abstained=abstained,
        score=7,
    )


def test_the_review_leads_with_what_the_frame_did_not_what_is_wrong_with_it():
    """A hobbyist stops opening an app that greets them with a defect. Both are
    shown; the order is the product's."""
    found = analysis_with(techniques=[("panning", 2)], finding=True)
    assert scribe.review_finding(found) == "panning"
    title = scribe.review_title(found, None, None)
    assert title.index("Panning") < title.index("Highlights")


def test_praise_needs_a_second_reader():
    """One lens with a habit is one opinion. Praise that turns out to be one
    model's enthusiasm is worse than no praise."""
    found = analysis_with(techniques=[("panning", 1)], finding=True)
    assert scribe.review_finding(found) == "highlights blown to white"


def test_the_fault_is_never_dropped_only_moved():
    found = analysis_with(techniques=[("panning", 2)], finding=True)
    body = " ".join(scribe.review_body(found, None, GRID))
    assert "the sky is gone" in body and "3.1% of the frame" in body


def test_an_abstention_is_said_before_anything_else_is_read():
    found = analysis_with(abstained="3 lenses each saw something and no two agreed")
    assert scribe.review_finding(found) == "could not read"
    assert scribe.review_title(found, None, None).startswith("Could not read this Shot")
    body = scribe.review_body(found, None, GRID)
    assert body[0].startswith("LensCraft could not read this one confidently")


def test_an_abstention_does_not_silence_the_arithmetic():
    """The findings were never opinions, so a contested panel leaves them true."""
    found = analysis_with(abstained="no two agreed", finding=True)
    body = " ".join(scribe.review_body(found, None, GRID))
    assert "3.1% of the frame" in body


def test_no_element_scores_reach_the_photographer():
    """Five bars that correlate at r = 0.89 print one number five times."""
    found = analysis_with(techniques=[("panning", 2)])
    body = " ".join(scribe.review_body(found, None, GRID))
    for element in ("impact", "composition", "lighting", "technical", "story"):
        assert element not in body.lower()


# --- no score reaches the photographer, anywhere ---------------------------------


def test_no_surface_the_photographer_reads_carries_a_score():
    """Decision 61. No score is stored or reaches the filename, caption, or body.
    It used to fill the gap when a Shot had
    nothing else to say, which made a number nobody should see the last word on
    a quiet frame."""
    from app.domain.entities import Shot, ShotKind

    quiet = analysis_with()
    assert "score" not in quiet.model_dump() and "elements" not in quiet.model_dump()
    shot = Shot(
        id="s1",
        user_id="u1",
        kind=ShotKind.PHOTO,
        drive_file_id="f1",
        filename="bike.jpg",
        mime_type="image/jpeg",
    )
    surfaces = [
        scribe.review_finding(quiet),
        scribe.review_name(shot, quiet, None),
        scribe.review_title(quiet, None, None),
        *scribe.review_body(quiet, None, GRID),
    ]
    for text in surfaces:
        assert "9" not in text and "of 10" not in text and "/10" not in text


def test_the_previous_frame_is_chosen_by_the_photographers_own_mark_not_by_a_number():
    """`_comparable_rank` decides which earlier frame becomes the bar. A keeper
    outranks everything, because it is the only opinion here that is theirs."""
    from datetime import UTC, datetime

    from app.domain.entities import Analysis, Shot, ShotKind, TechniqueEvidence
    from app.services.judge import _comparable_rank

    def pair(sid, *, kept, agreement):
        shot = Shot(
            id=sid,
            user_id="u1",
            kind=ShotKind.PHOTO,
            drive_file_id=sid,
            filename=f"{sid}.jpg",
            mime_type="image/jpeg",
            kept_at=datetime(2026, 8, 1, tzinfo=UTC) if kept else None,
        )
        found = Analysis(
            shot_id=sid,
            user_id="u1",
            model="m",
            techniques=[
                TechniqueEvidence(technique_id="panning", confidence=0.9, agreement=agreement)
            ],
        )
        return (shot, found)

    kept_but_low = pair("kept", kept=True, agreement=1)
    scored_high = pair("scored", kept=False, agreement=1)
    corroborated = pair("corroborated", kept=False, agreement=3)

    ranked = sorted(
        [scored_high, corroborated, kept_but_low],
        key=lambda p: _comparable_rank(p, "panning"),
        reverse=True,
    )
    assert [p[0].id for p in ranked] == ["kept", "corroborated", "scored"]


async def test_write_review_skips_cleanly_without_token_store(tmp_path, monkeypatch):
    monkeypatch.setattr(scribe.settings, "drive_local_folder", "")
    ctx = await seed(str(tmp_path), with_verdict=False)
    no_tokens_ctx = Context(
        store=ctx.store,
        blobs=ctx.blobs,
        bus=ctx.bus,
        drive=ctx.drive,
        tokens=None,
    )
    assert await scribe.write_review(no_tokens_ctx, {"shot_id": "shot_1"}) is None
    events = await repo.list_events(ctx.store, "u1")
    assert any(e.agent == "scribe" and e.stage == "write_skipped" for e in events)
