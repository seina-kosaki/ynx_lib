"""protocで再生成したsrc/genのimportをパッケージ内の相対importへ書き換える。

使い方:
    python fix_gen_imports.py [--gen-dir src/gen]

`from gen import X`や`from rcs.v1 import X`、`import X`のうち、
Xがgenディレクトリ内の生成モジュールであるものを`from . import X`へ書き換える。
`google.protobuf`などの外部パッケージのimportは変更しない。何度実行しても結果は変わらない。
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

DEFAULT_GEN_DIR = Path(__file__).resolve().parent / "src" / "gen"

_FROM_IMPORT = re.compile(
    r"^(?P<indent>[ \t]*)from[ \t]+(?P<package>[A-Za-z_][\w.]*)[ \t]+import[ \t]+(?P<module>\w+)(?P<rest>(?:[ \t]+as[ \t]+\w+)?[ \t]*(?:#[^\r\n]*)?)(?=\r?$)",
    re.MULTILINE,
)
_PLAIN_IMPORT = re.compile(
    r"^(?P<indent>[ \t]*)import[ \t]+(?P<module>\w+)(?P<rest>(?:[ \t]+as[ \t]+\w+)?[ \t]*(?:#[^\r\n]*)?)(?=\r?$)",
    re.MULTILINE,
)


def generated_files(gen_dir: Path) -> list[Path]:
    """書き換え対象の生成ファイル一覧を返す。

    Args:
        gen_dir (Path): protoc出力先ディレクトリ。

    Returns:
        list[Path]: `*_pb2.py`と`*_pb2_grpc.py`のパス。
    """
    return sorted(path for path in gen_dir.glob("*.py") if path.stem.endswith(("_pb2", "_pb2_grpc")))


def rewrite_source(source: str, sibling_modules: set[str]) -> str:
    """生成コード中の同一ディレクトリ内importを相対importへ書き換える。

    Args:
        source (str): 生成ファイルの内容。
        sibling_modules (set[str]): genディレクトリ内のモジュール名。

    Returns:
        str: 書き換え後の内容。
    """

    def replace_from(match: re.Match[str]) -> str:
        package = match["package"]
        if package == "google" or package.startswith("google.") or match["module"] not in sibling_modules:
            return match.group(0)
        return f"{match['indent']}from . import {match['module']}{match['rest']}"

    def replace_plain(match: re.Match[str]) -> str:
        if match["module"] not in sibling_modules:
            return match.group(0)
        return f"{match['indent']}from . import {match['module']}{match['rest']}"

    return _PLAIN_IMPORT.sub(replace_plain, _FROM_IMPORT.sub(replace_from, source))


def fix_gen_imports(gen_dir: Path) -> list[Path]:
    """genディレクトリ内の生成ファイルを書き換える。

    Args:
        gen_dir (Path): protoc出力先ディレクトリ。

    Returns:
        list[Path]: 内容を変更したファイル。

    Raises:
        FileNotFoundError: genディレクトリが存在しない場合。
    """
    if not gen_dir.is_dir():
        msg = f"genディレクトリが見つかりません。path={gen_dir}"
        raise FileNotFoundError(msg)

    sibling_modules = {path.stem for path in gen_dir.glob("*.py") if path.stem != "__init__"}
    changed: list[Path] = []
    for path in generated_files(gen_dir):
        original = path.read_bytes().decode("utf-8")
        rewritten = rewrite_source(original, sibling_modules)
        if rewritten != original:
            path.write_bytes(rewritten.encode("utf-8"))
            changed.append(path)
    return changed


def main(argv: list[str] | None = None) -> int:
    """コマンドラインから書き換えを実行する。

    Args:
        argv (list[str] | None): コマンドライン引数。

    Returns:
        int: 終了コード。
    """
    parser = argparse.ArgumentParser(description="src/genのimportを相対importへ書き換えます。")
    parser.add_argument("--gen-dir", type=Path, default=DEFAULT_GEN_DIR, help="protoc出力先。省略時はsrc/gen。")
    args = parser.parse_args(argv)

    changed = fix_gen_imports(args.gen_dir)
    for path in changed:
        print(f"[fix_gen_imports] rewritten: {path}")
    print(f"[fix_gen_imports] {len(changed)} file(s) changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
