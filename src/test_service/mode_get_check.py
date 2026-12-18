import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.rcs_client import RCSClient
from src.client.services.mode_get import SecurityModeType
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
TIMEOUT = 5


def main() -> int:
    """モードとセキュリティモードを取得する。

    Returns:
        int: 成功時は0、中断または処理済みの失敗時は1。
    """
    setup_logging()
    client = None
    try:
        client = RCSClient()
        mode = client.mode
        status, timestamp, mode_value, remote = mode.get_mode(timeout=TIMEOUT)

        logger.info("API: get_mode / 応答型: GetModeResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("mode: ModeType = %r", mode_value)
        logger.info("remote: int = %r", remote)
        logger.info("mode.name: %s", mode_value.name)
        logger.info("mode.value: %d", mode_value.value)

        status, timestamp, security_mode = mode.get_security_mode(timeout=TIMEOUT)
        logger.info("API: get_security_mode / 応答型: GetSecurityModeResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("security_mode: SecurityModeType = %r", security_mode)
        logger.info("security_mode.name: %s", security_mode.name)
        logger.info("security_mode.value: %d", security_mode.value)

        if security_mode == SecurityModeType.EDIT:
            logger.info("編集モードです")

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
