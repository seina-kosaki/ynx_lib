#!/usr/bin/env python3
"""型チェック結果を簡易確認するスクリプト。"""

import sys
from pathlib import Path

# srcを import可能にする
sys.path.insert(0, str(Path(__file__).resolve().parent))

# すべての型をインポートして型チェックをシミュレート
from src.client.types.common import StatusCode, Timestamp, APIResponse
from src.client.services.alarm_control import (
    ErrorItem,
    AlarmItem,
    GetAlarmErrorResponse,
    ClearAlarmErrorResponse,
    SetAlarmResponse,
)


def test_type_annotations() -> bool:
    """型注釈が正しく設定されていることを検証する。"""
    print("=" * 60)
    print("test_type_annotations")
    print("=" * 60)
    
    # StatusCode
    status: StatusCode = StatusCode(code=1, name="OK")
    assert isinstance(status.code, int)
    assert isinstance(status.name, str)
    print("[OK] StatusCode型注釈チェック合格")
    
    # Timestamp
    timestamp: Timestamp = Timestamp(time=1700000000000)
    assert isinstance(timestamp.time, int)
    print("[OK] Timestamp型注釈チェック合格")
    
    # Timestamp | None
    timestamp_or_none: Timestamp | None = None
    assert timestamp_or_none is None
    timestamp_or_none = Timestamp(time=1700000000000)
    assert isinstance(timestamp_or_none.time, int)
    print("[OK] Timestamp|None型注釈チェック合格")
    
    # ErrorItem
    error: ErrorItem = ErrorItem(
        code=100,
        message="error",
        control_group=0,
        sub_code=1,
        sub_code_type="TYPE",
        sub_code_text="text",
        date="2024/01/15 10:30:45",
    )
    assert isinstance(error.code, int)
    print("[OK] ErrorItem型注釈チェック合格")
    
    # AlarmItem
    alarm: AlarmItem = AlarmItem(
        code=8001,
        message="alarm",
        control_group=0,
        sub_code=0,
        sub_code_type="TYPE",
        sub_code_text="text",
        optional_text="TASK",
        date="2024/01/15 10:35:22",
    )
    assert isinstance(alarm.code, int)
    print("[OK] AlarmItem型注釈チェック合格")
    
    # GetAlarmErrorResponse
    response: GetAlarmErrorResponse = GetAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
        errors=[error],
        alarms=[alarm],
    )
    assert isinstance(response.status, StatusCode)
    assert isinstance(response.errors, list)
    assert isinstance(response.alarms, list)
    print("[OK] GetAlarmErrorResponse型注釈チェック合格")
    
    # ClearAlarmErrorResponse
    clear_response: ClearAlarmErrorResponse = ClearAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
    )
    assert isinstance(clear_response.status, StatusCode)
    print("[OK] ClearAlarmErrorResponse型注釈チェック合格")
    
    # SetAlarmResponse
    set_response: SetAlarmResponse = SetAlarmResponse(
        status=status,
        timestamp=timestamp,
    )
    assert isinstance(set_response.status, StatusCode)
    print("[OK] SetAlarmResponse型注釈チェック合格")
    
    return True


def test_response_typing() -> bool:
    """レスポンス型の分割代入における型整合性をテストする。"""
    print("\n" + "=" * 60)
    print("test_response_typing")
    print("=" * 60)
    
    status = StatusCode(code=1, name="OK")
    timestamp = Timestamp(time=1700000000000)
    errors = [
        ErrorItem(
            code=100,
            message="error",
            control_group=0,
            sub_code=1,
            sub_code_type="TYPE",
            sub_code_text="text",
            date="2024/01/15 10:30:45",
        )
    ]
    alarms = [
        AlarmItem(
            code=8001,
            message="alarm",
            control_group=0,
            sub_code=0,
            sub_code_type="TYPE",
            sub_code_text="text",
            optional_text="TASK",
            date="2024/01/15 10:35:22",
        )
    ]
    
    # GetAlarmErrorResponse の型チェック
    response: GetAlarmErrorResponse = GetAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
        errors=errors,
        alarms=alarms,
    )
    status_out: StatusCode
    timestamp_out: Timestamp | None
    errors_out: list[ErrorItem]
    alarms_out: list[AlarmItem]
    
    status_out, timestamp_out, errors_out, alarms_out = response
    assert isinstance(status_out, StatusCode)
    assert timestamp_out is None or isinstance(timestamp_out, Timestamp)
    assert isinstance(errors_out, list)
    assert isinstance(alarms_out, list)
    print("[OK] GetAlarmErrorResponse分割代入型チェック合格")
    
    # ClearAlarmErrorResponse の型チェック
    clear_response: ClearAlarmErrorResponse = ClearAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
    )
    status_clear: StatusCode
    timestamp_clear: Timestamp | None
    
    status_clear, timestamp_clear = clear_response
    assert isinstance(status_clear, StatusCode)
    assert timestamp_clear is None or isinstance(timestamp_clear, Timestamp)
    print("[OK] ClearAlarmErrorResponse分割代入型チェック合格")
    
    # SetAlarmResponse の型チェック
    set_response: SetAlarmResponse = SetAlarmResponse(
        status=status,
        timestamp=timestamp,
    )
    status_set: StatusCode
    timestamp_set: Timestamp | None
    
    status_set, timestamp_set = set_response
    assert isinstance(status_set, StatusCode)
    assert timestamp_set is None or isinstance(timestamp_set, Timestamp)
    print("[OK] SetAlarmResponse分割代入型チェック合格")
    
    return True


def test_method_signatures() -> bool:
    """__iter__メソッドが正しく実装されていることをテストする。"""
    print("\n" + "=" * 60)
    print("test_method_signatures")
    print("=" * 60)
    
    status = StatusCode(code=1, name="OK")
    timestamp = Timestamp(time=1700000000000)
    errors: list[ErrorItem] = []
    alarms: list[AlarmItem] = []
    
    # GetAlarmErrorResponse.__iter__
    response = GetAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
        errors=errors,
        alarms=alarms,
    )
    assert hasattr(response, "__iter__"), "GetAlarmErrorResponse missing __iter__"
    iter_result = iter(response)
    assert iter_result is not None
    print("[OK] GetAlarmErrorResponse.__iter__ メソッド存在チェック合格")
    
    # ClearAlarmErrorResponse.__iter__
    clear_response = ClearAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
    )
    assert hasattr(clear_response, "__iter__"), "ClearAlarmErrorResponse missing __iter__"
    iter_result = iter(clear_response)
    assert iter_result is not None
    print("[OK] ClearAlarmErrorResponse.__iter__ メソッド存在チェック合格")
    
    # SetAlarmResponse.__iter__
    set_response = SetAlarmResponse(
        status=status,
        timestamp=timestamp,
    )
    assert hasattr(set_response, "__iter__"), "SetAlarmResponse missing __iter__"
    iter_result = iter(set_response)
    assert iter_result is not None
    print("[OK] SetAlarmResponse.__iter__ メソッド存在チェック合格")
    
    return True


if __name__ == "__main__":
    results = []
    
    try:
        results.append(test_type_annotations())
        results.append(test_response_typing())
        results.append(test_method_signatures())
    except Exception as e:
        print("[ERROR] Exception occurred: {}".format(e))
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    print("\n" + "=" * 60)
    print("Result: {}/{} passed".format(sum(results), len(results)))
    print("=" * 60)
    
    sys.exit(0 if all(results) else 1)
