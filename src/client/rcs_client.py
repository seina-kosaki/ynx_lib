"""YNXコントローラーへの接続とサービスAPIを提供する。"""

import grpc

from .exceptions import YNXTransportError
from .services.alarm_control import AlarmControlAPI
from .services.increment_move import IncrementMoveAPI
from .services.io import IOServiceAPI
from .services.job_control import JobControlAPI
from .services.mode_get import ModeGetAPI
from .services.motion_control import MotionControlAPI
from .services.realtime_monitor import RealtimeMonitorAPI
from .services.servo_power_control import ServoPowerControlAPI
from .services.system_info import SystemInfoAPI
from .services.target_control import TargetControlAPI
from .services.variable import VariableAPI


class RCSClient:
    """YNXコントローラーの接続とサービスAPIを管理する。"""

    def __init__(self) -> None:
        try:
            self.channel: grpc.Channel = grpc.insecure_channel(
                "192.168.1.253:50300",
                options=[
                    ("grpc.max_send_message_length", -1),
                    ("grpc.max_receive_message_length", -1),
                ],
            )
        except grpc.RpcError as exc:
            raise self._connection_error(exc) from exc

        initialized = False
        try:
            grpc.channel_ready_future(self.channel).result(timeout=5)
            self.alarms: AlarmControlAPI = AlarmControlAPI(self.channel)
            self.io: IOServiceAPI = IOServiceAPI(self.channel)
            self.jobs: JobControlAPI = JobControlAPI(self.channel)
            self.mode: ModeGetAPI = ModeGetAPI(self.channel)
            self.monitor: RealtimeMonitorAPI = RealtimeMonitorAPI(self.channel)
            self.motion: MotionControlAPI = MotionControlAPI(self.channel)
            self.servo: ServoPowerControlAPI = ServoPowerControlAPI(self.channel)
            self.increment: IncrementMoveAPI = IncrementMoveAPI(self.channel)
            self.target: TargetControlAPI = TargetControlAPI(self.channel)
            self.variables: VariableAPI = VariableAPI(self.channel)
            self.system: SystemInfoAPI = SystemInfoAPI(self.channel)
            initialized = True
        except (grpc.FutureTimeoutError, grpc.RpcError) as exc:
            raise self._connection_error(exc) from exc
        finally:
            if not initialized:
                self.channel.close()

    @staticmethod
    def _connection_error(exc):
        status = exc.code() if isinstance(exc, grpc.RpcError) else None
        details = exc.details() if isinstance(exc, grpc.RpcError) else None
        message = "コントローラーへのgRPC接続に失敗しました。"
        if isinstance(exc, grpc.FutureTimeoutError):
            message = "コントローラーへのgRPC接続がタイムアウトしました（5秒）。"
        return YNXTransportError(
            message,
            api_name="RCSClient",
            grpc_status_name=status.name if status is not None else None,
            grpc_status_code=status.value[0] if status is not None else None,
            details=details,
        )

    def close(self) -> None:
        """接続チャネルを閉じる。"""
        self.channel.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
