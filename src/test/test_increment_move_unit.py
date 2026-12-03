from dataclasses import replace
from unittest.mock import Mock

import grpc
import pytest

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.increment_move import (
    IncrementMoveAPI, IncrementMoveGroup, SetIncrementMoveResponse,
    StartIncrementMoveResponse, StopIncrementMoveResponse,
)
from src.client.types.common import StatusCode, Timestamp
from src.client.types.position import (
    AxesPos, CartesianPos, PosConfig, PosConfigSide, PositionType, PulsePos,
)
from gen import motion_api_pb2, timestamp_pb2


@pytest.fixture
def api():
    instance = object.__new__(IncrementMoveAPI)
    instance.stub = Mock()
    instance.stub.StartIncrementMove.return_value = motion_api_pb2.StartIncrementMoveResponse(
        status=1, task_no=42, timestamp=timestamp_pb2.Timestamp(time=123)
    )
    instance.stub.StopIncrementMove.return_value = motion_api_pb2.StopIncrementMoveResponse(status=1)
    instance.stub.SetIncrementMove.return_value = motion_api_pb2.SetIncrementMoveResponse(status=1)
    return instance


@pytest.fixture
def cartesian():
    return CartesianPos(
        [1.0, 2.0, 3.0, 4.0, 5.0, 6.0], 7.0,
        PosConfig(PosConfigSide.FRONT, 2, 1, 2, 1, 2, True, False),
    )


def group(position_type=PositionType.PULSE, data=None, **kwargs):
    return IncrementMoveGroup(
        kwargs.get("group_no", 0), kwargs.get("tool_no", 0), position_type,
        PulsePos([1, -2]) if data is None else data, kwargs.get("frame_aux_no"),
    )


def test_stub_created_with_channel():
    channel = Mock()
    instance = IncrementMoveAPI(channel)
    assert instance.stub is not None
    assert [call.args[0] for call in channel.unary_unary.call_args_list] == [
        "/rcs.v1.IncrementMoveService/StartIncrementMove",
        "/rcs.v1.IncrementMoveService/StopIncrementMove",
        "/rcs.v1.IncrementMoveService/SetIncrementMove",
    ]


def test_start_defaults_and_status_failure(api):
    api.stub.StartIncrementMove.return_value.status = 7
    result = api.start_increment_move()
    request = api.stub.StartIncrementMove.call_args.args[0]
    assert request.control_group_bit == 1 and not request.HasField("task_no")
    assert api.stub.StartIncrementMove.call_args.kwargs == {"timeout": None}
    assert isinstance(result, StartIncrementMoveResponse)
    assert result.status == StatusCode(7, "STATUS_GROUP_USED")
    assert result.task_no == 42 and result.timestamp == Timestamp(123)
    assert not hasattr(result, "value")


@pytest.mark.parametrize("task", [-(2**31), 0, 2**31 - 1])
@pytest.mark.parametrize("bits", [0, 2**32 - 1])
def test_start_boundaries(api, task, bits):
    api.start_increment_move(bits, task, timeout=1.5)
    request = api.stub.StartIncrementMove.call_args.args[0]
    assert request.control_group_bit == bits and request.HasField("task_no") and request.task_no == task
    assert api.stub.StartIncrementMove.call_args.kwargs["timeout"] == 1.5


def test_stop_and_unknown_status(api):
    api.stub.StopIncrementMove.return_value.status = 987
    response = api.stop_increment_move(-123, timeout=2.0)
    assert isinstance(response, StopIncrementMoveResponse)
    assert response.status == StatusCode(987, "UNKNOWN_STATUS_987")
    assert response.timestamp is None and not hasattr(response, "value")
    assert api.stub.StopIncrementMove.call_args.args[0].task_no == -123
    assert api.stub.StopIncrementMove.call_args.kwargs == {"timeout": 2.0}


@pytest.mark.parametrize("task", [-(2**31), 2**31 - 1])
def test_stop_int32_boundaries(api, task):
    api.stop_increment_move(task)
    assert api.stub.StopIncrementMove.call_args.args[0].task_no == task


@pytest.mark.parametrize("method,args,rpc,status,name", [
    ("start_increment_move", (), "StartIncrementMove", 987, "UNKNOWN_STATUS_987"),
    ("stop_increment_move", (1,), "StopIncrementMove", 3, "STATUS_TASK_NO_OVER"),
    ("set_increment_move", (1, 2, []), "SetIncrementMove", 987, "UNKNOWN_STATUS_987"),
])
def test_status_and_timestamp_for_each_rpc(api, method, args, rpc, status, name):
    proto_response = getattr(api.stub, rpc).return_value
    proto_response.status = status
    proto_response.timestamp.time = 456
    result = getattr(api, method)(*args)
    assert result.status == StatusCode(status, name)
    assert result.timestamp == Timestamp(456)
    if rpc == "StartIncrementMove":
        assert result.task_no == 42


@pytest.mark.parametrize("kind,field", [
    (PositionType.PULSE, "pulse"), (PositionType.ANGLE, "angle"),
    (PositionType.BASE, "base"), (PositionType.ROBOT, "robot"), (PositionType.USER, "user"),
])
def test_all_position_oneofs(api, cartesian, kind, field):
    data = {PositionType.PULSE: PulsePos([-(2**31), 2**31 - 1]),
            PositionType.ANGLE: AxesPos([1.25, -2.5])}.get(kind, cartesian)
    item = group(kind, data, group_no=2**32 - 1, tool_no=2**32 - 1,
                 frame_aux_no=0 if kind == PositionType.USER else None)
    response = api.set_increment_move(-1, -2, [item], timeout=3.0)
    assert isinstance(response, SetIncrementMoveResponse)
    assert response.status == StatusCode(1, "STATUS_SUCCESS")
    assert response.timestamp is None and not hasattr(response, "value")
    request = api.stub.SetIncrementMove.call_args.args[0]
    assert request.task_no == -1 and request.timeout == -2
    assert api.stub.SetIncrementMove.call_args.kwargs == {"timeout": 3.0}
    sent = request.requests[0]
    assert sent.WhichOneof("pos") == field and not sent.HasField("sync")
    assert sent.group_no == sent.tool_no == 2**32 - 1
    assert sent.HasField("frame_aux_no") == (kind == PositionType.USER)
    if kind == PositionType.PULSE:
        assert list(sent.pulse.pos) == [-(2**31), 2**31 - 1]
    elif kind == PositionType.ANGLE:
        assert list(sent.angle.pos) == [1.25, -2.5]
    else:
        pos = getattr(sent, field)
        assert [pos.pos.point.x, pos.pos.point.y, pos.pos.point.z,
                pos.pos.orient.rx, pos.pos.orient.ry, pos.pos.orient.rz] == cartesian.pos
        assert pos.aux == cartesian.aux
        assert [pos.pos_config.side, pos.pos_config.elbow, pos.pos_config.flip,
                pos.pos_config.r180, pos.pos_config.t180, pos.pos_config.s180,
                pos.pos_config.ex1, pos.pos_config.ex2] == [1, 2, 1, 2, 1, 2, True, False]


def test_multiple_duplicate_empty_groups_and_failure_status(api):
    api.stub.SetIncrementMove.return_value.status = 5
    result = api.set_increment_move(2**31 - 1, -(2**31), [
        group(group_no=1, frame_aux_no=2**32 - 1), group(group_no=1), group(group_no=2)
    ])
    sent = api.stub.SetIncrementMove.call_args.args[0]
    assert [item.group_no for item in sent.requests] == [1, 1, 2]
    assert sent.requests[0].frame_aux_no == 2**32 - 1
    assert result.status == StatusCode(5, "STATUS_GROUP_NO_DUPLICATE")
    api.set_increment_move(-(2**31), 2**31 - 1, [])
    assert len(api.stub.SetIncrementMove.call_args.args[0].requests) == 0


@pytest.mark.parametrize("kind,data", [
    (PositionType.PULSE, PulsePos([])),
    (PositionType.PULSE, PulsePos([0] * 30)),
    (PositionType.ANGLE, AxesPos([])),
    (PositionType.ANGLE, AxesPos([0.0] * 30)),
])
def test_position_axis_count_is_not_restricted(api, kind, data):
    api.set_increment_move(1, 2, [group(kind, data)])
    item = api.stub.SetIncrementMove.call_args.args[0].requests[0]
    assert list(getattr(item, item.WhichOneof("pos")).pos) == data.pos


@pytest.mark.parametrize("value", [-1, 2**32, True, 1.0, None])
def test_invalid_uint32(api, value):
    with pytest.raises(YNXValidationError):
        api.start_increment_move(value)
    assert not api.stub.StartIncrementMove.called
    for key in ("group_no", "tool_no", "frame_aux_no"):
        if value is None and key == "frame_aux_no":
            continue
        with pytest.raises(YNXValidationError):
            api.set_increment_move(1, 1, [group(**{key: value})])
    assert not api.stub.SetIncrementMove.called


@pytest.mark.parametrize("value", [-(2**31)-1, 2**31, True, 1.0, None])
def test_invalid_int32(api, value):
    if value is not None:
        with pytest.raises(YNXValidationError):
            api.start_increment_move(task_no=value)
    with pytest.raises(YNXValidationError):
        api.stop_increment_move(value)
    for task, operation in [(value, 1), (1, value)]:
        with pytest.raises(YNXValidationError):
            api.set_increment_move(task, operation, [])
    assert not api.stub.StartIncrementMove.called
    assert not api.stub.StopIncrementMove.called
    assert not api.stub.SetIncrementMove.called


@pytest.mark.parametrize("value", [True, "2", [], object()])
@pytest.mark.parametrize("method,args,rpc", [
    ("start_increment_move", (), "StartIncrementMove"),
    ("stop_increment_move", (1,), "StopIncrementMove"),
    ("set_increment_move", (1, 2, []), "SetIncrementMove"),
])
def test_invalid_timeout(api, value, method, args, rpc):
    with pytest.raises(YNXValidationError):
        getattr(api, method)(*args, timeout=value)
    assert not getattr(api.stub, rpc).called


def test_invalid_group_and_positions(api, cartesian):
    bad_items = [
        None, group(None), group(PositionType.UNSPECIFIED), group(PositionType.TOOL),
        group(1), group(PositionType.ANGLE, PulsePos([])),
        IncrementMoveGroup(0, 0, PositionType.PULSE, None),
        group(PositionType.USER, cartesian),
        group(PositionType.PULSE, PulsePos([True])),
        group(PositionType.PULSE, PulsePos([2**31])),
        group(PositionType.PULSE, PulsePos((1,))),
        group(PositionType.ANGLE, AxesPos([1])),
        group(PositionType.BASE, replace(cartesian, pos=[1.0])),
        group(PositionType.BASE, replace(cartesian, pos=[1.0] * 5 + [True])),
        group(PositionType.BASE, replace(cartesian, aux="bad")),
        group(PositionType.BASE, replace(cartesian, pos_config=None)),
        group(PositionType.BASE, replace(cartesian, pos_config=replace(cartesian.pos_config, ex1=1))),
        group(PositionType.BASE, replace(cartesian, pos_config=replace(cartesian.pos_config, side=2**31))),
    ]
    for item in bad_items:
        with pytest.raises(YNXValidationError):
            api.set_increment_move(1, 2, [item])
    for requests in (None, (), "bad"):
        with pytest.raises(YNXValidationError):
            api.set_increment_move(1, 2, requests)
    assert not api.stub.SetIncrementMove.called


def test_invalid_later_group_is_not_partially_sent(api):
    with pytest.raises(YNXValidationError):
        api.set_increment_move(1, 2, [group(), group(group_no=-1)])
    assert not api.stub.SetIncrementMove.called


def test_sync_and_required_arguments_are_not_public(api):
    with pytest.raises(TypeError):
        IncrementMoveGroup(0, 0, PositionType.PULSE, PulsePos([]), sync=True)
    with pytest.raises(TypeError):
        api.set_increment_move(1, 2, [], sync=True)
    with pytest.raises(TypeError):
        api.set_increment_move(1)
    assert not api.stub.SetIncrementMove.called


class FakeRpcError(grpc.RpcError):
    status = grpc.StatusCode.DEADLINE_EXCEEDED

    def code(self):
        return self.status

    def details(self):
        return "deadline exceeded"


@pytest.mark.parametrize("method,args,rpc", [
    ("start_increment_move", (), "StartIncrementMove"),
    ("stop_increment_move", (1,), "StopIncrementMove"),
    ("set_increment_move", (1, 2, []), "SetIncrementMove"),
])
@pytest.mark.parametrize("status", [grpc.StatusCode.DEADLINE_EXCEEDED, grpc.StatusCode.UNAVAILABLE])
def test_transport_errors(api, method, args, rpc, status):
    cause = FakeRpcError()
    cause.status = status
    getattr(api.stub, rpc).side_effect = cause
    with pytest.raises(YNXTransportError) as error:
        getattr(api, method)(*args, timeout=0.1)
    assert error.value.api_name == f"IncrementMoveService.{rpc}"
    assert error.value.grpc_status_name == status.name
    assert error.value.grpc_status_code == status.value[0]
    assert error.value.details == "deadline exceeded"
    assert isinstance(error.value.__cause__, FakeRpcError)
