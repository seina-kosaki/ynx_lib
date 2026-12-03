import os
import sys
from dataclasses import dataclass
from enum import IntEnum

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import system_info_pb2, system_info_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ..types.common import APIResponse, StatusCode, Timestamp


class ControllerType(IntEnum):
    """コントローラーの種類。"""

    UNSPECIFIED = 0
    YNX1000 = 1


class GroupType(IntEnum):
    """制御グループの種類。"""

    UNSPECIFIED = 0
    ROBOT = 1
    BASE = 2
    STATION = 3


class AxisType(IntEnum):
    """制御軸の種類。"""

    UNSPECIFIED = 0
    UNKNOWN = 1
    ROTATE = 2
    LINEAR = 3


@dataclass(frozen=True)
class VersionFirmware:
    """ファームウェアのバージョン情報。"""

    major_version: int
    minor_version: int
    user_version: int
    user_code: int


@dataclass(frozen=True)
class GroupProperties:
    """制御グループの軸構成、速度および軸制限。

    robot_no、base_no、station_noは応答で選択された番号だけが設定される。
    未知のグループ種別や軸種別は整数のまま保持する。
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
    """コントローラー形式とファームウェアバージョン。"""

    string_version_firmware: str
    controller_type: ControllerType | int
    version: VersionFirmware | None


@dataclass(frozen=True)
class GetConfigurationResponse(APIResponse):
    """制御グループとロボット、ベース、ステーションの構成。

    group_bitの最下位ビットはグループ番号0に対応する。
    """

    group_bit: int
    group_num: int
    robot_num: int
    base_num: int
    station_num: int


@dataclass(frozen=True)
class GetGroupPropertiesResponse(APIResponse):
    """グループ属性の応答。属性がない場合propertiesはNone。"""

    properties: GroupProperties | None


@dataclass(frozen=True)
class GetCalendarResponse(APIResponse):
    """コントローラーのカレンダー情報。"""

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
    timestamp = Timestamp(response.timestamp.time) if response.HasField("timestamp") else None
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

    def __init__(self, channel):
        self.stub = system_info_pb2_grpc.SystemInfoServiceStub(channel)

    def get_firmware_version(self, timeout: float | None = None) -> GetFirmwareVersionResponse:
        """コントローラー形式とファームウェアバージョンを取得する。"""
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
        """有効な制御グループと各機器の数を取得する。"""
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
        """指定グループの軸構成や速度、軸制限を取得する。"""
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
        """コントローラーのカレンダー情報を取得する。"""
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
