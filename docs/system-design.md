# System design (summary)

Full document: "Real-Time College Quiz Platform: System Design (Version 1)" (Claude Docs).

- One FastAPI app (one replica, one worker) serves the React build, REST routes and one WebSocket per user.
- Live room state is in memory. Every answer is committed to Postgres before it is acknowledged; the room state is checkpointed so a restart can resume.
- A student has one answer per question (`UNIQUE(participant_id, question_id)`); retries use the same `submission_id`.
- Scores and the Top-20 are produced only when a question closes. Acknowledgements never reveal correctness.
- On reconnect the `hi` message restores the current question, deadline and locked answer. The timer is recomputed from the server deadline.

WebSocket messages: see `backend/app/ws/messages.py`.
