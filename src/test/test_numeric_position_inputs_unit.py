import math
from unittest.mock import Mock

import pytest
import yaml

from src.gen import motion_api_pb2, variable_api_pb2
from src.client import ynx_client
from src.client.exceptions import YNXValidationError
from src.client.services.increment_move import IncrementMoveAPI, IncrementMoveGroup
from src.client.services.target_control import (
    BlendingAttr, JointSpeedAttr, LinearSpeedAttr, TargetControlAPI,
)
from src.client.services.variable import VariableAPI
from src.client.types.position import AxesPos, CartesianPos, PosConfig, PositionType, PulsePos
from src.test_client._common._config import (
    resolve_robot_settings, validate_float_position, validate_robot_write_settings,
)
from src.test_service import increment_move_check, motion_target_check


POSE = PosConfig(1, 1, 1, 1, 1, 1, False, False)
HUGE = 10**400


@pytest.fixture
def apis():
    target = object.__new__(TargetControlAPI)
    target.stub = Mock()
    target.stub.SendJointMotionTarget.return_value = motion_api_pb2.SendJointMotionTargetResponse(status=1)
    target.stub.SendLinearMotionTarget.return_value = motion_api_pb2.SendLinearMotionTargetResponse(status=1)
    increment = object.__new__(IncrementMoveAPI)
    increment.stub = Mock()
    increment.stub.SetIncrementMove.return_value = motion_api_pb2.SetIncrementMoveResponse(status=1)
    variable = object.__new__(VariableAPI)
    variable.stub = Mock()
    variable.stub.SetRobotPosVariable.return_value = variable_api_pb2.SetRobotPosVariableResponse(status=1)
    variable.stub.SetBasePosVariable.return_value = variable_api_pb2.SetBasePosVariableResponse(status=1)
    return target, increment, variable


@pytest.mark.parametrize("position", [[1, 2, 3, 4, 5, 6], [1.0] * 6, [1, 2.5, 3, 4.5, 5, 6]])
def test_shared_cartesian_requests_and_original_input(apis, position):
    target, increment, variable = apis
    before = position.copy()
    data = CartesianPos(position, 2, POSE)
    target.send_joint_motion_target(0, data, JointSpeedAttr(25), position_type=PositionType.BASE,
                                    acc=20, dec=100, blending=BlendingAttr(1, 2))
    increment.set_increment_move(1, 2, [IncrementMoveGroup(0, 0, PositionType.BASE, data)])
    variable.set_robot_pos_variable(1, PositionType.BASE, data, 0)
    variable.set_base_pos_variable(1, PositionType.BASE, data)
    requests = [
        target.stub.SendJointMotionTarget.call_args.args[0].target.base,
        increment.stub.SetIncrementMove.call_args.args[0].requests[0].base,
        variable.stub.SetRobotPosVariable.call_args.args[0].base,
        variable.stub.SetBasePosVariable.call_args.args[0].base,
    ]
    for item in requests:
        assert [item.pos.point.x, item.pos.point.y, item.pos.point.z,
                item.pos.orient.rx, item.pos.orient.ry, item.pos.orient.rz] == [float(x) for x in before]
        assert type(item.aux) is float and item.aux == 2.0
    assert position == before and [type(v) for v in position] == [type(v) for v in before]
    request = target.stub.SendJointMotionTarget.call_args.args[0]
    assert (request.speed.vj, request.acc.ratio, request.dec.ratio, request.blending.value) == (25.0, 20.0, 100.0, 2.0)


def test_axes_and_linear_speeds(apis):
    target, increment, _ = apis
    position = [1, 2.5, -3]
    target.send_linear_motion_target(0, AxesPos(position), LinearSpeedAttr(v=3))
    request = target.stub.SendLinearMotionTarget.call_args.args[0]
    assert list(request.target.angle.pos) == [1.0, 2.5, -3.0]
    assert request.speed.v == 3.0
    target.send_linear_motion_target(0, AxesPos(position), LinearSpeedAttr(vr=4))
    assert target.stub.SendLinearMotionTarget.call_args.args[0].speed.vr == 4.0
    increment.set_increment_move(1, 2, [IncrementMoveGroup(0, 0, PositionType.ANGLE, AxesPos(position))])
    assert list(increment.stub.SetIncrementMove.call_args.args[0].requests[0].angle.pos) == [1.0, 2.5, -3.0]
    assert type(position[0]) is int


@pytest.mark.parametrize("bad", [True, "1", None, HUGE])
@pytest.mark.parametrize("field", ["position", "aux", "speed", "acc", "dec", "blending"])
def test_invalid_double_inputs_never_send(apis, bad, field):
    if bad is None and field in ("acc", "dec"):
        pytest.skip("optional None means unset")
    target, _, _ = apis
    position = [0.0] * 6
    if field == "position":
        position[0] = bad
    data = CartesianPos(position, bad if field == "aux" else 0.0, POSE)
    kwargs = {"position_type": PositionType.BASE}
    if field in ("acc", "dec"):
        kwargs[field] = bad
    if field == "blending":
        kwargs["blending"] = BlendingAttr(1, bad)
    with pytest.raises(YNXValidationError):
        target.send_joint_motion_target(0, data, JointSpeedAttr(bad if field == "speed" else 1.0), **kwargs)
    target.stub.SendJointMotionTarget.assert_not_called()


def test_nonfinite_and_rounding_compatibility(apis):
    target, _, _ = apis
    target.send_joint_motion_target(0, AxesPos([float("inf"), float("nan"), 2**53 + 1]),
                                    JointSpeedAttr(float("nan")), blending=BlendingAttr(1, float("inf")))
    request = target.stub.SendJointMotionTarget.call_args.args[0]
    assert math.isinf(request.target.angle.pos[0]) and math.isnan(request.target.angle.pos[1])
    assert request.target.angle.pos[2] == float(2**53 + 1)
    assert math.isnan(request.speed.vj) and math.isinf(request.blending.value)
    target.send_joint_motion_target(0, PulsePos([]), JointSpeedAttr(1), acc=None, dec=None)
    request = target.stub.SendJointMotionTarget.call_args.args[0]
    assert not request.HasField("acc") and not request.HasField("dec")
    for ratio in (19, 101, float("nan"), float("inf")):
        target.stub.SendJointMotionTarget.reset_mock()
        with pytest.raises(YNXValidationError):
            target.send_joint_motion_target(0, PulsePos([]), JointSpeedAttr(1), acc=ratio)
        target.stub.SendJointMotionTarget.assert_not_called()


@pytest.mark.parametrize("bad", [True, "1", HUGE])
def test_invalid_values_rejected_by_all_services(apis, bad):
    target, increment, variable = apis
    for speed in (LinearSpeedAttr(v=bad), LinearSpeedAttr(vr=bad)):
        with pytest.raises(YNXValidationError):
            target.send_linear_motion_target(0, AxesPos([0]), speed)
    target.stub.SendLinearMotionTarget.assert_not_called()
    for data, kind in ((AxesPos([bad]), PositionType.ANGLE),
                       (CartesianPos([bad] + [0]*5, 0, POSE), PositionType.BASE),
                       (CartesianPos([0]*6, bad, POSE), PositionType.BASE)):
        with pytest.raises(YNXValidationError):
            increment.set_increment_move(1, 2, [IncrementMoveGroup(0, 0, kind, data)])
    increment.stub.SetIncrementMove.assert_not_called()
    for data in (CartesianPos([bad] + [0]*5, 0, POSE), CartesianPos([0]*6, bad, POSE)):
        with pytest.raises(YNXValidationError):
            variable.set_robot_pos_variable(1, PositionType.BASE, data, 0)
    variable.stub.SetRobotPosVariable.assert_not_called()


@pytest.mark.parametrize("left,right,ok", [(0, 0.0, True), (1.0, 1, True), (0, 1.0, False),
                                            (True, 1.0, False)])
def test_yaml_merge_aux_equivalence(tmp_path, left, right, ok):
    config = {"rpc_timeout_seconds": 1, "servo": {"remote_poll_interval_seconds": 1},
              "robot": {"aux": left}, "robot_pos_variable": {"aux": right}}
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    if ok:
        assert ynx_client._load_config(path)[4]["aux"] == left
        assert resolve_robot_settings(config)["aux"] == left
    else:
        with pytest.raises(ynx_client.YNXError):
            ynx_client._load_config(path)
        with pytest.raises(YNXValidationError):
            resolve_robot_settings(config)


def test_yaml_other_keys_remain_type_sensitive(tmp_path):
    config = {"rpc_timeout_seconds": 1, "servo": {"remote_poll_interval_seconds": 1},
              "robot": {"tool_no": 0}, "increment_move_set": {"tool_no": 0.0}}
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    with pytest.raises(ynx_client.YNXError):
        ynx_client._load_config(path)
    with pytest.raises(YNXValidationError):
        resolve_robot_settings(config)


def test_device_validation_is_safe_without_connection(monkeypatch):
    values = [0, 0.5, 0, 0, 0, 0]
    data = CartesianPos(values, 0, POSE)
    monkeypatch.setattr(increment_move_check, "POSITION_DATA", data)
    assert increment_move_check._settings().position_data == data
    monkeypatch.setattr(motion_target_check, "CLEAR_GROUP_BIT", 1)
    monkeypatch.setattr(motion_target_check, "SPEED_MM_PER_SEC", 1)
    monkeypatch.setattr(motion_target_check, "TARGETS", [data, data, data])
    motion_target_check._settings()
    assert validate_float_position(values, "position", finite=True) == [float(v) for v in values]
    assert type(values[0]) is int
    for bad in (True, "1", HUGE, float("inf"), 0, -1):
        monkeypatch.setattr(motion_target_check, "SPEED_MM_PER_SEC", bad)
        with pytest.raises(ValueError):
            motion_target_check._settings()
    for bad in (True, "1", HUGE, float("inf")):
        monkeypatch.setattr(increment_move_check, "POSITION_DATA", CartesianPos([bad] + [0]*5, 0, POSE))
        with pytest.raises(ValueError):
            increment_move_check._settings()
        with pytest.raises(YNXValidationError):
            validate_float_position([bad] + [0]*5, "position", finite=True)


def test_device_aux_validation():
    settings = {"tool_no": 0, "use_redundant_axis": True, "aux": 1,
                "pos_config": dict(side="FRONT", elbow="UPPER", flip="FLIP",
                                   r180="LESS_THAN_180", t180="LESS_THAN_180",
                                   s180="LESS_THAN_180", ex1=False, ex2=False)}
    validate_robot_write_settings(settings, PositionType.BASE)
    for bad in (True, "1", HUGE):
        settings["aux"] = bad
        with pytest.raises(YNXValidationError):
            validate_robot_write_settings(settings, PositionType.BASE)
