"""Redis connection management and task state caching.

Redis is used for:
- Hot task state cache (key: ``task:{task_id}``, TTL 1 hour)
- Agent session locks (key: ``session:{session_id}``)
- Token usage counters

When Redis is not available, all operations silently degrade to no-ops.
"""

from __future__ import annotations

import json as _json
from functools import lru_cache
from typing import Any, Optional

try:
    import redis.asyncio as aioredis
    _REDIS_AVAILABLE = True
except ImportError:
    _REDIS_AVAILABLE = False

from clinical_import_agent.config import get_settings
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)


@lru_cache(maxsize=1)
def _get_redis_pool():
    """Return a cached connection pool, or None if Redis is unavailable."""
    if not _REDIS_AVAILABLE:
        return None
    try:
        settings = get_settings()
        return aioredis.ConnectionPool.from_url(
            settings.redis_url,
            max_connections=20,
            decode_responses=True,
        )
    except Exception:
        logger.warning("Failed to create Redis connection pool — Redis disabled")
        return None


async def get_redis():
    """Return a Redis client, or None if unavailable."""
    if not _REDIS_AVAILABLE:
        return None
    pool = _get_redis_pool()
    if pool is None:
        return None
    return aioredis.Redis(connection_pool=pool)


# ── Task state helpers ───────────────────────────────────────

_TASK_TTL = 3600  # 1 hour


async def cache_task(task_id: str, data: dict[str, Any]) -> None:
    """Write task state to Redis cache. No-op if Redis unavailable."""
    r = await get_redis()
    if r is None:
        return
    key = f"task:{task_id}"
    safe = _make_serializable(data)
    try:
        await r.set(key, _json.dumps(safe, ensure_ascii=False, default=str), ex=_TASK_TTL)
    except Exception:
        pass


async def get_cached_task(task_id: str) -> Optional[dict[str, Any]]:
    """Read task state from Redis cache. Returns None on miss or if Redis unavailable."""
    r = await get_redis()
    if r is None:
        return None
    try:
        raw = await r.get(f"task:{task_id}")
        if raw is None:
            return None
        return _json.loads(raw)
    except Exception:
        return None


async def delete_cached_task(task_id: str) -> None:
    """Remove a cached task. No-op if Redis unavailable."""
    r = await get_redis()
    if r is None:
        return
    try:
        await r.delete(f"task:{task_id}")
    except Exception:
        pass


# ── Session helpers ──────────────────────────────────────────


async def cache_session(session_id: str, data: dict[str, Any]) -> None:
    """Cache session metadata. No-op if Redis unavailable."""
    r = await get_redis()
    if r is None:
        return
    try:
        key = f"session:{session_id}"
        await r.set(key, _json.dumps(data, ensure_ascii=False, default=str), ex=_TASK_TTL)
    except Exception:
        pass


async def get_cached_session(session_id: str) -> Optional[dict[str, Any]]:
    """Retrieve cached session metadata. Returns None on miss or if Redis unavailable."""
    r = await get_redis()
    if r is None:
        return None
    try:
        raw = await r.get(f"session:{session_id}")
        if raw is None:
            return None
        return _json.loads(raw)
    except Exception:
        return None


# ── helpers ──────────────────────────────────────────────────


def _make_serializable(data: dict[str, Any]) -> dict[str, Any]:
    """Convert values that are not JSON-serializable to strings."""
    safe: dict[str, Any] = {}
    for k, v in data.items():
        if isinstance(v, (str, int, float, bool, list, dict)) or v is None:
            safe[k] = v
        else:
            safe[k] = str(v)
    return safe
