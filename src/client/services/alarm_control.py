import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import grpc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from gen import alarm_api_pb2, alarm_api_pb2_grpc

from ..exceptions import YNXTransportError, YNXValidationError
from ..types.common import APIResponse, StatusCode


@dataclass(frozen=True)
class ErrorItem:
    """コントローラーが返すエラー情報。

    Attributes:
        code (int): エラーコード。

        message (str): エラーメッセージ。

        control_group (int): 制御グループ番号。

        sub_code (int): サブコード。

        sub_code_type (str): Error.SubCodeTypeのenum名。未知の値はUNKNOWN_<番号>。

        sub_code_text (str): サブコード説明テキスト。

        date (str): エラー発生日時（yyyy/mm/dd hh:mm:ss 形式）。
            コントローラーが返した文字列をそのまま保持し、日時変換はしない。
    """

    code: int
    message: str
    control_group: int
    sub_code: int
    sub_code_type: str
    sub_code_text: str
    date: str


@dataclass(frozen=True)
class AlarmItem:
    """コントローラーが返すアラーム情報。

    Attributes:
        code (int): アラームコード。

        message (str): アラームメッセージ。

        control_group (int): 制御グループ番号。

        sub_code (int): サブコード。

        sub_code_type (str): Alarm.SubCodeTypeのenum名。未知の値はUNKNOWN_<番号>。

        sub_code_text (str): サブコード説明テキスト。

        optional_text (str): オプションテキスト（タスク番号など）。

        date (str): アラーム発生日時（yyyy/mm/dd hh:mm:ss 形式）。
            コントローラーが返した文字列をそのまま保持し、日時変換はしない。
    """

    code: int
    message: str
    control_group: int
    sub_code: int
    sub_code_type: str
    sub_code_text: str
    optional_text: str
    date: str


@dataclass(frozen=True)
class GetAlarmErrorResponse(APIResponse):
    """エラーとアラームの一覧を含むAlarmControl応答。

    分割代入で (status, timestamp, errors, alarms) の順序で受け取り可能。

    Attributes:
        status (StatusCode): 応答ステータス。codeはコントローラーのstatus番号、
            nameはGetAlarmErrorResponse.Statusのenum名。
            未知の番号はUNKNOWN_STATUS_<番号>という名前で保持する。

        timestamp (int | None): 応答時刻（ミリ秒単位のUNIX時刻または
            コントローラー内部時刻）。timestamp未設定時はNone。

        errors (list[ErrorItem]): 応答のerrorsを順序どおりに格納した一覧。
            各項目の内容はErrorItemを参照。項目がなければ空リスト。

        alarms (list[AlarmItem]): 応答のalarmsを順序どおりに格納した一覧。
            各項目の内容はAlarmItemを参照。項目がなければ空リスト。
    """

    errors: list[ErrorItem]
    alarms: list[AlarmItem]

    def __iter__(
        self,
    ) -> Iterator[StatusCode | int | None | list[ErrorItem] | list[AlarmItem]]:
        """応答の各フィールドを分割代入用に返す。

        Returns:
            Iterator[StatusCode | int | None | list[ErrorItem] | list[AlarmItem]]:
                status、timestamp、errors、alarmsの順に返すイテレーター。
                各位置の型はそれぞれの属性の型と同じ。
        """
        return iter((self.status, self.timestamp, self.errors, self.alarms))


@dataclass(frozen=True)
class ClearAlarmErrorResponse(APIResponse):
    """アラームクリア結果を含むAlarmControl応答。

    分割代入で (status, timestamp) の順序で受け取り可能。

    Attributes:
        status (StatusCode): クリア結果。codeはコントローラーのstatus番号、
            nameはClearAlarmErrorResponse.Statusのenum名。
            未知の番号はUNKNOWN_STATUS_<番号>という名前で保持する。

        timestamp (int | None): 応答時刻（ミリ秒単位のUNIX時刻または
            コントローラー内部時刻）。timestamp未設定時はNone。
    """

    def __iter__(self) -> Iterator[StatusCode | int | None]:
        """応答メタデータを分割代入用に返す。

        Returns:
            Iterator[StatusCode | int | None]: status、timestampの順に返す
                イテレーター。各位置の型はそれぞれの属性の型と同じ。
        """
        return iter((self.status, self.timestamp))


@dataclass(frozen=True)
class SetAlarmResponse(APIResponse):
    """アラーム設定結果を含むAlarmControl応答。

    分割代入で (status, timestamp) の順序で受け取り可能。

    Attributes:
        status (StatusCode): 設定結果。codeはコントローラーのstatus番号、
            nameはSetAlarmResponse.Statusのenum名。
            未知の番号はUNKNOWN_STATUS_<番号>という名前で保持する。

        timestamp (int | None): 応答時刻（ミリ秒単位のUNIX時刻または
            コントローラー内部時刻）。timestamp未設定時はNone。
    """

    def __iter__(self) -> Iterator[StatusCode | int | None]:
        """応答メタデータを分割代入用に返す。

        Returns:
            Iterator[StatusCode | int | None]: status、timestampの順に返す
                イテレーター。各位置の型はそれぞれの属性の型と同じ。
        """
        return iter((self.status, self.timestamp))


def _alarm_enum_name(value: int, enum_type: Any) -> str:
    """AlarmControl enum値を名前へ変換する。

    Args:
        value: コントローラーが返したenum値。
        enum_type: Nameメソッドを持つ生成済みprotobufのenumラッパー。

    Returns:
        str: enum名。未知の値の場合はUNKNOWN_<番号>。
    """
    try:
        return enum_type.Name(value)
    except ValueError:
        return f"UNKNOWN_{value}"


def _alarm_status(status: int, enum_type: Any) -> StatusCode:
    """AlarmControl status番号を名前付き公開型へ変換する。

    Args:
        status: コントローラーが返したstatus番号。
        enum_type: 対応するprotobuf応答のStatus enumラッパー。

    Returns:
        StatusCode: codeに元の番号、nameにenum名を保持したステータス。
            未知の番号の場合、nameはUNKNOWN_STATUS_<番号>。
    """
    name = _alarm_enum_name(status, enum_type)
    if name.startswith("UNKNOWN_"):
        name = f"UNKNOWN_STATUS_{status}"

    return StatusCode(code=status, name=name)


def _validate_alarm_timeout(timeout: float | None) -> None:
    """AlarmControlの通信timeout型を検証する。"""
    if timeout is not None and (
        isinstance(timeout, bool) or not isinstance(timeout, (int, float))
    ):
        raise YNXValidationError("timeout は数値またはNoneで指定してください")


def _call_alarm_rpc(
    method_name: str, rpc: Any, request: Any, timeout: float | None
) -> Any:
    """AlarmControl RPCを実行し、gRPC例外を日本語の通信例外に変換する。"""
    try:
        return rpc(request, timeout=timeout)
    except grpc.RpcError as exc:
        status = exc.code()
        status_name = status.name if status is not None else None
        status_code = status.value[0] if status is not None else None
        details = exc.details()
        status_description = (
            f"{status_name} ({status_code})" if status_name is not None else "不明"
        )
        message = (
            f"AlarmControlService.{method_name} のgRPC通信に失敗しました"
            f"（{status_description}）。"
        )
        if details:
            message += f" 詳細: {details}"
        raise YNXTransportError(
            message,
            api_name=f"AlarmControlService.{method_name}",
            grpc_status_name=status_name,
            grpc_status_code=status_code,
            details=details,
        ) from exc


def _alarm_timestamp(response: Any) -> int | None:
    """AlarmControl応答のtimestamp値を取り出す。

    Args:
        response: timestampフィールドを持つ生成済みprotobuf応答。

    Returns:
        int | None: timestamp.timeの値（ミリ秒単位）を変換せずに返す。
            timestampフィールドが未設定の場合はNone。
    """
    if not response.HasField("timestamp"):
        return None

    return response.timestamp.time


class AlarmControlAPI:
    """ロボットコントローラーのアラームを制御するAPI。

    コントローラーが返す失敗statusも通常の応答として返す。
    入力検証の失敗とgRPC通信の失敗は例外で通知する。

    Attributes:
        stub: channelに接続するAlarmControlServiceStub。
    """

    def __init__(self, channel: grpc.Channel) -> None:
        """APIのstubを初期化する。

        Args:
            channel (grpc.Channel): コントローラーへのgRPC通信チャネル。

        """
        self.stub = alarm_api_pb2_grpc.AlarmControlServiceStub(channel)

    def clear_alarm_error(
        self, timeout: float | None = None
    ) -> ClearAlarmErrorResponse:
        """アラームエラーをクリアする。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            ClearAlarmErrorResponse: status (StatusCode)にクリア結果の番号と
                enum名、timestamp (int | None)に応答時刻（ミリ秒）を格納。
                timestamp未設定時はNone。分割代入順は(status, timestamp)。

        Raises:
            YNXValidationError: timeoutが数値またはNoneでない場合。
            YNXTransportError: gRPC通信に失敗した場合。
        """
        _validate_alarm_timeout(timeout)
        request = alarm_api_pb2.ClearAlarmErrorRequest()
        response = _call_alarm_rpc(
            "ClearAlarmError", self.stub.ClearAlarmError, request, timeout
        )

        return ClearAlarmErrorResponse(
            status=_alarm_status(
                response.status,
                alarm_api_pb2.ClearAlarmErrorResponse.Status,
            ),
            timestamp=_alarm_timestamp(response),
        )

    def get_alarm_error(
        self, timeout: float | None = None
    ) -> GetAlarmErrorResponse:
        """アラームエラー情報を取得する。

        Args:
            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            GetAlarmErrorResponse: 次のフィールドを持つ応答。

                status (StatusCode): 取得結果の番号とenum名。

                timestamp (int | None): 応答時刻（ミリ秒）。未設定時はNone。

                errors (list[ErrorItem]): エラーの一覧。項目がなければ空リスト。

                alarms (list[AlarmItem]): アラームの一覧。項目がなければ空リスト。

                各項目のフィールドはErrorItemとAlarmItemを参照。
                分割代入順は(status, timestamp, errors, alarms)。

        Raises:
            YNXValidationError: timeoutが数値またはNoneでない場合。
            YNXTransportError: gRPC通信に失敗した場合。
        """
        _validate_alarm_timeout(timeout)
        request = alarm_api_pb2.GetAlarmErrorRequest()
        response = _call_alarm_rpc(
            "GetAlarmError", self.stub.GetAlarmError, request, timeout
        )

        errors = [
            ErrorItem(
                code=error.code,
                message=error.message,
                control_group=error.control_group,
                sub_code=error.sub_code,
                sub_code_type=_alarm_enum_name(
                    error.sub_code_type, alarm_api_pb2.Error.SubCodeType
                ),
                sub_code_text=error.sub_code_text,
                date=error.date,
            )
            for error in response.errors
        ]
        alarms = [
            AlarmItem(
                code=alarm.code,
                message=alarm.message,
                control_group=alarm.control_group,
                sub_code=alarm.sub_code,
                sub_code_type=_alarm_enum_name(
                    alarm.sub_code_type, alarm_api_pb2.Alarm.SubCodeType
                ),
                sub_code_text=alarm.sub_code_text,
                optional_text=alarm.optional_text,
                date=alarm.date,
            )
            for alarm in response.alarms
        ]

        return GetAlarmErrorResponse(
            errors=errors,
            alarms=alarms,
            status=_alarm_status(
                response.status,
                alarm_api_pb2.GetAlarmErrorResponse.Status,
            ),
            timestamp=_alarm_timestamp(response),
        )

    def set_alarm(
        self,
        alarm_code: int,
        alarm_message: str,
        sub_code: int,
        timeout: float | None = None,
    ) -> SetAlarmResponse:
        """ロボットコントローラーにアラームを設定する。

        Args:
            alarm_code (int): 8000〜8999のアラームコード。

            alarm_message (str): UTF-8で32バイト以下のアラームメッセージ。

            sub_code (int): 0〜255のサブコード。

            timeout (float | None): gRPC通信のタイムアウト秒数。Noneの場合は無制限。

        Returns:
            SetAlarmResponse: status (StatusCode)に設定結果の番号とenum名、
                timestamp (int | None)に応答時刻（ミリ秒）を格納。
                timestamp未設定時はNone。分割代入順は(status, timestamp)。

        Raises:
            YNXValidationError: 引数の型または値が仕様に適合しない場合。
            YNXTransportError: gRPC通信に失敗した場合。
        """
        if type(alarm_code) is not int:
            raise YNXValidationError("alarm_code はint型で指定してください")
        if not 8000 <= alarm_code <= 8999:
            raise YNXValidationError(
                "alarm_code は8000〜8999の範囲で指定してください"
            )
        if not isinstance(alarm_message, str):
            raise YNXValidationError("alarm_message はstr型で指定してください")
        try:
            message_size = len(alarm_message.encode("utf-8"))
        except UnicodeEncodeError as exc:
            raise YNXValidationError(
                "alarm_message はUTF-8で表現できる文字列にしてください"
            ) from exc
        if message_size > 32:
            raise YNXValidationError(
                "alarm_message はUTF-8で32バイト以下にしてください"
            )
        if type(sub_code) is not int:
            raise YNXValidationError("sub_code はint型で指定してください")
        if not 0 <= sub_code <= 255:
            raise YNXValidationError("sub_code は0〜255の範囲で指定してください")
        _validate_alarm_timeout(timeout)

        request = alarm_api_pb2.SetAlarmRequest(
            alarm_code=alarm_code,
            alarm_message=alarm_message,
            sub_code=sub_code,
        )
        response = _call_alarm_rpc(
            "SetAlarm", self.stub.SetAlarm, request, timeout
        )

        return SetAlarmResponse(
            status=_alarm_status(
                response.status,
                alarm_api_pb2.SetAlarmResponse.Status,
            ),
            timestamp=_alarm_timestamp(response),
        )
