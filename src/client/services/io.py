import os
import sys
from dataclasses import dataclass
from typing import Any, Iterator

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import io_api_pb2, io_api_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ..types.common import APIResponse, StatusCode, Timestamp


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
_UINT32_MAX = 4294967295


@dataclass(frozen=True)
class IOWrite:
    """IOServiceの書き込み要求。

    addressは書き込み可能なI/Oアドレス、valueはuint32の範囲の値。
    不正な値は生成時にYNXValidationErrorとなる。
    """

    address: int
    value: int

    def __post_init__(self) -> None:
        _validate_address(self.address, _WRITE_ADDRESS_RANGES, "書き込み")
        if type(self.value) is not int:
            raise YNXValidationError("IOWrite.value はint型で指定してください")
        if not 0 <= self.value <= _UINT32_MAX:
            raise YNXValidationError(
                "IOWrite.value は0〜4294967295の範囲で指定してください"
            )


@dataclass(frozen=True)
class GetIOStatusResponse(APIResponse):
    """IO状態取得応答。"""

    values: list[int]


@dataclass(frozen=True)
class GetIOStatusStreamResponse(APIResponse):
    """IO状態ストリームの1回分の応答。"""

    values: list[int]


@dataclass(frozen=True)
class SetIOStatusResponse(APIResponse):
    """IO書き込み応答。set_numは成功した要求の数。"""

    set_num: int


def _validate_address(address: Any, ranges: tuple[tuple[int, int], ...], label: str) -> None:
    if type(address) is not int:
        raise YNXValidationError(f"{label}アドレスはint型で指定してください")
    if not any(start <= address <= end for start, end in ranges):
        raise YNXValidationError(f"{label}アドレス {address} は許可範囲外です")


def _validate_addresses(
    addresses: Any, max_count: int
) -> None:
    if not isinstance(addresses, list):
        raise YNXValidationError("addresses はlist[int]型で指定してください")
    if len(addresses) > max_count:
        raise YNXValidationError(
            f"addresses は{max_count}件以下で指定してください"
        )
    for address in addresses:
        _validate_address(address, _READ_ADDRESS_RANGES, "取得")


def _validate_timeout(timeout: Any) -> None:
    if timeout is not None and (
        isinstance(timeout, bool) or not isinstance(timeout, (int, float))
    ):
        raise YNXValidationError("timeout は数値またはNoneで指定してください")


def _io_status(status: int, enum_type: Any) -> StatusCode:
    try:
        name = enum_type.Name(status)
    except ValueError:
        name = f"UNKNOWN_STATUS_{status}"
    return StatusCode(code=status, name=name)


def _io_timestamp(response: Any) -> Timestamp | None:
    if not response.HasField("timestamp"):
        return None
    return Timestamp(time=response.timestamp.time)


def _transport_error(method_name: str, exc: grpc.RpcError) -> YNXTransportError:
    status = exc.code()
    status_name = status.name if status is not None else None
    status_code = status.value[0] if status is not None else None
    details = exc.details()
    status_description = (
        f"{status_name} ({status_code})" if status_name is not None else "不明"
    )
    message = (
        f"IOService.{method_name} のgRPC通信に失敗しました"
        f"（{status_description}）。"
    )
    if details:
        message += f" 詳細: {details}"
    return YNXTransportError(
        message,
        api_name=f"IOService.{method_name}",
        grpc_status_name=status_name,
        grpc_status_code=status_code,
        details=details,
    )


def _call_io_rpc(method_name: str, rpc: Any, request: Any, timeout: float | None) -> Any:
    try:
        return rpc(request, timeout=timeout)
    except grpc.RpcError as exc:
        raise _transport_error(method_name, exc) from exc


class IOStatusStream(Iterator[GetIOStatusStreamResponse]):
    """
    反復とcancel()に対応する公開IO状態ストリーム。
    with コンテキストマネージャーにも対応。
    """

    def __init__(self, stream: Any):
        self._stream = stream
        self._cancelled = False

    def __iter__(self) -> "IOStatusStream":
        return self

    def __next__(self) -> GetIOStatusStreamResponse:
        if self._cancelled:
            raise StopIteration
        try:
            response = next(self._stream)
        except grpc.RpcError as exc:
            raise _transport_error("GetIOStatusStream", exc) from exc
        return GetIOStatusStreamResponse(
            values=[item.value for item in response.io_response],
            status=_io_status(
                response.status,
                io_api_pb2.GetIOStatusStreamResponse.Status,
            ),
            timestamp=_io_timestamp(response),
        )

    def cancel(self) -> None:
        """ストリームをキャンセルする。"""
        self._cancelled = True
        if hasattr(self._stream, "cancel"):
            self._stream.cancel()

    def __enter__(self) -> "IOStatusStream":
        """コンテキストマネージャー開始。"""
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """コンテキストマネージャー終了。ストリームをキャンセル。"""
        self.cancel()


class IOServiceAPI:
    """ロボットコントローラーのIO状態を取得・設定するAPI。"""

    def __init__(self, channel: grpc.Channel):
        self.stub = io_api_pb2_grpc.IOServiceStub(channel)

    def get_io_status(
        self, addresses: list[int], timeout: float | None = None
    ) -> GetIOStatusResponse:
        """指定アドレスのIO状態を取得する。アドレスは最大256件。"""
        _validate_addresses(addresses, 256)
        _validate_timeout(timeout)
        request = io_api_pb2.GetIOStatusRequest(addresses=addresses)
        response = _call_io_rpc(
            "GetIOStatus", self.stub.GetIOStatus, request, timeout
        )
        return GetIOStatusResponse(
            values=[item.value for item in response.io_response],
            status=_io_status(
                response.status,
                io_api_pb2.GetIOStatusResponse.Status,
            ),
            timestamp=_io_timestamp(response),
        )

    def get_io_status_stream(
        self, addresses: list[int], rate: int | float, timeout: float | None = None
    ) -> IOStatusStream:
        """IO状態のストリームを取得する。

        アドレスは最大253件。指定レートの単位はHzで最大250Hz。
        実際の応答サイクルはコントローラーの制御周期に応じて変動する。
        短いパルスはIO監視のタイミングによって取りこぼす可能性があります。
        """
        _validate_addresses(addresses, 253)
        if type(rate) not in (int, float):
            raise YNXValidationError("rate はint型またはfloat型で指定してください")
        if not rate <= 250:
            raise YNXValidationError("rate は250Hz以下で指定してください")
        _validate_timeout(timeout)
        request = io_api_pb2.GetIOStatusStreamRequest(
            addresses=addresses,
            rate=rate,
        )
        stream = _call_io_rpc(
            "GetIOStatusStream", self.stub.GetIOStatusStream, request, timeout
        )
        return IOStatusStream(stream)

    def set_io_status(
        self, writes: list[IOWrite], timeout: float | None = None
    ) -> SetIOStatusResponse:
        """IO状態を書き込む。部分適用やロールバックは保証されません。"""
        if not isinstance(writes, list):
            raise YNXValidationError("writes はlist[IOWrite]型で指定してください")
        for write in writes:
            if not isinstance(write, IOWrite):
                raise YNXValidationError("writes の各要素はIOWrite型で指定してください")
            _validate_address(write.address, _WRITE_ADDRESS_RANGES, "書き込み")
            if type(write.value) is not int or not 0 <= write.value <= _UINT32_MAX:
                raise YNXValidationError(
                    "IOWrite.value は0〜4294967295のint型で指定してください"
                )
        _validate_timeout(timeout)
        request = io_api_pb2.SetIOStatusRequest(
            io_request=[
                io_api_pb2.IORequest(address=write.address, value=write.value)
                for write in writes
            ]
        )
        response = _call_io_rpc(
            "SetIOStatus", self.stub.SetIOStatus, request, timeout
        )
        return SetIOStatusResponse(
            set_num=response.set_num,
            status=_io_status(
                response.status,
                io_api_pb2.SetIOStatusResponse.Status,
            ),
            timestamp=_io_timestamp(response),
        )
