import grpc
import pytest
from dataclasses import is_dataclass
from typing import get_type_hints

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services import mode_get
from src.client.services.mode_get import (
    GetModeResponse, GetSecurityModeResponse, ModeType, SecurityModeType,
)
from src.client.types.common import APIResponse, StatusCode
from src.gen import mode_get_pb2, timestamp_pb2


class FakeRpcError(grpc.RpcError):
    def code(self):
        return grpc.StatusCode.UNAVAILABLE

    def details(self):
        return "接続不可"


class FakeStub:
    def __init__(self):
        self.mode_response = mode_get_pb2.GetModeResponse(
            mode=2, remote=1, status=1, timestamp=timestamp_pb2.Timestamp(time=5)
        )
        self.security_response = mode_get_pb2.GetSecurityModeResponse(
            security_mode=3, status=1, timestamp=timestamp_pb2.Timestamp(time=6)
        )
        self.error = None
        self.call = None
        self.request = None

    def GetMode(self, request, timeout=None):
        self.call = timeout
        self.request = request
        if self.error:
            raise self.error
        return self.mode_response

    def GetSecurityMode(self, request, timeout=None):
        self.call = timeout
        self.request = request
        if self.error:
            raise self.error
        return self.security_response


@pytest.fixture
def api():
    api = object.__new__(mode_get.ModeGetAPI)
    api.stub = FakeStub()
    return api


def test_get_mode_success(api):
    response = api.get_mode(timeout=1.5)
    assert response.mode is ModeType.PLAY
    assert response.remote == 1
    assert response.status == StatusCode(code=1, name="STATUS_SUCCESS")
    assert response.timestamp == 5
    assert api.stub.call == 1.5
    assert isinstance(api.stub.request, mode_get_pb2.GetModeRequest)


@pytest.mark.parametrize("value", [0, 1, 2])
def test_mode_enum_values(api, value):
    api.stub.mode_response = mode_get_pb2.GetModeResponse(mode=value, status=1)
    assert api.get_mode().mode is ModeType(value)


@pytest.mark.parametrize("status", [1, 2])
@pytest.mark.parametrize(
    ("method", "response_attr", "proto", "field", "value"),
    [
        ("get_mode", "mode_response", mode_get_pb2.GetModeResponse, "mode", 9),
        ("get_security_mode", "security_response", mode_get_pb2.GetSecurityModeResponse, "security_mode", 42),
    ],
)
def test_unknown_mode_raises_with_field_and_value(api, status, method, response_attr, proto, field, value):
    setattr(api.stub, response_attr, proto(status=status, **{field: value}))
    with pytest.raises(ValueError, match=rf"{field}.*{value}"):
        getattr(api, method)()


def test_get_security_mode_success(api):
    response = api.get_security_mode()
    assert response.security_mode is SecurityModeType.MANAGEMENT
    assert response.status.code == 1
    assert response.timestamp == 6
    assert api.stub.call is None
    assert isinstance(api.stub.request, mode_get_pb2.GetSecurityModeRequest)


@pytest.mark.parametrize("value", range(6))
def test_security_mode_enum_values(api, value):
    api.stub.security_response = mode_get_pb2.GetSecurityModeResponse(
        security_mode=value, status=1
    )
    assert api.get_security_mode().security_mode is SecurityModeType(value)


@pytest.mark.parametrize("remote", [0, 1, 7, -1])
def test_remote_is_preserved(api, remote):
    api.stub.mode_response = mode_get_pb2.GetModeResponse(mode=1, remote=remote, status=2)
    response = api.get_mode()
    assert response.status == StatusCode(2, "STATUS_UNKNOWN_ERROR")
    assert response.mode is ModeType.TEACH
    assert type(response.remote) is int and response.remote == remote
    assert response.timestamp is None


def test_security_failure_preserves_value(api):
    api.stub.security_response = mode_get_pb2.GetSecurityModeResponse(security_mode=2, status=2)
    response = api.get_security_mode()
    assert response.status == StatusCode(2, "STATUS_UNKNOWN_ERROR")
    assert response.security_mode is SecurityModeType.EDIT
    assert response.timestamp is None


@pytest.mark.parametrize("status,name", [
    (0, "STATUS_UNSPECIFIED"), (1, "STATUS_SUCCESS"),
    (2, "STATUS_UNKNOWN_ERROR"), (99, "UNKNOWN_STATUS_99"),
])
@pytest.mark.parametrize("method,response_attr,proto", [
    ("get_mode", "mode_response", mode_get_pb2.GetModeResponse),
    ("get_security_mode", "security_response", mode_get_pb2.GetSecurityModeResponse),
])
def test_status_names(api, status, name, method, response_attr, proto):
    setattr(api.stub, response_attr, proto(status=status))
    assert getattr(api, method)().status == StatusCode(status, name)


def test_response_types_and_direct_unpacking(api):
    response = api.get_mode()
    status, timestamp, mode, remote = response
    assert type(response) is GetModeResponse and isinstance(response, tuple)
    assert not isinstance(response, APIResponse) and not is_dataclass(response)
    assert not hasattr(response, "as_tuple")
    assert (status, timestamp, mode, remote) == (
        response.status, response.timestamp, response.mode, response.remote
    )
    assert GetModeResponse._fields == ("status", "timestamp", "mode", "remote")
    assert GetModeResponse._field_defaults == {}
    assert get_type_hints(GetModeResponse) == {
        "status": StatusCode, "timestamp": int | None, "mode": ModeType, "remote": int,
    }
    assert mode.name == "PLAY" and mode.value == 2
    assert type(remote) is int

    response = api.get_security_mode()
    status, timestamp, security_mode = response
    assert type(response) is GetSecurityModeResponse and isinstance(response, tuple)
    assert not isinstance(response, APIResponse) and not is_dataclass(response)
    assert not hasattr(response, "as_tuple")
    assert (status, timestamp, security_mode) == (
        response.status, response.timestamp, response.security_mode
    )
    assert GetSecurityModeResponse._fields == ("status", "timestamp", "security_mode")
    assert GetSecurityModeResponse._field_defaults == {}
    assert get_type_hints(GetSecurityModeResponse) == {
        "status": StatusCode, "timestamp": int | None, "security_mode": SecurityModeType,
    }
    assert security_mode.name == "MANAGEMENT" and security_mode.value == 3
    assert get_type_hints(mode_get.ModeGetAPI.get_mode)["return"] is GetModeResponse
    assert get_type_hints(mode_get.ModeGetAPI.get_security_mode)["return"] is GetSecurityModeResponse


def test_enum_names_and_values():
    assert [(item.name, item.value) for item in ModeType] == [
        ("UNSPECIFIED", 0), ("TEACH", 1), ("PLAY", 2),
    ]
    assert [(item.name, item.value) for item in SecurityModeType] == [
        ("UNSPECIFIED", 0), ("OPERATION", 1), ("EDIT", 2),
        ("MANAGEMENT", 3), ("SAFETY", 4), ("ONETIME_MANAGEMENT", 5),
    ]


@pytest.mark.parametrize("method", ["get_mode", "get_security_mode"])
@pytest.mark.parametrize("timeout", [True, "1"])
def test_timeout_type_error(api, method, timeout):
    with pytest.raises(YNXValidationError):
        getattr(api, method)(timeout=timeout)


@pytest.mark.parametrize(
    ("method", "name"),
    [("get_mode", "GetMode"), ("get_security_mode", "GetSecurityMode")],
)
def test_transport_error(api, method, name):
    api.stub.error = FakeRpcError()
    with pytest.raises(YNXTransportError) as info:
        getattr(api, method)()
    assert info.value.api_name == f"ModeGetService.{name}"
