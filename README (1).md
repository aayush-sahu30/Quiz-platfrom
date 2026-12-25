# Real-Time Quiz Platform

A lightweight, real-time quiz web app for college events. Students join a room with a 6-letter code on their phones, answer timed questions, and see their rank and a Top-20 leaderboard after each question. An admin creates quizzes, controls the session, and exports results.

Built to run on **free-tier cloud services** (Azure Container Apps, Neon Postgres, GitHub Actions and Container Registry) for events of about 600 to 700 students.

> **Status:** the full quiz flow is implemented, unit tested, and deployed. Load testing at 700 concurrent users has **not been completed yet**, so that figure is a design target, not a proven capacity. See [Status and limitations](#status-and-limitations).

---

## Features

- **Rooms and codes:** multiple quiz rooms, each with a random 6-character code.
- **Real-time delivery:** one WebSocket per student carries questions, answers, acknowledgements, results and the leaderboard.
- **Browser-side timer:** the server sends a deadline; the countdown runs in the browser with clock-offset correction, so no requests are made for timer ticks.
- **One answer per question:** the first valid answer is final, enforced by a database unique rule.
- **No double scoring:** every answer carries a unique submission ID, so retries are safe.
- **Fair leaderboard:** scores and the Top-20 are shown only after a question closes, so nobody can infer who answered correctly. Acknowledgements never reveal correctness.
- **Reconnect and recovery:** after a dropped connection the server restores the current question, remaining time, and the student's locked answer. After a backend restart, room state is reloaded from the database.
- **Admin console:** create quizzes, start rooms, start, close or advance questions, live counts, Top-20 view for a projector, CSV export.
- **Security basics:** signed tokens, protected admin routes, per-connection rate limiting, one active session per student, CSV formula-injection protection.

## How it works

```mermaid
sequenceDiagram
    participant S as Student browser
    participant B as FastAPI backend
    participant D as Postgres
    participant A as Admin

    S->>B: POST /api/join (room code, name, roll no)
    B-->>S: signed token
    S->>B: open WebSocket
    B-->>S: welcome (state, current question if any)
    A->>B: start question
    B->>D: checkpoint room state
    B-->>S: question + deadline (no answer key)
    Note over S: countdown runs locally
    S->>B: answer (submission id, option)
    B->>D: one transaction: save answer + score
    B-->>S: ack (ok / duplicate / already / late)
    Note over B: question closes at deadline
    B-->>S: your score and rank
    B-->>S: Top-20 snapshot (everyone)
```

## Architecture

```mermaid
flowchart LR
    ST["Student browser<br/>React"] <-->|"HTTPS + one WSS"| APP
    AD["Admin browser"] <-->|"HTTPS + WSS"| APP
    subgraph APP["Azure Container Apps: one replica"]
        direction TB
        STATIC["Static files (React build)"]
        REST["REST: join, admin, export, health"]
        WS["WebSocket manager"]
        ROOM["Room manager (live state in memory)"]
        SCORE["Answer validation + scoring"]
        LB["Leaderboard builder (on question close)"]
    end
    APP -->|"commit before ack"| DB[("Neon Postgres<br/>source of truth")]
    GH["GitHub Actions"] --> GHCR["ghcr.io image"] --> APP
```

Design choices:

- **Modular monolith, one replica:** the simplest design that meets the target. Live room state is held in memory, so the app must run as **one replica and one worker**.
- **Database is the source of truth:** answers are committed before they are acknowledged, and room state is checkpointed so a restart can resume.
- **Frontend served by the backend:** one container, one deployment, no cross-origin setup.
- **No Redis, SignalR, Kubernetes or microservices:** not needed at this scale. Revisit only if load tests show a limit.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite, Tailwind CSS |
| Backend | Python, FastAPI, native WebSockets, asyncpg |
| Database | PostgreSQL (Neon free plan in production, Docker locally) |
| Hosting | Azure Container Apps (Consumption) |
| CI and images | GitHub Actions, GitHub Container Registry (ghcr.io) |
| Load testing | Locust |

## Project structure

```
.
├── backend/
│   ├── app/
│   │   ├── main.py            app entry, serves the frontend
│   │   ├── config.py          settings from environment variables
│   │   ├── db.py              asyncpg pool, schema bootstrap
│   │   ├── sql/schema.sql     tables, unique rules, indexes
│   │   ├── auth/              signed tokens, admin check
│   │   ├── api/               join, admin, CSV export, health
│   │   ├── rooms/             live state, question lifecycle, restart recovery
│   │   ├── ws/                WebSocket route, connections, messages, reconnect state
│   │   ├── scoring/           answer checks and points
│   │   └── leaderboard/       Top-20 builder
│   └── tests/                 unit tests
├── frontend/src/              pages, socket hook, clock helper
├── loadtest/                  Locust load test
├── docs/                      event checklist, design summary
├── Dockerfile                 frontend + backend in one image
├── docker-compose.yml         local database and one-container run
└── .github/workflows/         tests and image build
```

## Getting started

### Option A: Docker (simplest)

```bash
docker compose up --build
```

Open http://localhost:8000 (students) and http://localhost:8000/admin (admin). The default local admin password is `admin`.

### Option B: development mode

**1. Database**

```bash
docker compose up -d db
```

**2. Backend** (run from the `backend` folder; keep one worker)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest -q                        # unit tests, no database needed
uvicorn app.main:app --port 8000 --workers 1
```

**3. Frontend** (second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 (students) and http://localhost:5173/admin. Vite forwards `/api` and `/ws` to the backend on port 8000.

To test on a phone on the same network, open `http://<your-computer-ip>:5173`.

## Configuration

| Variable | Default (local only) | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql://quiz:quiz@localhost:5432/quiz` | Postgres connection string. For Neon, use the **pooled** string and remove `&channel_binding=require` if present. |
| `TOKEN_SECRET` | `dev-only-change-me` | Signs login tokens. Use a long random value in production. |
| `ADMIN_PASSWORD` | `admin` | Admin login. Use a strong password in production. |

Never commit real values. Only `.env.example` belongs in the repository.

## Using the app

1. Open `/admin` and log in.
2. Enter a title, edit the questions (JSON), and click **Save quiz**.
3. Click **Create room**. A random 6-letter code appears.
4. Students open the site and enter the code, their name and roll number.
5. Click **Start quiz**. After each question closes, click **Next question**.
6. At the end, click **Download CSV** for the results.

Question format:

```json
{
  "body": "Which protocol keeps one open connection for real-time messages?",
  "options": ["HTTP/1.0", "WebSocket", "FTP", "SMTP"],
  "correct_option": 1,
  "points": 10,
  "time_limit_sec": 20
}
```

Scoring: correct answers earn the question's points plus up to a 50% speed bonus. Ties are broken by lower total response time on correct answers. Change the rules in `backend/app/scoring/points.py`.

## WebSocket messages

| Direction | Type | Purpose |
|---|---|---|
| Server to student | `hi` | Welcome and full state after (re)connect |
| Server to student | `q` | Question, options, deadline (no answer key) |
| Student to server | `ans` | Submission ID, question number, option |
| Server to student | `ack` | `ok`, `dup`, `already`, `late`, `bad`, `err` |
| Server to student | `cl` | Your score, rank and result after the question closes |
| Server to all | `lb` | Top-20 snapshot after close |
| Server to all | `end` | Quiz finished |
| Both | `ping` / `pong` | Heartbeat about every 25 seconds |
| Admin to server | `adm` | `start`, `next`, `close`, `end`, `state` |

The contract lives in `backend/app/ws/messages.py` and `frontend/src/lib/messages.js`. Keep them identical.

## Testing

**Unit tests** (scoring rules, answer checks, leaderboard ranking, reconnect state):

```bash
cd backend && pytest -q
```

**Load tests** with Locust:

```bash
pip install locust websocket-client
ROOM_CODE=ABC123 locust -f loadtest/locustfile.py --host http://localhost:8000
```

Create a fresh room for each run, test at 100, 300, 500, 700 and 1,000 users, and record answer latency, errors, CPU and memory. See [`loadtest/README.md`](loadtest/README.md). Results should be added to this README once they exist.

## Deployment (Azure Container Apps, free tier)

The image is built by GitHub Actions and pushed to `ghcr.io` (the package must be **public**). The app runs as one replica that sleeps when idle.

**Prerequisites:** an Azure subscription (student subscriptions may restrict regions, so use one your subscription allows), a Neon project with the pooled connection string, and the Azure CLI with the `containerapp` extension.

```bash
az extension add --name containerapp --upgrade
az provider register --namespace Microsoft.App
az provider register --namespace Microsoft.OperationalInsights

az group create --name quiz-rg --location <ALLOWED_REGION>
az containerapp env create --name quiz-env --resource-group quiz-rg \
  --location <ALLOWED_REGION> --logs-destination none

az containerapp create --name quiz-app --resource-group quiz-rg --environment quiz-env \
  --image ghcr.io/<github-user>/<repo>:latest \
  --target-port 8000 --ingress external \
  --min-replicas 0 --max-replicas 1 --cpu 1.0 --memory 2.0Gi \
  --secrets "dburl=<NEON_POOLED_URL>" "tokensecret=<RANDOM_64_HEX>" "adminpw=<STRONG_PASSWORD>" \
  --env-vars DATABASE_URL=secretref:dburl TOKEN_SECRET=secretref:tokensecret ADMIN_PASSWORD=secretref:adminpw \
  --query properties.configuration.ingress.fqdn -o tsv
```

On Windows Command Prompt, put the `az containerapp create` command on **one line** and avoid `&`, `%` and `^` in secrets.

Check `https://<your-address>/health`. The first request after idle takes 10 to 30 seconds.

**Update after a code change:** push to `main`, wait for the image build, then

```bash
az containerapp update --name quiz-app --resource-group quiz-rg --image ghcr.io/<github-user>/<repo>:<commit-sha>
```

### Rules for staying on the free tier

- Keep **max replicas at 1**. Live state is in memory.
- Keep **min replicas at 0** except during events.
- Do not create an Azure Container Registry. Use ghcr.io.
- Set a budget alert in Azure Cost Management and check Cost Analysis after the first deployment.
- Run load tests early in the month and check remaining free allowance before an event.

Free allowances change, so re-check the current limits of each service before relying on them.

### Event-day routine

```bash
# about one hour before
az containerapp update --name quiz-app --resource-group quiz-rg --min-replicas 1
# after the event
az containerapp update --name quiz-app --resource-group quiz-rg --min-replicas 0
```

Do not deploy anything during an event. A checklist is in [`docs/event-checklist.md`](docs/event-checklist.md).

## Reliability and security notes

- Answers are committed to Postgres before they are acknowledged. Duplicate submissions and second attempts are rejected by unique database rules.
- Answer keys never leave the server.
- Deadlines are checked on the server, with a short grace window for network delay.
- Scores and ranks are hidden while a question is open, including after a reconnect or a restart.
- A new connection from the same student replaces the old one.
- Each connection is rate limited and dropped after an idle timeout.
- Secrets are stored as Container Apps secrets, never in the repository.

## Status and limitations

| Area | Status |
|---|---|
| Quiz flow, scoring, leaderboard, reconnect, restart recovery | Implemented and tested locally |
| Unit tests | Passing |
| Deployment to Azure Container Apps | Deployed |
| Load test at 700 concurrent users | **Not yet run** |
| Cost on the free tier | Expected to be zero for occasional use; to be confirmed with real billing data |

Known limitations of version 1:

- Anyone who knows a student's roll number and the room code can rejoin as that student.
- An answer sent but not yet acknowledged is kept only in browser memory, so a page refresh at that moment can lose it.
- One replica is a single point of failure. Restart recovery exists, but reconnecting 700 users at once has not been tested.
- Hosting in a distant region adds latency for students. Measure it in load tests.

## Roadmap

- Load-test results at 100, 300, 500, 700 and 1,000 users.
- Offline support: service worker and IndexedDB queue for pending answers.
- Prefetching the next question.
- Admin controls: pause, skip, extend time, remove a participant.
- Per-student join codes.
- Answer batching, only if load tests show it is needed.

## License

Add a license of your choice (for example MIT) before sharing the repository publicly.

## Author

Add your name, society or college, and contact details here.
