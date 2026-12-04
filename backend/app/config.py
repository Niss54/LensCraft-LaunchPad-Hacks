"""Single source of truth for models, caps, topics and environment config.

AGENTS.md golden rule: no scattered literals. Every cap, model ID and topic
name lives here.
"""

import os
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Models -----------------------------------------------------------
    # Gemini 3.5+ model IDs verified against the Vertex publisher model list.
    #
    #   gemini-3.7-flash     Analyst, Scout, Judge. Every image/contact sheet.
    #   veo-3.1-fast         Optional manually invoked legacy Director only.
    #   gemini-live-2.5      Voice review of a shot from the phone (Multimodal UX).
    model_flash: str = "gemini-3.7-flash"
    #: Fast Gemini 3.5+ fallback when the primary model hits daily Free Tier quota or 503 overload.
    model_flash_fallback: str = "gemini-3.5-flash-lite"
    #: Thinking level applied to Gemini 3.x Flash agents to avoid multi-minute thought latency.
    model_thinking_level: str = "LOW"
    #: Optional Groq fallback provider when Gemini primary + fallback quotas exhaust.
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_vision_model: str = "qwen/qwen3.8-27b"
    groq_text_model: str = "openai/gpt-oss-120b"
    model_video: str = "veo-3.1-fast-generate-001"
    model_live: str = "gemini-live-2.5-flash-native-audio"
    #: Client-side Firebase AI Logic fallback model when on-device Gemini Nano
    #: is unavailable or unsupported (client-side hybrid inference).
    hybrid_client_model: str = "gemini-3-flash-preview"

    # --- Director: optional manually invoked legacy capability -----------------
    #: Veo 3.1 accepts 4, 6 or 8 seconds. Long enough to show the technique.
    clip_seconds: int = 6
    clip_aspect: str = "9:16"
    clip_resolution: str = "720p"

    # Veo is a long-running operation; these bound the polling loop.
    generate_poll_seconds: float = 5.0
    generate_timeout_seconds: float = 600.0

    # --- Coach: Gemini Live voice review of one shot ------------------------
    #: Live native-audio models are served from us-central1.
    live_location: str = "us-central1"
    live_voice: str = "Kore"
    #: A session is closed after this long; the phone can open another.
    live_max_minutes: int = 10

    # --- Pipeline caps (docs/domain-model.md) -----------------------------
    #: Long edge the Analyst sees. Composition judgement does not need more.
    analyst_max_edge: int = 1536
    #: Frames sampled from a video before tiling: scene cuts merged with an even
    #: spread, at least ``min`` so a single continuous shot still shows motion.
    video_min_frames: int = 6
    video_max_frames: int = 12
    contact_sheet_cols: int = 4
    # --- Analyst panel (domain/panel.py) ---------------------------------------
    #: A lens's sighting below this is ignored before the vote.
    panel_min_confidence: float = 0.4
    #: Lenses that must agree for a technique to count ...
    panel_min_agreement: int = 2
    #: ... unless the lens that owns the family saw it at least this confidently.
    panel_owner_confidence: float = 0.75
    #: Fewer lenses than this answering is not a reading; the stage retries.
    panel_quorum: int = 2
    #: The whole panel plus synthesis must finish within this.
    panel_timeout_seconds: float = 180.0
    #: Panels admitted concurrently by one Cloud Run process. Pub/Sub owns the
    #: remaining backlog; each admitted panel still runs its three lenses in parallel.
    analyst_max_concurrency: int = 2
    # One explicitly requested social story; below the Android 120s read timeout.
    deconstruction_timeout_seconds: float = 85.0
    deconstruction_lease_seconds: float = 150.0
    deconstruction_max_story_pages: int = 5
    deconstruction_max_evidence: int = 20
    deconstruction_max_details: int = 6
    deconstruction_max_artifacts: int = 6
    #: Below this the Judge will not count a vision tag as evidence.
    judge_min_confidence: float = 0.6
    #: An experiment nobody shoots for expires after this many days.
    experiment_ttl_days: int = 3
    #: Recent Experiment Records inspected for one measurable Change sentence.
    journey_experiments_back: int = 6
    #: Maximum accepted original. Shared by Drive and direct Phone Source ingress.
    max_upload_bytes: int = 200 * 1024 * 1024
    #: Camera inactivity that starts another natural Shoot. Scene grouping keeps
    #: its stricter four-minute domain rule.
    shoot_gap_minutes: int = 30
    #: A durable retrying Run older than this is replayed by the scheduled tick.
    run_repair_after_minutes: int = 15
    run_repair_limit: int = 20

    # --- Model call resilience --------------------------------------------
    max_model_retries: int = 4
    model_retry_base_seconds: float = 2.0
    model_retry_max_seconds: float = 30.0

    # --- Google Cloud -----------------------------------------------------
    google_api_key: str = ""
    gcp_project: str = ""
    #: Where the app runs: Cloud Run, Firestore, Pub/Sub, GCS.
    gcp_location: str = "asia-southeast2"
    #: Gemini 3.x is served from the global endpoint only.
    vertex_location: str = "global"
    #: Veo is us-central1 only.
    media_location: str = "us-central1"
    gcs_bucket: str = ""
    firestore_database: str = "(default)"
    use_vertex_ai: bool = False
    #: Firestore + Secret Manager instead of the in-memory store and local token
    #: files. Separate from ``gcp_project`` so local dev can use Vertex (needs the
    #: project) while keeping state on disk.
    cloud_state: bool = False

    # --- Pub/Sub (infra/topics.sh creates these) ---------------------------
    topic_media_new: str = "shoots.media.new"
    topic_media_ingested: str = "shoots.media.ingested"
    topic_media_analyzed: str = "shoots.media.analyzed"
    topic_media_judged: str = "shoots.media.judged"
    topic_experiment_closed: str = "shoots.experiment.closed"
    topic_keeper_changed: str = "shoots.keeper.changed"
    topic_account_delete: str = "shoots.account.delete"
    android_app_link_sha256: str = ""
    #: Empty = run stages in-process (local dev). Set to the public base URL of
    #: this service on Cloud Run so push subscriptions can reach /pubsub/*.
    pubsub_push_base_url: str = ""
    #: Pub/Sub push requests carry an OIDC token for this service account.
    pubsub_push_audience: str = ""

    # --- Web Push (decision 12) -------------------------------------------
    #: VAPID keys, base64url. Generate once; the public key ships to the PWA.
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    #: Contact for push services, from the environment (``mailto:`` or https).
    vapid_subject: str = ""

    # --- Scheduled tasks --------------------------------------------------
    #: Shared secret Cloud Scheduler sends as X-Tasks-Token. Empty disables /tasks.
    tasks_token: str = ""

    # --- Google Drive -----------------------------------------------------
    #: Name of the folder the app creates in the user's Drive on Connect.
    drive_folder_name: str = "LensCraft"
    #: Set to a directory to use it as the Drive folder instead of Google.
    #: Local dev and tests: the whole pipeline runs with no Google at all.
    drive_local_folder: str = ""
    #: Where LocalBlobStore keeps files.
    blob_root: str = "./.blobs"
    #: Webhook Drive calls when the watched folder changes.
    drive_webhook_url: str = "http://localhost:8000/drive/notify"
    #: Watch channels expire; the Scheduler renews them this often (hours).
    drive_channel_hours: int = 24
    #: Browser-restricted Google Picker key and numeric Cloud project id.
    #: Picker returns only opaque selected ids; the backend re-reads each file.
    drive_picker_api_key: str = ""
    drive_picker_app_id: str = ""
    drive_picker_max_files: int = 100

    # --- Auth -------------------------------------------------------------
    google_client_id: str = ""
    google_client_secret: str = ""
    session_secret: str = "dev-only-insecure-secret"
    session_same_site: str = "lax"
    session_https_only: bool = False
    oauth_redirect_uri: str = "http://localhost:8000/auth/callback"
    frontend_origin: str = "http://localhost:5173"
    #: Sign-in scopes. drive.file is non-sensitive, so the shared consent screen
    #: stays in production untouched. The app creates the user's LensCraft folder
    #: with it and shares that folder with ``drive_service_account``, which then
    #: watches and downloads everything dropped there (domain-model decision 11).
    oauth_scopes: str = "openid email profile https://www.googleapis.com/auth/drive.file"
    #: The identity that reads the Drive folder and runs the pipeline on Cloud Run.
    #: Locally, ADC impersonates it (``gcloud auth application-default login
    #: --impersonate-service-account``).
    #: Set from the environment; ``infra/deploy.sh`` passes it into the service.
    drive_service_account: str = ""
    allow_dev_login: bool = False
    #: Optional secret passcode enabling /auth/judge-login for LaunchPad Hacks reviewers.
    judge_access_code: str = ""
    #: Optional Google Search Console verification file/meta token served at origin.
    google_site_verification: str = ""
    render_external_url: str = ""
    railway_public_domain: str = ""
    railway_static_url: str = ""
    railway_volume_mount_path: str = ""
    railway_environment_id: str = ""
    k_service: str = ""

    @model_validator(mode="after")
    def _apply_hosting_defaults(self) -> "Settings":
        fields = self.model_fields_set
        volume_mount = self.railway_volume_mount_path.strip().rstrip("/")
        if volume_mount and "blob_root" not in fields:
            self.blob_root = f"{volume_mount}/blobs"

        base = self.render_external_url.strip().rstrip(
            "/"
        ) or self.railway_static_url.strip().rstrip("/")
        if not base and self.railway_public_domain.strip():
            domain = self.railway_public_domain.strip().rstrip("/")
            base = domain if domain.startswith(("http://", "https://")) else f"https://{domain}"
        if not base:
            return self
        if "frontend_origin" not in fields:
            self.frontend_origin = base
        if "oauth_redirect_uri" not in fields:
            self.oauth_redirect_uri = f"{base}/auth/callback"
        if "drive_webhook_url" not in fields:
            self.drive_webhook_url = f"{base}/drive/notify"
        if "session_https_only" not in fields and base.startswith("https://"):
            self.session_https_only = True
        return self

    @property
    def dev_login_allowed(self) -> bool:
        """Email-only login is a loopback development aid, never hosted auth."""
        if not self.allow_dev_login or any(
            (
                self.cloud_state,
                self.gcs_bucket,
                self.render_external_url,
                self.railway_public_domain,
                self.railway_static_url,
                self.railway_environment_id,
                self.railway_volume_mount_path,
                self.k_service,
                self.session_https_only,
            )
        ):
            return False
        try:
            return all(
                urlsplit(url).scheme in {"http", "https"}
                and urlsplit(url).hostname in {"localhost", "127.0.0.1", "::1"}
                for url in (self.frontend_origin, self.oauth_redirect_uri)
            )
        except ValueError:
            return False

    @property
    def in_process_pipeline(self) -> bool:
        """No Pub/Sub configured: stages chain directly. Same code, no bus."""
        return not self.pubsub_push_base_url


settings = Settings()


def export_genai_environment(target: dict[str, str] | None = None) -> dict[str, str]:
    """Publish our settings as the environment variables google-genai reads."""
    target = os.environ if target is None else target

    wanted: dict[str, str] = {}
    if settings.use_vertex_ai:
        wanted["GOOGLE_GENAI_USE_VERTEXAI"] = "true"
        if settings.gcp_project:
            wanted["GOOGLE_CLOUD_PROJECT"] = settings.gcp_project
        if settings.vertex_location:
            wanted["GOOGLE_CLOUD_LOCATION"] = settings.vertex_location
        # User ADC has no quota project by default and Vertex refuses such calls
        # with a 403; google-auth honours this variable, so set it here rather
        # than depending on every dev machine having run set-quota-project.
        if settings.gcp_project:
            wanted["GOOGLE_CLOUD_QUOTA_PROJECT"] = settings.gcp_project
    elif settings.google_api_key:
        wanted["GOOGLE_GENAI_USE_VERTEXAI"] = "false"
        wanted["GOOGLE_API_KEY"] = settings.google_api_key

    applied = {key: value for key, value in wanted.items() if not target.get(key)}
    target.update(applied)
    return applied


export_genai_environment()
