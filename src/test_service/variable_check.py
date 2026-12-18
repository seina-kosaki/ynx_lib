import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.rcs_client import RCSClient
from src.client.types.position import CartesianPos, PosConfig, PositionType, PulsePos
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
TIMEOUT = 5

# F5実行前に設備の値を設定する。全24 APIを実行し、位置を含む変数を書き換える。
# 設備と周辺の安全を確認し、動作中には実行しない。応答に秘密値を含めないこと。
# NO: int、各種別の変数番号、単位なし。int32範囲。
NO = 99
# BYTE_VALUE: int、Byte Set値、uint32（0〜4294967295）、単位なし。
BYTE_VALUE = 20
# INTEGER_VALUE / DOUBLE_VALUE: int、各Set値、int32、単位なし。Doubleも整数。
INTEGER_VALUE = 3000
DOUBLE_VALUE = 10
# REAL_VALUE: intまたはfloat（bool不可）、Real Set値。有限値はfloat32範囲、非有限値は契約上許可。
REAL_VALUE = 10
# STRING_VALUE: str、String Set値、UTF-8で48バイト以下。秘密値は使用しない。
STRING_VALUE = "test"
# ROBOT_POSITION_TYPE: PositionType、PULSE/BASE/ROBOT/USER/TOOL。
# BASE_POSITION_TYPE: PositionType、PULSE/BASE。StationはPULSE固定で指定しない。
ROBOT_POSITION_TYPE = PositionType.BASE
BASE_POSITION_TYPE = PositionType.PULSE
# ROBOT_POSITION / BASE_POSITION: PulsePosまたはCartesianPos、各位置Set値。
# STATION_POSITION: PulsePos、Station位置Set値。
# PulsePos(pos=[各軸のint32パルス])。CartesianPos(pos=[x,y,z,rx,ry,rz],
# aux=補助軸, pos_config=PosConfig(...)) は6要素、並進mm・回転degree。
# PosConfigはside/elbow/flip/r180/t180/s180にboolを除くint32またはIntEnum、
# ex1/ex2にbool。posの6要素とauxはintまたはfloat（bool不可）。
# 詳細・値域は docs/contracts/ynx-variable-api.md と TargetControl契約を参照。
# ROBOT_POSITION = PulsePos(pos=[0, 0, 0, 0, 0, 0])
ROBOT_POSITION: PulsePos | CartesianPos = CartesianPos(
    pos=[0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    aux=0.0,
    pos_config=PosConfig(
        side=0, elbow=0, flip=0, r180=0, t180=0, s180=0, ex1=False, ex2=False
    ),
)
BASE_POSITION: PulsePos | CartesianPos = PulsePos(pos=[0, 0, 0, 0, 0, 0])
STATION_POSITION = PulsePos(pos=[0, 0, 0, 0, 0, 0])
# 利用時はROBOT_POSITION_TYPE/BASE_POSITION_TYPEをPositionType.BASEなど
# 対応する種別にし、各例をROBOT_POSITION/BASE_POSITIONへ設定する。
# 姿勢設定（enum欄0はUNSPECIFIED）は設備に合わせて確認する。
ROBOT_CARTESIAN_POSITION = CartesianPos(
    pos=[0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    aux=0.0,
    pos_config=PosConfig(
        side=0, elbow=0, flip=0, r180=0, t180=0, s180=0, ex1=False, ex2=False
    ),
)
BASE_CARTESIAN_POSITION = CartesianPos(
    pos=[0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    aux=0.0,
    pos_config=PosConfig(
        side=0, elbow=0, flip=0, r180=0, t180=0, s180=0, ex1=False, ex2=False
    ),
)
# TOOL_NO: int、Robot位置Setのツール番号、int32。FRAME_AUX_NO: intまたはNone、
# Robot位置Setの補助座標番号、int32、USERで必須。単位なし。
TOOL_NO = 2
FRAME_AUX_NO: int | None = None
# RATE: intまたはfloat、Hz、有限・float32範囲かつ250以下。
# COUNT: 正のint、各Streamで表示して終了する応答件数。timeoutは各Stream全体で5秒。
RATE = 10
COUNT = 3


def main() -> int:
    """各種変数の取得、ストリーム取得、設定を順に実行する。

    Returns:
        int: 成功時は0、中断または処理済みの失敗時は1。
    """
    setup_logging()
    client = None
    try:
        client = RCSClient()
        variables = client.variables

        status, timestamp, value = variables.get_byte_variable(no=NO, timeout=TIMEOUT)
        logger.info("API: get_byte_variable / 応答型: GetByteVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("value: int = %r", value)

        stream = variables.get_byte_variable_stream(no=NO, rate=RATE, timeout=TIMEOUT)
        try:
            iterator = iter(stream)
            for _ in range(COUNT):
                status, timestamp, value = next(iterator)
                logger.info(
                    "API: get_byte_variable_stream / 応答型: GetByteVariableStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("value: int = %r", value)
        finally:
            stream.cancel()

        status, timestamp = variables.set_byte_variable(
            no=NO, value=BYTE_VALUE, timeout=TIMEOUT
        )
        logger.info("API: set_byte_variable / 応答型: SetByteVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)

        status, timestamp, value = variables.get_integer_variable(
            no=NO, timeout=TIMEOUT
        )
        logger.info("API: get_integer_variable / 応答型: GetIntegerVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("value: int = %r", value)

        integer_stream = variables.get_integer_variable_stream(
            no=NO, rate=RATE, timeout=TIMEOUT
        )
        try:
            integer_iterator = iter(integer_stream)
            for _ in range(COUNT):
                status, timestamp, value = next(integer_iterator)
                logger.info(
                    "API: get_integer_variable_stream / 応答型: GetIntegerVariableStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("value: int = %r", value)
        finally:
            integer_stream.cancel()

        status, timestamp = variables.set_integer_variable(
            no=NO, value=INTEGER_VALUE, timeout=TIMEOUT
        )
        logger.info("API: set_integer_variable / 応答型: SetIntegerVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)

        status, timestamp, value = variables.get_double_variable(no=NO, timeout=TIMEOUT)
        logger.info("API: get_double_variable / 応答型: GetDoubleVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("value: int = %r", value)

        double_stream = variables.get_double_variable_stream(no=NO, rate=RATE, timeout=TIMEOUT)
        try:
            double_iterator = iter(double_stream)
            for _ in range(COUNT):
                status, timestamp, value = next(double_iterator)
                logger.info(
                    "API: get_double_variable_stream / 応答型: GetDoubleVariableStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("value: int = %r", value)
        finally:
            double_stream.cancel()

        status, timestamp = variables.set_double_variable(
            no=NO, value=DOUBLE_VALUE, timeout=TIMEOUT
        )
        logger.info("API: set_double_variable / 応答型: SetDoubleVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)

        status, timestamp, real_value = variables.get_real_variable(no=NO, timeout=TIMEOUT)
        logger.info("API: get_real_variable / 応答型: GetRealVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("value: float = %r", real_value)

        real_stream = variables.get_real_variable_stream(no=NO, rate=RATE, timeout=TIMEOUT)
        try:
            real_iterator = iter(real_stream)
            for _ in range(COUNT):
                status, timestamp, real_value = next(real_iterator)
                logger.info(
                    "API: get_real_variable_stream / 応答型: GetRealVariableStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("value: float = %r", real_value)
        finally:
            real_stream.cancel()

        status, timestamp = variables.set_real_variable(
            no=NO, value=REAL_VALUE, timeout=TIMEOUT
        )
        logger.info("API: set_real_variable / 応答型: SetRealVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)

        status, timestamp, string_value = variables.get_string_variable(no=NO, timeout=TIMEOUT)
        logger.info("API: get_string_variable / 応答型: GetStringVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("value: str = %r", string_value)

        string_stream = variables.get_string_variable_stream(no=NO, rate=RATE, timeout=TIMEOUT)
        try:
            string_iterator = iter(string_stream)
            for _ in range(COUNT):
                status, timestamp, string_value = next(string_iterator)
                logger.info(
                    "API: get_string_variable_stream / 応答型: GetStringVariableStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("value: str = %r", string_value)
        finally:
            string_stream.cancel()

        status, timestamp = variables.set_string_variable(
            no=NO, value=STRING_VALUE, timeout=TIMEOUT
        )
        logger.info("API: set_string_variable / 応答型: SetStringVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)

        status, timestamp, position, info = variables.get_robot_pos_variable(
            no=NO, timeout=TIMEOUT
        )
        logger.info("API: get_robot_pos_variable / 応答型: GetRobotPosVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("position: list[int] | list[float] | None = %r", position)
        logger.info(
            "info: RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo = %r", info
        )

        robot_stream = variables.get_robot_pos_variable_stream(
            no=NO, rate=RATE, timeout=TIMEOUT
        )
        try:
            robot_iterator = iter(robot_stream)
            for _ in range(COUNT):
                status, timestamp, position, info = next(robot_iterator)
                logger.info(
                    "API: get_robot_pos_variable_stream / 応答型: GetRobotPosVariableStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("position: list[int] | list[float] | None = %r", position)
                logger.info(
                    "info: RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo = %r",
                    info,
                )
        finally:
            robot_stream.cancel()

        status, timestamp = variables.set_robot_pos_variable(
            no=NO,
            position_type=ROBOT_POSITION_TYPE,
            position=ROBOT_POSITION,
            tool_no=TOOL_NO,
            frame_aux_no=FRAME_AUX_NO,
            timeout=TIMEOUT,
        )
        logger.info("API: set_robot_pos_variable / 応答型: SetRobotPosVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)

        status, timestamp, position, base_info = variables.get_base_pos_variable(
            no=NO, timeout=TIMEOUT
        )
        logger.info("API: get_base_pos_variable / 応答型: GetBasePosVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("position: list[int] | list[float] | None = %r", position)
        logger.info(
            "info: BaseCartesianInfo | BasePulseInfo | BaseUnselectedInfo = %r", base_info
        )

        base_stream = variables.get_base_pos_variable_stream(
            no=NO, rate=RATE, timeout=TIMEOUT
        )
        try:
            base_iterator = iter(base_stream)
            for _ in range(COUNT):
                status, timestamp, position, base_info = next(base_iterator)
                logger.info(
                    "API: get_base_pos_variable_stream / 応答型: GetBasePosVariableStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("position: list[int] | list[float] | None = %r", position)
                logger.info(
                    "info: BaseCartesianInfo | BasePulseInfo | BaseUnselectedInfo = %r",
                    base_info,
                )
        finally:
            base_stream.cancel()

        status, timestamp = variables.set_base_pos_variable(
            no=NO,
            position_type=BASE_POSITION_TYPE,
            position=BASE_POSITION,
            timeout=TIMEOUT,
        )
        logger.info("API: set_base_pos_variable / 応答型: SetBasePosVariableResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)

        status, timestamp, position, station_info = variables.get_station_pos_variable(
            no=NO, timeout=TIMEOUT
        )
        logger.info(
            "API: get_station_pos_variable / 応答型: GetStationPosVariableResponse"
        )
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("position: list[int] | None = %r", position)
        logger.info("info: StationPulseInfo | StationUnselectedInfo = %r", station_info)

        station_stream = variables.get_station_pos_variable_stream(
            no=NO, rate=RATE, timeout=TIMEOUT
        )
        try:
            station_iterator = iter(station_stream)
            for _ in range(COUNT):
                status, timestamp, position, station_info = next(station_iterator)
                logger.info(
                    "API: get_station_pos_variable_stream / 応答型: GetStationPosVariableStreamResponse"
                )
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("position: list[int] | None = %r", position)
                logger.info("info: StationPulseInfo | StationUnselectedInfo = %r", station_info)
        finally:
            station_stream.cancel()

        status, timestamp = variables.set_station_pos_variable(
            no=NO, position=STATION_POSITION, timeout=TIMEOUT
        )
        logger.info(
            "API: set_station_pos_variable / 応答型: SetStationPosVariableResponse"
        )
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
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
    except YNXValidationError as exc:
        logger.error("入力が契約に適合しません。設定値を確認してください: %s", exc)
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
