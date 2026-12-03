import logging
import os
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from src.test_service import alarm_control_check as script
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.alarm_control import AlarmItem, ErrorItem, GetAlarmErrorResponse
from src.client.types.common import StatusCode, Timestamp


@pytest.fixture
def session(monkeypatch, caplog):
    alarms = Mock()
    response = GetAlarmErrorResponse(
        status=StatusCode(1, "STATUS_SUCCESS"),
        timestamp=Timestamp(123),
        errors=[ErrorItem(10, "エラー", 1, 2, "種別", "詳細", "日付")],
        alarms=[AlarmItem(20, "アラーム", 1, 3, "種別", "詳細", "追加", "日付")],
    )
    for name in ("get_alarm_error", "clear_alarm_error", "set_alarm"):
        getattr(alarms, name).return_value = response
    client = Mock(alarms=alarms)
    monkeypatch.setattr(script, "RCSClient", Mock(return_value=client))
    monkeypatch.setattr(script, "setup_logging", Mock())
    caplog.set_level(logging.INFO)
    return client


def test_operations_run_in_order_and_display(session, caplog):
    client = session
    assert script.main() == 0
    assert client.alarms.mock_calls == [
        call.get_alarm_error(timeout=5),
        call.clear_alarm_error(timeout=5),
        call.set_alarm(8000, "動作確認", 0, timeout=5),
    ]
    client.close.assert_called_once_with()
    script.setup_logging.assert_called_once_with()
    for text in (
        "get_alarm_error", "clear_alarm_error", "set_alarm", "STATUS_SUCCESS",
        "timestamp", "123", "errors", "alarms", "詳細", "追加", "実機結果は手動",
        "確認入力なし", "クリア前に検証されず",
    ):
        assert text in caplog.text


@pytest.mark.parametrize("failed", ["get_alarm_error", "clear_alarm_error", "set_alarm"])
@pytest.mark.parametrize("failure", ["status", "transport", "validation", "interrupt"])
def test_failure_stops_and_closes(session, failed, failure, caplog):
    client = session
    operation = getattr(client.alarms, failed)
    if failure == "status":
        operation.return_value = SimpleNamespace(status=StatusCode(0, "STATUS_UNKNOWN"))
    elif failure == "interrupt":
        operation.side_effect = KeyboardInterrupt
    elif failure == "validation":
        operation.side_effect = YNXValidationError("入力不備")
    else:
        operation.side_effect = YNXTransportError(
            "通信障害", api_name=failed, grpc_status_name="UNAVAILABLE",
            grpc_status_code=14, details=None,
        )

    assert script.main() == 1
    ordered = ["get_alarm_error", "clear_alarm_error", "set_alarm"]
    assert [item[0] for item in client.alarms.mock_calls] == ordered[: ordered.index(failed) + 1]
    client.close.assert_called_once_with()
    if failure == "status":
        assert "STATUS_UNKNOWN" in caplog.text


def test_connection_failure_stops_without_rpc(session, caplog):
    client = session
    script.RCSClient.side_effect = YNXTransportError(
        "通信障害", api_name="RCSClient", grpc_status_name="UNAVAILABLE",
        grpc_status_code=14, details=None,
    )
    assert script.main() == 1
    assert client.mock_calls == []
    assert "RCSClient" in caplog.text
    assert "UNAVAILABLE" in caplog.text


def test_unexpected_error_is_not_hidden_and_closes(session):
    client = session
    client.alarms.get_alarm_error.side_effect = RuntimeError("予期しない障害")
    with pytest.raises(RuntimeError, match="予期しない障害"):
        script.main()
    client.close.assert_called_once_with()


def test_connection_interruption_closes_uninitialized_channel(monkeypatch, session):
    from src.client import rcs_client

    channel = Mock()
    future = Mock()
    future.result.side_effect = KeyboardInterrupt
    monkeypatch.setattr(rcs_client.grpc, "insecure_channel", Mock(return_value=channel))
    monkeypatch.setattr(rcs_client.grpc, "channel_ready_future", Mock(return_value=future))
    monkeypatch.setattr(script, "RCSClient", rcs_client.RCSClient)
    assert script.main() == 1
    channel.close.assert_called_once_with()


def test_exception_details_are_not_logged(session, caplog):
    client = session
    client.alarms.set_alarm.side_effect = YNXTransportError(
        "秘密にすべき通信詳細", api_name="set_alarm",
        grpc_status_name="UNAVAILABLE", grpc_status_code=14,
        details="秘密にすべき通信詳細",
    )
    assert script.main() == 1
    assert "秘密にすべき" not in caplog.text
    client.close.assert_called_once_with()


def test_direct_script_entry_and_module_import(monkeypatch, session):
    from src.client import rcs_client
    from src import logging_config

    client = session
    monkeypatch.setattr(rcs_client, "RCSClient", Mock(return_value=client))
    monkeypatch.setattr(logging_config, "setup_logging", Mock())
    path = Path(__file__).resolve().parents[1] / "src" / "test_service" / "alarm_control_check.py"
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(path), run_name="__main__")
    assert exc.value.code == 0
    client.close.assert_called_once_with()
    logging_config.setup_logging.assert_called_once_with()


def test_direct_entry_writes_screen_and_file_without_device(tmp_path):
    root = Path(__file__).resolve().parents[1]
    path = root / "src" / "test_service" / "alarm_control_check.py"
    code = """
import runpy, sys
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from src.client import rcs_client
response = SimpleNamespace(status=SimpleNamespace(code=1))
class FakeClient:
    def __init__(self):
        self.alarms = SimpleNamespace(
            get_alarm_error=lambda **kwargs: response,
            clear_alarm_error=lambda **kwargs: response,
            set_alarm=lambda *args, **kwargs: response,
        )
    def close(self):
        pass
rcs_client.RCSClient = FakeClient
sys.path.remove(sys.argv[1])
runpy.run_path(sys.argv[2], run_name="__main__")
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(root), str(path)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "get_alarm_error 応答" in result.stderr
    log = (tmp_path / "logs" / "app.log").read_text(encoding="utf-8")
    assert "set_alarm 応答" in log
