import os
import sys
from dataclasses import dataclass

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import motion_api_pb2, motion_api_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ..types.common import APIResponse, StatusCode, Timestamp
from ..types._position_conversion import _position_data
from ..types.position import AxesPos, CartesianPos, PositionType, PulsePos


@dataclass(frozen=True)
class IncrementMoveGroup:
    """1制御グループの増分移動量。

    position_typeに対応するposition_dataを指定する。USER座標では
    frame_aux_noが必要。
    """

    group_no: int
    tool_no: int
    position_type: PositionType
    position_data: PulsePos | AxesPos | CartesianPos
    frame_aux_no: int | None = None


@dataclass(frozen=True)
class StartIncrementMoveResponse(APIResponse):
    """増分移動の開始結果。task_noは後続の操作に使用する。"""

    task_no: int


@dataclass(frozen=True)
class StopIncrementMoveResponse(APIResponse):
    pass


@dataclass(frozen=True)
class SetIncrementMoveResponse(APIResponse):
    pass


def _integer(value, name, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise YNXValidationError(f"{name} は{minimum}〜{maximum}のint型で指定してください")


def _int32(value, name):
    _integer(value, name, -(2**31), 2**31 - 1)


def _uint32(value, name):
    _integer(value, name, 0, 2**32 - 1)


def _timeout(value):
    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
        raise YNXValidationError("timeout は数値またはNoneで指定してください")


def _position(group):
    return _position_data(group.position_type, group.position_data)


def _group_request(group):
    if not isinstance(group, IncrementMoveGroup):
        raise YNXValidationError("requests の要素はIncrementMoveGroup型で指定してください")
    _uint32(group.group_no, "group_no")
    _uint32(group.tool_no, "tool_no")
    if group.frame_aux_no is not None:
        _uint32(group.frame_aux_no, "frame_aux_no")
    if group.position_type == PositionType.USER and group.frame_aux_no is None:
        raise YNXValidationError("USER位置にはframe_aux_noが必要です")
    field, position = _position(group)
    values = {"group_no": group.group_no, "tool_no": group.tool_no, field: position}
    if group.frame_aux_no is not None:
        values["frame_aux_no"] = group.frame_aux_no
    return motion_api_pb2.IncrementMoveGroupRequest(**values)


def _response_metadata(response, enum_type):
    try:
        name = enum_type.Name(response.status)
    except ValueError:
        name = f"UNKNOWN_STATUS_{response.status}"
    timestamp = Timestamp(response.timestamp.time) if response.HasField("timestamp") else None
    return {"status": StatusCode(response.status, name), "timestamp": timestamp}


def _call(method_name, rpc, request, timeout):
    try:
        return rpc(request, timeout=timeout)
    except grpc.RpcError as exc:
        status = exc.code()
        name = status.name if status is not None else None
        code = status.value[0] if status is not None else None
        details = exc.details()
        raise YNXTransportError(
            f"IncrementMoveService.{method_name} のgRPC通信に失敗しました",
            api_name=f"IncrementMoveService.{method_name}",
            grpc_status_name=name,
            grpc_status_code=code,
            details=details,
        ) from exc


class IncrementMoveAPI:
    """各補間サイクルの移動量を指定する増分移動API。

    サーボ電源オフや操作モード変更、アラームなどでハンドルが無効に
    なった場合は、開始操作で新しいハンドルを取得する。
    """

    def __init__(self, channel):
        self.stub = motion_api_pb2_grpc.IncrementMoveServiceStub(channel)

    def start_increment_move(
        self, control_group_bit: int = 1, task_no: int | None = None, timeout: float | None = None
    ) -> StartIncrementMoveResponse:
        """指定グループの増分移動を開始し、タスク番号を取得する。"""
        _uint32(control_group_bit, "control_group_bit")
        if task_no is not None:
            _int32(task_no, "task_no")
        _timeout(timeout)
        request = motion_api_pb2.StartIncrementMoveRequest(control_group_bit=control_group_bit)
        if task_no is not None:
            request.task_no = task_no
        response = _call("StartIncrementMove", self.stub.StartIncrementMove, request, timeout)
        return StartIncrementMoveResponse(
            task_no=response.task_no,
            **_response_metadata(response, motion_api_pb2.StartIncrementMoveResponse.Status),
        )

    def stop_increment_move(self, task_no: int, timeout: float | None = None) -> StopIncrementMoveResponse:
        """指定タスクの増分移動を停止する。"""
        _int32(task_no, "task_no")
        _timeout(timeout)
        request = motion_api_pb2.StopIncrementMoveRequest(task_no=task_no)
        response = _call("StopIncrementMove", self.stub.StopIncrementMove, request, timeout)
        return StopIncrementMoveResponse(
            **_response_metadata(response, motion_api_pb2.StopIncrementMoveResponse.Status)
        )

    def set_increment_move(
        self, task_no: int, operation_timeout: int, requests: list[IncrementMoveGroup],
        timeout: float | None = None,
    ) -> SetIncrementMoveResponse:
        """指定タスクの各グループに補間サイクルごとの移動量を設定する。"""
        _int32(task_no, "task_no")
        _int32(operation_timeout, "operation_timeout")
        _timeout(timeout)
        if not isinstance(requests, list):
            raise YNXValidationError("requests はlist型で指定してください")
        request = motion_api_pb2.SetIncrementMoveRequest(
            task_no=task_no, timeout=operation_timeout,
            requests=[_group_request(group) for group in requests],
        )
        response = _call("SetIncrementMove", self.stub.SetIncrementMove, request, timeout)
        return SetIncrementMoveResponse(
            **_response_metadata(response, motion_api_pb2.SetIncrementMoveResponse.Status)
        )
