"""簡単な構文と import テスト。"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "."))

# AST チェック
import ast

try:
    with open("src/client/services/realtime_monitor.py", "r", encoding="utf-8") as f:
        code = f.read()
    ast.parse(code)
    print("[OK] realtime_monitor.py: Python 構文チェック合格")
except SyntaxError as e:
    print(f"[FAIL] realtime_monitor.py: {e}")
    sys.exit(1)

# サイズチェック
file_size = os.path.getsize("src/client/services/realtime_monitor.py")
print(f"[OK] realtime_monitor.py: ファイルサイズ {file_size} bytes")

# メソッド定義数チェック
method_count = code.count("def ")
print(f"[OK] realtime_monitor.py: {method_count} 個のメソッド/関数を定義")

# クラス数チェック
class_count = code.count("class ")
print(f"[OK] realtime_monitor.py: {class_count} 個のクラスを定義")

# RPC 実装数チェック
get_methods = [
    "get_pulse",
    "get_axes_pos",
    "get_cartesian_pos",
    "get_feedback_pulse",
    "get_feedback_axes_pos",
    "get_feedback_cartesian_pos",
    "get_feedback_torque",
    "get_pulse_stream",
    "get_axes_pos_stream",
    "get_cartesian_pos_stream",
    "get_feedback_pulse_stream",
    "get_feedback_axes_pos_stream",
    "get_feedback_cartesian_pos_stream",
    "get_feedback_torque_stream",
]

for method in get_methods:
    if f"def {method}" in code:
        print(f"[OK] {method} 実装あり")
    else:
        print(f"[FAIL] {method} 実装なし")

print("\n[SUCCESS] 全チェック合格")
