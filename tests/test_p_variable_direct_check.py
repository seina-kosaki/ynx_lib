import logging
from unittest.mock import Mock

import pytest

from src.client.types.common import StatusCode
from src.test_client.services import p_variable_check as check

OK = StatusCode(1, "SUCCESS")
FAIL = StatusCode(2, "FAIL")


class Stream:
    def __init__(self, status=OK):
        self.status = status
        self.cancelled = False

    def __iter__(self):
        yield self.status, 20, [1.0], None

    def cancel(self):
        self.cancelled = True


@pytest.fixture
def device(monkeypatch):
    values = {
        "NO": 1, "POSITION": [1.0], "PULSE_NO": 2, "PULSE_POSITION": [2],
        "BASE_NO": 3, "BASE_POSITION": [3.0], "ROBOT_NO": 4,
        "ROBOT_POSITION": [4.0], "TOOL_NO": 5, "TOOL_POSITION": [5.0],
    }
    for key, value in values.items():
        monkeypatch.setattr(check, key, value, raising=False)
    client = Mock()
    stream = Stream()
    client.read_p_value.return_value = (OK, 10, [0.0], None)
    client.read_p_value_stream.return_value = stream
    for name in ("pulse", "base", "robot", "user", "tool"):
        getattr(client, f"write_p_value_{name}").return_value = (OK, 30)
    monkeypatch.setattr(check, "_create_client", lambda: client)
    monkeypatch.setattr(check, "setup_logging", lambda: None)
    return client, stream, values


def test_direct_sequence_and_failure_status_continue(device, caplog):
    client, stream, values = device
    client.write_p_value_base.return_value = (FAIL, 31)
    with caplog.at_level(logging.INFO):
        assert check.main() == 1
    assert client.method_calls == [
        (("read_p_value", (values["NO"],), {})),
        (("read_p_value_stream", (values["NO"],), {"rate": None, "timeout": 5})),
        (("write_p_value_pulse", (values["PULSE_NO"], values["PULSE_POSITION"]), {})),
        (("write_p_value_base", (values["BASE_NO"], values["BASE_POSITION"]), {})),
        (("write_p_value_robot", (values["ROBOT_NO"], values["ROBOT_POSITION"]), {})),
        (("write_p_value_user", (values["NO"], values["POSITION"]), {})),
        (("write_p_value_tool", (values["TOOL_NO"], values["TOOL_POSITION"]), {})),
        (("close", (), {})),
    ]
    assert stream.cancelled
    assert "write_p_value_base" in caplog.text
    assert "FAIL" in caplog.text
    assert "timestamp" in caplog.text
    assert "position" in caplog.text


@pytest.mark.parametrize("error", [RuntimeError(), KeyboardInterrupt()])
def test_exception_stops_writes_and_closes(device, error):
    client, stream, _ = device
    client.write_p_value_base.side_effect = error
    assert check.main() == 1
    client.write_p_value_robot.assert_not_called()
    client.close.assert_called_once()
    assert stream.cancelled


@pytest.mark.parametrize(
    "name,method,previous",
    [
        ("PULSE_NO", "pulse", None),
        ("PULSE_POSITION", "pulse", None),
        ("BASE_NO", "base", "pulse"),
        ("BASE_POSITION", "base", "pulse"),
        ("ROBOT_NO", "robot", "base"),
        ("ROBOT_POSITION", "robot", "base"),
        ("POSITION", "user", "robot"),
        ("TOOL_NO", "tool", "user"),
        ("TOOL_POSITION", "tool", "user"),
    ],
)
def test_missing_later_input_stops_at_its_use(device, monkeypatch, caplog, name, method, previous):
    client, _, _ = device
    monkeypatch.delattr(check, name)
    assert check.main() == 1
    if previous:
        getattr(client, f"write_p_value_{previous}").assert_called_once()
    getattr(client, f"write_p_value_{method}").assert_not_called()
    client.close.assert_called_once()
    assert f"設備入力 {name} が未設定" in caplog.text


def test_unset_first_input_closes_client(monkeypatch, caplog):
    client = Mock()
    factory = Mock(return_value=client)
    monkeypatch.delattr(check, "NO", raising=False)
    monkeypatch.setattr(check, "_create_client", factory)
    monkeypatch.setattr(check, "setup_logging", lambda: None)

    assert check.main() == 1

    factory.assert_called_once()
    client.read_p_value.assert_not_called()
    client.close.assert_called_once()
    assert "設備入力 NO が未設定" in caplog.text


def test_failed_stream_status_continues_writes(device):
    client, stream, _ = device
    stream.status = FAIL
    assert check.main() == 1
    client.write_p_value_tool.assert_called_once()
    assert stream.cancelled
