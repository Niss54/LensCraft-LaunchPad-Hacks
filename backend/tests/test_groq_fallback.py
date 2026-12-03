"""Pure unit tests and real-HTTP local integration tests for Groq multi-provider fallback."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO

from PIL import Image

from app.agents import analyst, groq_fallback, runtime
from app.config import settings
from app.domain.entities import Exif, GridSpec, Shot, ShotKind, Tone


def test_parse_json_text_strips_think_and_code_fences():
    raw = '<think>internal chain</think>\n```json\n{"critique": "Clean frame."}\n```'
    assert groq_fallback.parse_json_text(raw) == {"critique": "Clean frame."}


def test_render_instruction_substitutes_required_and_optional_keys():
    tpl = "Facts: {facts}\nMissing optional: {composer?}\nUnbound: {unknown}"
    rendered = groq_fallback.render_instruction(tpl, {"facts": "ISO 100"})
    assert "Facts: ISO 100" in rendered
    assert "Missing optional: " in rendered
    assert "{unknown}" in rendered


def test_downscale_for_groq_caps_max_edge_at_384():
    buf = BytesIO()
    Image.new("RGB", (1600, 1200), color=(40, 90, 150)).save(buf, format="PNG")
    data_url = groq_fallback.downscale_for_groq(buf.getvalue())
    assert data_url.startswith("data:image/jpeg;base64,")
    raw_b64 = data_url.split(",", 1)[1]
    import base64

    with Image.open(BytesIO(base64.b64decode(raw_b64))) as scaled:
        assert max(scaled.size) <= 384


def test_compact_json_schema_strips_redundant_titles_and_descriptions():
    compact = groq_fallback.compact_json_schema(analyst.SCHEMAS["composer"].model_json_schema())
    serialized = json.dumps(compact)
    assert '"title"' not in serialized
    assert '"description"' not in serialized
    assert '"subject_x"' in serialized


def test_apply_leaf_callback_preserves_analyst_eye_isolation():
    raw = BytesIO()
    Image.new("RGB", (32, 32), color=(10, 20, 30)).save(raw, format="JPEG")
    parts = [
        runtime.bytes_part(raw.getvalue(), "image/jpeg"),
        runtime.bytes_part(raw.getvalue(), "image/jpeg"),
    ]

    _, tech_imgs = groq_fallback.apply_leaf_callback(
        analyst.lens_agent("technician"), "read", parts
    )
    _, story_imgs = groq_fallback.apply_leaf_callback(
        analyst.lens_agent("storyteller"), "read", parts
    )
    _, synth_imgs = groq_fallback.apply_leaf_callback(analyst.synthesizer_agent(), "read", parts)

    assert len(tech_imgs) == 1
    assert len(story_imgs) == 1
    assert len(synth_imgs) == 0


def test_is_groq_fallback_eligible_checks_key_and_error_markers(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "")
    assert runtime._is_groq_fallback_eligible(RuntimeError("429 RESOURCE_EXHAUSTED")) is False

    monkeypatch.setattr(settings, "groq_api_key", "gsk_test_only")
    assert runtime._is_groq_fallback_eligible(RuntimeError("429 RESOURCE_EXHAUSTED")) is True
    assert runtime._is_groq_fallback_eligible(RuntimeError("quota exceeded")) is True
    assert (
        runtime._is_groq_fallback_eligible(RuntimeError("400 INVALID_ARGUMENT: API_KEY_INVALID"))
        is True
    )
    assert (
        runtime._is_groq_fallback_eligible(RuntimeError("403 PERMISSION_DENIED: API key expired"))
        is True
    )
    assert runtime._is_groq_fallback_eligible(RuntimeError("401 UNAUTHENTICATED")) is True
    assert runtime._is_groq_fallback_eligible(runtime._WorkflowBudgetTimeout("budget")) is False


async def test_run_groq_workflow_executes_analyst_against_real_http_endpoint(monkeypatch):
    observed_requests: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: ANN001
            return

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            observed_requests.append(body)
            model = body["model"]
            sys_prompt = body["messages"][0]["content"]
            if model == settings.groq_vision_model:
                payload = {
                    "observations": [
                        "Bright yellow figure centers at D4-E5.",
                        "Dark surround frames the subject.",
                        "Clean edges show no motion blur.",
                    ],
                    "techniques": [
                        {
                            "technique_id": "negative_space",
                            "confidence": 0.85,
                            "cells": ["A1", "B1"],
                            "note": "Wide dark field isolates the figure.",
                        }
                    ],
                    "note": "Subject sits clean against negative space.",
                }
                if "TechnicianElements" in sys_prompt:
                    payload["elements"] = {"technical": 7}
                elif "ComposerElements" in sys_prompt:
                    payload["elements"] = {"composition": 8, "lighting": 7}
                    payload["composition"] = {"subject_x": 0.5, "subject_y": 0.5}
                else:
                    payload["elements"] = {"impact": 8, "story": 7}
            else:
                payload = {
                    "critique": (
                        "Dark negative space surrounds the bright figure; keep ISO 100 and "
                        "re-shoot closer to fill the lower frame."
                    )
                }
            reply = json.dumps(
                {
                    "id": f"chatcmpl-{len(observed_requests)}",
                    "choices": [{"message": {"content": json.dumps(payload)}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setattr(settings, "groq_api_key", "gsk_local_integration_test")
        monkeypatch.setattr(settings, "groq_base_url", f"http://127.0.0.1:{server.server_port}")
        monkeypatch.setattr(settings, "groq_vision_model", "qwen/qwen3.8-27b")
        monkeypatch.setattr(settings, "groq_text_model", "openai/gpt-oss-120b")

        buf = BytesIO()
        Image.new("RGB", (64, 64), color=(220, 180, 40)).save(buf, format="JPEG")
        img_bytes = buf.getvalue()
        shot = Shot(
            id="shot_groq_test",
            user_id="judge-demo",
            kind=ShotKind.PHOTO,
            filename="test.jpg",
            mime_type="image/jpeg",
            exif=Exif(iso=100),
            tone=Tone(luma_mean=25.0),
            grid=GridSpec(cols=8, rows=6, width=64, height=64),
        )
        outputs, latency, errors, model_used = await groq_fallback.run_groq_workflow(
            analyst.analyst_agent(),
            prompt=analyst.prompt_for(shot),
            images=[
                runtime.bytes_part(img_bytes, "image/png"),
                runtime.bytes_part(img_bytes, "image/jpeg"),
            ],
            state=analyst.state_for(shot),
            outputs={
                "technician": analyst.SCHEMAS["technician"],
                "composer": analyst.SCHEMAS["composer"],
                "storyteller": analyst.SCHEMAS["storyteller"],
                "synthesis": analyst.SynthesisOut,
            },
            user_id=shot.user_id,
        )
    finally:
        server.shutdown()
        server.server_close()

    assert errors == {}
    assert set(outputs) == {"technician", "composer", "storyteller", "synthesis"}
    assert model_used == "groq:qwen/qwen3.8-27b"
    assert len(latency) == 4
    assert len(observed_requests) == 4
    # Three lenses receive vision payload; synthesizer receives text-only payload.
    assert [req["model"] for req in observed_requests] == [
        "qwen/qwen3.8-27b",
        "qwen/qwen3.8-27b",
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
    ]
    assert isinstance(observed_requests[-1]["messages"][1]["content"], str)


async def test_run_groq_agent_repairs_invalid_schema_once(monkeypatch):
    calls = 0

    class RepairHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: ANN001
            return

        def do_POST(self):
            nonlocal calls
            calls += 1
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            body_obj = (
                {"elements": {"composition": 8, "lighting": 7}, "composition": {}}
                if calls == 1
                else {
                    "observations": ["Bright figure centers at D4."],
                    "techniques": [],
                    "elements": {"composition": 8, "lighting": 7},
                    "composition": {"subject_x": 0.5, "subject_y": 0.5},
                    "note": "Centred balance.",
                }
            )
            reply = json.dumps(
                {
                    "id": f"repair-{calls}",
                    "choices": [{"message": {"content": json.dumps(body_obj)}}],
                    "usage": {"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70},
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

    server = ThreadingHTTPServer(("127.0.0.1", 0), RepairHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setattr(settings, "groq_api_key", "gsk_local_integration_test")
        monkeypatch.setattr(settings, "groq_base_url", f"http://127.0.0.1:{server.server_port}")
        result, model_label = await groq_fallback.run_groq_agent(
            analyst.lens_agent("composer"),
            prompt="Analyze composition.",
            images=None,
            schema=analyst.SCHEMAS["composer"],
            user_id="judge-demo",
            state=analyst.state_for(
                Shot(
                    id="s1",
                    user_id="judge-demo",
                    kind=ShotKind.PHOTO,
                    filename="a.jpg",
                    mime_type="image/jpeg",
                )
            ),
        )
    finally:
        server.shutdown()
        server.server_close()

    assert calls == 2
    assert result.composition.subject_x == 0.5
    assert model_label.startswith("groq:")
