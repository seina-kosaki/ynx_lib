import ast
import re
from pathlib import Path

import pytest

import build_stubs

PUBLIC_STUB = '''
from _typeshed import Incomplete
from dataclasses import dataclass

class Client:
    """クライアント。"""
    channel: int
    _private: Incomplete
    def __init__(self, value: int) -> None:
        """初期化する。"""
    def get(self, no: int, timeout: float | None = None) -> int:
        """取得する。"""
    def _hidden(self) -> Incomplete: ...

@dataclass(frozen=True)
class Item:
    """項目。"""
    code: int
    name: str

def helper(value: int) -> str:
    """補助関数。"""

def _private_helper() -> None: ...
'''


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_public_stub_detection():
    assert build_stubs.is_public_stub(Path("client/rcs_client.pyi"))
    assert build_stubs.is_public_stub(Path("client/services/__init__.pyi"))
    assert not build_stubs.is_public_stub(Path("client/_job_operations.pyi"))
    assert not build_stubs.is_public_stub(Path("client/types/_position_conversion.pyi"))


def test_incomplete_only_reported_in_public_parts(tmp_path):
    _write(tmp_path, "client/api.pyi", PUBLIC_STUB)
    _write(tmp_path, "client/_private.pyi", "from _typeshed import Incomplete\nvalue: Incomplete\n")
    assert build_stubs.find_public_incomplete(tmp_path) == []
    build_stubs.check_public_incomplete(tmp_path)

    _write(
        tmp_path,
        "client/services/bad.pyi",
        "from _typeshed import Incomplete\n"
        "logger: Incomplete\n"
        "class API:\n"
        "    stub: Incomplete\n"
        "    def call(self, x: Incomplete) -> None: ...\n"
        "    def ret(self) -> list[Incomplete]: ...\n",
    )
    found = build_stubs.find_public_incomplete(tmp_path)
    assert found == [
        "client/services/bad.pyi: logger (line 2)",
        "client/services/bad.pyi: API.stub (line 4)",
        "client/services/bad.pyi: API.call() (line 5)",
        "client/services/bad.pyi: API.ret() (line 6)",
    ]
    with pytest.raises(RuntimeError, match="Incomplete"):
        build_stubs.check_public_incomplete(tmp_path)


def test_api_index_contains_public_signatures_and_docstrings(tmp_path):
    _write(tmp_path, "client/api.pyi", PUBLIC_STUB)
    _write(tmp_path, "client/_private.pyi", "class Hidden:\n    def run(self) -> None: ...\n")
    _write(tmp_path, "client/__init__.pyi", "")

    text = build_stubs.build_api_index(tmp_path, package_name="ynx_lib", title="ynx_lib API Reference", version="0.1.0")

    assert text.startswith("# ynx_lib API Reference\n\nVersion: `0.1.0`\n")
    assert "## `ynx_lib.client.api`" in text
    assert "### Class `Client`" in text
    assert "### Class `Item`" in text
    assert "### Function `helper`" in text
    assert "クライアント。" in text and "取得する。" in text and "補助関数。" in text
    assert "def get(self, no: int, timeout: float | None=None) -> int:" in text
    assert "code: int" in text
    assert "Hidden" not in text and "_hidden" not in text and "_private" not in text
    assert "## `ynx_lib.client`\n" not in text
    for block in text.split("```python\n")[1:]:
        ast.parse(block.split("```", 1)[0])


def test_api_anchor_id_rule():
    assert build_stubs.api_anchor_id("module", "ynx_lib.client.rcs_client") == "module-ynx_lib-client-rcs_client"
    assert (
        build_stubs.api_anchor_id("class", "ynx_lib.client.rcs_client", "RCSClient")
        == "class-ynx_lib-client-rcs_client-RCSClient"
    )
    assert build_stubs.api_anchor_id("function", "ynx_lib.client.api", "helper") == "function-ynx_lib-client-api-helper"


def test_api_index_headings_have_stable_unique_anchors(tmp_path):
    _write(tmp_path, "client/api.pyi", PUBLIC_STUB)
    _write(tmp_path, "client/__init__.pyi", "class Root:\n    def run(self) -> None: ...\n")
    _write(
        tmp_path,
        "client/services/api.pyi",
        "from typing import overload\n"
        "class Client: ...\n"
        "@overload\n"
        "def helper(value: int) -> int: ...\n"
        "@overload\n"
        "def helper(value: str) -> str: ...\n",
    )

    text = build_stubs.build_api_index(tmp_path, package_name="ynx_lib", title="T", version="0.1.0")

    assert '<a id="module-ynx_lib-client"></a>\n## `ynx_lib.client`\n' in text
    assert '<a id="class-ynx_lib-client-Root"></a>\n### Class `Root`\n' in text
    assert '<a id="module-ynx_lib-client-api"></a>\n## `ynx_lib.client.api`\n' in text
    assert '<a id="class-ynx_lib-client-api-Client"></a>\n### Class `Client`\n' in text
    assert '<a id="class-ynx_lib-client-api-Item"></a>\n### Class `Item`\n' in text
    assert '<a id="function-ynx_lib-client-api-helper"></a>\n### Function `helper`\n' in text
    assert '<a id="class-ynx_lib-client-services-api-Client"></a>\n### Class `Client`\n' in text
    assert '<a id="function-ynx_lib-client-services-api-helper"></a>\n' in text
    assert '<a id="function-ynx_lib-client-services-api-helper-2"></a>\n' in text

    lines = text.splitlines()
    headings = [index for index, line in enumerate(lines) if line.startswith(("## ", "### "))]
    assert headings
    assert all(re.fullmatch(r'<a id="[A-Za-z0-9_-]+"></a>', lines[index - 1]) for index in headings)
    ids = re.findall(r'<a id="([^"]+)"></a>', text)
    assert len(ids) == len(headings) == len(set(ids))
    assert "_hidden" not in text and "Hidden" not in text

    assert build_stubs.build_api_index(tmp_path, package_name="ynx_lib", title="T", version="0.1.0") == text


def test_write_api_index(tmp_path):
    _write(tmp_path / "pkg", "client/api.pyi", PUBLIC_STUB)
    output = build_stubs.write_api_index(
        tmp_path / "pkg", tmp_path / "dist" / "API_INDEX.md", package_name="ynx_lib", title="T", version="1.2.3",
    )
    assert output.read_text(encoding="utf-8").startswith("# T\n")
