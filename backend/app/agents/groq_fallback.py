"""Groq OpenAI-compatible multimodal/text fallback when Gemini quotas exhaust."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
import uuid
from io import BytesIO
from types import SimpleNamespace
from typing import Any

import httpx
from google.adk.agents import BaseAgent, LlmAgent
from google.genai import types
from PIL import Image, ImageOps
from pydantic import BaseModel, ValidationError

from app.config import settings

logger = logging.getLogger(__name__)

MODEL_USAGE_LOG_PREFIX = "SHOOTS_MODEL_USAGE "
_MAX_GROQ_IMAGE_EDGE = 384
_TEMPLATE_PATTERN = re.compile(r"\{([a-zA-Z0-9_]+)(\?)?\}")
_THINK_PATTERN = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)
_RETRY_TEXT_RE = re.compile(r"try again in ([0-9]+(?:\.[0-9]+)?)s", flags=re.IGNORECASE)


def compact_json_schema(node: Any) -> Any:
    """Strip redundant ``title`` / ``description`` prose to stay under tight TPM caps."""
    if isinstance(node, dict):
        return {
            k: compact_json_schema(v) for k, v in node.items() if k not in {"title", "description"}
        }
    if isinstance(node, list):
        return [compact_json_schema(item) for item in node]
    return node


def parse_json_text(text: str) -> dict[str, Any]:
    """Extract and parse a JSON object from model text, ignoring fences/think tags."""
    cleaned = _THINK_PATTERN.sub("", text).strip()
    if cleaned.startswith("```"):
        parts = cleaned.split("```")
        if len(parts) >= 2:
            cleaned = parts[1].removeprefix("json").strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start and not cleaned.startswith("{"):
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def render_instruction(template: str, state: dict[str, Any] | None) -> str:
    """Substitute ADK-style ``{key}`` and ``{key?}`` placeholders from ``state``."""
    values = state or {}

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        optional = bool(match.group(2))
        if key not in values or values[key] is None:
            return "" if optional else match.group(0)
        val = values[key]
        if isinstance(val, str):
            return val
        if isinstance(val, BaseModel):
            return val.model_dump_json()
        return json.dumps(val, ensure_ascii=False)

    return _TEMPLATE_PATTERN.sub(replace, template)


def downscale_for_groq(data: bytes, max_edge: int = _MAX_GROQ_IMAGE_EDGE) -> str:
    """Resize large images so vision calls fit Groq free-tier TPM limits cleanly."""
    with Image.open(BytesIO(data)) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")
        if max(image.size) > max_edge:
            image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
        buf = BytesIO()
        image.save(buf, format="JPEG", quality=75, optimize=True)
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def apply_leaf_callback(
    leaf: LlmAgent,
    prompt: str,
    images: list[types.Part] | None,
) -> tuple[str, list[bytes]]:
    """Run ``before_model_callback`` (e.g., Analyst lens eye isolation) cleanly."""
    parts: list[types.Part] = [types.Part(text=prompt), *(images or [])]
    request = SimpleNamespace(contents=[types.Content(role="user", parts=parts)])
    callback = getattr(leaf, "before_model_callback", None)
    if callback is not None:
        callback(None, request)

    texts: list[str] = []
    image_bytes: list[bytes] = []
    for content in request.contents or []:
        for part in getattr(content, "parts", None) or []:
            text = getattr(part, "text", None)
            if text:
                texts.append(text)
            inline = getattr(part, "inline_data", None)
            if inline is not None and getattr(inline, "data", None):
                image_bytes.append(bytes(inline.data))
    return "\n\n".join(texts).strip() or prompt, image_bytes


def _flatten_leaves(node: BaseAgent) -> list[LlmAgent]:
    leaves: list[LlmAgent] = []
    if isinstance(node, LlmAgent):
        leaves.append(node)
    for child in getattr(node, "sub_agents", None) or []:
        leaves.extend(_flatten_leaves(child))
    return leaves


async def _post_groq_chat(
    client: httpx.AsyncClient,
    payload: dict[str, Any],
    *,
    api_key: str,
    base_url: str,
) -> dict[str, Any]:
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    last_error: Exception | None = None
    for attempt in range(3):
        response = await client.post(url, headers=headers, json=payload)
        if response.status_code == 200:
            return response.json()
        if response.status_code in {429, 500, 502, 503, 504} and attempt < 2:
            retry_after = response.headers.get("retry-after", "")
            body_wait = _RETRY_TEXT_RE.search(response.text)
            raw_delay = retry_after or (body_wait.group(1) if body_wait else "")
            try:
                delay = max(1.0, min(float(raw_delay) + 0.5, 45.0))
            except ValueError:
                delay = 2.0 * (attempt + 1)
            await asyncio.sleep(delay)
            last_error = RuntimeError(f"Groq HTTP {response.status_code}: {response.text[:300]}")
            continue
        raise RuntimeError(f"Groq HTTP {response.status_code}: {response.text[:300]}")
    raise last_error or RuntimeError("Groq fallback failed")


async def invoke_leaf[T: BaseModel](
    client: httpx.AsyncClient,
    leaf: LlmAgent,
    *,
    prompt: str,
    images: list[types.Part] | None,
    schema: type[T],
    state: dict[str, Any] | None,
    user_id: str,
    workflow: str,
) -> tuple[T, str]:
    """Execute one ``LlmAgent`` leaf via Groq and validate against ``schema``."""
    raw_instruction = leaf.instruction if isinstance(leaf.instruction, str) else ""
    system_text = render_instruction(raw_instruction, state)
    schema_json = json.dumps(compact_json_schema(schema.model_json_schema()), separators=(",", ":"))
    system_message = (
        f"{system_text}\n\n"
        "Respond with ONLY a single valid JSON object matching this exact JSON Schema "
        f"(no markdown fences, no commentary):\n{schema_json}"
    ).strip()

    user_prompt, image_blobs = apply_leaf_callback(leaf, prompt, images)
    use_vision = bool(image_blobs)
    model = settings.groq_vision_model if use_vision else settings.groq_text_model

    if use_vision:
        user_content: str | list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
        for raw_bytes in image_blobs:
            data_url = downscale_for_groq(raw_bytes)
            user_content.append({"type": "image_url", "image_url": {"url": data_url}})
    else:
        user_content = user_prompt

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_message},
        {"role": "user", "content": user_content},
    ]

    parsed: T | None = None
    data: dict[str, Any] = {}
    last_validation_error: Exception | None = None
    for repair_round in range(2):
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "response_format": {"type": "json_object"},
            "max_tokens": 2048,
            "temperature": 0.2,
        }
        data = await _post_groq_chat(
            client,
            payload,
            api_key=settings.groq_api_key.strip(),
            base_url=settings.groq_base_url,
        )
        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError(f"Groq {model} returned no choices for {leaf.name}")
        content = str(choices[0].get("message", {}).get("content") or "").strip()
        if not content:
            raise RuntimeError(f"Groq {model} returned empty content for {leaf.name}")
        try:
            parsed = schema.model_validate(parse_json_text(content))
            break
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            last_validation_error = exc
            if repair_round == 1:
                raise
            messages = [
                *messages,
                {"role": "assistant", "content": content},
                {
                    "role": "user",
                    "content": (
                        "Your previous JSON failed schema validation:\n"
                        f"{str(exc)[:500]}\n"
                        "Return the COMPLETE fixed JSON object matching every required field."
                    ),
                },
            ]

    assert parsed is not None, last_validation_error
    usage = data.get("usage") or {}
    telemetry = {
        "receipt_id": str(data.get("id") or f"groq-{uuid.uuid4().hex[:12]}"),
        "user_id": user_id,
        "workflow": workflow,
        "agent": leaf.name,
        "invocation_id": str(data.get("id") or ""),
        "model_version": f"groq:{model}",
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "cached_tokens": 0,
        "tool_tokens": 0,
        "candidate_tokens": int(usage.get("completion_tokens") or 0),
        "thought_tokens": 0,
        "total_tokens": int(usage.get("total_tokens") or 0),
        "web_grounding_queries": 0,
        "image_grounding_queries": 0,
    }
    logger.info("%s%s", MODEL_USAGE_LOG_PREFIX, json.dumps(telemetry, separators=(",", ":")))
    return parsed, f"groq:{model}"


async def run_groq_agent[T: BaseModel](
    agent: BaseAgent,
    *,
    prompt: str,
    images: list[types.Part] | None,
    schema: type[T],
    user_id: str,
    state: dict[str, Any] | None,
) -> tuple[T, str]:
    """Run one single-agent task through Groq when Gemini is unavailable."""
    leaves = _flatten_leaves(agent)
    if not leaves:
        raise RuntimeError(f"{agent.name} has no LlmAgent leaf for Groq fallback")
    async with httpx.AsyncClient(timeout=45.0) as client:
        return await invoke_leaf(
            client,
            leaves[0],
            prompt=prompt,
            images=images,
            schema=schema,
            state=state,
            user_id=user_id,
            workflow=agent.name,
        )


async def run_groq_workflow(
    agent: BaseAgent,
    *,
    prompt: str,
    images: list[types.Part] | None,
    state: dict[str, Any] | None,
    outputs: dict[str, type[BaseModel]],
    user_id: str,
) -> tuple[dict[str, Any], dict[str, float], dict[str, str], str]:
    """Run an ADK workflow (lenses + synthesizer) sequentially over Groq.

    Sequential execution respects Groq free-tier vision ITPM quotas while keeping
    per-leaf error isolation intact so quorum checks settle normally.
    """
    leaves = _flatten_leaves(agent)
    session_state = dict(state or {})
    parsed_outputs: dict[str, Any] = {}
    latency: dict[str, float] = {}
    errors: dict[str, str] = {}
    models_used: list[str] = []
    started = time.monotonic()

    async with httpx.AsyncClient(timeout=45.0) as client:
        for leaf in leaves:
            key = leaf.output_key or leaf.name
            schema = outputs.get(key) or leaf.output_schema
            if schema is None:
                continue
            try:
                value, model_label = await invoke_leaf(
                    client,
                    leaf,
                    prompt=prompt,
                    images=images,
                    schema=schema,
                    state=session_state,
                    user_id=user_id,
                    workflow=agent.name,
                )
                parsed_outputs[key] = value
                session_state[key] = value.model_dump(mode="json")
                latency[key] = time.monotonic() - started
                models_used.append(model_label)
            except Exception as exc:  # noqa: BLE001 — reported per leaf, quorum decides
                logger.warning("Groq workflow leaf %s failed: %s", key, exc)
                errors[key] = f"{type(exc).__name__}: {str(exc)[:160]}"

    summary_model = models_used[0] if models_used else f"groq:{settings.groq_vision_model}"
    return parsed_outputs, latency, errors, summary_model
