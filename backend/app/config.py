"""Settings read from environment variables (see .env.example)."""
import os

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://quiz:quiz@localhost:5432/quiz")
TOKEN_SECRET = os.environ.get("TOKEN_SECRET", "dev-only-change-me")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin")

STUDENT_TOKEN_TTL = 12 * 3600   # seconds
ADMIN_TOKEN_TTL = 12 * 3600

GRACE_MS = 1500          # answers are accepted until deadline + grace (network delay)
IDLE_TIMEOUT_SEC = 75    # drop a socket that sent nothing (client pings every 25 s)
POOL_MIN = 2             # starting values: tune after load testing
POOL_MAX = 8
TOP_N = 20
