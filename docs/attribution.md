# Attributions, Media Credits & Disclosures

## Libraries and services

LensCraft application code is distributed under the root [MIT license](../LICENSE). Dependencies and third-party assets retain their own licenses; the root license does not replace them.

| Components | Use and version inventory |
| --- | --- |
| FastAPI, Starlette, Pydantic, Google ADK, Google Gen AI SDK, Google Cloud clients, Firebase Admin, Authlib, HTTPX | API, schemas, agents, storage, identity and transport; [Python manifest](../backend/pyproject.toml) and [lockfile](../backend/uv.lock) |
| Pillow, NumPy, OpenCV, FFmpeg | EXIF/pixel processing and image artifacts; FFmpeg is an external runtime dependency |
| Vue, Vue Router, Pinia, Vite, Tailwind, Firebase JavaScript SDK | Web client and client inference; [web manifest](../frontend/package.json) and [lockfile](../frontend/package-lock.json) |
| Kotlin, Jetpack Compose, Room, WorkManager, Firebase Android SDKs | Android client; [Gradle app configuration](../android/app/build.gradle.kts) |
| Google Gemini / Firebase AI Logic, optional Groq | Model services used under their provider terms; outputs are model interpretations, not independently verified facts |
| Railway, optional Google Cloud services | Hosting and infrastructure; deployment configuration is distinct from verified execution |
| OpenCV Zoo YuNet | Bundled face detector; [source and model notice](../backend/app/imaging/models/NOTICE.md) |

## Media and AI assistance

- The Wikimedia Commons reference images have per-file creator, source, and Creative Commons license credits documented in the [test corpus manifest](test-corpus/README.md). Attribution and applicable ShareAlike terms remain attached to those images and derivatives; they are not relicensed as MIT.
- Generated synthetic fixtures are explicitly identified in that same manifest and are strictly controlled test inputs.
- [Android fixture captures](screenshots/android/README.md) document UI flows and states for client testing.
- Screenshots in `Devpost_Gallery` illustrate the web and Android views; underlying reference photographs retain their respective Creative Commons attributions.
- AI coding assistants were used to assist with implementation, testing, and documentation across the project. The author remains responsible for all repository code, tests, claims, and third-party license compliance.

## Scope and inference notes

The current submission focuses on still images. Quick Read records its SDK-reported inference source (`on_device`, `in_cloud`, or `unknown`) and measured latency; local on-device execution depends on browser or Android AICore model support. Deep Analysis and persistent Shoot synchronization execute on the backend server. Only Reproduce Experiments evaluate Criteria for a Verdict; AI model observations assist the photographer without assigning artistic scores.
