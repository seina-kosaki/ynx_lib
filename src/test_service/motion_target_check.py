import logging
import math
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.client.exceptions import YNXValidationError
from src.client.rcs_client import RCSClient
from src.client.services.target_control import LinearSpeedAttr
from src.client.types._position_conversion import _position_data
from src.client.types.position import CartesianPos, PosConfig, PositionType  # noqa: F401
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
TIMEOUT = 5

# 実機に対応する番号と消去対象ビットを個別に設定する。
# CLEAR_GROUP_BITは対象グループのキューだけを消去する値を設備仕様で確認する。
GROUP_NO = 0
TOOL_NO = 2
CLEAR_GROUP_BIT = None
# 共通直線速度（mm/秒）は正の有限floatを設定する。
SPEED_MM_PER_SEC = None
# 3点のBASE絶対位置をCartesianPosで設定する。
# posは[x, y, z, rx, ry, rz]の有限floatで、XYZはmm、回転は度。
# auxは有限float、pos_configは設備に合わせたPosConfigを各点に指定する。
TARGETS = None


class _OperationFailed(Exception):
    pass


def _settings():
    if type(GROUP_NO) is not int or not 0 <= GROUP_NO < 2**31:
        raise ValueError("GROUP_NOは0以上のint32で設定してください。")
    if type(TOOL_NO) is not int or not -(2**31) <= TOOL_NO < 2**31:
        raise ValueError("TOOL_NOはint32で設定してください。")
    if type(CLEAR_GROUP_BIT) is not int or not 0 < CLEAR_GROUP_BIT < 2**32:
        raise ValueError(
            "CLEAR_GROUP_BITは対象グループの0以外のuint32で設定してください。"
        )
    if (
        type(SPEED_MM_PER_SEC) is not float
        or not math.isfinite(SPEED_MM_PER_SEC)
        or SPEED_MM_PER_SEC <= 0
    ):
        raise ValueError("SPEED_MM_PER_SECは正の有限floatで設定してください。")
    if not isinstance(TARGETS, (list, tuple)) or len(TARGETS) != 3:
        raise ValueError("TARGETSに3点のCartesianPosを設定してください。")
    for index, target in enumerate(TARGETS, 1):
        try:
            _position_data(PositionType.BASE, target)
        except YNXValidationError as exc:
            raise ValueError(f"TARGETSの{index}点目が不正です: {exc}") from exc
        if not all(math.isfinite(value) for value in [*target.pos, target.aux]):
            raise ValueError(f"TARGETSの{index}点目は有限値で設定してください。")


def _require(status, name):
    if type(status.code) is not int or status.code != 1:
        logger.error("%sが失敗しました: status=%r", name, status)
        raise _OperationFailed()


def _guard(client):
    status, _, _, remote = client.mode.get_mode(timeout=TIMEOUT)
    logger.info("get_mode: status=%r remote=%r", status, remote)
    _require(status, "get_mode")
    if type(remote) is not int or remote != 1:
        logger.error("remoteが整数1ではありません: %r", remote)
        raise _OperationFailed()
    status, _, errors, alarms = client.alarms.get_alarm_error(timeout=TIMEOUT)
    logger.info(
        "get_alarm_error: status=%r errors=%r alarms=%r", status, errors, alarms
    )
    _require(status, "get_alarm_error")
    if not isinstance(errors, list) or not isinstance(alarms, list) or errors or alarms:
        logger.error("errorsまたはalarmsが空ではないか不明です。")
        raise _OperationFailed()
    status, _, values = client.io.get_io_status([80053], timeout=TIMEOUT)
    logger.info("get_io_status: status=%r values=%r", status, values)
    _require(status, "get_io_status")
    if (
        not isinstance(values, list)
        or len(values) != 1
        or type(values[0]) is not int
        or values[0] != 1
    ):
        logger.error("IO 80053が整数値1の1件ではありません。")
        raise _OperationFailed()


def _cleanup(client, phase):
    operations = {
        "registration": [
            ("サーボOFF", lambda: client.servo.power_off_servos(timeout=TIMEOUT)),
            (
                "キュー消去",
                lambda: client.target.clear_target(CLEAR_GROUP_BIT, timeout=TIMEOUT),
            ),
        ],
        "motion": [
            ("動作中止", lambda: client.motion.abort_motion(timeout=TIMEOUT)),
            (
                "キュー消去",
                lambda: client.target.clear_target(CLEAR_GROUP_BIT, timeout=TIMEOUT),
            ),
        ],
        "complete": [
            ("動作停止", lambda: client.motion.stop_motion(timeout=TIMEOUT)),
            (
                "キュー消去",
                lambda: client.target.clear_target(CLEAR_GROUP_BIT, timeout=TIMEOUT),
            ),
            ("サーボOFF", lambda: client.servo.power_off_servos(timeout=TIMEOUT)),
        ],
    }
    success = True
    for name, operation in operations[phase]:
        try:
            status, timestamp = operation()
            logger.info("%s: status=%r timestamp=%r", name, status, timestamp)
            _require(status, name)
        except _OperationFailed:
            success = False
        except KeyboardInterrupt:
            logger.error("%sが中断されました。", name)
            success = False
        except Exception as exc:  # noqa: BLE001
            logger.error("%sに失敗しました: %s", name, type(exc).__name__)
            success = False
    return success


def _run(client):
    phase = "registration"
    success = False
    try:
        target_ids = []
        speed = LinearSpeedAttr(v=SPEED_MM_PER_SEC)
        for index, target in enumerate(TARGETS, 1):
            status, timestamp, target_id = client.target.send_linear_motion_target(
                GROUP_NO,
                target,
                speed,
                position_type=PositionType.BASE,
                tool_no=TOOL_NO,
                relative=False,
                timeout=TIMEOUT,
            )
            logger.info(
                "%s点目の登録: status=%r timestamp=%r target_id=%r",
                index,
                status,
                timestamp,
                target_id,
            )
            _require(status, f"{index}点目の登録")
            if (
                type(target_id) is not int
                or not -(2**31) <= target_id < 2**31
                or target_id == 0
            ):
                logger.error(
                    "%s点目のtarget_idが不明または不正です: %r", index, target_id
                )
                raise _OperationFailed()
            if target_id in target_ids:
                logger.error("%s点目のtarget_idが重複しています: %r", index, target_id)
                raise _OperationFailed()
            target_ids.append(target_id)

        _guard(client)
        status, timestamp = client.servo.power_on_servos(timeout=TIMEOUT)
        logger.info("サーボON: status=%r timestamp=%r", status, timestamp)
        _require(status, "サーボON")

        phase = "motion"
        status, timestamp = client.motion.start_motion(timeout=TIMEOUT)
        logger.info("動作開始: status=%r timestamp=%r", status, timestamp)
        _require(status, "動作開始")
        for index, target_id in enumerate(target_ids, 1):
            status, timestamp, received = client.target.receive_target(
                GROUP_NO,
                target_id,
                operation_timeout=1000,
                timeout=TIMEOUT,
            )
            logger.info(
                "%s点目: target_id=%r status=%r timestamp=%r 実行状態=%r",
                index,
                target_id,
                status,
                timestamp,
                received,
            )
            _require(status, f"{index}点目の状態取得")
            if type(received.code) is not int or received.code != 1:
                logger.error("%s点目の実行完了を確認できません。", index)
                raise _OperationFailed()
        phase = "complete"
        success = True
    except _OperationFailed:
        pass
    except KeyboardInterrupt:
        logger.error("操作が中断されました。")
    except Exception as exc:  # noqa: BLE001
        logger.error("操作に失敗しました: %s", type(exc).__name__)
    finally:
        cleanup_success = _cleanup(client, phase)

    if not success or not cleanup_success:
        logger.warning(
            "操作後の設備・キューの状態は不明です。設備の状態を確認してください。"
        )
        return 1
    return 0


def main():
    setup_logging()
    logger.warning(
        "実行前に動作停止・キュー空・他操作の排除と設備周辺の安全を確認してください。"
        "既存の動作開始状態が残るとターゲット登録で動き出す可能性があります。"
        "実行完了は実停止や厳密な位置到達を保証しません。"
    )
    try:
        _settings()
    except ValueError as exc:
        logger.error("設定不備: %s", exc)
        return 1

    client = None
    result = 1
    try:
        client = RCSClient()
        result = _run(client)
    except KeyboardInterrupt:
        logger.error("接続または操作が中断されました。")
    except Exception as exc:  # noqa: BLE001
        logger.error("接続または操作に失敗しました: %s", type(exc).__name__)
    finally:
        if client is not None:
            try:
                client.close()
            except KeyboardInterrupt:
                logger.error("接続の解放が中断されました。")
                result = 1
            except Exception as exc:  # noqa: BLE001
                logger.error("接続の解放に失敗しました: %s", type(exc).__name__)
                result = 1
    return result


if __name__ == "__main__":
    sys.exit(main())
