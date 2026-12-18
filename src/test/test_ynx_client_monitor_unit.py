from collections.abc import Iterator
from types import SimpleNamespace
from unittest.mock import Mock

import grpc
import pytest

from src.client import ynx_client
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services import realtime_monitor as monitor
from src.client.types.position import PositionType, TorqueUnit
from src.gen import monitor_api_pb2


KINDS = (
    ("pulse", "Pulse"),
    ("axes_pos", "AxesPos"),
    ("cartesian_pos", "CartesianPos"),
    ("feedback_pulse", "FeedbackPulse"),
    ("feedback_axes_pos", "FeedbackAxesPos"),
    ("feedback_cartesian_pos", "FeedbackCartesianPos"),
    ("feedback_torque", "FeedbackTorque"),
)
SERVICES = ("alarms", "io", "jobs", "mode", "monitor", "motion", "servo",
            "increment", "target", "variables", "system")


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> tuple[ynx_client.YNXClient, Mock]:
    low = SimpleNamespace(**{name: Mock() for name in SERVICES}, close=Mock())
    api = object.__new__(monitor.RealtimeMonitorAPI)
    api._stub = Mock()
    low.monitor = api
    monkeypatch.setattr(ynx_client, "RCSClient", lambda: low)
    instance = ynx_client.YNXClient._from_config((
        7, 1, None, {}, {"group_no": 2, "tool_no": 3, "frame_aux_no": 4},
        {}, {"pos_type": "BASE", "unit_type": "NM", "stream_rate_hz": 30},
    ))
    return instance, api._stub


class Source:
    def __init__(self, value: object) -> None:
        self.value = value
        self.cancel = Mock()

    def __iter__(self) -> Iterator[object]:
        yield self.value


@pytest.mark.parametrize(("kind", "rpc"), KINDS)
def test_all_monitor_calls_preserve_low_level_response_and_timeouts(client, kind, rpc):
    instance, stub = client
    for suffix in ("", "Stream"):
        response = getattr(monitor_api_pb2, f"Get{rpc}{suffix}Response")(status=2)
        method = getattr(stub, f"Get{rpc}{suffix}")
        source = Source(response)
        method.return_value = source if suffix else response
        public = getattr(instance, f"read_{kind}" + ("_stream" if suffix else ""))
        result = public()
        if suffix:
            with result as stream:
                sample = next(iter(stream))
            source.cancel.assert_called_once()
        else:
            sample = result
        expected = getattr(monitor, f"Get{rpc}{suffix}Response")
        assert type(sample) is expected
        assert sample.status.code == 2
        fields = ("status", "timestamp", "trq" if kind == "feedback_torque" else "position")
        if "cartesian" in kind or (kind == "feedback_pulse" and suffix):
            fields += ("info",)
        assert sample._fields == fields
        if "cartesian" in kind:
            assert isinstance(sample.info, monitor.MonitorCartesianInfo)
        if kind == "feedback_pulse" and suffix:
            assert isinstance(sample.info, monitor.MonitorFeedbackPulseStreamInfo)
        request = method.call_args.args[0]
        assert request.group_no == 2
        if "cartesian" in kind:
            assert (request.tool_no, request.pos_type, request.frame_aux_no) == (3, PositionType.BASE, 4)
        if kind == "feedback_torque":
            assert request.unit_type == TorqueUnit.NM
        if suffix:
            assert request.rate == 30
        assert method.call_args.kwargs["timeout"] == (None if suffix else 7)
        public(timeout=3)
        assert method.call_args.kwargs["timeout"] == 3


@pytest.mark.parametrize(("kind", "rpc"), KINDS)
def test_overrides_and_unrelated_invalid_config(client, kind, rpc):
    instance, stub = client
    instance._robot_pos_config = {"group_no": "bad", "tool_no": "bad", "frame_aux_no": "bad"}
    instance._monitor_config = {"pos_type": "bad", "unit_type": "bad", "stream_rate_hz": "bad"}
    kwargs = {"group_no": -1}
    if "cartesian" in kind:
        kwargs.update(tool_no=0, pos_type=PositionType.USER, frame_aux_no=0)
    if kind == "feedback_torque":
        kwargs["unit_type"] = TorqueUnit.KGF_CM
    for suffix in ("", "Stream"):
        response = getattr(monitor_api_pb2, f"Get{rpc}{suffix}Response")(status=1)
        getattr(stub, f"Get{rpc}{suffix}").return_value = Source(response) if suffix else response
        args = dict(kwargs)
        if suffix:
            args["rate"] = 250
        getattr(instance, f"read_{kind}" + ("_stream" if suffix else ""))(**args)
        assert getattr(stub, f"Get{rpc}{suffix}").call_args.args[0].group_no == -1


def test_old_yaml_unit_and_unrelated_settings(client):
    instance, stub = client
    instance._monitor_config = {"unit_type": "bad", "pos_type": "bad", "stream_rate_hz": "bad"}
    instance._robot_pos_config = {"group_no": 1, "tool_no": "bad", "frame_aux_no": "bad"}
    stub.GetPulse.return_value = monitor_api_pb2.GetPulseResponse()
    instance.read_pulse()
    instance._monitor_config = {}
    with pytest.raises(ynx_client.YNXError):
        instance.read_feedback_torque()
    assert not stub.GetFeedbackTorque.called
    stub.GetPulseStream.return_value = Source(monitor_api_pb2.GetPulseStreamResponse())
    instance.read_pulse_stream()
    assert stub.GetPulseStream.call_args.args[0].rate == 20


@pytest.mark.parametrize("group", [True, "1", 2**31])
def test_invalid_group_source_controls_exception(client, group):
    instance, stub = client
    instance._robot_pos_config["group_no"] = group
    with pytest.raises(ynx_client.YNXError):
        instance.read_pulse()
    with pytest.raises(YNXValidationError):
        instance.read_pulse(group_no=group)
    stub.GetPulse.assert_not_called()


@pytest.mark.parametrize("rate", [-1, 0, 250])
def test_valid_rate_boundaries(client, rate):
    instance, stub = client
    stub.GetPulseStream.return_value = Source(monitor_api_pb2.GetPulseStreamResponse())
    instance.read_pulse_stream(rate=rate)
    assert stub.GetPulseStream.call_args.args[0].rate == rate


@pytest.mark.parametrize("unit", [None, "bad", 1, True])
def test_invalid_config_unit_fails_before_rpc(client, unit):
    instance, stub = client
    instance._monitor_config["unit_type"] = unit
    with pytest.raises(ynx_client.YNXError):
        instance.read_feedback_torque()
    stub.GetFeedbackTorque.assert_not_called()


@pytest.mark.parametrize("unit", [True, "NM", 99])
def test_invalid_explicit_unit_fails_before_rpc(client, unit):
    instance, stub = client
    with pytest.raises(YNXValidationError):
        instance.read_feedback_torque_stream(unit_type=unit)
    stub.GetFeedbackTorqueStream.assert_not_called()


@pytest.mark.parametrize("rate", [True, 251, float("nan"), float("inf")])
def test_invalid_rates_fail_before_rpc(client, rate):
    instance, stub = client
    with pytest.raises(YNXValidationError):
        instance.read_pulse_stream(rate=rate)
    instance._monitor_config["stream_rate_hz"] = rate
    with pytest.raises(ynx_client.YNXError):
        instance.read_pulse_stream()
    stub.GetPulseStream.assert_not_called()


@pytest.mark.parametrize("kind", [PositionType.USER, PositionType.TOOL])
def test_cartesian_requires_frame(client, kind):
    instance, stub = client
    instance._robot_pos_config.pop("frame_aux_no")
    with pytest.raises(ynx_client.YNXError):
        instance.read_cartesian_pos(pos_type=kind)
    stub.GetCartesianPos.assert_not_called()


def test_transport_errors_single_and_stream(client):
    instance, stub = client
    class Error(grpc.RpcError):
        def code(self):
            return grpc.StatusCode.UNAVAILABLE

        def details(self):
            return "unavailable"

    error = Error()
    stub.GetPulse.side_effect = error
    with pytest.raises(ynx_client.YNXError) as caught:
        instance.read_pulse()
    assert isinstance(caught.value.__cause__, YNXTransportError)
    stub.GetPulseStream.side_effect = error
    with pytest.raises(YNXTransportError):
        instance.read_pulse_stream()
