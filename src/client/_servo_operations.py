import time

from .services.servo_power_control import PowerOffServosResponse, PowerOnServosResponse
from .ynx_client import YNXClient, YNXError, _is_remote, logger


class _ServoOperations:
    """サーボ電源操作とREMOTE確認を担当します。"""

    def __init__(self, client: YNXClient) -> None:
        self._owner = client

    def _wait_remote(self) -> None:
        client = self._owner
        response = client._rpc("モード取得", client.mode_service.get_mode)
        if _is_remote(response):
            return
        if client._wait is None:
            raise YNXError(
                "REMOTEモードではありません",
                status=response.status,
                timestamp=response.timestamp,
            )
        deadline = time.monotonic() + client._wait
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise YNXError(
                    "REMOTEモードの待機時間を超過しました",
                    status=response.status,
                    timestamp=response.timestamp,
                )
            logger.info("REMOTEモードに変更してください")
            time.sleep(min(client._interval, remaining))
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise YNXError(
                    "REMOTEモードの待機時間を超過しました",
                    status=response.status,
                    timestamp=response.timestamp,
                )
            response = client._rpc(
                "モード取得",
                client.mode_service.get_mode,
                timeout=min(client._timeout, remaining),
            )
            if time.monotonic() > deadline:
                raise YNXError(
                    "REMOTEモードの待機時間を超過しました",
                    status=response.status,
                    timestamp=response.timestamp,
                )
            if _is_remote(response):
                return

    def servo_on(self) -> PowerOnServosResponse:
        client = self._owner
        self._wait_remote()
        response = client._rpc(
            "アラーム・エラー取得", client.alarms_service.get_alarm_error
        )
        if not isinstance(response.errors, list) or not isinstance(
            response.alarms, list
        ):
            raise YNXError(
                "アラーム・エラーの応答はリストではありません",
                status=response.status,
                timestamp=response.timestamp,
            )
        if response.errors or response.alarms:
            raise YNXError(
                "アラームまたはエラーが発生しています",
                status=response.status,
                timestamp=response.timestamp,
            )
        for address, expected in client._conditions.items():
            response = client._rpc(
                "IO取得", client.io_service.get_io_status, args=([address],)
            )
            if (
                not isinstance(response.values, list)
                or len(response.values) != 1
                or type(response.values[0]) is not int
            ):
                raise YNXError(
                    f"IOアドレス {address} の応答は整数1件ではありません",
                    status=response.status,
                    timestamp=response.timestamp,
                )
            if response.values[0] != expected:
                raise YNXError(
                    f"IOアドレス {address}: 期待値 {expected}、実際の値 {response.values[0]}",
                    status=response.status,
                    timestamp=response.timestamp,
                )
        response = client._rpc(
            "サーボON", client.servo_service.power_on_servos, unknown_state=True
        )
        return PowerOnServosResponse(response.status, response.timestamp)

    def servo_off(self) -> PowerOffServosResponse:
        client = self._owner
        response = client._rpc(
            "サーボOFF", client.servo_service.power_off_servos, unknown_state=True,
            check_status=False,
        )
        return PowerOffServosResponse(response.status, response.timestamp)
