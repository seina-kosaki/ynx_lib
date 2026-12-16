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
```

`rpc_timeout_seconds`は中レイヤRPCの通信timeout、`remote_poll_interval_seconds`はREMOTEモードの再確認間隔であり、いずれも正の秒数とする。`wait_job_end`の既定`timeout=None`は無期限とし、この設定値を適用しない。
`remote_wait_timeout_seconds`は任意の正の秒数で、省略するとREMOTEでない場合に即時エラーとする。待機時間を指定する場合の推奨値は30秒である。
`io_conditions`はIOアドレスを数値キー、期待する整数値を値とするマップである。アドレスと値は既存の[IO API契約](./ynx-io-api.md)に従って検証する。
省略または空のマップの場合はIO確認を行わない。
設定の不足や不正は初期化時に通知する。

### サーボON/OFF

`servo_on()`は、REMOTEモード、アラーム・エラーがないこと、および指定されたすべてのIO条件を確認してからサーボONを要求する。
各IOアドレスは1件ずつ取得し、1件の整数値が返ることと期待値との一致を確認する。アドレスと応答値の並び順には依存しない。
条件が満たされない場合はONを要求しない。IO不一致時はアドレス、期待値、実際の値を通知する。

REMOTEでないと判明してから待機時間を計測し、`logging`でREMOTEへの変更を促しながら指定間隔で再確認する。
再確認のRPC所要時間も待機時間に含め、残り時間よりRPCのtimeoutが長い場合は残り時間に合わせる。
指定時間内にREMOTEにならない場合はエラーとする。

ON後はサーボ状態を維持する。`servo_off()`は利用者が明示的に呼び出し、追加の事前確認を行わずOFFを要求する。
各操作の成功時は主操作の`status`、`timestamp`をこの順に返し、既存サービスと同様に分割代入できる形式とする。サーボ操作に固有の追加戻り値はない。

中レイヤのエラーは`YNXError`とし、取得できた場合は`.status`と`.timestamp`から元の応答を確認できるようにする。
中レイヤで使用したRPCが失敗statusを返した場合は処理を中止する。
既存のMode APIが未定義のモード値を受けて`ValueError`を送出した場合は、その例外をそのまま通知する。
サーボON/OFF要求中の通信断やtimeoutでは装置状態が不明の可能性を通知し、自動再試行や自動OFFは行わない。

事前確認は、確認後の装置状態の変化を防ぐ安全インターロックではない。利用者は操作前に設備と周辺の安全を確認する。

### 受け入れ条件

- 実機へ接続しないモック自動テストで、設定検証、11サービスの公開、接続終了と戻り値を確認する。
- `close()`を繰り返し呼べること、サーボOFFを行わないこと、および終了後の操作を`YNXClient`独自のチェックで拒否せず、低レイヤの挙動と既存の中レイヤエラー変換を変更しないことを確認する。
- REMOTE待機の省略・成立・時間切れ、アラーム・エラー、複数IOの一致・不一致・省略、RPC失敗と通信失敗を確認し、条件不成立時にサーボONを要求しない。
- サーボOFFは明示的に呼び出したときだけ要求し、自動OFFや自動再試行がないことを確認する。
- ユーザーが設備と周辺の安全を確認した上で、実機でサーボON/OFFを手動確認する。

### ジョブ開始・完了待ち

`YNXClient`は既存の低レイヤJobControl APIを利用する中レイヤメソッドを提供する。独立したHTTP/APIサーバーやフロントエンドは設けず、公開面はPython APIとする。

| 中レイヤメソッド | 低レイヤRPC | 公開シグネチャ |
|---|---|---|
| `start_job` | `JobStart` | `start_job(job_name: str, line_no: int = 0) -> tuple[StatusCode, int \| None]` |
| `wait_job_end` | `WaitForJobEnd` | `wait_job_end(task_no: int, wait_time: int = -1, timeout: float \| None = None) -> tuple[StatusCode, int \| None]` |

両メソッドは成功時に該当RPCの`status`、`timestamp`をこの順に、分割代入可能な型で返す。`start_job`の成功statusはcode `1`。`wait_job_end`はcode `1`と`STATUS_JOB_NOT_BUSY`（code `9`）を通常応答として返す。code `9`は指定ジョブの正常終了を必ずしも保証しない。
`job_name`、`line_no`、`task_no`、`wait_time`の入力検証と範囲は[低レイヤJobControl API契約](./ynx-job-api.md)に従う。

`start_job`のRPC通信timeoutには初期化時に読み込んだYAMLの`rpc_timeout_seconds`を使用する。成功応答を得た後、同じ`YNXClient`を逐次利用して`wait_job_end`を呼ぶ場合、直近の開始成功応答からwait RPCの開始まで少なくとも300ミリ秒を空ける。既に経過した時間を差し引いた残りだけを待ち、300ミリ秒以上経過していれば追加待機しない。成功していない開始呼び出しに対してはこの待機を行わない。

`wait_job_end`の`timeout`はgRPC通信timeoutであり、既定値`None`は無期限を意味する。呼び出し時に値を指定でき、YAMLの`rpc_timeout_seconds`はこのメソッドの既定timeoutには適用しない。コントローラー側の`wait_time`は低レイヤ[JobControl API契約](./ynx-job-api.md#waitforjobend)の引数、既定値および制約をそのまま適用し、gRPC通信timeoutとは別に扱う。

低レイヤ`jobs_service`を直接呼び出す場合は、300ミリ秒の制御を適用しない。ジョブ開始前の自動完了待ち、サーボON/OFFその他の装置状態操作も行わない。

RPCが成功条件以外のstatusを返した場合と通信失敗の場合は既存の中レイヤエラー規約に従い例外とする。応答statusにより例外となる場合は、取得した`status`と`timestamp`を例外から確認できるよう保持する。通信失敗など応答を取得できない場合は、応答由来の値を捏造しない。クローズ済みクライアントでの呼び出しは上記の終了後操作の扱いに従う。

受け入れ条件:

- 非実機モックで両メソッドのRPC引数、正常応答、失敗status・通信失敗時の例外と、取得済み`status`・`timestamp`の保持を確認する。
- `start_job`がYAMLの`rpc_timeout_seconds`をRPC timeoutに使うことを確認する。
- 成功した開始後の待機が最低300ミリ秒であること、既経過時間を差し引いて残りだけ待つこと、300ミリ秒以上経過後は追加待機しないこと、開始失敗時や開始前には待機しないことを確認する。
- `wait_job_end`の既定`timeout=None`が無期限であること、呼び出し時に指定した通信timeoutと`wait_time`がそれぞれ低レイヤRPCへ渡ること、および`wait_time`が低レイヤ契約に従うことを確認する。
- waitのcode `1`およびcode `9`が通常応答として返り、code `9`をジョブ正常終了の保証として扱わないことを確認する。
- `start_job`、必要な残時間の待機、wait RPCの順序、低レイヤ`jobs_service`直接呼び出しが待機制御の対象外であること、サーボ操作等を自動実行しないことを確認する。
- クローズ後のジョブ呼び出しを`YNXClient`独自のチェックで拒否せず、低レイヤの挙動と既存の中レイヤエラー変換を変更しないことを確認する。
- 戻り値を分割代入し、既存の型補完規約どおり`status`と`timestamp`の型および属性が補完されることを確認する。
- 利用者による実機手動確認を対象とし、実機通信は自動テストに含めない。

### ロボット位置変数の取得

目的は、同じ接続の低レイヤを利用してロボット位置変数を読み取ること。対象はPythonの`YNXClient`中レイヤと位置取得関連docstringの修正であり、フロントエンド: No、独立バックエンド/APIサーバー: No、Python API: Yes、AI開発: No、SQL/DB: なし。

```python
get_robot_pos_variable(
    no: int, timeout: float | None = None
) -> GetRobotPosVariableResponse
```

座標タイプごとにメソッドを分割せず、この単一のgetterから既存`_rpc`経路を使い、同じ接続の`variables_service.get_robot_pos_variable`に`no`とtimeoutを渡す。`no`の検証と低レイヤの入力検証例外は[Variable API契約](./ynx-variable-api.md#共通入力とエラー)に従う。timeout省略時または`None`時はYNXClient YAMLの`rpc_timeout_seconds`を使用し、数値指定時はその呼び出しのみ上書きする。

成功時は低レイヤの`GetRobotPosVariableResponse`を変更・再構成せず同一オブジェクトのまま返す。属性は`status`、`timestamp`、`position: list[int] | list[float] | None`、`info: RobotCartesianInfo | RobotPulseInfo | RobotUnselectedInfo`。`position_type`、`tool_no`、`frame_aux_no`は`info`内にあり、位置と付加情報の意味・型は[Variable API契約](./ynx-variable-api.md#応答とstatus)に従う。

コントローラーの失敗statusは`YNXError`とし、取得可能な`status`と`timestamp`を保持する。通信失敗は`YNXError`に変換し、元のtransport例外をcauseに保持する。読み取り以外の操作は行わない。低レイヤの直接呼び出しは変更せず、引き続き利用できる。

低レイヤ`VariableAPI`のRobotPos・BasePos・StationPosについて、単発とストリームの各NamedTuple応答型のクラスdocstringおよび各Get/Streamメソッドのdocstringを、実際の`status`、`timestamp`、`position`、`info`のフィールドと型に合わせる。`position_type`は`info.position_type`であり、付加データも`info`内にあることを示す。詳細は[Variable API契約](./ynx-variable-api.md#応答とstatus)に従う。低レイヤの変更はdocstringのみとし、動作と公開型は変更しない。

受け入れ条件:

- 非実機モックで、同じ接続の低レイヤへの委譲と、正常応答が同一responseオブジェクトとして返ることを確認する。
- timeoutの省略・`None`時にYAMLの既定値を使用し、明示したtimeoutがその呼び出しのみ適用されることを確認する。
- 失敗status時の`YNXError`と`status`・`timestamp`の保持、通信失敗時の`YNXError`と元のtransport例外のcause保持、低レイヤ入力検証例外の従来どおりの伝播を確認する。
- 取得時に読み取り以外の副作用がないことと、低レイヤ直接呼び出しが引き続き利用できることを確認する。
- 対象の6応答型と6メソッドのdocstringをNamedTuple型定義およびVariable API契約に照合し、フィールド・型・info内の付加情報が一致することを確認する。
- 実機接続は自動テストに含めない。

### ロボット位置変数の書き込み

`YNXClient`はロボット位置変数の書き込みを位置タイプごとに提供し、同じ接続の低レイヤ`variables_service.set_robot_pos_variable`へ委譲する。位置タイプの指定は不要。低レイヤAPI自体は変更しない。

```python
set_robot_pos_pulse(no, position, *, tool_no=None, frame_aux_no=None, timeout=None)
set_robot_pos_base(no, position, *, tool_no=None, frame_aux_no=None, aux=None, pos_config=None, timeout=None)
set_robot_pos_robot(no, position, *, tool_no=None, frame_aux_no=None, aux=None, pos_config=None, timeout=None)
set_robot_pos_user(no, position, *, tool_no=None, frame_aux_no=None, aux=None, pos_config=None, timeout=None)
set_robot_pos_tool(no, position, *, tool_no=None, frame_aux_no=None, aux=None, pos_config=None, timeout=None)
```

`no`はint32、PULSEの`position`はint32のリスト、それ以外は`[x, y, z, rx, ry, rz]`順のfloatのリスト6要素。その他の値域・入力検証は[Variable API契約](./ynx-variable-api.md)に従う。省略または`None`のオプションは設定を使用し、指定値はその呼び出しのみ優先する。`timeout=None`は`rpc_timeout_seconds`を使用する。USERの`frame_aux_no`は設定または引数で必須、それ以外は任意。`tool_no`は必須であり設定または引数から得る。

追加するYAML設定の例:

```yaml
robot_pos_variable:
  tool_no: 0
  # USER座標で必要な場合に設定する
  # frame_aux_no: 0
  use_redundant_axis: false
  # 冗長軸使用時に必要な場合に設定する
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
```

`frame_aux_no`は省略またはnullで未設定。`use_redundant_axis`はboolで、false時の直交位置には`aux=0.0`を送信し、引数でauxを指定するとエラー。true時はfloatのauxを設定または引数で指定する。メーカー資料はauxを「冗長軸のaux」と説明するが、単位や全機種共通の未使用値は明記していない。

`pos_config`の前後・肘・反転・180度区分はそれぞれ既存の`PosConfigSide`、`PosConfigElbow`、`PosConfigFlip`、`PosConfigAngle180`の名前文字列とし、`ex1`・`ex2`はbool。呼び出し時は`pos_config={"side": "BACK"}`のように辞書で一部のみ上書きでき、他の項目は設定を使う。未知のキーや不正値は拒否し、設定内容を変更しない。PULSEにはauxおよびpos_configを適用せず、その直交用設定は検証しない。

位置設定セクションがなくても初期化や既存機能は利用できるが、新メソッド呼び出し時には設定追加を求める。セクション内の不足値は対応する引数で補える。設定不足・不正は`YNXError`、呼び出し引数の不正は`YNXValidationError`として送信前に通知する。成功時は`(status, timestamp)`を返し、失敗status・通信失敗は既存中レイヤ同様に`YNXError`とする。

サーボ操作、ロボットの移動、変数番号の割当・重複管理は行わない。ツール、ユーザーフレーム、姿勢、冗長軸とauxの設定を設備に合わせ、実機利用前に安全な条件で確認する。

受け入れ条件:

- 非実機テストで5種類の位置タイプと対応する位置データ、設定と各引数の優先順位、姿勢の部分上書き、YAMLが変更されないことを確認する。
- USERフレームの必須条件、冗長軸の有無とauxの条件、不正値・不足設定で送信されないこと、設定セクションがない既存YAMLで既存機能が使えることを確認する。
- timeout、成功応答、失敗status・通信エラー、低レイヤ直接利用の互換性を確認する。
- 実機通信は自動テストに含めず、利用者が設備と周辺の安全を確認して手動確認する。

## 中レイヤ公開メソッドの型補完

今後の中レイヤ公開メソッドは戻り値の型を具体的に宣言する。`status`、`timestamp`や操作固有値を返す場合、利用側の分割代入後も低レイヤと同様に各値の型・属性を補完できるようにする。`status`は既存の`StatusCode`、`timestamp`は`int | None`、操作固有値は各操作で定めた具体型とする。この規約は新規APIや戻り値の追加、例外仕様の変更を定めない。

### 受け入れ条件

- `servo_on()`と`servo_off()`の戻り値をそれぞれ分割代入し、VS CodeのPylanceで`status`が`StatusCode`、`timestamp`が`int | None`と表示され、`status.code`と`status.name`が補完されることを確認する。
- 今後の操作についても、分割代入する各値が上記の型および操作ごとに定めた具体型として表示され、各型の属性が補完されることを確認する。

## 今回のRCSClient統合

この節は現在のRCSClient統合の契約を定める。ルートexportとwheelは後続工程で提供する。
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
FileAccessは低レイヤーの契約確定と実装を後続工程に行う。ワークフロー、wheel作成、ルートexport、`py.typed`と`.pyi`の整備も今回の対象外とし、後続工程に行う。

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
