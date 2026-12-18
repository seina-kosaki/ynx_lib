import logging
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from src.client import _job_operations, ynx_client
from src.client.exceptions import YNXClientError, YNXValidationError
from src.client.types.common import StatusCode
from src.client.ynx_client import YNXError
from src.test_client.workflows import job_control_workflow_check as script

SUCCESS = StatusCode(1, "STATUS_SUCCESS")
FAILURE = StatusCode(2, "STATUS_UNKNOWN_ERROR")
NOT_BUSY = StatusCode(9, "STATUS_JOB_NOT_BUSY")


def test_job_name_is_typed_without_default():
    assert script.__annotations__["JOB_NAME"] is str
    assert not hasattr(script, "JOB_NAME")


@pytest.fixture
def device(monkeypatch, caplog, tmp_path):
    client = Mock()
    client.servo_on.return_value = (SUCCESS, 11)
    client.start_job.return_value = (SUCCESS, 12)
    client.wait_job_end.return_value = (SUCCESS, 13)
    client.servo_off.return_value = (SUCCESS, 14)
    monkeypatch.setattr(script, "JOB_NAME", "test-job", raising=False)
    config_path = tmp_path / "ynx.yaml"
    config_path.write_text(
        "rpc_timeout_seconds: 5\nservo:\n  remote_poll_interval_seconds: 1\n"
        "job:\n  line_no: 12\n  task_no: 7\n  wait_time: 5\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(script, "CONFIG_PATH", config_path)
    factory = Mock(return_value=client)
    monkeypatch.setattr(script, "YNXClient", factory)
    monkeypatch.setattr(script, "setup_logging", Mock())
    monkeypatch.setattr(script.time, "sleep", Mock())
    caplog.set_level(logging.INFO)
    return client, factory


def test_missing_job_name_stops_before_connection(device, monkeypatch, caplog):
    _, factory = device
    monkeypatch.delattr(script, "JOB_NAME")

    assert script.main() == 1

    factory.assert_not_called()
    assert "設備入力 JOB_NAME が未設定" in caplog.text


def test_job_name_is_passed_to_public_api_without_validation(device, monkeypatch):
    client, _ = device
    monkeypatch.setattr(script, "JOB_NAME", None)
    client.start_job.side_effect = YNXValidationError("invalid input")

    assert script.main() == 1
    client.start_job.assert_called_once_with(None)
    client.servo_off.assert_not_called()
    client.close.assert_called_once_with()


@pytest.mark.parametrize(("job_section", "line_no", "task_no", "wait_time"), [
    ("", 0, 0, -1),
    ("job:\n  line_no: 12\n  task_no: 7\n  wait_time: 5\n", 12, 7, 5),
])
def test_yaml_values_are_resolved_by_middle_layer(
    device, monkeypatch, job_section, line_no, task_no, wait_time
):
    script.CONFIG_PATH.write_text(
        "rpc_timeout_seconds: 5\nservo:\n  remote_poll_interval_seconds: 1\n"
        + job_section, encoding="utf-8",
    )
    services = ("alarms", "io", "jobs", "mode", "monitor", "motion", "servo",
                "increment", "target", "variables", "system")
    low = SimpleNamespace(**{name: Mock() for name in services}, close=Mock())
    low.jobs.start_job.return_value = SimpleNamespace(status=SUCCESS, timestamp=12)
    low.jobs.wait_for_job_end.return_value = SimpleNamespace(status=SUCCESS, timestamp=13)
    monkeypatch.setattr(ynx_client, "RCSClient", Mock(return_value=low))
    monkeypatch.setattr(script, "YNXClient", ynx_client.YNXClient)
    monkeypatch.setattr(ynx_client.YNXClient, "servo_on", Mock(return_value=(SUCCESS, 11)))
    monkeypatch.setattr(ynx_client.YNXClient, "servo_off", Mock(return_value=(SUCCESS, 14)))
    monkeypatch.setattr(
        _job_operations, "time",
        SimpleNamespace(monotonic=Mock(side_effect=[0.0, 1.0]), sleep=Mock()),
    )

    assert script.main() == 0
    low.jobs.start_job.assert_called_once_with("test-job", line_no, timeout=5)
    low.jobs.wait_for_job_end.assert_called_once_with(task_no, wait_time, timeout=None)
    low.close.assert_called_once_with()


@pytest.mark.parametrize(("wait_status", "wait_code"), [
    (SUCCESS, 1),
    (NOT_BUSY, 9),
])
def test_complete_sequence_and_status9_warning(device, caplog, wait_status, wait_code):
    client, factory = device
    events = []
    client.servo_on.side_effect = lambda: events.append("servo_on") or (SUCCESS, 11)
    client.start_job.side_effect = (
        lambda name: events.append(("start_job", name))
        or (SUCCESS, 12)
    )
    client.wait_job_end.side_effect = (
        lambda **kwargs: events.append(("wait_job_end", kwargs))
        or (wait_status, 13)
    )
    script.time.sleep.side_effect = lambda seconds: events.append(("sleep", seconds))
    client.servo_off.side_effect = lambda: events.append("servo_off") or (SUCCESS, 14)
    client.close.side_effect = lambda: events.append("close")

    assert script.main() == 0

    factory.assert_called_once_with(script.CONFIG_PATH)
    assert events == [
        "servo_on",
        ("start_job", "test-job"),
        ("wait_job_end", {}),
        ("sleep", 3),
        "servo_off",
        "close",
    ]
    assert script.time.sleep.call_args_list == [call(3)]
    assert client.mock_calls == [
        call.servo_on(),
        call.start_job("test-job"),
        call.wait_job_end(),
        call.servo_off(),
        call.close(),
    ]
    for api, timestamp in (
        ("servo_on", 11),
        ("start_job", 12),
        ("wait_job_end", 13),
        ("servo_off", 14),
    ):
        assert api in caplog.text
        assert f"timestamp={timestamp}" in caplog.text
    assert repr(wait_status) in caplog.text
    if wait_code == 9:
        assert "正常終了は保証されません" in caplog.text


@pytest.mark.parametrize(("method", "expected_calls", "off_count"), [
    (
        "servo_on",
        [
            call.servo_on(), call.start_job("test-job"), call.wait_job_end(),
            call.servo_off(), call.close(),
        ],
        1,
    ),
    (
        "start_job",
        [
            call.servo_on(), call.start_job("test-job"), call.wait_job_end(),
            call.servo_off(), call.close(),
        ],
        1,
    ),
    (
        "wait_job_end",
        [
            call.servo_on(), call.start_job("test-job"), call.wait_job_end(),
            call.close(),
        ],
        0,
    ),
])
def test_non_success_status_is_logged_and_completion_policy_is_preserved(
    device, method, expected_calls, off_count, caplog
):
    client, _ = device
    getattr(client, method).return_value = (FAILURE, 21)

    assert script.main() == 1

    assert client.mock_calls == expected_calls
    assert client.servo_off.call_count == off_count
    assert repr(FAILURE) in caplog.text
    assert "timestamp=21" in caplog.text
    if method == "wait_job_end":
        assert "設備状態を確認" in caplog.text


@pytest.mark.parametrize("status", [None, object(), SimpleNamespace(code=True), SimpleNamespace(code=1.0)])
def test_invalid_returned_servo_status_is_logged_but_does_not_block_following_apis(device, status):
    client, _ = device
    client.servo_on.return_value = (status, 21)

    assert script.main() == 1
    client.start_job.assert_called_once_with("test-job")
    client.wait_job_end.assert_called_once_with()
    client.servo_off.assert_called_once_with()
    client.close.assert_called_once_with()


@pytest.mark.parametrize(("method", "failure"), [
    ("servo_on", YNXError("transport failure")),
    ("servo_on", YNXClientError("client failure")),
    ("start_job", YNXError("start error", status=FAILURE, timestamp=22)),
    ("start_job", YNXError("transport failure")),
    ("start_job", KeyboardInterrupt()),
    ("wait_job_end", YNXError("wait error", status=FAILURE, timestamp=23)),
    ("wait_job_end", YNXError("transport failure")),
    ("wait_job_end", KeyboardInterrupt()),
])
def test_start_or_wait_exception_does_not_off(device, method, failure, caplog):
    client, _ = device
    getattr(client, method).side_effect = failure

    assert script.main() == 1

    assert client.servo_off.call_count == 0
    client.close.assert_called_once_with()
    if isinstance(failure, YNXError) and failure.status is not None:
        assert repr(FAILURE) in caplog.text
        assert f"timestamp={failure.timestamp}" in caplog.text
    assert "自動servo_offは行いません" in caplog.text


@pytest.mark.parametrize("failure", [KeyboardInterrupt(), OSError("private detail")])
def test_interrupted_post_completion_wait_attempts_off_once(device, failure, caplog):
    client, _ = device
    script.time.sleep.side_effect = failure

    assert script.main() == 1

    assert client.mock_calls == [
        call.servo_on(),
        call.start_job("test-job"),
        call.wait_job_end(),
        call.servo_off(),
        call.close(),
    ]
    assert "servo_offを1回試行" in caplog.text
    assert "private detail" not in caplog.text


def test_wait_status9_still_waits_and_turns_servo_off(device, caplog):
    client, _ = device
    client.wait_job_end.return_value = (NOT_BUSY, 31)

    assert script.main() == 0

    script.time.sleep.assert_called_once_with(3)
    client.servo_off.assert_called_once_with()
    assert repr(NOT_BUSY) in caplog.text
    assert "timestamp=31" in caplog.text
    assert "正常終了は保証されません" in caplog.text


def test_servo_off_failure_status_is_not_retried(device, caplog):
    client, _ = device
    client.servo_off.return_value = (FAILURE, 32)

    assert script.main() == 1

    assert client.servo_off.call_count == 1
    client.close.assert_called_once_with()
    assert repr(FAILURE) in caplog.text
    assert "timestamp=32" in caplog.text
    assert "再試行せず" in caplog.text


@pytest.mark.parametrize("failure", [
    YNXError("off error", status=FAILURE, timestamp=33),
    YNXClientError("client failure"),
    KeyboardInterrupt(),
    OSError("private detail"),
])
def test_servo_off_exception_is_not_retried_and_closes(device, failure, caplog):
    client, _ = device
    client.servo_off.side_effect = failure

    assert script.main() == 1

    assert client.servo_off.call_count == 1
    client.close.assert_called_once_with()
    assert "再試行しません" in caplog.text
    assert "private detail" not in caplog.text
    if isinstance(failure, YNXError):
        assert repr(FAILURE) in caplog.text
        assert "timestamp=33" in caplog.text


@pytest.mark.parametrize("failure", [OSError(), YNXClientError(), KeyboardInterrupt()])
def test_close_failure_returns_nonzero(device, caplog, failure):
    client, _ = device
    client.close.side_effect = failure

    assert script.main() == 1

    client.close.assert_called_once_with()
    assert "接続終了" in caplog.text


@pytest.mark.parametrize("method", ["servo_on", "start_job", "wait_job_end"])
def test_unexpected_error_before_completion_propagates_and_closes(device, method, caplog):
    client, _ = device
    error = RuntimeError("private detail")
    getattr(client, method).side_effect = error

    with pytest.raises(RuntimeError) as raised:
        script.main()

    assert raised.value is error
    client.servo_off.assert_not_called()
    client.close.assert_called_once_with()
    assert "設備状態を確認" in caplog.text


def test_unexpected_sleep_error_propagates_after_off_and_close(device, caplog):
    client, _ = device
    error = RuntimeError("private detail")
    script.time.sleep.side_effect = error

    with pytest.raises(RuntimeError) as raised:
        script.main()

    assert raised.value is error
    client.servo_off.assert_called_once_with()
    client.close.assert_called_once_with()
    assert client.mock_calls[-2:] == [call.servo_off(), call.close()]
    assert "servo_offを1回試行" in caplog.text


def test_unexpected_off_error_propagates_after_close(device, caplog):
    client, _ = device
    error = RuntimeError("private detail")
    client.servo_off.side_effect = error

    with pytest.raises(RuntimeError) as raised:
        script.main()

    assert raised.value is error
    assert client.mock_calls[-2:] == [call.servo_off(), call.close()]
    client.servo_off.assert_called_once_with()
    client.close.assert_called_once_with()
    assert "サーボ状態を確認" in caplog.text


def test_unexpected_close_error_propagates(device):
    client, _ = device
    error = RuntimeError("private detail")
    client.close.side_effect = error

    with pytest.raises(RuntimeError) as raised:
        script.main()

    assert raised.value is error
    client.servo_off.assert_called_once_with()
    client.close.assert_called_once_with()


def test_unexpected_sleep_error_propagates_when_off_fails_expectedly(device):
    client, _ = device
    error = RuntimeError("private detail")
    script.time.sleep.side_effect = error
    client.servo_off.side_effect = OSError()

    with pytest.raises(RuntimeError) as raised:
        script.main()

    assert raised.value is error
    client.servo_off.assert_called_once_with()
    client.close.assert_called_once_with()
