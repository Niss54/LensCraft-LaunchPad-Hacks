"""Submission truth checks: ensure docs and copy match LaunchPad Hacks cleanly."""

from pathlib import Path

from app.agents import prompts

ROOT = Path(__file__).resolve().parents[2]


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_submission_docs_have_no_legacy_hackathon_or_stale_repo_references():
    readme = _read("README.md")
    arch = _read("docs/architecture.md")
    combined = "\n".join((readme, arch))

    for stale in (
        "#BuildHybridAI",
        "firebasehybridai",
        "All Things Agentic",
        "allthingsagentic",
        "Taskmaster",
        "LensCraft-HybridAI",
        "lenscraft-hybridai",
        "nIYFPwd5-TQ",
        "v1.0-hackathon",
        "shoots-00006-mzn",
        "VizRabbit",
        "visual-qa-agent",
    ):
        assert stale.lower() not in combined.lower(), f"Found legacy reference: {stale}"

    assert "LaunchPad Hacks" in readme
    assert "Niss54/LensCraft-LaunchPad-Hacks" in readme


def test_quality_doc_marks_the_old_report_as_historical_for_the_current_prompt():
    quality = _read("docs/agent-quality.md")
    current = prompts.bundle_version(("technician", "composer", "storyteller", "synthesizer"))

    assert current in quality
    assert "has not completed the real-agent acceptance gate" in quality
    assert "1c738851cdfb" in quality
