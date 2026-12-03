#!/usr/bin/env python3
"""AlarmControl APIのテスト - 既存テストコード互換性確認。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.client import rcs_client
from src.client.types.common import StatusCode, Timestamp
from src.client.services.alarm_control import (
    ErrorItem,
    AlarmItem,
    GetAlarmErrorResponse,
    ClearAlarmErrorResponse,
    SetAlarmResponse,
)


class FakeAlarmServiceStub:
    """AlarmControlServiceStubのテスト用代替。"""

    def __init__(self) -> None:
        self.get_response = rcs_client.alarm_api_pb2.GetAlarmErrorResponse(
            status=1,
            timestamp=rcs_client.timestamp_pb2.Timestamp(time=123),
            errors=[
                rcs_client.alarm_api_pb2.Error(
                    code=110,
                    message="servo_error",
                    control_group=0,
                    sub_code=1,
                    sub_code_type=1,
                    sub_code_text="detail",
                    date="2026/11/19",
                )
            ],
            alarms=[
                rcs_client.alarm_api_pb2.Alarm(
                    code=4414,
                    message="alarm",
                    control_group=0,
                    sub_code=2,
                    sub_code_type=2,
                    sub_code_text="detail",
                    optional_text="TASK#0",
                    date="2026/11/19",
                )
            ],
        )
        self.clear_response = rcs_client.alarm_api_pb2.ClearAlarmErrorResponse(
            status=1,
            timestamp=rcs_client.timestamp_pb2.Timestamp(time=124),
        )
        self.set_response = rcs_client.alarm_api_pb2.SetAlarmResponse(
            status=1,
            timestamp=rcs_client.timestamp_pb2.Timestamp(time=125),
        )

    def GetAlarmError(self, request, timeout=None):
        return self.get_response

    def ClearAlarmError(self, request, timeout=None):
        return self.clear_response

    def SetAlarm(self, request, timeout=None):
        return self.set_response


def test_get_alarm_error_basic():
    """GetAlarmErrorResponse の基本機能テスト。"""
    print("=" * 60)
    print("test_get_alarm_error_basic")
    print("=" * 60)
    
    api = object.__new__(rcs_client.AlarmControlAPI)
    stub = FakeAlarmServiceStub()
    api.stub = stub
    
    response = api.get_alarm_error(timeout=2.5)
    
    assert isinstance(response, GetAlarmErrorResponse)
    assert response.status.code == 1
    assert response.status.name == "STATUS_SUCCESS"
    assert response.timestamp.time == 123
    print("[OK] GetAlarmErrorResponse basic check passed")
    return True


def test_get_alarm_error_tuple_unpacking():
    """GetAlarmErrorResponse の分割代入テスト。"""
    print("\n" + "=" * 60)
    print("test_get_alarm_error_tuple_unpacking")
    print("=" * 60)
    
    api = object.__new__(rcs_client.AlarmControlAPI)
    stub = FakeAlarmServiceStub()
    api.stub = stub
    
    # 分割代入で受け取る
    status, timestamp, errors, alarms = api.get_alarm_error(timeout=2.5)
    
    assert isinstance(status, StatusCode)
    assert status.code == 1
    assert status.name == "STATUS_SUCCESS"
    
    assert isinstance(timestamp, Timestamp) or timestamp is None
    assert timestamp.time == 123
    
    assert isinstance(errors, list)
    assert len(errors) == 1
    assert errors[0].code == 110
    assert errors[0].message == "servo_error"
    
    assert isinstance(alarms, list)
    assert len(alarms) == 1
    assert alarms[0].code == 4414
    assert alarms[0].message == "alarm"
    assert alarms[0].optional_text == "TASK#0"
    
    print("[OK] GetAlarmErrorResponse tuple unpacking passed")
    return True


def test_clear_alarm_error_tuple_unpacking():
    """ClearAlarmErrorResponse の分割代入テスト。"""
    print("\n" + "=" * 60)
    print("test_clear_alarm_error_tuple_unpacking")
    print("=" * 60)
    
    api = object.__new__(rcs_client.AlarmControlAPI)
    stub = FakeAlarmServiceStub()
    api.stub = stub
    
    # 分割代入で受け取る
    status, timestamp = api.clear_alarm_error()
    
    assert isinstance(status, StatusCode)
    assert status.code == 1
    assert status.name == "STATUS_SUCCESS"
    
    assert isinstance(timestamp, Timestamp) or timestamp is None
    assert timestamp.time == 124
    
    print("[OK] ClearAlarmErrorResponse tuple unpacking passed")
    return True


def test_clear_alarm_error_null_timestamp():
    """ClearAlarmErrorResponse の timestamp=None テスト。"""
    print("\n" + "=" * 60)
    print("test_clear_alarm_error_null_timestamp")
    print("=" * 60)
    
    api = object.__new__(rcs_client.AlarmControlAPI)
    stub = FakeAlarmServiceStub()
    api.stub = stub
    
    # timestamp を None にする
    stub.clear_response.ClearField("timestamp")
    
    # 分割代入で受け取る
    status, timestamp = api.clear_alarm_error()
    
    assert isinstance(status, StatusCode)
    assert status.code == 1
    
    assert timestamp is None, "timestamp should be None but got {}".format(timestamp)
    
    print("[OK] ClearAlarmErrorResponse with null timestamp passed")
    return True


def test_set_alarm_tuple_unpacking():
    """SetAlarmResponse の分割代入テスト。"""
    print("\n" + "=" * 60)
    print("test_set_alarm_tuple_unpacking")
    print("=" * 60)
    
    api = object.__new__(rcs_client.AlarmControlAPI)
    stub = FakeAlarmServiceStub()
    api.stub = stub
    
    # 分割代入で受け取る
    status, timestamp = api.set_alarm(8000, "x" * 32, 255, timeout=1.0)
    
    assert isinstance(status, StatusCode)
    assert status.code == 1
    assert status.name == "STATUS_SUCCESS"
    
    assert isinstance(timestamp, Timestamp) or timestamp is None
    assert timestamp.time == 125
    
    print("[OK] SetAlarmResponse tuple unpacking passed")
    return True


def test_response_attribute_access():
    """レスポンス型の属性アクセステスト。"""
    print("\n" + "=" * 60)
    print("test_response_attribute_access")
    print("=" * 60)
    
    api = object.__new__(rcs_client.AlarmControlAPI)
    stub = FakeAlarmServiceStub()
    api.stub = stub
    
    response = api.get_alarm_error()
    
    # 属性アクセス
    assert response.status.code == 1
    assert response.status.name == "STATUS_SUCCESS"
    assert response.timestamp.time == 123
    assert len(response.errors) == 1
    assert len(response.alarms) == 1
    
    # ErrorItem 属性
    error = response.errors[0]
    assert error.code == 110
    assert error.message == "servo_error"
    assert error.control_group == 0
    assert error.sub_code == 1
    assert error.sub_code_type == "SUB_CODE_TYPE_00"
    assert error.sub_code_text == "detail"
    
    # AlarmItem 属性
    alarm = response.alarms[0]
    assert alarm.code == 4414
    assert alarm.message == "alarm"
    assert alarm.control_group == 0
    assert alarm.sub_code == 2
    assert alarm.optional_text == "TASK#0"
    assert alarm.sub_code_type == "SUB_CODE_TYPE_01"
    
    print("[OK] Response attribute access passed")
    return True


if __name__ == "__main__":
    results = []
    
    try:
        results.append(test_get_alarm_error_basic())
        results.append(test_get_alarm_error_tuple_unpacking())
        results.append(test_clear_alarm_error_tuple_unpacking())
        results.append(test_clear_alarm_error_null_timestamp())
        results.append(test_set_alarm_tuple_unpacking())
        results.append(test_response_attribute_access())
    except Exception as e:
        print("[ERROR] Exception: {}".format(e))
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    print("\n" + "=" * 60)
    print("Result: {}/{} passed".format(sum(results), len(results)))
    print("=" * 60)
    
    sys.exit(0 if all(results) else 1)
