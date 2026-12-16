from dataclasses import FrozenInstanceError, fields
from unittest.mock import Mock

import pytest

from src.client.services import realtime_monitor, variable
from src.client.types.common import StatusCode
from src.client.types.position import (
    PosConfig, PosConfigAngle180, PosConfigElbow, PosConfigFlip, PosConfigSide,
    PositionType,
)
from src.gen import monitor_api_pb2, variable_api_pb2, timestamp_pb2


MONITOR = [
    ("get_pulse", "GetPulse", "pulse_pos", False),
    ("get_axes_pos", "GetAxesPos", "axes_pos", False),
    ("get_cartesian_pos", "GetCartesianPos", "cartesian_pos", False),
    ("get_feedback_pulse", "GetFeedbackPulse", "pulse_pos", False),
    ("get_feedback_axes_pos", "GetFeedbackAxesPos", "axes_pos", False),
    ("get_feedback_cartesian_pos", "GetFeedbackCartesianPos", "cartesian_pos", False),
    ("get_pulse_stream", "GetPulseStream", "pulse_pos", True),
    ("get_axes_pos_stream", "GetAxesPosStream", "axes_pos", True),
    ("get_cartesian_pos_stream", "GetCartesianPosStream", "cartesian_pos", True),
    ("get_feedback_pulse_stream", "GetFeedbackPulseStream", "pulse_pos", True),
    ("get_feedback_axes_pos_stream", "GetFeedbackAxesPosStream", "axes_pos", True),
    ("get_feedback_cartesian_pos_stream", "GetFeedbackCartesianPosStream", "cartesian_pos", True),
]


def monitor_result(method, rpc, streaming, response):
    api = object.__new__(realtime_monitor.RealtimeMonitorAPI)
    api._stub = Mock()
    getattr(api._stub, rpc).return_value = iter([response]) if streaming else response
    kwargs = {"group_no": 0}
    if "cartesian" in method:
        kwargs.update(tool_no=123, pos_type=PositionType.BASE)
    if streaming:
        kwargs["rate"] = 1
    result = getattr(api, method)(**kwargs)
    return next(iter(result)) if streaming else result


@pytest.mark.parametrize("method,rpc,field,streaming", MONITOR)
@pytest.mark.parametrize("status", [1, 2, 987])
@pytest.mark.parametrize("present", [False, True])
def test_monitor_position_conversion(method, rpc, field, streaming, status, present):
    response = getattr(monitor_api_pb2, rpc + "Response")(status=status)
    if present:
        response.timestamp.CopyFrom(timestamp_pb2.Timestamp(time=42))
    if field == "cartesian_pos":
        if present:
            response.cartesian_pos.pos.point.x = 1.0
            response.cartesian_pos.pos.orient.rz = -2.0
            response.cartesian_pos.aux = 3.0
            response.cartesian_pos.pos_config.side = 987
            response.cartesian_pos.pos_config.elbow = 1
            response.tool_no = 8
    elif present:
        getattr(response, field).pos.extend([1, -2, 3])
        if method == "get_feedback_pulse_stream":
            response.tool_no = 8
    result = monitor_result(method, rpc, streaming, response)
    assert result.status == StatusCode(
        status, {1: "STATUS_SUCCESS", 2: "STATUS_UNKNOWN_ERROR"}.get(status, "UNKNOWN_STATUS_987")
    )
    assert result.timestamp == (42 if present else None)
    assert type(result.position) is list
    assert type(result) is getattr(realtime_monitor, rpc + "Response")
    assert tuple(result) == tuple(getattr(result, name) for name in result._fields)
    if field == "cartesian_pos":
        assert result.position == ([1., 0., 0., 0., 0., -2.] if present else [0.] * 6)
        assert all(type(item) is float for item in result.position)
        assert type(result.info) is realtime_monitor.MonitorCartesianInfo
        assert result.info.tool_no == (8 if present else 0)
        assert result.info.aux == (3. if present else 0.)
        assert result.info.pos_config.side == (987 if present else PosConfigSide.UNSPECIFIED)
        assert result.info.pos_config.elbow is (PosConfigElbow.UPPER if present else PosConfigElbow.UNSPECIFIED)
    else:
        assert result.position == ([1, -2, 3] if present else [])
        assert all(type(item) is (int if field == "pulse_pos" else float) for item in result.position)
        if method == "get_feedback_pulse_stream":
            assert type(result.info) is realtime_monitor.MonitorFeedbackPulseStreamInfo
            assert result.info.tool_no == (8 if present else 0)
        else:
            assert not hasattr(result, "info")


@pytest.mark.parametrize("method,rpc,field,streaming", [case for case in MONITOR if case[2] == "cartesian_pos"])
@pytest.mark.parametrize("status", [1, 2])
@pytest.mark.parametrize("missing", ["pos", "point", "orient", "pos_config", "none"])
def test_monitor_cartesian_partial_fields(method, rpc, field, streaming, status, missing):
    response = getattr(monitor_api_pb2, rpc + "Response")(status=status, tool_no=17)
    cart = response.cartesian_pos
    cart.aux = 4.
    if missing != "pos":
        if missing != "point":
            cart.pos.point.x, cart.pos.point.y, cart.pos.point.z = 1., 2., 3.
        if missing != "orient":
            cart.pos.orient.rx, cart.pos.orient.ry, cart.pos.orient.rz = 4., 5., 6.
    if missing != "pos_config":
        cart.pos_config.flip = 987
        cart.pos_config.ex1 = True
    result = monitor_result(method, rpc, streaming, response)
    assert result.position == (
        ([0.] * 3 if missing in ("pos", "point") else [1., 2., 3.])
        + ([0.] * 3 if missing in ("pos", "orient") else [4., 5., 6.])
    )
    assert result.info.tool_no == 17 and result.info.aux == 4.
    config = result.info.pos_config
    assert type(config) is PosConfig
    assert config.side is PosConfigSide.UNSPECIFIED
    assert config.elbow is PosConfigElbow.UNSPECIFIED
    assert config.flip == (PosConfigFlip.UNSPECIFIED if missing == "pos_config" else 987)
    assert config.r180 is config.t180 is config.s180 is PosConfigAngle180.UNSPECIFIED
    assert config.ex1 is (missing != "pos_config") and config.ex2 is False


@pytest.mark.parametrize("info_type,names,values", [
    (realtime_monitor.MonitorCartesianInfo, ("aux", "pos_config", "tool_no"),
     (0., PosConfig(0, 0, 0, 0, 0, 0, False, False), 3)),
    (realtime_monitor.MonitorFeedbackPulseStreamInfo, ("tool_no",), (3,)),
])
def test_monitor_info_types_are_frozen(info_type, names, values):
    info = info_type(*values)
    assert tuple(field.name for field in fields(info)) == names
    with pytest.raises(FrozenInstanceError):
        info.tool_no = 9
    with pytest.raises(TypeError):
        iter(info)


@pytest.mark.parametrize("kind,field,info_type", [
    ("robot", None, variable.RobotUnselectedInfo),
    ("robot", "pulse", variable.RobotPulseInfo),
    ("robot", "base", variable.RobotCartesianInfo),
    ("robot", "robot", variable.RobotCartesianInfo),
    ("robot", "user", variable.RobotCartesianInfo),
    ("robot", "tool", variable.RobotCartesianInfo),
    ("base", None, variable.BaseUnselectedInfo),
    ("base", "pulse", variable.BasePulseInfo),
    ("base", "base", variable.BaseCartesianInfo),
    ("station", None, variable.StationUnselectedInfo),
    ("station", "pulse", variable.StationPulseInfo),
])
@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("status", [1, 2])
def test_variable_info_follows_selection(kind, field, info_type, streaming, status):
    rpc = f"Get{kind.title()}PosVariable" + ("Stream" if streaming else "")
    response = getattr(variable_api_pb2, rpc + "Response")(status=status)
    if kind == "robot":
        response.tool_no, response.frame_aux_no = 7, 8
    if field == "pulse":
        response.pulse.pos.extend([9, -4, 3])
    elif field is not None:
        cart = getattr(response, field)
        cart.pos.point.x = 1.
        cart.pos.orient.rz = 6.
        cart.aux = 2.
    api = object.__new__(variable.VariableAPI)
    api.stub = Mock()
    getattr(api.stub, rpc).return_value = iter([response]) if streaming else response
    method = getattr(api, f"get_{kind}_pos_variable" + ("_stream" if streaming else ""))
    result = next(method(0, 1)) if streaming else method(0)
    assert result.status.code == status and result.timestamp is None
    assert type(result.info) is info_type
    assert result.info.position_type == (getattr(PositionType, field.upper()) if field else None)
    assert result.position == (None if field is None else [9, -4, 3] if field == "pulse"
                               else [1., 0., 0., 0., 0., 6.])
    assert tuple(result) == (result.status, result.timestamp, result.position, result.info)
    if kind == "robot":
        assert (result.info.tool_no, result.info.frame_aux_no) == (7, 8)
    if field in (None, "pulse"):
        assert not hasattr(result.info, "aux") and not hasattr(result.info, "pos_config")
    else:
        assert result.info.aux == 2. and type(result.info.pos_config) is PosConfig
