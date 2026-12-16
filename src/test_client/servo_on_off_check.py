import logging
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.client.ynx_client import YNXClient, YNXError
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs" / "ynx.yaml"


def main():
    setup_logging()
    logger.warning(
        "サーボONを要求します。実行前に設備と周辺の安全を確認してください。"
        "事前チェックはインターロックではありません。"
    )
    client = None
    operation = "初期化"
    result = 1
    try:
        client = YNXClient(CONFIG_PATH)

        operation = "サーボON"
        status, timestamp = client.servo_on()
        result = 0
        try:
            logger.info("servo_on: status=%r timestamp=%r", status, timestamp)
            time.sleep(3)
        except YNXError as exc:
            logger.error("待機失敗: %s status=%r timestamp=%r",
                         exc, exc.status, exc.timestamp)
            logger.error("サーボOFFを試行します。")
            result = 1
        except KeyboardInterrupt:
            logger.error("待機が中断されました。サーボOFFを試行します。")
            result = 1
        except Exception as exc:
            logger.error("待機失敗: %s。サーボOFFを試行します。",
                         type(exc).__name__)
            result = 1
        finally:
            operation = "サーボOFF"
            status, timestamp = client.servo_off()
            logger.info("servo_off: status=%r timestamp=%r", status, timestamp)
    except (Exception, KeyboardInterrupt) as exc:
        if isinstance(exc, YNXError):
            logger.error("%s失敗: %s status=%r timestamp=%r",
                         operation, exc, exc.status, exc.timestamp)
        elif isinstance(exc, KeyboardInterrupt):
            logger.error("%sが中断されました。", operation)
        else:
            logger.error("%s失敗: %s", operation, type(exc).__name__)
        if operation == "サーボON":
            logger.error("自動OFFは行いません。サーボ状態を確認してください。")
        elif operation == "サーボOFF":
            logger.error("再試行しません。サーボ状態を確認してください。")
        result = 1
    finally:
        if client is not None:
            try:
                client.close()
            except YNXError as exc:
                logger.error("接続終了失敗: %s status=%r timestamp=%r",
                             exc, exc.status, exc.timestamp)
                result = 1
            except KeyboardInterrupt:
                logger.error("接続終了が中断されました。")
                result = 1
            except Exception as exc:
                logger.error("接続終了失敗: %s", type(exc).__name__)
                result = 1
    return result


if __name__ == "__main__":
    sys.exit(main())
