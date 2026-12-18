from .services.alarm_control import ClearAlarmErrorResponse, GetAlarmErrorResponse
from .ynx_client import YNXClient


class _AlarmOperations:
    """アラーム・エラー操作をクライアントへ委譲します。"""

    def __init__(self, client: YNXClient) -> None:
        self._owner = client

    def read(self, timeout: float | None) -> GetAlarmErrorResponse:
        client = self._owner
        return client._rpc(
            "アラーム・エラー取得", client.alarms_service.get_alarm_error,
            timeout=timeout, check_status=False,
        )

    def clear(self, timeout: float | None) -> ClearAlarmErrorResponse:
        client = self._owner
        return client._rpc(
            "アラーム・エラー消去", client.alarms_service.clear_alarm_error,
            timeout=timeout, check_status=False,
        )
