# 中レイヤAPIガイド

`YNXClient`はYAML設定と低レイヤ接続を使うPython APIです。全メソッドの一覧を以下に示します。引数の制約・応答詳細および受け入れ条件は各機能からリンクする契約を参照してください。以下の操作のうち書き込みや制御は装置状態を変え得ます。

中レイヤAPIを使う実機確認スクリプトは、公開メソッドを`main()`から直接呼び、返却された失敗statusも表示して続行します。APIの入力・設定検証は重複せず、例外時の安全停止と終了処理を維持します。分類・配置・受け入れ条件は[サービス実機確認スクリプト仕様](./service-device-check-spec.md#srctest_client確認スクリプト共通規約)を参照してください。

## 公開メソッド一覧

| 機能 | メソッド | 用途・結果 |
|---|---|---|
| 接続管理 | `close()` | 共有接続を終了 |
| サーボ | `servo_on()`, `servo_off()` | サーボ制御。`status, timestamp` |
| ジョブ | `start_job(job_name, line_no=None)`<br>`wait_job_end(task_no=None, wait_time=None, timeout=None)` | `start_job`: ジョブ開始。`line_no`省略時は設定値（既定`0`）。成功時`(status, timestamp)`<br>`wait_job_end`: ジョブ完了待ち。`task_no`と`wait_time`は省略時に設定値を使用（既定`0`、`-1`）。成功時`(status, timestamp)` |
| Alarm | `read_alarm_error(timeout=None)`, `clear_alarm_error(timeout=None)` | アラーム・エラーの取得と消去 |
| IO | `read_io_value(addresses, timeout=None)`, `read_io_value_stream(addresses, rate=None, timeout=None)`, `write_io_value(...)` | IO値の取得・監視・書き込み |
| スカラー変数 | `read_{b,i,d,r,s}_value`, `read_{b,i,d,r,s}_value_stream`, `write_{b,i,d,r,s}_value` | 型別の取得・監視・書き込み |
| ロボット位置変数 | `read_p_value`, `read_p_value_stream`, `write_p_value_pulse`, `write_p_value_base`, `write_p_value_robot`, `write_p_value_user`, `write_p_value_tool` | P変数の取得・監視と位置型別書き込み |
| 増分移動 | `start_increment_move(group_no=None, task_no=None, timeout=None)`<br>`set_increment_move_pulse`, `set_increment_move_angle`, `set_increment_move_base`, `set_increment_move_robot`<br>`stop_increment_move(timeout=None)` | `start_increment_move`: 単一グループの増分移動を開始。成功時`(status, timestamp, task_no)`<br>各`set_increment_move_*`: 指定位置型の増分移動量を設定。成功時`(status, timestamp)`<br>`stop_increment_move`: 保持したタスクを停止。成功時`(status, timestamp)` |
| Monitor | `read_pulse`, `read_axes_pos`, `read_cartesian_pos`, `read_feedback_pulse`, `read_feedback_axes_pos`, `read_feedback_cartesian_pos`, `read_feedback_torque` と各`_stream` | 指令・フィードバック位置とフィードバックトルクの単発・ストリーム取得 |

`{b,i,d,r,s}`はそれぞれ独立したメソッド名を表します。引数、応答属性と失敗時の挙動は[中レイヤ契約](contracts/ynx-lib-api.md#alarmio変数)を参照してください。

**破壊的変更:** 中レイヤの`get_robot_pos_variable`は`read_p_value`、`set_robot_pos_{pulse,base,robot,user,tool}`は`write_p_value_{pulse,base,robot,user,tool}`、`get_feedback_cartesian_pos[_stream]`は`read_feedback_cartesian_pos[_stream]`に置換します。旧中レイヤ名は残しません。低レイヤのget/set名は変更しません。

## クライアント共有と終了

`ynx_lib`パッケージとコントローラーへの接続が利用できる環境で実行します。`configs/ynx.yaml`のロボット・監視設定は設備に合わせて確認してください。

```python
from ynx_lib import YNXClient

client = YNXClient("configs/ynx.yaml")
try:
    response = client.read_feedback_cartesian_pos()
    print(response.status.code, response.timestamp, response.position)
finally:
    client.close()
```

アプリケーションの起動側が`YNXClient`を一度生成し、各機能に同じインスタンスを渡して共有し、所有者が終了時に`close()`します。初期化は設定を読み込んで接続しますが、サーボONやモード変更等は行いません。`close()`は繰り返せますが、サーボOFFは行いません。`YNXClient`自体は`with`非対応です。終了後の操作の成功や例外型は保証されません。

接続・共有・終了の契約は[YNXClient中レイヤ共通契約](contracts/ynx-lib-api.md#今回のynxclient中レイヤ)、設定は[YAML設定](#yaml設定)を参照してください。

## サーボ

`servo_on()`はREMOTE、アラーム・エラー、および設定されたIO条件を確認してから要求します。確認後の状態変化を防ぐインターロックではありません。設備と周辺の安全を確認して使用してください。`servo_off()`は明示的に呼び出します。

設定項目は[`servo`設定](#サーボ設定)（`remote_poll_interval_seconds`、`remote_wait_timeout_seconds`、`io_conditions`）です。詳細な動作、戻り値、エラーと受け入れ条件は[サーボON/OFF契約](contracts/ynx-lib-api.md#サーボonoff)を参照してください。

## ジョブ

`start_job`で開始し、`wait_job_end`で完了を待ちます。同じクライアントで逐次呼び出す場合、開始成功応答からwait RPC開始まで最低300ms空けます。`wait_job_end`のstatus code 9は通常応答ですが、指定ジョブの正常終了を保証しません。

`start_job`は[`rpc_timeout_seconds`設定](#共通設定)を使います。`start_job`の`line_no`と`wait_job_end`の`task_no`、`wait_time`は、省略または`None`の場合に[ジョブ設定](#ジョブ設定)を使い、明示値はYAMLより優先します。`wait_job_end`の`timeout=None`は無期限で、YAMLの通信timeout設定を使いません。既存のwait_time/timeout/300ms/status code 9の扱いを維持します。引数・戻り値・制約・エラーと受け入れ条件は[ジョブ開始・完了待ち契約](contracts/ynx-lib-api.md#ジョブ開始完了待ち)および[低レイヤJobControl契約](contracts/ynx-job-api.md)を参照してください。

## Alarm・IO・変数

Alarmの取得・消去、IOの読み書き、B/I/D/R/SおよびP変数の読み書きを提供します。IO取得の値は単一アドレスでもリストです。IO書き込みは`client.write_io_value(10010, 1)`または`client.write_io_value([(10010, 1), (10011, 0)])`の形式を使います。複数値とアドレスの対応順は保証しません。IOアドレスをYAML名に対応させません。

P変数の書き込みは`no, position`を位置引数とし、位置型別のキーワード専用オプションと[`robot`設定](#ロボット共通設定)を使用します。P取得は`position`と`info`を保持します。BasePos・StationPosとAlarm setの中レイヤは設けません。詳細は[中レイヤ契約](contracts/ynx-lib-api.md#alarmio変数)と[ロボット位置変数の書き込み](contracts/ynx-lib-api.md#ロボット位置変数の書き込み)を参照してください。

## 増分移動

Start成功時のタスク番号を保持し、Setは明示した番号を優先し、未指定なら保持値を使います。Stopは保持値を使い、成功時に消去します。失敗時は保持値を変更せず、番号が必要なのにない場合は`YNXError`です。外部操作や低レイヤによる状態変化は追跡しません。同じクライアントは逐次利用してください。サーボ操作は自動実行しません。

増分移動setterの位置引数は`position`です。共通設定は[`robot`設定](#ロボット共通設定)、増分移動固有の設定は[`increment_move_set`設定](#増分移動設定)を参照してください。単一グループAPIの引数、位置データ、設定互換性、エラーと受け入れ条件は[増分移動簡易API契約](contracts/ynx-increment-move-api.md#ynxclient増分移動set簡易api)を参照してください。

<a id="フィードバック位置の監視"></a>
## Monitor位置・トルクの監視

Monitor全7種類の単発・ストリームを提供します。すべての引数はキーワード専用で、明示値がYAML設定値に優先します。既存のフィードバック直交位置2 APIの互換性を維持します。

全操作に`robot.group_no`、直交にはさらに`robot.tool_no`と`monitor.pos_type`、USER/TOOLには`robot.frame_aux_no`、トルクには`monitor.unit_type`が必要です。各値は対応引数でも指定できます。関係ない設定は使用・検証しません。

応答は低レイヤのNamedTuple形状と失敗statusを保持します。設定の不足・不正は`YNXError`、不正な明示引数は`YNXValidationError`です。単発通信失敗は`YNXError`、ストリーム通信失敗は`YNXTransportError`です。`timeout=None`は単発では`rpc_timeout_seconds`、ストリームでは無期限です。

共通設定は[`robot`設定](#ロボット共通設定)、監視固有値は[`monitor`設定](#監視設定)を参照してください。全メソッドの引数、出力、エラーと受け入れ条件は[Monitor中レイヤ契約](contracts/ynx-lib-api.md#monitor位置トルクの取得監視)、低レイヤ詳細は[Monitor契約](contracts/ynx-monitor-api.md)を参照してください。

```python
# clientは開いたYNXClient。ストリームだけがwithに対応する。
with client.read_feedback_cartesian_pos_stream() as stream:
    for sample in stream:
        print(sample.status.code, sample.position)
        break
```

## 低レイヤサービスへのアクセス

次の属性は同じ接続のサービスを直接公開します。直接呼び出しは中レイヤの事前確認やtimeout既定値を通らず、[低レイヤガイド](low-level-api.md)と各契約に従います。

| 中レイヤ | 低レイヤ | 中レイヤ | 低レイヤ |
|---|---|---|---|
| `alarms_service` | `alarms` | `io_service` | `io` |
| `jobs_service` | `jobs` | `mode_service` | `mode` |
| `monitor_service` | `monitor` | `motion_service` | `motion` |
| `servo_service` | `servo` | `increment_service` | `increment` |
| `target_service` | `target` | `variables_service` | `variables` |
| `system_service` | `system` | | |

## YAML設定

設定ファイルはUTF-8のYAMLマップです。実例は[configs/ynx.yaml](../configs/ynx.yaml)を参照してください。重複キーはエラーです。以下は使用する全項目です。

### 共通設定

| キー | 型・用途・省略時 |
|---|---|
| `rpc_timeout_seconds` | 必須。有限の正の数値、RPC通信timeout秒 |

### ジョブ設定

| キー | 型・用途・省略時 |
|---|---|
| `job` | 任意マップ |
| `job.line_no` | 任意の整数。`start_job`の開始行番号既定値。省略時`0` |
| `job.task_no` | 任意の整数。`wait_job_end`のタスク番号既定値。省略時`0` |
| `job.wait_time` | 任意の整数。`wait_job_end`のコントローラー待ち時間既定値。`-1`または`0～32767`。省略時`-1` |

各設定を省略した場合、および`job`セクションがない従来のYAMLでは、既定値`line_no=0`、`task_no=0`、`wait_time=-1`を使います。各対応引数を省略または`None`にするとYAML値（未設定なら既定値）を使い、明示値はYAML値に優先します。`job`はマップで指定し、設定値のboolを含む非整数と`job.wait_time`の範囲外値は初期化時の設定エラーです。`job.wait_time`は`-1`または`0～32767`に限ります。`line_no`と`task_no`に低レイヤ契約を超える数値範囲の検証は追加しません。明示引数の型・範囲エラーは[低レイヤJobControl契約](contracts/ynx-job-api.md)に従い、低レイヤの`task_no`は従来どおり必須です。

設定値の入力検証・既定値の詳細は[ジョブ開始・完了待ち契約](contracts/ynx-lib-api.md#ジョブ開始完了待ち)を参照してください。

### サーボ設定

サーボ操作の契約は[サーボ](#サーボ)を参照してください。

| キー | 型・用途・省略時 |
|---|---|
| `servo` | 必須マップ |
| `servo.remote_poll_interval_seconds` | 必須。有限の正の数値、REMOTE再確認間隔秒 |
| `servo.remote_wait_timeout_seconds` | 任意。有限の正の秒数。省略時、REMOTEでなければ即時エラー |
| `servo.io_conditions` | 任意のアドレス→期待値マップ。省略・空ならIO確認なし。アドレスは[IO契約](contracts/ynx-io-api.md)の取得可能な整数、値は0〜4294967295の整数 |

### ロボット共通設定

`robot`は位置変数・増分移動・監視で用途に応じて共通設定として使用します。必要な場合の具体的な動作は各機能の契約を参照してください。

| キー | 型・用途・省略時 |
|---|---|
| `robot` | 任意の共通設定マップ |
| `robot.group_no` | 制御グループ番号。監視ではint32、増分Startは0〜31、増分Setはuint32 |
| `robot.tool_no` | ツール番号。位置変数・監視ではint32、増分Setではuint32 |
| `robot.frame_aux_no` | 補助座標フレーム番号。省略・`null`は未設定。位置変数・監視ではint32、増分Setではuint32 |
| `robot.use_redundant_axis` | 直交位置の冗長軸使用有無、bool |
| `robot.aux` | 冗長軸値、intまたはfloat（bool不可）。省略・`null`は未設定 |
| `robot.pos_config` | 直交姿勢のマップ。以下の8項目 |
| `robot.pos_config.side` | `UNSPECIFIED`, `FRONT`, `BACK`のいずれか |
| `robot.pos_config.elbow` | `UNSPECIFIED`, `UPPER`, `LOWER`のいずれか |
| `robot.pos_config.flip` | `UNSPECIFIED`, `FLIP`, `NO_FLIP`のいずれか |
| `robot.pos_config.r180`, `t180`, `s180` | 各々`UNSPECIFIED`, `LESS_THAN_180`, `GREATER_THAN_OR_EQUAL_180`のいずれか |
| `robot.pos_config.ex1`, `ex2` | 各々bool |

共通設定は新規には`robot`に記載します。旧`robot_pos_variable`および`increment_move_set`の共通キー（`group_no`, `tool_no`, `frame_aux_no`, `use_redundant_axis`, `aux`, `pos_config`）もフォールバックとして読みます。新旧または旧セクション同士で同じキーの型か値が異なれば初期化時エラーです。ただし`aux`の等しいintとfloatは同値です。`pos_config`は項目単位でマージし、同一項目の型・値の競合を拒否します。`frame_aux_no`と`aux`の`null`は未設定として無視します。呼び出し時上書きでは設定間の競合を解消できません。

対象メソッドでは明示引数がYAMLより優先し、`None`なら設定値を使います。`pos_config`は指定項目だけ上書きします。必要な設定がなければ該当呼び出し時にエラーとなり、ロボット設定の型や範囲も主に使用時に検証されます。直交setterでは姿勢8項目が必要です。冗長軸無効時は`aux=0.0`を送り、呼び出し引数でのaux指定を拒否します。有効時は設定または引数にintまたはfloatのauxが必要です。PULSEと増分ANGLEには直交姿勢・auxを適用しません。位置変数のUSER、監視のUSER/TOOLではフレーム番号が必須です。

### 増分移動設定

詳細は[増分移動](#増分移動)および[増分移動簡易API契約](contracts/ynx-increment-move-api.md#ynxclient増分移動set簡易api)を参照してください。

| キー | 型・用途・省略時 |
|---|---|
| `increment_move_set` | 任意マップ |
| `increment_move_set.operation_timeout` | 増分Setでコントローラーへ渡すint32。通信timeoutとは別で、単位は規定しない |

### 監視設定

詳細は[Monitor位置・トルクの監視](#monitor位置トルクの監視)を参照してください。

| キー | 型・用途・省略時 |
|---|---|
| `monitor` | 任意マップ |
| `monitor.pos_type` | 直交監視時に`pos_type`引数を省略する場合は必須。監視座標の`PositionType`名。`UNSPECIFIED`, `PULSE`, `ANGLE`, `BASE`, `ROBOT`, `USER`, `TOOL` |
| `monitor.stream_rate_hz` | ストリームレート。有限のintまたはfloat、float32範囲内かつ250Hz以下。未設定なら20Hz |
| `monitor.unit_type` | トルク監視時に`unit_type`引数を省略する場合は必須。`NM`, `KGF_CM`, `UNSPECIFIED`のenum名文字列。実機確認用は`NM` |

`pos_type`と`unit_type`は対応enumまたは整数の引数で上書きできます。`rate`引数は`monitor.stream_rate_hz`を上書きします。`unit_type`のない旧YAMLも非トルクAPIでは従来どおり使えます。詳細は[Monitor中レイヤ契約](contracts/ynx-lib-api.md#monitor位置トルクの取得監視)を参照してください。

### IO・変数ストリーム設定

任意の`io.stream_rate_hz`、`variable.stream_rate_hz`を各サービスのストリームに使用します。未指定時はそれぞれ20Hz、呼び出し時の`rate`が優先です。型・範囲は対応する[IO](contracts/ynx-io-api.md)・[Variable](contracts/ynx-variable-api.md)契約に従います。

## timeout、エラー、ストリーム

- 通常の中レイヤ単発RPCでは`timeout=None`にYAMLの`rpc_timeout_seconds`を使い、明示値はその呼び出しだけに適用します。`start_job`やサーボ操作もYAML値を使います。
- `wait_job_end`と監視・IO・変数ストリームの`timeout=None`は無期限で、YAML値を使いません。`wait_time`と`operation_timeout`はgRPC通信timeoutとは別です。
- 単一低レイヤ操作の失敗statusは受信データとともに返します。`servo_off`も同様です。`servo_on`、ジョブ、増分移動の例外動作は各契約どおり維持します。通信失敗は例外で、応答を捏造しません。自動再試行しません。
- ストリームは各応答の失敗statusも返し、通信失敗は低レイヤの例外です。反復、`cancel()`、`with`に対応し、`with`終了時にキャンセルされます。利用中はクライアントを閉じず、ストリームを終了してから閉じてください。

[README](../README.md) · [低レイヤ](low-level-api.md)
