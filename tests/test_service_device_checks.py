import importlib
import ast
import inspect
import logging
import os
import runpy
import subprocess
import sys
from dataclasses import fields
from pathlib import Path
from types import SimpleNamespace
from typing import get_args, get_origin, get_type_hints
from unittest.mock import Mock, call, create_autospec

import grpc
import pytest

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.io import IOWrite, IOServiceAPI
from src.client.services.mode_get import ModeGetAPI, ModeType, SecurityModeType
from src.client.services.realtime_monitor import (
    RealtimeMonitorAPI, MonitorCartesianInfo, MonitorFeedbackPulseStreamInfo,
)
from src.client.services.system_info import SystemInfoAPI
from src.client.services.variable import (
    VariableAPI, RobotPulseInfo, BasePulseInfo, StationPulseInfo,
)
from src.client.types.common import StatusCode
from src.client.types.position import AxesPos, CartesianPos, PosConfig, PositionType, PulsePos, TorqueUnit


MODULES = {
    "io": ("io_check", IOServiceAPI),
    "mode": ("mode_get_check", ModeGetAPI),
    "monitor": ("realtime_monitor_check", RealtimeMonitorAPI),
    "variables": ("variable_check", VariableAPI),
    "system": ("system_info_check", SystemInfoAPI),
}
KINDS = ("byte", "integer", "double", "real", "string", "robot_pos", "base_pos", "station_pos")
MONITOR = ("pulse", "axes_pos", "cartesian_pos", "feedback_pulse",
           "feedback_axes_pos", "feedback_cartesian_pos", "feedback_torque")
CASES = (
    [("io", name) for name in ("get_io_status", "get_io_status_stream", "set_io_status")]
    + [("mode", name) for name in ("get_mode", "get_security_mode")]
    + [("monitor", "get_" + name + suffix) for name in MONITOR for suffix in ("", "_stream")]
    + [("variables", prefix + kind + "_variable" + suffix)
       for kind in KINDS for prefix, suffix in (("get_", ""), ("get_", "_stream"), ("set_", ""))]
    + [("system", name) for name in ("get_firmware_version", "get_configuration",
                                     "get_group_properties", "get_calendar")]
)

STREAM_CASES = [(service, api) for service, api in CASES if api.endswith("_stream")]
SETTINGS = {
    "ADDRESSES": [10, 10010], "WRITES": [IOWrite(10010, 8)],
    "RATE": 25, "COUNT": 2, "TIMEOUT": 5, "GROUP_NO": 7, "TOOL_NO": 8,
    "POS_TYPE": PositionType.USER, "FRAME_AUX_NO": 9,
    "UNIT_TYPE": TorqueUnit.KGF_CM, "NO": 11,
    "BYTE_VALUE": 12, "INTEGER_VALUE": -2, "DOUBLE_VALUE": 42,
    "REAL_VALUE": 1.5, "STRING_VALUE": "設定値",
    "ROBOT_POSITION_TYPE": PositionType.USER, "BASE_POSITION_TYPE": PositionType.PULSE,
    "ROBOT_POSITION": CartesianPos(
        [1., 2., 3., 4., 5., 6.], 7., PosConfig(1, 1, 1, 1, 1, 1, False, False)),
    "BASE_POSITION": PulsePos([4, 5]), "STATION_POSITION": PulsePos([6, 7]),
}


@pytest.fixture(autouse=True)
def forbid_device_connection(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("実機接続は禁止")
    monkeypatch.setattr(grpc, "insecure_channel", forbidden)


@pytest.mark.parametrize("service", MODULES)
def test_script_contains_direct_client_and_api_calls(service):
    module_name, _ = MODULES[service]
    path = Path(__file__).resolve().parents[1] / "src" / "test_service" / (module_name + ".py")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    calls = [node for node in ast.walk(main) if isinstance(node, ast.Call)]
    assert not any(isinstance(node, ast.Name) and node.id == "API" for node in ast.walk(tree))
    assert any(isinstance(call.func, ast.Name) and call.func.id == "RCSClient" for call in calls)
    assert any(
        isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == service for target in node.targets)
        and isinstance(node.value, ast.Attribute)
        and isinstance(node.value.value, ast.Name)
        and node.value.value.id == "client" and node.value.attr == service
        for node in ast.walk(main)
    )
    for _, api in (case for case in CASES if case[0] == service):
        assert any(
            isinstance(call.func, ast.Attribute)
            and isinstance(call.func.value, ast.Name)
            and call.func.value.id == service
            and call.func.attr == api
            for call in calls
        ), api
    unpacked = [
        node for node in ast.walk(main) if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Tuple) for target in node.targets)
    ]
    assert len(unpacked) == len([api for case_service, api in CASES if case_service == service])
    assert not any(isinstance(node, ast.FunctionDef) and node.name == "_display" for node in tree.body)
    assert not any(isinstance(node.func, ast.Name) and node.func.id == "print" for node in calls)


@pytest.mark.parametrize("service", MODULES)
def test_cases_cover_all_implemented_service_apis(service):
    cls = MODULES[service][1]
    implemented = {
        name for name, method in inspect.getmembers(cls, inspect.isfunction)
        if name.startswith(("get_", "set_"))
    }
    assert implemented == {api for case_service, api in CASES if case_service == service}


class FakeStream:
    def __init__(self, items):
        self.items = iter(items)
        self.read_count = 0
        self.cancel = Mock()

    def __iter__(self):
        # Monitorのように、ストリーム自体が__next__を持たない場合も検証する。
        return self._iterate()

    def _iterate(self):
        for item in self.items:
            if isinstance(item, BaseException):
                raise item
            self.read_count += 1
            yield item


def response_fields(service, api):
    if api.startswith("set_"):
        specific = ["set_num"] if service == "io" else []
    elif service == "io":
        specific = ["values"]
    elif service == "mode":
        specific = ["mode", "remote"] if api == "get_mode" else ["security_mode"]
    elif service == "monitor":
        if "cartesian" in api:
            specific = ["position", "info"]
        elif "torque" in api:
            specific = ["trq"]
        else:
            specific = ["position", "info"] if api == "get_feedback_pulse_stream" else ["position"]
    elif service == "variables":
        if any(kind in api for kind in ("robot_pos", "base_pos", "station_pos")):
            specific = ["position", "info"]
        else:
            specific = ["value"]
    else:
        specific = {
            "get_firmware_version": ["string_version_firmware", "controller_type", "version"],
            "get_configuration": ["group_bit", "group_num", "robot_num", "base_num", "station_num"],
            "get_group_properties": ["properties"],
            "get_calendar": ["year", "month", "day", "hour", "minute", "second", "millisecond"],
        }[api]
    return ["status", "timestamp", *specific]


def response_field_names(response_type):
    if issubclass(response_type, tuple) and hasattr(response_type, "_fields"):
        return response_type._fields
    return tuple(field.name for field in fields(response_type))


def setup_service(monkeypatch, service):
    module_name, cls = MODULES[service]
    script = importlib.import_module("src.test_service." + module_name)
    monkeypatch.setattr(script, "setup_logging", Mock())
    for key, value in SETTINGS.items():
        if hasattr(script, key):
            monkeypatch.setattr(script, key, value)
    service_mock = create_autospec(cls, instance=True)
    client = Mock(**{service: service_mock})
    monkeypatch.setattr(script, "RCSClient", Mock(return_value=client))
    response_module = importlib.import_module(cls.__module__)
    apis = [api for case_service, api in CASES if case_service == service]
    responses, streams, events = {}, {}, []
    for number, api in enumerate(apis):
        response_name = "".join(part.capitalize() if part != "io" else "IO"
                                for part in api.split("_")) + "Response"
        response_type = getattr(response_module, response_name)
        names = response_field_names(response_type)
        assert list(names) == response_fields(service, api)
        items = []
        for item_index in range(3 if api.endswith("_stream") else 1):
            seed = 1000 + number * 100 + item_index * 10
            values = {}
            for index, name in enumerate(names):
                value = seed + index
                if name == "status":
                    value = StatusCode(1, "STATUS_SUCCESS")
                elif name == "mode" and service == "mode":
                    value = ModeType.TEACH
                elif name == "security_mode" and service == "mode":
                    value = SecurityModeType.MANAGEMENT
                elif name == "values":
                    value = [seed + index, seed + index + 1]
                elif name == "position":
                    value = ([float(seed + index)] * 6 if service == "monitor"
                             and ("axes" in api or "cartesian" in api)
                             else [seed + index])
                elif name == "info":
                    config = PosConfig(1, 1, 1, 1, 1, 1, False, False)
                    if service == "monitor":
                        value = (MonitorCartesianInfo(0., config, 7) if "cartesian" in api
                                 else MonitorFeedbackPulseStreamInfo(7))
                    elif "robot_pos" in api:
                        value = RobotPulseInfo(PositionType.PULSE, 7, 8)
                    elif "base_pos" in api:
                        value = BasePulseInfo(PositionType.PULSE)
                    else:
                        value = StationPulseInfo(PositionType.PULSE)
                elif name == "trq":
                    value = [float(seed + index)]
                elif name == "position_type":
                    value = PositionType.PULSE
                elif name == "string_version_firmware" or name == "value" and "string" in api:
                    value = f"{api}-{seed}"
                elif name == "value" and "real" in api:
                    value = float(seed) + .5
                elif name in ("version", "properties"):
                    value = None
                values[name] = value
            items.append(response_type(**values))
        responses[api] = items
        result = items[0]
        if api.endswith("_stream"):
            result = streams[api] = FakeStream(items)
            result.cancel.side_effect = lambda name=api: events.append(("cancel", name))

        def invoke(*args, name=api, result=result, **kwargs):
            events.append(("call", name))
            return result if name.endswith("_stream") else responses[name][0]
        getattr(service_mock, api).side_effect = invoke
    return SimpleNamespace(
        script=script, client=client, service=service_mock, apis=apis,
        responses=responses, streams=streams, events=events)


@pytest.mark.parametrize(
    "api,setting,value,reason",
    [
        ("set_real_variable", "REAL_VALUE", 10, "value はfloat型で指定してください"),
        ("set_string_variable", "STRING_VALUE", "a" * 49, "value はUTF-8で48バイト以内にしてください"),
    ],
)
def test_variable_validation_reason_is_logged(monkeypatch, caplog, api, setting, value, reason):
    case = setup_service(monkeypatch, "variables")
    validator = object.__new__(VariableAPI)
    validator.stub = Mock()
    monkeypatch.setattr(case.script, setting, value)
    getattr(case.service, api).side_effect = getattr(validator, api)

    assert case.script.main() == 1
    assert reason in caplog.records[-1].getMessage()
    assert caplog.records[-1].levelno == logging.ERROR
    assert [entry[0] for entry in case.service.mock_calls] == case.apis[:case.apis.index(api) + 1]
    assert not validator.stub.mock_calls
    case.client.close.assert_called_once_with()


def expected_arguments(service, api):
    expected = {"timeout": 5}
    if service == "io":
        expected["writes" if api.startswith("set") else "addresses"] = (
            [IOWrite(10010, 8)] if api.startswith("set") else [10, 10010])
    elif service == "monitor":
        expected["group_no"] = 7
        if "cartesian" in api:
            expected.update(tool_no=8, pos_type=PositionType.USER, frame_aux_no=9)
        if "torque" in api:
            expected["unit_type"] = TorqueUnit.KGF_CM
    elif service == "variables":
        expected["no"] = 11
        if api == "set_robot_pos_variable":
            expected.update(position_type=PositionType.USER, position=SETTINGS["ROBOT_POSITION"],
                            tool_no=8, frame_aux_no=9)
        elif api == "set_base_pos_variable":
            expected.update(position_type=PositionType.PULSE, position=PulsePos([4, 5]))
        elif api == "set_station_pos_variable":
            expected["position"] = PulsePos([6, 7])
        elif api.startswith("set_"):
            kind = api.removeprefix("set_").removesuffix("_variable").upper()
            expected["value"] = SETTINGS[kind + "_VALUE"]
    elif service == "system" and api == "get_group_properties":
        expected["group_no"] = 7
    if api.endswith("_stream"):
        expected["rate"] = 25
    return expected


def public_type_name(annotation):
    origin = get_origin(annotation)
    if origin is list:
        return f"list[{public_type_name(get_args(annotation)[0])}]"
    if origin is not None:
        return " | ".join(public_type_name(arg) for arg in get_args(annotation))
    return "None" if annotation is type(None) else annotation.__name__


@pytest.mark.parametrize("service", MODULES)
def test_all_apis_in_order_with_arguments_fields_and_cleanup(monkeypatch, capsys, caplog, service):
    case = setup_service(monkeypatch, service)
    caplog.set_level(logging.INFO)
    assert case.script.main() == 0
    case.script.RCSClient.assert_called_once_with()
    assert case.service.mock_calls == [
        getattr(call, api)(**expected_arguments(service, api)) for api in case.apis]
    expected_events, expected_lines = [], []
    for api in case.apis:
        expected_events.append(("call", api))
        count = SETTINGS["COUNT"] if api in case.streams else 1
        for response in case.responses[api][:count]:
            expected_lines.append(f"API: {api} / 応答型: {type(response).__name__}")
            types = get_type_hints(type(response))
            expected_lines.extend(
                f"{name}: {public_type_name(types[name])} = {getattr(response, name)!r}"
                for name in response_field_names(type(response)))
            if service == "mode":
                name = "mode" if api == "get_mode" else "security_mode"
                member = getattr(response, name)
                expected_lines.extend([f"{name}.name: {member.name}", f"{name}.value: {member.value}"])
        if api in case.streams:
            expected_events.append(("cancel", api))
            case.streams[api].cancel.assert_called_once_with()
            assert case.streams[api].read_count == SETTINGS["COUNT"]
    assert case.events == expected_events
    assert capsys.readouterr().out == ""
    assert [record.getMessage() for record in caplog.records] == expected_lines
    case.client.close.assert_called_once_with()


@pytest.mark.parametrize("service,api", CASES)
@pytest.mark.parametrize("code,name", [(2, "STATUS_UNKNOWN_ERROR"), (999, "UNKNOWN_STATUS_999")])
def test_failure_status_is_displayed_and_all_operations_continue(
        monkeypatch, capsys, caplog, service, api, code, name):
    case = setup_service(monkeypatch, service)
    caplog.set_level(logging.INFO)
    for index, response in enumerate(case.responses[api]):
        case.responses[api][index] = response._replace(status=StatusCode(code, name))
    assert case.script.main() == 0
    assert capsys.readouterr().out == "" and name in caplog.text
    assert [entry[0] for entry in case.service.mock_calls] == case.apis
    case.client.close.assert_called_once()


@pytest.mark.parametrize("service,api", STREAM_CASES)
@pytest.mark.parametrize("failure", ["validation", "transport", "unexpected", "interrupt", "short"])
def test_stream_failure_and_cleanup(monkeypatch, caplog, capsys, service, api, failure):
    case = setup_service(monkeypatch, service)
    response, stream = case.responses[api][0], case.streams[api]
    caplog.set_level(logging.INFO)
    error = {
        "validation": YNXValidationError("入力エラー"),
        "transport": YNXTransportError("通信障害", api_name=api, grpc_status_name="UNAVAILABLE",
                                       grpc_status_code=14, details="非公開の詳細"),
        "unexpected": RuntimeError("非公開の詳細"),
        "interrupt": KeyboardInterrupt(),
    }
    if failure == "unexpected":
        stream.items = iter([response, error[failure]])
        with pytest.raises(RuntimeError, match="非公開の詳細"):
            case.script.main()
    else:
        stream.items = iter([response] if failure == "short" else [response, error[failure]])
        assert case.script.main() == 1
    assert "非公開の詳細" not in caplog.text
    if service == "variables" and failure == "validation":
        assert "入力エラー" in caplog.records[-1].getMessage()
    assert [entry[0] for entry in case.service.mock_calls] == case.apis[:case.apis.index(api) + 1]
    stream.cancel.assert_called_once_with()
    case.client.close.assert_called_once_with()
    assert caplog.records[-1].levelno == logging.ERROR


@pytest.mark.parametrize("service,api", CASES)
@pytest.mark.parametrize("error", [
    YNXValidationError("入力不備"),
    YNXTransportError("障害", api_name="test", grpc_status_name="UNAVAILABLE",
                      grpc_status_code=14, details=None),
    RuntimeError("詳細"), KeyboardInterrupt()])
def test_unary_errors_close_client(monkeypatch, caplog, service, api, error):
    case = setup_service(monkeypatch, service)
    method = getattr(case.service, api)
    method.side_effect = error
    if isinstance(error, RuntimeError):
        with pytest.raises(RuntimeError, match="詳細"):
            case.script.main()
    else:
        assert case.script.main() == 1
    assert [entry[0] for entry in case.service.mock_calls] == case.apis[:case.apis.index(api) + 1]
    case.client.close.assert_called_once_with()
    assert caplog.records[-1].levelno == logging.ERROR
    assert "詳細" not in caplog.text


@pytest.mark.parametrize("service,api", STREAM_CASES)
def test_stream_creation_failure_closes_client(monkeypatch, service, api):
    case = setup_service(monkeypatch, service)
    method = getattr(case.service, api)
    method.side_effect = KeyboardInterrupt()
    assert case.script.main() == 1
    assert [entry[0] for entry in case.service.mock_calls] == case.apis[:case.apis.index(api) + 1]
    case.streams[api].cancel.assert_not_called()
    case.client.close.assert_called_once_with()


@pytest.mark.parametrize("service,api", STREAM_CASES)
def test_cancel_failure_still_closes_client(monkeypatch, service, api):
    case = setup_service(monkeypatch, service)
    stream = case.streams[api]
    stream.cancel.side_effect = RuntimeError("cancel failed")
    with pytest.raises(RuntimeError, match="cancel failed"):
        case.script.main()
    assert [entry[0] for entry in case.service.mock_calls] == case.apis[:case.apis.index(api) + 1]
    stream.cancel.assert_called_once_with()
    case.client.close.assert_called_once_with()


@pytest.mark.parametrize("service", MODULES)
def test_direct_entry_with_mocked_client(monkeypatch, service):
    from src.client import rcs_client
    from src import logging_config
    case = setup_service(monkeypatch, service)
    monkeypatch.setattr(rcs_client, "RCSClient", Mock(return_value=case.client))
    monkeypatch.setattr(logging_config, "setup_logging", Mock())
    # run_pathでは設定欄の既定値を読むため、各Streamは既定件数3件を返す。
    path = Path(case.script.__file__)
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(path), run_name="__main__")
    assert exc.value.code == 0
    assert [entry[0] for entry in case.service.mock_calls] == case.apis
    case.client.close.assert_called_once_with()


@pytest.mark.parametrize("service", MODULES)
def test_connection_error_does_not_call_service(monkeypatch, caplog, service):
    case = setup_service(monkeypatch, service)
    case.script.RCSClient.side_effect = YNXTransportError(
        "接続失敗", api_name="RCSClient", grpc_status_name="UNAVAILABLE",
        grpc_status_code=14, details="非公開の詳細")
    assert case.script.main() == 1
    assert not case.client.mock_calls
    assert "RCSClient" in caplog.text
    assert "非公開の詳細" not in caplog.text


def test_direct_entry_real_logging_without_device(tmp_path):
    root = Path(__file__).resolve().parents[1]
    script = root / "src" / "test_service" / "mode_get_check.py"
    code = """
import grpc, runpy, sys
def forbidden(*args, **kwargs):
    raise AssertionError("device connection forbidden")
grpc.insecure_channel = forbidden
sys.path.insert(0, sys.argv[1])
from src.client import rcs_client
from src.client.services.mode_get import GetModeResponse, GetSecurityModeResponse, ModeType, SecurityModeType
from src.client.types.common import StatusCode
class Mode:
    def get_mode(self, timeout):
        assert timeout == 5
        return GetModeResponse(StatusCode(1, "STATUS_SUCCESS"), 123, ModeType.TEACH, 1)
    def get_security_mode(self, timeout):
        assert timeout == 5
        return GetSecurityModeResponse(StatusCode(1, "STATUS_SUCCESS"), 124, SecurityModeType.OPERATION)
class Client:
    def __init__(self):
        self.mode = Mode()
    def close(self):
        pass
rcs_client.RCSClient = Client
sys.path.remove(sys.argv[1])
runpy.run_path(sys.argv[2], run_name="__main__")
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(root), str(script)], cwd=tmp_path,
        capture_output=True, text=True, encoding="utf-8", timeout=10,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert result.returncode == 0
    assert result.stdout == ""
    log = (tmp_path / "logs" / "app.log").read_text(encoding="utf-8")
    for line in (
        "API: get_mode / 応答型: GetModeResponse",
        "status: StatusCode = StatusCode(code=1, name='STATUS_SUCCESS')",
        "timestamp: int | None = 123",
        "mode: ModeType = <ModeType.TEACH:",
        "remote: int = 1",
        "mode.name: TEACH",
        "mode.value: 1",
        "API: get_security_mode / 応答型: GetSecurityModeResponse",
        "timestamp: int | None = 124",
        "security_mode: SecurityModeType = <SecurityModeType.OPERATION:",
        "security_mode.name: OPERATION",
        "security_mode.value: 1",
    ):
        assert line in result.stderr
        assert line in log
