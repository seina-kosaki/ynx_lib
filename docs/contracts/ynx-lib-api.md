# ynx_lib Python API契約

## 提供側

提供側はYNXコントローラーへ固定アドレス `192.168.1.253:50300` で非暗号化gRPC接続を行い、
メーカーのgRPCサービスをPython用の公開型へ変換する。

## 利用側

利用側はPython 3.10〜3.12でインストールされた `ynx_lib` を次の形式で利用する。

```python
from ynx_lib import RCSClient

client = RCSClient()
```

利用側は接続ホストとポートを指定しない。

## 今回のYNXClient中レイヤ

提供側は、既存の低レイヤを利用しやすくするPythonライブラリAPIを提供する。
利用側はYAMLファイルを指定し、初期化とサーボON/OFFを次の形で行う。

`YNXClient`の増分移動Start・Set・Stop簡易APIは単一制御グループを対象とする。タスク番号の保持と明示指定、4位置タイプ、専用YAML設定、RPC引数、エラーと受け入れ条件は[IncrementMove API契約](./ynx-increment-move-api.md#ynxclient増分移動set簡易api)に従う。

```python
from ynx_lib import YNXClient

client = YNXClient(r"configs\ynx.yaml")
try:
    status, timestamp = client.servo_on()
    status, timestamp = client.servo_off()
finally:
    client.close()
```

アプリケーション起動時に`YNXClient`を一度初期化し、必要な複数階層・機能へ同じインスタンスを渡して共有する。
生成元（通常はアプリケーションのmainまたは起動管理側）が所有者となり、アプリケーション終了時に一度`close()`する。
受け取った利用側の各階層はインスタンスを閉じず、個別の`with`ブロックで囲まない。`with`対応は追加しない。

初期化時に設定を検証し、既存の`RCSClient`による接続を管理する。
初期化時にサーボON、モード変更、アラーム消去などの装置状態を変更する操作は行わない。
`close()`は複数回呼び出せ、サーボOFFは行わない。終了後の操作に`YNXClient`独自の`_ensure_open`チェックを設けず、低レイヤの挙動と既存の中レイヤエラー変換を変更しない。終了後の呼び出しの成功や特定の例外型は保証しない。

### 低レイヤサービス

各属性は既存の対応サービスを直接公開する。直接呼び出しは中レイヤの事前確認を通らず、引数・戻り値・エラーは各低レイヤ契約に従う。
`client.low_level`は提供しない。

| 中レイヤ属性 | 対応する低レイヤ属性 |
|---|---|
| `alarms_service` | `alarms` |
| `io_service` | `io` |
| `jobs_service` | `jobs` |
| `mode_service` | `mode` |
| `monitor_service` | `monitor` |
| `motion_service` | `motion` |
| `servo_service` | `servo` |
| `increment_service` | `increment` |
| `target_service` | `target` |
| `variables_service` | `variables` |
| `system_service` | `system` |

### YAML設定

利用側が指定するYAMLの例を示す。通信timeoutと再確認間隔は必須であり、例の値はそれぞれ5秒、1秒とする。

```yaml
rpc_timeout_seconds: 5
servo:
  remote_poll_interval_seconds: 1
  io_conditions:
    80053: 1
  # remote_wait_timeout_seconds: 30
robot:
  group_no: 0
  tool_no: 0
  # USER / TOOL座標で必要な場合に設定する
  # frame_aux_no: 0
  use_redundant_axis: false
  # use_redundant_axisがtrueの場合に設定する
  # aux: 0.0
  pos_config:
    side: FRONT
    elbow: UPPER
    flip: NO_FLIP
    r180: LESS_THAN_180
    t180: LESS_THAN_180
    s180: LESS_THAN_180
    ex1: false
    ex2: false
job:
  # 各項目は対応するYNXClient引数を省略またはNoneにした場合に使用する値
  line_no: 0
  task_no: 0
  wait_time: -1
monitor:
  pos_type: BASE
  stream_rate_hz: 20
  unit_type: NM
io:
  stream_rate_hz: 20
variable:
  stream_rate_hz: 20
increment_move_set:
  operation_timeout: 1000
```

`rpc_timeout_seconds`は中レイヤRPCの通信timeout、`remote_poll_interval_seconds`はREMOTEモードの再確認間隔であり、いずれも正の秒数とする。`wait_job_end`の既定`timeout=None`は無期限とし、この設定値を適用しない。
`job`は任意の設定マップである。`job.line_no`、`job.task_no`、`job.wait_time`はそれぞれ`start_job`の開始行番号、`wait_job_end`のタスク番号とコントローラー待ち時間の既定値として使う。各項目を省略した場合、および`job`セクション自体がない従来のYAMLでは、既定値をそれぞれ`0`、`0`、`-1`とする。`job`がマップ以外の場合、またはこれらの値がboolを含む整数以外の場合は、初期化時に設定エラーとして拒否する。`job.wait_time`は低レイヤJobControl契約の許容値（`-1`または`0～32767`）に限り、範囲外も初期化時の設定エラーとして拒否する。`line_no`と`task_no`には整数型を検証するが、低レイヤ契約を超える数値範囲の検証は追加しない。
`remote_wait_timeout_seconds`は任意の正の秒数で、省略するとREMOTEでない場合に即時エラーとする。待機時間を指定する場合の推奨値は30秒である。
`io_conditions`はIOアドレスを数値キー、期待する整数値を値とするマップである。アドレスと値は既存の[IO API契約](./ynx-io-api.md)に従って検証する。
省略または空のマップの場合はIO確認を行わない。
上記の共通・サーボ・ジョブ設定の不足や不正は初期化時に通知する。監視・ロボット設定は以下に従う。

`robot`は任意の共通設定セクションであり、`group_no`、`tool_no`、`frame_aux_no`、`use_redundant_axis`、`aux`、`pos_config`を該当する位置変数・増分移動・監視APIで共有する。`increment_move_set`には増分移動固有の`operation_timeout`のみを置く。`monitor`の設定は[Monitor中レイヤ契約](#monitor位置トルクの取得監視)に従う。

監視設定・`robot`設定は任意とする。設定値を呼び出し時に上書きでき、必須値が設定にも引数にもない場合は該当API呼び出し時に`YNXError`とする。設定キー間の矛盾は初期化時にエラーとし、呼び出し時引数による上書きでは解消しない。設定値の型・範囲は該当API呼び出し時に検証する。`frame_aux_no`と`aux`のYAML値が`null`の場合は未設定として扱い、それ以外の設定値および`pos_config`内の`null`は不正とする。

既存設定との互換性のため、`robot_pos_variable`と`increment_move_set`内にあった共通キーは`robot`のフォールバックとして読み取る。共通キーが新旧双方にあり値が異なる場合、または旧セクション同士で同じキーの値が異なる場合は初期化時にエラーとする。`aux`に限り等しいintとfloatは同値とし、boolは数値とみなさない。他のキーは従来の型と値の一致を要する。`pos_config`は項目単位でマージし、同じ項目の値が異なる場合はエラーとする。新規設定では共通値を`robot`に一度だけ記載する。

### サーボON/OFF

`servo_on()`は、REMOTEモード、アラーム・エラーがないこと、および指定されたすべてのIO条件を確認してからサーボONを要求する。
各IOアドレスは1件ずつ取得し、1件の整数値が返ることと期待値との一致を確認する。アドレスと応答値の並び順には依存しない。
条件が満たされない場合はONを要求しない。IO不一致時はアドレス、期待値、実際の値を通知する。

REMOTEでないと判明してから待機時間を計測し、`logging`でREMOTEへの変更を促しながら指定間隔で再確認する。
再確認のRPC所要時間も待機時間に含め、残り時間よりRPCのtimeoutが長い場合は残り時間に合わせる。
指定時間内にREMOTEにならない場合はエラーとする。

ON後はサーボ状態を維持する。`servo_off()`は利用者が明示的に呼び出し、追加の事前確認を行わずOFFを要求する。
各操作は主操作の`status`、`timestamp`をこの順にNamedTupleで返す。サーボ操作に固有の追加戻り値はない。`servo_off`は失敗statusも返す。

中レイヤのエラーは`YNXError`とし、取得できた場合は`.status`と`.timestamp`から元の応答を確認できるようにする。
`servo_on`で使用したRPCが失敗statusを返した場合は処理を中止し例外とする。
既存のMode APIが未定義のモード値を受けて`ValueError`を送出した場合は、その例外をそのまま通知する。
サーボON/OFF要求中の通信断やtimeoutでは装置状態が不明の可能性を通知し、自動再試行や自動OFFは行わない。

事前確認は、確認後の装置状態の変化を防ぐ安全インターロックではない。利用者は操作前に設備と周辺の安全を確認する。

### 受け入れ条件

- 実機へ接続しないモック自動テストで、設定検証、11サービスの公開、接続終了と戻り値を確認する。
- `close()`を繰り返し呼べること、サーボOFFを行わないこと、および終了後の操作を`YNXClient`独自のチェックで拒否せず、低レイヤの挙動と既存の中レイヤエラー変換を変更しないことを確認する。
- REMOTE待機の省略・成立・時間切れ、アラーム・エラー、複数IOの一致・不一致・省略、RPC失敗と通信失敗を確認し、条件不成立時にサーボONを要求しない。
- サーボOFFは明示的に呼び出したときだけ要求し、自動OFFや自動再試行がないことを確認する。
- `servo_off`の失敗statusもNamedTupleで返し、通信失敗は例外とすることを確認する。実機操作は自動テストに含めない。
- 内部責務を別ファイルのクラスへ分割した後も、既存の直下メソッドと`*_service`属性、公開動作を維持し、機能namespaceを追加しないことを確認する。

### ジョブ開始・完了待ち

`YNXClient`は既存の低レイヤJobControl APIを利用する中レイヤメソッドを提供する。独立したHTTP/APIサーバーやフロントエンドは設けず、公開面はPython APIとする。
AI開発: No。フロントエンド: No。独立したバックエンド/APIサーバー: No。公開API: Yes（PythonライブラリAPI、Python）。

| 中レイヤメソッド | 低レイヤRPC | 公開シグネチャ |
|---|---|---|
| `start_job` | `JobStart` | `start_job(job_name: str, line_no: int \| None = None)` |
| `wait_job_end` | `WaitForJobEnd` | `wait_job_end(task_no: int \| None = None, wait_time: int \| None = None, timeout: float \| None = None)` |

両メソッドは通常応答時に該当RPCの`status`、`timestamp`をこの順にNamedTupleで返す。`start_job`の成功statusはcode `1`。`wait_job_end`はcode `1`と`STATUS_JOB_NOT_BUSY`（code `9`）を通常応答として返す。code `9`は指定ジョブの正常終了を必ずしも保証しない。
`start_job`の`line_no`、`wait_job_end`の`task_no`と`wait_time`は、引数を省略するか`None`を渡した場合に対応するYAML設定を使い、設定も省略されていればそれぞれ`0`、`0`、`-1`を使う。非`None`の明示値はYAML設定に優先する。`line_no`と`task_no`は整数で指定し、低レイヤJobControl契約を超える数値範囲の検証は追加しない。`wait_time`は整数で、`-1`または`0～32767`とする。boolを含む非整数や許容範囲外の明示値は低レイヤ検証規約に従い`YNXValidationError`とする。低レイヤJobControlの`task_no`は引き続き必須である。型・範囲の詳細は[低レイヤJobControl API契約](./ynx-job-api.md)を参照する。
`job_name`の入力検証は[低レイヤJobControl API契約](./ynx-job-api.md)に従う。

`start_job`のRPC通信timeoutには初期化時に読み込んだYAMLの`rpc_timeout_seconds`を使用する。成功応答を得た後、同じ`YNXClient`を逐次利用して`wait_job_end`を呼ぶ場合、直近の開始成功応答からwait RPCの開始まで少なくとも300ミリ秒を空ける。既に経過した時間を差し引いた残りだけを待ち、300ミリ秒以上経過していれば追加待機しない。成功していない開始呼び出しに対してはこの待機を行わない。

`wait_job_end`の`timeout`はgRPC通信timeoutであり、既定値`None`は無期限を意味する。呼び出し時に値を指定でき、YAMLの`rpc_timeout_seconds`はこのメソッドの既定timeoutには適用しない。コントローラー側の`wait_time`は低レイヤ[JobControl API契約](./ynx-job-api.md#waitforjobend)の制約に従い、gRPC通信timeoutとは別に扱う。

低レイヤ`jobs_service`を直接呼び出す場合は、300ミリ秒の制御を適用しない。ジョブ開始前の自動完了待ち、サーボON/OFFその他の装置状態操作も行わない。

RPCが成功条件以外のstatusを返した場合と通信失敗の場合は既存の中レイヤエラー規約に従い例外とする。応答statusにより例外となる場合は、取得した`status`と`timestamp`を例外から確認できるよう保持する。通信失敗など応答を取得できない場合は、応答由来の値を捏造しない。クローズ済みクライアントでの呼び出しは上記の終了後操作の扱いに従う。

受け入れ条件:

- 非実機モックで両メソッドのRPC引数、正常応答、失敗status・通信失敗時の例外と、取得済み`status`・`timestamp`の保持を確認する。
- `start_job`がYAMLの`rpc_timeout_seconds`をRPC timeoutに使うことを確認する。
- 成功した開始後の待機が最低300ミリ秒であること、既経過時間を差し引いて残りだけ待つこと、300ミリ秒以上経過後は追加待機しないこと、開始失敗時や開始前には待機しないことを確認する。
- `wait_job_end`の既定`timeout=None`が無期限であること、呼び出し時に指定した通信timeoutと`wait_time`がそれぞれ低レイヤRPCへ渡ること、および`wait_time`が低レイヤ契約に従うことを確認する。
- `line_no`、`task_no`、`wait_time`を省略または`None`にした場合に対応するYAML設定値が使われ、各設定または`job`設定がない従来YAMLでは`0`、`0`、`-1`が使われること、明示値がYAML値に優先することを確認する。設定値は初期化時に検証し、boolを含む非整数、または`wait_time`の許容範囲外を設定エラーとして拒否する。明示値の不正は低レイヤRPCへ送らず入力エラーにする。`line_no`と`task_no`に低レイヤ契約を超える数値範囲検証を追加せず、低レイヤJobControlの`task_no`が引き続き必須であることも維持する。
- waitのcode `1`およびcode `9`が通常応答として返り、code `9`をジョブ正常終了の保証として扱わないことを確認する。
- `start_job`、必要な残時間の待機、wait RPCの順序、低レイヤ`jobs_service`直接呼び出しが待機制御の対象外であること、サーボ操作等を自動実行しないことを確認する。
- クローズ後のジョブ呼び出しを`YNXClient`独自のチェックで拒否せず、低レイヤの挙動と既存の中レイヤエラー変換を変更しないことを確認する。
- 戻り値を分割代入し、既存の型補完規約どおり`status`と`timestamp`の型および属性が補完されることを確認する。
- 利用者による実機手動確認を対象とし、実機通信は自動テストに含めない。

### Alarm・IO・変数

提供側は同じ接続の低レイヤを用い、利用側へフラットなPython APIを提供する。フロントエンド: No、独立バックエンド/APIサーバー: No、PythonライブラリAPI: Yes、AI開発: No、DB変更なし。低レイヤのget/set名と契約は変更しない。

| 中レイヤ操作 | 対応する低レイヤ操作 | 入力と共通属性に続く結果 |
|---|---|---|
| `read_alarm_error(timeout=None)` | `alarms_service.get_alarm_error` | `errors: list[ErrorItem]`, `alarms: list[AlarmItem]` |
| `clear_alarm_error(timeout=None)` | `alarms_service.clear_alarm_error` | 固有結果なし |
| `read_io_value(addresses, timeout=None)` | `io_service.get_io_status` | intまたはlist[int]をlistに変換し、`values: list[int]`を返す |
| `read_io_value_stream(addresses, rate=None, timeout=None)` | `io_service.get_io_status_stream` | 同上、各応答を返す |
| `write_io_value(...)` | `io_service.set_io_status` | 下記2形式を`list[IOWrite]`に変換し、`set_num: int`を返す |
| `read_b_value`, `read_i_value`, `read_d_value`, `read_r_value`, `read_s_value` | 対応するVariableのGet | `no, timeout=None`、`value`は下表の型 |
| `read_b_value_stream`, `read_i_value_stream`, `read_d_value_stream`, `read_r_value_stream`, `read_s_value_stream` | 対応するVariableのGetStream | `no, rate=None, timeout=None`、各応答の`value`は下表の型 |
| `write_b_value`, `write_i_value`, `write_d_value`, `write_r_value`, `write_s_value` | 対応するVariableのSet | `no, value, timeout=None`、固有結果なし |
| `read_p_value`, `read_p_value_stream` | `variables_service.get_robot_pos_variable`, `get_robot_pos_variable_stream` | それぞれ`no, timeout=None`、`no, rate=None, timeout=None`。結果は`position`、`info` |
| `write_p_value_pulse`, `write_p_value_base`, `write_p_value_robot`, `write_p_value_user`, `write_p_value_tool` | `variables_service.set_robot_pos_variable` | 位置型別書き込み。引数は[書き込み](#ロボット位置変数の書き込み)に従い、固有結果なし |

| 略号 | 低レイヤ種別 | 読み取り結果`value`型 |
|---|---|---|
| b | Byte | `int` |
| i | Integer | `int` |
| d | Double | `int` |
| r | Real | `float` |
| s | String | `str` |

IO書き込みは`client.write_io_value(10010, 1)`と`client.write_io_value([(10010, 1), (10011, 0)])`を受け付け、通常のtimeoutも指定できる。アドレスの範囲、件数、値の制約と空リストの扱いは[IO契約](./ynx-io-api.md)に従う。複数取得の値とアドレスの対応順、書き込みの順序・原子性・ロールバックは低レイヤの保証を超えて保証しない。IOアドレスのYAML名対応は設けない。

各変数の番号・値・rateの型と範囲、P取得の`position`・`info`の型と意味は[Variable契約](./ynx-variable-api.md)に従う。Alarmの応答項目は[Alarm契約](./ynx-alarm-api.md)に従う。BasePos・StationPosとAlarm setの中レイヤは追加しない。

単一低レイヤ操作はコントローラーの失敗statusも受信した固有データとともに返す。入力・設定は検証し、通信失敗・timeoutで応答が得られない場合は既存中レイヤの通信例外に従い、応答を捏造しない。ストリームの各要素は失敗statusも返し、通信失敗は対応する低レイヤの例外に従う。自動再試行や暗黙の書き込み・操作はしない。

`io.stream_rate_hz`と`variable.stream_rate_hz`を任意のYAML設定とし、各ストリームのrateは明示引数、対応する設定、20Hzの順に適用する。rateの検証は各低レイヤ契約に従い、根拠のない制限を追加しない。両ストリームの`timeout=None`は無期限、通常の単発RPCでは`rpc_timeout_seconds`を使う。既存の`monitor.stream_rate_hz`と監視のtimeout動作は維持する。

受け入れ条件:

- 非実機モックで全操作の対応RPC・引数、単数・複数IO変換、空リストと低レイヤ境界、型・範囲外、応答属性・型、成功・失敗statusおよび通信失敗を確認する。
- B/I/D/R/Sの各型とPの全5座標で成功・失敗statusを確認し、P取得の`position`・`info`を保持する。
- IO・Variable・Monitorの各ストリームで設定値、未設定時20Hz、明示rate優先、無期限timeout、失敗statusを確認する。既存YAMLとサービス属性、低レイヤ契約を維持する。
- 実機操作は自動テストに含めない。既存実機確認スクリプトを新API名・status判定に追従改修する。実機操作の実行は承認されていない。

<a id="フィードバック直交位置の取得監視"></a>
### Monitor位置・トルクの取得・監視

`YNXClient`は同じ接続の低レイヤMonitor全7種類をフラットな単発・ストリーム計14メソッドとして提供する。既存のフィードバック直交位置2メソッドのシグネチャと公開動作は維持し、低レイヤは変更しない。

| 中レイヤ単発名（各名に`_stream`を付けたストリームも提供） | 対応低レイヤ名（同様に`_stream`あり） | 応答の固有属性 |
|---|---|---|
| `read_pulse` | `get_pulse` | `position: list[int]` |
| `read_axes_pos` | `get_axes_pos` | `position: list[float]` |
| `read_cartesian_pos` | `get_cartesian_pos` | `position: list[float]`, `info: MonitorCartesianInfo` |
| `read_feedback_pulse` | `get_feedback_pulse` | `position: list[int]`。ストリームのみ`info: MonitorFeedbackPulseStreamInfo`も持つ |
| `read_feedback_axes_pos` | `get_feedback_axes_pos` | `position: list[float]` |
| `read_feedback_cartesian_pos` | `get_feedback_cartesian_pos` | `position: list[float]`, `info: MonitorCartesianInfo` |
| `read_feedback_torque` | `get_feedback_torque` | `trq: list[float]` |

全引数はキーワード専用で既定は`None`。パルス・軸は`group_no, timeout`、直交は`group_no, tool_no, pos_type, frame_aux_no, timeout`、トルクは`group_no, unit_type, timeout`を受ける。各ストリームはさらに`rate`を受ける。既存の`read_feedback_cartesian_pos_stream`の引数順は`group_no, tool_no, pos_type, rate, frame_aux_no, timeout`のままとする。

明示値はYAMLより優先する。`group_no`は`robot.group_no`、直交の`tool_no`と`frame_aux_no`は`robot`、`pos_type`は`monitor.pos_type`から解決する。`pos_type`はYAMLでは[PositionType](./ynx-monitor-api.md#positiontypepostype-enum)の名前文字列、引数では同enumまたは対応整数。USER/TOOLでは`frame_aux_no`が必須。ストリームの`rate`は`monitor.stream_rate_hz`、未設定時20Hzとし、型・範囲は[低レイヤ契約](./ynx-monitor-api.md#ストリーム-rpc仕様)に従う。

トルクの`unit_type`はYAMLの`monitor.unit_type`（enum名文字列`NM`、`KGF_CM`、`UNSPECIFIED`）または明示引数（`TorqueUnit`または対応整数）で必須とし、既定値を設けない。実機確認用設定は`NM`とする。旧YAMLにこのキーがなくても非トルクAPIは従来どおり利用でき、トルク利用時に引数でも指定がなければエラー。各操作に関係しない設定は使用・検証しない。

単発の`timeout=None`は`rpc_timeout_seconds`、ストリームの`timeout=None`は無期限。明示timeoutはそのRPCに適用する。各応答は低レイヤのRPC固有NamedTupleを維持し、`status: StatusCode`、`timestamp: int | None`、表の固有属性の順で返す。失敗statusも受信データとともに返す。型と内容の詳細は[応答仕様](../low-level-response-interface-spec.md#realtimemonitor)および[Monitor契約](./ynx-monitor-api.md)に従う。

設定に必要値がなく引数でも補えない場合、または使用する設定値が不正な場合はRPC送信前に`YNXError`、明示引数の不正は低レイヤ規約に従い`YNXValidationError`とする。単発通信失敗は`YNXError`、ストリーム通信失敗は`YNXTransportError`。ストリームは低レイヤの反復、`cancel()`、`with`とstatusの扱いを維持する。自動再試行、サーボ操作、移動指令は行わない。

受け入れ条件:

- 非実機モックで14メソッドすべての低レイヤ呼び分け、YAML値と個別上書き、旧YAML互換、関係しない設定の非使用・非検証を確認する。
- トルク単位の不足・不正、明示値優先、USER/TOOLのフレーム必須、レート境界、不正引数とRPC送信前エラーを確認する。
- 各NamedTupleの型・属性・順序、失敗status、通信失敗、単発・ストリームのtimeout、反復・cancel・withを確認する。
- 実機接続は自動テストに含めず、実機確認は利用者の安全確認後に手動で行う。

### ロボット位置変数の書き込み

`YNXClient`はロボット位置変数の書き込みを位置タイプごとに提供し、同じ接続の低レイヤ`variables_service.set_robot_pos_variable`へ委譲する。位置タイプの指定は不要。

```python
write_p_value_pulse(no, position, *, tool_no=None, frame_aux_no=None, timeout=None)
write_p_value_base(no, position, *, tool_no=None, frame_aux_no=None, use_redundant_axis=None, aux=None, pos_config=None, timeout=None)
write_p_value_robot(no, position, *, tool_no=None, frame_aux_no=None, use_redundant_axis=None, aux=None, pos_config=None, timeout=None)
write_p_value_user(no, position, *, tool_no=None, frame_aux_no=None, use_redundant_axis=None, aux=None, pos_config=None, timeout=None)
write_p_value_tool(no, position, *, tool_no=None, frame_aux_no=None, use_redundant_axis=None, aux=None, pos_config=None, timeout=None)
```

`no`はint32、PULSEの`position`はint32のリスト、それ以外は`[x, y, z, rx, ry, rz]`順のintまたはfloatのリスト6要素（混在可、bool不可）。変換とその他の値域・入力検証は[Variable API契約](./ynx-variable-api.md)に従う。省略または`None`のオプションは共通YAML設定を使用し、指定値はその呼び出しのみ優先する。`timeout=None`は`rpc_timeout_seconds`を使用する。USERの`frame_aux_no`は設定または引数で必須、それ以外は任意。`tool_no`は必須であり設定または引数から得る。

共通の位置設定は`robot` YAMLセクションに定義する（YAML設定節の例を参照）。`use_redundant_axis`は直交位置setterの呼び出し引数でも上書きでき、`None`の場合は共通設定を使う。PULSE setterには`use_redundant_axis`、`aux`、`pos_config`を適用しない。

`frame_aux_no`は省略またはnullで未設定。`use_redundant_axis`はboolで、false時の直交位置には`aux=0.0`を送信し、引数でauxを指定するとエラー。true時はintまたはfloatのauxを設定または引数で指定する。メーカー資料はauxを「冗長軸のaux」と説明するが、単位や全機種共通の未使用値は明記していない。

`pos_config`の前後・肘・反転・180度区分はそれぞれ既存の`PosConfigSide`、`PosConfigElbow`、`PosConfigFlip`、`PosConfigAngle180`の名前文字列とし、`ex1`・`ex2`はbool。呼び出し時は`pos_config={"side": "BACK"}`のように辞書で一部のみ上書きでき、他の項目は設定を使う。未知のキーや不正値は拒否し、設定内容を変更しない。PULSEにはauxおよびpos_configを適用せず、その直交用設定は検証しない。

`robot`セクションがなくても初期化や既存機能は利用できるが、必要値が設定と引数の双方にない場合は該当メソッド呼び出し時に`YNXError`とする。明示的な呼び出し引数の不正は`YNXValidationError`として送信前に通知する。成功・失敗statusとも`status, timestamp`をNamedTupleで返し、通信失敗は`YNXError`とする。従来の`robot_pos_variable`と`increment_move_set`の共通キーは移行用フォールバックとして受け付け、値の競合は初期化時にエラーとする。

サーボ操作、ロボットの移動、変数番号の割当・重複管理は行わない。ツール、ユーザーフレーム、姿勢、冗長軸とauxの設定を設備に合わせ、実機利用前に安全な条件で確認する。

受け入れ条件:

- 非実機テストで5種類の位置タイプと対応する位置データ、共通設定と各引数の優先順位、冗長軸の呼び出し時上書き、姿勢の部分上書き、YAMLが変更されないことを確認する。
- USERフレームの必須条件、冗長軸の有無とauxの条件、不正値・不足設定で送信されないこと、設定セクションがない既存YAMLで既存機能が使えることを確認する。
- timeout、成功応答、失敗status・通信エラー、低レイヤ直接利用の互換性を確認する。
- 実機通信は自動テストに含めず、利用者が設備と周辺の安全を確認して手動確認する。

## 中レイヤ公開メソッドの型補完

`close()`を除く全中レイヤ操作の応答はNamedTupleとする。ストリームでは各要素に適用する。`status: StatusCode`、`timestamp: int | None`、続いて操作固有結果をそれぞれ直下の独立した名前付き属性とし、その順で分割代入できる。固有結果がなければ2属性のみ、増分移動開始は`task_no: int`も保持する。汎用ラッパーを追加せず、フィードバック位置やP変数の`position`・`info`を維持する。複合処理は主操作の応答と従来の成功条件・処理を維持する。利用側の属性アクセス・分割代入後に具体型と属性を補完できるようにする。

中レイヤの`get_robot_pos_variable`、`set_robot_pos_{pulse,base,robot,user,tool}`、`get_feedback_cartesian_pos[_stream]`はそれぞれ`read_p_value`、`write_p_value_{pulse,base,robot,user,tool}`、`read_feedback_cartesian_pos[_stream]`に置換する破壊的変更であり、旧名は残さない。増分移動の`set_increment_move_*`とサーボ・ジョブ等の操作名は維持する。

### 受け入れ条件

- `servo_on()`と`servo_off()`の戻り値をそれぞれ分割代入し、VS CodeのPylanceで`status`が`StatusCode`、`timestamp`が`int | None`と表示され、`status.code`と`status.name`が補完されることを確認する。
- 今後の操作についても、分割代入する各値が上記の型および操作ごとに定めた具体型として表示され、各型の属性が補完されることを確認する。
- 全対象で属性と分割代入順、ストリーム各要素、P・フィードバック位置、増分開始のtask_noを非実機モックで確認する。

## 今回のRCSClient統合

この節は現在のRCSClient統合の契約を定める。wheel、ルートexportおよび型情報は[パッケージ要件](../ynx_lib-package-spec.md#パッケージ要件)に従って提供する。
`src/client/rcs_client.py`は接続管理と以下のサービス属性を担当し、RPCの実装は各サービスに委ねる。
旧クライアントのAPIや旧実装との互換性は設けない。

引数なしの`RCSClient()`は固定アドレスへ非暗号化gRPC接続し、接続確立を最大5秒待つ。
接続失敗またはタイムアウト時はチャネルを閉じ、`YNXTransportError`を送出する。
`close()`および`with`文の終了時にチャネルを閉じる。各サービスには同じチャネルを渡す。
この5秒は接続確立の待ち時間であり、各RPCの通信timeoutとは別である。

| 属性 | メーカーサービス | 利用するサービスAPI |
|---|---|---|
| `alarms` | AlarmControlService | `services.alarm_control.AlarmControlAPI` |
| `io` | IOService | `services.io.IOServiceAPI` |
| `jobs` | JobControlService | `services.job_control.JobControlAPI` |
| `mode` | ModeGetService | `services.mode_get.ModeGetAPI` |
| `monitor` | RealtimeMonitorService | `services.realtime_monitor.RealtimeMonitorAPI` |
| `motion` | MotionControlService | `services.motion_control.MotionControlAPI` |
| `servo` | ServoPowerControlService | `services.servo_power_control.ServoPowerControlAPI` |
| `increment` | IncrementMoveService | `services.increment_move.IncrementMoveAPI` |
| `target` | TargetControlService | `services.target_control.TargetControlAPI` |
| `variables` | VariableService | `services.variable.VariableAPI` |
| `system` | SystemInfoService | `services.system_info.SystemInfoAPI` |

各RPCの引数、出力、エラーはサービス別契約に従う。今回の統合では、Monitorの`rate`と`frame_aux_no`も[Monitor契約](./ynx-monitor-api.md)に合わせて変更する。
FileAccessは低レイヤーの契約確定と実装を後続工程に行う。ワークフローも後続工程に行う。

### パッケージとしての公開入口

利用者は配布名・import名`ynx_lib`のwheelをインストールし、ルート`ynx_lib`からimportする。

- 提供側（`ynx_lib`）: ルートから`YNXClient`、`YNXError`、`RCSClient`、`client/exceptions`の公開例外クラス、`client/types`の公開型をexportする。protobuf型はexportしない。wheelに`ynx_lib/py.typed`と`.pyi`を同梱し、公開部分の`.pyi`に`Incomplete`を残さない。
- 利用側: `from ynx_lib import RCSClient, YNXClient, YNXError`の形式でimportし、型チェッカー（mypy）でインストール済み`ynx_lib`の型情報を参照する。実行時依存は`grpcio`、`protobuf`、`PyYAML`である。

配布物、対象Python・OS、ビルドおよび受け入れ条件は[パッケージ要件](../ynx_lib-package-spec.md#パッケージ要件)と[パッケージ化の受け入れ条件](../ynx_lib-package-spec.md#パッケージ化の受け入れ条件)に従う。

### 今回の受け入れ条件

- 固定接続先、接続確立の最大5秒待ち、失敗時のチャネル解放と`YNXTransportError`をモックで確認する。
- 上記11属性に対応サービスが登録され、同一チャネルを使用することを確認する。
- `close()`と`with`文の終了時にチャネルが閉じられることを確認する。
- 旧クライアントの互換APIを残さず、Monitorの変更は[Monitor契約](./ynx-monitor-api.md#受け入れ条件)に従って検証する。
- 実機操作は自動テストに含めない。

### 資料不足による実装見送り

以下は生成stubにあるが、リファレンスマニュアルに記載がないため今回実装せず、資料確認後の残件とする。

- EventServiceの`RegisterEvent`、`ReceiveEventStream`、`ClearEventQueue`
- IncrementMoveBufferServiceの`StartIncrementMoveBuffer`、`StopIncrementMoveBuffer`、`SendIncrementMoveBuffer`
- TargetControlServiceの`SendMultipleMotionTargets`
- VariableServiceの`GetVariableByName`、`SetVariableByName`
- SystemInfoServiceの`GetGroupId`、`GetGroupPropertiesEx`

## 公開サービス

以下はパッケージ全体の目標であり、今回の対象属性は上記「今回のRCSClient統合」に従う。

- `alarms`
- `variables`
- `jobs`
- `monitor`
- `motion`
- `mode`
- `servo`
- `target`
- `io`
- `files`
- `events`
- `system`
- `increment`
- `workflows.jobs`
- `workflows.motion`
- `workflows.variables`

各属性は`src/gen`に存在する対応gRPCサービスの全RPCを公開することを全体目標とする。今回の対象範囲と延期事項は各サービス契約および下記を参照する。

各サービスの詳細なリクエスト・レスポンス・必須引数・optional引数は、対応するサービス契約書に記載する。
対象サービスの契約書で全RPCの内容を確定してから、そのサービスを実装する。サービスごとに順次進め、固定の実装順は定めない。

| サービス | サービス契約 |
|---|---|
| AlarmControl | [Alarm API契約](./ynx-alarm-api.md) |
| IO | [IO API契約](./ynx-io-api.md) |
| JobControl | [JobControl API契約](./ynx-job-api.md) |
| Mode | [Mode API契約](./ynx-mode-api.md) |
| RealtimeMonitor | [Monitor API契約](./ynx-monitor-api.md) |
| MotionControl | [MotionControl API契約](./ynx-motion-control-api.md) |
| ServoPowerControl | [ServoPowerControl API契約](./ynx-servo-power-control-api.md) |
| IncrementMove | [IncrementMove API契約](./ynx-increment-move-api.md) |
| TargetControl | [TargetControl API契約](./ynx-target-control-api.md) |
| Variable | [Variable API契約](./ynx-variable-api.md) |
| FileAccess | [File API契約](./ynx-file-api.md) |
| SystemInfo | [SystemInfo API契約](./ynx-system-api.md) |
| Event | [Event API契約](./ynx-event-api.md) |

資料不足により見送るRPCは上記「資料不足による実装見送り」に従う。全RPC公開の目標や全stub RPC確定ゲートは、見送り対象の今回実装を要求しない。

## サービス別引数規約

必須引数とoptional引数はサービスごとに決定する。
`RCSClient`のコンストラクターへ制御グループ、ツール、補助座標フレームを含めない。
必須フィールドはメソッド引数へ必須として公開し、リクエスト定義上省略可能なフィールドはoptional引数へ公開する。
新たに定める引数順は、基本的に必須引数を前半、optional引数を後半とする。

`group_no`、`tool_no`、`frame_aux_no`、待ち時間、ストリームレート、増分移動の同期属性は用途ごとに個別確認する。
同じフィールドでも、RPCごとに必須性や意味が異なる場合がある。

## 入力検証規約

クライアントはRPCを送信する前に、利用者から受け取った入力の型と、仕様で定義された値の範囲を検証する。
定義外の型または範囲の値は送信せず、対象引数と期待する条件が分かる日本語の例外を送出する。

- protobuf定義で入力フィールドの型・構造を確認する。
- 数値範囲、文字列長、単位、要素数、許可Enum値は、[リファレンスマニュアル](../../HW2481228_service_markdown/リファレンスマニュアル.md)の該当RPCとリンク先データ定義を根拠として記載する。
- 根拠資料に制約がない場合、値域を推測して制限しない。
- 不正な値を暗黙に変換、丸め、切り詰め、自動補正しない。
- RPC間で制約が異なる場合は各メソッドごとに規定する。
- マニュアルとprotobufに不一致がある場合は独自に決めず、未解決事項として示す。

## サービス契約書の記載規約

各サービス契約書は、RPCごとに以下を記載し、全stub RPCを網羅する。

- Python公開メソッド名と対応するgRPCサービス/RPC名
- リクエストの各フィールドについて、protobuf型、公開Python型、必須/optional、既定値または省略時の動作
- 根拠資料で確認できる型・範囲・単位・文字列長・要素数・Enum値とその参照先
- RPC固有の出力型と、利用側に見える属性（結果、`status`、`timestamp`を含む）
- streamがある場合のレート、終了条件、キャンセル方法
- 正常系、適用される境界値・範囲外・型不一致、およびstatus失敗・通信失敗を含む受入条件

仕様根拠は、[リファレンスマニュアル](../../HW2481228_service_markdown/リファレンスマニュアル.md)の該当RPCとリンク先データ定義を確認し、`src/gen/`の対応するprotobuf定義およびgRPC stubと照合する。参照先が欠落している場合や資料間に不一致がある場合は、推測せず契約確定と実装を止めて確認する。確認した制約にはリファレンスマニュアル内の該当箇所とprotobuf定義を併記する。

公開APIの形、引数または戻り値をコードで変更する場合は、契約書とコードを同じ変更内で更新し、合意済み仕様との整合を保つ。外部APIを変えない純粋な内部ファイル分割は契約変更を伴わない。

## 制御コンテキスト

| 項目 | 型 | 必須性 | 既定値 |
|---|---|---|---|
| `group_no` | int | 任意 | 0 |
| `tool_no` | intまたはNone | APIに応じて任意または必須 | None |
| `frame_aux_no` | intまたはNone | APIに応じて任意または必須 | None |

## 入力

利用側へ公開する位置・速度・トルク等の型はパッケージ独自型とする。
protobufメッセージを入力引数へ公開しない。

主な入力型は次とする。

- `CartesianPosition`
- `PulsePosition`
- `AxesPosition`
- `PositionType`
- `SpeedAttributes`
- `TorqueUnit`
- `BlendingControl`
- `TypedVariable`

## 出力

低レベルメソッドはRPC固有のパッケージ独自レスポンス型を1つ返す。
各レスポンスは次の共通項目を直接公開する。

| 項目 | 型 | 必須性 |
|---|---|---|
| `status` | `StatusCode` | 必須 |
| `timestamp` | `int \| None` | 必須。メーカー応答にtimestampがない場合はNone |

`APIResponse`は共通メタデータを表す型であり、結果を`value`に格納する汎用ラッパーではない。
各RPCのレスポンス型は、メソッド固有の結果も直下の名前付き属性として公開する。
位置取得では座標リストを直接`position`に公開し、必要な付加情報は`info`に保持する。対象と型は[応答設計仕様](../low-level-response-interface-spec.md#rpcごとの属性型分割代入順)に従う。
protobufのメッセージ階層や不要な中間オブジェクトを利用側へ露出しない。
実装済み11サービスの各応答は`NamedTuple`で`APIResponse`を継承せず、属性アクセスと位置ごとに静的型推論できる直接分割代入に対応する。Modeの詳細は[Mode契約](./ynx-mode-api.md)、他の10サービスの変更と互換性は[応答設計仕様](../low-level-response-interface-spec.md)に従う。`APIResponse`自体は廃止せず、既存動作を維持する。
分割代入順は`status`、`timestamp`、続いてRPC固有フィールド宣言順とする。ストリーミングRPCではストリーム自体ではなく、yieldされる各応答を対象とする。
各サービス契約書にはレスポンス型名と利用側から参照する全属性を記載する。実装済みサービスのRPCごとの属性型・分割代入順・現行実装との差分は[応答設計仕様](../low-level-response-interface-spec.md)を参照する。

応答メッセージ不在時の既定値、timestampとoneofの例外、およびstatusの成否によらない変換は[応答設計仕様](../low-level-response-interface-spec.md#不在メッセージの応答データ)に従う。不在と実際のゼロ・空データは区別できない。

アラーム・エラーの属性型と意味は[AlarmControl契約](./ynx-alarm-api.md)を参照する。共通する公開属性は次のとおり。

| 項目 | ErrorItem型 | AlarmItem型 |
|---|---|---|
| `code` | `int` | `int` |
| `message` | `str` | `str` |
| `control_group` | `int` | `int` |
| `sub_code` | `int` | `int` |
| `sub_code_type` | `str` | `str` |
| `sub_code_text` | `str` | `str` |
| `optional_text` | — | `str` |
| `date` | `str` | `str` |

## status契約

コントローラーから返されたstatusは数値とメーカーstatus名を保持した`StatusCode`として利用側へ渡す。

- コントローラーstatusが成功: RPC固有のレスポンス型に結果とともに返す。
- コントローラーstatusが失敗: 低レベルAPIではレスポンスへ含めて返す。ただしModeの定義外受信値は[Mode契約](./ynx-mode-api.md)に従い例外とする。
- gRPC接続・通信・タイムアウト失敗: `YNXTransportError`を送出する。
- 入力検証失敗: `YNXValidationError`を送出する。
- ワークフローで処理継続不能なstatusを検出: `YNXStatusError`を送出する。

未知のstatusは数値とメーカー名を保持する。

## TypedVariable契約

`TypedVariable`は次を利用側から明示的に受け付ける。

- 変数種別
- 変数番号または変数名
- 読み取り・書き込み可否
- ロボット位置のツール番号
- 必要な補助座標フレーム番号`frame_aux_no`

ライブラリは変数名から型を推測せず、変数値をローカルキャッシュしない。

## ワークフロー契約

利用側は次のワークフローを任意利用できる。

- ジョブ開始・完了待ち
- モーションターゲット送信・完了待ち
- 増分移動開始・送信・停止
- 型付き変数の読み書き

サーボON、モード変更、アラーム消去を暗黙に実行しない。

## 互換性

公開APIの破壊的変更はメジャーバージョンを更新する。
互換性を保つRPCまたはワークフローの追加はマイナーまたはパッチバージョンで行う。
公開protobuf型は利用側へ再公開しない。
