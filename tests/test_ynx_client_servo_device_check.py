import logging
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from src.client.types.common import StatusCode
from src.client.ynx_client import YNXError
from src.test_client.workflows import servo_on_off_workflow_check as script

SUCCESS = StatusCode(1, "STATUS_SUCCESS")
FAILURE = StatusCode(2, "STATUS_UNKNOWN_ERROR")


@pytest.fixture
def device(monkeypatch, caplog):
    client = Mock()
    client.servo_on.return_value = (SUCCESS, 12)
    client.servo_off.return_value = (SUCCESS, 13)
    factory = Mock(return_value=client)
    monkeypatch.setattr(script, "YNXClient", factory)
    monkeypatch.setattr(script, "setup_logging", Mock())
    monkeypatch.setattr(script.time, "sleep", Mock())
    caplog.set_level(logging.INFO)
    return client, factory


def test_success_uses_config_waits_then_off_and_closes(device, caplog):
    client, factory = device
    events = []
    client.servo_on.side_effect = lambda: events.append("on") or (SUCCESS, 12)
    script.time.sleep.side_effect = lambda seconds: events.append(("wait", seconds))
    client.servo_off.side_effect = lambda: events.append("off") or (SUCCESS, 13)
    client.close.side_effect = lambda: events.append("close")
    assert script.main() == 0
    assert factory.call_args == call(script.CONFIG_PATH)
    assert script.CONFIG_PATH == Path(script.__file__).resolve().parents[3] / "configs" / "ynx.yaml"
    assert events == ["on", ("wait", 3), "off", "close"]
    assert client.mock_calls == [call.servo_on(), call.servo_off(), call.close()]
    for text in ("servo_on", "servo_off", repr(SUCCESS), "timestamp=12", "timestamp=13"):
        assert text in caplog.text


def test_returned_on_failure_status_does_not_skip_wait_or_off(device, caplog):
    client, _ = device
    client.servo_on.return_value = (FAILURE, 21)

    assert script.main() == 1

    assert client.mock_calls == [
        call.servo_on(),
        call.servo_off(),
        call.close(),
    ]
    script.time.sleep.assert_called_once_with(3)
    assert repr(FAILURE) in caplog.text
    assert "timestamp=21" in caplog.text


@pytest.mark.parametrize("failure,reason", [
    (YNXError("事前条件エラー", status=FAILURE, timestamp=21), "事前条件エラー"),
    (YNXError("通信失敗"), "通信失敗"),
    (KeyboardInterrupt(), "中断"),
    (ValueError("private details"), "ValueError"),
])
def test_on_failure_never_off_and_closes(device, caplog, failure, reason):
    client, _ = device
    client.servo_on.side_effect = failure
    assert script.main() != 0
    assert client.mock_calls == [call.servo_on(), call.close()]
    script.time.sleep.assert_not_called()
    assert reason in caplog.text and "サーボ状態を確認" in caplog.text
    assert "private details" not in caplog.text
    if isinstance(failure, YNXError) and failure.status is not None:
        assert repr(FAILURE) in caplog.text and "timestamp=21" in caplog.text


@pytest.mark.parametrize("failure", [KeyboardInterrupt(), RuntimeError()])
def test_wait_failure_still_attempts_off(device, caplog, failure):
    client, _ = device
    script.time.sleep.side_effect = failure
    assert script.main() != 0
    assert client.mock_calls == [call.servo_on(), call.servo_off(), call.close()]
    assert "待機" in caplog.text and "servo_off" in caplog.text
    script.time.sleep.assert_called_once_with(3)


@pytest.mark.parametrize("failure,reason", [
    (YNXError("OFF応答失敗", status=FAILURE, timestamp=22), "OFF応答失敗"),
    (YNXError("通信失敗"), "通信失敗"),
    (KeyboardInterrupt(), "中断"),
    (RuntimeError("private details"), "RuntimeError"),
])
def test_off_failure_is_not_retried_and_closes(device, caplog, failure, reason):
    client, _ = device
    client.servo_off.side_effect = failure
    assert script.main() != 0
    assert client.mock_calls == [call.servo_on(), call.servo_off(), call.close()]
    assert reason in caplog.text and "サーボ状態を確認" in caplog.text
    assert "private details" not in caplog.text
    if isinstance(failure, YNXError) and failure.status is not None:
        assert repr(FAILURE) in caplog.text and "timestamp=22" in caplog.text


def test_off_failure_status_is_not_success_and_closes(device, caplog):
    client, _ = device
    client.servo_off.return_value = (FAILURE, 22)

    assert script.main() == 1
    assert client.mock_calls == [call.servo_on(), call.servo_off(), call.close()]
    assert "servo_off" in caplog.text
    assert repr(FAILURE) in caplog.text and "timestamp=22" in caplog.text


def test_wait_interrupted_and_off_fails(device, caplog):
    client, _ = device
    script.time.sleep.side_effect = KeyboardInterrupt()
    client.servo_off.side_effect = YNXError("OFF通信失敗")
    assert script.main() != 0
    assert client.mock_calls == [call.servo_on(), call.servo_off(), call.close()]
    assert "待機が中断" in caplog.text and "OFF通信失敗" in caplog.text
    assert "サーボ状態を確認" in caplog.text


@pytest.mark.parametrize("failure", [YNXError("初期化失敗"), KeyboardInterrupt()])
def test_initialization_failure(device, caplog, failure):
    client, factory = device
    factory.side_effect = failure
    assert script.main() != 0
    assert client.mock_calls == []
    assert "初期化" in caplog.text


def test_close_failure_results_in_failure(device, caplog):
    client, _ = device
    client.close.side_effect = RuntimeError()
    assert script.main() != 0
    assert client.close.call_count == 1
    assert "接続終了" in caplog.text


@pytest.mark.parametrize("failure_point", [None, "on", "off"])
def test_real_ynx_client_with_mocked_low_level(monkeypatch, caplog, failure_point):
    import src.client.ynx_client as client_module

    low = Mock()
    response = lambda status, timestamp, **fields: SimpleNamespace(
        status=status, timestamp=timestamp, **fields
    )
    low.mode.get_mode.return_value = response(SUCCESS, 1, remote=1)
    low.alarms.get_alarm_error.return_value = response(SUCCESS, 2, errors=[], alarms=[])
    low.io.get_io_status.return_value = response(SUCCESS, 3, values=[1])
    low.servo.power_on_servos.return_value = response(
        FAILURE if failure_point == "on" else SUCCESS, 4
    )
    low.servo.power_off_servos.return_value = response(
        FAILURE if failure_point == "off" else SUCCESS, 5
    )
    monkeypatch.setattr(client_module, "RCSClient", Mock(return_value=low))
    monkeypatch.setattr(script, "setup_logging", Mock())
    monkeypatch.setattr(script.time, "sleep", Mock())
    caplog.set_level(logging.INFO)
    assert script.main() == (0 if failure_point is None else 1)
    calls = [
        call.mode.get_mode(timeout=5),
        call.alarms.get_alarm_error(timeout=5),
        call.io.get_io_status([80053], timeout=5),
        call.servo.power_on_servos(timeout=5),
    ]
    if failure_point != "on":
        calls.append(call.servo.power_off_servos(timeout=5))
    calls.append(call.close())
    assert low.mock_calls == calls
    if failure_point:
        assert repr(FAILURE) in caplog.text
        assert f"timestamp={4 if failure_point == 'on' else 5}" in caplog.text
        assert "サーボ状態を確認" in caplog.text


@pytest.mark.parametrize("on_failure,expected", [(False, 0), (True, 1)])
def test_direct_file_entry_point_without_hardware(monkeypatch, on_failure, expected):
    import src.client.ynx_client as client_module
    from src import logging_config

    client = Mock()
    client.servo_on.return_value = (SUCCESS, 12)
    client.servo_off.return_value = (SUCCESS, 13)
    if on_failure:
        client.servo_on.side_effect = YNXError("ON失敗")
    factory = Mock(return_value=client)
    monkeypatch.setattr(client_module, "YNXClient", factory)
    monkeypatch.setattr(logging_config, "setup_logging", Mock())
    monkeypatch.setattr(script.time, "sleep", Mock())
    root = str(Path(script.__file__).resolve().parents[3])
    monkeypatch.setattr(sys, "path", [p for p in sys.path if str(Path(p).resolve()) != root])
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_path(script.__file__, run_name="__main__")
    assert exit_info.value.code == expected
    assert sys.path[0] == root
    factory.assert_called_once_with(script.CONFIG_PATH)
    assert client.mock_calls == ([call.servo_on(), call.close()] if on_failure else
                                 [call.servo_on(), call.servo_off(), call.close()])
