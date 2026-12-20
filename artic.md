##1. System architecture
flowchart LR
    subgraph Users["Users"]
        ST["Student browser<br/>React app, client-side timer"]
        AD["Admin browser<br/>control panel + projector view"]
    end

    subgraph Azure["Azure Container Apps (min 0 / max 1 replica)"]
        subgraph APP["FastAPI app (modular monolith)"]
            STATIC["Static files<br/>React build"]
            REST["REST routes<br/>join, admin login, CSV export"]
            AUTH["Auth module<br/>signed tokens"]
            WS["WebSocket manager<br/>one connection per user"]
            ROOM["Room manager<br/>in-memory live state"]
            SCORE["Answer validation + scoring<br/>first answer is final"]
            LB["Leaderboard builder<br/>runs only when a question closes"]
            REC["Resume handler<br/>sends current question + deadline"]
        end
    end

    DB[("Neon Postgres<br/>source of truth")]
    GH["GitHub Actions"] --> GHCR["ghcr.io public image"] --> APP

    ST -->|"HTTPS: load app, join"| REST
    ST -->|"HTTPS: static files"| STATIC
    ST <-->|"WSS: all quiz traffic"| WS
    AD <-->|"HTTPS + WSS"| WS
    REST --> AUTH
    WS --> AUTH
    WS --> ROOM
    WS --> SCORE
    WS --> REC
    REC --> ROOM
    SCORE -->|"commit before ACK"| DB
    ROOM -->|"state checkpoints"| DB
    REST --> DB
    ROOM -->|"question closed"| LB
    LB -->|"Top-20 snapshot"| WS
