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

# 実機に合わせて設定する。ジョブ名は空でない文字列、タスク番号と開始行は整数。
# 開始行0は先頭を意味する。番号の有効範囲はコントローラーで確認する。
JOB_NAME = "INIT_POSITION"
TASK_NO = 0
LINE_NO = 0


def main() -> int:
    """事前確認後にジョブを実行し、完了を確認する。

    Returns:
        int: 成功時は0、中断または失敗時は1。
    """
    setup_logging()
    logger.warning(
        "実行前にジョブ・タスク、実行中ジョブ、設備周囲の安全を確認してください。"
        "事前チェックは状態取得後の変化を防ぐインターロックではありません。"
    )
    client = None
    job_unconfirmed = False
    servo_off_unconfirmed = False
    try:
        if not isinstance(JOB_NAME, str) or not JOB_NAME.strip():
            logger.error(
                "JOB_NAMEに実行するジョブ名を空でない文字列で設定してください。"
            )
            return 1
        for name, value in (("TASK_NO", TASK_NO), ("LINE_NO", LINE_NO)):
            if type(value) is not int or not -(2**31) <= value < 2**31:
                logger.error("%sに対象の32ビット整数を設定してください。", name)
                return 1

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
        if (
            type(status.code) is not int
            or status.code != 1
            or type(remote) is not int
            or remote != 1
        ):
            logger.error("get_modeが不成功またはremoteが整数1ではないため停止します。")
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
        if (
            type(status.code) is not int
            or status.code != 1
            or not isinstance(errors, list)
            or not isinstance(alarms, list)
            or errors
            or alarms
        ):
            logger.error(
                "アラーム取得が不成功か、errorsまたはalarmsが空ではないか不明です。"
            )
            return 1

        # status, timestamp, values = client.io.get_io_status([80053], timeout=TIMEOUT)
        # logger.info(
        #     "get_io_status: status=%r timestamp=%r values=%r", status, timestamp, values
        # )
        # if (
        #     type(status.code) is not int
        #     or status.code != 1
        #     or not isinstance(values, list)
        #     or len(values) != 1
        #     or type(values[0]) is not int
        #     or values[0] != 1
        # ):
        #     logger.error("IO取得が不成功か、IO 80053が整数値1の1件ではありません。")
        #     return 1

        status, timestamp = client.servo.power_on_servos(timeout=TIMEOUT)
        logger.info("power_on_servos: status=%r timestamp=%r", status, timestamp)
        if type(status.code) is not int or status.code != 1:
            logger.error("サーボON要求が成功しなかったため終了します。")
            return 1
        job_unconfirmed = True

        status, timestamp = client.jobs.start_job(
            JOB_NAME, line_no=LINE_NO, timeout=TIMEOUT
        )
        logger.info("start_job: status=%r timestamp=%r", status, timestamp)
        if type(status.code) is not int or status.code != 1:
            logger.error("ジョブ開始要求が成功しませんでした。")
            return 1

        time.sleep(0.3)
        status, timestamp = client.jobs.wait_for_job_end(
            TASK_NO, wait_time=-1, timeout=None
        )
        logger.info("wait_for_job_end: status=%r timestamp=%r", status, timestamp)
        if type(status.code) is not int or status.code not in (1, 9):
            logger.error("ジョブの完了を確認できませんでした。")
            return 1
        job_unconfirmed = False

        interrupted = False
        try:
            time.sleep(3)
        except KeyboardInterrupt:
            interrupted = True
            logger.error("完了後の待機が中断されたため、サーボOFFを試行します。")
        finally:
            servo_off_unconfirmed = True
            status, timestamp = client.servo.power_off_servos(timeout=TIMEOUT)
            logger.info("power_off_servos: status=%r timestamp=%r", status, timestamp)
            if type(status.code) is int and status.code == 1:
                servo_off_unconfirmed = False
            else:
                logger.error("サーボOFF要求が成功しませんでした。")
        if servo_off_unconfirmed:
            return 1
        return 1 if interrupted else 0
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
        if job_unconfirmed:
            logger.warning(
                "ジョブが継続中かもしれず、サーボがON状態の可能性があります。"
                "完了未確認のためサーボOFFは行いません。"
            )
        if servo_off_unconfirmed:
            logger.warning(
                "サーボOFF後の状態を確認できません。設備の状態を確認してください。"
            )
        if client is not None:
            client.close()


if __name__ == "__main__":
    sys.exit(main())
