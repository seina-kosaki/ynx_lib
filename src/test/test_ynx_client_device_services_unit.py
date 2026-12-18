from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.client import ynx_client
from src.gen import io_api_pb2, variable_api_pb2
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.alarm_control import ClearAlarmErrorResponse, GetAlarmErrorResponse
from src.client.services.io import IOServiceAPI, SetIOStatusResponse
from src.client.services.servo_power_control import PowerOffServosResponse
from src.client.services.variable import VariableAPI
from src.client.types.common import StatusCode


OK = StatusCode(1, "STATUS_SUCCESS")
BAD = StatusCode(2, "STATUS_UNKNOWN_ERROR")
SERVICES = ("alarms", "io", "jobs", "mode", "monitor", "motion", "servo",
            "increment", "target", "variables", "system")


@pytest.fixture
def device(tmp_path, monkeypatch):
    config = tmp_path / "ynx.yaml"
    config.write_text(
        "rpc_timeout_seconds: 5\nservo:\n  remote_poll_interval_seconds: 1\n"
        "io:\n  stream_rate_hz: 17\nvariable:\n  stream_rate_hz: 23\n",
        encoding="utf-8",
    )
    low = SimpleNamespace(**{name: Mock() for name in SERVICES}, close=Mock())
    low.io = object.__new__(IOServiceAPI)
    low.io.stub = Mock()
    low.variables = object.__new__(VariableAPI)
    low.variables.stub = Mock()
    monkeypatch.setattr(ynx_client, "RCSClient", lambda: low)
    return ynx_client.YNXClient(config), low


def test_alarm_status_and_timeout(device):
    client, low = device
    low.alarms.get_alarm_error.return_value = GetAlarmErrorResponse(BAD, 12, [], [])
    low.alarms.clear_alarm_error.return_value = ClearAlarmErrorResponse(BAD, 13)
    assert client.read_alarm_error() == (BAD, 12, [], [])
    assert client.clear_alarm_error(timeout=2) == (BAD, 13)
    low.alarms.get_alarm_error.assert_called_once_with(timeout=5)
    low.alarms.clear_alarm_error.assert_called_once_with(timeout=2)


@pytest.mark.parametrize("status", [1, 2])
def test_io_single_multi_empty_and_status(device, status):
    client, low = device
    low.io.stub.GetIOStatus.return_value = io_api_pb2.GetIOStatusResponse(status=status)
    for addresses, expected in [(10010, [10010]), ([10010, 10011], [10010, 10011]), ([], [])]:
        result = client.read_io_value(addresses)
        assert result.status.code == status and result.values == []
        request = low.io.stub.GetIOStatus.call_args.args[0]
        assert list(request.addresses) == expected
        assert low.io.stub.GetIOStatus.call_args.kwargs["timeout"] == 5


def test_io_write_single_multi_empty_and_failure(device):
    client, low = device
    low.io.stub.SetIOStatus.return_value = io_api_pb2.SetIOStatusResponse(status=2, set_num=1)
    for args, expected in [
        ((10010, 1), [(10010, 1)]),
        (([(10010, 1), (10011, 0)],), [(10010, 1), (10011, 0)]),
        (([],), []),
    ]:
        result = client.write_io_value(*args, timeout=2)
        assert isinstance(result, SetIOStatusResponse)
        assert result.status.code == 2 and result.set_num == 1
        request = low.io.stub.SetIOStatus.call_args.args[0]
        assert [(item.address, item.value) for item in request.io_request] == expected
        assert low.io.stub.SetIOStatus.call_args.kwargs["timeout"] == 2


@pytest.mark.parametrize("args", [
    (True, 1), (10010, None), (10010, True), (10009, 1),
    ([(10010,)],), ([(10010, 1, 2)],), ([[10010, 1]],),
    ([(10010, 1)], 2),
])
def test_invalid_io_write_is_not_sent(device, args):
    client, low = device
    with pytest.raises(YNXValidationError):
        client.write_io_value(*args)
    low.io.stub.SetIOStatus.assert_not_called()


@pytest.mark.parametrize("addresses", [True, [10009], [10010] * 257])
def test_invalid_io_read_is_not_sent(device, addresses):
    client, low = device
    with pytest.raises(YNXValidationError):
        client.read_io_value(addresses)
    low.io.stub.GetIOStatus.assert_not_called()


@pytest.mark.parametrize("status", [1, 2])
@pytest.mark.parametrize(("short", "rpc", "value"), [
    ("b", "Byte", 3), ("i", "Integer", -3), ("d", "Double", 4),
    ("r", "Real", 1.5), ("s", "String", "sample"),
])
def test_variable_read_write_and_stream(device, short, rpc, value, status):
    client, low = device
    stub = low.variables.stub
    get_rpc = getattr(stub, f"Get{rpc}Variable")
    set_rpc = getattr(stub, f"Set{rpc}Variable")
    stream_rpc = getattr(stub, f"Get{rpc}VariableStream")
    get_rpc.return_value = getattr(variable_api_pb2, f"Get{rpc}VariableResponse")(
        status=status, value=value,
    )
    set_rpc.return_value = getattr(variable_api_pb2, f"Set{rpc}VariableResponse")(status=status)
    stream_rpc.return_value = iter([
        getattr(variable_api_pb2, f"Get{rpc}VariableStreamResponse")(status=status, value=value)
    ])
    result = getattr(client, f"read_{short}_value")(3)
    assert result.status.code == status and result.value == value
    assert get_rpc.call_args.kwargs["timeout"] == 5
    written = getattr(client, f"write_{short}_value")(3, value, timeout=2)
    assert written.status.code == status
    assert set_rpc.call_args.kwargs["timeout"] == 2
    sample = next(getattr(client, f"read_{short}_value_stream")(3))
    assert sample.status.code == status and sample.value == value
    assert stream_rpc.call_args.args[0].rate == 23
    assert stream_rpc.call_args.kwargs["timeout"] is None


def test_variable_invalid_value_is_not_sent(device):
    client, low = device
    with pytest.raises(YNXValidationError):
        client.write_i_value(1, True)
    low.variables.stub.SetIntegerVariable.assert_not_called()


def test_stream_rates_explicit_and_default(device):
    client, low = device
    low.io.stub.GetIOStatusStream.return_value = iter([])
    low.variables.stub.GetIntegerVariableStream.return_value = iter([])
    client.read_io_value_stream(10010)
    assert low.io.stub.GetIOStatusStream.call_args.args[0].rate == 17
    assert low.io.stub.GetIOStatusStream.call_args.kwargs["timeout"] is None
    client.read_io_value_stream([10010], rate=12, timeout=4)
    assert low.io.stub.GetIOStatusStream.call_args.args[0].rate == 12
    assert low.io.stub.GetIOStatusStream.call_args.kwargs["timeout"] == 4
    client.read_i_value_stream(1, rate=8)
    assert low.variables.stub.GetIntegerVariableStream.call_args.args[0].rate == 8
    client._io_config = {}
    client._variable_config = {}
    client.read_io_value_stream([])
    client.read_i_value_stream(1)
    assert low.io.stub.GetIOStatusStream.call_args.args[0].rate == 20
    assert low.variables.stub.GetIntegerVariableStream.call_args.args[0].rate == 20


def test_io_and_position_stream_failed_status(device):
    client, low = device
    low.io.stub.GetIOStatusStream.return_value = iter([
        io_api_pb2.GetIOStatusStreamResponse(status=2),
    ])
    low.variables.stub.GetRobotPosVariableStream.return_value = iter([
        variable_api_pb2.GetRobotPosVariableStreamResponse(status=2),
    ])
    io_sample = next(client.read_io_value_stream(10010))
    position_sample = next(client.read_p_value_stream(1))
    assert io_sample.status.code == 2 and io_sample.values == []
    assert position_sample.status.code == 2 and position_sample.position is None
    assert position_sample.info.position_type is None


def test_legacy_config_without_stream_sections_uses_defaults(tmp_path, monkeypatch, device):
    _, low = device
    config = tmp_path / "legacy.yaml"
    config.write_text(
        "rpc_timeout_seconds: 5\nservo:\n  remote_poll_interval_seconds: 1\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(ynx_client, "RCSClient", lambda: low)
    client = ynx_client.YNXClient(config)
    low.io.stub.GetIOStatusStream.return_value = iter([])
    low.variables.stub.GetIntegerVariableStream.return_value = iter([])
    client.read_io_value_stream(10010)
    client.read_i_value_stream(1)
    assert low.io.stub.GetIOStatusStream.call_args.args[0].rate == 20
    assert low.variables.stub.GetIntegerVariableStream.call_args.args[0].rate == 20


def test_renamed_methods_do_not_expose_old_middle_layer_names(device):
    client, _ = device
    for name in (
        "get_robot_pos_variable", "set_robot_pos_pulse",
        "get_feedback_cartesian_pos", "get_feedback_cartesian_pos_stream",
    ):
        assert not hasattr(client, name)


@pytest.mark.parametrize("section", ["io", "variable"])
def test_invalid_configured_rate_reports_key(device, section):
    client, low = device
    getattr(client, f"_{section}_config")["stream_rate_hz"] = True
    with pytest.raises(ynx_client.YNXError, match=section):
        if section == "io":
            client.read_io_value_stream(10010)
        else:
            client.read_i_value_stream(1)
    low.io.stub.GetIOStatusStream.assert_not_called()
    low.variables.stub.GetIntegerVariableStream.assert_not_called()


def test_servo_off_failure_is_named_response_and_transport_raises(device):
    client, low = device
    low.servo.power_off_servos.return_value = SimpleNamespace(status=BAD, timestamp=8)
    result = client.servo_off()
    assert isinstance(result, PowerOffServosResponse)
    assert (result.status, result.timestamp) == (BAD, 8)
    cause = YNXTransportError(
        "transport", api_name="test", grpc_status_name=None,
        grpc_status_code=None, details=None,
    )
    low.servo.power_off_servos.side_effect = cause
    with pytest.raises(ynx_client.YNXError) as error:
        client.servo_off()
    assert error.value.__cause__ is cause
