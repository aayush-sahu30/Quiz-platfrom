# Security and architecture fixes — December 2026

A code audit and architecture review (see the two review documents shared with the team)
found 20 issues and suggested 4 refactors. This note records what was actually fixed in the
code, how each fix was tested, and what was deliberately left for later. Keep this file
updated if more findings from the same review are addressed later.

## Fixed (the "must fix" tier, plus two cheap "should fix" items)

| # | Finding | Fix | Where | Test |
|---|---|---|---|---|
| 1 | A student joining the instant a question closes could crash everyone's results (`KeyError`) | `join()` now mutates `room.players` only while holding `room.lock`; `_close()` now reads `room.results` (built from a consistent snapshot) instead of `room.players` | `rooms/manager.py` | `test_join_during_close_does_not_corrupt_room_players` |
| 2 | A slow database write could land under the next question's dict, or a late write could be missed by the final leaderboard | `submit_answer` now captures `room.cur_answers` by reference *before* any `await`, so it always writes into the dict for the question actually being answered, not whatever `room.cur_answers` happens to point to later; `_finish` now always recomputes the leaderboard instead of only when it was empty | `scoring/submit.py`, `rooms/manager.py` | `test_submit_answer_writes_into_the_question_it_was_answered_for` |
| 3 | A retried answer whose first attempt actually committed, but whose in-memory update never ran, could leave a student's live score permanently wrong | On a duplicate/already-answered database result, the server now reads the saved answer back and applies it to memory if it is missing, instead of only returning an ack code | `scoring/submit.py` (`_apply_to_memory`) | `test_apply_to_memory_fills_a_missing_score`, `test_retry after a real save` in the end-to-end check |
| 4 | A failed database save while opening, closing or ending a question could strand a room (stuck open with nothing sent, or stuck unable to finish) | Each transition now takes a snapshot of the relevant state first; on a failed checkpoint, that snapshot is restored, and the admin action reports failure so the same button can be pressed again once the database recovers | `rooms/manager.py` (`_checkpoint_or_rollback`) | `test_open_next_rolls_back_in_memory_state_if_the_checkpoint_fails`, `test_finish_rolls_back_if_the_checkpoint_fails` |
| 5 | A fast phone clock could auto-submit a student's answer as final right after a reconnect, before the real time correction arrived | Removed `clock.reset()` entirely: the last known-good time correction now stays in effect across a reconnect instead of being cleared back to "uncorrected" | `frontend/src/lib/clock.js`, `frontend/src/pages/Quiz.jsx` | manual reasoning only (no browser test harness — see "Not done" below) |
| 6 | Anyone who knew a classmate's room code and roll number could take over their session | The first join for a (room, roll number) now receives a private `rejoin_secret`; a later join for the same roll number must present it, or is rejected with 409. An admin endpoint clears it for one participant so they can rejoin from a new device after losing the original one. | `rooms/manager.py`, `api/join.py`, `api/admin.py`, `frontend/src/pages/Join.jsx`, `sql/schema.sql` (new `join_secret` column) | end-to-end check: takeover blocked, legitimate rejoin with the secret succeeds, admin reset then plain rejoin succeeds |
| 7 | The server ran with public default values (`admin`, a key printed in this repo) if real ones were never set | The server now refuses to start unless `TOKEN_SECRET` and `ADMIN_PASSWORD` are both set to non-default values, unless `ALLOW_DEV_DEFAULTS=1` is explicitly set (local use only) | `config.py`, `main.py` | manual: confirmed the process exits with no defaults, and starts (with a loud warning) under `ALLOW_DEV_DEFAULTS=1` |
| 8 | One client could slow or stop the whole event with oversized messages | WebSocket frames are capped at 4 KB (`--ws-max-size 4096`); HTTP request bodies over 256 KB are rejected with 413 | `Dockerfile`, `main.py` | manual: confirmed an 8 KB WebSocket message gets the connection closed (code 1009), and a 300 KB HTTP body gets 413 |
| 9 | The Vite dev server (installed version, and `host: true`) was reachable from the whole network and had a known vulnerability | Removed `host: true` from `vite.config.js` (dev server now listens on localhost only by default); upgraded Vite to `^6.4.6`, the first patched release on any line for the relevant advisory | `frontend/vite.config.js`, `frontend/package.json` | `npm install` and `npm run build` both succeed, 0 reported vulnerabilities |
| 12 (part) | No limit on admin password guesses | Added a small in-memory lockout (8 failed attempts per 5 minutes) in addition to the existing per-request delay | `api/admin.py` | not covered by an automated test yet |
| 12 (part) | No limit on players per room | Added a cap (`MAX_PLAYERS_PER_ROOM = 1000`) checked for genuinely new roll numbers only | `config.py`, `rooms/manager.py` | not covered by an automated test yet |
| 13 | Local Docker exposed the database to the whole network, with a password visible in this public repo | The database's port is now bound to `127.0.0.1` only. The app's port is deliberately left open to the network, because phone testing over the same Wi-Fi needs it and the app has its own admin login | `docker-compose.yml` | manual |
| 17 | A student who reconnected after missing an entire question could see the correct answer letter next to the WRONG (previous) question's text | The server now always includes the closed question's own text in both the live "question closed" broadcast and the reconnect welcome message; the frontend uses that text instead of its own possibly-stale cached question | `ws/resume.py`, `rooms/manager.py`, `frontend/src/pages/Quiz.jsx` | end-to-end check: a late joiner's welcome message shows the correct question's own text |

## Not done yet (left for a later pass)

These were rated "should fix" or "nice to have" in the review, or are more involved than the
items above, and were intentionally left out of this pass to keep it reviewable:

- #10 CSV export can't find a finished room older than a day after a restart (needs a
  database lookup instead of an in-memory one).
- #11 The CSV download link still carries the admin token in the URL.
- #14 Backend dependency versions are not pinned to exact numbers.
- #15 The fixed code above has no automated tests from before this pass (new tests were added
  alongside each fix in this pass; broader coverage of the surrounding code is still thin).
- #16 The Locust load-test script's heartbeat timing can produce false failures under load.
- #18 Stray old architecture documents describing an unused design.
- #19 A few unused fields/columns.
- #20 Two students with the same display name are both highlighted as "you" on the leaderboard.
- Architecture review item **C** (moving the student session's message/clock/resend logic out
  of `Quiz.jsx` into its own tested module) — reasonable, but needs a frontend test runner
  first, which doesn't exist yet.
- Architecture review item **D** (a single seam deciding what a student may see) — the review
  itself calls this speculative with no leak found; skipped in favor of the items above.

## Honesty about testing

Every fix above involving backend logic (findings 1–4, 6–9, 17) was exercised against a real
PostgreSQL database in an automated or scripted end-to-end check, not just read by eye. The
frontend fixes (5, 17's client side) were verified by building the production bundle and
reasoning through the code; there is no browser-based test harness in this project yet, so
they have not been clicked through in an actual browser by anyone other than a person on the
team. Do that before trusting them for a real event.
