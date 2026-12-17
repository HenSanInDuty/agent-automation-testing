import pytest
from config import Settings
from infrastructure.workflows import temporal_worker


class FakeWorker:
    def __init__(self, client, **kwargs) -> None:
        self.client = client
        self.kwargs = kwargs


def build(monkeypatch, **overrides):
    monkeypatch.setattr(temporal_worker, "Worker", FakeWorker)
    return temporal_worker.build_worker(object(), Settings(**overrides)).kwargs


def test_the_default_keeps_two_runs_at_once_in_the_threads_and_the_activity_slots(monkeypatch):
    kwargs = build(monkeypatch)
    assert Settings().temporal_max_concurrent_runs == 2
    assert kwargs["max_concurrent_activities"] == 2
    assert kwargs["activity_executor"]._max_workers == 2


def test_one_setting_sizes_both_the_executor_and_the_activity_slots(monkeypatch):
    kwargs = build(monkeypatch, temporal_max_concurrent_runs=4)
    assert kwargs["max_concurrent_activities"] == 4
    assert kwargs["activity_executor"]._max_workers == 4


@pytest.mark.parametrize("value", [0, 11])
def test_the_limit_is_bounded(value):
    with pytest.raises(ValueError):
        Settings(temporal_max_concurrent_runs=value)
