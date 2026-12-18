from types import SimpleNamespace
from unittest.mock import Mock, call

import grpc
import pytest

from src.client import ynx_client
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.job_control import JobControlAPI
from src.client.services.mode_get import ModeGetAPI
from src.client.services.servo_power_control import ServoPowerControlAPI
from src.client.services.variable import (
    GetRobotPosVariableResponse,
    RobotUnselectedInfo,
    VariableAPI,
)
from src.client.types.common import StatusCode
from src.client.types.position import PositionType
from src.client.services.realtime_monitor import RealtimeMonitorAPI, RealtimeMonitorStream
from gen import monitor_api_pb2


OK = StatusCode(1, "STATUS_SUCCESS")
BAD = StatusCode(2, "STATUS_UNKNOWN_ERROR")
SERVICES = ("alarms", "io", "jobs", "mode", "monitor", "motion", "servo",
            "increment", "target", "variables", "system")


def response(**kwargs):
    return SimpleNamespace(status=kwargs.pop("status", OK),
                           timestamp=kwargs.pop("timestamp", 123), **kwargs)


@pytest.fixture
def setup_client(tmp_path, monkeypatch):
    config = tmp_path / "ynx.yaml"
    config.write_text(
        "rpc_timeout_seconds: 5\nservo:\n  remote_poll_interval_seconds: 1\n",
        encoding="utf-8",
    )
    low = SimpleNamespace(**{name: Mock() for name in SERVICES}, close=Mock())
    low.mode.get_mode.return_value = response(remote=1)
    low.alarms.get_alarm_error.return_value = response(errors=[], alarms=[])
    low.io.get_io_status.return_value = response(values=[1])
    low.servo.power_on_servos.return_value = response(timestamp=22)
    low.servo.power_off_servos.return_value = response(timestamp=33)
    factory = Mock(return_value=low)
    monkeypatch.setattr(ynx_client, "RCSClient", factory)

    def create(extra=""):
        if extra:
            with config.open("a", encoding="utf-8") as file:
                file.write(extra)
        return ynx_client.YNXClient(config)
    return create, low, factory, config


def test_services_returns_close_and_no_implicit_actions(setup_client):
    create, low, _, _ = setup_client
    client = create()
    for name in SERVICES:
        assert getattr(client, name + "_service") is getattr(low, name)
    assert not hasattr(client, "low_level")
    assert (client.servo_on(), client.servo_off()) == ((OK, 22), (OK, 33))
    low.mode.get_mode.assert_called_once_with(timeout=5)
    low.alarms.get_alarm_error.assert_called_once_with(timeout=5)
    low.io.get_io_status.assert_not_called()
    low.servo.power_on_servos.assert_called_once_with(timeout=5)
    low.servo.power_off_servos.assert_called_once_with(timeout=5)
    client.close()
    client.close()
    low.close.assert_called_once()
    low.servo.power_off_servos.assert_called_once()
    assert (client.servo_on(), client.servo_off()) == ((OK, 22), (OK, 33))
    assert low.mode.get_mode.call_count == 2
    assert low.alarms.get_alarm_error.call_count == 2
    assert low.servo.power_on_servos.call_count == 2
    assert low.servo.power_off_servos.call_count == 2


def test_feedback_defaults_overrides_and_single_errors(setup_client):
    create, low, _, _ = setup_client
    expected = response()
    low.monitor.get_feedback_cartesian_pos.return_value = expected
    client = create("robot:\n  group_no: 2\n  tool_no: 3\n  frame_aux_no: 4\n"
                    "monitor:\n  pos_type: BASE\n  stream_rate_hz: 30\n")
    assert client.read_feedback_cartesian_pos() is expected
    low.monitor.get_feedback_cartesian_pos.assert_called_with(
        2, 3, PositionType.BASE, frame_aux_no=4, timeout=5
    )
    assert client.read_feedback_cartesian_pos(
        group_no=0, tool_no=1, pos_type=PositionType.USER, frame_aux_no=0, timeout=2
    ) is expected
    low.monitor.get_feedback_cartesian_pos.assert_called_with(
        0, 1, PositionType.USER, frame_aux_no=0, timeout=2
    )
    low.monitor.get_feedback_cartesian_pos.return_value = response(status=BAD, timestamp=456)
    result = client.read_feedback_cartesian_pos()
    assert (result.status, result.timestamp) == (BAD, 456)
    low.monitor.get_feedback_cartesian_pos.side_effect = transport_error()
    with pytest.raises(ynx_client.YNXError) as error:
        client.read_feedback_cartesian_pos()
    assert isinstance(error.value.__cause__, YNXTransportError)


class FeedbackStream:
    def __init__(self, fail=False):
        self.cancel = Mock()
        self.fail = fail

    def __iter__(self):
        if self.fail:
            raise FakeFeedbackError()
        yield monitor_api_pb2.GetFeedbackCartesianPosStreamResponse(status=2)
        yield monitor_api_pb2.GetFeedbackCartesianPosStreamResponse(status=1)


class FakeFeedbackError(grpc.RpcError):
    def code(self):
        return grpc.StatusCode.UNAVAILABLE

    def details(self):
        return "unavailable"


def test_feedback_stream_real_low_level_validation_and_lifecycle(setup_client):
    create, low, _, _ = setup_client
    api = object.__new__(RealtimeMonitorAPI)
    api._stub = Mock()
    source = FeedbackStream()
    api._stub.GetFeedbackCartesianPosStream.return_value = source
    low.monitor = api
    client = create("robot:\n  group_no: 2\n  tool_no: 3\n"
                    "monitor:\n  pos_type: BASE\n  stream_rate_hz: 30\n")
    with client.read_feedback_cartesian_pos_stream() as stream:
        assert isinstance(stream, RealtimeMonitorStream)
        assert [item.status.code for item in stream] == [2, 1]
    source.cancel.assert_called_once()
    request = api._stub.GetFeedbackCartesianPosStream.call_args.args[0]
    assert (request.group_no, request.tool_no, request.rate) == (2, 3, 30)
    assert api._stub.GetFeedbackCartesianPosStream.call_args.kwargs["timeout"] is None
    source = FeedbackStream()
    api._stub.GetFeedbackCartesianPosStream.return_value = source
    stream = client.read_feedback_cartesian_pos_stream(rate=250, timeout=4)
    assert api._stub.GetFeedbackCartesianPosStream.call_args.kwargs["timeout"] == 4
    stream.cancel()
    assert list(stream) == []
    source.cancel.assert_called_once()
    with pytest.raises(YNXValidationError):
        client.read_feedback_cartesian_pos_stream(rate=251)
    api._stub.GetFeedbackCartesianPosStream.return_value = FeedbackStream(fail=True)
    with pytest.raises(YNXTransportError):
        list(client.read_feedback_cartesian_pos_stream())


@pytest.mark.parametrize("extra,kwargs", [
    ("", {}),
    ("robot:\n  group_no: 0\n  tool_no: 0\n", {}),
    ("robot:\n  group_no: bad\n  tool_no: 0\nmonitor:\n  pos_type: BASE\n", {}),
    ("robot:\n  group_no: 0\n  tool_no: 0\nmonitor:\n  pos_type: bad\n", {}),
    ("robot:\n  group_no: 0\n  tool_no: 0\nmonitor:\n  pos_type: USER\n", {}),
    ("robot:\n  group_no: 0\n  tool_no: 0\nmonitor:\n  pos_type: BASE\n  stream_rate_hz: null\n", {}),
])
def test_feedback_invalid_config_deferred(setup_client, extra, kwargs):
    create, low, _, _ = setup_client
    client = create(extra)
    with pytest.raises(ynx_client.YNXError):
        client.read_feedback_cartesian_pos_stream(**kwargs)
    low.monitor.get_feedback_cartesian_pos_stream.assert_not_called()


def test_feedback_unrelated_invalid_values_and_default_rate(setup_client):
    create, low, _, _ = setup_client
    client = create("robot:\n  group_no: 1\n  tool_no: 2\n"
                    "  use_redundant_axis: bad\n  pos_config:\n    side: null\n"
                    "monitor:\n  pos_type: BASE\n")
    client.read_feedback_cartesian_pos_stream()
    low.monitor.get_feedback_cartesian_pos_stream.assert_called_once_with(
        1, 2, PositionType.BASE, 20, frame_aux_no=None, timeout=None
    )


def test_feedback_single_real_low_level_and_explicit_overrides(setup_client):
    create, low, _, _ = setup_client
    api = object.__new__(RealtimeMonitorAPI)
    api._stub = Mock()
    api._stub.GetFeedbackCartesianPos.return_value = monitor_api_pb2.GetFeedbackCartesianPosResponse(
        status=1, tool_no=6
    )
    low.monitor = api
    client = create("robot:\n  group_no: invalid\n  tool_no: invalid\n"
                    "monitor:\n  pos_type: invalid\n  stream_rate_hz: invalid\n")
    sample = client.read_feedback_cartesian_pos(group_no=-1, tool_no=3, pos_type=PositionType.BASE)
    assert sample.status.code == 1 and sample.info.tool_no == 6
    call_args = api._stub.GetFeedbackCartesianPos.call_args
    assert (call_args.args[0].group_no, call_args.args[0].tool_no, call_args.kwargs["timeout"]) == (-1, 3, 5)
    api._stub.GetFeedbackCartesianPosStream.return_value = FeedbackStream()
    client.read_feedback_cartesian_pos_stream(group_no=1, tool_no=2, pos_type=PositionType.BASE, rate=1)
    with pytest.raises(YNXValidationError):
        client.read_feedback_cartesian_pos(group_no=1, tool_no=2, pos_type="BASE")
    with pytest.raises(YNXValidationError):
        client.read_feedback_cartesian_pos_stream(group_no=1, tool_no=2, pos_type=PositionType.BASE, rate=float("nan"))


@pytest.mark.parametrize(("service", "low_method", "low_args", "middle_method", "middle_args"), [
    ("mode", "get_mode", (), "servo_on", ()),
    ("servo", "power_off_servos", (), "servo_off", ()),
    ("jobs", "start_job", ("sample",), "start_job", ("sample",)),
    ("jobs", "wait_for_job_end", (1,), "wait_job_end", (1,)),
])
def test_closed_real_channel_low_and_middle_exceptions(
    setup_client, service, low_method, low_args, middle_method, middle_args
):
    create, low, _, _ = setup_client
    channel = grpc.insecure_channel("127.0.0.1:1")
    low.mode = ModeGetAPI(channel)
    low.servo = ServoPowerControlAPI(channel)
    low.jobs = JobControlAPI(channel)
    low.close.side_effect = channel.close
    client = create()
    client.close()
    with pytest.raises(ValueError, match="closed channel") as low_error:
        getattr(getattr(low, service), low_method)(*low_args)
    with pytest.raises(type(low_error.value)) as middle_error:
        getattr(client, middle_method)(*middle_args)
    assert str(middle_error.value) == str(low_error.value)


@pytest.mark.parametrize(("service", "method", "operation", "args"), [
    ("mode", "get_mode", "servo_on", ()),
    ("servo", "power_off_servos", "servo_off", ()),
    ("jobs", "start_job", "start_job", ("sample",)),
    ("jobs", "wait_for_job_end", "wait_job_end", (1,)),
])
@pytest.mark.parametrize("failure", ["transport", "status"])
def test_closed_client_preserves_middle_error_conversion(
    setup_client, service, method, operation, args, failure
):
    create, low, _, _ = setup_client
    rpc = getattr(getattr(low, service), method)
    if failure == "transport":
        rpc.side_effect = transport_error()
    else:
        rpc.return_value = response(status=BAD, timestamp=456)
    client = create()
    client.close()
    if operation == "servo_off" and failure == "status":
        result = client.servo_off()
        assert (result.status, result.timestamp) == (BAD, 456)
        rpc.assert_called_once()
        return
    with pytest.raises(ynx_client.YNXError) as error:
        getattr(client, operation)(*args)
    rpc.assert_called_once()
    if failure == "transport":
        assert isinstance(error.value.__cause__, YNXTransportError)
        assert (error.value.status, error.value.timestamp) == (None, None)
    else:
        assert (error.value.status, error.value.timestamp) == (BAD, 456)


@pytest.mark.parametrize("config", [
    "", "[]", "rpc_timeout_seconds: 0\nservo: {}\n",
    "rpc_timeout_seconds: true\nservo: {remote_poll_interval_seconds: 1}\n",
    "rpc_timeout_seconds: .inf\nservo: {remote_poll_interval_seconds: 1}\n",
    "rpc_timeout_seconds: 1\nservo: {remote_poll_interval_seconds: -1}\n",
    "rpc_timeout_seconds: 1\nservo: {remote_poll_interval_seconds: 1, remote_wait_timeout_seconds: null}\n",
    "rpc_timeout_seconds: 1\nservo: {remote_poll_interval_seconds: 1, io_conditions: []}\n",
    "rpc_timeout_seconds: 1\nservo: {remote_poll_interval_seconds: 1, io_conditions: {'80053': 1}}\n",
    "rpc_timeout_seconds: 1\nservo: {remote_poll_interval_seconds: 1, io_conditions: {80053: true}}\n",
    "rpc_timeout_seconds: 1\nservo: {remote_poll_interval_seconds: 1, io_conditions: {1: 0}}\n",
    "rpc_timeout_seconds: 1\nservo: {remote_poll_interval_seconds: 1, io_conditions: {80053: 4294967296}}\n",
    "servo: [",
])
def test_bad_configuration_does_not_connect(setup_client, config):
    _, _, factory, path = setup_client
    path.write_text(config, encoding="utf-8")
    with pytest.raises(ynx_client.YNXError):
        ynx_client.YNXClient(path)
    factory.assert_not_called()


@pytest.mark.parametrize("config", [
    "rpc_timeout_seconds: 1\nrpc_timeout_seconds: 2\nservo: {remote_poll_interval_seconds: 1}\n",
    "rpc_timeout_seconds: 1\nservo: {remote_poll_interval_seconds: 1}\nservo: {remote_poll_interval_seconds: 1}\n",
    "rpc_timeout_seconds: 1\nservo:\n  remote_poll_interval_seconds: 1\n  io_conditions:\n    80053: 1\n    80053: 0\n",
])
def test_duplicate_yaml_keys_rejected_before_connection(setup_client, config):
    _, _, factory, path = setup_client
    path.write_text(config, encoding="utf-8")
    with pytest.raises(ynx_client.YNXError, match="重複") as error:
        ynx_client.YNXClient(path)
    assert "修正" in str(error.value)
    factory.assert_not_called()


@pytest.mark.parametrize("config,key", [
    ("rpc_timeout_seconds: 0\nservo: {remote_poll_interval_seconds: 1}\n", "rpc_timeout_seconds"),
    ("rpc_timeout_seconds: 1\nservo: {}\n", "remote_poll_interval_seconds"),
    ("rpc_timeout_seconds: 1\nservo: {remote_poll_interval_seconds: 1, io_conditions: {1: 0}}\n", "io_conditions"),
    ("rpc_timeout_seconds: 1\nservo: {remote_poll_interval_seconds: 1, io_conditions: {80053: -1}}\n", "io_conditions"),
])
def test_configuration_error_explains_how_to_fix(setup_client, config, key):
    _, _, factory, path = setup_client
    path.write_text(config, encoding="utf-8")
    with pytest.raises(ynx_client.YNXError) as error:
        ynx_client.YNXClient(path)
    assert key in str(error.value) and "修正" in str(error.value)
    factory.assert_not_called()


def test_remote_without_wait_fails_without_on(setup_client):
    create, low, _, _ = setup_client
    low.mode.get_mode.return_value = response(remote=0)
    with pytest.raises(ynx_client.YNXError, match="REMOTE") as error:
        create().servo_on()
    assert error.value.status == OK and error.value.timestamp == 123
    low.servo.power_on_servos.assert_not_called()
    low.alarms.get_alarm_error.assert_not_called()


def test_remote_wait_limits_rpc_time_and_accepts_remote(setup_client, monkeypatch, caplog):
    create, low, _, _ = setup_client
    clock = [0.0]
    monkeypatch.setattr(ynx_client.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(ynx_client.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    low.mode.get_mode.side_effect = [response(remote=0), response(remote=1)]
    with caplog.at_level("INFO"):
        result = create("  remote_wait_timeout_seconds: 2\n").servo_on()
    assert result == (OK, 22)
    assert low.mode.get_mode.call_args_list == [call(timeout=5), call(timeout=1)]
    assert "REMOTE" in caplog.text


def test_remote_rpc_time_is_included_in_deadline(setup_client, monkeypatch):
    create, low, _, _ = setup_client
    clock = [0.0]
    monkeypatch.setattr(ynx_client.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(ynx_client.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    def mode(timeout):
        if clock[0]:
            clock[0] += 1.1
            return response(remote=1)
        return response(remote=0)
    low.mode.get_mode.side_effect = mode
    with pytest.raises(ynx_client.YNXError, match="待機時間"):
        create("  remote_wait_timeout_seconds: 2\n").servo_on()
    low.servo.power_on_servos.assert_not_called()


def test_remote_wait_expires_before_retry(setup_client, monkeypatch):
    create, low, _, _ = setup_client
    clock = [0.0]
    monkeypatch.setattr(ynx_client.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(ynx_client.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    low.mode.get_mode.return_value = response(remote=0)
    with pytest.raises(ynx_client.YNXError, match="待機時間"):
        create("  remote_wait_timeout_seconds: 0.5\n").servo_on()
    low.mode.get_mode.assert_called_once_with(timeout=5)
    low.servo.power_on_servos.assert_not_called()


def test_empty_io_conditions_skip_io(setup_client):
    create, low, _, _ = setup_client
    assert create("  io_conditions: {}\n").servo_on() == (OK, 22)
    low.io.get_io_status.assert_not_called()


@pytest.mark.parametrize("field", ["errors", "alarms"])
def test_alarm_or_error_blocks_servo(setup_client, field):
    create, low, _, _ = setup_client
    fields = {"errors": [], "alarms": []}
    fields[field] = [object()]
    low.alarms.get_alarm_error.return_value = response(**fields)
    with pytest.raises(ynx_client.YNXError):
        create().servo_on()
    low.servo.power_on_servos.assert_not_called()


@pytest.mark.parametrize("field", ["errors", "alarms"])
@pytest.mark.parametrize("invalid", [None, False, 0, "", (), {}])
def test_invalid_alarm_data_blocks_servo(setup_client, field, invalid):
    create, low, _, _ = setup_client
    fields = {"errors": [], "alarms": []}
    fields[field] = invalid
    low.alarms.get_alarm_error.return_value = response(**fields)
    with pytest.raises(ynx_client.YNXError) as error:
        create().servo_on()
    assert error.value.status == OK and error.value.timestamp == 123
    low.servo.power_on_servos.assert_not_called()


@pytest.mark.parametrize("remote", [True, 1.0, "1", None])
def test_non_integer_remote_blocks_servo(setup_client, remote):
    create, low, _, _ = setup_client
    low.mode.get_mode.return_value = response(remote=remote)
    with pytest.raises(ynx_client.YNXError):
        create().servo_on()
    low.servo.power_on_servos.assert_not_called()


def test_non_integer_remote_on_retry_blocks_servo(setup_client, monkeypatch):
    create, low, _, _ = setup_client
    clock = [0.0]
    monkeypatch.setattr(ynx_client.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(ynx_client.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    low.mode.get_mode.side_effect = [response(remote=0), response(remote=True)]
    with pytest.raises(ynx_client.YNXError):
        create("  remote_wait_timeout_seconds: 2\n").servo_on()
    low.servo.power_on_servos.assert_not_called()


def test_multiple_io_are_individual_and_match(setup_client):
    create, low, _, _ = setup_client
    low.io.get_io_status.side_effect = [response(values=[1]), response(values=[2])]
    client = create("  io_conditions: {80053: 1, 1000000: 2}\n")
    assert client.servo_on() == (OK, 22)
    assert low.io.get_io_status.call_args_list == [call([80053], timeout=5), call([1000000], timeout=5)]


@pytest.mark.parametrize("values", [[0], [], [1, 1], [True], ["1"], None, (), (1,), 1, "1"])
def test_bad_io_blocks_servo(setup_client, values):
    create, low, _, _ = setup_client
    low.io.get_io_status.return_value = response(values=values)
    with pytest.raises(ynx_client.YNXError, match="80053") as error:
        create("  io_conditions: {80053: 1}\n").servo_on()
    if values == [0]:
        assert "期待値 1" in str(error.value) and "実際の値 0" in str(error.value)
    low.servo.power_on_servos.assert_not_called()


@pytest.mark.parametrize("service,method,result", [
    ("mode", "get_mode", {"remote": 1}),
    ("alarms", "get_alarm_error", {"errors": [], "alarms": []}),
    ("io", "get_io_status", {"values": [1]}),
    ("servo", "power_on_servos", {}),
])
def test_status_failure_preserved_and_stops(setup_client, service, method, result):
    create, low, _, _ = setup_client
    getattr(getattr(low, service), method).return_value = response(status=BAD, timestamp=456, **result)
    client = create("  io_conditions: {80053: 1}\n")
    with pytest.raises(ynx_client.YNXError) as error:
        (client.servo_off if method == "power_off_servos" else client.servo_on)()
    assert error.value.status == BAD and error.value.timestamp == 456
    if method not in ("power_on_servos", "power_off_servos"):
        low.servo.power_on_servos.assert_not_called()
    low.servo.power_off_servos.assert_called_once() if method == "power_off_servos" else low.servo.power_off_servos.assert_not_called()


def transport_error():
    return YNXTransportError("通信失敗", api_name="test", grpc_status_name=None,
                             grpc_status_code=None, details=None)


def test_connection_error_becomes_ynx_error(setup_client):
    create, _, factory, _ = setup_client
    factory.side_effect = transport_error()
    with pytest.raises(ynx_client.YNXError) as error:
        create()
    assert isinstance(error.value.__cause__, YNXTransportError)


@pytest.mark.parametrize("service,method", [
    ("mode", "get_mode"), ("alarms", "get_alarm_error"),
    ("io", "get_io_status"), ("servo", "power_on_servos"), ("servo", "power_off_servos"),
])
def test_transport_failure_has_no_retry_or_automatic_off(setup_client, service, method):
    create, low, _, _ = setup_client
    rpc = getattr(getattr(low, service), method)
    rpc.side_effect = transport_error()
    client = create("  io_conditions: {80053: 1}\n")
    with pytest.raises(ynx_client.YNXError) as error:
        (client.servo_off if method == "power_off_servos" else client.servo_on)()
    assert isinstance(error.value.__cause__, YNXTransportError)
    if service == "servo":
        assert "不明" in str(error.value)
    rpc.assert_called_once()
    if method != "power_off_servos":
        low.servo.power_off_servos.assert_not_called()
    if service != "servo":
        low.servo.power_on_servos.assert_not_called()


def test_unknown_mode_value_error_passes_through(setup_client):
    create, low, _, _ = setup_client
    low.mode.get_mode.side_effect = ValueError("mode")
    with pytest.raises(ValueError, match="mode"):
        create().servo_on()
    low.servo.power_on_servos.assert_not_called()


def test_get_robot_pos_variable_response_timeout_and_no_side_effects(setup_client):
    create, low, _, _ = setup_client
    expected = GetRobotPosVariableResponse(OK, 123, None, RobotUnselectedInfo(None, 0, 0))
    low.variables.get_robot_pos_variable.return_value = expected
    client = create()
    assert client.variables_service is low.variables
    assert client.read_p_value(7) is expected
    assert client.read_p_value(8, timeout=None) is expected
    assert client.read_p_value(9, timeout=2.5) is expected
    assert client.read_p_value(10) is expected
    assert low.variables.mock_calls == [
        call.get_robot_pos_variable(7, timeout=5),
        call.get_robot_pos_variable(8, timeout=5),
        call.get_robot_pos_variable(9, timeout=2.5),
        call.get_robot_pos_variable(10, timeout=5),
    ]
    for service in SERVICES:
        if service != "variables":
            assert getattr(low, service).mock_calls == []
    low.close.assert_not_called()
    assert client.variables_service.get_robot_pos_variable(11) is expected


def test_get_robot_pos_variable_failed_status(setup_client):
    create, low, _, _ = setup_client
    low.variables.get_robot_pos_variable.return_value = GetRobotPosVariableResponse(
        BAD, 456, None, RobotUnselectedInfo(None, 0, 0)
    )
    result = create().read_p_value(7)
    assert result.status is BAD
    assert result.timestamp == 456
    low.variables.get_robot_pos_variable.assert_called_once_with(7, timeout=5)


def test_get_robot_pos_variable_transport_cause(setup_client):
    create, low, _, _ = setup_client
    cause = transport_error()
    low.variables.get_robot_pos_variable.side_effect = cause
    with pytest.raises(ynx_client.YNXError) as error:
        create().read_p_value(7)
    assert error.value.__cause__ is cause
    assert (error.value.status, error.value.timestamp) == (None, None)
    low.variables.get_robot_pos_variable.assert_called_once_with(7, timeout=5)


@pytest.mark.parametrize(("no", "timeout"), [(True, None), (2**31, None), (1, True)])
def test_get_robot_pos_variable_low_level_validation(setup_client, no, timeout):
    create, low, _, _ = setup_client
    api = object.__new__(VariableAPI)
    api.stub = Mock()
    low.variables = api
    client = create()
    with pytest.raises(YNXValidationError):
        client.read_p_value(no, timeout=timeout)
    api.stub.GetRobotPosVariable.assert_not_called()
