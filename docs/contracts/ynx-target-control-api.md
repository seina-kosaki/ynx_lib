# TargetControl API契約

共通の応答型、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](../low-level-response-interface-spec.md)に従う。

## 目的と範囲

`TargetControlService`をPython gRPCクライアントAPIとして提供し、ターゲットの送信、キュー消去、ターゲット状態取得を行う。送信はターゲットをキューへ追加するもので、それ自体では動作を開始しない。実行中のターゲットを消去した場合は動作が直ちに停止する。

- 対象: `src/client/services/target_control.py` の `TargetControlAPI`。対象RPCは `SendJointMotionTarget`、`SendLinearMotionTarget`、`ClearTarget`、`ReceiveTarget` の4 unary RPC。
- `RCSClient`統合では`client.target`として登録する。詳細は[Python API共通契約](./ynx-lib-api.md#今回のrcsclient統合)に従う。
- 対象外: `SendMultipleMotionTargets`（メーカー資料に記載がないため今回対象外。将来のToDoとして保持）、ワークフロー追加。
- フロントエンド: No。独立バックエンド/API: No。Python gRPCクライアントAPI: Yes。
- AI開発: No（学習・評価・推論のいずれも対象外）。
- protobufメッセージは公開APIの引数・戻り値にしない。

## 共通規約

- 必須引数の省略はPythonの通常の`TypeError`、値・型の不正はRPC送信前の`YNXValidationError`とする。入力を暗黙変換・丸め・切り詰め・補正しない。
- gRPC通信timeoutは`timeout: float | None = None`。既存サービス同様、実行時は`int`、`float`、`None`（`bool`を除く）を受け付け、値域を独自に制限せずgRPCへ渡す。コントローラー用`operation_timeout`とは別引数。
- コントローラーstatusの成否にかかわらず、応答をRPC固有レスポンスとして返す。statusは数値とメーカー名を持つ`StatusCode`、timestampは`int | None`。timestampが応答にない場合は`None`。
- gRPC通信・タイムアウト失敗は`YNXTransportError`とする。未知statusは数値を保持し、メーカー名が取得できない場合は`UNKNOWN_STATUS_<番号>`とする。

## 位置・属性型と検証

`target`は既存の`PulsePos | AxesPos | CartesianPos`を直接受ける。位置データは対応するprotobuf位置oneofへ送る。

| 入力 | protobuf対応 | 検証・動作 |
|---|---|---|
| `PulsePos(pos: list[int])` | `TargetPos.pulse` | `PositionType.PULSE`として扱う。各要素は`int32`（bool不可）。軸数の追加制限はしない。 |
| `AxesPos(pos: list[float])` | `TargetPos.angle` | `PositionType.ANGLE`として扱う。各要素はintまたはfloat（bool不可）。軸数の追加制限はしない。 |
| `CartesianPos(pos, aux, pos_config)` | `TargetPos.base` / `robot` / `user` | `position_type`に`PositionType.BASE`、`ROBOT`、`USER`のいずれかを必須指定する。`pos`はintまたはfloatの6要素でFrameのpoint/orientに展開し、`aux`もintまたはfloatとする。`USER`では`frame_aux_no`必須。 |

`PulsePos`または`AxesPos`に`position_type`を指定する場合、対応する`PULSE`または`ANGLE`との一致だけを受け付ける。Cartesian位置では位置型が必須で、`TOOL`など対応フィールドのない位置型は受け付けない。`frame_aux_no`は`USER`以外では任意。

`PosConfig`は既存`increment_move.py`と同じ検証とする。構成型は`PosConfig`、enum相当の各値はboolを除くint32または`IntEnum`で、未知のint32値や別`IntEnum`も受け付ける。`ex1`と`ex2`はbool。位置型の詳細は[既存位置型](../../src/client/types/position.py)を参照。

protobufのdouble入力（位置、aux、速度、加減速、ブレンディング値を含む）はintとfloatを受け付け、boolとその他の型を拒否する。混在可能で、入力リストを変更せずfloatに変換して送信する。変換時の通常の丸めを許容し、floatに変換不能な巨大整数はRPC送信前に`YNXValidationError`とする。マニュアルに範囲がある加減速率は20〜100%を検証する。それ以外に根拠のない値域を設けず、非有限値も資料上の範囲に合わない場合を除いて制限しない。取得応答の型は変わらない。

速度型は次のサービス独自型とする。

| 型 | 属性 | 検証・動作 |
|---|---|---|
| `JointSpeedAttr(vj: float)` | `vj` | 必須のintまたはfloat。追加の値域制限なし。 |
| `LinearSpeedAttr(v: float | None = None, vr: float | None = None)` | `v`または`vr` | どちらか一方のみ必須。protobuf oneofに対応し、両方指定・両方省略は`YNXValidationError`。 |
| `BlendingAttr(control, value)` | `control`, `value` | 両方必須。`value`はintまたはfloat。`control`は`BlendingControl`またはboolを除くint32。未知のint32値も送信し、FPL/PDもクライアントで拒否せずcontroller statusで確認する。 |

`BlendingControl`は`UNSPECIFIED` (0)、`DEFAULT` (1)、`PL` (2)、`FPL` (3)、`PD` (4)を持つ。

## RPC契約

各Sendメソッドのoptional属性はすべてkeyword-onlyで、未指定は`None`とする。protobuf上のoptionalメッセージ・値フィールドは`None`なら設定しない。

### `send_joint_motion_target`

gRPC: `TargetControlService.SendJointMotionTarget`

```python
send_joint_motion_target(
    group_no: int,
    target: PulsePos | AxesPos | CartesianPos,
    speed: JointSpeedAttr,
    *,
    position_type: PositionType | None = None,
    task_no: int | None = None,
    tool_no: int | None = None,
    acc: float | None = None,
    dec: float | None = None,
    blending: BlendingAttr | None = None,
    relative: bool | None = None,
    parent_group_no: int | None = None,
    frame_aux_no: int | None = None,
    operation_timeout: int | None = None,
    timeout: float | None = None,
) -> SendJointMotionTargetResponse
```

### `send_linear_motion_target`

gRPC: `TargetControlService.SendLinearMotionTarget`

```python
send_linear_motion_target(
    group_no: int,
    target: PulsePos | AxesPos | CartesianPos,
    speed: LinearSpeedAttr,
    *,
    position_type: PositionType | None = None,
    task_no: int | None = None,
    tool_no: int | None = None,
    acc: float | None = None,
    dec: float | None = None,
    blending: BlendingAttr | None = None,
    relative: bool | None = None,
    parent_group_no: int | None = None,
    frame_aux_no: int | None = None,
    operation_timeout: int | None = None,
    timeout: float | None = None,
) -> SendLinearMotionTargetResponse
```

| 引数 | protobufフィールド | 制約・省略時 |
|---|---|---|
| `group_no` | `int32` | 必須。 |
| `target`, `position_type` | `TargetPos` oneof | 上記「位置・属性型と検証」に従う。位置型内容を対応protobufへ送る。 |
| `speed` | Joint RPCは`JointSpeedAttr.vj`、Linear RPCは`LinearSpeedAttr`のoneof | RPCごとの速度型を使う。 |
| `task_no`, `tool_no` | `TaskAttr.number`, `ToolAttr.number`（各`int32`） | optional。未指定のtaskはcontrollerが自動割当て、toolのcontroller既定値は0。 |
| `acc`, `dec` | `AccAttr.ratio`, `DecAttr.ratio`（double） | optional。指定時はfloatかつ20〜100%。controller既定値は100%。 |
| `blending` | `BlendingAttr` | optional。control/valueの両方を設定する。未指定時はマニュアル記載のBLENDING_CONTROL_DEFAULTと最大距離。 |
| `relative` | `RelativeAttr.enable_relative`（bool） | optional。未指定時は絶対位置として扱う。 |
| `parent_group_no` | `SynchronizationAttr.parent_group_no`（`int32`） | optional。同期属性のcontroller・機種別適否はcontrollerに委ねる。 |
| `frame_aux_no` | `TargetPos.frame_aux_no`（`int32`, optional） | `USER`位置では必須。その他の位置では任意。 |
| `operation_timeout` | request `timeout`（`int32`, optional） | `None`なら未設定。指定時は`0〜268435455`ミリ秒または負のint32を変更せず送る。正の`0xFFFFFFFF`はint32に収まらないため受け付けない。 |
| `timeout` | gRPC timeout | controller requestとは別。 |

その他のint32属性はprotobuf幅を検証し、optional値の省略時はフィールドを設定しない。同期の親番号や位置種別のcontroller・機種別適否はローカルで判定せずcontrollerに委ねる。

各Send応答は対応する`SendJointMotionTargetResponse`または`SendLinearMotionTargetResponse`を返し、`status: StatusCode`、`timestamp: int | None`、`target_id: int`を直接持つ。protobufの`result`が存在すればstatusにかかわらずその`target_id`を保持し、`result`がなければprotobufのint32既定値`0`を返す。実際のID `0`と不在は区別できない。

### `clear_target`

gRPC: `TargetControlService.ClearTarget`

```python
clear_target(control_group_bit: int, *, timeout: float | None = None) -> ClearTargetResponse
```

`control_group_bit`は必須のuint32。ビットと制御グループの対応は追加説明しない。応答は`ClearTargetResponse`で、`status`と`timestamp`を持つ。

### `receive_target`

gRPC: `TargetControlService.ReceiveTarget`

```python
receive_target(
    group_no: int,
    target_id: int,
    operation_timeout: int,
    *,
    timeout: float | None = None,
) -> ReceiveTargetResponse
```

| 引数 | protobufフィールド | 制約・動作 |
|---|---|---|
| `group_no` | `uint32` | 必須。 |
| `target_id` | `int32` | 必須。 |
| `operation_timeout` | request `timeout`（`int32`） | 必須。単位を定めず、値をそのまま送信する。 |
| `timeout` | gRPC timeout | controller requestとは別。 |

応答は`ReceiveTargetResponse`で、`status: StatusCode`、`timestamp: int | None`、`received_target_status: StatusCode`を持つ。`received_target_status`はメーカー状態の番号・名称を保持し、未知値の名称は`UNKNOWN_RECEIVED_TARGET_STATUS_<番号>`とする。

## statusとエラー

- status失敗もレスポンスとして返す。`ReceiveTarget`の`status`と`received_target_status`は別々に保持する。
- Send statusは生成protobufに定義された番号・名称を保持する。マニュアルに記載のない40/41も、合意済みのとおり生成protobufの番号・名称をそのまま公開する。
- gRPC通信失敗は全RPCで`YNXTransportError`。入力型・範囲・oneof・必須性の違反は送信前に`YNXValidationError`。

## 受け入れ条件

- 4 RPCそれぞれを正しいprotobuf request/stubで呼び、RPC固有レスポンス型の属性とtimestampの存在・不在を検証する。
- モックテストで入力型、根拠のある範囲、protobuf整数幅、位置型とoneof対応、`USER`の`frame_aux_no`、doubleのint/float入力と変換、optionalフィールドの未設定、Linear速度oneofを検証する。
- 各RPCでcontroller status失敗、未知status、gRPC通信失敗を検証する。両Sendでは成功・失敗statusそれぞれでresult不在時に`target_id`がintの`0`となること、result存在時は0を含む受信値を保持し不在と実際の0を区別できないことを検証する。Receiveでは未知の受信状態名も検証する。
- 実機確認は今回行わない。ユーザーが別途安全に実施する。

## 根拠

- [リファレンスマニュアル §10.1–10.3](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-1-TargetControlService): RPC §10.2.1–10.2.4、request/response §10.3.4–10.3.7、§10.3.10–10.3.11、§10.3.16–10.3.23、§10.3.34–10.3.39、§10.3.40、§10.3.44–10.3.47、位置データ§10.3.53–10.3.64。
- 生成protobuf/stub: [`motion_api_pb2.py`](../../src/gen/motion_api_pb2.py)、[`motion_api_pb2_grpc.py`](../../src/gen/motion_api_pb2_grpc.py)。
- 共有位置型・入力検証の対応例: [`position.py`](../../src/client/types/position.py)、[`increment_move.py`](../../src/client/services/increment_move.py)。
- 共通レスポンスと例外: [`common.py`](../../src/client/types/common.py)、[`exceptions.py`](../../src/client/exceptions.py)。
- [Python API共通契約](./ynx-lib-api.md)、[パッケージ共通仕様](../ynx_lib-package-spec.md)。
