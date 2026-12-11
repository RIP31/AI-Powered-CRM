"""Fixed-window rate limits in Redis, shared by every API worker.

Fixed windows are simple and good enough for brute-force protection: an attacker gets at
most 2x the limit across a window boundary. If Redis is unreachable the request is allowed
and a warning is logged, so an outage of the cache does not lock everybody out.
"""

import hashlib
import logging
import time

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.exceptions import RateLimitedError

logger = logging.getLogger(__name__)


def fingerprint(value: str) -> str:
    """Stable, non-reversible key part, so emails don't sit in Redis in plain text."""
    return hashlib.sha256(value.strip().lower().encode()).hexdigest()[:32]


async def hit(key: str, limit: int, window_seconds: int) -> int | None:
    """Count one request against `key`. Returns seconds until the window resets if the
    limit is exceeded, otherwise None."""
    now = time.time()
    window = int(now // window_seconds)
    redis_key = f"rl:{key}:{window}"
    redis = Redis.from_url(get_settings().redis_url, socket_connect_timeout=1, socket_timeout=1)
    try:
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incr(redis_key)
            pipe.expire(redis_key, window_seconds, nx=True)
            count, _ = await pipe.execute()
    except RedisError:
        logger.warning("rate limit skipped: redis unavailable (%s)", key)
        return None
    finally:
        await redis.aclose()
    if count > limit:
        return max(1, int((window + 1) * window_seconds - now))
    return None


async def enforce(key: str, limit: int, window_seconds: int, message: str) -> None:
    retry_after = await hit(key, limit, window_seconds)
    if retry_after is not None:
        raise RateLimitedError(message, retry_after=retry_after)
