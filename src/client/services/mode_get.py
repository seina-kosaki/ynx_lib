import os
import sys
from enum import IntEnum
from typing import Any, NamedTuple

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import mode_get_pb2, mode_get_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ..types.common import StatusCode


class ModeType(IntEnum):
    """動作モード。

    GetModeは定義済みのメンバーを返し、未知値ではValueErrorを送出する。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        TEACH (int): 1、ティーチモード。

        PLAY (int): 2、プレイモード。
    """

    UNSPECIFIED = 0
    TEACH = 1
    PLAY = 2


class SecurityModeType(IntEnum):
    """セキュリティモード。

    GetSecurityModeは定義済みのメンバーを返し、未知値ではValueErrorを送出する。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        OPERATION (int): 1、操作モード。

        EDIT (int): 2、編集モード。

        MANAGEMENT (int): 3、管理モード。

        SAFETY (int): 4、安全モード。

        ONETIME_MANAGEMENT (int): 5、一時管理モード。
    """

    UNSPECIFIED = 0
    OPERATION = 1
    EDIT = 2
    MANAGEMENT = 3
    SAFETY = 4
    ONETIME_MANAGEMENT = 5


class GetModeResponse(NamedTuple):
    """動作モード取得応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻。未設定時はNone。

        mode (ModeType): 動作モード。

        remote (int): コントローラーが返したリモート状態の値。
    """

    status: StatusCode
    timestamp: int | None
    mode: ModeType
    remote: int


class GetSecurityModeResponse(NamedTuple):
    """セキュリティモード取得応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻。未設定時はNone。

        security_mode (SecurityModeType): セキュリティモード。
    """

    status: StatusCode
    timestamp: int | None
    security_mode: SecurityModeType


def _mode_status(status: int, enum_type: Any) -> StatusCode:
    try:
        name = enum_type.Name(status)
    except ValueError:
        name = f"UNKNOWN_STATUS_{status}"
    return StatusCode(code=status, name=name)


def _mode_timestamp(response: Any) -> int | None:
    if not response.HasField("timestamp"):
        return None
    return response.timestamp.time


def _to_enum(enum_type: Any, value: int, field: str) -> Any:
    try:
        return enum_type(value)
    except ValueError as exc:
        raise ValueError(f"{field}: 未定義の値 {value}") from exc


def _validate_timeout(timeout: float | None) -> None:
    if timeout is not None and (
        isinstance(timeout, bool) or not isinstance(timeout, (int, float))
    ):
        raise YNXValidationError("timeout は数値またはNoneで指定してください")


def _call_mode_rpc(method_name: str, rpc: Any, request: Any, timeout: float | None) -> Any:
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
            f"ModeGetService.{method_name} のgRPC通信に失敗しました"
            f"（{status_description}）。"
        )
        if details:
            message += f" 詳細: {details}"
        raise YNXTransportError(
            message,
            api_name=f"ModeGetService.{method_name}",
            grpc_status_name=status_name,
            grpc_status_code=status_code,
            details=details,
        ) from exc


class ModeGetAPI:
    """ロボットコントローラーのモード取得API。"""

    def __init__(self, channel: grpc.Channel):
        """APIの通信チャネルを初期化する。

        Args:
            channel (grpc.Channel): コントローラーへのgRPC通信チャネル。
        """
        self.stub = mode_get_pb2_grpc.ModeGetServiceStub(channel)

    def get_mode(self, timeout: float | None = None) -> GetModeResponse:
        """動作モードとリモート状態を取得する。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetModeResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻。未設定時はNone。

                mode (ModeType): 動作モード。nameは名称、valueは数値。

                remote (int): コントローラーが返したリモート状態の値。

        Raises:
            ValueError: modeが定義外の値の場合。

        Example:
            status, timestamp, mode_value, remote = api.get_mode()
            print(mode_value.name)   # モードの名称
            print(mode_value.value)  # モードの数値
        """
        _validate_timeout(timeout)
        response = _call_mode_rpc(
            "GetMode", self.stub.GetMode, mode_get_pb2.GetModeRequest(), timeout
        )
        return GetModeResponse(
            status=_mode_status(response.status, mode_get_pb2.GetModeResponse.Status),
            timestamp=_mode_timestamp(response),
            mode=_to_enum(ModeType, response.mode, "mode"),
            remote=response.remote,
        )

    def get_security_mode(
        self, timeout: float | None = None
    ) -> GetSecurityModeResponse:
        """セキュリティモードを取得する。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetSecurityModeResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻。未設定時はNone。

                security_mode (SecurityModeType): セキュリティモード。

        Raises:
            ValueError: security_modeが定義外の値の場合。

        Example:
            status, timestamp, mode = api.get_security_mode()
            print(mode.name, mode.value)
        """
        _validate_timeout(timeout)
        response = _call_mode_rpc(
            "GetSecurityMode",
            self.stub.GetSecurityMode,
            mode_get_pb2.GetSecurityModeRequest(),
            timeout,
        )
        return GetSecurityModeResponse(
            status=_mode_status(
                response.status, mode_get_pb2.GetSecurityModeResponse.Status
            ),
            timestamp=_mode_timestamp(response),
            security_mode=_to_enum(SecurityModeType, response.security_mode, "security_mode"),
        )
