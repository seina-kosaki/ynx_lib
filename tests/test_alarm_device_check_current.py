import logging
from unittest.mock import Mock, call

import pytest

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.alarm_control import (
    AlarmItem, ClearAlarmErrorResponse, ErrorItem, GetAlarmErrorResponse, SetAlarmResponse,
)
from src.client.types.common import StatusCode
from src.test_service import alarm_control_check as script


@pytest.fixture
def alarm(monkeypatch, caplog):
    status = StatusCode(1, "STATUS_SUCCESS")
    responses = [
        GetAlarmErrorResponse(status, 123, [ErrorItem(10, "error", 1, 2, "type", "text", "date")],
                              [AlarmItem(20, "alarm", 1, 3, "type", "text", "option", "date")]),
        ClearAlarmErrorResponse(status, 124),
        SetAlarmResponse(status, 125),
    ]
    service = Mock()
    names = ("get_alarm_error", "clear_alarm_error", "set_alarm")
    for name, response in zip(names, responses):
        getattr(service, name).return_value = response
    client = Mock(alarms=service)
    monkeypatch.setattr(script, "RCSClient", Mock(return_value=client))
    monkeypatch.setattr(script, "setup_logging", Mock())
    caplog.set_level(logging.INFO)
    return client, responses


def test_sequence_and_output(alarm, capsys, caplog):
    client, _ = alarm
    assert script.main() == 0
    assert client.alarms.mock_calls == [
        call.get_alarm_error(timeout=5), call.clear_alarm_error(timeout=5),
        call.set_alarm(8000, "動作確認", 0, timeout=5)]
    client.close.assert_called_once_with()
    output = capsys.readouterr().out
    for text in ("GetAlarmErrorResponse", "ClearAlarmErrorResponse", "SetAlarmResponse",
                 "STATUS_SUCCESS", "123", "error", "alarm"):
        assert text in output
    assert "STATUS_SUCCESS" in caplog.text


@pytest.mark.parametrize("index", range(3))
@pytest.mark.parametrize("failure", ("status", "validation", "transport", "interrupt"))
def test_failure_stops_and_closes(alarm, caplog, index, failure):
    client, responses = alarm
    names = ("get_alarm_error", "clear_alarm_error", "set_alarm")
    method = getattr(client.alarms, names[index])
    if failure == "status":
        method.return_value = responses[index]._replace(status=StatusCode(2, "STATUS_UNKNOWN_ERROR"))
    elif failure == "validation":
        method.side_effect = YNXValidationError("入力不備")
    elif failure == "transport":
        method.side_effect = YNXTransportError(
            "通信失敗", api_name=names[index], grpc_status_name="UNAVAILABLE",
            grpc_status_code=14, details=None)
    else:
        method.side_effect = KeyboardInterrupt
    assert script.main() == 1
    assert [item[0] for item in client.alarms.mock_calls] == list(names[:index + 1])
    client.close.assert_called_once_with()
    assert caplog.records[-1].levelno == logging.ERROR
