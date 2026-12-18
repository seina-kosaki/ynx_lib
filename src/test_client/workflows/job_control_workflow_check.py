import logging
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.client.exceptions import YNXClientError, YNXValidationError
from src.client.types.common import StatusCode
from src.client.ynx_client import YNXClient, YNXError
from src.logging_config import setup_logging
from src.test_client._common._client_check import is_success

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).resolve().parents[3] / "configs" / "ynx.yaml"

# 実機で確認するジョブ名を設定する。
JOB_NAME: str = "JOB1"


def _create_client() -> YNXClient:
    return YNXClient(CONFIG_PATH)


def _log_failure(operation: str, exc: BaseException) -> None:
    if isinstance(exc, YNXError) and exc.status is not None:
        logger.error(
            "%s失敗: %s status=%r timestamp=%r",
            operation,
            type(exc).__name__,
            exc.status,
            exc.timestamp,
        )
    elif isinstance(exc, KeyboardInterrupt):
        logger.error("%sが中断されました。", operation)
    else:
        logger.error("%s失敗: %s", operation, type(exc).__name__)


def _log_operation(
    operation: str,
    status: StatusCode,
    timestamp: int | None,
) -> bool:
    logger.info("%s: status=%r timestamp=%r", operation, status, timestamp)
    successful = is_success(status)
    if not successful:
        logger.error(
            "%sが成功しませんでした。statusと設備状態を確認してください。", operation
        )
    return successful


def _log_safety_warning() -> None:
    logger.warning(
        "実行前にジョブ、タスク、実行中ジョブおよび設備周囲の安全を確認してください。"
        "事前確認はインターロックではないことに注意してください。"
    )


def main() -> int:
    setup_logging()
    _log_safety_warning()
    try:
        job_name = JOB_NAME
    except NameError as exc:
        logger.error(
            "設備入力 %s が未設定です。スクリプト内で設定してください。",
            exc.name,
        )
        return 1

    client: YNXClient | None = None
    result = 1
    pending_error: BaseException | None = None
    job_completed = False
    try:
        client = _create_client()
        result = 0
        status, timestamp = client.servo_on()
        if not _log_operation("servo_on", status, timestamp):
            result = 1

        status, timestamp = client.start_job(job_name)
        if not _log_operation("start_job", status, timestamp):
            result = 1

        status, timestamp = client.wait_job_end()
        logger.info("wait_job_end: status=%r timestamp=%r", status, timestamp)
        code = status.code
        if type(code) is int and code in (1, 9):
            job_completed = True
            if code == 9:
                logger.warning(
                    "wait_job_endのstatus code 9を受信しました。"
                    "ジョブの正常終了は保証されません。設備状態を確認してください。"
                )
            try:
                time.sleep(3)
                result = 0 if result == 0 else 1
            except (YNXError, YNXClientError, OSError, KeyboardInterrupt) as exc:
                _log_failure("完了応答後の3秒待機", exc)
                logger.warning(
                    "完了応答後の処理に失敗しました。servo_offを1回試行します。"
                )
                result = 1
            except Exception as exc:  # noqa: BLE001
                _log_failure("完了応答後の3秒待機", exc)
                logger.warning(
                    "完了応答後の処理に失敗しました。servo_offを1回試行します。"
                )
                pending_error = exc
                result = 1
        else:
            logger.error(
                "wait_job_endで完了を確認できませんでした。"
                "自動servo_offは行わず、設備状態を確認してください。"
            )
            result = 1
    except YNXValidationError as exc:
        if client is None:
            logger.error("初期化の入力または設定の検証に失敗しました: %s", exc)
        else:
            _log_failure("YNXClient処理", exc)
            logger.warning(
                "ジョブ完了は未確認のため、自動servo_offは行いません。"
                "設備状態を確認してください。"
            )
        result = 1
    except YNXError as exc:
        logger.error(
            "%sに失敗しました: %s status=%r timestamp=%r",
            "初期化" if client is None else "YNXClient処理",
            exc,
            exc.status,
            exc.timestamp,
        )
        if client is not None and not job_completed:
            logger.warning(
                "ジョブ完了は未確認のため、自動servo_offは行いません。"
                "設備状態を確認してください。"
            )
        result = 1
    except YNXClientError as exc:
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "YNXClient処理",
            type(exc).__name__,
        )
        if client is not None and not job_completed:
            logger.warning(
                "ジョブ完了は未確認のため、自動servo_offは行いません。"
                "設備状態を確認してください。"
            )
        result = 1
    except OSError as exc:
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "ファイル操作",
            type(exc).__name__,
        )
        if client is not None and not job_completed:
            logger.warning(
                "ジョブ完了は未確認のため、自動servo_offは行いません。"
                "設備状態を確認してください。"
            )
        result = 1
    except KeyboardInterrupt:
        logger.error("ジョブ確認が中断されました。設備の状態を確認してください。")
        if client is not None and not job_completed:
            logger.warning(
                "ジョブ完了は未確認のため、自動servo_offは行いません。"
                "設備状態を確認してください。"
            )
        result = 1
    except Exception as exc:  # noqa: BLE001
        _log_failure("YNXClient処理", exc)
        if client is not None and not job_completed:
            logger.warning(
                "ジョブ完了は未確認のため、自動servo_offは行いません。"
                "設備状態を確認してください。"
            )
        pending_error = exc
        result = 1
    finally:
        if client is not None and job_completed:
            try:
                status, timestamp = client.servo_off()
                if not _log_operation("servo_off", status, timestamp):
                    logger.error(
                        "servo_offが成功しませんでした。"
                        "再試行せず、サーボ状態を確認してください。"
                    )
                    result = 1
            except (YNXError, YNXClientError, OSError, KeyboardInterrupt) as exc:
                _log_failure("servo_off", exc)
                logger.error(
                    "servo_offは再試行しません。サーボ状態を確認してください。"
                )
                result = 1
            except Exception as exc:  # noqa: BLE001
                _log_failure("servo_off", exc)
                logger.error(
                    "servo_offは再試行しません。サーボ状態を確認してください。"
                )
                if pending_error is None:
                    pending_error = exc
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
            except Exception as exc:
                logger.error("接続終了に失敗しました: %s", type(exc).__name__)
                result = 1
                raise
        if pending_error is not None:
            raise pending_error
    return result


if __name__ == "__main__":
    sys.exit(main())
