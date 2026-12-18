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

角度・直交位置とauxのint/float入力、変換、拒否条件は[TargetControl契約](./ynx-target-control-api.md#位置属性型と検証)に従う。PULSEは従来どおりint32のみ。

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

## YNXClient増分移動Set簡易API

この節は`YNXClient`から単一制御グループのStart・Set・Stopを呼び出す簡易APIを定める。サーボ操作は自動実行しない。低レベルの`client.increment`契約と複数グループSet機能は変更しない。

`start_increment_move(group_no=None, task_no=None, timeout=None)`は、`group_no`に指定した0〜31のグループのビットをStartに渡す。省略時は共通`robot.group_no`を使う。`task_no`は省略時にコントローラーが決定し、指定時はその値を送る。成功応答の`task_no`をインスタンス内に保持し、`status, timestamp, task_no`のNamedTupleを返す。失敗時は保持値を変更しない。

`stop_increment_move(timeout=None)`は保持した`task_no`でStopし、成功時に保持値を`None`にして`(status, timestamp)`を返す。失敗時は保持値を変更しない。保持値がない場合は`YNXError`とする。

Setの`task_no`は任意のキーワード引数とし、指定時はその値を使い、省略時は保持値を使う。どちらもない場合は`YNXError`とする。明示指定時はこのクライアントでStartしていなくても送信する。二重Startやグループ不一致などを状態によって禁止せず、コントローラーの応答を利用者が確認する。低レベルAPIや外部操作による状態変化は追跡しない。同じクライアントは逐次利用する。従来の`task_no`を先頭位置引数とするSet呼び出しとの互換性はない。

| 公開メソッド | 位置型 | 位置データ |
|---|---|---|
| `set_increment_move_pulse` | `PULSE` | `list[int]`（protobuf `int32`の範囲） |
| `set_increment_move_angle` | `ANGLE` | intまたはfloatのリスト |
| `set_increment_move_base` | `BASE` | intまたはfloatの6要素 `[x, y, z, rx, ry, rz]` |
| `set_increment_move_robot` | `ROBOT` | intまたはfloatの6要素 `[x, y, z, rx, ry, rz]` |

各メソッドは`position`（移動量）と任意の`task_no`を受け取る。`position_type`はメソッドごとに決まり、引数には公開しない。各呼び出しで1件の`IncrementMoveGroup`を作り、共通設定`robot.group_no`、`robot.tool_no`、API固有設定`increment_move_set.operation_timeout`とともに低レベル`set_increment_move`へ渡す。`USER`はこの簡易APIの対象外。PULSE・ANGLEは低レベルの対応位置型に変換し、BASE・ROBOTは低レベルのCartesian位置型に変換する。

公開シグネチャは次のとおり。`None`の設定上書き値はYAML設定を使い、`timeout=None`は`rpc_timeout_seconds`を使う。

```python
set_increment_move_pulse(
    position: list[int], *, task_no: int | None = None,
    group_no: int | None = None, tool_no: int | None = None,
    operation_timeout: int | None = None, frame_aux_no: int | None = None,
    timeout: float | None = None,
)
set_increment_move_angle(
    position: list[float], *, task_no: int | None = None,
    group_no: int | None = None, tool_no: int | None = None,
    operation_timeout: int | None = None, frame_aux_no: int | None = None,
    timeout: float | None = None,
)
set_increment_move_base(
    position: list[float], *, task_no: int | None = None,
    group_no: int | None = None, tool_no: int | None = None,
    operation_timeout: int | None = None, use_redundant_axis: bool | None = None,
    aux: float | None = None, pos_config: dict[str, str | bool] | None = None,
    frame_aux_no: int | None = None, timeout: float | None = None,
)
set_increment_move_robot(
    position: list[float], *, task_no: int | None = None,
    group_no: int | None = None, tool_no: int | None = None,
    operation_timeout: int | None = None, use_redundant_axis: bool | None = None,
    aux: float | None = None, pos_config: dict[str, str | bool] | None = None,
    frame_aux_no: int | None = None, timeout: float | None = None,
)
```

共通のロボット設定は`robot`セクション、増分移動固有の設定は`increment_move_set`セクションに分ける。

```yaml
robot:
  group_no: 0
  tool_no: 0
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
increment_move_set:
  operation_timeout: 1000
```

設定は`YNXClient`初期化時に読み込み、メソッドのキーワード引数で呼び出し単位に上書きできる。`group_no`、`tool_no`、`use_redundant_axis`、`aux`および`pos_config`は共通`robot`設定を既定値として使う。`operation_timeout`は`increment_move_set`で設定する。`pos_config`は辞書による部分上書きを受け付け、残りの項目には共通YAML値を使う。`frame_aux_no`は共通`robot`設定または必要な呼び出し引数から解決する。`timeout`はgRPC通信timeoutの呼び出し時上書きであり、未指定なら既存の`rpc_timeout_seconds`を使う。

`use_redundant_axis`と`aux`の挙動はロボット位置変数APIと共通とする。冗長軸を使用しない場合はauxに`0.0`を送り、呼び出し時の`aux`指定は拒否する。冗長軸を使用する場合は共通YAMLまたは引数のfloat auxを使う。姿勢の既定値は共通`robot.pos_config`を使う。PULSEとANGLEには直交位置用の`aux`・`pos_config`を適用しない。`frame_aux_no`は要求に含められるoptional値であり、USERを公開しないことを理由に他の型へ追加必須条件を設けない。

従来の`robot_pos_variable`と`increment_move_set`にある共通キーは移行用フォールバックとして読み取る。共通`robot`値と旧キーが双方にある場合、値が一致すれば受理し、不一致なら初期化時エラーとする。旧セクション同士の同名キーも同様に値の不一致をエラーとする。`pos_config`は項目単位にマージし、同じ項目の不一致はエラーとする。設定値の型・範囲は該当APIの呼び出し時に検証する。共通値の競合は呼び出し時の上書きでは解消しない。

設定不足・不正は初期化時に既存機能を妨げず、該当Setメソッド呼び出し時に`YNXError`で通知する。呼び出し入力の不正は送信前に`YNXValidationError`で通知する。位置データの型・範囲は低レベル契約に従い、PULSE・ANGLEに追加の軸数制限を設けない。BASE・ROBOTは合意済みの6要素を受け付ける。`operation_timeout`は低レベルの`int32`値をそのまま渡し、単位は定めない。

SetとStopは成功時に`status, timestamp`のNamedTupleを返す。Start・Set・Stopのコントローラー失敗statusと通信失敗は既存中レイヤと同様に`YNXError`で通知する。通信失敗時は書き込み結果または移動状態が不明な可能性を通知する。いずれの失敗も自動再試行しない。

受け入れ条件:

- 実機を使わないモックで4メソッドの位置型、要求データ、低レベルRPC引数と戻り値を確認する。
- 共通設定既定値、呼び出し時上書き、`pos_config`部分上書き、旧YAMLのフォールバックと共通設定競合、入力型・範囲、設定不足・不正時に当該呼び出しだけが失敗することを確認する。
- 成功、失敗status、通信失敗、通信timeout上書き、および再試行しないことを確認する。
- Start成功時の番号保持、Setの明示指定と省略時の優先順位、Stop成功時の消去、失敗時の保持および番号なしの場合を確認する。
- 既存YAMLと低レベルAPIの互換性を保ち、Start・Stop・サーボ操作を自動実行しないことを確認する。
- 実機安全確認は利用者が手動で行う。実機なしのモックを自動テストに使用する。

## 参照資料

- [リファレンスマニュアル](../../HW2481228_service_markdown/リファレンスマニュアル.md) §7.1–7.2、§10.3.8–10.3.9、§10.3.24–10.3.27、§10.3.30–10.3.31、§10.3.48–10.3.51、§10.3.53–10.3.59、§10.3.66
- [Python API共通契約](./ynx-lib-api.md)
- [YNXClient中レイヤ共通契約](./ynx-lib-api.md#今回のynxclient中レイヤ)
- [パッケージ共通仕様](../ynx_lib-package-spec.md)の入力検証、共通型、timeoutおよび低レベルAPI規約
- 生成protobufとgRPC stub: [`motion_api_pb2.py`](../../src/gen/motion_api_pb2.py)、[`motion_api_pb2_grpc.py`](../../src/gen/motion_api_pb2_grpc.py)
- 既存位置型: [`position.py`](../../src/client/types/position.py)
- 共通型・例外: [`common.py`](../../src/client/types/common.py)、[`exceptions.py`](../../src/client/exceptions.py)
