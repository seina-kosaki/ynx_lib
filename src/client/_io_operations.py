from typing import cast

from .exceptions import YNXValidationError
from .services.io import (
    GetIOStatusResponse,
    IOStatusStream,
    IOWrite,
    SetIOStatusResponse,
)
from .ynx_client import YNXClient


class _IOOperations:
    """IOの取得・監視・書き込みをクライアントへ委譲します。"""

    def __init__(self, client: YNXClient) -> None:
        self._owner = client

    @staticmethod
    def _addresses(addresses: int | list[int]) -> list[int]:
        if type(addresses) is int:
            return [addresses]
        return cast(list[int], addresses)

    def read(
        self, addresses: int | list[int], timeout: float | None
    ) -> GetIOStatusResponse:
        client = self._owner
        return client._rpc(
            "IO取得", client.io_service.get_io_status,
            args=(self._addresses(addresses),), timeout=timeout, check_status=False,
        )

    def stream(
        self, addresses: int | list[int], rate: float | None, timeout: float | None
    ) -> IOStatusStream:
        client = self._owner
        if rate is None:
            rate = client._io_config.get("stream_rate_hz", 20)
            if type(rate) not in (int, float) or not rate <= 250:
                from .ynx_client import YNXError

                raise YNXError("io.stream_rate_hz は250Hz以下の数値で指定してください。YAMLを修正してください")
        return client.io_service.get_io_status_stream(
            self._addresses(addresses), rate, timeout=timeout,
        )

    def write(
        self,
        address_or_writes: int | list[tuple[int, int]],
        value: int | None,
        timeout: float | None,
    ) -> SetIOStatusResponse:
        if type(address_or_writes) is int:
            writes = [IOWrite(address_or_writes, cast(int, value))]
        elif isinstance(address_or_writes, list) and value is None:
            writes = []
            for item in address_or_writes:
                if not isinstance(item, tuple) or len(item) != 2:
                    raise YNXValidationError("書き込みは(address, value)のタプルで指定してください")
                writes.append(IOWrite(*item))
        else:
            raise YNXValidationError("IO書き込みはアドレスと値、またはタプルのリストで指定してください")
        client = self._owner
        return client._rpc(
            "IO書き込み", client.io_service.set_io_status,
            args=(writes,), timeout=timeout, check_status=False,
        )
