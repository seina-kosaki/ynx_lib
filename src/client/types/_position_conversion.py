from enum import IntEnum

from ...gen import position_types_pb2
from ..exceptions import YNXValidationError
from .position import AxesPos, CartesianPos, PosConfig, PositionType, PulsePos


def _float_input(value, name):
    if type(value) not in (int, float):
        raise YNXValidationError(f"{name} はintまたはfloatで指定してください")
    try:
        return float(value)
    except OverflowError as exc:
        raise YNXValidationError(f"{name} はfloatに変換できる数値で指定してください") from exc


def _position_data(position_type, data, *, allow_tool=False):
    """位置型に対応するprotobufフィールド名と値を検証・生成する。

    TOOL座標はallow_toolが真の場合のみ受け付ける。直交座標は
    [x, y, z, rx, ry, rz]の6要素からFrameに変換する。
    """
    mapping = {
        PositionType.PULSE: ("pulse", PulsePos),
        PositionType.ANGLE: ("angle", AxesPos),
        PositionType.BASE: ("base", CartesianPos),
        PositionType.ROBOT: ("robot", CartesianPos),
        PositionType.USER: ("user", CartesianPos),
    }
    if allow_tool:
        mapping[PositionType.TOOL] = ("tool", CartesianPos)
    if not isinstance(position_type, PositionType) or position_type not in mapping:
        raise YNXValidationError("position_type は対応するPositionTypeで指定してください")
    field, expected = mapping[position_type]
    if not isinstance(data, expected):
        raise YNXValidationError("position_data はposition_typeに対応する位置型で指定してください")
    if not isinstance(data.pos, list):
        raise YNXValidationError("position_data.pos はlist型で指定してください")
    if isinstance(data, PulsePos):
        for value in data.pos:
            if type(value) is not int or not -(2**31) <= value < 2**31:
                raise YNXValidationError(
                    f"position_data.pos は{-(2**31)}〜{2**31 - 1}のint型で指定してください"
                )
        return field, position_types_pb2.PulsePos(pos=data.pos)
    if isinstance(data, AxesPos):
        values = [_float_input(value, "position_data.pos") for value in data.pos]
        return field, position_types_pb2.AxesPos(pos=values)

    if len(data.pos) != 6:
        raise YNXValidationError("CartesianPos.pos は6要素で指定してください")
    position = [_float_input(value, "CartesianPos.pos") for value in data.pos]
    aux = _float_input(data.aux, "CartesianPos.aux")
    config = data.pos_config
    if not isinstance(config, PosConfig):
        raise YNXValidationError("CartesianPos.pos_config はPosConfig型で指定してください")
    values = {}
    for name in ("side", "elbow", "flip", "r180", "t180", "s180"):
        value = getattr(config, name)
        if not (type(value) is int or isinstance(value, IntEnum)) or not -(2**31) <= value < 2**31:
            raise YNXValidationError(f"pos_config.{name} はint32で指定してください")
        values[name] = value
    for name in ("ex1", "ex2"):
        value = getattr(config, name)
        if type(value) is not bool:
            raise YNXValidationError(f"pos_config.{name} はbool型で指定してください")
        values[name] = value
    x, y, z, rx, ry, rz = position
    return field, position_types_pb2.CartesianPos(
        pos=position_types_pb2.Frame(
            point=position_types_pb2.Point(x=x, y=y, z=z),
            orient=position_types_pb2.Euler(rx=rx, ry=ry, rz=rz),
        ),
        aux=aux,
        pos_config=position_types_pb2.PosConfig(**values),
    )
