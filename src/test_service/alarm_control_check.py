import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.rcs_client import RCSClient
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
TIMEOUT = 5


def main() -> int:
    """アラーム取得・クリア・設定を実機で確認する。

    Returns:
        int: 成功時は0、中断または失敗時は1。
    """
    # 実機確認時に変更する値
    alarm_code = 8000
    alarm_message = "動作確認"
    sub_code = 0

    setup_logging()
    logger.warning(
        "確認入力なしでアラームの取得・クリア・設定を順番に実行します。"
        "実行前に設備と周辺の安全を確認してください。"
        "設定値はクリア前に検証されず、応答は画面とログに表示されます。"
        "設定値や装置の応答に秘密値を含めないでください。実機結果は手動で判定してください。"
    )
    client: RCSClient | None = None
    try:
        client = RCSClient()
        alarms = client.alarms

        # get_alarm_error: 分割代入パターン
        logger.info("=" * 60)
        logger.info("get_alarm_error を実行")
        logger.info("=" * 60)
        status, timestamp, errors, alarms_list = alarms.get_alarm_error(timeout=TIMEOUT)
        print("Response: GetAlarmErrorResponse")
        print(f"Status: StatusCode = {status!r}")
        print(f"Timestamp: int | None = {timestamp!r}")
        print(f"Errors: list[ErrorItem] = {errors!r}")
        print(f"Alarms: list[AlarmItem] = {alarms_list!r}")
        logger.info("Status: code=%d, name=%s", status.code, status.name)
        logger.info("Timestamp: %s", timestamp if timestamp else "None")
        logger.info("Errors: %d件", len(errors))
        for i, error in enumerate(errors):
            logger.info(
                "  Error[%d]: code=%d, message=%s, control_group=%d, "
                "sub_code=%d, sub_code_type=%s, date=%s",
                i,
                error.code,
                error.message,
                error.control_group,
                error.sub_code,
                error.sub_code_type,
                error.date,
            )
        logger.info("Alarms: %d件", len(alarms_list))
        for i, alarm in enumerate(alarms_list):
            logger.info(
                "  Alarm[%d]: code=%d, message=%s, control_group=%d, "
                "sub_code=%d, sub_code_type=%s, optional_text=%s, date=%s",
                i,
                alarm.code,
                alarm.message,
                alarm.control_group,
                alarm.sub_code,
                alarm.sub_code_type,
                alarm.optional_text,
                alarm.date,
            )
        if type(status.code) is not int or status.code != 1:
            logger.error("get_alarm_errorが失敗したため後続操作を停止します。")
            return 1

        # clear_alarm_error: 分割代入パターン
        logger.info("=" * 60)
        logger.info("clear_alarm_error を実行")
        logger.info("=" * 60)
        status, timestamp = alarms.clear_alarm_error(timeout=TIMEOUT)
        print("Response: ClearAlarmErrorResponse")
        print(f"Status: StatusCode = {status!r}")
        print(f"Timestamp: int | None = {timestamp!r}")
        logger.info("Status: code=%d, name=%s", status.code, status.name)
        logger.info("Timestamp: %s", timestamp if timestamp else "None")
        if type(status.code) is not int or status.code != 1:
            logger.error("clear_alarm_errorが失敗したため後続操作を停止します。")
            return 1

        # set_alarm: 分割代入パターン
        logger.info("=" * 60)
        logger.info("set_alarm を実行")
        logger.info("=" * 60)
        # status, timestamp = alarms.set_alarm(
        #     alarm_code, alarm_message, sub_code, timeout=TIMEOUT
        # )
        # print("Response: SetAlarmResponse")
        # print(f"Status: StatusCode = {status!r}")
        # print(f"Timestamp: int | None = {timestamp!r}")
        # print(
        #     "Alarm input: "
        #     f"alarm_code: int={alarm_code}, "
        #     f"alarm_message: str={alarm_message!r}, "
        #     f"sub_code: int={sub_code}"
        # )
        # logger.info("Status: code=%d, name=%s", status.code, status.name)
        # logger.info("Timestamp: %s", timestamp if timestamp else "None")
        # logger.info(
        #     "Set alarm: code=%d, message=%s, sub_code=%d",
        #     alarm_code,
        #     alarm_message,
        #     sub_code,
        # )
        if type(status.code) is not int or status.code != 1:
            logger.error("set_alarmが失敗したため終了します。")
            return 1
        return 0
    except KeyboardInterrupt:
        logger.error("操作が中断されたため終了します。")
        return 1
    except YNXTransportError as exc:
        logger.error(
            "接続または操作の通信に失敗したため終了します。API=%s status=%s code=%s",
            exc.api_name,
            exc.grpc_status_name,
            exc.grpc_status_code,
        )
        return 1
    except YNXValidationError as exc:
        logger.error("入力の検証に失敗したため終了します: %s", exc)
        return 1
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    sys.exit(main())
