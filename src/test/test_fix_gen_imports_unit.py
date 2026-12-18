from pathlib import Path

import pytest

import fix_gen_imports

PB2 = (
    "from google.protobuf import descriptor as _descriptor\r\n"
    "from google.protobuf import timestamp_pb2 as google_dot_protobuf_dot_timestamp__pb2\r\n"
    "from gen import timestamp_pb2 as rcs_dot_v1_dot_timestamp__pb2\r\n"
    "from rcs.v1 import position_types_pb2 as rcs_dot_v1_dot_position__types__pb2\r\n"
)
GRPC = (
    "import grpc\n"
    "\n"
    "import alarm_api_pb2 as rcs_dot_v1_dot_alarm__api__pb2\n"
    "from . import timestamp_pb2\n"
)


def _make_gen(tmp_path: Path) -> Path:
    gen = tmp_path / "gen"
    gen.mkdir()
    (gen / "__init__.py").write_text("from gen import alarm_api_pb2\n", encoding="utf-8")
    (gen / "timestamp_pb2.py").write_text("", encoding="utf-8")
    (gen / "position_types_pb2.py").write_text("", encoding="utf-8")
    (gen / "alarm_api_pb2.py").write_bytes(PB2.encode("utf-8"))
    (gen / "alarm_api_pb2_grpc.py").write_bytes(GRPC.encode("utf-8"))
    (gen / "helper.py").write_text("from gen import timestamp_pb2\n", encoding="utf-8")
    return gen


def test_rewrites_sibling_imports_and_keeps_external_imports(tmp_path):
    gen = _make_gen(tmp_path)

    changed = fix_gen_imports.fix_gen_imports(gen)

    assert sorted(path.name for path in changed) == ["alarm_api_pb2.py", "alarm_api_pb2_grpc.py"]
    assert (gen / "alarm_api_pb2.py").read_bytes().decode("utf-8") == (
        "from google.protobuf import descriptor as _descriptor\r\n"
        "from google.protobuf import timestamp_pb2 as google_dot_protobuf_dot_timestamp__pb2\r\n"
        "from . import timestamp_pb2 as rcs_dot_v1_dot_timestamp__pb2\r\n"
        "from . import position_types_pb2 as rcs_dot_v1_dot_position__types__pb2\r\n"
    )
    assert (gen / "alarm_api_pb2_grpc.py").read_text(encoding="utf-8") == (
        "import grpc\n"
        "\n"
        "from . import alarm_api_pb2 as rcs_dot_v1_dot_alarm__api__pb2\n"
        "from . import timestamp_pb2\n"
    )
    # 生成ファイル以外は変更しない
    assert (gen / "__init__.py").read_text(encoding="utf-8") == "from gen import alarm_api_pb2\n"
    assert (gen / "helper.py").read_text(encoding="utf-8") == "from gen import timestamp_pb2\n"


def test_is_idempotent(tmp_path):
    gen = _make_gen(tmp_path)
    fix_gen_imports.fix_gen_imports(gen)
    snapshot = {path.name: path.read_bytes() for path in gen.iterdir()}

    assert fix_gen_imports.fix_gen_imports(gen) == []
    assert {path.name: path.read_bytes() for path in gen.iterdir()} == snapshot


def test_main_uses_gen_dir_argument(tmp_path, capsys):
    gen = _make_gen(tmp_path)

    assert fix_gen_imports.main(["--gen-dir", str(gen)]) == 0
    assert "2 file(s) changed." in capsys.readouterr().out


def test_missing_gen_dir_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        fix_gen_imports.fix_gen_imports(tmp_path / "missing")


def test_repository_gen_has_no_absolute_gen_imports():
    gen = Path(fix_gen_imports.DEFAULT_GEN_DIR)
    sibling_modules = {path.stem for path in gen.glob("*.py") if path.stem != "__init__"}

    for path in fix_gen_imports.generated_files(gen):
        source = path.read_bytes().decode("utf-8")
        assert fix_gen_imports.rewrite_source(source, sibling_modules) == source, path.name
