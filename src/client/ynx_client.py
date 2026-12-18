import logging
import math
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any, cast

from .exceptions import YNXTransportError, YNXValidationError
from .rcs_client import RCSClient
from .services._stream_validation import validate_rate
from .services.alarm_control import ClearAlarmErrorResponse, GetAlarmErrorResponse
from .services.increment_move import (
    IncrementMoveAPI,
    SetIncrementMoveResponse,
    StartIncrementMoveResponse,
    StopIncrementMoveResponse,
)
from .services.io import (
    _READ_ADDRESS_RANGES,
    _UINT32_MAX,
    GetIOStatusResponse,
    IOStatusStream,
    SetIOStatusResponse,
    _validate_address,
)
from .services.job_control import JobStartResponse, WaitForJobEndResponse
from .services.realtime_monitor import (
    GetAxesPosResponse,
    GetAxesPosStreamResponse,
    GetCartesianPosResponse,
    GetCartesianPosStreamResponse,
    GetFeedbackAxesPosResponse,
    GetFeedbackAxesPosStreamResponse,
    GetFeedbackCartesianPosResponse,
    GetFeedbackCartesianPosStreamResponse,
    GetFeedbackPulseResponse,
    GetFeedbackPulseStreamResponse,
    GetFeedbackTorqueResponse,
    GetFeedbackTorqueStreamResponse,
    GetPulseResponse,
    GetPulseStreamResponse,
    RealtimeMonitorStream,
    _validate_pos_type,
    _validate_unit_type,
)
from .services.servo_power_control import PowerOffServosResponse, PowerOnServosResponse
from .services.variable import (
    GetByteVariableResponse,
    GetByteVariableStreamResponse,
    GetDoubleVariableResponse,
    GetDoubleVariableStreamResponse,
    GetIntegerVariableResponse,
    GetIntegerVariableStreamResponse,
    GetRealVariableResponse,
    GetRealVariableStreamResponse,
    GetRobotPosVariableResponse,
    GetRobotPosVariableStreamResponse,
    GetStringVariableResponse,
    GetStringVariableStreamResponse,
    SetByteVariableResponse,
    SetDoubleVariableResponse,
    SetIntegerVariableResponse,
    SetRealVariableResponse,
    SetRobotPosVariableResponse,
    SetStringVariableResponse,
    VariableStream,
    _int32,
)
from .types.common import StatusCode
from .types.position import PositionType, TorqueUnit

logger: logging.Logger = logging.getLogger(__name__)


class YNXError(Exception):
    """YNXClientの操作または設定に関するエラーです。

    Attributes:
        status (StatusCode | None): エラー応答に含まれるコントローラーのステータス。

        timestamp (int | None): エラー応答に含まれる時刻。未設定または応答なしの場合はNone。
    """

    def __init__(
        self,
        message: str,
        *,
        status: StatusCode | None = None,
        timestamp: int | None = None,
    ) -> None:
        """エラー内容と、取得済みであればコントローラー応答を保持します。

        Args:
            message (str): 利用者に提示するエラー内容。

            status (StatusCode | None): 関連する応答ステータス。省略時はNoneです。

            timestamp (int | None): 関連する応答時刻。省略時はNoneです。
        """
        super().__init__(message)
        self.status: StatusCode | None = status
        self.timestamp: int | None = timestamp


def _positive_number(value: object, name: str) -> int | float:
    try:
        numeric_value = cast(int | float, value)
        valid = (
            type(value) in (int, float)
            and math.isfinite(numeric_value)
            and numeric_value > 0
        )
    except OverflowError:
        valid = False
    if not valid:
        raise YNXError(
            f"{name} は有限の正の秒数で指定してください。設定値を正の数値に修正してください"
        )
    return cast(int | float, value)


def _load_config(path: str | Path) -> tuple[Any, ...]:
    try:
        import yaml
    except ImportError as exc:
        raise YNXError(
            "YAML設定を読み込めません。PyYAMLをインストールしてください"
        ) from exc

    class UniqueKeyLoader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            self.flatten_mapping(node)
            keys = set()
            for key_node, _ in node.value:
                key = self.construct_object(key_node, deep=deep)
                try:
                    if key in keys:
                        raise YNXError(
                            "YAML設定に重複したキーがあります。各キーを1回だけ指定するよう修正してください"
                        )
                    keys.add(key)
                except TypeError as exc:
                    raise YNXError(
                        "YAML設定のキーが不正です。マップのキーを修正してください"
                    ) from exc
            return super().construct_mapping(node, deep=deep)

    try:
        with Path(path).open(encoding="utf-8") as file:
            config = yaml.load(file, Loader=UniqueKeyLoader)
    except (OSError, UnicodeError, yaml.YAMLError, TypeError, ValueError) as exc:
        raise YNXError(
            "YAML設定ファイルを読み込めません。ファイルの存在、読み取り権限、YAML構文を確認して修正してください"
        ) from exc
    if not isinstance(config, dict):
        raise YNXError(
            "設定はYAMLマップで指定してください。設定ファイルをマップ形式に修正してください"
        )
    timeout = _positive_number(config.get("rpc_timeout_seconds"), "rpc_timeout_seconds")
    servo = config.get("servo")
    if not isinstance(servo, dict):
        raise YNXError(
            "servo はYAMLマップで指定してください。servo項目をマップ形式に修正してください"
        )
    interval = _positive_number(
        servo.get("remote_poll_interval_seconds"), "servo.remote_poll_interval_seconds"
    )
    wait = servo.get("remote_wait_timeout_seconds")
    if "remote_wait_timeout_seconds" in servo:
        wait = _positive_number(wait, "servo.remote_wait_timeout_seconds")
    conditions = servo.get("io_conditions", {})
    if not isinstance(conditions, dict):
        raise YNXError(
            "servo.io_conditions はアドレスと値のマップで指定してください。マップ形式に修正してください"
        )
    for address, expected in conditions.items():
        try:
            _validate_address(address, _READ_ADDRESS_RANGES, "取得")
        except ValueError as exc:
            raise YNXError(
                "servo.io_conditions のアドレスが不正です。IO API契約の取得可能な整数アドレスに修正してください"
            ) from exc
        if type(expected) is not int or not 0 <= expected <= _UINT32_MAX:
            raise YNXError(
                "servo.io_conditions の値は0〜4294967295の整数で指定してください。この範囲の整数に修正してください"
            )
    sections = {}
    for name in ("robot", "robot_pos_variable", "increment_move_set", "monitor", "job", "io", "variable"):
        section = config.get(name, {})
        if not isinstance(section, dict):
            raise YNXError(f"{name} はYAMLマップで指定してください")
        sections[name] = section
    job_task_no = sections["job"].get("task_no", 0)
    if type(job_task_no) is not int:
        raise YNXError("job.task_no は整数で指定してください。YAMLを修正してください")
    job_line_no = sections["job"].get("line_no", 0)
    if type(job_line_no) is not int:
        raise YNXError("job.line_no は整数で指定してください。YAMLを修正してください")
    job_wait_time = sections["job"].get("wait_time", -1)
    if type(job_wait_time) is not int or not -1 <= job_wait_time <= 32767:
        raise YNXError(
            "job.wait_time は-1または0〜32767の整数で指定してください。YAMLを修正してください"
        )
    robot: dict[str, Any] = {}
    for name in ("robot", "robot_pos_variable", "increment_move_set"):
        for key in ("group_no", "tool_no", "frame_aux_no", "use_redundant_axis", "aux", "pos_config"):
            if key not in sections[name]:
                continue
            value = sections[name][key]
            if key in ("frame_aux_no", "aux") and value is None:
                continue
            if key == "pos_config":
                if not isinstance(value, dict):
                    raise YNXError(f"{name}.pos_config はYAMLマップで指定してください")
                target = robot.setdefault(key, {})
                for item, item_value in value.items():
                    if item in target and (type(target[item]) is not type(item_value) or target[item] != item_value):
                        raise YNXError(f"robot.pos_config.{item} の設定が競合しています")
                    target[item] = item_value
            else:
                same_numeric_aux = (
                    key == "aux" and (
                        type(robot.get(key)) is int or type(robot.get(key)) is float
                    )
                    and type(value) in (int, float) and robot[key] == value
                )
                if key in robot and not same_numeric_aux and (type(robot[key]) is not type(value) or robot[key] != value):
                    raise YNXError(f"robot.{key} の設定が競合しています")
                robot[key] = value
    return (timeout, interval, wait, conditions, robot, sections["increment_move_set"],
            sections["monitor"], job_task_no, sections["io"], sections["variable"],
            job_line_no, job_wait_time)


def _check(response: Any, operation: str) -> Any:
    if response.status.code != 1:
        raise YNXError(
            f"{operation} が失敗しました: {response.status.name}",
            status=response.status,
            timestamp=response.timestamp,
        )
    return response


def _is_remote(response: Any) -> bool:
    if type(response.remote) is not int:
        raise YNXError(
            "REMOTE状態の応答は整数ではありません",
            status=response.status,
            timestamp=response.timestamp,
        )
    return response.remote == 1


class YNXClient:
    """YAML設定とコントローラー接続を共有する中レイヤクライアントです。

    Args:
        config_path (str | Path): RPC timeoutなどを含むYAML設定ファイルのパス。

    """

    def __init__(self, config_path: str | Path) -> None:
        """設定を読み込み、コントローラーへ接続します。

        Args:
            config_path (str | Path): クライアント設定を記載したYAMLファイルのパス。

        """
        self._initialize(_load_config(config_path))

    @classmethod
    def _from_config(cls, config: tuple[Any, ...]) -> "YNXClient":
        client = cls.__new__(cls)
        client._initialize(config)
        return client

    def _initialize(self, config: tuple[Any, ...]) -> None:
        (
            self._timeout,
            self._interval,
            self._wait,
            self._conditions,
            self._robot_pos_config,
        ) = config[:5]
        self._increment_move_config = config[5] if len(config) > 5 else None
        self._monitor_config = config[6] if len(config) > 6 else {}
        self._job_task_no = config[7] if len(config) > 7 else 0
        self._io_config = config[8] if len(config) > 8 else {}
        self._variable_config = config[9] if len(config) > 9 else {}
        self._job_line_no = config[10] if len(config) > 10 else 0
        self._job_wait_time = config[11] if len(config) > 11 else -1
        self._increment_move_task_no = None
        try:
            self._client = RCSClient()
        except YNXTransportError as exc:
            raise YNXError("コントローラーへの接続に失敗しました") from exc
        self._closed = False
        self.alarms_service = self._client.alarms
        self.io_service = self._client.io
        self.jobs_service = self._client.jobs
        self.mode_service = self._client.mode
        self.monitor_service = self._client.monitor
        self.motion_service = self._client.motion
        self.servo_service = self._client.servo
        self.increment_service: IncrementMoveAPI = self._client.increment
        self.target_service = self._client.target
        self.variables_service = self._client.variables
        self.system_service = self._client.system
        self._servo_operations = _ServoOperations(self)
        self._job_operations = _JobOperations(self)
        self._robot_pos_operations = _RobotPosOperations(self)
        self._increment_move_operations = _IncrementMoveOperations(self)
        self._alarm_operations = _AlarmOperations(self)
        self._io_operations = _IOOperations(self)
        self._variable_operations = _VariableOperations(self)

    def close(self) -> None:
        """共有しているコントローラー接続を終了します。"""
        if not self._closed:
            self._closed = True
            self._client.close()

    def _rpc(
        self,
        operation: str,
        call: Callable[..., Any],
        *,
        timeout: float | None = None,
        unknown_state: bool | str = False,
        args: tuple[object, ...] = (),
        strict_status: bool = False,
        check_status: bool = True,
    ) -> Any:
        try:
            response = call(
                *args, timeout=self._timeout if timeout is None else timeout
            )
        except YNXTransportError as exc:
            message = f"{operation} の通信に失敗しました"
            if unknown_state:
                state = "サーボ状態" if unknown_state is True else unknown_state
                message += f"。{state}は不明の可能性があります"
            raise YNXError(message) from exc
        if strict_status and (
            type(response.status.code) is not int or response.status.code != 1
        ):
            raise YNXError(
                f"{operation} が失敗しました: {response.status.name}",
                status=response.status,
                timestamp=response.timestamp,
            )
        return _check(response, operation) if check_status else response

    def servo_on(self) -> PowerOnServosResponse:
        """安全条件を確認してサーボ電源をONにします。

        Returns:
            PowerOnServosResponse: サーボ電源投入結果です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

        """
        return self._servo_operations.servo_on()

    def servo_off(self) -> PowerOffServosResponse:
        """サーボ電源をOFFにします。

        Returns:
            PowerOffServosResponse: サーボ電源遮断結果です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

        """
        return self._servo_operations.servo_off()

    def start_job(
        self, job_name: str, line_no: int | None = None
    ) -> JobStartResponse:
        """指定したジョブを開始します。

        Args:
            job_name (str): 開始するジョブ名。

            line_no (int | None): 開始行番号。Noneの場合はYAML設定値を使用します。

        Returns:
            JobStartResponse: ジョブ開始結果です。

                status (StatusCode): コントローラーが返した開始ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

        """
        return self._job_operations.start_job(job_name, line_no)

    def wait_job_end(
        self, task_no: int | None = None, wait_time: int | None = None,
        timeout: float | None = None
    ) -> WaitForJobEndResponse:
        """指定タスクのジョブ終了を待機します。

        Args:
            task_no (int | None): タスク番号。Noneの場合はYAML設定値を使用します。

            wait_time (int | None): コントローラーの待機時間。Noneの場合はYAML設定値を使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            WaitForJobEndResponse: ジョブ終了待機結果です。

                status (StatusCode): コントローラーが返した待機ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

        """
        return self._job_operations.wait_job_end(task_no, wait_time, timeout)

    def read_p_value(
        self, no: int, timeout: float | None = None
    ) -> GetRobotPosVariableResponse:
        """指定番号のロボット位置変数を取得する。

        Args:
            no (int): 対象の変数番号。int32の範囲で指定する。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は
                YNXClientのYAML設定のrpc_timeout_secondsを使用する。

        Returns:
            GetRobotPosVariableResponse: 低レイヤの取得応答。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                position (list[int] | list[float] | None): パルスまたは直交位置。
                    位置oneofが未選択の場合はNone。

                info (RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo):
                    座標種別、ツール番号、補助座標フレーム番号を保持する付加情報。
                    直交位置ではauxとpos_configも保持する。
        """
        return self._rpc(
            "ロボット位置変数取得",
            self.variables_service.get_robot_pos_variable,
            args=(no,),
            timeout=timeout,
            check_status=False,
        )

    def read_alarm_error(self, timeout: float | None = None) -> GetAlarmErrorResponse:
        """アラームとエラーの一覧を取得します。

        Args:
            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            GetAlarmErrorResponse: 取得結果です。

                status (StatusCode): 取得結果のステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

                errors (list[ErrorItem]): エラー情報の一覧。内容は各ErrorItemに格納されます。

                alarms (list[AlarmItem]): アラーム情報の一覧。内容は各AlarmItemに格納されます。

        """
        return self._alarm_operations.read(timeout)

    def clear_alarm_error(self, timeout: float | None = None) -> ClearAlarmErrorResponse:
        """アラームとエラーのクリアを要求します。

        Args:
            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            ClearAlarmErrorResponse: クリア結果です。

                status (StatusCode): コントローラーが返したクリアステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

        """
        return self._alarm_operations.clear(timeout)

    def read_io_value(self, addresses: int | list[int], timeout: float | None = None) -> GetIOStatusResponse:
        """指定したIOアドレスの値を取得します。

        Args:
            addresses (int | list[int]): 取得するIOアドレスまたはアドレス一覧。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            GetIOStatusResponse: 取得結果です。

                status (StatusCode): コントローラーが返した取得ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

                values (list[int]): 応答に含まれるIO値。アドレスとの対応順は保証されません。

        """
        return self._io_operations.read(addresses, timeout)

    def read_io_value_stream(self, addresses: int | list[int], rate: float | None = None, timeout: float | None = None) -> IOStatusStream:
        """指定したIOアドレスの値をストリーム取得します。

        Args:
            addresses (int | list[int]): 取得するIOアドレスまたはアドレス一覧。

            rate (float | None): 取得レートHz。Noneの場合はYAML設定値、未設定時は20Hzを使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            IOStatusStream: IO取得応答のストリームです。各要素はGetIOStatusStreamResponseです。

                status (StatusCode): 各取得応答のステータス。

                timestamp (int | None): 各応答の時刻。応答にない場合はNone。

                values (list[int]): 各応答に含まれるIO値。アドレスとの対応順は保証されません。

        """
        return self._io_operations.stream(addresses, rate, timeout)

    def write_io_value(self, address_or_writes: int | list[tuple[int, int]], value: int | None = None, timeout: float | None = None) -> SetIOStatusResponse:
        """1件または複数件のIO値を書き込みます。

        Args:
            address_or_writes (int | list[tuple[int, int]]): 単一アドレス、またはアドレスと値のタプル一覧。

            value (int | None): 単一アドレス用の書き込み値。複数件指定時はNoneにします。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            SetIOStatusResponse: IO書き込み結果です。

                status (StatusCode): コントローラーが返した書き込みステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

                set_num (int): 書き込みに成功した要求数。

        """
        return self._io_operations.write(address_or_writes, value, timeout)

    def read_b_value(self, no: int, timeout: float | None = None) -> GetByteVariableResponse:
        """指定番号のBYTE変数を取得します。

        Args:
            no (int): 取得する変数番号。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            GetByteVariableResponse: BYTE取得結果です。

                status (StatusCode): コントローラーが返した取得ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

                value (int): 取得したBYTE値。

        """
        return self._variable_operations.read("byte", no, timeout)

    def read_i_value(self, no: int, timeout: float | None = None) -> GetIntegerVariableResponse:
        """指定番号のINTEGER変数を取得します。

        Args:
            no (int): 取得する変数番号。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            GetIntegerVariableResponse: INTEGER取得結果です。

                status (StatusCode): コントローラーが返した取得ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

                value (int): 取得したINTEGER値。

        """
        return self._variable_operations.read("integer", no, timeout)

    def read_d_value(self, no: int, timeout: float | None = None) -> GetDoubleVariableResponse:
        """指定番号のDOUBLE変数を取得します。

        Args:
            no (int): 取得する変数番号。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            GetDoubleVariableResponse: DOUBLE取得結果です。

                status (StatusCode): コントローラーが返した取得ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

                value (int): 取得したDOUBLE値。

        """
        return self._variable_operations.read("double", no, timeout)

    def read_r_value(self, no: int, timeout: float | None = None) -> GetRealVariableResponse:
        """指定番号のREAL変数を取得します。

        Args:
            no (int): 取得する変数番号。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            GetRealVariableResponse: REAL取得結果です。

                status (StatusCode): コントローラーが返した取得ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

                value (float): 取得したREAL値。

        """
        return self._variable_operations.read("real", no, timeout)

    def read_s_value(self, no: int, timeout: float | None = None) -> GetStringVariableResponse:
        """指定番号のSTRING変数を取得します。

        Args:
            no (int): 取得する変数番号。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            GetStringVariableResponse: STRING取得結果です。

                status (StatusCode): コントローラーが返した取得ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

                value (str): 取得したSTRING値。

        """
        return self._variable_operations.read("string", no, timeout)

    def read_b_value_stream(self, no: int, rate: float | None = None, timeout: float | None = None) -> VariableStream[GetByteVariableStreamResponse]:
        """指定番号のBYTE変数をストリーム取得します。

        Args:
            no (int): 取得する変数番号。

            rate (float | None): 取得レートHz。Noneの場合はYAML設定値、未設定時は20Hzを使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            VariableStream[GetByteVariableStreamResponse]: BYTE取得応答のストリームです。

                status (StatusCode): 各取得応答のステータス。

                timestamp (int | None): 各応答の時刻。応答にない場合はNone。

                value (int): 各応答で取得したBYTE値。

        """
        return self._variable_operations.stream("byte", no, rate, timeout)

    def read_i_value_stream(self, no: int, rate: float | None = None, timeout: float | None = None) -> VariableStream[GetIntegerVariableStreamResponse]:
        """指定番号のINTEGER変数をストリーム取得します。

        Args:
            no (int): 取得する変数番号。

            rate (float | None): 取得レートHz。Noneの場合はYAML設定値、未設定時は20Hzを使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            VariableStream[GetIntegerVariableStreamResponse]: INTEGER取得応答のストリームです。

                status (StatusCode): 各取得応答のステータス。

                timestamp (int | None): 各応答の時刻。応答にない場合はNone。

                value (int): 各応答で取得したINTEGER値。

        """
        return self._variable_operations.stream("integer", no, rate, timeout)

    def read_d_value_stream(self, no: int, rate: float | None = None, timeout: float | None = None) -> VariableStream[GetDoubleVariableStreamResponse]:
        """指定番号のDOUBLE変数をストリーム取得します。

        Args:
            no (int): 取得する変数番号。

            rate (float | None): 取得レートHz。Noneの場合はYAML設定値、未設定時は20Hzを使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            VariableStream[GetDoubleVariableStreamResponse]: DOUBLE取得応答のストリームです。

                status (StatusCode): 各取得応答のステータス。

                timestamp (int | None): 各応答の時刻。応答にない場合はNone。

                value (int): 各応答で取得したDOUBLE値。

        """
        return self._variable_operations.stream("double", no, rate, timeout)

    def read_r_value_stream(self, no: int, rate: float | None = None, timeout: float | None = None) -> VariableStream[GetRealVariableStreamResponse]:
        """指定番号のREAL変数をストリーム取得します。

        Args:
            no (int): 取得する変数番号。

            rate (float | None): 取得レートHz。Noneの場合はYAML設定値、未設定時は20Hzを使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            VariableStream[GetRealVariableStreamResponse]: REAL取得応答のストリームです。

                status (StatusCode): 各取得応答のステータス。

                timestamp (int | None): 各応答の時刻。応答にない場合はNone。

                value (float): 各応答で取得したREAL値。

        """
        return self._variable_operations.stream("real", no, rate, timeout)

    def read_s_value_stream(self, no: int, rate: float | None = None, timeout: float | None = None) -> VariableStream[GetStringVariableStreamResponse]:
        """指定番号のSTRING変数をストリーム取得します。

        Args:
            no (int): 取得する変数番号。

            rate (float | None): 取得レートHz。Noneの場合はYAML設定値、未設定時は20Hzを使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            VariableStream[GetStringVariableStreamResponse]: STRING取得応答のストリームです。

                status (StatusCode): 各取得応答のステータス。

                timestamp (int | None): 各応答の時刻。応答にない場合はNone。

                value (str): 各応答で取得したSTRING値。

        """
        return self._variable_operations.stream("string", no, rate, timeout)

    def read_p_value_stream(self, no: int, rate: float | None = None, timeout: float | None = None) -> VariableStream[GetRobotPosVariableStreamResponse]:
        """指定番号のロボット位置変数をストリーム取得します。

        Args:
            no (int): 取得する位置変数番号。

            rate (float | None): 取得レートHz。Noneの場合はYAML設定値、未設定時は20Hzを使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            VariableStream[GetRobotPosVariableStreamResponse]: 位置変数取得応答のストリームです。

                status (StatusCode): 各取得応答のステータス。

                timestamp (int | None): 各応答の時刻。応答にない場合はNone。

                position (list[int] | list[float] | None): 各応答のパルスまたは直交位置。未選択時はNone。

                info (RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo): 各応答の座標種別・位置情報。

        """
        return self._variable_operations.stream("robot_pos", no, rate, timeout)

    def write_b_value(self, no: int, value: int, timeout: float | None = None) -> SetByteVariableResponse:
        """BYTE変数へ値を書き込みます。

        Args:
            no (int): 書き込み先の変数番号。

            value (int): 書き込むBYTE値。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            SetByteVariableResponse: BYTE書き込み結果です。

                status (StatusCode): コントローラーが返した書き込みステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

        """
        return self._variable_operations.write("byte", no, value, timeout)

    def write_i_value(self, no: int, value: int, timeout: float | None = None) -> SetIntegerVariableResponse:
        """INTEGER変数へ値を書き込みます。

        Args:
            no (int): 書き込み先の変数番号。

            value (int): 書き込むINTEGER値。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            SetIntegerVariableResponse: INTEGER書き込み結果です。

                status (StatusCode): コントローラーが返した書き込みステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

        """
        return self._variable_operations.write("integer", no, value, timeout)

    def write_d_value(self, no: int, value: int, timeout: float | None = None) -> SetDoubleVariableResponse:
        """DOUBLE変数へ値を書き込みます。

        Args:
            no (int): 書き込み先の変数番号。

            value (int): 書き込むDOUBLE値。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            SetDoubleVariableResponse: DOUBLE書き込み結果です。

                status (StatusCode): コントローラーが返した書き込みステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

        """
        return self._variable_operations.write("double", no, value, timeout)

    def write_r_value(self, no: int, value: float, timeout: float | None = None) -> SetRealVariableResponse:
        """REAL変数へ値を書き込みます。

        Args:
            no (int): 書き込み先の変数番号。

            value (float): 書き込むREAL値。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            SetRealVariableResponse: REAL書き込み結果です。

                status (StatusCode): コントローラーが返した書き込みステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

        """
        return self._variable_operations.write("real", no, value, timeout)

    def write_s_value(self, no: int, value: str, timeout: float | None = None) -> SetStringVariableResponse:
        """STRING変数へ値を書き込みます。

        Args:
            no (int): 書き込み先の変数番号。

            value (str): 書き込むSTRING値。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            SetStringVariableResponse: STRING書き込み結果です。

                status (StatusCode): コントローラーが返した書き込みステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

        """
        return self._variable_operations.write("string", no, value, timeout)

    def start_increment_move(
        self,
        group_no: int | None = None,
        task_no: int | None = None,
        timeout: float | None = None,
    ) -> StartIncrementMoveResponse:
        """指定グループの増分移動を開始し、タスク番号を保持します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            task_no (int | None): 使用するタスク番号。Noneの場合はコントローラーに割り当てを要求します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            StartIncrementMoveResponse: 増分移動開始結果です。

                status (StatusCode): コントローラーが返した開始ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

                task_no (int): 後続の増分移動操作に使用するタスク番号。

        """
        return self._increment_move_operations.start(group_no, task_no, timeout)

    def stop_increment_move(
        self, timeout: float | None = None
    ) -> StopIncrementMoveResponse:
        """保持中のタスク番号を使って増分移動を停止します。

        Args:
            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAML設定値を使用します。

        Returns:
            StopIncrementMoveResponse: 増分移動停止結果です。

                status (StatusCode): コントローラーが返した停止ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。

        """
        return self._increment_move_operations.stop(timeout)

    def _monitor_group(self, group_no: int | None) -> int:
        value = (self._robot_pos_config or {}).get("group_no") if group_no is None else group_no
        if value is None:
            raise YNXError("robot.group_no が未設定です")
        try:
            _int32(value, "group_no")
        except YNXValidationError as exc:
            if group_no is not None:
                raise
            raise YNXError("robot.group_no が不正です。YAMLを修正してください") from exc
        return value

    def _monitor_rate(self, rate: float | None) -> float:
        if rate is not None:
            validate_rate(rate)
            return rate
        rate = self._monitor_config.get("stream_rate_hz", 20)
        try:
            validate_rate(rate)
        except YNXValidationError as exc:
            raise YNXError("monitor.stream_rate_hz が不正です。YAMLを修正してください") from exc
        return rate

    def _monitor_unit(self, unit_type: TorqueUnit | int | None) -> TorqueUnit | int:
        if unit_type is None:
            name = self._monitor_config.get("unit_type")
            if not isinstance(name, str) or name not in TorqueUnit.__members__:
                raise YNXError("monitor.unit_type を有効なenum名で設定してください")
            return TorqueUnit[name]
        _validate_unit_type(unit_type)
        return unit_type

    def _monitor_read(
        self, name: str, args: tuple[object, ...], timeout: float | None
    ) -> Any:
        return self._rpc(name, getattr(self.monitor_service, "get_" + name),
                         timeout=timeout, args=args, check_status=False)

    def _monitor_stream(
        self,
        name: str,
        args: tuple[object, ...],
        rate: float | None,
        timeout: float | None,
    ) -> Any:
        return getattr(self.monitor_service, "get_" + name + "_stream")(
            *args, self._monitor_rate(rate), timeout=timeout
        )

    def read_pulse(
        self, *, group_no: int | None = None, timeout: float | None = None
    ) -> GetPulseResponse:
        """指定グループの指令パルス位置を単発取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAMLのrpc_timeout_secondsを使用します。

        Returns:
            GetPulseResponse: 取得結果を含む応答です。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[int]): グループの指令パルス位置。
        """
        return self._monitor_read("pulse", (self._monitor_group(group_no),), timeout)

    def read_pulse_stream(
        self,
        *,
        group_no: int | None = None,
        rate: float | None = None,
        timeout: float | None = None,
    ) -> RealtimeMonitorStream[GetPulseStreamResponse]:
        """指令パルス位置をストリーム取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            rate (float | None): ストリームレート（整数も指定可能）。Noneの場合はmonitor.stream_rate_hzを使い、未設定時は20 Hzです。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            RealtimeMonitorStream[GetPulseStreamResponse]: 指令パルス位置を返すキャンセル可能なストリームです。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[int]): グループの指令パルス位置。
        """
        return self._monitor_stream("pulse", (self._monitor_group(group_no),), rate, timeout)

    def read_axes_pos(
        self, *, group_no: int | None = None, timeout: float | None = None
    ) -> GetAxesPosResponse:
        """指定グループの指令軸位置を単発取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAMLのrpc_timeout_secondsを使用します。

        Returns:
            GetAxesPosResponse: 取得結果を含む応答です。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[float]): グループの指令軸位置。
        """
        return self._monitor_read("axes_pos", (self._monitor_group(group_no),), timeout)

    def read_axes_pos_stream(
        self,
        *,
        group_no: int | None = None,
        rate: float | None = None,
        timeout: float | None = None,
    ) -> RealtimeMonitorStream[GetAxesPosStreamResponse]:
        """指令軸位置をストリーム取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            rate (float | None): ストリームレート（整数も指定可能）。Noneの場合はmonitor.stream_rate_hzを使い、未設定時は20 Hzです。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            RealtimeMonitorStream[GetAxesPosStreamResponse]: 指令軸位置を返すキャンセル可能なストリームです。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[float]): グループの指令軸位置。
        """
        return self._monitor_stream("axes_pos", (self._monitor_group(group_no),), rate, timeout)

    def read_feedback_pulse(
        self, *, group_no: int | None = None, timeout: float | None = None
    ) -> GetFeedbackPulseResponse:
        """指定グループのフィードバックパルス位置を単発取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAMLのrpc_timeout_secondsを使用します。

        Returns:
            GetFeedbackPulseResponse: 取得結果を含む応答です。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[int]): グループのフィードバックパルス位置。
        """
        return self._monitor_read("feedback_pulse", (self._monitor_group(group_no),), timeout)

    def read_feedback_pulse_stream(
        self,
        *,
        group_no: int | None = None,
        rate: float | None = None,
        timeout: float | None = None,
    ) -> RealtimeMonitorStream[GetFeedbackPulseStreamResponse]:
        """フィードバックパルス位置をストリーム取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            rate (float | None): ストリームレート（整数も指定可能）。Noneの場合はmonitor.stream_rate_hzを使い、未設定時は20 Hzです。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            RealtimeMonitorStream[GetFeedbackPulseStreamResponse]: フィードバックパルス位置を返すキャンセル可能なストリームです。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[int]): グループのフィードバックパルス位置。

                info (MonitorFeedbackPulseStreamInfo): 応答が示すツール番号を含む付加情報。
        """
        return self._monitor_stream("feedback_pulse", (self._monitor_group(group_no),), rate, timeout)

    def read_feedback_axes_pos(
        self, *, group_no: int | None = None, timeout: float | None = None
    ) -> GetFeedbackAxesPosResponse:
        """指定グループのフィードバック軸位置を単発取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAMLのrpc_timeout_secondsを使用します。

        Returns:
            GetFeedbackAxesPosResponse: 取得結果を含む応答です。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[float]): グループのフィードバック軸位置。
        """
        return self._monitor_read("feedback_axes_pos", (self._monitor_group(group_no),), timeout)

    def read_feedback_axes_pos_stream(
        self,
        *,
        group_no: int | None = None,
        rate: float | None = None,
        timeout: float | None = None,
    ) -> RealtimeMonitorStream[GetFeedbackAxesPosStreamResponse]:
        """フィードバック軸位置をストリーム取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            rate (float | None): ストリームレート（整数も指定可能）。Noneの場合はmonitor.stream_rate_hzを使い、未設定時は20 Hzです。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            RealtimeMonitorStream[GetFeedbackAxesPosStreamResponse]: フィードバック軸位置を返すキャンセル可能なストリームです。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[float]): グループのフィードバック軸位置。
        """
        return self._monitor_stream("feedback_axes_pos", (self._monitor_group(group_no),), rate, timeout)

    def read_feedback_torque(
        self,
        *,
        group_no: int | None = None,
        unit_type: TorqueUnit | int | None = None,
        timeout: float | None = None,
    ) -> GetFeedbackTorqueResponse:
        """指定グループのフィードバックトルクを単発取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            unit_type (TorqueUnit | int | None): トルク単位。Noneの場合はmonitor.unit_type設定のenum名を使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAMLのrpc_timeout_secondsを使用します。

        Returns:
            GetFeedbackTorqueResponse: 取得結果を含む応答です。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                trq (list[float]): 指定単位で表したグループのトルク値配列。
        """
        args = (self._monitor_group(group_no), self._monitor_unit(unit_type))
        return self._monitor_read("feedback_torque", args, timeout)

    def read_feedback_torque_stream(
        self,
        *,
        group_no: int | None = None,
        unit_type: TorqueUnit | int | None = None,
        rate: float | None = None,
        timeout: float | None = None,
    ) -> RealtimeMonitorStream[GetFeedbackTorqueStreamResponse]:
        """フィードバックトルクをストリーム取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            unit_type (TorqueUnit | int | None): トルク単位。Noneの場合はmonitor.unit_type設定のenum名を使用します。

            rate (float | None): ストリームレート（整数も指定可能）。Noneの場合はmonitor.stream_rate_hzを使い、未設定時は20 Hzです。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            RealtimeMonitorStream[GetFeedbackTorqueStreamResponse]: フィードバックトルクを返すキャンセル可能なストリームです。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                trq (list[float]): 指定単位で表したグループのトルク値配列。
        """
        args = (self._monitor_group(group_no), self._monitor_unit(unit_type))
        return self._monitor_stream("feedback_torque", args, rate, timeout)

    def _feedback_settings(
        self,
        group_no: int | None,
        tool_no: int | None,
        pos_type: PositionType | int | None,
        frame_aux_no: int | None,
    ) -> tuple[int, int, PositionType | int, int | None]:
        robot = self._robot_pos_config or {}
        values = []
        for name, override in (("group_no", group_no), ("tool_no", tool_no), ("frame_aux_no", frame_aux_no)):
            value = robot.get(name) if override is None else override
            if value is None:
                if name != "frame_aux_no":
                    raise YNXError(f"robot.{name} が未設定です")
            else:
                try:
                    _int32(value, name)
                except YNXValidationError as exc:
                    if override is not None:
                        raise
                    raise YNXError(f"robot.{name} が不正です。YAMLを修正してください") from exc
            values.append(value)
        if pos_type is None:
            pos_type_name = self._monitor_config.get("pos_type")
            if (
                not isinstance(pos_type_name, str)
                or pos_type_name not in PositionType.__members__
            ):
                raise YNXError("monitor.pos_type を有効なenum名で設定してください")
            pos_type = PositionType[pos_type_name]
        else:
            _validate_pos_type(pos_type)
        if pos_type in (PositionType.USER, PositionType.TOOL) and values[2] is None:
            raise YNXError("robot.frame_aux_no が未設定です")
        return (
            cast(int, values[0]),
            cast(int, values[1]),
            cast(PositionType | int, pos_type),
            cast(int | None, values[2]),
        )

    def read_cartesian_pos(
        self,
        *,
        group_no: int | None = None,
        tool_no: int | None = None,
        pos_type: PositionType | int | None = None,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> GetCartesianPosResponse:
        """指定座標系の指令直交位置を単発取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            tool_no (int | None): ツール番号。Noneの場合はrobot.tool_no設定を使用します。

            pos_type (PositionType | int | None): 座標種別。Noneの場合はmonitor.pos_type設定のenum名を使用します。

            frame_aux_no (int | None): 補助座標フレーム番号。Noneの場合はrobot.frame_aux_no設定を使用し、USERまたはTOOLでは必須です。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAMLのrpc_timeout_secondsを使用します。

        Returns:
            GetCartesianPosResponse: 指令直交位置の取得結果です。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[float]): [x, y, z, rx, ry, rz]形式の直交位置。

                info (MonitorCartesianInfo): 付加軸値、姿勢設定、応答ツール番号。
        """
        group, tool, kind, frame = self._feedback_settings(group_no, tool_no, pos_type, frame_aux_no)
        call = partial(self.monitor_service.get_cartesian_pos, frame_aux_no=frame)
        return self._rpc("直交位置取得", call, timeout=timeout, args=(group, tool, kind), check_status=False)

    def read_cartesian_pos_stream(
        self,
        *,
        group_no: int | None = None,
        tool_no: int | None = None,
        pos_type: PositionType | int | None = None,
        rate: float | None = None,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> RealtimeMonitorStream[GetCartesianPosStreamResponse]:
        """指令直交位置をストリーム取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            tool_no (int | None): ツール番号。Noneの場合はrobot.tool_no設定を使用します。

            pos_type (PositionType | int | None): 座標種別。Noneの場合はmonitor.pos_type設定のenum名を使用します。

            rate (float | None): ストリームレート（整数も指定可能）。Noneの場合はmonitor.stream_rate_hzを使い、未設定時は20 Hzです。

            frame_aux_no (int | None): 補助座標フレーム番号。Noneの場合はrobot.frame_aux_no設定を使用し、USERまたはTOOLでは必須です。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            RealtimeMonitorStream[GetCartesianPosStreamResponse]: 指令直交位置を返すキャンセル可能なストリームです。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[float]): [x, y, z, rx, ry, rz]形式の直交位置。

                info (MonitorCartesianInfo): 付加軸値、姿勢設定、応答ツール番号。
        """
        group, tool, kind, frame = self._feedback_settings(group_no, tool_no, pos_type, frame_aux_no)
        return self.monitor_service.get_cartesian_pos_stream(
            group, tool, kind, self._monitor_rate(rate), frame_aux_no=frame, timeout=timeout
        )

    def read_feedback_cartesian_pos(
        self,
        *,
        group_no: int | None = None,
        tool_no: int | None = None,
        pos_type: PositionType | int | None = None,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> GetFeedbackCartesianPosResponse:
        """指定座標系のフィードバック直交位置を単発取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            tool_no (int | None): ツール番号。Noneの場合はrobot.tool_no設定を使用します。

            pos_type (PositionType | int | None): 座標種別。Noneの場合はmonitor.pos_type設定のenum名を使用します。

            frame_aux_no (int | None): 補助座標フレーム番号。Noneの場合はrobot.frame_aux_no設定を使用し、USERまたはTOOLでは必須です。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合はYAMLのrpc_timeout_secondsを使用します。

        Returns:
            GetFeedbackCartesianPosResponse: フィードバック直交位置の取得結果です。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[float]): [x, y, z, rx, ry, rz]形式の直交位置。

                info (MonitorCartesianInfo): 付加軸値、姿勢設定、応答ツール番号。
        """
        group, tool, kind, frame = self._feedback_settings(group_no, tool_no, pos_type, frame_aux_no)
        call = partial(self.monitor_service.get_feedback_cartesian_pos, frame_aux_no=frame)
        return self._rpc("フィードバック直交位置取得", call, timeout=timeout, args=(group, tool, kind), check_status=False)

    def read_feedback_cartesian_pos_stream(
        self,
        *,
        group_no: int | None = None,
        tool_no: int | None = None,
        pos_type: PositionType | int | None = None,
        rate: float | None = None,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> RealtimeMonitorStream[GetFeedbackCartesianPosStreamResponse]:
        """フィードバック直交位置をストリーム取得します。

        Args:
            group_no (int | None): 制御グループ番号。Noneの場合はrobot.group_no設定を使用します。

            tool_no (int | None): ツール番号。Noneの場合はrobot.tool_no設定を使用します。

            pos_type (PositionType | int | None): 座標種別。Noneの場合はmonitor.pos_type設定のenum名を使用します。

            rate (float | None): ストリームレート（整数も指定可能）。Noneの場合はmonitor.stream_rate_hzを使い、未設定時は20 Hzです。

            frame_aux_no (int | None): 補助座標フレーム番号。Noneの場合はrobot.frame_aux_no設定を使用し、USERまたはTOOLでは必須です。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は無期限です。

        Returns:
            RealtimeMonitorStream[GetFeedbackCartesianPosStreamResponse]: フィードバック直交位置を返すキャンセル可能なストリームです。

                status (StatusCode): 取得結果の番号とメーカー定義名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定の場合はNone。

                position (list[float]): [x, y, z, rx, ry, rz]形式の直交位置。

                info (MonitorCartesianInfo): 付加軸値、姿勢設定、応答ツール番号。
        """
        group, tool, kind, frame = self._feedback_settings(group_no, tool_no, pos_type, frame_aux_no)
        if rate is None:
            rate = self._monitor_config.get("stream_rate_hz", 20)
            try:
                validate_rate(rate)
            except YNXValidationError as exc:
                raise YNXError("monitor.stream_rate_hz が不正です。YAMLを修正してください") from exc
        return self.monitor_service.get_feedback_cartesian_pos_stream(
            group, tool, kind, rate, frame_aux_no=frame, timeout=timeout
        )

    def set_increment_move_pulse(
        self,
        position: list[int],
        *,
        task_no: int | None = None,
        group_no: int | None = None,
        tool_no: int | None = None,
        operation_timeout: int | None = None,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> SetIncrementMoveResponse:
        """PULSE形式の増分移動量を設定します。開始・停止は行いません。

        Args:
            task_no (int | None): 指定時はその番号、未指定時は保持した番号を使用。

            position (list[int]): 各軸の移動量。各値はint32の範囲。

            group_no (int | None): 制御グループ番号。NoneならYAML設定を使用。

            tool_no (int | None): ツール番号。NoneならYAML設定を使用。

            operation_timeout (int | None): 操作タイムアウトのint32値。NoneならYAML設定を使用。

            frame_aux_no (int | None): フレーム補助番号。Noneなら要求に含めない。

            timeout (float | None): RPCタイムアウト秒数。Noneなら設定済みの値を使用。

        Returns:
            SetIncrementMoveResponse: 設定結果を含む応答です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。
        """
        return self._increment_move_operations.set(
            task_no,
            PositionType.PULSE,
            position,
            group_no,
            tool_no,
            operation_timeout,
            None,
            None,
            None,
            frame_aux_no,
            timeout,
        )

    def set_increment_move_angle(
        self,
        position: list[float],
        *,
        task_no: int | None = None,
        group_no: int | None = None,
        tool_no: int | None = None,
        operation_timeout: int | None = None,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> SetIncrementMoveResponse:
        """ANGLE形式の増分移動量を設定します。開始・停止は行いません。

        Args:
            task_no (int | None): 指定時はその番号、未指定時は保持した番号を使用。

            position (list[float]): 各軸の移動量。

            group_no (int | None): 制御グループ番号。NoneならYAML設定を使用。

            tool_no (int | None): ツール番号。NoneならYAML設定を使用。

            operation_timeout (int | None): 操作タイムアウトのint32値。NoneならYAML設定を使用。

            frame_aux_no (int | None): フレーム補助番号。Noneなら要求に含めない。

            timeout (float | None): RPCタイムアウト秒数。Noneなら設定済みの値を使用。

        Returns:
            SetIncrementMoveResponse: 設定結果を含む応答です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。
        """
        return self._increment_move_operations.set(
            task_no,
            PositionType.ANGLE,
            position,
            group_no,
            tool_no,
            operation_timeout,
            None,
            None,
            None,
            frame_aux_no,
            timeout,
        )

    def set_increment_move_base(
        self,
        position: list[float],
        *,
        task_no: int | None = None,
        group_no: int | None = None,
        tool_no: int | None = None,
        operation_timeout: int | None = None,
        use_redundant_axis: bool | None = None,
        aux: float | None = None,
        pos_config: dict[str, str | bool] | None = None,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> SetIncrementMoveResponse:
        """BASE座標系の増分移動量を設定します。開始・停止は行いません。

        Args:
            task_no (int | None): 指定時はその番号、未指定時は保持した番号を使用。

            position (list[float]): [x, y, z, rx, ry, rz]の順の6要素。

            group_no (int | None): 制御グループ番号。NoneならYAML設定を使用。

            tool_no (int | None): ツール番号。NoneならYAML設定を使用。

            operation_timeout (int | None): 操作タイムアウトのint32値。NoneならYAML設定を使用。

            use_redundant_axis (bool | None): 冗長軸の使用有無。NoneならYAML設定を使用。

            aux (float | None): 冗長軸値。NoneならYAML設定を使用し、冗長軸無効時は指定不可。

            pos_config (dict[str, str | bool] | None): 姿勢設定の部分上書き。NoneならYAML設定を使用。

            frame_aux_no (int | None): フレーム補助番号。Noneなら要求に含めない。

            timeout (float | None): RPCタイムアウト秒数。Noneなら設定済みの値を使用。

        Returns:
            SetIncrementMoveResponse: 設定結果を含む応答です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。
        """
        return self._increment_move_operations.set(
            task_no,
            PositionType.BASE,
            position,
            group_no,
            tool_no,
            operation_timeout,
            use_redundant_axis,
            aux,
            pos_config,
            frame_aux_no,
            timeout,
        )

    def set_increment_move_robot(
        self,
        position: list[float],
        *,
        task_no: int | None = None,
        group_no: int | None = None,
        tool_no: int | None = None,
        operation_timeout: int | None = None,
        use_redundant_axis: bool | None = None,
        aux: float | None = None,
        pos_config: dict[str, str | bool] | None = None,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> SetIncrementMoveResponse:
        """ROBOT座標系の増分移動量を設定します。開始・停止は行いません。

        Args:
            task_no (int | None): 指定時はその番号、未指定時は保持した番号を使用。

            position (list[float]): [x, y, z, rx, ry, rz]の順の6要素。

            group_no (int | None): 制御グループ番号。NoneならYAML設定を使用。

            tool_no (int | None): ツール番号。NoneならYAML設定を使用。

            operation_timeout (int | None): 操作タイムアウトのint32値。NoneならYAML設定を使用。

            use_redundant_axis (bool | None): 冗長軸の使用有無。NoneならYAML設定を使用。

            aux (float | None): 冗長軸値。NoneならYAML設定を使用し、冗長軸無効時は指定不可。

            pos_config (dict[str, str | bool] | None): 姿勢設定の部分上書き。NoneならYAML設定を使用。

            frame_aux_no (int | None): フレーム補助番号。Noneなら要求に含めない。

            timeout (float | None): RPCタイムアウト秒数。Noneなら設定済みの値を使用。

        Returns:
            SetIncrementMoveResponse: 設定結果を含む応答です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答時刻。応答にない場合はNone。
        """
        return self._increment_move_operations.set(
            task_no,
            PositionType.ROBOT,
            position,
            group_no,
            tool_no,
            operation_timeout,
            use_redundant_axis,
            aux,
            pos_config,
            frame_aux_no,
            timeout,
        )

    def write_p_value_pulse(
        self,
        no: int,
        position: list[int],
        *,
        tool_no: int | None = None,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> SetRobotPosVariableResponse:
        """PULSE形式のロボット位置変数を書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position (list[int]): 各軸のパルス値を並べたリスト。各値はint32の範囲で指定します。

            tool_no (int | None): ツール番号。省略時またはNoneの場合はYAML設定を使用します。

            frame_aux_no (int | None): フレーム補助番号。省略時またはNoneの場合はYAML設定を使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は設定済みのRPCタイムアウトを使用します。

        Returns:
            SetRobotPosVariableResponse: 書き込み結果を含む応答です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
        """
        return self._robot_pos_operations.set(
            no, PositionType.PULSE, position, tool_no, frame_aux_no, None, None, timeout
        )

    def write_p_value_base(
        self,
        no: int,
        position: list[float],
        *,
        tool_no: int | None = None,
        frame_aux_no: int | None = None,
        use_redundant_axis: bool | None = None,
        aux: float | None = None,
        pos_config: dict[str, str | bool] | None = None,
        timeout: float | None = None,
    ) -> SetRobotPosVariableResponse:
        """BASE座標系の直交位置変数を書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position (list[float]): [x, y, z, rx, ry, rz]の順に並べた6要素の位置・姿勢。

            tool_no (int | None): ツール番号。省略時またはNoneの場合はYAML設定を使用します。

            frame_aux_no (int | None): フレーム補助番号。省略時またはNoneの場合はYAML設定を使用します。

            use_redundant_axis (bool | None): 冗長軸の使用有無。Noneの場合はYAML設定を使用します。

            aux (float | None): 冗長軸の値。省略時またはNoneの場合はYAML設定を使用します。

            pos_config (dict[str, str | bool] | None): 姿勢設定の部分上書き。指定した項目だけを上書きします。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は設定済みのRPCタイムアウトを使用します。

        Returns:
            SetRobotPosVariableResponse: 書き込み結果を含む応答です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
        """
        return self._robot_pos_operations.set(
            no,
            PositionType.BASE,
            position,
            tool_no,
            frame_aux_no,
            aux,
            pos_config,
            timeout,
            use_redundant_axis,
        )

    def write_p_value_robot(
        self,
        no: int,
        position: list[float],
        *,
        tool_no: int | None = None,
        frame_aux_no: int | None = None,
        use_redundant_axis: bool | None = None,
        aux: float | None = None,
        pos_config: dict[str, str | bool] | None = None,
        timeout: float | None = None,
    ) -> SetRobotPosVariableResponse:
        """ROBOT座標系の直交位置変数を書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position (list[float]): [x, y, z, rx, ry, rz]の順に並べた6要素の位置・姿勢。

            tool_no (int | None): ツール番号。省略時またはNoneの場合はYAML設定を使用します。

            frame_aux_no (int | None): フレーム補助番号。省略時またはNoneの場合はYAML設定を使用します。

            use_redundant_axis (bool | None): 冗長軸の使用有無。Noneの場合はYAML設定を使用します。

            aux (float | None): 冗長軸の値。省略時またはNoneの場合はYAML設定を使用します。

            pos_config (dict[str, str | bool] | None): 姿勢設定の部分上書き。指定した項目だけを上書きします。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は設定済みのRPCタイムアウトを使用します。

        Returns:
            SetRobotPosVariableResponse: 書き込み結果を含む応答です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
        """
        return self._robot_pos_operations.set(
            no,
            PositionType.ROBOT,
            position,
            tool_no,
            frame_aux_no,
            aux,
            pos_config,
            timeout,
            use_redundant_axis,
        )

    def write_p_value_user(
        self,
        no: int,
        position: list[float],
        *,
        tool_no: int | None = None,
        frame_aux_no: int | None = None,
        use_redundant_axis: bool | None = None,
        aux: float | None = None,
        pos_config: dict[str, str | bool] | None = None,
        timeout: float | None = None,
    ) -> SetRobotPosVariableResponse:
        """USER座標系の直交位置変数を書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position (list[float]): [x, y, z, rx, ry, rz]の順に並べた6要素の位置・姿勢。

            tool_no (int | None): ツール番号。省略時またはNoneの場合はYAML設定を使用します。

            frame_aux_no (int | None): フレーム補助番号。省略時またはNoneの場合はYAML設定を使用します。USERでは必須です。

            use_redundant_axis (bool | None): 冗長軸の使用有無。Noneの場合はYAML設定を使用します。

            aux (float | None): 冗長軸の値。省略時またはNoneの場合はYAML設定を使用します。

            pos_config (dict[str, str | bool] | None): 姿勢設定の部分上書き。指定した項目だけを上書きします。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は設定済みのRPCタイムアウトを使用します。

        Returns:
            SetRobotPosVariableResponse: 書き込み結果を含む応答です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
        """
        return self._robot_pos_operations.set(
            no,
            PositionType.USER,
            position,
            tool_no,
            frame_aux_no,
            aux,
            pos_config,
            timeout,
            use_redundant_axis,
        )

    def write_p_value_tool(
        self,
        no: int,
        position: list[float],
        *,
        tool_no: int | None = None,
        frame_aux_no: int | None = None,
        use_redundant_axis: bool | None = None,
        aux: float | None = None,
        pos_config: dict[str, str | bool] | None = None,
        timeout: float | None = None,
    ) -> SetRobotPosVariableResponse:
        """TOOL座標系の直交位置変数を書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position (list[float]): [x, y, z, rx, ry, rz]の順に並べた6要素の位置・姿勢。

            tool_no (int | None): ツール番号。省略時またはNoneの場合はYAML設定を使用します。

            frame_aux_no (int | None): フレーム補助番号。省略時またはNoneの場合はYAML設定を使用します。

            use_redundant_axis (bool | None): 冗長軸の使用有無。Noneの場合はYAML設定を使用します。

            aux (float | None): 冗長軸の値。省略時またはNoneの場合はYAML設定を使用します。

            pos_config (dict[str, str | bool] | None): 姿勢設定の部分上書き。指定した項目だけを上書きします。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は設定済みのRPCタイムアウトを使用します。

        Returns:
            SetRobotPosVariableResponse: 書き込み結果を含む応答です。

                status (StatusCode): コントローラーが返した結果ステータス。

                timestamp (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
        """
        return self._robot_pos_operations.set(
            no,
            PositionType.TOOL,
            position,
            tool_no,
            frame_aux_no,
            aux,
            pos_config,
            timeout,
            use_redundant_axis,
        )


from ._alarm_operations import _AlarmOperations
from ._increment_move_operations import _IncrementMoveOperations
from ._io_operations import _IOOperations
from ._job_operations import _JobOperations
from ._robot_pos_operations import (
    _RobotPosOperations,
)
from ._servo_operations import _ServoOperations
from ._variable_operations import _VariableOperations
