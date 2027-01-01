"""Runs a background job again and again until the service stops."""
import asyncio
import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

_MAX_FAILURE_DELAY_SECONDS = 10
_STOP_TIMEOUT_SECONDS = 7


class PeriodicJob:
    """Waits `delay` seconds between the end of one run and the start of the next one. A failed run
    is logged and never ends the loop."""

    def __init__(self, name: str, run: Callable[[], Awaitable[None]], delay: float) -> None:
        self._name = name
        self._run = run
        self._delay = delay
        self._stopping = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop(), name=self._name)

    async def stop(self) -> None:
        """Let the current run finish, but not for too long."""
        self._stopping.set()
        if self._task is None:
            return
        await asyncio.wait([self._task], timeout=_STOP_TIMEOUT_SECONDS)
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)

    async def _loop(self) -> None:
        failures = 0
        while not self._stopping.is_set():
            delay = self._delay
            try:
                await self._run()
                failures = 0
            except Exception as exc:
                failures += 1
                if failures == 1:
                    logger.exception("Job %s failed", self._name)
                else:
                    logger.warning("Job %s failed %d times in a row: %r", self._name, failures, exc)
                # Slower while the database is down, but soon back when it returns.
                slower = self._delay * 2 ** min(failures, 10)
                delay = max(self._delay, min(slower, _MAX_FAILURE_DELAY_SECONDS))
            try:
                async with asyncio.timeout(delay):
                    await self._stopping.wait()
            except TimeoutError:
                pass
