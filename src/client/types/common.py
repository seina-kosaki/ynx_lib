from collections.abc import Iterator
from dataclasses import dataclass, fields
from typing import Any


@dataclass(frozen=True)
class StatusCode:
    """コントローラーが返すstatus番号と名称。

    名称はRPCごとの定義に従う。通常の未知statusは
    UNKNOWN_STATUS_<番号>、ReceiveTargetの未知の受信状態は
    UNKNOWN_RECEIVED_TARGET_STATUS_<番号>となる。

    Attributes:
        code (int): 受信したステータス番号。

        name (str): 当該RPCで定義された名称、または未知値の名称。
    """

    code: int
    name: str


@dataclass(frozen=True)
class APIResponse:
    """statusとtimestampを含むAPI応答メタデータ。

    すべてのAPI応答型はこの基クラスを継承し、status と timestamp を必ず含む。
    分割代入では共通属性に続いて応答固有の属性を宣言順に返す。

    Attributes:
        status (StatusCode): 応答ステータスの番号と名称。

        timestamp (int | None): メーカー応答のtimestamp.time値。応答にない場合はNone。
    """

    status: StatusCode
    timestamp: int | None

    def __iter__(self) -> Iterator[Any]:
        return iter(tuple(getattr(self, field.name) for field in fields(self)))
