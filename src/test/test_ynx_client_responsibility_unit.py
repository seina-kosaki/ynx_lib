from types import SimpleNamespace
from unittest.mock import Mock, call

import grpc
import pytest

from src.client import rcs_client, ynx_client
from src.client.types.common import StatusCode


OK = StatusCode(1, "STATUS_SUCCESS")
SERVICES = {
    "alarms": "AlarmControlAPI",
    "io": "IOServiceAPI",
    "jobs": "JobControlAPI",
    "mode": "ModeGetAPI",
    "monitor": "RealtimeMonitorAPI",
    "motion": "MotionControlAPI",
    "servo": "ServoPowerControlAPI",
    "increment": "IncrementMoveAPI",
    "target": "TargetControlAPI",
    "variables": "VariableAPI",
    "system": "SystemInfoAPI",
}


def response(**values):
    return SimpleNamespace(status=OK, timestamp=values.pop("timestamp", 123), **values)


@pytest.fixture
def clients(tmp_path, monkeypatch):
    config = tmp_path / "ynx.yaml"
    config.write_text(
        "rpc_timeout_seconds: 5\nservo:\n  remote_poll_interval_seconds: 1\n"
        "  io_conditions: {80053: 1}\n",
        encoding="utf-8",
    )
    channel_factory = Mock(side_effect=lambda *args, **kwargs: Mock(spec=grpc.Channel))
    monkeypatch.setattr(rcs_client.grpc, "insecure_channel", channel_factory)
    monkeypatch.setattr(rcs_client.grpc, "channel_ready_future", Mock())
    factories = {}
    for service, name in SERVICES.items():
        factories[service] = Mock(side_effect=lambda channel: Mock())
        monkeypatch.setattr(rcs_client, name, factories[service])
    factory = Mock(wraps=rcs_client.RCSClient)
    monkeypatch.setattr(ynx_client, "RCSClient", factory)
    return lambda: ynx_client.YNXClient(config), channel_factory, factories, factory


def test_one_connection_and_shared_channel_for_both_responsibilities(clients):
    create, channel_factory, factories, factory = clients
    client = create()
    channel = client._client.channel
    factory.assert_called_once_with()
    channel_factory.assert_called_once()
    for name in SERVICES:
        factories[name].assert_called_once_with(channel)
        assert getattr(client, name + "_service") is getattr(client._client, name)

    client.mode_service.get_mode.return_value = response(remote=1)
    client.alarms_service.get_alarm_error.return_value = response(errors=[], alarms=[])
    client.io_service.get_io_status.return_value = response(values=[1])
    client.servo_service.power_on_servos.return_value = response()
    client.jobs_service.start_job.return_value = response()
    client.jobs_service.wait_for_job_end.return_value = response()
    assert client.servo_on() == (OK, 123)
    assert client.start_job("sample") == (OK, 123)
    assert client.wait_job_end(1) == (OK, 123)
    client.close()
    client.close()
    channel.close.assert_called_once_with()
    client.servo_service.power_off_servos.assert_not_called()
    factory.assert_called_once_with()
    channel_factory.assert_called_once()


def test_replaced_services_are_resolved_at_each_use(clients, monkeypatch):
    create, _, _, _ = clients
    client = create()
    mode, alarms, io, servo, jobs_start, jobs_wait = (Mock() for _ in range(6))
    mode.get_mode.side_effect = lambda **kwargs: (
        setattr(client, "alarms_service", alarms) or response(remote=1)
    )
    alarms.get_alarm_error.side_effect = lambda **kwargs: (
        setattr(client, "io_service", io) or response(errors=[], alarms=[])
    )
    io.get_io_status.side_effect = lambda *args, **kwargs: (
        setattr(client, "servo_service", servo) or response(values=[1])
    )
    servo.power_on_servos.return_value = response()
    servo.power_off_servos.return_value = response(timestamp=456)
    jobs_start.start_job.return_value = response()
    jobs_wait.wait_for_job_end.return_value = response(timestamp=789)
    client.mode_service = mode
    client.jobs_service = jobs_start
    monkeypatch.setattr(ynx_client.time, "monotonic", lambda: 10)
    monkeypatch.setattr(ynx_client.time, "sleep", Mock())

    assert client.servo_on() == (OK, 123)
    assert client.servo_off() == (OK, 456)
    assert client.start_job("sample", 2) == (OK, 123)
    client.jobs_service = jobs_wait
    monkeypatch.setattr(ynx_client.time, "monotonic", lambda: 11)
    assert client.wait_job_end(3, 4, 2.5) == (OK, 789)
    mode.get_mode.assert_called_once_with(timeout=5)
    alarms.get_alarm_error.assert_called_once_with(timeout=5)
    io.get_io_status.assert_called_once_with([80053], timeout=5)
    servo.power_on_servos.assert_called_once_with(timeout=5)
    servo.power_off_servos.assert_called_once_with(timeout=5)
    jobs_start.start_job.assert_called_once_with("sample", 2, timeout=5)
    jobs_wait.wait_for_job_end.assert_called_once_with(3, 4, timeout=2.5)
    assert client.jobs_service is jobs_wait
    client.close()


def test_independent_connections_and_job_deadlines(clients, monkeypatch):
    create, channel_factory, factories, factory = clients
    first, second = create(), create()
    assert first._client.channel is not second._client.channel
    assert factory.call_count == channel_factory.call_count == 2
    for name in SERVICES:
        assert factories[name].call_args_list == [
            call(first._client.channel), call(second._client.channel)
        ]
    first.jobs_service.start_job.return_value = response()
    first.jobs_service.wait_for_job_end.return_value = response()
    second.jobs_service.start_job.return_value = response()
    second.jobs_service.wait_for_job_end.return_value = response()
    clock = [0.0]
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(ynx_client.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(ynx_client.time, "sleep", sleep)
    first.start_job("first")
    clock[0] = 0.1
    second.wait_job_end(1)
    assert sleeps == []
    second.start_job("second")
    first.wait_job_end(1)
    assert sleeps == pytest.approx([0.2])
    second.wait_job_end(1)
    assert sleeps == pytest.approx([0.2, 0.1])
    first.close()
    first._client.channel.close.assert_called_once_with()
    second._client.channel.close.assert_not_called()
    second.close()
    second._client.channel.close.assert_called_once_with()
