from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from src.client.services import realtime_monitor, variable
from src.gen import variable_api_pb2


class Source:
    def __init__(self):
        self.response = variable_api_pb2.GetByteVariableStreamResponse(value=5)
        self.cancel_calls = 0

    def __iter__(self):
        return self

    def __next__(self):
        return self.response

    def cancel(self):
        self.cancel_calls += 1


def make_stream(kind, factory):
    source = Source()
    if kind == "monitor":
        stream = realtime_monitor.RealtimeMonitorStream(source, factory, "GetPulseStream")
    else:
        stream = variable.VariableStream(
            source, "GetByteVariableStream", variable.GetByteVariableStreamResponse, "scalar"
        )
    return stream, source


@pytest.mark.parametrize("kind", ["monitor", "variable"])
def test_cancel_before_commit_discards_response(kind, monkeypatch):
    converting = Event()
    resume = Event()
    original = variable._result

    def monitor_factory(response):
        converting.set()
        assert resume.wait(5)
        return response

    def variable_result(*args):
        converting.set()
        assert resume.wait(5)
        return original(*args)

    monkeypatch.setattr(variable, "_result", variable_result)
    stream, source = make_stream(kind, monitor_factory)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(lambda: list(stream))
        try:
            assert converting.wait(5)
            stream.cancel()
        finally:
            resume.set()
        assert future.result(timeout=5) == []
    assert source.cancel_calls == 1


@pytest.mark.parametrize("kind", ["monitor", "variable"])
def test_commit_before_cancel_delivers_response(kind, monkeypatch):
    committed = Event()
    resume = Event()
    stream, source = make_stream(kind, lambda response: response)
    original_commit = stream._cancellation.try_commit

    def pause_after_commit():
        result = original_commit()
        committed.set()
        assert resume.wait(5)
        return result

    monkeypatch.setattr(stream._cancellation, "try_commit", pause_after_commit)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(lambda: next(iter(stream)))
        try:
            assert committed.wait(5)
            stream.cancel()
        finally:
            resume.set()
        result = future.result(timeout=5)
    assert result.value == 5
    assert source.cancel_calls == 1
