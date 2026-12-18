# 中レイヤAPIガイド

`YNXClient`は、YAML設定ファイルの値を既定値として使い、コントローラーの主な操作を1つのクライアントのメソッドとして提供するPython APIです。内部では低レイヤの[`RCSClient`](low-level-api.md)の接続を使います。

各メソッドのシグネチャとdocstringは[APIリファレンスの`YNXClient`](../API_INDEX.md#class-ynx_lib-client-ynx_client-YNXClient)、例外は[`YNXError`](../API_INDEX.md#class-ynx_lib-client-ynx_client-YNXError)を参照してください。インストールと設定ファイルのサンプルは[README](../README.md)にあります。

書き込みや制御を行う操作は装置状態を変えます。設備と周辺の安全を確認してから使用してください。

## 公開メソッド一覧

| 機能 | メソッド | 用途・戻り値 |
|---|---|---|
| 接続管理 | `close()` | 共有接続を終了。戻り値なし |
| サーボ | `servo_on()`, `servo_off()` | サーボ電源のON/OFF。`(status, timestamp)` |
| ジョブ | `start_job(job_name, line_no=None)`<br>`wait_job_end(task_no=None, wait_time=None, timeout=None)` | ジョブ開始とジョブ完了待ち。各`(status, timestamp)` |
| Alarm | `read_alarm_error(timeout=None)`<br>`clear_alarm_error(timeout=None)` | アラーム・エラーの取得`(status, timestamp, errors, alarms)`と消去`(status, timestamp)` |
| IO | `read_io_value(addresses, timeout=None)`<br>`read_io_value_stream(addresses, rate=None, timeout=None)`<br>`write_io_value(address_or_writes, value=None, timeout=None)` | IO値の取得`(status, timestamp, values)`・ストリーム監視・書き込み`(status, timestamp, set_num)` |
| スカラー変数 | `read_{b,i,d,r,s}_value(no, timeout=None)`<br>`read_{b,i,d,r,s}_value_stream(no, rate=None, timeout=None)`<br>`write_{b,i,d,r,s}_value(no, value, timeout=None)` | B/I/D/R/S変数の取得`(status, timestamp, value)`・ストリーム監視・書き込み`(status, timestamp)` |
| ロボット位置変数 | `read_p_value(no, timeout=None)`<br>`read_p_value_stream(no, rate=None, timeout=None)`<br>`write_p_value_pulse`, `write_p_value_base`, `write_p_value_robot`, `write_p_value_user`, `write_p_value_tool` | P変数の取得`(status, timestamp, position, info)`・ストリーム監視と、位置型別の書き込み`(status, timestamp)` |
| 増分移動 | `start_increment_move(group_no=None, task_no=None, timeout=None)`<br>`set_increment_move_pulse`, `set_increment_move_angle`, `set_increment_move_base`, `set_increment_move_robot`<br>`stop_increment_move(timeout=None)` | 単一グループの増分移動の開始`(status, timestamp, task_no)`、移動量の設定`(status, timestamp)`、停止`(status, timestamp)` |
| Monitor | `read_pulse`, `read_axes_pos`, `read_cartesian_pos`, `read_feedback_pulse`, `read_feedback_axes_pos`, `read_feedback_cartesian_pos`, `read_feedback_torque`と、それぞれに`_stream`を付けたメソッド | 指令・フィードバック位置とフィードバックトルクの単発取得・ストリーム監視 |

`{b,i,d,r,s}`はそれぞれ独立したメソッド名を表します（例: `read_b_value`、`write_r_value`）。各機能の引数・応答属性・失敗時の動作は以下の各節、メソッドごとのエラーは[エラー](#errors)を参照してください。

<a id="return-values"></a>
## 戻り値とstatus

`close()`を除く全メソッドの戻り値（ストリームでは各要素）はNamedTupleです。先頭は常に次の2属性で、続いて操作固有の属性が並びます。属性名でのアクセスと、上の表の順での分割代入の両方ができます。

| 属性 | 型 | 内容 |
|---|---|---|
| `status` | [`StatusCode`](../API_INDEX.md#class-ynx_lib-client-types-common-StatusCode) | コントローラーが返したstatus。`code`（番号）と`name`（メーカー定義名）を持つ。成功は`code == 1`。未定義の番号は`UNKNOWN_STATUS_<番号>`という名前になる |
| `timestamp` | `int \| None` | コントローラーの応答時刻（コントローラー起動後の経過時間）。応答にない場合は`None` |

```python
status, timestamp, values = client.read_io_value([10010, 10011])
if status.code != 1:
    print("取得失敗:", status.name)
```

戻り値の型は低レイヤの応答型と同じです。型名と全属性は[低レイヤAPIガイド](low-level-api.md#services)の各サービスと[APIリファレンス](../API_INDEX.md)を参照してください。応答メッセージの一部が欠けている場合、数値は`0`、リストは空などの既定値になり、実際のゼロ値と区別できません。成否は必ず`status`で判定してください。

## クライアント共有と終了

```python
from ynx_lib import YNXClient

client = YNXClient("ynx.yaml")  # 利用者が作成した設定ファイルのパス
try:
    response = client.read_feedback_cartesian_pos()
    print(response.status.code, response.timestamp, response.position)
finally:
    client.close()
```

`YNXClient(config_path)`は設定ファイル（`str`または`pathlib.Path`）を読み込んで検証し、固定アドレス`192.168.1.253:50300`へ接続します。接続確立は最大5秒待ちます。設定ファイルを読めない場合、設定が不正な場合、接続に失敗した場合は`YNXError`を送出します。初期化時にサーボON、モード変更、アラーム消去などの装置状態を変える操作は行いません。

- アプリケーションの起動側（mainなど）で`YNXClient`を一度だけ生成し、必要な各処理へ同じインスタンスを渡して共有してください。生成した側が所有者となり、終了時に一度`close()`します。受け取った側は閉じないでください。
- `close()`は複数回呼んでも安全です。`close()`はサーボOFFを行いません。必要なら先に`servo_off()`を呼んでください。
- `YNXClient`自体は`with`文に対応していません。`try`/`finally`で`close()`してください（ストリームは`with`に対応します）。
- `close()`後のメソッド呼び出しの結果や例外の種類は保証されません。
- 同じクライアントの操作は逐次（1つずつ）呼び出してください。特に増分移動とジョブはクライアント内の状態を使います。

## サーボ

`servo_on()`はサーボONを要求する前に、次の順で事前確認します。いずれかを満たさない場合はサーボONを要求せず`YNXError`を送出します。

1. REMOTEモードであること。REMOTEでない場合、`servo.remote_wait_timeout_seconds`が未設定なら直ちにエラー、設定済みなら`servo.remote_poll_interval_seconds`間隔で再確認しながらその秒数まで待ちます。待機中は`logging`（INFO）でREMOTEへの変更を促すメッセージを出力します。時間内にREMOTEにならなければエラーです。
2. アラーム・エラーが発生していないこと。
3. `servo.io_conditions`に設定した各IOアドレスの値が期待値と一致すること。不一致の場合、例外メッセージにアドレス・期待値・実際の値を含めます。未設定または空なら確認しません。

事前確認は、確認後の装置状態の変化を防ぐ安全インターロックではありません。設備と周辺の安全は利用者が確認してください。

- `servo_on()`はサーボON要求を含む各確認のRPCが失敗statusを返した場合も`YNXError`を送出し、取得できた`status`と`timestamp`を例外の属性に保持します。モード取得でコントローラーが未定義のモード値を返した場合は`ValueError`がそのまま送出されます。
- `servo_off()`は事前確認なしでOFFを要求し、失敗statusも戻り値として返します。サーボONの後、OFFは利用者が明示的に呼び出してください。
- サーボON/OFF要求中の通信失敗・timeoutでは、サーボ状態が不明の可能性がある旨のメッセージで`YNXError`を送出します。自動再試行や自動OFFは行いません。
- 両メソッドとも通信timeoutは`rpc_timeout_seconds`です。

設定項目は[サーボ設定](#servo-config)を参照してください。

## ジョブ

```python
status, timestamp = client.start_job("SAMPLE_JOB")
status, timestamp = client.wait_job_end(timeout=60)
```

| 引数 | 型 | 意味と省略時の動作 |
|---|---|---|
| `job_name` | `str` | 開始するジョブ名。形式・長さはクライアントで検査しない |
| `line_no` | `int \| None` | 開始行番号。`None`なら`job.line_no`（未設定なら`0`＝先頭行）。範囲外はコントローラーが`STATUS_LINE_NO_OUTRANGE`を返し、`YNXError`になる |
| `task_no` | `int \| None` | 完了を待つタスク番号。`None`なら`job.task_no`（未設定なら`0`） |
| `wait_time` | `int \| None` | コントローラー側の待ち時間。`-1`（無期限）または`0`〜`32767`。`None`なら`job.wait_time`（未設定なら`-1`） |
| `timeout` | `float \| None` | `wait_job_end`のgRPC通信timeout（秒）。`None`は無期限で、`rpc_timeout_seconds`は使わない |

- 明示した引数はYAML設定より優先します。boolを含む整数以外の値や`wait_time`の範囲外は、送信前に`YNXValidationError`です。
- `start_job`の通信timeoutは`rpc_timeout_seconds`です。
- 同じクライアントで`start_job`が成功した後に`wait_job_end`を呼ぶと、開始成功から最低300ミリ秒経過するまで待ってから完了待ちを要求します（既に経過していれば待ちません）。
- `start_job`はstatusが成功（code `1`）以外なら`YNXError`です。
- `wait_job_end`はcode `1`と`STATUS_JOB_NOT_BUSY`（code `9`）を戻り値として返し、それ以外は`YNXError`です。code `9`は指定したジョブの正常終了を保証しません。
- `wait_time`（コントローラー側の待ち時間）と`timeout`（gRPC通信timeout）は別の値です。
- 低レイヤ`jobs_service`を直接呼ぶ場合、300ミリ秒の待機は行われません。ジョブ開始前の完了待ちやサーボ操作は自動では行いません。

## Alarm

`read_alarm_error()`は`errors: list[ErrorItem]`と`alarms: list[AlarmItem]`を返します。`clear_alarm_error()`はアラーム・エラーを消去し、`(status, timestamp)`を返します。各項目の属性は[低レイヤAPIガイドのAlarm](low-level-api.md#alarms)を参照してください。アラームの設定（`set_alarm`）は中レイヤにはなく、低レイヤ`alarms_service.set_alarm`を使います。

## IO

```python
status, timestamp, values = client.read_io_value(10010)          # valuesは常にlist[int]
status, timestamp, set_num = client.write_io_value(10010, 1)     # 1件
status, timestamp, set_num = client.write_io_value([(10010, 1), (10011, 0)])  # 複数件
```

- `addresses`は`int`または`list[int]`です。単一アドレスでも結果`values`はリストです。取得できる件数は最大256件（ストリームは最大253件）です。
- `values`の並び順と要求アドレスの対応は保証されません。必要なら1アドレスずつ取得してください。
- `write_io_value`は`(address, value)`の2引数形式、または`(address, value)`タプルのリスト形式を受け付けます。`value`は0〜4294967295の整数です。`set_num`は成功した書き込み要求数です。複数件の書き込みの順序・原子性・ロールバックは保証されません。
- 取得・書き込みできるアドレス範囲は[低レイヤAPIガイドのIO](low-level-api.md#io)を参照してください。範囲外は送信前に`YNXValidationError`です。
- `read_io_value_stream`の`rate`（Hz）は、明示値、`io.stream_rate_hz`、20Hzの順に決まります。短いパルスを取りこぼす可能性があります。

<a id="scalar-variables"></a>
## スカラー変数

| 略号 | 変数種別 | 読み取り`value`の型 | 書き込み`value`の制約 |
|---|---|---|---|
| `b` | Byte | `int` | 0〜4294967295 |
| `i` | Integer | `int` | -2147483648〜2147483647 |
| `d` | Double | `int` | -2147483648〜2147483647（D変数の値は整数で、浮動小数点ではありません） |
| `r` | Real | `float` | `int`または`float`（bool不可）。float32で表せない有限値は不可 |
| `s` | String | `str` | UTF-8で48バイト以下 |

- `no`は変数番号で、int32の整数です。int32内の番号の範囲はクライアントでは検査せず、コントローラーの応答（`STATUS_NO_OUTRANGE`（code `3`）など）で確認します。
- ストリームの`rate`（Hz）は、明示値、`variable.stream_rate_hz`、20Hzの順に決まります。
- ロボット動作中に変数を書き換えると、予期しない動作をするおそれがあります。

<a id="p-variable"></a>
## ロボット位置変数（P変数）

`read_p_value(no)`と`read_p_value_stream(no)`は`position`と`info`を返します。

| 属性 | 型 | 内容 |
|---|---|---|
| `position` | `list[int] \| list[float] \| None` | パルスなら`list[int]`、直交なら`[x, y, z, rx, ry, rz]`の`list[float]`。位置が未設定なら`None` |
| `info` | `RobotCartesianInfo \| RobotPulseInfo \| RobotUnselectedInfo` | 位置型（`position_type`）、ツール番号（`tool_no`）、補助フレーム番号（`frame_aux_no`）。直交の場合はさらに`aux`と`pos_config` |

書き込みは位置型ごとのメソッドを使います。`no`と`position`は位置引数、その他はキーワード専用です。

```python
write_p_value_pulse(no, position, *, tool_no=None, frame_aux_no=None, timeout=None)
write_p_value_base(no, position, *, tool_no=None, frame_aux_no=None, use_redundant_axis=None, aux=None, pos_config=None, timeout=None)
# write_p_value_robot / write_p_value_user / write_p_value_tool も write_p_value_base と同じ引数
```

| 引数 | 内容 |
|---|---|
| `no` | 位置変数番号（int32） |
| `position` | PULSEはint32のリスト。それ以外は`[x, y, z, rx, ry, rz]`の6要素（`int`/`float`混在可、bool不可） |
| `tool_no` | ツール番号。必須で、`None`なら`robot.tool_no`を使う |
| `frame_aux_no` | 補助座標フレーム番号。USERでは必須、他は任意。`None`なら`robot.frame_aux_no` |
| `use_redundant_axis` | 冗長軸を使うか。`None`なら`robot.use_redundant_axis` |
| `aux` | 冗長軸の値。冗長軸を使う場合に`int`または`float`で必要。使わない場合は`0.0`が送られ、引数で指定するとエラー |
| `pos_config` | 姿勢の一部を上書きする辞書（例: `{"side": "BACK"}`）。指定しない項目は`robot.pos_config`を使う。キーは`side`、`elbow`、`flip`、`r180`、`t180`、`s180`、`ex1`、`ex2` |
| `timeout` | 通信timeout。`None`なら`rpc_timeout_seconds` |

- PULSEには`use_redundant_axis`、`aux`、`pos_config`は適用されません。直交の書き込みでは姿勢8項目すべてが設定または引数で決まっている必要があります。
- 必要な値が設定にも引数にもない場合、または設定値が不正な場合は送信前に`YNXError`、引数が不正な場合は送信前に`YNXValidationError`です。
- 失敗statusも`(status, timestamp)`として返します。主な失敗statusは`STATUS_POS_TYPE_UNSUPPORTED`、`STATUS_TOOL_NO_OUTRANGE`、`STATUS_FRAME_AUX_NO_OUTRANGE`などです。
- 変数番号の割当・重複管理、サーボ操作、ロボットの移動は行いません。ツール・ユーザーフレーム・姿勢・冗長軸の設定は設備に合わせてください。
- BasePos・StationPos変数は中レイヤにはありません。低レイヤ`variables_service`を使います。

## 増分移動

単一の制御グループの増分移動を、開始（Start）・移動量の設定（Set）・停止（Stop）の3段階で行います。サーボONは自動では行いません。

```python
status, timestamp, task_no = client.start_increment_move()
status, timestamp = client.set_increment_move_base([1.0, 0, 0, 0, 0, 0])
status, timestamp = client.stop_increment_move()
```

- `start_increment_move(group_no=None, task_no=None, timeout=None)`: `group_no`（0〜31、`None`なら`robot.group_no`）のグループで開始します。`task_no`を省略するとコントローラーが決定します。成功時に返された`task_no`をクライアント内に保持します。
- `set_increment_move_pulse` / `_angle` / `_base` / `_robot`: 第1引数`position`に移動量を指定します。PULSEはint32のリスト、ANGLEは`int`/`float`のリスト、BASE・ROBOTは`[x, y, z, rx, ry, rz]`の6要素です。USER座標の簡易メソッドはありません。
- Setのキーワード引数: `task_no`（省略時は保持値）、`group_no`・`tool_no`（省略時は`robot`設定）、`operation_timeout`（省略時は`increment_move_set.operation_timeout`。コントローラーへ渡す値で、通信timeoutとは別）、`frame_aux_no`、`timeout`。BASE・ROBOTはさらに`use_redundant_axis`、`aux`、`pos_config`を受け付け、扱いは[P変数の書き込み](#p-variable)と同じです。
- `stop_increment_move(timeout=None)`: 保持した`task_no`で停止し、成功したら保持値を消去します。
- 保持値がなく`task_no`も指定しない場合、Set・Stopは`YNXError`です。失敗時は保持値を変更しません。Setで`task_no`を明示すれば、このクライアントで開始していないタスクにも送信します。
- 二重開始やグループの不一致はクライアントでは禁止せず、コントローラーの応答で判断します。低レイヤや外部からの操作による状態変化は追跡しません。
- Start・Set・Stopは成功（code `1`）以外のstatusで`YNXError`（`status`、`timestamp`を保持）を送出します。通信失敗時は、移動状態または書き込み結果が不明の可能性がある旨の`YNXError`です。自動再試行は行いません。
- `timeout=None`は`rpc_timeout_seconds`を使います。

<a id="monitor"></a>
## Monitor位置・トルクの監視

Monitorの7種類について単発取得と`_stream`付きのストリーム取得を提供します。すべての引数はキーワード専用で既定値は`None`です。`None`の引数はYAML設定から補われ、明示値が優先します。

| メソッド（各`_stream`あり） | 引数（ストリームはさらに`rate`） | 固有の戻り値属性 |
|---|---|---|
| `read_pulse` | `group_no`, `timeout` | `position: list[int]`（指令パルス） |
| `read_axes_pos` | `group_no`, `timeout` | `position: list[float]`（指令軸角度） |
| `read_cartesian_pos` | `group_no`, `tool_no`, `pos_type`, `frame_aux_no`, `timeout` | `position: list[float]`（`[x, y, z, rx, ry, rz]`）、`info: MonitorCartesianInfo` |
| `read_feedback_pulse` | `group_no`, `timeout` | `position: list[int]`。ストリームのみ`info: MonitorFeedbackPulseStreamInfo`（`tool_no`）も持つ |
| `read_feedback_axes_pos` | `group_no`, `timeout` | `position: list[float]` |
| `read_feedback_cartesian_pos` | `group_no`, `tool_no`, `pos_type`, `frame_aux_no`, `timeout` | `position: list[float]`、`info: MonitorCartesianInfo` |
| `read_feedback_torque` | `group_no`, `unit_type`, `timeout` | `trq: list[float]` |

| 引数 | 省略時に使う設定 | 内容 |
|---|---|---|
| `group_no` | `robot.group_no` | 制御グループ番号（int32） |
| `tool_no` | `robot.tool_no` | ツール番号（int32） |
| `pos_type` | `monitor.pos_type` | 直交位置の座標種別。`PositionType`またはその整数値 |
| `frame_aux_no` | `robot.frame_aux_no` | 補助座標フレーム番号。`pos_type`がUSER・TOOLの場合は必須 |
| `unit_type` | `monitor.unit_type` | トルク単位。`TorqueUnit`またはその整数値。既定値はなく、設定か引数で必須 |
| `rate` | `monitor.stream_rate_hz`（未設定なら20Hz） | ストリームのレート（Hz）。250Hz以下 |
| `timeout` | 単発は`rpc_timeout_seconds`、ストリームは無期限 | 通信timeout（秒） |

- `MonitorCartesianInfo`は`aux`（補助情報）、`pos_config`（姿勢、[`PosConfig`](../API_INDEX.md#class-ynx_lib-client-types-position-PosConfig)）、`tool_no`（応答のツール番号）を持ちます。
- 各操作に関係しない設定は使用・検証しません（例: トルク以外では`monitor.unit_type`がなくても動作します）。
- 失敗statusも受信データとともに返します。
- 必要な値が設定にも引数にもない場合や設定値が不正な場合は送信前に`YNXError`、引数が不正な場合は送信前に`YNXValidationError`です。単発の通信失敗は`YNXError`、ストリームの通信失敗は`YNXTransportError`です。
- 自動再試行、サーボ操作、移動指令は行いません。

```python
# clientは生成済みのYNXClient
with client.read_feedback_cartesian_pos_stream() as stream:
    for sample in stream:
        print(sample.status.code, sample.position)
        break
```

<a id="streams"></a>
## ストリーム

`*_stream`メソッドが返すストリームは次のように動作します。

- `for`文で反復でき、各要素はNamedTupleの応答です。失敗statusの応答もそのまま返るため、要素ごとに`status`を確認してください。
- `cancel()`で途中終了できます。`with`文に対応し、`with`を抜けると自動でキャンセルされます。
- 通信失敗は`YNXTransportError`で反復が終了します。自動再接続はしません。
- `timeout`はストリーム全体の通信期限（gRPC deadline）で、`None`は無期限です。
- ストリームの利用中はクライアントを閉じないでください。ストリームを終了してから`close()`します。

## 低レイヤサービスへのアクセス

次の属性は同じ接続の低レイヤサービスを直接公開します。直接呼び出しでは中レイヤの事前確認、YAML既定値、timeout既定値（`rpc_timeout_seconds`）、ジョブの300ミリ秒待機は適用されず、[低レイヤAPIガイド](low-level-api.md)の動作になります（timeout省略時は無制限、失敗statusは例外にならず応答として返る）。

| 中レイヤ | 低レイヤ | 中レイヤ | 低レイヤ |
|---|---|---|---|
| `alarms_service` | `alarms` | `io_service` | `io` |
| `jobs_service` | `jobs` | `mode_service` | `mode` |
| `monitor_service` | `monitor` | `motion_service` | `motion` |
| `servo_service` | `servo` | `increment_service` | `increment` |
| `target_service` | `target` | `variables_service` | `variables` |
| `system_service` | `system` | | |

```python
response = client.system_service.get_firmware_version(timeout=5)
```

<a id="yaml-config"></a>
## YAML設定

設定ファイルはUTF-8のYAMLマップです。設定ファイルはパッケージに同梱されないため、[READMEの設定YAMLのサンプル](../README.md#config-sample)を基に作成してください。同じキーを重複して記載するとエラーです。以下は使用する全項目です。

設定はすべて`YNXClient`の生成時に読み込まれます。共通・サーボ・ジョブ設定の不足や不正は生成時に`YNXError`になります。`robot`・`monitor`・`increment_move_set`・`io`・`variable`の値はそれを使うメソッドの呼び出し時に検証され、不足や不正はその呼び出しだけが`YNXError`になります（他の機能は利用できます）。各セクションはマップで記載し、マップ以外は生成時エラーです。

<a id="common-config"></a>
### 共通設定

| キー | 型・用途・省略時 |
|---|---|
| `rpc_timeout_seconds` | 必須。有限の正の数値。中レイヤ単発操作の通信timeout（秒） |

<a id="job-config"></a>
### ジョブ設定

| キー | 型・用途・省略時 |
|---|---|
| `job` | 任意マップ |
| `job.line_no` | 任意の整数。`start_job`の開始行番号の既定値。省略時`0` |
| `job.task_no` | 任意の整数。`wait_job_end`のタスク番号の既定値。省略時`0` |
| `job.wait_time` | 任意の整数。`wait_job_end`のコントローラー待ち時間の既定値。`-1`（無期限）または`0`〜`32767`。省略時`-1` |

`job`セクションがない場合も上記の既定値を使います。boolを含む整数以外の値と`job.wait_time`の範囲外は、生成時の設定エラーです。`line_no`と`task_no`の数値範囲はクライアントでは検査せず、コントローラーが判定します。

<a id="servo-config"></a>
### サーボ設定

| キー | 型・用途・省略時 |
|---|---|
| `servo` | 必須マップ |
| `servo.remote_poll_interval_seconds` | 必須。有限の正の数値。REMOTEモードの再確認間隔（秒） |
| `servo.remote_wait_timeout_seconds` | 任意。有限の正の数値。REMOTEになるまで待つ最大秒数。省略時はREMOTEでなければ即時エラー。待つ場合の推奨値は30秒 |
| `servo.io_conditions` | 任意。IOアドレス（整数キー）→期待値のマップ。アドレスは取得可能なIOアドレス（[IOアドレス範囲](low-level-api.md#io)）、値は0〜4294967295の整数。省略・空ならIO確認なし |

<a id="robot-config"></a>
### ロボット共通設定

`robot`はP変数の書き込み、増分移動、Monitorで共通に使う設定です。

| キー | 型・用途・省略時 |
|---|---|
| `robot` | 任意の共通設定マップ |
| `robot.group_no` | 制御グループ番号。Monitorではint32、増分移動の開始では0〜31、増分移動の設定ではuint32 |
| `robot.tool_no` | ツール番号。P変数・Monitorではint32、増分移動の設定ではuint32 |
| `robot.frame_aux_no` | 補助座標フレーム番号。省略・`null`は未設定。P変数・Monitorではint32、増分移動の設定ではuint32 |
| `robot.use_redundant_axis` | 直交位置で冗長軸を使うか。bool |
| `robot.aux` | 冗長軸の値。`int`または`float`（bool不可）。省略・`null`は未設定 |
| `robot.pos_config` | 直交位置の姿勢のマップ。以下の8項目 |
| `robot.pos_config.side` | `UNSPECIFIED`、`FRONT`、`BACK`のいずれか |
| `robot.pos_config.elbow` | `UNSPECIFIED`、`UPPER`、`LOWER`のいずれか |
| `robot.pos_config.flip` | `UNSPECIFIED`、`FLIP`、`NO_FLIP`のいずれか |
| `robot.pos_config.r180`, `t180`, `s180` | 各々`UNSPECIFIED`、`LESS_THAN_180`、`GREATER_THAN_OR_EQUAL_180`のいずれか |
| `robot.pos_config.ex1`, `ex2` | 各々bool |

- 対象メソッドでは、引数を省略または`None`にすると設定値を使い、明示した引数がその呼び出しだけ優先します。`pos_config`は辞書で指定した項目だけを上書きします。
- 直交位置の書き込み・増分移動では姿勢8項目すべてが必要です。冗長軸を使わない場合は`aux=0.0`を送信し、引数での`aux`指定はエラーです。使う場合は設定または引数で`aux`が必要です。PULSEと増分移動のANGLEには姿勢・`aux`を適用しません。
- P変数のUSER、MonitorのUSER・TOOLでは`frame_aux_no`が必須です。
- `pos_config`内の`null`や未知のキー・値は不正です。
- 旧形式の`robot_pos_variable`セクションや`increment_move_set`内の上記キーも読み取りますが、新規には`robot`に一度だけ記載してください。同じキーの値が食い違うと生成時エラーになり、呼び出し時の引数では解消できません。

<a id="increment-move-config"></a>
### 増分移動設定

| キー | 型・用途・省略時 |
|---|---|
| `increment_move_set` | 任意マップ |
| `increment_move_set.operation_timeout` | 増分移動の設定でコントローラーへ渡すint32の値。通信timeoutとは別。値はそのまま渡す。引数`operation_timeout`でも指定でき、どちらもない場合は呼び出し時エラー |

<a id="monitor-config"></a>
### 監視設定

| キー | 型・用途・省略時 |
|---|---|
| `monitor` | 任意マップ |
| `monitor.pos_type` | 直交位置の監視で`pos_type`引数を省略する場合に必須。`UNSPECIFIED`、`PULSE`、`ANGLE`、`BASE`、`ROBOT`、`USER`、`TOOL`のいずれかの名前 |
| `monitor.stream_rate_hz` | Monitorストリームのレート（Hz）。有限の`int`または`float`で、float32で表せる250以下の値。未設定なら20 |
| `monitor.unit_type` | トルク監視で`unit_type`引数を省略する場合に必須。`NM`、`KGF_CM`、`UNSPECIFIED`のいずれかの名前 |

<a id="stream-config"></a>
### IO・変数ストリーム設定

| キー | 型・用途・省略時 |
|---|---|
| `io.stream_rate_hz` | 任意。`read_io_value_stream`のレート（Hz）。250以下の数値。未設定なら20 |
| `variable.stream_rate_hz` | 任意。`read_*_value_stream`のレート（Hz）。有限の`int`または`float`で、float32で表せる250以下の値。未設定なら20 |

呼び出し時の`rate`引数が設定より優先します。

## timeout

| 操作 | `timeout=None`のとき | 備考 |
|---|---|---|
| 単発操作（サーボ、`start_job`、Alarm、IO、変数、P変数、増分移動、Monitorの単発） | `rpc_timeout_seconds` | 明示値はその呼び出しだけに適用。サーボと`start_job`は引数なしで常に`rpc_timeout_seconds` |
| `wait_job_end` | 無期限 | `rpc_timeout_seconds`は使わない |
| ストリーム（IO・変数・P変数・Monitor） | 無期限 | ストリーム全体の通信期限 |

`wait_time`（ジョブ）と`operation_timeout`（増分移動）はコントローラーに渡す値で、gRPC通信timeoutとは別です。

<a id="errors"></a>
## エラー

| 例外 | 送出される場面 |
|---|---|
| [`YNXError`](../API_INDEX.md#class-ynx_lib-client-ynx_client-YNXError) | 設定ファイルの読み込み失敗・設定不足・設定不正、接続失敗、単発操作の通信失敗・timeout、下表で例外とする失敗status、サーボONの事前確認不成立、増分移動のタスク番号なし |
| [`YNXValidationError`](../API_INDEX.md#class-ynx_lib-client-exceptions-YNXValidationError) | 明示した引数の型・範囲の不正（送信前に検出） |
| [`YNXTransportError`](../API_INDEX.md#class-ynx_lib-client-exceptions-YNXTransportError) | ストリームの通信失敗 |
| `ValueError` | `servo_on()`のモード取得でコントローラーが未定義のモード値を返した場合 |

`YNXError`は`status`（`StatusCode | None`）と`timestamp`（`int | None`）属性を持ち、失敗statusによる例外では受信した値を保持します。通信失敗など応答がない場合は`None`です。通信失敗による`YNXError`は、原因の`YNXTransportError`を`__cause__`に持ちます。`YNXError`は`YNXClientError`のサブクラスではないため、両方を捕捉する場合は個別に指定してください。

コントローラーが失敗statusを返したときの動作はメソッドによって異なります。

| メソッド | 失敗statusのとき |
|---|---|
| `servo_off`、Alarm、IO、スカラー変数、P変数（取得・書き込み）、Monitor、各ストリームの要素 | 例外にせず戻り値として返す |
| `servo_on` | `YNXError` |
| `start_job` | code `1`以外は`YNXError` |
| `wait_job_end` | code `1`と`9`以外は`YNXError` |
| `start_increment_move`、`set_increment_move_*`、`stop_increment_move` | code `1`以外は`YNXError` |

ライブラリは失敗時に自動再試行を行わず、応答を取得できなかった場合に応答値を作り出すこともありません。

[README](../README.md) · [低レイヤAPIガイド](low-level-api.md) · [APIリファレンス](../API_INDEX.md)
