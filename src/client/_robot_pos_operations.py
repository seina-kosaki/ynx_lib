from functools import partial
from typing import TypedDict, cast

from .exceptions import YNXValidationError
from .services.variable import SetRobotPosVariableResponse, _int32
from .types._position_conversion import _float_input
from .types.position import (
    CartesianPos,
    PosConfig,
    PosConfigAngle180,
    PosConfigElbow,
    PosConfigFlip,
    PosConfigSide,
    PositionType,
    PulsePos,
)
from .ynx_client import YNXClient, YNXError

_POS_CONFIG_ENUMS = {
    "side": PosConfigSide,
    "elbow": PosConfigElbow,
    "flip": PosConfigFlip,
    "r180": PosConfigAngle180,
    "t180": PosConfigAngle180,
    "s180": PosConfigAngle180,
}
_POS_CONFIG_KEYS = set(_POS_CONFIG_ENUMS) | {"ex1", "ex2"}


class _PosConfigValues(TypedDict):
    side: PosConfigSide
    elbow: PosConfigElbow
    flip: PosConfigFlip
    r180: PosConfigAngle180
    t180: PosConfigAngle180
    s180: PosConfigAngle180
    ex1: bool
    ex2: bool


class _RobotPosOperations:
    """ロボット位置変数の設定解決・検証と書き込みを担当します。

    Attributes:
        _owner (YNXClient): 設定値とサービスAPIを提供する所有クライアント。
    """

    def __init__(self, client: YNXClient) -> None:
        """処理を委譲するクライアントを保持します。

        Args:
            client (YNXClient): 設定値とサービスAPIを提供するクライアント。
        """
        self._owner = client

    @staticmethod
    def _integer(
        config: dict[str, object],
        name: str,
        override: int | None,
        required: bool,
    ) -> int | None:
        """整数設定をYAMLまたは呼び出し時の上書きから取得します。

        Args:
            config (dict[str, object]): ロボット位置変数のYAML設定。

            name (str): 取得する整数設定のキー。

            override (int | None): 呼び出し時の上書き値。Noneの場合はYAML設定を使います。

            required (bool): 値が未設定の場合にエラーとするかどうか。

        Returns:
            int | None: 検証済みの整数値。任意設定が未指定の場合はNoneです。
        """
        value = config.get(name) if override is None else override
        if value is None:
            if required:
                raise YNXError(
                    f"robot.{name} が未設定です。YAMLまたは引数で設定してください"
                )
            return None
        try:
            _int32(value, name)
        except YNXValidationError as exc:
            if override is not None:
                raise
            raise YNXError(
                f"robot.{name} はint32で指定してください。YAMLを修正してください"
            ) from exc
        return cast(int, value)

    @staticmethod
    def _pose(
        config: dict[str, object],
        override: dict[str, str | bool] | None,
        section: str = "robot",
    ) -> PosConfig:
        """YAML設定と呼び出し時の部分上書きから姿勢設定を構築します。

        Args:
            config (dict[str, object]): ロボット位置変数のYAML設定。

            override (dict[str, str | bool] | None): 姿勢設定の部分上書き。Noneの場合はYAML設定を使います。

        Returns:
            PosConfig: enum設定と拡張フラグを含む姿勢設定。
        """
        source = config.get("pos_config", {})
        if not isinstance(source, dict) or set(source) - _POS_CONFIG_KEYS:
            raise YNXError(
                f"{section}.pos_config は有効な項目のマップで指定してください。YAMLを修正してください"
            )
        if override is not None and (
            not isinstance(override, dict) or set(override) - _POS_CONFIG_KEYS
        ):
            raise YNXValidationError("pos_config は有効な項目の辞書で指定してください")
        overrides = {} if override is None else override
        result: dict[str, object] = {}
        for key in _POS_CONFIG_ENUMS.keys() | {"ex1", "ex2"}:
            from_argument = key in overrides
            value = overrides[key] if from_argument else source.get(key)
            error = YNXValidationError if from_argument else YNXError
            label = (
                f"pos_config.{key}" if from_argument else f"{section}.pos_config.{key}"
            )
            fix = "" if from_argument else "。YAMLまたは引数を修正してください"
            if key in _POS_CONFIG_ENUMS:
                enum = _POS_CONFIG_ENUMS[key]
                if not isinstance(value, str) or value not in enum.__members__:
                    raise error(f"{label} は有効なenum名で指定してください{fix}")
                result[key] = enum[value]
            else:
                if type(value) is not bool:
                    raise error(f"{label} はboolで指定してください{fix}")
                result[key] = value
        return PosConfig(**cast(_PosConfigValues, result))

    def set(
        self,
        no: int,
        position_type: PositionType,
        position: list[int] | list[float],
        tool_no: int | None,
        frame_aux_no: int | None,
        aux: float | None,
        pos_config: dict[str, str | bool] | None,
        timeout: float | None,
        use_redundant_axis: bool | None = None,
    ) -> SetRobotPosVariableResponse:
        """検証済みのロボット位置設定を変数APIへ書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position_type (PositionType): 書き込む座標種別。

            position (list[int] | list[float]): パルス値または直交位置・姿勢のリスト。

            tool_no (int | None): ツール番号の呼び出し時上書き。

            frame_aux_no (int | None): フレーム補助番号の呼び出し時上書き。

            aux (float | None): 冗長軸値の呼び出し時上書き。

            pos_config (dict[str, str | bool] | None): 姿勢設定の呼び出し時部分上書き。

            timeout (float | None): RPCタイムアウト秒数の上書き。

            use_redundant_axis (bool | None): 冗長軸の使用有無。Noneの場合はYAML設定を使用します。

        Returns:
            SetRobotPosVariableResponse: 書き込み結果を含む応答です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
        """
        client = self._owner
        data, tool, frame = self._prepare(
            client._robot_pos_config,
            position_type,
            position,
            tool_no,
            frame_aux_no,
            aux,
            pos_config,
            use_redundant_axis,
        )
        call = partial(
            client.variables_service.set_robot_pos_variable, frame_aux_no=frame
        )
        response = client._rpc(
            "ロボット位置変数設定",
            call,
            timeout=timeout,
            args=(no, position_type, data, tool),
            check_status=False,
        )
        return SetRobotPosVariableResponse(response.status, response.timestamp)

    @staticmethod
    def _prepare(
        config: dict[str, object] | None,
        position_type: PositionType,
        position: list[int] | list[float],
        tool_no: int | None,
        frame_aux_no: int | None,
        aux: float | None,
        pos_config: dict[str, str | bool] | None,
        use_redundant_axis: bool | None,
    ) -> tuple[PulsePos | CartesianPos, int, int | None]:
        if not isinstance(config, dict):
            raise YNXError("robot 設定をYAMLマップで追加してください")
        tool = cast(int, _RobotPosOperations._integer(config, "tool_no", tool_no, True))
        frame = _RobotPosOperations._integer(
            config, "frame_aux_no", frame_aux_no, position_type == PositionType.USER
        )
        data: PulsePos | CartesianPos
        if position_type == PositionType.PULSE:
            data = PulsePos(cast(list[int], position))
        else:
            value = _redundant_aux(config, use_redundant_axis, aux, "robot")
            data = CartesianPos(
                cast(list[float], position),
                value,
                _RobotPosOperations._pose(config, pos_config),
            )
        return data, tool, frame


def _redundant_aux(
    config: dict[str, object],
    override: bool | None,
    aux: float | None,
    section: str,
) -> float:
    enabled = config.get("use_redundant_axis") if override is None else override
    if type(enabled) is not bool:
        error = YNXValidationError if override is not None else YNXError
        raise error(f"{section}.use_redundant_axis はboolで設定してください")
    if not enabled and aux is not None:
        raise YNXValidationError("冗長軸が無効なためauxは指定できません")
    value = (config.get("aux") if aux is None else aux) if enabled else 0.0
    try:
        return _float_input(value, "aux")
    except YNXValidationError as exc:
        error = YNXValidationError if aux is not None else YNXError
        raise error(
            "aux はfloatに変換できるintまたはfloatで指定してください。冗長軸使用時はYAMLまたは引数に設定してください"
        ) from exc
