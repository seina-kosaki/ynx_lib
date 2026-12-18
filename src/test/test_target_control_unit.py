import math
from dataclasses import replace
from unittest.mock import Mock

import grpc
import pytest

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.target_control import (
    BlendingAttr,
    BlendingControl,
    ClearTargetResponse,
    JointSpeedAttr,
    LinearSpeedAttr,
    ReceiveTargetResponse,
    SendJointMotionTargetResponse,
    SendLinearMotionTargetResponse,
    TargetControlAPI,
)
from src.client.types.common import StatusCode
from src.client.types.position import AxesPos, CartesianPos, PosConfig, PositionType, PulsePos
from src.gen import motion_api_pb2, timestamp_pb2


SEND_RPCS = [
    ("send_joint_motion_target", "SendJointMotionTarget", JointSpeedAttr(25.0),
     SendJointMotionTargetResponse),
    ("send_linear_motion_target", "SendLinearMotionTarget", LinearSpeedAttr(v=5.0),
     SendLinearMotionTargetResponse),
]
RPCS = [
    ("send_joint_motion_target", "SendJointMotionTarget", (0, PulsePos([1]), JointSpeedAttr(1.0))),
    ("send_linear_motion_target", "SendLinearMotionTarget", (0, PulsePos([1]), LinearSpeedAttr(v=1.0))),
    ("clear_target", "ClearTarget", (1,)),
    ("receive_target", "ReceiveTarget", (0, 5, 10)),
]


@pytest.fixture
def api():
    instance = object.__new__(TargetControlAPI)
    instance.stub = Mock()
    for _, rpc, _ in RPCS:
        getattr(instance.stub, rpc).return_value = getattr(motion_api_pb2, f"{rpc}Response")(
            status=1, timestamp=timestamp_pb2.Timestamp(time=123)
        )
    return instance


@pytest.fixture
def cartesian():
    return CartesianPos([1.0, 2.0, 3.0, 4.0, 5.0, 6.0], 7.0,
                        PosConfig(1, 2, 1, 2, 1, 2, True, False))


def test_stub_created_and_multiple_targets_not_exposed():
    channel = Mock()
    api = TargetControlAPI(channel)
    assert [call.args[0] for call in channel.unary_unary.call_args_list] == [
        f"/rcs.v1.TargetControlService/{rpc}"
        for rpc in ("SendJointMotionTarget", "SendLinearMotionTarget",
                    "SendMultipleMotionTargets", "ClearTarget", "ReceiveTarget")
    ]
    assert not hasattr(api, "send_multiple_motion_targets")


@pytest.mark.parametrize("method,rpc,speed,response_type", SEND_RPCS)
def test_send_optional_presence_and_result(api, method, rpc, speed, response_type):
    proto = getattr(api.stub, rpc).return_value
    proto.result.target_id = -7
    response = getattr(api, method)(
        -(2**31), PulsePos([-(2**31), 2**31 - 1]), speed,
        position_type=PositionType.PULSE, task_no=0, tool_no=-1, acc=20.0, dec=100.0,
        blending=BlendingAttr(BlendingControl.FPL, 2.5), relative=False,
        parent_group_no=0, frame_aux_no=-2, operation_timeout=-1, timeout=1.5,
    )
    request = getattr(api.stub, rpc).call_args.args[0]
    assert isinstance(request, getattr(motion_api_pb2, f"{rpc}Request"))
    assert request.group_no == -(2**31)
    assert request.target.WhichOneof("pos") == "pulse"
    assert list(request.target.pulse.pos) == [-(2**31), 2**31 - 1]
    assert request.target.HasField("frame_aux_no") and request.target.frame_aux_no == -2
    assert request.task.number == 0 and request.tool.number == -1
    assert request.acc.ratio == 20.0 and request.dec.ratio == 100.0
    assert request.blending.control == 3 and request.blending.value == 2.5
    assert request.HasField("relative") and request.relative.enable_relative is False
    assert request.HasField("synchronization") and request.synchronization.parent_group_no == 0
    assert request.HasField("timeout") and request.timeout == -1
    assert getattr(api.stub, rpc).call_args.kwargs == {"timeout": 1.5}
    assert type(response) is response_type
    assert response.status == StatusCode(1, "SEND_TARGET_RESPONSE_STATUS_SUCCESS")
    assert response.timestamp == 123 and response.target_id == -7
    assert not hasattr(response, "value")


@pytest.mark.parametrize("method,rpc,speed,_response_type", SEND_RPCS)
def test_send_optional_fields_absent_and_unknown_blending(api, method, rpc, speed, _response_type):
    result = getattr(api, method)(0, PulsePos([]), speed)
    request = getattr(api.stub, rpc).call_args.args[0]
    for name in ("timeout", "task", "tool", "acc", "dec", "blending", "relative", "synchronization"):
        assert not request.HasField(name)
    assert not request.target.HasField("frame_aux_no")
    assert result.target_id == 0
    for control in (BlendingControl.PD, 987, -(2**31)):
        getattr(api, method)(0, PulsePos([]), speed, blending=BlendingAttr(control, 1.0))
        assert getattr(api.stub, rpc).call_args.args[0].blending.control == control


@pytest.mark.parametrize("method,rpc,speed,_response_type", SEND_RPCS)
@pytest.mark.parametrize("kind,field", [
    (PositionType.BASE, "base"), (PositionType.ROBOT, "robot"), (PositionType.USER, "user"),
])
def test_cartesian_positions(api, cartesian, method, rpc, speed, _response_type, kind, field):
    kwargs = {"position_type": kind}
    if kind == PositionType.USER:
        kwargs["frame_aux_no"] = 0
    getattr(api, method)(1, cartesian, speed, **kwargs)
    target = getattr(api.stub, rpc).call_args.args[0].target
    assert target.WhichOneof("pos") == field
    position = getattr(target, field)
    assert [position.pos.point.x, position.pos.point.y, position.pos.point.z,
            position.pos.orient.rx, position.pos.orient.ry, position.pos.orient.rz] == cartesian.pos
    assert position.aux == cartesian.aux
    assert position.pos_config.ex1 is True and position.pos_config.ex2 is False
    assert target.HasField("frame_aux_no") == (kind == PositionType.USER)


@pytest.mark.parametrize("method,rpc,speed,_response_type", SEND_RPCS)
def test_axes_and_position_type_validation(api, cartesian, method, rpc, speed, _response_type):
    getattr(api, method)(1, AxesPos([1.25, -2.0]), speed, position_type=PositionType.ANGLE)
    target = getattr(api.stub, rpc).call_args.args[0].target
    assert target.WhichOneof("pos") == "angle" and list(target.angle.pos) == [1.25, -2.0]
    getattr(api.stub, rpc).reset_mock()
    for position, kind, frame in [
        (PulsePos([]), PositionType.ANGLE, None),
        (AxesPos([]), PositionType.PULSE, None),
        (cartesian, None, None),
        (cartesian, PositionType.TOOL, None),
        (cartesian, PositionType.USER, None),
        (cartesian, 3, None),
        (None, None, None),
    ]:
        with pytest.raises(YNXValidationError):
            getattr(api, method)(1, position, speed, position_type=kind, frame_aux_no=frame)
    getattr(api.stub, rpc).assert_not_called()


@pytest.mark.parametrize("method,rpc,speed,_response_type", SEND_RPCS)
def test_invalid_position_data_rejected(api, cartesian, method, rpc, speed, _response_type):
    cases = [
        (PulsePos([True]), None),
        (PulsePos([2**31]), None),
        (PulsePos((1,)), None),
        (AxesPos([True]), None),
        (replace(cartesian, pos=[1.0]), PositionType.BASE),
        (replace(cartesian, aux=True), PositionType.BASE),
        (replace(cartesian, pos_config=replace(cartesian.pos_config, ex1=1)), PositionType.BASE),
        (replace(cartesian, pos_config=replace(cartesian.pos_config, side=2**31)), PositionType.BASE),
    ]
    for target, position_type in cases:
        with pytest.raises(YNXValidationError):
            getattr(api, method)(1, target, speed, position_type=position_type)
    getattr(api.stub, rpc).assert_not_called()


def test_linear_speed_oneof_and_numeric_types(api):
    for name in ("v", "vr"):
        api.send_linear_motion_target(0, PulsePos([]), LinearSpeedAttr(**{name: 0.0}))
        speed = api.stub.SendLinearMotionTarget.call_args.args[0].speed
        assert speed.WhichOneof("speed") == name and getattr(speed, name) == 0.0
    api.stub.SendLinearMotionTarget.reset_mock()
    for value in (LinearSpeedAttr(), LinearSpeedAttr(1.0, 2.0), LinearSpeedAttr(v="1"),
                  LinearSpeedAttr(v=True), JointSpeedAttr(1.0)):
        with pytest.raises(YNXValidationError):
            api.send_linear_motion_target(0, PulsePos([]), value)
    with pytest.raises(YNXValidationError):
        api.send_joint_motion_target(0, PulsePos([]), JointSpeedAttr(True))
    api.stub.SendLinearMotionTarget.assert_not_called()
    api.stub.SendJointMotionTarget.assert_not_called()
    api.send_joint_motion_target(0, PulsePos([]), JointSpeedAttr(float("nan")))
    assert math.isnan(api.stub.SendJointMotionTarget.call_args.args[0].speed.vj)


@pytest.mark.parametrize("method,rpc,speed,_response_type", SEND_RPCS)
@pytest.mark.parametrize("kwargs", [
    {"group_no": True}, {"group_no": 2**31}, {"task_no": 2**31},
    {"tool_no": True}, {"parent_group_no": -(2**31)-1}, {"frame_aux_no": 2**31},
    {"acc": 19.9}, {"acc": float("nan")}, {"acc": True}, {"dec": 100.1},
    {"relative": 0}, {"blending": BlendingAttr(True, 1.0)},
    {"blending": BlendingAttr(2**31, 1.0)}, {"blending": BlendingAttr(1, True)},
    {"operation_timeout": -(2**31)-1}, {"operation_timeout": 268435456},
    {"operation_timeout": True}, {"timeout": True},
])
def test_send_invalid_options_are_not_sent(api, method, rpc, speed, _response_type, kwargs):
    kwargs = dict(kwargs)
    group_no = kwargs.pop("group_no", 0)
    with pytest.raises(YNXValidationError):
        getattr(api, method)(group_no, PulsePos([]), speed, **kwargs)
    getattr(api.stub, rpc).assert_not_called()


@pytest.mark.parametrize("method,rpc,speed,_response_type", SEND_RPCS)
@pytest.mark.parametrize("value", [-(2**31), -1, 0, 268435455])
def test_send_controller_timeout_boundaries(api, method, rpc, speed, _response_type, value):
    getattr(api, method)(0, PulsePos([]), speed, operation_timeout=value)
    request = getattr(api.stub, rpc).call_args.args[0]
    assert request.HasField("timeout") and request.timeout == value


def test_clear_and_receive_requests_and_responses(api):
    result = api.clear_target(2**32 - 1, timeout=2)
    assert type(result) is ClearTargetResponse and result.status == StatusCode(1, "STATUS_SUCCESS")
    assert api.stub.ClearTarget.call_args.args[0].control_group_bit == 2**32 - 1
    assert api.stub.ClearTarget.call_args.kwargs == {"timeout": 2}
    api.stub.ReceiveTarget.return_value.received_target_status = 1
    result = api.receive_target(2**32 - 1, -(2**31), 2**31 - 1, timeout=1.5)
    request = api.stub.ReceiveTarget.call_args.args[0]
    assert (request.group_no, request.target_id, request.timeout) == (2**32 - 1, -(2**31), 2**31 - 1)
    assert api.stub.ReceiveTarget.call_args.kwargs == {"timeout": 1.5}
    assert type(result) is ReceiveTargetResponse
    assert result.received_target_status == StatusCode(1, "RECEIVED_TARGET_STATUS_COMPLETE")


@pytest.mark.parametrize("method,args,rpc", [
    ("clear_target", (-1,), "ClearTarget"),
    ("clear_target", (True,), "ClearTarget"),
    ("receive_target", (2**32, 1, 1), "ReceiveTarget"),
    ("receive_target", (1, 2**31, 1), "ReceiveTarget"),
    ("receive_target", (1, 1, True), "ReceiveTarget"),
])
def test_clear_receive_invalid_inputs(api, method, args, rpc):
    with pytest.raises(YNXValidationError):
        getattr(api, method)(*args)
    getattr(api.stub, rpc).assert_not_called()


@pytest.mark.parametrize("method,rpc,args", RPCS)
def test_unknown_status_failure_timestamp_and_timeout(api, method, rpc, args):
    proto = getattr(api.stub, rpc).return_value
    proto.ClearField("timestamp")
    proto.status = 987
    result = getattr(api, method)(*args)
    assert result.status == StatusCode(987, "UNKNOWN_STATUS_987")
    assert result.timestamp is None and not hasattr(result, "value")
    assert getattr(api.stub, rpc).call_args.kwargs == {"timeout": None}
    getattr(api.stub, rpc).reset_mock()
    with pytest.raises(YNXValidationError):
        getattr(api, method)(*args, timeout="1")
    getattr(api.stub, rpc).assert_not_called()


@pytest.mark.parametrize("method,rpc,speed,_response_type", SEND_RPCS)
@pytest.mark.parametrize("status", [2, 40, 41])
def test_send_failure_keeps_result_and_proto_status(api, method, rpc, speed, _response_type, status):
    proto = getattr(api.stub, rpc).return_value
    proto.status = status
    proto.result.target_id = 42
    result = getattr(api, method)(0, PulsePos([]), speed)
    assert result.status == StatusCode(status, motion_api_pb2.SendTargetResponseStatus.Name(status))
    assert result.target_id == 42


@pytest.mark.parametrize("method,rpc,speed,_response_type", SEND_RPCS)
@pytest.mark.parametrize("status", [1, 2])
def test_send_missing_and_present_zero_result(api, method, rpc, speed, _response_type, status):
    proto = getattr(api.stub, rpc).return_value
    proto.status = status
    proto.ClearField("timestamp")
    assert not proto.HasField("result")
    missing = getattr(api, method)(0, PulsePos([]), speed)
    assert missing.status.code == status and missing.timestamp is None
    assert type(missing.target_id) is int and missing.target_id == 0
    assert not proto.HasField("result")
    proto.result.target_id = 0
    assert proto.HasField("result")
    present = getattr(api, method)(0, PulsePos([]), speed)
    assert present.target_id == missing.target_id
    proto.result.target_id = -7
    assert getattr(api, method)(0, PulsePos([]), speed).target_id == -7


def test_receive_failure_and_unknown_received_status(api):
    proto = api.stub.ReceiveTarget.return_value
    proto.status = 4
    proto.received_target_status = 987
    result = api.receive_target(0, 1, 0)
    assert result.status == StatusCode(4, "STATUS_TARGET_RECEIVE_TIMEOUT")
    assert result.received_target_status == StatusCode(987, "UNKNOWN_RECEIVED_TARGET_STATUS_987")


def test_clear_failure_is_returned(api):
    api.stub.ClearTarget.return_value.status = 2
    result = api.clear_target(1)
    assert result.status == StatusCode(2, "STATUS_UNKNOWN_ERROR")


class FakeRpcError(grpc.RpcError):
    def __init__(self, status):
        self.status = status

    def code(self):
        return self.status

    def details(self):
        return "通信エラー"


@pytest.mark.parametrize("method,rpc,args", RPCS)
@pytest.mark.parametrize("status", [grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.DEADLINE_EXCEEDED])
def test_grpc_error(api, method, rpc, args, status):
    cause = FakeRpcError(status)
    getattr(api.stub, rpc).side_effect = cause
    with pytest.raises(YNXTransportError) as error:
        getattr(api, method)(*args)
    assert error.value.api_name == f"TargetControlService.{rpc}"
    assert error.value.grpc_status_name == status.name
    assert error.value.grpc_status_code == status.value[0]
    assert error.value.details == "通信エラー" and error.value.__cause__ is cause
