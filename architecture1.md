# Cloud-Based College Quiz Platform – System Architecture

> **Architecture Goal:** Build a real-time college quiz platform supporting 600–700 simultaneous participants while targeting ₹0 out-of-pocket infrastructure cost using eligible free-tier services.

## 1. Project Overview

The platform is designed to conduct secure, real-time quizzes during college events.

Students can join using a unique six-character room code, answer timed questions, and view leaderboard updates. Event administrators can create quizzes, manage participants, control quiz sessions, and view final results.

### Primary Requirements

- Support approximately 600–700 concurrent participants.
- Support multiple quiz rooms.
- Provide real-time question delivery.
- Implement server-side answer validation and scoring.
- Provide periodic leaderboard snapshots.
- Minimize HTTP requests and network traffic.
- Handle temporary internet disconnections.
- Maintain reliable answer and score records.
- Minimize infrastructure costs using free-tier services.

**Target:** ₹0 infrastructure expenditure, subject to free-tier eligibility, quotas, resource consumption and Azure pricing conditions.

---

## 2. Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | React.js | Student and admin interface |
| Styling | Tailwind CSS | Responsive UI |
| PWA | Service Worker + IndexedDB | Local caching and offline support |
| Backend | Python FastAPI | Application logic and APIs |
| Real-time | WebSockets | Bidirectional communication |
| Database | Azure SQL Database Free Tier | Persistent data storage |
| Temporary state | Python in-memory data structures | Active quiz and room state |
| Containerization | Docker | Backend packaging |
| Frontend Hosting | Azure Static Web Apps Free | Frontend deployment |
| Backend Hosting | Azure Container Apps Consumption | Backend deployment |
| CI/CD | GitHub Actions | Automated deployment |

### Architectural Decision

The initial implementation will use a **Modular Monolithic Architecture** instead of microservices.

All backend modules will run inside one FastAPI application.

This reduces deployment complexity, infrastructure requirements and communication overhead.

---

## 3. High-Level System Architecture

```mermaid
flowchart TB

    subgraph CLIENT["CLIENT LAYER"]
        STUDENTS["600–700 Students"]
        ADMIN["Event Admin"]
        PWA["React Progressive Web App"]
        CACHE["IndexedDB / Local Cache"]
        TIMER["Client-Side Countdown"]
    end

    subgraph AZURE["MICROSOFT AZURE"]
        
        SWA["Azure Static Web Apps - Free"]

        subgraph COMPUTE["AZURE CONTAINER APPS - CONSUMPTION"]
            API["FastAPI Backend"]

            subgraph MODULES["MODULAR APPLICATION"]
                AUTH["Authentication"]
                QUIZ["Quiz Manager"]
                ROOM["Room Manager"]
                ANSWER["Answer Validation"]
                SCORE["Scoring Engine"]
                WS["WebSocket Manager"]
                LEADER["Leaderboard Generator"]
            end

            STATE["In-Memory Room and Score State"]
        end

        DB[("Azure SQL Database - Free Tier")]
    end

    GH["GitHub Actions CI/CD"]

    STUDENTS --> PWA
    ADMIN --> PWA

    PWA --> SWA
    PWA <-->|"HTTPS / WSS directly"| API

    API --> AUTH
    API --> QUIZ
    API --> ROOM
    API --> WS

    QUIZ --> TIMER
    QUIZ --> CACHE

    WS --> ANSWER
    ANSWER --> SCORE

    SCORE --> DB
    SCORE --> STATE

    ROOM --> STATE
    QUIZ --> DB

    STATE --> LEADER
    LEADER --> WS

    GH -->|"Deploy frontend"| SWA
    GH -->|"Deploy container"| COMPUTE
```

**Important:** Azure Static Web Apps serves the frontend. The student's browser communicates directly with the FastAPI backend through its HTTPS endpoint and secure WebSocket connection (`wss://`).

---

## 4. Application Architecture

The FastAPI application contains the following modules.

| Module | Responsibility |
|---|---|
| Authentication | Student and administrator verification |
| Quiz Manager | Quiz creation, scheduling and question delivery |
| Room Manager | Room creation, six-character codes and participant management |
| Answer Validation | Validate answers and submission deadlines |
| Scoring Engine | Calculate and maintain student scores |
| WebSocket Manager | Manage active student connections |
| Leaderboard Generator | Calculate rankings and produce snapshots |

### Backend Design

```mermaid
flowchart TB

    CLIENT["React Frontend"]
    API["FastAPI Application"]

    CLIENT --> API

    API --> AUTH["Authentication"]
    API --> QUIZ["Quiz Manager"]
    API --> ROOM["Room Manager"]
    API --> WS["WebSocket Manager"]

    QUIZ --> DB[("Azure SQL")]
    ROOM --> STATE["In-Memory State"]
    WS --> STATE

    WS --> ANSWER["Answer Handler"]
    ANSWER --> VALID["Answer Validation"]
    VALID --> SCORE["Scoring Engine"]

    SCORE --> DB
    SCORE --> STATE

    STATE --> LEADER["Leaderboard Generator"]
    LEADER --> WS
```

---

## 5. Real-Time Communication Architecture

The platform will use one persistent WebSocket connection per student during an active quiz.

The same connection will handle:

- Question notifications.
- Answer submissions.
- Submission acknowledgements.
- Leaderboard snapshots.
- Quiz status updates.
- Final results.

This avoids repeatedly establishing connections and polling the backend.

### Communication Workflow

```mermaid
sequenceDiagram

    participant S as Student PWA
    participant B as FastAPI Backend
    participant M as In-Memory State
    participant DB as Azure SQL

    S->>B: Join quiz using room code
    B->>DB: Validate student and room
    DB-->>B: Validation result
    B-->>S: Quiz ready

    S->>B: Establish WebSocket connection
    B->>M: Register student connection

    B-->>S: Send active question
    Note over S: Local countdown starts

    S->>B: Submit answer through WebSocket

    B->>B: Validate answer and deadline
    B->>DB: Persist answer and score
    DB-->>B: Commit successful

    B->>M: Update active score
    B-->>S: Submission acknowledgement

    loop Every 10 seconds
        M->>B: Current scores
        B->>B: Generate leaderboard snapshot
        B-->>S: Broadcast top 20 leaderboard
    end

    B-->>S: Final quiz results
```

### Communication Optimization

| Operation | Strategy |
|---|---|
| Student joining | One initial HTTP request |
| Quiz questions | Push through WebSocket |
| Countdown | Browser-side timer |
| Answer submission | WebSocket message |
| Score acknowledgement | Small response message |
| Leaderboard | Periodic snapshots |
| Final results | One final event |
| Reconnection | Restore current quiz state |

---

## 6. Snapshot-Based Leaderboard

Instead of broadcasting an update whenever an individual student submits an answer, the platform will periodically generate a shared leaderboard snapshot.

### Proposed Update Strategy

| Event | Update frequency |
|---|---|
| Active question | Every 10 seconds |
| Question completion | Immediate snapshot |
| Quiz completion | Final snapshot |

### Snapshot Workflow

```mermaid
flowchart TD

    A["Student Submits Answer"]
    B["Backend Validates Answer"]
    C["Update Student Score"]
    D["Persist Score in Database"]
    E["Update In-Memory Score State"]
    F["Snapshot Trigger"]
    G["Sort Scores and Calculate Ranks"]
    H["Generate Top 20 Snapshot"]
    I["Broadcast to Connected Students"]
    J["Update Student Interface"]

    A --> B
    B --> C
    C --> D
    D --> E
    E --> F

    F --> G
    G --> H
    H --> I
    I --> J

    T["10-Second Interval / Question Closed"]
    T --> F
```

### Leaderboard Optimization

- Calculate ranking once per snapshot.
- Send the top 20 students to all connected participants.
- Send each student's own score and rank through their submission acknowledgement.
- Provide an on-demand detailed ranking view when necessary.
- Avoid continuous leaderboard polling.

A snapshot is calculated once but delivered to multiple connected clients.

---

## 7. Data Storage Architecture

The system uses two types of storage.

### A. Persistent Storage – Azure SQL Database

Stores important records permanently.

| Table | Purpose |
|---|---|
| Students | Student information |
| Admins | Administrator accounts |
| Quizzes | Quiz configuration |
| Questions | Question data and answer keys |
| QuizRooms | Room information |
| Participants | Student participation records |
| Answers | Submitted answers |
| Results | Final scores and rankings |

### B. Temporary Storage – Python In-Memory State

Stores information required during active quiz execution.

Examples:

- Active WebSocket connections.
- Active room information.
- Current question state.
- Submission status.
- Temporary leaderboard scores.
- Connection metadata.

**Important:** In-memory storage is temporary and can be lost if the container restarts. Azure SQL remains the source of truth for submitted answers and results.

A single backend replica will be used initially to avoid requiring distributed state synchronization.

---

## 8. Cost-Optimized Azure Infrastructure

The project will prioritize Azure free offers and avoid unnecessary paid infrastructure.

| Azure Component | Selected Service | Cost Strategy |
|---|---|---|
| Frontend | Azure Static Web Apps Free | Use free plan |
| Backend | Azure Container Apps Consumption | Stay within monthly free grants |
| Database | Azure SQL Database Free Tier | Use free limits and auto-pause |
| Real-time | FastAPI WebSockets | No separate SignalR service |
| Cache | Python in-memory state | Avoid managed Redis initially |
| CI/CD | GitHub Actions | Stay within applicable free quotas |
| Container Registry | Public GitHub Container Registry | Avoid a paid Azure registry tier |

### Services Deliberately Avoided

| Service | Reason |
|---|---|
| Azure SignalR | Native WebSockets are sufficient initially |
| Azure Managed Redis | Not required with one backend replica |
| Azure Kubernetes Service | Unnecessary complexity |
| Azure Virtual Machines | Avoid permanently running compute |
| Azure API Management | FastAPI can expose required APIs |
| Azure Application Gateway | Not required initially |
| Azure Blob Storage | Initial application does not require uploaded files |

### Free-Tier Considerations

**Azure Container Apps Consumption:**
- 180,000 vCPU-seconds per subscription per month.
- 360,000 GiB-seconds per subscription per month.
- 2 million HTTP requests per subscription per month.

**Azure SQL Database Free Tier:**
- 100,000 vCore-seconds per database per month.
- 32 GB data storage.
- 32 GB backup storage.
- Up to 10 eligible free databases per subscription.

**Azure Static Web Apps Free:**
- 100 GB included monthly bandwidth.
- Free-plan application and storage quotas apply.

These allowances are subject to Microsoft's current offer, subscription eligibility and usage conditions.

Sources:
- [Azure Container Apps Billing](https://learn.microsoft.com/azure/container-apps/billing)
- [Azure SQL Database Free Tier](https://learn.microsoft.com/azure/azure-sql/database/free-offer)
- [Azure Static Web Apps Quotas](https://learn.microsoft.com/azure/static-web-apps/quotas)
- [Azure for Students](https://azure.microsoft.com/en-in/pricing/offers/ms-azr-0170p/)

**Cost Warning:** Free allowances are not unlimited. Exceeding them can produce charges. Configure SQL to auto-pause when its free limit is reached, monitor Container Apps consumption, and verify the selected service plans before deployment.

---

## 9. Scalability and Performance Strategy

### Initial Deployment Configuration

| Configuration | Starting Value |
|---|---|
| Concurrent participants | 600–700 |
| Backend application | One FastAPI container |
| CPU | 1 vCPU baseline |
| Memory | 2 GiB baseline |
| Backend replicas | 1 during event |
| WebSocket connections | One per student |
| WebSocket workers | One initially |
| Leaderboard interval | 10 seconds |
| Leaderboard records broadcast | Top 20 |

These are starting configuration values, not proven capacity guarantees.

### Future Scaling Strategy

```mermaid
flowchart TD

    A["Initial Single Backend"]
    B["Load Testing"]
    C{"700 Concurrent Users Stable?"}

    D["Keep Single Replica"]
    E["Optimize CPU and Memory"]
    F["Introduce Shared State"]
    G["Introduce Redis or Equivalent"]
    H["Add Backend Replicas"]
    I["Distributed WebSocket Messaging"]

    A --> B
    B --> C

    C -->|Yes| D
    C -->|No| E
    E --> F
    F --> G
    G --> H
    H --> I
```

If additional backend replicas become necessary, in-memory room state can no longer be the only shared state mechanism. A distributed state and messaging solution will be required.

Additional replicas may also increase infrastructure costs.

---

## 10. Security and Reliability

### Security

- Use HTTPS and WSS for communication.
- Hash passwords instead of storing plain-text passwords.
- Protect administrator endpoints with role-based authorization.
- Never send correct answers to the student frontend before the question closes.
- Validate all answers on the backend.
- Apply server-side submission deadlines.
- Validate room codes and participant identities.
- Keep database credentials in Azure-managed application secrets.
- Apply rate limiting to login and room-joining endpoints.

### Reliable Answer Submission

Every answer submission should contain a unique submission ID.

A database uniqueness constraint should prevent duplicate submissions for the same student and question.

The backend should acknowledge successful submission only after the database transaction commits.

This makes network retries safer and prevents students from receiving duplicate marks.

### Reconnection

If a student loses internet connectivity:

1. Preserve the last received quiz state locally.
2. Attempt WebSocket reconnection.
3. Authenticate the existing participant session.
4. Fetch the latest authoritative question and submission status.
5. Retry a pending answer using its original unique submission ID.
6. Resume the quiz where permitted by the event rules.

The server remains authoritative for the deadline and submission status.

---

## 11. Performance Testing

Before the actual college event, the platform should be tested with simulated users.

### Testing Targets

| Test | Target |
|---|---|
| Normal concurrent users | 700 |
| Stress testing | 1,000 simulated users |
| Simultaneous joining | Controlled ramp-up |
| Answer submissions | Up to 700 near-simultaneous submissions |
| WebSocket stability | 700 active connections |
| Leaderboard generation | One calculation per snapshot |
| Duplicate submission handling | No duplicate scoring |
| Network interruption | Successful reconnection |
| Backend restart | Recover persistent quiz data |

### Performance Metrics

Monitor:

- CPU consumption.
- Memory usage.
- Database query latency.
- WebSocket disconnections.
- Answer acknowledgement latency.
- Leaderboard generation time.
- Network bandwidth.
- HTTP error rate.

Use tools such as Locust or k6 to simulate concurrent participants and WebSocket connections.

A capacity target should only be considered achieved after load testing confirms it.

---

## 12. Repository Structure

```text
college-quiz-platform/
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── hooks/
│   │   └── App.jsx
│   ├── package.json
│   └── vite.config.js
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── websocket/
│   │   ├── room_manager/
│   │   ├── scoring/
│   │   └── main.py
│   │
│   ├── requirements.txt
│   └── Dockerfile
│
├── database/
│   ├── schema.sql
│   └── migrations/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── load/
│
├── infrastructure/
│   ├── azure/
│   └── deployment/
│
├── .github/
│   └── workflows/
│
├── architecture.md
└── README.md
```

---

## 13. Implementation Roadmap

| Phase | Work |
|---|---|
| Phase 1 | Develop React frontend and FastAPI backend |
| Phase 2 | Implement authentication and room management |
| Phase 3 | Implement quiz management and answer validation |
| Phase 4 | Integrate WebSockets and real-time communication |
| Phase 5 | Implement scoring and snapshot-based leaderboard |
| Phase 6 | Integrate Azure SQL Database |
| Phase 7 | Dockerize and deploy to Azure |
| Phase 8 | Implement reconnection and error handling |
| Phase 9 | Conduct 700–1,000 user load tests |
| Phase 10 | Deploy and operate the college event |

---

## 14. Final Architectural Decisions

The initial project will follow these decisions:

1. Modular monolithic backend instead of microservices.
2. Single FastAPI deployment initially.
3. One persistent WebSocket connection per student.
4. Browser-side timer with server-side deadline validation.
5. Snapshot-based leaderboard instead of continuous polling.
6. Top 20 leaderboard distribution.
7. Azure SQL as the permanent source of truth.
8. In-memory state for active quiz operations.
9. No Redis or SignalR in the initial deployment.
10. Azure free allowances as the primary hosting strategy.

### Final Objective

Build a lightweight, secure and scalable cloud-based college quiz platform that can support approximately 600–700 simultaneous students while minimizing unnecessary network communication and targeting zero infrastructure expenditure.

**Architecture Status:** Initial design – subject to implementation, Azure quota verification and load testing.
