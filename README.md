# Quiz Platform

Real-time college quiz: FastAPI + WebSockets + Postgres + React. One backend replica, one WebSocket per student.

> **December 2026 update:** this repo went through a code audit and architecture review.
> Several real bugs and security gaps were found and fixed — see
> [`docs/security-fixes-2026-12.md`](docs/security-fixes-2026-12.md) for the full list and
> what changed. The defaults below reflect those fixes (in particular: **there is no working
> default admin password anymore** — you must set one).

## Run locally (works in bash and fish)

```bash
# 1. database
docker compose up -d db

# 2. backend (from the backend folder)
cd backend
python -m venv .venv
source .venv/bin/activate        # fish: source .venv/bin/activate.fish
pip install -r requirements-dev.txt
pytest -q                        # unit tests, no database needed

# the server now REFUSES to start without real secrets (see "Configuration" below)
export TOKEN_SECRET=$(openssl rand -hex 32)   # fish: set -x TOKEN_SECRET (openssl rand -hex 32)
export ADMIN_PASSWORD=pick-your-own-password
uvicorn app.main:app --port 8000 --workers 1 --ws-max-size 4096
```

```bash
# 3. frontend (second terminal)
cd frontend
npm install
npm run dev                      # http://localhost:5173  (admin: http://localhost:5173/admin)
```

**Testing from a phone on the same Wi-Fi:** `npm run dev` only listens on `localhost` by
design now (a past Vite dev-server vulnerability made listening on the whole network
dangerous). For phone testing, use the one-container route below instead — it serves the
built frontend from the backend, with no Vite dev server involved:

```bash
docker compose up --build        # http://localhost:8000, and http://<this-computer's-LAN-IP>:8000 from a phone
```

Only skip straight to `npm run dev -- --host` if you specifically need live-reloading React
while testing on a phone, on a network you trust, for that one session only.

## How to use

1. Open `/admin`, log in, paste or edit the questions, **Save quiz**, then **Create room**.
2. Students open the site, enter the 6-letter code, their name and roll number.
3. Admin presses **Start quiz**; after each question closes, press **Next question**.
4. **Download CSV** gives the final results as a backup.
5. If a student loses their phone or clears their browser data mid-event, use the admin
   endpoint `POST /api/admin/participants/{id}/reset-secret` (list participants first with
   `GET /api/admin/rooms/{code}/participants`) so they can rejoin from a new device — see
   "Rules the code enforces" below for why this step exists.

## Configuration

| Variable | Meaning |
|---|---|
| `DATABASE_URL` | Postgres connection string (Neon: use the pooled one) |
| `TOKEN_SECRET` | Long random string used to sign tokens. **Required** — generate one with `openssl rand -hex 32`. |
| `ADMIN_PASSWORD` | Admin login password. **Required** — pick a real one, not `admin`. |
| `ALLOW_DEV_DEFAULTS` | Set to `1` **only** for quick local experiments with no real secrets set. Never set this in a real deployment: both built-in defaults are visible to anyone who reads this public repo. |

The server deliberately **refuses to start** if `TOKEN_SECRET` or `ADMIN_PASSWORD` is missing
or still equal to the public built-in default, unless `ALLOW_DEV_DEFAULTS=1` is set. This
replaces an earlier version that silently fell back to `admin` with a warning in the logs —
easy to miss, and a real way to accidentally deploy with full admin access open to anyone.

`docker-compose.yml` already sets real (if simple) local-only values for both, so
`docker compose up --build` works with no extra setup.

## Deploy notes (Azure Container Apps)

- Image: pushed to `ghcr.io/<you>/<repo>` by GitHub Actions (keep the package public).
- Container port `8000`, external ingress, **max replicas 1**, min replicas 0 (set 1 only during the event).
- Put `DATABASE_URL`, `TOKEN_SECRET` and `ADMIN_PASSWORD` in Container App secrets as real values — do **not** set `ALLOW_DEV_DEFAULTS`.
- Health probe path: `/health`.
- No deployments during the event.
- The run command already includes `--ws-max-size 4096` (see the Dockerfile) so one abusive
  client can't slow the event down with oversized WebSocket messages.

## Rules the code enforces

- One answer per question per student; the first answer is final (`UNIQUE(participant_id, question_id)`).
- Retries use the same `submission_id`, so a resend never scores twice — and if an earlier
  attempt's database write actually succeeded but its acknowledgement was lost, the retry now
  repairs the in-memory score to match instead of leaving it stuck.
- Answer keys never leave the server; acknowledgements never say whether an answer was correct.
- Scores and the Top-20 appear only after a question closes, and a reconnecting student always
  sees that question's own text — never a stale, previously-cached one.
- Reconnect restores the current question, deadline and locked answer; the timer is never
  restarted, and a device with a fast clock cannot be tricked into auto-submitting early by a
  brief gap right after reconnecting.
- A student joining in the exact instant a question closes can never corrupt that question's
  results for everyone else (joining, and reading the room's player list to build results, are
  serialized against each other).
- If opening, closing or ending a question fails to save to the database, the in-memory state
  is rolled back rather than left half-changed, so the admin can simply press the button again
  once the database is reachable.
- A roll number alone is not enough to take over another student's session: the first device
  to join receives a private secret that later joins for that roll number must present. An
  admin can clear it for one participant if they genuinely need to rejoin from a new device.
- A single oversized HTTP request body or WebSocket message is rejected rather than slowing
  the whole event down for everyone.
- Repeated wrong admin-login attempts are throttled.

## Known limitation

The HTTP body-size check reads the `Content-Length` header; a request sent with chunked
transfer-encoding and no declared length would bypass it. This is a low-risk gap for a REST
API consisting only of small, fixed-shape JSON endpoints, but it is not a complete guarantee.

## Version 2 ideas (not built)

Service worker and IndexedDB offline queue, next-question prefetch, pause/skip/extend controls, answer batching if load tests show a need.
