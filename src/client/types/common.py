from dataclasses import dataclass


@dataclass(frozen=True)
class StatusCode:
    """コントローラーが返すstatus番号と名称。

    Attributes:
        code: ステータスコード（1=成功など）。
        name: ステータス名（例: 'OK', 'ERROR'）。未知の値の場合は 'UNKNOWN_STATUS_<番号>'。
    """

    code: int
    name: str


@dataclass(frozen=True)
class APIResponse:
    """statusとtimestampを含むAPI応答メタデータ。

    すべてのAPI応答型はこの基クラスを継承し、status と timestamp を必ず含む。
    分割代入に対応する場合は、子クラスで __iter__ メソッドを実装する。

    Attributes:
        status: 応答ステータス。
        timestamp: 応答時刻（UNIX時刻またはコントローラー内部時刻、ミリ秒単位）。
                  Noneの場合はレスポンスがtimestampフィールドを含まない。
    """

    status: StatusCode
    timestamp: int | None
