# 低レイヤAPIガイド

`RCSClient`は、YNXコントローラーのgRPCサービスを1本の接続上でサービスごとの属性として公開するPython APIです。コントローラーのRPCをほぼそのまま呼び出し、結果をPythonの型に変換して返します。YAML設定や事前確認を使う簡易APIは[中レイヤAPIガイド](mid-level-api.md)を参照してください。

各クラス・メソッドのシグネチャとdocstringは[APIリファレンス](../API_INDEX.md)にあります。`RCSClient`は[`RCSClient`](../API_INDEX.md#class-ynx_lib-client-rcs_client-RCSClient)を参照してください。

状態を変える操作（サーボ、ジョブ、IO・変数の書き込み、モーション、ターゲット、増分移動、アラーム設定）の前には、設備と周辺の安全を確認してください。

## 接続と読み取り例

```python
from ynx_lib import RCSClient

with RCSClient() as client:
    response = client.system.get_firmware_version(timeout=5)
    print(response.status.code, response.status.name)
    if response.status.code == 1:
        print(response.string_version_firmware)
```

- `RCSClient()`は引数を取らず、固定アドレス`192.168.1.253:50300`へ非暗号化gRPCで接続し、接続確立を最大5秒待ちます。この5秒は各RPCの`timeout`とは別です。
- 接続に失敗した場合やタイムアウトした場合は、チャネルを閉じて`YNXTransportError`（`api_name="RCSClient"`）を送出します。
- `close()`または`with`文の終了でチャネルを閉じます。全サービスは同じチャネルを共有します。

<a id="common"></a>
## 共通の規約

### 引数とtimeout

- 各メソッドの`timeout: float | None = None`はgRPC通信timeout（秒）です。`int`と`float`を受け付け、省略・`None`は無制限です。boolや文字列は送信前に`YNXValidationError`です。
- `timeout`は、コントローラーへ渡す待ち時間（ジョブの`wait_time`、ターゲット・増分移動の`operation_timeout`）とは別の値です。
- 引数の型と範囲は送信前に検査し、不適合は`YNXValidationError`です。値の暗黙変換・丸め・切り詰め・補正は行いません。整数引数にboolは使えません。メーカー資料に範囲がない値はクライアントでは検査せず、コントローラーが失敗statusで返します。
- 必須引数を省略した場合はPython標準の`TypeError`です。

### 応答とstatus

- 単発RPCはRPC固有のNamedTupleを1つ返し、ストリームは各応答としてNamedTupleを返します。先頭は常に`status: StatusCode`と`timestamp: int | None`で、その後にRPC固有の属性が並びます。属性名でのアクセスと、その順での分割代入ができます。
- [`StatusCode`](../API_INDEX.md#class-ynx_lib-client-types-common-StatusCode)は`code`（番号）と`name`（RPCごとのメーカー定義名）を持ちます。成功は`code == 1`（`STATUS_SUCCESS`）です。未定義の番号は`UNKNOWN_STATUS_<番号>`という名前になります。
- `timestamp`はコントローラー起動後の経過時間で、I/Oサイクルごとに増加します。応答にない場合は`None`です。
- コントローラーが失敗statusを返しても例外にはならず、受信したデータとともに応答として返ります。必ず`status`で成否を判定してください。例外はModeの未定義値です（[mode](#mode)）。
- 応答メッセージの一部が欠けている場合、数値は`0`/`0.0`、文字列は空、リストは空、boolは`False`、enumは`UNSPECIFIED`などの既定値になり、実際のゼロ値と区別できません。
- enum値はパッケージの`IntEnum`に変換します。位置の姿勢（`PosConfig`）やSystemInfoのenumで未知の値を受信した場合は`int`のまま返します。

<a id="exceptions"></a>
### 例外

例外クラスは[`ynx_lib.client.exceptions`](../API_INDEX.md#module-ynx_lib-client-exceptions)にあり、ルート`ynx_lib`からもimportできます。

| 例外 | 送出される場面 | 主な属性 |
|---|---|---|
| [`YNXClientError`](../API_INDEX.md#class-ynx_lib-client-exceptions-YNXClientError) | 低レイヤ例外の共通基底クラス | — |
| [`YNXTransportError`](../API_INDEX.md#class-ynx_lib-client-exceptions-YNXTransportError) | 接続失敗、gRPC通信失敗、通信timeout | `api_name`（例: `RealtimeMonitorService.GetPulse`）、`grpc_status_name`、`grpc_status_code`、`details` |
| [`YNXValidationError`](../API_INDEX.md#class-ynx_lib-client-exceptions-YNXValidationError) | 引数の型・範囲・組み合わせの不正（送信前に検出）。`ValueError`のサブクラスでもある | — |
| `ValueError` | Modeで未定義のモード値を受信した場合 | — |

例外メッセージは日本語です。ライブラリは自動再試行・自動再接続を行いません。

<a id="streams"></a>
### ストリーム

`*_stream`メソッドはストリームオブジェクト（IOは`IOStatusStream`、Monitorは`RealtimeMonitorStream`、Variableは`VariableStream`）を返します。

```python
from ynx_lib import RCSClient

with RCSClient() as client:
    with client.monitor.get_pulse_stream(group_no=0, rate=50.0) as stream:
        for response in stream:
            if response.status.code != 1:
                print("失敗:", response.status.name)
            print(response.position)
            break
```

- `for`文で反復します。失敗statusの応答もそのまま返るため、要素ごとに`status`を確認してください。
- `cancel()`で途中終了できます。`with`文を抜けると自動でキャンセルされます。自分で`cancel()`した後、またはサーバーが正常に終了した後は反復が終了します。
- 通信失敗は`YNXTransportError`で反復が終了します。再接続はしません。
- `timeout`はストリーム全体の通信期限（gRPC deadline）で、`None`は無期限です。
- `rate`（Hz）は必須で既定値はありません。boolを除く`int`または`float`で250以下です。MonitorとVariableではさらに有限値かつfloat32で表せる値に限ります（0以下はクライアントでは拒否せずコントローラーへ渡します）。実際の応答周期はコントローラーの制御周期によって変動します。

<a id="services"></a>
## サービス一覧

各メソッドは`client.<属性>.<メソッド>(...)`で呼び出します。

| 属性 | サービスクラス | メソッド |
|---|---|---|
| [`alarms`](#alarms) | [`AlarmControlAPI`](../API_INDEX.md#class-ynx_lib-client-services-alarm_control-AlarmControlAPI) | `get_alarm_error`, `clear_alarm_error`, `set_alarm` |
| [`io`](#io) | [`IOServiceAPI`](../API_INDEX.md#class-ynx_lib-client-services-io-IOServiceAPI) | `get_io_status`, `get_io_status_stream`, `set_io_status` |
| [`jobs`](#jobs) | [`JobControlAPI`](../API_INDEX.md#class-ynx_lib-client-services-job_control-JobControlAPI) | `start_job`, `wait_for_job_end` |
| [`mode`](#mode) | [`ModeGetAPI`](../API_INDEX.md#class-ynx_lib-client-services-mode_get-ModeGetAPI) | `get_mode`, `get_security_mode` |
| [`monitor`](#monitor) | [`RealtimeMonitorAPI`](../API_INDEX.md#class-ynx_lib-client-services-realtime_monitor-RealtimeMonitorAPI) | `get_pulse`, `get_axes_pos`, `get_cartesian_pos`, `get_feedback_pulse`, `get_feedback_axes_pos`, `get_feedback_cartesian_pos`, `get_feedback_torque`と、それぞれに`_stream`を付けたメソッド |
| [`motion`](#motion) | [`MotionControlAPI`](../API_INDEX.md#class-ynx_lib-client-services-motion_control-MotionControlAPI) | `start_motion`, `stop_motion`, `abort_motion` |
| [`servo`](#servo) | [`ServoPowerControlAPI`](../API_INDEX.md#class-ynx_lib-client-services-servo_power_control-ServoPowerControlAPI) | `power_on_servos`, `power_off_servos` |
| [`increment`](#increment) | [`IncrementMoveAPI`](../API_INDEX.md#class-ynx_lib-client-services-increment_move-IncrementMoveAPI) | `start_increment_move`, `set_increment_move`, `stop_increment_move` |
| [`target`](#target) | [`TargetControlAPI`](../API_INDEX.md#class-ynx_lib-client-services-target_control-TargetControlAPI) | `send_joint_motion_target`, `send_linear_motion_target`, `clear_target`, `receive_target` |
| [`variables`](#variables) | [`VariableAPI`](../API_INDEX.md#class-ynx_lib-client-services-variable-VariableAPI) | Byte・Integer・Double・Real・String・RobotPos・BasePos・StationPos変数ごとの`get_*_variable`, `get_*_variable_stream`, `set_*_variable` |
| [`system`](#system) | [`SystemInfoAPI`](../API_INDEX.md#class-ynx_lib-client-services-system_info-SystemInfoAPI) | `get_firmware_version`, `get_configuration`, `get_group_properties`, `get_calendar` |

応答型や入力型（`IOWrite`、`IncrementMoveGroup`、`JointSpeedAttr`など）は、各サービスのモジュール`ynx_lib.client.services.<モジュール名>`からimportします。位置型（`PulsePos`、`AxesPos`、`CartesianPos`、`PosConfig`、`PositionType`など）と`TorqueUnit`はルート`ynx_lib`からimportできます。

次のRPCは提供していません: EventServiceの全RPC、FileAccessの全RPC、IncrementMoveBufferServiceの全RPC、TargetControlの`SendMultipleMotionTargets`、Variableの`GetVariableByName`・`SetVariableByName`、SystemInfoの`GetGroupId`・`GetGroupPropertiesEx`。

<a id="alarms"></a>
## alarms（アラーム・エラー）

| メソッド | 引数 | 固有の応答属性 |
|---|---|---|
| `get_alarm_error(timeout=None)` | — | `errors: list[ErrorItem]`, `alarms: list[AlarmItem]` |
| `clear_alarm_error(timeout=None)` | — | なし |
| `set_alarm(alarm_code, alarm_message, sub_code, timeout=None)` | `alarm_code`: 8000〜8999、`alarm_message`: 最大32バイトの文字列、`sub_code`: 0〜255（いずれも必須） | なし |

[`ErrorItem`](../API_INDEX.md#class-ynx_lib-client-services-alarm_control-ErrorItem)と[`AlarmItem`](../API_INDEX.md#class-ynx_lib-client-services-alarm_control-AlarmItem)の属性は次のとおりです。本文はコントローラーから受信した値を変更せずに保持します。

| 属性 | 型 | ErrorItem | AlarmItem |
|---|---|---|---|
| `code` | `int` | ○ | ○ |
| `message` | `str` | ○ | ○ |
| `control_group` | `int` | ○ | ○ |
| `sub_code` | `int` | ○ | ○ |
| `sub_code_type` | `str`（種別のenum名） | ○ | ○ |
| `sub_code_text` | `str` | ○ | ○ |
| `optional_text` | `str` | — | ○ |
| `date` | `str`（受信した文字列） | ○ | ○ |

<a id="io"></a>
## io（IO）

| メソッド | 引数 | 固有の応答属性 |
|---|---|---|
| `get_io_status(addresses, timeout=None)` | `addresses: list[int]`（最大256件） | `values: list[int]` |
| `get_io_status_stream(addresses, rate, timeout=None)` | `addresses: list[int]`（最大253件）、`rate` | 各応答の`values: list[int]` |
| `set_io_status(writes, timeout=None)` | `writes: list[IOWrite]` | `set_num: int`（成功した書き込み要求数） |

- `values`にはアドレスが含まれず、要求アドレスとの対応順は保証されません。ストリームは短いパルスを取りこぼす可能性があります。
- [`IOWrite(address, value)`](../API_INDEX.md#class-ynx_lib-client-services-io-IOWrite)は`ynx_lib.client.services.io`からimportします。`value`は0〜4294967295の整数です。生成時に検査され、不正なら`YNXValidationError`です。
- 空の`addresses`・`writes`はクライアントでは拒否せずコントローラーへ渡します。複数書き込みの部分適用・原子性・ロールバックは保証されません。
- 失敗status: `STATUS_UNKNOWN_ERROR`（2）、`STATUS_ADDRESSES_ARRAY_SIZE_OVER`（3）。

IOアドレスの範囲（両端を含む）は次のとおりです。範囲外は送信前に`YNXValidationError`です。

| アドレス | 内容 | 書き込み |
|---|---|---|
| 10〜5127 | 汎用入力 | 不可 |
| 10010〜15127 | 汎用出力 | 可 |
| 20010〜25127 | 外部入力 | 不可 |
| 27010〜29567 | ネットワーク入力 | 可 |
| 30010〜35127 | 外部出力 | 不可 |
| 37010〜39567 | ネットワーク出力 | 不可 |
| 40010〜41607 | 専用入力 | 不可 |
| 50010〜53007 | 専用出力 | 不可 |
| 60010〜60647 | インターフェースパネル | 可 |
| 70010〜79997 | 補助リレー | 不可 |
| 80010〜80647 | 制御入力 | 不可 |
| 82010〜82207 | 疑似入力 | 不可 |
| 1000000〜1000999 | レジスタ | 1000000〜1000559のみ可 |

<a id="jobs"></a>
## jobs（ジョブ）

| メソッド | 引数 | 固有の応答属性 |
|---|---|---|
| `start_job(job_name, line_no=0, timeout=None)` | `job_name: str`（ジョブ名）、`line_no: int`（開始行番号、`0`は先頭） | なし |
| `wait_for_job_end(task_no, wait_time=-1, timeout=None)` | `task_no: int`（必須）、`wait_time: int`（コントローラー側の待ち時間。`-1`は無期限、または`0`〜`32767`） | なし |

- `job_name`の形式、`line_no`と`task_no`の範囲はクライアントでは検査しません。範囲外はコントローラーが`STATUS_LINE_NO_OUTRANGE`・`STATUS_TASK_NO_OUTRANGE`を返します。
- `start_job`のstatus: 0 `STATUS_UNSPECIFIED`、1 `STATUS_SUCCESS`、2 `STATUS_UNKNOWN_ERROR`、3 `STATUS_ROBOT_MOVING`、4 `STATUS_HOLD_STATUS`、5 `STATUS_ALARM_OCCUR`、6 `STATUS_SERVO_OFF_STATUS`、7 `STATUS_HOME_POS_UNSETUP`、8 `STATUS_ABSO_OVER`、9 `STATUS_JOB_NOT_FOUND`、10 `STATUS_AXIS_LIMIT_FUNC_DISABLE`、11 `STATUS_ROBOT_MOTION_AREA_LIMIT_DISABLE`、12 `STATUS_TOOL_ANGLE_MONITOR_FUNC_DISABLE`、13 `STATUS_TOOL_CHANGE_MONITOR_FUNC_DISABLE`、14 `STATUS_COAST_DISTANCE_UNSETUP`、15 `STATUS_FSU_FLASH_RESET`、16 `STATUS_PFL_BUSY`、17 `STATUS_LINE_NO_OUTRANGE`。
- `wait_for_job_end`のstatus: 0 `STATUS_UNSPECIFIED`、1 `STATUS_SUCCESS`、2 `STATUS_UNKNOWN_ERROR`、3 `STATUS_HOLD_STATUS`、4 `STATUS_ALARM_OCCUR`、5 `STATUS_SERVO_OFF_STATUS`、6 `STATUS_TIMEOUT`、7 `STATUS_WAIT_TIME_OUTRANGE`、8 `STATUS_TASK_NO_OUTRANGE`、9 `STATUS_JOB_NOT_BUSY`、10 `STATUS_NUMBER_OF_JOB_WAIT_REQUESTS_OVER`、11 `STATUS_SUSPEND`。
- 開始と完了待ちをまとめた処理や、開始から完了待ちまでの待機は行いません（中レイヤの`start_job`/`wait_job_end`は開始成功から最低300ミリ秒待ちます）。

<a id="mode"></a>
## mode（モード）

| メソッド | 固有の応答属性 |
|---|---|
| `get_mode(timeout=None)` | `mode: ModeType`（`UNSPECIFIED`=0、`TEACH`=1、`PLAY`=2）、`remote: int`（リモート。`0`=OFF、`1`=ON。受信値をそのまま返す） |
| `get_security_mode(timeout=None)` | `security_mode: SecurityModeType`（`UNSPECIFIED`=0、`OPERATION`=1、`EDIT`=2、`MANAGEMENT`=3、`SAFETY`=4、`ONETIME_MANAGEMENT`=5） |

`ModeType`と`SecurityModeType`は`ynx_lib.client.services.mode_get`からimportします。`mode`または`security_mode`に未定義の値を受信した場合は、statusの成否にかかわらずフィールド名と受信値を示す`ValueError`を送出します。

<a id="monitor"></a>
## monitor（位置・トルクの監視）

| メソッド | 引数 | 固有の応答属性 |
|---|---|---|
| `get_pulse` / `get_feedback_pulse` | `group_no, timeout=None` | `position: list[int]`（指令／フィードバックのパルス） |
| `get_axes_pos` / `get_feedback_axes_pos` | `group_no, timeout=None` | `position: list[float]`（指令／フィードバックの軸角度） |
| `get_cartesian_pos` / `get_feedback_cartesian_pos` | `group_no, tool_no, pos_type, frame_aux_no=None, timeout=None` | `position: list[float]`（`[x, y, z, rx, ry, rz]`）、`info: MonitorCartesianInfo` |
| `get_feedback_torque` | `group_no, unit_type, timeout=None` | `trq: list[float]` |

ストリーム版は同名に`_stream`を付け、必須の`rate`を受け取ります。引数順は、パルス・軸が`group_no, rate, timeout=None`、直交が`group_no, tool_no, pos_type, rate, frame_aux_no=None, timeout=None`、トルクが`group_no, unit_type, rate, timeout=None`です。応答属性は単発と同じで、`get_feedback_pulse_stream`の各応答だけはさらに`info: MonitorFeedbackPulseStreamInfo`（`tool_no`）を持ちます。

- `group_no`・`tool_no`は整数で、範囲はクライアントでは検査しません。
- `pos_type`は[`PositionType`](../API_INDEX.md#class-ynx_lib-client-types-position-PositionType)（`UNSPECIFIED`、`PULSE`、`ANGLE`、`BASE`、`ROBOT`、`USER`、`TOOL`）またはその整数値です。未定義の値は`YNXValidationError`です。`USER`・`TOOL`では`frame_aux_no`が必須で、省略すると送信前に`YNXValidationError`です。TOOLに対応するかはコントローラーの応答で判断してください。
- `unit_type`は[`TorqueUnit`](../API_INDEX.md#class-ynx_lib-client-types-position-TorqueUnit)（`UNSPECIFIED`、`NM`、`KGF_CM`）またはその整数値です。未定義の値は`YNXValidationError`です。
- [`MonitorCartesianInfo`](../API_INDEX.md#class-ynx_lib-client-services-realtime_monitor-MonitorCartesianInfo)は`aux`（補助情報）、`pos_config`（姿勢、[`PosConfig`](../API_INDEX.md#class-ynx_lib-client-types-position-PosConfig)）、`tool_no`（応答のツール番号）を持ちます。
- パルス・軸角度の`position`は受信した順序・要素数のまま返し、軸の解釈は行いません。

<a id="motion"></a>
## motion（動作開始・停止）

| メソッド | 動作 |
|---|---|
| `start_motion(timeout=None)` | キューにあるターゲットを取り出して動作を開始します。キューが空になって停止した後も、新しいターゲットを送ると再び動作します |
| `stop_motion(timeout=None)` | ターゲットの実行を中断して動作を停止します |
| `abort_motion(timeout=None)` | 動作を停止し、サーボ電源をOFFにします。ターゲットキューは消去しません |

いずれも固有の応答属性はありません。ロボットを動かすには、[target](#target)でターゲットを送信する必要があります。

<a id="servo"></a>
## servo（サーボ電源）

`power_on_servos(timeout=None)`と`power_off_servos(timeout=None)`はサーボ電源をON/OFFします。固有の応答属性はありません。事前確認は行わず、サーボON条件を満たさない場合はコントローラーの失敗statusを返します。REMOTE・アラーム・IO条件を確認してからONにする場合は中レイヤの`servo_on()`を使います。

<a id="increment"></a>
## increment（増分移動）

| メソッド | 引数 | 固有の応答属性 |
|---|---|---|
| `start_increment_move(control_group_bit=1, task_no=None, timeout=None)` | `control_group_bit`: 対象グループのビット指定（bit 0がグループ0）。`task_no`: `None`ならコントローラーが決定 | `task_no: int`（失敗statusでも受信値を保持） |
| `set_increment_move(task_no, operation_timeout, requests, timeout=None)` | `task_no`: Startで得たタスク番号。`operation_timeout`: コントローラーへそのまま渡すint32（必須）。`requests: list[IncrementMoveGroup]` | なし |
| `stop_increment_move(task_no, timeout=None)` | `task_no`: Startで得たタスク番号 | なし |

[`IncrementMoveGroup(group_no, tool_no, position_type, position_data, frame_aux_no=None)`](../API_INDEX.md#class-ynx_lib-client-services-increment_move-IncrementMoveGroup)は`ynx_lib.client.services.increment_move`からimportします。

| `position_type` | `position_data` |
|---|---|
| `PULSE` | `PulsePos`（int32のリスト） |
| `ANGLE` | `AxesPos` |
| `BASE`、`ROBOT`、`USER` | `CartesianPos`（`pos`は`[x, y, z, rx, ry, rz]`、`aux`、`pos_config`）。`USER`では`frame_aux_no`が必須 |

- `UNSPECIFIED`と`TOOL`、および位置型とデータ型の不一致は送信前に`YNXValidationError`です。
- `group_no`・`tool_no`・`frame_aux_no`・`control_group_bit`はuint32、`task_no`・`operation_timeout`はint32の範囲です。
- 1回の`set_increment_move`で複数グループを送れます。空のリストや重複した`group_no`はクライアントでは拒否しません。
- 同期指定（sync）には対応していません。

<a id="target"></a>
## target（ターゲット送信）

ターゲットの送信はキューへの追加で、それだけでは動作を開始しません（[motion](#motion)の`start_motion`で開始）。実行中のターゲットを消去すると動作は直ちに停止します。

| メソッド | 必須引数 | 固有の応答属性 |
|---|---|---|
| `send_joint_motion_target(group_no, target, speed, *, ...)` | `group_no: int`、`target: PulsePos \| AxesPos \| CartesianPos`、`speed: JointSpeedAttr` | `target_id: int` |
| `send_linear_motion_target(group_no, target, speed, *, ...)` | 同上、ただし`speed: LinearSpeedAttr` | `target_id: int` |
| `clear_target(control_group_bit, *, timeout=None)` | `control_group_bit: int`（uint32） | なし |
| `receive_target(group_no, target_id, operation_timeout, *, timeout=None)` | `group_no`（uint32）、`target_id`（int32）、`operation_timeout`（int32、そのまま送信） | `received_target_status: StatusCode`（ターゲットの状態。未定義値は`UNKNOWN_RECEIVED_TARGET_STATUS_<番号>`） |

送信2メソッドのキーワード専用引数（省略・`None`なら送信しない）:

| 引数 | 内容 |
|---|---|
| `position_type` | `CartesianPos`では`BASE`、`ROBOT`、`USER`のいずれかが必須。`PulsePos`・`AxesPos`では省略可（指定する場合は`PULSE`・`ANGLE`と一致させる） |
| `task_no`, `tool_no` | タスク番号（省略時はコントローラーが割り当て）、ツール番号（コントローラー既定は0） |
| `acc`, `dec` | 加速度・減速度の比率（%）。20〜100。コントローラー既定は100 |
| `blending` | `BlendingAttr(control, value)`。`control`は`BlendingControl`（`UNSPECIFIED`、`DEFAULT`、`PL`、`FPL`、`PD`）または整数 |
| `relative` | `True`で相対位置。省略時は絶対位置 |
| `parent_group_no` | 同期の親グループ番号 |
| `frame_aux_no` | 補助座標フレーム番号。`USER`では必須 |
| `operation_timeout` | コントローラーへ渡すtimeout（ミリ秒）。`0`〜`268435455`または負のint32 |
| `timeout` | gRPC通信timeout |

- `JointSpeedAttr(vj)`は関節速度（%）、`LinearSpeedAttr(v=None, vr=None)`は直線速度（mm/秒）または回転速度（度/秒）のどちらか一方だけを指定します（両方・どちらもなしは`YNXValidationError`）。これらと`BlendingAttr`、`BlendingControl`は`ynx_lib.client.services.target_control`からimportします。
- 位置・aux・速度などの実数値は`int`と`float`を受け付けます（bool不可）。
- `target_id`は応答に結果がない場合`0`になり、実際のID `0`と区別できません。`receive_target`の`status`（RPCの結果）と`received_target_status`（ターゲットの状態）は別の値です。

<a id="variables"></a>
## variables（変数）

ロボット動作中に変数を書き換えると、予期しない動作をするおそれがあります。

変数の種別ごとに取得・ストリーム・書き込みの3メソッドがあります。

| 種別 | 取得 | ストリーム | 書き込み |
|---|---|---|---|
| Byte | `get_byte_variable` | `get_byte_variable_stream` | `set_byte_variable` |
| Integer | `get_integer_variable` | `get_integer_variable_stream` | `set_integer_variable` |
| Double | `get_double_variable` | `get_double_variable_stream` | `set_double_variable` |
| Real | `get_real_variable` | `get_real_variable_stream` | `set_real_variable` |
| String | `get_string_variable` | `get_string_variable_stream` | `set_string_variable` |
| RobotPos | `get_robot_pos_variable` | `get_robot_pos_variable_stream` | `set_robot_pos_variable` |
| BasePos | `get_base_pos_variable` | `get_base_pos_variable_stream` | `set_base_pos_variable` |
| StationPos | `get_station_pos_variable` | `get_station_pos_variable_stream` | `set_station_pos_variable` |

- 取得は`get_*(no, timeout=None)`、ストリームは`get_*_stream(no, rate, timeout=None)`、スカラーの書き込みは`set_*(no, value, timeout=None)`です。`no`は変数番号（int32）です。
- スカラーの取得結果は`value`属性です。種別ごとの`value`の型と書き込み時の制約は[中レイヤAPIガイドのスカラー変数](mid-level-api.md#scalar-variables)と同じです。書き込みの応答に固有の属性はありません。

位置変数の書き込み:

```python
set_robot_pos_variable(no, position_type, position, tool_no, *, frame_aux_no=None, timeout=None)
set_base_pos_variable(no, position_type, position, *, timeout=None)
set_station_pos_variable(no, position, *, timeout=None)
```

| メソッド | `position_type`と`position` |
|---|---|
| `set_robot_pos_variable` | `PULSE`は`PulsePos`、`BASE`・`ROBOT`・`USER`・`TOOL`は`CartesianPos`。`USER`では`frame_aux_no`が必須 |
| `set_base_pos_variable` | `PULSE`は`PulsePos`、`BASE`は`CartesianPos` |
| `set_station_pos_variable` | `PulsePos`のみ |

`position_type`は`PositionType`で指定します（整数は不可）。位置型と値が一致しない場合や未対応の位置型は`YNXValidationError`です。

位置変数の取得・ストリームの応答は`position`と`info`を持ちます。

| 種別 | `position` | `info`の型 |
|---|---|---|
| RobotPos | パルスは`list[int]`、直交は`[x, y, z, rx, ry, rz]`の`list[float]`、未設定は`None` | `RobotCartesianInfo`（`position_type`、`tool_no`、`frame_aux_no`、`aux`、`pos_config`）、`RobotPulseInfo`（`position_type`、`tool_no`、`frame_aux_no`）、`RobotUnselectedInfo`（`position_type=None`、`tool_no`、`frame_aux_no`） |
| BasePos | 同上 | `BaseCartesianInfo`（`position_type`、`aux`、`pos_config`）、`BasePulseInfo`（`position_type`）、`BaseUnselectedInfo`（`position_type=None`） |
| StationPos | `list[int]`または`None` | `StationPulseInfo`（`position_type`）、`StationUnselectedInfo`（`position_type=None`） |

`info`の型は受信した位置の種類によって変わります。位置が設定されていない場合、`position`と`info.position_type`は`None`です。各`info`型は`ynx_lib.client.services.variable`にあります。

主なstatus: 3 `STATUS_NO_OUTRANGE`（全RPC）、4 `STATUS_NOT_INITIALIZED`（位置の取得・ストリーム）、4 `STATUS_STRING_LENGTH_OVER`（String書き込み）、4 `STATUS_POS_TYPE_UNKNOWN`・5 `STATUS_POS_TYPE_UNSUPPORTED`（位置書き込み）、6 `STATUS_TOOL_NO_OUTRANGE`・7 `STATUS_FRAME_AUX_NO_MISSING`・8 `STATUS_FRAME_AUX_NO_OUTRANGE`（RobotPos書き込み）。

<a id="system"></a>
## system（システム情報）

| メソッド | 固有の応答属性 |
|---|---|
| `get_firmware_version(timeout=None)` | `string_version_firmware: str`、`controller_type: ControllerType \| int`（`UNSPECIFIED`、`YNX1000`）、`version: VersionFirmware`（`major_version`、`minor_version`、`user_version`、`user_code`） |
| `get_configuration(timeout=None)` | `group_bit: int`（有効グループのビット列、LSBがグループ0）、`group_num`、`robot_num`、`base_num`、`station_num`（各有効数） |
| `get_group_properties(group_no, timeout=None)` | `properties: GroupProperties` |
| `get_calendar(timeout=None)` | `year`、`month`、`day`、`hour`、`minute`、`second`、`millisecond`（各`int`。受信値をそのまま返す） |

- `group_no`はint32の整数です。範囲外のグループはコントローラーが`STATUS_GROUP_NO_OUTRANGE`（3）を返します。
- [`GroupProperties`](../API_INDEX.md#class-ynx_lib-client-services-system_info-GroupProperties)は`group_name`、`group_type`（`ROBOT`、`BASE`、`STATION`など）、`robot_no`・`base_no`・`station_no`（いずれか1つだけが値を持ち、他は`None`）、`axis_num`、`axis_bit`、`axis_types`、`max_linear_speed`（mm/秒）、`max_rotational_speed`（度/秒）、`max_joint_speeds`、`max_axis_limits`、`min_axis_limits`を持ちます。配列は受信した要素・順序のまま返します。

[README](../README.md) · [中レイヤAPIガイド](mid-level-api.md) · [APIリファレンス](../API_INDEX.md)
