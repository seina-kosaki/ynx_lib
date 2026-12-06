import os
import sys
from dataclasses import dataclass
from typing import NamedTuple
from enum import IntEnum

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import motion_api_pb2, motion_api_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ..types._position_conversion import _position_data
from ..types.common import APIResponse, StatusCode
from ..types.position import AxesPos, CartesianPos, PositionType, PulsePos


class BlendingControl(IntEnum):
    """ブレンディング制御方式。

    TargetControl入力は未知のint32も送信し、FPL/PDも拒否しない。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        DEFAULT (int): 1、既定の制御。

        PL (int): 2、PL制御。

        FPL (int): 3、FPL制御。

        PD (int): 4、PD制御。
    """

    UNSPECIFIED = 0
    DEFAULT = 1
    PL = 2
    FPL = 3
    PD = 4


@dataclass(frozen=True)
class JointSpeedAttr:
    """関節動作速度。

    Attributes:
        vj (float): 関節速度（パーセント）。
    """

    vj: float


@dataclass(frozen=True)
class LinearSpeedAttr:
    """直動速度。TargetControl入力ではどちらか一方のみ指定する。

    Attributes:
        v (float | None): 直線速度（mm/秒）。既定はNone。

        vr (float | None): 回転速度（度/秒）。既定はNone。
    """

    v: float | None = None
    vr: float | None = None


@dataclass(frozen=True)
class BlendingAttr:
    """ターゲット間のブレンディング設定。

    Attributes:
        control (BlendingControl | int): 制御方式。未知のint32も送信する。

        value (float): ブレンディング値（mm）。
    """

    control: BlendingControl | int
    value: float


class SendJointMotionTargetResponse(NamedTuple):
    """関節動作ターゲット送信応答。

    Attributes:
        status (StatusCode): 送信結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        target_id (int): 受理されたターゲットID。不在時は0。
            応答にresultがない場合はNone。
    """

    status: StatusCode
    timestamp: int | None
    target_id: int


class SendLinearMotionTargetResponse(NamedTuple):
    """直動ターゲット送信応答。

    Attributes:
        status (StatusCode): 送信結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        target_id (int): 受理されたターゲットID。不在時は0。
            応答にresultがない場合はNone。
    """

    status: StatusCode
    timestamp: int | None
    target_id: int


class ClearTargetResponse(NamedTuple):
    """ターゲットキュー消去応答。

    Attributes:
        status (StatusCode): 消去結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
    """
    status: StatusCode
    timestamp: int | None


class ReceiveTargetResponse(NamedTuple):
    """ターゲットの実行状態と進捗を含む応答。

    Attributes:
        status (StatusCode): 取得結果の番号とメーカー定義名。

        timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

        received_target_status (StatusCode): 受信したターゲットの実行状態。
            未知値の名前はUNKNOWN_RECEIVED_TARGET_STATUS_<番号>。
    """

    status: StatusCode
    timestamp: int | None
    received_target_status: StatusCode


def _integer(value, name, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise YNXValidationError(f"{name} は{minimum}〜{maximum}のint型で指定してください")


def _int32(value, name):
    _integer(value, name, -(2**31), 2**31 - 1)


def _uint32(value, name):
    _integer(value, name, 0, 2**32 - 1)


def _float(value, name):
    if type(value) is not float:
        raise YNXValidationError(f"{name} はfloat型で指定してください")


def _timeout(value):
    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
        raise YNXValidationError("timeout は数値またはNoneで指定してください")


def _target(target, position_type, frame_aux_no):
    if position_type is not None and not isinstance(position_type, PositionType):
        raise YNXValidationError("position_type はPositionTypeで指定してください")
    if isinstance(target, PulsePos):
        expected = PositionType.PULSE
    elif isinstance(target, AxesPos):
        expected = PositionType.ANGLE
    elif isinstance(target, CartesianPos):
        if position_type not in (PositionType.BASE, PositionType.ROBOT, PositionType.USER):
            raise YNXValidationError("CartesianPosにはBASE、ROBOT、USERのposition_typeが必要です")
        expected = position_type
    else:
        raise YNXValidationError("target は対応する位置型で指定してください")
    if position_type is not None and position_type != expected:
        raise YNXValidationError("position_type はtargetの型に一致させてください")
    if frame_aux_no is not None:
        _int32(frame_aux_no, "frame_aux_no")
    if expected == PositionType.USER and frame_aux_no is None:
        raise YNXValidationError("USER位置にはframe_aux_noが必要です")
    field, position = _position_data(expected, target)
    values = {field: position}
    if frame_aux_no is not None:
        values["frame_aux_no"] = frame_aux_no
    return motion_api_pb2.TargetPos(**values)


def _speed(speed, joint):
    if joint:
        if not isinstance(speed, JointSpeedAttr):
            raise YNXValidationError("speed はJointSpeedAttr型で指定してください")
        _float(speed.vj, "speed.vj")
        return motion_api_pb2.JointSpeedAttr(vj=speed.vj)
    if not isinstance(speed, LinearSpeedAttr):
        raise YNXValidationError("speed はLinearSpeedAttr型で指定してください")
    if (speed.v is None) == (speed.vr is None):
        raise YNXValidationError("speed.v と speed.vr のどちらか一方を指定してください")
    name = "v" if speed.v is not None else "vr"
    value = getattr(speed, name)
    _float(value, f"speed.{name}")
    return motion_api_pb2.LinearSpeedAttr(**{name: value})


def _send_request(request_type, group_no, target, speed, joint, position_type, task_no,
                  tool_no, acc, dec, blending, relative, parent_group_no, frame_aux_no,
                  operation_timeout, timeout):
    _int32(group_no, "group_no")
    _timeout(timeout)
    values = {
        "group_no": group_no,
        "target": _target(target, position_type, frame_aux_no),
        "speed": _speed(speed, joint),
    }
    for name, value, field, message in (
        ("task_no", task_no, "task", motion_api_pb2.TaskAttr),
        ("tool_no", tool_no, "tool", motion_api_pb2.ToolAttr),
        ("parent_group_no", parent_group_no, "synchronization", motion_api_pb2.SynchronizationAttr),
    ):
        if value is not None:
            _int32(value, name)
            attr = "parent_group_no" if field == "synchronization" else "number"
            values[field] = message(**{attr: value})
    for name, value, message in (
        ("acc", acc, motion_api_pb2.AccAttr),
        ("dec", dec, motion_api_pb2.DecAttr),
    ):
        if value is not None:
            _float(value, name)
            if not 20.0 <= value <= 100.0:
                raise YNXValidationError(f"{name} は20〜100の範囲で指定してください")
            values[name] = message(ratio=value)
    if blending is not None:
        if not isinstance(blending, BlendingAttr):
            raise YNXValidationError("blending はBlendingAttr型で指定してください")
        control = blending.control
        if not (type(control) is int or isinstance(control, BlendingControl)):
            raise YNXValidationError("blending.control はBlendingControlまたはint32で指定してください")
        if not -(2**31) <= control < 2**31:
            raise YNXValidationError("blending.control はint32で指定してください")
        _float(blending.value, "blending.value")
        values["blending"] = motion_api_pb2.BlendingAttr(control=control, value=blending.value)
    if relative is not None:
        if type(relative) is not bool:
            raise YNXValidationError("relative はbool型で指定してください")
        values["relative"] = motion_api_pb2.RelativeAttr(enable_relative=relative)
    if operation_timeout is not None:
        _int32(operation_timeout, "operation_timeout")
        if operation_timeout > 268435455:
            raise YNXValidationError("operation_timeout は負のint32または0〜268435455で指定してください")
        values["timeout"] = operation_timeout
    return request_type(**values)


def _call(method_name, rpc, request, timeout):
    try:
        return rpc(request, timeout=timeout)
    except grpc.RpcError as exc:
        status = exc.code()
        raise YNXTransportError(
            f"TargetControlService.{method_name} のgRPC通信に失敗しました",
            api_name=f"TargetControlService.{method_name}",
            grpc_status_name=status.name if status is not None else None,
            grpc_status_code=status.value[0] if status is not None else None,
            details=exc.details(),
        ) from exc


def _status(value, enum_type, prefix="UNKNOWN_STATUS"):
    try:
        name = enum_type.Name(value)
    except ValueError:
        name = f"{prefix}_{value}"
    return StatusCode(value, name)


def _metadata(response, enum_type):
    timestamp = response.timestamp.time if response.HasField("timestamp") else None
    return {"status": _status(response.status, enum_type), "timestamp": timestamp}


class TargetControlAPI:
    """動作ターゲットの送信、消去、状態取得を行うAPI。

    ターゲットの送信だけでは動作を開始しない。動作はMotionControlで
    開始する。キューが満杯の場合、送信はエラーとなる。
    """

    def __init__(self, channel: grpc.Channel) -> None:
        """TargetControl APIを初期化する。

        Args:
            channel (grpc.Channel): コントローラーへのgRPC通信チャネル。

        """
        self.stub = motion_api_pb2_grpc.TargetControlServiceStub(channel)

    def send_joint_motion_target(
        self, group_no: int, target: PulsePos | AxesPos | CartesianPos, speed: JointSpeedAttr,
        *, position_type: PositionType | None = None, task_no: int | None = None,
        tool_no: int | None = None, acc: float | None = None, dec: float | None = None,
        blending: BlendingAttr | None = None, relative: bool | None = None,
        parent_group_no: int | None = None, frame_aux_no: int | None = None,
        operation_timeout: int | None = None, timeout: float | None = None,
    ) -> SendJointMotionTargetResponse:
        """関節動作のターゲットと動作属性を送信し、ターゲットIDを取得する。

        CartesianPosには座標系のposition_typeを指定し、USERの場合は
        frame_aux_noも指定する。accとdecは20〜100パーセント。

        Args:
            group_no (int): 対象の制御グループ番号。

            target (PulsePos | AxesPos | CartesianPos): 送信する目標位置。座標種別に対応する位置型で指定する。

            speed (JointSpeedAttr): 関節動作の速度属性。

            position_type (PositionType | None): 目標位置の座標種別。CartesianPosでは指定が必要。
                USERではframe_aux_noも指定する。

            task_no (int | None): 対象のタスク番号。Noneの場合は未設定。

            tool_no (int | None): 使用するツール番号。Noneの場合は未設定。

            acc (float | None): 加速度の割合（20〜100パーセント）。Noneの場合は未設定。

            dec (float | None): 減速度の割合（20〜100パーセント）。Noneの場合は未設定。

            blending (BlendingAttr | None): ブレンディング属性。Noneの場合は未設定。

            relative (bool | None): 相対指定の有無。Noneの場合は未設定。

            parent_group_no (int | None): 親の制御グループ番号。Noneの場合は未設定。

            frame_aux_no (int | None): 補助座標フレーム番号。USERでは必須。Noneの場合は未設定。

            operation_timeout (int | None): コントローラー側のタイムアウト（ミリ秒）。Noneなら未設定。
                0〜268435455または負のint32を指定する。gRPCのtimeoutとは別。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            SendJointMotionTargetResponse: 次のフィールドを持つ応答。

                status (StatusCode): 送信結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                target_id (int): 受理されたターゲットID。不在時は0。
                    応答にresultがない場合はNone。
        """
        request = _send_request(
            motion_api_pb2.SendJointMotionTargetRequest, group_no, target, speed, True,
            position_type, task_no, tool_no, acc, dec, blending, relative, parent_group_no,
            frame_aux_no, operation_timeout, timeout,
        )
        response = _call("SendJointMotionTarget", self.stub.SendJointMotionTarget, request, timeout)
        return SendJointMotionTargetResponse(
            target_id=response.result.target_id,
            **_metadata(response, motion_api_pb2.SendTargetResponseStatus),
        )

    def send_linear_motion_target(
        self, group_no: int, target: PulsePos | AxesPos | CartesianPos, speed: LinearSpeedAttr,
        *, position_type: PositionType | None = None, task_no: int | None = None,
        tool_no: int | None = None, acc: float | None = None, dec: float | None = None,
        blending: BlendingAttr | None = None, relative: bool | None = None,
        parent_group_no: int | None = None, frame_aux_no: int | None = None,
        operation_timeout: int | None = None, timeout: float | None = None,
    ) -> SendLinearMotionTargetResponse:
        """直動のターゲットと動作属性を送信し、ターゲットIDを取得する。

        CartesianPosには座標系のposition_typeを指定し、USERの場合は
        frame_aux_noも指定する。accとdecは20〜100パーセント。

        Args:
            group_no (int): 対象の制御グループ番号。

            target (PulsePos | AxesPos | CartesianPos): 送信する目標位置。座標種別に対応する位置型で指定する。

            speed (LinearSpeedAttr): 直動の速度属性。

            position_type (PositionType | None): 目標位置の座標種別。CartesianPosでは指定が必要。
                USERではframe_aux_noも指定する。

            task_no (int | None): 対象のタスク番号。Noneの場合は未設定。

            tool_no (int | None): 使用するツール番号。Noneの場合は未設定。

            acc (float | None): 加速度の割合（20〜100パーセント）。Noneの場合は未設定。

            dec (float | None): 減速度の割合（20〜100パーセント）。Noneの場合は未設定。

            blending (BlendingAttr | None): ブレンディング属性。Noneの場合は未設定。

            relative (bool | None): 相対指定の有無。Noneの場合は未設定。

            parent_group_no (int | None): 親の制御グループ番号。Noneの場合は未設定。

            frame_aux_no (int | None): 補助座標フレーム番号。USERでは必須。Noneの場合は未設定。

            operation_timeout (int | None): コントローラー側のタイムアウト（ミリ秒）。Noneなら未設定。
                0〜268435455または負のint32を指定する。gRPCのtimeoutとは別。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            SendLinearMotionTargetResponse: 次のフィールドを持つ応答。

                status (StatusCode): 送信結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                target_id (int): 受理されたターゲットID。不在時は0。
                    応答にresultがない場合はNone。
        """
        request = _send_request(
            motion_api_pb2.SendLinearMotionTargetRequest, group_no, target, speed, False,
            position_type, task_no, tool_no, acc, dec, blending, relative, parent_group_no,
            frame_aux_no, operation_timeout, timeout,
        )
        response = _call("SendLinearMotionTarget", self.stub.SendLinearMotionTarget, request, timeout)
        return SendLinearMotionTargetResponse(
            target_id=response.result.target_id,
            **_metadata(response, motion_api_pb2.SendTargetResponseStatus),
        )

    def clear_target(
        self, control_group_bit: int, *, timeout: float | None = None,
    ) -> ClearTargetResponse:
        """指定グループのキューを消去する。実行中なら動作は直ちに停止する。

        Args:
            control_group_bit (int): 対象の制御グループを指定するuint32のビット集合。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            ClearTargetResponse: 次のフィールドを持つ応答。

                status (StatusCode): 消去結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。
        """
        _uint32(control_group_bit, "control_group_bit")
        _timeout(timeout)
        request = motion_api_pb2.ClearTargetRequest(control_group_bit=control_group_bit)
        response = _call("ClearTarget", self.stub.ClearTarget, request, timeout)
        return ClearTargetResponse(**_metadata(response, motion_api_pb2.ClearTargetResponse.Status))

    def receive_target(
        self, group_no: int, target_id: int, operation_timeout: int, *, timeout: float | None = None,
    ) -> ReceiveTargetResponse:
        """グループ番号とターゲットIDから実行状態と進捗を取得する。

        Args:
            group_no (int): 対象の制御グループ番号。

            target_id (int): 状態を取得するターゲットID。

            operation_timeout (int): コントローラー側のtimeoutに渡すint32値。gRPCのtimeoutとは別。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            ReceiveTargetResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                received_target_status (StatusCode): ターゲットの実行状態。
        """
        _uint32(group_no, "group_no")
        _int32(target_id, "target_id")
        _int32(operation_timeout, "operation_timeout")
        _timeout(timeout)
        request = motion_api_pb2.ReceiveTargetRequest(
            group_no=group_no, target_id=target_id, timeout=operation_timeout,
        )
        response = _call("ReceiveTarget", self.stub.ReceiveTarget, request, timeout)
        return ReceiveTargetResponse(
            received_target_status=_status(
                response.received_target_status,
                motion_api_pb2.ReceiveTargetResponse.ReceivedTargetStatus,
                "UNKNOWN_RECEIVED_TARGET_STATUS",
            ),
            **_metadata(response, motion_api_pb2.ReceiveTargetResponse.Status),
        )
