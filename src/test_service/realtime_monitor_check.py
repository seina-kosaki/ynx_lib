import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.rcs_client import RCSClient
from src.client.types.position import PositionType, TorqueUnit
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
TIMEOUT = 30

# F5実行前に設備の値を設定する。全14 APIを記載順に実行する。
# 応答に秘密値を含めないこと。実機結果は利用者が判定する。
# GROUP_NO: int、制御グループ番号。TOOL_NO: int、直交取得のツール番号。単位なし。
GROUP_NO = 0
TOOL_NO = 2
# POS_TYPE: PositionTypeまたはその整数値。UNSPECIFIED=0、PULSE=1、ANGLE=2、
# BASE=3、ROBOT=4、USER=5、TOOL=6。TOOLの対応可否は装置による。
POS_TYPE = PositionType.BASE
# FRAME_AUX_NO: intまたはNone、座標フレーム番号。USER/TOOLで必須、単位なし。
FRAME_AUX_NO: int | None = None
# UNIT_TYPE: TorqueUnitまたはその整数値。UNSPECIFIED=0、NM=1、KGF_CM=2。
UNIT_TYPE = TorqueUnit.NM
# RATE: intまたはfloat、Hz、有限・float32範囲かつ250以下。
# COUNT: 正のint、各Streamで表示して終了する応答件数。timeoutは各Stream全体で5秒。
RATE = 1
COUNT = 3


def main() -> int:
    """各リアルタイム監視APIとストリームを順に実行する。

    Returns:
        int: 成功時は0、中断または処理済みの失敗時は1。
    """
    setup_logging()
    client = None
    try:
        client = RCSClient()
        monitor = client.monitor

        status, timestamp, position = monitor.get_pulse(
            group_no=GROUP_NO, timeout=TIMEOUT
        )
        logger.info("API: get_pulse / 応答型: GetPulseResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("position: list[int] = %r", position)

        stream = monitor.get_pulse_stream(group_no=GROUP_NO, rate=RATE, timeout=TIMEOUT)
        try:
            iterator = iter(stream)
            for _ in range(COUNT):
                status, timestamp, position = next(iterator)
                logger.info("API: get_pulse_stream / 応答型: GetPulseStreamResponse")
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("position: list[int] = %r", position)
        finally:
            stream.cancel()

        status, timestamp, axes_position = monitor.get_axes_pos(
            group_no=GROUP_NO, timeout=TIMEOUT
        )
        logger.info("API: get_axes_pos / 応答型: GetAxesPosResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("position: list[float] = %r", axes_position)

        axes_stream = monitor.get_axes_pos_stream(
            group_no=GROUP_NO, rate=RATE, timeout=TIMEOUT
        )
        try:
            axes_iterator = iter(axes_stream)
            for _ in range(COUNT):
                status, timestamp, axes_position = next(axes_iterator)
                logger.info(
                    "API: get_axes_pos_stream / 応答型: GetAxesPosStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("position: list[float] = %r", axes_position)
        finally:
            axes_stream.cancel()

        status, timestamp, axes_position, info = monitor.get_cartesian_pos(
            group_no=GROUP_NO,
            tool_no=TOOL_NO,
            pos_type=POS_TYPE,
            frame_aux_no=FRAME_AUX_NO,
            timeout=TIMEOUT,
        )
        logger.info("API: get_cartesian_pos / 応答型: GetCartesianPosResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("position: list[float] = %r", axes_position)
        logger.info("info: MonitorCartesianInfo = %r", info)

        cartesian_stream = monitor.get_cartesian_pos_stream(
            group_no=GROUP_NO,
            tool_no=TOOL_NO,
            pos_type=POS_TYPE,
            frame_aux_no=FRAME_AUX_NO,
            rate=RATE,
            timeout=TIMEOUT,
        )
        try:
            cartesian_iterator = iter(cartesian_stream)
            for _ in range(COUNT):
                status, timestamp, axes_position, info = next(cartesian_iterator)
                logger.info(
                    "API: get_cartesian_pos_stream / 応答型: GetCartesianPosStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("position: list[float] = %r", axes_position)
                logger.info("info: MonitorCartesianInfo = %r", info)
        finally:
            cartesian_stream.cancel()

        status, timestamp, position = monitor.get_feedback_pulse(
            group_no=GROUP_NO, timeout=TIMEOUT
        )
        logger.info("API: get_feedback_pulse / 応答型: GetFeedbackPulseResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("position: list[int] = %r", position)

        feedback_pulse_stream = monitor.get_feedback_pulse_stream(
            group_no=GROUP_NO, rate=RATE, timeout=TIMEOUT
        )
        try:
            feedback_pulse_iterator = iter(feedback_pulse_stream)
            for _ in range(COUNT):
                status, timestamp, position, feedback_pulse_info = next(feedback_pulse_iterator)
                logger.info(
                    "API: get_feedback_pulse_stream / 応答型: GetFeedbackPulseStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("position: list[int] = %r", position)
                logger.info("info: MonitorFeedbackPulseStreamInfo = %r", feedback_pulse_info)
        finally:
            feedback_pulse_stream.cancel()

        status, timestamp, axes_position = monitor.get_feedback_axes_pos(
            group_no=GROUP_NO, timeout=TIMEOUT
        )
        logger.info("API: get_feedback_axes_pos / 応答型: GetFeedbackAxesPosResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("position: list[float] = %r", axes_position)

        feedback_axes_stream = monitor.get_feedback_axes_pos_stream(
            group_no=GROUP_NO, rate=RATE, timeout=TIMEOUT
        )
        try:
            feedback_axes_iterator = iter(feedback_axes_stream)
            for _ in range(COUNT):
                status, timestamp, axes_position = next(feedback_axes_iterator)
                logger.info(
                    "API: get_feedback_axes_pos_stream / 応答型: GetFeedbackAxesPosStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("position: list[float] = %r", axes_position)
        finally:
            feedback_axes_stream.cancel()

        status, timestamp, axes_position, info = monitor.get_feedback_cartesian_pos(
            group_no=GROUP_NO,
            tool_no=TOOL_NO,
            pos_type=POS_TYPE,
            frame_aux_no=FRAME_AUX_NO,
            timeout=TIMEOUT,
        )
        logger.info(
            "API: get_feedback_cartesian_pos / 応答型: GetFeedbackCartesianPosResponse"
        )
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("position: list[float] = %r", axes_position)
        logger.info("info: MonitorCartesianInfo = %r", info)

        feedback_cartesian_stream = monitor.get_feedback_cartesian_pos_stream(
            group_no=GROUP_NO,
            tool_no=TOOL_NO,
            pos_type=POS_TYPE,
            frame_aux_no=FRAME_AUX_NO,
            rate=RATE,
            timeout=TIMEOUT,
        )
        try:
            feedback_cartesian_iterator = iter(feedback_cartesian_stream)
            for _ in range(COUNT):
                status, timestamp, axes_position, info = next(feedback_cartesian_iterator)
                logger.info(
                    "API: get_feedback_cartesian_pos_stream / 応答型: GetFeedbackCartesianPosStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("position: list[float] = %r", axes_position)
                logger.info("info: MonitorCartesianInfo = %r", info)
        finally:
            feedback_cartesian_stream.cancel()

        status, timestamp, trq = monitor.get_feedback_torque(
            group_no=GROUP_NO, unit_type=UNIT_TYPE, timeout=TIMEOUT
        )
        logger.info("API: get_feedback_torque / 応答型: GetFeedbackTorqueResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("trq: list[float] = %r", trq)

        torque_stream = monitor.get_feedback_torque_stream(
            group_no=GROUP_NO, unit_type=UNIT_TYPE, rate=RATE, timeout=TIMEOUT
        )
        try:
            torque_iterator = iter(torque_stream)
            for _ in range(COUNT):
                status, timestamp, trq = next(torque_iterator)
                logger.info(
                    "API: get_feedback_torque_stream / 応答型: GetFeedbackTorqueStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("trq: list[float] = %r", trq)
        finally:
            torque_stream.cancel()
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
    except StopIteration:
        logger.error("指定件数に達する前にストリームが終了しました。")
        return 1
    except Exception as exc:
        logger.error("予期しない失敗のため停止します: %s", type(exc).__name__)
        raise
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    sys.exit(main())
