import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

import redis.asyncio as aioredis
import structlog

logger = structlog.get_logger(__name__)


class DistributedLockAcquisitionError(Exception):
    pass


class DistributedLock:
    def __init__(
        self,
        redis_client: aioredis.Redis,
        name: str,
        ttl_seconds: int = 60,
    ) -> None:
        self._redis = redis_client
        self._name = f"lock:{name}"
        self._ttl = ttl_seconds
        self._owner = str(uuid4())

    @property
    def owner(self) -> str:
        return self._owner

    async def acquire(self, timeout_seconds: float = 5.0) -> bool:
        start_time = asyncio.get_event_loop().time()
        while True:
            acquired = await self._redis.set(
                self._name,
                self._owner,
                ex=self._ttl,
                nx=True,
            )
            if acquired:
                logger.debug("distributed_lock_acquired", name=self._name, owner=self._owner)
                return True

            elapsed = asyncio.get_event_loop().time() - start_time
            if elapsed >= timeout_seconds:
                logger.warning("distributed_lock_acquisition_timeout", name=self._name)
                return False
            await asyncio.sleep(0.1)

    async def release(self) -> bool:
        # Lua script for atomic owner validation before release
        script = """
        if redis.call("get", KEYS[1]) == ARGV[1] then
            return redis.call("del", KEYS[1])
        else
            return 0
        end
        """
        result = await self._redis.eval(script, 1, self._name, self._owner)
        released = bool(result)
        if released:
            logger.debug("distributed_lock_released", name=self._name, owner=self._owner)
        else:
            logger.warning("distributed_lock_release_failed_owner_mismatch", name=self._name)
        return released


@asynccontextmanager
async def lock_resource(
    redis_client: aioredis.Redis,
    resource_key: str,
    ttl_seconds: int = 60,
    timeout_seconds: float = 5.0,
) -> AsyncIterator[DistributedLock]:
    lock = DistributedLock(redis_client, resource_key, ttl_seconds=ttl_seconds)
    acquired = await lock.acquire(timeout_seconds=timeout_seconds)
    if not acquired:
        raise DistributedLockAcquisitionError(
            f"Could not acquire lock for resource '{resource_key}' within {timeout_seconds}s"
        )
    try:
        yield lock
    finally:
        await lock.release()
