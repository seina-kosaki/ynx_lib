"""
位置型定義モジュール。複数サービスで共有される位置データ型。
"""

from dataclasses import dataclass
from enum import IntEnum


class PositionType(IntEnum):
    """位置の種類。

    Monitor入力は既知の整数も受け付け、未知値を拒否する。
    IncrementMove・TargetControl・Variableの位置入力は対応する
    PositionTypeメンバーが必要で、利用可能な種類はAPIごとに異なる。
    Variableの取得結果はoneofの選択からメンバーまたはNoneを返す。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        PULSE (int): 1、パルス座標。

        ANGLE (int): 2、軸角度座標。

        BASE (int): 3、ベース座標。

        ROBOT (int): 4、ロボット座標。

        USER (int): 5、ユーザー座標。

        TOOL (int): 6、ツール座標。
    """

    UNSPECIFIED = 0
    PULSE = 1
    ANGLE = 2
    BASE = 3
    ROBOT = 4
    USER = 5
    TOOL = 6


class TorqueUnit(IntEnum):
    """Monitorのトルク単位。

    Monitor入力は既知の整数も受け付け、未知値を拒否する。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        NM (int): 1、ニュートンメートル。

        KGF_CM (int): 2、キログラム重センチメートル。
    """

    UNSPECIFIED = 0
    NM = 1
    KGF_CM = 2


class PosConfigSide(IntEnum):
    """位置設定の前後。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        FRONT (int): 1、前。

        BACK (int): 2、後。
    """

    UNSPECIFIED = 0
    FRONT = 1
    BACK = 2


class PosConfigElbow(IntEnum):
    """位置設定の肘。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        UPPER (int): 1、上。

        LOWER (int): 2、下。
    """

    UNSPECIFIED = 0
    UPPER = 1
    LOWER = 2


class PosConfigFlip(IntEnum):
    """位置設定の反転。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        FLIP (int): 1、反転。

        NO_FLIP (int): 2、非反転。
    """

    UNSPECIFIED = 0
    FLIP = 1
    NO_FLIP = 2


class PosConfigAngle180(IntEnum):
    """R180/T180/S180の区分。

    Attributes:
        UNSPECIFIED (int): 0、未指定。

        LESS_THAN_180 (int): 1、180度未満。

        GREATER_THAN_OR_EQUAL_180 (int): 2、180度以上。
    """

    UNSPECIFIED = 0
    LESS_THAN_180 = 1
    GREATER_THAN_OR_EQUAL_180 = 2


@dataclass(frozen=True)
class PulsePos:
    """各軸のパルス座標。

    Attributes:
        pos (list[int]): 各軸のパルス値。入力ではint32のリスト。
    """

    pos: list[int]


@dataclass(frozen=True)
class AxesPos:
    """各軸の位置。

    Attributes:
        pos (list[float]): 各軸の値。単位は軸に応じて度またはmm。
    """

    pos: list[float]


@dataclass(frozen=True)
class PosConfig:
    """直交位置の姿勢設定。

    Monitor・Variableの応答では既知値を各enumメンバー、未知値を
    素のintで返す。IncrementMove・TargetControl・Variableの位置入力では
    各enum相当値に未知のint32や別のIntEnumも受け付ける（boolは不可）。
    既知メンバーはnameとvalueを持つが、未知のintは持たない。

    Attributes:
        side (PosConfigSide | int): 前後の設定。

        elbow (PosConfigElbow | int): 肘の設定。

        flip (PosConfigFlip | int): 反転の設定。

        r180 (PosConfigAngle180 | int): R軸の180度区分。

        t180 (PosConfigAngle180 | int): T軸の180度区分。

        s180 (PosConfigAngle180 | int): S軸の180度区分。

        ex1 (bool): 拡張フラグ1。

        ex2 (bool): 拡張フラグ2。
    """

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
    """直交座標。Monitor応答および位置入力に使用する。

    Attributes:
        pos (list[float]): [x, y, z, rx, ry, rz]の順の6要素。XYZはmm、RX/RY/RZは度。

        aux (float): 補助情報。

        pos_config (PosConfig): 位置設定。
    """

    pos: list[float]
    aux: float
    pos_config: PosConfig
