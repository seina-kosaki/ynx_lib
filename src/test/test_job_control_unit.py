import pytest

from src.client import rcs_client
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services import job_control
from src.client.types.common import StatusCode, Timestamp
from src.gen import job_control_pb2, timestamp_pb2


class FakeJobControlStub:
    def __init__(self):
        self.start_response = job_control_pb2.JobStartResponse(
            status=1,
            timestamp=timestamp_pb2.Timestamp(time=123),
        )
        self.wait_response = job_control_pb2.WaitForJobEndResponse(
            status=1,
            timestamp=timestamp_pb2.Timestamp(time=124),
        )
        self.start_call = None
        self.wait_call = None

    def JobStart(self, request, timeout=None):
        self.start_call = (request, timeout)
        return self.start_response

    def WaitForJobEnd(self, request, timeout=None):
        self.wait_call = (request, timeout)
        return self.wait_response


@pytest.fixture
def job_api():
    api = object.__new__(job_control.JobControlAPI)
    stub = FakeJobControlStub()
    api.stub = stub
    return api, stub


def test_job_control_is_exposed_through_rcs_client(monkeypatch):
    class FakeChannel:
        def unary_unary(self, *args, **kwargs):
            return lambda *rpc_args, **rpc_kwargs: None

        def unary_stream(self, *args, **kwargs):
            return lambda *rpc_args, **rpc_kwargs: None

    class ReadyFuture:
        def result(self, timeout=None):
            return None

    monkeypatch.setattr(
        rcs_client.grpc,
        "insecure_channel",
        lambda *args, **kwargs: FakeChannel(),
    )
    monkeypatch.setattr(
        rcs_client.grpc,
        "channel_ready_future",
        lambda channel: ReadyFuture(),
    )
    client = rcs_client.RCSClient()

    assert rcs_client.JobControlAPI is job_control.JobControlAPI
    assert isinstance(client.jobs, job_control.JobControlAPI)
    assert not hasattr(client, "job")


def test_start_job_sends_arguments_and_returns_response_metadata(job_api):
    api, stub = job_api
    stub.start_response.status = 17

    response = api.start_job("sample", line_no=-12, timeout=2.5)

    assert isinstance(response, job_control.JobStartResponse)
    assert response.status == StatusCode(17, "STATUS_LINE_NO_OUTRANGE")
    assert response.timestamp == Timestamp(123)
    assert not hasattr(response, "value")
    request, timeout = stub.start_call
    assert request.job_name == "sample"
    assert request.line_no == -12
    assert timeout == 2.5


def test_start_job_defaults_to_line_zero_and_preserves_unknown_status(job_api):
    api, stub = job_api
    stub.start_response.status = 99
    stub.start_response.ClearField("timestamp")

    response = api.start_job("sample")

    assert stub.start_call[0].line_no == 0
    assert stub.start_call[1] is None
    assert response.status == StatusCode(99, "UNKNOWN_STATUS_99")
    assert response.timestamp is None


@pytest.mark.parametrize(
    ("job_name", "line_no"),
    [(1, 0), ("sample", True), ("sample", 1.0)],
)
def test_start_job_rejects_invalid_types_before_rpc(job_api, job_name, line_no):
    api, stub = job_api

    with pytest.raises(YNXValidationError):
        api.start_job(job_name, line_no)

    assert stub.start_call is None


@pytest.mark.parametrize("wait_time", [-1, 0, 32767])
def test_wait_for_job_end_accepts_contract_boundaries(job_api, wait_time):
    api, stub = job_api

    response = api.wait_for_job_end(task_no=-999999, wait_time=wait_time, timeout=4.0)

    assert isinstance(response, job_control.WaitForJobEndResponse)
    assert response.status == StatusCode(1, "STATUS_SUCCESS")
    assert response.timestamp == Timestamp(124)
    request, timeout = stub.wait_call
    assert request.task_no == -999999
    assert request.wait_time == wait_time
    assert timeout == 4.0


def test_wait_for_job_end_defaults_to_indefinite_wait(job_api):
    api, stub = job_api

    api.wait_for_job_end(1)

    assert stub.wait_call[0].wait_time == -1


def test_wait_for_job_end_requires_task_no(job_api):
    api, stub = job_api

    with pytest.raises(TypeError):
        api.wait_for_job_end()

    assert stub.wait_call is None


@pytest.mark.parametrize(
    ("task_no", "wait_time"),
    [
        (None, -1),
        (True, -1),
        (1.0, -1),
        (1, -2),
        (1, 32768),
        (1, True),
        (1, 1.0),
    ],
)
def test_wait_for_job_end_rejects_invalid_inputs_before_rpc(job_api, task_no, wait_time):
    api, stub = job_api

    with pytest.raises(YNXValidationError):
        api.wait_for_job_end(task_no, wait_time)

    assert stub.wait_call is None


def test_grpc_failure_becomes_transport_error(job_api):
    api, stub = job_api

    class UnavailableError(job_control.grpc.RpcError):
        def code(self):
            return job_control.grpc.StatusCode.UNAVAILABLE

        def details(self):
            return "service unavailable"

    def fail_rpc(request, timeout=None):
        raise UnavailableError()

    stub.JobStart = fail_rpc

    with pytest.raises(YNXTransportError) as exc:
        api.start_job("sample", timeout=1.0)

    assert exc.value.api_name == "JobControlService.JobStart"
    assert exc.value.grpc_status_name == "UNAVAILABLE"
    assert isinstance(exc.value.__cause__, UnavailableError)
