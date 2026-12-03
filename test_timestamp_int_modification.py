#!/usr/bin/env python3
"""
テスト: Timestamp型廃止、timestamp をint|None に修正したことを確認するスクリプト
"""

import ast
import sys
from pathlib import Path


def test_common_py_no_timestamp_class():
    """common.py に Timestamp クラスがないことを確認"""
    common_py = Path("src/client/types/common.py")
    with open(common_py) as f:
        content = f.read()
    
    # Timestamp クラス定義が無いことを確認
    if "class Timestamp" in content:
        print("❌ FAILED: Timestamp クラスがまだ存在します")
        return False
    
    # 代わりに timestamp: int | None があることを確認
    if "timestamp: int | None" not in content:
        print("❌ FAILED: APIResponse.timestamp が int | None になっていません")
        return False
    
    print("✅ PASSED: common.py から Timestamp クラスが削除され、timestamp が int | None に変更されました")
    return True


def test_alarm_control_imports():
    """alarm_control.py が Timestamp をインポートしていないことを確認"""
    alarm_control_py = Path("src/client/services/alarm_control.py")
    with open(alarm_control_py) as f:
        content = f.read()
    
    # Timestamp インポートが無いことを確認
    if "from ..types.common import" in content:
        # import 行を抽出
        for line in content.split("\n"):
            if "from ..types.common import" in line:
                if "Timestamp" in line:
                    print("❌ FAILED: alarm_control.py が Timestamp をインポートしています")
                    return False
    
    # StatusCode のみをインポートしていることを確認
    if "StatusCode" not in content:
        print("❌ FAILED: alarm_control.py が StatusCode をインポートしていません")
        return False
    
    print("✅ PASSED: alarm_control.py は Timestamp をインポートせず、StatusCode のみをインポートしています")
    return True


def test_alarm_timestamp_function():
    """_alarm_timestamp 関数が int | None を返すことを確認"""
    alarm_control_py = Path("src/client/services/alarm_control.py")
    with open(alarm_control_py) as f:
        content = f.read()
    
    # 関数シグネチャを確認
    if "def _alarm_timestamp(response: Any) -> int | None:" not in content:
        print("❌ FAILED: _alarm_timestamp 関数の戻り値が int | None になっていません")
        return False
    
    # Timestamp(time=...) というコンストラクタ呼び出しがないことを確認
    if "Timestamp(time=" in content:
        print("❌ FAILED: _alarm_timestamp 関数が Timestamp をコンストラクトしています")
        return False
    
    # response.timestamp.time を直接返していることを確認
    if "return response.timestamp.time" not in content:
        print("❌ FAILED: _alarm_timestamp 関数が response.timestamp.time を直接返していません")
        return False
    
    print("✅ PASSED: _alarm_timestamp 関数が int | None を返すように修正されています")
    return True


def test_alarm_control_check_script():
    """alarm_control_check.py が timestamp を int | None として扱うことを確認"""
    check_script = Path("src/test_service/alarm_control_check.py")
    with open(check_script) as f:
        content = f.read()
    
    # timestamp.time というアクセスがないことを確認
    if "timestamp.time" in content:
        print("❌ FAILED: alarm_control_check.py が timestamp.time というアクセスをしています")
        return False
    
    # timestamp を int | None として直接使っていることを確認（if timestamp is not None, timestamp else など）
    if "timestamp if timestamp else" not in content and "if timestamp is not None" not in content:
        print("❌ FAILED: alarm_control_check.py が timestamp を int | None として扱っていません")
        return False
    
    print("✅ PASSED: alarm_control_check.py が timestamp を int | None として正しく扱っています")
    return True


def test_response_classes():
    """レスポンスクラスが正しく定義されていることを確認"""
    alarm_control_py = Path("src/client/services/alarm_control.py")
    with open(alarm_control_py) as f:
        content = f.read()
    
    # GetAlarmErrorResponse, ClearAlarmErrorResponse, SetAlarmResponse が __iter__ を持つことを確認
    for class_name in ["GetAlarmErrorResponse", "ClearAlarmErrorResponse", "SetAlarmResponse"]:
        if f"class {class_name}" not in content:
            print(f"❌ FAILED: {class_name} が定義されていません")
            return False
        
        # クラス内に __iter__ メソッドがあることを確認
        # 簡易的に文字列検索で確認
        class_start = content.find(f"class {class_name}")
        if class_start == -1:
            print(f"❌ FAILED: {class_name} が見つかりません")
            return False
        
        # 次のクラス定義までの範囲で __iter__ を探す
        next_class_start = content.find("\nclass ", class_start + 1)
        if next_class_start == -1:
            next_class_start = len(content)
        
        class_content = content[class_start:next_class_start]
        if "def __iter__" not in class_content:
            print(f"❌ FAILED: {class_name} に __iter__ メソッドがありません")
            return False
    
    print("✅ PASSED: すべてのレスポンスクラスが __iter__ メソッドを持っています")
    return True


def test_documentation():
    """ドキュメントが Timestamp 型をもはや公開型として記載していないことを確認"""
    doc_file = Path("docs/low-level-response-interface-spec.md")
    with open(doc_file) as f:
        content = f.read()
    
    # 「対象型」セクションで Timestamp が無いことを確認
    target_range_start = content.find("## 対象範囲")
    target_range_end = content.find("## API戻り値仕様")
    
    if target_range_start != -1 and target_range_end != -1:
        target_section = content[target_range_start:target_range_end]
        if "- `Timestamp`" in target_section:
            print("❌ FAILED: ドキュメントの対象範囲セクションで Timestamp がまだ記載されています")
            return False
    
    # timestamp が int | None であることが記載されていることを確認
    if "timestamp: int | None" not in content:
        print("❌ FAILED: ドキュメントで timestamp が int | None であると記載されていません")
        return False
    
    # 受け入れ条件に「Timestamp 型が完全に削除されている」が記載されていることを確認
    if "Timestamp` 型が完全に削除されている" not in content:
        print("❌ FAILED: ドキュメントの受け入れ条件に Timestamp 型削除の条件がありません")
        return False
    
    print("✅ PASSED: ドキュメントが Timestamp 型廃止と timestamp: int | None を正しく記載しています")
    return True


def main():
    """すべてのテストを実行"""
    print("=" * 70)
    print("Timestamp型廃止、timestamp をint|None に修正したことを確認するテスト")
    print("=" * 70)
    
    tests = [
        ("common.py 修正確認", test_common_py_no_timestamp_class),
        ("alarm_control.py インポート確認", test_alarm_control_imports),
        ("_alarm_timestamp 関数確認", test_alarm_timestamp_function),
        ("alarm_control_check.py 修正確認", test_alarm_control_check_script),
        ("レスポンスクラス確認", test_response_classes),
        ("ドキュメント確認", test_documentation),
    ]
    
    results = []
    for test_name, test_func in tests:
        print(f"\n{test_name}:")
        try:
            result = test_func()
            results.append(result)
        except Exception as e:
            print(f"❌ ERROR: {e}")
            results.append(False)
    
    print("\n" + "=" * 70)
    if all(results):
        print("✅ すべてのテストが合格しました")
        return 0
    else:
        passed = sum(results)
        total = len(results)
        print(f"❌ {passed}/{total} のテストが失敗しました")
        return 1


if __name__ == "__main__":
    sys.exit(main())
