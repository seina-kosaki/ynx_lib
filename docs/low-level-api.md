# 低レイヤAPIガイド

`RCSClient`は実装済みサービスを同じgRPCチャネル上に公開します。入力・応答・検証・エラーの詳細は各サービス契約を参照してください。実装範囲の判断にはこの一覧を使用し、契約中の将来目標と区別してください。

## 接続と読み取り例

`ynx_lib`パッケージとコントローラーへの接続が利用できる環境で実行します。

```python
from ynx_lib import RCSClient

with RCSClient() as client:
    response = client.system.get_firmware_version(timeout=5)
    print(response.status.code, response.status.name)
    if response.status.code == 1:
        print(response.string_version_firmware)
```

引数なしで固定の`192.168.1.253:50300`に非暗号化接続し、接続確立を最大5秒待ちます。失敗時はチャネルを閉じて`YNXTransportError`を送出します。明示的な`close()`または`with`終了でチャネルを閉じます。この接続待ち時間と各RPCの`timeout`は別です。詳細は[共通契約](contracts/ynx-lib-api.md#今回のrcsclient統合)。

## サービスと実装済みメソッド

各名前は`client.<属性>.<メソッド>`で呼び出します。

| 属性 | メソッド | 詳細契約 |
|---|---|---|
| `alarms` | `get_alarm_error`, `clear_alarm_error`, `set_alarm` | [Alarm](contracts/ynx-alarm-api.md) |
| `io` | `get_io_status`, `get_io_status_stream`, `set_io_status` | [IO](contracts/ynx-io-api.md) |
| `jobs` | `start_job`, `wait_for_job_end` | [Job](contracts/ynx-job-api.md) |
| `mode` | `get_mode`, `get_security_mode` | [Mode](contracts/ynx-mode-api.md) |
| `monitor` | `get_pulse`, `get_axes_pos`, `get_cartesian_pos`, `get_feedback_pulse`, `get_feedback_axes_pos`, `get_feedback_cartesian_pos`, `get_feedback_torque`, `get_pulse_stream`, `get_axes_pos_stream`, `get_cartesian_pos_stream`, `get_feedback_pulse_stream`, `get_feedback_axes_pos_stream`, `get_feedback_cartesian_pos_stream`, `get_feedback_torque_stream` | [Monitor](contracts/ynx-monitor-api.md) |
| `motion` | `start_motion`, `stop_motion`, `abort_motion` | [Motion](contracts/ynx-motion-control-api.md) |
| `servo` | `power_on_servos`, `power_off_servos` | [Servo](contracts/ynx-servo-power-control-api.md) |
| `increment` | `start_increment_move`, `stop_increment_move`, `set_increment_move` | [IncrementMove](contracts/ynx-increment-move-api.md) |
| `target` | `send_joint_motion_target`, `send_linear_motion_target`, `clear_target`, `receive_target` | [Target](contracts/ynx-target-control-api.md) |
| `variables` | `get_byte_variable`, `get_byte_variable_stream`, `set_byte_variable`, `get_integer_variable`, `get_integer_variable_stream`, `set_integer_variable`, `get_double_variable`, `get_double_variable_stream`, `set_double_variable`, `get_real_variable`, `get_real_variable_stream`, `set_real_variable`, `get_string_variable`, `get_string_variable_stream`, `set_string_variable`, `get_robot_pos_variable`, `get_robot_pos_variable_stream`, `set_robot_pos_variable`, `get_base_pos_variable`, `get_base_pos_variable_stream`, `set_base_pos_variable`, `get_station_pos_variable`, `get_station_pos_variable_stream`, `set_station_pos_variable` | [Variable](contracts/ynx-variable-api.md) |
| `system` | `get_firmware_version`, `get_configuration`, `get_group_properties`, `get_calendar` | [System](contracts/ynx-system-api.md) |

単発応答とストリームの各応答はRPC固有の`NamedTuple`で、`status`と`timestamp`を持ちます。低レイヤは原則として失敗statusも応答として返します。Modeの定義外受信値などの例外は個別契約に従います。入力不正や通信失敗はそれぞれ`ynx_lib.client.exceptions`の`YNXValidationError`、`YNXTransportError`です。共通形状と型は[応答仕様](low-level-response-interface-spec.md)を参照してください。

ストリームの反復・`cancel()`・`with`と通信エラーの詳細は、該当サービス契約に従います。状態変更操作の前には設備と周辺の安全を確認してください。

[README](../README.md) · [中レイヤ](mid-level-api.md)
