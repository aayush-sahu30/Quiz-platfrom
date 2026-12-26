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

This flow prevents another student from reusing an existing participant's roll number without the original device's `join_secret`. If a student loses their device, an admin can reset the secret so the student can register a replacement device.

```mermaid
sequenceDiagram
    participant S1 as Student's original device
    participant X as Classmate / attacker
    participant S2 as Student's replacement device
    participant B as Backend
    participant D as Database
    participant A as Admin

    S1->>B: POST /api/join (room code, name, roll_no)
    B->>D: Create participant and generate random join_secret
    D-->>B: Return participant and join_secret
    B-->>S1: Return signed token + join_secret
    Note over S1: Store join_secret in localStorage,<br/>keyed by room + roll_no

    X->>B: POST /api/join (same room code and roll_no, no secret)
    B->>D: Look up existing participant and join_secret
    D-->>B: Existing secret found; supplied secret does not match
    B-->>X: HTTP 409 — session already belongs to another device

    Note over S1,B: Later, the 12-hour token expires
    S1->>B: POST /api/join (same roll_no + stored join_secret)
    B->>D: Verify join_secret
    D-->>B: Secret matches
    B-->>S1: Issue a new signed token

    Note over S2,A: Lost-device recovery
    A->>B: POST /admin/participants/{id}/reset-secret
    B->>D: Set participant join_secret = NULL
    D-->>B: Reset confirmed

    S2->>B: POST /api/join (same room code, name, roll_no; no secret)
    B->>D: Check existing participant
    D-->>B: join_secret is NULL — re-enrollment is permitted
    B->>D: Generate and save a new random join_secret
    D-->>B: Return new join_secret
    B-->>S2: Issue new signed token + new join_secret
    Note over S2: Store the new join_secret in localStorage
```

**Security notes:**
- Generate `join_secret` using a cryptographically secure random generator.
- Store only a hash of `join_secret` in the database; compare hashes securely.
- Do not log or expose the secret in API responses other than the one-time delivery to the student's device.
- Protect the admin reset endpoint with admin authentication and authorization, and record each reset in an audit log.
- Consider revoking existing participant tokens when the secret is reset, so a lost device cannot continue using an old session.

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
