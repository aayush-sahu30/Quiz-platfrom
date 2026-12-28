"""Settings read from environment variables (see .env.example).

TOKEN_SECRET and ADMIN_PASSWORD intentionally have NO safe default: this file's own defaults
used to be "dev-only-change-me" and "admin", visible to anyone who reads this public repo. If
the real deployment ever forgot to set them, it would have quietly run wide open. main.py
checks IS_DEV_DEFAULTS_OK below and refuses to start in that case unless explicitly allowed
(for local development only, via ALLOW_DEV_DEFAULTS=1).
"""
import os

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://quiz:quiz@localhost:5432/quiz")
_DEV_TOKEN_SECRET = "dev-only-change-me"
_DEV_ADMIN_PASSWORD = "admin"
TOKEN_SECRET = os.environ.get("TOKEN_SECRET", _DEV_TOKEN_SECRET)
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", _DEV_ADMIN_PASSWORD)
ALLOW_DEV_DEFAULTS = os.environ.get("ALLOW_DEV_DEFAULTS") == "1"
USING_DEV_DEFAULTS = TOKEN_SECRET == _DEV_TOKEN_SECRET or ADMIN_PASSWORD == _DEV_ADMIN_PASSWORD

STUDENT_TOKEN_TTL = 12 * 3600   # seconds
ADMIN_TOKEN_TTL = 12 * 3600

GRACE_MS = 1500          # answers are accepted until deadline + grace (network delay)
IDLE_TIMEOUT_SEC = 75    # drop a socket that sent nothing (client pings every 25 s)
POOL_MIN = 2             # starting values: tune after load testing
POOL_MAX = 8
TOP_N = 20

# Our largest legitimate messages are a quiz-creation POST (up to 100 questions) and a
# leaderboard broadcast; both stay well under these. Anything bigger is treated as abuse,
# not a real request, so one person cannot slow or stop the event for everyone with
# oversized payloads. The WebSocket side of this is enforced by uvicorn's --ws-max-size flag
# (see the Dockerfile and README run commands), not by this constant.
MAX_HTTP_BODY_BYTES = 256 * 1024   # 256 KB
MAX_PLAYERS_PER_ROOM = 1000         # headroom above the 700-student target; blocks a script
                                    # from filling a room with thousands of fake players
