# Submission architecture

![LensCraft still-image workflow and proof boundaries](architecture-submission.png)

The primary diagram is the reviewer-facing overview for **LensCraft** (**LaunchPad Hacks**). It follows one Photographer Shot through **client-side Firebase AI Logic (`PREFER_ON_DEVICE`)** guarded by **Firebase App Check**, into the **FastAPI + Google ADK** backend, and back as synced Quick Reads and settled Shoot Records. The [detailed architecture](architecture-detailed.svg) retains the full backend agent topology, barriers, state cards, and implementation vocabulary.

The current end-to-end path combines client-side hybrid inference with deterministic backend stages:

1. the Photographer uses the system Camera (with Android Phone Source) or uploads directly on the Web SPA;
2. **Firebase AI Logic (`PREFER_ON_DEVICE`)** prefers **Gemini Nano** on compatible devices with an available local model (`AICore` on Android / Chrome `Prompt API` on Web) and falls back automatically to Cloud **Gemini 3 Flash** (`gemini-3-flash-preview` / `gemini-3.5-flash-lite`) protected by **Firebase App Check** (`reCAPTCHA Enterprise` on Web, `Play Integrity` / `Debug` on Android), storing the authoritative result at `POST /api/hybrid/quick-read`;
3. the **Railway Docker Container** (or **Cloud Run API**) authenticates via Google OAuth 2.0 or Judge Demo Passcode (`/auth/judge-login`, `/auth/android/judge-session`) and creates one Shot and durable Run idempotently;
4. either the in-process pipeline bus (Railway) or Pub/Sub push topics (Cloud Run) invoke replay-safe stages through the **ADK `SequentialAgent` + `ParallelAgent`** Analyst panel and deterministic barriers, with optional **Groq** multimodal/text backup (`qwen/qwen3.8-27b`, `openai/gpt-oss-120b`);
5. persistent state (`/data` volume on Railway or **Firestore + Cloud Storage** on Cloud Run) retains the Quick Read, Run, and settled Shoot Record;
6. identical read models return the Quick Read and Shoot receipt to Android and Web, while FCM delivers Capture Session and Experiment notices to Android.

Inside the Analyst, an ADK `SequentialAgent` runs a `ParallelAgent` containing the
Technician, Composer, and Storyteller, followed by the Synthesizer. Crop rater is a conditional auxiliary read. Retained video Scrub is outside this still-image submission. Code validates taxonomy ids, cells, hard
Evidence, Criteria, membership, barriers, and route eligibility. Judge's model writes
feedback only. A code-gated Scout policy chooses and executes the intervention route.
When permitted Experiment copy needs research, it invokes the Scout writer. That writer
also serves on-demand and scheduled paths; only its research call uses Google Search
grounding.

The overview separates preliminary client inference from the backend learning pipeline. ADK orchestration stays inside Analyst; code owns Run and Shoot settlement. Amber identifies the optional Quick Read and green identifies the settled Shoot Record. Arrows show data flow, not a measured latency or a claim that each integration was exercised. Optional Cloud Run and FCM paths require separate deployment configuration.

The primary overview diagram is [architecture-submission.svg](architecture-submission.svg). Detailed agent and sequence diagrams live in [agents](agents.md); domain guarantees live in the [domain model](domain-model.md); the design-reference research lives in [ADK agent diagram inspiration](adk-agent-diagram-inspiration.md).

## Proof boundary

The diagram describes supported paths, not evidence that every provider or device path ran in the current deployment. Read the SDK inference source per Quick Read. Deep Analysis still processes uploaded Shots in the cloud. App Check integration does not by itself establish console enforcement or guard every backend route. Run `cd backend && uv run pytest` and `cd frontend && npm test` to verify local suites.
