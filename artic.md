# Quiz Platform – System Architecture & Live Flow

## 1. System Architecture

```mermaid
flowchart LR
    subgraph Users["Users"]
        ST["Student Browser<br/>React App + Client-side Timer"]
        AD["Admin Browser<br/>Control Panel + Projector View"]
    end

    subgraph Azure["Azure Container Apps<br/>Min 0 / Max 1 Replica"]
        subgraph APP["FastAPI Modular Monolith"]
            STATIC["Static Files<br/>React Build"]
            REST["REST Routes<br/>Join, Admin Login, CSV Export"]
            AUTH["Auth Module<br/>Signed Tokens"]
            WS["WebSocket Manager<br/>One Connection per User"]
            ROOM["Room Manager<br/>In-memory Live State"]
            SCORE["Answer Validation + Scoring<br/>First Answer is Final"]
            LB["Leaderboard Builder<br/>Runs Only When Question Closes"]
            REC["Resume Handler<br/>Current Question + Deadline"]
        end
    end

    DB[("Neon PostgreSQL<br/>Source of Truth")]
    GH["GitHub Actions"] --> GHCR["GHCR Public Image"] --> APP

    ST -->|"HTTPS: Load App, Join"| REST
    ST -->|"HTTPS: Static Files"| STATIC
    ST <-->|"WSS: Quiz Traffic"| WS
    AD <-->|"HTTPS + WSS"| WS

    REST --> AUTH
    WS --> AUTH
    WS --> ROOM
    WS --> SCORE
    WS --> REC

    REC --> ROOM
    SCORE -->|"Commit Before ACK"| DB
    ROOM -->|"State Checkpoints"| DB
    REST --> DB

    ROOM -->|"Question Closed"| LB
    LB -->|"Top-20 Snapshot"| WS
```

## 2. Question Lifecycle – Room State Machine

```mermaid
stateDiagram-v2
    [*] --> Lobby

    Lobby --> QuestionOpen: Admin starts question

    QuestionOpen --> QuestionClosed: Deadline reached or admin closes

    QuestionClosed --> QuestionOpen: Admin sends next question

    QuestionClosed --> Finished: Last question completed

    Finished --> [*]

    note right of QuestionOpen
        Answers accepted.
        First answer is final.
        No scores or leaderboard sent.
    end note

    note right of QuestionClosed
        Build Top-20 once.
        Send snapshot to all users.
        Send each student own score and rank.
    end note
```

## 3. Answer Submission – Server-side Validation

```mermaid
flowchart TD
    A["Answer Message Arrives<br/>Submission ID, Question ID, Option"] --> B{"Question Open<br/>and Before Deadline + Grace?"}

    B -->|"No"| L["ACK: Late"]

    B -->|"Yes"| C{"Same Submission ID<br/>Already Stored?"}

    C -->|"Yes"| D["ACK: Duplicate"]

    C -->|"No"| E{"Student Already Answered<br/>This Question?"}

    E -->|"Yes"| F["ACK: Already Answered<br/>First Answer Stays"]

    E -->|"No"| G["DB Transaction:<br/>Insert Answer + Update Score<br/>UNIQUE(participant_id, question_id)"]

    G --> H{"Transaction Committed?"}

    H -->|"Yes"| I["Update Memory<br/>ACK: OK<br/>No Correctness Revealed"]

    H -->|"No"| J["ACK: Error<br/>Client Retries Same Submission ID"]
```

## 4. Full Live Flow – Including Reconnection

```mermaid
sequenceDiagram
    autonumber

    participant S as Student
    participant B as FastAPI
    participant M as Memory
    participant D as Neon DB
    participant A as Admin

    S->>B: POST /api/join (room code, name, roll no)
    B->>D: Find room, upsert participant
    B-->>S: Token + server time

    S->>B: Open WSS with token
    B->>M: Register connection
    B-->>S: Welcome (status, own score, server time)

    A->>B: Start question
    B->>D: Save room state (question, start, deadline)
    B-->>S: Question (no answer key) + deadline

    Note over S: Browser timer only.<br/>Remaining = deadline - corrected now.

    S->>B: Answer (submission ID, question, option)
    B->>D: Insert answer + score in one transaction
    D-->>B: Committed
    B-->>S: ACK (ok / duplicate / late / already answered)

    Note over B,S: No scores or leaderboard<br/>while question is open.

    B->>M: Question closes, sort scores once
    B-->>S: Closed: own score and rank
    B-->>S: Leaderboard: Top-20 snapshot
    B-->>A: Leaderboard: Top-20 snapshot

    Note over S,B: Connection drops mid-question.

    S->>B: Reconnect with token (jittered backoff)
    B->>M: Load current state
    B-->>S: Welcome + current question + deadline + answered? option?

    Note over S: Timer recomputed from deadline,<br/>never restarted. Locked answer shown.

    S->>B: Resend unacknowledged answers (same IDs)
    B-->>S: ACK (duplicate or already answered if stored)
```

## 5. Core Architecture Decisions

| Component | Design Decision |
|---|---|
| Backend | FastAPI modular monolith |
| Frontend | React |
| Hosting | Azure Container Apps |
| Scaling | Minimum 0, maximum 1 replica |
| Database | Neon PostgreSQL |
| Live communication | WebSockets |
| Container registry | GitHub Container Registry |
| CI/CD | GitHub Actions |
| Authentication | Signed tokens |
| Answer policy | First answer is final |
| Answer persistence | Database transaction before ACK |
| Duplicate prevention | Submission ID + unique database constraint |
| Timer | Client-side display, server-authoritative deadline |
| Leaderboard | Generated once per question close |
| Leaderboard delivery | Top-20 snapshot |
| Reconnection | Token-based resume + same-ID retries |

## 6. Important Reliability Rules

1. **Database is the source of truth:** Persistent answers, scores and room state must survive application restarts.
2. **Commit before ACK:** Never acknowledge a successful answer before its database transaction commits.
3. **First answer is final:** A participant cannot change an already accepted answer.
4. **Idempotent retries:** Repeated submissions must not create duplicate answers or award duplicate points.
5. **Server-authoritative timing:** The browser displays the timer, but the backend decides whether an answer is accepted.
6. **No live score leakage:** Students do not receive correctness, scores or leaderboard updates while a question is open.
7. **Leaderboard optimization:** Generate and broadcast one Top-20 snapshot when a question closes.
8. **Reconnect support:** Restore the active question, original deadline and previously submitted answer state.
9. **Single active replica:** In-memory WebSocket and room state are used under the single-replica deployment assumption.

---

**Deployment model:** Azure Container Apps + Neon PostgreSQL + GitHub Actions + GHCR.

**Architecture philosophy:** Minimize unnecessary database requests, keep answer submission reliable, reduce real-time traffic, and maintain a consistent quiz experience for all participants.
