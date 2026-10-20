# Quiz Platform — Layer-by-Layer Mermaid Diagrams

> This file contains all architecture diagrams in one Markdown file. GitHub renders each `mermaid` code block as a separate diagram.
>
> **Architecture note:** The linked repository's `ARCHITECTURE .md` could not be retrieved in this session, so these diagrams use the quiz-platform design discussed so far: React/Vite PWA, Cloudflare Worker, Durable Objects, and PostgreSQL through Hyperdrive. Check the names and actual flows against the repository before treating this as a final source-of-truth.

## Layer 1 — Overall System Architecture

```mermaid
flowchart TB
    Admin[Admin Dashboard]
    Participant[Participant PWA]

    subgraph Edge[Cloudflare Edge Layer]
        Worker[Cloudflare Worker / API]
        Auth[Authentication and Authorization]
        Routes[Quiz API Routes]
        Worker --> Auth --> Routes
    end

    subgraph Session[Quiz Session Layer]
        DO[Durable Object: QuizRoom]
        State[Session State and Admission]
        DO --> State
    end

    subgraph Persistence[Persistence Layer]
        Hyperdrive[Cloudflare Hyperdrive]
        DB[(PostgreSQL)]
        Hyperdrive --> DB
    end

    Admin -->|Create and manage quizzes| Worker
    Participant -->|Login, join, sync answers| Worker
    Routes -->|Session operations| DO
    Routes -->|Read or write persistent data| Hyperdrive
    DO -->|Persistent data when required| Hyperdrive
```

## Layer 2 — Frontend / Presentation Layer

```mermaid
flowchart TB
    App[React + Vite Web Application]

    subgraph AdminUI[Admin Interface]
        Create[Create or Edit Quiz]
        Publish[Publish Quiz]
        Monitor[Monitor Quiz Session]
        Results[View Results]
    end

    subgraph ParticipantUI[Participant Interface]
        Login[Sign In / Join Quiz]
        Lobby[Waiting Room / Readiness]
        QuizScreen[Question and Answer Screen]
        Submit[Submit Answers]
        ResultScreen[View Result]
    end

    App --> Create
    App --> Publish
    App --> Monitor
    App --> Results
    App --> Login
    App --> Lobby
    App --> QuizScreen
    App --> Submit
    App --> ResultScreen
```

## Layer 3 — PWA, Offline Storage, and Answer Queue

```mermaid
flowchart TB
    Participant[Participant Opens PWA]
    SW[Service Worker: Cache App Assets]
    Check{Quiz Package Already Saved?}
    Download[Fetch Quiz Package from API]
    Verify[Verify Version / Integrity]
    Store[(IndexedDB: Quiz Package and Answers)]
    Ready[Show Ready State]
    Engine[Local Quiz Engine]
    Save[Save Each Answer Locally]
    Queue[Queue Answer Batches for Sync]
    Online{Network Available?}
    Sync[Send Batch to Worker API]
    Retry[Keep Batch and Retry Later]

    Participant --> SW --> Check
    Check -->|No| Download --> Verify --> Store
    Check -->|Yes| Ready
    Store --> Ready
    Ready --> Engine --> Save --> Store
    Store --> Queue --> Online
    Online -->|Yes| Sync
    Online -->|No| Retry --> Queue
```

## Layer 4 — Cloudflare Worker / API Layer

```mermaid
flowchart TB
    Request[Incoming HTTP Request]
    Worker[Cloudflare Worker]
    Auth[Verify Identity and Permission]
    Valid{Request Authorized?}
    Router{Route Request}

    AuthFail[Return 401 / 403]
    AuthAPI[Authentication / Session API]
    QuizAPI[Quiz Management API]
    PackageAPI[Quiz Package API]
    JoinAPI[Join / Admission API]
    SyncAPI[Answer Batch Sync API]
    ResultAPI[Results API]

    Request --> Worker --> Auth --> Valid
    Valid -->|No| AuthFail
    Valid -->|Yes| Router
    Router --> AuthAPI
    Router --> QuizAPI
    Router --> PackageAPI
    Router --> JoinAPI
    Router --> SyncAPI
    Router --> ResultAPI
```

## Layer 5 — Durable Object / QuizRoom Session Layer

```mermaid
flowchart TB
    API[Worker Sends Quiz Session Request]
    DO[QuizRoom Durable Object for a Quiz]
    Identify[Identify Quiz / Session]
    State[Read or Update Session State]
    Capacity{Admission / Capacity Check}
    Admit[Admit Participant]
    Deny[Reject or Keep Waiting]
    Live[Coordinate Active Session]
    WS[WebSocket Messages, if Real-Time Updates Are Needed]

    API --> DO --> Identify --> State --> Capacity
    Capacity -->|Allowed| Admit --> Live
    Capacity -->|Not allowed| Deny
    Live <--> WS
```

## Layer 6 — Authentication, Validation, and Scoring Logic

```mermaid
flowchart TB
    Input[API Request or Answer Batch]
    Auth[auth.ts: Verify Session / Token]
    AuthOK{Authenticated and Authorized?}
    Validate[Validate Quiz ID, Attempt, Questions, Options, and Deadline Rules]
    Batch[Check Batch ID / Idempotency]
    Key[Load Trusted Answer Key]
    Score[scoring.ts: Calculate Score on Server]
    Save[Persist Submission and Result]
    Reject[Reject Invalid Request]

    Input --> Auth --> AuthOK
    AuthOK -->|No| Reject
    AuthOK -->|Yes| Validate --> Batch --> Key --> Score --> Save
```

## Layer 7 — Database and Persistence Layer

```mermaid
flowchart TB
    Worker[Cloudflare Worker]
    DO[QuizRoom Durable Object]
    HD[Cloudflare Hyperdrive]
    DB[(PostgreSQL)]

    Worker --> HD
    DO --> HD
    HD --> DB

    subgraph StoredData[Example Persistent Data Categories]
        Users[Users / Profiles]
        Quizzes[Quizzes / Questions / Answer Key]
        Attempts[Quiz Attempts]
        Answers[Answer Batches / Submitted Answers]
        Results[Scores / Final Results]
    end

    DB --- Users
    DB --- Quizzes
    DB --- Attempts
    DB --- Answers
    DB --- Results
```

## Layer 8 — End-to-End Quiz Workflow

```mermaid
sequenceDiagram
    actor Admin
    actor Participant
    participant PWA as Participant PWA
    participant Worker as Cloudflare Worker
    participant DO as QuizRoom Durable Object
    participant HD as Hyperdrive
    participant DB as PostgreSQL
    participant IDB as IndexedDB

    Admin->>Worker: Create or publish quiz
    Worker->>HD: Save quiz configuration and answer key
    HD->>DB: Write quiz data
    DB-->>Worker: Saved

    Participant->>PWA: Sign in and join quiz
    PWA->>Worker: Request quiz package / session
    Worker->>DO: Check or coordinate quiz session
    Worker->>HD: Fetch quiz data without answer key
    HD->>DB: Read quiz data
    DB-->>Worker: Quiz package data
    Worker-->>PWA: Return package and session details
    PWA->>IDB: Store package locally
    PWA-->>Participant: Show ready state

    Participant->>PWA: Answer questions
    PWA->>IDB: Save answers locally
    PWA->>Worker: Upload answer batch
    Worker->>DO: Coordinate session rules if required
    Worker->>HD: Validate and persist answers
    HD->>DB: Save submission
    Worker->>HD: Calculate / store authoritative result
    HD->>DB: Save final result
    Worker-->>PWA: Return sync status / result
```

## Key Explanation

- **Frontend:** Screens and user interaction.
- **PWA + IndexedDB:** Cache the app and save local quiz progress or unsynced answers.
- **Cloudflare Worker:** API entry point; checks access and routes requests.
- **Durable Object:** Coordinates shared state for a quiz session and real-time communication when required.
- **Authentication and business logic:** Validates requests and scores answers using the trusted server-side answer key.
- **Hyperdrive + PostgreSQL:** Database connectivity and long-term data storage.

**Core idea:** Prepare early → answer locally where possible → sync in batches → validate and score on the server.
