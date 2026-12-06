import os
import sys
from dataclasses import dataclass
from typing import NamedTuple
from typing import Any

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import job_control_pb2, job_control_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ..types.common import APIResponse, StatusCode


class JobStartResponse(NamedTuple):
    """ジョブ開始応答。

    Attributes:
        status (StatusCode): 開始結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
    """

    status: StatusCode
    timestamp: int | None


class WaitForJobEndResponse(NamedTuple):
    """ジョブ終了待機の応答。

    Attributes:
        status (StatusCode): 待機結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
    """

    status: StatusCode
    timestamp: int | None


def _job_status(status: int, enum_type: Any) -> StatusCode:
    try:
        name = enum_type.Name(status)
    except ValueError:
        name = f"UNKNOWN_STATUS_{status}"
    return StatusCode(code=status, name=name)


def _job_timestamp(response: Any) -> int | None:
    if not response.HasField("timestamp"):
        return None
    return response.timestamp.time


def _validate_timeout(timeout: float | None) -> None:
    if timeout is not None and (
        isinstance(timeout, bool) or not isinstance(timeout, (int, float))
    ):
        raise YNXValidationError("timeout は数値またはNoneで指定してください")


def _call_job_rpc(method_name: str, rpc: Any, request: Any, timeout: float | None) -> Any:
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
            f"JobControlService.{method_name} のgRPC通信に失敗しました"
            f"（{status_description}）。"
        )
        if details:
            message += f" 詳細: {details}"
        raise YNXTransportError(
            message,
            api_name=f"JobControlService.{method_name}",
            grpc_status_name=status_name,
            grpc_status_code=status_code,
            details=details,
        ) from exc


class JobControlAPI:
    """コントローラーのジョブを開始し、終了を待機するAPI。"""

    def __init__(self, channel: grpc.Channel):
        """APIの通信チャネルを初期化する。

        Args:
            channel (grpc.Channel): コントローラーへのgRPC通信チャネル。
        """
        self.stub = job_control_pb2_grpc.JobControlServiceStub(channel)

    def start_job(
        self, job_name: str, line_no: int = 0, timeout: float | None = None
    ) -> JobStartResponse:
        """ジョブを開始する。

        Args:
            job_name (str): 開始するジョブの名称。

            line_no (int): 開始行番号。既定値の0はジョブの先頭を指定する。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            JobStartResponse: 次のフィールドを持つ応答。

                status (StatusCode): 開始結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        if not isinstance(job_name, str):
            raise YNXValidationError("job_name はstr型で指定してください")
        if type(line_no) is not int:
            raise YNXValidationError("line_no はint型で指定してください")
        _validate_timeout(timeout)

        request = job_control_pb2.JobStartRequest(
            job_name=job_name,
            line_no=line_no,
        )
        response = _call_job_rpc("JobStart", self.stub.JobStart, request, timeout)
        return JobStartResponse(
            status=_job_status(
                response.status,
                job_control_pb2.JobStartResponse.Status,
            ),
            timestamp=_job_timestamp(response),
        )

    def wait_for_job_end(
        self, task_no: int, wait_time: int = -1, timeout: float | None = None
    ) -> WaitForJobEndResponse:
        """指定タスクのジョブ終了を待つ。

        Args:
            task_no (int): 対象のタスク番号。

            wait_time (int): コントローラー側の待ち時間。0〜32767または無期限の-1。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            WaitForJobEndResponse: 次のフィールドを持つ応答。

                status (StatusCode): 待機結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        if type(task_no) is not int:
            raise YNXValidationError("task_no はint型で指定してください")
        if type(wait_time) is not int:
            raise YNXValidationError("wait_time はint型で指定してください")
        if wait_time != -1 and not 0 <= wait_time <= 32767:
            raise YNXValidationError(
                "wait_time は-1または0〜32767の範囲で指定してください"
            )
        _validate_timeout(timeout)

        request = job_control_pb2.WaitForJobEndRequest(
            task_no=task_no,
            wait_time=wait_time,
        )
        response = _call_job_rpc(
            "WaitForJobEnd",
            self.stub.WaitForJobEnd,
            request,
            timeout,
        )
        return WaitForJobEndResponse(
            status=_job_status(
                response.status,
                job_control_pb2.WaitForJobEndResponse.Status,
            ),
            timestamp=_job_timestamp(response),
        )
