import ast
import importlib
import re
from pathlib import Path

import build_profiles
from build_profiles import BUILD_PROFILES, BuildMode

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"


def _python_files() -> list[Path]:
    return [
        path
        for directory in (SRC / "client", SRC / "gen")
        for path in directory.rglob("*.py")
        if "__pycache__" not in path.parts
    ] + [SRC / "__init__.py"]


def test_packaged_sources_do_not_modify_sys_path_or_import_gen_absolutely():
    for path in _python_files():
        source = path.read_text(encoding="utf-8")
        assert "sys.path" not in source, path
        assert not re.search(r"^\s*(from gen\b|import gen\b)", source, re.MULTILINE), path


def test_root_exports():
    module = importlib.import_module("src")
    exceptions = importlib.import_module("src.client.exceptions")
    expected = {"YNXClient", "YNXError", "RCSClient"}
    expected |= {name for name, value in vars(exceptions).items() if isinstance(value, type) and issubclass(value, BaseException) and value.__module__ == exceptions.__name__}
    for types_module in (SRC / "client" / "types").glob("*.py"):
        if types_module.name.startswith("_"):
            continue
        tree = ast.parse(types_module.read_text(encoding="utf-8"))
        expected |= {node.name for node in tree.body if isinstance(node, ast.ClassDef) and not node.name.startswith("_")}

    assert set(module.__all__) == expected
    assert {"YNXClientError", "YNXTransportError", "YNXValidationError"} <= expected
    for name in module.__all__:
        value = getattr(module, name)
        assert not value.__module__.startswith("src.gen"), name


def test_only_ynx_lib_profile_is_defined():
    assert list(BUILD_PROFILES) == ["ynx-lib"]
    assert not any(name.startswith("ASYNC_DATA_LAYER") for name in vars(build_profiles))


def test_ynx_lib_profile():
    profile = BUILD_PROFILES["ynx-lib"]

    assert profile.lib_name == "ynx_lib"
    assert profile.package_name == "ynx_lib"
    assert profile.version == "0.1.0"
    assert profile.default_build_mode is BuildMode.BINARY
    assert profile.make_py_typed is True
    assert profile.python_requires == ">=3.10,<3.13"
    assert profile.install_requires == ["grpcio", "protobuf", "PyYAML"]
    assert profile.classifiers == ["License :: Other/Proprietary License"]
    assert profile.stub_packages == ["client"]

    compiled = {spec.source_file for spec in profile.module_specs if spec.compile_to_extension}
    plain = {spec.source_file for spec in profile.module_specs if not spec.compile_to_extension}
    client_sources = {
        path.relative_to(SRC).as_posix() for path in (SRC / "client").rglob("*.py") if path.name != "__init__.py"
    }
    gen_sources = {path.relative_to(SRC).as_posix() for path in (SRC / "gen").glob("*_pb2*.py")}
    assert compiled == client_sources
    assert plain == gen_sources

    sources = compiled | plain
    for excluded in ("test/", "test_client/", "test_service/", "logger_setup.py", "logging_config.py"):
        assert not any(source.startswith(excluded) for source in sources)
    assert all(not str(path).startswith(("gen", "src", "test")) for path in profile.package_dirs)
    assert all(path.parts[0] == "ynx_lib" for path in profile.package_dirs)
    assert build_profiles.Path is Path
