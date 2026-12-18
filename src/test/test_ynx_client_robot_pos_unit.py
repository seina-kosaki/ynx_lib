from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from src.gen import timestamp_pb2, variable_api_pb2
from src.client import ynx_client
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.variable import VariableAPI
from src.client.types.common import StatusCode
from src.client.types.position import PosConfigSide


@pytest.fixture
def position_client(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[2] / "configs" / "ynx.yaml"
    config = yaml.safe_load(source.read_text(encoding="utf-8"))
    # configs/ynx.yamlは実機確認用の設備依存設定である。単体テストは契約のYAML例
    # （docs/contracts/ynx-lib-api.md）と同じくframe_aux_no未設定を前提とする。
    config["robot"].pop("frame_aux_no", None)
    api = object.__new__(VariableAPI)
    api.stub = Mock()
    api.stub.SetRobotPosVariable.return_value = variable_api_pb2.SetRobotPosVariableResponse(
        status=1, timestamp=timestamp_pb2.Timestamp(time=123)
    )
    services = ("alarms", "io", "jobs", "mode", "monitor", "motion", "servo",
                "increment", "target", "system")
    low = SimpleNamespace(**{name: Mock() for name in services}, variables=api, close=Mock())
    monkeypatch.setattr(ynx_client, "RCSClient", lambda: low)

    def create(settings=None):
        path = tmp_path / "ynx.yaml"
        path.write_text(yaml.safe_dump(config if settings is None else settings), encoding="utf-8")
        return ynx_client.YNXClient(path)

    return create, config, api


@pytest.mark.parametrize("kind", ["pulse", "base", "robot", "user", "tool"])
def test_position_types_and_proto_requests(position_client, kind):
    create, _, api = position_client
    client = create()
    position = [1, 2] if kind == "pulse" else [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    kwargs = {"frame_aux_no": 8} if kind == "user" else {}
    assert getattr(client, f"write_p_value_{kind}")(10, position, **kwargs) == (
        StatusCode(1, "STATUS_SUCCESS"), 123
    )
    request = api.stub.SetRobotPosVariable.call_args.args[0]
    assert request.no == 10 and request.tool_no == 0
    assert request.WhichOneof("pos") == kind
    assert api.stub.SetRobotPosVariable.call_args.kwargs["timeout"] == 5
    assert request.HasField("frame_aux_no") == (kind == "user")
    if kind == "pulse":
        assert list(request.pulse.pos) == position
    else:
        data = getattr(request, kind)
        assert data.aux == 0.0
        assert data.pos_config.side == 1
        assert data.pos_config.elbow == 1
        assert data.pos_config.flip == 2
        assert (data.pos_config.r180, data.pos_config.t180, data.pos_config.s180) == (1, 1, 1)
        assert not data.pos_config.ex1 and not data.pos_config.ex2
        assert [data.pos.point.x, data.pos.point.y, data.pos.point.z,
                data.pos.orient.rx, data.pos.orient.ry, data.pos.orient.rz] == position


def test_integer_cartesian_position_is_converted_without_mutation(position_client):
    create, _, api = position_client
    position = [1, 2.5, 3, 4, 5, 6]
    original = position.copy()
    create().write_p_value_base(10, position)
    point = api.stub.SetRobotPosVariable.call_args.args[0].base.pos.point
    assert (point.x, point.y, point.z) == (1.0, 2.5, 3.0)
    assert position == original and type(position[0]) is int


@pytest.mark.parametrize("kind", ["base", "robot", "user", "tool"])
def test_numeric_cartesian_and_aux_overrides(position_client, kind):
    create, config, api = position_client
    config["robot"]["use_redundant_axis"] = True
    config["robot"]["aux"] = 0
    client = create(config)
    position = [1, 2.5, 3, 4, 5, 6]
    frame = {"frame_aux_no": 1} if kind == "user" else {}
    getattr(client, f"write_p_value_{kind}")(1, position, aux=2, **frame)
    item = getattr(api.stub.SetRobotPosVariable.call_args.args[0], kind)
    assert item.aux == 2.0 and item.pos.point.x == 1.0 and item.pos.point.y == 2.5
    assert type(position[0]) is int
    for bad in (True, "1", 10**400):
        api.stub.SetRobotPosVariable.reset_mock()
        with pytest.raises(YNXValidationError):
            getattr(client, f"write_p_value_{kind}")(1, position, aux=bad, **frame)
        api.stub.SetRobotPosVariable.assert_not_called()
        with pytest.raises(YNXValidationError):
            getattr(client, f"write_p_value_{kind}")(1, [bad] + position[1:], **frame)
        api.stub.SetRobotPosVariable.assert_not_called()


@pytest.mark.parametrize("bad", [True, "1", 10**400])
def test_invalid_numeric_yaml_aux_rejected_before_rpc(position_client, bad):
    create, config, api = position_client
    config["robot"].update(use_redundant_axis=True, aux=bad)
    with pytest.raises(ynx_client.YNXError, match="aux"):
        create(config).write_p_value_base(1, [0] * 6)
    api.stub.SetRobotPosVariable.assert_not_called()


def test_partial_overrides_and_unchanged_defaults(position_client):
    create, config, api = position_client
    client = create()
    position = [0.0] * 6
    original = deepcopy(client._robot_pos_config)
    client.write_p_value_user(2, position, tool_no=2, frame_aux_no=3,
                              pos_config={"side": "BACK", "ex1": True}, timeout=2.5)
    request = api.stub.SetRobotPosVariable.call_args.args[0]
    assert (request.tool_no, request.frame_aux_no) == (2, 3)
    assert request.user.pos_config.side == PosConfigSide.BACK
    assert request.user.pos_config.ex1 and request.user.pos_config.elbow == 1
    assert api.stub.SetRobotPosVariable.call_args.kwargs["timeout"] == 2.5
    assert client._robot_pos_config == original == config["robot"]
    client.write_p_value_base(3, position)
    assert api.stub.SetRobotPosVariable.call_args.args[0].base.pos_config.side == PosConfigSide.FRONT


def test_yaml_tool_and_user_frame_and_per_call_override(position_client):
    create, config, api = position_client
    config["robot"].update({"tool_no": 5, "frame_aux_no": 9})
    client = create(config)
    client.write_p_value_user(1, [0.0] * 6)
    request = api.stub.SetRobotPosVariable.call_args.args[0]
    assert (request.tool_no, request.frame_aux_no) == (5, 9)
    client.write_p_value_user(1, [0.0] * 6, tool_no=0, frame_aux_no=0)
    request = api.stub.SetRobotPosVariable.call_args.args[0]
    assert (request.tool_no, request.frame_aux_no) == (0, 0)
    assert request.HasField("frame_aux_no")


def test_missing_section_only_blocks_new_methods(position_client):
    create, config, api = position_client
    del config["robot"]
    client = create(config)
    client.servo_service.power_off_servos.return_value = SimpleNamespace(
        status=StatusCode(1, "STATUS_SUCCESS"), timestamp=5
    )
    assert client.servo_off() == (StatusCode(1, "STATUS_SUCCESS"), 5)
    client.write_p_value_pulse(1, [1], tool_no=0)


def test_incomplete_settings_can_be_overridden_and_pulse_ignores_cartesian(position_client):
    create, config, api = position_client
    config["robot"] = {"pos_config": {"side": "invalid"}, "use_redundant_axis": "invalid"}
    client = create(config)
    client.write_p_value_pulse(1, [1], tool_no=4)
    assert api.stub.SetRobotPosVariable.call_args.args[0].tool_no == 4
    config["robot"] = {"use_redundant_axis": True}
    client = create(config)
    overrides = {"side": "BACK", "elbow": "UPPER", "flip": "NO_FLIP",
                 "r180": "LESS_THAN_180", "t180": "LESS_THAN_180",
                 "s180": "LESS_THAN_180", "ex1": False, "ex2": False}
    client.write_p_value_base(1, [0.0] * 6, tool_no=4, aux=1.5, pos_config=overrides)
    assert api.stub.SetRobotPosVariable.call_args.args[0].base.aux == 1.5


def test_redundant_axis_values_and_conflicts(position_client):
    create, config, api = position_client
    client = create()
    with pytest.raises(YNXValidationError, match="aux"):
        client.write_p_value_base(1, [0.0] * 6, aux=1.5)
    api.stub.SetRobotPosVariable.assert_not_called()
    config["robot"]["use_redundant_axis"] = True
    config["robot"].pop("aux", None)
    client = create(config)
    with pytest.raises(ynx_client.YNXError, match="aux"):
        client.write_p_value_base(1, [0.0] * 6)
    config["robot"]["aux"] = 2.5
    client = create(config)
    client.write_p_value_base(1, [0.0] * 6)
    assert api.stub.SetRobotPosVariable.call_args.args[0].base.aux == 2.5
    client.write_p_value_base(1, [0.0] * 6, aux=3.5)
    assert api.stub.SetRobotPosVariable.call_args.args[0].base.aux == 3.5
    with pytest.raises(YNXValidationError, match="aux"):
        client.write_p_value_base(1, [0.0] * 6, aux=True)


@pytest.mark.parametrize("change", [
    {"tool_no": True},
    {"frame_aux_no": "1"},
    {"use_redundant_axis": "false"},
    {"pos_config": {"side": "INVALID"}},
    {"pos_config": {"unknown": "FRONT"}},
])
def test_invalid_yaml_is_rejected_at_call(position_client, change):
    create, config, api = position_client
    config["robot"].update(change)
    client = create(config)
    with pytest.raises(ynx_client.YNXError):
        client.write_p_value_base(1, [0.0] * 6)
    api.stub.SetRobotPosVariable.assert_not_called()


@pytest.mark.parametrize("kwargs", [
    {"tool_no": True}, {"frame_aux_no": "1"},
    {"pos_config": {"side": "INVALID"}}, {"pos_config": {"extra": True}},
    {"pos_config": {"ex1": 1}}, {"pos_config": []}, {"timeout": True},
])
def test_invalid_arguments_are_not_sent(position_client, kwargs):
    create, _, api = position_client
    with pytest.raises(YNXValidationError):
        create().write_p_value_base(1, [0.0] * 6, **kwargs)
    api.stub.SetRobotPosVariable.assert_not_called()


def test_missing_frame_and_invalid_position_are_not_sent(position_client):
    create, _, api = position_client
    client = create()
    with pytest.raises(ynx_client.YNXError, match="frame_aux_no"):
        client.write_p_value_user(1, [0.0] * 6)
    with pytest.raises(YNXValidationError):
        client.write_p_value_base(1, [True, 0, 0, 0, 0, 0])
    with pytest.raises(YNXValidationError):
        client.write_p_value_pulse(1, [True])
    api.stub.SetRobotPosVariable.assert_not_called()


@pytest.mark.parametrize("kind", ["pulse", "base", "robot", "user", "tool"])
@pytest.mark.parametrize("failure", ["status", "transport"])
def test_status_and_transport_errors(position_client, failure, kind):
    create, _, api = position_client
    client = create()
    if failure == "status":
        api.stub.SetRobotPosVariable.return_value = variable_api_pb2.SetRobotPosVariableResponse(
            status=2, timestamp=timestamp_pb2.Timestamp(time=456)
        )
    else:
        client.variables_service = Mock()
        client.variables_service.set_robot_pos_variable.side_effect = YNXTransportError(
            "通信失敗", api_name="test", grpc_status_name=None, grpc_status_code=None, details=None
        )
    method = getattr(client, f"write_p_value_{kind}")
    position = [1] if kind == "pulse" else [0.0] * 6
    kwargs = {"frame_aux_no": 1} if kind == "user" else {}
    if failure == "status":
        result = method(1, position, **kwargs)
        assert result.status.code == 2 and result.timestamp == 456
    else:
        with pytest.raises(ynx_client.YNXError) as error:
            method(1, position, **kwargs)
        assert isinstance(error.value.__cause__, YNXTransportError)


@pytest.mark.parametrize("kind", ["base", "robot", "user", "tool"])
def test_redundant_axis_per_call_override(position_client, kind):
    create, config, api = position_client
    config["robot"]["aux"] = 2.5
    client = create(config)
    method = getattr(client, f"write_p_value_{kind}")
    frame = {"frame_aux_no": 1} if kind == "user" else {}
    method(1, [0.0] * 6, use_redundant_axis=True, **frame)
    assert getattr(api.stub.SetRobotPosVariable.call_args.args[0], kind).aux == 2.5
    method(1, [0.0] * 6, use_redundant_axis=False, **frame)
    assert getattr(api.stub.SetRobotPosVariable.call_args.args[0], kind).aux == 0.0
    with pytest.raises(YNXValidationError):
        method(1, [0.0] * 6, use_redundant_axis=1, **frame)


def test_legacy_merge_and_shared_frame(position_client):
    create, config, api = position_client
    robot = config.pop("robot")
    config["robot_pos_variable"] = {"tool_no": robot["tool_no"], "pos_config": {"side": "FRONT"}}
    config["increment_move_set"].update(robot)
    config["robot"] = {"frame_aux_no": 7, "aux": None}
    client = create(config)
    client.write_p_value_user(1, [0.0] * 6)
    request = api.stub.SetRobotPosVariable.call_args.args[0]
    assert request.frame_aux_no == 7
    assert client._robot_pos_config["pos_config"] == robot["pos_config"]


@pytest.mark.parametrize("left,right", [
    ("robot", "robot_pos_variable"),
    ("robot", "increment_move_set"),
    ("robot_pos_variable", "increment_move_set"),
])
@pytest.mark.parametrize("key,first,second", [
    ("tool_no", 1, 2),
    ("use_redundant_axis", False, 0),
    ("pos_config", {"side": "FRONT"}, {"side": "BACK"}),
    ("pos_config", {"ex1": False}, {"ex1": None}),
])
def test_shared_config_conflict_before_connection(position_client, monkeypatch, left, right, key, first, second):
    create, config, _ = position_client
    config.pop("robot")
    config["increment_move_set"] = {}
    config.setdefault(left, {})[key] = first
    config.setdefault(right, {})[key] = second
    factory = Mock()
    monkeypatch.setattr(ynx_client, "RCSClient", factory)
    with pytest.raises(ynx_client.YNXError, match="競合"):
        create(config)
    factory.assert_not_called()


@pytest.mark.parametrize("section,value", [
    ("robot", None), ("monitor", []), ("increment_move_set", 3),
    ("robot_pos_variable", "bad"), ("robot.pos_config", None),
])
def test_structural_errors_before_connection(position_client, monkeypatch, section, value):
    create, config, _ = position_client
    if section == "robot.pos_config":
        config["robot"]["pos_config"] = value
    else:
        config[section] = value
    factory = Mock()
    monkeypatch.setattr(ynx_client, "RCSClient", factory)
    with pytest.raises(ynx_client.YNXError):
        create(config)
    factory.assert_not_called()


def test_nullable_values_and_deferred_null_pose(position_client):
    create, config, api = position_client
    config["robot"].update(frame_aux_no=None, aux=None)
    config["robot"]["pos_config"]["side"] = None
    client = create(config)
    client.write_p_value_pulse(1, [1])
    assert not api.stub.SetRobotPosVariable.call_args.args[0].HasField("frame_aux_no")
    with pytest.raises(ynx_client.YNXError, match="side"):
        client.write_p_value_base(1, [0.0] * 6)
    client.write_p_value_base(1, [0.0] * 6, pos_config={"side": "FRONT"})
