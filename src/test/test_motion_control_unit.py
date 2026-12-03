from unittest.mock import Mock

import grpc
import pytest

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.motion_control import (
    AbortMotionResponse,
    MotionControlAPI,
    StartMotionResponse,
    StopMotionResponse,
)
from src.client.types.common import StatusCode, Timestamp
from gen import motion_api_pb2, timestamp_pb2


RPCS = [
    ("start_motion", "StartMotion", StartMotionResponse),
    ("stop_motion", "StopMotion", StopMotionResponse),
    ("abort_motion", "AbortMotion", AbortMotionResponse),
]


@pytest.fixture
def api():
    instance = object.__new__(MotionControlAPI)
    instance.stub = Mock()
    for _, rpc, _ in RPCS:
        getattr(instance.stub, rpc).return_value = getattr(motion_api_pb2, f"{rpc}Response")(
            status=1, timestamp=timestamp_pb2.Timestamp(time=123)
        )
    return instance


def test_stub_created_with_channel():
    channel = Mock()
    MotionControlAPI(channel)
    assert [call.args[0] for call in channel.unary_unary.call_args_list] == [
        "/rcs.v1.MotionControlService/StartMotion",
        "/rcs.v1.MotionControlService/StopMotion",
        "/rcs.v1.MotionControlService/AbortMotion",
    ]


@pytest.mark.parametrize("method,rpc,response_type", RPCS)
@pytest.mark.parametrize("timeout", [None, 2, 1.5])
def test_success_request_and_timeout(api, method, rpc, response_type, timeout):
    result = getattr(api, method)(timeout=timeout)
    call = getattr(api.stub, rpc).call_args
    assert isinstance(call.args[0], getattr(motion_api_pb2, f"{rpc}Request"))
    assert call.args[0].ListFields() == []
    assert call.kwargs == {"timeout": timeout}
    assert type(result) is response_type
    assert result.status == StatusCode(1, "STATUS_SUCCESS")
    assert result.timestamp == Timestamp(123)
    assert not hasattr(result, "value")


@pytest.mark.parametrize("method,rpc,response_type", RPCS)
@pytest.mark.parametrize(
    "status,name", [(0, "STATUS_UNSPECIFIED"), (2, "STATUS_UNKNOWN_ERROR"), (987, "UNKNOWN_STATUS_987")]
)
def test_status_and_missing_timestamp(api, method, rpc, response_type, status, name):
    getattr(api.stub, rpc).return_value = getattr(motion_api_pb2, f"{rpc}Response")(status=status)
    result = getattr(api, method)()
    assert type(result) is response_type
    assert result.status == StatusCode(status, name)
    assert result.timestamp is None
    assert getattr(api.stub, rpc).call_args.kwargs == {"timeout": None}


@pytest.mark.parametrize("method,rpc,_response_type", RPCS)
@pytest.mark.parametrize("timeout", [True, False, "1", [], object()])
def test_invalid_timeout_is_not_sent(api, method, rpc, _response_type, timeout):
    with pytest.raises(YNXValidationError, match="timeout"):
        getattr(api, method)(timeout=timeout)
    getattr(api.stub, rpc).assert_not_called()


class FakeRpcError(grpc.RpcError):
    def __init__(self, status):
        self.status = status

    def code(self):
        return self.status

    def details(self):
        return "通信エラー"


@pytest.mark.parametrize("method,rpc,_response_type", RPCS)
@pytest.mark.parametrize("status", [grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.DEADLINE_EXCEEDED, None])
def test_transport_error(api, method, rpc, _response_type, status):
    cause = FakeRpcError(status)
    getattr(api.stub, rpc).side_effect = cause
    with pytest.raises(YNXTransportError) as error:
        getattr(api, method)(timeout=0.1)
    assert error.value.api_name == f"MotionControlService.{rpc}"
    assert error.value.grpc_status_name == (status.name if status is not None else None)
    assert error.value.grpc_status_code == (status.value[0] if status is not None else None)
    assert error.value.details == "通信エラー"
    assert error.value.__cause__ is cause
