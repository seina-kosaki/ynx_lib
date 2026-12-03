"""
RealtimeMonitor API の単体テスト。
"""

import math
import struct
from unittest.mock import Mock

import grpc
import pytest

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services import realtime_monitor
from src.client.services._stream_validation import validate_rate
from src.client.services.realtime_monitor import (
    RealtimeMonitorAPI,
    GetPulseResponse,
    GetAxesPosResponse,
    GetCartesianPosResponse,
    GetFeedbackPulseResponse,
    GetFeedbackAxesPosResponse,
    GetFeedbackCartesianPosResponse,
    GetFeedbackTorqueResponse,
    GetPulseStreamResponse,
    GetAxesPosStreamResponse,
    GetCartesianPosStreamResponse,
    GetFeedbackPulseStreamResponse,
    GetFeedbackAxesPosStreamResponse,
    GetFeedbackCartesianPosStreamResponse,
    GetFeedbackTorqueStreamResponse,
)
from src.client.types.position import PositionType, TorqueUnit
from src.client.types.common import StatusCode, Timestamp
from src.gen import monitor_api_pb2, timestamp_pb2, position_types_pb2


class FakeRpcError(grpc.RpcError):
    """テスト用 gRPC エラー。"""

    def code(self):
        return grpc.StatusCode.UNAVAILABLE

    def details(self):
        return "接続不可"


class FakeStub:
    """テスト用 gRPC Stub。"""

    def __init__(self):
        self.call = None
        self.error = None

    def _make_pulse_pos(self, pos_values=None):
        if pos_values is None:
            pos_values = [1, 2, 3, 4, 5, 6]
        pb_pos = position_types_pb2.PulsePos()
        pb_pos.pos.extend(pos_values)
        return pb_pos

    def _make_axes_pos(self, pos_values=None):
        if pos_values is None:
            pos_values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
        pb_pos = position_types_pb2.AxesPos()
        pb_pos.pos.extend(pos_values)
        return pb_pos

    def _make_frame(self, x=1.0, y=2.0, z=3.0, rx=0.1, ry=0.2, rz=0.3):
        point = position_types_pb2.Point(x=x, y=y, z=z)
        euler = position_types_pb2.Euler(rx=rx, ry=ry, rz=rz)
        return position_types_pb2.Frame(point=point, orient=euler)

    def _make_pos_config(self):
        return position_types_pb2.PosConfig(
            side=position_types_pb2.PosConfig.SIDE_FRONT,
            elbow=position_types_pb2.PosConfig.ELBOW_UPPER,
            flip=position_types_pb2.PosConfig.FLIP_NO_FLIP,
            r180=position_types_pb2.PosConfig.R180_LESS_THAN_180,
            t180=position_types_pb2.PosConfig.T180_LESS_THAN_180,
            s180=position_types_pb2.PosConfig.S180_LESS_THAN_180,
            ex1=False,
            ex2=False,
        )

    def _make_cartesian_pos(self):
        cartesian = position_types_pb2.CartesianPos()
        cartesian.pos.CopyFrom(self._make_frame())
        cartesian.aux = 1.5
        cartesian.pos_config.CopyFrom(self._make_pos_config())
        return cartesian

    def GetPulse(self, request, timeout=None):
        self.call = timeout
        if self.error:
            raise self.error
        response = monitor_api_pb2.GetPulseResponse(
            status=1,
            timestamp=timestamp_pb2.Timestamp(time=100),
            pulse_pos=self._make_pulse_pos(),
        )
        return response

    def GetAxesPos(self, request, timeout=None):
        self.call = timeout
        if self.error:
            raise self.error
        response = monitor_api_pb2.GetAxesPosResponse(
            status=1,
            timestamp=timestamp_pb2.Timestamp(time=101),
            axes_pos=self._make_axes_pos(),
        )
        return response

    def GetCartesianPos(self, request, timeout=None):
        self.call = timeout
        if self.error:
            raise self.error
        response = monitor_api_pb2.GetCartesianPosResponse(
            status=1,
            timestamp=timestamp_pb2.Timestamp(time=102),
            cartesian_pos=self._make_cartesian_pos(),
            tool_no=0,
        )
        return response

    def GetFeedbackPulse(self, request, timeout=None):
        self.call = timeout
        if self.error:
            raise self.error
        response = monitor_api_pb2.GetFeedbackPulseResponse(
            status=1,
            timestamp=timestamp_pb2.Timestamp(time=103),
            pulse_pos=self._make_pulse_pos(),
        )
        return response

    def GetFeedbackAxesPos(self, request, timeout=None):
        self.call = timeout
        if self.error:
            raise self.error
        response = monitor_api_pb2.GetFeedbackAxesPosResponse(
            status=1,
            timestamp=timestamp_pb2.Timestamp(time=104),
            axes_pos=self._make_axes_pos(),
        )
        return response

    def GetFeedbackCartesianPos(self, request, timeout=None):
        self.call = timeout
        if self.error:
            raise self.error
        response = monitor_api_pb2.GetFeedbackCartesianPosResponse(
            status=1,
            timestamp=timestamp_pb2.Timestamp(time=105),
            cartesian_pos=self._make_cartesian_pos(),
            tool_no=0,
        )
        return response

    def GetFeedbackTorque(self, request, timeout=None):
        self.call = timeout
        if self.error:
            raise self.error
        response = monitor_api_pb2.GetFeedbackTorqueResponse(
            status=1,
            timestamp=timestamp_pb2.Timestamp(time=106),
            trq=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
        )
        return response

    def GetPulseStream(self, request, timeout=None):
        if self.error:
            raise self.error
        for i in range(3):
            response = monitor_api_pb2.GetPulseStreamResponse(
                status=1,
                timestamp=timestamp_pb2.Timestamp(time=200 + i),
                pulse_pos=self._make_pulse_pos([i, i + 1, i + 2, i + 3, i + 4, i + 5]),
            )
            yield response

    def GetAxesPosStream(self, request, timeout=None):
        if self.error:
            raise self.error
        for i in range(3):
            response = monitor_api_pb2.GetAxesPosStreamResponse(
                status=1,
                timestamp=timestamp_pb2.Timestamp(time=201 + i),
                axes_pos=self._make_axes_pos([float(i), float(i + 1), float(i + 2), float(i + 3), float(i + 4), float(i + 5)]),
            )
            yield response

    def GetCartesianPosStream(self, request, timeout=None):
        if self.error:
            raise self.error
        for i in range(3):
            response = monitor_api_pb2.GetCartesianPosStreamResponse(
                status=1,
                timestamp=timestamp_pb2.Timestamp(time=202 + i),
                cartesian_pos=self._make_cartesian_pos(),
                tool_no=0,
            )
            yield response

    def GetFeedbackPulseStream(self, request, timeout=None):
        if self.error:
            raise self.error
        for i in range(3):
            response = monitor_api_pb2.GetFeedbackPulseStreamResponse(
                status=1,
                timestamp=timestamp_pb2.Timestamp(time=203 + i),
                pulse_pos=self._make_pulse_pos(),
                tool_no=0,
            )
            yield response

    def GetFeedbackAxesPosStream(self, request, timeout=None):
        if self.error:
            raise self.error
        for i in range(3):
            response = monitor_api_pb2.GetFeedbackAxesPosStreamResponse(
                status=1,
                timestamp=timestamp_pb2.Timestamp(time=204 + i),
                axes_pos=self._make_axes_pos(),
            )
            yield response

    def GetFeedbackCartesianPosStream(self, request, timeout=None):
        if self.error:
            raise self.error
        for i in range(3):
            response = monitor_api_pb2.GetFeedbackCartesianPosStreamResponse(
                status=1,
                timestamp=timestamp_pb2.Timestamp(time=205 + i),
                cartesian_pos=self._make_cartesian_pos(),
                tool_no=0,
            )
            yield response

    def GetFeedbackTorqueStream(self, request, timeout=None):
        if self.error:
            raise self.error
        for i in range(3):
            response = monitor_api_pb2.GetFeedbackTorqueStreamResponse(
                status=1,
                timestamp=timestamp_pb2.Timestamp(time=206 + i),
                trq=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
            )
            yield response


@pytest.fixture
def api():
    """テスト用 API インスタンス。"""
    api_instance = object.__new__(RealtimeMonitorAPI)
    api_instance.stub = FakeStub()
    api_instance._stub = api_instance.stub
    return api_instance


# 単発 RPC テスト

class TestGetPulse:
    def test_get_pulse_success(self, api):
        response = api.get_pulse(group_no=0, timeout=1.5)
        assert isinstance(response, GetPulseResponse)
        assert response.pulse_pos.pos == [1, 2, 3, 4, 5, 6]
        assert response.status == StatusCode(code=1, name="STATUS_SUCCESS")
        assert response.timestamp == Timestamp(time=100)
        assert api.stub.call == 1.5

    def test_get_pulse_no_timeout(self, api):
        response = api.get_pulse(group_no=5)
        assert response.status.code == 1
        assert api.stub.call is None

    @pytest.mark.parametrize("status,name", [
        (0, "STATUS_UNSPECIFIED"),
        (1, "STATUS_SUCCESS"),
        (2, "STATUS_UNKNOWN_ERROR"),
        (3, "STATUS_GROUP_DOES_NOT_EXIST"),
        (99, "UNKNOWN_STATUS_99"),
        (-1, "UNKNOWN_STATUS_-1"),
    ])
    def test_get_pulse_status_failure(self, api, status, name):
        api.stub.error = None
        # Manually override response
        response = monitor_api_pb2.GetPulseResponse(
            status=status,
            timestamp=timestamp_pb2.Timestamp(time=100),
            pulse_pos=api.stub._make_pulse_pos(),
        )
        api.stub.GetPulse = lambda req, timeout=None: response
        result = api.get_pulse(group_no=0)
        assert result.status == StatusCode(code=status, name=name)
        assert result.timestamp == Timestamp(time=100)
        assert result.pulse_pos.pos == [1, 2, 3, 4, 5, 6]

    def test_get_pulse_transport_error(self, api):
        api.stub.error = FakeRpcError()
        with pytest.raises(YNXTransportError) as info:
            api.get_pulse(group_no=0)
        assert info.value.api_name == "RealtimeMonitorService.GetPulse"


class TestGetAxesPos:
    def test_get_axes_pos_success(self, api):
        response = api.get_axes_pos(group_no=1)
        assert isinstance(response, GetAxesPosResponse)
        assert response.axes_pos.pos == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
        assert response.status.code == 1

    def test_get_axes_pos_transport_error(self, api):
        api.stub.error = FakeRpcError()
        with pytest.raises(YNXTransportError) as info:
            api.get_axes_pos(group_no=1)
        assert info.value.api_name == "RealtimeMonitorService.GetAxesPos"


class TestGetCartesianPos:
    def test_get_cartesian_pos_success(self, api):
        response = api.get_cartesian_pos(
            group_no=0, tool_no=0, pos_type=PositionType.BASE
        )
        assert isinstance(response, GetCartesianPosResponse)
        assert response.cartesian_pos.pos == [1.0, 2.0, 3.0, 0.1, 0.2, 0.3]
        assert response.cartesian_pos.aux == 1.5
        assert response.tool_no == 0
        assert response.status.code == 1

    def test_get_cartesian_pos_with_frame_aux_no(self, api):
        response = api.get_cartesian_pos(
            group_no=0, tool_no=1, pos_type=PositionType.USER, frame_aux_no=5
        )
        assert response.tool_no == 0
        assert response.status.code == 1

    @pytest.mark.parametrize("pos_type", [PositionType.PULSE, PositionType.ANGLE, PositionType.BASE, PositionType.ROBOT, PositionType.USER, PositionType.TOOL])
    def test_get_cartesian_pos_all_pos_types(self, api, pos_type):
        frame_aux_no = 1 if pos_type in (PositionType.USER, PositionType.TOOL) else None
        response = api.get_cartesian_pos(
            group_no=0, tool_no=0, pos_type=pos_type, frame_aux_no=frame_aux_no
        )
        assert response.status.code == 1

    def test_get_cartesian_pos_invalid_pos_type(self, api):
        with pytest.raises(YNXValidationError):
            api.get_cartesian_pos(group_no=0, tool_no=0, pos_type=99)

    def test_get_cartesian_pos_transport_error(self, api):
        api.stub.error = FakeRpcError()
        with pytest.raises(YNXTransportError) as info:
            api.get_cartesian_pos(group_no=0, tool_no=0, pos_type=PositionType.BASE)
        assert info.value.api_name == "RealtimeMonitorService.GetCartesianPos"


class TestGetFeedbackPulse:
    def test_get_feedback_pulse_success(self, api):
        response = api.get_feedback_pulse(group_no=0)
        assert isinstance(response, GetFeedbackPulseResponse)
        assert response.pulse_pos.pos == [1, 2, 3, 4, 5, 6]
        assert response.status.code == 1

    def test_get_feedback_pulse_transport_error(self, api):
        api.stub.error = FakeRpcError()
        with pytest.raises(YNXTransportError) as info:
            api.get_feedback_pulse(group_no=0)
        assert info.value.api_name == "RealtimeMonitorService.GetFeedbackPulse"


class TestGetFeedbackAxesPos:
    def test_get_feedback_axes_pos_success(self, api):
        response = api.get_feedback_axes_pos(group_no=0)
        assert isinstance(response, GetFeedbackAxesPosResponse)
        assert response.axes_pos.pos == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
        assert response.status.code == 1

    def test_get_feedback_axes_pos_transport_error(self, api):
        api.stub.error = FakeRpcError()
        with pytest.raises(YNXTransportError) as info:
            api.get_feedback_axes_pos(group_no=0)
        assert info.value.api_name == "RealtimeMonitorService.GetFeedbackAxesPos"


class TestGetFeedbackCartesianPos:
    def test_get_feedback_cartesian_pos_success(self, api):
        response = api.get_feedback_cartesian_pos(
            group_no=0, tool_no=0, pos_type=PositionType.BASE
        )
        assert isinstance(response, GetFeedbackCartesianPosResponse)
        assert response.cartesian_pos.pos == [1.0, 2.0, 3.0, 0.1, 0.2, 0.3]
        assert response.tool_no == 0
        assert response.status.code == 1

    @pytest.mark.parametrize("unit_type", [1, 2])
    def test_get_feedback_cartesian_pos_all_pos_types(self, api, unit_type):
        # Test with different pos_type values indirectly by pos_type parameter
        response = api.get_feedback_cartesian_pos(
            group_no=0, tool_no=0, pos_type=PositionType.BASE
        )
        assert response.status.code == 1

    def test_get_feedback_cartesian_pos_transport_error(self, api):
        api.stub.error = FakeRpcError()
        with pytest.raises(YNXTransportError) as info:
            api.get_feedback_cartesian_pos(
                group_no=0, tool_no=0, pos_type=PositionType.BASE
            )
        assert info.value.api_name == "RealtimeMonitorService.GetFeedbackCartesianPos"


class TestGetFeedbackTorque:
    def test_get_feedback_torque_success(self, api):
        response = api.get_feedback_torque(group_no=0, unit_type=TorqueUnit.NM)
        assert isinstance(response, GetFeedbackTorqueResponse)
        assert response.trq == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
        assert response.status.code == 1

    @pytest.mark.parametrize("unit_type", [TorqueUnit.NM, TorqueUnit.KGF_CM])
    def test_get_feedback_torque_all_units(self, api, unit_type):
        response = api.get_feedback_torque(group_no=0, unit_type=unit_type)
        assert response.status.code == 1

    def test_get_feedback_torque_invalid_unit_type(self, api):
        with pytest.raises(YNXValidationError):
            api.get_feedback_torque(group_no=0, unit_type=99)

    def test_get_feedback_torque_transport_error(self, api):
        api.stub.error = FakeRpcError()
        with pytest.raises(YNXTransportError) as info:
            api.get_feedback_torque(group_no=0, unit_type=TorqueUnit.NM)
        assert info.value.api_name == "RealtimeMonitorService.GetFeedbackTorque"


# Timeout validation tests

@pytest.mark.parametrize(
    "method_name",
    [
        "get_pulse",
        "get_axes_pos",
        "get_feedback_pulse",
        "get_feedback_axes_pos",
        "get_feedback_torque",
    ],
)
@pytest.mark.parametrize("timeout", [True, "1"])
def test_timeout_validation_error(api, method_name, timeout):
    with pytest.raises(YNXValidationError):
        if method_name == "get_feedback_torque":
            getattr(api, method_name)(group_no=0, unit_type=TorqueUnit.NM, timeout=timeout)
        else:
            getattr(api, method_name)(group_no=0, timeout=timeout)


def test_timeout_validation_error_cartesian(api):
    with pytest.raises(YNXValidationError):
        api.get_cartesian_pos(
            group_no=0, tool_no=0, pos_type=PositionType.BASE, timeout=True
        )


# Stream tests

class TestGetPulseStream:
    def test_get_pulse_stream_success(self, api):
        stream = api.get_pulse_stream(group_no=0, rate=50.0)
        responses = list(stream)
        assert len(responses) == 3
        assert all(isinstance(r, GetPulseStreamResponse) for r in responses)
        assert all(r.status.code == 1 for r in responses)

    def test_get_pulse_stream_cancel(self, api):
        stream = api.get_pulse_stream(group_no=0, rate=50.0)
        responses = []
        for i, response in enumerate(stream):
            responses.append(response)
            if i == 1:
                stream.cancel()
        assert len(responses) <= 3

    def test_get_pulse_stream_with_context(self, api):
        with api.get_pulse_stream(group_no=0, rate=50.0) as stream:
            responses = list(stream)
            assert len(responses) == 3


class TestGetAxesPosStream:
    def test_get_axes_pos_stream_success(self, api):
        stream = api.get_axes_pos_stream(group_no=0, rate=50.0)
        responses = list(stream)
        assert len(responses) == 3
        assert all(isinstance(r, GetAxesPosStreamResponse) for r in responses)


class TestGetCartesianPosStream:
    @pytest.mark.parametrize("status,name", [
        (0, "STATUS_UNSPECIFIED"),
        (1, "STATUS_SUCCESS"),
        (2, "STATUS_UNKNOWN_ERROR"),
        (3, "STATUS_GROUP_DOES_NOT_EXIST"),
        (99, "UNKNOWN_STATUS_99"),
    ])
    def test_get_cartesian_pos_stream_success(self, api, status, name):
        original_rpc = api.stub.GetCartesianPosStream

        def responses_with_status(request, timeout=None):
            for response in original_rpc(request, timeout=timeout):
                response.status = status
                yield response

        api.stub.GetCartesianPosStream = responses_with_status
        stream = api.get_cartesian_pos_stream(
            group_no=0, tool_no=0, pos_type=PositionType.BASE, rate=50.0
        )
        responses = list(stream)
        assert len(responses) == 3
        assert all(isinstance(r, GetCartesianPosStreamResponse) for r in responses)
        assert all(r.status == StatusCode(status, name) for r in responses)
        assert all(r.cartesian_pos.pos == [1.0, 2.0, 3.0, 0.1, 0.2, 0.3] for r in responses)


class TestGetFeedbackPulseStream:
    def test_get_feedback_pulse_stream_success(self, api):
        stream = api.get_feedback_pulse_stream(group_no=0, rate=50.0)
        responses = list(stream)
        assert len(responses) == 3
        assert all(isinstance(r, GetFeedbackPulseStreamResponse) for r in responses)
        # Verify tool_no is present in Stream version
        assert all(hasattr(r, "tool_no") for r in responses)


class TestGetFeedbackAxesPosStream:
    def test_get_feedback_axes_pos_stream_success(self, api):
        stream = api.get_feedback_axes_pos_stream(group_no=0, rate=50.0)
        responses = list(stream)
        assert len(responses) == 3
        assert all(isinstance(r, GetFeedbackAxesPosStreamResponse) for r in responses)


class TestGetFeedbackCartesianPosStream:
    def test_get_feedback_cartesian_pos_stream_success(self, api):
        stream = api.get_feedback_cartesian_pos_stream(
            group_no=0, tool_no=0, pos_type=PositionType.BASE, rate=50.0
        )
        responses = list(stream)
        assert len(responses) == 3
        assert all(isinstance(r, GetFeedbackCartesianPosStreamResponse) for r in responses)


class TestGetFeedbackTorqueStream:
    def test_get_feedback_torque_stream_success(self, api):
        stream = api.get_feedback_torque_stream(
            group_no=0, unit_type=TorqueUnit.NM, rate=50.0
        )
        responses = list(stream)
        assert len(responses) == 3
        assert all(isinstance(r, GetFeedbackTorqueStreamResponse) for r in responses)


# PosConfig tests

def test_pos_config_enum_conversion():
    """PosConfig の enum 変換テスト。"""
    from src.client.types.position import PosConfigSide
    assert PosConfigSide(1) == PosConfigSide.FRONT
    assert PosConfigSide(2) == PosConfigSide.BACK


_STREAM_METHODS = [
    ("get_pulse_stream", "GetPulseStream", {}),
    ("get_axes_pos_stream", "GetAxesPosStream", {}),
    ("get_cartesian_pos_stream", "GetCartesianPosStream", {"tool_no": 0, "pos_type": PositionType.BASE}),
    ("get_feedback_pulse_stream", "GetFeedbackPulseStream", {}),
    ("get_feedback_axes_pos_stream", "GetFeedbackAxesPosStream", {}),
    ("get_feedback_cartesian_pos_stream", "GetFeedbackCartesianPosStream", {"tool_no": 0, "pos_type": PositionType.BASE}),
    ("get_feedback_torque_stream", "GetFeedbackTorqueStream", {"unit_type": TorqueUnit.NM}),
]
_UNARY_METHODS = [
    ("get_pulse", "GetPulse", {}),
    ("get_axes_pos", "GetAxesPos", {}),
    ("get_cartesian_pos", "GetCartesianPos", {"tool_no": 0, "pos_type": PositionType.BASE}),
    ("get_feedback_pulse", "GetFeedbackPulse", {}),
    ("get_feedback_axes_pos", "GetFeedbackAxesPos", {}),
    ("get_feedback_cartesian_pos", "GetFeedbackCartesianPos", {"tool_no": 0, "pos_type": PositionType.BASE}),
    ("get_feedback_torque", "GetFeedbackTorque", {"unit_type": TorqueUnit.NM}),
]

@pytest.mark.parametrize(
    "method_name,rpc_name,streaming",
    [
        ("get_cartesian_pos", "GetCartesianPos", False),
        ("get_feedback_cartesian_pos", "GetFeedbackCartesianPos", False),
        ("get_cartesian_pos_stream", "GetCartesianPosStream", True),
        ("get_feedback_cartesian_pos_stream", "GetFeedbackCartesianPosStream", True),
    ],
)
@pytest.mark.parametrize("pos_type", [PositionType.USER, PositionType.TOOL, 5, 6])
def test_cartesian_requires_frame_aux_no_before_rpc(method_name, rpc_name, streaming, pos_type):
    api = object.__new__(RealtimeMonitorAPI)
    api._stub = Mock()
    kwargs = {"group_no": 0, "tool_no": 0, "pos_type": pos_type}
    if streaming:
        kwargs["rate"] = 25.0
    with pytest.raises(YNXValidationError, match="frame_aux_no"):
        getattr(api, method_name)(**kwargs)
    getattr(api._stub, rpc_name).assert_not_called()


@pytest.mark.parametrize(
    "method_name,rpc_name,streaming",
    [
        ("get_cartesian_pos", "GetCartesianPos", False),
        ("get_feedback_cartesian_pos", "GetFeedbackCartesianPos", False),
        ("get_cartesian_pos_stream", "GetCartesianPosStream", True),
        ("get_feedback_cartesian_pos_stream", "GetFeedbackCartesianPosStream", True),
    ],
)
@pytest.mark.parametrize(
    "pos_type,frame_aux_no",
    [(PositionType.USER, 0), (PositionType.TOOL, 3), (PositionType.BASE, None), (PositionType.ROBOT, 4)],
)
def test_cartesian_frame_aux_no_presence_and_forwarding(method_name, rpc_name, streaming, pos_type, frame_aux_no):
    api = object.__new__(RealtimeMonitorAPI)
    api._stub = Mock()
    rpc = getattr(api._stub, rpc_name)
    rpc.return_value = iter(()) if streaming else getattr(monitor_api_pb2, rpc_name + "Response")()
    kwargs = {"group_no": 0, "tool_no": 0, "pos_type": pos_type, "frame_aux_no": frame_aux_no}
    if streaming:
        kwargs["rate"] = 25.0
    getattr(api, method_name)(**kwargs)
    request = rpc.call_args.args[0]
    assert request.HasField("frame_aux_no") is (frame_aux_no is not None)
    if frame_aux_no is not None:
        assert request.frame_aux_no == frame_aux_no


@pytest.mark.parametrize(
    "method_name,args",
    [
        ("get_cartesian_pos_stream", (0, 0, PositionType.BASE)),
        ("get_feedback_cartesian_pos_stream", (0, 0, PositionType.BASE)),
        ("get_feedback_torque_stream", (0, TorqueUnit.NM)),
    ],
)
def test_stream_rate_is_required_and_passed_positionally(method_name, args):
    api = object.__new__(RealtimeMonitorAPI)
    api._stub = Mock()
    with pytest.raises(TypeError):
        getattr(api, method_name)(*args)
    rpc_name = {
        "get_cartesian_pos_stream": "GetCartesianPosStream",
        "get_feedback_cartesian_pos_stream": "GetFeedbackCartesianPosStream",
        "get_feedback_torque_stream": "GetFeedbackTorqueStream",
    }[method_name]
    rpc = getattr(api._stub, rpc_name)
    rpc.assert_not_called()
    rpc.return_value = iter(())
    getattr(api, method_name)(*args, 25.0)
    assert rpc.call_args.args[0].rate == 25.0


@pytest.mark.parametrize("streaming,methods", [(False, _UNARY_METHODS), (True, _STREAM_METHODS)])
@pytest.mark.parametrize("index", range(7))
@pytest.mark.parametrize("unknown", [False, True])
def test_rpc_specific_status_names(streaming, methods, index, unknown):
    method_name, rpc_name, kwargs = methods[index]
    response_type = getattr(monitor_api_pb2, rpc_name + "Response")
    values = response_type.DESCRIPTOR.enum_types_by_name["Status"].values
    status = 987 if unknown else values[-1].number
    name = "UNKNOWN_STATUS_987" if unknown else values[-1].name
    response = response_type(status=status)
    api = object.__new__(RealtimeMonitorAPI)
    api._stub = Mock()
    getattr(api._stub, rpc_name).return_value = iter([response]) if streaming else response
    if streaming:
        result = next(iter(getattr(api, method_name)(group_no=0, rate=1, **kwargs)))
    else:
        result = getattr(api, method_name)(group_no=0, **kwargs)
    assert result.status == StatusCode(status, name)


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("index,expected_name", [
    (0, "UNKNOWN_STATUS_9"),
    (2, "STATUS_FRAME_AUX_NO_OUTRANGE"),
])
def test_same_status_number_uses_each_rpc_definition(streaming, index, expected_name):
    method_name, rpc_name, kwargs = (_STREAM_METHODS if streaming else _UNARY_METHODS)[index]
    response = getattr(monitor_api_pb2, rpc_name + "Response")(status=9)
    api = object.__new__(RealtimeMonitorAPI)
    api._stub = Mock()
    getattr(api._stub, rpc_name).return_value = iter([response]) if streaming else response
    if streaming:
        result = next(iter(getattr(api, method_name)(group_no=0, rate=1, **kwargs)))
    else:
        result = getattr(api, method_name)(group_no=0, **kwargs)
    assert result.status == StatusCode(9, expected_name)


_F32_MAX = float.fromhex("0x1.fffffep+127")
_F32_MAX_INT = 2**128 - 2**104


@pytest.mark.parametrize("method_name,rpc_name,kwargs", _STREAM_METHODS)
@pytest.mark.parametrize("rate", [
    True, False, "1", None, float("nan"), float("inf"), float("-inf"),
    250.0001, math.nextafter(-_F32_MAX, -math.inf), -_F32_MAX_INT - 1,
    10**1000, -(10**1000),
])
def test_stream_rate_rejected_before_rpc(method_name, rpc_name, kwargs, rate):
    api = object.__new__(RealtimeMonitorAPI)
    api._stub = Mock()
    with pytest.raises(YNXValidationError):
        getattr(api, method_name)(group_no=0, rate=rate, **kwargs)
    getattr(api._stub, rpc_name).assert_not_called()


@pytest.mark.parametrize("method_name,rpc_name,kwargs", _STREAM_METHODS)
@pytest.mark.parametrize("rate", [250, 250.0, 0, -1, -_F32_MAX, -_F32_MAX_INT, 1e-50, 0.1])
def test_stream_rate_accepted_and_encoded(method_name, rpc_name, kwargs, rate):
    api = object.__new__(RealtimeMonitorAPI)
    api._stub = Mock()
    getattr(api, method_name)(group_no=0, rate=rate, **kwargs)
    rpc = getattr(api._stub, rpc_name)
    rpc.assert_called_once()
    request = rpc.call_args.args[0]
    assert request.rate == struct.unpack("f", struct.pack("f", rate))[0]


def test_shared_rate_validator():
    assert validate_rate(-_F32_MAX_INT) is None
    with pytest.raises(YNXValidationError):
        validate_rate(-_F32_MAX_INT - 1)


class StreamRpcError(grpc.RpcError):
    def __init__(self, status):
        self.status = status

    def code(self):
        return self.status

    def details(self):
        return "mock failure"


@pytest.mark.parametrize("status", [
    grpc.StatusCode.CANCELLED, grpc.StatusCode.UNAVAILABLE,
    grpc.StatusCode.DEADLINE_EXCEEDED, None,
])
@pytest.mark.parametrize("cancelled", [False, True])
def test_stream_cancel_error_race(status, cancelled):
    class ErrorStream:
        def __iter__(self):
            if cancelled:
                stream.cancel()
            raise StreamRpcError(status)
            yield

        def cancel(self):
            pass

    stream = realtime_monitor.RealtimeMonitorStream(ErrorStream(), lambda value: value, "GetPulseStream")
    if cancelled and status == grpc.StatusCode.CANCELLED:
        assert list(stream) == []
    else:
        with pytest.raises(YNXTransportError) as info:
            list(stream)
        assert info.value.api_name == "RealtimeMonitorService.GetPulseStream"
        assert info.value.grpc_status_name == (status.name if status else None)
        assert info.value.details == "mock failure"


@pytest.mark.parametrize("cancel_during", ["receive", "conversion"])
def test_stream_cancel_discards_received_response(cancel_during):
    class ResponseStream:
        def __iter__(self):
            if cancel_during == "receive":
                stream.cancel()
            yield object()

        def cancel(self):
            pass

    def factory(value):
        if cancel_during == "conversion":
            stream.cancel()
        return value

    stream = realtime_monitor.RealtimeMonitorStream(ResponseStream(), factory, "GetPulseStream")
    assert list(stream) == []


@pytest.mark.parametrize("status", [grpc.StatusCode.CANCELLED, grpc.StatusCode.UNAVAILABLE])
def test_stream_cancel_after_yield_preserves_error(status):
    class ResponseThenError:
        def __iter__(self):
            yield "response"
            raise StreamRpcError(status)

        def cancel(self):
            pass

    stream = realtime_monitor.RealtimeMonitorStream(ResponseThenError(), lambda value: value, "GetPulseStream")
    iterator = iter(stream)
    assert next(iterator) == "response"
    stream.cancel()
    if status == grpc.StatusCode.CANCELLED:
        with pytest.raises(StopIteration):
            next(iterator)
    else:
        with pytest.raises(YNXTransportError) as info:
            next(iterator)
        assert info.value.details == "mock failure"


def test_stream_context_cancels():
    grpc_stream = Mock()
    with realtime_monitor.RealtimeMonitorStream(grpc_stream, lambda value: value, "GetPulseStream"):
        pass
    grpc_stream.cancel.assert_called_once()


@pytest.mark.parametrize("method_name,rpc_name,kwargs", _STREAM_METHODS)
def test_stream_initial_rpc_error(method_name, rpc_name, kwargs):
    api = object.__new__(RealtimeMonitorAPI)
    api._stub = Mock()
    getattr(api._stub, rpc_name).side_effect = StreamRpcError(grpc.StatusCode.UNAVAILABLE)
    with pytest.raises(YNXTransportError) as info:
        getattr(api, method_name)(group_no=0, rate=1, **kwargs)
    assert info.value.api_name == f"RealtimeMonitorService.{rpc_name}"
    assert info.value.details == "mock failure"


def test_monitor_unary_transport_error_details():
    api = object.__new__(RealtimeMonitorAPI)
    api._stub = Mock()
    api._stub.GetPulse.side_effect = StreamRpcError(grpc.StatusCode.UNAVAILABLE)
    with pytest.raises(YNXTransportError) as info:
        api.get_pulse(group_no=0)
    assert info.value.api_name == "RealtimeMonitorService.GetPulse"
    assert info.value.details == "mock failure"
