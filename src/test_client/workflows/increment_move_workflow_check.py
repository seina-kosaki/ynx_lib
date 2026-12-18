import logging
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.client.exceptions import (
    YNXClientError,
    YNXTransportError,
    YNXValidationError,
)
from src.client.types.common import StatusCode
from src.client.ynx_client import YNXClient, YNXError
from src.logging_config import setup_logging
from src.test_client._common._client_check import is_success

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).resolve().parents[3] / "configs" / "ynx.yaml"
INTERVAL = 0.004

# main()の実行前に、"PULSE"、"ANGLE"、"BASE"、"ROBOT"から1つ設定する。
MOVE_TYPE: str = "BASE"

# 4種類の移動量を実機に合わせて設定する。
PULSE_POSITION: list[int]
ANGLE_POSITION: list[float]
BASE_POSITION: list[float] = [0, 0, -0.1, 0, 0, 0]
ROBOT_POSITION: list[float]


@dataclass
class _IncrementState:
    stop_needed: bool = False
    off_needed: bool = False


def _create_client() -> YNXClient:
    return YNXClient(CONFIG_PATH)


def _log_failure(operation: str, exc: BaseException) -> None:
    if operation == "servo_on" and isinstance(exc, YNXError) and exc.status is not None:
        logger.error(
            "サーボONが成功しませんでした。%s status=%r timestamp=%r",
            exc,
            exc.status,
            exc.timestamp,
        )
    elif isinstance(exc, YNXError):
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


def _log_status(
    status: StatusCode,
    timestamp: int | None,
    operation: str,
) -> bool:
    logger.info("%s: status=%r timestamp=%r", operation, status, timestamp)
    successful = is_success(status)
    if not successful:
        logger.error("%sが成功しませんでした。statusを確認してください。", operation)
        logger.warning(
            "操作後の設備状態が不明な可能性があります。設備の状態を確認してください。"
        )
    return successful


def _on_request_started(exc: BaseException) -> bool:
    if isinstance(exc, KeyboardInterrupt):
        return True
    if isinstance(exc, YNXTransportError):
        return True
    if isinstance(exc, YNXError):
        return str(exc).startswith("サーボON の通信に失敗しました")
    return not isinstance(exc, YNXError)


def _wait_for_next_set(started: float) -> None:
    deadline = math.nextafter(started + INTERVAL, math.inf)
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(remaining)


def _log_safety_warning() -> None:
    logger.warning(
        "実行前に設備と周囲の安全を確認してください。"
        "事前確認はインターロックではありません。"
    )


def main() -> int:
    setup_logging()
    _log_safety_warning()
    try:
        move_type = MOVE_TYPE
        if move_type == "PULSE":
            position = PULSE_POSITION
        elif move_type == "ANGLE":
            position = ANGLE_POSITION
        elif move_type == "BASE":
            position = BASE_POSITION
        elif move_type == "ROBOT":
            position = ROBOT_POSITION
        else:
            logger.error(
                "移動種別 %r が不正です。PULSE、ANGLE、BASE、ROBOTから選択してください。",
                move_type,
            )
            return 1
    except NameError as exc:
        logger.error(
            "設備入力 %s が未設定です。スクリプト内で設定してください。",
            exc.name,
        )
        return 1

    client: YNXClient | None = None
    state = _IncrementState()
    result = 1
    phase = "初期化"
    try:
        client = _create_client()
        result = 0
        phase = "servo_on"
        try:
            status, timestamp = client.servo_on()
        except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001
            if _on_request_started(exc):
                state.off_needed = True
            _log_failure(phase, exc)
            if state.off_needed:
                logger.warning(
                    "操作後の設備状態は不明です。設備の状態を確認してください。"
                )
            result = 1
        else:
            state.off_needed = True
            if not _log_status(status, timestamp, phase):
                result = 1
            try:
                phase = "StartIncrementMove"
                status, timestamp, task_no = client.start_increment_move()
                logger.info("%s: task_no=%r", phase, task_no)
                if not _log_status(status, timestamp, phase):
                    result = 1
                if type(task_no) is not int or not -(2**31) <= task_no < 2**31:
                    logger.error(
                        "StartIncrementMoveのtask_noが有効ではありません。"
                        "移動状態を確認してください。"
                    )
                    logger.warning(
                        "有効なtask_noを確認できないためStopは行いません。"
                        "移動状態は不明です。設備の状態を確認してください。"
                    )
                    result = 1
                else:
                    state.stop_needed = True
                    for index in range(10):
                        phase = f"SetIncrementMove {move_type} {index + 1}回目"
                        started = time.monotonic()
                        if move_type == "PULSE":
                            status, timestamp = client.set_increment_move_pulse(
                                position
                            )
                        elif move_type == "ANGLE":
                            status, timestamp = client.set_increment_move_angle(
                                position
                            )
                        elif move_type == "BASE":
                            status, timestamp = client.set_increment_move_base(position)
                        else:
                            status, timestamp = client.set_increment_move_robot(
                                position
                            )
                        if not _log_status(status, timestamp, phase):
                            result = 1
                        _wait_for_next_set(started)
            except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001
                _log_failure(phase, exc)
                logger.warning(
                    "操作後の設備状態は不明です。設備の状態を確認してください。"
                )
                result = 1
    except YNXValidationError as exc:
        logger.error("初期化の入力または設定の検証に失敗しました: %s", exc)
    except YNXError as exc:
        logger.error(
            "%sに失敗しました: %s status=%r timestamp=%r",
            "初期化" if client is None else "YNXClient処理",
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
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "YNXClient処理",
            type(exc).__name__,
        )
    except OSError as exc:
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "ファイル操作",
            type(exc).__name__,
        )
    except KeyboardInterrupt:
        logger.error("初期化が中断されました。設備の状態を確認してください。")
        result = 1
    finally:
        if client is not None and state.stop_needed:
            try:
                status, timestamp = client.stop_increment_move()
                if not _log_status(status, timestamp, "StopIncrementMove"):
                    logger.warning("移動状態は不明です。設備の状態を確認してください。")
                    result = 1
            except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001
                _log_failure("StopIncrementMove", exc)
                logger.warning("移動状態は不明です。設備の状態を確認してください。")
                result = 1
        if client is not None and state.off_needed:
            try:
                status, timestamp = client.servo_off()
                if not _log_status(status, timestamp, "サーボOFF"):
                    logger.warning(
                        "サーボ状態は不明です。設備の状態を確認してください。"
                    )
                    result = 1
            except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001
                _log_failure("サーボOFF", exc)
                logger.warning("サーボ状態は不明です。設備の状態を確認してください。")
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
