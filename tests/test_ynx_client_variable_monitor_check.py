import logging
from collections.abc import Iterable, Iterator
from typing import NamedTuple
from unittest.mock import Mock, call

import pytest

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.types.common import StatusCode
from src.client.ynx_client import YNXError
from src.test_client.services import monitor_check, variable_check


class Result(NamedTuple):
    status: StatusCode
    timestamp: int | None
    value: object


class WriteResult(NamedTuple):
    status: StatusCode
    timestamp: int | None


class PositionResult(NamedTuple):
    status: StatusCode
    timestamp: int | None
    position: object
    info: object


class PulseResult(NamedTuple):
    status: StatusCode
    timestamp: int | None
    position: object


class TorqueResult(NamedTuple):
    status: StatusCode
    timestamp: int | None
    trq: object


MONITOR_KINDS = (
    "pulse", "axes_pos", "cartesian_pos", "feedback_pulse",
    "feedback_axes_pos", "feedback_cartesian_pos", "feedback_torque",
)

BAD = StatusCode(2, "STATUS_UNKNOWN_ERROR")
SUCCESS = StatusCode(1, "STATUS_SUCCESS")


class Stream:
    def __init__(self, values: Iterable[object]) -> None:
        self.values = values
        self.cancel = Mock()

    def __iter__(self) -> Iterator[object]:
        return iter(self.values)


@pytest.fixture
def device(monkeypatch: pytest.MonkeyPatch, caplog) -> tuple[Mock, Mock]:
    client = Mock()
    values = {"b": 7, "i": -5, "d": 9, "r": 1.5, "s": "test"}
    for kind, value in values.items():
        stream = Stream([Result(BAD, 123, value)])
        getattr(client, f"read_{kind}_value").return_value = Result(BAD, 123, value)
        getattr(client, f"read_{kind}_value_stream").return_value = stream
        getattr(client, f"write_{kind}_value").return_value = WriteResult(BAD, 123)
    for kind in MONITOR_KINDS:
        single = (PositionResult(BAD, 33, [0.0], "info") if "cartesian" in kind
                  else TorqueResult(BAD, 33, [0.0]) if kind == "feedback_torque"
                  else PulseResult(BAD, 33, [0]))
        streamed = (PositionResult(BAD, 33, [0], "info")
                    if kind == "feedback_pulse" else single)
        getattr(client, f"read_{kind}").return_value = single
        getattr(client, f"read_{kind}_stream").return_value = Stream([streamed])
    factory = Mock(return_value=client)
    for module in (variable_check, monitor_check):
        monkeypatch.setattr(module, "YNXClient", factory)
        monkeypatch.setattr(module, "setup_logging", Mock())
    monkeypatch.setattr(variable_check, "NO", 12, raising=False)
    monkeypatch.setattr(variable_check, "B_VALUE", 7, raising=False)
    monkeypatch.setattr(variable_check, "I_VALUE", -5, raising=False)
    monkeypatch.setattr(variable_check, "D_VALUE", 9, raising=False)
    monkeypatch.setattr(variable_check, "R_VALUE", 1.5, raising=False)
    monkeypatch.setattr(variable_check, "S_VALUE", "test", raising=False)
    monkeypatch.setattr(variable_check, "RATE", 20)
    caplog.set_level(logging.INFO)
    return client, factory


def test_scalar_operations_are_explicit_and_sequential(device, caplog):
    client, factory = device
    assert variable_check.main() == 1
    factory.assert_called_once_with(variable_check.CONFIG_PATH)
    expected = []
    values = {"b": 7, "i": -5, "d": 9, "r": 1.5, "s": "test"}
    for kind, value in values.items():
        expected.extend(
            [
                call.__getattr__(f"read_{kind}_value")(12),
                call.__getattr__(f"read_{kind}_value_stream")(
                    12, rate=20, timeout=5
                ),
                call.__getattr__(f"write_{kind}_value")(12, value),
            ]
        )
    assert client.mock_calls == [*expected, call.close()]
    assert "status" in caplog.text and "timestamp" in caplog.text


@pytest.mark.parametrize(("kind", "value"), [("i", True), ("b", -1), ("s", "x" * 49)])
def test_scalar_input_validation_is_delegated_to_public_api(
    device, monkeypatch, kind, value
):
    client, factory = device
    monkeypatch.setattr(variable_check, f"{kind.upper()}_VALUE", value)
    method = getattr(client, f"write_{kind}_value")
    method.side_effect = YNXValidationError("invalid input")

    assert variable_check.main() == 1
    factory.assert_called_once_with(variable_check.CONFIG_PATH)
    method.assert_called_once_with(12, value)
    client.close.assert_called_once_with()


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_real_write_accepts_public_nonfinite_values(device, monkeypatch, value):
    client, factory = device
    client.write_r_value.return_value = WriteResult(BAD, 123)
    monkeypatch.setattr(variable_check, "R_VALUE", value)

    assert variable_check.main() == 1

    factory.assert_called_once_with(variable_check.CONFIG_PATH)
    client.write_r_value.assert_called_once_with(12, value)


def test_monitor_operations_are_sequential(device, caplog):
    client, factory = device
    assert monitor_check.main() == 1
    factory.assert_called_once_with(monitor_check.CONFIG_PATH)
    expected = []
    for kind in MONITOR_KINDS:
        expected.extend([getattr(call, f"read_{kind}")(),
                         getattr(call, f"read_{kind}_stream")(timeout=5)])
        getattr(client, f"read_{kind}_stream").return_value.cancel.assert_called_once()
    assert client.mock_calls == [*expected, call.close()]
    assert all(field in caplog.text for field in ("status", "timestamp", "position", "info", "trq"))


def test_monitor_all_success_returns_zero(device):
    client, _ = device
    for kind in MONITOR_KINDS:
        single = getattr(client, f"read_{kind}")
        single.return_value = single.return_value._replace(status=SUCCESS)
        stream = getattr(client, f"read_{kind}_stream").return_value
        stream.values = [value._replace(status=SUCCESS) for value in stream.values]
    assert monitor_check.main() == 0
    client.close.assert_called_once()


@pytest.mark.parametrize("failure", ["empty", "transport", "interrupt"])
def test_monitor_stream_failure_stops_and_closes(device, failure):
    client, _ = device
    stream = Stream([])
    if failure != "empty":
        def fail():
            if failure == "interrupt":
                raise KeyboardInterrupt()
            raise YNXTransportError(
                "通信失敗", api_name="test", grpc_status_name="UNAVAILABLE",
                grpc_status_code=14, details=None,
            )
            yield
        stream.values = fail()
    client.read_feedback_pulse_stream.return_value = stream
    assert monitor_check.main() == 1
    stream.cancel.assert_called_once()
    client.read_feedback_axes_pos.assert_not_called()
    client.close.assert_called_once()


def test_invalid_stream_rate_is_delegated_to_public_api(device, monkeypatch):
    client, factory = device
    client.read_b_value_stream.side_effect = YNXValidationError("invalid rate")
    monkeypatch.setattr(variable_check, "RATE", 251)

    assert variable_check.main() == 1
    factory.assert_called_once_with(variable_check.CONFIG_PATH)
    client.read_b_value_stream.assert_called_once_with(12, rate=251, timeout=5)
    client.close.assert_called_once_with()


def test_empty_stream_fails_and_closes(device, monkeypatch):
    client, _ = device
    stream = Stream([])
    client.read_b_value_stream.return_value = stream
    assert variable_check.main() == 1
    stream.cancel.assert_called_once()
    client.close.assert_called_once()


def test_stream_transport_failure_cancels_and_closes(device, monkeypatch):
    client, _ = device
    stream = Stream([])

    def fail():
        raise YNXTransportError(
            "通信失敗", api_name="test", grpc_status_name="UNAVAILABLE",
            grpc_status_code=14, details=None,
        )
        yield

    stream.values = fail()
    client.read_i_value_stream.return_value = stream
    assert variable_check.main() == 1
    stream.cancel.assert_called_once()
    client.close.assert_called_once()


def test_close_failure_is_not_reported_as_success(device, monkeypatch):
    client, _ = device
    client.close.side_effect = YNXError("close failed")
    assert variable_check.main() == 1
