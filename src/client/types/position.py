"""
位置型定義モジュール。複数サービスで共有される位置データ型。
"""

from dataclasses import dataclass
from enum import IntEnum


class PositionType(IntEnum):
    """位置の種類（PosType enum from protobuf）."""

    UNSPECIFIED = 0
    PULSE = 1
    ANGLE = 2
    BASE = 3
    ROBOT = 4
    USER = 5
    TOOL = 6


class TorqueUnit(IntEnum):
    """トルクの単位（TorqueUnitType enum from protobuf）."""

    UNSPECIFIED = 0
    NM = 1
    KGF_CM = 2


class PosConfigSide(IntEnum):
    """位置設定：Side."""

    UNSPECIFIED = 0
    FRONT = 1
    BACK = 2


class PosConfigElbow(IntEnum):
    """位置設定：Elbow."""

    UNSPECIFIED = 0
    UPPER = 1
    LOWER = 2


class PosConfigFlip(IntEnum):
    """位置設定：Flip."""

    UNSPECIFIED = 0
    FLIP = 1
    NO_FLIP = 2


class PosConfigAngle180(IntEnum):
    """位置設定：R180/T180/S180の共通enum."""

    UNSPECIFIED = 0
    LESS_THAN_180 = 1
    GREATER_THAN_OR_EQUAL_180 = 2


@dataclass(frozen=True)
class PulsePos:
    """各軸のパルス座標。posはint32値のリスト。"""

    pos: list[int]


@dataclass(frozen=True)
class AxesPos:
    """各軸の位置。posの単位は軸に応じて度またはmm。"""

    pos: list[float]


@dataclass(frozen=True)
class PosConfig:
    """位置設定。各enum属性は未知値を int で返す。"""

    side: PosConfigSide | int
    elbow: PosConfigElbow | int
    flip: PosConfigFlip | int
    r180: PosConfigAngle180 | int
    t180: PosConfigAngle180 | int
    s180: PosConfigAngle180 | int
    ex1: bool
    ex2: bool


@dataclass(frozen=True)
class CartesianPos:
    """
    直交座標。
    pos は Frame を [x, y, z, rx, ry, rz] に平坦化したリスト。常に設定。
    aux は補助情報。常に設定。
    pos_config は位置設定。常に設定。
    """

    pos: list[float]
    aux: float
    pos_config: PosConfig
