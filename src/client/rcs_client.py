"""
File: rcs_client.py
Author: Seina Kosaki
Adress: Seina.Kosaki@yaskawa.co.jp
Date: 2025-08-28
Version: 1.0.0
Description: YNXのACUにおけるRCSと通信するクライアント
"""

import logging
import os
import sys
from enum import Enum
from typing import Annotated, Any

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pydantic import Field, field_validator, model_validator
from pydantic.dataclasses import dataclass

from gen import (
    alarm_api_pb2,
    alarm_api_pb2_grpc,
    io_api_pb2,
    io_api_pb2_grpc,
    job_control_pb2,
    job_control_pb2_grpc,
    mode_get_pb2,
    mode_get_pb2_grpc,
    monitor_api_pb2,
    monitor_api_pb2_grpc,
    motion_api_pb2,
    motion_api_pb2_grpc,
    position_types_pb2,
    variable_api_pb2,
    variable_api_pb2_grpc,
)

logger = logging.getLogger(__name__)

class Mode(str, Enum):
    """動作モードを表す列挙型。各値は制御対象の種類を示す"""

    PULSE = "pulse"  # パルス制御
    ANGLE = "angle"  # 角度制御
    BASE = "base"  # ベース座標系
    ROBOT = "robot"  # ロボット座標系
    USER = "user"  # ユーザー座標系
    TOOL = "tool"  # ツール座標系


@dataclass
class CartesianPos:
    """直交座標系の位置と姿勢を表すデータ構造"""

    mode: Mode  # 使用する座標系モード
    x: float  # X位置(mm)
    y: float  # Y位置(mm)
    z: float  # Z位置(mm)
    rx: float  # X軸回転(deg)
    ry: float  # Y軸回転(deg)
    rz: float  # Z軸回転(deg)

    @field_validator("mode")
    @classmethod
    def validate_mode(cls, v: Mode) -> Mode:
        """modeフィールドのバリデーションを行う"""
        if v not in {Mode.BASE, Mode.ROBOT, Mode.USER, Mode.TOOL}:
            raise ValueError(f"Invalid mode for CartesianPos: {v}")
        return v


@dataclass
class PulsePos:
    """パルス単位での軸位置を表す構造体"""

    mode: Mode  # モードは必ず Mode.PULSE
    S: int  # S軸のパルス値
    L: int  # L軸のパルス値
    U: int  # U軸のパルス値
    R: int  # R軸のパルス値
    B: int  # B軸のパルス値
    T: int  # T軸のパルス値

    @field_validator("mode")
    @classmethod
    def validate_mode(cls, v: Mode) -> Mode:
        """modeがPULSEであることを検証する"""
        if v != Mode.PULSE:
            raise ValueError(f"Invalid mode for PulsePos: {v}")
        return v


@dataclass
class AxesPos:
    """角度単位での軸位置を表す構造体"""

    mode: str  # モードは Mode.ANGLE を期待
    S: float  # S軸の角度(deg)
    L: float  # L軸の角度(deg)
    U: float  # U軸の角度(deg)
    R: float  # R軸の角度(deg)
    B: float  # B軸の角度(deg)
    T: float  # T軸の角度(deg)

    @field_validator("mode")
    @classmethod
    def validate_mode(cls, v: str) -> str:
        """modeがANGLEであることを検証する"""
        if v != Mode.ANGLE:
            raise ValueError(f"Invalid mode for AxesPos: {v}")
        return v


@dataclass
class SpeedAttr:
    """移動速度属性を表す構造体。vjは補間速度、vとvrは排他指定"""

    vj: Annotated[float, Field(ge=0.0, le=100.0)] | None = None  # 補間速度
    v: Annotated[float, Field(ge=0.0, le=1200.0)] | None = None  # 制御点速度
    vr: Annotated[float, Field(ge=0.0, le=300.0)] | None = None  # 姿勢角速度

    @model_validator(mode="after")
    def check_exclusive_v_vr(self) -> None:
        """v と vr の排他性チェック"""
        if self.v is not None and self.vr is not None:
            raise ValueError(
                "v または vr のどちらか一方のみを指定し、かつ必ず一方は指定してください"
            )


class PosType(Enum):
    """位置指定の種類を表す列挙型"""

    PULSE = 1  # パルス単位
    ANGLE = 2  # 角度単位
    BASE = 3  # ベース座標系
    ROBOT = 4  # ロボット座標系
    USER = 5  # ユーザー座標系
    TOOL = 6  # ツール座標系


class TorqueUnitType(Enum):
    """トルクの単位を表す列挙型"""

    PERCENTAGE = 1  # パーセンテージ(%)
    NEWTON_METER = 2  # ニュートンメートル(Nm)


class BlendingControl(Enum):
    """ブレンディング制御の種類を表す列挙型"""

    DEFAULT = 1  # 通常のブレンディング
    PL = 2  # PL方式


class RCSClient:
    """
    Robot Control Serviceと通信するためのクライアント
    """

    def __init__(self) -> None:
        """
        RCSとの接続
        各APIのインスタンス化
        """
        self.server_address = "192.168.1.253:50300"
        self.channel = grpc.insecure_channel(
            self.server_address,
            options=[
                ("grpc.max_send_message_length", -1),
                ("grpc.max_receive_message_length", -1),
            ],
        )

        try:
            grpc.channel_ready_future(self.channel).result(timeout=5)
            logger.info("✅ gRPCチャンネルは接続されています")
        except grpc.FutureTimeoutError:
            logger.info("❌ gRPCチャンネルは接続できません（タイムアウト）")

        # 各APIをインスタンス化して属性として保持
        self.alarm = AlarmControlAPI(self.channel)
        # self.file = FileAccessAPI(self.channel)
        self.io = IOServiceAPI(self.channel)
        self.job = JobControlAPI(self.channel)
        self.mode = ModeGetAPI(self.channel)
        self.monitor = MonitorAPI(self.channel)
        self.motion = MotionControlAPI(self.channel)
        # self.system = SystemInfoAPI(self.channel)
        self.variable = VariableAPI(self.channel)
        self.increment = IncrementMoveAPI(self.channel)
        self.servo = ServoPowerControlAPI(self.channel)
        self.target = TargetControlAPI(self.channel)


class AlarmControlAPI:
    """
    ロボットコントローラのアラームを制御可能
    """

    def __init__(self, channel: grpc.Channel):
        """APIのstubを初期化

        Args:
            channel (grpc.Channel): RCSClientより取得したchannel
        """
        self.stub = alarm_api_pb2_grpc.AlarmControlServiceStub(channel)

    def clear_alarm_error(self) -> str:
        """
            アラームエラーをクリアする。
        Args:

        gRPC:
            stub.ClearAlarmError(request: ClearAlarmErrorRequest) -> ClearAlarmErrorResponse
            ClearAlarmErrorRequest:
                空
            ClearAlarmErrorResponse:
                timestamp
                status

        Returns:
            status (str): ステータス名
        """
        request = alarm_api_pb2.ClearAlarmErrorRequest()
        response = self.stub.ClearAlarmError(request)

        status = alarm_api_pb2.ClearAlarmErrorResponse.Status.Name(response.status)

        return status

    def get_alarm_error(self) -> tuple[str, list[Any], list[Any]]:
        """
            アラームエラー情報を取得する。
        Args:

        gRPC:
            stub.GetAlarmError(request: GetAlarmErrorRequest) -> GetAlarmErrorResponse
            GetAlarmErrorRequest:
                空
            GetAlarmErrorResponse
                timestamp
                errors
                alarms
                status

        Returns:
            status (str): ステータス名
            alarms (list):アラーム内容
            errors (list):エラー内容
        """
        request = alarm_api_pb2.GetAlarmErrorRequest()
        response = self.stub.GetAlarmError(request)

        status = alarm_api_pb2.GetAlarmErrorResponse.Status.Name(response.status)

        errors = [
            {
                "code": err.code,
                "message": err.message,
                "control_group": err.control_group,
                "sub_code": err.sub_code,
                "sub_code_type": err.sub_code_type,
                "sub_code_text": err.sub_code_text,
                "date": err.date,
            }
            for err in response.errors
        ]

        alarms = [
            {
                "code": alarm.code,
                "message": alarm.message,
                "control_group": alarm.control_group,
                "sub_code": alarm.sub_code,
                "sub_code_type": alarm.sub_code_type,
                "sub_code_text": alarm.sub_code_text,
                "optional_text": alarm.optional_text,
                "date": alarm.date,
            }
            for alarm in response.alarms
        ]

        return status, errors, alarms

    # 未デバッグ
    # def set_alarm(self, alarm_code: int, message: str):
    #     request = alarm_api_pb2.SetAlarmRequest(alarm_code=alarm_code,
    #                                             alarm_message=message,
    #                                             sub_code=0)
    #     response = self.stub.SetAlarm(request)
    #     return response


# 未デバッグ
# class FileAccessAPI:
#     def __init__(self, channel):
#         self.stub = file_api_pb2_grpc.FileAccessServiceStub(channel)

#     def read_tool(self):
#         request = file_api_pb2.ReadToolRequest()
#         response = self.stub.ReadTool(request)
#         print(f"[ReadTool] timestamp: {response.timestamp}")
#         print(f"[ReadTool] tool_data: {response.tool_data}")
#         print(f"[ReadTool] status: {response.status}")
#         return response

#     def read_tool_center_point(self):
#         request = file_api_pb2.ReadToolCenterPointRequest()
#         response = self.stub.ReadToolCenterPoint(request)
#         print(f"[ReadToolCenterPoint] timestamp: {response.timestamp}")
#         print(f"[ReadToolCenterPoint] tcp_data: {response.tcp_data}")
#         print(f"[ReadToolCenterPoint] status: {response.status}")
#         return response
#     def read_tool_load(self):
#         request = file_api_pb2.ReadToolLoadRequest()
#         response = self.stub.ReadToolLoad(request)
#         print(f"[ReadToolLoad] timestamp: {response.timestamp}")
#         print(f"[ReadToolLoad] load_data: {response.load_data}")
#         print(f"[ReadToolLoad] status: {response.status}")
#         return response

#     def read_user_frame(self):
#         request = file_api_pb2.ReadUserFrameRequest()
#         response = self.stub.ReadUserFrame(request)
#         print(f"[ReadUserFrame] timestamp: {response.timestamp}")
#         print(f"[ReadUserFrame] frame_data: {response.frame_data}")
#         print(f"[ReadUserFrame] status: {response.status}")
#         return response

#     def write_user_frame(self, frame_data):
#         request = file_api_pb2.WriteUserFrameRequest(frame_data=frame_data)
#         response = self.stub.WriteUserFrame(request)
#         print(f"[WriteUserFrame] timestamp: {response.timestamp}")
#         print(f"[WriteUserFrame] status: {response.status}")
#         return response

#     def read_interference_area(self):
#         request = file_api_pb2.ReadInterferenceAreaRequest()
#         response = self.stub.ReadInterferenceArea(request)
#         print(f"[ReadInterferenceArea] timestamp: {response.timestamp}")
#         print(f"[ReadInterferenceArea] areas: {response.areas}")
#         print(f"[ReadInterferenceArea] status: {response.status}")
#         return response

#     def write_interference_area(self, areas):
#         request = file_api_pb2.WriteInterferenceAreaRequest(areas=areas)
#         response = self.stub.WriteInterferenceArea(request)
#         print(f"[WriteInterferenceArea] timestamp: {response.timestamp}")
#         print(f"[WriteInterferenceArea] status: {response.status}")
#         return response

#     def clear_interference_area(self, file_no: int):
#         request = file_api_pb2.ClearInterferenceAreaRequest(file_no=file_no)
#         response = self.stub.ClearInterferenceArea(request)
#         print(f"[ClearInterferenceArea] timestamp: {response.timestamp}")
#         print(f"[ClearInterferenceArea] status: {response.status}")
#         return response


class IOServiceAPI:
    """
    IOServiceにより、ロボットコントローラの入力信号および
    出力信号のステータスを設定または取得することが可能です
    """

    def __init__(self, channel: grpc.Channel):
        """APIのstubを初期化

        Args:
            channel (grpc.Channel): RCSClientより取得したchannel
        """
        self.stub = io_api_pb2_grpc.IOServiceStub(channel)

    def get_io_status(self, addresses: int) -> tuple[str, list[Any]]:
        """
            入力／出力のステータスが取得されます
        Args:
            addresses(List[int])

        gRPC:
            stub.GetIOStatus(request: GetIOStatusRequest) -> GetIOStatusResponse
            GetIOStatusRequest:
                group_no (int32): 制御グループ番号
            GetIOStatusResponse
                timestamp
                io_response
                status

        Returns:
            value
            status

        取得可能なアドレス:
            10-5127         汎用入力#00010~#05127
            10010-15127     汎用出力#10010~#15127
            20010-25127     外部入力#20010~#25127
            30010-35127     外部出力#30010~#35127
            40010-41607     専用入力#40010~#41607
            50010-53007     専用出力#50010~#53007
            60010-60647     インターフェースパネル#60010~#60647
            70010-79997     補助リレー#70010~#79997
            80010-80647     制御入力#80010~#80647
            82010-82207     疑似入力#82010~#82207
            27010-29567     ネットワーク入力#27010~#29567
            37010-39567     ネットワーク出力#37010~#39567
            1000000-1000999 レジスタ#1000000~#1000999
        """
        # if not isinstance(addresses, list):
        #     raise TypeError("Input must be a list.")

        # if not all(isinstance(n, int) for n in addresses):
        #     raise TypeError("All elements in the list must be integers.")
        if isinstance(addresses, int):
            addresses = [addresses]

        request = io_api_pb2.GetIOStatusRequest(addresses=addresses)
        response = self.stub.GetIOStatus(request)

        status = io_api_pb2.GetIOStatusResponse.Status.Name(response.status)

        value = [io.value for io in response.io_response]

        return status, value[0]

    # 未デバッグ
    # def get_io_status_stream(self):
    #     request = io_api_pb2.GetIOStatusStreamRequest()
    #     for response in self.stub.GetIOStatusStream(request):
    #         pass

    def set_io_status(self, address: int, value: int) -> str:
        """
            出力のステータスが設定されます
        Args:
            addresses(int)
            value(int)

        gRPC:
            stub.SetIOStatus(request: SetIOStatusReques) -> SetIOStatusResponse
            SetIOStatusReques:
                io_request:
                    address(int)
                    value(int)
            SetIOStatusResponse
                timestamp
                set_num
                status
        Returns:
            status

        書き込み可能なアドレス:
            10010-15127     汎用出力#10010~#15127
            60010-60647     インターフェースパネル#60010~#60647
            27010-29567     ネットワーク入力#27010~#29567
            1000000-1000559 レジスタ#1000000~#1000559
        """
        if not isinstance(address, int):
            raise TypeError("Input addresses must be a int.")

        if not isinstance(value, int):
            raise TypeError("Input value must be a int.")

        if value not in (0, 1):
            raise ValueError("value は 0 または 1 でなければなりません")

        io_requests = io_api_pb2.IORequest(address=address, value=value)
        request = io_api_pb2.SetIOStatusRequest(io_request=[io_requests])
        response = self.stub.SetIOStatus(request)

        status = io_api_pb2.SetIOStatusResponse.Status.Name(response.status)

        return status


class JobControlAPI:
    """
    JOBの管理
    """

    def __init__(self, channel: grpc.Channel):
        """APIのstubを初期化

        Args:
            channel (grpc.Channel): RCSClientより取得したchannel
        """
        self.stub = job_control_pb2_grpc.JobControlServiceStub(channel)

    def start_job(self, job_name: str) -> str:
        """
            ロボットコントローラのジョブ開始

        Args:
            job_name(str):job名称

        gRPC:
            stub.JobStart(request: JobStartRequest) -> JobStartResponse
             JobStartRequest:
                job_name(str)
                line_no(int)
            JobStartResponse
                timestamp
                status

        Returns:
            status

        """
        if not isinstance(job_name, str):
            raise TypeError("Input must be a str. ")

        request = job_control_pb2.JobStartRequest(job_name=job_name, line_no=0)
        response = self.stub.JobStart(request)

        status = job_control_pb2.JobStartResponse.Status.Name(response.status)

        return status

    def wait_for_job_end(self, task_no: int = 0) -> str:
        """
            ロボットコントローラのジョブ終了の待機。

        Args:
            task_no(int):タスク番号

        gRPC:
            stub.JobStart(request:  WaitForJobEndRequest) ->  WaitForJobEndResponse
              WaitForJobEndRequest:
                task_no(int)
                wait_time(int)
            WaitForJobEndResponse
                timestamp
                status

        Returns:
            status

        """
        request = job_control_pb2.WaitForJobEndRequest(task_no=task_no, wait_time=-1)
        response = self.stub.WaitForJobEnd(request)

        status = job_control_pb2.WaitForJobEndResponse.Status.Name(response.status)

        return status


class ModeGetAPI:
    """
    ロボットコントローラのモードが取得されます
    """

    def __init__(self, channel: grpc.Channel):
        """APIのstubを初期化

        Args:
            channel (grpc.Channel): RCSClientより取得したchannel
        """
        self.stub = mode_get_pb2_grpc.ModeGetServiceStub(channel)

    def get_mode(self) -> tuple[str, int, int]:
        """
            ロボットコントローラのモードが取得されます

        Args:
        gRPC:
            stub.GetSecurityMode(request:   GetModeRequest) ->   GetModeResponse
               GetModeRequest:
                task_no(int)
                wait_time(int)
            GetModeResponse
                timestamp
                mode
                remote
                status

        Returns:
            mode
            remote
            status

        """
        request = mode_get_pb2.GetModeRequest()
        response = self.stub.GetMode(request)

        status = mode_get_pb2.GetModeResponse.Status.Name(response.status)
        remote = response.remote
        mode = mode_get_pb2.GetModeResponse.Mode.Name(response.mode)

        return status, remote, mode

    # 未デバッグ
    # def get_security_mode(self):
    #     request = mode_get_pb2.GetSecurityModeRequest()
    #     response = self.stub.GetSecurityMode(request)
    #     print(f"[GetSecurityMode] security_mode: {response.security_mode}, status: {response.status}")
    #     return response


class MonitorAPI:
    """ロボットコントローラから送信された値を監視"""

    def __init__(self, channel: grpc.Channel):
        """APIのstubを初期化

        Args:
            channel (grpc.Channel): RCSClientより取得したchannel
        """
        self.stub = monitor_api_pb2_grpc.RealtimeMonitorServiceStub(channel)

    def get_cartesian_pos(
        self,
        group_no: int,
        tool_no: int,
        pos_type: PosType,
        frame_aux_no: int | None = None,
    ) -> tuple[str, CartesianPos, int]:
        """
        現在の指令直交位置値が一度、取得されます

        Args:
            group_no (int): 制御グループ。gRPCリクエストの `no` フィールドに対応。
            tool_no(int) : ツール番号
            pos_type(PosType):取得する座標系
            frame_aux_no(Optional[int]):ユーザ座標系を使用する際に設定が必要

        gRPC:
            stub.GetCartesianPos(request: GetCartesianPosRequest) -> GetCartesianPosResponse

            GetCartesianPosRequest:
                no (int32): 制御グループ
                tool_no(int32):ツール番号
                pos_type(PoseType):POS_TYPE_BASE、POS_TYPE_ROBOT、およびPOS_TYPE_USERがサポートされています。
                frame_aux_no(int32): pos_typeがPOS_TYPE_USERまたはPOS_TYPE_TOOLの場合に必要です

            GetCartesianPosResponse:
                timestamp
                cartesian_pos
                status
                tool_no
        Returns:
            status (str): ステータス名(enumの文字列)
            pose(CartesianPos):
            tool_no(int):
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(tool_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(pos_type, PosType):
            raise TypeError("pos_type must be an instance of PosType Enum.")

        if frame_aux_no is not None and not isinstance(frame_aux_no, int):
            raise TypeError("Input must be an int or None.")

        request = monitor_api_pb2.GetCartesianPosRequest(
            group_no=group_no,
            tool_no=tool_no,
            pos_type=pos_type.value,
            frame_aux_no=frame_aux_no,
        )
        response = self.stub.GetCartesianPos(request)

        status = monitor_api_pb2.GetCartesianPosResponse.Status.Name(response.status)

        pos = response.cartesian_pos.pos.point
        orient = response.cartesian_pos.pos.orient
        pose = CartesianPos(
            mode=Mode.ROBOT,
            x=pos.x,
            y=pos.y,
            z=pos.z,
            rx=orient.rx,
            ry=orient.ry,
            rz=orient.rz,
        )

        tool_no = response.tool_no

        return status, pose, tool_no

    def get_pulse(self, group_no: int) -> tuple[str, PulsePos]:
        """
        現在の指令パルス値を一度、取得します。

        Args:
            group_no (int): 制御グループ番号

        gRPC:
            stub.GetPulse(request: GetPulseRequest) -> GetPulseResponse
            GetPulseRequest:
                group_no (int32): 制御グループ番号
            GetPulseResponse:
                timestamp
                pulse_pos
                status

        Returns:
            status (str): ステータス名(enumの文字列)
            pulse_pos (PulsePos): パルス位置情報
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        request = monitor_api_pb2.GetPulseRequest(group_no=group_no)
        response = self.stub.GetPulse(request)

        status = monitor_api_pb2.GetPulseResponse.Status.Name(response.status)
        pulse = response.pulse_pos.pos
        pulse_pos = PulsePos(
            mode=Mode.PULSE,
            S=pulse[0],
            L=pulse[1],
            U=pulse[2],
            R=pulse[3],
            B=pulse[4],
            T=pulse[5],
        )

        return status, pulse_pos

    def get_axes_pos(self, group_no: int) -> tuple[str, AxesPos]:
        """
        現在の指令軸位置(角度)を一度、取得します。

        Args:
            group_no (int): 制御グループ番号

        gRPC:
            stub.GetAxesPos(request: GetAxesPosRequest) -> GetAxesPosResponse
            GetAxesPosRequest:
                group_no (int32): 制御グループ番号
            GetAxesPosResponse:
                timestamp
                axes_pos
                status

        Returns:
            status (str): ステータス名(enumの文字列)
            axes_pos (AxesPos): 軸位置情報
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        request = monitor_api_pb2.GetAxesPosRequest(group_no=group_no)
        response = self.stub.GetAxesPos(request)

        status = monitor_api_pb2.GetAxesPosResponse.Status.Name(response.status)
        axes = response.axes_pos.pos
        axes_pos = AxesPos(
            mode=Mode.ANGLE,
            S=axes[0],
            L=axes[1],
            U=axes[2],
            R=axes[3],
            B=axes[4],
            T=axes[5],
        )

        return status, axes_pos

    def get_feedback_pulse(self, group_no: int) -> tuple[str, PulsePos]:
        """
        現在のフィードバックパルス値を一度、取得します。

        Args:
            group_no (int): 制御グループ番号

        gRPC:
            stub.GetFeedbackPulse(request: GetFeedbackPulseRequest) -> GetFeedbackPulseResponse
            GetFeedbackPulseRequest:
                group_no (int32): 制御グループ番号
            GetFeedbackPulseResponse:
                timestamp
                pulse_pos
                status

        Returns:
            status (str): ステータス名(enumの文字列)
            pulse_pos (PulsePos): パルス位置情報
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        request = monitor_api_pb2.GetFeedbackPulseRequest(group_no=group_no)
        response = self.stub.GetFeedbackPulse(request)

        status = monitor_api_pb2.GetFeedbackPulseResponse.Status.Name(response.status)
        pulse = response.pulse_pos.pos
        pulse_pos = PulsePos(
            mode=Mode.PULSE,
            S=pulse[0],
            L=pulse[1],
            U=pulse[2],
            R=pulse[3],
            B=pulse[4],
            T=pulse[5],
        )
        return status, pulse_pos

    def get_feedback_axes_pos(self, group_no: int) -> tuple[str, AxesPos]:
        """
        現在のフィードバック軸位置(角度)を一度、取得します。

        Args:
            group_no (int): 制御グループ番号

        gRPC:
            stub.GetFeedbackAxesPos(request: GetFeedbackAxesPosRequest) -> GetFeedbackAxesPosResponse
            GetFeedbackAxesPosRequest:
                group_no (int32): 制御グループ番号
            GetFeedbackAxesPosResponse:
                timestamp
                axes_pos
                status

        Returns:
            status (str): ステータス名(enumの文字列)
            axes_pos (AxesPos): 軸位置情報
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        request = monitor_api_pb2.GetFeedbackAxesPosRequest(group_no=group_no)
        response = self.stub.GetFeedbackAxesPos(request)

        status = monitor_api_pb2.GetFeedbackAxesPosResponse.Status.Name(response.status)
        axes = response.axes_pos.pos
        axes_pos = AxesPos(
            mode=Mode.ANGLE,
            S=axes[0],
            L=axes[1],
            U=axes[2],
            R=axes[3],
            B=axes[4],
            T=axes[5],
        )
        return status, axes_pos

    def get_feedback_cartesian_pos(
        self,
        group_no: int,
        tool_no: int,
        pos_type: PosType,
        frame_aux_no: int | None = None,
    ) -> tuple[str, CartesianPos, int]:
        """
        現在のフィードバック直交位置を一度、取得します。

        Args:
            group_no (int): 制御グループ番号
            tool_no (int): ツール番号
            pos_type: PosType(BASE, ROBOT, USER)
            frame_aux_no (int, optional): USERまたはTOOLの場合に必要

        gRPC:
            stub.GetFeedbackCartesianPos(request: GetFeedbackCartesianPosRequest) -> GetFeedbackCartesianPosResponse
            GetFeedbackCartesianPosRequest:
                group_no (int32)
                tool_no (int32)
                pos_type (PosType)
                frame_aux_no (int32)
            GetFeedbackCartesianPosResponse:
                timestamp
                cartesian_pos
                status
                tool_no

        Returns:
            status (str): ステータス名(enumの文字列)
            pose (CartesianPos): 直交位置情報
            tool_no (int): ツール番号
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(tool_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(pos_type, PosType):
            raise TypeError("pos_type must be an instance of PosType Enum.")

        if frame_aux_no is not None and not isinstance(frame_aux_no, int):
            raise TypeError("Input must be an int or None.")

        request = monitor_api_pb2.GetFeedbackCartesianPosRequest(
            group_no=group_no,
            tool_no=tool_no,
            pos_type=pos_type.value,
            frame_aux_no=frame_aux_no,
        )
        response = self.stub.GetFeedbackCartesianPos(request)

        status = monitor_api_pb2.GetFeedbackCartesianPosResponse.Status.Name(
            response.status
        )
        pos = response.cartesian_pos.pos.point
        orient = response.cartesian_pos.pos.orient
        pose = CartesianPos(
            mode=Mode.ROBOT,
            x=pos.x,
            y=pos.y,
            z=pos.z,
            rx=orient.rx,
            ry=orient.ry,
            rz=orient.rz,
        )

        return status, pose, response.tool_no

    def get_feedback_torque(
        self, group_no: int, unit_type: TorqueUnitType
    ) -> tuple[str, list[Any]]:
        """
        現在のフィードバックトルク値を一度、取得します。

        Args:
            group_no (int): 制御グループ番号
            unit_type: TorqueUnitType(PERCENTAGE, NEWTON_METER)

        gRPC:
            stub.GetFeedbackTorque(request: GetFeedbackTorqueRequest) -> GetFeedbackTorqueResponse
            GetFeedbackTorqueRequest:
                group_no (int32)
                unit_type (TorqueUnitType)
            GetFeedbackTorqueResponse:
                timestamp
                status
                trq (List[float])

        Returns:
            status (str): ステータス名(enumの文字列)
            trq (List[float]): トルク値のリスト
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(unit_type, TorqueUnitType):
            raise TypeError("pos_type must be an instance of TorqueUnitType Enum.")

        request = monitor_api_pb2.GetFeedbackTorqueRequest(
            group_no=group_no, unit_type=unit_type.value
        )
        response = self.stub.GetFeedbackTorque(request)

        status = monitor_api_pb2.GetFeedbackTorqueResponse.Status.Name(response.status)

        return status, list(response.trq)

    def get_cartesian_pos_stream(
        self,
        group_no: int,
        tool_no: int,
        pos_type: PosType,
        rate: float,
        frame_aux_no: int | None = None,
    ) -> None:
        """
        現在の指令直交位置値をストリームで取得されます:

        Args:
            group_no (int): 制御グループ。gRPCリクエストの `no` フィールドに対応。
            tool_no(int) : ツール番号
            pos_type(PosType) : 取得する座標系
            rate (float): 更新周期(秒)
            frame_aux_no(Optional[int]) : ユーザ座標系を使用する際に設定が必要
        gRPC:
            stub.GetCartesianPosStream(request: GetCartesianPosStreamRequest) -> GetCartesianPosStreamResponse

            GetCartesianPosStreamRequest:
                no (int32): 制御グループ
                tool_no(int32):ツール番号
                pos_type(PoseType):POS_TYPE_BASE、POS_TYPE_ROBOT、およびPOS_TYPE_USERがサポートされています。
                frame_aux_no(int32): pos_typeがPOS_TYPE_USERまたはPOS_TYPE_TOOLの場合に必要です

            GetCartesianPosStreamResponse:
                timestamp
                cartesian_pos
                status
                tool_no
        Returns:
            status (str): ステータス名(enumの文字列)
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(tool_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(pos_type, PosType):
            raise TypeError("pos_type must be an instance of PosType Enum.")

        if not isinstance(rate, float):
            raise TypeError("Input must be a float.")

        if frame_aux_no is not None and not isinstance(frame_aux_no, int):
            raise TypeError("Input must be an int or None.")

        request = monitor_api_pb2.GetCartesianPosStreamRequest(
            group_no=group_no,
            tool_no=tool_no,
            pos_type=pos_type.value,
            frame_aux_no=frame_aux_no,
            rate=rate,
        )

        for response in self.stub.GetCartesianPosStream(request):
            status = response.Status.Name(response.status)

            pos = response.cartesian_pos.pos.point
            orient = response.cartesian_pos.pos.orient
            pose = CartesianPos(
                mode=Mode.ROBOT,
                x=pos.x,
                y=pos.y,
                z=pos.z,
                rx=orient.rx,
                ry=orient.ry,
                rz=orient.rz,
            )

            tool_no = response.tool_no

    def get_pulse_stream(self, group_no: int, rate: float) -> None:
        """
        指令パルス値をストリームで取得します。

        Args:
            group_no (int): 制御グループ番号
            rate (float): 更新周期(秒)

        gRPC:
            stub.GetPulseStream(request: GetPulseStreamRequest) -> stream GetPulseStreamResponse

        Returns:
            generator: (status (str), PulsePos)
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(rate, int):
            raise TypeError("Input must be a int.")

        request = monitor_api_pb2.GetPulseStreamRequest(group_no=group_no, rate=rate)
        for response in self.stub.GetPulseStream(request):
            status = monitor_api_pb2.GetPulseStreamResponse.Status.Name(response.status)
            pulse = response.pulse_pos.pos
            pulse_pos = PulsePos(
                mode=Mode.PULSE,
                S=pulse[0],
                L=pulse[1],
                U=pulse[2],
                R=pulse[3],
                B=pulse[4],
                T=pulse[5],
            )

    def get_axes_pos_stream(self, group_no: int, rate: float) -> None:
        """
        指令軸位置(角度)をストリームで取得します。

        Args:
            group_no (int): 制御グループ番号
            rate (float): 更新周期(秒)

        gRPC:
            stub.GetAxesPosStream(request: GetAxesPosStreamRequest) -> stream GetAxesPosStreamResponse

        Returns:
            generator: (status (str), AxesPos)
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(rate, int):
            raise TypeError("Input must be a int.")

        request = monitor_api_pb2.GetAxesPosStreamRequest(group_no=group_no, rate=rate)
        for response in self.stub.GetAxesPosStream(request):
            status = monitor_api_pb2.GetAxesPosStreamResponse.Status.Name(
                response.status
            )
            axes = response.axes_pos.pos
            axes_pos = AxesPos(
                mode=Mode.ANGLE,
                S=axes[0],
                L=axes[1],
                U=axes[2],
                R=axes[3],
                B=axes[4],
                T=axes[5],
            )
            print(axes_pos)

    def get_feedback_pulse_stream(self, group_no: int, rate: float) -> None:
        """
        フィードバックパルス値をストリームで取得します。

        Args:
            group_no (int): 制御グループ番号
            rate (float): 更新周期(秒)

        gRPC:
            stub.GetFeedbackPulseStream(request: GetFeedbackPulseStreamRequest) -> stream GetFeedbackPulseStreamResponse

        Returns:
            generator: (status (str), PulsePos)
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(rate, int):
            raise TypeError("Input must be a int.")

        request = monitor_api_pb2.GetFeedbackPulseStreamRequest(
            group_no=group_no, rate=rate
        )
        for response in self.stub.GetFeedbackPulseStream(request):
            status = monitor_api_pb2.GetFeedbackPulseStreamResponse.Status.Name(
                response.status
            )
            pulse = response.pulse_pos.pos
            pulse_pos = PulsePos(
                mode=Mode.PULSE,
                S=pulse[0],
                L=pulse[1],
                U=pulse[2],
                R=pulse[3],
                B=pulse[4],
                T=pulse[5],
            )

    def get_feedback_axes_pos_stream(self, group_no: int, rate: float) -> None:
        """
        フィードバック軸位置(角度)をストリームで取得します。

        Args:
            group_no (int): 制御グループ番号
            rate (float): 更新周期(秒)

        gRPC:
            stub.GetFeedbackAxesPosStream(request: GetFeedbackAxesPosStreamRequest) -> stream GetFeedbackAxesPosStreamResponse

        Returns:
            generator: (status (str), AxesPos)
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(rate, int):
            raise TypeError("Input must be a int.")

        request = monitor_api_pb2.GetFeedbackAxesPosStreamRequest(
            group_no=group_no, rate=rate
        )
        for response in self.stub.GetFeedbackAxesPosStream(request):
            status = monitor_api_pb2.GetFeedbackAxesPosStreamResponse.Status.Name(
                response.status
            )
            axes = response.axes_pos.pos
            axes_pos = AxesPos(
                mode=Mode.ANGLE,
                S=axes[0],
                L=axes[1],
                U=axes[2],
                R=axes[3],
                B=axes[4],
                T=axes[5],
            )

    def get_feedback_cartesian_pos_stream(
        self,
        group_no: int,
        tool_no: int,
        pos_type: PosType,
        rate: float,
        frame_aux_no: int | None = None,
    ) -> None:
        """
        フィードバック直交位置をストリームで取得します。

        Args:
            group_no (int): 制御グループ番号
            tool_no (int): ツール番号
            pos_type (PosType): 取得する座標系
            rate (float): 更新周期(秒)
            frame_aux_no (Optional[int], optional): USERまたはTOOLの場合に必要

        gRPC:
            stub.GetFeedbackCartesianPosStream(request: GetFeedbackCartesianPosStreamRequest) -> stream GetFeedbackCartesianPosStreamResponse
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(tool_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(pos_type, PosType):
            raise TypeError("pos_type must be an instance of PosType Enum.")

        if not isinstance(rate, float):
            raise TypeError("Input must be a float.")

        if frame_aux_no is not None and not isinstance(frame_aux_no, int):
            raise TypeError("Input must be an int or None.")

        request = monitor_api_pb2.GetFeedbackCartesianPosStreamRequest(
            group_no=group_no,
            tool_no=tool_no,
            pos_type=pos_type.value,
            frame_aux_no=frame_aux_no,
            rate=rate,
        )
        for response in self.stub.GetFeedbackCartesianPosStream(request):
            status = monitor_api_pb2.GetFeedbackCartesianPosStreamResponse.Status.Name(
                response.status
            )
            pose = None
            if response.HasField("cartesian_pos"):
                pos = response.cartesian_pos.pos.point
                orient = response.cartesian_pos.pos.orient
                pose = CartesianPos(
                    mode=Mode.ROBOT,
                    x=pos.x,
                    y=pos.y,
                    z=pos.z,
                    rx=orient.rx,
                    ry=orient.ry,
                    rz=orient.rz,
                )

    def get_feedback_torque_stream(
        self, group_no: int, unit_type: TorqueUnitType, rate: float
    ) -> None:
        """
        フィードバックトルク値をストリームで取得します。

        Args:
            group_no (int): 制御グループ番号
            unit_type: TorqueUnitType(PERCENTAGE, NEWTON_METER)
            rate (float): 更新周期(秒)

        gRPC:
            stub.GetFeedbackTorqueStream(request: GetFeedbackTorqueStreamRequest) -> stream GetFeedbackTorqueStreamResponse

        Returns:
            generator: (status (str), List[float])
        """
        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(unit_type, TorqueUnitType):
            raise TypeError("pos_type must be an instance of TorqueUnitType Enum.")

        if not isinstance(rate, float):
            raise TypeError("Input must be a int.")

        request = monitor_api_pb2.GetFeedbackTorqueStreamRequest(
            group_no=group_no, unit_type=unit_type, rate=rate
        )
        for response in self.stub.GetFeedbackTorqueStream(request):
            status = monitor_api_pb2.GetFeedbackTorqueStreamResponse.Status.Name(
                response.status
            )
            trq = list(response.trq)


class MotionControlAPI:
    """
    MotionControlサービスにより、動作が制御されます。ロボットを移動するには、
    事前にTargetControlサービスを使用してターゲットを送信するか、
    StartMotion()の後にターゲットを送信する必要があります。
    また、このサービスにより、実行中にロボットの動作を停止することも可能です。
    """

    def __init__(self, channel: grpc.Channel) -> None:
        """APIのstubを初期化

        Args:
            channel (grpc.Channel): RCSClientより取得したchannel
        """
        self.stub = motion_api_pb2_grpc.MotionControlServiceStub(channel)

    def start_motion(self) -> str:
        """
            キューに入れられたターゲットをフェッチすると、動作を開始できます。
            キューが空になるまで、ロボットは動作を続けます。キューが空になった場合、
            ロボットの停止後に新しいターゲットを送ると、StartMotion()を呼び出さなくても、
            ロボットは再度、動作を開始します

        gRPC:
            stub.StartMotion(request: StartMotionRequest) -> StartMotionResponse

        StartMotionRequest:
            (no fields)

        StartMotionResponse:
            timestamp: Timestamp
            status: enum Status

        Returns:
            status (str): Status name from StartMotionResponse
        """
        request = motion_api_pb2.StartMotionRequest()
        response = self.stub.StartMotion(request)
        status = motion_api_pb2.StartMotionResponse.Status.Name(response.status)

        return status

    def stop_motion(self) -> str:
        """
            ターゲットの実行が中断され、動作が停止します。

        gRPC:
            stub.StopMotion(request: StopMotionRequest) -> StopMotionResponse

        StopMotionRequest:
            (no fields)

        StopMotionResponse:
            timestamp: Timestamp
            status: enum Status

        Returns:
            status (str): Status name from StopMotionResponse
        """
        request = motion_api_pb2.StopMotionRequest()
        response = self.stub.StopMotion(request)

        status = motion_api_pb2.StopMotionResponse.Status.Name(response.status)
        return status

    def abort_motion(self) -> str:
        """
            動作が停止され、サーボ電源がオフになります。ターゲットのキューは消去されません

        gRPC:
            stub.AbortMotion(request: AbortMotionRequest) -> AbortMotionResponse

        AbortMotionRequest:
            (no fields)

        AbortMotionResponse:
            timestamp: Timestamp
            status: enum Status

        Returns:
            status (str): Status name from AbortMotionResponse
        """
        request = motion_api_pb2.AbortMotionRequest()
        response = self.stub.AbortMotion(request)

        status = motion_api_pb2.AbortMotionResponse.Status.Name(response.status)

        return status


# 未デバッグ
# class SystemInfoAPI:
#     def __init__(self, channel:grpc.Channel):
#         self.stub = system_info_pb2_grpc.SystemInfoServiceStub(channel)

#     def get_firmware_version(self):
#         request = system_info_pb2.GetFirmwareVersionRequest()
#         response = self.stub.GetFirmwareVersion(request)
#         print(f"[GetFirmwareVersion] version: {response.version}, status: {response.status}")
#         return response


class VariableAPI:
    """
    ロボットコントローラの変数にアクセス可能です
    """

    def __init__(self, channel: grpc.Channel):
        """APIのstubを初期化

        Args:
            channel (grpc.Channel): RCSClientより取得したchannel
        """
        self.stub = variable_api_pb2_grpc.VariableServiceStub(channel)

    # -------------------- Byte --------------------
    def get_byte(self, no: int) -> tuple[str, int]:
        """
        ロボットコントローラのB変数を取得します。

        Args:
            no (int): B変数番号。gRPCリクエストの `no` フィールドに対応。

        gRPC:
            stub.GetByteVariable(request: GetByteVariableRequest) -> GetByteVariableResponse

            GetByteVariableRequest:
                no (int32): 取得対象のB変数番号

            GetByteVariableResponse:
                timestamp (Timestamp): 取得時刻情報
                value (int): B変数の値
                status (Status): ステータスコード

        Returns:
            value (int): B変数の値
            status (str): ステータス名(enumの文字列)
        """
        if not isinstance(no, int):
            raise TypeError("Input must be a int.")

        request = variable_api_pb2.GetByteVariableRequest(no=no)
        response = self.stub.GetByteVariable(request)

        status = variable_api_pb2.GetByteVariableResponse.Status.Name(response.status)
        value = response.value

        return status, value

    # 未デバッグ
    # def get_byte_stream(self, no: int, rate: float):
    #     """
    #         ロボットコントローラのバイト型変数が、ストリーミングにより取得されます

    #     Args:
    #         no (int): _description_
    #         rate (float): _description_
    #     gRPC:
    #         stub.GetByteVariable(request: GetByteVariableRequest) -> GetByteVariableResponse

    #         GetByteVariableRequest:
    #             no (int32): 取得対象のB変数番号
    #             rate (float): 応答サイクル[Hz] max250Hz

    #         GetByteVariableResponse:
    #             timestamp (Timestamp): 取得時刻情報
    #             value (int): B変数の値
    #             status (Status): ステータスコード(enum)
    #                 - STATUS_UNSPECIFIED
    #                 - STATUS_SUCCESS
    #                 - STATUS_UNKNOWN_ERROR
    #                 - STATUS_NO_OUTRANGE

    #     Returns:
    #         value (int): B変数の値
    #         status (str): ステータス名(enumの文字列)
    #     """
    #     request = variable_api_pb2.GetByteVariableStreamRequest(no=no, rate=rate)
    #     for response in self.stub.GetByteVariableStream(request):
    #         pass

    def set_byte(self, no: int, value: int) -> str:
        """
        ロボットコントローラにB型変数を設定します。

        Args:
            no (int): B変数番号。gRPCリクエストの `no` フィールドに対応。
            value (int): B変数に設定する値。gRPCリクエストの `value` フィールドに対応。


        gRPC:
            stub.SetByteVariable(request: SetByteVariableRequest) -> SetByteVariableResponse

            SetByteVariableRequest:
                no (int32): B変数番号
                value (int32): B変数番号に書き込む値


            SetByteVariableResponse:
                timestamp (Timestamp): 取得時刻情報
                status (Status): ステータスコード(enum)

        Returns:
            status (str): ステータス名(enumの文字列)
        """
        if not isinstance(no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(value, int):
            raise TypeError("Input must be a int.")

        request = variable_api_pb2.SetByteVariableRequest(no=no, value=value)
        response = self.stub.SetByteVariable(request)

        status = variable_api_pb2.SetByteVariableResponse.Status.Name(response.status)

        return status

    # -------------------- Integer --------------------
    def get_integer(self, no: int) -> tuple[str, int]:
        """
        ロボットコントローラのI変数を取得します。

        Args:
            no (int): B変数番号。gRPCリクエストの `no` フィールドに対応。

        gRPC:
            stub.GetByteVariable(request: GetIntegerVariableRequest) -> GetIntegerVariableResponse

            GetIntegerVariableRequest:
                no (int32): 取得対象のI変数番号

            GetIntegerVariableResponse:
                timestamp (Timestamp): 取得時刻情報
                value (int): B変数の値
                status (Status): ステータスコード(enum)

        Returns:
            value (int): I変数の値
            status (str): ステータス名(enumの文字列)
        """
        if not isinstance(no, int):
            raise TypeError("Input must be a int.")

        request = variable_api_pb2.GetIntegerVariableRequest(no=no)
        response = self.stub.GetIntegerVariable(request)

        status = variable_api_pb2.GetIntegerVariableResponse.Status.Name(
            response.status
        )
        value = response.value

        return status, value

    # 未デバッグ
    # def get_integer_stream(self, no: int, rate: float):
    #     request = variable_api_pb2.GetIntegerVariableStreamRequest(no=no, rate=rate)
    #     for response in self.stub.GetIntegerVariableStream(request):
    #         pass

    def set_integer(self, no: int, value: int) -> str:
        """
        ロボットコントローラにI変数を設定します。

        Args:
            no (int): I変数番号。gRPCリクエストの `no` フィールドに対応。
            value (int): I変数に設定する値。gRPCリクエストの `value` フィールドに対応。

        gRPC:
            stub.SetByteVariable(request: SetIntegerVariableRequest) -> SetIntegerVariableResponse

            SetIntegerVariableRequest:
                no (int32): 取得対象のI変数番号

            SetIntegerVariableResponse:
                timestamp (Timestamp): 取得時刻情報
                value (int): B変数の値
                status (Status): ステータスコード(enum)

        Returns:
            value (int): I変数の値
            status (str): ステータス名(enumの文字列)
        """
        if not isinstance(no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(value, int):
            raise TypeError("Input must be a int.")

        request = variable_api_pb2.SetIntegerVariableRequest(no=no, value=value)
        response = self.stub.SetIntegerVariable(request)

        status = variable_api_pb2.SetIntegerVariableResponse.Status.Name(
            response.status
        )

        return status

    # -------------------- Double --------------------
    # 未デバッグ
    # def get_double(self, no: int):
    #     request = variable_api_pb2.GetDoubleVariableRequest(no=no)
    #     response = self.stub.GetDoubleVariable(request)
    # 未デバッグ
    # def get_double_stream(self, no: int, rate: float):
    #     request = variable_api_pb2.GetDoubleVariableStreamRequest(no=no, rate=rate)
    #     for response in self.stub.GetDoubleVariableStream(request):
    #         pass

    # 未デバッグ
    # def set_double(self, no: int, value: float):
    #     request = variable_api_pb2.SetDoubleVariableRequest(no=no, value=value)
    #     response = self.stub.SetDoubleVariable(request)

    # -------------------- Real --------------------
    # 未デバッグ
    # def get_real(self, no: int):
    #     request = variable_api_pb2.GetRealVariableRequest(no=no)
    #     response = self.stub.GetRealVariable(request)
    # 未デバッグ
    # def get_real_stream(self, no: int, rate: float):
    #     request = variable_api_pb2.GetRealVariableStreamRequest(no=no, rate=rate)
    #     for response in self.stub.GetRealVariableStream(request):
    #         pass

    # 未デバッグ
    # def set_real(self, no: int, value: float):
    #     request = variable_api_pb2.SetRealVariableRequest(no=no, value=value)
    #     response = self.stub.SetRealVariable(request)

    # -------------------- String --------------------
    # 未デバッグ
    # def get_string(self, no: int):
    #     request = variable_api_pb2.GetStringVariableRequest(no=no)
    #     response = self.stub.GetStringVariable(request)
    # 未デバッグ
    # def get_string_stream(self, no: int, rate: float):
    #     request = variable_api_pb2.GetStringVariableStreamRequest(no=no, rate=rate)
    #     for response in self.stub.GetStringVariableStream(request):
    #         pass
    # 未デバッグ
    # def set_string(self, no: int, value: str):
    #     request = variable_api_pb2.SetStringVariableRequest(no=no, value=value)
    #     response = self.stub.SetStringVariable(request)

    # -------------------- Position --------------------
    def get_robot_pos(self, no: int) -> tuple[str, PulsePos | CartesianPos, int, int]:
        """
        ロボットコントローラのP変数を取得します。

        Args:
            no (int): B変数番号。gRPCリクエストの `no` フィールドに対応。

        gRPC:
            stub.GetRobotPosVariab(request: GetRobotPosVariableRequest) -> GetRobotPosVariableResponse

            GetRobotPosVariableRequest:
                no (int32): 取得対象のP変数番号

            GetRobotPosVariableResponse:
                timestamp
                pulse
                base
                robot
                user
                tool
                frame_aux_no
                tool_no
                status

        Returns:
            pose : Union[CartesianPos,PulsePos]: P変数の値
            status (str): ステータス名(enumの文字列)
            frame_aux_no(int)
            tool_no(int)
        """
        request = variable_api_pb2.GetRobotPosVariableRequest(no=no)
        response = self.stub.GetRobotPosVariable(request)

        pose: PulsePos | CartesianPos

        status = variable_api_pb2.GetRobotPosVariableResponse.Status.Name(
            response.status
        )
        if response.HasField("pulse"):
            pulse = response.pulse.pos  # PulsePosH
            pose = PulsePos(
                mode=Mode.PULSE,
                S=pulse[0],
                L=pulse[1],
                U=pulse[2],
                R=pulse[3],
                B=pulse[4],
                T=pulse[5],
            )

        elif response.HasField("base"):
            pos = response.base.pos.point
            orient = response.base.pos.orient
            pose = CartesianPos(
                mode=Mode.BASE,
                x=pos.x,
                y=pos.y,
                z=pos.z,
                rx=orient.rx,
                ry=orient.ry,
                rz=orient.rz,
            )

        elif response.HasField("robot"):
            pos = response.robot.pos.point
            orient = response.robot.pos.orient
            pose = CartesianPos(
                mode=Mode.ROBOT,
                x=pos.x,
                y=pos.y,
                z=pos.z,
                rx=orient.rx,
                ry=orient.ry,
                rz=orient.rz,
            )
        elif response.HasField("user"):
            pos = response.user.pos.point
            orient = response.user.pos.orient
            pose = CartesianPos(
                mode=Mode.USER,
                x=pos.x,
                y=pos.y,
                z=pos.z,
                rx=orient.rx,
                ry=orient.ry,
                rz=orient.rz,
            )
        elif response.HasField("tool"):
            pos = response.tool.pos.point
            orient = response.tool.pos.orient
            pose = CartesianPos(
                mode=Mode.TOOL,
                x=pos.x,
                y=pos.y,
                z=pos.z,
                rx=orient.rx,
                ry=orient.ry,
                rz=orient.rz,
            )
        else:
            print("No position data found in response.")

        frame_aux_no = response.frame_aux_no
        tool_no = response.tool_no

        return status, pose, frame_aux_no, tool_no

    # 未デバッグ
    # def get_robot_pos_stream(self, no: int, rate: float):
    #     request = variable_api_pb2.GetRobotPosVariableStreamRequest(no=no, rate=rate)
    #     for response in self.stub.GetRobotPosVariableStream(request):
    #         pass

    def set_robot_pos(
        self,
        no: int,
        data: CartesianPos | PulsePos | AxesPos,
        tool_no: int,
        frame_aux_no: int | None = None,
    ) -> str:
        """
        ロボットコントローラにP変数を設定します。

        Args:
            no (int): B変数番号。gRPCリクエストの `no` フィールドに対応。
            data(dataclass) : 移動時のモードを選択
                pulse, angle, base, robot, user, tool
            tool_no(int) : ツール番号
            frame_aux_no(int) :位置がユーザーの場合、ユーザーフレームのインデックス

        gRPC:
            stub.SetRobotPosVariab(request: SetRobotPosVariableRequest) -> SetRobotPosVariableResponse

            SetRobotPosVariableRequest:
                no (int32): 取得対象のP変数番号

            SetRobotPosVariableResponse:
                timestamp
                status

        Returns:
            status (str): ステータス名(enumの文字列)
        """
        if isinstance(data, CartesianPos) or isinstance(data, PulsePos):
            pass
        else:
            raise TypeError("Unknown motion input type")

        if not isinstance(no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(tool_no, int):
            raise TypeError("Input must be a int.")

        if frame_aux_no is not None and not isinstance(frame_aux_no, int):
            raise TypeError("Input must be an int or None.")

        pos_config = position_types_pb2.PosConfig(
            side=position_types_pb2.PosConfig.SIDE_FRONT,
            elbow=position_types_pb2.PosConfig.ELBOW_UPPER,
            flip=position_types_pb2.PosConfig.FLIP_NO_FLIP,
            r180=position_types_pb2.PosConfig.R180_LESS_THAN_180,
            t180=position_types_pb2.PosConfig.T180_LESS_THAN_180,
            s180=position_types_pb2.PosConfig.S180_LESS_THAN_180,
            ex1=1,
            ex2=2,
        )

        if isinstance(data, PulsePos):
            if data.mode == "pulse":
                values = [data.S, data.L, data.U, data.R, data.B, data.T]
                group_request = variable_api_pb2.SetRobotPosVariableRequest(
                    no=no,
                    tool_no=tool_no,
                    pulse=position_types_pb2.PulsePos(pos=values),
                )
        elif isinstance(data, CartesianPos):
            if data.mode == "base":
                group_request = variable_api_pb2.SetRobotPosVariableRequest(
                    no=no,
                    tool_no=tool_no,
                    base=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        ),
                        pos_config=pos_config,
                    ),
                )
            elif data.mode == "robot":
                group_request = variable_api_pb2.SetRobotPosVariableRequest(
                    no=no,
                    tool_no=tool_no,
                    robot=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        ),
                        pos_config=pos_config,
                    ),
                )
            elif data.mode == "user":
                group_request = variable_api_pb2.SetRobotPosVariableRequest(
                    no=no,
                    tool_no=tool_no,
                    frame_aux_no=frame_aux_no,
                    user=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        )
                    ),
                )
            elif data.mode == "tool":
                group_request = variable_api_pb2.SetRobotPosVariableRequest(
                    no=no,
                    tool_no=tool_no,
                    tool=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        ),
                        pos_config=pos_config,
                    ),
                )

        response = self.stub.SetRobotPosVariable(group_request)

        status = variable_api_pb2.SetRobotPosVariableResponse.Status.Name(
            response.status
        )

        return status

    # 未デバッグ
    # def get_base_pos(self, no: int):
    #     """
    #     ロボットコントローラのBP(ベース位置)変数が取得されます

    #     Args:
    #         no (int): B変数番号。gRPCリクエストの `no` フィールドに対応。

    #     gRPC:
    #         stub.GetBasePosVariable(request:  GetBasePosVariableRequest) -> GetBasePosVariableResponse

    #          GetBasePosVariableRequest:
    #             no (int32): 取得対象のI変数番号

    #         GetBasePosVariableResponse:
    #             timestamp (Timestamp): 取得時刻情報
    #             value (int): B変数の値
    #             status (Status): ステータスコード(enum)
    #                 - STATUS_UNSPECIFIED
    #                 - STATUS_SUCCESS
    #                 - STATUS_UNKNOWN_ERROR
    #                 - STATUS_NO_OUTRANGE

    #     Returns:
    #         value (int): I変数の値
    #         status (str): ステータス名(enumの文字列)
    #     """
    #     if not isinstance(no, int):
    #         raise TypeError("Input must be a int.")

    #     request = variable_api_pb2.GetBasePosVariableRequest(no=no)
    #     response = self.stub.GetBasePosVariable(request)

    #     status = None
    #     if hasattr(response, "status"):
    #         field = response.DESCRIPTOR.fields_by_name["status"]
    #         enum_desc = field.enum_type
    #         value = getattr(response, "status")
    #         status = enum_desc.values_by_number.get(value).name if value in enum_desc.values_by_number else value

    #     pose = None
    #     if response.HasField("pulse"):
    #         pulse = response.pulse.pos  # PulsePosH
    #         pose = PulsePos(
    #             mode=Mode.PULSE,
    #             S=pulse[0],
    #             L=pulse[1],
    #             U=pulse[2],
    #             R=pulse[3],
    #             B=pulse[4],
    #             T=pulse[5]
    #             )

    #     elif response.HasField("base"):
    #         pos = response.robot.pos.point
    #         orient = response.base.pos.orient
    #         pose =  CartesianPos(
    #             mode=Mode.BASE,
    #             x=pos.x,
    #             y=pos.y,
    #             z=pos.z,
    #             rx=orient.rx,
    #             ry=orient.ry,
    #             rz=orient.rz
    #         )

    #     return status, pose

    # 未デバッグ
    # def get_base_pos_stream(self, no: int, rate: float):
    #     request = variable_api_pb2.GetBasePosVariableStreamRequest(no=no, rate=rate)
    #     for response in self.stub.GetBasePosVariableStream(request):
    #         pass

    # 未デバッグ
    # def set_base_pos(self, no: int, base=None):
    #     request = variable_api_pb2.SetBasePosVariableRequest(no=no, base=base)
    #     response = self.stub.SetBasePosVariable(request)
    # 未デバッグ
    # def get_station_pos(self, no: int):
    #     request = variable_api_pb2.GetStationPosVariableRequest(no=no)
    #     response = self.stub.GetStationPosVariable(request)
    # 未デバッグ
    # def get_station_pos_stream(self, no: int, rate: float):
    #     request = variable_api_pb2.GetStationPosVariableStreamRequest(no=no, rate=rate)
    #     for response in self.stub.GetStationPosVariableStream(request):
    #         pass
    # 未デバッグ
    # def set_station_pos(self, no: int, pulse=None):
    #     request = variable_api_pb2.SetStationPosVariableRequest(no=no, pulse=pulse)
    #     response = self.stub.SetStationPosVariable(request)


class IncrementMoveAPI:
    """
    IncrementMoveサービスにより、各補間サイクルの移動量を入力することでロボットを制御可能です。
    このサービスは自由曲線の軌跡でロボットを移動させる場合に有効です。
    """

    def __init__(self, channel: grpc.Channel):
        """APIのstubを初期化

        Args:
            channel (grpc.Channel): RCSClientより取得したchannel
        """
        self.stub = motion_api_pb2_grpc.IncrementMoveServiceStub(channel)

    def start_increment_move(self) -> tuple[str, int]:
        """
            補間サイクルで増分値を送信することにより、ロボットの操作が可能です

        Args:
        gRPC:
            stub.StartIncrementMove(request: StartIncrementMoveRequest) -> StartIncrementMoveResponse

            StartIncrementMoveRequest:
                control_group_bit(uint32):移動させたい制御グループをビットで指定します
                task_no(uint32)(optional):

            StartIncrementMoveResponse:
                timestamp
                task_no
                status

        Returns:
            task_no (int):
            status (str): ステータス名(enumの文字列)

        """
        request = motion_api_pb2.StartIncrementMoveRequest(control_group_bit=0b0001)
        response = self.stub.StartIncrementMove(request)

        status = motion_api_pb2.StartIncrementMoveResponse.Status.Name(response.status)
        task_no = response.task_no

        return status, task_no

    def stop_increment_move(self, task_no: int) -> str:
        """
            ロボットの増分移動が停止されます

        Args:
            task_no(int):タスク番号

        gRPC:
            stub.StopIncrementMove(request: StopIncrementMoveRequest) -> StopIncrementMoveResponse

            StopIncrementMoveRequest:
                task_no(int32):task_noはStartIncrementMove()によって提供されます。

            StopIncrementMoveResponse:
                timestamp
                status

        Returns:
            status (str): ステータス名(enumの文字列)

        """
        request = motion_api_pb2.StopIncrementMoveRequest(task_no=task_no)
        response = self.stub.StopIncrementMove(request)

        status = motion_api_pb2.StopIncrementMoveResponse.Status.Name(response.status)

        return status

    def set_increment_move(
        self,
        data: CartesianPos | PulsePos | AxesPos,
        group_no: int,
        task_no: int,
        tool_no: int,
        timeout: int,
    ) -> str:
        """
            グループの各補間サイクルの増分移動量が設定されます

        Args:
            data(dataclass) : 移動時のモードを選択
                pulse, angle, base, robot, user
            group_no(int) : 制御グループ番号
            task_no(int) : タスク番号
            tool_no(int) : ツール番号
            timeout(int) : タイムアウト時間

        gRPC:
            stub.SetIncrementMove(request: SetIncrementMoveRequest) -> SetIncrementMoveResponse

            SetIncrementMoveRequest:
                task_no(uint32)(optional):
                timeout:
                requests :  IncrementMoveGroupRequest
                    group_no(uint32)
                    tool_no(uint32)
                    pulse :  PulsePos パルス単位の軸位置
                    angle : AxesPos 度単位の軸位置
                    base : CartesianPos ベースフレーム位置
                    robot : CartesianPos ロボットフレーム位置
                    user : CartesianPosユーザーフレーム位置
                    frame_aux_no(uint32)(optional) : ユーザーを位置として使用する場合に必要です
                    sync IncrementMoveGroupRequest.IncrementMoveSync optional

            SetIncrementMoveResponse:
                timestamp
                status

        Returns:
            status (str): ステータス名(enumの文字列)

        """
        if (
            isinstance(data, CartesianPos)
            or isinstance(data, PulsePos)
            or isinstance(data, AxesPos)
        ):
            pass
        else:
            raise TypeError("Unknown motion input type")

        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(task_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(tool_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(timeout, int):
            raise TypeError("Input must be a int.")

        if isinstance(data, PulsePos):
            if data.mode == "pulse":
                pulse_values: list[int] = [
                    int(data.S),
                    int(data.L),
                    int(data.U),
                    int(data.R),
                    int(data.B),
                    int(data.T),
                ]

                group_request = motion_api_pb2.IncrementMoveGroupRequest(
                    group_no=group_no,
                    tool_no=tool_no,
                    pulse=position_types_pb2.PulsePos(pos=pulse_values),
                )
        elif isinstance(data, AxesPos):
            if data.mode == "angle":
                angle_values: list[float] = [
                    data.S,
                    data.L,
                    data.U,
                    data.R,
                    data.B,
                    data.T,
                ]
                group_request = motion_api_pb2.IncrementMoveGroupRequest(
                    group_no=group_no,
                    tool_no=tool_no,
                    angle=position_types_pb2.AxesPos(pos=angle_values),
                )
        elif isinstance(data, CartesianPos):
            if data.mode == "base":
                group_request = motion_api_pb2.IncrementMoveGroupRequest(
                    group_no=group_no,
                    base=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        )
                    ),
                )
            elif data.mode == "robot":
                group_request = motion_api_pb2.IncrementMoveGroupRequest(
                    group_no=group_no,
                    tool_no=tool_no,
                    robot=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        )
                    ),
                )
            elif data.mode == "user":
                group_request = motion_api_pb2.IncrementMoveGroupRequest(
                    group_no=group_no,
                    tool_no=tool_no,
                    user=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        )
                    ),
                )

        request = motion_api_pb2.SetIncrementMoveRequest(
            task_no=task_no, timeout=timeout, requests=[group_request]
        )
        response = self.stub.SetIncrementMove(request)
        status = motion_api_pb2.SetIncrementMoveResponse.Status.Name(response.status)

        return status


class ServoPowerControlAPI:
    """サーボを管理するクラス"""

    def __init__(self, channel: grpc.Channel):
        """APIのstubを初期化

        Args:
            channel (grpc.Channel): RCSClientより取得したchannel
        """
        self.stub = motion_api_pb2_grpc.ServoPowerControlServiceStub(channel)

    def power_on_servos(self) -> str:
        """
            コントローラに接続されたロボットのサーボ電源が有効化されます

        Args:
        gRPC:
            stub.PowerOnServos(request: PowerOnServosRequest) -> PowerOnServosResponse

            PowerOnServosRequest:

            PowerOnServosResponse:
                timestamp
                status

        Returns:
            status (str): ステータス名

        """
        request = motion_api_pb2.PowerOnServosRequest()
        response = self.stub.PowerOnServos(request)

        status = motion_api_pb2.PowerOnServosResponse.Status.Name(response.status)

        return status

    def power_off_servos(self) -> str:
        """
            コントローラに接続されたロボットのサーボ電源が無効化されます

        Args:
        gRPC:
            stub.PowerOffServos(request: PowerOffServosRequest) -> PowerOffServosResponse

            PowerOffServosRequest:

            PowerOffServosResponse:
                timestamp
                status

        Returns:
            status (str): ステータス名

        """
        request = motion_api_pb2.PowerOffServosRequest()
        response = self.stub.PowerOffServos(request)

        status = motion_api_pb2.PowerOffServosResponse.Status.Name(response.status)

        return status


class TargetControlAPI:
    """
    TargetControlサービスにより、ランタイム中のターゲットの送信やターゲットステータスの取得が
    可能です。このサービスにより，複数ロボットのターゲットの制御もできます。
    サーバーにはターゲットのキューがあります。ターゲットのキューがいっぱいの場合、
    呼出しがただちにエラーとして返されます。このサービスによりターゲットが送信されると、
    ロボットは移動を開始しません。MotionControlサービスでStartMotion()を呼び出すと、
    ロボットはターゲットに向かって移動を開始します。
    """

    def __init__(self, channel: grpc.Channel):
        """APIのstubを初期化

        Args:
            channel (grpc.Channel): RCSClientより取得したchannel
        """
        self.stub = motion_api_pb2_grpc.TargetControlServiceStub(channel)

        self.pos_config = position_types_pb2.PosConfig(
            side=position_types_pb2.PosConfig.SIDE_FRONT,
            elbow=position_types_pb2.PosConfig.ELBOW_UPPER,
            flip=position_types_pb2.PosConfig.FLIP_NO_FLIP,
            r180=position_types_pb2.PosConfig.R180_LESS_THAN_180,
            t180=position_types_pb2.PosConfig.T180_LESS_THAN_180,
            s180=position_types_pb2.PosConfig.S180_LESS_THAN_180,
            ex1=1,
            ex2=2,
        )

    def send_joint_motion_target(
        self,
        group_no: int,
        data: CartesianPos | PulsePos | AxesPos,
        speed: SpeedAttr,
        tool_no: int,
        task_no: int | None = None,
        acc: float = 100,
        dec: float = 100,
        blending_control: BlendingControl | None = None,
        blending_value: int | None = None,
        enable_relative: bool = False,
        frame_aux_no: int | None = None,
    ) -> tuple[str, int]:
        """
            ターゲット位置と関節動作の動作属性が送信されます。
            ターゲットIDが返され、動作が追跡されます

        gRPC:
            stub.SendJointMotionTarget(request: SendJointMotionTargetRequest) -> SendJointMotionTargetResponse

        SendJointMotionTargetRequest:
            group_no: int
            target: TargetPos
            speed: JointSpeedAttr
            task: TaskAttr
            tool: ToolAttr
            acc: AccAttr
            dec: DecAttr
            blending:  BlendingAttr
            relative: RelativeAttr
            synchronization: SynchronizationAttr


        SendJointMotionTargetResponse:
            timestamp: Timestamp
            result: SendTargetResult (target_id: int)
            status: enum SendTargetResponseStatus

        Returns:
            target_id (int): ID of the sent target
        """
        ACC_MIN, ACC_MAX = 20, 100
        DEC_MIN, DEC_MAX = 20, 100
        if (
            isinstance(data, CartesianPos)
            or isinstance(data, PulsePos)
            or isinstance(data, AxesPos)
        ):
            pass
        else:
            raise TypeError("Unknown motion input type")

        if isinstance(speed, SpeedAttr):
            pass
        else:
            raise TypeError("Unknown motion input type")

        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(tool_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(acc, (int, float)):
            raise TypeError("Input must be a float.")
        if not (ACC_MIN <= acc <= ACC_MAX):
            raise ValueError("acc は 20〜100 の範囲で指定してください")

        if not isinstance(dec, (int, float)):
            raise TypeError("Input must be a float.")
        if not (DEC_MIN <= dec <= DEC_MAX):
            raise ValueError("acc は 20〜100 の範囲で指定してください")

        if blending_control is not None and not isinstance(
            blending_control, BlendingControl
        ):
            raise TypeError("Unknown blending_control input type")

        if blending_value is not None and not isinstance(blending_value, int):
            raise TypeError("Input must be an int or None.")

        if enable_relative is not None and not isinstance(enable_relative, bool):
            raise TypeError("Input must be a bool.")

        if frame_aux_no is not None and not isinstance(frame_aux_no, int):
            raise TypeError("Input must be an int or None.")

        if isinstance(data, PulsePos):
            if data.mode == "pulse":
                pulse_values: list[int] = [
                    int(data.S),
                    int(data.L),
                    int(data.U),
                    int(data.R),
                    int(data.B),
                    int(data.T),
                ]
                target = motion_api_pb2.TargetPos(
                    pulse=position_types_pb2.PulsePos(pos=pulse_values)
                )
        elif isinstance(data, AxesPos):
            if data.mode == "angle":
                angle_values: list[float] = [
                    data.S,
                    data.L,
                    data.U,
                    data.R,
                    data.B,
                    data.T,
                ]
                target = motion_api_pb2.TargetPos(
                    angle=position_types_pb2.AxesPos(pos=angle_values)
                )
        elif isinstance(data, CartesianPos):
            if data.mode == "base":
                target = motion_api_pb2.TargetPos(
                    base=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        ),
                        pos_config=self.pos_config,
                    )
                )
            elif data.mode == "robot":
                target = motion_api_pb2.TargetPos(
                    robot=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        ),
                        pos_config=self.pos_config,
                    )
                )
            elif data.mode == "user":
                target = motion_api_pb2.TargetPos(
                    user=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        )
                    )
                )

        if speed.vj is not None:
            speed = motion_api_pb2.JointSpeedAttr(vj=speed.vj)
        else:
            raise ValueError("SpeedAttrにはvjで設定してください。")

        target_request = motion_api_pb2.SendJointMotionTargetRequest(
            group_no=group_no,
            target=target,
            speed=speed,
            task=motion_api_pb2.TaskAttr(number=task_no),
            tool=motion_api_pb2.ToolAttr(number=tool_no),
            acc=motion_api_pb2.AccAttr(ratio=acc),
            dec=motion_api_pb2.DecAttr(ratio=dec),
            blending=motion_api_pb2.BlendingAttr(
                control=blending_control, value=blending_value
            ),
            relative=motion_api_pb2.RelativeAttr(enable_relative=enable_relative),
        )

        response = self.stub.SendJointMotionTarget(target_request)
        # status = motion_api_pb2.SendJointMotionTargetResponse.SendTargetResponseStatus.Name(response.status)
        status_enum = response.status
        status = motion_api_pb2.SendTargetResponseStatus.Name(status_enum)

        result = response.result

        return status, result

    def send_linear_motion_target(
        self,
        group_no: int,
        data: CartesianPos | PulsePos | AxesPos,
        speed: SpeedAttr,
        tool_no: int,
        task_no: int | None = None,
        acc: float = 100,
        dec: float = 100,
        blending_control: BlendingControl | None = None,
        blending_value: int | None = None,
        enable_relative: bool = False,
        frame_aux_no: int | None = None,
    ) -> tuple[str, int]:
        """
            ターゲット位置と関節動作の動作属性が送信されます。
            ターゲットIDが返され、動作が追跡されます

        gRPC:
            stub.SendLinearMotionTarget(request: SendLinearMotionTargetRequest) -> SendLinearMotionTargetResponse

        SendLinearMotionTargetRequest:
            group_no: int
            target: TargetPos
            speed: JointSpeedAttr
            task: TaskAttr
            tool: ToolAttr
            acc: AccAttr
            dec: DecAttr
            blending:  BlendingAttr
            relative: RelativeAttr
            synchronization: SynchronizationAttr


        SendLinearMotionTargetResponse:
            timestamp: Timestamp
            result: SendTargetResult (target_id: int)
            status: enum SendTargetResponseStatus

        Returns:
            target_id (int): ID of the sent target
        """
        ACC_MIN, ACC_MAX = 20, 100
        DEC_MIN, DEC_MAX = 20, 100
        if (
            isinstance(data, CartesianPos)
            or isinstance(data, PulsePos)
            or isinstance(data, AxesPos)
        ):
            pass
        else:
            raise TypeError("Unknown motion input type")

        if isinstance(speed, SpeedAttr):
            pass
        else:
            raise TypeError("Unknown speed input type")

        if not isinstance(group_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(tool_no, int):
            raise TypeError("Input must be a int.")

        if not isinstance(acc, (int, float)):
            raise TypeError("Input must be a float.")
        if not (ACC_MIN <= acc <= ACC_MAX):
            raise ValueError("acc は 20〜100 の範囲で指定してください")

        if not isinstance(dec, (int, float)):
            raise TypeError("Input must be a float.")
        if not (DEC_MIN <= dec <= DEC_MAX):
            raise ValueError("acc は 20〜100 の範囲で指定してください")

        if blending_control is not None and not isinstance(
            blending_control, BlendingControl
        ):
            raise TypeError("Unknown blending_control input type")

        if blending_value is not None and not isinstance(blending_value, int):
            raise TypeError("Input must be an int or None.")

        if enable_relative is not None and not isinstance(enable_relative, bool):
            raise TypeError("Input must be a bool.")

        if frame_aux_no is not None and not isinstance(frame_aux_no, int):
            raise TypeError("Input must be an int or None.")

        if isinstance(data, PulsePos):
            if data.mode == "pulse":
                pulse_values: list[int] = [
                    int(data.S),
                    int(data.L),
                    int(data.U),
                    int(data.R),
                    int(data.B),
                    int(data.T),
                ]
                target = motion_api_pb2.TargetPos(
                    pulse=position_types_pb2.PulsePos(pos=pulse_values)
                )
        elif isinstance(data, AxesPos):
            if data.mode == "angle":
                angle_values: list[float] = [
                    data.S,
                    data.L,
                    data.U,
                    data.R,
                    data.B,
                    data.T,
                ]
                target = motion_api_pb2.TargetPos(
                    angle=position_types_pb2.AxesPos(pos=angle_values)
                )
        elif isinstance(data, CartesianPos):
            if data.mode == "base":
                target = motion_api_pb2.TargetPos(
                    base=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        ),
                        pos_config=self.pos_config,
                    )
                )
            elif data.mode == "robot":
                target = motion_api_pb2.TargetPos(
                    robot=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        ),
                        pos_config=self.pos_config,
                    )
                )
            elif data.mode == "user":
                target = motion_api_pb2.TargetPos(
                    user=position_types_pb2.CartesianPos(
                        pos=position_types_pb2.Frame(
                            point=position_types_pb2.Point(
                                x=data.x, y=data.y, z=data.z
                            ),
                            orient=position_types_pb2.Euler(
                                rx=data.rx, ry=data.ry, rz=data.rz
                            ),
                        )
                    )
                )

        if speed.v is not None:
            speed = motion_api_pb2.LinearSpeedAttr(v=speed.v)
        elif speed.vr is not None:
            speed = motion_api_pb2.LinearSpeedAttr(vr=speed.vr)
        else:
            raise ValueError("SpeedAttrにはv/vrで設定してください。")

        target_request = motion_api_pb2.SendLinearMotionTargetRequest(
            group_no=group_no,
            target=target,
            speed=speed,
            task=motion_api_pb2.TaskAttr(number=task_no),
            tool=motion_api_pb2.ToolAttr(number=tool_no),
            acc=motion_api_pb2.AccAttr(ratio=acc),
            dec=motion_api_pb2.DecAttr(ratio=dec),
            blending=motion_api_pb2.BlendingAttr(
                control=blending_control, value=blending_value
            ),
            relative=motion_api_pb2.RelativeAttr(enable_relative=enable_relative),
        )

        response = self.stub.SendLinearMotionTarget(target_request)
        status_enum = response.status
        status = motion_api_pb2.SendTargetResponseStatus.Name(status_enum)

        result = response.result

        return status, result

    def clear_target(self) -> str:
        """
            キューのtargetsが消去されます。targetsが実行中に消去された場合、動作が直ちに停止します

        gRPC:
            stub.ClearTarget(request: ClearTargetRequest) -> ClearTargetResponse

        ClearTargetRequest:
            control_group_bit: int

        ClearTargetResponse:
            timestamp: Timestamp
            status: enum Status

        Returns:
            status (str): Status name from ClearTargetResponse
        """
        request = motion_api_pb2.ClearTargetRequest(control_group_bit=0b0001)
        response = self.stub.ClearTarget(request)
        status = motion_api_pb2.ClearTargetResponse.Status.Name(response.status)

        return status

    def receive_target(
        self, group_no: int, target_id: int, timeout: int
    ) -> tuple[str, str]:
        """
        Receive status of a target.

        gRPC:
            stub.ReceiveTarget(request: ReceiveTargetRequest) -> ReceiveTargetResponse

        ReceiveTargetRequest:
            group_no: int
            target_id: int
            timeout: int

        ReceiveTargetResponse:
            timestamp: Timestamp
            received_target_status: enum ReceivedTargetStatus
            status: enum Status

        Returns:
            received_target_status (str): Status name from ReceiveTargetResponse
        """
        if not isinstance(group_no, int):
            raise TypeError("group_no must be int")
        if not isinstance(target_id, int):
            raise TypeError("target_id must be int")
        if not isinstance(timeout, int):
            raise TypeError("timeout must be int")

        request = motion_api_pb2.ReceiveTargetRequest(
            group_no=group_no, target_id=target_id, timeout=timeout
        )
        response = self.stub.ReceiveTarget(request)

        status = motion_api_pb2.ReceiveTargetResponse.Status.Name(response.status)
        received_target_status = (
            motion_api_pb2.ReceiveTargetResponse.ReceivedTargetStatus.Name(
                response.received_target_status
            )
        )

        return status, received_target_status
