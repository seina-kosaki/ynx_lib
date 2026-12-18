import logging
from dataclasses import replace
from unittest.mock import Mock, call

import pytest

from src.client.exceptions import YNXTransportError
from src.client.services.alarm_control import GetAlarmErrorResponse
from src.client.services.io import GetIOStatusResponse
from src.client.services.mode_get import GetModeResponse, ModeType
from src.client.services.motion_control import (
    AbortMotionResponse,
    StartMotionResponse,
    StopMotionResponse,
)
from src.client.services.servo_power_control import (
    PowerOffServosResponse,
    PowerOnServosResponse,
)
from src.client.services.target_control import (
    ClearTargetResponse,
    LinearSpeedAttr,
    ReceiveTargetResponse,
    SendLinearMotionTargetResponse,
)
from src.client.types.common import StatusCode
from src.client.types.position import CartesianPos, PosConfig, PositionType
from src.test_service import motion_target_check as script

OK = StatusCode(1, "STATUS_SUCCESS")
BAD = StatusCode(2, "STATUS_UNKNOWN_ERROR")
COMPLETE = StatusCode(1, "RECEIVED_TARGET_STATUS_COMPLETE")
INTERRUPTED = StatusCode(2, "RECEIVED_TARGET_STATUS_INTERRUPTED")
CONFIG = PosConfig(1, 1, 1, 1, 1, 1, False, False)
POINTS = [CartesianPos([float(i), 0.0, 0.0, 0.0, 0.0, 0.0], 0.0, CONFIG)
          for i in range(3)]


def transport():
    return YNXTransportError(
        "通信失敗", api_name="test", grpc_status_name="UNAVAILABLE",
        grpc_status_code=14, details=None,
    )


@pytest.fixture
def device(monkeypatch, caplog):
    client = Mock()
    client.target.send_linear_motion_target.side_effect = [
        SendLinearMotionTargetResponse(OK, None, i) for i in (11, 12, 13)
    ]
    client.mode.get_mode.return_value = GetModeResponse(OK, None, ModeType.TEACH, 1)
    client.alarms.get_alarm_error.return_value = GetAlarmErrorResponse(OK, None, [], [])
    client.io.get_io_status.return_value = GetIOStatusResponse(OK, None, [1])
    client.servo.power_on_servos.return_value = PowerOnServosResponse(OK, None)
    client.motion.start_motion.return_value = StartMotionResponse(OK, None)
    client.target.receive_target.return_value = ReceiveTargetResponse(OK, None, COMPLETE)
    client.motion.stop_motion.return_value = StopMotionResponse(OK, None)
    client.motion.abort_motion.return_value = AbortMotionResponse(OK, None)
    client.target.clear_target.return_value = ClearTargetResponse(OK, None)
    client.servo.power_off_servos.return_value = PowerOffServosResponse(OK, None)
    monkeypatch.setattr(script, "GROUP_NO", 3)
    monkeypatch.setattr(script, "TOOL_NO", 7)
    monkeypatch.setattr(script, "CLEAR_GROUP_BIT", 8)
    monkeypatch.setattr(script, "SPEED_MM_PER_SEC", 10.0)
    monkeypatch.setattr(script, "TARGETS", POINTS)
    monkeypatch.setattr(script, "setup_logging", Mock())
    monkeypatch.setattr(script, "RCSClient", Mock(return_value=client))
    caplog.set_level(logging.INFO)
    return client


def test_complete_sequence(device, caplog):
    assert script.main() == 0
    expected = [
        call.target.send_linear_motion_target(
            3, point, LinearSpeedAttr(v=10.0), position_type=PositionType.BASE,
            tool_no=7, relative=False, timeout=5,
        ) for point in POINTS
    ]
    expected += [
        call.mode.get_mode(timeout=5),
        call.alarms.get_alarm_error(timeout=5),
        call.io.get_io_status([80053], timeout=5),
        call.servo.power_on_servos(timeout=5),
        call.motion.start_motion(timeout=5),
        *[call.target.receive_target(3, i, operation_timeout=1000, timeout=5)
          for i in (11, 12, 13)],
        call.motion.stop_motion(timeout=5),
        call.target.clear_target(8, timeout=5),
        call.servo.power_off_servos(timeout=5),
        call.close(),
    ]
    assert device.mock_calls == expected
    assert "厳密な位置到達を保証しません" in caplog.text


@pytest.mark.parametrize(("name", "value"), [
    ("GROUP_NO", None), ("GROUP_NO", -1), ("GROUP_NO", True),
    ("TOOL_NO", None), ("TOOL_NO", 2**31),
    ("CLEAR_GROUP_BIT", None), ("CLEAR_GROUP_BIT", 0), ("CLEAR_GROUP_BIT", 2**32),
    ("SPEED_MM_PER_SEC", None), ("SPEED_MM_PER_SEC", 0.0),
    ("SPEED_MM_PER_SEC", float("inf")), ("SPEED_MM_PER_SEC", True),
    ("TARGETS", None), ("TARGETS", POINTS[:2]),
    ("TARGETS", [POINTS[0], POINTS[1], replace(POINTS[2], aux=float("nan"))]),
    ("TARGETS", [POINTS[0], POINTS[1], replace(POINTS[2], pos=[0.0])]),
])
def test_invalid_settings_before_connection(device, monkeypatch, caplog, name, value):
    monkeypatch.setattr(script, name, value)
    assert script.main() != 0
    script.RCSClient.assert_not_called()
    assert name in caplog.text


@pytest.mark.parametrize("index", range(3))
@pytest.mark.parametrize("failure", ["status", "zero", "transport", "interrupt"])
def test_registration_failure_cleans_up(device, caplog, index, failure):
    responses = [SendLinearMotionTargetResponse(OK, None, i) for i in (11, 12, 13)]
    responses[index] = {
        "status": SendLinearMotionTargetResponse(BAD, None, 11),
        "zero": SendLinearMotionTargetResponse(OK, None, 0),
        "transport": transport(),
        "interrupt": KeyboardInterrupt(),
    }[failure]
    device.target.send_linear_motion_target.side_effect = responses
    assert script.main() != 0
    assert device.target.send_linear_motion_target.call_count == index + 1
    assert device.mock_calls[-3:] == [
        call.servo.power_off_servos(timeout=5),
        call.target.clear_target(8, timeout=5),
        call.close(),
    ]
    device.motion.start_motion.assert_not_called()
    assert "状態は不明" in caplog.text


def test_duplicate_target_id_stops_before_servo_on(device):
    device.target.send_linear_motion_target.side_effect = [
        SendLinearMotionTargetResponse(OK, None, 11),
        SendLinearMotionTargetResponse(OK, None, 11),
    ]
    assert script.main() != 0
    device.servo.power_on_servos.assert_not_called()
    assert device.mock_calls[-3:] == [
        call.servo.power_off_servos(timeout=5),
        call.target.clear_target(8, timeout=5),
        call.close(),
    ]


@pytest.mark.parametrize(("method", "field", "value"), [
    ("mode.get_mode", "remote", 0),
    ("mode.get_mode", "status", BAD),
    ("alarms.get_alarm_error", "errors", ["error"]),
    ("alarms.get_alarm_error", "alarms", ["alarm"]),
    ("io.get_io_status", "values", [0]),
    ("io.get_io_status", "values", [1, 1]),
    ("servo.power_on_servos", "status", BAD),
])
def test_guard_or_on_failure_cleans_up(device, method, field, value):
    target = device
    for part in method.split("."):
        target = getattr(target, part)
    target.return_value = target.return_value._replace(**{field: value})
    assert script.main() != 0
    device.motion.start_motion.assert_not_called()
    assert device.mock_calls[-3:] == [
        call.servo.power_off_servos(timeout=5),
        call.target.clear_target(8, timeout=5),
        call.close(),
    ]


@pytest.mark.parametrize("method", [
    "mode.get_mode", "alarms.get_alarm_error", "io.get_io_status", "servo.power_on_servos",
])
@pytest.mark.parametrize("failure", [transport(), KeyboardInterrupt()])
def test_guard_or_on_exception_cleans_up(device, method, failure):
    target = device
    for part in method.split("."):
        target = getattr(target, part)
    target.side_effect = failure
    assert script.main() != 0
    assert device.mock_calls[-3:] == [
        call.servo.power_off_servos(timeout=5),
        call.target.clear_target(8, timeout=5),
        call.close(),
    ]
    device.motion.start_motion.assert_not_called()


@pytest.mark.parametrize("stage", ["start", "receive"])
@pytest.mark.parametrize("failure", ["status", "interrupted", "transport", "interrupt"])
def test_motion_failure_aborts_and_clears(device, stage, failure):
    target = device.motion.start_motion if stage == "start" else device.target.receive_target
    if failure == "status":
        target.return_value = target.return_value._replace(status=BAD)
    elif failure == "interrupted":
        if stage == "start":
            target.return_value = StartMotionResponse(BAD, None)
        else:
            target.return_value = ReceiveTargetResponse(OK, None, INTERRUPTED)
    else:
        target.side_effect = transport() if failure == "transport" else KeyboardInterrupt()
    assert script.main() != 0
    assert device.mock_calls[-3:] == [
        call.motion.abort_motion(timeout=5),
        call.target.clear_target(8, timeout=5),
        call.close(),
    ]
    device.motion.stop_motion.assert_not_called()
    device.servo.power_off_servos.assert_not_called()


@pytest.mark.parametrize("index", range(3))
def test_each_receive_failure_stops_further_checks(device, index):
    device.target.receive_target.side_effect = (
        [ReceiveTargetResponse(OK, None, COMPLETE)] * index
        + [ReceiveTargetResponse(OK, None, INTERRUPTED)]
    )
    assert script.main() != 0
    assert device.target.receive_target.call_count == index + 1
    device.motion.abort_motion.assert_called_once_with(timeout=5)
    device.target.clear_target.assert_called_once_with(8, timeout=5)


@pytest.mark.parametrize("stage", ["stop", "clear", "off"])
@pytest.mark.parametrize("failure", ["status", "transport", "interrupt"])
def test_normal_cleanup_failure_still_attempts_all(device, stage, failure, caplog):
    target = {
        "stop": device.motion.stop_motion,
        "clear": device.target.clear_target,
        "off": device.servo.power_off_servos,
    }[stage]
    if failure == "status":
        target.return_value = target.return_value._replace(status=BAD)
    else:
        target.side_effect = transport() if failure == "transport" else KeyboardInterrupt()
    assert script.main() != 0
    assert device.mock_calls[-4:] == [
        call.motion.stop_motion(timeout=5),
        call.target.clear_target(8, timeout=5),
        call.servo.power_off_servos(timeout=5),
        call.close(),
    ]
    assert "状態は不明" in caplog.text


@pytest.mark.parametrize("failure", [BAD, transport(), KeyboardInterrupt()])
def test_abort_failure_still_clears(device, failure):
    device.motion.start_motion.return_value = StartMotionResponse(BAD, None)
    if isinstance(failure, StatusCode):
        device.motion.abort_motion.return_value = AbortMotionResponse(failure, None)
    else:
        device.motion.abort_motion.side_effect = failure
    assert script.main() != 0
    device.motion.abort_motion.assert_called_once_with(timeout=5)
    device.target.clear_target.assert_called_once_with(8, timeout=5)
    device.close.assert_called_once_with()


@pytest.mark.parametrize("failure", [BAD, transport(), KeyboardInterrupt()])
def test_off_failure_during_registration_still_clears(device, failure):
    device.target.send_linear_motion_target.side_effect = transport()
    if isinstance(failure, StatusCode):
        device.servo.power_off_servos.return_value = PowerOffServosResponse(failure, None)
    else:
        device.servo.power_off_servos.side_effect = failure
    assert script.main() != 0
    device.servo.power_off_servos.assert_called_once_with(timeout=5)
    device.target.clear_target.assert_called_once_with(8, timeout=5)
    device.close.assert_called_once_with()


@pytest.mark.parametrize(("phase", "stage", "name", "expected"), [
    ("registration", "servo.power_off_servos", "サーボOFF", [
        call.servo.power_off_servos(timeout=5), call.target.clear_target(8, timeout=5),
    ]),
    ("registration", "target.clear_target", "キュー消去", [
        call.servo.power_off_servos(timeout=5), call.target.clear_target(8, timeout=5),
    ]),
    ("motion", "motion.abort_motion", "動作中止", [
        call.motion.abort_motion(timeout=5), call.target.clear_target(8, timeout=5),
    ]),
    ("motion", "target.clear_target", "キュー消去", [
        call.motion.abort_motion(timeout=5), call.target.clear_target(8, timeout=5),
    ]),
    ("complete", "motion.stop_motion", "動作停止", [
        call.motion.stop_motion(timeout=5), call.target.clear_target(8, timeout=5),
        call.servo.power_off_servos(timeout=5),
    ]),
    ("complete", "target.clear_target", "キュー消去", [
        call.motion.stop_motion(timeout=5), call.target.clear_target(8, timeout=5),
        call.servo.power_off_servos(timeout=5),
    ]),
    ("complete", "servo.power_off_servos", "サーボOFF", [
        call.motion.stop_motion(timeout=5), call.target.clear_target(8, timeout=5),
        call.servo.power_off_servos(timeout=5),
    ]),
])
@pytest.mark.parametrize("failure", ["status", "transport", "interrupt"])
def test_cleanup_failure_result_order_and_log(device, caplog, phase, stage, name, expected, failure):
    service, method = stage.split(".")
    target = getattr(getattr(device, service), method)
    if failure == "status":
        target.return_value = target.return_value._replace(status=BAD)
        error = f"{name}が失敗しました: status="
    elif failure == "transport":
        target.side_effect = transport()
        error = f"{name}に失敗しました: YNXTransportError"
    else:
        target.side_effect = KeyboardInterrupt()
        error = f"{name}が中断されました。"

    assert script._cleanup(device, phase) is False
    assert device.mock_calls == expected
    assert error in caplog.text


def test_multiple_cleanup_failures_are_all_logged(device, caplog):
    device.motion.stop_motion.side_effect = KeyboardInterrupt()
    device.target.clear_target.return_value = ClearTargetResponse(BAD, None)
    device.servo.power_off_servos.side_effect = transport()

    assert script._cleanup(device, "complete") is False
    assert device.mock_calls == [
        call.motion.stop_motion(timeout=5),
        call.target.clear_target(8, timeout=5),
        call.servo.power_off_servos(timeout=5),
    ]
    assert "動作停止が中断されました。" in caplog.text
    assert "キュー消去が失敗しました: status=" in caplog.text
    assert "サーボOFFに失敗しました: YNXTransportError" in caplog.text


def test_close_failure_is_nonzero(device):
    device.close.side_effect = transport()
    assert script.main() != 0
    device.close.assert_called_once_with()
