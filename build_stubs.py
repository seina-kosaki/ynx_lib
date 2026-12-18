"""ビルド時に.pyiを生成し、公開部分の検査とAPI_INDEX.mdの生成を行う。

build_wheel.pyから使用する。CythonやsetuptoolsをimportしないためCI単体テストから検証できる。
"""

from __future__ import annotations

import ast
import copy
import shutil
import subprocess
import sys
from pathlib import Path

INCOMPLETE_NAME = "Incomplete"


def is_public_name(name: str) -> bool:
    """公開名かを判定する。

    Args:
        name (str): モジュール名、クラス名、関数名または属性名。

    Returns:
        bool: 先頭`_`でない名前、または`__init__`等のdunder名ならTrue。
    """
    return not name.startswith("_") or (name.startswith("__") and name.endswith("__"))


def is_public_stub(relative_path: Path) -> bool:
    """パッケージルートからの相対パスが公開モジュールの.pyiかを判定する。

    Args:
        relative_path (Path): パッケージルートからの.pyiの相対パス。

    Returns:
        bool: 先頭`_`のモジュール・パッケージを含まない場合True。
    """
    parts = relative_path.with_suffix("").parts
    return all(is_public_name(part) for part in parts)


def generate_stubs(
    *,
    source_root: Path,
    package_name: str,
    source_files: list[str],
    stub_packages: list[str],
    work_dir: Path,
    output_root: Path,
) -> list[Path]:
    """mypyのstubgenで.pyiを生成し、配布用パッケージへ配置する。

    Args:
        source_root (Path): 元コードのルート。
        package_name (str): wheel内のパッケージ名。
        source_files (list[str]): source_rootから見た、配布パッケージを構成する.pyファイル。
        stub_packages (list[str]): .pyiを生成するsource_root直下のパッケージ名。
        work_dir (Path): 一時作業ディレクトリ。
        output_root (Path): .pyiの配置先（配布用パッケージのルート）。

    Returns:
        list[Path]: 配置した.pyiのパス。

    Raises:
        subprocess.CalledProcessError: stubgenに失敗した場合。
        RuntimeError: .pyiが生成されなかった場合。
    """
    if work_dir.exists():
        shutil.rmtree(work_dir)
    package_root = work_dir / "pkg" / package_name
    for relative_name in source_files:
        destination = package_root / relative_name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_root / relative_name, destination)

    stub_output = (work_dir / "out").resolve()
    command = [
        sys.executable,
        "-c",
        # mypyのwheelはmypycでコンパイル済みで`python -m mypy.stubgen`を実行できないためmain()を呼ぶ。
        "from mypy.stubgen import main; main()",
        "--include-docstrings",
        "-o",
        str(stub_output),
        *[f"{package_name}/{name}" for name in stub_packages],
    ]
    print(f"[stubgen] {' '.join(command)}")
    subprocess.run(command, check=True, cwd=work_dir / "pkg")

    generated_root = stub_output / package_name
    copied: list[Path] = []
    for stub_file in sorted(generated_root.rglob("*.pyi")):
        destination = output_root / stub_file.relative_to(generated_root)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(stub_file, destination)
        copied.append(destination)

    if not copied:
        msg = f".pyiが生成されませんでした。path={generated_root}"
        raise RuntimeError(msg)
    return copied


def _contains_incomplete(node: ast.AST | None) -> bool:
    if node is None:
        return False
    return any(
        (isinstance(child, ast.Name) and child.id == INCOMPLETE_NAME)
        or (isinstance(child, ast.Attribute) and child.attr == INCOMPLETE_NAME)
        for child in ast.walk(node)
    )


def _function_has_incomplete(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    arguments = node.args
    all_args = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
    if arguments.vararg is not None:
        all_args.append(arguments.vararg)
    if arguments.kwarg is not None:
        all_args.append(arguments.kwarg)
    return _contains_incomplete(node.returns) or any(_contains_incomplete(arg.annotation) for arg in all_args)


def _incomplete_in_body(body: list[ast.stmt], prefix: str) -> list[str]:
    found: list[str] = []
    for node in body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if is_public_name(node.target.id) and _contains_incomplete(node.annotation):
                found.append(f"{prefix}{node.target.id} (line {node.lineno})")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if is_public_name(node.name) and _function_has_incomplete(node):
                found.append(f"{prefix}{node.name}() (line {node.lineno})")
        elif isinstance(node, ast.ClassDef) and is_public_name(node.name):
            found.extend(_incomplete_in_body(node.body, f"{prefix}{node.name}."))
    return found


def find_public_incomplete(stub_root: Path) -> list[str]:
    """公開部分の.pyiに残る`Incomplete`を検出する。

    Args:
        stub_root (Path): 配布用パッケージのルート。

    Returns:
        list[str]: `相対パス: 名前 (line N)`形式の検出結果。
    """
    found: list[str] = []
    for stub_file in sorted(stub_root.rglob("*.pyi")):
        relative_path = stub_file.relative_to(stub_root)
        if not is_public_stub(relative_path):
            continue
        tree = ast.parse(stub_file.read_text(encoding="utf-8"))
        found.extend(f"{relative_path.as_posix()}: {item}" for item in _incomplete_in_body(tree.body, ""))
    return found


def check_public_incomplete(stub_root: Path) -> None:
    """公開部分の.pyiに`Incomplete`が残っていればビルドを失敗させる。

    Args:
        stub_root (Path): 配布用パッケージのルート。

    Raises:
        RuntimeError: `Incomplete`が残っている場合。
    """
    found = find_public_incomplete(stub_root)
    if found:
        details = "\n".join(f"  - {item}" for item in found)
        msg = f"公開部分の.pyiにIncompleteが残っています。型注釈を追加してください。\n{details}"
        raise RuntimeError(msg)


def _public_members(body: list[ast.stmt]) -> list[ast.stmt]:
    return [
        node
        for node in body
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_")
    ]


def _class_header(node: ast.ClassDef) -> str:
    docstring = ast.get_docstring(node, clean=False)
    body: list[ast.stmt] = []
    if docstring is not None:
        body.append(ast.Expr(value=ast.Constant(value=docstring)))
    body.extend(
        child
        for child in node.body
        if isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name) and is_public_name(child.target.id)
    )
    header = copy.copy(node)
    header.body = body or [ast.Expr(value=ast.Constant(value=...))]
    return ast.unparse(ast.fix_missing_locations(header))


def api_anchor_id(kind: str, module: str, name: str | None = None) -> str:
    """API_INDEX.mdの見出しに付与するアンカーIDを生成する。

    Args:
        kind (str): `module`、`class`または`function`。
        module (str): ドット区切りのモジュール名。
        name (str | None): クラス名または関数名。モジュール見出しではNone。

    Returns:
        str: `<kind>-<モジュール名の.を-に置換>[-<name>]`形式のID。
    """
    parts = [kind, module.replace(".", "-")]
    if name is not None:
        parts.append(name)
    return "-".join(parts)


def _anchor(anchor_id: str, used_ids: set[str]) -> str:
    # stubの@overload等で同名見出しが重複した場合も一意になるよう連番を付ける。
    unique_id = anchor_id
    suffix = 2
    while unique_id in used_ids:
        unique_id = f"{anchor_id}-{suffix}"
        suffix += 1
    used_ids.add(unique_id)
    return f'<a id="{unique_id}"></a>'


def build_api_index(stub_root: Path, *, package_name: str, title: str, version: str) -> str:
    """公開.pyiからAPI_INDEX.mdの内容を生成する。

    Args:
        stub_root (Path): 配布用パッケージのルート。
        package_name (str): import名。
        title (str): 文書タイトル。
        version (str): パッケージバージョン。

    Returns:
        str: Markdown本文。
    """
    lines = [
        f"# {title}",
        "",
        f"Version: `{version}`",
        "",
        "> Generated automatically from public `.pyi` type stubs.",
        "",
    ]
    used_ids: set[str] = set()

    for stub_path in sorted(stub_root.rglob("*.pyi")):
        relative_path = stub_path.relative_to(stub_root)
        if not is_public_stub(relative_path):
            continue
        tree = ast.parse(stub_path.read_text(encoding="utf-8"))
        members = _public_members(tree.body)
        if not members:
            continue

        parts = list(relative_path.with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        module = ".".join([package_name, *parts])
        lines.extend([_anchor(api_anchor_id("module", module), used_ids), f"## `{module}`", ""])

        for node in members:
            if isinstance(node, ast.ClassDef):
                lines.extend(
                    [
                        _anchor(api_anchor_id("class", module, node.name), used_ids),
                        f"### Class `{node.name}`",
                        "",
                        "```python",
                        _class_header(node),
                        "```",
                        "",
                    ],
                )
                methods = [
                    child
                    for child in node.body
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and (not child.name.startswith("_") or child.name == "__init__")
                ]
                for method in methods:
                    lines.extend(["```python", ast.unparse(method), "```", ""])
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                lines.extend(
                    [
                        _anchor(api_anchor_id("function", module, node.name), used_ids),
                        f"### Function `{node.name}`",
                        "",
                        "```python",
                        ast.unparse(node),
                        "```",
                        "",
                    ],
                )

    return "\n".join(lines).rstrip() + "\n"


def write_api_index(stub_root: Path, output_path: Path, *, package_name: str, title: str, version: str) -> Path:
    """API_INDEX.mdを書き出す。

    Args:
        stub_root (Path): 配布用パッケージのルート。
        output_path (Path): 出力先。
        package_name (str): import名。
        title (str): 文書タイトル。
        version (str): パッケージバージョン。

    Returns:
        Path: 出力先。
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    content = build_api_index(stub_root, package_name=package_name, title=title, version=version)
    output_path.write_text(content, encoding="utf-8", newline="\n")
    return output_path
