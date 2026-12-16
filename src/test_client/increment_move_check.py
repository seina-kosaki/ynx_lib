import logging
import math
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.client.exceptions import YNXValidationError
from src.client.services.increment_move import _int32, _uint32
from src.client.types._position_conversion import _position_data
from src.client.types.position import AxesPos, CartesianPos, PositionType, PulsePos
from src.client.ynx_client import (
    YNXClient,
    YNXError,
    _IncrementMoveOperations,
    _load_config,
    _redundant_aux,
    _RobotPosOperations,
)
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs" / "ynx.yaml"
INTERVAL = 0.004

# 実機に合わせて位置種別（PULSE、ANGLE、BASE、ROBOT）と移動量を設定する。
# PULSEはint32のリスト、ANGLEはfloatのリスト。
# BASE/ROBOTは[x, y, z, rx, ry, rz]のfloat 6要素（mm、度）。
POSITION_TYPE = None
POSITION = None

_TYPES = {
    "PULSE": PositionType.PULSE,
    "ANGLE": PositionType.ANGLE,
    "BASE": PositionType.BASE,
    "ROBOT": PositionType.ROBOT,
}


def _validate(config, kind, position):
    if not isinstance(kind, str) or kind not in _TYPES:
        raise YNXError("位置種別はPULSE、ANGLE、BASE、ROBOTから選択してください。")
    settings = config[5] if len(config) > 5 else None
    if not isinstance(settings, dict):
        raise YNXError("increment_move_set をYAMLマップで設定してください。")
    group = _IncrementMoveOperations._setting(settings, "group_no", None, _uint32)
    if group > 31:
        raise YNXError("increment_move_set.group_no は0〜31で設定してください。")
    _IncrementMoveOperations._setting(settings, "tool_no", None, _uint32)
    _IncrementMoveOperations._setting(settings, "operation_timeout", None, _int32)
    position_type = _TYPES[kind]
    if kind == "PULSE":
        data = PulsePos(position)
    elif kind == "ANGLE":
        data = AxesPos(position)
    else:
        aux = _redundant_aux(settings, None, None, "increment_move_set")
        pose = _RobotPosOperations._pose(settings, None, "increment_move_set")
        data = CartesianPos(position, aux, pose)
    _position_data(position_type, data)
    if kind != "PULSE" and not all(math.isfinite(value) for value in position):
        raise YNXError("浮動小数点の移動量は有限値で設定してください。")
    return group


def _success(status):
    return type(status.code) is int and status.code == 1


class _OperationFailed(Exception):
    pass


def _require(status, timestamp, operation):
    logger.info("%s: status=%r timestamp=%r", operation, status, timestamp)
    if not _success(status):
        raise _OperationFailed()


def _failure(operation, exc):
    if isinstance(exc, YNXError):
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


def _run(
    client: YNXClient,
    group: int,
    kind: str,
    position: list[int] | list[float],
    timeout: float,
) -> int:
    task_no = None
    off_needed = False
    result = 1
    phase = "サーボON"
    servo = client.servo_service
    power_on = servo.power_on_servos

    def tracked_power_on(*args, **kwargs):
        nonlocal off_needed
        off_needed = True
        response = power_on(*args, **kwargs)
        if not _success(response.status):
            off_needed = False
            raise YNXError(
                "サーボONが成功しませんでした。",
                status=response.status,
                timestamp=response.timestamp,
            )
        return response

    try:
        # 事前確認と実際のON要求の境界のみを追跡する。
        servo.power_on_servos = tracked_power_on
        try:
            status, timestamp = client.servo_on()
            _require(status, timestamp, phase)
        finally:
            servo.power_on_servos = power_on

        phase = "StartIncrementMove"
        status, timestamp, returned_task = (
            client.start_increment_move(group_no=group, timeout=timeout)
        )
        _require(status, timestamp, phase)
        try:
            _int32(returned_task, "task_no")
        except YNXValidationError:
            logger.error("Start応答のtask_noが不正なためStopできません。")
            raise
        task_no = returned_task
        method = getattr(client, "set_increment_move_" + kind.lower())
        for index in range(10):
            phase = f"SetIncrementMove {index + 1}回目"
            started = time.monotonic()
            status, timestamp = method(position)
            _require(status, timestamp, phase)
            if index < 9:
                deadline = math.nextafter(started + INTERVAL, math.inf)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    time.sleep(remaining)
        result = 0
    except (Exception, KeyboardInterrupt) as exc:
        _failure(phase, exc)
        if off_needed:
            logger.warning("操作後の設備状態は不明です。設備の状態を確認してください。")
    finally:
        if task_no is not None:
            try:
                status, timestamp = client.stop_increment_move(timeout=timeout)
                _require(status, timestamp, "StopIncrementMove")
            except (Exception, KeyboardInterrupt) as exc:
                _failure("StopIncrementMove", exc)
                logger.warning("移動状態は不明です。設備の状態を確認してください。")
                result = 1
        if off_needed:
            try:
                status, timestamp = client.servo_off()
                _require(status, timestamp, "サーボOFF")
            except (Exception, KeyboardInterrupt) as exc:
                _failure("サーボOFF", exc)
                logger.warning("サーボ状態は不明です。設備の状態を確認してください。")
                result = 1
    return result


def main():
    setup_logging()
    logger.warning(
        "実行前に設備と周囲の安全を確認してください。事前確認はインターロックではありません。"
    )
    client = None
    result = 1
    try:
        config = _load_config(CONFIG_PATH)
        group = _validate(config, POSITION_TYPE, POSITION)
        position = POSITION.copy()
        client = YNXClient._from_config(config)
        result = _run(client, group, POSITION_TYPE, position, config[0])
    except (Exception, KeyboardInterrupt) as exc:
        if isinstance(exc, YNXValidationError) and client is None:
            logger.error("事前検証または初期化失敗: %s", exc)
        else:
            _failure("事前検証または初期化", exc)
    finally:
        if client is not None:
            try:
                client.close()
            except (Exception, KeyboardInterrupt) as exc:
                _failure("接続終了", exc)
                result = 1
    return result


if __name__ == "__main__":
    sys.exit(main())
