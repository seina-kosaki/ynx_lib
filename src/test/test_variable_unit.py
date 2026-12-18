import math
from dataclasses import FrozenInstanceError, replace
from enum import IntEnum
from typing import get_type_hints
from unittest.mock import Mock

import grpc
import pytest

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services import variable
from src.client.types.common import StatusCode
from src.client.types.position import (
    CartesianPos, PosConfig, PosConfigAngle180, PosConfigElbow, PosConfigFlip,
    PosConfigSide, PositionType, PulsePos,
)
from src.gen import timestamp_pb2, variable_api_pb2


KINDS = [
    ("byte", "Byte", 12), ("integer", "Integer", -12), ("double", "Double", -123),
    ("real", "Real", 1.5), ("string", "String", "文字列"),
    ("robot_pos", "RobotPos", None), ("base_pos", "BasePos", None),
    ("station_pos", "StationPos", None),
]


class FakeStream:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.cancel_calls = 0

    def __iter__(self):
        return self

    def __next__(self):
        return next(self.responses)

    def cancel(self):
        self.cancel_calls += 1


@pytest.fixture
def api():
    instance = object.__new__(variable.VariableAPI)
    instance.stub = Mock()
    return instance


@pytest.fixture
def cartesian():
    return CartesianPos([1.0, 2.0, 3.0, 4.0, 5.0, 6.0], 7.0,
                        PosConfig(1, 2, 1, 2, 1, 2, True, False))


def _pb_response(rpc, value, status=1):
    kwargs = {"status": status, "timestamp": timestamp_pb2.Timestamp(time=123)}
    if value is not None:
        kwargs["value"] = value
    elif rpc.startswith("Get") and "PosVariable" in rpc:
        from src.gen import position_types_pb2
        kwargs["pulse"] = position_types_pb2.PulsePos(pos=[1, -2])
    return getattr(variable_api_pb2, f"{rpc}Response")(**kwargs)


def test_stub_created_and_name_rpc_not_public():
    channel = Mock()
    api = variable.VariableAPI(channel)
    paths = [call.args[0] for call in channel.unary_unary.call_args_list]
    stream_paths = [call.args[0] for call in channel.unary_stream.call_args_list]
    assert len(paths) == 18 and len(stream_paths) == 8
    assert not hasattr(api, "get_variable_by_name") and not hasattr(api, "set_variable_by_name")


@pytest.mark.parametrize("kind,rpc_kind,value", KINDS)
@pytest.mark.parametrize("streaming", [False, True])
def test_get_and_stream_all_types(api, kind, rpc_kind, value, streaming):
    suffix = "Stream" if streaming else ""
    rpc = f"Get{rpc_kind}Variable{suffix}"
    response = _pb_response(rpc, value, status=2)
    stub = getattr(api.stub, rpc)
    stub.return_value = FakeStream([response]) if streaming else response
    method = getattr(api, f"get_{kind}_variable{'_stream' if streaming else ''}")
    result = list(method(7, 100, timeout=1.5))[0] if streaming else method(7, timeout=1.5)
    request = stub.call_args.args[0]
    assert type(request) is getattr(variable_api_pb2, f"{rpc}Request")
    assert request.no == 7
    if streaming:
        assert request.rate == 100
    assert stub.call_args.kwargs == {"timeout": 1.5}
    assert type(result) is getattr(variable, f"{rpc}Response")
    assert result.status == StatusCode(2, "STATUS_UNKNOWN_ERROR")
    assert result.timestamp == 123
    if value is not None:
        assert result.value == value
    else:
        assert result.position == [1, -2]
        assert result.info.position_type is PositionType.PULSE
        if kind == "robot_pos":
            assert result.info.tool_no == 0 and result.info.frame_aux_no == 0


@pytest.mark.parametrize("kind,rpc_kind,value", KINDS)
def test_set_all_types(api, cartesian, kind, rpc_kind, value):
    rpc = f"Set{rpc_kind}Variable"
    stub = getattr(api.stub, rpc)
    stub.return_value = _pb_response(rpc, None)
    if kind == "robot_pos":
        args = (3, PositionType.USER, cartesian, 2)
        kwargs = {"frame_aux_no": 5}
    elif kind == "base_pos":
        args = (3, PositionType.BASE, cartesian)
        kwargs = {}
    elif kind == "station_pos":
        args = (3, PulsePos([1, -2]))
        kwargs = {}
    else:
        args, kwargs = (3, value), {}
    result = getattr(api, f"set_{kind}_variable")(*args, timeout=2, **kwargs)
    request = stub.call_args.args[0]
    assert type(request) is getattr(variable_api_pb2, f"{rpc}Request") and request.no == 3
    assert stub.call_args.kwargs == {"timeout": 2}
    assert type(result) is getattr(variable, f"{rpc}Response")
    assert result.status == StatusCode(1, "STATUS_SUCCESS") and result.timestamp == 123
    if value is not None:
        assert request.value == value
    elif kind == "robot_pos":
        assert request.WhichOneof("pos") == "user"
        assert request.tool_no == 2 and request.HasField("frame_aux_no") and request.frame_aux_no == 5
    elif kind == "base_pos":
        assert request.WhichOneof("pos") == "base"
    else:
        assert request.WhichOneof("pos") == "pulse" and list(request.pulse.pos) == [1, -2]


@pytest.mark.parametrize("kind,rpc_kind,value", KINDS)
@pytest.mark.parametrize("operation", ["get", "stream", "set"])
def test_each_rpc_status_unknown_and_absent_timestamp(api, kind, rpc_kind, value, operation):
    rpc = (f"Set{rpc_kind}Variable" if operation == "set" else
           f"Get{rpc_kind}Variable{'Stream' if operation == 'stream' else ''}")
    response = _pb_response(rpc, value if operation != "set" else None, status=987)
    response.ClearField("timestamp")
    getattr(api.stub, rpc).return_value = FakeStream([response]) if operation == "stream" else response
    if operation == "get":
        result = getattr(api, f"get_{kind}_variable")(0)
    elif operation == "stream":
        result = next(iter(getattr(api, f"get_{kind}_variable_stream")(0, 1.0)))
    elif kind == "robot_pos":
        result = api.set_robot_pos_variable(0, PositionType.PULSE, PulsePos([]), 0)
    elif kind == "base_pos":
        result = api.set_base_pos_variable(0, PositionType.PULSE, PulsePos([]))
    elif kind == "station_pos":
        result = api.set_station_pos_variable(0, PulsePos([]))
    else:
        result = getattr(api, f"set_{kind}_variable")(0, value)
    assert result.status == StatusCode(987, "UNKNOWN_STATUS_987") and result.timestamp is None


@pytest.mark.parametrize("rpc", ["GetRobotPosVariable", "GetBasePosVariable", "GetStationPosVariable"])
def test_missing_position_oneof_is_preserved(api, rpc):
    getattr(api.stub, rpc).return_value = _pb_response(rpc, None)
    getattr(api.stub, rpc).return_value.ClearField("pulse")
    method = {"GetRobotPosVariable": api.get_robot_pos_variable,
              "GetBasePosVariable": api.get_base_pos_variable,
              "GetStationPosVariable": api.get_station_pos_variable}[rpc]
    result = method(0)
    assert result.info.position_type is None and result.position is None


@pytest.mark.parametrize("field,position_type", [
    ("base", PositionType.BASE), ("robot", PositionType.ROBOT),
    ("user", PositionType.USER), ("tool", PositionType.TOOL),
])
def test_cartesian_presence_and_position_type(api, field, position_type):
    proto = variable_api_pb2.GetRobotPosVariableResponse(status=1, tool_no=5, frame_aux_no=7)
    cart = getattr(proto, field)
    cart.SetInParent()
    api.stub.GetRobotPosVariable.return_value = proto
    result = api.get_robot_pos_variable(1)
    assert result.info.position_type == position_type
    assert result.info.tool_no == 5 and result.info.frame_aux_no == 7
    assert result.position == _empty_position()
    assert result.info.aux == 0.0 and result.info.pos_config == _empty_config()
    cart.pos.SetInParent()
    result = api.get_robot_pos_variable(1)
    assert result.position == _empty_position()
    cart.pos.point.x, cart.pos.point.y, cart.pos.point.z = 1.0, 2.0, 3.0
    result = api.get_robot_pos_variable(1)
    assert result.position == [1.0, 2.0, 3.0, 0.0, 0.0, 0.0]
    cart.pos.orient.rx, cart.pos.orient.ry, cart.pos.orient.rz = 4.0, 5.0, 6.0
    cart.pos_config.side = 987
    result = api.get_robot_pos_variable(1)
    assert result.position == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    assert result.info.pos_config.side == 987


def _empty_position():
    return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def _empty_config():
    return PosConfig(PosConfigSide.UNSPECIFIED, PosConfigElbow.UNSPECIFIED,
                     PosConfigFlip.UNSPECIFIED, PosConfigAngle180.UNSPECIFIED,
                     PosConfigAngle180.UNSPECIFIED, PosConfigAngle180.UNSPECIFIED, False, False)


def test_position_info_types_are_frozen_and_match_contract():
    expected = {
        variable.RobotCartesianInfo: {
            "position_type": PositionType, "tool_no": int, "frame_aux_no": int,
            "aux": float, "pos_config": PosConfig,
        },
        variable.RobotPulseInfo: {
            "position_type": PositionType, "tool_no": int, "frame_aux_no": int,
        },
        variable.RobotUnselectedInfo: {
            "position_type": type(None), "tool_no": int, "frame_aux_no": int,
        },
        variable.BaseCartesianInfo: {
            "position_type": PositionType, "aux": float, "pos_config": PosConfig,
        },
        variable.BasePulseInfo: {"position_type": PositionType},
        variable.BaseUnselectedInfo: {"position_type": type(None)},
        variable.StationPulseInfo: {"position_type": PositionType},
        variable.StationUnselectedInfo: {"position_type": type(None)},
    }
    for info_type, hints in expected.items():
        assert get_type_hints(info_type) == hints
        instance = info_type(**{
            name: (PositionType.PULSE if typ is PositionType else
                  _empty_config() if typ is PosConfig else
                  1.0 if typ is float else
                  1 if typ is int else None)
            for name, typ in hints.items()
        })
        with pytest.raises(FrozenInstanceError):
            instance.position_type = PositionType.BASE


@pytest.mark.parametrize("kind", ["robot", "base"])
@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("status", [1, 2])
@pytest.mark.parametrize("missing", ["all", "pos", "point", "orient", "pos_config", "none"])
def test_cartesian_defaults_partial_values_and_presence(api, kind, streaming, status, missing):
    rpc = f"Get{kind.title()}PosVariable" + ("Stream" if streaming else "")
    proto = getattr(variable_api_pb2, rpc + "Response")(status=status)
    cart = proto.base
    cart.SetInParent()
    cart.aux = 9.0
    if missing not in ("all", "pos"):
        cart.pos.SetInParent()
        if missing != "point":
            cart.pos.point.x = 1.5
        if missing != "orient":
            cart.pos.orient.rz = -2.5
    if missing not in ("all", "pos_config"):
        cart.pos_config.side = 987
        cart.pos_config.elbow = 1
        cart.pos_config.ex1 = True
    before = proto.SerializeToString()
    stub = getattr(api.stub, rpc)
    stub.return_value = FakeStream([proto]) if streaming else proto
    method = getattr(api, f"get_{kind}_pos_variable" + ("_stream" if streaming else ""))
    result = next(method(0, 1)) if streaming else method(0)
    assert result.status.code == status and result.timestamp is None
    assert result.info.position_type is PositionType.BASE
    position = result.position
    assert type(position) is list
    assert len(position) == 6 and all(type(value) is float for value in position)
    assert not isinstance(position, CartesianPos)
    assert type(result.info.pos_config) is PosConfig
    assert result.info.aux == 9.0
    assert position == [
        1.5 if missing not in ("all", "pos", "point") else 0.0, 0.0, 0.0,
        0.0, 0.0, -2.5 if missing not in ("all", "pos", "orient") else 0.0,
    ]
    config = result.info.pos_config
    if missing in ("all", "pos_config"):
        assert config == _empty_config()
        assert config.side is PosConfigSide.UNSPECIFIED
        assert config.elbow is PosConfigElbow.UNSPECIFIED
        assert config.flip is PosConfigFlip.UNSPECIFIED
        assert config.r180 is config.t180 is config.s180 is PosConfigAngle180.UNSPECIFIED
        assert config.ex1 is config.ex2 is False
    else:
        assert type(config.side) is int and config.side == 987
        assert config.elbow is PosConfigElbow.UPPER and config.ex1 is True
    assert proto.SerializeToString() == before


@pytest.mark.parametrize("kind", ["robot", "base"])
@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("status", [1, 2])
def test_cartesian_coordinate_order_and_metadata(api, kind, streaming, status):
    rpc = f"Get{kind.title()}PosVariable" + ("Stream" if streaming else "")
    proto = getattr(variable_api_pb2, rpc + "Response")(
        status=status, timestamp=timestamp_pb2.Timestamp(time=456)
    )
    cart = proto.base
    cart.pos.point.x, cart.pos.point.y, cart.pos.point.z = 1.0, -2.0, 3.0
    cart.pos.orient.rx, cart.pos.orient.ry, cart.pos.orient.rz = -4.0, 5.0, -6.0
    cart.aux = 7.0
    cart.pos_config.flip = 987
    if kind == "robot":
        proto.tool_no = 8
        proto.frame_aux_no = 9
    stub = getattr(api.stub, rpc)
    stub.return_value = FakeStream([proto, proto]) if streaming else proto
    method = getattr(api, f"get_{kind}_pos_variable" + ("_stream" if streaming else ""))
    results = list(method(0, 1)) if streaming else [method(0)]
    assert len(results) == (2 if streaming else 1)
    for result in results:
        assert result.status == StatusCode(
            status, "STATUS_SUCCESS" if status == 1 else "STATUS_UNKNOWN_ERROR"
        )
        assert result.timestamp == 456 and result.info.position_type is PositionType.BASE
        assert type(result.position) is list
        assert result.position == [1.0, -2.0, 3.0, -4.0, 5.0, -6.0]
        assert all(type(value) is float for value in result.position)
        assert result.info.aux == 7.0
        assert type(result.info.pos_config.flip) is int
        assert result.info.pos_config.flip == 987
        if kind == "robot":
            assert (result.info.tool_no, result.info.frame_aux_no) == (8, 9)


@pytest.mark.parametrize("kind", ["robot", "base", "station"])
@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("status", [1, 2])
def test_empty_pulse_and_unselected_oneof(api, kind, streaming, status):
    rpc = f"Get{kind.title()}PosVariable" + ("Stream" if streaming else "")
    proto = getattr(variable_api_pb2, rpc + "Response")(status=status)
    stub = getattr(api.stub, rpc)
    method = getattr(api, f"get_{kind}_pos_variable" + ("_stream" if streaming else ""))
    def get():
        stub.return_value = FakeStream([proto]) if streaming else proto
        return next(method(0, 1)) if streaming else method(0)
    assert proto.WhichOneof("pos") is None
    absent = get()
    assert absent.info.position_type is None and absent.position is None and absent.timestamp is None
    proto.pulse.SetInParent()
    assert proto.WhichOneof("pos") == "pulse"
    selected = get()
    assert selected.status.code == status
    assert selected.info.position_type is PositionType.PULSE and selected.position == []


@pytest.mark.parametrize("kind", ["robot", "base"])
@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("status", [1, 2])
def test_cartesian_empty_and_explicit_zero_are_indistinguishable(api, kind, streaming, status):
    rpc = f"Get{kind.title()}PosVariable" + ("Stream" if streaming else "")
    proto = getattr(variable_api_pb2, rpc + "Response")(status=status)
    proto.base.SetInParent()
    stub = getattr(api.stub, rpc)
    method = getattr(api, f"get_{kind}_pos_variable" + ("_stream" if streaming else ""))
    def get():
        stub.return_value = FakeStream([proto]) if streaming else proto
        return next(method(0, 1)) if streaming else method(0)
    empty = get().position
    proto.base.pos.point.SetInParent()
    proto.base.pos.orient.SetInParent()
    proto.base.pos_config.SetInParent()
    assert get().position == empty == _empty_position()


@pytest.mark.parametrize("position_type,field", [
    (PositionType.PULSE, "pulse"), (PositionType.BASE, "base"), (PositionType.ROBOT, "robot"),
    (PositionType.USER, "user"), (PositionType.TOOL, "tool"),
])
def test_robot_set_all_oneofs_and_optional_frame(api, cartesian, position_type, field):
    api.stub.SetRobotPosVariable.return_value = _pb_response("SetRobotPosVariable", None)
    position = PulsePos([]) if position_type == PositionType.PULSE else cartesian
    kwargs = {"frame_aux_no": 0} if position_type == PositionType.USER else {}
    api.set_robot_pos_variable(0, position_type, position, 0, **kwargs)
    request = api.stub.SetRobotPosVariable.call_args.args[0]
    assert request.WhichOneof("pos") == field
    assert request.HasField("frame_aux_no") == (position_type == PositionType.USER)


def test_invalid_position_inputs_do_not_send(api, cartesian):
    for kind, position, tool, frame in [
        (PositionType.USER, cartesian, 0, None),
        (PositionType.BASE, PulsePos([]), 0, None),
        (PositionType.PULSE, cartesian, 0, None),
        (PositionType.TOOL, cartesian, True, None),
        (PositionType.USER, cartesian, 0, 2**31),
        (1, PulsePos([]), 0, None),
        (PositionType.BASE, replace(cartesian, pos=[1.0]), 0, None),
    ]:
        with pytest.raises(YNXValidationError):
            api.set_robot_pos_variable(0, kind, position, tool, frame_aux_no=frame)
    with pytest.raises(YNXValidationError):
        api.set_base_pos_variable(0, PositionType.TOOL, cartesian)
    with pytest.raises(YNXValidationError):
        api.set_station_pos_variable(0, cartesian)
    api.stub.SetRobotPosVariable.assert_not_called()
    api.stub.SetBasePosVariable.assert_not_called()
    api.stub.SetStationPosVariable.assert_not_called()


class Number(IntEnum):
    ONE = 1


@pytest.mark.parametrize("no", [True, Number.ONE, -(2**31)-1, 2**31, 1.0])
def test_invalid_number(api, no):
    with pytest.raises(YNXValidationError):
        api.get_byte_variable(no)
    api.stub.GetByteVariable.assert_not_called()


@pytest.mark.parametrize("method,value", [
    ("set_byte_variable", -1), ("set_byte_variable", 2**32),
    ("set_byte_variable", True), ("set_integer_variable", -(2**31)-1),
    ("set_double_variable", 2**31), ("set_double_variable", 1.0),
    ("set_real_variable", True), ("set_real_variable", False),
    ("set_real_variable", "1"), ("set_real_variable", 3.5e38),
    ("set_real_variable", -3.5e38),
    ("set_real_variable", int(variable._FLOAT32_MAX) + 1),
    ("set_real_variable", -(int(variable._FLOAT32_MAX) + 1)),
    ("set_real_variable", 10**400), ("set_real_variable", -(10**400)),
    ("set_string_variable", "あ" * 17), ("set_string_variable", "\ud800"),
])
def test_invalid_scalar_values_are_not_sent(api, method, value):
    with pytest.raises(YNXValidationError):
        getattr(api, method)(0, value)
    assert not any(call[0].startswith("Set") for call in api.stub.method_calls)


def test_scalar_boundaries_and_float32(api):
    for rpc in ("SetByteVariable", "SetIntegerVariable", "SetDoubleVariable",
                "SetRealVariable", "SetStringVariable"):
        getattr(api.stub, rpc).return_value = _pb_response(rpc, None)
    for value in (0, 2**32-1):
        api.set_byte_variable(0, value)
    for value in (-(2**31), 2**31-1):
        api.set_integer_variable(0, value)
        api.set_double_variable(0, value)
    api.set_string_variable(0, "あ" * 16)
    assert api.stub.SetStringVariable.call_args.args[0].value == "あ" * 16
    for value in (float("nan"), float("inf"), float("-inf"), 1e-100):
        api.set_real_variable(0, value)
        actual = api.stub.SetRealVariable.call_args.args[0].value
        assert (math.isnan(actual) if math.isnan(value) else actual == (0.0 if value == 1e-100 else value))


@pytest.mark.parametrize("value,expected", [
    (0, 0.0), (10, 10.0), (-10, -10.0), (2**24 + 1, float(2**24)),
    (int(variable._FLOAT32_MAX), variable._FLOAT32_MAX),
    (-int(variable._FLOAT32_MAX), -variable._FLOAT32_MAX),
    (variable._FLOAT32_MAX, variable._FLOAT32_MAX),
    (-variable._FLOAT32_MAX, -variable._FLOAT32_MAX),
])
def test_real_set_accepts_int_and_float(api, value, expected):
    api.stub.SetRealVariable.return_value = _pb_response("SetRealVariable", None)
    api.set_real_variable(0, value)
    request = api.stub.SetRealVariable.call_args.args[0]
    assert type(request.value) is float
    assert request.value == expected


def test_real_set_value_annotation():
    assert get_type_hints(variable.VariableAPI.set_real_variable)["value"] == int | float


@pytest.mark.parametrize("value", [
    int(variable._FLOAT32_MAX) + 1, -(int(variable._FLOAT32_MAX) + 1),
    10**400, -(10**400),
])
def test_real_set_out_of_range_int_is_validation_error(api, value):
    with pytest.raises(YNXValidationError, match="float32"):
        api.set_real_variable(0, value)
    api.stub.SetRealVariable.assert_not_called()


@pytest.mark.parametrize("rate", [True, "1", float("nan"), float("inf"), float("-inf"),
                                  251, -1e100])
def test_invalid_stream_rate_is_not_sent(api, rate):
    with pytest.raises(YNXValidationError):
        api.get_byte_variable_stream(0, rate)
    api.stub.GetByteVariableStream.assert_not_called()


@pytest.mark.parametrize("rate", [-1.0, 0, 250, 1e-100])
def test_stream_rate_boundaries(api, rate):
    api.stub.GetByteVariableStream.return_value = FakeStream([])
    stream = api.get_byte_variable_stream(0, rate)
    assert list(stream) == [] and list(stream) == []


class FakeRpcError(grpc.RpcError):
    def __init__(self, status):
        self.status = status

    def code(self):
        return self.status

    def details(self):
        return "通信エラー"


@pytest.mark.parametrize("status", [grpc.StatusCode.CANCELLED, grpc.StatusCode.UNAVAILABLE])
@pytest.mark.parametrize("cancelled", [False, True])
def test_stream_cancel_error_race(api, status, cancelled):
    class RaceStream(FakeStream):
        def __next__(self):
            if cancelled:
                stream.cancel()
            raise FakeRpcError(status)
    source = RaceStream([])
    api.stub.GetByteVariableStream.return_value = source
    stream = api.get_byte_variable_stream(0, 10.0)
    if cancelled and status == grpc.StatusCode.CANCELLED:
        assert list(stream) == []
    else:
        with pytest.raises(YNXTransportError) as error:
            list(stream)
        assert error.value.grpc_status_name == status.name


def test_cancel_context_and_discard_received(api):
    class RaceStream(FakeStream):
        def __next__(self):
            stream.cancel()
            return _pb_response("GetByteVariableStream", 4)
    source = RaceStream([])
    api.stub.GetByteVariableStream.return_value = source
    stream = api.get_byte_variable_stream(0, 10.0)
    with stream:
        assert list(stream) == []
    assert list(stream) == [] and source.cancel_calls == 1


@pytest.mark.parametrize("kind,rpc_kind,value", KINDS)
def test_grpc_failure_all_gets(api, kind, rpc_kind, value):
    rpc = f"Get{rpc_kind}Variable"
    cause = FakeRpcError(grpc.StatusCode.UNAVAILABLE)
    getattr(api.stub, rpc).side_effect = cause
    with pytest.raises(YNXTransportError) as error:
        getattr(api, f"get_{kind}_variable")(0)
    assert error.value.api_name == f"VariableService.{rpc}"
    assert error.value.details == "通信エラー" and error.value.__cause__ is cause


@pytest.mark.parametrize("kind,rpc_kind,value", KINDS)
@pytest.mark.parametrize("operation", ["set", "stream_start", "stream_next"])
def test_grpc_failure_sets_and_streams(api, kind, rpc_kind, value, operation):
    rpc = (f"Set{rpc_kind}Variable" if operation == "set"
           else f"Get{rpc_kind}VariableStream")
    cause = FakeRpcError(grpc.StatusCode.UNAVAILABLE)
    stub = getattr(api.stub, rpc)
    if operation == "stream_next":
        class ErrorStream(FakeStream):
            def __next__(self):
                raise cause
        stub.return_value = ErrorStream([])
    else:
        stub.side_effect = cause
    with pytest.raises(YNXTransportError) as error:
        if operation.startswith("stream"):
            result = getattr(api, f"get_{kind}_variable_stream")(0, 1)
            if operation == "stream_next":
                next(result)
        elif kind == "robot_pos":
            api.set_robot_pos_variable(0, PositionType.PULSE, PulsePos([]), 0)
        elif kind == "base_pos":
            api.set_base_pos_variable(0, PositionType.PULSE, PulsePos([]))
        elif kind == "station_pos":
            api.set_station_pos_variable(0, PulsePos([]))
        else:
            getattr(api, f"set_{kind}_variable")(0, value)
    assert error.value.api_name == f"VariableService.{rpc}"
    assert error.value.grpc_status_name == "UNAVAILABLE" and error.value.__cause__ is cause


def test_cancel_after_conversion_discards_response(api, monkeypatch):
    source = FakeStream([_pb_response("GetByteVariableStream", 1)])
    api.stub.GetByteVariableStream.return_value = source
    stream = api.get_byte_variable_stream(0, 1)
    original = variable._result

    def convert_and_cancel(*args):
        result = original(*args)
        stream.cancel()
        return result

    monkeypatch.setattr(variable, "_result", convert_and_cancel)
    assert list(stream) == [] and list(stream) == [] and source.cancel_calls == 1


@pytest.mark.parametrize("status", [grpc.StatusCode.CANCELLED, grpc.StatusCode.UNAVAILABLE])
def test_stream_cancel_after_yield_preserves_error(api, status):
    class ResponseThenError(FakeStream):
        def __next__(self):
            try:
                return super().__next__()
            except StopIteration:
                raise FakeRpcError(status)
    api.stub.GetByteVariableStream.return_value = ResponseThenError([
        _pb_response("GetByteVariableStream", 1)
    ])
    stream = api.get_byte_variable_stream(0, 1)
    assert next(stream).value == 1
    stream.cancel()
    if status == grpc.StatusCode.CANCELLED:
        with pytest.raises(StopIteration):
            next(stream)
    else:
        with pytest.raises(YNXTransportError) as error:
            next(stream)
        assert error.value.grpc_status_name == "UNAVAILABLE"
