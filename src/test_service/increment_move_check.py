import logging
import math
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.client.exceptions import YNXValidationError
from src.client.rcs_client import RCSClient
from src.client.services.increment_move import IncrementMoveGroup
from src.client.types._position_conversion import _position_data
from src.client.types.common import StatusCode
from src.client.types.position import CartesianPos, PosConfig, PositionType
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
TIMEOUT = 5
INTERVAL = 0.004

# 実機に合わせて設定する。GROUP_NOは0〜31の整数（Startのbit位置）。
# TOOL_NOはuint32の整数。装置で有効な番号は利用者が確認する。
GROUP_NO = 0
TOOL_NO = 2
# 送信回数は1以上の整数。同一の移動量が回数分だけ送られる。
SEND_COUNT = 20
# CartesianPos(pos=[x, y, z, rx, ry, rz], aux=..., pos_config=PosConfig(...))
# を設定する。posはintまたはfloatの有限値6要素。XYZはmm（0.001 mm = 1 µm）、
# 回転RX/RY/RZは度。auxは冗長軸の補助情報（有限の数値）。
# PosConfigはside, elbow, flip, r180, t180, s180のint32または対応enumと
# ex1, ex2のboolを指定する。sideは前後、elbowは肘、flipは反転、
# r180/t180/s180は各軸の180度区分、ex1/ex2は拡張フラグ。
# 各値は設備に合わせて利用者が確認する。
POSITION_DATA = CartesianPos(
    pos=[0.0, 0.0, -0.1, 0.0, 0.0, 0.0],
    aux=0.0,
    pos_config=PosConfig(
        side=0, elbow=0, flip=0, r180=0, t180=0, s180=0, ex1=False, ex2=False
    ),
)


def _success(status: StatusCode) -> bool:
    return type(status.code) is int and status.code == 1


def _settings() -> IncrementMoveGroup:
    if type(GROUP_NO) is not int or not 0 <= GROUP_NO <= 31:
        raise ValueError("GROUP_NOは0〜31の整数で設定してください。")
    if type(TOOL_NO) is not int or not 0 <= TOOL_NO < 2**32:
        raise ValueError("TOOL_NOはuint32の整数で設定してください。")
    if type(SEND_COUNT) is not int or SEND_COUNT < 1:
        raise ValueError("SEND_COUNTは1以上の整数で設定してください。")
    try:
        _position_data(PositionType.BASE, POSITION_DATA)
    except YNXValidationError as exc:
        raise ValueError(f"POSITION_DATAが不正です: {exc}") from exc
    if not all(
        math.isfinite(value) for value in [*POSITION_DATA.pos, POSITION_DATA.aux]
    ):
        raise ValueError("POSITION_DATAのposとauxは有限の数値で設定してください。")
    return IncrementMoveGroup(GROUP_NO, TOOL_NO, PositionType.BASE, POSITION_DATA)


class _OperationFailed(Exception):
    """装置の応答が操作続行条件を満たさない。"""


def _require(status: StatusCode, name: str) -> None:
    if not _success(status):
        logger.error("%sが成功しませんでした。status=%r", name, status)
        raise _OperationFailed()


def _guard(client: RCSClient) -> None:
    status, _, _, remote = client.mode.get_mode(timeout=TIMEOUT)
    logger.info("get_mode: status=%r remote=%r", status, remote)
    if not _success(status) or type(remote) is not int or remote != 1:
        logger.error("get_modeが不成功かremoteが整数1ではありません。")
        raise _OperationFailed()
    status, _, errors, alarms = client.alarms.get_alarm_error(timeout=TIMEOUT)
    logger.info(
        "get_alarm_error: status=%r errors=%r alarms=%r", status, errors, alarms
    )
    if (
        not _success(status)
        or not isinstance(errors, list)
        or not isinstance(alarms, list)
        or errors
        or alarms
    ):
        logger.error("アラーム取得が不成功かerrorsまたはalarmsが空ではありません。")
        raise _OperationFailed()
    # status, _, values = client.io.get_io_status([80053], timeout=TIMEOUT)
    # logger.info("get_io_status: status=%r values=%r", status, values)
    # if (
    #     not _success(status)
    #     or not isinstance(values, list)
    #     or len(values) != 1
    #     or type(values[0]) is not int
    #     or values[0] != 1
    # ):
    #     logger.error(
    #         "get_io_statusの条件不一致: status=%r values=%r"
    #         "（期待: status.code=整数1、IO 80053のvalues=[整数1]）。",
    #         status,
    #         values,
    #     )
    # raise _OperationFailed()


def _run(client: RCSClient, group: IncrementMoveGroup) -> int:
    off_needed = False
    task_no = None
    result = 1
    phase = "事前ガード"
    try:
        _guard(client)
        phase = "サーボON"
        off_needed = True
        status, _ = client.servo.power_on_servos(timeout=TIMEOUT)
        if not _success(status):
            off_needed = False
        _require(status, phase)

        phase = "StartIncrementMove"
        status, _, returned_task = client.increment.start_increment_move(
            control_group_bit=1 << GROUP_NO, timeout=TIMEOUT
        )
        _require(status, phase)
        if type(returned_task) is not int or not -(2**31) <= returned_task < 2**31:
            logger.error("Startのtask_noが不正でStopできません。")
            raise _OperationFailed()
        task_no = returned_task

        for index in range(SEND_COUNT):
            phase = f"SetIncrementMove {index + 1}回目"
            started = time.perf_counter()
            status, _ = client.increment.set_increment_move(
                task_no, operation_timeout=1000, requests=[group], timeout=TIMEOUT
            )
            _require(status, phase)
            if index + 1 < SEND_COUNT:
                # 前回の開始時刻を基準とし、早いsleep復帰も再確認する。
                deadline = math.nextafter(started + INTERVAL, math.inf)
                while True:
                    remaining = deadline - time.perf_counter()
                    if remaining <= 0:
                        break
                    time.sleep(remaining)
        result = 0
    except _OperationFailed:
        pass
    except KeyboardInterrupt:
        logger.error("%sが中断されました。", phase)
    except Exception as exc:  # noqa: BLE001
        logger.error("%sに失敗しました: %s", phase, type(exc).__name__)
    finally:
        if task_no is not None:
            try:
                status, _ = client.increment.stop_increment_move(
                    task_no, timeout=TIMEOUT
                )
                if not _success(status):
                    logger.error(
                        "%sが成功しませんでした。status=%r", "StopIncrementMove", status
                    )
                    result = 1
            except KeyboardInterrupt:
                logger.error("StopIncrementMoveが中断されました。")
                result = 1
            except Exception as exc:  # noqa: BLE001
                logger.error("StopIncrementMoveに失敗しました: %s", type(exc).__name__)
                result = 1
        if off_needed:
            try:
                time.sleep(3)  # 少し待ってからサーボOFFを試みる
                status, _ = client.servo.power_off_servos(timeout=TIMEOUT)
                if not _success(status):
                    logger.error("%sが成功しませんでした。status=%r", "サーボOFF", status)
                    result = 1
                    logger.warning(
                        "サーボOFF後の状態は不明です。設備の状態を確認してください。"
                    )
            except KeyboardInterrupt:
                result = 1
                logger.error("サーボOFFが中断されました。")
                logger.warning(
                    "サーボOFF後の状態は不明です。設備の状態を確認してください。"
                )
            except Exception as exc:  # noqa: BLE001
                result = 1
                logger.error("サーボOFFに失敗しました: %s", type(exc).__name__)
                logger.warning(
                    "サーボOFF後の状態は不明です。設備の状態を確認してください。"
                )
    if result and off_needed:
        logger.warning("操作後の設備状態は不明です。設備の状態を確認してください。")
    return result


def main() -> int:
    """設定を検証し、増分移動と必要な後始末を実行する。

    Returns:
        int: 成功時は0、中断または失敗時は1。
    """
    setup_logging()
    logger.warning(
        "実行前に周囲の安全と遅延・途絶時のコントローラー動作を確認してください。"
        "事前ガードはインターロックではありません。"
        "Windows/Pythonと通信にリアルタイム保証はありません。"
    )
    try:
        group = _settings()
    except ValueError as exc:
        logger.error("設定不備: %s", exc)
        return 1

    client = None
    result = 1
    try:
        client = RCSClient()
        result = _run(client, group)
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
