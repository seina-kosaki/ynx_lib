import logging
from unittest.mock import Mock, call

import pytest

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.alarm_control import GetAlarmErrorResponse
from src.client.services.io import GetIOStatusResponse
from src.client.services.mode_get import GetModeResponse, ModeType
from src.client.services.servo_power_control import (
    PowerOffServosResponse,
    PowerOnServosResponse,
)
from src.client.types.common import StatusCode
from src.test_service import servo_power_control_check as script

SUCCESS = StatusCode(1, "STATUS_SUCCESS")
FAILURE = StatusCode(2, "STATUS_UNKNOWN_ERROR")
UNKNOWN = StatusCode(99, "UNKNOWN_STATUS_99")
CALLS = [
    call.mode.get_mode(timeout=5),
    call.alarms.get_alarm_error(timeout=5),
    call.io.get_io_status([80053], timeout=5),
    call.servo.power_on_servos(timeout=5),
    call.servo.power_off_servos(timeout=5),
    call.close(),
]


@pytest.fixture
def device(monkeypatch, caplog):
    client = Mock()
    client.mode.get_mode.return_value = GetModeResponse(SUCCESS, 10, ModeType.TEACH, 1)
    client.alarms.get_alarm_error.return_value = GetAlarmErrorResponse(SUCCESS, 11, [], [])
    client.io.get_io_status.return_value = GetIOStatusResponse(SUCCESS, 12, [1])
    client.servo.power_on_servos.return_value = PowerOnServosResponse(SUCCESS, 13)
    client.servo.power_off_servos.return_value = PowerOffServosResponse(SUCCESS, 14)
    monkeypatch.setattr(script, "RCSClient", Mock(return_value=client))
    monkeypatch.setattr(script, "setup_logging", Mock())
    monkeypatch.setattr(script.time, "sleep", Mock())
    caplog.set_level(logging.INFO)
    return client


@pytest.mark.parametrize("mode", list(ModeType))
def test_success_does_not_depend_on_mode(device, caplog, mode):
    device.mode.get_mode.return_value = GetModeResponse(SUCCESS, 10, mode, 1)
    assert script.main() == 0
    assert device.mock_calls == CALLS
    script.time.sleep.assert_called_once_with(3)
    for text in ("get_mode", "remote=1", "get_alarm_error", "errors=[]",
                 "alarms=[]", "get_io_status", "values=[1]", "power_on_servos",
                 "power_off_servos"):
        assert text in caplog.text


def test_success_waits_before_powering_off(device, monkeypatch):
    events = []
    monkeypatch.setattr(script.time, "sleep",
                        Mock(side_effect=lambda seconds: events.append(("sleep", seconds))))
    device.servo.power_off_servos.side_effect = (
        lambda timeout: events.append(("off", timeout))
        or PowerOffServosResponse(SUCCESS, 14)
    )
    assert script.main() == 0
    assert events == [("sleep", 3), ("off", 5)]


@pytest.mark.parametrize("status", [FAILURE, UNKNOWN, StatusCode(True, "invalid")])
@pytest.mark.parametrize("index", range(4))
def test_non_success_status_stops(device, caplog, index, status):
    methods = [device.mode.get_mode, device.alarms.get_alarm_error,
               device.io.get_io_status, device.servo.power_on_servos]
    method = methods[index]
    method.return_value = method.return_value._replace(status=status)
    assert script.main() != 0
    assert device.mock_calls == CALLS[:index + 1] + [call.close()]
    assert "停止" in caplog.text or "終了" in caplog.text
    assert repr(status) in caplog.text


@pytest.mark.parametrize("remote", [0, 2, -1, None, True, "1"])
def test_remote_guard(device, caplog, remote):
    response = device.mode.get_mode.return_value
    device.mode.get_mode.return_value = response._replace(remote=remote)
    assert script.main() != 0
    assert device.mock_calls == CALLS[:1] + [call.close()]
    assert f"remote={remote!r}" in caplog.text


@pytest.mark.parametrize(("errors", "alarms"), [
    (["error"], []), ([], ["alarm"]), (["error"], ["alarm"]),
    (None, []), ([], None),
])
def test_alarm_guard(device, caplog, errors, alarms):
    response = device.alarms.get_alarm_error.return_value
    device.alarms.get_alarm_error.return_value = response._replace(errors=errors, alarms=alarms)
    assert script.main() != 0
    assert device.mock_calls == CALLS[:2] + [call.close()]
    assert f"errors={errors!r}" in caplog.text
    assert f"alarms={alarms!r}" in caplog.text


@pytest.mark.parametrize("values", [[], [0], [2], [1, 1], None, [True], [1.0], ["1"]])
def test_io_guard(device, caplog, values):
    response = device.io.get_io_status.return_value
    device.io.get_io_status.return_value = response._replace(values=values)
    assert script.main() != 0
    assert device.mock_calls == CALLS[:3] + [call.close()]
    assert f"values={values!r}" in caplog.text


@pytest.mark.parametrize("index", range(4))
@pytest.mark.parametrize("failure", ["transport", "validation", "interrupt", "unexpected"])
def test_exceptions_stop_and_close(device, caplog, index, failure):
    methods = [device.mode.get_mode, device.alarms.get_alarm_error,
               device.io.get_io_status, device.servo.power_on_servos]
    exceptions = {
        "transport": YNXTransportError(
            "通信失敗", api_name="test", grpc_status_name="UNAVAILABLE",
            grpc_status_code=14, details=None),
        "validation": YNXValidationError("入力不備"),
        "interrupt": KeyboardInterrupt(),
        "unexpected": RuntimeError(),
    }
    methods[index].side_effect = exceptions[failure]
    assert script.main() != 0
    assert device.mock_calls == CALLS[:index + 1] + [call.close()]
    assert any(record.levelno == logging.ERROR for record in caplog.records)


def test_unknown_mode_stops_and_shows_value(device, caplog):
    device.mode.get_mode.side_effect = ValueError("mode: 未定義の値 42")
    assert script.main() != 0
    assert device.mock_calls == CALLS[:1] + [call.close()]
    assert "mode=42" in caplog.text


def test_connection_failure(monkeypatch, caplog):
    monkeypatch.setattr(script, "setup_logging", Mock())
    monkeypatch.setattr(script, "RCSClient", Mock(side_effect=RuntimeError()))
    assert script.main() != 0
    assert "失敗" in caplog.text


@pytest.mark.parametrize("status", [FAILURE, UNKNOWN, StatusCode(True, "invalid")])
def test_power_off_non_success_status(device, caplog, status):
    response = device.servo.power_off_servos.return_value
    device.servo.power_off_servos.return_value = response._replace(status=status)
    assert script.main() != 0
    assert device.mock_calls == CALLS
    script.time.sleep.assert_called_once_with(3)
    assert "サーボOFF要求が成功しなかった" in caplog.text
    assert repr(status) in caplog.text


def test_power_off_exception_stops_nonzero_and_closes(device, caplog):
    device.servo.power_off_servos.side_effect = RuntimeError("hidden details")
    assert script.main() != 0
    assert device.mock_calls == CALLS
    script.time.sleep.assert_called_once_with(3)
    assert "RuntimeError" in caplog.text


def test_sleep_interrupt_still_attempts_power_off(device, caplog):
    script.time.sleep.side_effect = KeyboardInterrupt()
    assert script.main() != 0
    assert device.mock_calls == CALLS
    script.time.sleep.assert_called_once_with(3)
    assert "中断" in caplog.text
