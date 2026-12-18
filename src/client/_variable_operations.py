from typing import Any

from .exceptions import YNXValidationError
from .services._stream_validation import validate_rate
from .services.variable import VariableStream
from .ynx_client import YNXClient


class _VariableOperations:
    """変数の単発取得・ストリーム・書き込みを委譲します。"""

    def __init__(self, client: YNXClient) -> None:
        self._owner = client

    def read(self, kind: str, no: int, timeout: float | None) -> Any:
        client = self._owner
        return client._rpc(
            "変数取得", getattr(client.variables_service, f"get_{kind}_variable"),
            args=(no,), timeout=timeout, check_status=False,
        )

    def stream(
        self, kind: str, no: int, rate: float | None, timeout: float | None
    ) -> VariableStream[Any]:
        client = self._owner
        if rate is None:
            rate = client._variable_config.get("stream_rate_hz", 20)
            try:
                validate_rate(rate)
            except YNXValidationError as exc:
                from .ynx_client import YNXError

                raise YNXError("variable.stream_rate_hz が不正です。YAMLを修正してください") from exc
        return getattr(client.variables_service, f"get_{kind}_variable_stream")(
            no, rate, timeout=timeout,
        )

    def write(
        self, kind: str, no: int, value: float | str, timeout: float | None
    ) -> Any:
        client = self._owner
        return client._rpc(
            "変数書き込み", getattr(client.variables_service, f"set_{kind}_variable"),
            args=(no, value), timeout=timeout, check_status=False,
        )
