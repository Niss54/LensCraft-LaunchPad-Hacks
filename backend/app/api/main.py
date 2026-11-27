import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.sessions import SessionMiddleware

from app.api import (
    account,
    app_links,
    auth,
    capture_sessions,
    deconstructions,
    deps,
    devices,
    drive,
    drive_auth,
    experiments,
    hybrid,
    ingress,
    inspirations,
    legal,
    live,
    memory,
    mobile,
    pairing,
    pubsub,
    push,
    scout_answers,
    scout_recommendations,
    shots,
    tasks,
)
from app.config import settings

logger = logging.getLogger("app.api")

app = FastAPI(title="LensCraft", version="0.1.0")

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    same_site=settings.session_same_site,
    https_only=settings.session_https_only,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception) -> JSONResponse:
    """Say what actually broke instead of "Internal Server Error". The traceback
    goes to the log; the one-line summary crosses the wire."""
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": f"{type(exc).__name__}: {exc}".strip()[:2000]},
    )


app.include_router(auth.router)
app.include_router(account.router)
app.include_router(legal.router)
app.include_router(app_links.router)
app.include_router(capture_sessions.router)
app.include_router(deconstructions.router)
app.include_router(devices.router)
app.include_router(drive.router)
app.include_router(drive_auth.router)
app.include_router(ingress.router)
app.include_router(inspirations.router)
app.include_router(shots.router)
app.include_router(pairing.router)
app.include_router(experiments.router)
app.include_router(tasks.router)
app.include_router(push.router)
app.include_router(scout_answers.router)
app.include_router(scout_recommendations.router)
app.include_router(live.router)
app.include_router(memory.router)
app.include_router(mobile.router)
app.include_router(pubsub.router)
app.include_router(hybrid.router)


def mount_frontend(application: FastAPI, dist: "Path | None" = None) -> bool:
    """Serve the built Vue app from this service when it was bundled into the image.

    One service, one origin: no CORS, the session cookie simply works. Unknown paths
    fall back to index.html so client routes survive a refresh; /api, /auth, /drive
    and /pubsub are left alone so a mistyped path 404s instead of returning HTML.
    """
    from fastapi.responses import FileResponse, HTMLResponse
    from fastapi.staticfiles import StaticFiles

    dist = (dist or Path(__file__).resolve().parents[2] / "static").resolve()
    index = dist / "index.html"
    if not index.exists():
        return False

    if (dist / "assets").is_dir():
        application.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    def _serve_index() -> FileResponse | HTMLResponse:
        token = legal.normalize_site_verification_token(settings.google_site_verification)
        if not token:
            return FileResponse(index)
        raw_html = index.read_text(encoding="utf-8")
        meta_tag = f'<meta name="google-site-verification" content="{token}" />'
        if "</head>" in raw_html:
            injected = raw_html.replace("</head>", f"  {meta_tag}\n</head>", 1)
        else:
            injected = f"{meta_tag}\n{raw_html}"
        return HTMLResponse(content=injected)

    @application.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith(("api/", "auth/", "drive/", "pubsub/", "tasks/")):
            raise HTTPException(404, "not found")
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(dist):
            return FileResponse(candidate)
        return _serve_index()

    return True


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "models": {
            "flash": settings.model_flash,
            "flash_fallback": settings.model_flash_fallback,
            "groq_fallback": bool(settings.groq_api_key.strip()),
            "groq_vision": settings.groq_vision_model,
            "groq_text": settings.groq_text_model,
            "live": settings.model_live,
            "hybrid_fallback": settings.hybrid_client_model,
        },
        "pipeline": "in-process" if settings.in_process_pipeline else "pubsub",
        "region": settings.gcp_location,
        "ports": deps.describe(),
        "hybrid_inference": "firebase_ai_logic",
        "event": "LaunchPad Hacks",
    }


# Registered last: the SPA catch-all must not shadow the API routes above.
mount_frontend(app)
