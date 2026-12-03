import os
import sys
from dataclasses import dataclass
from enum import IntEnum

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import system_info_pb2, system_info_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ..types.common import APIResponse, StatusCode


class ControllerType(IntEnum):
    """コントローラーの種類。

    GetFirmwareVersionは既知値をメンバー、未知値を素のintで返す。
    メンバーはnameとvalueを持つが、未知のintは持たない。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        YNX1000 (int): 1、YNX1000。
    """

    UNSPECIFIED = 0
    YNX1000 = 1


class GroupType(IntEnum):
    """制御グループの種類。

    GetGroupPropertiesは既知値をメンバー、未知値を素のintで返す。
    メンバーはnameとvalueを持つが、未知のintは持たない。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        ROBOT (int): 1、ロボット。

        BASE (int): 2、ベース。

        STATION (int): 3、ステーション。
    """

    UNSPECIFIED = 0
    ROBOT = 1
    BASE = 2
    STATION = 3


class AxisType(IntEnum):
    """制御軸の種類。

    GetGroupPropertiesは既知値をメンバー、未知値を素のintで返す。
    メンバーはnameとvalueを持つが、未知のintは持たない。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        UNKNOWN (int): 1、種別不明。

        ROTATE (int): 2、回転軸。

        LINEAR (int): 3、直動軸。
    """

    UNSPECIFIED = 0
    UNKNOWN = 1
    ROTATE = 2
    LINEAR = 3


@dataclass(frozen=True)
class VersionFirmware:
    """ファームウェアのバージョン情報。

    Attributes:
        major_version (int): メジャーバージョン。

        minor_version (int): マイナーバージョン。

        user_version (int): ユーザーバージョン。

        user_code (int): ユーザーコード。
    """

    major_version: int
    minor_version: int
    user_version: int
    user_code: int


@dataclass(frozen=True)
class GroupProperties:
    """制御グループの軸構成、速度および軸制限。

    robot_no、base_no、station_noは応答で選択された番号だけが設定される。
    未知のグループ種別や軸種別は整数のまま保持する。

    Attributes:
        group_name (str): 制御グループ名。

        group_type (GroupType | int): グループ種別。未知の値はint。

        robot_no (int | None): 対象ロボット番号。該当しない場合はNone。

        base_no (int | None): 対象ベース番号。該当しない場合はNone。

        station_no (int | None): 対象ステーション番号。該当しない場合はNone。

        axis_num (int): 軸数。

        axis_bit (int): 軸構成を表すビット値。

        axis_types (list[AxisType | int]): 各軸の種別。未知の値はint。

        max_linear_speed (float): 最大直線速度。

        max_rotational_speed (float): 最大回転速度。

        max_joint_speeds (list[float]): 各関節の最大速度。

        max_axis_limits (list[float]): 各軸の最大値。

        min_axis_limits (list[float]): 各軸の最小値。
    """

    group_name: str
    group_type: GroupType | int
    robot_no: int | None
    base_no: int | None
    station_no: int | None
    axis_num: int
    axis_bit: int
    axis_types: list[AxisType | int]
    max_linear_speed: float
    max_rotational_speed: float
    max_joint_speeds: list[float]
    max_axis_limits: list[float]
    min_axis_limits: list[float]


@dataclass(frozen=True)
class GetFirmwareVersionResponse(APIResponse):
    """コントローラー形式とファームウェアバージョンの応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): メーカー応答のtimestamp.time値。未設定時はNone。

        string_version_firmware (str): コントローラーが返したバージョン文字列。

        controller_type (ControllerType | int): コントローラー種別。
            未知の値はintで保持する。

        version (VersionFirmware | None): 詳細バージョン。
            応答に含まれない場合はNone。
    """

    string_version_firmware: str
    controller_type: ControllerType | int
    version: VersionFirmware | None


@dataclass(frozen=True)
class GetConfigurationResponse(APIResponse):
    """制御グループと機器構成の応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): メーカー応答のtimestamp.time値。未設定時はNone。

        group_bit (int): 有効な制御グループを表すビット集合。
            最下位ビットはグループ番号0に対応する。

        group_num (int): 有効な制御グループ数。

        robot_num (int): ロボット数。

        base_num (int): ベース数。

        station_num (int): ステーション数。
    """

    group_bit: int
    group_num: int
    robot_num: int
    base_num: int
    station_num: int


@dataclass(frozen=True)
class GetGroupPropertiesResponse(APIResponse):
    """グループ属性の応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): メーカー応答のtimestamp.time値。未設定時はNone。

        properties (GroupProperties | None): グループ属性。
            応答に含まれない場合はNone。
    """

    properties: GroupProperties | None


@dataclass(frozen=True)
class GetCalendarResponse(APIResponse):
    """コントローラーのカレンダー情報。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): メーカー応答のtimestamp.time値。未設定時はNone。

        year (int): 年。

        month (int): 月。

        day (int): 日。

        hour (int): 時。

        minute (int): 分。

        second (int): 秒。

        millisecond (int): ミリ秒。
    """

    year: int
    month: int
    day: int
    hour: int
    minute: int
    second: int
    millisecond: int


def _call(method_name, rpc, request, timeout):
    if timeout is not None and (
        isinstance(timeout, bool) or not isinstance(timeout, (int, float))
    ):
        raise YNXValidationError("timeout は数値またはNoneで指定してください")
    try:
        return rpc(request, timeout=timeout)
    except grpc.RpcError as exc:
        status = exc.code()
        raise YNXTransportError(
            f"SystemInfoService.{method_name} のgRPC通信に失敗しました",
            api_name=f"SystemInfoService.{method_name}",
            grpc_status_name=status.name if status is not None else None,
            grpc_status_code=status.value[0] if status is not None else None,
            details=exc.details(),
        ) from exc


def _metadata(response, enum_type):
    try:
        name = enum_type.Name(response.status)
    except ValueError:
        name = f"UNKNOWN_STATUS_{response.status}"
    timestamp = response.timestamp.time if response.HasField("timestamp") else None
    return {"status": StatusCode(response.status, name), "timestamp": timestamp}


def _enum(enum_type, value):
    try:
        return enum_type(value)
    except ValueError:
        return value


def _properties(value):
    selected = value.WhichOneof("no")
    return GroupProperties(
        group_name=value.group_name,
        group_type=_enum(GroupType, value.group_type),
        robot_no=value.robot_no if selected == "robot_no" else None,
        base_no=value.base_no if selected == "base_no" else None,
        station_no=value.station_no if selected == "station_no" else None,
        axis_num=value.axis_num,
        axis_bit=value.axis_bit,
        axis_types=[_enum(AxisType, axis) for axis in value.axis_types],
        max_linear_speed=value.max_linear_speed,
        max_rotational_speed=value.max_rotational_speed,
        max_joint_speeds=list(value.max_joint_speeds),
        max_axis_limits=list(value.max_axis_limits),
        min_axis_limits=list(value.min_axis_limits),
    )


class SystemInfoAPI:
    """コントローラーの構成、バージョン、カレンダーを取得するAPI。"""

    def __init__(self, channel: grpc.Channel) -> None:
        """SystemInfo APIを初期化する。

        Args:
            channel (grpc.Channel): コントローラーへのgRPC通信チャネル。

        """
        self.stub = system_info_pb2_grpc.SystemInfoServiceStub(channel)

    def get_firmware_version(self, timeout: float | None = None) -> GetFirmwareVersionResponse:
        """コントローラー形式とファームウェアバージョンを取得する。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetFirmwareVersionResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                string_version_firmware (str): コントローラー形式とバージョンの文字列。

                controller_type (ControllerType | int): コントローラー種別。
                    未知の値はint。

                version (VersionFirmware | None): 詳細バージョン。
                    応答に含まれない場合はNone。
        """
        response = _call(
            "GetFirmwareVersion", self.stub.GetFirmwareVersion,
            system_info_pb2.GetFirmwareVersionRequest(), timeout,
        )
        version = None
        if response.HasField("version"):
            version = VersionFirmware(
                major_version=response.version.major_version,
                minor_version=response.version.minor_version,
                user_version=response.version.user_version,
                user_code=response.version.user_code,
            )
        return GetFirmwareVersionResponse(
            string_version_firmware=response.string_version_firmware,
            controller_type=_enum(ControllerType, response.controller_type),
            version=version,
            **_metadata(response, system_info_pb2.GetFirmwareVersionResponse.Status),
        )

    def get_configuration(self, timeout: float | None = None) -> GetConfigurationResponse:
        """有効な制御グループと各機器の数を取得する。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetConfigurationResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                group_bit (int): 有効グループのビット集合。最下位ビットはグループ0。

                group_num (int): 有効な制御グループ数。

                robot_num (int): ロボット数。

                base_num (int): ベース数。

                station_num (int): ステーション数。
        """
        response = _call(
            "GetConfiguration", self.stub.GetConfiguration,
            system_info_pb2.GetConfigurationRequest(), timeout,
        )
        return GetConfigurationResponse(
            group_bit=response.group_bit,
            group_num=response.group_num,
            robot_num=response.robot_num,
            base_num=response.base_num,
            station_num=response.station_num,
            **_metadata(response, system_info_pb2.GetConfigurationResponse.Status),
        )

    def get_group_properties(
        self, group_no: int, timeout: float | None = None,
    ) -> GetGroupPropertiesResponse:
        """指定グループの軸構成や速度、軸制限を取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetGroupPropertiesResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                properties (GroupProperties | None): グループの軸構成、
                    速度、軸制限。応答に含まれない場合はNone。
        """
        if type(group_no) is not int or not -(2**31) <= group_no < 2**31:
            raise YNXValidationError("group_no はint32の範囲のint型で指定してください")
        response = _call(
            "GetGroupProperties", self.stub.GetGroupProperties,
            system_info_pb2.GetGroupPropertiesRequest(group_no=group_no), timeout,
        )
        return GetGroupPropertiesResponse(
            properties=_properties(response.properties) if response.HasField("properties") else None,
            **_metadata(response, system_info_pb2.GetGroupPropertiesResponse.Status),
        )

    def get_calendar(self, timeout: float | None = None) -> GetCalendarResponse:
        """コントローラーのカレンダー情報を取得する。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetCalendarResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                year (int): 年。

                month (int): 月。

                day (int): 日。

                hour (int): 時。

                minute (int): 分。

                second (int): 秒。

                millisecond (int): ミリ秒。
        """
        response = _call(
            "GetCalendar", self.stub.GetCalendar,
            system_info_pb2.GetCalendarRequest(), timeout,
        )
        return GetCalendarResponse(
            year=response.year,
            month=response.month,
            day=response.day,
            hour=response.hour,
            minute=response.minute,
            second=response.second,
            millisecond=response.millisecond,
            **_metadata(response, system_info_pb2.GetCalendarResponse.Status),
        )
