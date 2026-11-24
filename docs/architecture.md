# Submission architecture

![LensCraft Hybrid AI Photography Learning Architecture](architecture.png)

The primary diagram is the reviewer-facing overview for **LensCraft** (**LaunchPad Hacks**). It follows one Photographer Shot through **client-side Firebase AI Logic (`PREFER_ON_DEVICE`)** guarded by **Firebase App Check**, into the **FastAPI + Google ADK** backend, and back as synced Quick Reads and settled Shoot Records. The [detailed architecture](architecture-detailed.svg) retains the full backend agent topology, barriers, state cards, and implementation vocabulary.

The current end-to-end path combines client-side hybrid inference with deterministic backend stages:

1. the Photographer uses the system Camera (with Android Phone Source) or uploads directly on the Web SPA;
2. **Firebase AI Logic (`PREFER_ON_DEVICE`)** runs **Gemini Nano** on-device first (`AICore` on Android / Chrome `Prompt API` on Web) and falls back automatically to Cloud **Gemini 3 Flash** (`gemini-3-flash-preview` / `gemini-3.5-flash-lite`) protected by **Firebase App Check** (`reCAPTCHA Enterprise` on Web, `Play Integrity` / `Debug` on Android), storing the authoritative result at `POST /api/hybrid/quick-read`;
3. the **Railway Docker Container** (or **Cloud Run API**) authenticates via Google OAuth 2.0 or Judge Demo Passcode (`/auth/judge-login`, `/auth/android/judge-session`) and creates one Shot and durable Run idempotently;
4. either the in-process pipeline bus (Railway) or Pub/Sub push topics (Cloud Run) invoke replay-safe stages through the **ADK `SequentialAgent` + `ParallelAgent`** Analyst panel and deterministic barriers, with optional **Groq** multimodal/text backup (`qwen/qwen3.8-27b`, `openai/gpt-oss-120b`);
5. persistent state (`/data` volume on Railway or **Firestore + Cloud Storage** on Cloud Run) retains the Quick Read, Run, and settled Shoot Record;
6. identical read models return the Quick Read and Shoot receipt to Android and Web, while FCM delivers Capture Session and Experiment notices to Android.

Inside the Analyst, an ADK `SequentialAgent` runs a `ParallelAgent` containing the
Technician, Composer, and Storyteller, followed by the Synthesizer. Crop rater and
video Scrub are conditional auxiliary reads. Code validates taxonomy ids, cells, hard
Evidence, Criteria, membership, barriers, and route eligibility. Judge's model writes
feedback only. A code-gated Scout policy chooses and executes the intervention route.
When permitted Experiment copy needs research, it invokes the Scout writer. That writer
also serves on-demand and scheduled paths; only its research call uses Google Search
grounding.

The overview separates the **client-side Firebase Hybrid AI band** from the **backend agent pipeline** rather than pretending every arrow is an agent call. ADK orchestration stays inside the Analyst stage. The stacked Shot lane runs once per media item; its settled Runs fan into a gate-shaped Shoot barrier, which waits for every current member before one Shoot revision may settle.

Amber boxes are model-backed / Firebase Hybrid AI paths, blue boxes are deterministic code & client apps, red boxes are Firebase App Check guards, and green boxes are settled Shoot / Quick Read artifacts. Solid amber lines mark the hybrid quick-read path, solid blue lines mark authenticated API or stage flows, dashed grey lines mark state persistence or guard checks, and green lines mark synced receipts returning to Android and Web.

There is no fictional root coordinator, A2A, MCP, Agent Engine, or Model Armor. Production runtime is Firebase AI Logic (`PREFER_ON_DEVICE`), Firebase App Check (`reCAPTCHA Enterprise` / `Play Integrity`), FastAPI + Google ADK on Railway Docker (or Cloud Run + Pub/Sub + Firestore + GCS + FCM), Gemini 3 Flash / 3.7 Flash, and optional Groq fallback.

The primary overview diagram is exported as [architecture.png](architecture.png). Detailed agent and sequence diagrams live in [agents](agents.md); domain guarantees live in the [domain model](domain-model.md); the design-reference research lives in [ADK agent diagram inspiration](adk-agent-diagram-inspiration.md).
