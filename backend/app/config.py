"""Settings read from environment variables (see .env.example).

TOKEN_SECRET and ADMIN_PASSWORD intentionally have NO default value at all. An earlier
version of this check only blocked the two exact, well-known placeholder strings
("dev-only-change-me" and "admin") — which meant an empty TOKEN_SECRET, or a one-character
ADMIN_PASSWORD, would have been accepted as "fine", since neither equals the specific
placeholder text. main.py checks SECRETS_ARE_WEAK below and refuses to start unless both
secrets are present AND long enough, or ALLOW_DEV_DEFAULTS=1 is explicitly set (local
development only).
"""
import os

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://quiz:quiz@localhost:5432/quiz")
TOKEN_SECRET = os.environ.get("TOKEN_SECRET", "")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
ALLOW_DEV_DEFAULTS = os.environ.get("ALLOW_DEV_DEFAULTS") == "1"

MIN_TOKEN_SECRET_LEN = 32
MIN_ADMIN_PASSWORD_LEN = 16
SECRETS_ARE_WEAK = (
    len(TOKEN_SECRET) < MIN_TOKEN_SECRET_LEN or len(ADMIN_PASSWORD) < MIN_ADMIN_PASSWORD_LEN
)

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
