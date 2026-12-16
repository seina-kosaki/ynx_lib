import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.variable import _int32
from src.client.types._position_conversion import _position_data
from src.client.types.position import PositionType
from src.client.ynx_client import YNXClient, YNXError, _load_config, _RobotPosOperations
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs" / "ynx.yaml"

# 実機に合わせて各変数番号と位置を設定する。直交位置は[x, y, z, rx, ry, rz]順。
PULSE_NO = None
PULSE_POSITION = None
BASE_NO = None
BASE_POSITION = None
ROBOT_NO = None
ROBOT_POSITION = None
TOOL_NO = None
TOOL_POSITION = None


def _validate(operations, config):
    for name, position_type, no, position in operations:
        try:
            _int32(no, f"{name} の変数番号")
            data, _, _ = _RobotPosOperations._prepare(
                config, position_type, position, None, None, None, None
            )
            _position_data(position_type, data, allow_tool=True)
        except (YNXError, YNXValidationError) as exc:
            raise YNXError(f"{name} の事前検証失敗: {exc}") from exc


def main():
    setup_logging()
    operations = (
        ("set_robot_pos_pulse", PositionType.PULSE, PULSE_NO, PULSE_POSITION),
        ("set_robot_pos_base", PositionType.BASE, BASE_NO, BASE_POSITION),
        ("set_robot_pos_robot", PositionType.ROBOT, ROBOT_NO, ROBOT_POSITION),
        ("set_robot_pos_tool", PositionType.TOOL, TOOL_NO, TOOL_POSITION),
    )
    client = None
    operation = "事前検証"
    result = 1
    try:
        config = _load_config(CONFIG_PATH)
        _validate(operations, config[4])
        operation = "初期化"
        client = YNXClient._from_config(config)
        for operation, _, no, position in operations:
            status, timestamp = getattr(client, operation)(no, position)
            logger.info("%s: status=%r timestamp=%r", operation, status, timestamp)
        result = 0
    except (Exception, KeyboardInterrupt) as exc:
        if isinstance(exc, YNXError):
            logger.error("%s失敗: %s status=%r timestamp=%r",
                         operation, exc, exc.status, exc.timestamp)
        elif isinstance(exc, YNXValidationError):
            logger.error("%s失敗: %s", operation, exc)
        elif isinstance(exc, KeyboardInterrupt):
            logger.error("%sが中断されました。", operation)
        else:
            logger.error("%s失敗: %s", operation, type(exc).__name__)
        if operation.startswith("set_robot_pos_") and (
            isinstance(exc, (KeyboardInterrupt, YNXTransportError))
            or isinstance(exc.__cause__, YNXTransportError)
            or not isinstance(exc, (YNXError, YNXValidationError))
        ):
            logger.error("書き込み結果が不明な可能性があります。再試行せず実機を確認してください。")
    finally:
        if client is not None:
            try:
                client.close()
            except (Exception, KeyboardInterrupt) as exc:
                if isinstance(exc, YNXError):
                    logger.error("接続終了失敗: %s status=%r timestamp=%r",
                                 exc, exc.status, exc.timestamp)
                elif isinstance(exc, KeyboardInterrupt):
                    logger.error("接続終了が中断されました。")
                else:
                    logger.error("接続終了失敗: %s", type(exc).__name__)
                result = 1
    return result


if __name__ == "__main__":
    sys.exit(main())
