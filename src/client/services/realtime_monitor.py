"""RealtimeMonitorService API実装。位置・トルク取得、ストリーム対応。"""

import os
import sys
from dataclasses import dataclass
from typing import NamedTuple
from typing import Any, Generic, Iterator, TypeVar

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import position_types_pb2, monitor_api_pb2 as realtime_monitor_pb2, monitor_api_pb2_grpc as realtime_monitor_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ._stream_cancellation import StreamCancellation
from ._stream_validation import validate_rate
from ..types.common import StatusCode
from ..types.position import (
    AxesPos,
    CartesianPos,
    PosConfig,
    PosConfigAngle180,
    PosConfigElbow,
    PosConfigFlip,
    PosConfigSide,
    PositionType,
    PulsePos,
    TorqueUnit,
)


# レスポンス型（単発 RPC）


class GetPulseResponse(NamedTuple):
    """GetPulse応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        pulse_pos (PulsePos): パルス位置。
    """

    status: StatusCode
    timestamp: int | None
    position: list[int]


class GetAxesPosResponse(NamedTuple):
    """GetAxesPos応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        axes_pos (AxesPos): 軸位置。
    """

    status: StatusCode
    timestamp: int | None
    position: list[float]


@dataclass(frozen=True)
class MonitorCartesianInfo:
    aux: float
    pos_config: PosConfig
    tool_no: int


@dataclass(frozen=True)
class MonitorFeedbackPulseStreamInfo:
    tool_no: int


class GetCartesianPosResponse(NamedTuple):
    """GetCartesianPos応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        cartesian_pos (CartesianPos): 直交位置。

        tool_no (int): 応答が示すツール番号。
    """

    status: StatusCode
    timestamp: int | None
    position: list[float]
    info: MonitorCartesianInfo


class GetFeedbackPulseResponse(NamedTuple):
    """GetFeedbackPulse応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        pulse_pos (PulsePos): フィードバックパルス位置。
    """

    status: StatusCode
    timestamp: int | None
    position: list[int]


class GetFeedbackAxesPosResponse(NamedTuple):
    """GetFeedbackAxesPos応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        axes_pos (AxesPos): フィードバック軸位置。
    """

    status: StatusCode
    timestamp: int | None
    position: list[float]


class GetFeedbackCartesianPosResponse(NamedTuple):
    """GetFeedbackCartesianPos応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        cartesian_pos (CartesianPos): フィードバック直交位置。

        tool_no (int): 応答が示すツール番号。
    """

    status: StatusCode
    timestamp: int | None
    position: list[float]
    info: MonitorCartesianInfo


class GetFeedbackTorqueResponse(NamedTuple):
    """GetFeedbackTorque応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        trq (list[float]): グループのトルク値配列。
    """

    status: StatusCode
    timestamp: int | None
    trq: list[float]


# レスポンス型（ストリーム RPC）


class GetPulseStreamResponse(NamedTuple):
    """GetPulseStreamの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        pulse_pos (PulsePos): パルス位置。
    """

    status: StatusCode
    timestamp: int | None
    position: list[int]


class GetAxesPosStreamResponse(NamedTuple):
    """GetAxesPosStreamの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        axes_pos (AxesPos): 軸位置。
    """

    status: StatusCode
    timestamp: int | None
    position: list[float]


class GetCartesianPosStreamResponse(NamedTuple):
    """GetCartesianPosStreamの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        cartesian_pos (CartesianPos): 直交位置。

        tool_no (int): 応答が示すツール番号。
    """

    status: StatusCode
    timestamp: int | None
    position: list[float]
    info: MonitorCartesianInfo


class GetFeedbackPulseStreamResponse(NamedTuple):
    """GetFeedbackPulseStreamの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        pulse_pos (PulsePos): フィードバックパルス位置。

        tool_no (int): 応答が示すツール番号。
    """

    status: StatusCode
    timestamp: int | None
    position: list[int]
    info: MonitorFeedbackPulseStreamInfo


class GetFeedbackAxesPosStreamResponse(NamedTuple):
    """GetFeedbackAxesPosStreamの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        axes_pos (AxesPos): フィードバック軸位置。
    """

    status: StatusCode
    timestamp: int | None
    position: list[float]


class GetFeedbackCartesianPosStreamResponse(NamedTuple):
    """GetFeedbackCartesianPosStreamの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        cartesian_pos (CartesianPos): フィードバック直交位置。

        tool_no (int): 応答が示すツール番号。
    """

    status: StatusCode
    timestamp: int | None
    position: list[float]
    info: MonitorCartesianInfo


class GetFeedbackTorqueStreamResponse(NamedTuple):
    """GetFeedbackTorqueStreamの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        trq (list[float]): グループのトルク値配列。
    """

    status: StatusCode
    timestamp: int | None
    trq: list[float]


# ストリーム型


T = TypeVar("T")


class RealtimeMonitorStream(Generic[T]):
    """反復可能なストリーム。cancel() と with コンテキストマネージャーに対応。"""

    def __init__(self, grpc_stream: Any, factory: Any, method_name: str):
        self._grpc_stream = grpc_stream
        self._factory = factory
        self._method_name = method_name
        self._cancellation = StreamCancellation()

    def __iter__(self) -> Iterator[T]:
        if self._cancellation.is_cancelled():
            return
        try:
            for pb_response in self._grpc_stream:
                if self._cancellation.is_cancelled():
                    break
                response = self._factory(pb_response)
                if not self._cancellation.try_commit():
                    break
                yield response
        except grpc.RpcError as exc:
            if not (self._cancellation.is_cancelled() and exc.code() == grpc.StatusCode.CANCELLED):
                self._raise_transport_error(exc)

    def cancel(self) -> None:
        """ストリームをキャンセルする。"""
        if self._cancellation.try_cancel() and hasattr(self._grpc_stream, "cancel"):
            self._grpc_stream.cancel()

    def __enter__(self) -> "RealtimeMonitorStream[T]":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.cancel()

    def _raise_transport_error(self, exc: grpc.RpcError) -> None:
        status = exc.code()
        status_name = status.name if status is not None else None
        status_code = status.value[0] if status is not None else None
        details = exc.details()
        status_description = (
            f"{status_name} ({status_code})" if status_name is not None else "不明"
        )
        message = (
            f"RealtimeMonitorService.{self._method_name} の gRPC 通信に失敗しました"
            f"（{status_description}）。"
        )
        if details:
            message += f" 詳細: {details}"
        raise YNXTransportError(
            message,
            api_name=f"RealtimeMonitorService.{self._method_name}",
            grpc_status_name=status_name,
            grpc_status_code=status_code,
            details=details,
        )


# Helper 関数


def _status(response: Any) -> StatusCode:
    """protobuf status を StatusCode に変換。"""
    status = response.status
    status_type = response.DESCRIPTOR.enum_types_by_name["Status"]
    value = status_type.values_by_number.get(status)
    name = value.name if value is not None else f"UNKNOWN_STATUS_{status}"
    return StatusCode(code=status, name=name)


def _timestamp(response: Any) -> int | None:
    """protobufの時刻値を返す。未設定ならNone。"""
    if not response.HasField("timestamp"):
        return None
    return response.timestamp.time


def _to_enum(enum_type: type, value: int) -> Any:
    """値を enum に変換。未知値は int で返す。"""
    try:
        return enum_type(value)
    except ValueError:
        return value


def _flatten_frame(pb_frame: Any) -> list[float]:
    """protobuf Frame を [x, y, z, rx, ry, rz] に平坦化。"""
    if not pb_frame:
        return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    point = pb_frame.point
    orient = pb_frame.orient
    return [point.x, point.y, point.z, orient.rx, orient.ry, orient.rz]


def _to_pos_config(pb_pos_config: Any) -> PosConfig:
    """protobuf PosConfig を公開型に変換。"""
    return PosConfig(
        side=_to_enum(PosConfigSide, pb_pos_config.side),
        elbow=_to_enum(PosConfigElbow, pb_pos_config.elbow),
        flip=_to_enum(PosConfigFlip, pb_pos_config.flip),
        r180=_to_enum(PosConfigAngle180, pb_pos_config.r180),
        t180=_to_enum(PosConfigAngle180, pb_pos_config.t180),
        s180=_to_enum(PosConfigAngle180, pb_pos_config.s180),
        ex1=pb_pos_config.ex1,
        ex2=pb_pos_config.ex2,
    )


def _to_cartesian_response(
    pb_cartesian_pos: Any, tool_no: int
) -> tuple[list[float], MonitorCartesianInfo]:
    """protobuf直交位置をpositionと付加情報へ変換する。"""
    return (
        _flatten_frame(pb_cartesian_pos.pos),
        MonitorCartesianInfo(
            aux=pb_cartesian_pos.aux,
            pos_config=_to_pos_config(pb_cartesian_pos.pos_config),
            tool_no=tool_no,
        ),
    )


def _validate_timeout(timeout: float | None) -> None:
    """timeout の型をチェック。"""
    if timeout is not None and (
        isinstance(timeout, bool) or not isinstance(timeout, (int, float))
    ):
        raise YNXValidationError("timeout は数値または None で指定してください")


def _validate_pos_type(pos_type: PositionType | int) -> None:
    """pos_type をチェック。Enum 値のみ受け入れ。"""
    if isinstance(pos_type, bool):
        raise YNXValidationError("pos_type は PositionType の値である必要があります")
    if isinstance(pos_type, int):
        try:
            PositionType(pos_type)
        except ValueError:
            raise YNXValidationError(
                f"pos_type は PositionType の値である必要があります。受け取った値: {pos_type}"
            )
    elif not isinstance(pos_type, PositionType):
        raise YNXValidationError("pos_type は PositionType の値である必要があります")


def _validate_frame_aux_no(pos_type: PositionType | int, frame_aux_no: int | None) -> None:
    if pos_type in (PositionType.USER, PositionType.TOOL) and frame_aux_no is None:
        raise YNXValidationError("USERまたはTOOLの座標では frame_aux_no を指定してください")


def _validate_unit_type(unit_type: TorqueUnit | int) -> None:
    """unit_type をチェック。Enum 値のみ受け入れ。"""
    if isinstance(unit_type, bool):
        raise YNXValidationError("unit_type は TorqueUnit の値である必要があります")
    if isinstance(unit_type, int):
        try:
            TorqueUnit(unit_type)
        except ValueError:
            raise YNXValidationError(
                f"unit_type は TorqueUnit の値である必要があります。受け取った値: {unit_type}"
            )
    elif not isinstance(unit_type, TorqueUnit):
        raise YNXValidationError("unit_type は TorqueUnit の値である必要があります")


def _call_rpc(
    method_name: str, rpc: Any, request: Any, timeout: float | None
) -> Any:
    """gRPC RPC を呼び出し。エラーを YNXTransportError に変換。"""
    try:
        return rpc(request, timeout=timeout)
    except grpc.RpcError as exc:
        status = exc.code()
        status_name = status.name if status is not None else None
        status_code = status.value[0] if status is not None else None
        details = exc.details()
        status_description = (
            f"{status_name} ({status_code})" if status_name is not None else "不明"
        )
        message = (
            f"RealtimeMonitorService.{method_name} の gRPC 通信に失敗しました"
            f"（{status_description}）。"
        )
        if details:
            message += f" 詳細: {details}"
        raise YNXTransportError(
            message,
            api_name=f"RealtimeMonitorService.{method_name}",
            grpc_status_name=status_name,
            grpc_status_code=status_code,
            details=details,
        )


class RealtimeMonitorAPI:
    """位置とトルクの単発取得および連続取得を行うAPI。

    指令はモーターへの入力、フィードバックはモーターからの出力を表す。
    軸位置の単位は軸に応じて度またはmm。
    """

    def __init__(self, channel: grpc.Channel):
        """APIの通信チャネルを初期化する。

        Args:
            channel (grpc.Channel): コントローラーへのgRPC通信チャネル。
        """
        self._stub = realtime_monitor_pb2_grpc.RealtimeMonitorServiceStub(channel)

    # 単発 RPC

    def get_pulse(
        self, group_no: int, timeout: float | None = None
    ) -> GetPulseResponse:
        """GetPulse: パルス座標を取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetPulseResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                pulse_pos (PulsePos): パルス位置。
        """
        _validate_timeout(timeout)
        request = realtime_monitor_pb2.GetPulseRequest(group_no=group_no)
        response = _call_rpc("GetPulse", self._stub.GetPulse, request, timeout)
        return GetPulseResponse(
            position=list(response.pulse_pos.pos),
            status=_status(response),
            timestamp=_timestamp(response),
        )

    def get_axes_pos(
        self, group_no: int, timeout: float | None = None
    ) -> GetAxesPosResponse:
        """GetAxesPos: 軸角度座標を取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetAxesPosResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                axes_pos (AxesPos): 軸位置。
        """
        _validate_timeout(timeout)
        request = realtime_monitor_pb2.GetAxesPosRequest(group_no=group_no)
        response = _call_rpc("GetAxesPos", self._stub.GetAxesPos, request, timeout)
        return GetAxesPosResponse(
            position=list(response.axes_pos.pos),
            status=_status(response),
            timestamp=_timestamp(response),
        )

    def get_cartesian_pos(
        self,
        group_no: int,
        tool_no: int,
        pos_type: PositionType | int,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> GetCartesianPosResponse:
        """GetCartesianPos: 直交座標を取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            tool_no (int): 使用するツール番号。

            pos_type (PositionType | int): 取得する座標種別。PositionTypeまたは対応する整数値。

            frame_aux_no (int | None): 座標フレーム番号。USERまたはTOOLでは必須。省略時は未設定。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetCartesianPosResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                cartesian_pos (CartesianPos): 直交位置。

                tool_no (int): 応答が示すツール番号。
        """
        _validate_timeout(timeout)
        _validate_pos_type(pos_type)
        _validate_frame_aux_no(pos_type, frame_aux_no)
        request = realtime_monitor_pb2.GetCartesianPosRequest(
            group_no=group_no, tool_no=tool_no, pos_type=int(pos_type)
        )
        if frame_aux_no is not None:
            request.frame_aux_no = frame_aux_no
        response = _call_rpc(
            "GetCartesianPos", self._stub.GetCartesianPos, request, timeout
        )
        position, info = _to_cartesian_response(
            response.cartesian_pos, response.tool_no
        )
        return GetCartesianPosResponse(
            position=position,
            info=info,
            status=_status(response),
            timestamp=_timestamp(response),
        )

    def get_feedback_pulse(
        self, group_no: int, timeout: float | None = None
    ) -> GetFeedbackPulseResponse:
        """GetFeedbackPulse: フィードバックパルス座標を取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetFeedbackPulseResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                pulse_pos (PulsePos): フィードバックパルス位置。
        """
        _validate_timeout(timeout)
        request = realtime_monitor_pb2.GetFeedbackPulseRequest(group_no=group_no)
        response = _call_rpc(
            "GetFeedbackPulse", self._stub.GetFeedbackPulse, request, timeout
        )
        return GetFeedbackPulseResponse(
            position=list(response.pulse_pos.pos),
            status=_status(response),
            timestamp=_timestamp(response),
        )

    def get_feedback_axes_pos(
        self, group_no: int, timeout: float | None = None
    ) -> GetFeedbackAxesPosResponse:
        """GetFeedbackAxesPos: フィードバック軸位置を取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetFeedbackAxesPosResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                axes_pos (AxesPos): フィードバック軸位置。
        """
        _validate_timeout(timeout)
        request = realtime_monitor_pb2.GetFeedbackAxesPosRequest(group_no=group_no)
        response = _call_rpc(
            "GetFeedbackAxesPos", self._stub.GetFeedbackAxesPos, request, timeout
        )
        return GetFeedbackAxesPosResponse(
            position=list(response.axes_pos.pos),
            status=_status(response),
            timestamp=_timestamp(response),
        )

    def get_feedback_cartesian_pos(
        self,
        group_no: int,
        tool_no: int,
        pos_type: PositionType | int,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> GetFeedbackCartesianPosResponse:
        """GetFeedbackCartesianPos: フィードバック直交位置を取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            tool_no (int): 使用するツール番号。

            pos_type (PositionType | int): 取得する座標種別。PositionTypeまたは対応する整数値。

            frame_aux_no (int | None): 座標フレーム番号。USERまたはTOOLでは必須。省略時は未設定。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetFeedbackCartesianPosResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                cartesian_pos (CartesianPos): フィードバック直交位置。

                tool_no (int): 応答が示すツール番号。
        """
        _validate_timeout(timeout)
        _validate_pos_type(pos_type)
        _validate_frame_aux_no(pos_type, frame_aux_no)
        request = realtime_monitor_pb2.GetFeedbackCartesianPosRequest(
            group_no=group_no, tool_no=tool_no, pos_type=int(pos_type)
        )
        if frame_aux_no is not None:
            request.frame_aux_no = frame_aux_no
        response = _call_rpc(
            "GetFeedbackCartesianPos",
            self._stub.GetFeedbackCartesianPos,
            request,
            timeout,
        )
        position, info = _to_cartesian_response(
            response.cartesian_pos, response.tool_no
        )
        return GetFeedbackCartesianPosResponse(
            position=position,
            info=info,
            status=_status(response),
            timestamp=_timestamp(response),
        )

    def get_feedback_torque(
        self,
        group_no: int,
        unit_type: TorqueUnit | int,
        timeout: float | None = None,
    ) -> GetFeedbackTorqueResponse:
        """GetFeedbackTorque: トルクフィードバックを取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            unit_type (TorqueUnit | int): トルクの単位。TorqueUnitまたは対応する整数値。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetFeedbackTorqueResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                trq (list[float]): グループのトルク値配列。
        """
        _validate_timeout(timeout)
        _validate_unit_type(unit_type)
        request = realtime_monitor_pb2.GetFeedbackTorqueRequest(
            group_no=group_no, unit_type=int(unit_type)
        )
        response = _call_rpc(
            "GetFeedbackTorque", self._stub.GetFeedbackTorque, request, timeout
        )
        return GetFeedbackTorqueResponse(
            trq=list(response.trq),
            status=_status(response),
            timestamp=_timestamp(response),
        )

    # ストリーム RPC

    def get_pulse_stream(
        self, group_no: int, rate: int | float, timeout: float | None = None
    ) -> RealtimeMonitorStream[GetPulseStreamResponse]:
        """GetPulseStream: パルス座標ストリームを取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            RealtimeMonitorStream[GetPulseStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                pulse_pos (PulsePos): パルス位置。
        """
        _validate_timeout(timeout)
        validate_rate(rate)
        request = realtime_monitor_pb2.GetPulseStreamRequest(
            group_no=group_no, rate=rate
        )

        def factory(pb_response):
            return GetPulseStreamResponse(
                position=list(pb_response.pulse_pos.pos),
                status=_status(pb_response),
                timestamp=_timestamp(pb_response),
            )

        grpc_stream = _call_rpc("GetPulseStream", self._stub.GetPulseStream, request, timeout)
        return RealtimeMonitorStream(grpc_stream, factory, "GetPulseStream")

    def get_axes_pos_stream(
        self, group_no: int, rate: int | float, timeout: float | None = None
    ) -> RealtimeMonitorStream[GetAxesPosStreamResponse]:
        """GetAxesPosStream: 軸位置ストリームを取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            RealtimeMonitorStream[GetAxesPosStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                axes_pos (AxesPos): 軸位置。
        """
        _validate_timeout(timeout)
        validate_rate(rate)
        request = realtime_monitor_pb2.GetAxesPosStreamRequest(
            group_no=group_no, rate=rate
        )

        def factory(pb_response):
            return GetAxesPosStreamResponse(
                position=list(pb_response.axes_pos.pos),
                status=_status(pb_response),
                timestamp=_timestamp(pb_response),
            )

        grpc_stream = _call_rpc("GetAxesPosStream", self._stub.GetAxesPosStream, request, timeout)
        return RealtimeMonitorStream(grpc_stream, factory, "GetAxesPosStream")

    def get_cartesian_pos_stream(
        self,
        group_no: int,
        tool_no: int,
        pos_type: PositionType | int,
        rate: int | float,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> RealtimeMonitorStream[GetCartesianPosStreamResponse]:
        """GetCartesianPosStream: 直交位置ストリームを取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            tool_no (int): 使用するツール番号。

            pos_type (PositionType | int): 取得する座標種別。PositionTypeまたは対応する整数値。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            frame_aux_no (int | None): 座標フレーム番号。USERまたはTOOLでは必須。省略時は未設定。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            RealtimeMonitorStream[GetCartesianPosStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                cartesian_pos (CartesianPos): 直交位置。

                tool_no (int): 応答が示すツール番号。
        """
        _validate_timeout(timeout)
        _validate_pos_type(pos_type)
        _validate_frame_aux_no(pos_type, frame_aux_no)
        validate_rate(rate)
        request = realtime_monitor_pb2.GetCartesianPosStreamRequest(
            group_no=group_no, tool_no=tool_no, pos_type=int(pos_type), rate=rate
        )
        if frame_aux_no is not None:
            request.frame_aux_no = frame_aux_no

        def factory(pb_response):
            position, info = _to_cartesian_response(
                pb_response.cartesian_pos, pb_response.tool_no
            )
            return GetCartesianPosStreamResponse(
                position=position,
                info=info,
                status=_status(pb_response),
                timestamp=_timestamp(pb_response),
            )

        grpc_stream = _call_rpc("GetCartesianPosStream", self._stub.GetCartesianPosStream, request, timeout)
        return RealtimeMonitorStream(grpc_stream, factory, "GetCartesianPosStream")

    def get_feedback_pulse_stream(
        self, group_no: int, rate: int | float, timeout: float | None = None
    ) -> RealtimeMonitorStream[GetFeedbackPulseStreamResponse]:
        """GetFeedbackPulseStream: フィードバックパルス位置ストリームを取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            RealtimeMonitorStream[GetFeedbackPulseStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                pulse_pos (PulsePos): フィードバックパルス位置。

                tool_no (int): 応答が示すツール番号。
        """
        _validate_timeout(timeout)
        validate_rate(rate)
        request = realtime_monitor_pb2.GetFeedbackPulseStreamRequest(
            group_no=group_no, rate=rate
        )

        def factory(pb_response):
            return GetFeedbackPulseStreamResponse(
                position=list(pb_response.pulse_pos.pos),
                info=MonitorFeedbackPulseStreamInfo(tool_no=pb_response.tool_no),
                status=_status(pb_response),
                timestamp=_timestamp(pb_response),
            )

        grpc_stream = _call_rpc("GetFeedbackPulseStream", self._stub.GetFeedbackPulseStream, request, timeout)
        return RealtimeMonitorStream(grpc_stream, factory, "GetFeedbackPulseStream")

    def get_feedback_axes_pos_stream(
        self, group_no: int, rate: int | float, timeout: float | None = None
    ) -> RealtimeMonitorStream[GetFeedbackAxesPosStreamResponse]:
        """GetFeedbackAxesPosStream: フィードバック軸位置ストリームを取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            RealtimeMonitorStream[GetFeedbackAxesPosStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                axes_pos (AxesPos): フィードバック軸位置。
        """
        _validate_timeout(timeout)
        validate_rate(rate)
        request = realtime_monitor_pb2.GetFeedbackAxesPosStreamRequest(
            group_no=group_no, rate=rate
        )

        def factory(pb_response):
            return GetFeedbackAxesPosStreamResponse(
                position=list(pb_response.axes_pos.pos),
                status=_status(pb_response),
                timestamp=_timestamp(pb_response),
            )

        grpc_stream = _call_rpc("GetFeedbackAxesPosStream", self._stub.GetFeedbackAxesPosStream, request, timeout)
        return RealtimeMonitorStream(grpc_stream, factory, "GetFeedbackAxesPosStream")

    def get_feedback_cartesian_pos_stream(
        self,
        group_no: int,
        tool_no: int,
        pos_type: PositionType | int,
        rate: int | float,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> RealtimeMonitorStream[GetFeedbackCartesianPosStreamResponse]:
        """GetFeedbackCartesianPosStream: フィードバック直交位置ストリームを取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            tool_no (int): 使用するツール番号。

            pos_type (PositionType | int): 取得する座標種別。PositionTypeまたは対応する整数値。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            frame_aux_no (int | None): 座標フレーム番号。USERまたはTOOLでは必須。省略時は未設定。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            RealtimeMonitorStream[GetFeedbackCartesianPosStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                cartesian_pos (CartesianPos): フィードバック直交位置。

                tool_no (int): 応答が示すツール番号。
        """
        _validate_timeout(timeout)
        _validate_pos_type(pos_type)
        _validate_frame_aux_no(pos_type, frame_aux_no)
        validate_rate(rate)
        request = realtime_monitor_pb2.GetFeedbackCartesianPosStreamRequest(
            group_no=group_no, tool_no=tool_no, pos_type=int(pos_type), rate=rate
        )
        if frame_aux_no is not None:
            request.frame_aux_no = frame_aux_no

        def factory(pb_response):
            position, info = _to_cartesian_response(
                pb_response.cartesian_pos, pb_response.tool_no
            )
            return GetFeedbackCartesianPosStreamResponse(
                position=position,
                info=info,
                status=_status(pb_response),
                timestamp=_timestamp(pb_response),
            )

        grpc_stream = _call_rpc("GetFeedbackCartesianPosStream", self._stub.GetFeedbackCartesianPosStream, request, timeout)
        return RealtimeMonitorStream(grpc_stream, factory, "GetFeedbackCartesianPosStream")

    def get_feedback_torque_stream(
        self,
        group_no: int,
        unit_type: TorqueUnit | int,
        rate: int | float,
        timeout: float | None = None,
    ) -> RealtimeMonitorStream[GetFeedbackTorqueStreamResponse]:
        """GetFeedbackTorqueStream: トルクフィードバックストリームを取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            unit_type (TorqueUnit | int): トルクの単位。TorqueUnitまたは対応する整数値。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            RealtimeMonitorStream[GetFeedbackTorqueStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                trq (list[float]): グループのトルク値配列。
        """
        _validate_timeout(timeout)
        _validate_unit_type(unit_type)
        validate_rate(rate)
        request = realtime_monitor_pb2.GetFeedbackTorqueStreamRequest(
            group_no=group_no, unit_type=int(unit_type), rate=rate
        )

        def factory(pb_response):
            return GetFeedbackTorqueStreamResponse(
                trq=list(pb_response.trq),
                status=_status(pb_response),
                timestamp=_timestamp(pb_response),
            )

        grpc_stream = _call_rpc("GetFeedbackTorqueStream", self._stub.GetFeedbackTorqueStream, request, timeout)
        return RealtimeMonitorStream(grpc_stream, factory, "GetFeedbackTorqueStream")
