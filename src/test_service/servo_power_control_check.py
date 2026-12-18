import logging
import re
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.rcs_client import RCSClient
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
TIMEOUT = 5


def main() -> int:
    """事前確認後にサーボONとOFFを実行する。

    Returns:
        int: 成功時は0、中断または失敗時は1。
    """
    setup_logging()
    logger.warning(
        "サーボONを要求します。実行前に設備と周辺の安全を確認してください。"
        "事前チェックは状態取得後の変化を防ぐインターロックではありません。"
    )
    client = None
    try:
        client = RCSClient()
        try:
            status, timestamp, mode, remote = client.mode.get_mode(timeout=TIMEOUT)
        except ValueError as exc:
            match = re.fullmatch(r"mode: 未定義の値 (-?\d+)", str(exc))
            logger.error(
                "get_modeの応答が不明なため停止します。mode=%s",
                match.group(1) if match else "取得不可",
            )
            return 1
        logger.info(
            "get_mode: status=%r timestamp=%r mode=%r remote=%r",
            status,
            timestamp,
            mode,
            remote,
        )
        if type(status.code) is not int or status.code != 1:
            logger.error("get_modeの取得が成功していないため停止します。")
            return 1
        if type(remote) is not int or remote != 1:
            logger.error("remoteが1ではないため停止します。remote=%r", remote)
            return 1

        status, timestamp, errors, alarms = client.alarms.get_alarm_error(
            timeout=TIMEOUT
        )
        logger.info(
            "get_alarm_error: status=%r timestamp=%r errors=%r alarms=%r",
            status,
            timestamp,
            errors,
            alarms,
        )
        if type(status.code) is not int or status.code != 1:
            logger.error("get_alarm_errorの取得が成功していないため停止します。")
            return 1
        if (
            not isinstance(errors, list)
            or not isinstance(alarms, list)
            or errors
            or alarms
        ):
            logger.error("errorsまたはalarmsが空ではないか不明のため停止します。")
            return 1

        status, timestamp, values = client.io.get_io_status([80053], timeout=TIMEOUT)
        logger.info(
            "get_io_status: status=%r timestamp=%r values=%r", status, timestamp, values
        )
        if type(status.code) is not int or status.code != 1:
            logger.error("get_io_statusの取得が成功していないため停止します。")
            return 1
        # if (not isinstance(values, list) or len(values) != 1
        #         or type(values[0]) is not int or values[0] != 1):
        #     logger.error("IO 80053が整数値1の1件ではないため停止します。values=%r", values)
        #     return 1

        status, timestamp = client.servo.power_on_servos(timeout=TIMEOUT)
        logger.info("power_on_servos: status=%r timestamp=%r", status, timestamp)
        if type(status.code) is not int or status.code != 1:
            logger.error("サーボON要求が成功しなかったため終了します。")
            return 1
        wait_interrupted = False
        try:
            time.sleep(3)
        except KeyboardInterrupt:
            wait_interrupted = True
            logger.error("待機が中断されたため、サーボOFFを試行します。")
        finally:
            status, timestamp = client.servo.power_off_servos(timeout=TIMEOUT)
            logger.info("power_off_servos: status=%r timestamp=%r", status, timestamp)
            off_status_failed = type(status.code) is not int or status.code != 1
            if off_status_failed:
                logger.error("サーボOFF要求が成功しなかったため終了します。")

        if wait_interrupted or off_status_failed:
            return 1
        return 0
    except KeyboardInterrupt:
        logger.error("操作が中断されたため終了します。")
        return 1
    except YNXTransportError as exc:
        logger.error(
            "通信に失敗したため停止します。API=%s status=%s code=%s",
            exc.api_name,
            exc.grpc_status_name,
            exc.grpc_status_code,
        )
        return 1
    except YNXValidationError:
        logger.error("入力の検証に失敗したため停止します。")
        return 1
    except Exception as exc:  # noqa: BLE001
        logger.error("予期しない失敗のため停止します: %s", type(exc).__name__)
        return 1
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    sys.exit(main())
