import logging
from dataclasses import replace
from itertools import pairwise
from unittest.mock import Mock, call

import pytest

from src.client.exceptions import YNXTransportError
from src.client.services.alarm_control import GetAlarmErrorResponse
from src.client.services.increment_move import (
    SetIncrementMoveResponse,
    StartIncrementMoveResponse,
    StopIncrementMoveResponse,
)
from src.client.services.io import GetIOStatusResponse
from src.client.services.mode_get import GetModeResponse, ModeType
from src.client.services.servo_power_control import (
    PowerOffServosResponse,
    PowerOnServosResponse,
)
from src.client.types.common import StatusCode
from src.client.types.position import CartesianPos, PosConfig, PositionType
from src.test_service import increment_move_check as script

OK = StatusCode(1, "OK")
BAD = StatusCode(2, "BAD")
POSITION = CartesianPos([0.001, -0.002, 0.003, 0.0, 0.0, 0.0], 0.0,
                        PosConfig(1, 1, 1, 1, 1, 1, False, False))


class Clock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def perf_counter(self):
        return self.now

    def sleep(self, duration):
        self.sleeps.append(duration)
        self.now += duration


@pytest.fixture
def device(monkeypatch, caplog):
    client = Mock()
    client.mode.get_mode.return_value = GetModeResponse(OK, None, ModeType.TEACH, 1)
    client.alarms.get_alarm_error.return_value = GetAlarmErrorResponse(OK, None, [], [])
    client.io.get_io_status.return_value = GetIOStatusResponse(OK, None, [1])
    client.servo.power_on_servos.return_value = PowerOnServosResponse(OK, None)
    client.increment.start_increment_move.return_value = StartIncrementMoveResponse(OK, None, 42)
    client.increment.set_increment_move.return_value = SetIncrementMoveResponse(OK, None)
    client.increment.stop_increment_move.return_value = StopIncrementMoveResponse(OK, None)
    client.servo.power_off_servos.return_value = PowerOffServosResponse(OK, None)
    monkeypatch.setattr(script, "GROUP_NO", 3)
    monkeypatch.setattr(script, "TOOL_NO", 7)
    monkeypatch.setattr(script, "SEND_COUNT", 3)
    monkeypatch.setattr(script, "POSITION_DATA", POSITION)
    monkeypatch.setattr(script, "setup_logging", Mock())
    monkeypatch.setattr(script, "RCSClient", Mock(return_value=client))
    clock = Clock()
    monkeypatch.setattr(script, "time", clock)
    caplog.set_level(logging.INFO)
    return client, clock


def transport():
    return YNXTransportError("failure", api_name="test", grpc_status_name="UNAVAILABLE",
                             grpc_status_code=14, details=None)


def test_sequence_and_intervals_with_delays(device):
    client, clock = device
    starts = []
    durations = iter([0.001, 0.020, 0.0])

    def send(*args, **kwargs):
        starts.append(clock.now)
        clock.now += next(durations)
        return SetIncrementMoveResponse(OK, None)

    client.increment.set_increment_move.side_effect = send
    events = Mock()
    events.attach_mock(client, "client")
    assert script.main() == 0
    group = client.increment.set_increment_move.call_args.kwargs["requests"][0]
    assert group.group_no == 3 and group.tool_no == 7
    assert group.position_type is PositionType.BASE and group.position_data == POSITION
    assert events.mock_calls == [
        call.client.mode.get_mode(timeout=5),
        call.client.alarms.get_alarm_error(timeout=5),
        call.client.io.get_io_status([80053], timeout=5),
        call.client.servo.power_on_servos(timeout=5),
        call.client.increment.start_increment_move(control_group_bit=8, timeout=5),
        call.client.increment.set_increment_move(42, operation_timeout=1000, requests=[group], timeout=5),
        call.client.increment.set_increment_move(42, operation_timeout=1000, requests=[group], timeout=5),
        call.client.increment.set_increment_move(42, operation_timeout=1000, requests=[group], timeout=5),
        call.client.increment.stop_increment_move(42, timeout=5),
        call.client.servo.power_off_servos(timeout=5),
        call.client.close(),
    ]
    assert all(b - a >= 0.004 for a, b in pairwise(starts))
    assert starts[1] - starts[0] == pytest.approx(0.004)
    assert starts[2] - starts[1] == pytest.approx(0.020)
    assert len(clock.sleeps) >= 1


def test_early_wake_is_rechecked(device):
    client, clock = device
    starts = []

    def early_sleep(duration):
        clock.now += duration / 2 if duration > 0.0001 else duration

    def send(*args, **kwargs):
        starts.append(clock.now)
        return SetIncrementMoveResponse(OK, None)

    clock.sleep = early_sleep
    client.increment.set_increment_move.side_effect = send
    assert script.main() == 0
    assert all(b - a >= 0.004 for a, b in pairwise(starts))


@pytest.mark.parametrize(("name", "value"), [
    ("GROUP_NO", None), ("GROUP_NO", True), ("GROUP_NO", -1), ("GROUP_NO", 32),
    ("TOOL_NO", None), ("TOOL_NO", True), ("TOOL_NO", -1), ("TOOL_NO", 2**32),
    ("SEND_COUNT", None), ("SEND_COUNT", True), ("SEND_COUNT", 0), ("SEND_COUNT", 1.5),
    ("POSITION_DATA", None),
    ("POSITION_DATA", replace(POSITION, pos=(0.0,) * 6)),
    ("POSITION_DATA", replace(POSITION, pos=[0.0] * 5)),
    ("POSITION_DATA", replace(POSITION, pos=[0.0] * 5 + [True])),
    ("POSITION_DATA", replace(POSITION, pos=[0.0] * 5 + [float("nan")])),
    ("POSITION_DATA", replace(POSITION, aux=float("inf"))),
    ("POSITION_DATA", replace(POSITION, pos_config=None)),
    ("POSITION_DATA", replace(POSITION, pos_config=replace(POSITION.pos_config, ex1=1))),
])
def test_invalid_settings_before_connect(device, monkeypatch, caplog, name, value):
    client, _ = device
    monkeypatch.setattr(script, name, value)
    assert script.main() != 0
    assert name in caplog.text
    script.RCSClient.assert_not_called()
    client.servo.power_on_servos.assert_not_called()


@pytest.mark.parametrize(("method", "field", "value"), [
    ("mode.get_mode", "status", BAD), ("mode.get_mode", "status", StatusCode(True, "bad")),
    ("mode.get_mode", "remote", 0), ("mode.get_mode", "remote", True),
    ("alarms.get_alarm_error", "status", BAD), ("alarms.get_alarm_error", "errors", [1]),
    ("alarms.get_alarm_error", "alarms", [1]), ("alarms.get_alarm_error", "errors", None),
    ("io.get_io_status", "status", BAD), ("io.get_io_status", "values", []),
    ("io.get_io_status", "values", [1, 1]), ("io.get_io_status", "values", [True]),
])
def test_guard_failures(device, method, field, value):
    client, _ = device
    target = client
    for part in method.split("."):
        target = getattr(target, part)
    target.return_value = target.return_value._replace(**{field: value})
    assert script.main() != 0
    client.servo.power_on_servos.assert_not_called()
    client.increment.start_increment_move.assert_not_called()
    client.servo.power_off_servos.assert_not_called()
    client.close.assert_called_once_with()


@pytest.mark.parametrize(("status", "values"), [
    (OK, [0]), (BAD, [1]), (OK, []), (OK, [True]),
])
def test_io_guard_error_reports_actual_and_expected(device, caplog, status, values):
    client, _ = device
    client.io.get_io_status.return_value = GetIOStatusResponse(status, None, values)

    assert script.main() != 0
    errors = [record.getMessage() for record in caplog.records
              if record.levelno == logging.ERROR]
    assert errors == [
        f"get_io_statusの条件不一致: status={status!r} values={values!r}"
        "（期待: status.code=整数1、IO 80053のvalues=[整数1]）。"
    ]
    client.servo.power_on_servos.assert_not_called()
    client.increment.start_increment_move.assert_not_called()


@pytest.mark.parametrize("method", ["mode.get_mode", "alarms.get_alarm_error", "io.get_io_status"])
@pytest.mark.parametrize("failure", [transport(), KeyboardInterrupt()])
def test_guard_exceptions(device, method, failure, caplog):
    client, _ = device
    target = client
    for part in method.split("."):
        target = getattr(target, part)
    target.side_effect = failure
    assert script.main() != 0
    assert "事前ガード" in caplog.text
    client.servo.power_on_servos.assert_not_called()
    client.increment.start_increment_move.assert_not_called()
    client.close.assert_called_once_with()


@pytest.mark.parametrize("stage", ["on", "start", "set", "stop", "off"])
@pytest.mark.parametrize("failure", ["status", "exception", "interrupt"])
def test_failure_cleanup(device, stage, failure, caplog):
    client, _ = device
    methods = {
        "on": client.servo.power_on_servos,
        "start": client.increment.start_increment_move,
        "set": client.increment.set_increment_move,
        "stop": client.increment.stop_increment_move,
        "off": client.servo.power_off_servos,
    }
    target = methods[stage]
    if failure == "status":
        target.return_value = target.return_value._replace(status=BAD)
    else:
        target.side_effect = transport() if failure == "exception" else KeyboardInterrupt()
    assert script.main() != 0
    if stage == "on" and failure == "status":
        client.servo.power_off_servos.assert_not_called()
    else:
        client.servo.power_off_servos.assert_called_once_with(timeout=5)
    client.close.assert_called_once_with()
    if stage in ("on", "start"):
        client.increment.set_increment_move.assert_not_called()
        client.increment.stop_increment_move.assert_not_called()
    else:
        client.increment.stop_increment_move.assert_called_once_with(42, timeout=5)
    if stage != "on" or failure != "status":
        assert "状態" in caplog.text and "確認" in caplog.text
    assert {"on": "サーボON", "start": "StartIncrementMove",
            "set": "SetIncrementMove", "stop": "StopIncrementMove",
            "off": "サーボOFF"}[stage] in caplog.text


@pytest.mark.parametrize("failure", ["status", "exception", "interrupt"])
def test_set_failure_and_stop_failure_still_attempt_off(device, failure):
    client, _ = device
    client.increment.set_increment_move.side_effect = [
        SetIncrementMoveResponse(OK, None), transport()
    ]
    if failure == "status":
        client.increment.stop_increment_move.return_value = StopIncrementMoveResponse(BAD, None)
    else:
        client.increment.stop_increment_move.side_effect = (
            transport() if failure == "exception" else KeyboardInterrupt()
        )
    assert script.main() != 0
    assert client.increment.set_increment_move.call_count == 2
    client.increment.stop_increment_move.assert_called_once_with(42, timeout=5)
    client.servo.power_off_servos.assert_called_once_with(timeout=5)
    client.close.assert_called_once_with()


@pytest.mark.parametrize("stage", ["start", "set", "stop"])
@pytest.mark.parametrize("failure", ["status", "exception", "interrupt"])
def test_off_failure_after_prior_failure(device, stage, failure, caplog):
    client, _ = device
    getattr(client.increment, f"{stage}_increment_move").side_effect = transport()
    if failure == "status":
        client.servo.power_off_servos.return_value = PowerOffServosResponse(BAD, None)
    else:
        client.servo.power_off_servos.side_effect = (
            transport() if failure == "exception" else KeyboardInterrupt()
        )
    assert script.main() != 0
    assert client.increment.stop_increment_move.call_count == (0 if stage == "start" else 1)
    client.servo.power_off_servos.assert_called_once_with(timeout=5)
    client.close.assert_called_once_with()
    assert "サーボOFF後の状態は不明" in caplog.text


def test_sleep_interrupt_still_cleans_up(device, caplog):
    client, clock = device
    clock.sleep = Mock(side_effect=KeyboardInterrupt())
    assert script.main() != 0
    client.increment.stop_increment_move.assert_called_once_with(42, timeout=5)
    client.servo.power_off_servos.assert_called_once_with(timeout=5)
    client.close.assert_called_once_with()
    assert "中断" in caplog.text


def test_invalid_task_does_not_stop(device, caplog):
    client, _ = device
    client.increment.start_increment_move.return_value = StartIncrementMoveResponse(OK, None, None)
    assert script.main() != 0
    client.increment.stop_increment_move.assert_not_called()
    client.increment.set_increment_move.assert_not_called()
    client.servo.power_off_servos.assert_called_once_with(timeout=5)
    assert "状態" in caplog.text


def test_close_failure_not_success(device):
    client, _ = device
    client.close.side_effect = KeyboardInterrupt()
    assert script.main() != 0
    client.close.assert_called_once_with()
