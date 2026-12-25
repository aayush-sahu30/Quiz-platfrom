# Quiz Platform: How to Run It

A real-time college quiz web app. Students join with a 6-letter room code and answer timed questions on their phones. The admin controls the quiz and shows the Top-20 leaderboard.

**Stack:** React (frontend), FastAPI + WebSockets (backend), PostgreSQL (database), Docker.

Works in both **bash** and **fish**. Where they differ, both versions are shown.

---

## 1. Quick cheat sheet (the daily routine)

You need **three terminals** while developing. Replace the path with wherever your project folder is, for example `~/Downloads/quiz-platform`.

**Terminal 1: database**
```bash
cd ~/Downloads/quiz-platform
docker compose up -d db
```

**Terminal 2: backend** (leave it running)
```bash
cd ~/Downloads/quiz-platform/backend
source .venv/bin/activate          # fish: source .venv/bin/activate.fish
uvicorn app.main:app --port 8000 --workers 1
```

**Terminal 3: frontend** (leave it running)
```bash
cd ~/Downloads/quiz-platform/frontend
npm run dev
```

Then open:

| Page | Address |
|---|---|
| Students | http://localhost:5173 |
| Admin | http://localhost:5173/admin |
| Backend health check | http://localhost:8000/health |
| API list | http://localhost:8000/docs |

**To stop:** press `Ctrl+C` in terminals 2 and 3. Stop the database with `docker compose stop db` (run from the project folder).

---

## 2. First-time setup (do once)

### 2.1 Install what you need

| Tool | Check it | Install (Fedora) |
|---|---|---|
| Docker | `docker --version` | follow Docker's install guide, then `sudo systemctl enable --now docker` |
| Python 3.11+ | `python3 --version` | `sudo dnf install python3` |
| Node.js 18+ | `node --version` | `sudo dnf install nodejs npm` |
| Git | `git --version` | `sudo dnf install git` |

### 2.2 Let your user run Docker (fixes "permission denied ... docker.sock")

```bash
sudo usermod -aG docker $USER
newgrp docker
```

Other terminals need you to log out and log in again. Quick alternative: put `sudo` before each `docker` command.

### 2.3 Backend Python environment

```bash
cd ~/Downloads/quiz-platform/backend
python3 -m venv .venv
source .venv/bin/activate          # fish: source .venv/bin/activate.fish
pip install -r requirements-dev.txt
```

### 2.4 Frontend packages

```bash
cd ~/Downloads/quiz-platform/frontend
npm install
```

### 2.5 Check that everything works

```bash
cd ~/Downloads/quiz-platform/backend
pytest -q                          # should print: 12 passed
```

---

## 3. Using the app

1. Open http://localhost:5173/admin and log in. The default password is **`admin`**.
2. Type a quiz title. Keep or edit the sample questions, then click **Save quiz**.
3. Click **Create room**. A random 6-letter code appears (for example `7NKAS6`).
   - The code is different every time. Codes like `ABC234` in the join form are only examples.
4. Students open http://localhost:5173, enter the code, their name and roll number.
5. Click **Start quiz**. Students pick an option and press **Submit answer**.
6. When the timer ends, results and the Top-20 appear. Click **Next question**.
7. At the end, click **Download CSV** to save the results.

**Rules built into the app**
- Each student gets **one answer per question**. The first answer is final.
- Scores and the leaderboard appear **only after a question closes**.
- If a student's connection drops, reconnecting restores the question, the remaining time and their locked answer.

### Test on a phone (same Wi-Fi)

```bash
hostname -I
```

Open `http://<first-address-printed>:5173` on the phone. Admin is at `http://<address>:5173/admin`.

---

## 4. Settings

The defaults work for local development. To change them, set the variables **before** starting the backend.

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `postgresql://quiz:quiz@localhost:5432/quiz` | Database connection |
| `TOKEN_SECRET` | `dev-only-change-me` | Signs login tokens. Use a long random value in production. |
| `ADMIN_PASSWORD` | `admin` | Admin login password |

```bash
# bash
export ADMIN_PASSWORD=mypassword

# fish
set -x ADMIN_PASSWORD mypassword
```

Restart the backend after changing a variable.

---

## 5. Run everything in one container (like production)

```bash
cd ~/Downloads/quiz-platform
docker compose up --build
```

Open http://localhost:8000 and http://localhost:8000/admin. Stop the other backend and frontend terminals first, because the app needs port 8000. Stop with `Ctrl+C`, then `docker compose down`.

---

## 6. Troubleshooting

| Problem | Fix |
|---|---|
| `permission denied ... docker.sock` | See section 2.2. |
| `connection refused` on port 5432 | The database isn't running. Run `docker compose up -d db` from the project folder, wait 5 seconds. |
| Backend: "Application startup failed" | Read the lines above it. Usually the database isn't running or `DATABASE_URL` is wrong. Check with `docker compose ps` and `echo $DATABASE_URL`. |
| `No module named app` | You aren't inside the `backend` folder. |
| `No module named fastapi` | The virtual environment isn't active. Run the `source .venv/bin/activate` line again. |
| `address already in use` | Another backend or container uses the port. Stop it, or use another `--port`. |
| "Room not found, or the quiz has finished" | The code is wrong. Create a room in `/admin` and use the code it shows. |
| Admin says "Wrong password" | Use `admin`, or the value of `ADMIN_PASSWORD` the backend started with. |
| `npm: command not found` | Install Node.js (section 2.1). |
| `cd` says "No such file or directory" | Check the real folder name with `ls ~/Downloads`. |
| Page loads but buttons fail | The backend isn't running on port 8000. |
| `Directory '.../app/static/assets' does not exist` | Delete the empty folder: `rm -r backend/app/static`. |

**Reset the database** (deletes all quizzes, rooms and scores):
```bash
cd ~/Downloads/quiz-platform
docker compose down -v
docker compose up -d db
```

---

## 7. Put the code on GitHub

```bash
cd ~/Downloads/quiz-platform
git init
git add .
git status                         # make sure no .env file or node_modules is listed
git commit -m "Quiz platform v1"
git branch -M main
git remote add origin https://github.com/YOUR_USER/YOUR_REPO.git
git push -u origin main
```

Use a **public** repository. The `build-image` workflow then runs the tests and publishes the Docker image to `ghcr.io`. After the first run, open the package on GitHub and set its visibility to **Public** so Azure can download it.

Daily save:
```bash
git add .
git commit -m "What I changed"
git push
```

---

## 8. Deploy to Azure (free tier)

Do this only after the local test and the single-container test (section 5) pass.

**Before you start**
1. Create a free Neon database and copy the **pooled** connection string (the host contains `-pooler`).
2. Run `az login`. Student subscriptions may allow only certain regions, so choose a region the Azure portal offers.

**Create the resources**
```bash
az extension add --name containerapp --upgrade
az provider register --namespace Microsoft.App
az provider register --namespace Microsoft.OperationalInsights

az group create --name quiz-rg --location YOUR_ALLOWED_REGION
az containerapp env create --name quiz-env --resource-group quiz-rg --location YOUR_ALLOWED_REGION
```

Generate a token secret and copy the output: `openssl rand -hex 32`

```bash
az containerapp create \
  --name quiz-app --resource-group quiz-rg --environment quiz-env \
  --image ghcr.io/YOUR_USER/YOUR_REPO:latest \
  --target-port 8000 --ingress external \
  --min-replicas 0 --max-replicas 1 \
  --cpu 1.0 --memory 2.0Gi \
  --secrets dburl='YOUR_NEON_POOLED_URL' tokensecret='PASTE_RANDOM_HEX' adminpw='YOUR_STRONG_PASSWORD' \
  --env-vars DATABASE_URL=secretref:dburl TOKEN_SECRET=secretref:tokensecret ADMIN_PASSWORD=secretref:adminpw \
  --query properties.configuration.ingress.fqdn -o tsv
```

Use lowercase names in the image path. The last line prints your public address.

**Check it**
1. Open `https://YOUR_ADDRESS/health`. The first request can be slow because the app was asleep.
2. Log in at `https://YOUR_ADDRESS/admin` and run a full quiz from your phone on mobile data.

**Update after a code change** (push to GitHub first, wait for the image build):
```bash
az containerapp update --name quiz-app --resource-group quiz-rg \
  --image ghcr.io/YOUR_USER/YOUR_REPO:COMMIT_SHA
```

**Rules for staying at zero cost**
- Always keep `--max-replicas 1` (live quiz state is in memory).
- Keep `--min-replicas 0` except during the event.
- Never create an Azure Container Registry. Use `ghcr.io`.
- Set a budget alert in the Azure portal (Cost Management, then Budgets).
- Run heavy tests early in the month and check the remaining free allowance before the event.

---

## 9. Event day

**One hour before**
```bash
az containerapp update --name quiz-app --resource-group quiz-rg --min-replicas 1
```
Open `/health`, log in to `/admin` (this wakes the database), create the room, and test joining from a phone.

**During:** watch "Online now" on the admin page. **Do not deploy anything.**

**After:** download the CSV, then
```bash
az containerapp update --name quiz-app --resource-group quiz-rg --min-replicas 0
```

---

## 10. Load testing

```bash
pip install locust websocket-client
ROOM_CODE=YOURCODE locust -f loadtest/locustfile.py --host http://localhost:8000
```

Open http://localhost:8089. Test 100, 300, 500, 700 and 1000 users, each with a **new room**. Start the quiz in the admin page once the users are connected. Details are in `loadtest/README.md`.

Targets to check, not guaranteed: answer acknowledgement p95 under 500 ms, no lost answers, errors under 1 percent. Do not claim 700 users work until a test shows it.

---

## 11. Project map

```
quiz-platform/
├── backend/app/
│   ├── main.py          starts the app, serves the frontend
│   ├── config.py        settings and defaults
│   ├── db.py            database connection
│   ├── sql/schema.sql   database tables and unique rules
│   ├── auth/            login tokens and admin check
│   ├── api/             join, admin, CSV export, health
│   ├── rooms/           live room state, question lifecycle, restart recovery
│   ├── ws/              WebSocket route, connections, message types, reconnect state
│   ├── scoring/         answer checks and points
│   └── leaderboard/     Top-20 builder
├── backend/tests/       12 unit tests
├── frontend/src/        Join, Quiz, Result and Admin pages, socket hook, clock
├── loadtest/            Locust load test
├── docs/                event checklist, design summary
├── Dockerfile           builds frontend and backend into one image
├── docker-compose.yml   local database and one-container run
└── .github/workflows/   test and build the image
```

**Change scoring:** `backend/app/scoring/points.py`
**Change the message types:** `backend/app/ws/messages.py` and `frontend/src/lib/messages.js` (keep them identical)

---

## 12. Known limits (version 1)

- 700 concurrent users on the free tier is **a target, not a proven result**. Only load testing can confirm it.
- Anyone who knows a student's roll number and the room code can rejoin as that student.
- An answer that was sent but not yet acknowledged is kept in memory only, so refreshing the page at that moment can lose it.
- Not built yet (version 2): offline support (service worker and IndexedDB), next-question prefetch, pause or skip controls.
