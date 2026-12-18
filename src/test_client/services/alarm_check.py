import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.client.exceptions import YNXClientError, YNXTransportError, YNXValidationError
from src.client.ynx_client import YNXClient, YNXError
from src.logging_config import setup_logging
from src.test_client._common._client_check import log_response

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).resolve().parents[3] / "configs" / "ynx.yaml"


def main() -> int:
    setup_logging()
    logger.warning("アラームをクリアします。実行前に設備と周囲の安全を確認してください。")
    client: YNXClient | None = None
    result = 1
    failed = False
    try:
        client = YNXClient(CONFIG_PATH)
        status, timestamp, errors, alarms = client.read_alarm_error()
        log_response(
            logger,
            "read_alarm_error",
            status,
            timestamp,
            errors=errors,
            alarms=alarms,
        )
        failed |= status.code != 1

        status, timestamp = client.clear_alarm_error()
        log_response(logger, "clear_alarm_error", status, timestamp)
        failed |= status.code != 1
        result = int(failed)
    except YNXValidationError as exc:
        logger.error("初期化またはAPI入力の検証に失敗しました: %s", exc)
    except YNXError as exc:
        logger.error(
            "YNXClient処理に失敗しました: %s status=%r timestamp=%r",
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
        logger.error("YNXClient処理に失敗しました: %s", type(exc).__name__)
    except OSError as exc:
        logger.error("ファイル操作に失敗しました: %s", type(exc).__name__)
    except KeyboardInterrupt:
        logger.error("実機確認が中断されました。設備の状態を確認してください。")
    except Exception as exc:  # noqa: BLE001
        logger.error("処理に失敗しました: %s", type(exc).__name__)
    finally:
        if client is not None:
            try:
                client.close()
            except KeyboardInterrupt:
                logger.error("接続終了が中断されました。")
                result = 1
            except Exception as exc:  # noqa: BLE001
                logger.error("接続終了に失敗しました: %s", type(exc).__name__)
                result = 1
    return result


if __name__ == "__main__":
    sys.exit(main())
