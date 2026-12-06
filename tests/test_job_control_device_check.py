import logging
from unittest.mock import Mock, call

import pytest

from src.client.exceptions import YNXTransportError
from src.client.services.alarm_control import GetAlarmErrorResponse
from src.client.services.io import GetIOStatusResponse
from src.client.services.job_control import JobStartResponse, WaitForJobEndResponse
from src.client.services.mode_get import GetModeResponse, ModeType
from src.client.services.servo_power_control import (
    PowerOffServosResponse,
    PowerOnServosResponse,
)
from src.client.types.common import StatusCode
from src.test_service import job_control_check as script

SUCCESS = StatusCode(1, "STATUS_SUCCESS")
FAILURE = StatusCode(2, "STATUS_UNKNOWN_ERROR")
NOT_BUSY = StatusCode(9, "STATUS_JOB_NOT_BUSY")


@pytest.fixture
def device(monkeypatch, caplog):
    client = Mock()
    client.mode.get_mode.return_value = GetModeResponse(SUCCESS, 10, ModeType.TEACH, 1)
    client.alarms.get_alarm_error.return_value = GetAlarmErrorResponse(SUCCESS, 11, [], [])
    client.io.get_io_status.return_value = GetIOStatusResponse(SUCCESS, 12, [1])
    client.servo.power_on_servos.return_value = PowerOnServosResponse(SUCCESS, 13)
    client.jobs.start_job.return_value = JobStartResponse(SUCCESS, 14)
    client.jobs.wait_for_job_end.return_value = WaitForJobEndResponse(SUCCESS, 15)
    client.servo.power_off_servos.return_value = PowerOffServosResponse(SUCCESS, 16)
    monkeypatch.setattr(script, "JOB_NAME", "test-job")
    monkeypatch.setattr(script, "TASK_NO", 7)
    monkeypatch.setattr(script, "LINE_NO", 12)
    monkeypatch.setattr(script, "RCSClient", Mock(return_value=client))
    monkeypatch.setattr(script, "setup_logging", Mock())
    monkeypatch.setattr(script.time, "sleep", Mock())
    caplog.set_level(logging.INFO)
    return client


def transport_error():
    return YNXTransportError(
        "通信失敗", api_name="test", grpc_status_name="DEADLINE_EXCEEDED",
        grpc_status_code=4, details=None,
    )


@pytest.mark.parametrize("completion", [SUCCESS, NOT_BUSY])
def test_complete_sequence(device, completion):
    device.jobs.wait_for_job_end.return_value = WaitForJobEndResponse(completion, 15)
    events = Mock()
    events.attach_mock(device, "client")
    events.attach_mock(script.time.sleep, "sleep")
    assert script.main() == 0
    assert events.mock_calls == [
        call.client.mode.get_mode(timeout=5),
        call.client.alarms.get_alarm_error(timeout=5),
        call.client.io.get_io_status([80053], timeout=5),
        call.client.servo.power_on_servos(timeout=5),
        call.client.jobs.start_job("test-job", line_no=12, timeout=5),
        call.sleep(0.3),
        call.client.jobs.wait_for_job_end(7, wait_time=-1, timeout=None),
        call.sleep(3),
        call.client.servo.power_off_servos(timeout=5),
        call.client.close(),
    ]


@pytest.mark.parametrize(("name", "value"), [
    ("JOB_NAME", None), ("JOB_NAME", ""), ("JOB_NAME", "  "), ("JOB_NAME", 1),
    ("TASK_NO", None), ("TASK_NO", True), ("TASK_NO", 2**31),
    ("LINE_NO", None), ("LINE_NO", 1.0), ("LINE_NO", -(2**31) - 1),
])
def test_bad_configuration_stops_before_connect(device, monkeypatch, caplog, name, value):
    monkeypatch.setattr(script, name, value)
    assert script.main() != 0
    script.RCSClient.assert_not_called()
    assert name in caplog.text
    device.servo.power_on_servos.assert_not_called()


@pytest.mark.parametrize(("method", "field", "value"), [
    ("mode.get_mode", "status", FAILURE),
    ("mode.get_mode", "status", StatusCode(True, "invalid")),
    ("mode.get_mode", "remote", 0),
    ("mode.get_mode", "remote", True),
    ("alarms.get_alarm_error", "status", FAILURE),
    ("alarms.get_alarm_error", "errors", ["error"]),
    ("alarms.get_alarm_error", "alarms", ["alarm"]),
    ("alarms.get_alarm_error", "errors", None),
    ("io.get_io_status", "status", FAILURE),
    ("io.get_io_status", "values", []),
    ("io.get_io_status", "values", [1, 1]),
    ("io.get_io_status", "values", [True]),
    ("io.get_io_status", "values", [0]),
    ("servo.power_on_servos", "status", FAILURE),
])
def test_guards_and_on_failure_stop(device, method, field, value):
    target = device
    for part in method.split("."):
        target = getattr(target, part)
    target.return_value = target.return_value._replace(**{field: value})
    assert script.main() != 0
    if not method.startswith("servo."):
        device.servo.power_on_servos.assert_not_called()
    device.jobs.start_job.assert_not_called()
    device.jobs.wait_for_job_end.assert_not_called()
    device.servo.power_off_servos.assert_not_called()
    device.close.assert_called_once_with()


@pytest.mark.parametrize("method", [
    "mode.get_mode", "alarms.get_alarm_error", "io.get_io_status",
    "servo.power_on_servos",
])
@pytest.mark.parametrize("failure", [transport_error(), KeyboardInterrupt(), ValueError("unknown")])
def test_guard_exceptions_stop(device, method, failure):
    target = device
    for part in method.split("."):
        target = getattr(target, part)
    target.side_effect = failure
    assert script.main() != 0
    device.jobs.start_job.assert_not_called()
    device.servo.power_off_servos.assert_not_called()
    device.close.assert_called_once_with()


@pytest.mark.parametrize("failure", [FAILURE, transport_error(), KeyboardInterrupt()])
def test_start_failure_never_waits_or_powers_off(device, caplog, failure):
    if isinstance(failure, StatusCode):
        device.jobs.start_job.return_value = JobStartResponse(failure, 14)
    else:
        device.jobs.start_job.side_effect = failure
    assert script.main() != 0
    script.time.sleep.assert_not_called()
    device.jobs.wait_for_job_end.assert_not_called()
    device.servo.power_off_servos.assert_not_called()
    device.close.assert_called_once_with()
    assert "ジョブが継続中かもしれず" in caplog.text
    assert "サーボがON状態の可能性" in caplog.text


def test_start_delay_interruption_never_waits_or_powers_off(device, caplog):
    script.time.sleep.side_effect = KeyboardInterrupt()
    assert script.main() != 0
    script.time.sleep.assert_called_once_with(0.3)
    device.jobs.wait_for_job_end.assert_not_called()
    device.servo.power_off_servos.assert_not_called()
    device.close.assert_called_once_with()
    assert "ジョブが継続中かもしれず" in caplog.text


@pytest.mark.parametrize("failure", [
    FAILURE, StatusCode(6, "STATUS_TIMEOUT"), StatusCode(True, "invalid"),
    transport_error(), KeyboardInterrupt(),
])
def test_wait_failure_never_powers_off(device, caplog, failure):
    if isinstance(failure, StatusCode):
        device.jobs.wait_for_job_end.return_value = WaitForJobEndResponse(failure, 15)
    else:
        device.jobs.wait_for_job_end.side_effect = failure
    assert script.main() != 0
    script.time.sleep.assert_called_once_with(0.3)
    device.servo.power_off_servos.assert_not_called()
    device.close.assert_called_once_with()
    assert "ジョブが継続中かもしれず" in caplog.text


def test_post_completion_interruption_powers_off(device):
    script.time.sleep.side_effect = [None, KeyboardInterrupt()]
    assert script.main() != 0
    device.servo.power_off_servos.assert_called_once_with(timeout=5)
    device.close.assert_called_once_with()


def test_post_completion_sleep_error_still_powers_off(device):
    script.time.sleep.side_effect = [None, RuntimeError("sleep failed")]
    assert script.main() != 0
    device.servo.power_off_servos.assert_called_once_with(timeout=5)
    device.close.assert_called_once_with()


@pytest.mark.parametrize("failure", [FAILURE, transport_error(), KeyboardInterrupt(), RuntimeError()])
def test_off_failure_is_not_retried(device, caplog, failure):
    if isinstance(failure, StatusCode):
        device.servo.power_off_servos.return_value = PowerOffServosResponse(failure, 16)
    else:
        device.servo.power_off_servos.side_effect = failure
    assert script.main() != 0
    device.servo.power_off_servos.assert_called_once_with(timeout=5)
    device.close.assert_called_once_with()
    assert "サーボOFF後の状態を確認できません" in caplog.text


def test_connection_failure(monkeypatch):
    monkeypatch.setattr(script, "JOB_NAME", "test-job")
    monkeypatch.setattr(script, "TASK_NO", 0)
    monkeypatch.setattr(script, "LINE_NO", 0)
    monkeypatch.setattr(script, "setup_logging", Mock())
    monkeypatch.setattr(script, "RCSClient", Mock(side_effect=transport_error()))
    assert script.main() != 0
