# LensCraft

Learn to see like yourself...

LensCraft learns from every Shot, closes each Shoot into a learning record, offers one personal Experiment, and tracks what changes.

It is built for the self-directed phone photographer who knows some Techniques but cannot tell whether their decisions are becoming deliberate or they are just getting lucky. LensCraft intercepts ordinary Camera still images, groups Scenes into one natural Shoot, records what repeated or varied, updates longitudinal memory, and chooses one justified next step. It does not score artistic quality.

A model may interpret a Shot. Only the photographer supplies Intent, Keeper preference, and the signal that a Change was an improvement. Unmarked Shots remain unknown rather than disliked.

Built for **[LaunchPad Hacks](https://launchpad-hacks.devpost.com/)** (hosted by Hack4TodayOrg). See [attributions, media credits, and disclosures](docs/attribution.md) for third-party libraries, Creative Commons reference media, and AI coding assistant credits.

## Demo & Testing Credentials

| Surface | Status / Location | Notes |
|---|---|---|
| **Source Repository** | [github.com/Niss54/LensCraft-LaunchPad-Hacks](https://github.com/Niss54/LensCraft-LaunchPad-Hacks) | Full-stack Web PWA, FastAPI + Google ADK backend, and Android client |
| **Live Web App** | [lenscraft-launchpad-hacks-production.up.railway.app](https://lenscraft-launchpad-hacks-production.up.railway.app) | Single-container Railway deployment (`Dockerfile` + `railway.json`); serves `/privacy` and `/terms` on the same origin |
| **Demo Video** | [LaunchPad Hacks Walkthrough (YouTube)](https://youtu.be/fIBM0W3FINc) | Full walkthrough covering Railway PWA, Exposure Triangle, Technique Filter, Study Card export, and Android Hybrid AI |
| **Android Client** | [v1.0.0 APK Release](https://github.com/Niss54/LensCraft-LaunchPad-Hacks/releases/tag/v1.0.0) · [`android/`](android/) | Debug demonstration APK, not a production-signed release; Kotlin + Compose + WorkManager Phone Source, Firebase AI Logic and reviewer access |
| **Sign-In Options** | Google OAuth 2.0 & Reviewer Demo Passcode (`LC-JUDGE-95F03A35`) | Endpoints: `POST /auth/judge-login` (web) and `POST /auth/android/judge-session` (Android) |

### Testing Credentials for Reviewers (No Google Account Setup Needed)

Because Google OAuth consent screens restrict arbitrary external accounts while in testing mode, reviewers can sign in immediately with the configured **Judge Demo Access (Passcode)** flow:

1. Open [the login page](https://lenscraft-launchpad-hacks-production.up.railway.app/login) on the deployed web app (or **Judge Demo Access (Passcode)** on Android).
2. Click **Judge Demo Access (Passcode)** and enter passcode:
   ```text
   LC-JUDGE-95F03A35
   ```
3. Once signed in, you can upload Shots, run Hybrid Quick Reads, trigger the multi-agent Analyst pipeline, inspect interactive **EXIF Exposure Triangle** telemetry on `ShotPage`, filter archive cards by **detected Technique** on `ShotsPage`, and export downloadable **Shoot Summary / Study Cards** (JSON, Markdown, and standalone HTML) from `ShootRecordPage` and `JourneyPage`.

The reviewer account is shared. Use only non-sensitive demonstration media you have permission to use. Other reviewers can see and change its records.

## Why This Stack (Problem-Driven Design)

* **Device-preferred Quick Read (`PREFER_ON_DEVICE`):** Firebase AI Logic can use a compatible, downloaded local model or fall back to cloud inference. Each returned read records the SDK-reported source and measured latency. This is not a guaranteed offline or sub-two-second workflow: uploading Shots, syncing records, and Deep Analysis use the server.
* **Single-Container Railway Docker Deployment:** Packaging the Vue 3 PWA and FastAPI + Google ADK backend into one Docker container on **Railway** keeps authentication cookies same-origin with zero CORS complexity and makes deployment repeatable with a single volume (`/data`). *(Optional Google Cloud Run scripts remain available in [`infra/`](infra/) for multi-service GCP setups.)*
* **Multi-Provider Resilience:** If primary Gemini quotas or timeouts trigger during deep analysis, [`groq_fallback.py`](backend/app/agents/groq_fallback.py) seamlessly routes bounded structured calls to Groq (`qwen/qwen3.8-27b` vision / `openai/gpt-oss-120b` text).

## Hybrid AI Architecture

LensCraft uses **Firebase AI Logic hybrid inference (`InferenceMode.PREFER_ON_DEVICE`)** with **Firebase App Check integration** (enforcement is a deployed Firebase setting, not established by source code alone) to deliver two levels of feedback across Web and Android:

| Layer | Where it runs | What it does | Implementation |
|---|---|---|---|
| **Quick Read (On-Device)** | Gemini Nano (Android AICore / Chrome Prompt API) | Preliminary impression, candidate Techniques, and mood when the local model is supported and available; latency is measured per read | [`HybridInference.kt`](android/app/src/main/java/com/shoots/app/ai/HybridInference.kt) · [`firebase.js`](frontend/src/firebase.js) |
| **Quick Read (Cloud Fallback)** | Firebase AI Logic (`gemini-3-flash-preview` → `gemini-3.5-flash-lite`) via **Firebase App Check** | Automatic cloud fallback when Gemini Nano is unavailable; persists authoritative `inference_source` to [`POST /api/hybrid/quick-read`](backend/app/api/hybrid.py) | Web: **reCAPTCHA Enterprise** · Android: **Play Integrity / Debug** |
| **Deep Analysis Panel** | Backend Google ADK (`SequentialAgent` + `ParallelAgent`: Tech, Comp, Story + Synthesizer) | Multi-lens Evidence, Findings, EXIF-verified Judge Criteria, Technique Map updates, Shoot settlement | [`analyst.py`](backend/app/agents/analyst.py) · [`runtime.py`](backend/app/agents/runtime.py) |
| **Multi-Provider Quota Backup** | Groq Cloud (`qwen/qwen3.8-27b` vision · `openai/gpt-oss-120b` text) | Bounded structured backup when Gemini quotas or timeouts trigger | [`groq_fallback.py`](backend/app/agents/groq_fallback.py) |

### Checking where a Quick Read ran

Use the source label and recorded latency on the Shot, not the configured preference, to establish where a particular read executed. `on_device` is evidence of that SDK result; `in_cloud` is cloud inference; `unknown` does not prove either. Device capability, model download, browser support, connectivity, App Check configuration, and quotas can affect availability.

Quick Read is a single preliminary model opinion. Deep Analysis separately uploads and processes the Shot on the server and may use configured cloud providers. An on-device Quick Read does not make the whole application private or offline. No current device benchmark is claimed here.

Submission scope is the autonomous still-image Shoot loop. Gemini Live, Live Scene Sessions, Scene Probes, the post-Shot Coach, a custom viewfinder, and video Analysis are parked outside the current submission and roadmap.

## Hackathon Scope & Disclosures (LaunchPad Hacks)

Key LaunchPad Hacks capabilities include interactive EXIF Exposure Triangle telemetry on every Shot, detected-Technique archive filtering across `ShotsPage`, downloadable Shoot Summary / Study Cards (JSON, Markdown, and standalone HTML), explicit **Finish this Shoot now** settlement, Firebase AI Logic hybrid Quick Reads with App Check integration, multi-provider Groq backup, and passcode-gated Judge Demo Access across Web and Android.

See [Attributions, Media Credits & Disclosures](docs/attribution.md) for third-party open-source dependencies, bundled YuNet notice, Wikimedia Commons image attributions, synthetic corpus fixtures, and AI coding assistant disclosures.

## Architecture

![LensCraft still-image workflow and proof boundaries](docs/architecture-submission.png)

Clients execute **Firebase AI Logic (`PREFER_ON_DEVICE`)** for preliminary Quick Reads (Gemini Nano on-device → Cloud Gemini 3 Flash behind **Firebase App Check**) and post results to [`/api/hybrid/quick-read`](backend/app/api/hybrid.py). On the backend, replay-safe code stages coordinate the Google ADK Analyst panel, settle per-Shot Runs behind code-owned barriers into one revisioned Shoot Record, and deliver identical read models to Android and Web (plus FCM notices to Android).

[Open the full-size diagram](docs/architecture-submission.svg) · [Read the architecture notes](docs/architecture.md) · [Inspect the detailed backend topology](docs/architecture-detailed.svg)

**The web** remains the detailed audit desk. **Android** is the daily client: Now, Shots, Experiments, Journey, and Settings. Drive is an optional import and export adapter.

**The Phone Source** (`android/`, Kotlin + Compose + WorkManager) keeps Android's normal camera in control. After one honest media permission, it watches only approved Camera media, streams unseen originals directly and idempotently, freezes explicit Capture Session membership, survives UI exit, and shows import/retry state. Selected-media access stays manual. Native Google identity, passcode-gated Reviewer Demo Access (`/auth/android/judge-session`), and revocable device sessions are implemented; Firebase AI Logic, App Check, OAuth, FCM, and App Links are configured. Human native sign-in completion, production Play Integrity signing, and full physical-device acceptance remain.

- Docs: [product](docs/product.md) · [decisions](docs/product-decisions.md) · [feature list](docs/feature-list.md) · [implementation order](docs/implementation-order.md) · [learning path](docs/learning-path.md) · [agent quality](docs/agent-quality.md) · [architecture](docs/architecture.md) · [domain model](docs/domain-model.md) · [agents](docs/agents.md) · [memory contract](docs/final-memory.md) · [Cloud proof](docs/cloud-proof.md) · [Android setup](docs/android-setup.md) · [Deconstruction](docs/deconstruction.md) · [codebase rules](AGENTS.md)
- Stack: Vue 3 (Options API) + Vite + Tailwind PWA · Kotlin + Compose + WorkManager (`android/`) · FastAPI + Google ADK · Railway Docker (primary) / Cloud Run (optional) + `FileStore` or Firestore · **Firebase AI Logic SDK** (hybrid inference: Gemini Nano on-device + Gemini Flash cloud fallback) · **Firebase App Check** (Play Integrity / reCAPTCHA Enterprise + Debug provider) · **Groq Backup**
- Models: `gemini-3-flash-preview` (`gemini-3.5-flash-lite` backup; `gemini-3.7-flash` on Vertex AI) for the backend Analyst panel, Scout, Judge feedback, Journey writer · `gemini-nano` on-device with `gemini-3-flash-preview` (`gemini-3.5-flash-lite` backup) cloud fallback via Firebase AI Logic (`PREFER_ON_DEVICE` quick reads) · optional `qwen/qwen3.8-27b` (vision) and `openai/gpt-oss-120b` (text) Groq backup when Gemini quotas exhaust. Retained Gemini Live and Director/Veo paths are legacy code outside the current submission and roadmap.

## Prerequisites

- Python ≥ 3.12 and [uv](https://docs.astral.sh/uv/)
- Node ≥ 20
- ffmpeg and ffprobe on PATH
- An AI Studio key (`GOOGLE_API_KEY`) for local/Railway runs (or a Google Cloud project with Vertex AI if running the optional GCP path)

## Setup

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

Fill in `backend/.env` and `frontend/.env` (see the comments in each file). For **Firebase AI Logic** & **App Check** on Web, enable Firebase AI Logic in your Firebase Console, set `VITE_FIREBASE_*` values in `frontend/.env`, and keep `VITE_APPCHECK_DEBUG_TOKEN=true` for local debug token verification (or provide `VITE_RECAPTCHA_ENTERPRISE_SITE_KEY`). On Android, provide the `SHOOTS_FIREBASE_*` Gradle properties (see [Android setup](docs/android-setup.md)); debug builds use `DebugAppCheckProviderFactory` and release builds use `PlayIntegrityAppCheckProviderFactory`. Then:

```bash
cd backend && uv sync
```

```bash
cd frontend && npm install
```

## Run

```bat
start_dev.bat
```

Backend on http://localhost:8000, frontend on http://localhost:5173 (Vite proxies `/api`, `/auth`, `/drive`).

## Verify

```bash
cd backend && uv run pytest
```

```bash
cd frontend && npm test
```

The backend suite uses real files, real ffmpeg, real stores, and integration contracts for retry and concurrency. Agent quality is not inferred from mocked Gemini calls. `backend/scripts/check_learning_quality.py` runs the real Ingest and Analyst stages against a labelled manifest and saves a versioned report; narrower live-model probes remain under `backend/scripts/check_*.py`.

## Deploy

### Primary Option: Railway (Full-Stack Single Container)

[railway.json](railway.json) and [Dockerfile](Dockerfile) build the Vue 3 SPA and FastAPI backend into one container on one origin (zero CORS or cross-site cookie setup):

1. Connect the `Niss54/LensCraft-LaunchPad-Hacks` repository on Railway and deploy from `Dockerfile`.
2. Mount a persistent volume at `/data` (optional, recommended): `RAILWAY_VOLUME_MOUNT_PATH` automatically places `store.json`, blobs, and local OAuth tokens under `/data/blobs`.
3. When you generate a Railway public domain, `RAILWAY_PUBLIC_DOMAIN` automatically derives `FRONTEND_ORIGIN`, `OAUTH_REDIRECT_URI`, `DRIVE_WEBHOOK_URL`, and `SESSION_HTTPS_ONLY=true`.
4. Set required environment variables on Railway:
   - `GOOGLE_API_KEY`, `MODEL_FLASH=gemini-3-flash-preview`, `HYBRID_CLIENT_MODEL=gemini-3-flash-preview`, and optional `GROQ_API_KEY` (Groq multimodal/text backup when Gemini quota exhausts)
   - `USE_VERTEX_AI=false`, `CLOUD_STATE=false`, `ALLOW_DEV_LOGIN=false` (set `GOOGLE_CLIENT_ID` + `GOOGLE_CLIENT_SECRET` with `https://lenscraft-launchpad-hacks-production.up.railway.app/auth/callback` in Google OAuth, `JUDGE_ACCESS_CODE=LC-JUDGE-95F03A35` for reviewer access, and optional `GOOGLE_SITE_VERIFICATION=<token>` for Search Console)
   - `SESSION_SECRET`, `TASKS_TOKEN`
   - `VITE_FIREBASE_*` and `VITE_RECAPTCHA_ENTERPRISE_SITE_KEY` (passed cleanly as Docker build args for the frontend build)

*(Optional split deployment: [vercel.json](vercel.json) and [frontend/vercel.json](frontend/vercel.json) contain rewrite rules to host only the Vue frontend on Vercel proxying `/api/*`, `/auth/*`, `/drive/*`, `/tasks/*`, and `/.well-known/*` to your Railway backend.)*

### Optional Secondary Deployment: Google Cloud Run

[`infra/`](infra/) contains optional deployment scripts for running the backend on Google Cloud Run (`asia-southeast2`) with Firestore, GCS, Secret Manager, Pub/Sub push subscriptions, and Cloud Scheduler:

```bash
export GCP_PROJECT=<project-id>
export GCP_LOCATION=asia-southeast2
export ENV_FILE=backend/.env
./infra/enable-apis.sh
ENV_FILE=backend/.env ./infra/state.sh
./infra/preflight.sh
./infra/deploy.sh
```

See [Cloud proof](docs/cloud-proof.md) for the optional Cloud Run workflow and [Android setup](docs/android-setup.md) for OAuth, Firebase, App Links, and release signing.
