class YNXClientError(Exception):
    """YNXクライアントの共通例外。"""


class YNXTransportError(YNXClientError):
    """接続またはgRPC通信に失敗した場合の例外。"""

    def __init__(
        self,
        message: str,
        *,
        api_name: str,
        grpc_status_name: str | None,
        grpc_status_code: int | None,
        details: str | None,
    ) -> None:
        super().__init__(message)
        self.api_name = api_name
        self.grpc_status_name = grpc_status_name
        self.grpc_status_code = grpc_status_code
        self.details = details


class YNXValidationError(YNXClientError, ValueError):
    """API入力の型または値が仕様に適合しない場合の例外。"""
