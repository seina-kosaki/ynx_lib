"""AlarmControlAPIの単体テスト。"""

import pytest

from src.client import rcs_client


class FakeAlarmServiceStub:
    """AlarmControlServiceStubのテスト用代替。"""

    def __init__(self) -> None:
        self.get_response = rcs_client.alarm_api_pb2.GetAlarmErrorResponse(
            status=1,
            timestamp=rcs_client.timestamp_pb2.Timestamp(time=123),
            errors=[
                rcs_client.alarm_api_pb2.Error(
                    code=110,
                    message="サーボエラー",
                    control_group=0,
                    sub_code=1,
                    sub_code_type=1,
                    sub_code_text="詳細",
                    date="2026/11/19",
                )
            ],
            alarms=[
                rcs_client.alarm_api_pb2.Alarm(
                    code=4414,
                    message="アラーム",
                    control_group=0,
                    sub_code=2,
                    sub_code_type=2,
                    sub_code_text="詳細",
                    optional_text="TASK#0",
                    date="2026/11/19",
                )
            ],
        )
        self.clear_response = rcs_client.alarm_api_pb2.ClearAlarmErrorResponse(
            status=1,
            timestamp=rcs_client.timestamp_pb2.Timestamp(time=124),
        )
        self.set_response = rcs_client.alarm_api_pb2.SetAlarmResponse(
            status=1,
            timestamp=rcs_client.timestamp_pb2.Timestamp(time=125),
        )
        self.get_call = None
        self.clear_call = None
        self.set_call = None

    def GetAlarmError(self, request, timeout=None):
        self.get_call = (request, timeout)
        return self.get_response

    def ClearAlarmError(self, request, timeout=None):
        self.clear_call = (request, timeout)
        return self.clear_response

    def SetAlarm(self, request, timeout=None):
        self.set_call = (request, timeout)
        return self.set_response


@pytest.fixture
def alarm_api() -> tuple[rcs_client.AlarmControlAPI, FakeAlarmServiceStub]:
    """テスト用AlarmControlAPIとstubを作成する。"""
    api = object.__new__(rcs_client.AlarmControlAPI)
    stub = FakeAlarmServiceStub()
    api.stub = stub
    return api, stub


def test_get_alarm_error_returns_items_status_and_timestamp(
    alarm_api: tuple[rcs_client.AlarmControlAPI, FakeAlarmServiceStub],
) -> None:
    api, stub = alarm_api

    response = api.get_alarm_error(timeout=2.5)

    assert isinstance(response, rcs_client.GetAlarmErrorResponse)
    assert response.status == rcs_client.StatusCode(1, "STATUS_SUCCESS")
    assert response.timestamp == rcs_client.Timestamp(123)
    assert response.errors[0].code == 110
    assert response.errors[0].message == "サーボエラー"
    assert response.errors[0].control_group == 0
    assert response.errors[0].sub_code == 1
    assert response.errors[0].sub_code_type == "SUB_CODE_TYPE_00"
    assert response.errors[0].sub_code_text == "詳細"
    assert response.errors[0].date == "2026/11/19"
    assert response.alarms[0].code == 4414
    assert response.alarms[0].message == "アラーム"
    assert response.alarms[0].control_group == 0
    assert response.alarms[0].sub_code == 2
    assert response.alarms[0].optional_text == "TASK#0"
    assert response.alarms[0].sub_code_type == "SUB_CODE_TYPE_01"
    assert response.alarms[0].sub_code_text == "詳細"
    assert response.alarms[0].date == "2026/11/19"
    assert not hasattr(response, "value")
    assert stub.get_call[1] == 2.5


def test_clear_alarm_error_returns_status_and_missing_timestamp(
    alarm_api: tuple[rcs_client.AlarmControlAPI, FakeAlarmServiceStub],
) -> None:
    api, stub = alarm_api
    stub.clear_response.ClearField("timestamp")

    response = api.clear_alarm_error()

    assert isinstance(response, rcs_client.ClearAlarmErrorResponse)
    assert response.status.name == "STATUS_SUCCESS"
    assert response.timestamp is None
    assert not hasattr(response, "value")
    assert stub.clear_call[1] is None


def test_set_alarm_sends_valid_values_and_returns_status(
    alarm_api: tuple[rcs_client.AlarmControlAPI, FakeAlarmServiceStub],
) -> None:
    api, stub = alarm_api

    response = api.set_alarm(8000, "x" * 32, 255, timeout=1.0)

    assert isinstance(response, rcs_client.SetAlarmResponse)
    assert response.status.name == "STATUS_SUCCESS"
    assert response.timestamp == rcs_client.Timestamp(125)
    assert not hasattr(response, "value")
    request, timeout = stub.set_call
    assert request.alarm_code == 8000
    assert request.alarm_message == "x" * 32
    assert request.sub_code == 255
    assert timeout == 1.0


@pytest.mark.parametrize(
    ("alarm_code", "alarm_message", "sub_code", "error"),
    [
        (7999, "test", 0, rcs_client.YNXValidationError),
        (9000, "test", 0, rcs_client.YNXValidationError),
        (8000, "x" * 33, 0, rcs_client.YNXValidationError),
        (8000, "あ" * 11, 0, rcs_client.YNXValidationError),
        (8000, "\ud800", 0, rcs_client.YNXValidationError),
        (8000, "test", -1, rcs_client.YNXValidationError),
        (8000, "test", 256, rcs_client.YNXValidationError),
        (True, "test", 0, rcs_client.YNXValidationError),
        (8000, 1, 0, rcs_client.YNXValidationError),
        (8000, "test", True, rcs_client.YNXValidationError),
    ],
)
def test_set_alarm_rejects_invalid_input_without_rpc(
    alarm_api: tuple[rcs_client.AlarmControlAPI, FakeAlarmServiceStub],
    alarm_code: object,
    alarm_message: object,
    sub_code: object,
    error: type[Exception],
) -> None:
    api, stub = alarm_api

    with pytest.raises(error):
        api.set_alarm(alarm_code, alarm_message, sub_code)

    assert stub.set_call is None


def test_unknown_alarm_status_is_preserved(
    alarm_api: tuple[rcs_client.AlarmControlAPI, FakeAlarmServiceStub],
) -> None:
    api, stub = alarm_api
    stub.clear_response.status = 99

    response = api.clear_alarm_error()

    assert response.status == rcs_client.StatusCode(99, "UNKNOWN_STATUS_99")


def test_failure_status_is_returned_normally(
    alarm_api: tuple[rcs_client.AlarmControlAPI, FakeAlarmServiceStub],
) -> None:
    api, stub = alarm_api
    stub.set_response.status = 2

    response = api.set_alarm(8000, "failure status", 0)

    assert response.status == rcs_client.StatusCode(2, "STATUS_UNKNOWN_ERROR")


def test_grpc_failure_becomes_japanese_transport_error(
    alarm_api: tuple[rcs_client.AlarmControlAPI, FakeAlarmServiceStub],
) -> None:
    api, stub = alarm_api

    class UnavailableError(rcs_client.grpc.RpcError):
        def code(self):
            return rcs_client.grpc.StatusCode.UNAVAILABLE

        def details(self):
            return "service unavailable"

    def fail_rpc(request, timeout=None):
        raise UnavailableError()

    stub.GetAlarmError = fail_rpc

    with pytest.raises(
        rcs_client.YNXTransportError, match="gRPC通信に失敗しました"
    ) as exc:
        api.get_alarm_error()

    assert exc.value.api_name == "AlarmControlService.GetAlarmError"
    assert exc.value.grpc_status_name == "UNAVAILABLE"
    assert exc.value.details == "service unavailable"
    assert isinstance(exc.value.__cause__, UnavailableError)
