from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import grpc
import pytest
import yaml

from src.gen import motion_api_pb2, timestamp_pb2
from src.client import ynx_client
from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.services.increment_move import IncrementMoveAPI
from src.client.types.common import StatusCode
from src.client.types.position import PositionType


@pytest.fixture
def setup(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[2] / "configs" / "ynx.yaml"
    config = yaml.safe_load(source.read_text(encoding="utf-8"))
    # configs/ynx.yamlは実機確認用の設備依存設定である。単体テストは契約のYAML例
    # （docs/contracts/ynx-lib-api.md）と同じくframe_aux_no未設定を前提とする。
    config["robot"].pop("frame_aux_no", None)
    increment = object.__new__(IncrementMoveAPI)
    increment.stub = Mock()
    increment.stub.SetIncrementMove.return_value = motion_api_pb2.SetIncrementMoveResponse(
        status=1, timestamp=timestamp_pb2.Timestamp(time=123)
    )
    increment.stub.StartIncrementMove.return_value = motion_api_pb2.StartIncrementMoveResponse(
        status=1, timestamp=timestamp_pb2.Timestamp(time=123), task_no=42
    )
    increment.stub.StopIncrementMove.return_value = motion_api_pb2.StopIncrementMoveResponse(
        status=1, timestamp=timestamp_pb2.Timestamp(time=123)
    )
    services = ("alarms", "io", "jobs", "mode", "monitor", "motion", "servo",
                "target", "variables", "system")
    low = SimpleNamespace(**{name: Mock() for name in services}, increment=increment, close=Mock())
    monkeypatch.setattr(ynx_client, "RCSClient", lambda: low)

    def create(settings=None):
        path = tmp_path / "ynx.yaml"
        path.write_text(yaml.safe_dump(config if settings is None else settings), encoding="utf-8")
        return ynx_client.YNXClient(path)

    return create, config, low


@pytest.mark.parametrize("kind,position", [
    ("angle", [1, 2.5]), ("base", [1, 2.5, 3, 4, 5, 6]),
    ("robot", [1, 2.5, 3, 4, 5, 6]),
])
def test_numeric_position_inputs(setup, kind, position):
    create, config, low = setup
    config["robot"].update(use_redundant_axis=True, aux=1)
    client = create(config)
    getattr(client, f"set_increment_move_{kind}")(position, task_no=1)
    data = getattr(low.increment.stub.SetIncrementMove.call_args.args[0].requests[0], kind)
    if kind == "angle":
        assert list(data.pos) == [1.0, 2.5]
    else:
        assert data.pos.point.x == 1.0 and data.pos.point.y == 2.5 and data.aux == 1.0
    assert type(position[0]) is int
    for bad in (True, "1", 10**400):
        low.increment.stub.SetIncrementMove.reset_mock()
        with pytest.raises(YNXValidationError):
            getattr(client, f"set_increment_move_{kind}")([bad] + position[1:], task_no=1)
        low.increment.stub.SetIncrementMove.assert_not_called()


@pytest.mark.parametrize("kind,position", [
    ("pulse", [-(2**31), 2**31 - 1]),
    ("angle", [1.5, -2.0]),
    ("base", [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]),
    ("robot", [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]),
])
def test_types_defaults_and_single_rpc(setup, kind, position):
    create, _, low = setup
    client = create()
    assert getattr(client, f"set_increment_move_{kind}")(position, task_no=42) == (
        StatusCode(1, "STATUS_SUCCESS"), 123
    )
    rpc = low.increment.stub.SetIncrementMove
    rpc.assert_called_once()
    request = rpc.call_args.args[0]
    assert (request.task_no, request.timeout, rpc.call_args.kwargs["timeout"]) == (42, 1000, 5)
    assert len(request.requests) == 1
    item = request.requests[0]
    assert (item.group_no, item.tool_no, item.WhichOneof("pos")) == (0, 0, kind)
    assert not item.HasField("frame_aux_no") and not item.HasField("sync")
    data = getattr(item, kind)
    if kind in ("pulse", "angle"):
        assert list(data.pos) == position
    else:
        assert [data.pos.point.x, data.pos.point.y, data.pos.point.z,
                data.pos.orient.rx, data.pos.orient.ry, data.pos.orient.rz] == position
        assert data.aux == 0.0
        assert (data.pos_config.side, data.pos_config.elbow, data.pos_config.flip) == (1, 1, 2)
        assert (data.pos_config.r180, data.pos_config.t180, data.pos_config.s180) == (1, 1, 1)
        assert not data.pos_config.ex1 and not data.pos_config.ex2
    low.increment.stub.StartIncrementMove.assert_not_called()
    low.increment.stub.StopIncrementMove.assert_not_called()
    assert low.servo.mock_calls == []


def test_overrides_partial_pose_and_config_is_independent(setup):
    create, config, low = setup
    client = create(config)
    original = deepcopy(client._increment_move_config)
    client.set_increment_move_base(
        [0.0] * 6, task_no=-(2**31), group_no=2**32 - 1, tool_no=2**32 - 1,
        operation_timeout=-(2**31), use_redundant_axis=True, aux=2.5,
        pos_config={"side": "BACK", "ex1": True}, frame_aux_no=2**32 - 1, timeout=2.5,
    )
    rpc = low.increment.stub.SetIncrementMove
    request = rpc.call_args.args[0]
    item = request.requests[0]
    assert (request.task_no, request.timeout, item.group_no, item.tool_no, item.frame_aux_no) == (
        -(2**31), -(2**31), 2**32 - 1, 2**32 - 1, 2**32 - 1
    )
    assert rpc.call_args.kwargs["timeout"] == 2.5
    assert item.base.aux == 2.5
    assert (item.base.pos_config.side, item.base.pos_config.elbow, item.base.pos_config.ex1) == (2, 1, True)
    assert client._increment_move_config == original
    client.set_increment_move_robot([0.0] * 6, task_no=2**31 - 1, operation_timeout=2**31 - 1)
    item = rpc.call_args.args[0].requests[0]
    assert item.robot.aux == 0.0 and item.robot.pos_config.side == 1 and item.tool_no == 0


@pytest.mark.parametrize("kind", ["pulse", "angle"])
@pytest.mark.parametrize("position", [[], [0] * 30])
def test_unlimited_axis_counts(setup, kind, position):
    create, _, low = setup
    if kind == "angle":
        position = [float(item) for item in position]
    getattr(create(), f"set_increment_move_{kind}")(position, task_no=1)
    item = low.increment.stub.SetIncrementMove.call_args.args[0].requests[0]
    assert list(getattr(item, kind).pos) == position


def test_redundant_axis_overrides_both_directions(setup):
    create, config, low = setup
    config["robot"].update(use_redundant_axis=True, aux=3.0)
    client = create(config)
    client.set_increment_move_base([0.0] * 6, task_no=1)
    assert low.increment.stub.SetIncrementMove.call_args.args[0].requests[0].base.aux == 3.0
    client.set_increment_move_base([0.0] * 6, task_no=1, use_redundant_axis=False)
    assert low.increment.stub.SetIncrementMove.call_args.args[0].requests[0].base.aux == 0.0
    with pytest.raises(YNXValidationError, match="aux"):
        client.set_increment_move_base([0.0] * 6, task_no=1, use_redundant_axis=False, aux=1.0)
    assert low.increment.stub.SetIncrementMove.call_count == 2


@pytest.mark.parametrize("kind,position", [
    ("pulse", [1]), ("angle", [1.0]),
    ("base", [0.0] * 6), ("robot", [0.0] * 6),
])
def test_optional_frame_and_individual_overrides(setup, kind, position):
    create, config, low = setup
    config["robot"].update(group_no=5, tool_no=6)
    config["increment_move_set"]["operation_timeout"] = 7
    client = create(config)
    getattr(client, f"set_increment_move_{kind}")(position, task_no=1, group_no=0, frame_aux_no=0)
    request = low.increment.stub.SetIncrementMove.call_args.args[0]
    item = request.requests[0]
    assert (item.group_no, item.tool_no, request.timeout) == (0, 6, 7)
    assert item.HasField("frame_aux_no") and item.frame_aux_no == 0


def test_overrides_replace_invalid_yaml_values(setup):
    create, config, low = setup
    config["robot"].update(
        group_no=-1, tool_no=True,
        use_redundant_axis="invalid", aux="invalid",
    )
    config["increment_move_set"]["operation_timeout"] = 2**31
    config["robot"]["pos_config"]["side"] = "invalid"
    client = create(config)
    client.set_increment_move_base(
        [0.0] * 6, task_no=1, group_no=1, tool_no=2, operation_timeout=3,
        use_redundant_axis=True, aux=4.0, pos_config={"side": "BACK"},
    )
    request = low.increment.stub.SetIncrementMove.call_args.args[0]
    assert (request.requests[0].group_no, request.requests[0].tool_no, request.timeout) == (1, 2, 3)
    assert request.requests[0].base.aux == 4.0
    assert request.requests[0].base.pos_config.side == 2


def test_missing_or_invalid_section_does_not_block_existing_features(setup):
    create, config, low = setup
    del config["increment_move_set"]
    client = create(config)
    low.servo.power_off_servos.return_value = SimpleNamespace(status=StatusCode(1, "STATUS_SUCCESS"), timestamp=4)
    assert client.servo_off() == (StatusCode(1, "STATUS_SUCCESS"), 4)
    with pytest.raises(ynx_client.YNXError, match="increment_move_set"):
        client.set_increment_move_pulse([1], task_no=1)
    config["increment_move_set"] = "invalid"
    with pytest.raises(ynx_client.YNXError, match="increment_move_set"):
        create(config)
    low.increment.stub.SetIncrementMove.assert_not_called()


def test_incomplete_settings_can_be_overridden_and_axis_types_ignore_cartesian(setup):
    create, config, low = setup
    config["robot"] = {"use_redundant_axis": "invalid", "pos_config": {"side": "invalid"}}
    config["increment_move_set"] = {}
    client = create(config)
    client.set_increment_move_angle([1.0], task_no=1, group_no=0, tool_no=0, operation_timeout=1)
    with pytest.raises(ynx_client.YNXError, match="group_no"):
        client.set_increment_move_angle([1.0], task_no=1)
    config["robot"] = {}
    client = create(config)
    pose = dict(side="BACK", elbow="UPPER", flip="NO_FLIP", r180="LESS_THAN_180",
                t180="LESS_THAN_180", s180="LESS_THAN_180", ex1=False, ex2=False)
    client.set_increment_move_robot([0.0] * 6, task_no=1, group_no=1, tool_no=2, operation_timeout=3,
                                    use_redundant_axis=True, aux=1.0, pos_config=pose)
    assert low.increment.stub.SetIncrementMove.call_args.args[0].requests[0].robot.aux == 1.0


@pytest.mark.parametrize("change", [
    {"group_no": -1}, {"group_no": 2**32}, {"tool_no": True},
    {"operation_timeout": 2**31}, {"operation_timeout": -(2**31)-1},
    {"use_redundant_axis": "false"}, {"use_redundant_axis": True, "aux": True},
    {"pos_config": {"side": "INVALID"}}, {"pos_config": {"unknown": "FRONT"}},
])
def test_invalid_yaml_deferred_to_affected_method(setup, change):
    create, config, low = setup
    section = "increment_move_set" if "operation_timeout" in change else "robot"
    config[section].update(change)
    client = create(config)
    with pytest.raises(ynx_client.YNXError):
        client.set_increment_move_base([0.0] * 6, task_no=1)
    low.increment.stub.SetIncrementMove.assert_not_called()


@pytest.mark.parametrize("kwargs", [
    {"group_no": -1}, {"group_no": 2**32}, {"group_no": True},
    {"tool_no": -1}, {"tool_no": 2**32}, {"operation_timeout": 2**31},
    {"operation_timeout": -(2**31)-1}, {"frame_aux_no": -1}, {"frame_aux_no": 2**32},
    {"use_redundant_axis": 1}, {"use_redundant_axis": True, "aux": True},
    {"pos_config": {"side": "INVALID"}}, {"pos_config": {"extra": True}},
    {"pos_config": {"ex1": 1}}, {"pos_config": []}, {"timeout": True},
])
def test_invalid_overrides_rejected_before_rpc(setup, kwargs):
    create, _, low = setup
    with pytest.raises(YNXValidationError):
        create().set_increment_move_base([0.0] * 6, task_no=1, **kwargs)
    low.increment.stub.SetIncrementMove.assert_not_called()


@pytest.mark.parametrize("kind,task,position", [
    ("pulse", True, [1]), ("pulse", 2**31, [1]), ("pulse", -(2**31)-1, [1]),
    ("pulse", 1, [True]), ("pulse", 1, [2**31]), ("pulse", 1, [-(2**31)-1]),
    ("pulse", 1, (1,)), ("angle", 1, ["1"]), ("angle", 1, [True]),
    ("base", 1, [0.0] * 5), ("robot", 1, [0.0] * 5 + ["1"]),
])
def test_invalid_inputs_rejected_before_rpc(setup, kind, task, position):
    create, _, low = setup
    with pytest.raises(YNXValidationError):
        getattr(create(), f"set_increment_move_{kind}")(position, task_no=task)
    low.increment.stub.SetIncrementMove.assert_not_called()


def test_failure_status_and_transport_no_retry(setup):
    create, _, low = setup
    client = create()
    rpc = low.increment.stub.SetIncrementMove
    rpc.return_value = motion_api_pb2.SetIncrementMoveResponse(
        status=5, timestamp=timestamp_pb2.Timestamp(time=456)
    )
    with pytest.raises(ynx_client.YNXError) as error:
        client.set_increment_move_pulse([1], task_no=1)
    assert (error.value.status.code, error.value.timestamp) == (5, 456)
    rpc.assert_called_once()
    rpc.reset_mock()
    class DeadlineExceeded(grpc.RpcError):
        def code(self):
            return grpc.StatusCode.DEADLINE_EXCEEDED

        def details(self):
            return "timeout"

    rpc.side_effect = DeadlineExceeded()
    with pytest.raises(ynx_client.YNXError, match="書き込み結果または移動状態は不明") as error:
        client.set_increment_move_pulse([1], task_no=1)
    assert isinstance(error.value.__cause__, YNXTransportError)
    assert (error.value.status, error.value.timestamp) == (None, None)
    rpc.assert_called_once()
    low.increment.stub.StartIncrementMove.assert_not_called()
    low.increment.stub.StopIncrementMove.assert_not_called()
    assert low.servo.mock_calls == []


def test_group_type_before_low_level_conversion(setup):
    create, _, low = setup
    client = create()
    client.increment_service = Mock()
    client.increment_service.set_increment_move.return_value = SimpleNamespace(
        status=StatusCode(1, "STATUS_SUCCESS"), timestamp=None
    )
    client.set_increment_move_angle([1.5], task_no=1, frame_aux_no=7)
    task, operation, groups = client.increment_service.set_increment_move.call_args.args
    assert (task, operation, len(groups), groups[0].position_type, groups[0].frame_aux_no) == (
        1, 1000, 1, PositionType.ANGLE, 7
    )


def test_shared_frame_and_group_and_invalid_unrelated_config(setup):
    create, config, low = setup
    config["robot"].update(group_no=3, frame_aux_no=7, use_redundant_axis="bad")
    client = create(config)
    client.start_increment_move()
    assert low.increment.stub.StartIncrementMove.call_args.args[0].control_group_bit == 8
    client.set_increment_move_pulse([1])
    item = low.increment.stub.SetIncrementMove.call_args.args[0].requests[0]
    assert item.frame_aux_no == 7
    client.set_increment_move_angle([1.0], frame_aux_no=9)
    item = low.increment.stub.SetIncrementMove.call_args.args[0].requests[0]
    assert item.frame_aux_no == 9
    with pytest.raises(ynx_client.YNXError):
        client.set_increment_move_base([0.0] * 6)


@pytest.mark.parametrize("kind,position", [
    ("pulse", [1]), ("angle", [1.0]),
    ("base", [0.0] * 6), ("robot", [0.0] * 6),
])
def test_task_lifecycle_and_override(setup, kind, position):
    create, _, low = setup
    client = create()
    method = getattr(client, f"set_increment_move_{kind}")
    with pytest.raises(ynx_client.YNXError, match="タスク番号"):
        method(position)
    with pytest.raises(ynx_client.YNXError, match="タスク番号"):
        client.stop_increment_move()
    method(position, task_no=7)
    assert low.increment.stub.SetIncrementMove.call_args.args[0].task_no == 7
    assert client.start_increment_move() == (StatusCode(1, "STATUS_SUCCESS"), 123, 42)
    start = low.increment.stub.StartIncrementMove.call_args
    assert start.args[0].control_group_bit == 1
    assert not start.args[0].HasField("task_no")
    assert start.kwargs["timeout"] == 5
    method(position, group_no=9)
    assert low.increment.stub.SetIncrementMove.call_args.args[0].task_no == 42
    method(position, task_no=0)
    assert low.increment.stub.SetIncrementMove.call_args.args[0].task_no == 0
    assert client.stop_increment_move(timeout=2) == (StatusCode(1, "STATUS_SUCCESS"), 123)
    stop = low.increment.stub.StopIncrementMove.call_args
    assert stop.args[0].task_no == 42 and stop.kwargs["timeout"] == 2
    with pytest.raises(ynx_client.YNXError, match="タスク番号"):
        method(position)
    assert low.servo.mock_calls == []


@pytest.mark.parametrize("group", [0, 31])
def test_start_group_and_task_override(setup, group):
    create, config, low = setup
    config["robot"]["group_no"] = group
    client = create(config)
    client.start_increment_move(task_no=-7, timeout=2.5)
    call = low.increment.stub.StartIncrementMove.call_args
    assert (call.args[0].control_group_bit, call.args[0].task_no, call.kwargs["timeout"]) == (
        1 << group, -7, 2.5
    )
    client.start_increment_move(group_no=31 - group)
    assert low.increment.stub.StartIncrementMove.call_args.args[0].control_group_bit == 1 << (31 - group)


@pytest.mark.parametrize("group", [-1, 32, True, 1.0])
def test_start_invalid_group_argument_and_yaml(setup, group):
    create, config, low = setup
    client = create()
    with pytest.raises(YNXValidationError):
        client.start_increment_move(group_no=group)
    config["robot"]["group_no"] = group
    with pytest.raises(ynx_client.YNXError):
        create(config).start_increment_move()
    low.increment.stub.StartIncrementMove.assert_not_called()


def test_start_override_without_yaml_and_invalid_arguments(setup):
    create, config, low = setup
    del config["robot"]
    client = create(config)
    with pytest.raises(ynx_client.YNXError):
        client.start_increment_move()
    client.start_increment_move(group_no=31)
    for kwargs in ({"task_no": True}, {"task_no": 2**31}, {"timeout": True}):
        with pytest.raises(YNXValidationError):
            client.start_increment_move(group_no=0, **kwargs)
    assert low.increment.stub.StartIncrementMove.call_count == 1


@pytest.mark.parametrize("operation", ["start", "stop"])
@pytest.mark.parametrize("failure", ["status", "transport", "validation"])
def test_start_stop_failure_retains_previous_task(setup, operation, failure):
    create, _, low = setup
    client = create()
    client.start_increment_move()
    rpc = getattr(low.increment.stub, operation.capitalize() + "IncrementMove")
    rpc.reset_mock()
    if failure == "status":
        rpc.return_value = (motion_api_pb2.StartIncrementMoveResponse(status=5, task_no=99)
                            if operation == "start" else motion_api_pb2.StopIncrementMoveResponse(status=5))
    elif failure == "transport":
        class DeadlineExceeded(grpc.RpcError):
            def code(self):
                return grpc.StatusCode.DEADLINE_EXCEEDED

            def details(self):
                return "timeout"
        rpc.side_effect = DeadlineExceeded()
    with pytest.raises(YNXValidationError if failure == "validation" else ynx_client.YNXError) as error:
        getattr(client, operation + "_increment_move")(**({"timeout": True} if failure == "validation" else {}))
    assert rpc.call_count == (0 if failure == "validation" else 1)
    if failure == "transport":
        assert "移動状態は不明" in str(error.value)
    client.set_increment_move_pulse([1])
    assert low.increment.stub.SetIncrementMove.call_args.args[0].task_no == 42


def test_repeated_start_replaces_task_and_old_signature_rejected(setup):
    create, _, low = setup
    client = create()
    client.start_increment_move()
    low.increment.stub.StartIncrementMove.return_value.task_no = 77
    client.start_increment_move(group_no=3)
    client.set_increment_move_pulse([1])
    assert low.increment.stub.SetIncrementMove.call_args.args[0].task_no == 77
    with pytest.raises(TypeError):
        client.set_increment_move_pulse(77, [1])


def test_task_is_instance_local_and_set_failure_keeps_it(setup):
    create, _, low = setup
    first, second = create(), create()
    first.start_increment_move()
    with pytest.raises(ynx_client.YNXError, match="タスク番号"):
        second.stop_increment_move()
    low.increment.stub.SetIncrementMove.return_value.status = 5
    with pytest.raises(ynx_client.YNXError):
        first.set_increment_move_pulse([1], task_no=7)
    first.stop_increment_move()
    assert low.increment.stub.StopIncrementMove.call_args.args[0].task_no == 42


@pytest.mark.parametrize("operation", ["start", "set", "stop"])
def test_non_integer_success_status_does_not_change_task(setup, operation):
    create, _, _ = setup
    client = create()
    client.increment_service = Mock()
    client.increment_service.start_increment_move.return_value = SimpleNamespace(
        status=StatusCode(1, "SUCCESS"), timestamp=None, task_no=42
    )
    client.start_increment_move()
    method = getattr(client.increment_service, operation + "_increment_move")
    method.return_value = SimpleNamespace(
        status=StatusCode(True, "INVALID"), timestamp=None, task_no=99
    )
    with pytest.raises(ynx_client.YNXError):
        if operation == "set":
            client.set_increment_move_pulse([1])
        else:
            getattr(client, operation + "_increment_move")()
    assert client._increment_move_task_no == 42
