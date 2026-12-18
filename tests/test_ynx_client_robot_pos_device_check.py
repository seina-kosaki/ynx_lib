import logging
import runpy
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call

import pytest
import yaml

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.types.common import StatusCode
from src.client.types.position import PositionType
from src.client.ynx_client import YNXError
from src.test_client.services import p_variable_check as script

NAMES = ("pulse", "base", "robot", "user", "tool")
METHODS = tuple(f"write_p_value_{name}" for name in NAMES)
SUCCESS = StatusCode(1, "STATUS_SUCCESS")
FAILURE = StatusCode(2, "STATUS_UNKNOWN_ERROR")


class Stream:
    def __init__(self):
        self.cancel = Mock()

    def __iter__(self):
        return iter([(SUCCESS, 15, [0.0] * 6, "info")])


@pytest.fixture
def device(tmp_path, monkeypatch, caplog):
    config = {
        "rpc_timeout_seconds": 5,
        "servo": {"remote_poll_interval_seconds": 1},
        "robot_pos_variable": {
            "tool_no": 0,
            "frame_aux_no": 3,
            "use_redundant_axis": False,
            "pos_config": {
                "side": "FRONT", "elbow": "UPPER", "flip": "NO_FLIP",
                "r180": "LESS_THAN_180", "t180": "LESS_THAN_180",
                "s180": "LESS_THAN_180", "ex1": False, "ex2": False,
            },
        },
    }
    path = tmp_path / "ynx.yaml"

    def write(settings):
        path.write_text(yaml.safe_dump(settings), encoding="utf-8")

    write(config)
    monkeypatch.setattr(script, "CONFIG_PATH", path)
    monkeypatch.setattr(script, "setup_logging", Mock())
    values = {}
    for index, name in enumerate(NAMES):
        no = index + 10
        position = [1, -2] if name == "pulse" else [float(index)] * 6
        values[name] = (no, position)
        monkeypatch.setattr(script, "NO" if name == "user" else f"{name.upper()}_NO", no, raising=False)
        monkeypatch.setattr(script, "POSITION" if name == "user" else f"{name.upper()}_POSITION", position, raising=False)
    client = Mock()
    stream = Stream()
    client.read_p_value.return_value = (SUCCESS, 14, [0.0] * 6, "info")
    client.read_p_value_stream.return_value = stream
    for index, name in enumerate(NAMES):
        getattr(client, METHODS[index]).return_value = (SUCCESS, 20 + index)
    factory = Mock(return_value=client)
    monkeypatch.setattr(script, "YNXClient", factory)
    caplog.set_level(logging.INFO)
    return SimpleNamespace(config=config, write=write, values=values,
                           client=client, factory=factory, monkeypatch=monkeypatch)


def test_success_order_arguments_logs_and_close(device, caplog):
    assert script.main() == 0
    device.factory.assert_called_once_with(script.CONFIG_PATH)
    assert device.client.mock_calls == [
        call.read_p_value(device.values["user"][0]),
        call.read_p_value_stream(device.values["user"][0], rate=None, timeout=5),
        *[getattr(call, method)(*device.values[name])
          for method, name in zip(METHODS, NAMES)],
        call.close(),
    ]
    for index, name in enumerate(NAMES):
        assert METHODS[index] in caplog.text
        assert f"timestamp: {20 + index}" in caplog.text
    assert repr(SUCCESS) in caplog.text
    assert "安全" in caplog.text
    device.client.read_p_value_stream.return_value.cancel.assert_called_once()


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("bad", [None, True, 2**31, -(2**31) - 1, 1.0])
def test_number_validation_is_delegated_to_api(device, name, bad):
    device.monkeypatch.setattr(script, "NO" if name == "user" else f"{name.upper()}_NO", bad)
    assert script.main() == 0
    getattr(device.client, f"write_p_value_{name}").assert_called_once_with(
        bad, device.values[name][1]
    )
    device.client.close.assert_called_once()


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("bad", [None, (1, 2), [True], [2**31], [0.0] * 5])
def test_position_validation_is_delegated_to_api(device, name, bad):
    device.monkeypatch.setattr(script, "POSITION" if name == "user" else f"{name.upper()}_POSITION", bad)
    assert script.main() == 0
    getattr(device.client, f"write_p_value_{name}").assert_called_once_with(
        device.values[name][0], bad
    )
    device.client.close.assert_called_once()


@pytest.mark.parametrize("name", ["base", "robot", "user", "tool"])
@pytest.mark.parametrize("bad_element", [0, True, "0"])
def test_cartesian_element_validation_is_delegated_to_api(device, name, bad_element):
    position = [0.0] * 5 + [bad_element]
    device.monkeypatch.setattr(script, "POSITION" if name == "user" else f"{name.upper()}_POSITION", position)
    assert script.main() == 0
    getattr(device.client, f"write_p_value_{name}").assert_called_once_with(
        device.values[name][0], position
    )


@pytest.mark.parametrize("change", [
    {"tool_no": None}, {"tool_no": True}, {"tool_no": 2**31},
    {"frame_aux_no": True}, {"frame_aux_no": -(2**31) - 1},
    {"use_redundant_axis": None}, {"use_redundant_axis": "false"},
    {"use_redundant_axis": True}, {"use_redundant_axis": True, "aux": 1},
    {"pos_config": None}, {"pos_config": {}},
    {"pos_config": {"side": "INVALID"}},
    {"pos_config": {"unexpected": True}},
])
def test_yaml_validation_is_delegated_to_client(device, change):
    config = deepcopy(device.config)
    config["robot_pos_variable"].update(change)
    device.write(config)
    assert script.main() == 0
    device.factory.assert_called_once_with(script.CONFIG_PATH)
    device.client.write_p_value_tool.assert_called_once()
    device.client.close.assert_called_once()


@pytest.mark.parametrize("key", ["side", "elbow", "flip", "r180", "t180", "s180", "ex1", "ex2"])
@pytest.mark.parametrize("missing", [False, True])
def test_pose_setting_validation_is_delegated_to_client(device, key, missing):
    config = deepcopy(device.config)
    pose = config["robot_pos_variable"]["pos_config"]
    if missing:
        del pose[key]
    else:
        pose[key] = 1
    device.write(config)
    assert script.main() == 0
    device.factory.assert_called_once_with(script.CONFIG_PATH)
    device.client.close.assert_called_once()


@pytest.mark.parametrize("path", ["missing_section", "missing_timeout", "missing_file"])
def test_common_config_validation_is_delegated_to_client(device, path):
    config = deepcopy(device.config)
    if path == "missing_file":
        device.monkeypatch.setattr(script, "CONFIG_PATH", script.CONFIG_PATH.parent / "missing.yaml")
    else:
        del config["robot_pos_variable" if path == "missing_section" else "rpc_timeout_seconds"]
        device.write(config)
    assert script.main() == 0
    device.factory.assert_called_once_with(script.CONFIG_PATH)
    device.client.close.assert_called_once()


def test_allowed_extremes_empty_pulse_nonfinite_and_enabled_aux(device):
    config = deepcopy(device.config)
    config["robot_pos_variable"].update({
        "tool_no": -(2**31), "frame_aux_no": 2**31 - 1,
        "use_redundant_axis": True, "aux": float("inf"),
    })
    device.write(config)
    device.monkeypatch.setattr(script, "PULSE_POSITION", [])
    device.monkeypatch.setattr(script, "BASE_POSITION", [float("nan")] * 6)
    assert script.main() == 0


@pytest.mark.parametrize("index", range(5))
@pytest.mark.parametrize("kind", ["status", "validation", "api_error", "transport", "direct_transport", "interrupt", "unexpected"])
def test_write_status_continues_and_exceptions_stop(device, caplog, index, kind):
    if kind == "status":
        failure = (FAILURE, 88)
    elif kind == "transport":
        cause = YNXTransportError("通信失敗", api_name="test", grpc_status_name=None,
                                  grpc_status_code=None, details=None)
        failure = YNXError("通信失敗")
        failure.__cause__ = cause
    elif kind == "direct_transport":
        failure = YNXTransportError("通信失敗", api_name="test", grpc_status_name=None,
                                    grpc_status_code=None, details=None)
    elif kind == "validation":
        failure = YNXValidationError("入力不正")
    elif kind == "api_error":
        failure = YNXError("API失敗", status=FAILURE, timestamp=88)
    elif kind == "interrupt":
        failure = KeyboardInterrupt()
    else:
        failure = RuntimeError("private details")
    target = getattr(device.client, METHODS[index])
    if kind == "status":
        target.return_value = failure
    else:
        target.side_effect = failure
    assert script.main() == 1
    expected_count = len(METHODS) if kind == "status" else index + 1
    assert device.client.mock_calls == [
        call.read_p_value(device.values["user"][0]),
        call.read_p_value_stream(device.values["user"][0], rate=None, timeout=5),
        *[getattr(call, method)(*device.values[name])
          for method, name in zip(METHODS[:expected_count], NAMES[:expected_count])],
        call.close(),
    ]
    assert METHODS[index] in caplog.text
    assert "private details" not in caplog.text
    if kind == "status":
        assert repr(FAILURE) in caplog.text and "timestamp: 88" in caplog.text
        assert "書き込み結果が不明" not in caplog.text
    elif kind in ("validation", "api_error"):
        assert "書き込み結果が不明" not in caplog.text
        if kind == "api_error":
            assert repr(FAILURE) in caplog.text and "timestamp=88" in caplog.text
    else:
        assert "書き込み結果が不明" in caplog.text


@pytest.mark.parametrize("method", ["read_p_value", "read_p_value_stream"])
def test_read_failure_stops_before_writes_and_closes(device, caplog, method):
    getattr(device.client, method).side_effect = YNXTransportError(
        "通信失敗", api_name="test", grpc_status_name="UNAVAILABLE",
        grpc_status_code=14, details=None,
    )
    assert script.main() == 1
    for write in METHODS:
        getattr(device.client, write).assert_not_called()
    device.client.close.assert_called_once()
    assert "通信" in caplog.text


def test_failed_read_status_is_logged_and_writes_continue(device, caplog):
    device.client.read_p_value.return_value = (FAILURE, 87, None, None)
    assert script.main() == 1
    device.client.write_p_value_tool.assert_called_once()
    device.client.close.assert_called_once()
    assert repr(FAILURE) in caplog.text and "timestamp: 87" in caplog.text


@pytest.mark.parametrize("error", [None, YNXTransportError(
    "通信失敗", api_name="test", grpc_status_name="UNAVAILABLE",
    grpc_status_code=14, details=None,
)])
def test_empty_or_broken_stream_stops_writes_and_cancels(device, error):
    stream = MagicMock()
    if error is None:
        stream.__iter__.return_value = iter(())
    else:
        stream.__iter__.side_effect = error
    device.client.read_p_value_stream.return_value = stream
    assert script.main() == 1
    for method in METHODS:
        getattr(device.client, method).assert_not_called()
    stream.cancel.assert_called_once()
    device.client.close.assert_called_once()


def test_stream_rate_is_delegated_to_api(device):
    device.monkeypatch.setattr(script, "RATE", 251)
    assert script.main() == 0
    device.client.read_p_value_stream.assert_called_once_with(
        device.values["user"][0], rate=251, timeout=5
    )


@pytest.mark.parametrize("failure", [YNXError("接続失敗"), KeyboardInterrupt()])
def test_initialization_failure(device, caplog, failure):
    device.factory.side_effect = failure
    assert script.main() == 1
    assert device.client.mock_calls == []
    assert "初期化" in caplog.text


@pytest.mark.parametrize("failure", [YNXError("終了失敗", status=FAILURE, timestamp=99),
                                     RuntimeError(), KeyboardInterrupt()])
def test_close_failure(device, caplog, failure):
    device.client.close.side_effect = failure
    assert script.main() == 1
    assert device.client.close.call_count == 1
    assert "接続終了" in caplog.text
    if isinstance(failure, YNXError):
        assert repr(FAILURE) in caplog.text and "timestamp=99" in caplog.text


def test_real_client_with_mocked_low_level(device, monkeypatch):
    from src.client import ynx_client
    from src.client.services.variable import GetRobotPosVariableResponse, SetRobotPosVariableResponse

    low = Mock()
    low.variables.set_robot_pos_variable.return_value = SetRobotPosVariableResponse(SUCCESS, 12)
    low.variables.get_robot_pos_variable.return_value = GetRobotPosVariableResponse(
        SUCCESS, 14, [0.0] * 6, "info"
    )
    stream = MagicMock()
    stream.__iter__.return_value = iter([(SUCCESS, 15, [0.0] * 6, "info")])
    low.variables.get_robot_pos_variable_stream.return_value = stream
    monkeypatch.setattr(ynx_client, "RCSClient", Mock(return_value=low))
    monkeypatch.setattr(script, "YNXClient", ynx_client.YNXClient)
    assert script.main() == 0
    calls = low.variables.set_robot_pos_variable.call_args_list
    assert [item.args[1] for item in calls] == [
        PositionType.PULSE, PositionType.BASE,
        PositionType.ROBOT, PositionType.USER, PositionType.TOOL,
    ]
    assert [item.args[0] for item in calls] == [device.values[n][0] for n in NAMES]
    assert [item.args[2].pos for item in calls] == [device.values[n][1] for n in NAMES]
    assert all(item.args[3] == 0 and item.kwargs == {"frame_aux_no": 3, "timeout": 5}
               for item in calls)
    low.close.assert_called_once_with()


def test_real_client_rejects_bad_common_config_before_low_level_creation(
    device, monkeypatch, caplog
):
    from src.client import ynx_client

    config = deepcopy(device.config)
    config["rpc_timeout_seconds"] = 0
    device.write(config)
    low_factory = Mock()
    monkeypatch.setattr(ynx_client, "RCSClient", low_factory)
    monkeypatch.setattr(script, "YNXClient", ynx_client.YNXClient)
    assert script.main() == 1
    low_factory.assert_not_called()
    assert "初期化" in caplog.text
    assert "rpc_timeout_seconds" in caplog.text


@pytest.mark.parametrize("case,expected", [
    ("pose", [PositionType.PULSE]),
    ("frame", [PositionType.PULSE, PositionType.BASE, PositionType.ROBOT]),
])
def test_real_client_checks_settings_at_write_with_mocked_low_level(
    device, monkeypatch, caplog, case, expected
):
    from src.client import ynx_client
    from src.client.services.variable import GetRobotPosVariableResponse, SetRobotPosVariableResponse

    config = deepcopy(device.config)
    if case == "pose":
        config["robot_pos_variable"]["pos_config"]["side"] = "INVALID"
    else:
        del config["robot_pos_variable"]["frame_aux_no"]
    device.write(config)
    low = Mock()
    low.variables.get_robot_pos_variable.return_value = GetRobotPosVariableResponse(
        SUCCESS, 14, [0.0] * 6, "info"
    )
    stream = MagicMock()
    stream.__iter__.return_value = iter([(SUCCESS, 15, [0.0] * 6, "info")])
    low.variables.get_robot_pos_variable_stream.return_value = stream
    low.variables.set_robot_pos_variable.return_value = SetRobotPosVariableResponse(SUCCESS, 12)
    monkeypatch.setattr(ynx_client, "RCSClient", Mock(return_value=low))
    monkeypatch.setattr(script, "YNXClient", ynx_client.YNXClient)

    assert script.main() == 1
    assert [item.args[1] for item in low.variables.set_robot_pos_variable.call_args_list] == expected
    assert ("pos_config.side" if case == "pose" else "frame_aux_no") in caplog.text
    assert "書き込み結果が不明" not in caplog.text
    stream.cancel.assert_called_once()
    low.close.assert_called_once()


def test_direct_entry_missing_input_closes_client(device, monkeypatch):
    from src import logging_config
    from src.client import ynx_client

    factory = Mock()
    monkeypatch.setattr(ynx_client, "YNXClient", factory)
    monkeypatch.setattr(logging_config, "setup_logging", Mock())
    with pytest.raises(SystemExit) as result:
        runpy.run_path(script.__file__, run_name="__main__")
    assert result.value.code == 1
    factory.assert_called_once()
    factory.return_value.read_p_value.assert_not_called()
    factory.return_value.close.assert_called_once()
