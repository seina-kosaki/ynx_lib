import inspect
import re
from importlib import import_module
from unittest.mock import Mock

import pytest

from src.client.services.target_control import JointSpeedAttr, LinearSpeedAttr
from src.client.services import alarm_control
from src.client.types.common import StatusCode
from src.client.types.position import PositionType, PulsePos, TorqueUnit
from src.test.test_common_response_unit import EXPECTED


SERVICES = {
    "alarm_control": ("AlarmControlAPI", "alarm_api_pb2"),
    "increment_move": ("IncrementMoveAPI", "motion_api_pb2"),
    "io": ("IOServiceAPI", "io_api_pb2"),
    "job_control": ("JobControlAPI", "job_control_pb2"),
    "motion_control": ("MotionControlAPI", "motion_api_pb2"),
    "realtime_monitor": ("RealtimeMonitorAPI", "realtime_monitor_pb2"),
    "servo_power_control": ("ServoPowerControlAPI", "motion_api_pb2"),
    "system_info": ("SystemInfoAPI", "system_info_pb2"),
    "target_control": ("TargetControlAPI", "motion_api_pb2"),
    "variable": ("VariableAPI", "variable_api_pb2"),
}


def method_name(rpc):
    if rpc == "JobStart":
        return "start_job"
    first = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", rpc)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", first).lower()


def arguments(method, rpc):
    result = {}
    for name, parameter in inspect.signature(method).parameters.items():
        if parameter.default is not inspect.Parameter.empty:
            continue
        if name in ("addresses", "writes", "requests"):
            result[name] = []
        elif name == "job_name":
            result[name] = "TEST"
        elif name == "alarm_message":
            result[name] = "test"
        elif name == "alarm_code":
            result[name] = 8000
        elif name in ("position_type", "pos_type"):
            result[name] = PositionType.PULSE
        elif name in ("position", "target"):
            result[name] = PulsePos([1])
        elif name == "unit_type":
            result[name] = TorqueUnit.KGF_CM
        elif name == "speed":
            result[name] = LinearSpeedAttr(v=1.0) if "Linear" in rpc else JointSpeedAttr(1.0)
        elif name == "value":
            result[name] = "abc" if "String" in rpc else (1.5 if "Real" in rpc else 1)
        else:
            result[name] = 1
    return result


@pytest.mark.parametrize("module_name,response_name", [key for key in EXPECTED if key[0] != "mode_get"])
@pytest.mark.parametrize("status", [1, 2, 987])
@pytest.mark.parametrize("timestamp", [None, 12345])
def test_rpc_returns_expected_namedtuple_with_received_metadata(module_name, response_name, status, timestamp):
    module = import_module("src.client.services." + module_name)
    class_name, pb_name = SERVICES[module_name]
    rpc = response_name.removesuffix("Response")
    response_class = getattr(module, response_name)
    pb_class = getattr(getattr(module, pb_name), response_name)
    protobuf_response = pb_class(status=status)
    direct_values = {}
    for name, typ in EXPECTED[(module_name, response_name)].items():
        field = pb_class.DESCRIPTOR.fields_by_name.get(name)
        if field is None or field.is_repeated or field.enum_type is not None:
            continue
        if typ is int and field.type in (3, 4, 5, 6, 7, 13, 15, 16, 17, 18):
            direct_values[name] = 17
        elif typ is float and field.type in (1, 2):
            direct_values[name] = 1.5
        elif typ is str and field.type == 9:
            direct_values[name] = "sample"
        if name in direct_values:
            setattr(protobuf_response, name, direct_values[name])
    if timestamp is not None:
        protobuf_response.timestamp.time = timestamp
    instance = object.__new__(getattr(module, class_name))
    instance.stub = Mock()
    instance._stub = instance.stub
    stub = getattr(instance.stub, rpc)
    if rpc.endswith("Stream"):
        stub.return_value = iter([protobuf_response, protobuf_response])
    else:
        stub.return_value = protobuf_response
    method = getattr(instance, method_name(rpc))
    result = method(**arguments(method, rpc))
    responses = list(result) if rpc.endswith("Stream") else [result]
    assert len(responses) == (2 if rpc.endswith("Stream") else 1)
    for response in responses:
        assert type(response) is response_class
        assert response.status.code == status
        enum_value = pb_class.DESCRIPTOR.fields_by_name["status"].enum_type.values_by_number.get(status)
        expected_name = enum_value.name if enum_value else f"UNKNOWN_STATUS_{status}"
        assert response.status == StatusCode(status, expected_name)
        assert response.timestamp == timestamp
        assert tuple(response) == tuple(getattr(response, name) for name in response_class._fields)
        for name, value in direct_values.items():
            assert getattr(response, name) == value


def test_alarm_failure_keeps_received_items_and_unknown_enum():
    pb = alarm_control.alarm_api_pb2
    proto = pb.GetAlarmErrorResponse(
        status=987,
        errors=[pb.Error(code=12, message="error", control_group=2, sub_code=4,
                         sub_code_type=777, sub_code_text="detail", date="date")],
        alarms=[pb.Alarm(code=13, message="alarm", control_group=3, sub_code=5,
                         sub_code_type=778, sub_code_text="detail", optional_text="task", date="date")],
    )
    instance = object.__new__(alarm_control.AlarmControlAPI)
    instance.stub = Mock()
    instance.stub.GetAlarmError.return_value = proto
    status, timestamp, errors, alarms = instance.get_alarm_error()
    assert status == StatusCode(987, "UNKNOWN_STATUS_987") and timestamp is None
    assert errors == [alarm_control.ErrorItem(12, "error", 2, 4, "UNKNOWN_777", "detail", "date")]
    assert alarms == [alarm_control.AlarmItem(13, "alarm", 3, 5, "UNKNOWN_778", "detail", "task", "date")]
