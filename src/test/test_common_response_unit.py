from dataclasses import FrozenInstanceError, dataclass, fields
from importlib import import_module
from inspect import isclass

import pytest

from src.client.types.common import APIResponse, StatusCode

SERVICE_MODULES = (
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


@dataclass(frozen=True)
class SampleResponse(APIResponse):
    result: int
    details: list[str]


def test_service_responses_unpack_fields_in_declared_order():
    response_types = []
    for module_name in SERVICE_MODULES:
        module = import_module(f"src.client.services.{module_name}")
        response_types.extend(
            response_type
            for response_type in vars(module).values()
            if isclass(response_type)
            and response_type.__module__ == module.__name__
            and issubclass(response_type, APIResponse)
        )

    assert response_types
    for response_type in response_types:
        status = StatusCode(9, "UNKNOWN_STATUS_9")
        values = {
            field.name: object()
            for field in fields(response_type)
            if field.name not in {"status", "timestamp"}
        }
        response = response_type(status=status, timestamp=456, **values)

        assert response_type.__dataclass_params__.frozen
        assert tuple(response) == (
            status,
            456,
            *(values[name] for name in response_type.__annotations__),
        )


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
