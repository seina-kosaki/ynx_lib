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
単一の論理データは独自型の属性として公開し、その型から必要な値を直接取得できるようにする。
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
