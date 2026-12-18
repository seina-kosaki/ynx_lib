from collections.abc import Callable, Mapping
from functools import partial
from typing import cast

from ._robot_pos_operations import _redundant_aux, _RobotPosOperations
from .exceptions import YNXValidationError
from .services.increment_move import (
    IncrementMoveGroup,
    SetIncrementMoveResponse,
    StartIncrementMoveResponse,
    StopIncrementMoveResponse,
    _uint32,
)
from .services.increment_move import _int32 as _increment_int32
from .types.position import AxesPos, CartesianPos, PositionType, PulsePos
from .ynx_client import YNXClient, YNXError


class _IncrementMoveOperations:
    """増分移動の設定とタスク状態を管理します。"""

    def __init__(self, client: YNXClient) -> None:
        self._owner = client

    @staticmethod
    def _setting(
        config: Mapping[str, object],
        name: str,
        override: int | None,
        validator: Callable[[object, str], None],
        section: str,
    ) -> int:
        value = config.get(name) if override is None else override
        if value is None:
            raise YNXError(
                f"{section}.{name} が未設定です。YAMLまたは引数で設定してください"
            )
        try:
            validator(value, name)
        except YNXValidationError as exc:
            if override is not None:
                raise
            raise YNXError(
                f"{section}.{name} が不正です。YAMLを修正してください"
            ) from exc
        return cast(int, value)

    @staticmethod
    def _start_group(value: object, name: str) -> None:
        _uint32(value, name)
        if cast(int, value) > 31:
            raise YNXValidationError("group_no は0〜31で指定してください")

    def start(
        self, group_no: int | None, task_no: int | None, timeout: float | None
    ) -> StartIncrementMoveResponse:
        client = self._owner
        config = client._robot_pos_config or {}
        group = self._setting(
            config, "group_no", group_no, self._start_group, "robot"
        )
        call = partial(client.increment_service.start_increment_move, task_no=task_no)
        response = client._rpc(
            "増分移動Start",
            call,
            timeout=timeout,
            unknown_state="移動状態",
            args=(1 << group,),
            strict_status=True,
        )
        client._increment_move_task_no = response.task_no
        return StartIncrementMoveResponse(response.status, response.timestamp, response.task_no)

    def stop(self, timeout: float | None) -> StopIncrementMoveResponse:
        client = self._owner
        if client._increment_move_task_no is None:
            raise YNXError("増分移動のタスク番号がありません")
        response = client._rpc(
            "増分移動Stop",
            client.increment_service.stop_increment_move,
            timeout=timeout,
            unknown_state="移動状態",
            args=(client._increment_move_task_no,),
            strict_status=True,
        )
        client._increment_move_task_no = None
        return StopIncrementMoveResponse(response.status, response.timestamp)

    def set(
        self,
        task_no: int | None,
        position_type: PositionType,
        position: list[int] | list[float],
        group_no: int | None,
        tool_no: int | None,
        operation_timeout: int | None,
        use_redundant_axis: bool | None,
        aux: float | None,
        pos_config: dict[str, str | bool] | None,
        frame_aux_no: int | None,
        timeout: float | None,
    ) -> SetIncrementMoveResponse:
        client = self._owner
        if task_no is None:
            task_no = client._increment_move_task_no
        if task_no is None:
            raise YNXError("増分移動のタスク番号がありません")
        config = client._robot_pos_config or {}
        group = self._setting(config, "group_no", group_no, _uint32, "robot")
        tool = self._setting(config, "tool_no", tool_no, _uint32, "robot")
        operation = self._setting(
            client._increment_move_config or {},
            "operation_timeout",
            operation_timeout,
            _increment_int32,
            "increment_move_set",
        )
        frame = config.get("frame_aux_no") if frame_aux_no is None else frame_aux_no
        if frame is not None:
            try:
                _uint32(frame, "frame_aux_no")
            except YNXValidationError as exc:
                if frame_aux_no is not None:
                    raise
                raise YNXError("robot.frame_aux_no が不正です。YAMLを修正してください") from exc
        data: PulsePos | AxesPos | CartesianPos
        if position_type == PositionType.PULSE:
            data = PulsePos(cast(list[int], position))
        elif position_type == PositionType.ANGLE:
            data = AxesPos(cast(list[float], position))
        else:
            value = _redundant_aux(
                config, use_redundant_axis, aux, "robot"
            )
            data = CartesianPos(
                cast(list[float], position),
                value,
                _RobotPosOperations._pose(config, pos_config, "robot"),
            )
        request = IncrementMoveGroup(group, tool, position_type, data, frame)
        response = client._rpc(
            "増分移動Set",
            client.increment_service.set_increment_move,
            timeout=timeout,
            unknown_state="書き込み結果または移動状態",
            args=(task_no, operation, [request]),
            strict_status=True,
        )
        return SetIncrementMoveResponse(response.status, response.timestamp)
