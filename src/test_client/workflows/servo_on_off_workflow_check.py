import logging
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.client.exceptions import YNXClientError, YNXTransportError
from src.client.types.common import StatusCode
from src.client.ynx_client import YNXClient, YNXError
from src.logging_config import setup_logging
from src.test_client._common._client_check import is_success

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).resolve().parents[3] / "configs" / "ynx.yaml"


def _create_client() -> YNXClient:
    return YNXClient(CONFIG_PATH)


def _log_operation(
    operation: str,
    status: StatusCode,
    timestamp: int | None,
) -> bool:
    logger.info("%s: status=%r timestamp=%r", operation, status, timestamp)
    successful = is_success(status)
    if not successful:
        logger.error("%sが成功しませんでした。設備状態を確認してください。", operation)
    return successful


def _log_failure(operation: str, exc: BaseException) -> None:
    if isinstance(exc, YNXError):
        logger.error(
            "%s失敗: %s status=%r timestamp=%r",
            operation,
            exc,
            exc.status,
            exc.timestamp,
        )
    elif isinstance(exc, KeyboardInterrupt):
        logger.error("%sが中断されました。", operation)
    else:
        logger.error("%s失敗: %s", operation, type(exc).__name__)


def wait_after_servo_on() -> bool:
    try:
        time.sleep(3)
    except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001
        _log_failure("待機", exc)
        logger.error("サーボOFFを試行します。")
        return False
    return True


def _log_safety_warning() -> None:
    logger.warning(
        "サーボONを要求します。実行前に設備と周辺の安全を確認してください。"
        "事前チェックはインターロックではありません。"
    )


def main() -> int:
    setup_logging()
    _log_safety_warning()
    client: YNXClient | None = None
    result = 1
    servo_on_returned = False
    try:
        client = _create_client()
        status, timestamp = client.servo_on()
        servo_on_returned = True
        result = 0
        if not _log_operation("servo_on", status, timestamp):
            logger.error("servo_onが成功しませんでした。結果を確認してください。")
            result = 1
        if not wait_after_servo_on():
            result = 1
    except YNXError as exc:
        logger.error(
            "%sに失敗しました: %s status=%r timestamp=%r",
            "初期化" if client is None else "YNXClient処理",
            exc,
            exc.status,
            exc.timestamp,
        )
        if client is not None:
            logger.error("自動OFFは行いません。サーボ状態を確認してください。")
    except YNXTransportError as exc:
        logger.error(
            "通信に失敗しました: API=%s status=%s code=%s",
            exc.api_name,
            exc.grpc_status_name,
            exc.grpc_status_code,
        )
        if client is not None:
            logger.error("自動OFFは行いません。サーボ状態を確認してください。")
    except YNXClientError as exc:
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "YNXClient処理",
            type(exc).__name__,
        )
        if client is not None:
            logger.error("自動OFFは行いません。サーボ状態を確認してください。")
    except OSError as exc:
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "ファイル操作",
            type(exc).__name__,
        )
        if client is not None:
            logger.error("自動OFFは行いません。サーボ状態を確認してください。")
    except KeyboardInterrupt:
        logger.error(
            "%sが中断されました。サーボ状態を確認してください。",
            "初期化" if client is None else "YNXClient処理",
        )
        result = 1
    except Exception as exc:  # noqa: BLE001
        _log_failure("YNXClient処理", exc)
        logger.error("自動OFFは行いません。サーボ状態を確認してください。")
        result = 1
    finally:
        if client is not None and servo_on_returned:
            try:
                status, timestamp = client.servo_off()
                if not _log_operation("servo_off", status, timestamp):
                    logger.error(
                        "servo_offが成功しませんでした。再試行しません。"
                        "サーボ状態を確認してください。"
                    )
                    result = 1
            except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001
                _log_failure("サーボOFF", exc)
                logger.error("再試行しません。サーボ状態を確認してください。")
                result = 1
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
