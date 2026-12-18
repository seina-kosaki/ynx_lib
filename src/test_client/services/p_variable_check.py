import logging
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.client.exceptions import (
    YNXClientError,
    YNXTransportError,
    YNXValidationError,
)
from src.client.types.common import StatusCode
from src.client.ynx_client import YNXClient, YNXError
from src.logging_config import setup_logging
from src.test_client._common._client_check import is_success, log_response
from src.test_client._common._stream_check import run_stream

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).resolve().parents[3] / "configs" / "ynx.yaml"

# 実行前に各入力へ設備に合う値を設定する。
NO: int = 0
POSITION: list[float] = [0, 0, 0, 0, 0, 0]
RATE: int | float | None = None
PULSE_NO: int = 10
PULSE_POSITION: list[int] = [0, 0, 0, 0, 0, 0]
BASE_NO: int = 11
BASE_POSITION: list[float] = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
ROBOT_NO: int = 12
ROBOT_POSITION: list[float] = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
USER_NO: int = 13
USER_POSITION: list[float] = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
TOOL_NO: int = 13
TOOL_POSITION: list[float] = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def _create_client() -> YNXClient:
    return YNXClient(CONFIG_PATH)


def main() -> int:
    setup_logging()
    logger.warning(
        "位置変数を書き込みます。実行前に設備と周囲の安全を確認してください。"
    )
    client: YNXClient | None = None
    result = 1
    operation: str | None = None
    failed = False

    def log_stream_response(
        response: tuple[StatusCode, int | None, list[int] | list[float] | None, object],
        stream_logger: logging.Logger,
    ) -> None:
        nonlocal failed
        status, timestamp, position, info = response
        log_response(
            stream_logger,
            "read_p_value_stream",
            status,
            timestamp,
            position=position,
            info=info,
        )
        failed |= not is_success(status)

    try:
        client = _create_client()
        status, timestamp, position, info = client.read_p_value(NO)
        log_response(
            logger, "read_p_value", status, timestamp, position=position, info=info
        )
        failed |= not is_success(status)

        started_at = time.monotonic()
        stream = client.read_p_value_stream(NO, rate=RATE, timeout=5)
        if not run_stream(
            stream, logger, started_at=started_at, log_response=log_stream_response
        ):
            raise RuntimeError("ストリーム応答が0件です")

        operation = "write_p_value_pulse"
        status, timestamp = client.write_p_value_pulse(PULSE_NO, PULSE_POSITION)
        log_response(logger, operation, status, timestamp)
        failed |= not is_success(status)
        operation = "write_p_value_base"
        status, timestamp = client.write_p_value_base(BASE_NO, BASE_POSITION)
        log_response(logger, operation, status, timestamp)
        failed |= not is_success(status)
        operation = "write_p_value_robot"
        status, timestamp = client.write_p_value_robot(ROBOT_NO, ROBOT_POSITION)
        log_response(logger, operation, status, timestamp)
        failed |= not is_success(status)
        operation = "write_p_value_user"
        status, timestamp = client.write_p_value_user(USER_NO, USER_POSITION)
        log_response(logger, operation, status, timestamp)
        failed |= not is_success(status)
        operation = "write_p_value_tool"
        status, timestamp = client.write_p_value_tool(TOOL_NO, TOOL_POSITION)
        log_response(logger, operation, status, timestamp)
        failed |= not is_success(status)
        operation = None
        result = int(failed)
    except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001
        name = operation or ("初期化" if client is None else "YNXClient処理")
        if isinstance(exc, YNXError):
            logger.error(
                "%sに失敗しました: %s status=%r timestamp=%r",
                name,
                exc,
                exc.status,
                exc.timestamp,
            )
        elif isinstance(exc, YNXTransportError):
            logger.error(
                "%sの通信に失敗しました: API=%s status=%s code=%s",
                name,
                exc.api_name,
                exc.grpc_status_name,
                exc.grpc_status_code,
            )
        elif isinstance(exc, YNXValidationError):
            logger.error("%sの入力または設定の検証に失敗しました: %s", name, exc)
        elif isinstance(exc, KeyboardInterrupt):
            logger.error("%sが中断されました。設備の状態を確認してください。", name)
        elif isinstance(exc, NameError):
            logger.error(
                "設備入力 %s が未設定です。スクリプト内で設定してください。", exc.name
            )
        else:
            logger.error("%sに失敗しました: %s", name, type(exc).__name__)
        if operation is not None and (
            isinstance(exc, (KeyboardInterrupt, YNXTransportError))
            or isinstance(exc.__cause__, YNXTransportError)
            or not isinstance(exc, (YNXError, YNXValidationError))
        ):
            logger.error(
                "書き込み結果が不明な可能性があります。再試行せず実機を確認してください。"
            )
    finally:
        if client is not None:
            try:
                client.close()
            except YNXError as exc:
                logger.error(
                    "接続終了に失敗しました: %s status=%r timestamp=%r",
                    exc,
                    exc.status,
                    exc.timestamp,
                )
                result = 1
            except (YNXClientError, OSError) as exc:
                logger.error("接続終了に失敗しました: %s", type(exc).__name__)
                result = 1
            except KeyboardInterrupt:
                logger.error("接続終了が中断されました。")
                result = 1
            except Exception as exc:  # noqa: BLE001
                logger.error("接続終了に失敗しました: %s", type(exc).__name__)
                result = 1
    return result


if __name__ == "__main__":
    sys.exit(main())
