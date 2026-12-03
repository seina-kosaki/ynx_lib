"""IOServiceAPIの単体テスト。"""

import pytest

from src.client.services import io as io_service
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.types.common import StatusCode, Timestamp
from src.gen import io_api_pb2, timestamp_pb2


class FakeStream:
    def __init__(self, responses):
        self._responses = iter(responses)
        self.cancelled = False

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._responses)

    def cancel(self):
        self.cancelled = True
        return True


class FakeIOServiceStub:
    def __init__(self):
        self.get_response = io_api_pb2.GetIOStatusResponse(
            status=1,
            timestamp=timestamp_pb2.Timestamp(time=123),
            io_response=[io_api_pb2.IOResponse(value=5), io_api_pb2.IOResponse(value=9)],
        )
        self.stream_responses = [
            io_api_pb2.GetIOStatusStreamResponse(
                status=2,
                timestamp=timestamp_pb2.Timestamp(time=124),
                io_response=[io_api_pb2.IOResponse(value=1)],
            ),
            io_api_pb2.GetIOStatusStreamResponse(
                status=1, io_response=[io_api_pb2.IOResponse(value=0)]
            ),
        ]
        self.set_response = io_api_pb2.SetIOStatusResponse(
            status=1,
            timestamp=timestamp_pb2.Timestamp(time=125),
            set_num=2,
        )
        self.get_call = None
        self.stream_call = None
        self.set_call = None
        self.stream = FakeStream(self.stream_responses)

    def GetIOStatus(self, request, timeout=None):
        self.get_call = (request, timeout)
        return self.get_response

    def GetIOStatusStream(self, request, timeout=None):
        self.stream_call = (request, timeout)
        return self.stream

    def SetIOStatus(self, request, timeout=None):
        self.set_call = (request, timeout)
        return self.set_response


@pytest.fixture
def io_api():
    api = object.__new__(io_service.IOServiceAPI)
    stub = FakeIOServiceStub()
    api.stub = stub
    return api, stub


READ_RANGE_BOUNDARIES = [
    (10, 5127),
    (10010, 15127),
    (20010, 25127),
    (30010, 35127),
    (40010, 41607),
    (50010, 53007),
    (60010, 60647),
    (70010, 79997),
    (80010, 80647),
    (82010, 82207),
    (27010, 29567),
    (37010, 39567),
    (1000000, 1000999),
]
WRITE_RANGE_BOUNDARIES = [
    (10010, 15127),
    (60010, 60647),
    (27010, 29567),
    (1000000, 1000559),
]


def test_get_io_status_flattens_values_and_keeps_metadata(io_api):
    api, stub = io_api

    response = api.get_io_status([10, 11], timeout=2.5)

    assert isinstance(response, io_service.GetIOStatusResponse)
    assert response.values == [5, 9]
    assert response.status == StatusCode(1, "STATUS_SUCCESS")
    assert response.timestamp == Timestamp(123)
    assert not hasattr(response, "value")
    request, timeout = stub.get_call
    assert list(request.addresses) == [10, 11]
    assert timeout == 2.5


def test_get_io_status_accepts_empty_addresses_and_missing_timestamp(io_api):
    api, stub = io_api
    stub.get_response.ClearField("timestamp")

    response = api.get_io_status([])

    assert list(stub.get_call[0].addresses) == []
    assert response.timestamp is None


@pytest.mark.parametrize(
    ("start", "end"),
    [(start, end) for start, end in READ_RANGE_BOUNDARIES],
)
def test_get_io_status_accepts_each_read_range_boundary(io_api, start, end):
    api, stub = io_api

    api.get_io_status([start, end])

    assert list(stub.get_call[0].addresses) == [start, end]


@pytest.mark.parametrize("address", [9, 5128, 15128, 25128, 35128, 41608, 53008, 60648, 79998, 80648, 82208, 29568, 39568, 1000000 - 1, 1001000])
def test_get_io_status_rejects_addresses_outside_ranges_without_rpc(io_api, address):
    api, stub = io_api

    with pytest.raises(YNXValidationError, match="許可範囲外"):
        api.get_io_status([address])

    assert stub.get_call is None


def test_get_io_status_rejects_more_than_256_addresses_without_rpc(io_api):
    api, stub = io_api

    with pytest.raises(YNXValidationError, match="256件以下"):
        api.get_io_status([10] * 257)

    assert stub.get_call is None


@pytest.mark.parametrize("addresses", [10, (10,), [True], ["10"], [None]])
def test_get_io_status_rejects_invalid_address_inputs_without_rpc(io_api, addresses):
    api, stub = io_api

    with pytest.raises(YNXValidationError):
        api.get_io_status(addresses)

    assert stub.get_call is None


def test_stream_converts_responses_supports_cancel_and_passes_timeout(io_api):
    api, stub = io_api

    stream = api.get_io_status_stream([], rate=250.0, timeout=1.5)
    first, second = list(stream)

    assert isinstance(stream, io_service.IOStatusStream)
    assert first == io_service.GetIOStatusStreamResponse(
        values=[1],
        status=StatusCode(2, "STATUS_UNKNOWN_ERROR"),
        timestamp=Timestamp(124),
    )
    assert second.values == [0]
    assert second.timestamp is None
    request, timeout = stub.stream_call
    assert list(request.addresses) == []
    assert request.rate == 250.0
    assert timeout == 1.5
    assert stream.cancel() is True
    assert stub.stream.cancelled


@pytest.mark.parametrize(
    ("start", "end"),
    [(start, end) for start, end in READ_RANGE_BOUNDARIES],
)
def test_stream_accepts_each_read_range_boundary(io_api, start, end):
    api, stub = io_api

    api.get_io_status_stream([start, end], rate=1.0)

    assert list(stub.stream_call[0].addresses) == [start, end]


def test_stream_accepts_empty_addresses_and_rate_without_documented_minimum(io_api):
    api, stub = io_api

    api.get_io_status_stream([], rate=-1.0)

    assert list(stub.stream_call[0].addresses) == []
    assert stub.stream_call[0].rate == -1.0


@pytest.mark.parametrize("rate", [-1, 0, 1, 250])
def test_stream_accepts_integer_rate(io_api, rate):
    api, stub = io_api

    api.get_io_status_stream([], rate=rate)

    assert stub.stream_call[0].rate == float(rate)


@pytest.mark.parametrize("rate", [250.01, 251.0, 251, float("nan"), True, "1"])
def test_stream_rejects_invalid_rate_without_rpc(io_api, rate):
    api, stub = io_api

    with pytest.raises(YNXValidationError):
        api.get_io_status_stream([], rate=rate)

    assert stub.stream_call is None


def test_stream_rejects_more_than_253_addresses_without_rpc(io_api):
    api, stub = io_api

    with pytest.raises(YNXValidationError, match="253件以下"):
        api.get_io_status_stream([10] * 254, rate=1.0)

    assert stub.stream_call is None


def test_set_io_status_sends_writes_and_returns_metadata(io_api):
    api, stub = io_api
    writes = [io_service.IOWrite(10010, 0), io_service.IOWrite(1000000, 4294967295)]

    response = api.set_io_status(writes, timeout=3.0)

    assert isinstance(response, io_service.SetIOStatusResponse)
    assert response.set_num == 2
    assert response.status == StatusCode(1, "STATUS_SUCCESS")
    assert response.timestamp == Timestamp(125)
    assert not hasattr(response, "value")
    request, timeout = stub.set_call
    assert [(item.address, item.value) for item in request.io_request] == [
        (10010, 0),
        (1000000, 4294967295),
    ]
    assert timeout == 3.0


@pytest.mark.parametrize(
    ("start", "end"),
    [(start, end) for start, end in WRITE_RANGE_BOUNDARIES],
)
def test_set_io_status_accepts_each_write_range_boundary(io_api, start, end):
    api, stub = io_api

    api.set_io_status([io_service.IOWrite(start, 0), io_service.IOWrite(end, 1)])

    assert [item.address for item in stub.set_call[0].io_request] == [start, end]


def test_set_io_status_accepts_empty_writes_and_missing_timestamp(io_api):
    api, stub = io_api
    stub.set_response.ClearField("timestamp")

    response = api.set_io_status([])

    assert len(stub.set_call[0].io_request) == 0
    assert response.timestamp is None


def test_set_io_status_has_no_client_side_write_count_limit(io_api):
    api, stub = io_api
    writes = [io_service.IOWrite(10010, index) for index in range(300)]

    api.set_io_status(writes)

    assert len(stub.set_call[0].io_request) == 300


@pytest.mark.parametrize("address", [10, 15128, 60648, 29568, 1000560, 1000999])
def test_iowrite_rejects_non_writable_address(address):
    with pytest.raises(YNXValidationError):
        io_service.IOWrite(address, 1)


@pytest.mark.parametrize(
    ("address", "value"),
    [(10010, -1), (10010, 4294967296), (10010, True), (10010, 1.0), (True, 1)],
)
def test_iowrite_rejects_invalid_types_or_value_range(address, value):
    with pytest.raises(YNXValidationError):
        io_service.IOWrite(address, value)


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("get_io_status", ([10],)),
        ("get_io_status_stream", ([10], 1.0)),
        ("set_io_status", ([io_service.IOWrite(10010, 1)],)),
    ],
)
def test_invalid_timeout_is_rejected_before_rpc(io_api, method, args):
    api, stub = io_api

    with pytest.raises(YNXValidationError):
        getattr(api, method)(*args, timeout="1")

    assert stub.get_call is None
    assert stub.stream_call is None
    assert stub.set_call is None


def test_controller_failure_status_is_returned_normally(io_api):
    api, stub = io_api
    stub.get_response.status = 3

    response = api.get_io_status([])

    assert response.status == StatusCode(3, "STATUS_ADDRESSES_ARRAY_SIZE_OVER")


def test_unary_grpc_failure_becomes_transport_error(io_api):
    api, stub = io_api

    class UnavailableError(io_service.grpc.RpcError):
        def code(self):
            return io_service.grpc.StatusCode.UNAVAILABLE

        def details(self):
            return "service unavailable"

    def fail_rpc(request, timeout=None):
        raise UnavailableError()

    stub.GetIOStatus = fail_rpc

    with pytest.raises(YNXTransportError, match="gRPC通信に失敗しました") as exc:
        api.get_io_status([])

    assert exc.value.api_name == "IOService.GetIOStatus"
    assert exc.value.grpc_status_name == "UNAVAILABLE"
    assert isinstance(exc.value.__cause__, UnavailableError)


def test_stream_grpc_failure_during_iteration_becomes_transport_error(io_api):
    api, stub = io_api

    class UnavailableError(io_service.grpc.RpcError):
        def code(self):
            return io_service.grpc.StatusCode.UNAVAILABLE

        def details(self):
            return "service unavailable"

    class FailingStream:
        def __iter__(self):
            return self

        def __next__(self):
            raise UnavailableError()

        def cancel(self):
            return True

    stub.stream = FailingStream()
    stream = api.get_io_status_stream([], rate=1.0)

    with pytest.raises(YNXTransportError, match="gRPC通信に失敗しました") as exc:
        next(stream)

    assert exc.value.api_name == "IOService.GetIOStatusStream"
    assert isinstance(exc.value.__cause__, UnavailableError)


def test_io_service_api_remains_importable_from_rcs_client():
    from src.client import rcs_client

    assert rcs_client.IOServiceAPI is io_service.IOServiceAPI
