"""複数ライブラリのwheelビルド設定を管理する。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class BuildMode(str, Enum):
    """wheelのビルド方式を表す。

    Attributes:
        PURE (str): Pythonソースをそのまま収録する方式。
        BINARY (str): PythonソースをCythonで拡張モジュール化する方式。
    """

    PURE = "pure"
    BINARY = "binary"


@dataclass(frozen=True)
class ModuleSpec:
    """配布対象のPythonモジュールを定義する。

    Args:
        module_name (str): パッケージ配下のモジュール名。
        source_file (str): source_rootから見たPythonファイルパス。
        compile_to_extension (bool): binaryビルドで拡張モジュール化するか。
    """

    module_name: str
    source_file: str
    compile_to_extension: bool = True


@dataclass(frozen=True)
class BuildProfile:
    """wheelビルド対象の設定を保持する。

    Args:
        lib_name (str): wheelの配布名。
        version (str): wheelのバージョン。
        source_root (Path): 元コードのルートディレクトリ。
        dist_root (Path): 配布用コードのルートディレクトリ。
        package_name (str): 対象ライブラリのパッケージ名。
        module_specs (list[ModuleSpec]): 配布対象モジュール。
        package_dirs (list[Path]): __init__.pyを配置するディレクトリ。
        copy_data_files (list[str]): source_rootからコピーする追加ファイル。
        package_data (dict[str, list[str]]): setupへ渡すpackage_data。
        install_requires (list[str]): インストール時に必要な依存ライブラリ。
        wheel_dist_dir (Path): wheelの出力先ルートディレクトリ。
        make_py_typed (bool): py.typedを作成するか。
        default_build_mode (BuildMode): デフォルトのビルド方式。
        python_requires (str | None): 対応するPythonバージョン。
        platform_dependent (bool): pureモードでもOS依存wheelとして扱うか。
        pure_python_tag (str): pureモードのPythonタグ。
        pure_abi_tag (str): pureモードのABIタグ。
        classifiers (list[str]): wheelメタデータのclassifier。
        stub_packages (list[str]): ビルド時にstubgenで.pyiを生成するsource_root直下のパッケージ。
            指定時は公開部分の.pyiにIncompleteが残っているとビルドを失敗させる。
        api_index_title (str | None): 指定時、生成した.pyiからwheel_dist_dir/API_INDEX.mdを生成する際のタイトル。
    """

    lib_name: str
    version: str
    source_root: Path
    dist_root: Path
    package_name: str
    module_specs: list[ModuleSpec]
    package_dirs: list[Path]
    copy_data_files: list[str] = field(default_factory=list)
    package_data: dict[str, list[str]] = field(default_factory=dict)
    install_requires: list[str] = field(default_factory=list)
    wheel_dist_dir: Path = Path("dist")
    make_py_typed: bool = False
    default_build_mode: BuildMode = BuildMode.BINARY
    python_requires: str | None = None
    platform_dependent: bool = False
    pure_python_tag: str = "py3"
    pure_abi_tag: str = "none"
    description: str = ""
    readme_path: Path | None = None
    extras_require: dict[str, list[str]] = field(default_factory=dict)
    entry_points: dict[str, list[str]] = field(default_factory=dict)
    classifiers: list[str] = field(default_factory=list)
    stub_packages: list[str] = field(default_factory=list)
    api_index_title: str | None = None

    def get_wheel_dist_dir(self, build_mode: BuildMode) -> Path:
        """ビルド方式ごとのwheel出力先を取得する。

        Args:
            build_mode (BuildMode): wheelのビルド方式。

        Returns:
            Path: wheelの出力先。
        """
        return self.wheel_dist_dir / build_mode.value


BUILD_PROFILES: dict[str, BuildProfile] = {
    "ynx-lib": BuildProfile(
        lib_name="ynx_lib",
        version="0.1.0",
        source_root=Path("src"),
        dist_root=Path("ynx_lib"),
        package_name="ynx_lib",
        module_specs=[
            # client/配下（__init__.pyを除く）はCython化する。
            *[
                ModuleSpec(
                    module_name=".".join(path.with_suffix("").parts[1:]),
                    source_file=path.relative_to("src").as_posix(),
                )
                for path in sorted(Path("src/client").rglob("*.py"))
                if path.name != "__init__.py"
            ],
            # メーカー提供のprotobuf・gRPC stubは.pyのまま同梱する。
            *[
                ModuleSpec(
                    module_name=".".join(path.with_suffix("").parts[1:]),
                    source_file=path.relative_to("src").as_posix(),
                    compile_to_extension=False,
                )
                for path in sorted(Path("src/gen").glob("*_pb2*.py"))
            ],
        ],
        package_dirs=[
            Path("ynx_lib"),
            Path("ynx_lib/client"),
            Path("ynx_lib/client/services"),
            Path("ynx_lib/client/types"),
            Path("ynx_lib/gen"),
        ],
        package_data={
            "ynx_lib": ["py.typed"],
            "ynx_lib.client": ["*.pyi"],
            "ynx_lib.client.services": ["*.pyi"],
            "ynx_lib.client.types": ["*.pyi"],
        },
        install_requires=["grpcio", "protobuf", "PyYAML"],
        wheel_dist_dir=Path("dist/ynx-lib"),
        make_py_typed=True,
        default_build_mode=BuildMode.BINARY,
        python_requires=">=3.10,<3.13",
        classifiers=["License :: Other/Proprietary License"],
        stub_packages=["client"],
        api_index_title="ynx_lib API Reference",
    ),
}
