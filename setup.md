# Run HelloBuddy locally with Docker

These steps run the responsive web app on your own computer using MongoDB Atlas, Firebase, and a locally containerized LiveKit server. They do not deploy a public site. All published ports bind to localhost.

## 1. Prerequisites

- Docker Desktop, running **Linux containers**, with Docker Compose available.
- Python 3.12 or newer for the one-time setup helper. Node and uv are not needed to run the Docker stack.
- A Firebase project, MongoDB Atlas cluster/database user, and internet access.
- NVIDIA NIM for AI answers, Deepgram for voice, and Tavily for web search. Provider accounts may incur charges. Video calls and ordinary chat do not need AI provider keys.

Open PowerShell in the repository. These examples use the existing project path; substitute your checkout path if different.

```powershell
Set-Location <directory>
docker version
docker compose version
python --version
```

`docker version` must show both client and server information. If the server is unavailable, start Docker Desktop and wait for its engine to be ready.

## 2. Generate local configuration

```powershell
python setup.py
```

The helper creates missing `.env`, `backend/.env`, and `frontend/.env` files from their examples. For a new root `.env`, it generates the LiveKit secret and internal service token. It preserves existing settings and downloads a checksum-verified English Vosk model to `frontend/public/english.tar.gz`.

The completion message is informational: setup does **not** validate credentials. You do not need to rerun it after filling env files. To skip the model download and use manual Buddy activation:

```powershell
python setup.py --skip-wake
```

Run `python setup.py` later to add wake recognition, then rebuild the frontend image. A first model download or image build may take several minutes. Use commands exactly as shown; PowerShell does not use a trailing backslash for line continuation.

## 3. Configure Firebase

In your Firebase project:

1. Register a **Web app** and copy its web configuration into `frontend/.env`.
2. Enable Authentication providers **Email/Password** and **Google** if you intend to use both. Set the Google provider support email when prompted.
3. Add `localhost` to Authentication's authorized domains.
4. Open **Project settings → Service accounts → Generate new private key**. Save that downloaded JSON as `secrets/firebase-admin.json`.
5. Set `FIREBASE_PROJECT_ID` in `backend/.env` to the same project used by the frontend.

The Admin file must be a service-account JSON containing `type: service_account`, `project_id`, `client_email`, and `private_key`. The web app's Firebase config JSON is not an Admin credential. Do not paste the private key into frontend configuration.

Keep the Compose mount settings:

```dotenv
# Root .env
FIREBASE_ADMIN_FILE=./secrets/firebase-admin.json
```

```dotenv
# backend/.env: this is the path inside the container
GOOGLE_APPLICATION_CREDENTIALS=/run/secrets/firebase-admin.json
```

Compose mounts the file read-only. The root path can be changed if you store the file elsewhere; the container path remains as shown.

## 4. Configure MongoDB Atlas

1. Create an Atlas database user. Give it `readWrite` on a dedicated application database such as `hellobuddy`.
2. Allow your current public IP in Atlas Network Access. If it changes, update the rule. Do not use unrestricted network access as the default.
3. Copy the Atlas driver URI into `MONGODB_URI` in `backend/.env`, substituting the database user's credentials. Percent-encode reserved characters in the username/password.
4. Set the database name explicitly:

```dotenv
MONGODB_DATABASE=hellobuddy
```

The application creates its own regular collections and indexes on startup. **Do not create time-series collections** for users, meetings, or messages. If another app already owns a collection with one of those names, choose a separate database and grant the database user access to it; do not delete existing data.

There is no local MongoDB container. `MONGODB_DATABASE` selects the application's database even if the connection URI also contains a database path.

## 5. Fill the three env files

| File            | Values to configure                                                                                                       |
| --------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `.env`          | Generated `LIVEKIT_API_SECRET` and `INTERNAL_SERVICE_TOKEN`; LiveKit version/key, local node IP, and Admin JSON host path |
| `backend/.env`  | Atlas URI/database, Firebase project, provider credentials/models; container addresses shown below                        |
| `frontend/.env` | Firebase web configuration and browser API/WebSocket URLs                                                                 |

Root `.env` supplies the LiveKit and internal secrets to both backend and voice-worker containers, overriding the corresponding placeholders in `backend/.env`. Do not copy server/provider secrets into any `VITE_*` variable.

Root settings:

```dotenv
LIVEKIT_VERSION=v1.14.0
LIVEKIT_API_KEY=devkey
LIVEKIT_NODE_IP=127.0.0.1
FIREBASE_ADMIN_FILE=./secrets/firebase-admin.json
```

Keep the generated secret values. If an existing root env has blank secrets, generate two values locally with `python -c "import secrets; print(secrets.token_hex(32)); print(secrets.token_hex(32))"` and paste one into each secret field. Do not share that output. Both secrets must be at least 32 characters.

For local use, keep `LIVEKIT_API_KEY=devkey`; this is a key identifier, not the secret. If you change it, also change `webhook.api_key` in `infrastructure/livekit/livekit.yaml` to match.

Backend Docker addresses:

```dotenv
APP_ENV=development
FRONTEND_URL=http://localhost:5173
GOOGLE_APPLICATION_CREDENTIALS=/run/secrets/firebase-admin.json
LIVEKIT_URL=ws://livekit:7880
LIVEKIT_INTERNAL_URL=ws://livekit:7880
LIVEKIT_PUBLIC_URL=ws://localhost:7880
LIVEKIT_AGENT_NAME=hellobuddy
BACKEND_URL=http://backend:8000
```

The browser connects through `localhost`; containers reach each other using service names `backend` and `livekit`. Do not replace the internal service addresses with localhost inside Docker.

Provider configuration in `backend/.env`:

| Variable                            | Purpose                                                                     |
| ----------------------------------- | --------------------------------------------------------------------------- |
| `NVIDIA_API_KEY`                    | NVIDIA NIM inference credentials                                            |
| `NVIDIA_BASE_URL`                   | OpenAI-compatible inference endpoint; example uses NVIDIA's hosted endpoint |
| `NVIDIA_MODEL`                      | Model available to your account, supporting streaming and tool calls        |
| `NVIDIA_MAX_TOKENS`                 | Maximum response token setting                                              |
| `DEEPGRAM_API_KEY`                  | Streaming speech recognition and voice synthesis                            |
| `DEEPGRAM_STT_MODEL`                | Example: `flux-general-en`                                                  |
| `DEEPGRAM_TTS_MODEL`                | Example: `aura-2-thalia-en`                                                 |
| `TAVILY_API_KEY`                    | Web search credentials                                                      |
| `TAVILY_MAX_RESULTS`                | Search result count                                                         |
| `AGENT_IDLE_TIMEOUT_SECONDS`        | Voice session idle timeout; default 120                                     |
| `AGENT_ACTIVATION_COOLDOWN_SECONDS` | Delay between activations; default 5                                        |

Use the model configured for your provider account; the example's availability is not guaranteed for every account. Missing AI keys leave calls/chat usable but make the corresponding assistant feature unavailable.

Frontend configuration:

```dotenv
VITE_API_BASE_URL=http://localhost:8000/api/v1
VITE_WS_BASE_URL=ws://localhost:8000/api/v1
VITE_FIREBASE_API_KEY=
VITE_FIREBASE_AUTH_DOMAIN=
VITE_FIREBASE_PROJECT_ID=
VITE_FIREBASE_STORAGE_BUCKET=
VITE_FIREBASE_MESSAGING_SENDER_ID=
VITE_FIREBASE_APP_ID=
```

Fill the Firebase values from the web app configuration. They are intentionally browser-visible; they do not replace server-side authorization.

## Admin and tracing

These options belong in `backend/.env`. Existing installations can add missing entries from [the backend template](backend/.env.example). The setup helper preserves existing files.

```dotenv
SUPER_ADMIN_UIDS=
LANGFUSE_BASE_URL=https://cloud.langfuse.com
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
```

1. Sign in once with your intended admin account. In Firebase Authentication → Users, copy its **UID**. Set `SUPER_ADMIN_UIDS` to that exact value. Separate multiple UIDs with commas. An empty list leaves admin access off. Use the same process to remove access and recreate the backend.
2. Jaeger requires no keys. Compose supplies `TRACE_ENDPOINT=http://jaeger:4318/v1/traces` and `JAEGER_QUERY_URL=http://jaeger:16686` on its private network. The dashboard uses the API to read traces. No host port or separate Collector is required.
3. To also send traces to Langfuse, enter your project's base URL and both project keys. Use the correct regional or self-hosted HTTPS origin without the OTLP suffix. The exporter appends `/api/public/otel/v1/traces`. Leave both keys empty for local Jaeger only. Keep secrets out of frontend variables.
4. For an existing installation, run the build command below after changing settings. Refresh the browser or sign in again to reload permissions. A new installation can continue to step 6.

```powershell
docker compose up --build --wait --wait-timeout 600
```

### Verify the admin dashboard

Open [Admin](http://localhost:5173/admin) with the configured account. Search for a user who has signed in, select a date range and check call totals. Use a test meeting and a chat mention or voice turn to generate new AI activity. Allow a few seconds for export, then open **Traces**, select Application API or Voice agent, and refresh. The list shows up to 25 recent traces for the past hour. Check Langfuse separately if enabled.

An ordinary user should have no Admin link and receive HTTP 403 on authenticated admin API calls. Avoid testing disable actions on real users. Account management changes Firebase sign-in status and records the supplied reason in Atlas.

## 6. Build and start

```powershell
Set-Location E:\PROJECTS\videochat
docker compose config --quiet
docker compose up --build --wait --wait-timeout 600
docker compose ps
Invoke-RestMethod http://localhost:8000/api/v1/health
Invoke-RestMethod http://localhost:8000/api/v1/ready
Start-Process http://localhost:5173
```

`config --quiet` validates Compose without printing resolved secrets. Avoid sharing plain `docker compose config` or container environment dumps.

`--wait` starts the stack in the background and waits for service health checks. Expect the backend, frontend, and agent to become healthy; LiveKit and Jaeger run without Compose health checks. The API readiness endpoint checks Atlas and LiveKit, but does not check tracing, Firebase login or provider inference. A successful readiness response is `ready: true`.

Open **http://localhost:5173**. Use that exact hostname rather than `127.0.0.1`, because browser origin checks use `FRONTEND_URL` exactly.

| Service             | Host access                            |
| ------------------- | -------------------------------------- |
| Frontend            | `http://localhost:5173`                |
| API                 | `http://localhost:8000/api/v1`         |
| Development Swagger | `http://localhost:8000/docs`           |
| LiveKit signaling   | `ws://localhost:7880`                  |
| LiveKit media       | TCP 7881, UDP 7882, bound to localhost |
| Voice worker        | No host port published                 |

## 7. Test the app

1. Sign in. Test Google sign-in or email/password registration, verification, and password reset as appropriate.
2. Create a meeting and allow camera/microphone access. Open a private browser window, sign in with another account, and join using the invitation. Mute one microphone or use headphones to prevent feedback.
3. Check audio, video, screen sharing, chat, and reconnect behavior. Send `@hellobuddy What is WebRTC?` to test AI chat.
4. Call Buddy manually, wait for its greeting, then ask a question. Test interruption and “Goodbye Buddy.”
5. For wake recognition, enable **Listen for “Hello Buddy”**, unmute, wait for **Wake word on**, and say “Hello Buddy.” Wait for the greeting before speaking the question.
6. As host, end the meeting. Confirm that both participants can view its saved chat in History and can no longer send to it.

Provider calls can incur charges. These tests also confirm behavior that health checks cannot validate.

## 8. Everyday commands

Start existing images:

```powershell
docker compose up -d --wait --wait-timeout 600
```

Apply source or env changes:

```powershell
docker compose up --build --force-recreate --wait --wait-timeout 600
```

Inspect logs:

```powershell
docker compose logs --tail 100 backend livekit agent frontend jaeger
docker compose logs -f backend agent
```

Press Ctrl+C to stop following logs; detached containers keep running. Redact identifiers and any unexpected sensitive output before sharing logs.

Stop the application:

```powershell
docker compose down
```

This removes local containers and the Compose network, not Atlas data. Existing env files and the downloaded model remain. No repeated dependency installation is needed for normal startup.

Stopping or recreating Jaeger clears local traces. Atlas reports remain available. To refresh only backend settings and preserve running Jaeger memory, use `docker compose up -d --no-deps --force-recreate backend agent` after the images have been built.

## Troubleshooting

- **Admin link missing** — Check the UID and Firebase project, recreate the backend and reload the page. A meeting host has ordinary application permissions.
- **Traces missing** — Check `docker compose logs --tail 100 jaeger backend agent`. A healthy API can still have an unavailable exporter. Check the selected service, time window and whether Jaeger restarted.
- **Langfuse empty** — Check both keys, the project region and exporter logs. Langfuse is independent of the dashboard trace list.
- **Usage incomplete** — Check the tracking start, date range and unknown-token notices. Audio reports are sent in batches and on stream close.


| Symptom                                                 | What to check                                                                                                                                                   |
| ------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Setup still mentions credentials                        | The helper creates files; it does not validate them. Fill env files and start Compose. Existing files are preserved.                                            |
| Firebase certificate error                              | Use a service-account private-key JSON, not frontend Firebase web config. Check the root host path and read-only mount.                                         |
| Unique indexes not supported on time-series collections | Select a dedicated database with regular collections in `MONGODB_DATABASE`. Grant the Atlas user access and recreate containers. Preserve existing collections. |
| Atlas timeout / authentication error                    | Check current IP access, URI encoding, password, DNS, and database-user permissions.                                                                            |
| Backend unhealthy                                       | Read backend logs first. Frontend and agent wait for backend readiness.                                                                                         |
| Worker takes time to become healthy                     | First startup loads voice plugins. Check agent logs; retry with a larger wait timeout if the machine is slow.                                                   |
| Login popup or domain error                             | Enable the provider and authorize `localhost` in Firebase. Ensure all Firebase project IDs match.                                                               |
| Chat rejects/reconnects                                 | Use exactly `http://localhost:5173`; check browser API/socket settings, signed webhooks, and backend readiness.                                                 |
| No wake model / recognition unavailable                 | Run `python setup.py`, rebuild frontend, allow microphone access, opt in, and unmute. Manual activation remains available.                                      |
| Buddy fails but ordinary calls work                     | Check provider keys, model access, quotas, worker registration, and matching internal/LiveKit secrets.                                                          |
| Port already in use                                     | Stop the conflicting local service. Changing only the published port is insufficient: update matching browser/public URLs too.                                  |
| Another device cannot reach the app                     | Expected: this setup binds to localhost. Public/LAN hosting requires a separate network and TLS configuration; see README deployment boundaries.                |

## Secrets before GitHub

```powershell
git status --short
git check-ignore .env backend/.env frontend/.env secrets/firebase-admin.json frontend/public/english.tar.gz
```

Every listed private/generated path should be ignored. Only `.env.example` templates should be committed. Review the staged files and diff yourself before pushing. Do not publish Docker environment dumps, service-account JSON, recordings, training files, or private keys. See [README.md](README.md) for architecture and production requirements.
