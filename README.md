# HelloBuddy

HelloBuddy is a responsive browser application for video meetings, screen sharing, persistent group chat, and an optional AI assistant. It runs on desktop and mobile browsers; there is no native mobile app.

For installation, credentials, and local Docker commands, see [setup.md](setup.md).

## Features

- **Account access:** Firebase email/password and Google sign-in, email verification, password reset, and profile display names.
- **Meetings:** create a room, share its invitation code or link, preview devices before joining, mute/unmute, toggle video, share a screen, leave, and let the host end the meeting for everyone.
- **Live chat:** persisted messages, typing notifications, pagination, delivery acknowledgements, duplicate-send protection, and recovery of missed messages after reconnecting.
- **Meeting history:** participants, timestamps, duration, and saved chat, with search and date filters. Ended meetings are read-only.
- **AI in chat:** mention `@hellobuddy` to ask a question. Answers can use web search and display source links.
- **AI by voice:** call Buddy from the meeting panel, or opt in to local recognition of “Hello Buddy.” The assistant joins as a LiveKit participant and answers aloud. Speech can interrupt playback. Say “Goodbye Buddy” or “Buddy, stop listening” to dismiss it; the host also has a dismiss control.
- **Responsive layout:** adapts the meeting, chat, and navigation to narrower browser windows.

An invitation code lets an authenticated user join. There is no waiting room, participant allowlist, or organization-only sign-up policy. Treat invitations as access credentials. Email verification is offered, but the API does not require verified email before joining or creating a meeting.

## Super admin and observability

Sign in with an allowlisted Firebase account and open **Admin** at `/admin`. See [admin and tracing setup](setup.md#admin-and-tracing) for configuration and verification.

- **Users** searches synced profiles by name, email or UID. Select an account and choose Today, the last 7, 30 or 90 days, or custom dates in the browser timezone.
- **Usage** shows distinct calls attended, rooms hosted, time in calls, STT and TTS audio, model requests, input and output tokens, tool calls and failures. Recent AI events link to available traces.
- **Account controls** enable or disable Firebase accounts with a recorded reason. Disabling requests refresh-token revocation. Existing media and socket sessions may continue. Admin accounts are protected from these actions.
- **Traces** shows API and voice worker timelines from Jaeger. The API enforces admin access on every request. Hosting a meeting grants no platform privileges.

| Destination | What it receives | Lifetime |
| --- | --- | --- |
| MongoDB Atlas | Meeting history, per-user usage events, tracking start and admin audit records | Survives Docker restarts. No automatic expiry for these records |
| Jaeger | Application and agent OpenTelemetry spans | Local memory. Restarting or recreating Jaeger clears traces |
| Langfuse | Optional second copy of application spans when both project keys are present | Depends on the configured project |

Trace export uses operation names, timing, outcomes and selected model metrics. The application omits conversation content, raw audio and credentials from its spans. Restrict access to the Langfuse project separately. The dashboard reads Jaeger through FastAPI, so a trace may disappear while its usage event remains.

Calls can be derived from existing participation history. AI measurements start with the upgraded backend. Speech totals measure submitted microphone audio and generated reply audio. Missing model usage is flagged. Interrupted jobs or failed reporting can leave gaps, so use these figures for operational reporting rather than invoicing.

## Architecture

```mermaid
flowchart LR
    Browser[React browser app] -->|Sign-in| Firebase[Firebase Authentication]
    Browser -->|Firebase ID token / REST| API[FastAPI]
    Browser <-->|Single-use ticket / WebSocket chat| API
    API -->|Verify identity and revocation| Firebase
    API -->|Persistent records| Atlas[MongoDB Atlas]
    Browser <-->|WebRTC audio, video, screen| LiveKit[LiveKit SFU]
    API -->|Room management and agent dispatch| LiveKit
    LiveKit -->|Signed webhooks| API
    LiveKit <-->|Microphones and assistant audio| Worker[LiveKit voice worker]
    Worker <-->|Speech recognition and synthesis| Deepgram[Deepgram Flux / Aura]
    Worker <-->|Authenticated internal turn stream| API
    API <-->|Streaming model responses| NVIDIA[NVIDIA NIM]
    API -->|Search queries| Tavily[Tavily Search]
    Browser --> Wake[Opt-in Vosk recognition in browser]
```

Docker Compose runs five services including `frontend`, `backend`, `livekit`, `agent`, and `jaeger`. MongoDB is hosted in Atlas, and Firebase and AI providers are external services. LiveKit runs from the configuration in `infrastructure/livekit/livekit.yaml`; it is not LiveKit Cloud in the supplied setup.

1. Firebase signs the user in. The API verifies the ID token, including revocation, and synchronizes the profile.
2. The API creates a LiveKit room and issues a room-scoped media token valid for five minutes. LiveKit webhooks and periodic reconciliation record actual participation.
3. The API stores chat before broadcasting it. WebSocket access uses a single-use ticket valid for 30 seconds, with an exact browser-origin check.
4. A chat mention calls the assistant through the API. A voice activation reserves one assistant session and dispatches the separate voice worker.
5. The worker subscribes to participant microphone tracks, sends speech to Deepgram, streams recognized turns to the API, and publishes synthesized replies back into the room.

## Technology stack

| Layer | Technologies and purpose |
| --- | --- |
| Browser | React, TypeScript, Vite, React Router |
| UI | Tailwind CSS, Radix Slot, Lucide icons, Inter font |
| Client state | Zustand and TanStack Query |
| Media | LiveKit Server, LiveKit client SDK and React components |
| Local wake recognition | Vosk Browser with the small English Vosk model |
| API | Python 3.12, FastAPI, Pydantic, Uvicorn |
| Authentication | Firebase Authentication and Firebase Admin SDK |
| Database | MongoDB Atlas and asynchronous PyMongo |
| Voice runtime | LiveKit Agents and Deepgram Flux/Aura |
| Language model | NVIDIA NIM through the OpenAI-compatible client |
| Search | Tavily |
| Observability | OpenTelemetry SDK, private Jaeger and optional Langfuse export |
| Tooling | Docker Compose, uv, npm, Ruff, Pyright, pytest, ESLint, Playwright |

Exact dependency versions are pinned in `backend/pyproject.toml`, `backend/uv.lock`, `frontend/package.json`, and `frontend/package-lock.json`.

## Wake detection and data handling

The wake feature uses a downloaded, pretrained English recognizer; the repository does not train a custom wake-word model. With user opt-in and an unmuted microphone, recognition runs in the browser and detects the phrase before requesting assistant activation. It is optional: manual activation works without the model. Recognition quality depends on microphone input, accent, noise, and browser resources.

Atlas stores profiles, meeting metadata, participation intervals, chat messages, assistant session metadata, and short-lived tickets, webhook IDs, and rate-limit counters. This application does not record audio/video or persist voice transcripts. The API retains the last eight assistant exchanges per meeting in memory, including voice turns; that context clears on API restart or meeting completion.

When Buddy is active, participant microphone audio goes to Deepgram, and assistant requests go to NVIDIA. Generated search queries go to Tavily. Prompts and basic filtering discourage private search terms, but they do not guarantee that sensitive meeting content can never appear in a search. Provider retention policies apply separately. Inform participants before activating AI. The supplied media setup is not end-to-end encrypted against the server or AI providers.

## API access controls

| Surface | Access requirement |
| --- | --- |
| Profile, create/join, history | Valid Firebase ID token |
| Meeting details, participants, messages, chat tickets | Meeting host or recorded participant |
| End meeting / dismiss through the UI API | Meeting host |
| Media token | Authenticated invitation join or existing meeting membership |
| Live chat socket | Exact configured origin and valid single-use meeting ticket |
| LiveKit webhook | Verified LiveKit signature and body hash |
| Worker turn/status endpoints | Internal bearer secret and active matching assistant session |
| Admin directory, usage, account actions and traces | Verified Firebase UID listed in `SUPER_ADMIN_UIDS` |
| Worker audio usage | Internal bearer secret, matching session and recorded participant |
| Health/readiness | Public, minimal status only |
| OpenAPI and Swagger | Development mode only |

Mutation paths have user- or meeting-scoped limits for room creation, joining, chat, tickets, AI mentions, activation, and search. Input models reject unexpected fields, constrain lengths, and derive sender identity server-side. API responses use `Cache-Control: no-store`. React renders chat as text; source links permit HTTP(S) only.

Meeting membership intentionally grants access to saved history after leaving. Account revocation is checked on subsequent authenticated HTTP requests; existing WebSocket and LiveKit sessions are not immediately terminated by revoking a Firebase token. These are application semantics to consider when choosing a production access policy.

## Deployment boundaries

The supplied Compose file is for **local development**. Its published ports bind to `127.0.0.1`, and the frontend container runs the Vite development server. Do not expose that stack unchanged to the internet. [Docker explains port binding](https://docs.docker.com/engine/network/port-publishing).

Before public deployment:

- Build the frontend with `npm ci` and `npm run build`, then serve `frontend/dist` through a production HTTPS server with SPA fallback. Set public URLs before building; `VITE_*` values are included in browser assets. Firebase web configuration is public configuration; service-account and provider secrets must remain server-side. See [Vite environment variables](https://vite.dev/guide/env-and-mode).
- Set `APP_ENV=production` in the API environment, `FRONTEND_URL` to the exact HTTPS origin, and `LIVEKIT_PUBLIC_URL` to the WSS endpoint. Startup rejects insecure public URL schemes in production; Swagger/OpenAPI are disabled. Configure frontend API and socket URLs as HTTPS/WSS too.
- Terminate TLS at a reverse proxy. Keep the backend private, block public `/api/v1/internal/*`, allow signed LiveKit webhooks through the intended route, and proxy WebSocket upgrades. Add request-size, connection, IP-based rate, and upstream timeout limits. Do not log Authorization headers or WebSocket ticket query strings. Configure frontend security headers and a CSP appropriate to Firebase and WebRTC.
- Configure LiveKit's public address, media firewall rules, TLS, and TURN for the hosting environment. The checked-in loopback address and local YAML are not a public media deployment configuration.
- Use an Atlas database user with `readWrite` on the application database only, and restrict Atlas network access to the server's egress addresses. Do not use an administrative account for a public app.
- Use separate production secrets, a managed secret store or protected runtime environment, a private service-account mount, and provider usage/budget limits. Keep Firebase authorized domains restricted. Review open registration and invitation-based access against your requirements.
- Run **one API process** with the current implementation: chat sockets and assistant context live in process memory. Multiple replicas need shared event distribution and context storage.
- Set data retention, deletion, backup, monitoring, and abuse-response policies. Application limits do not replace an edge firewall or provider spending controls.

Firebase revocation checks follow the [Admin SDK session guidance](https://firebase.google.com/docs/auth/admin/manage-sessions). This source review and the regression tests are not a penetration-test certification or a guarantee of zero vulnerabilities.

## Repository layout

```text
frontend/src/             Pages, meeting UI, API/socket clients, wake detection
frontend/tests/           Browser integration tests with synthetic devices
backend/app/              API routes, authorization, database, room/chat services
backend/agent/            Assistant orchestration, voice pipeline, provider adapters
backend/tests/            Unit, security, integration and optional provider checks
infrastructure/livekit/  Local LiveKit server configuration
setup.py                 Env scaffolding and optional wake-model download
setup.md                 Complete Docker setup and troubleshooting
```

## Development checks

Docker runs the application dependencies. For local linting and unit tests, install Node 24, Python 3.12, and uv:

```powershell
npm.cmd ci --prefix frontend
npm.cmd run lint --prefix frontend
npm.cmd run build --prefix frontend
uv sync --project backend --frozen
Set-Location backend
uv run ruff check app agent tests
uv run pyright
uv run python -m pytest -q
```

Unit tests use an isolated database configuration and do not exercise real Atlas accounts. Integration tests are skipped unless `RUN_INTEGRATION=true`; they require separate test MongoDB and LiveKit instances. Never point the browser test identity override at real data or deploy `tests.browser_server`. The backend image copies only `app` and `agent`, excluding that fixture.

`backend/tests/provider_smoke.py` makes real, potentially billable provider requests and is opt-in. Two-browser media, actual Firebase sign-in, voice, and wake recognition should also be checked manually using the steps in [setup.md](setup.md).

## Before committing

Commit the `.env.example` templates and lockfiles. Keep actual env files, service-account JSON, private keys, recordings, training data, downloaded models, caches, and build output out of Git. Git ignore rules do not remove secrets that were already committed. Inspect `git status --short`, `git diff --cached --stat`, and the staged diff locally before pushing; enable repository secret scanning where available. If a private credential is ever published, revoke/rotate it even after deleting the file.
