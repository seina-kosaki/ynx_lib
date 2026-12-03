import grpc
import pytest

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services import mode_get
from src.client.services.mode_get import ModeType, SecurityModeType
from src.client.types.common import StatusCode, Timestamp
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

    def GetMode(self, request, timeout=None):
        self.call = timeout
        if self.error:
            raise self.error
        return self.mode_response

    def GetSecurityMode(self, request, timeout=None):
        self.call = timeout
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
    assert response.timestamp == Timestamp(time=5)
    assert api.stub.call == 1.5


@pytest.mark.parametrize("value", [0, 1, 2])
def test_mode_enum_values(api, value):
    api.stub.mode_response = mode_get_pb2.GetModeResponse(mode=value, status=1)
    assert api.get_mode().mode is ModeType(value)


def test_mode_unknown_values_and_status_failure(api):
    api.stub.mode_response = mode_get_pb2.GetModeResponse(mode=9, remote=7, status=2)
    response = api.get_mode()
    assert response.mode == 9 and type(response.mode) is int
    assert response.remote == 7
    assert response.status.name == "STATUS_UNKNOWN_ERROR"
    assert response.timestamp is None


def test_unknown_status(api):
    api.stub.mode_response = mode_get_pb2.GetModeResponse(status=99)
    assert api.get_mode().status == StatusCode(code=99, name="UNKNOWN_STATUS_99")


def test_get_security_mode_success(api):
    response = api.get_security_mode()
    assert response.security_mode is SecurityModeType.MANAGEMENT
    assert response.status.code == 1
    assert response.timestamp == Timestamp(time=6)


@pytest.mark.parametrize("value", range(6))
def test_security_mode_enum_values(api, value):
    api.stub.security_response = mode_get_pb2.GetSecurityModeResponse(
        security_mode=value, status=1
    )
    assert api.get_security_mode().security_mode is SecurityModeType(value)


def test_security_mode_unknown_and_failure(api):
    api.stub.security_response = mode_get_pb2.GetSecurityModeResponse(
        security_mode=42, status=2
    )
    response = api.get_security_mode()
    assert response.security_mode == 42 and type(response.security_mode) is int
    assert response.status.name == "STATUS_UNKNOWN_ERROR"
    assert response.timestamp is None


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
