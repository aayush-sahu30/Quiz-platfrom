# Quiz Platform --- Technical Architecture

## 1. System Architecture

``` mermaid
flowchart LR
    subgraph Users["Users"]
        ST["Student browser<br/>React app, client-side timer"]
        AD["Admin browser<br/>Control panel + projector view"]
    end

    subgraph Azure["Azure Container Apps (min 0 / max 1 replica)"]
        subgraph APP["FastAPI app — WebSocket max size 4 KB, body limit 256 KB"]
            STATIC["Static files<br/>React build"]
            REST["REST routes<br/>Join, admin login (rate-limited), export"]
            AUTH["Auth module<br/>Signed tokens + startup check:<br/>refuses to run with default secrets"]
            WS["WebSocket manager<br/>One connection per user"]
            ROOM["Room manager<br/>room.lock guards players + transitions<br/>Atomic open/close/finish with rollback"]
            SCORE["Answer validation + scoring<br/>Writes into the question's own<br/>captured answers dict, not a stale one"]
            LB["Leaderboard builder<br/>Runs only when a question closes"]
            SESSION["Session guard<br/>join_secret required to reclaim<br/>a roll number from a new device"]
        end
    end

    DB[("Neon Postgres<br/>127.0.0.1-only locally<br/>+ join_secret column")]
    GH["GitHub Actions"] --> GHCR["ghcr.io public image"] --> APP

    ST -->|"HTTPS: load app, join"| REST
    ST -->|"HTTPS: static files"| STATIC
    ST <-->|"WSS: all quiz traffic"| WS
    AD <-->|"HTTPS + WSS"| WS
    REST --> AUTH
    REST --> SESSION
    WS --> AUTH
    WS --> ROOM
    WS --> SCORE
    SCORE -->|"Commit before ACK,<br/>then reconcile memory on retry"| DB
    ROOM -->|"Snapshot before, checkpoint,<br/>rollback on failure"| DB
    SESSION -->|"Check/clear join_secret"| DB
    REST --> DB
    ROOM -->|"Question closed"| LB
    LB -->|"Top-20 + full question text"| WS
```

## 2. Question Lifecycle --- Atomic Transitions with Rollback

``` mermaid
stateDiagram-v2
    [*] --> Lobby
    Lobby --> QuestionOpen: Admin starts (snapshot taken first)
    QuestionOpen --> QuestionClosed: Deadline / admin closes
    QuestionClosed --> QuestionOpen: Admin sends next
    QuestionClosed --> Finished: Last question done
    Finished --> [*]

    QuestionOpen --> Lobby: Checkpoint failed — rolled back, admin retries
    QuestionClosed --> QuestionOpen: Close checkpoint failed — rolled back to OPEN, admin retries

    note right of QuestionOpen
        room.lock held during the whole
        transition — a join can't land
        mid-change and corrupt state
    end note

    note right of QuestionClosed
        Results built once, from the
        exact player set at close time
        (not re-read from room.players)
    end note
```

## 3. Answer Submission --- Dict-Reference Safety

``` mermaid
flowchart TD
    A["Answer arrives: submission id, question, option"] --> B{"Question open +<br/>not already answered?"}
    B -->|No| L["ACK: late / already / duplicate"]
    B -->|Yes| C["Capture room.cur_answers<br/>BY REFERENCE, before any await"]
    C --> D["DB transaction: insert answer<br/>+ update score"]
    D --> E{"Conflict?<br/>(duplicate or already answered)"}
    E -->|Yes| F["Read the SAVED answer back.<br/>If memory is missing,<br/>apply it now (repair)"]
    E -->|No, fresh insert| G["Write into the CAPTURED dict<br/>even if the question has since<br/>closed and room.cur_answers<br/>now points to a new dict"]
    F --> H["ACK: duplicate / already answered"]
    G --> I["ACK: ok"]
```

## 4. Session-Takeover Protection

``` mermaid
sequenceDiagram
    participant S1 as Student's own device
    participant X as Classmate / attacker
    participant B as Backend
    participant D as Database

    S1->>B: POST /api/join (code, name, roll_no)
    B->>D: INSERT participant + random join_secret
    D-->>B: join_secret
    B-->>S1: token + join_secret
    Note over S1: Stored in localStorage,<br/>keyed by room + roll_no

    X->>B: POST /api/join (same code, same roll_no, no secret)
    B->>D: SELECT existing join_secret
    D-->>B: Secret exists, does not match
    B-->>X: 409 — blocked; use original device or ask admin

    Note over S1,B: Later: S1's 12-hour token expires; same device rejoins
    S1->>B: POST /api/join (same roll_no + stored secret)
    B->>D: Secret matches
    B-->>S1: New token — succeeds silently

    Note over S1: Lost phone scenario
    rect rgb(240,240,240)
        participant A as Admin
        A->>B: POST /admin/participants/{id}/reset-secret
        B->>D: join_secret = NULL
        S1->>B: POST /api/join from NEW device, no secret
        Note over B: secret is NULL — treated as unprotected, allowed
        B-->>S1: New token + new secret
    end
```

## 5. Key Design Notes

-   **Single-replica deployment:** Azure Container Apps is configured
    with a minimum of 0 and maximum of 1 replica. This keeps the initial
    deployment simple, but capacity must be validated with realistic
    load testing.
-   **Persistent source of truth:** Neon PostgreSQL stores durable
    participant, answer, score, room, and session data. In-memory room
    state is runtime state and must be reconciled with the database.
-   **Atomic answer handling:** The answer and score are committed in a
    database transaction before the backend acknowledges success.
-   **Captured answer dictionary:** The handler retains a reference to
    the question's answer dictionary before awaiting database work. This
    prevents a late completion from writing into a newer question's
    dictionary.
-   **Atomic room transitions:** A lock protects room membership and
    state transitions. A failed database checkpoint triggers rollback so
    the admin can retry.
-   **Leaderboard timing:** The leaderboard is built when a question
    closes, using the player set captured for that close operation.
-   **Session recovery:** A random `join_secret` is used to reclaim an
    existing roll-number session from the same device. An admin reset
    supports recovery after device loss.
-   **Secret handling:** Production secrets must be supplied through
    secure environment configuration. The application refuses to start
    with default secrets.
-   **Network limits:** The application sets a 4 KB WebSocket
    message-size limit and a 256 KB HTTP request-body limit. These
    limits should be checked against actual payload requirements.

## 6. Deployment Flow

``` mermaid
flowchart LR
    DEV["Code changes"] --> GIT["GitHub repository"]
    GIT --> ACTIONS["GitHub Actions"]
    ACTIONS --> IMAGE["Build and publish image"]
    IMAGE --> GHCR["GitHub Container Registry"]
    GHCR --> ACA["Azure Container Apps"]
    ACA --> APP["FastAPI + React static build"]
    APP --> DB[("Neon PostgreSQL")]
```

> **Operational reminder:** The architecture describes the intended
> design. Before the event, verify database connectivity, secret
> configuration, WebSocket behavior, reconnection and resume flows,
> admin recovery, and load capacity with end-to-end tests.
