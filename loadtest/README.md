# Load testing

Goal: find out whether ONE replica handles 700 students. Do not claim a target is met without a run.

```bash
pip install locust websocket-client
ROOM_CODE=ABC234 locust -f loadtest/locustfile.py --host http://localhost:8000
```

1. Open `/admin`, create a room, copy its code into `ROOM_CODE`.
2. Start Locust (http://localhost:8089) with 100 users, spawn rate 20 per second.
3. When the users are connected, press **Start quiz** in the admin page, then **Next question** after each close.
4. Record: answer_ack p95 and failures, ws_connect failures, CPU and memory (Azure metrics or `docker stats`).
5. Repeat with a NEW room at 300, 500, 700 and 1000 users.

Targets to check (not guaranteed): p95 answer_ack under 500 ms, zero lost answers, errors under 1 percent.

Also test: kill the app mid-question and restart it (clients should reconnect and resume), and test from the venue Wi-Fi.
Load tests use your free monthly compute and database allowance, so keep each run short and run them early in the month.
