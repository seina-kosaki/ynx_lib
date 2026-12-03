"""簡単な import テスト。"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# 基本的なインポートテスト
try:
    from src.client.services.realtime_monitor import RealtimeMonitorAPI
    from src.client.types.position import PositionType, TorqueUnit
    print("✓ Import successful")
    print(f"✓ RealtimeMonitorAPI: {RealtimeMonitorAPI}")
    print(f"✓ PositionType: {PositionType}")
    print(f"✓ TorqueUnit: {TorqueUnit}")
except Exception as e:
    print(f"✗ Import failed: {e}")
    import traceback
    traceback.print_exc()
