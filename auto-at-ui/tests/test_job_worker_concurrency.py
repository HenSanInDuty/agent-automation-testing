import asyncio

import pytest
from config import Settings
from infrastructure.workflows import job_worker
from infrastructure.workflows.run_dispatch import DispatchLane


def loops_started(monkeypatch, **overrides) -> list[str]:
    """Worker ids of the claim loops `run_forever` starts; each loop is the unit of one run."""
    started: list[str] = []

    async def loop(self, worker_id, stop) -> None:
        started.append(worker_id)

    monkeypatch.setattr(DispatchLane, "_loop", loop)
    lane = DispatchLane(Settings(**overrides), session_factory=object())
    asyncio.run(lane.run_forever(asyncio.Event()))
    return started


def test_the_default_keeps_two_runs_at_once(monkeypatch):
    assert Settings().run_dispatch_max_concurrent_runs == 2
    assert len(loops_started(monkeypatch)) == 2


@pytest.mark.parametrize("value", [1, 4, 10])
def test_one_setting_sizes_the_lane(monkeypatch, value):
    started = loops_started(monkeypatch, run_dispatch_max_concurrent_runs=value)
    assert len(started) == value
    assert len(set(started)) == value  # each loop owns its claims under its own worker id


@pytest.mark.parametrize("value", [0, 11])
def test_the_limit_is_bounded(value):
    with pytest.raises(ValueError):
        Settings(run_dispatch_max_concurrent_runs=value)


def test_main_runs_the_lane_the_publisher_and_both_retention_jobs_and_cancels_them(monkeypatch):
    started: list[str] = []
    cancelled: list[str] = []
    stop_seen: list[asyncio.Event] = []

    def forever(name):
        async def run(*args):
            started.append(name)
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.append(name)
                raise

        return run

    class FakeLane:
        def __init__(self, settings, session_factory, clock=None) -> None:
            pass

        async def run_forever(self, stop):
            stop_seen.append(stop)
            await forever("lane")()

    async def scenario():
        main = asyncio.ensure_future(job_worker.main())
        for _ in range(100):
            if len(started) == 4:
                break
            await asyncio.sleep(0.01)
        assert sorted(started) == ["lane", "publisher", "retention", "vision_retention"]
        main.cancel()
        with pytest.raises(asyncio.CancelledError):
            await main

    monkeypatch.setattr(job_worker, "DispatchLane", FakeLane)
    monkeypatch.setattr(job_worker, "create_session_factory", lambda _settings: object())
    monkeypatch.setattr(job_worker, "configure_logging", lambda *_a, **_k: None)
    monkeypatch.setattr(job_worker, "publish_forever", forever("publisher"))
    monkeypatch.setattr(job_worker, "expire_artifacts_forever", forever("retention"))
    monkeypatch.setattr(
        job_worker, "expire_vision_debug_evidence_forever", forever("vision_retention")
    )

    asyncio.run(scenario())

    assert sorted(cancelled) == ["lane", "publisher", "retention", "vision_retention"]
    assert stop_seen[0].is_set()
