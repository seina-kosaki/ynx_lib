import subprocess
import sys
from pathlib import Path


def test_low_level_import_and_root_exports_without_yaml():
    root = Path(__file__).resolve().parents[2]
    script = r"""
import builtins
import importlib.util
import sys
from pathlib import Path
original_import = builtins.__import__
def no_yaml(name, *args, **kwargs):
    if name == "yaml" or name.startswith("yaml."):
        raise ModuleNotFoundError("yaml", name="yaml")
    return original_import(name, *args, **kwargs)
builtins.__import__ = no_yaml
from src.client.rcs_client import RCSClient
assert RCSClient
source = Path.cwd() / "src"
spec = importlib.util.spec_from_file_location(
    "ynx_lib", source / "__init__.py", submodule_search_locations=[str(source)]
)
module = importlib.util.module_from_spec(spec)
sys.modules["ynx_lib"] = module
spec.loader.exec_module(module)
from ynx_lib import YNXClient, YNXError
assert YNXClient and YNXError
try:
    YNXClient("not-used.yaml")
except YNXError as exc:
    assert "PyYAML" in str(exc)
else:
    raise AssertionError("PyYAMLの不足を通知しなかった")
"""
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=root, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
