from types import SimpleNamespace
from typing import get_type_hints
from unittest.mock import Mock, call

import pytest

from src.client import ynx_client
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.job_control import JobControlAPI
from src.client.types.common import StatusCode
from src.gen import job_control_pb2


OK = StatusCode(1, "STATUS_SUCCESS")
NOT_BUSY = StatusCode(9, "STATUS_JOB_NOT_BUSY")
BAD = StatusCode(2, "STATUS_UNKNOWN_ERROR")
SERVICES = ("alarms", "io", "jobs", "mode", "monitor", "motion", "servo",
            "increment", "target", "variables", "system")


@pytest.fixture
def job_client(tmp_path, monkeypatch):
    config = tmp_path / "ynx.yaml"
    config.write_text("rpc_timeout_seconds: 5\nservo:\n  remote_poll_interval_seconds: 1\n",
                      encoding="utf-8")
    low = SimpleNamespace(**{name: Mock() for name in SERVICES}, close=Mock())
    low.jobs.start_job.return_value = SimpleNamespace(status=OK, timestamp=123)
    low.jobs.wait_for_job_end.return_value = SimpleNamespace(status=OK, timestamp=456)
    monkeypatch.setattr(ynx_client, "RCSClient", lambda: low)
    clock = SimpleNamespace(now=0.0, sleeps=[])

    def sleep(seconds):
        clock.sleeps.append(seconds)
        clock.now += seconds

    monkeypatch.setattr(ynx_client.time, "monotonic", lambda: clock.now)
    monkeypatch.setattr(ynx_client.time, "sleep", sleep)
    return ynx_client.YNXClient(config), low, clock


@pytest.mark.parametrize(("elapsed", "expected"), [(0, 0.3), (0.1, 0.2), (0.3, 0), (1, 0)])
def test_delay_from_success_response_and_rpc_order(job_client, elapsed, expected):
    client, low, clock = job_client
    events = []

    def start(*args, **kwargs):
        events.append(("start", clock.now))
        clock.now += 2
        return SimpleNamespace(status=OK, timestamp=123)

    def wait(*args, **kwargs):
        events.append(("wait", clock.now))
        return SimpleNamespace(status=OK, timestamp=456)

    low.jobs.start_job.side_effect = start
    low.jobs.wait_for_job_end.side_effect = wait
    assert client.start_job("sample", line_no=12) == (OK, 123)
    clock.now += elapsed
    assert client.wait_job_end(7) == (OK, 456)
    assert sum(clock.sleeps) == pytest.approx(expected)
    assert events[0] == ("start", 0)
    assert events[1][0] == "wait"
    assert events[1][1] >= 2.3
    low.jobs.start_job.assert_called_once_with("sample", 12, timeout=5)
    low.jobs.wait_for_job_end.assert_called_once_with(7, -1, timeout=None)
    for service in SERVICES:
        if service != "jobs":
            assert not getattr(low, service).mock_calls


def test_wait_without_start_and_explicit_arguments(job_client):
    client, low, clock = job_client
    assert client.wait_job_end(2, wait_time=32767, timeout=1.5) == (OK, 456)
    assert clock.sleeps == []
    low.jobs.start_job.assert_not_called()
    low.jobs.wait_for_job_end.assert_called_once_with(2, 32767, timeout=1.5)


def test_most_recent_success_not_failed_start_sets_deadline(job_client):
    client, low, clock = job_client
    low.jobs.start_job.side_effect = [
        SimpleNamespace(status=OK, timestamp=1),
        SimpleNamespace(status=OK, timestamp=2),
        SimpleNamespace(status=BAD, timestamp=3),
    ]
    client.start_job("first")
    clock.now = 1
    client.start_job("second")
    clock.now = 1.1
    with pytest.raises(ynx_client.YNXError) as error:
        client.start_job("failed")
    assert (error.value.status, error.value.timestamp) == (BAD, 3)
    client.wait_job_end(1)
    assert clock.sleeps == pytest.approx([0.2])


@pytest.mark.parametrize("failure", ["status", "transport", "validation"])
def test_failed_start_without_prior_success_does_not_delay(job_client, failure):
    client, low, clock = job_client
    if failure == "status":
        low.jobs.start_job.return_value = SimpleNamespace(status=BAD, timestamp=3)
        exception = ynx_client.YNXError
    elif failure == "transport":
        low.jobs.start_job.side_effect = YNXTransportError(
            "transport", api_name="test", grpc_status_name=None, grpc_status_code=None, details=None)
        exception = ynx_client.YNXError
    else:
        low.jobs.start_job.side_effect = YNXValidationError("invalid")
        exception = YNXValidationError
    with pytest.raises(exception) as error:
        client.start_job("sample")
    if failure == "status":
        assert (error.value.status, error.value.timestamp) == (BAD, 3)
    if failure == "transport":
        assert isinstance(error.value.__cause__, YNXTransportError)
        assert (error.value.status, error.value.timestamp) == (None, None)
    client.wait_job_end(1)
    assert clock.sleeps == []


@pytest.mark.parametrize("status", [OK, NOT_BUSY])
def test_wait_success_statuses(job_client, status):
    client, low, _ = job_client
    low.jobs.wait_for_job_end.return_value = SimpleNamespace(status=status, timestamp=None)
    assert client.wait_job_end(3) == (status, None)


@pytest.mark.parametrize("failure", ["status", "transport"])
def test_wait_failures(job_client, failure):
    client, low, _ = job_client
    if failure == "status":
        low.jobs.wait_for_job_end.return_value = SimpleNamespace(status=BAD, timestamp=99)
    else:
        low.jobs.wait_for_job_end.side_effect = YNXTransportError(
            "transport", api_name="test", grpc_status_name=None, grpc_status_code=None, details=None)
    with pytest.raises(ynx_client.YNXError) as error:
        client.wait_job_end(1)
    if failure == "status":
        assert (error.value.status, error.value.timestamp) == (BAD, 99)
    else:
        assert isinstance(error.value.__cause__, YNXTransportError)
        assert (error.value.status, error.value.timestamp) == (None, None)
    low.jobs.wait_for_job_end.assert_called_once()


def test_direct_low_level_calls_do_not_affect_delay(job_client):
    client, low, clock = job_client
    client.jobs_service.start_job("direct")
    client.wait_job_end(1)
    assert clock.sleeps == []
    client.start_job("middle")
    client.jobs_service.wait_for_job_end(1)
    assert clock.sleeps == []
    assert low.jobs.wait_for_job_end.call_args_list == [call(1, -1, timeout=None), call(1)]


def test_delay_is_per_client(job_client, monkeypatch):
    client, low, clock = job_client
    monkeypatch.setattr(ynx_client, "_load_config", lambda path: (5, 1, None, {}, None))
    other = ynx_client.YNXClient("unused")
    client.start_job("sample")
    other.wait_job_end(1)
    assert clock.sleeps == []
    client.wait_job_end(1)
    assert clock.sleeps == pytest.approx([0.3])


def test_closed_client_calls_jobs_and_preserves_delay(job_client):
    client, low, clock = job_client
    client.start_job("sample")
    client.close()
    assert client.start_job("again") == (OK, 123)
    assert client.wait_job_end(1) == (OK, 456)
    assert clock.sleeps == pytest.approx([0.3])
    assert low.jobs.start_job.call_args_list == [
        call("sample", 0, timeout=5), call("again", 0, timeout=5)
    ]
    low.jobs.wait_for_job_end.assert_called_once_with(1, -1, timeout=None)


def test_sleep_rechecks_clock_if_sleep_returns_early(job_client, monkeypatch):
    client, _, clock = job_client
    client.start_job("sample")

    def short_sleep(seconds):
        clock.sleeps.append(seconds)
        clock.now += seconds / 2 if len(clock.sleeps) == 1 else seconds

    monkeypatch.setattr(ynx_client.time, "sleep", short_sleep)
    client.wait_job_end(1)
    assert clock.sleeps == pytest.approx([0.3, 0.15])
    assert clock.now >= 0.3


@pytest.mark.parametrize("wait_time", [-1, 0, 32767, -2, 32768, True])
def test_low_level_wait_time_validation_is_preserved(job_client, wait_time):
    client, low, _ = job_client
    api = object.__new__(JobControlAPI)
    api.stub = SimpleNamespace(WaitForJobEnd=Mock(
        return_value=job_control_pb2.WaitForJobEndResponse(status=1)))
    client.jobs_service = api
    if type(wait_time) is int and (wait_time == -1 or 0 <= wait_time <= 32767):
        assert client.wait_job_end(5, wait_time, timeout=2) == (OK, None)
        request = api.stub.WaitForJobEnd.call_args.args[0]
        assert request.wait_time == wait_time
        assert api.stub.WaitForJobEnd.call_args.kwargs == {"timeout": 2}
    else:
        with pytest.raises(YNXValidationError):
            client.wait_job_end(5, wait_time)
        api.stub.WaitForJobEnd.assert_not_called()


@pytest.mark.parametrize(("job_name", "line_no"), [(1, 0), ("sample", True)])
def test_low_level_start_validation_is_preserved(job_client, job_name, line_no):
    client, low, clock = job_client
    api = object.__new__(JobControlAPI)
    api.stub = SimpleNamespace(JobStart=Mock())
    client.jobs_service = api
    with pytest.raises(YNXValidationError):
        client.start_job(job_name, line_no)
    api.stub.JobStart.assert_not_called()
    assert clock.sleeps == []


def test_public_type_annotations():
    expected = tuple[StatusCode, int | None]
    assert get_type_hints(ynx_client.YNXClient.start_job)["return"] == expected
    assert get_type_hints(ynx_client.YNXClient.wait_job_end)["return"] == expected
