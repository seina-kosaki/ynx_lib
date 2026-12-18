from enum import IntEnum
from unittest.mock import Mock

import grpc
import pytest

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.system_info import (
    AxisType,
    ControllerType,
    GetCalendarResponse,
    GetConfigurationResponse,
    GetFirmwareVersionResponse,
    GetGroupPropertiesResponse,
    GroupProperties,
    GroupType,
    SystemInfoAPI,
    VersionFirmware,
)
from src.client.types.common import StatusCode
from src.gen import system_info_pb2, timestamp_pb2


RPCS = [
    ("get_firmware_version", "GetFirmwareVersion", (), GetFirmwareVersionResponse),
    ("get_configuration", "GetConfiguration", (), GetConfigurationResponse),
    ("get_group_properties", "GetGroupProperties", (12,), GetGroupPropertiesResponse),
    ("get_calendar", "GetCalendar", (), GetCalendarResponse),
]


@pytest.fixture
def api():
    instance = object.__new__(SystemInfoAPI)
    instance.stub = Mock()
    for _, rpc, _, _ in RPCS:
        getattr(instance.stub, rpc).return_value = getattr(system_info_pb2, f"{rpc}Response")(
            status=1, timestamp=timestamp_pb2.Timestamp(time=123)
        )
    return instance


def test_stub_created_and_excluded_methods_not_exposed():
    channel = Mock()
    api = SystemInfoAPI(channel)
    assert [call.args[0] for call in channel.unary_unary.call_args_list] == [
        f"/rcs.v1.SystemInfoService/{rpc}"
        for rpc in ("GetFirmwareVersion", "GetConfiguration", "GetGroupProperties",
                    "GetCalendar", "GetGroupId", "GetGroupPropertiesEx")
    ]
    assert not hasattr(api, "get_group_id")
    assert not hasattr(api, "get_group_properties_ex")


@pytest.mark.parametrize("method,rpc,args,response_type", RPCS)
@pytest.mark.parametrize("timeout", [None, 2, 1.5])
def test_request_timeout_and_metadata(api, method, rpc, args, response_type, timeout):
    result = getattr(api, method)(*args, timeout=timeout)
    call = getattr(api.stub, rpc).call_args
    assert isinstance(call.args[0], getattr(system_info_pb2, f"{rpc}Request"))
    if rpc == "GetGroupProperties":
        assert call.args[0].group_no == 12
    else:
        assert call.args[0].ListFields() == []
    assert call.kwargs == {"timeout": timeout}
    assert type(result) is response_type
    assert result.status == StatusCode(1, "STATUS_SUCCESS")
    assert result.timestamp == 123
    assert not hasattr(result, "value")


@pytest.mark.parametrize("method,rpc,args,_response_type", RPCS)
@pytest.mark.parametrize("status,name", [
    (0, "STATUS_UNSPECIFIED"), (2, "STATUS_UNKNOWN_ERROR"), (987, "UNKNOWN_STATUS_987"),
])
def test_status_and_absent_timestamp(api, method, rpc, args, _response_type, status, name):
    proto = getattr(api.stub, rpc).return_value
    proto.status = status
    proto.ClearField("timestamp")
    response = getattr(api, method)(*args)
    assert response.status == StatusCode(status, name)
    assert response.timestamp is None
    assert getattr(api.stub, rpc).call_args.kwargs == {"timeout": None}


@pytest.mark.parametrize("method,rpc,args,_response_type", RPCS)
@pytest.mark.parametrize("timeout", [True, False, "1", [], object()])
def test_invalid_timeout_is_not_sent(api, method, rpc, args, _response_type, timeout):
    with pytest.raises(YNXValidationError, match="timeout"):
        getattr(api, method)(*args, timeout=timeout)
    getattr(api.stub, rpc).assert_not_called()


@pytest.mark.parametrize("group_no", [-(2**31), 0, 2**31 - 1])
def test_group_no_int32_boundaries(api, group_no):
    api.get_group_properties(group_no)
    assert api.stub.GetGroupProperties.call_args.args[0].group_no == group_no


class OtherNumber(IntEnum):
    VALUE = 1


@pytest.mark.parametrize("group_no", [-(2**31) - 1, 2**31, True, 1.0, "1", None, OtherNumber.VALUE])
def test_invalid_group_no_is_not_sent(api, group_no):
    with pytest.raises(YNXValidationError, match="group_no"):
        api.get_group_properties(group_no)
    api.stub.GetGroupProperties.assert_not_called()


def test_group_no_required(api):
    with pytest.raises(TypeError):
        api.get_group_properties()
    api.stub.GetGroupProperties.assert_not_called()


def test_firmware_version_and_unknown_controller_type(api):
    proto = api.stub.GetFirmwareVersion.return_value
    proto.status = 2
    proto.string_version_firmware = "version"
    proto.controller_type = 1
    proto.version.CopyFrom(system_info_pb2.VersionFirmware(
        major_version=1, minor_version=2, user_version=3, user_code=4,
    ))
    result = api.get_firmware_version()
    assert result.status == StatusCode(2, "STATUS_UNKNOWN_ERROR")
    assert result.string_version_firmware == "version"
    assert result.controller_type is ControllerType.YNX1000
    assert result.version == VersionFirmware(1, 2, 3, 4)
    proto.controller_type = 987
    proto.ClearField("version")
    result = api.get_firmware_version()
    assert type(result.controller_type) is int and result.controller_type == 987
    assert result.version == VersionFirmware(0, 0, 0, 0)


def test_configuration_preserves_all_fields_on_failure(api):
    proto = api.stub.GetConfiguration.return_value
    proto.status = 2
    proto.group_bit = 5
    proto.group_num, proto.robot_num, proto.base_num, proto.station_num = 4, 3, 2, 1
    result = api.get_configuration()
    assert result.status == StatusCode(2, "STATUS_UNKNOWN_ERROR")
    assert (result.group_bit, result.group_num, result.robot_num,
            result.base_num, result.station_num) == (5, 4, 3, 2, 1)


@pytest.mark.parametrize("selected", [None, "robot_no", "base_no", "station_no"])
def test_group_properties_oneof_and_arrays(api, selected):
    proto = api.stub.GetGroupProperties.return_value
    proto.status = 3
    properties = proto.properties
    properties.group_name = "group"
    properties.group_type = 2
    if selected is not None:
        setattr(properties, selected, 0)
    properties.axis_num = 3
    properties.axis_bit = 5
    properties.axis_types.extend([2, 987, 3])
    properties.max_linear_speed = 12.5
    properties.max_rotational_speed = 34.5
    properties.max_joint_speeds.extend([1.0, 2.0, 3.0])
    properties.max_axis_limits.extend([8.0, 9.0])
    properties.min_axis_limits.extend([-9.0, -8.0])
    response = api.get_group_properties(2)
    result = response.properties
    assert response.status == StatusCode(3, "STATUS_GROUP_NO_OUTRANGE")
    assert type(result) is GroupProperties
    assert result.group_name == "group" and result.group_type is GroupType.BASE
    for name in ("robot_no", "base_no", "station_no"):
        assert getattr(result, name) == (0 if name == selected else None)
    assert (result.axis_num, result.axis_bit) == (3, 5)
    assert result.axis_types == [AxisType.ROTATE, 987, AxisType.LINEAR]
    assert type(result.axis_types[1]) is int
    assert (result.max_linear_speed, result.max_rotational_speed) == (12.5, 34.5)
    assert result.max_joint_speeds == [1.0, 2.0, 3.0]
    assert result.max_axis_limits == [8.0, 9.0]
    assert result.min_axis_limits == [-9.0, -8.0]
    properties.max_joint_speeds.append(4.0)
    assert result.max_joint_speeds == [1.0, 2.0, 3.0]


def test_properties_absent_and_unknown_group_type(api):
    proto = api.stub.GetGroupProperties.return_value
    proto.properties.group_type = 987
    properties = api.get_group_properties(1).properties
    assert type(properties.group_type) is int and properties.group_type == 987


@pytest.mark.parametrize("status", [1, 2])
def test_missing_and_explicit_empty_version_and_properties(api, status):
    firmware = api.stub.GetFirmwareVersion.return_value
    group = api.stub.GetGroupProperties.return_value
    firmware.status = group.status = status
    firmware.ClearField("timestamp")
    group.ClearField("timestamp")
    assert not firmware.HasField("version") and not group.HasField("properties")
    version = api.get_firmware_version()
    properties = api.get_group_properties(1)
    assert version.status.code == status and properties.status.code == status
    assert version.timestamp is None and properties.timestamp is None
    assert type(version.version) is VersionFirmware
    assert version.version == VersionFirmware(0, 0, 0, 0)
    assert type(properties.properties) is GroupProperties
    assert properties.properties == GroupProperties(
        "", GroupType.UNSPECIFIED, None, None, None, 0, 0, [], 0.0, 0.0, [], [], []
    )
    assert not firmware.HasField("version") and not group.HasField("properties")
    firmware.version.SetInParent()
    group.properties.SetInParent()
    assert firmware.HasField("version") and group.HasField("properties")
    assert api.get_firmware_version().version == version.version
    assert api.get_group_properties(1).properties == properties.properties


def test_calendar_values_are_not_corrected(api):
    proto = api.stub.GetCalendar.return_value
    proto.status = 2
    proto.year, proto.month, proto.day = 0, 13, 35
    proto.hour, proto.minute, proto.second, proto.millisecond = 25, 61, 62, 1000
    result = api.get_calendar()
    assert result.status == StatusCode(2, "STATUS_UNKNOWN_ERROR")
    assert (result.year, result.month, result.day, result.hour, result.minute,
            result.second, result.millisecond) == (0, 13, 35, 25, 61, 62, 1000)


class FakeRpcError(grpc.RpcError):
    def __init__(self, status):
        self.status = status

    def code(self):
        return self.status

    def details(self):
        return "通信エラー"


@pytest.mark.parametrize("method,rpc,args,_response_type", RPCS)
@pytest.mark.parametrize("status", [grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.DEADLINE_EXCEEDED, None])
def test_transport_errors(api, method, rpc, args, _response_type, status):
    cause = FakeRpcError(status)
    getattr(api.stub, rpc).side_effect = cause
    with pytest.raises(YNXTransportError) as error:
        getattr(api, method)(*args, timeout=0.1)
    assert error.value.api_name == f"SystemInfoService.{rpc}"
    assert error.value.grpc_status_name == (status.name if status is not None else None)
    assert error.value.grpc_status_code == (status.value[0] if status is not None else None)
    assert error.value.details == "通信エラー"
    assert error.value.__cause__ is cause
