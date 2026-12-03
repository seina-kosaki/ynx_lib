#!/usr/bin/env python3
"""AlarmControl型の簡潔なテスト - protobuf依存なし。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.client.types.common import StatusCode, Timestamp
from src.client.services.alarm_control import (
    ErrorItem,
    AlarmItem,
    GetAlarmErrorResponse,
    ClearAlarmErrorResponse,
    SetAlarmResponse,
)


def test_error_item():
    """ErrorItem の生成と属性アクセステスト。"""
    print("=" * 60)
    print("test_error_item")
    print("=" * 60)
    
    error = ErrorItem(
        code=110,
        message="servo_error",
        control_group=0,
        sub_code=1,
        sub_code_type="SUB_CODE_TYPE_00",
        sub_code_text="detail",
        date="2026/11/19",
    )
    
    assert error.code == 110
    assert error.message == "servo_error"
    assert error.control_group == 0
    assert error.sub_code == 1
    assert error.sub_code_type == "SUB_CODE_TYPE_00"
    assert error.sub_code_text == "detail"
    assert error.date == "2026/11/19"
    
    print("[OK] ErrorItem passed")
    return True


def test_alarm_item():
    """AlarmItem の生成と属性アクセステスト。"""
    print("\n" + "=" * 60)
    print("test_alarm_item")
    print("=" * 60)
    
    alarm = AlarmItem(
        code=4414,
        message="alarm",
        control_group=0,
        sub_code=2,
        sub_code_type="SUB_CODE_TYPE_01",
        sub_code_text="detail",
        optional_text="TASK#0",
        date="2026/11/19",
    )
    
    assert alarm.code == 4414
    assert alarm.message == "alarm"
    assert alarm.control_group == 0
    assert alarm.sub_code == 2
    assert alarm.sub_code_type == "SUB_CODE_TYPE_01"
    assert alarm.sub_code_text == "detail"
    assert alarm.optional_text == "TASK#0"
    assert alarm.date == "2026/11/19"
    
    print("[OK] AlarmItem passed")
    return True


def test_get_alarm_error_response():
    """GetAlarmErrorResponse の生成と分割代入テスト。"""
    print("\n" + "=" * 60)
    print("test_get_alarm_error_response")
    print("=" * 60)
    
    status = StatusCode(code=1, name="STATUS_SUCCESS")
    timestamp = Timestamp(time=123)
    errors = [
        ErrorItem(
            code=110,
            message="servo_error",
            control_group=0,
            sub_code=1,
            sub_code_type="SUB_CODE_TYPE_00",
            sub_code_text="detail",
            date="2026/11/19",
        )
    ]
    alarms = [
        AlarmItem(
            code=4414,
            message="alarm",
            control_group=0,
            sub_code=2,
            sub_code_type="SUB_CODE_TYPE_01",
            sub_code_text="detail",
            optional_text="TASK#0",
            date="2026/11/19",
        )
    ]
    
    response = GetAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
        errors=errors,
        alarms=alarms,
    )
    
    # Attribute access
    assert response.status.code == 1
    assert response.status.name == "STATUS_SUCCESS"
    assert response.timestamp.time == 123
    assert len(response.errors) == 1
    assert len(response.alarms) == 1
    
    # Tuple unpacking
    status_out, timestamp_out, errors_out, alarms_out = response
    
    assert isinstance(status_out, StatusCode)
    assert status_out.code == 1
    assert status_out.name == "STATUS_SUCCESS"
    
    assert isinstance(timestamp_out, Timestamp)
    assert timestamp_out.time == 123
    
    assert isinstance(errors_out, list)
    assert len(errors_out) == 1
    assert errors_out[0].code == 110
    
    assert isinstance(alarms_out, list)
    assert len(alarms_out) == 1
    assert alarms_out[0].code == 4414
    
    print("[OK] GetAlarmErrorResponse passed")
    return True


def test_clear_alarm_error_response():
    """ClearAlarmErrorResponse の生成と分割代入テスト。"""
    print("\n" + "=" * 60)
    print("test_clear_alarm_error_response")
    print("=" * 60)
    
    status = StatusCode(code=1, name="STATUS_SUCCESS")
    timestamp = Timestamp(time=124)
    
    response = ClearAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
    )
    
    # Attribute access
    assert response.status.code == 1
    assert response.timestamp.time == 124
    
    # Tuple unpacking
    status_out, timestamp_out = response
    
    assert isinstance(status_out, StatusCode)
    assert status_out.code == 1
    
    assert isinstance(timestamp_out, Timestamp)
    assert timestamp_out.time == 124
    
    print("[OK] ClearAlarmErrorResponse passed")
    return True


def test_clear_alarm_error_response_null_timestamp():
    """ClearAlarmErrorResponse の timestamp=None テスト。"""
    print("\n" + "=" * 60)
    print("test_clear_alarm_error_response_null_timestamp")
    print("=" * 60)
    
    status = StatusCode(code=1, name="STATUS_SUCCESS")
    timestamp = None
    
    response = ClearAlarmErrorResponse(
        status=status,
        timestamp=timestamp,
    )
    
    # Attribute access
    assert response.status.code == 1
    assert response.timestamp is None
    
    # Tuple unpacking
    status_out, timestamp_out = response
    
    assert isinstance(status_out, StatusCode)
    assert status_out.code == 1
    assert timestamp_out is None
    
    print("[OK] ClearAlarmErrorResponse with null timestamp passed")
    return True


def test_set_alarm_response():
    """SetAlarmResponse の生成と分割代入テスト。"""
    print("\n" + "=" * 60)
    print("test_set_alarm_response")
    print("=" * 60)
    
    status = StatusCode(code=1, name="STATUS_SUCCESS")
    timestamp = Timestamp(time=125)
    
    response = SetAlarmResponse(
        status=status,
        timestamp=timestamp,
    )
    
    # Attribute access
    assert response.status.code == 1
    assert response.timestamp.time == 125
    
    # Tuple unpacking
    status_out, timestamp_out = response
    
    assert isinstance(status_out, StatusCode)
    assert status_out.code == 1
    
    assert isinstance(timestamp_out, Timestamp)
    assert timestamp_out.time == 125
    
    print("[OK] SetAlarmResponse passed")
    return True


def test_immutability():
    """型の immutable 特性をテストする。"""
    print("\n" + "=" * 60)
    print("test_immutability")
    print("=" * 60)
    
    status = StatusCode(code=1, name="OK")
    
    try:
        status.code = 999
        print("[ERROR] status was mutable but should be frozen")
        return False
    except (FrozenInstanceError, AttributeError, TypeError):
        pass
    
    error = ErrorItem(
        code=100,
        message="error",
        control_group=0,
        sub_code=1,
        sub_code_type="TYPE",
        sub_code_text="text",
        date="2024/01/15",
    )
    
    try:
        error.code = 999
        print("[ERROR] error was mutable but should be frozen")
        return False
    except (FrozenInstanceError, AttributeError, TypeError):
        pass
    
    print("[OK] Immutability passed")
    return True


if __name__ == "__main__":
    results = []
    
    try:
        # Try to import FrozenInstanceError from dataclasses
        try:
            from dataclasses import FrozenInstanceError
        except ImportError:
            # Python <3.10 compatibility
            class FrozenInstanceError(Exception):
                pass
        
        results.append(test_error_item())
        results.append(test_alarm_item())
        results.append(test_get_alarm_error_response())
        results.append(test_clear_alarm_error_response())
        results.append(test_clear_alarm_error_response_null_timestamp())
        results.append(test_set_alarm_response())
        results.append(test_immutability())
    except Exception as e:
        print("[ERROR] Exception: {}".format(e))
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    print("\n" + "=" * 60)
    print("Result: {}/{} passed".format(sum(results), len(results)))
    print("=" * 60)
    
    sys.exit(0 if all(results) else 1)
