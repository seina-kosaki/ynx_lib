"""
File: rc_variable.py
Author: Seina Kosaki
Adress: Seina.Kosaki@yaskawa.co.jp
Date: 2025-09-09
Version: 1.0.0
Description:
    システムで使用するRC変数を作成および管理するクラス
    rc_constansts.pyに使用する変数を作成
    読み込み専用（writable=False）に設定すれば、PCからその変数の書き込みを防止可能
"""


import os
import sys
from typing import Any, Dict, Iterator, List, Optional, Tuple, Union

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "standard_arch", "hardware", "robot_controller", "ynx"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
from client.rcs_client import CartesianPos, Mode

RegisteredValue = Union[float, List[float], CartesianPos, bool]


class RobotVariables:
    """
    ロボット制御用の変数管理クラス。
    B（ビット）、I（整数）、P（位置）型の変数を登録・更新・取得する。

    Attributes:
        _store (Dict[str, Any]): 変数名と値のマッピング。
        _writable_flags (Dict[str, bool]): 各変数の書き込み可否フラグ。
    """

    def __init__(self) -> None:
        """変数ストアと書き込みフラグを初期化する。"""
        self._store: Dict[str, RegisteredValue] = {}
        self._writable_flags: Dict[str, bool] = {}

    def register(self, name: str, value: RegisteredValue, mode: Optional[Mode] = None, writable: bool = True) -> None:
        """
        変数を登録する。型は名前の先頭文字で判定される。

        Args:
            name (str): 変数名（例: "B1", "I10", "P5"）。
            value (Any): 初期値。P型は6要素のリスト。
            mode (Mode, optional): P型の座標モード。
            writable (bool): 書き込み可能かどうか。

        Raises:
            ValueError: 未対応の型の場合。
        """
        var_type = self.get_type(name)

        if var_type == "B":
            if isinstance(value, int):
                self._register(name, int(value), writable=writable)

        elif var_type == "I":
            if isinstance(value, int):
                self._register(name, int(value), writable=writable)

        elif var_type == "P":
            if isinstance(value, list):
                if mode is None:
                    raise ValueError("P型の変数には mode を指定する必要があります")

                cart = CartesianPos(mode=mode, x=value[0], y=value[1], z=value[2],
                                    rx=value[3], ry=value[4], rz=value[5])
                self._register(name, cart, writable=writable)

        elif var_type == "IN":
            self._register(name, bool(value), writable=False)

        elif var_type == "OUT":
            self._register(name, bool(value), writable=writable)

        else:
            raise ValueError(f"{name} の型 {var_type} は未対応です")

    def _register(self, name: str, value: RegisteredValue, writable: bool = True) -> None:
        """
        内部登録処理。変数をストアに追加し、属性としても設定する。

        Args:
            name (str): 変数名。
            value (Any): 変数値。
            writable (bool): 書き込み可能かどうか。
        """
        self._store[name] = value
        self._writable_flags[name] = writable
        setattr(self, name, value)

    def is_writable(self, name: str) -> bool:
        """
        変数が書き込み可能かどうかを判定する。

        Args:
            name (Any): 変数オブジェクト。

        Returns:
            result: 書き込み可能なら True。
        """
        return self._writable_flags.get(name, False)

    def is_registered(self, name: str) -> bool:
        """指定された変数名が登録済みかどうかを判定する。

        Args:
            name (str): 判定対象の変数名。

        Returns:
            bool: 変数が登録されていれば True、未登録なら False。
        """
        return name in self._store

    def get_index(self, var_name: str) -> int:
        """
        変数名からインデックス番号を取得する。

        Args:
            var_name (str): 変数名（例: "B1" → 1）。

        Returns:
            int: インデックス番号。失敗時は -1。
        """
        if var_name.startswith(("IN", "OUT")):
            return int(var_name[3:]) if var_name[3:].isdigit() else -1

        return int(var_name[1:]) if var_name[1:].isdigit() else -1

    def get_value(self, name: str) -> RegisteredValue:
        """指定された変数名の値を取得する。

        Args:
            name (str): 取得対象の変数名。

        Returns:
            Any: 対応する値。存在しない場合は KeyError を送出。
        """
        if name not in self._store:
            raise KeyError(f"{name} は登録されていません")
        return self._store[name]

    def get_type(self, var_name: str) -> str:
        """
        変数名から型を取得する。

        Args:
            var_name (str): 変数名。

        Returns:
            str: 型文字（"B", "I", "P"）。
        """
        if var_name.startswith("IN"):
            return "IN"

        if var_name.startswith("OUT"):
            return "OUT"

        return var_name[0]

    def get_all(self) -> List[Tuple[str, RegisteredValue]]:
        """
        登録済みのすべての変数を取得する。

        Returns:
            Iterator[Tuple[str, Any]]: (変数名, 値) のペア。
        """
        return list(self._store.items())

    def write_value(self, name: str, value: Union[float, RegisteredValue]) -> None:
        """
        指定した変数に値を書き込む。

        Args:
            name (str): 変数名。
            value (Any): 書き込む値。

        Raises:
            KeyError: 未登録の変数名。
            PermissionError: 書き込み禁止の変数。
            TypeError: 型不一致。
            ValueError: 未対応の型。
        """
        if name not in self._store:
            raise KeyError(f"{name} は登録されていません")

        if not self._writable_flags.get(name, True):
            raise PermissionError(f"{name} は書き換え禁止です")

        var_type = self.get_type(name)

        if var_type == "P":
            pos_obj = self._store[name]
            if not isinstance(pos_obj, CartesianPos):
                raise TypeError(f"{name} は CartesianPos 型ではありません")

            if not isinstance(value, list):
                raise TypeError(f"{name} に書き込む値は 6 要素の float リストである必要があります")

            pos_obj.x, pos_obj.y, pos_obj.z = value[0], value[1], value[2]
            pos_obj.rx, pos_obj.ry, pos_obj.rz = value[3], value[4], value[5]

        elif var_type in {"B", "I"}:
            if not isinstance(value, int):
                raise TypeError(f"{name} の値は int 型である必要があります")
            self._store[name] = value
            setattr(self, name, value)

        elif var_type in "OUT":
            if value not in (0, 1):
                raise ValueError(f"{name} の値は 0 または 1 である必要があります")
            self._store[name] = value
            setattr(self, name, value)

        elif var_type in "IN":
            raise PermissionError(f"{name} は読み込み専用のIN型であり、書き込みできません")

        else:
            raise ValueError(f"{name} の型 {var_type} は未対応です")
