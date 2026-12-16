import logging
import math
import time
from functools import partial
from pathlib import Path
from typing import TypedDict, cast

from .exceptions import YNXTransportError, YNXValidationError
from .rcs_client import RCSClient
from .services.increment_move import IncrementMoveAPI, IncrementMoveGroup, _uint32
from .services.increment_move import _int32 as _increment_int32
from .services.io import _READ_ADDRESS_RANGES, _UINT32_MAX, _validate_address
from .services.variable import GetRobotPosVariableResponse, _int32
from .types.common import StatusCode
from .types.position import (
    AxesPos,
    CartesianPos,
    PosConfig,
    PosConfigAngle180,
    PosConfigElbow,
    PosConfigFlip,
    PosConfigSide,
    PositionType,
    PulsePos,
)

logger = logging.getLogger(__name__)


class YNXError(Exception):
    def __init__(self, message, *, status=None, timestamp=None):
        super().__init__(message)
        self.status = status
        self.timestamp = timestamp


def _positive_number(value, name):
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and value > 0
    except OverflowError:
        valid = False
    if not valid:
        raise YNXError(
            f"{name} は有限の正の秒数で指定してください。設定値を正の数値に修正してください"
        )
    return value


def _load_config(path):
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
    values = (timeout, interval, wait, conditions, config.get("robot_pos_variable"))
    if "increment_move_set" in config:
        values += (config["increment_move_set"],)
    return values


def _check(response, operation):
    if response.status.code != 1:
        raise YNXError(
            f"{operation} が失敗しました: {response.status.name}",
            status=response.status,
            timestamp=response.timestamp,
        )
    return response


def _is_remote(response):
    if type(response.remote) is not int:
        raise YNXError(
            "REMOTE状態の応答は整数ではありません",
            status=response.status,
            timestamp=response.timestamp,
        )
    return response.remote == 1


class YNXClient:
    def __init__(self, config_path):
        self._initialize(_load_config(config_path))

    @classmethod
    def _from_config(cls, config):
        client = cls.__new__(cls)
        client._initialize(config)
        return client

    def _initialize(self, config):
        (
            self._timeout,
            self._interval,
            self._wait,
            self._conditions,
            self._robot_pos_config,
        ) = config[:5]
        self._increment_move_config = config[5] if len(config) > 5 else None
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

    def close(self):
        if not self._closed:
            self._closed = True
            self._client.close()

    def _rpc(
        self,
        operation,
        call,
        *,
        timeout=None,
        unknown_state=False,
        args=(),
        strict_status=False,
    ):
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
        return _check(response, operation)

    def servo_on(self) -> tuple[StatusCode, int | None]:
        return self._servo_operations.servo_on()

    def servo_off(self) -> tuple[StatusCode, int | None]:
        return self._servo_operations.servo_off()

    def start_job(
        self, job_name: str, line_no: int = 0
    ) -> tuple[StatusCode, int | None]:
        return self._job_operations.start_job(job_name, line_no)

    def wait_job_end(
        self, task_no: int, wait_time: int = -1, timeout: float | None = None
    ) -> tuple[StatusCode, int | None]:
        return self._job_operations.wait_job_end(task_no, wait_time, timeout)

    def get_robot_pos_variable(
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
        )

    def start_increment_move(self, group_no=None, task_no=None, timeout=None):
        return self._increment_move_operations.start(group_no, task_no, timeout)

    def stop_increment_move(self, timeout=None):
        return self._increment_move_operations.stop(timeout)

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
    ) -> tuple[StatusCode, int | None]:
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
            tuple[StatusCode, int | None]: 成功ステータスと応答時刻。時刻がない場合はNone。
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
    ) -> tuple[StatusCode, int | None]:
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
            tuple[StatusCode, int | None]: 成功ステータスと応答時刻。時刻がない場合はNone。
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
    ) -> tuple[StatusCode, int | None]:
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
            tuple[StatusCode, int | None]: 成功ステータスと応答時刻。時刻がない場合はNone。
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
    ) -> tuple[StatusCode, int | None]:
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
            tuple[StatusCode, int | None]: 成功ステータスと応答時刻。時刻がない場合はNone。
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

    def set_robot_pos_pulse(
        self,
        no: int,
        position: list[int],
        *,
        tool_no: int | None = None,
        frame_aux_no: int | None = None,
        timeout: float | None = None,
    ) -> tuple[StatusCode, int | None]:
        """PULSE形式のロボット位置変数を書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position (list[int]): 各軸のパルス値を並べたリスト。各値はint32の範囲で指定します。

            tool_no (int | None): ツール番号。省略時またはNoneの場合はYAML設定を使用します。

            frame_aux_no (int | None): フレーム補助番号。省略時またはNoneの場合はYAML設定を使用します。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は設定済みのRPCタイムアウトを使用します。

        Returns:
            tuple[StatusCode, int | None]: 書き込み結果のタプル。

            要素0 (StatusCode): コントローラーが返した結果ステータス。

            要素1 (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
        """
        return self._robot_pos_operations.set(
            no, PositionType.PULSE, position, tool_no, frame_aux_no, None, None, timeout
        )

    def set_robot_pos_base(
        self,
        no: int,
        position: list[float],
        *,
        tool_no: int | None = None,
        frame_aux_no: int | None = None,
        aux: float | None = None,
        pos_config: dict[str, str | bool] | None = None,
        timeout: float | None = None,
    ) -> tuple[StatusCode, int | None]:
        """BASE座標系の直交位置変数を書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position (list[float]): [x, y, z, rx, ry, rz]の順に並べた6要素の位置・姿勢。

            tool_no (int | None): ツール番号。省略時またはNoneの場合はYAML設定を使用します。

            frame_aux_no (int | None): フレーム補助番号。省略時またはNoneの場合はYAML設定を使用します。

            aux (float | None): 冗長軸の値。省略時またはNoneの場合はYAML設定を使用します。

            pos_config (dict[str, str | bool] | None): 姿勢設定の部分上書き。指定した項目だけを上書きします。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は設定済みのRPCタイムアウトを使用します。

        Returns:
            tuple[StatusCode, int | None]: 書き込み結果のタプル。

            要素0 (StatusCode): コントローラーが返した結果ステータス。

            要素1 (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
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
        )

    def set_robot_pos_robot(
        self,
        no: int,
        position: list[float],
        *,
        tool_no: int | None = None,
        frame_aux_no: int | None = None,
        aux: float | None = None,
        pos_config: dict[str, str | bool] | None = None,
        timeout: float | None = None,
    ) -> tuple[StatusCode, int | None]:
        """ROBOT座標系の直交位置変数を書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position (list[float]): [x, y, z, rx, ry, rz]の順に並べた6要素の位置・姿勢。

            tool_no (int | None): ツール番号。省略時またはNoneの場合はYAML設定を使用します。

            frame_aux_no (int | None): フレーム補助番号。省略時またはNoneの場合はYAML設定を使用します。

            aux (float | None): 冗長軸の値。省略時またはNoneの場合はYAML設定を使用します。

            pos_config (dict[str, str | bool] | None): 姿勢設定の部分上書き。指定した項目だけを上書きします。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は設定済みのRPCタイムアウトを使用します。

        Returns:
            tuple[StatusCode, int | None]: 書き込み結果のタプル。

            要素0 (StatusCode): コントローラーが返した結果ステータス。

            要素1 (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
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
        )

    def set_robot_pos_user(
        self,
        no: int,
        position: list[float],
        *,
        tool_no: int | None = None,
        frame_aux_no: int | None = None,
        aux: float | None = None,
        pos_config: dict[str, str | bool] | None = None,
        timeout: float | None = None,
    ) -> tuple[StatusCode, int | None]:
        """USER座標系の直交位置変数を書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position (list[float]): [x, y, z, rx, ry, rz]の順に並べた6要素の位置・姿勢。

            tool_no (int | None): ツール番号。省略時またはNoneの場合はYAML設定を使用します。

            frame_aux_no (int | None): フレーム補助番号。省略時またはNoneの場合はYAML設定を使用します。USERでは必須です。

            aux (float | None): 冗長軸の値。省略時またはNoneの場合はYAML設定を使用します。

            pos_config (dict[str, str | bool] | None): 姿勢設定の部分上書き。指定した項目だけを上書きします。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は設定済みのRPCタイムアウトを使用します。

        Returns:
            tuple[StatusCode, int | None]: 書き込み結果のタプル。

            要素0 (StatusCode): コントローラーが返した結果ステータス。

            要素1 (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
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
        )

    def set_robot_pos_tool(
        self,
        no: int,
        position: list[float],
        *,
        tool_no: int | None = None,
        frame_aux_no: int | None = None,
        aux: float | None = None,
        pos_config: dict[str, str | bool] | None = None,
        timeout: float | None = None,
    ) -> tuple[StatusCode, int | None]:
        """TOOL座標系の直交位置変数を書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position (list[float]): [x, y, z, rx, ry, rz]の順に並べた6要素の位置・姿勢。

            tool_no (int | None): ツール番号。省略時またはNoneの場合はYAML設定を使用します。

            frame_aux_no (int | None): フレーム補助番号。省略時またはNoneの場合はYAML設定を使用します。

            aux (float | None): 冗長軸の値。省略時またはNoneの場合はYAML設定を使用します。

            pos_config (dict[str, str | bool] | None): 姿勢設定の部分上書き。指定した項目だけを上書きします。

            timeout (float | None): RPCタイムアウト秒数。Noneの場合は設定済みのRPCタイムアウトを使用します。

        Returns:
            tuple[StatusCode, int | None]: 書き込み結果のタプル。

            要素0 (StatusCode): コントローラーが返した結果ステータス。

            要素1 (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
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
        )


_POS_CONFIG_ENUMS = {
    "side": PosConfigSide,
    "elbow": PosConfigElbow,
    "flip": PosConfigFlip,
    "r180": PosConfigAngle180,
    "t180": PosConfigAngle180,
    "s180": PosConfigAngle180,
}
_POS_CONFIG_KEYS = set(_POS_CONFIG_ENUMS) | {"ex1", "ex2"}


class _PosConfigValues(TypedDict):
    side: PosConfigSide
    elbow: PosConfigElbow
    flip: PosConfigFlip
    r180: PosConfigAngle180
    t180: PosConfigAngle180
    s180: PosConfigAngle180
    ex1: bool
    ex2: bool


class _RobotPosOperations:
    """ロボット位置変数の設定解決・検証と書き込みを担当します。

    Attributes:
        _owner (YNXClient): 設定値とサービスAPIを提供する所有クライアント。
    """

    def __init__(self, client: YNXClient) -> None:
        """処理を委譲するクライアントを保持します。

        Args:
            client (YNXClient): 設定値とサービスAPIを提供するクライアント。
        """
        self._owner = client

    @staticmethod
    def _integer(
        config: dict[str, object],
        name: str,
        override: int | None,
        required: bool,
    ) -> int | None:
        """整数設定をYAMLまたは呼び出し時の上書きから取得します。

        Args:
            config (dict[str, object]): ロボット位置変数のYAML設定。

            name (str): 取得する整数設定のキー。

            override (int | None): 呼び出し時の上書き値。Noneの場合はYAML設定を使います。

            required (bool): 値が未設定の場合にエラーとするかどうか。

        Returns:
            int | None: 検証済みの整数値。任意設定が未指定の場合はNoneです。
        """
        value = config.get(name) if override is None else override
        if value is None:
            if required:
                raise YNXError(
                    f"robot_pos_variable.{name} が未設定です。YAMLまたは引数で設定してください"
                )
            return None
        try:
            _int32(value, name)
        except YNXValidationError as exc:
            if override is not None:
                raise
            raise YNXError(
                f"robot_pos_variable.{name} はint32で指定してください。YAMLを修正してください"
            ) from exc
        return cast(int, value)

    @staticmethod
    def _pose(
        config: dict[str, object],
        override: dict[str, str | bool] | None,
        section="robot_pos_variable",
    ) -> PosConfig:
        """YAML設定と呼び出し時の部分上書きから姿勢設定を構築します。

        Args:
            config (dict[str, object]): ロボット位置変数のYAML設定。

            override (dict[str, str | bool] | None): 姿勢設定の部分上書き。Noneの場合はYAML設定を使います。

        Returns:
            PosConfig: enum設定と拡張フラグを含む姿勢設定。
        """
        source = config.get("pos_config", {})
        if not isinstance(source, dict) or set(source) - _POS_CONFIG_KEYS:
            raise YNXError(
                f"{section}.pos_config は有効な項目のマップで指定してください。YAMLを修正してください"
            )
        if override is not None and (
            not isinstance(override, dict) or set(override) - _POS_CONFIG_KEYS
        ):
            raise YNXValidationError("pos_config は有効な項目の辞書で指定してください")
        overrides = {} if override is None else override
        result: dict[str, object] = {}
        for key in _POS_CONFIG_ENUMS.keys() | {"ex1", "ex2"}:
            from_argument = key in overrides
            value = overrides[key] if from_argument else source.get(key)
            error = YNXValidationError if from_argument else YNXError
            label = (
                f"pos_config.{key}" if from_argument else f"{section}.pos_config.{key}"
            )
            fix = "" if from_argument else "。YAMLまたは引数を修正してください"
            if key in _POS_CONFIG_ENUMS:
                enum = _POS_CONFIG_ENUMS[key]
                if not isinstance(value, str) or value not in enum.__members__:
                    raise error(f"{label} は有効なenum名で指定してください{fix}")
                result[key] = enum[value]
            else:
                if type(value) is not bool:
                    raise error(f"{label} はboolで指定してください{fix}")
                result[key] = value
        return PosConfig(**cast(_PosConfigValues, result))

    def set(
        self,
        no: int,
        position_type: PositionType,
        position: list[int] | list[float],
        tool_no: int | None,
        frame_aux_no: int | None,
        aux: float | None,
        pos_config: dict[str, str | bool] | None,
        timeout: float | None,
    ) -> tuple[StatusCode, int | None]:
        """検証済みのロボット位置設定を変数APIへ書き込みます。

        Args:
            no (int): 書き込み先の位置変数番号。

            position_type (PositionType): 書き込む座標種別。

            position (list[int] | list[float]): パルス値または直交位置・姿勢のリスト。

            tool_no (int | None): ツール番号の呼び出し時上書き。

            frame_aux_no (int | None): フレーム補助番号の呼び出し時上書き。

            aux (float | None): 冗長軸値の呼び出し時上書き。

            pos_config (dict[str, str | bool] | None): 姿勢設定の呼び出し時部分上書き。

            timeout (float | None): RPCタイムアウト秒数の上書き。

        Returns:
            tuple[StatusCode, int | None]: 書き込み結果のタプル。

            要素0 (StatusCode): コントローラーが返した結果ステータス。

            要素1 (int | None): 応答timestamp。応答にtimestampがない場合はNoneです。
        """
        client = self._owner
        data, tool, frame = self._prepare(
            client._robot_pos_config,
            position_type,
            position,
            tool_no,
            frame_aux_no,
            aux,
            pos_config,
        )
        call = partial(
            client.variables_service.set_robot_pos_variable, frame_aux_no=frame
        )
        response = client._rpc(
            "ロボット位置変数設定",
            call,
            timeout=timeout,
            args=(no, position_type, data, tool),
        )
        return response.status, response.timestamp

    @staticmethod
    def _prepare(
        config, position_type, position, tool_no, frame_aux_no, aux, pos_config
    ):
        if not isinstance(config, dict):
            raise YNXError("robot_pos_variable をYAMLマップで追加してください")
        tool = _RobotPosOperations._integer(config, "tool_no", tool_no, True)
        frame = _RobotPosOperations._integer(
            config, "frame_aux_no", frame_aux_no, position_type == PositionType.USER
        )
        data: PulsePos | CartesianPos
        if position_type == PositionType.PULSE:
            data = PulsePos(cast(list[int], position))
        else:
            value = _redundant_aux(config, None, aux, "robot_pos_variable")
            data = CartesianPos(
                cast(list[float], position),
                value,
                _RobotPosOperations._pose(config, pos_config),
            )
        return data, tool, frame


def _redundant_aux(config, override, aux, section):
    enabled = config.get("use_redundant_axis") if override is None else override
    if type(enabled) is not bool:
        error = YNXValidationError if override is not None else YNXError
        raise error(f"{section}.use_redundant_axis はboolで設定してください")
    if not enabled and aux is not None:
        raise YNXValidationError("冗長軸が無効なためauxは指定できません")
    value = (config.get("aux") if aux is None else aux) if enabled else 0.0
    if type(value) is not float:
        error = YNXValidationError if aux is not None else YNXError
        raise error(
            "aux はfloatで指定してください。冗長軸使用時はYAMLまたは引数に設定してください"
        )
    return value


class _IncrementMoveOperations:
    def __init__(self, client):
        self._owner = client

    @staticmethod
    def _setting(config, name, override, validator):
        value = config.get(name) if override is None else override
        if value is None:
            raise YNXError(
                f"increment_move_set.{name} が未設定です。YAMLまたは引数で設定してください"
            )
        try:
            validator(value, name)
        except YNXValidationError as exc:
            if override is not None:
                raise
            raise YNXError(
                f"increment_move_set.{name} が不正です。YAMLを修正してください"
            ) from exc
        return value

    @staticmethod
    def _start_group(value, name):
        _uint32(value, name)
        if value > 31:
            raise YNXValidationError("group_no は0〜31で指定してください")

    def start(self, group_no, task_no, timeout):
        client = self._owner
        config = client._increment_move_config
        if not isinstance(config, dict):
            if group_no is None:
                raise YNXError("increment_move_set をYAMLマップで追加してください")
            config = {}
        group = self._setting(config, "group_no", group_no, self._start_group)
        call = partial(client.increment_service.start_increment_move, task_no=task_no)
        response = client._rpc(
            "増分移動Start",
            call,
            timeout=timeout,
            unknown_state="移動状態",
            args=(1 << group,),
            strict_status=True,
        )
        client._increment_move_task_no = response.task_no
        return response.status, response.timestamp, response.task_no

    def stop(self, timeout):
        client = self._owner
        if client._increment_move_task_no is None:
            raise YNXError("増分移動のタスク番号がありません")
        response = client._rpc(
            "増分移動Stop",
            client.increment_service.stop_increment_move,
            timeout=timeout,
            unknown_state="移動状態",
            args=(client._increment_move_task_no,),
            strict_status=True,
        )
        client._increment_move_task_no = None
        return response.status, response.timestamp

    def set(
        self,
        task_no,
        position_type,
        position,
        group_no,
        tool_no,
        operation_timeout,
        use_redundant_axis,
        aux,
        pos_config,
        frame_aux_no,
        timeout,
    ):
        client = self._owner
        if task_no is None:
            task_no = client._increment_move_task_no
        if task_no is None:
            raise YNXError("増分移動のタスク番号がありません")
        config = client._increment_move_config
        if not isinstance(config, dict):
            raise YNXError("increment_move_set をYAMLマップで追加してください")
        group = self._setting(config, "group_no", group_no, _uint32)
        tool = self._setting(config, "tool_no", tool_no, _uint32)
        operation = self._setting(
            config, "operation_timeout", operation_timeout, _increment_int32
        )
        if position_type == PositionType.PULSE:
            data = PulsePos(position)
        elif position_type == PositionType.ANGLE:
            data = AxesPos(position)
        else:
            value = _redundant_aux(
                config, use_redundant_axis, aux, "increment_move_set"
            )
            data = CartesianPos(
                position,
                value,
                _RobotPosOperations._pose(config, pos_config, "increment_move_set"),
            )
        request = IncrementMoveGroup(group, tool, position_type, data, frame_aux_no)
        response = client._rpc(
            "増分移動Set",
            client.increment_service.set_increment_move,
            timeout=timeout,
            unknown_state="書き込み結果または移動状態",
            args=(task_no, operation, [request]),
            strict_status=True,
        )
        return response.status, response.timestamp


class _ServoOperations:
    def __init__(self, client: YNXClient):
        self._owner = client

    def _wait_remote(self):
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

    def servo_on(self):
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
        return response.status, response.timestamp

    def servo_off(self):
        client = self._owner
        response = client._rpc(
            "サーボOFF", client.servo_service.power_off_servos, unknown_state=True
        )
        return response.status, response.timestamp


class _JobOperations:
    def __init__(self, client: YNXClient):
        self._owner = client
        self._last_job_start = None

    def start_job(self, job_name, line_no):
        client = self._owner
        response = client._rpc(
            "ジョブ開始", client.jobs_service.start_job, args=(job_name, line_no)
        )
        self._last_job_start = time.monotonic()
        return response.status, response.timestamp

    def wait_job_end(self, task_no, wait_time, timeout):
        client = self._owner
        if self._last_job_start is not None:
            deadline = self._last_job_start + 0.3
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(remaining)
        try:
            response = client.jobs_service.wait_for_job_end(
                task_no, wait_time, timeout=timeout
            )
        except YNXTransportError as exc:
            raise YNXError("ジョブ終了待機 の通信に失敗しました") from exc
        if response.status.code != 9:
            _check(response, "ジョブ終了待機")
        return response.status, response.timestamp
