import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLIENT_CHECK_ROOT = ROOT / "src" / "test_client"
SERVICE_PATHS = {
    "services/alarm_check.py",
    "services/io_check.py",
    "services/variable_check.py",
    "services/p_variable_check.py",
    "services/monitor_check.py",
}
WORKFLOW_PATHS = {
    "workflows/servo_on_off_workflow_check.py",
    "workflows/increment_move_workflow_check.py",
    "workflows/job_control_workflow_check.py",
}
ENTRY_POINTS = sorted(SERVICE_PATHS | WORKFLOW_PATHS)


def test_p_service_calls_public_methods_directly_in_main():
    path = CLIENT_CHECK_ROOT / "services/p_variable_check.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    main = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "main"
    )
    assignments = [
        node
        for node in ast.walk(main)
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Attribute)
        and isinstance(node.value.func.value, ast.Name)
        and node.value.func.value.id == "client"
    ]
    assert [node.value.func.attr for node in assignments] == [
        "read_p_value", "read_p_value_stream", "write_p_value_pulse",
        "write_p_value_base", "write_p_value_robot", "write_p_value_user",
        "write_p_value_tool",
    ]
    assert [
        [ast.unparse(arg) for arg in node.value.args]
        for node in assignments
    ] == [
        ["NO"], ["NO"], ["PULSE_NO", "PULSE_POSITION"],
        ["BASE_NO", "BASE_POSITION"], ["ROBOT_NO", "ROBOT_POSITION"],
        ["NO", "POSITION"], ["TOOL_NO", "TOOL_POSITION"],
    ]
    input_names = {
        "NO", "POSITION", "PULSE_NO", "PULSE_POSITION", "BASE_NO",
        "BASE_POSITION", "ROBOT_NO", "ROBOT_POSITION", "TOOL_NO", "TOOL_POSITION",
    }
    declarations = {
        node.target.id: node
        for node in tree.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
        and node.target.id in input_names
    }
    assert declarations.keys() == input_names
    assert all(node.value is None for node in declarations.values())
    for node in assignments:
        if node.value.func.attr != "read_p_value_stream":
            assert isinstance(node.targets[0], ast.Tuple)
            assert len(node.targets[0].elts) == (
                4 if node.value.func.attr == "read_p_value" else 2
            )
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id.startswith(("check_", "_require_", "require_", "validate_"))
        for node in ast.walk(main)
    )


def test_entry_points_are_classified_and_old_paths_are_removed():
    actual = {
        path.relative_to(CLIENT_CHECK_ROOT).as_posix()
        for path in CLIENT_CHECK_ROOT.rglob("*.py")
        if path.parent.name in {"services", "workflows"}
    }
    assert actual == set(ENTRY_POINTS)
    assert not (CLIENT_CHECK_ROOT / "alarm_check.py").exists()
    assert not (CLIENT_CHECK_ROOT / "_client_check_common.py").exists()
    assert not (CLIENT_CHECK_ROOT / "_stream_check.py").exists()
    assert not (CLIENT_CHECK_ROOT / "workflows/robot_pos_variable_workflow_check.py").exists()


def test_entry_points_only_use_public_ynx_client_api():
    forbidden = (
        "src.client.services",
        "._from_config",
        "_from_config",
        "_load_config",
        "servo_service",
        "variables_service",
        "increment_service",
    )
    for relative in ENTRY_POINTS:
        source = (CLIENT_CHECK_ROOT / relative).read_text(encoding="utf-8")
        assert not any(item in source for item in forbidden), relative
        assert "YNXClient(CONFIG_PATH)" in source
        assert "response = client." not in source
        assert "run_client_check" not in source
        assert "_execute_selected_api" not in source


def test_main_calls_each_phase_directly_in_order():
    expected = {
        "services/alarm_check.py": [
            "read_alarm_error",
            "clear_alarm_error",
        ],
        "services/io_check.py": [
            "read_io_value",
            "read_io_value_stream",
            "write_io_value",
        ],
        "services/variable_check.py": [
            f"{operation}_{kind}_value{suffix}"
            for kind in ("b", "i", "d", "r", "s")
            for operation, suffix in (
                ("read", ""),
                ("read", "_stream"),
                ("write", ""),
            )
        ],
        "services/p_variable_check.py": [
            "read_p_value",
            "read_p_value_stream",
            "write_p_value_pulse",
            "write_p_value_base",
            "write_p_value_robot",
            "write_p_value_user",
            "write_p_value_tool",
        ],
        "services/monitor_check.py": [
            f"read_{kind}{suffix}"
            for kind in ("pulse", "axes_pos", "cartesian_pos", "feedback_pulse",
                         "feedback_axes_pos", "feedback_cartesian_pos", "feedback_torque")
            for suffix in ("", "_stream")
        ],
        "workflows/servo_on_off_workflow_check.py": [
            "servo_on",
            "servo_off",
        ],
        "workflows/increment_move_workflow_check.py": [
            "servo_on",
            "start_increment_move",
            "set_increment_move_pulse",
            "set_increment_move_angle",
            "set_increment_move_base",
            "set_increment_move_robot",
            "stop_increment_move",
            "servo_off",
        ],
        "workflows/job_control_workflow_check.py": [
            "servo_on",
            "start_job",
            "wait_job_end",
            "servo_off",
        ],
    }
    for relative in ENTRY_POINTS:
        path = CLIENT_CHECK_ROOT / relative
        tree = ast.parse(path.read_text(encoding="utf-8"))
        main = next(
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        if relative.startswith("services/"):
            calls = sorted(
                (
                    node
                    for node in ast.walk(main)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "client"
                ),
                key=lambda node: node.lineno,
            )
            actual = [node.func.attr for node in calls if node.func.attr != "close"]
        else:
            calls = sorted(
                (
                    node
                    for node in ast.walk(main)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "client"
                    and node.func.attr != "close"
                ),
                key=lambda node: node.lineno,
            )
            actual = [
                node.func.attr
                for node in calls
            ]
            expected_calls = expected[relative]
            assert actual == expected_calls, relative
        if relative.startswith("services/"):
            assert actual == expected[relative], relative
        assert any(isinstance(node, ast.Try) for node in main.body), relative
        source = path.read_text(encoding="utf-8")
        assert "\nAPI:" not in source
        assert "\nOPERATION:" not in source
        assert "\nKIND:" not in source


def test_target_service_rpcs_are_directly_called_and_unpacked_in_main():
    expected = {
        "services/alarm_check.py": ("read_alarm_error", "clear_alarm_error"),
        "services/io_check.py": (
            "read_io_value",
            "read_io_value_stream",
            "write_io_value",
        ),
        "services/monitor_check.py": tuple(
            f"read_{kind}{suffix}"
            for kind in ("pulse", "axes_pos", "cartesian_pos", "feedback_pulse",
                         "feedback_axes_pos", "feedback_cartesian_pos", "feedback_torque")
            for suffix in ("", "_stream")
        ),
        "services/variable_check.py": tuple(
            f"{operation}_{kind}_value{suffix}"
            for kind in ("b", "i", "d", "r", "s")
            for operation, suffix in (
                ("read", ""),
                ("read", "_stream"),
                ("write", ""),
            )
        ),
    }

    for relative, expected_calls in expected.items():
        path = CLIENT_CHECK_ROOT / relative
        tree = ast.parse(path.read_text(encoding="utf-8"))
        main = next(
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        direct_calls = [
            node
            for node in ast.walk(main)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "client"
            and node.func.attr != "close"
        ]
        assert [
            node.func.attr
            for node in sorted(direct_calls, key=lambda node: node.lineno)
        ] == list(expected_calls)
        if relative == "services/monitor_check.py":
            for node in direct_calls:
                assert not node.args
                assert [(kw.arg, ast.literal_eval(kw.value)) for kw in node.keywords] == (
                    [("timeout", 5)] if node.func.attr.endswith("_stream") else []
                )

        direct_rpc_assignments = [
            node
            for node in ast.walk(main)
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
            and isinstance(node.value.func.value, ast.Name)
            and node.value.func.value.id == "client"
            and node.value.func.attr != "close"
            and not node.value.func.attr.endswith("_stream")
        ]
        assert len(direct_rpc_assignments) == sum(
            not method.endswith("_stream") for method in expected_calls
        )
        assert all(
            len(node.targets) == 1 and isinstance(node.targets[0], ast.Tuple)
            for node in direct_rpc_assignments
        )

        forbidden_calls = {
            node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        assert "cast" not in forbidden_calls
        assert not any(
            name.startswith(("validate_", "require_"))
            for name in forbidden_calls
        )


def test_workflow_apis_are_directly_unpacked_in_main():
    expected = {
        "workflows/servo_on_off_workflow_check.py": (
            "servo_on",
            "servo_off",
        ),
        "workflows/job_control_workflow_check.py": (
            "servo_on",
            "start_job",
            "wait_job_end",
            "servo_off",
        ),
        "workflows/increment_move_workflow_check.py": (
            "servo_on",
            "start_increment_move",
            "set_increment_move_pulse",
            "set_increment_move_angle",
            "set_increment_move_base",
            "set_increment_move_robot",
            "stop_increment_move",
            "servo_off",
        ),
    }

    for relative, expected_calls in expected.items():
        tree = ast.parse((CLIENT_CHECK_ROOT / relative).read_text(encoding="utf-8"))
        main = next(
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        assignments = [
            node
            for node in ast.walk(main)
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
            and isinstance(node.value.func.value, ast.Name)
            and node.value.func.value.id == "client"
            and node.value.func.attr != "close"
        ]
        assert [
            node.value.func.attr
            for node in sorted(assignments, key=lambda node: node.lineno)
        ] == list(expected_calls), relative
        assert all(
            len(node.targets) == 1 and isinstance(node.targets[0], ast.Tuple)
            for node in assignments
        ), relative


def test_workflows_do_not_duplicate_public_api_validation_or_casts():
    for relative in WORKFLOW_PATHS:
        tree = ast.parse((CLIENT_CHECK_ROOT / relative).read_text(encoding="utf-8"))
        forbidden = [
            node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and (
                node.func.id == "cast"
                or node.func.id.startswith(("validate_", "require_"))
            )
        ]
        assert forbidden == [], relative
