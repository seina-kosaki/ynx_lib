import logging
import sys
import time
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.client.exceptions import (
    YNXClientError,
    YNXTransportError,
    YNXValidationError,
)
from src.client.ynx_client import YNXClient, YNXError
from src.logging_config import setup_logging
from src.test_client._common._client_check import log_response
from src.test_client._common._stream_check import run_stream

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).resolve().parents[3] / "configs" / "ynx.yaml"


def main() -> int:
    """YNXClientのMonitor単発取得とストリームを実機で確認する。

    Returns:
        int: 全操作が成功した場合は0、取得失敗または処理失敗があった場合は1。
    """
    setup_logging()
    logger.warning("実機の位置情報を取得します。設備と周囲の安全を確認してください。")
    client: YNXClient | None = None
    result = 1
    failed = False
    operation = ""

    def log_stream_response(
        response: Any, stream_logger: logging.Logger
    ) -> None:
        nonlocal failed
        status, timestamp = response[:2]
        stream_logger.info("応答型: %s", type(response).__name__)
        log_response(
            stream_logger, operation, status, timestamp,
            **{name: getattr(response, name) for name in response._fields[2:]},
        )
        failed |= status.code != 1

    try:
        client = YNXClient(CONFIG_PATH)
        status, timestamp, position = client.read_pulse()
        log_response(logger, "read_pulse", status, timestamp, position=position)
        failed |= status.code != 1
        operation = "read_pulse_stream"
        started_at = time.monotonic()
        stream = client.read_pulse_stream(timeout=5)
        if not run_stream(stream, logger, started_at=started_at, log_response=log_stream_response):
            raise RuntimeError("ストリーム応答が0件です")

        status, timestamp, position = client.read_axes_pos()
        log_response(logger, "read_axes_pos", status, timestamp, position=position)
        failed |= status.code != 1
        operation = "read_axes_pos_stream"
        started_at = time.monotonic()
        stream = client.read_axes_pos_stream(timeout=5)
        if not run_stream(stream, logger, started_at=started_at, log_response=log_stream_response):
            raise RuntimeError("ストリーム応答が0件です")

        status, timestamp, position, info = client.read_cartesian_pos()
        log_response(logger, "read_cartesian_pos", status, timestamp, position=position, info=info)
        failed |= status.code != 1
        operation = "read_cartesian_pos_stream"
        started_at = time.monotonic()
        stream = client.read_cartesian_pos_stream(timeout=5)
        if not run_stream(stream, logger, started_at=started_at, log_response=log_stream_response):
            raise RuntimeError("ストリーム応答が0件です")

        status, timestamp, position = client.read_feedback_pulse()
        log_response(logger, "read_feedback_pulse", status, timestamp, position=position)
        failed |= status.code != 1
        operation = "read_feedback_pulse_stream"
        started_at = time.monotonic()
        stream = client.read_feedback_pulse_stream(timeout=5)
        if not run_stream(stream, logger, started_at=started_at, log_response=log_stream_response):
            raise RuntimeError("ストリーム応答が0件です")

        status, timestamp, position = client.read_feedback_axes_pos()
        log_response(logger, "read_feedback_axes_pos", status, timestamp, position=position)
        failed |= status.code != 1
        operation = "read_feedback_axes_pos_stream"
        started_at = time.monotonic()
        stream = client.read_feedback_axes_pos_stream(timeout=5)
        if not run_stream(stream, logger, started_at=started_at, log_response=log_stream_response):
            raise RuntimeError("ストリーム応答が0件です")

        status, timestamp, position, info = client.read_feedback_cartesian_pos()
        log_response(
            logger,
            "read_feedback_cartesian_pos",
            status,
            timestamp,
            position=position,
            info=info,
        )
        failed |= status.code != 1

        operation = "read_feedback_cartesian_pos_stream"
        started_at = time.monotonic()
        stream = client.read_feedback_cartesian_pos_stream(timeout=5)
        if not run_stream(
            stream,
            logger,
            started_at=started_at,
            log_response=log_stream_response,
        ):
            raise RuntimeError("フィードバック位置ストリーム応答が0件です")

        status, timestamp, trq = client.read_feedback_torque()
        log_response(logger, "read_feedback_torque", status, timestamp, trq=trq)
        failed |= status.code != 1
        operation = "read_feedback_torque_stream"
        started_at = time.monotonic()
        stream = client.read_feedback_torque_stream(timeout=5)
        if not run_stream(stream, logger, started_at=started_at, log_response=log_stream_response):
            raise RuntimeError("ストリーム応答が0件です")
        result = int(failed)
    except YNXValidationError as exc:
        logger.error("初期化の入力または設定の検証に失敗しました: %s", exc)
    except YNXError as exc:
        logger.error(
            "%sに失敗しました: %s status=%r timestamp=%r",
            "初期化" if client is None else "YNXClient処理",
            exc,
            exc.status,
            exc.timestamp,
        )
    except YNXTransportError as exc:
        logger.error(
            "通信に失敗しました: API=%s status=%s code=%s",
            exc.api_name,
            exc.grpc_status_name,
            exc.grpc_status_code,
        )
    except YNXClientError as exc:
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "YNXClient処理",
            type(exc).__name__,
        )
    except OSError as exc:
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "ファイル操作",
            type(exc).__name__,
        )
    except KeyboardInterrupt:
        logger.error(
            "%sが中断されました。設備の状態を確認してください。",
            "初期化" if client is None else "実機確認",
        )
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "YNXClient処理",
            type(exc).__name__,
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
