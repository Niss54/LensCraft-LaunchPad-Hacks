"""Shared ADK plumbing: run an agent over image(s) and get validated pydantic back.

Every agent in the pipeline goes through here, so the image-passing and
structured-output conventions live in exactly one place.
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.runners import InMemoryRunner
from google.genai import types
from pydantic import BaseModel

from app.agents import groq_fallback
from app.agents.retry import flatten_exception_text, with_retry
from app.config import settings

APP_NAME = "lenscraft"
MODEL_USAGE_LOG_PREFIX = "SHOOTS_MODEL_USAGE "

logger = logging.getLogger(__name__)

_FALLBACK_MARKERS = (
    "429",
    "resource_exhausted",
    "quota",
    "503",
    "unavailable",
    "404",
    "not_found",
    "readtimeout",
    "deadline_exceeded",
)

# API key, auth, billing, or internal provider failures trigger Groq backup cleanly
# (unlike Gemini->Gemini flash fallback, which shares the same GOOGLE_API_KEY).
_GROQ_KEY_FAILURE_MARKERS = (
    "api_key",
    "api key",
    "401",
    "unauthenticated",
    "403",
    "permission_denied",
    "500",
    "internal",
    "suspended",
    "leaked",
    "billing",
    "expired",
)

_MIME_BY_SUFFIX = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def _thinking_content_config() -> types.GenerateContentConfig | None:
    raw = (settings.model_thinking_level or "").strip().upper()
    if not raw:
        return None
    try:
        level = types.ThinkingLevel(raw)
    except ValueError:
        return None
    return types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level=level))


def _walk_llm_agents(node: BaseAgent) -> list[LlmAgent]:
    found: list[LlmAgent] = []
    if isinstance(node, LlmAgent):
        found.append(node)
    for child in getattr(node, "sub_agents", None) or []:
        found.extend(_walk_llm_agents(child))
    return found


def _apply_agent_runtime(
    agent: BaseAgent, *, model_override: str | None = None
) -> tuple[list[tuple[LlmAgent, Any, Any]], str]:
    saved: list[tuple[LlmAgent, Any, Any]] = []
    thinking_cfg = _thinking_content_config()
    primary_model = ""
    for leaf in _walk_llm_agents(agent):
        saved.append((leaf, leaf.model, leaf.generate_content_config))
        if not primary_model and isinstance(leaf.model, str):
            primary_model = leaf.model
        if model_override:
            leaf.model = model_override
        if thinking_cfg is not None:
            if leaf.generate_content_config is None:
                leaf.generate_content_config = thinking_cfg
            elif leaf.generate_content_config.thinking_config is None:
                leaf.generate_content_config = leaf.generate_content_config.model_copy(
                    update={"thinking_config": thinking_cfg.thinking_config}
                )
    return saved, (model_override or primary_model)


def _restore_agent_runtime(saved: list[tuple[LlmAgent, Any, Any]]) -> None:
    for leaf, orig_model, orig_cfg in saved:
        leaf.model = orig_model
        leaf.generate_content_config = orig_cfg


def _fallback_model_for(current_model: str) -> str:
    fallback = (settings.model_flash_fallback or "").strip()
    if not fallback or fallback == current_model:
        return ""
    return fallback


def _is_fallback_eligible(error: BaseException, current_model: str) -> bool:
    if isinstance(error, asyncio.CancelledError) or not _fallback_model_for(current_model):
        return False
    lower = flatten_exception_text(error).lower()
    return any(marker in lower for marker in _FALLBACK_MARKERS)


def _is_groq_fallback_eligible(error: BaseException) -> bool:
    if not settings.groq_api_key.strip():
        return False
    if isinstance(error, asyncio.CancelledError | _WorkflowBudgetTimeout):
        return False
    lower = flatten_exception_text(error).lower()
    return any(marker in lower for marker in (*_FALLBACK_MARKERS, *_GROQ_KEY_FAILURE_MARKERS))


def image_part(path: str | Path) -> types.Part:
    """Read an image off disk into a Gemini inline part."""
    path = Path(path)
    mime = _MIME_BY_SUFFIX.get(path.suffix.lower())
    if mime is None:
        raise ValueError(f"unsupported image type: {path.suffix}")
    return types.Part.from_bytes(data=path.read_bytes(), mime_type=mime)


def bytes_part(data: bytes, mime_type: str = "image/png") -> types.Part:
    """For images we generate in-memory (grid overlays, contact sheets, crops)."""
    return types.Part.from_bytes(data=data, mime_type=mime_type)


async def run_agent[T: BaseModel](
    agent: BaseAgent,
    *,
    prompt: str,
    images: list[types.Part] | None = None,
    schema: type[T],
    user_id: str = "system",
    state: dict[str, Any] | None = None,
) -> T:
    """Invoke ``agent`` with text + images, returning its structured output.
    ``state`` seeds session state for ``{key}`` templates in the instruction.

    Raises ``RuntimeError`` if the agent produced no parsable final response —
    callers decide whether that is fatal or a dismissable suspect.
    """
    parts: list[types.Part] = [types.Part(text=prompt), *(images or [])]
    message = types.Content(role="user", parts=parts)

    async def attempt() -> T:
        # A fresh runner and session per attempt: a retry after a partial failure
        # must not inherit half-written state from the call that failed.
        runner = InMemoryRunner(agent=agent, app_name=APP_NAME)
        session = await runner.session_service.create_session(
            app_name=APP_NAME, user_id=user_id, state=dict(state or {})
        )

        final_text: str | None = None
        usage_events: set[str] = set()
        async for event in runner.run_async(
            user_id=user_id, session_id=session.id, new_message=message
        ):
            _log_model_usage(event, user_id, agent.name, usage_events)
            if event.is_final_response() and event.content and event.content.parts:
                final_text = "".join(part.text or "" for part in event.content.parts)

        if not final_text:
            raise RuntimeError(f"{agent.name} returned no final response")

        return schema.model_validate(_loads(final_text))

    def note(attempt_number: int, delay: float, error: BaseException) -> None:
        logger.warning(
            "%s attempt %d failed (%s); retrying in %.1fs",
            agent.name,
            attempt_number,
            str(error)[:120],
            delay,
        )

    try:
        value, _ = await _run_with_model_fallback(agent, lambda: with_retry(attempt, on_retry=note))
        return value
    except Exception as gemini_error:
        if not _is_groq_fallback_eligible(gemini_error):
            raise
        logger.warning(
            "%s Gemini exhausted (%s); switching to Groq fallback",
            agent.name,
            flatten_exception_text(gemini_error)[:160],
        )
        value, _ = await groq_fallback.run_groq_agent(
            agent,
            prompt=prompt,
            images=images,
            schema=schema,
            user_id=user_id,
            state=state,
        )
        return value


class _WorkflowBudgetTimeout(TimeoutError):
    """Distinguishes local workflow budget expiry from upstream model timeouts."""

    no_retry = True


async def _run_with_model_fallback(agent: BaseAgent, invoke):
    saved, active_model = _apply_agent_runtime(agent)
    try:
        return await invoke(), active_model
    except _WorkflowBudgetTimeout:
        raise
    except Exception as primary_error:
        fallback = _fallback_model_for(active_model)
        if not fallback or not _is_fallback_eligible(primary_error, active_model):
            raise
        logger.warning(
            "%s primary model %s failed (%s); falling back to %s",
            agent.name,
            active_model,
            flatten_exception_text(primary_error)[:160],
            fallback,
        )
        _restore_agent_runtime(saved)
        saved = []
        saved, fallback_model = _apply_agent_runtime(agent, model_override=fallback)
        return await invoke(), fallback_model
    finally:
        if saved:
            _restore_agent_runtime(saved)


@dataclass
class WorkflowResult:
    """What a workflow left in session state, typed, plus who took how long."""

    outputs: dict[str, Any] = field(default_factory=dict)
    latency: dict[str, float] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    model_used: str = ""


async def run_workflow(
    agent: BaseAgent,
    *,
    prompt: str,
    images: list[types.Part] | None = None,
    state: dict[str, Any] | None = None,
    outputs: dict[str, type[BaseModel]],
    user_id: str = "system",
    timeout: float | None = None,
) -> WorkflowResult:
    """Run a workflow agent (Sequential/Parallel/Loop) and collect its
    sub-agents' ``output_key`` values from session state, validated against
    ``outputs``. A sub-agent whose output is missing or malformed is reported
    in ``errors`` rather than failing the run: the caller decides on quorum.
    """
    parts: list[types.Part] = [types.Part(text=prompt), *(images or [])]
    message = types.Content(role="user", parts=parts)

    async def execute() -> tuple[dict[str, Any], dict[str, float]]:
        runner = InMemoryRunner(agent=agent, app_name=APP_NAME)
        session = await runner.session_service.create_session(
            app_name=APP_NAME, user_id=user_id, state=dict(state or {})
        )
        started = time.monotonic()
        last_seen: dict[str, float] = {}
        usage_events: set[str] = set()
        async for event in runner.run_async(
            user_id=user_id, session_id=session.id, new_message=message
        ):
            _log_model_usage(event, user_id, agent.name, usage_events)
            if event.author:
                last_seen[event.author] = time.monotonic() - started
        stored = await runner.session_service.get_session(
            app_name=APP_NAME, user_id=user_id, session_id=session.id
        )
        return (dict(stored.state) if stored else {}), last_seen

    async def invoke_once() -> tuple[dict[str, Any], dict[str, float]]:
        if not timeout:
            return await execute()

        def run_isolated() -> tuple[dict[str, Any], dict[str, float]]:
            return asyncio.run(execute())

        task = asyncio.create_task(
            asyncio.to_thread(run_isolated),
            name=f"{agent.name}-workflow",
        )
        try:
            done, _ = await asyncio.wait({task}, timeout=timeout)
        except BaseException:
            task.cancel()
            task.add_done_callback(_consume_background_task)
            raise
        if task not in done:
            task.cancel()
            task.add_done_callback(_consume_background_task)
            raise _WorkflowBudgetTimeout(f"{agent.name} exceeded its {timeout:g}s workflow budget")
        return await task

    def note_workflow(attempt_number: int, delay: float, error: BaseException) -> None:
        logger.warning(
            "%s workflow attempt %d failed (%s); retrying in %.1fs",
            agent.name,
            attempt_number,
            flatten_exception_text(error)[:120],
            delay,
        )

    try:
        (state_out, last_seen), model_used = await _run_with_model_fallback(
            agent,
            lambda: with_retry(
                invoke_once,
                attempts=min(settings.max_model_retries, 3),
                on_retry=note_workflow,
            ),
        )
    except Exception as gemini_error:
        if not _is_groq_fallback_eligible(gemini_error):
            raise
        logger.warning(
            "%s workflow Gemini exhausted (%s); switching to Groq fallback",
            agent.name,
            flatten_exception_text(gemini_error)[:160],
        )
        (
            parsed_outputs,
            groq_latency,
            groq_errors,
            groq_model,
        ) = await groq_fallback.run_groq_workflow(
            agent,
            prompt=prompt,
            images=images,
            state=state,
            outputs=outputs,
            user_id=user_id,
        )
        return WorkflowResult(
            outputs=parsed_outputs,
            latency=groq_latency,
            errors=groq_errors,
            model_used=groq_model,
        )

    result = WorkflowResult(latency=last_seen, model_used=model_used)
    for key, schema in outputs.items():
        raw = state_out.get(key)
        if raw is None:
            result.errors[key] = "no output"
            continue
        try:
            data = _loads(raw) if isinstance(raw, str) else raw
            result.outputs[key] = schema.model_validate(data)
        except Exception as error:  # noqa: BLE001 — reported, quorum decides
            result.errors[key] = f"{type(error).__name__}: {str(error)[:160]}"
    return result


def _consume_background_task(task: asyncio.Task) -> None:
    """Retrieve a timed-out ADK task once its cancellation eventually settles."""
    try:
        task.result()
    except asyncio.CancelledError:
        return
    except Exception:
        logger.exception("timed-out ADK workflow failed during background cleanup")


def _log_model_usage(
    event: Any,
    user_id: str,
    workflow: str,
    seen: set[str],
) -> None:
    """Write one machine-readable receipt for each billable model response.

    ADK may deliver several event shapes for one invocation. ``event.id`` is
    the response identifier, so keeping it once prevents a streamed response
    from being counted twice. Retries use a fresh invocation and remain
    visible because they are real billable calls.
    """
    usage = getattr(event, "usage_metadata", None)
    if usage is None:
        return
    event_id = str(getattr(event, "id", "") or "")
    invocation_id = str(getattr(event, "invocation_id", "") or "")
    receipt_id = event_id or f"{invocation_id}:{getattr(event, 'author', '')}"
    if receipt_id in seen:
        return
    seen.add(receipt_id)
    grounding = getattr(event, "grounding_metadata", None)
    payload = {
        "receipt_id": receipt_id,
        "user_id": user_id,
        "workflow": workflow,
        "agent": str(getattr(event, "author", "") or workflow),
        "invocation_id": invocation_id,
        "model_version": str(getattr(event, "model_version", "") or ""),
        "prompt_tokens": int(usage.prompt_token_count or 0),
        "cached_tokens": int(usage.cached_content_token_count or 0),
        "tool_tokens": int(usage.tool_use_prompt_token_count or 0),
        "candidate_tokens": int(usage.candidates_token_count or 0),
        "thought_tokens": int(usage.thoughts_token_count or 0),
        "total_tokens": int(usage.total_token_count or 0),
        "web_grounding_queries": len(getattr(grounding, "web_search_queries", None) or []),
        "image_grounding_queries": len(getattr(grounding, "image_search_queries", None) or []),
    }
    logger.info("%s%s", MODEL_USAGE_LOG_PREFIX, json.dumps(payload, separators=(",", ":")))


def _loads(text: str) -> dict:
    """Tolerate fenced JSON, which models emit even when told not to."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```")[1]
        cleaned = cleaned.removeprefix("json").strip()
    return json.loads(cleaned)
