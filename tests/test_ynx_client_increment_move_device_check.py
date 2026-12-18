import logging
from copy import deepcopy
from itertools import pairwise
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from src.client import ynx_client
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.servo_power_control import PowerOnServosResponse
from src.client.types.common import StatusCode
from src.test_client.workflows import increment_move_workflow_check as script

OK = StatusCode(1, "SUCCESS")
BAD = StatusCode(2, "FAILURE")
POSE = {
    "side": "FRONT", "elbow": "UPPER", "flip": "NO_FLIP",
    "r180": "LESS_THAN_180", "t180": "LESS_THAN_180",
    "s180": "LESS_THAN_180", "ex1": False, "ex2": False,
}


def response(status=OK, **values):
    return SimpleNamespace(status=status, timestamp=123, **values)


@pytest.fixture
def device(tmp_path, monkeypatch, caplog):
    config = {
        "rpc_timeout_seconds": 5,
        "servo": {"remote_poll_interval_seconds": 1, "io_conditions": {80053: 1}},
        "robot": {
            "group_no": 3, "tool_no": 7,
            "use_redundant_axis": True, "aux": float("inf"), "pos_config": POSE,
        },
        "increment_move_set": {"operation_timeout": 1000},
    }
    path = tmp_path / "ynx.yaml"

    def write(value):
        path.write_text(yaml.safe_dump(value), encoding="utf-8")

    write(config)
    monkeypatch.setattr(script, "CONFIG_PATH", path)
    monkeypatch.setattr(script, "PULSE_POSITION", [1, -2], raising=False)
    monkeypatch.setattr(script, "ANGLE_POSITION", [0.1, -0.1], raising=False)
    monkeypatch.setattr(script, "BASE_POSITION", [0.1] * 6, raising=False)
    monkeypatch.setattr(script, "ROBOT_POSITION", [0.2] * 6, raising=False)
    monkeypatch.setattr(script, "MOVE_TYPE", "PULSE", raising=False)
    monkeypatch.setattr(script, "setup_logging", Mock())
    caplog.set_level(logging.INFO)
    trace = []
    now = [0.0]
    monkeypatch.setattr(script.time, "monotonic", lambda: now[0])

    def sleep(duration):
        now[0] += duration / 2 if duration > 1e-10 else duration

    monkeypatch.setattr(script.time, "sleep", sleep)

    def operation(name, result):
        def invoke(*args, **kwargs):
            trace.append((name, args, kwargs, now[0]))
            if isinstance(result, BaseException):
                raise result
            return result
        return Mock(side_effect=invoke)

    rcs = SimpleNamespace(
        mode=SimpleNamespace(get_mode=operation("mode", response(remote=1))),
        alarms=SimpleNamespace(get_alarm_error=operation("alarms", response(errors=[], alarms=[]))),
        io=SimpleNamespace(get_io_status=operation("io", response(values=[1]))),
        servo=SimpleNamespace(
            power_on_servos=operation("on", PowerOnServosResponse(OK, 123)),
            power_off_servos=operation("off", response()),
        ),
        increment=SimpleNamespace(
            start_increment_move=operation("start", response(task_no=42)),
            set_increment_move=operation("set", response()),
            stop_increment_move=operation("stop", response()),
        ),
        jobs=Mock(), monitor=Mock(), motion=Mock(), target=Mock(),
        variables=Mock(), system=Mock(), close=operation("close", None),
    )
    factory = Mock(return_value=rcs)
    monkeypatch.setattr(ynx_client, "RCSClient", factory)
    return SimpleNamespace(
        config=config, write=write, path=path, monkeypatch=monkeypatch,
        trace=trace, now=now, rcs=rcs, factory=factory,
    )


def names(device):
    return [entry[0] for entry in device.trace]


def test_required_inputs_are_typed_without_defaults():
    for name, annotation in (
        ("MOVE_TYPE", str),
        ("PULSE_POSITION", list[int]),
        ("ANGLE_POSITION", list[float]),
        ("BASE_POSITION", list[float]),
        ("ROBOT_POSITION", list[float]),
    ):
        assert script.__annotations__[name] == annotation
        assert not hasattr(script, name)


@pytest.mark.parametrize("group", [0, 31])
@pytest.mark.parametrize(
    "move_type,position_type,position",
    [
        ("PULSE", "PULSE", [1, -2]),
        ("ANGLE", "ANGLE", [0.1, -0.1]),
        ("BASE", "BASE", [0.1] * 6),
        ("ROBOT", "ROBOT", [0.2] * 6),
    ],
)
def test_success_and_public_api_calls(
    device, caplog, group, move_type, position_type, position
):
    config = deepcopy(device.config)
    config["robot"]["group_no"] = group
    device.write(config)
    device.monkeypatch.setattr(script, "MOVE_TYPE", move_type)
    assert script.main() == 0
    assert names(device) == (
        ["mode", "alarms", "io", "on", "start"]
        + ["set"] * 10
        + ["stop", "off", "close"]
    )
    start = device.trace[4]
    assert start[1] == (1 << group,)
    assert start[2] == {"task_no": None, "timeout": 5}
    sets = [entry for entry in device.trace if entry[0] == "set"]
    for _, args, kwargs, _ in sets:
        assert args[0:2] == (42, 1000)
        assert args[2][0].group_no == group
        assert args[2][0].position_type.name == position_type
        assert args[2][0].position_data.pos == position
        assert kwargs["timeout"] == 5
    assert all(b[3] - a[3] >= 0.004 for a, b in pairwise(sets))
    assert device.trace[-3][1:3] == ((42,), {"timeout": 5})
    assert "timestamp=123" in caplog.text


def test_invalid_move_type_stops_before_client_creation(device, caplog):
    device.monkeypatch.setattr(script, "MOVE_TYPE", "UNKNOWN")
    assert script.main() == 1
    device.factory.assert_not_called()
    assert "移動種別 'UNKNOWN' が不正です" in caplog.text


def test_unset_move_type_stops_before_client_creation(device, caplog):
    device.monkeypatch.delattr(script, "MOVE_TYPE")
    assert script.main() == 1
    device.factory.assert_not_called()
    assert "設備入力 MOVE_TYPE が未設定" in caplog.text


def test_returned_failure_statuses_do_not_skip_selected_api_checks(device):
    client = Mock()
    client.servo_on.return_value = (BAD, 10)
    client.start_increment_move.return_value = (BAD, 11, 42)
    client.set_increment_move_pulse.return_value = (BAD, 12)
    client.set_increment_move_angle.return_value = (OK, 13)
    client.set_increment_move_base.return_value = (OK, 14)
    client.set_increment_move_robot.return_value = (OK, 15)
    client.stop_increment_move.return_value = (OK, 16)
    client.servo_off.return_value = (OK, 17)
    device.monkeypatch.setattr(script, "YNXClient", Mock(return_value=client))

    assert script.main() == 1

    assert client.servo_on.call_count == 1
    assert client.start_increment_move.call_count == 1
    assert client.set_increment_move_pulse.call_count == 10
    client.set_increment_move_angle.assert_not_called()
    client.set_increment_move_base.assert_not_called()
    client.set_increment_move_robot.assert_not_called()
    assert client.stop_increment_move.call_count == 1
    assert client.servo_off.call_count == 1
    client.close.assert_called_once_with()


@pytest.mark.parametrize("move_type,name", [
    ("PULSE", "PULSE_POSITION"),
    ("ANGLE", "ANGLE_POSITION"),
    ("BASE", "BASE_POSITION"),
    ("ROBOT", "ROBOT_POSITION"),
])
def test_unset_selected_position_is_not_given_a_dangerous_default(
    device, caplog, move_type, name
):
    device.monkeypatch.setattr(script, "MOVE_TYPE", move_type)
    device.monkeypatch.delattr(script, name)
    assert script.main() == 1
    device.factory.assert_not_called()
    assert f"設備入力 {name} が未設定" in caplog.text


@pytest.mark.parametrize("move_type,name,method", [
    ("PULSE", "PULSE_POSITION", "set_increment_move_pulse"),
    ("ANGLE", "ANGLE_POSITION", "set_increment_move_angle"),
    ("BASE", "BASE_POSITION", "set_increment_move_base"),
    ("ROBOT", "ROBOT_POSITION", "set_increment_move_robot"),
])
def test_selected_position_is_passed_to_public_api_without_validation(
    device, move_type, name, method
):
    device.monkeypatch.setattr(script, "MOVE_TYPE", move_type)
    device.monkeypatch.setattr(script, name, None)
    client = Mock()
    client.servo_on.return_value = (OK, 1)
    client.start_increment_move.return_value = (OK, 2, 42)
    for api in ("set_increment_move_pulse", "set_increment_move_angle",
                "set_increment_move_base", "set_increment_move_robot",
                "stop_increment_move", "servo_off"):
        getattr(client, api).return_value = (OK, 3)
    getattr(client, method).side_effect = YNXValidationError("invalid input")
    device.monkeypatch.setattr(script, "YNXClient", Mock(return_value=client))

    assert script.main() == 1
    getattr(client, method).assert_called_once_with(None)
    client.stop_increment_move.assert_called_once_with()
    client.servo_off.assert_called_once_with()
    client.close.assert_called_once_with()


@pytest.mark.parametrize("section,change", [
    ("robot", {"group_no": None}), ("robot", {"group_no": True}),
    ("robot", {"group_no": -1}), ("robot", {"group_no": 32}),
    ("robot", {"tool_no": -1}), ("increment_move_set", {"operation_timeout": True}),
    ("robot", {"use_redundant_axis": "yes"}), ("robot", {"aux": True}),
    ("robot", {"pos_config": {}}),
])
def test_yaml_validation_is_delegated_to_public_api(device, section, change):
    config = deepcopy(device.config)
    config[section].update(change)
    device.write(config)
    if "robot" in config and any(
        name in change for name in ("use_redundant_axis", "aux", "pos_config")
    ):
        device.monkeypatch.setattr(script, "MOVE_TYPE", "ROBOT")
    assert script.main() == 1
    device.factory.assert_called_once()
    device.rcs.servo.power_off_servos.assert_called_once()
    device.rcs.close.assert_called_once()


def test_selected_set_validation_error_keeps_cleanup(device):
    config = deepcopy(device.config)
    config["robot"].update({"use_redundant_axis": None, "pos_config": {}})
    device.write(config)
    device.monkeypatch.setattr(script, "MOVE_TYPE", "BASE")
    assert script.main() == 1
    assert device.rcs.increment.set_increment_move.call_count == 0
    device.rcs.increment.stop_increment_move.assert_called_once()
    device.rcs.servo.power_off_servos.assert_called_once()
    device.rcs.close.assert_called_once()


@pytest.mark.parametrize("where,value", [
    ("mode", response(remote=0)),
    ("alarms", response(errors=[1], alarms=[])),
    ("io", response(values=[0])),
    ("io", response(values=[True])),
])
def test_guard_conditions_stop_before_on(device, where, value):
    service = getattr(device.rcs, where)
    method = {"mode": "get_mode", "alarms": "get_alarm_error", "io": "get_io_status"}[where]
    mock = getattr(service, method)
    mock.side_effect = None
    mock.return_value = value
    assert script.main() == 1
    device.rcs.servo.power_on_servos.assert_not_called()
    device.rcs.servo.power_off_servos.assert_not_called()
    device.rcs.close.assert_called_once()


@pytest.mark.parametrize("where,value,reason", [
    ("mode", response(remote=0), "REMOTEモードではありません"),
    ("alarms", response(errors=[1], alarms=[]), "アラームまたはエラーが発生しています"),
    ("io", response(values=[0]), "IOアドレス 80053: 期待値 1、実際の値 0"),
    ("mode", response(BAD, remote=1), "モード取得 が失敗しました: FAILURE"),
])
def test_real_client_guard_failure_logs_reason_and_response(device, caplog, where, value, reason):
    service = getattr(device.rcs, where)
    method = {"mode": "get_mode", "alarms": "get_alarm_error", "io": "get_io_status"}[where]
    mock = getattr(service, method)
    mock.side_effect = None
    mock.return_value = value
    assert script.main() == 1
    assert reason in caplog.text
    assert f"status={value.status!r} timestamp=123" in caplog.text
    device.rcs.servo.power_on_servos.assert_not_called()
    device.rcs.servo.power_off_servos.assert_not_called()
    device.rcs.close.assert_called_once()


def test_real_client_transport_failure_logs_safe_reason(device, caplog):
    device.rcs.increment.set_increment_move.side_effect = YNXTransportError(
        "private transport message", api_name="test", grpc_status_name="PRIVATE_STATUS",
        grpc_status_code=99, details="private grpc details",
    )
    assert script.main() == 1
    assert "増分移動Set の通信に失敗しました" in caplog.text
    assert "status=None timestamp=None" in caplog.text
    assert "private" not in caplog.text and "PRIVATE_STATUS" not in caplog.text
    device.rcs.increment.stop_increment_move.assert_called_once()
    device.rcs.servo.power_off_servos.assert_called_once()
    device.rcs.close.assert_called_once()


def test_real_client_servo_on_failure_logs_reason_and_response(device, caplog):
    device.rcs.servo.power_on_servos.side_effect = None
    device.rcs.servo.power_on_servos.return_value = PowerOnServosResponse(BAD, 123)
    assert script.main() == 1
    assert "サーボONが成功しませんでした。" in caplog.text
    assert f"status={BAD!r} timestamp=123" in caplog.text
    device.rcs.servo.power_off_servos.assert_not_called()
    device.rcs.close.assert_called_once()


def test_real_client_servo_off_transport_failure_logs_safe_reason(device, caplog):
    device.rcs.servo.power_off_servos.side_effect = YNXTransportError(
        "private transport message", api_name="test", grpc_status_name="PRIVATE_STATUS",
        grpc_status_code=99, details="private grpc details",
    )
    assert script.main() == 1
    assert "サーボOFF の通信に失敗しました" in caplog.text
    assert "status=None timestamp=None" in caplog.text
    assert "private" not in caplog.text and "PRIVATE_STATUS" not in caplog.text
    device.rcs.increment.stop_increment_move.assert_called_once()
    device.rcs.servo.power_off_servos.assert_called_once()
    device.rcs.close.assert_called_once()


def test_public_api_validation_error_logs_reason_and_metadata(device, caplog):
    config = deepcopy(device.config)
    config["robot"]["group_no"] = -1
    device.write(config)
    assert script.main() == 1
    assert "robot.group_no が不正です。YAMLを修正してください" in caplog.text
    assert "status=None timestamp=None" in caplog.text
    device.factory.assert_called_once()
    device.rcs.servo.power_on_servos.assert_called_once()
    device.rcs.servo.power_off_servos.assert_called_once()
    device.rcs.close.assert_called_once()


@pytest.mark.parametrize("where", ["mode", "alarms", "io"])
@pytest.mark.parametrize("kind", ["status", "transport", "interrupt"])
def test_guard_failure_has_no_servo_operations(device, where, kind):
    service = getattr(device.rcs, where)
    method = {"mode": "get_mode", "alarms": "get_alarm_error", "io": "get_io_status"}[where]
    mock = getattr(service, method)
    if kind == "status":
        mock.side_effect = None
        mock.return_value = response(BAD)
    elif kind == "transport":
        mock.side_effect = YNXTransportError("private", api_name="test", grpc_status_name=None,
                                             grpc_status_code=None, details=None)
    else:
        mock.side_effect = KeyboardInterrupt()
    assert script.main() == 1
    if kind == "interrupt":
        assert "on" not in names(device) and names(device).count("off") == 1
    else:
        assert "on" not in names(device) and "off" not in names(device)
    device.rcs.close.assert_called_once()


@pytest.mark.parametrize("kind,off", [("status", False), ("transport", True), ("interrupt", True)])
def test_on_request_boundary(device, caplog, kind, off):
    on = device.rcs.servo.power_on_servos
    if kind == "status":
        on.side_effect = None
        on.return_value = PowerOnServosResponse(BAD, 123)
    elif kind == "transport":
        on.side_effect = YNXTransportError("private", api_name="test", grpc_status_name=None,
                                           grpc_status_code=None, details=None)
    else:
        on.side_effect = KeyboardInterrupt()
    assert script.main() == 1
    assert device.rcs.servo.power_on_servos is on
    assert device.rcs.servo.power_off_servos.call_count == int(off)
    assert "start" not in names(device) and "stop" not in names(device)
    assert ("状態は不明" in caplog.text) == off
    device.rcs.close.assert_called_once()


@pytest.mark.parametrize("kind", ["status", "transport", "interrupt", "invalid_task"])
def test_start_failure_never_stops_but_turns_off(device, caplog, kind):
    start = device.rcs.increment.start_increment_move
    if kind == "status":
        start.side_effect = None
        start.return_value = response(BAD, task_no=42)
    elif kind == "invalid_task":
        start.side_effect = None
        start.return_value = response(OK, task_no=True)
    elif kind == "transport":
        start.side_effect = RuntimeError("private")
    else:
        start.side_effect = KeyboardInterrupt()
    assert script.main() == 1
    assert "stop" not in names(device)
    assert names(device)[-2:] == ["off", "close"]
    assert "状態は不明" in caplog.text
    assert "private" not in caplog.text


@pytest.mark.parametrize("where", ["set", "stop", "off"])
@pytest.mark.parametrize("kind", ["status", "transport", "interrupt"])
def test_failure_cleanup(device, where, kind, caplog):
    service = device.rcs.servo if where == "off" else device.rcs.increment
    method = {"set": "set_increment_move", "stop": "stop_increment_move", "off": "power_off_servos"}[where]
    mock = getattr(service, method)
    if kind == "status":
        mock.side_effect = None
        mock.return_value = response(BAD)
    elif kind == "transport":
        mock.side_effect = YNXTransportError("private", api_name="test", grpc_status_name=None,
                                             grpc_status_code=None, details=None)
    else:
        mock.side_effect = KeyboardInterrupt()
    assert script.main() == 1
    device.rcs.increment.stop_increment_move.assert_called_once()
    device.rcs.servo.power_off_servos.assert_called_once()
    device.rcs.close.assert_called_once()
    if where == "set":
        mock.assert_called_once()
    assert "状態は不明" in caplog.text
    assert "private" not in caplog.text


def test_close_failure_changes_exit_code(device):
    device.rcs.close.side_effect = RuntimeError("private")
    assert script.main() == 1
    device.rcs.close.assert_called_once()


def test_late_set_failure_stops_remaining_sets(device):
    mock = device.rcs.increment.set_increment_move
    original = mock.side_effect

    def fail_third(*args, **kwargs):
        if mock.call_count == 3:
            return response(BAD)
        return original(*args, **kwargs)

    mock.side_effect = fail_third
    assert script.main() == 1
    assert mock.call_count == 3
    assert names(device)[-3:] == ["stop", "off", "close"]


def test_interrupted_wait_still_stops_and_turns_off(device):
    device.monkeypatch.setattr(script.time, "sleep", Mock(side_effect=KeyboardInterrupt()))
    assert script.main() == 1
    assert names(device)[-4:] == ["set", "stop", "off", "close"]


@pytest.mark.parametrize("where", ["on", "start", "set", "stop", "off"])
def test_bool_status_is_not_success(device, where):
    servo = device.rcs.servo
    increment = device.rcs.increment
    mock = {
        "on": servo.power_on_servos,
        "start": increment.start_increment_move,
        "set": increment.set_increment_move,
        "stop": increment.stop_increment_move,
        "off": servo.power_off_servos,
    }[where]
    mock.side_effect = None
    status = StatusCode(True, "not integer")
    if where == "on":
        mock.return_value = PowerOnServosResponse(status, 123)
    else:
        mock.return_value = response(status, task_no=42) if where == "start" else response(status)
    assert script.main() == 1
    assert servo.power_off_servos.call_count == 1
    assert increment.stop_increment_move.call_count == (
        1 if where == "on" or where in ("set", "stop", "off") else 0
    )
    device.rcs.close.assert_called_once()
