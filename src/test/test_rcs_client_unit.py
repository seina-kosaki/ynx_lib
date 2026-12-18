from unittest.mock import Mock, patch

import grpc
import pytest

from src.client import rcs_client
from src.client.exceptions import YNXTransportError


SERVICES = {
    "alarms": "AlarmControlAPI",
    "io": "IOServiceAPI",
    "jobs": "JobControlAPI",
    "mode": "ModeGetAPI",
    "monitor": "RealtimeMonitorAPI",
    "motion": "MotionControlAPI",
    "servo": "ServoPowerControlAPI",
    "increment": "IncrementMoveAPI",
    "target": "TargetControlAPI",
    "variables": "VariableAPI",
    "system": "SystemInfoAPI",
}


@pytest.fixture
def connection(monkeypatch):
    channel = Mock(spec=grpc.Channel)
    ready = Mock()
    create_channel = Mock(return_value=channel)
    ready_future = Mock(return_value=ready)
    monkeypatch.setattr(rcs_client.grpc, "insecure_channel", create_channel)
    monkeypatch.setattr(rcs_client.grpc, "channel_ready_future", ready_future)
    return channel, ready, create_channel, ready_future


def test_services_use_shared_channel_and_fixed_connection(connection):
    channel, ready, create_channel, ready_future = connection
    types = {name: getattr(rcs_client, name) for name in SERVICES.values()}
    factories = {name: Mock(wraps=types[name]) for name in SERVICES.values()}
    with patch.multiple(rcs_client, **factories):
        client = rcs_client.RCSClient()
        for attribute, name in SERVICES.items():
            factories[name].assert_called_once_with(channel)
            assert isinstance(getattr(client, attribute), types[name])

    assert create_channel.call_args.args == ("192.168.1.253:50300",)
    ready_future.assert_called_once_with(channel)
    ready.result.assert_called_once_with(timeout=5)
    assert not hasattr(client, "alarm")
    assert not hasattr(client, "job")
    assert not hasattr(client, "variable")


def test_close_and_context_manager_release_channel(connection):
    channel = connection[0]
    client = rcs_client.RCSClient()
    client.close()
    channel.close.assert_called_once_with()

    channel.close.reset_mock()
    with rcs_client.RCSClient() as context_client:
        assert isinstance(context_client, rcs_client.RCSClient)
    channel.close.assert_called_once_with()

    channel.close.reset_mock()
    with pytest.raises(RuntimeError, match="確認"):
        with rcs_client.RCSClient() as context_client:
            assert isinstance(context_client, rcs_client.RCSClient)
            raise RuntimeError("確認")
    channel.close.assert_called_once_with()


def test_connection_timeout_closes_channel_and_raises_transport_error(connection):
    channel, ready, _, _ = connection
    error = grpc.FutureTimeoutError()
    ready.result.side_effect = error

    with pytest.raises(YNXTransportError, match="タイムアウト") as exc:
        rcs_client.RCSClient()

    channel.close.assert_called_once_with()
    assert exc.value.__cause__ is error


def test_rpc_connection_failure_closes_channel_and_preserves_error(connection):
    channel, ready, _, _ = connection

    class ConnectionError(grpc.RpcError):
        def code(self):
            return grpc.StatusCode.UNAVAILABLE

        def details(self):
            return "接続不可"

    failure = ConnectionError()
    ready.result.side_effect = failure
    with pytest.raises(YNXTransportError) as exc:
        rcs_client.RCSClient()

    channel.close.assert_called_once_with()
    assert exc.value.__cause__ is failure
    assert exc.value.grpc_status_name == "UNAVAILABLE"


def test_service_initialization_failure_closes_channel(connection, monkeypatch):
    channel = connection[0]
    monkeypatch.setattr(
        rcs_client, "AlarmControlAPI", Mock(side_effect=RuntimeError("初期化失敗"))
    )
    with pytest.raises(RuntimeError, match="初期化失敗"):
        rcs_client.RCSClient()
    channel.close.assert_called_once_with()


def test_variable_rpc_uses_registered_service_and_returns_response(connection):
    from src.gen import variable_api_pb2

    channel = connection[0]
    rpc = Mock(return_value=variable_api_pb2.GetByteVariableResponse(status=1, value=42))
    channel.unary_unary.return_value = rpc
    with rcs_client.RCSClient() as client:
        response = client.variables.get_byte_variable(7, timeout=1.5)

    request = rpc.call_args.args[0]
    assert request.no == 7
    assert rpc.call_args.kwargs == {"timeout": 1.5}
    assert response.value == 42
    assert response.status.code == 1
