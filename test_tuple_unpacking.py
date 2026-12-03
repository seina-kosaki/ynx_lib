#!/usr/bin/env python3
"""分割代入（タプルアンパック）が正常に動作することを簡易テストする。"""

import sys
from pathlib import Path

# srcを import可能にする
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.client.types.common import StatusCode, Timestamp, APIResponse
from src.client.services.alarm_control import (
    ErrorItem,
    AlarmItem,
    GetAlarmErrorResponse,
    ClearAlarmErrorResponse,
    SetAlarmResponse,
)


def test_get_alarm_error_response_tuple_unpacking():
    """GetAlarmErrorResponse の分割代入をテストする。"""
    print("=" * 60)
    print("test_get_alarm_error_response_tuple_unpacking")
    print("=" * 60)
    
    # テストデータを構築
    status = StatusCode(code=1, name="OK")
    timestamp = Timestamp(time=1700000000000)
    errors = [
        ErrorItem(
            code=100,
            message="error1",
            control_group=0,
            sub_code=1,
            sub_code_type="TYPE_A",
            sub_code_text="detail1",
            date="2024/01/15 10:30:45",
        )
    ]
    alarms = [
        AlarmItem(
            code=8001,
            message="alarm1",
            control_group=0,
            sub_code=0,
            sub_code_type="USER",
            sub_code_text="custom",
            optional_text="TASK_001",
            date="2024/01/15 10:35:22",
        )
    ]
    
    # GetAlarmErrorResponse を構築
    response = GetAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
        errors=errors,
        alarms=alarms,
    )
    
    # 分割代入テスト
    try:
        status_out, timestamp_out, errors_out, alarms_out = response
        print("[OK] unpacking: status={}, timestamp={}".format(status_out, timestamp_out))
        print("  - errors: {} items".format(len(errors_out)))
        print("  - alarms: {} items".format(len(alarms_out)))
        
        # 型チェック
        assert isinstance(status_out, StatusCode), "status type error: {}".format(type(status_out))
        assert isinstance(timestamp_out, Timestamp) or timestamp_out is None, \
            "timestamp type error: {}".format(type(timestamp_out))
        assert isinstance(errors_out, list), "errors type error: {}".format(type(errors_out))
        assert isinstance(alarms_out, list), "alarms type error: {}".format(type(alarms_out))
        
        print("[OK] type check passed")
        return True
    except Exception as e:
        print("[NG] unpacking failed: {}".format(e))
        import traceback
        traceback.print_exc()
        return False


def test_clear_alarm_error_response_tuple_unpacking():
    """ClearAlarmErrorResponse の分割代入をテストする。"""
    print("\n" + "=" * 60)
    print("test_clear_alarm_error_response_tuple_unpacking")
    print("=" * 60)
    
    status = StatusCode(code=1, name="OK")
    timestamp = Timestamp(time=1700000000001)
    
    response = ClearAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
    )
    
    # 分割代入テスト
    try:
        status_out, timestamp_out = response
        print("[OK] unpacking: status={}, timestamp={}".format(status_out, timestamp_out))
        
        # 型チェック
        assert isinstance(status_out, StatusCode), "status type error: {}".format(type(status_out))
        assert isinstance(timestamp_out, Timestamp) or timestamp_out is None, \
            "timestamp type error: {}".format(type(timestamp_out))
        
        print("[OK] type check passed")
        return True
    except Exception as e:
        print("[NG] unpacking failed: {}".format(e))
        import traceback
        traceback.print_exc()
        return False


def test_set_alarm_response_tuple_unpacking():
    """SetAlarmResponse の分割代入をテストする。"""
    print("\n" + "=" * 60)
    print("test_set_alarm_response_tuple_unpacking")
    print("=" * 60)
    
    status = StatusCode(code=1, name="OK")
    timestamp = Timestamp(time=1700000000002)
    
    response = SetAlarmResponse(
        status=status,
        timestamp=timestamp,
    )
    
    # 分割代入テスト
    try:
        status_out, timestamp_out = response
        print("[OK] unpacking: status={}, timestamp={}".format(status_out, timestamp_out))
        
        # 型チェック
        assert isinstance(status_out, StatusCode), "status type error: {}".format(type(status_out))
        assert isinstance(timestamp_out, Timestamp) or timestamp_out is None, \
            "timestamp type error: {}".format(type(timestamp_out))
        
        print("[OK] type check passed")
        return True
    except Exception as e:
        print("[NG] unpacking failed: {}".format(e))
        import traceback
        traceback.print_exc()
        return False


def test_null_timestamp():
    """timestamp が None の場合の分割代入をテストする。"""
    print("\n" + "=" * 60)
    print("test_null_timestamp")
    print("=" * 60)
    
    status = StatusCode(code=1, name="OK")
    timestamp = None  # None の場合
    
    response = ClearAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
    )
    
    # 分割代入テスト
    try:
        status_out, timestamp_out = response
        print("[OK] unpacking: status={}, timestamp={}".format(status_out, timestamp_out))
        
        # 型チェック
        assert isinstance(status_out, StatusCode), "status type error: {}".format(type(status_out))
        assert timestamp_out is None, "timestamp should be None: {}".format(timestamp_out)
        
        print("[OK] type check passed")
        return True
    except Exception as e:
        print("[NG] unpacking failed: {}".format(e))
        import traceback
        traceback.print_exc()
        return False


def test_immutable():
    """型が immutable であることをテストする。"""
    print("\n" + "=" * 60)
    print("test_immutable")
    print("=" * 60)
    
    status = StatusCode(code=1, name="OK")
    
    try:
        status.code = 999
        print("[NG] immutable check failed: code was modifiable")
        return False
    except (AttributeError, ValueError, TypeError) as e:
        print("[OK] immutable check passed: {}".format(type(e).__name__))
        return True


if __name__ == "__main__":
    results = []
    
    results.append(test_get_alarm_error_response_tuple_unpacking())
    results.append(test_clear_alarm_error_response_tuple_unpacking())
    results.append(test_set_alarm_response_tuple_unpacking())
    results.append(test_null_timestamp())
    results.append(test_immutable())
    
    print("\n" + "=" * 60)
    print("Result: {}/{} passed".format(sum(results), len(results)))
    print("=" * 60)
    
    sys.exit(0 if all(results) else 1)
