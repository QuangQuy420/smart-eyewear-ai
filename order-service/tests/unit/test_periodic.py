import asyncio

from app.jobs import periodic
from app.jobs.periodic import PeriodicJob


async def test_a_failing_run_does_not_end_the_loop():
    runs = 0
    enough = asyncio.Event()

    async def run():
        nonlocal runs
        runs += 1
        if runs == 3:
            enough.set()
        raise RuntimeError("database down")

    job = PeriodicJob("test", run, delay=0.001)
    job.start()
    await asyncio.wait_for(enough.wait(), 2)
    await job.stop()

    assert runs >= 3


async def test_stop_lets_the_current_run_finish():
    started = asyncio.Event()
    finished = []

    async def run():
        started.set()
        await asyncio.sleep(0.05)
        finished.append(True)

    job = PeriodicJob("test", run, delay=60)
    job.start()
    await started.wait()
    await job.stop()

    assert finished == [True]


async def test_stop_cancels_a_run_that_hangs(monkeypatch):
    monkeypatch.setattr(periodic, "_STOP_TIMEOUT_SECONDS", 0.05)
    started = asyncio.Event()

    async def run():
        started.set()
        await asyncio.sleep(60)

    job = PeriodicJob("test", run, delay=60)
    job.start()
    await started.wait()

    await asyncio.wait_for(job.stop(), 1)
