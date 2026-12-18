import logging
import time
from collections.abc import Callable, Iterator
from typing import Protocol, TypeVar

from src.client.exceptions import YNXTransportError
from src.client.types.common import StatusCode

_STREAM_LIMIT = 5
_STREAM_TIMEOUT_SECONDS = 5
_DEADLINE_EXCEEDED_CODE = 4
ResponseT = TypeVar("ResponseT")
ResponseT_co = TypeVar("ResponseT_co", covariant=True)


class CancelableIterable(Protocol[ResponseT_co]):
    """cancel可能なストリームの公開操作。"""

    def __iter__(self) -> Iterator[ResponseT_co]:
        """応答の反復子を返す。"""

    def cancel(self) -> None:
        """受信処理を終了する。"""


_ResponseLogger = Callable[[ResponseT, logging.Logger], None]


def is_deadline_exceeded(error: YNXTransportError) -> bool:
    """通信例外がgRPC deadline exceededか判定する。"""
    return (
        error.grpc_status_name == "DEADLINE_EXCEEDED"
        or error.grpc_status_code == _DEADLINE_EXCEEDED_CODE
    )


def log_io_response(
    response: tuple[StatusCode, int | None, list[int]],
    logger: logging.Logger,
) -> None:
    """IOストリーム応答を直接分割して記録する。"""
    status, timestamp, values = response
    logger.info("応答型: %s", type(response).__name__)
    logger.info("status: %r", status)
    logger.info("timestamp: %r", timestamp)
    logger.info("%s: %r", "values", values)


def log_variable_response(
    response: tuple[StatusCode, int | None, int | float | str],
    logger: logging.Logger,
) -> None:
    """変数ストリーム応答を直接分割して記録する。"""
    status, timestamp, value = response
    logger.info("応答型: %s", type(response).__name__)
    logger.info("status: %r", status)
    logger.info("timestamp: %r", timestamp)
    logger.info("%s: %r", "value", value)


def log_position_response(
    response: tuple[StatusCode, int | None, list[int] | list[float] | None, object],
    logger: logging.Logger,
) -> None:
    """位置ストリーム応答を直接分割して記録する。"""
    status, timestamp, position, info = response
    logger.info("応答型: %s", type(response).__name__)
    logger.info("status: %r", status)
    logger.info("timestamp: %r", timestamp)
    logger.info("position: %r", position)
    logger.info("info: %r", info)


def run_stream(
    stream: CancelableIterable[ResponseT],
    logger: logging.Logger,
    *,
    started_at: float,
    log_response: _ResponseLogger[ResponseT],
) -> bool:
    """5件または5秒deadlineまで応答を記録する。"""
    received = 0
    reason = "5件受信"
    try:
        iterator = iter(stream)
        while received < _STREAM_LIMIT:
            if time.monotonic() - started_at >= _STREAM_TIMEOUT_SECONDS:
                reason = "5秒deadline到達"
                break
            try:
                response = next(iterator)
            except StopIteration:
                reason = "サーバー正常終了"
                break
            except YNXTransportError as exc:
                if (
                    not is_deadline_exceeded(exc)
                    or time.monotonic() - started_at
                    < _STREAM_TIMEOUT_SECONDS
                ):
                    raise
                reason = "5秒deadline到達（DEADLINE_EXCEEDED）"
                break
            if time.monotonic() - started_at >= _STREAM_TIMEOUT_SECONDS:
                reason = "5秒deadline到達"
                break
            log_response(response, logger)
            received += 1
        logger.info("ストリーム終了: 受信件数=%d、理由=%s", received, reason)
    finally:
        stream.cancel()

    if received == 0:
        logger.error("ストリーム応答が0件のため確認できませんでした。")
        return False
    return True
