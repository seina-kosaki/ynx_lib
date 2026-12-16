from dataclasses import FrozenInstanceError, dataclass, fields as dataclass_fields, is_dataclass
from enum import Enum
from importlib import import_module
from inspect import isclass
from types import UnionType
from typing import get_args, get_origin, get_type_hints

import pytest

from src.client.types.common import APIResponse, StatusCode

SERVICE_MODULES = (
    "alarm_control",
    "increment_move",
    "io",
    "job_control",
    "mode_get",
    "motion_control",
    "realtime_monitor",
    "servo_power_control",
    "system_info",
    "target_control",
    "variable",
)

from src.client.services.alarm_control import AlarmItem, ErrorItem
from src.client.services.mode_get import ModeType, SecurityModeType
from src.client.services.system_info import ControllerType, GroupProperties, VersionFirmware
from src.client.services.realtime_monitor import (
    MonitorCartesianInfo,
    MonitorFeedbackPulseStreamInfo,
)
from src.client.services.variable import (
    BaseCartesianInfo,
    BasePulseInfo,
    BaseUnselectedInfo,
    RobotCartesianInfo,
    RobotPulseInfo,
    RobotUnselectedInfo,
    StationPulseInfo,
    StationUnselectedInfo,
)
from src.client.types.position import PosConfig


EXPECTED = {}


def register(module, names, *fields):
    for name in names.split():
        EXPECTED[(module, name + "Response")] = dict(fields)


register("alarm_control", "GetAlarmError", ("errors", list[ErrorItem]), ("alarms", list[AlarmItem]))
register("alarm_control", "ClearAlarmError SetAlarm")
register("io", "GetIOStatus GetIOStatusStream", ("values", list[int]))
register("io", "SetIOStatus", ("set_num", int))
register("job_control", "JobStart WaitForJobEnd")
register("mode_get", "GetMode", ("mode", ModeType), ("remote", int))
register("mode_get", "GetSecurityMode", ("security_mode", SecurityModeType))
for kind, field, typ in (
    ("Pulse", "position", list[int]),
    ("AxesPos", "position", list[float]),
    ("CartesianPos", "position", list[float]),
    ("FeedbackPulse", "position", list[int]),
    ("FeedbackAxesPos", "position", list[float]),
    ("FeedbackCartesianPos", "position", list[float]),
    ("FeedbackTorque", "trq", list[float]),
):
    extra = (("info", MonitorCartesianInfo),) if "CartesianPos" in kind else ()
    register("realtime_monitor", "Get" + kind, (field, typ), *extra)
    if kind == "FeedbackPulse":
        extra = (("info", MonitorFeedbackPulseStreamInfo),)
    register("realtime_monitor", "Get" + kind + "Stream", (field, typ), *extra)
register("motion_control", "StartMotion StopMotion AbortMotion")
register("servo_power_control", "PowerOnServos PowerOffServos")
register("increment_move", "StartIncrementMove", ("task_no", int))
register("increment_move", "StopIncrementMove SetIncrementMove")
register("target_control", "SendJointMotionTarget SendLinearMotionTarget", ("target_id", int))
register("target_control", "ClearTarget")
register("target_control", "ReceiveTarget", ("received_target_status", StatusCode))
for kind, typ in (("Byte", int), ("Integer", int), ("Double", int), ("Real", float), ("String", str)):
    register("variable", f"Get{kind}Variable Get{kind}VariableStream", ("value", typ))
for kind in ("RobotPos", "BasePos", "StationPos"):
    position = list[int] | None if kind == "StationPos" else list[int] | list[float] | None
    info = {
        "RobotPos": RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo,
        "BasePos": BaseCartesianInfo | BasePulseInfo | BaseUnselectedInfo,
        "StationPos": StationPulseInfo | StationUnselectedInfo,
    }[kind]
    fields = [("position", position), ("info", info)]
    register("variable", f"Get{kind}Variable Get{kind}VariableStream", *fields)
register("variable", "SetByteVariable SetIntegerVariable SetDoubleVariable SetRealVariable "
         "SetStringVariable SetRobotPosVariable SetBasePosVariable SetStationPosVariable")
register("system_info", "GetFirmwareVersion", ("string_version_firmware", str),
         ("controller_type", ControllerType | int), ("version", VersionFirmware))
register("system_info", "GetConfiguration", *[(name, int) for name in
         ("group_bit", "group_num", "robot_num", "base_num", "station_num")])
register("system_info", "GetGroupProperties", ("properties", GroupProperties))
register("system_info", "GetCalendar", *[(name, int) for name in
         ("year", "month", "day", "hour", "minute", "second", "millisecond")])


@dataclass(frozen=True)
class SampleResponse(APIResponse):
    result: int
    details: list[str]


def test_service_responses_unpack_fields_in_declared_order():
    actual = set()
    for module_name in SERVICE_MODULES:
        module = import_module(f"src.client.services.{module_name}")
        actual.update((module_name, cls.__name__) for cls in vars(module).values()
                      if isclass(cls) and cls.__module__ == module.__name__
                      and cls.__name__.endswith("Response"))
    assert len(EXPECTED) == 64
    assert actual == EXPECTED.keys()


def sample_value(typ):
    origin = get_origin(typ)
    if origin is UnionType:
        return sample_value(next(t for t in get_args(typ) if t is not type(None)))
    if origin is list:
        return [sample_value(get_args(typ)[0])]
    if typ is bool:
        return True
    if typ is int:
        return 17
    if typ is float:
        return 1.5
    if typ is str:
        return "sample"
    if issubclass(typ, Enum):
        return list(typ)[0]
    if is_dataclass(typ):
        hints = get_type_hints(typ)
        return typ(**{field.name: sample_value(hints[field.name]) for field in dataclass_fields(typ)})
    raise AssertionError(f"unhandled field type: {typ}")


@pytest.mark.parametrize("module_name,response_name", EXPECTED)
@pytest.mark.parametrize("timestamp", [None, 456])
@pytest.mark.parametrize("status", [StatusCode(1, "STATUS_SUCCESS"), StatusCode(999, "UNKNOWN_STATUS_999")])
def test_response_type_fields_and_data(module_name, response_name, timestamp, status):
    response_type = getattr(import_module(f"src.client.services.{module_name}"), response_name)
    fields = {"status": StatusCode, "timestamp": int | None, **EXPECTED[(module_name, response_name)]}
    assert issubclass(response_type, tuple) and not issubclass(response_type, APIResponse)
    assert not is_dataclass(response_type)
    assert response_type._fields == tuple(fields)
    assert get_type_hints(response_type) == fields
    values = {name: sample_value(typ) for name, typ in fields.items()
              if name not in ("status", "timestamp")}
    response = response_type(status=status, timestamp=timestamp, **values)
    assert tuple(response) == (status, timestamp, *values.values())
    assert all(getattr(response, name) is value for name, value in values.items())
    assert not hasattr(response, "as_tuple")
    assert ("value" in fields) == (module_name == "variable" and "value" in values)


def test_api_response_unpacks_metadata_before_declared_result_fields():
    response = SampleResponse(
        status=StatusCode(3, "UNKNOWN_STATUS_3"),
        timestamp=123,
        result=42,
        details=["first", "second"],
    )

    status, timestamp, result, details = response

    assert status == StatusCode(3, "UNKNOWN_STATUS_3")
    assert timestamp == 123
    assert result == 42
    assert details == ["first", "second"]
    with pytest.raises(FrozenInstanceError):
        response.result = 0


def test_api_response_unpacks_missing_timestamp_as_none():
    response = SampleResponse(
        status=StatusCode(1, "STATUS_SUCCESS"),
        timestamp=None,
        result=0,
        details=[],
    )

    assert tuple(response) == (
        StatusCode(1, "STATUS_SUCCESS"),
        None,
        0,
        [],
    )
