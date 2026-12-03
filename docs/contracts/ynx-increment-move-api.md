# IncrementMove API契約

共通の応答型、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](../low-level-response-interface-spec.md)に従う。

## 対象と利用形態

- 対象は`ynx_lib`のPythonライブラリAPIであり、公開先は`client.increment`。
- 対象gRPCサービスは`IncrementMoveService`、対象RPCは`StartIncrementMove`、`StopIncrementMove`、`SetIncrementMove`。
- `IncrementMoveBufferService`、フロントエンド、独立したHTTP/APIサーバー、IncrementManager連携は対象外。
- フロントエンド: 不要。バックエンド/API: 独立したバックエンドAPIは不要。Python gRPCクライアントAPIを提供する。
- AI開発: 対象外。
- 既存の旧IncrementMove API形状との互換性は設けない。
- 低レイヤー実装時に延期した`client.increment`への接続は、[今回のRCSClient統合](./ynx-lib-api.md#今回のrcsclient統合)で行う。

増分移動は、同一コントローラー上の複数制御グループを扱う。protobuf型は公開せず、パッケージ独自型へ変換する。

## 共通規約

- 各RPCはRPC固有のレスポンス型を返す。全レスポンスは`status: StatusCode`と`timestamp: int | None`を直接持ち、Startのレスポンスはさらに`task_no: int`を持つ。
- コントローラーのstatusが失敗を表す場合も例外にせず、レスポンスの`StatusCode`として返す。Startではstatus失敗時もメーカー応答の`task_no`を返す。
- gRPC通信・タイムアウト失敗は`YNXTransportError`、入力検証失敗は`YNXValidationError`とする。
- `timeout: float | None = None`はgRPC通信のtimeoutであり、コントローラーに渡す`operation_timeout`とは別である。省略時はgRPC呼び出しに`None`を渡す。
- 入力を暗黙変換・丸め・切り詰め・自動補正しない。protobufフィールドの型・範囲と、以下に明記した制約のみを検証する。根拠のない値域や要素数制限を追加しない。

## StartIncrementMove

- Pythonメソッド: `start_increment_move`
- gRPC RPC: `IncrementMoveService.StartIncrementMove`
- 引数: `start_increment_move(control_group_bit: int = 1, task_no: int | None = None, timeout: float | None = None)`

| 引数 | protobufフィールド | 制約・動作 |
|---|---|---|
| `control_group_bit` | `uint32` | 制御対象グループをビットで指定する。bit 0はグループ0、bit 1はグループ1。既定値は1。 |
| `task_no` | `int32`, optional | `None`の場合はメーカーが自動決定する。指定値はそのまま送る。 |
| `timeout` | gRPC通信timeout | コントローラーのリクエストフィールドではない。 |

戻り値は`StartIncrementMoveResponse`。`status`、`timestamp`、メーカー応答の`task_no`を持つ。statusが失敗でも`task_no`を保持する。

## StopIncrementMove

- Pythonメソッド: `stop_increment_move`
- gRPC RPC: `IncrementMoveService.StopIncrementMove`
- 引数: `stop_increment_move(task_no: int, timeout: float | None = None)`

| 引数 | protobufフィールド | 制約・動作 |
|---|---|---|
| `task_no` | `int32` | StartIncrementMoveで得たタスク番号を指定する。 |
| `timeout` | gRPC通信timeout | コントローラーのリクエストフィールドではない。 |

戻り値は`StopIncrementMoveResponse`。`status`と`timestamp`を持つ。

## SetIncrementMove

- Pythonメソッド: `set_increment_move`
- gRPC RPC: `IncrementMoveService.SetIncrementMove`
- 引数: `set_increment_move(task_no: int, operation_timeout: int, requests: list[IncrementMoveGroup], timeout: float | None = None)`

| 引数 | protobufフィールド | 制約・動作 |
|---|---|---|
| `task_no` | `int32` | 増分移動タスク番号。 |
| `operation_timeout` | `int32` (`SetIncrementMoveRequest.timeout`) | 必須。単位は推測せず、値をそのまま渡す。 |
| `requests` | `repeated IncrementMoveGroupRequest` | 制御グループごとの要求。空リストと重複する`group_no`はクライアントで拒否せず、コントローラーへ渡す。 |
| `timeout` | gRPC通信timeout | コントローラーの`operation_timeout`とは別。 |

`IncrementMoveGroup`は次の属性を持つパッケージ独自型とする。

| 属性 | 型 | protobuf対応・制約 |
|---|---|---|
| `group_no` | `int` | `uint32`。制御グループ番号。 |
| `tool_no` | `int` | `uint32`。ツール番号。 |
| `position_type` | `PositionType` | `PULSE`、`ANGLE`、`BASE`、`ROBOT`、`USER`を受け付ける。`UNSPECIFIED`および`TOOL`は本RPCの位置フィールドに対応しないため受け付けない。 |
| `position_data` | `PulsePos \| AxesPos \| CartesianPos` | `position_type`に対応する既存位置型を指定する。 |
| `frame_aux_no` | `int \| None` | `uint32`, optional。`position_type`が`USER`の場合は必須。 |

`position_type`はprotobufの独立フィールドではなく、`IncrementMoveGroupRequest`の`pos` oneofに設定する位置フィールドを選ぶ。対応は`PULSE`→`pulse: PulsePos`、`ANGLE`→`angle: AxesPos`、`BASE`→`base: CartesianPos`、`ROBOT`→`robot: CartesianPos`、`USER`→`user: CartesianPos`とする。`PulsePos.pos`と`AxesPos.pos`をそれぞれ対応するprotobufの`pos`へ渡す。`CartesianPos.pos`の6要素`[x, y, z, rx, ry, rz]`は`Frame.point`と`Frame.orient`へ展開し、`aux`と`pos_config`も対応するprotobufフィールドへ渡す。

位置種別とデータ型が一致しない場合、および位置種別または位置データが未指定の場合は、RPC送信前に`YNXValidationError`とする。ユーザー位置の`frame_aux_no`未指定もRPC送信前に拒否する。その他のフレーム種別で`frame_aux_no`を必須化しない。

`sync`は今回の公開入力に含めず、同期機能は実装しない。

- **将来のToDo:** `sync`による同期機能を実装する。

戻り値は`SetIncrementMoveResponse`。`status`と`timestamp`を持つ。

## 入力検証と応答

- `control_group_bit`、`group_no`、`tool_no`、設定された`frame_aux_no`はprotobufの`uint32`、`task_no`と`operation_timeout`は`int32`として検証する。
- 位置データは既存の`PulsePos`、`AxesPos`、`CartesianPos`を使用し、protobuf位置フィールドへ対応づける。マニュアルに記載のない軸数や値域を追加制限しない。
- 各レスポンスの`status`は共通の`StatusCode`（メーカーstatus番号と名称）、`timestamp`は`int | None`とする。Set/Stopのメーカーstatus失敗もレスポンスとして返す。
- メーカーstatusの名称・番号は[リファレンスマニュアルのIncrementMove status定義](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-48-SetIncrementMoveResponse.Status)を根拠とし、未知のstatusも共通契約どおり番号と名称を保持する。
- 未知のstatus名は`UNKNOWN_STATUS_<番号>`とする。

## 受け入れ条件

- `client.increment`から上記3メソッドを利用でき、それぞれ独自レスポンス型を返す。レスポンスに汎用`value`属性やprotobuf型を公開しない。
- 各RPCの正常応答、コントローラーstatus失敗、gRPC通信失敗が、共通規約どおり処理される。Startのstatus失敗でもメーカーの`task_no`を返す。
- 型・protobuf範囲および位置種別と位置データの対応を検証し、不正入力をRPC送信前に`YNXValidationError`で拒否する。
- Setで空の`requests`と重複`group_no`をクライアント側で拒否せず、複数グループを一回のRPCで送信する。
- `operation_timeout`を必須int32としてそのままRPCへ渡し、`timeout`は別のgRPC通信timeoutとして渡す。
- 同期入力を公開・実装しないことを確認する。
- モックテストでRPC正常系、入力検証、status失敗、通信失敗、複数グループ送信、同期未対応を確認する。
- 手動実機受入は安全な環境で、単一グループのStart→Set→Stopを確認する。

## 参照資料

- [リファレンスマニュアル](../../HW2481228_service_markdown/リファレンスマニュアル.md) §7.1–7.2、§10.3.8–10.3.9、§10.3.24–10.3.27、§10.3.30–10.3.31、§10.3.48–10.3.51、§10.3.53–10.3.59、§10.3.66
- [Python API共通契約](./ynx-lib-api.md)
- [パッケージ共通仕様](../ynx_lib-package-spec.md)の入力検証、共通型、timeoutおよび低レベルAPI規約
- 生成protobufとgRPC stub: [`motion_api_pb2.py`](../../src/gen/motion_api_pb2.py)、[`motion_api_pb2_grpc.py`](../../src/gen/motion_api_pb2_grpc.py)
- 既存位置型: [`position.py`](../../src/client/types/position.py)
- 共通型・例外: [`common.py`](../../src/client/types/common.py)、[`exceptions.py`](../../src/client/exceptions.py)
