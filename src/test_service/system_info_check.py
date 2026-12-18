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

# F5実行前に設備の値を設定する。全APIを記載順に実行する。
# GROUP_NO: int、get_group_propertiesの制御グループ番号。int32範囲、単位なし。
GROUP_NO = 0


def main() -> int:
    """システム情報の各APIを順に実行する。

    Returns:
        int: 成功時は0、中断または処理済みの失敗時は1。
    """
    setup_logging()
    client = None
    try:
        client = RCSClient()
        system = client.system
        status, timestamp, string_version_firmware, controller_type, version = (
            system.get_firmware_version(timeout=TIMEOUT)
        )
        logger.info("API: get_firmware_version / 応答型: GetFirmwareVersionResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("string_version_firmware: str = %r", string_version_firmware)
        logger.info("controller_type: ControllerType | int = %r", controller_type)
        logger.info("version: VersionFirmware = %r", version)

        status, timestamp, group_bit, group_num, robot_num, base_num, station_num = (
            system.get_configuration(timeout=TIMEOUT)
        )
        logger.info("API: get_configuration / 応答型: GetConfigurationResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("group_bit: int = %r", group_bit)
        logger.info("group_num: int = %r", group_num)
        logger.info("robot_num: int = %r", robot_num)
        logger.info("base_num: int = %r", base_num)
        logger.info("station_num: int = %r", station_num)

        status, timestamp, properties = system.get_group_properties(
            group_no=GROUP_NO, timeout=TIMEOUT
        )
        logger.info("API: get_group_properties / 応答型: GetGroupPropertiesResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("properties: GroupProperties = %r", properties)

        status, timestamp, year, month, day, hour, minute, second, millisecond = (
            system.get_calendar(timeout=TIMEOUT)
        )
        logger.info("API: get_calendar / 応答型: GetCalendarResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("year: int = %r", year)
        logger.info("month: int = %r", month)
        logger.info("day: int = %r", day)
        logger.info("hour: int = %r", hour)
        logger.info("minute: int = %r", minute)
        logger.info("second: int = %r", second)
        logger.info("millisecond: int = %r", millisecond)
        return 0
    except KeyboardInterrupt:
        logger.error("操作が中断されました。")
        return 1
    except YNXTransportError as exc:
        logger.error(
            "通信に失敗しました: API=%s status=%s code=%s",
            exc.api_name,
            exc.grpc_status_name,
            exc.grpc_status_code,
        )
        return 1
    except YNXValidationError:
        logger.error("入力が契約に適合しません。設定値を確認してください。")
        return 1
    except Exception as exc:
        logger.error("予期しない失敗のため停止します: %s", type(exc).__name__)
        raise
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    sys.exit(main())
