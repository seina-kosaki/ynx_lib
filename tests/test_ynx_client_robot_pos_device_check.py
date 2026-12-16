import logging
import runpy
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest
import yaml

from src.client.exceptions import YNXTransportError
from src.client.types.common import StatusCode
from src.client.ynx_client import YNXError
from src.test_client import robot_pos_variable_check as script


NAMES = ("pulse", "base", "robot", "tool")
SUCCESS = StatusCode(1, "STATUS_SUCCESS")
FAILURE = StatusCode(2, "STATUS_UNKNOWN_ERROR")


@pytest.fixture
def device(tmp_path, monkeypatch, caplog):
    config = {
        "rpc_timeout_seconds": 5,
        "servo": {"remote_poll_interval_seconds": 1},
        "robot_pos_variable": {
            "tool_no": 0,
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
        monkeypatch.setattr(script, f"{name.upper()}_NO", no)
        monkeypatch.setattr(script, f"{name.upper()}_POSITION", position)
    client = Mock()
    for index, name in enumerate(NAMES):
        getattr(client, f"set_robot_pos_{name}").return_value = (SUCCESS, 20 + index)
    factory = Mock(return_value=client)
    monkeypatch.setattr(script, "YNXClient", SimpleNamespace(_from_config=factory))
    caplog.set_level(logging.INFO)
    return SimpleNamespace(config=config, write=write, values=values,
                           client=client, factory=factory, monkeypatch=monkeypatch)


def test_success_order_arguments_logs_and_close(device, caplog):
    assert script.main() == 0
    device.factory.assert_called_once_with((5, 1, None, {}, device.config["robot_pos_variable"]))
    assert device.client.mock_calls == [
        *[getattr(call, f"set_robot_pos_{name}")(*device.values[name]) for name in NAMES],
        call.close(),
    ]
    for index, name in enumerate(NAMES):
        assert f"set_robot_pos_{name}" in caplog.text
        assert f"timestamp={20 + index}" in caplog.text
    assert repr(SUCCESS) in caplog.text


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("bad", [None, True, 2**31, -(2**31) - 1, 1.0])
def test_invalid_numbers_stop_before_connection(device, caplog, name, bad):
    device.monkeypatch.setattr(script, f"{name.upper()}_NO", bad)
    assert script.main() == 1
    device.factory.assert_not_called()
    assert f"set_robot_pos_{name}" in caplog.text and "事前検証" in caplog.text


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("bad", [None, (1, 2), [True], [2**31], [0.0] * 5])
def test_invalid_positions_stop_before_connection(device, name, bad):
    device.monkeypatch.setattr(script, f"{name.upper()}_POSITION", bad)
    assert script.main() == 1
    device.factory.assert_not_called()


@pytest.mark.parametrize("name", ["base", "robot", "tool"])
@pytest.mark.parametrize("bad_element", [0, True, "0"])
def test_invalid_cartesian_element_stops_before_connection(device, name, bad_element):
    device.monkeypatch.setattr(script, f"{name.upper()}_POSITION", [0.0] * 5 + [bad_element])
    assert script.main() == 1
    device.factory.assert_not_called()


@pytest.mark.parametrize("change", [
    {"tool_no": None}, {"tool_no": True}, {"tool_no": 2**31},
    {"frame_aux_no": True}, {"frame_aux_no": -(2**31) - 1},
    {"use_redundant_axis": None}, {"use_redundant_axis": "false"},
    {"use_redundant_axis": True}, {"use_redundant_axis": True, "aux": 1},
    {"pos_config": None}, {"pos_config": {}},
    {"pos_config": {"side": "INVALID"}},
    {"pos_config": {"unexpected": True}},
])
def test_invalid_yaml_stops_before_connection(device, change):
    config = deepcopy(device.config)
    config["robot_pos_variable"].update(change)
    device.write(config)
    assert script.main() == 1
    device.factory.assert_not_called()


@pytest.mark.parametrize("key", ["side", "elbow", "flip", "r180", "t180", "s180", "ex1", "ex2"])
@pytest.mark.parametrize("missing", [False, True])
def test_each_pose_setting_is_checked_before_connection(device, key, missing):
    config = deepcopy(device.config)
    pose = config["robot_pos_variable"]["pos_config"]
    if missing:
        del pose[key]
    else:
        pose[key] = 1
    device.write(config)
    assert script.main() == 1
    device.factory.assert_not_called()


@pytest.mark.parametrize("path", ["missing_section", "missing_timeout", "missing_file"])
def test_invalid_common_config_stops_before_connection(device, path):
    config = deepcopy(device.config)
    if path == "missing_file":
        device.monkeypatch.setattr(script, "CONFIG_PATH", script.CONFIG_PATH.parent / "missing.yaml")
    else:
        del config["robot_pos_variable" if path == "missing_section" else "rpc_timeout_seconds"]
        device.write(config)
    assert script.main() == 1
    device.factory.assert_not_called()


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


@pytest.mark.parametrize("index", range(4))
@pytest.mark.parametrize("kind", ["status", "transport", "interrupt", "unexpected"])
def test_failure_stops_later_calls_and_closes(device, caplog, index, kind):
    if kind == "status":
        failure = YNXError("応答失敗", status=FAILURE, timestamp=88)
    elif kind == "transport":
        cause = YNXTransportError("通信失敗", api_name="test", grpc_status_name=None,
                                  grpc_status_code=None, details=None)
        failure = YNXError("通信失敗")
        failure.__cause__ = cause
    elif kind == "interrupt":
        failure = KeyboardInterrupt()
    else:
        failure = RuntimeError("private details")
    getattr(device.client, f"set_robot_pos_{NAMES[index]}").side_effect = failure
    assert script.main() == 1
    assert device.client.mock_calls == [
        *[getattr(call, f"set_robot_pos_{name}")(*device.values[name])
          for name in NAMES[:index + 1]],
        call.close(),
    ]
    assert f"set_robot_pos_{NAMES[index]}" in caplog.text
    assert "private details" not in caplog.text
    if kind == "status":
        assert repr(FAILURE) in caplog.text and "timestamp=88" in caplog.text
    else:
        assert "書き込み結果が不明" in caplog.text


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

    low = Mock()
    low.variables.set_robot_pos_variable.return_value = SimpleNamespace(status=SUCCESS, timestamp=12)
    monkeypatch.setattr(ynx_client, "RCSClient", Mock(return_value=low))
    monkeypatch.setattr(script, "YNXClient", ynx_client.YNXClient)
    assert script.main() == 0
    calls = low.variables.set_robot_pos_variable.call_args_list
    assert [item.args[1] for item in calls] == [
        script.PositionType.PULSE, script.PositionType.BASE,
        script.PositionType.ROBOT, script.PositionType.TOOL,
    ]
    assert [item.args[0] for item in calls] == [device.values[n][0] for n in NAMES]
    assert [item.args[2].pos for item in calls] == [device.values[n][1] for n in NAMES]
    assert all(item.args[3] == 0 and item.kwargs == {"frame_aux_no": None, "timeout": 5}
               for item in calls)
    low.close.assert_called_once_with()


def test_yaml_change_after_validation_uses_validated_snapshot(device, monkeypatch):
    from src.client import ynx_client

    low = Mock()
    low.variables.set_robot_pos_variable.return_value = SimpleNamespace(status=SUCCESS, timestamp=12)
    connect = Mock(return_value=low)
    monkeypatch.setattr(ynx_client, "RCSClient", connect)
    monkeypatch.setattr(script, "YNXClient", ynx_client.YNXClient)
    validate = script._validate
    load = Mock(wraps=script._load_config)
    monkeypatch.setattr(script, "_load_config", load)

    def validate_then_change(operations, config):
        validate(operations, config)
        changed = deepcopy(device.config)
        changed["rpc_timeout_seconds"] = 99
        changed["robot_pos_variable"].update({"tool_no": 7, "pos_config": {}})
        device.write(changed)

    monkeypatch.setattr(script, "_validate", validate_then_change)
    assert script.main() == 0
    load.assert_called_once_with(script.CONFIG_PATH)
    connect.assert_called_once_with()
    calls = low.variables.set_robot_pos_variable.call_args_list
    assert len(calls) == 4
    assert all(item.args[3] == 0 and item.kwargs["timeout"] == 5 for item in calls)
    assert all(item.args[2].pos_config.side.name == "FRONT" for item in calls[1:])
    low.close.assert_called_once_with()


def test_invalid_snapshot_stops_before_connection_even_if_yaml_is_fixed(device, monkeypatch):
    from src.client import ynx_client

    invalid = deepcopy(device.config)
    invalid["robot_pos_variable"]["pos_config"] = {}
    device.write(invalid)
    load = script._load_config

    def load_then_fix(path):
        snapshot = load(path)
        device.write(device.config)
        return snapshot

    connect = Mock()
    monkeypatch.setattr(script, "_load_config", load_then_fix)
    monkeypatch.setattr(script, "YNXClient", ynx_client.YNXClient)
    monkeypatch.setattr(ynx_client, "RCSClient", connect)
    assert script.main() == 1
    connect.assert_not_called()


def test_direct_entry_defaults_never_connect(device, monkeypatch):
    from src.client import ynx_client
    from src import logging_config

    factory = Mock()
    monkeypatch.setattr(ynx_client, "YNXClient", factory)
    monkeypatch.setattr(logging_config, "setup_logging", Mock())
    with pytest.raises(SystemExit) as result:
        runpy.run_path(script.__file__, run_name="__main__")
    assert result.value.code == 1
    factory._from_config.assert_not_called()
