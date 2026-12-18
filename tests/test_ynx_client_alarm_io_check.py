import logging
from collections import namedtuple
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from src.client import ynx_client
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.alarm_control import (
    ClearAlarmErrorResponse,
    GetAlarmErrorResponse,
)
from src.client.services.io import (
    GetIOStatusResponse,
    GetIOStatusStreamResponse,
    SetIOStatusResponse,
)
from src.client.types.common import StatusCode
from src.test_client._common import _stream_check
from src.test_client._common._stream_check import log_io_response
from src.test_client._common._stream_check import (
    run_stream as _run_stream,
)
from src.test_client.services import alarm_check, io_check

SUCCESS = StatusCode(1, "STATUS_SUCCESS")
FAILURE = StatusCode(2, "STATUS_UNKNOWN_ERROR")


def run_stream(stream, logger, *, started_at):
    return _run_stream(
        stream, logger, started_at=started_at, log_response=log_io_response
    )


@pytest.fixture
def alarm_device(monkeypatch, caplog):
    client = Mock()
    client.read_alarm_error.return_value = GetAlarmErrorResponse(
        FAILURE, 10, ["error"], ["alarm"]
    )
    client.clear_alarm_error.return_value = ClearAlarmErrorResponse(FAILURE, 11)
    factory = Mock(return_value=client)
    monkeypatch.setattr(alarm_check, "YNXClient", factory)
    monkeypatch.setattr(alarm_check, "setup_logging", Mock())
    caplog.set_level(logging.INFO)
    return client, factory


@pytest.fixture
def io_device(monkeypatch, caplog):
    client = Mock()
    client.read_io_value.return_value = GetIOStatusResponse(FAILURE, 20, [1])
    client.read_io_value_stream.return_value = _FakeStream(
        [GetIOStatusStreamResponse(FAILURE, 21, [1])]
    )
    client.write_io_value.return_value = SetIOStatusResponse(FAILURE, 22, 1)
    factory = Mock(return_value=client)
    monkeypatch.setattr(io_check, "YNXClient", factory)
    monkeypatch.setattr(io_check, "setup_logging", Mock())
    monkeypatch.setattr(io_check, "ADDRESSES", 10010, raising=False)
    monkeypatch.setattr(io_check, "ADDRESS", 10010, raising=False)
    monkeypatch.setattr(io_check, "VALUE", 1, raising=False)
    monkeypatch.setattr(io_check, "RATE", 20)
    caplog.set_level(logging.INFO)
    return client, factory


def test_alarm_calls_read_then_clear_and_displays_all_fields(alarm_device, caplog):
    client, factory = alarm_device

    assert alarm_check.main() == 1

    factory.assert_called_once_with(alarm_check.CONFIG_PATH)
    assert client.mock_calls == [
        call.read_alarm_error(),
        call.clear_alarm_error(),
        call.close(),
    ]
    client.close.assert_called_once_with()
    for field in ("status", "timestamp", "errors", "alarms"):
        assert f"{field}:" in caplog.text
    assert repr(FAILURE) in caplog.text


def test_unknown_alarm_exception_is_reported_after_close(alarm_device, caplog):
    client, _ = alarm_device
    client.read_alarm_error.side_effect = RuntimeError("unexpected")

    assert alarm_check.main() == 1

    client.close.assert_called_once_with()
    assert "RuntimeError" in caplog.text


@pytest.mark.parametrize(
    "addresses,method_args",
    [
        (10010, (10010,)),
        ([10, 15127], ([10, 15127],)),
    ],
)
def test_io_get_supports_single_and_multiple_addresses(
    io_device, monkeypatch, caplog, addresses, method_args
):
    client, factory = io_device
    client.read_io_value.return_value = GetIOStatusResponse(FAILURE, 20, [1, 0])
    monkeypatch.setattr(io_check, "ADDRESSES", addresses)

    assert io_check.main() == 1

    factory.assert_called_once_with(io_check.CONFIG_PATH)
    client.read_io_value.assert_called_once_with(*method_args)
    client.close.assert_called_once_with()
    assert "status:" in caplog.text and "timestamp:" in caplog.text
    assert "values:" in caplog.text and repr(FAILURE) in caplog.text


@pytest.mark.parametrize(
    "address,value",
    [
        (10010, 0),
        (15127, 1),
    ],
)
def test_io_write_passes_configured_address_and_value(
    io_device, monkeypatch, caplog, address, value
):
    client, _ = io_device
    client.write_io_value.return_value = SetIOStatusResponse(FAILURE, 21, 2)
    monkeypatch.setattr(io_check, "ADDRESS", address)
    monkeypatch.setattr(io_check, "VALUE", value)

    assert io_check.main() == 1

    client.write_io_value.assert_called_once_with(address, value)
    client.close.assert_called_once_with()
    assert "set_num:" in caplog.text and repr(FAILURE) in caplog.text


def test_io_calls_get_stream_and_write_after_failure_status(io_device, caplog):
    client, _ = io_device
    stream = client.read_io_value_stream.return_value

    assert io_check.main() == 1

    assert client.mock_calls == [
        call.read_io_value(10010),
        call.read_io_value_stream(10010, rate=20, timeout=5),
        call.write_io_value(10010, 1),
        call.close(),
    ]
    stream.cancel.assert_called_once_with()
    assert caplog.text.count(repr(FAILURE)) >= 3


def test_io_stream_uses_explicit_rate_and_five_second_timeout(
    io_device, monkeypatch, caplog
):
    client, _ = io_device
    response = GetIOStatusStreamResponse(FAILURE, 30, [1])
    stream = _FakeStream([response])
    events = []

    def clock():
        events.append("clock")
        return 100

    def create_stream(*args, **kwargs):
        events.append(("create_stream", args, kwargs))
        return stream

    monkeypatch.setattr(io_check.time, "monotonic", clock)
    client.read_io_value_stream.side_effect = create_stream
    monkeypatch.setattr(io_check, "ADDRESSES", [10010])
    monkeypatch.setattr(io_check, "RATE", 12.5)

    assert io_check.main() == 1

    client.read_io_value_stream.assert_called_once_with(
        [10010], rate=12.5, timeout=5
    )
    stream.cancel.assert_called_once_with()
    client.close.assert_called_once_with()
    assert repr(FAILURE) in caplog.text and "values:" in caplog.text
    assert events[0] == "clock"
    assert events[1][0] == "create_stream"


def test_io_stream_uses_yaml_rate_when_not_explicit(io_device, monkeypatch):
    client, _ = io_device
    stream = _FakeStream([])
    client.read_io_value_stream.return_value = stream
    monkeypatch.setattr(io_check, "ADDRESSES", 10010)
    monkeypatch.setattr(io_check, "RATE", None)

    assert io_check.main() == 1

    client.read_io_value_stream.assert_called_once_with(
        10010, rate=None, timeout=5
    )
    stream.cancel.assert_called_once_with()


@pytest.mark.parametrize(("override", "expected"), [(None, 37), (12.5, 12.5)])
def test_io_stream_middle_layer_resolves_yaml_rate(
    io_device, monkeypatch, tmp_path, override, expected
):
    path = tmp_path / "ynx.yaml"
    path.write_text(
        "rpc_timeout_seconds: 5\nservo:\n  remote_poll_interval_seconds: 1\n"
        "io:\n  stream_rate_hz: 37\n", encoding="utf-8"
    )
    stream = _FakeStream([GetIOStatusStreamResponse(SUCCESS, 30, [1])])
    services = ("alarms", "io", "jobs", "mode", "monitor", "motion", "servo",
                "increment", "target", "variables", "system")
    low = SimpleNamespace(**{name: Mock() for name in services}, close=Mock())
    low.io.get_io_status.return_value = GetIOStatusResponse(SUCCESS, 29, [1])
    low.io.get_io_status_stream.return_value = stream
    low.io.set_io_status.return_value = SetIOStatusResponse(SUCCESS, 31, 1)

    monkeypatch.setattr(ynx_client, "RCSClient", Mock(return_value=low))
    monkeypatch.setattr(io_check, "YNXClient", ynx_client.YNXClient)
    monkeypatch.setattr(io_check, "CONFIG_PATH", path)
    monkeypatch.setattr(io_check, "ADDRESSES", 10010)
    monkeypatch.setattr(io_check, "RATE", override)
    assert io_check.main() == 0
    low.io.get_io_status_stream.assert_called_once_with([10010], expected, timeout=5)
    stream.cancel.assert_called_once_with()
    low.close.assert_called_once_with()


@pytest.mark.parametrize(
    "api,attributes",
    [
        ("read_io_value", {"ADDRESSES": [9999]}),
        ("read_io_value_stream", {"RATE": 250.1}),
        ("write_io_value", {"ADDRESS": 9999, "VALUE": 1}),
    ],
)
def test_io_input_validation_is_delegated_to_public_api(
    io_device, monkeypatch, api, attributes
):
    client, factory = io_device
    for name, value in attributes.items():
        monkeypatch.setattr(io_check, name, value)
    getattr(client, api).side_effect = YNXValidationError("invalid input")

    assert io_check.main() == 1

    factory.assert_called_once_with(io_check.CONFIG_PATH)
    getattr(client, api).assert_called_once()
    client.close.assert_called_once_with()


def test_io_transport_failure_is_not_reported_as_success(io_device, monkeypatch, caplog):
    client, _ = io_device
    client.read_io_value.side_effect = YNXTransportError(
        "transport", api_name="IO.Get", grpc_status_name="UNAVAILABLE",
        grpc_status_code=14, details=None,
    )
    monkeypatch.setattr(io_check, "ADDRESSES", 10)
    assert io_check.main() == 1
    client.close.assert_called_once_with()
    assert "UNAVAILABLE" in caplog.text


def test_unknown_io_exception_is_reported_after_close(io_device, monkeypatch, caplog):
    client, _ = io_device
    client.read_io_value.side_effect = RuntimeError("unexpected")
    monkeypatch.setattr(io_check, "ADDRESSES", 10)

    assert io_check.main() == 1

    client.close.assert_called_once_with()
    assert "RuntimeError" in caplog.text


class _FakeStream:
    def __init__(self, values):
        self._values = iter(values)
        self.cancel = Mock()

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._values)


def _transport_error(name=None, code=None):
    return YNXTransportError(
        "transport",
        api_name="IO.GetIOStatusStream",
        grpc_status_name=name,
        grpc_status_code=code,
        details=None,
    )


def test_stream_stops_at_five_logs_each_response_and_cancels(caplog):
    response_type = namedtuple("Response", "status timestamp values")
    stream = _FakeStream(
        [response_type(SUCCESS, index, [index]) for index in range(8)]
    )
    logger = Mock()

    assert run_stream(stream, logger, started_at=_stream_check.time.monotonic()) is True

    assert stream.cancel.call_count == 1
    assert sum("status:" in str(call.args[0]) for call in logger.info.call_args_list) == 5
    assert sum("timestamp:" in str(call.args[0]) for call in logger.info.call_args_list) == 5
    assert sum(
        len(call.args) > 1 and call.args[1] == "values"
        for call in logger.info.call_args_list
    ) == 5
    assert any("5件受信" in str(call.args) for call in logger.info.call_args_list)


def test_stream_zero_normal_termination_returns_false_and_cancels(caplog):
    stream = _FakeStream([])
    logger = Mock()
    assert run_stream(stream, logger, started_at=_stream_check.time.monotonic()) is False
    stream.cancel.assert_called_once_with()
    logger.error.assert_called_once()


@pytest.mark.parametrize(
    "error",
    [_transport_error("DEADLINE_EXCEEDED", 4), _transport_error(None, 4)],
)
def test_stream_deadline_after_five_seconds_is_normal_stop(
    monkeypatch, error
):
    class RaisingStream(_FakeStream):
        def __next__(self):
            raise error

    stream = RaisingStream([])
    logger = Mock()
    monkeypatch.setattr(_stream_check.time, "monotonic", Mock(side_effect=[0, 5]))
    assert run_stream(stream, logger, started_at=0) is False
    stream.cancel.assert_called_once_with()
    assert any(
        "deadline" in str(call.args).lower()
        for call in logger.info.call_args_list
    )


def test_stream_early_deadline_propagates_and_cancels(monkeypatch):
    error = _transport_error("DEADLINE_EXCEEDED", 4)

    class RaisingStream(_FakeStream):
        def __next__(self):
            raise error

    stream = RaisingStream([])
    monkeypatch.setattr(_stream_check.time, "monotonic", Mock(return_value=4.99))
    with pytest.raises(YNXTransportError) as caught:
        run_stream(stream, Mock(), started_at=0)
    assert caught.value is error
    stream.cancel.assert_called_once_with()


def test_stream_deadline_after_data_returns_true_and_cancels(monkeypatch):
    response_type = namedtuple("Response", "status timestamp values")

    class OneThenDeadline(_FakeStream):
        def __next__(self):
            if not hasattr(self, "_sent"):
                self._sent = True
                return response_type(SUCCESS, 1, [1])
            raise _transport_error("DEADLINE_EXCEEDED", 4)

    stream = OneThenDeadline([])
    monkeypatch.setattr(_stream_check.time, "monotonic", Mock(side_effect=[0, 0, 0, 5]))
    assert run_stream(stream, Mock(), started_at=0) is True
    stream.cancel.assert_called_once_with()


def test_stream_other_transport_error_propagates_and_cancels():
    error = _transport_error("UNAVAILABLE", 14)

    class RaisingStream(_FakeStream):
        def __next__(self):
            raise error

    stream = RaisingStream([])
    with pytest.raises(YNXTransportError) as caught:
        run_stream(stream, Mock(), started_at=_stream_check.time.monotonic())
    assert caught.value is error
    stream.cancel.assert_called_once_with()


def test_stream_unexpected_exception_and_keyboard_interrupt_cancel():
    for failure in (RuntimeError("failure"), KeyboardInterrupt()):
        class RaisingStream(_FakeStream):
            def __next__(self, *, error=failure):
                raise error

        stream = RaisingStream([])
        with pytest.raises(type(failure)):
            run_stream(stream, Mock(), started_at=_stream_check.time.monotonic())
        stream.cancel.assert_called_once_with()


def test_stream_stops_at_five_seconds_before_next_response(monkeypatch):
    response_type = namedtuple("Response", "status timestamp values")

    class CountingStream(_FakeStream):
        def __next__(self):
            self.next_call_count += 1
            return super().__next__()

    stream = CountingStream([response_type(SUCCESS, 1, [1])] * 5)
    stream.next_call_count = 0
    clock = Mock(side_effect=[0, 0, 5])
    monkeypatch.setattr(_stream_check.time, "monotonic", clock)
    assert run_stream(stream, Mock(), started_at=0) is True
    assert stream.next_call_count == 1
    stream.cancel.assert_called_once_with()


def test_stream_does_not_count_response_after_five_seconds(monkeypatch):
    response_type = namedtuple("Response", "status timestamp values")
    stream = _FakeStream([response_type(SUCCESS, 1, [1])])
    monkeypatch.setattr(_stream_check.time, "monotonic", Mock(side_effect=[0, 5]))
    assert run_stream(stream, Mock(), started_at=0) is False
    stream.cancel.assert_called_once_with()
