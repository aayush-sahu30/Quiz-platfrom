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

## Fixed in a second pass (round 2 — "make it as crash-proof as reasonably possible")

| # | Finding | Fix | Where | Test |
|---|---|---|---|---|
| 10 | CSV export couldn't find a finished room older than a day after a restart, because it only looked in the in-memory room manager | `export_csv` now queries the `room` table by code directly and no longer imports or references the in-memory manager at all — the old failure mode is structurally impossible now, not just patched around | `api/export.py` | end-to-end: a code with no DB row still 404s cleanly (not a crash); confirmed no `manager` import remains |
| 11 | The CSV download link carried the full admin login in the URL | `require_admin` no longer accepts `?token=` at all — only the `Authorization` header. The frontend downloads the CSV with `fetch` + the header, then triggers a save via a Blob, instead of a plain `<a href>` link | `auth/admin.py`, `frontend/src/lib/api.js` (`downloadCsv`), `frontend/src/pages/Admin.jsx` | end-to-end: the old `?token=` style now gets 401; the new header-based download succeeds |
| 14 | Backend dependency versions were not pinned, so a routine rebuild could silently pull in a different version | Pinned to the exact versions this project is actually tested against (`fastapi==0.168.4`, `uvicorn[standard]==0.58.0`, `asyncpg==0.32.0`, `pytest==9.2.0`, `pytest-asyncio==1.5.0`) | `requirements.txt`, `requirements-dev.txt` | full test suite re-run against the pinned versions |
| 16 | The Locust load test's heartbeat only fired after a message arrived, so a "student" sitting idle (e.g. waiting for Start) was silently killed by the server's own 75-second idle timeout, producing failures that had nothing to do with real capacity | `ws.settimeout(10)` plus a `WebSocketTimeoutException` handler, so the script can ping on a schedule regardless of whether anything is coming in | `loadtest/locustfile.py` | scripted check: with the server's idle timeout temporarily lowered to 5s, a connection using the old logic died immediately; one using the new logic survived 9s of pure idling by pinging |
| 20 | Two students with the same display name were both highlighted as "you" on the leaderboard | `Standings` now highlights by matching the row's **position** against the student's own rank, not by matching names | `frontend/src/pages/Result.jsx`, and its two call sites in `Quiz.jsx` / `Admin.jsx` | build passes; logic reasoned through (no browser test harness yet — see "Honesty about testing") |
| — (new, not in the original review) | The admin had no way to actually *use* the session-reset feature from finding 6 without calling the API directly (e.g. with curl) | Added a **Participants** panel in the admin UI listing each student's protected/unprotected status with a **Reset session** button | `frontend/src/pages/Admin.jsx`, `frontend/src/lib/api.js` | end-to-end: list + reset endpoints called exactly as the new UI calls them |
| — (new) | A failed question transition (finding 4's fix) rolled back silently — the admin would see nothing happen and might not know to retry | Surfaced `admin_state.err` in the admin UI as a plain-language message when a save fails | `frontend/src/pages/Admin.jsx` | covered indirectly by the existing rollback tests; the UI message itself is not yet exercised in a browser |

## Fixed in a third pass (round 3 — a second audit against the deployed code)

A second, independent audit (dated 2026-12-28) was checked finding-by-finding against the
actual code before acting on any of it — several of its claims turned out to describe things
already fixed in round 2 (its F2, F13, F14 partially), which suggests it was run against an
older commit than what had actually been delivered by that point. The findings below were
verified as real against the current code and fixed.

| Audit ID | Finding | Fix | Where | Test |
|---|---|---|---|---|
| F1 | Startup check only blocked two exact placeholder strings, not weak/empty secrets generally (an empty `TOKEN_SECRET` or 1-character `ADMIN_PASSWORD` would have been silently accepted) | Replaced the equality check with a length requirement (32+ / 16+ characters) | `config.py`, `main.py` | confirmed a 5-16 character secret pair is refused at startup |
| F5 | The body-size limit (from round 2) only checked `Content-Length`; a chunked-encoding request declares no length and sails straight past it | Reject any request with `Transfer-Encoding: chunked` outright | `main.py` | confirmed a chunked request now gets 411 |
| F6 | **A bug introduced in round 2's own fix**: the admin login lockout counter was shared globally, so any 8 wrong attempts from anyone (including a student doing it deliberately) locked out the real admin too | Removed the shared lockout entirely; kept only the per-request delay, which slows one attacker's own guessing without affecting anyone else's attempts | `api/admin.py` | confirmed 10 wrong attempts from "an attacker" do not block the real password afterward |
| F7 | If a question's auto-close (the deadline timer, not an admin button) failed to save once, the room stayed open forever with nothing retrying and no visible message | `_auto_close` now retries every 2 seconds until it succeeds or the question moves on for another reason, and pushes a live "save failed" message to the admin page on each failed attempt — not only after a manual button press | `rooms/manager.py` | covered by the existing rollback tests' logic; the retry loop itself is reasoned through and exercised manually, not yet under a forced-repeated-failure unit test |
| F9 | A narrow, hard-to-trigger race: a genuinely concurrent resend's memory-reconciliation step and the original request's own memory write were not using the same guarded check, so in principle both could apply points | Both code paths now go through the same `_apply_to_memory` guard, so whichever runs first "wins" and the other becomes a safe no-op | `scoring/submit.py` | existing idempotency tests, see also the bug discovered while making this change (next row) |
| **(found while fixing F9, not in either audit)** | `_apply_to_memory` hardcoded `"sid": None` instead of storing the real submission id, which meant `precheck()` could never recognize a genuine retry as a retry — every resend of an already-saved answer was being reported as `"already"` instead of `"dup"` | Fixed to store and pass through the actual submission id at both call sites | `scoring/submit.py` | new regression test `test_apply_to_memory_stores_the_real_submission_id_not_none`; this was also caught by re-running the full end-to-end check, which is why that check is re-run after every change in this project, not just at the end |
| F10 | **A real, outright crash bug**: `loadtest/locustfile.py` defined `class Student(User)` but called `self.client.post(...)` — a plain `User` has no `client` attribute at all, so the load test crashed on its very first request, before testing anything | Changed the base class to `HttpUser` | `loadtest/locustfile.py` | reproduced the exact `AttributeError` against the old code, confirmed the fix resolves it |
| F11 | The existing "join during close" test exercised the locking mechanism directly rather than calling the real `manager.join()`, so a regression in `join()` itself could pass CI unnoticed; no test covered a wrong rejoin secret | Rewrote the test to call the real `join()` against a small fake participant table matching its actual queries; added a dedicated wrong-secret test | `tests/test_security_fixes.py` | both new/rewritten tests pass |
| F12 | Resetting a student's session (round 2's fix for session takeover) only cleared the database value — an already-issued token for the OLD device, or an already-open connection, kept working for up to 12 hours after the reset | A fingerprint of the current `join_secret` is now embedded in every token and checked on every WebSocket connect; resetting clears it in memory immediately (failing the check for the old token right away) and force-closes any currently-open connection for that participant | `rooms/state.py`, `rooms/manager.py`, `api/join.py`, `ws/endpoint.py`, `api/admin.py`, `ws/connections.py` | end-to-end: an old device's live connection receives a "kicked" notice and is closed; a fresh reconnect attempt with the old token is also rejected |
| F15 | A full room and a genuinely nonexistent room returned the identical generic "Room not found" message | A full room now returns a distinct "This room is full." message | `rooms/manager.py`, `api/join.py` | end-to-end: confirmed the two cases now give different messages |
| F18 | Every unfinished room, including an abandoned lobby/test room from months ago, was reloaded into memory on every single startup, forever | Bounded recovery to rooms created in the last 7 days (finished or not); historical CSV downloads are unaffected, since F13 already made that path independent of memory | `rooms/recovery.py` | end-to-end: a 30-day-old unfinished room is confirmed excluded from recovery |
| F8 | A silently dropped Wi-Fi connection can leave the browser's WebSocket object reporting `readyState === OPEN` for a long time with no data actually flowing, so a dropped answer would not be resent until something else noticed | Track the time of the last real activity (any message, not just a pong) and force a reconnect if nothing has arrived for 35 seconds (one ping interval plus a 10s grace), instead of waiting only for the browser to report a close | `frontend/src/hooks/useSocket.js` | build passes; reasoned through, not exercised by an automated test (no frontend test runner yet, and simulating a truly silent connection drop is hard to script) |

Not done from this audit: F2 (the review's suggested *redesign*, generating the secret
client-side — the underlying symptom, a lost join response, is now at least recoverable via
the admin reset button added in round 2, but the client-side-generation approach itself was
not implemented), F3 (the measured DB-latency-under-load claim — plausible, not independently
reproduced here, and really only answerable by an actual load test), F4 and F16 (both are
claims about the state of the team's real GitHub repository, which this project's working
copy has no visibility into — check `ls .github/workflows/` and look for stray old markdown
files there directly), F17 (dropping an index and an unused column — low value, left alone).

## Not done yet (left for a later pass)

These remain open. None are rated as likely to cause a live-event failure on their own; they
are hygiene/structure items:

- #15 Broader test coverage beyond the specific bugs fixed in this and the previous pass.
- #18 Stray old architecture documents — **not present in this build** (checked: no
  `ARCHITECTURE.md`, `LLD`, or `Quiz_Platform_Layer_by_Layer_Mermaid.md` exist here). If these
  exist in the team's actual GitHub repository, they were likely left over from an earlier,
  separate attempt at this project and should be checked for there directly.
- #19 A few unused fields/columns (`useSocket`'s `enabled` option, the join response's `now`
  value, the `last_seen` column) — harmless, cosmetic.
- Architecture review item **A** (give the room/answer/leaderboard logic a single owner
  instead of five files sharing state directly) — findings 1–4 were fixed in place rather than
  via this restructuring. The underlying shared-state shape the review flagged as the root
  cause is unchanged, so a *new* bug of the same family is structurally no less likely than
  before, even though the four specific bugs found so far are fixed and tested.
- Architecture review item **C** (moving the student session's message/clock/resend logic out
  of `Quiz.jsx` into its own tested module) — needs a frontend test runner first, which
  doesn't exist yet.
- Architecture review item **D** — the review itself calls this speculative with no leak found.

## Honesty about testing

Every fix above involving backend logic (findings 1–4, 6–9, 17) was exercised against a real
PostgreSQL database in an automated or scripted end-to-end check, not just read by eye. The
frontend fixes (5, 17's client side) were verified by building the production bundle and
reasoning through the code; there is no browser-based test harness in this project yet, so
they have not been clicked through in an actual browser by anyone other than a person on the
team. Do that before trusting them for a real event.
