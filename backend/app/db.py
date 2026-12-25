"""Database pool (asyncpg) and schema bootstrap."""
import json
from pathlib import Path

import asyncpg

from . import config

pool: asyncpg.Pool | None = None


async def _init_connection(conn):
    # Return JSONB columns as Python lists/dicts instead of strings.
    await conn.set_type_codec(
        "jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog"
    )


async def init_pool():
    global pool
    pool = await asyncpg.create_pool(
        config.DATABASE_URL,
        min_size=config.POOL_MIN,
        max_size=config.POOL_MAX,
        statement_cache_size=0,  # required for Neon's pooled (pgbouncer) endpoint
        command_timeout=15,
        init=_init_connection,
    )
    schema = (Path(__file__).parent / "sql" / "schema.sql").read_text()
    async with pool.acquire() as conn:
        await conn.execute(schema)


async def close_pool():
    if pool is not None:
        await pool.close()
