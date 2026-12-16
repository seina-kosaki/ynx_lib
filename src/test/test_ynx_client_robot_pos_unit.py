from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from gen import timestamp_pb2, variable_api_pb2
from src.client import ynx_client
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.variable import VariableAPI
from src.client.types.common import StatusCode
from src.client.types.position import PosConfigSide


@pytest.fixture
def position_client(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[2] / "configs" / "ynx.yaml"
    config = yaml.safe_load(source.read_text(encoding="utf-8"))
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
    assert getattr(client, f"set_robot_pos_{kind}")(10, position, **kwargs) == (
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


def test_partial_overrides_and_unchanged_defaults(position_client):
    create, config, api = position_client
    client = create()
    position = [0.0] * 6
    original = deepcopy(client._robot_pos_config)
    client.set_robot_pos_user(2, position, tool_no=2, frame_aux_no=3,
                              pos_config={"side": "BACK", "ex1": True}, timeout=2.5)
    request = api.stub.SetRobotPosVariable.call_args.args[0]
    assert (request.tool_no, request.frame_aux_no) == (2, 3)
    assert request.user.pos_config.side == PosConfigSide.BACK
    assert request.user.pos_config.ex1 and request.user.pos_config.elbow == 1
    assert api.stub.SetRobotPosVariable.call_args.kwargs["timeout"] == 2.5
    assert client._robot_pos_config == original == config["robot_pos_variable"]
    client.set_robot_pos_base(3, position)
    assert api.stub.SetRobotPosVariable.call_args.args[0].base.pos_config.side == PosConfigSide.FRONT


def test_yaml_tool_and_user_frame_and_per_call_override(position_client):
    create, config, api = position_client
    config["robot_pos_variable"].update({"tool_no": 5, "frame_aux_no": 9})
    client = create(config)
    client.set_robot_pos_user(1, [0.0] * 6)
    request = api.stub.SetRobotPosVariable.call_args.args[0]
    assert (request.tool_no, request.frame_aux_no) == (5, 9)
    client.set_robot_pos_user(1, [0.0] * 6, tool_no=0, frame_aux_no=0)
    request = api.stub.SetRobotPosVariable.call_args.args[0]
    assert (request.tool_no, request.frame_aux_no) == (0, 0)
    assert request.HasField("frame_aux_no")


def test_missing_section_only_blocks_new_methods(position_client):
    create, config, api = position_client
    del config["robot_pos_variable"]
    client = create(config)
    client.servo_service.power_off_servos.return_value = SimpleNamespace(
        status=StatusCode(1, "STATUS_SUCCESS"), timestamp=5
    )
    assert client.servo_off() == (StatusCode(1, "STATUS_SUCCESS"), 5)
    with pytest.raises(ynx_client.YNXError, match="robot_pos_variable"):
        client.set_robot_pos_pulse(1, [1], tool_no=0)
    api.stub.SetRobotPosVariable.assert_not_called()


def test_incomplete_settings_can_be_overridden_and_pulse_ignores_cartesian(position_client):
    create, config, api = position_client
    config["robot_pos_variable"] = {"pos_config": "invalid", "use_redundant_axis": "invalid"}
    client = create(config)
    client.set_robot_pos_pulse(1, [1], tool_no=4)
    assert api.stub.SetRobotPosVariable.call_args.args[0].tool_no == 4
    config["robot_pos_variable"] = {"use_redundant_axis": True}
    client = create(config)
    overrides = {"side": "BACK", "elbow": "UPPER", "flip": "NO_FLIP",
                 "r180": "LESS_THAN_180", "t180": "LESS_THAN_180",
                 "s180": "LESS_THAN_180", "ex1": False, "ex2": False}
    client.set_robot_pos_base(1, [0.0] * 6, tool_no=4, aux=1.5, pos_config=overrides)
    assert api.stub.SetRobotPosVariable.call_args.args[0].base.aux == 1.5


def test_redundant_axis_values_and_conflicts(position_client):
    create, config, api = position_client
    client = create()
    with pytest.raises(YNXValidationError, match="aux"):
        client.set_robot_pos_base(1, [0.0] * 6, aux=1.5)
    api.stub.SetRobotPosVariable.assert_not_called()
    config["robot_pos_variable"]["use_redundant_axis"] = True
    client = create(config)
    with pytest.raises(ynx_client.YNXError, match="aux"):
        client.set_robot_pos_base(1, [0.0] * 6)
    config["robot_pos_variable"]["aux"] = 2.5
    client = create(config)
    client.set_robot_pos_base(1, [0.0] * 6)
    assert api.stub.SetRobotPosVariable.call_args.args[0].base.aux == 2.5
    client.set_robot_pos_base(1, [0.0] * 6, aux=3.5)
    assert api.stub.SetRobotPosVariable.call_args.args[0].base.aux == 3.5
    with pytest.raises(YNXValidationError, match="aux"):
        client.set_robot_pos_base(1, [0.0] * 6, aux=1)


@pytest.mark.parametrize("change", [
    {"tool_no": True},
    {"frame_aux_no": "1"},
    {"use_redundant_axis": "false"},
    {"pos_config": {"side": "INVALID"}},
    {"pos_config": {"unknown": "FRONT"}},
])
def test_invalid_yaml_is_rejected_at_call(position_client, change):
    create, config, api = position_client
    config["robot_pos_variable"].update(change)
    client = create(config)
    with pytest.raises(ynx_client.YNXError):
        client.set_robot_pos_base(1, [0.0] * 6)
    api.stub.SetRobotPosVariable.assert_not_called()


@pytest.mark.parametrize("kwargs", [
    {"tool_no": True}, {"frame_aux_no": "1"},
    {"pos_config": {"side": "INVALID"}}, {"pos_config": {"extra": True}},
    {"pos_config": {"ex1": 1}}, {"pos_config": []}, {"timeout": True},
])
def test_invalid_arguments_are_not_sent(position_client, kwargs):
    create, _, api = position_client
    with pytest.raises(YNXValidationError):
        create().set_robot_pos_base(1, [0.0] * 6, **kwargs)
    api.stub.SetRobotPosVariable.assert_not_called()


def test_missing_frame_and_invalid_position_are_not_sent(position_client):
    create, _, api = position_client
    client = create()
    with pytest.raises(ynx_client.YNXError, match="frame_aux_no"):
        client.set_robot_pos_user(1, [0.0] * 6)
    with pytest.raises(YNXValidationError):
        client.set_robot_pos_base(1, [0, 0, 0, 0, 0, 0])
    with pytest.raises(YNXValidationError):
        client.set_robot_pos_pulse(1, [True])
    api.stub.SetRobotPosVariable.assert_not_called()


@pytest.mark.parametrize("failure", ["status", "transport"])
def test_status_and_transport_errors(position_client, failure):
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
    with pytest.raises(ynx_client.YNXError) as error:
        client.set_robot_pos_pulse(1, [1])
    if failure == "status":
        assert error.value.status.code == 2 and error.value.timestamp == 456
    else:
        assert isinstance(error.value.__cause__, YNXTransportError)
