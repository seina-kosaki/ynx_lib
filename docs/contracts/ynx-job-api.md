# JobControl API契約

共通の応答型、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](../low-level-response-interface-spec.md)に従う。

## 対象と利用形態

- 提供側: Pythonパッケージ`ynx_lib`の`JobControlAPI`。
- 対象gRPCサービス: `JobControlService`。
- 対象RPC: `JobStart`、`WaitForJobEnd`。
- 対象範囲は低レベルAPIのみとし、ジョブ開始と完了待ちをまとめたワークフローAPIは対象外とする。
- PythonライブラリAPIを対象とし、独立したHTTPサーバー/APIは設けない。
- フロントエンド: 不要。
- AI開発: 対象外。
- protobufメッセージ型は公開せず、パッケージ独自型へ変換する。

## 共通規約

各メソッドはgRPC通信の`timeout: float | None = None`を任意に受け取る。
これはコントローラー固有の待ち時間とは別である。

各RPCはRPC固有の`NamedTuple`レスポンス型を返し、
`status`、`timestamp`、結果を同じオブジェクトの直下に公開する。
汎用`value`属性やprotobufのメッセージ階層を公開しない。

コントローラーの`status`が失敗を表す場合も通常のレスポンスとして返す。
gRPC接続・通信・タイムアウト失敗は`YNXTransportError`とする。
入力の型または範囲の不適合は`YNXValidationError`とする。
入力値の暗黙変換、丸め、切り詰め、自動補正を行わない。
根拠資料にない入力制約は追加しない。

すべてのJobControl RPCで、メーカー応答の`status`を`StatusCode`として公開する。
`timestamp`は`int | None`とし、メーカー応答に存在しない場合は`None`とする。

## JobStart

- Pythonメソッド: `start_job`
- gRPC RPC: `JobStart`

### 入力

| 引数 | 公開Python型 | 必須性 | 既定値・制約 |
|---|---|---|---|
| `job_name` | `str` | 必須 | 開始するジョブ名称 |
| `line_no` | `int` | 任意 | `0`。省略時はジョブの先頭行から開始する |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

`job_name`の形式・長さは資料に定義がないため、Pythonの型が`str`であること以外の制約を追加しない。
`line_no`の許容範囲は資料に具体的な範囲がないため、クライアントで範囲検証しない。
整数引数はboolを除くPython整数として検証する。
コントローラーが`line_no`を検証し、範囲外の場合は`STATUS_LINE_NO_OUTRANGE`を返す。

### 出力

戻り値は`JobStartResponse`とする。

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |

## WaitForJobEnd

- Pythonメソッド: `wait_for_job_end`
- gRPC RPC: `WaitForJobEnd`

### 入力

| 引数 | 公開Python型 | 必須性 | 既定値・制約 |
|---|---|---|---|
| `task_no` | `int` | 必須 | タスク番号 |
| `wait_time` | `int` | 任意 | `-1`。無期限待機 |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

`task_no`の許容範囲は資料に設定値の具体範囲がないため、クライアントで範囲検証しない。
コントローラーが範囲を検証し、範囲外の場合は`STATUS_TASK_NO_OUTRANGE`を返す。

マニュアル由来資料は`wait_time`の範囲を`0～32767`と記載する。
また、`-1`は無期限待機として扱う。
クライアントは`-1`または`0～32767`を許可し、それ以外は送信前に
`YNXValidationError`へする。`-1`以外の負数は許可しない。boolは整数として受け付けない。

`timeout`は通信待ち上限を表し、コントローラーへの待ち時間である`wait_time`とは別の引数である。

### 出力

戻り値は`WaitForJobEndResponse`とする。

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |

## JobStart status一覧

protobufに定義されたJobStartの全statusを公開する。

| 名前 | 値 |
|---|---:|
| `STATUS_UNSPECIFIED` | 0 |
| `STATUS_SUCCESS` | 1 |
| `STATUS_UNKNOWN_ERROR` | 2 |
| `STATUS_ROBOT_MOVING` | 3 |
| `STATUS_HOLD_STATUS` | 4 |
| `STATUS_ALARM_OCCUR` | 5 |
| `STATUS_SERVO_OFF_STATUS` | 6 |
| `STATUS_HOME_POS_UNSETUP` | 7 |
| `STATUS_ABSO_OVER` | 8 |
| `STATUS_JOB_NOT_FOUND` | 9 |
| `STATUS_AXIS_LIMIT_FUNC_DISABLE` | 10 |
| `STATUS_ROBOT_MOTION_AREA_LIMIT_DISABLE` | 11 |
| `STATUS_TOOL_ANGLE_MONITOR_FUNC_DISABLE` | 12 |
| `STATUS_TOOL_CHANGE_MONITOR_FUNC_DISABLE` | 13 |
| `STATUS_COAST_DISTANCE_UNSETUP` | 14 |
| `STATUS_FSU_FLASH_RESET` | 15 |
| `STATUS_PFL_BUSY` | 16 |
| `STATUS_LINE_NO_OUTRANGE` | 17 |

## WaitForJobEnd status一覧

protobufに定義されたWaitForJobEndの全statusを公開する。

| 名前 | 値 |
|---|---:|
| `STATUS_UNSPECIFIED` | 0 |
| `STATUS_SUCCESS` | 1 |
| `STATUS_UNKNOWN_ERROR` | 2 |
| `STATUS_HOLD_STATUS` | 3 |
| `STATUS_ALARM_OCCUR` | 4 |
| `STATUS_SERVO_OFF_STATUS` | 5 |
| `STATUS_TIMEOUT` | 6 |
| `STATUS_WAIT_TIME_OUTRANGE` | 7 |
| `STATUS_TASK_NO_OUTRANGE` | 8 |
| `STATUS_JOB_NOT_BUSY` | 9 |
| `STATUS_NUMBER_OF_JOB_WAIT_REQUESTS_OVER` | 10 |
| `STATUS_SUSPEND` | 11 |

未知のstatus値も`StatusCode`として公開する。

## 受け入れ条件

- `start_job(job_name, line_no=0)`が`JobStartRequest`へ変換される。
- `wait_for_job_end(task_no, wait_time=-1)`が`WaitForJobEndRequest`へ変換される。
- 省略時の`line_no`は`0`、省略時の`wait_time`は`-1`である。
- `job_name`と`line_no`を型不一致としてRPC送信前に拒否する。
- `task_no`は必須であり、型不一致をRPC送信前に拒否する。
- `task_no`の許容範囲は検証せず、コントローラーへ渡す。
- `task_no`、`line_no`、`wait_time`はboolを除く整数として検証する。
- `wait_time=-1`または`0～32767`を受け付け、それ以外の負数を含む範囲外を拒否する。
- `line_no`の範囲は検証せず、コントローラーの`STATUS_LINE_NO_OUTRANGE`を通常レスポンスとして返す。
- コントローラーstatus失敗は通常レスポンスとして保持する。
- gRPC接続・通信・タイムアウト失敗は`YNXTransportError`とする。
- 入力検証失敗は`YNXValidationError`とする。
- 全JobStart/WaitForJobEnd statusを公開し、未知のstatusも数値とメーカー名を保持する。
- ジョブ開始と完了待ちを結合したワークフローAPIは追加しない。

## 参照資料

- [リファレンスマニュアル](../../HW2481228_service_markdown/リファレンスマニュアル.md)のJobControlServiceとリンク先データ定義、原本p.61～64
- `src/gen/job_control_pb2.py`
- `src/gen/job_control_pb2_grpc.py`

