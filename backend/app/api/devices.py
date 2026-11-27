"""Native Android identity, notification target, and device revocation."""

import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.api import auth
from app.api.auth import current_user
from app.api.deps import get_context
from app.api.pairing import token_fingerprint
from app.domain.entities import CameraCapabilities, User, now
from app.infra import repository as repo
from app.services.context import Context

router = APIRouter(tags=["devices"])


class NotificationTargetIn(BaseModel):
    target: str = Field(default="", max_length=512)


@router.put("/api/devices/current/camera-capabilities", status_code=204)
async def set_camera_capabilities(
    body: CameraCapabilities,
    session_user: dict = Depends(current_user),
    ctx: Context = Depends(get_context),
) -> Response:
    device_id = session_user.get("device_id", "")
    if not device_id:
        raise HTTPException(409, "A native device session is required")
    device = await repo.find_device(ctx.store, device_id)
    if device is None or device["user_id"] != session_user["id"]:
        raise HTTPException(404, "Device session not found")
    await repo.set_device_camera_capabilities(ctx.store, device_id, body)
    return Response(status_code=204)


async def _issue_android_session(
    ctx: Context,
    user_id: str,
    email: str,
    name: str,
    picture: str,
    device: str,
    auth_method: str,
) -> auth.AndroidSessionOut:
    """Upsert the user and issue a revocable 30-day Android device session."""
    user = await repo.find_user(ctx.store, user_id) or User(id=user_id, email=email)
    user.email = email
    user.name = name or user.name
    user.picture = picture or user.picture
    await repo.put_user(ctx.store, user)

    label = device.strip()[:60] or "Android"
    token = secrets.token_urlsafe(32)
    expires_at = now() + timedelta(days=30)
    await repo.put_device(
        ctx.store,
        token_fingerprint(token),
        user.id,
        label,
        expires_at=expires_at,
        auth_method=auth_method,
    )
    await repo.record(
        ctx.store,
        user.id,
        "identity",
        "device_signed_in",
        {"device": label, "auth_method": auth_method},
    )
    return auth.AndroidSessionOut(token=token, expires_at=expires_at, user=user)


@router.post(
    "/auth/android/session",
    response_model=auth.AndroidSessionOut,
    status_code=status.HTTP_201_CREATED,
)
async def android_session(
    body: auth.AndroidSessionIn,
    claims: dict = Depends(auth.verify_android_token),
    ctx: Context = Depends(get_context),
) -> auth.AndroidSessionOut:
    return await _issue_android_session(
        ctx,
        user_id=claims["sub"],
        email=claims["email"],
        name=claims.get("name", ""),
        picture=claims.get("picture", ""),
        device=body.device,
        auth_method="google",
    )


@router.post(
    "/auth/android/judge-session",
    response_model=auth.AndroidSessionOut,
    status_code=status.HTTP_201_CREATED,
)
async def android_judge_session(
    body: auth.AndroidJudgeSessionIn,
    ctx: Context = Depends(get_context),
) -> auth.AndroidSessionOut:
    """Issue a revocable Android device session using the configured judge passcode."""
    judge_user = auth.verify_judge_passcode(body.passcode)
    return await _issue_android_session(
        ctx,
        user_id=judge_user["id"],
        email=judge_user["email"],
        name=judge_user["name"],
        picture=judge_user["picture"],
        device=body.device,
        auth_method="judge_passcode",
    )


@router.delete("/api/devices/current", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_current_device(
    session_user: dict = Depends(current_user),
    ctx: Context = Depends(get_context),
) -> Response:
    device_id = session_user.get("device_id", "")
    if not device_id:
        raise HTTPException(409, "The current session is not a revocable device session")
    await repo.record(
        ctx.store,
        session_user["id"],
        "identity",
        "device_revoked",
        {"device": session_user.get("device", "Android")},
    )
    await repo.delete_device(ctx.store, device_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/api/devices/current/notifications",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def set_notifications(
    body: NotificationTargetIn,
    session_user: dict = Depends(current_user),
    ctx: Context = Depends(get_context),
) -> Response:
    device_id = session_user.get("device_id", "")
    if not device_id:
        raise HTTPException(409, "The current session is not a native device session")
    if not await repo.set_device_notification_target(ctx.store, device_id, body.target.strip()):
        raise HTTPException(404, "Device session not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
