import os
import sys
from dataclasses import dataclass
from typing import NamedTuple

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import motion_api_pb2, motion_api_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ..types.common import APIResponse, StatusCode


class PowerOnServosResponse(NamedTuple):
    """サーボ電源投入応答。

    Attributes:
        status (StatusCode): 投入結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
    """
    status: StatusCode
    timestamp: int | None


class PowerOffServosResponse(NamedTuple):
    """サーボ電源遮断応答。

    Attributes:
        status (StatusCode): 遮断結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
    """
    status: StatusCode
    timestamp: int | None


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
            f"ServoPowerControlService.{method_name} のgRPC通信に失敗しました",
            api_name=f"ServoPowerControlService.{method_name}",
            grpc_status_name=status.name if status is not None else None,
            grpc_status_code=status.value[0] if status is not None else None,
            details=exc.details(),
        ) from exc


def _response_metadata(response, enum_type):
    try:
        name = enum_type.Name(response.status)
    except ValueError:
        name = f"UNKNOWN_STATUS_{response.status}"
    timestamp = response.timestamp.time if response.HasField("timestamp") else None
    return {"status": StatusCode(response.status, name), "timestamp": timestamp}


class ServoPowerControlAPI:
    """コントローラーに接続されたロボットのサーボ電源を制御するAPI。"""

    def __init__(self, channel: grpc.Channel) -> None:
        """ServoPowerControl APIを初期化する。

        Args:
            channel (grpc.Channel): コントローラーへのgRPC通信チャネル。

        """
        self.stub = motion_api_pb2_grpc.ServoPowerControlServiceStub(channel)

    def power_on_servos(self, timeout: float | None = None) -> PowerOnServosResponse:
        """サーボ電源を有効化する。条件が満たされない場合は応答にエラーが返る。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            PowerOnServosResponse: 次のフィールドを持つ応答。

                status (StatusCode): 投入結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        response = _call(
            "PowerOnServos",
            self.stub.PowerOnServos,
            motion_api_pb2.PowerOnServosRequest(),
            timeout,
        )
        return PowerOnServosResponse(
            **_response_metadata(response, motion_api_pb2.PowerOnServosResponse.Status)
        )

    def power_off_servos(self, timeout: float | None = None) -> PowerOffServosResponse:
        """サーボ電源を無効化する。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            PowerOffServosResponse: 次のフィールドを持つ応答。

                status (StatusCode): 遮断結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        response = _call(
            "PowerOffServos",
            self.stub.PowerOffServos,
            motion_api_pb2.PowerOffServosRequest(),
            timeout,
        )
        return PowerOffServosResponse(
            **_response_metadata(response, motion_api_pb2.PowerOffServosResponse.Status)
        )
