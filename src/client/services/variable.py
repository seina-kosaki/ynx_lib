import math
import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Generic, NamedTuple, TypeVar

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import variable_api_pb2, variable_api_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ..types._position_conversion import _position_data
from ..types.common import StatusCode
from ..types.position import (
    CartesianPos,
    PosConfig,
    PosConfigAngle180,
    PosConfigElbow,
    PosConfigFlip,
    PosConfigSide,
    PositionType,
    PulsePos,
)
from ._stream_cancellation import StreamCancellation
from ._stream_validation import _FLOAT32_MAX, validate_rate


@dataclass(frozen=True)
class PositionPoint:
    """位置変数の直交座標の並進成分。

    Attributes:
        x (float): X軸位置（mm）。

        y (float): Y軸位置（mm）。

        z (float): Z軸位置（mm）。
    """

    x: float
    y: float
    z: float


@dataclass(frozen=True)
class PositionOrientation:
    """位置変数の直交座標の姿勢成分。

    Attributes:
        rx (float): X軸回転（度）。

        ry (float): Y軸回転（度）。

        rz (float): Z軸回転（度）。
    """

    rx: float
    ry: float
    rz: float


@dataclass(frozen=True)
class PositionFrame:
    """位置変数のフレーム。不在の成分はprotobuf既定値。

    Attributes:
        point (PositionPoint): 並進成分。応答にない場合は各値0.0。

        orient (PositionOrientation): 姿勢成分。応答にない場合は各値0.0。
    """

    point: PositionPoint
    orient: PositionOrientation


@dataclass(frozen=True)
class CartesianPositionData:
    """位置変数の直交座標。不在のフレームや位置設定はprotobuf既定値。

    Attributes:
        pos (list[float]): [x, y, z, rx, ry, rz]の順。応答にない成分は0.0。

        aux (float): 補助軸の値。未設定と0を区別せず受信値を保持する。

        pos_config (PosConfig): 位置設定。応答にない場合はprotobuf既定値。
    """

    pos: list[float]
    aux: float
    pos_config: PosConfig


@dataclass(frozen=True)
class RobotCartesianInfo:
    position_type: PositionType
    tool_no: int
    frame_aux_no: int
    aux: float
    pos_config: PosConfig


@dataclass(frozen=True)
class RobotPulseInfo:
    position_type: PositionType
    tool_no: int
    frame_aux_no: int


@dataclass(frozen=True)
class RobotUnselectedInfo:
    position_type: None
    tool_no: int
    frame_aux_no: int


@dataclass(frozen=True)
class BaseCartesianInfo:
    position_type: PositionType
    aux: float
    pos_config: PosConfig


@dataclass(frozen=True)
class BasePulseInfo:
    position_type: PositionType


@dataclass(frozen=True)
class BaseUnselectedInfo:
    position_type: None


@dataclass(frozen=True)
class StationPulseInfo:
    position_type: PositionType


@dataclass(frozen=True)
class StationUnselectedInfo:
    position_type: None


class GetByteVariableResponse(NamedTuple):
    """BYTE変数の単発取得応答。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        value (int): コントローラーから取得したBYTE変数値。
    """

    status: StatusCode
    timestamp: int | None
    value: int


class GetByteVariableStreamResponse(NamedTuple):
    """BYTE変数ストリームの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        value (int): コントローラーから取得したBYTE変数値。
    """

    status: StatusCode
    timestamp: int | None
    value: int


class GetIntegerVariableResponse(NamedTuple):
    """INTEGER変数の単発取得応答。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        value (int): コントローラーから取得したINTEGER変数値。
    """

    status: StatusCode
    timestamp: int | None
    value: int


class GetIntegerVariableStreamResponse(NamedTuple):
    """INTEGER変数ストリームの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        value (int): コントローラーから取得したINTEGER変数値。
    """

    status: StatusCode
    timestamp: int | None
    value: int


class GetDoubleVariableResponse(NamedTuple):
    """DOUBLE変数の単発取得応答。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        value (int): コントローラーから取得したDOUBLE変数値。
            公開型はint。
    """

    status: StatusCode
    timestamp: int | None
    value: int


class GetDoubleVariableStreamResponse(NamedTuple):
    """DOUBLE変数ストリームの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        value (int): コントローラーから取得したDOUBLE変数値。
            公開型はint。
    """

    status: StatusCode
    timestamp: int | None
    value: int


class GetRealVariableResponse(NamedTuple):
    """REAL変数の単発取得応答。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        value (float): コントローラーから取得したREAL変数値。
    """

    status: StatusCode
    timestamp: int | None
    value: float


class GetRealVariableStreamResponse(NamedTuple):
    """REAL変数ストリームの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        value (float): コントローラーから取得したREAL変数値。
    """

    status: StatusCode
    timestamp: int | None
    value: float


class GetStringVariableResponse(NamedTuple):
    """STRING変数の単発取得応答。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        value (str): コントローラーから取得したSTRING変数値。
    """

    status: StatusCode
    timestamp: int | None
    value: str


class GetStringVariableStreamResponse(NamedTuple):
    """STRING変数ストリームの各応答。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        value (str): コントローラーから取得したSTRING変数値。
    """

    status: StatusCode
    timestamp: int | None
    value: str


class GetRobotPosVariableResponse(NamedTuple):
    """ロボット位置変数の単発取得応答。

    位置oneofが未選択ならinfo.position_typeとpositionはともにNone。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        position (list[int] | list[float] | None): パルスまたは直交位置。未選択時はNone。

        info (RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo):
            position_type、tool_no、frame_aux_noを保持する付加情報。
            直交位置ではauxとpos_configも保持する。番号は未設定と0を区別しない。
    """

    status: StatusCode
    timestamp: int | None
    position: list[int] | list[float] | None
    info: RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo


class GetRobotPosVariableStreamResponse(NamedTuple):
    """ロボット位置変数ストリームの各応答。

    位置oneofが未選択ならinfo.position_typeとpositionはともにNone。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        position (list[int] | list[float] | None): パルスまたは直交位置。未選択時はNone。

        info (RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo):
            position_type、tool_no、frame_aux_noを保持する付加情報。
            直交位置ではauxとpos_configも保持する。番号は未設定と0を区別しない。
    """

    status: StatusCode
    timestamp: int | None
    position: list[int] | list[float] | None
    info: RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo


class GetBasePosVariableResponse(NamedTuple):
    """ベース位置変数の単発取得応答。

    位置oneofが未選択ならinfo.position_typeとpositionはともにNone。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        position (list[int] | list[float] | None): パルスまたは直交位置。未選択時はNone。

        info (BaseCartesianInfo | BasePulseInfo | BaseUnselectedInfo):
            position_typeを保持する付加情報。直交位置ではauxとpos_configも保持する。
    """

    status: StatusCode
    timestamp: int | None
    position: list[int] | list[float] | None
    info: BaseCartesianInfo | BasePulseInfo | BaseUnselectedInfo


class GetBasePosVariableStreamResponse(NamedTuple):
    """ベース位置変数ストリームの各応答。

    位置oneofが未選択ならinfo.position_typeとpositionはともにNone。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        position (list[int] | list[float] | None): パルスまたは直交位置。未選択時はNone。

        info (BaseCartesianInfo | BasePulseInfo | BaseUnselectedInfo):
            position_typeを保持する付加情報。直交位置ではauxとpos_configも保持する。
    """

    status: StatusCode
    timestamp: int | None
    position: list[int] | list[float] | None
    info: BaseCartesianInfo | BasePulseInfo | BaseUnselectedInfo


class GetStationPosVariableResponse(NamedTuple):
    """ステーション位置変数の単発取得応答。

    位置oneofが未選択ならinfo.position_typeとpositionはともにNone。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        position (list[int] | None): 取得したパルス位置。未選択時はNone。

        info (StationPulseInfo | StationUnselectedInfo): position_typeを保持する付加情報。
    """

    status: StatusCode
    timestamp: int | None
    position: list[int] | None
    info: StationPulseInfo | StationUnselectedInfo


class GetStationPosVariableStreamResponse(NamedTuple):
    """ステーション位置変数ストリームの各応答。

    位置oneofが未選択ならinfo.position_typeとpositionはともにNone。

    Attributes:
        status (StatusCode): 取得結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。

        position (list[int] | None): 取得したパルス位置。未選択時はNone。

        info (StationPulseInfo | StationUnselectedInfo): position_typeを保持する付加情報。
    """

    status: StatusCode
    timestamp: int | None
    position: list[int] | None
    info: StationPulseInfo | StationUnselectedInfo


class SetByteVariableResponse(NamedTuple):
    """BYTE変数の書き込み応答。

    Attributes:
        status (StatusCode): 書き込み結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。
    """

    status: StatusCode
    timestamp: int | None


class SetIntegerVariableResponse(NamedTuple):
    """INTEGER変数の書き込み応答。

    Attributes:
        status (StatusCode): 書き込み結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。
    """

    status: StatusCode
    timestamp: int | None


class SetDoubleVariableResponse(NamedTuple):
    """DOUBLE変数の書き込み応答。

    Attributes:
        status (StatusCode): 書き込み結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。
    """

    status: StatusCode
    timestamp: int | None


class SetRealVariableResponse(NamedTuple):
    """REAL変数の書き込み応答。

    Attributes:
        status (StatusCode): 書き込み結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。
    """

    status: StatusCode
    timestamp: int | None


class SetStringVariableResponse(NamedTuple):
    """STRING変数の書き込み応答。

    Attributes:
        status (StatusCode): 書き込み結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。
    """

    status: StatusCode
    timestamp: int | None


class SetRobotPosVariableResponse(NamedTuple):
    """ロボット位置変数の書き込み応答。

    Attributes:
        status (StatusCode): 書き込み結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。
    """

    status: StatusCode
    timestamp: int | None


class SetBasePosVariableResponse(NamedTuple):
    """ベース位置変数の書き込み応答。

    Attributes:
        status (StatusCode): 書き込み結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。
    """

    status: StatusCode
    timestamp: int | None


class SetStationPosVariableResponse(NamedTuple):
    """ステーション位置変数の書き込み応答。

    Attributes:
        status (StatusCode): 書き込み結果の番号と名称。

        timestamp (int | None): 応答時刻。応答にない場合はNone。
    """

    status: StatusCode
    timestamp: int | None


def _integer(value, name, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise YNXValidationError(
            f"{name} は{minimum}〜{maximum}のint型で指定してください"
        )


def _int32(value, name):
    _integer(value, name, -(2**31), 2**31 - 1)


def _timeout(value):
    if value is not None and (
        isinstance(value, bool) or not isinstance(value, (int, float))
    ):
        raise YNXValidationError("timeout は数値またはNoneで指定してください")


def _real(value):
    if type(value) not in (int, float):
        raise YNXValidationError("value はintまたはfloat型で指定してください")
    if (type(value) is int or math.isfinite(value)) and abs(value) > _FLOAT32_MAX:
        raise YNXValidationError("value はfloat32の範囲内で指定してください")


def _string(value):
    if not isinstance(value, str):
        raise YNXValidationError("value はstr型で指定してください")
    try:
        encoded = value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise YNXValidationError(
            "value はUTF-8で表現できる文字列で指定してください"
        ) from exc
    if len(encoded) > 48:
        raise YNXValidationError("value はUTF-8で48バイト以内にしてください")


def _transport_error(method_name, exc):
    status = exc.code()
    return YNXTransportError(
        f"VariableService.{method_name} のgRPC通信に失敗しました",
        api_name=f"VariableService.{method_name}",
        grpc_status_name=status.name if status is not None else None,
        grpc_status_code=status.value[0] if status is not None else None,
        details=exc.details(),
    )


def _call(method_name, rpc, request, timeout):
    try:
        return rpc(request, timeout=timeout)
    except grpc.RpcError as exc:
        raise _transport_error(method_name, exc) from exc


def _metadata(response, rpc):
    enum_type = getattr(variable_api_pb2, f"{rpc}Response").Status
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


def _cartesian(value, position_type, kind, response):
    frame = value.pos
    pos = [
        frame.point.x,
        frame.point.y,
        frame.point.z,
        frame.orient.rx,
        frame.orient.ry,
        frame.orient.rz,
    ]
    source = value.pos_config
    config = PosConfig(
        _enum(PosConfigSide, source.side),
        _enum(PosConfigElbow, source.elbow),
        _enum(PosConfigFlip, source.flip),
        _enum(PosConfigAngle180, source.r180),
        _enum(PosConfigAngle180, source.t180),
        _enum(PosConfigAngle180, source.s180),
        source.ex1,
        source.ex2,
    )
    if kind == "robot":
        info = RobotCartesianInfo(
            position_type,
            response.tool_no,
            response.frame_aux_no,
            value.aux,
            config,
        )
    else:
        info = BaseCartesianInfo(position_type, value.aux, config)
    return pos, info


def _position(response, kind):
    field = response.WhichOneof("pos")
    if field is None:
        if kind == "robot":
            return None, RobotUnselectedInfo(
                None, response.tool_no, response.frame_aux_no
            )
        if kind == "base":
            return None, BaseUnselectedInfo(None)
        return None, StationUnselectedInfo(None)
    position_type = {
        "pulse": PositionType.PULSE,
        "base": PositionType.BASE,
        "robot": PositionType.ROBOT,
        "user": PositionType.USER,
        "tool": PositionType.TOOL,
    }[field]
    value = getattr(response, field)
    if field == "pulse":
        position = list(value.pos)
        if kind == "robot":
            return position, RobotPulseInfo(
                position_type, response.tool_no, response.frame_aux_no
            )
        if kind == "base":
            return position, BasePulseInfo(position_type)
        return position, StationPulseInfo(position_type)
    return _cartesian(value, position_type, kind, response)


def _result(response, rpc, response_type, kind):
    values = _metadata(response, rpc)
    if kind == "scalar":
        values["value"] = response.value
    elif kind in ("robot", "base", "station"):
        values["position"], values["info"] = _position(response, kind)
    return response_type(**values)


T = TypeVar("T")


class VariableStream(Generic[T], Iterator[T]):
    """変数の連続応答を反復する。cancelとwithによる終了に対応する。"""

    def __init__(self, stream, rpc, response_type, kind):
        self._stream = stream
        self._iterator = iter(stream)
        self._rpc = rpc
        self._response_type = response_type
        self._kind = kind
        self._cancellation = StreamCancellation()
        self._finished = False
        self._started = False

    def __iter__(self) -> Iterator[T]:
        return self

    def __next__(self) -> T:
        if self._finished or (self._cancellation.is_cancelled() and not self._started):
            raise StopIteration
        self._started = True
        try:
            response = next(self._iterator)
        except StopIteration:
            self._finished = True
            raise
        except grpc.RpcError as exc:
            self._finished = True
            if (
                self._cancellation.is_cancelled()
                and exc.code() == grpc.StatusCode.CANCELLED
            ):
                raise StopIteration from exc
            raise _transport_error(self._rpc, exc) from exc
        if self._cancellation.is_cancelled():
            self._finished = True
            raise StopIteration
        result = _result(response, self._rpc, self._response_type, self._kind)
        if not self._cancellation.try_commit():
            self._finished = True
            raise StopIteration
        return result

    def cancel(self):
        """ストリームをキャンセルする。繰り返し呼び出してもよい。"""
        if self._cancellation.try_cancel():
            self._stream.cancel()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.cancel()


class VariableAPI:
    """コントローラー変数の単発取得、連続取得、設定を行うAPI。

    ロボット動作中の変数書き換えは予期しない動作を招くおそれがある。
    位置応答で位置データが未設定の場合、info.position_typeとpositionはNone。
    """

    def __init__(self, channel: grpc.Channel) -> None:
        """Variable APIを初期化する。

        Args:
            channel (grpc.Channel): コントローラーへのgRPC通信チャネル。

        """
        self.stub = variable_api_pb2_grpc.VariableServiceStub(channel)

    def _get(self, rpc, no, timeout, response_type, kind):
        _int32(no, "no")
        _timeout(timeout)
        request = getattr(variable_api_pb2, f"{rpc}Request")(no=no)
        response = _call(rpc, getattr(self.stub, rpc), request, timeout)
        return _result(response, rpc, response_type, kind)

    def _stream(self, rpc, no, rate, timeout, response_type, kind):
        _int32(no, "no")
        validate_rate(rate)
        _timeout(timeout)
        request = getattr(variable_api_pb2, f"{rpc}Request")(no=no, rate=rate)
        stream = _call(rpc, getattr(self.stub, rpc), request, timeout)
        return VariableStream(stream, rpc, response_type, kind)

    def _set(self, rpc, no, value, timeout, response_type):
        _int32(no, "no")
        _timeout(timeout)
        if rpc == "SetByteVariable":
            _integer(value, "value", 0, 2**32 - 1)
        elif rpc in ("SetIntegerVariable", "SetDoubleVariable"):
            _int32(value, "value")
        elif rpc == "SetRealVariable":
            _real(value)
        else:
            _string(value)
        request = getattr(variable_api_pb2, f"{rpc}Request")(no=no, value=value)
        response = _call(rpc, getattr(self.stub, rpc), request, timeout)
        return _result(response, rpc, response_type, "set")

    def _set_position(
        self,
        rpc,
        no,
        position_type,
        position,
        timeout,
        response_type,
        *,
        tool_no=None,
        frame_aux_no=None,
    ):
        _int32(no, "no")
        _timeout(timeout)
        allowed = {
            "SetRobotPosVariable": (
                PositionType.PULSE,
                PositionType.BASE,
                PositionType.ROBOT,
                PositionType.USER,
                PositionType.TOOL,
            ),
            "SetBasePosVariable": (PositionType.PULSE, PositionType.BASE),
            "SetStationPosVariable": (PositionType.PULSE,),
        }[rpc]
        if not isinstance(position_type, PositionType) or position_type not in allowed:
            raise YNXValidationError(
                "position_type は対応するPositionTypeで指定してください"
            )
        if rpc == "SetRobotPosVariable":
            _int32(tool_no, "tool_no")
            if frame_aux_no is not None:
                _int32(frame_aux_no, "frame_aux_no")
            if position_type == PositionType.USER and frame_aux_no is None:
                raise YNXValidationError("USER位置にはframe_aux_noが必要です")
        field, value = _position_data(position_type, position, allow_tool=True)
        values = {"no": no, field: value}
        if rpc == "SetRobotPosVariable":
            values["tool_no"] = tool_no
            if frame_aux_no is not None:
                values["frame_aux_no"] = frame_aux_no
        request = getattr(variable_api_pb2, f"{rpc}Request")(**values)
        response = _call(rpc, getattr(self.stub, rpc), request, timeout)
        return _result(response, rpc, response_type, "set")

    def get_byte_variable(
        self, no: int, timeout: float | None = None
    ) -> GetByteVariableResponse:
        """指定番号のバイト型変数を取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetByteVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                value (int): 取得したBYTE変数値。
        """
        return self._get(
            "GetByteVariable", no, timeout, GetByteVariableResponse, "scalar"
        )

    def get_byte_variable_stream(
        self, no: int, rate: float, timeout: float | None = None
    ) -> VariableStream[GetByteVariableStreamResponse]:
        """指定番号のバイト型変数を連続取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            VariableStream[GetByteVariableStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                value (int): 取得したBYTE変数値。
        """
        return self._stream(
            "GetByteVariableStream",
            no,
            rate,
            timeout,
            GetByteVariableStreamResponse,
            "scalar",
        )

    def set_byte_variable(
        self, no: int, value: int, timeout: float | None = None
    ) -> SetByteVariableResponse:
        """指定番号のバイト型変数を設定する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            value (int): 設定するBYTE変数値。uint32の範囲（0〜4294967295）。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            SetByteVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 設定結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        return self._set("SetByteVariable", no, value, timeout, SetByteVariableResponse)

    def get_integer_variable(
        self, no: int, timeout: float | None = None
    ) -> GetIntegerVariableResponse:
        """指定番号の整数変数を取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetIntegerVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                value (int): 取得したINTEGER変数値。
        """
        return self._get(
            "GetIntegerVariable", no, timeout, GetIntegerVariableResponse, "scalar"
        )

    def get_integer_variable_stream(
        self, no: int, rate: float, timeout: float | None = None
    ) -> VariableStream[GetIntegerVariableStreamResponse]:
        """指定番号の整数変数を連続取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            VariableStream[GetIntegerVariableStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                value (int): 取得したINTEGER変数値。
        """
        return self._stream(
            "GetIntegerVariableStream",
            no,
            rate,
            timeout,
            GetIntegerVariableStreamResponse,
            "scalar",
        )

    def set_integer_variable(
        self, no: int, value: int, timeout: float | None = None
    ) -> SetIntegerVariableResponse:
        """指定番号の整数変数を設定する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            value (int): 設定する変数値。int32の範囲の整数。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            SetIntegerVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 設定結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        return self._set(
            "SetIntegerVariable", no, value, timeout, SetIntegerVariableResponse
        )

    def get_double_variable(
        self, no: int, timeout: float | None = None
    ) -> GetDoubleVariableResponse:
        """指定番号の二重変数を取得する。戻り値のvalueは整数。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetDoubleVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                value (int): 取得したDOUBLE変数値。公開型はint。
        """
        return self._get(
            "GetDoubleVariable", no, timeout, GetDoubleVariableResponse, "scalar"
        )

    def get_double_variable_stream(
        self, no: int, rate: float, timeout: float | None = None
    ) -> VariableStream[GetDoubleVariableStreamResponse]:
        """指定番号の二重変数を整数値として連続取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            VariableStream[GetDoubleVariableStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                value (int): 取得したDOUBLE変数値。公開型はint。
        """
        return self._stream(
            "GetDoubleVariableStream",
            no,
            rate,
            timeout,
            GetDoubleVariableStreamResponse,
            "scalar",
        )

    def set_double_variable(
        self, no: int, value: int, timeout: float | None = None
    ) -> SetDoubleVariableResponse:
        """指定番号の二重変数に整数値を設定する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            value (int): 設定する変数値。int32の範囲の整数。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            SetDoubleVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 設定結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        return self._set(
            "SetDoubleVariable", no, value, timeout, SetDoubleVariableResponse
        )

    def get_real_variable(
        self, no: int, timeout: float | None = None
    ) -> GetRealVariableResponse:
        """指定番号の実変数を取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetRealVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                value (float): 取得したREAL変数値。
        """
        return self._get(
            "GetRealVariable", no, timeout, GetRealVariableResponse, "scalar"
        )

    def get_real_variable_stream(
        self, no: int, rate: float, timeout: float | None = None
    ) -> VariableStream[GetRealVariableStreamResponse]:
        """指定番号の実変数を連続取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            VariableStream[GetRealVariableStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                value (float): 取得したREAL変数値。
        """
        return self._stream(
            "GetRealVariableStream",
            no,
            rate,
            timeout,
            GetRealVariableStreamResponse,
            "scalar",
        )

    def set_real_variable(
        self, no: int, value: int | float, timeout: float | None = None  # noqa: PYI041
    ) -> SetRealVariableResponse:
        """指定番号の実変数を設定する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            value (int | float): 設定するREAL変数値。boolは不可。有限値はfloat32の範囲内。非有限値も指定できる。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            SetRealVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 設定結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        return self._set("SetRealVariable", no, value, timeout, SetRealVariableResponse)

    def get_string_variable(
        self, no: int, timeout: float | None = None
    ) -> GetStringVariableResponse:
        """指定番号の文字列変数を取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetStringVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                value (str): 取得したSTRING変数値。
        """
        return self._get(
            "GetStringVariable", no, timeout, GetStringVariableResponse, "scalar"
        )

    def get_string_variable_stream(
        self, no: int, rate: float, timeout: float | None = None
    ) -> VariableStream[GetStringVariableStreamResponse]:
        """指定番号の文字列変数を連続取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            VariableStream[GetStringVariableStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                value (str): 取得したSTRING変数値。
        """
        return self._stream(
            "GetStringVariableStream",
            no,
            rate,
            timeout,
            GetStringVariableStreamResponse,
            "scalar",
        )

    def set_string_variable(
        self, no: int, value: str, timeout: float | None = None
    ) -> SetStringVariableResponse:
        """指定番号の文字列変数を設定する。valueはUTF-8で48バイト以内。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            value (str): 設定するSTRING変数値。UTF-8で48バイト以下。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            SetStringVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 設定結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        return self._set(
            "SetStringVariable", no, value, timeout, SetStringVariableResponse
        )

    def get_robot_pos_variable(
        self, no: int, timeout: float | None = None
    ) -> GetRobotPosVariableResponse:
        """指定番号のロボット位置変数を取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetRobotPosVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                position (list[int] | list[float] | None): パルスまたは直交位置。未選択時はNone。

                info (RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo):
                    座標種別、ツール番号、補助座標フレーム番号を保持する付加情報。
                    直交位置ではauxとpos_configも保持する。
        """
        return self._get(
            "GetRobotPosVariable", no, timeout, GetRobotPosVariableResponse, "robot"
        )

    def get_robot_pos_variable_stream(
        self, no: int, rate: float, timeout: float | None = None
    ) -> VariableStream[GetRobotPosVariableStreamResponse]:
        """指定番号のロボット位置変数を連続取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            VariableStream[GetRobotPosVariableStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                position (list[int] | list[float] | None): パルスまたは直交位置。未選択時はNone。

                info (RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo):
                    座標種別、ツール番号、補助座標フレーム番号を保持する付加情報。
                    直交位置ではauxとpos_configも保持する。
        """
        return self._stream(
            "GetRobotPosVariableStream",
            no,
            rate,
            timeout,
            GetRobotPosVariableStreamResponse,
            "robot",
        )

    def set_robot_pos_variable(
        self,
        no: int,
        position_type: PositionType,
        position: PulsePos | CartesianPos,
        tool_no: int,
        *,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> SetRobotPosVariableResponse:
        """ロボット位置変数を設定する。USER座標にはframe_aux_noが必要。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            position_type (PositionType): 設定する座標種別。PULSE、BASE、ROBOT、USER、TOOL。

            position (PulsePos | CartesianPos): 設定する位置。座標種別に対応するパルス位置または直交位置。

            tool_no (int): 使用するツール番号。

            frame_aux_no (int | None): 補助座標フレーム番号。USERでは必須。Noneの場合は未設定。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            SetRobotPosVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 設定結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        return self._set_position(
            "SetRobotPosVariable",
            no,
            position_type,
            position,
            timeout,
            SetRobotPosVariableResponse,
            tool_no=tool_no,
            frame_aux_no=frame_aux_no,
        )

    def get_base_pos_variable(
        self, no: int, timeout: float | None = None
    ) -> GetBasePosVariableResponse:
        """指定番号のベース位置変数を取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetBasePosVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                position (list[int] | list[float] | None): パルスまたは直交位置。未選択時はNone。

                info (BaseCartesianInfo | BasePulseInfo | BaseUnselectedInfo):
                    座標種別を保持する付加情報。直交位置ではauxとpos_configも保持する。
        """
        return self._get(
            "GetBasePosVariable", no, timeout, GetBasePosVariableResponse, "base"
        )

    def get_base_pos_variable_stream(
        self, no: int, rate: float, timeout: float | None = None
    ) -> VariableStream[GetBasePosVariableStreamResponse]:
        """指定番号のベース位置変数を連続取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            VariableStream[GetBasePosVariableStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                position (list[int] | list[float] | None): パルスまたは直交位置。未選択時はNone。

                info (BaseCartesianInfo | BasePulseInfo | BaseUnselectedInfo):
                    座標種別を保持する付加情報。直交位置ではauxとpos_configも保持する。
        """
        return self._stream(
            "GetBasePosVariableStream",
            no,
            rate,
            timeout,
            GetBasePosVariableStreamResponse,
            "base",
        )

    def set_base_pos_variable(
        self,
        no: int,
        position_type: PositionType,
        position: PulsePos | CartesianPos,
        *,
        timeout: float | None = None,
    ) -> SetBasePosVariableResponse:
        """ベース位置変数にパルスまたはベース座標を設定する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            position_type (PositionType): 設定する座標種別。PULSEまたはBASE。

            position (PulsePos | CartesianPos): 設定する位置。座標種別に対応するパルス位置または直交位置。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            SetBasePosVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 設定結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        return self._set_position(
            "SetBasePosVariable",
            no,
            position_type,
            position,
            timeout,
            SetBasePosVariableResponse,
        )

    def get_station_pos_variable(
        self, no: int, timeout: float | None = None
    ) -> GetStationPosVariableResponse:
        """指定番号のステーション位置変数を取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetStationPosVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                position (list[int] | None): 取得したパルス位置。未選択時はNone。

                info (StationPulseInfo | StationUnselectedInfo): 座標種別を保持する付加情報。
        """
        return self._get(
            "GetStationPosVariable",
            no,
            timeout,
            GetStationPosVariableResponse,
            "station",
        )

    def get_station_pos_variable_stream(
        self, no: int, rate: float, timeout: float | None = None
    ) -> VariableStream[GetStationPosVariableStreamResponse]:
        """指定番号のステーション位置変数を連続取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            rate (int | float): 応答レート（Hz）。boolを除く有限の数値で、250以下かつ
                float32の範囲内。0以下もコントローラーへ渡す。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            VariableStream[GetStationPosVariableStreamResponse]: 各応答に次のフィールドを持つストリーム。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                position (list[int] | None): 取得したパルス位置。未選択時はNone。

                info (StationPulseInfo | StationUnselectedInfo): 座標種別を保持する付加情報。
        """
        return self._stream(
            "GetStationPosVariableStream",
            no,
            rate,
            timeout,
            GetStationPosVariableStreamResponse,
            "station",
        )

    def set_station_pos_variable(
        self, no: int, position: PulsePos, *, timeout: float | None = None
    ) -> SetStationPosVariableResponse:
        """ステーション位置変数にパルス座標を設定する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            position (PulsePos): 設定するステーション位置。各軸のパルス値。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            SetStationPosVariableResponse: 次のフィールドを持つ応答。

                status (StatusCode): 設定結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        return self._set_position(
            "SetStationPosVariable",
            no,
            PositionType.PULSE,
            position,
            timeout,
            SetStationPosVariableResponse,
        )
