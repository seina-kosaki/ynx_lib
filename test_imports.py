#!/usr/bin/env python3
"""Simple import test for Monitor API."""
import sys
sys.path.insert(0, '.')

try:
    from src.client.services.realtime_monitor import RealtimeMonitorAPI
    from src.client.types.position import PositionType, TorqueUnit, PulsePos, AxesPos, CartesianPos
    from src.client.types.common import StatusCode, Timestamp
    
    print("✓ All imports successful")
    print(f"✓ PositionType.BASE = {PositionType.BASE}")
    print(f"✓ TorqueUnit.NM = {TorqueUnit.NM}")
    
    # Test instantiation
    pulse = PulsePos(pos=[1, 2, 3, 4, 5, 6])
    print(f"✓ PulsePos created: {pulse}")
    
    axes = AxesPos(pos=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    print(f"✓ AxesPos created: {axes}")
    
    print("\n✓ All basic tests passed!")
    
except Exception as e:
    print(f"✗ Error: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
