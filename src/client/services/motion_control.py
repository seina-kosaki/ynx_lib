import os
import sys
from dataclasses import dataclass
from typing import NamedTuple

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import motion_api_pb2, motion_api_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ..types.common import APIResponse, StatusCode


class StartMotionResponse(NamedTuple):
    """動作開始応答。

    Attributes:
        status (StatusCode): 開始結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
    """
    status: StatusCode
    timestamp: int | None


class StopMotionResponse(NamedTuple):
    """動作停止応答。

    Attributes:
        status (StatusCode): 停止結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
    """
    status: StatusCode
    timestamp: int | None


class AbortMotionResponse(NamedTuple):
    """動作中止応答。

    Attributes:
        status (StatusCode): 中止結果の番号とメーカー定義名。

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
            f"MotionControlService.{method_name} のgRPC通信に失敗しました",
            api_name=f"MotionControlService.{method_name}",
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


class MotionControlAPI:
    """TargetControlのターゲットに基づく動作を制御するAPI。"""

    def __init__(self, channel: grpc.Channel) -> None:
        """MotionControl APIを初期化する。

        Args:
            channel (grpc.Channel): コントローラーへのgRPC通信チャネル。

        """
        self.stub = motion_api_pb2_grpc.MotionControlServiceStub(channel)

    def start_motion(self, timeout: float | None = None) -> StartMotionResponse:
        """キュー内のターゲットに向けた動作を開始する。

        キューが空になった後も、新しいターゲットが届けば再び動作する。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            StartMotionResponse: 次のフィールドを持つ応答。

                status (StatusCode): 開始結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        response = _call(
            "StartMotion", self.stub.StartMotion, motion_api_pb2.StartMotionRequest(), timeout
        )
        return StartMotionResponse(
            **_response_metadata(response, motion_api_pb2.StartMotionResponse.Status)
        )

    def stop_motion(self, timeout: float | None = None) -> StopMotionResponse:
        """ターゲットの実行を中断し、動作を停止する。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            StopMotionResponse: 次のフィールドを持つ応答。

                status (StatusCode): 停止結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        response = _call(
            "StopMotion", self.stub.StopMotion, motion_api_pb2.StopMotionRequest(), timeout
        )
        return StopMotionResponse(
            **_response_metadata(response, motion_api_pb2.StopMotionResponse.Status)
        )

    def abort_motion(self, timeout: float | None = None) -> AbortMotionResponse:
        """動作を停止してサーボ電源を切る。ターゲットのキューは残る。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            AbortMotionResponse: 次のフィールドを持つ応答。

                status (StatusCode): 中止結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        response = _call(
            "AbortMotion", self.stub.AbortMotion, motion_api_pb2.AbortMotionRequest(), timeout
        )
        return AbortMotionResponse(
            **_response_metadata(response, motion_api_pb2.AbortMotionResponse.Status)
        )
