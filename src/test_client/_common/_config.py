import math
from pathlib import Path
from typing import cast

import yaml

from src.client.exceptions import YNXValidationError
from src.client.types._position_conversion import _float_input
from src.client.types.position import (
    PosConfigAngle180,
    PosConfigElbow,
    PosConfigFlip,
    PosConfigSide,
    PositionType,
)

ConfigMap = dict[str, object]

_INT32_MIN = -(2**31)
_INT32_MAX = 2**31 - 1
_UINT32_MAX = 2**32 - 1
_FLOAT32_MAX = float.fromhex("0x1.fffffep+127")
_READ_ADDRESS_RANGES = (
    (10, 5127),
    (10010, 15127),
    (20010, 25127),
    (30010, 35127),
    (40010, 41607),
    (50010, 53007),
    (60010, 60647),
    (70010, 79997),
    (80010, 80647),
    (82010, 82207),
    (27010, 29567),
    (37010, 39567),
    (1000000, 1000999),
)
_WRITE_ADDRESS_RANGES = (
    (10010, 15127),
    (60010, 60647),
    (27010, 29567),
    (1000000, 1000559),
)
_ROBOT_KEYS = (
    "group_no",
    "tool_no",
    "frame_aux_no",
    "use_redundant_axis",
    "aux",
    "pos_config",
)
_POSE_ENUMS = {
    "side": PosConfigSide,
    "elbow": PosConfigElbow,
    "flip": PosConfigFlip,
    "r180": PosConfigAngle180,
    "t180": PosConfigAngle180,
    "s180": PosConfigAngle180,
}


class _UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node: object, deep: bool = False) -> object:
        mapping_node = cast(yaml.MappingNode, node)
        self.flatten_mapping(mapping_node)
        keys: set[object] = set()
        for key_node, _ in mapping_node.value:
            key = self.construct_object(key_node, deep=deep)
            try:
                if key in keys:
                    raise YNXValidationError(
                        "YAML設定に重複したキーがあります。各キーを1回だけ指定してください"
                    )
                keys.add(key)
            except TypeError as exc:
                raise YNXValidationError(
                    "YAML設定のキーが不正です。マップのキーを修正してください"
                ) from exc
        return super().construct_mapping(mapping_node, deep=deep)


def load_yaml_config(path: Path) -> ConfigMap:
    """重複キーを拒否してYAML設定を読み込む。

    Args:
        path (Path): 読み込むYAML設定ファイル。

    Returns:
        ConfigMap: YAMLのルートマップ。

    Raises:
        YNXValidationError: 読み込み、構文、またはルート形式が不正な場合。
    """
    try:
        with path.open(encoding="utf-8") as stream:
            loaded = cast(object, yaml.load(stream, Loader=_UniqueKeyLoader))
    except YNXValidationError:
        raise
    except (OSError, UnicodeError, yaml.YAMLError, TypeError, ValueError) as exc:
        raise YNXValidationError(
            "YAML設定ファイルを読み込めません。ファイル、YAML構文、キーを確認してください"
        ) from exc
    if not isinstance(loaded, dict):
        raise YNXValidationError("設定はYAMLマップで指定してください")
    if not all(isinstance(key, str) for key in loaded):
        raise YNXValidationError("YAML設定のトップレベルキーは文字列で指定してください")
    return cast(ConfigMap, loaded)


def validate_common_config(config: ConfigMap) -> None:
    """YNXClient初期化で必須となる公開設定を検証する。"""
    positive_number(config.get("rpc_timeout_seconds"), "rpc_timeout_seconds")
    servo = require_mapping(config, "servo")
    positive_number(
        servo.get("remote_poll_interval_seconds"),
        "servo.remote_poll_interval_seconds",
    )
    if "remote_wait_timeout_seconds" in servo:
        positive_number(
            servo["remote_wait_timeout_seconds"],
            "servo.remote_wait_timeout_seconds",
        )
    conditions = require_mapping(servo, "io_conditions", required=False)
    for address, expected in conditions.items():
        validate_read_address(address, "servo.io_conditions のアドレス")
        if type(expected) is not int or not 0 <= expected <= _UINT32_MAX:
            raise YNXValidationError(
                "servo.io_conditions の値は0〜4294967295の整数で指定してください"
            )
    for section in (
        "robot",
        "robot_pos_variable",
        "increment_move_set",
        "monitor",
        "job",
        "io",
        "variable",
    ):
        if section in config:
            require_mapping(config, section)


def require_mapping(
    source: ConfigMap,
    key: str,
    *,
    required: bool = True,
) -> ConfigMap:
    """設定マップから指定キーのマップを返す。"""
    value = source.get(key, {})
    if not required and key not in source:
        return {}
    if not isinstance(value, dict):
        raise YNXValidationError(f"{key} はYAMLマップで指定してください")
    return cast(ConfigMap, value)


def positive_number(value: object, name: str) -> int | float:
    """有限の正数を検証して返す。"""
    if (
        type(value) not in (int, float)
        or not math.isfinite(cast(float, value))
        or cast(float, value) <= 0
    ):
        raise YNXValidationError(f"{name} は有限の正の数値で指定してください")
    return cast(int | float, value)


def validate_stream_rate(value: object, name: str) -> int | float:
    """公開APIが受け付けるストリームレートを検証する。"""
    if type(value) not in (int, float):
        raise YNXValidationError(f"{name} は数値で指定してください")
    number = cast(int | float, value)
    if not math.isfinite(number) or abs(number) > _FLOAT32_MAX:
        raise YNXValidationError(f"{name} は有限のfloat32範囲内で指定してください")
    if number > 250:
        raise YNXValidationError(f"{name} は最大250Hzで指定してください")
    return number


def effective_stream_rate(
    config: ConfigMap,
    section: str,
    override: float | None,
) -> int | float:
    """引数優先でストリームレートを検証し返す。"""
    if override is not None:
        return validate_stream_rate(override, "rate")
    section_config = require_mapping(config, section, required=False)
    value = section_config.get("stream_rate_hz", 20)
    return validate_stream_rate(value, f"{section}.stream_rate_hz")


def require_int32(value: object, name: str) -> int:
    """boolを除くint32を検証する。"""
    if type(value) is not int or not _INT32_MIN <= cast(int, value) <= _INT32_MAX:
        raise YNXValidationError(f"{name} はint32の整数で指定してください")
    return cast(int, value)


def require_uint32(value: object, name: str) -> int:
    """boolを除くuint32を検証する。"""
    if type(value) is not int or not 0 <= cast(int, value) <= _UINT32_MAX:
        raise YNXValidationError(f"{name} はuint32の整数で指定してください")
    return cast(int, value)


def validate_read_addresses(value: object, max_count: int) -> int | list[int]:
    """公開IO取得APIのアドレス入力を検証する。"""
    if type(value) is int:
        validate_read_address(value, "取得アドレス")
        return cast(int, value)
    if not isinstance(value, list) or len(value) > max_count:
        raise YNXValidationError(
            f"アドレスはintまたは{max_count}件以下のlist[int]で指定してください"
        )
    for address in value:
        validate_read_address(address, "取得アドレス")
    return cast(list[int], value)


def validate_read_address(value: object, name: str) -> int:
    """IO取得可能アドレスを検証する。"""
    if type(value) is not int or not any(
        start <= cast(int, value) <= end for start, end in _READ_ADDRESS_RANGES
    ):
        raise YNXValidationError(f"{name}は取得可能な整数アドレスで指定してください")
    return cast(int, value)


def validate_io_write(address: object, value: object) -> tuple[int, int]:
    """公開IO書き込みAPIの1組を検証する。"""
    if type(address) is not int or not any(
        start <= cast(int, address) <= end for start, end in _WRITE_ADDRESS_RANGES
    ):
        raise YNXValidationError("書き込みアドレスは許可範囲の整数で指定してください")
    if type(value) is not int or not 0 <= cast(int, value) <= _UINT32_MAX:
        raise YNXValidationError("書き込み値は0〜4294967295の整数で指定してください")
    return cast(int, address), cast(int, value)


def resolve_robot_settings(config: ConfigMap) -> ConfigMap:
    """公開設定の新旧ロボット設定を競合確認して統合する。"""
    result: ConfigMap = {}
    for section_name in ("robot", "robot_pos_variable", "increment_move_set"):
        section = require_mapping(config, section_name, required=False)
        for key in _ROBOT_KEYS:
            if key not in section:
                continue
            value = section[key]
            if key in ("frame_aux_no", "aux") and value is None:
                continue
            if key == "pos_config":
                pose = _as_mapping(value, f"{section_name}.pos_config")
                current = cast(ConfigMap, result.setdefault("pos_config", {}))
                for item, item_value in pose.items():
                    if item in current and not _same_value(current[item], item_value):
                        raise YNXValidationError(
                            f"robot.pos_config.{item} の設定が競合しています"
                        )
                    current[item] = item_value
            elif key in result and not (
                _same_value(result[key], value)
                or (key == "aux" and type(result[key]) in (int, float)
                    and type(value) in (int, float) and result[key] == value)
            ):
                raise YNXValidationError(f"robot.{key} の設定が競合しています")
            else:
                result[key] = value
    return result


def validate_robot_write_settings(
    settings: ConfigMap,
    position_type: PositionType,
) -> None:
    """位置書き込みで使用するロボット公開設定を検証する。"""
    require_int32(settings.get("tool_no"), "robot.tool_no")
    frame = settings.get("frame_aux_no")
    if frame is not None:
        require_int32(frame, "robot.frame_aux_no")
    if position_type is PositionType.USER and frame is None:
        raise YNXValidationError("robot.frame_aux_no が未設定です")
    if position_type is not PositionType.PULSE:
        enabled = settings.get("use_redundant_axis")
        if type(enabled) is not bool:
            raise YNXValidationError(
                "robot.use_redundant_axis はboolで設定してください"
            )
        if enabled:
            _float_input(settings.get("aux"), "robot.aux")
        validate_pose(settings)


def validate_pose(settings: ConfigMap) -> None:
    """直交位置の姿勢設定を公開型に照合する。"""
    value = settings.get("pos_config")
    pose = _as_mapping(value, "robot.pos_config")
    expected = set(_POSE_ENUMS) | {"ex1", "ex2"}
    if set(pose) != expected:
        raise YNXValidationError(
            "robot.pos_config は8項目すべてを指定してください"
        )
    for key, enum_type in _POSE_ENUMS.items():
        member = pose[key]
        if not isinstance(member, str) or member not in enum_type.__members__:
            raise YNXValidationError(
                f"robot.pos_config.{key} は有効なenum名で指定してください"
            )
    for key in ("ex1", "ex2"):
        if type(pose[key]) is not bool:
            raise YNXValidationError(f"robot.pos_config.{key} はboolで指定してください")


def validate_pulse_position(value: object, name: str) -> list[int]:
    """パルス位置入力を検証する。"""
    if not isinstance(value, list):
        raise YNXValidationError(f"{name} はlist[int]で指定してください")
    for item in value:
        require_int32(item, f"{name} の要素")
    return cast(list[int], value)


def validate_float_position(
    value: object,
    name: str,
    *,
    finite: bool = False,
    exact_six: bool = False,
) -> list[float]:
    """浮動小数点位置入力を検証する。"""
    if not isinstance(value, list) or (exact_six and len(value) != 6):
        shape = "6要素のlist[float]" if exact_six else "list[float]"
        raise YNXValidationError(f"{name} は{shape}で指定してください")
    converted = []
    for item in value:
        number = _float_input(item, f"{name} の要素")
        if finite and not math.isfinite(number):
            raise YNXValidationError(f"{name} の要素は有限値で指定してください")
        converted.append(number)
    return converted


def validate_feedback_settings(
    config: ConfigMap,
    group_no: int | None,
    tool_no: int | None,
    pos_type: PositionType | int | None,
    frame_aux_no: int | None,
) -> None:
    """フィードバック直交位置取得の公開入力を検証する。"""
    robot = resolve_robot_settings(config)
    group = robot.get("group_no") if group_no is None else group_no
    tool = robot.get("tool_no") if tool_no is None else tool_no
    frame = robot.get("frame_aux_no") if frame_aux_no is None else frame_aux_no
    require_int32(group, "robot.group_no")
    require_int32(tool, "robot.tool_no")
    if frame is not None:
        require_int32(frame, "robot.frame_aux_no")
    if pos_type is None:
        monitor = require_mapping(config, "monitor")
        configured = monitor.get("pos_type")
        if not isinstance(configured, str) or configured not in PositionType.__members__:
            raise YNXValidationError(
                "monitor.pos_type は有効なPositionType名で指定してください"
            )
        kind = PositionType[configured]
    elif isinstance(pos_type, PositionType):
        kind = pos_type
    elif type(pos_type) is int:
        try:
            kind = PositionType(pos_type)
        except ValueError as exc:
            raise YNXValidationError(
                "pos_type は有効なPositionType値で指定してください"
            ) from exc
    else:
        raise YNXValidationError(
            "pos_type はPositionType、対応する整数、またはNoneで指定してください"
        )
    if kind in (PositionType.USER, PositionType.TOOL) and frame is None:
        raise YNXValidationError("robot.frame_aux_no が未設定です")


def _as_mapping(value: object, name: str) -> ConfigMap:
    if not isinstance(value, dict) or not all(
        isinstance(key, str) for key in value
    ):
        raise YNXValidationError(f"{name} は文字列キーのYAMLマップで指定してください")
    return cast(ConfigMap, value)


def _same_value(left: object, right: object) -> bool:
    return type(left) is type(right) and left == right
