# 実装済み低レベルサービス応答設計仕様

## 目的・適用範囲

RPC固有の結果データを、実装済みの低レベルサービスで共通形式により公開する。対象は既存サービスのPythonクライアントAPIが返すunary応答と、ストリームがyieldする各応答である。ストリームオブジェクト自体は対象にしない。

- 位置取得応答の変更: Monitorの12 RPCとVariableの6 RPCは座標を直接`position`として公開する。変更後の契約と受け入れ条件は[Monitor](./contracts/ynx-monitor-api.md)・[Variable](./contracts/ynx-variable-api.md)に従う。入力、Set、通信、エラー、欠損処理、ストリーム制御は変更しない。
- 今回の変更: NamedTuple化済みのModeを除く10サービスの62 RPC（単発46、ストリーム16）の各応答をNamedTuple化し、直接分割の位置ごとの静的型推論と属性アクセスを実現する。
- フロントエンド: No
- 独立したバックエンド/APIサーバー: No
- API: PythonクライアントAPI
- AI開発: No（学習・評価・推論はいずれも対象外）
- 対象サービス: AlarmControl、IO、JobControl、Mode、RealtimeMonitor、MotionControl、ServoPowerControl、IncrementMove、TargetControl、Variable、SystemInfo
- 対象外: 未実装サービス、RPC、ワークフロー。既存の入力、通信、ストリーム寿命は変更しない。Modeの定義外受信値のエラーは[Mode契約](./contracts/ynx-mode-api.md)に従う。

各サービスの入力、サービス固有の動作・エラー・設定の詳細は、[パッケージ仕様](./ynx_lib-package-spec.md)および[サービス契約一覧](./ynx_lib-package-spec.md#メーカーrpcの公開範囲)から参照する。この文書は、実装済みサービス全体に共通する応答形状と、RPCごとの分割代入順を定める。

## 共通応答仕様

単発RPCはRPC固有の応答型を1つ返し、ストリームRPCはRPC固有の応答をyieldする。対象11サービスの各応答は`NamedTuple`であり、frozen dataclassでも`APIResponse`の子型でもない。応答の共通属性とRPC固有のデータは同一オブジェクトの直下に置き、汎用ラッパーとしての`value`属性やprotobufメッセージ階層を追加しない。

| 属性 | 型 | 意味 |
|---|---|---|
| `status` | `StatusCode` | コントローラーのstatus番号と名称。既知の値はメーカー定義名、未知の値も番号と`UNKNOWN_STATUS_<番号>`形式の名称を保持する。 |
| `timestamp` | `int \| None` | 応答にtimestampがあればメーカーの`timestamp.time`値を整数で保持する。不在なら`None`。 |
| RPC固有属性 | 下記一覧の型 | メーカーの応答データを対応するパッケージ型に変換して保持する。属性の意味は各サービス契約に従う。 |

コントローラーstatusの成否にかかわらず、受信したRPC固有データを保った応答を返す。ただしModeの定義外受信値は例外とする。通信失敗等のエラー動作は各サービス契約に従う。

### 不在メッセージの応答データ

対象11サービスの単発応答とストリームの各応答で、protobufメッセージ不在により従来`None`だった結果データは、成功・失敗statusにかかわらず対応するprotobuf既定値を公開型に変換して返す。数値は0または0.0、文字列は空、繰り返しは空リスト、boolはFalse、enumは定義の0値を既存の公開型へ変換する。不在と実際のゼロ・空データは区別できないため、RPCの成否は`status`で判定する。既存の受信データと未知Enum・失敗statusは保持する。

例外としてtimestamp不在は全サービスで`None`を維持する。SystemInfoの番号oneof未選択とVariableの位置oneof未選択も`None`を維持する。具体的な型・値は[SystemInfo](./contracts/ynx-system-api.md#rpc固有の出力)、[TargetControl](./contracts/ynx-target-control-api.md#rpc契約)、[Variable](./contracts/ynx-variable-api.md#応答とstatus)の各契約に従う。

### 属性アクセスと分割代入

応答は属性アクセスと直接分割代入の両方を提供し、分割した各位置の静的な型を下記の順序どおり推論できる。

1. `status`
2. `timestamp`
3. その応答型で宣言されているRPC固有属性を、下記の表に示す順で並べる。

ストリーミングRPCではストリーム自体をタプル化しない。ストリームがyieldする各応答型に、同じ属性アクセス・分割代入仕様を適用する。

### RPCごとの属性型・分割代入順

表の「分割代入順」は全属性を省略せず記す。`status`と`timestamp`の後は、表に示すRPC固有フィールド順とする。共通属性は常に先頭に置く。

#### AlarmControl

| RPC / 応答型 | 分割代入順（型・内容） |
|---|---|
| `GetAlarmError` / `GetAlarmErrorResponse` | `status: StatusCode`、`timestamp: int \| None`、`errors: list[ErrorItem]`（エラー一覧）、`alarms: list[AlarmItem]`（アラーム一覧） |
| `ClearAlarmError` / `ClearAlarmErrorResponse` | `status: StatusCode`、`timestamp: int \| None` |
| `SetAlarm` / `SetAlarmResponse` | `status: StatusCode`、`timestamp: int \| None` |

`ErrorItem`の属性順は`code: int`（エラーコード）、`message: str`、`control_group: int`、`sub_code: int`、`sub_code_type: str`（enum名）、`sub_code_text: str`、`date: str`（受信文字列）。`AlarmItem`はこの順に加えて`optional_text: str`を`date`の直前に持つ。詳細は[AlarmControl契約](./contracts/ynx-alarm-api.md)を参照。

#### IO

| RPC / 応答型 | 分割代入順（型・内容） |
|---|---|
| `GetIOStatus` / `GetIOStatusResponse` | `status: StatusCode`、`timestamp: int \| None`、`values: list[int]`（応答IO値） |
| `GetIOStatusStream` / `GetIOStatusStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`values: list[int]`（その応答のIO値） |
| `SetIOStatus` / `SetIOStatusResponse` | `status: StatusCode`、`timestamp: int \| None`、`set_num: int`（成功した書き込み要求数） |

#### JobControl

| RPC / 応答型 | 分割代入順 |
|---|---|
| `JobStart` / `JobStartResponse` | `status: StatusCode`、`timestamp: int \| None` |
| `WaitForJobEnd` / `WaitForJobEndResponse` | `status: StatusCode`、`timestamp: int \| None` |

#### Mode

| RPC / 応答型 | 分割代入順（型・内容） |
|---|---|
| `GetMode` / `GetModeResponse` | `status: StatusCode`、`timestamp: int \| None`、`mode: ModeType`（動作モード）、`remote: int`（コントローラーの値） |
| `GetSecurityMode` / `GetSecurityModeResponse` | `status: StatusCode`、`timestamp: int \| None`、`security_mode: SecurityModeType`（セキュリティモード） |

#### RealtimeMonitor

以下の全RPCで共通属性の後に記すフィールドが応答データである。位置型の内容は[Monitor契約](./contracts/ynx-monitor-api.md)を参照。

| RPC / 応答型 | 分割代入順（型・内容） |
|---|---|
| `GetPulse` / `GetPulseResponse` | `status: StatusCode`、`timestamp: int \| None`、`position: list[int]` |
| `GetAxesPos` / `GetAxesPosResponse` | `status: StatusCode`、`timestamp: int \| None`、`position: list[float]` |
| `GetCartesianPos` / `GetCartesianPosResponse` | `status: StatusCode`、`timestamp: int \| None`、`position: list[float]`、`info: MonitorCartesianInfo` |
| `GetFeedbackPulse` / `GetFeedbackPulseResponse` | `status: StatusCode`、`timestamp: int \| None`、`position: list[int]` |
| `GetFeedbackAxesPos` / `GetFeedbackAxesPosResponse` | `status: StatusCode`、`timestamp: int \| None`、`position: list[float]` |
| `GetFeedbackCartesianPos` / `GetFeedbackCartesianPosResponse` | `status: StatusCode`、`timestamp: int \| None`、`position: list[float]`、`info: MonitorCartesianInfo` |
| `GetFeedbackTorque` / `GetFeedbackTorqueResponse` | `status: StatusCode`、`timestamp: int \| None`、`trq: list[float]`（トルク値配列） |
| `GetPulseStream` / `GetPulseStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`position: list[int]` |
| `GetAxesPosStream` / `GetAxesPosStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`position: list[float]` |
| `GetCartesianPosStream` / `GetCartesianPosStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`position: list[float]`、`info: MonitorCartesianInfo` |
| `GetFeedbackPulseStream` / `GetFeedbackPulseStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`position: list[int]`、`info: MonitorFeedbackPulseStreamInfo` |
| `GetFeedbackAxesPosStream` / `GetFeedbackAxesPosStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`position: list[float]` |
| `GetFeedbackCartesianPosStream` / `GetFeedbackCartesianPosStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`position: list[float]`、`info: MonitorCartesianInfo` |
| `GetFeedbackTorqueStream` / `GetFeedbackTorqueStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`trq: list[float]`（トルク値配列） |

#### MotionControl、ServoPowerControl

| RPC / 応答型 | 分割代入順 |
|---|---|
| `StartMotion` / `StartMotionResponse` | `status: StatusCode`、`timestamp: int \| None` |
| `StopMotion` / `StopMotionResponse` | `status: StatusCode`、`timestamp: int \| None` |
| `AbortMotion` / `AbortMotionResponse` | `status: StatusCode`、`timestamp: int \| None` |
| `PowerOnServos` / `PowerOnServosResponse` | `status: StatusCode`、`timestamp: int \| None` |
| `PowerOffServos` / `PowerOffServosResponse` | `status: StatusCode`、`timestamp: int \| None` |

#### IncrementMove

| RPC / 応答型 | 分割代入順（型・内容） |
|---|---|
| `StartIncrementMove` / `StartIncrementMoveResponse` | `status: StatusCode`、`timestamp: int \| None`、`task_no: int`（増分移動のタスク番号） |
| `StopIncrementMove` / `StopIncrementMoveResponse` | `status: StatusCode`、`timestamp: int \| None` |
| `SetIncrementMove` / `SetIncrementMoveResponse` | `status: StatusCode`、`timestamp: int \| None` |

#### TargetControl

| RPC / 応答型 | 分割代入順（型・内容） |
|---|---|
| `SendJointMotionTarget` / `SendJointMotionTargetResponse` | `status: StatusCode`、`timestamp: int \| None`、`target_id: int`（result不在なら0） |
| `SendLinearMotionTarget` / `SendLinearMotionTargetResponse` | `status: StatusCode`、`timestamp: int \| None`、`target_id: int`（result不在なら0） |
| `ClearTarget` / `ClearTargetResponse` | `status: StatusCode`、`timestamp: int \| None` |
| `ReceiveTarget` / `ReceiveTargetResponse` | `status: StatusCode`、`timestamp: int \| None`、`received_target_status: StatusCode`（受信したターゲット状態） |

#### Variable

単一取得とストリーム応答は、表の種別ごとに同じ結果フィールド型を持つ。ストリームでは各応答をyieldする。スカラー変数の`value`はコントローラーから取得した実データであり、禁止する汎用ラッパー属性ではない。

| RPC / 応答型 | 分割代入順（型・内容） |
|---|---|
| `GetByteVariable` / `GetByteVariableResponse`、`GetByteVariableStream` / `GetByteVariableStreamResponse` | `status: StatusCode`、`timestamp: int \| None`、`value: int`（BYTE変数値） |
| `GetIntegerVariable` / `GetIntegerVariableResponse`、`GetIntegerVariableStream` / `GetIntegerVariableStreamResponse` | `status: StatusCode`、`timestamp: int \| None`、`value: int`（INTEGER変数値） |
| `GetDoubleVariable` / `GetDoubleVariableResponse`、`GetDoubleVariableStream` / `GetDoubleVariableStreamResponse` | `status: StatusCode`、`timestamp: int \| None`、`value: int`（既存APIで整数として公開するDOUBLE変数値） |
| `GetRealVariable` / `GetRealVariableResponse`、`GetRealVariableStream` / `GetRealVariableStreamResponse` | `status: StatusCode`、`timestamp: int \| None`、`value: float`（REAL変数値） |
| `GetStringVariable` / `GetStringVariableResponse`、`GetStringVariableStream` / `GetStringVariableStreamResponse` | `status: StatusCode`、`timestamp: int \| None`、`value: str`（STRING変数値） |
| `GetRobotPosVariable` / `GetRobotPosVariableResponse`、`GetRobotPosVariableStream` / `GetRobotPosVariableStreamResponse` | `status: StatusCode`、`timestamp: int \| None`、`position: list[int] \| list[float] \| None`、`info: RobotCartesianInfo \| RobotPulseInfo \| RobotUnselectedInfo` |
| `GetBasePosVariable` / `GetBasePosVariableResponse`、`GetBasePosVariableStream` / `GetBasePosVariableStreamResponse` | `status: StatusCode`、`timestamp: int \| None`、`position: list[int] \| list[float] \| None`、`info: BaseCartesianInfo \| BasePulseInfo \| BaseUnselectedInfo` |
| `GetStationPosVariable` / `GetStationPosVariableResponse`、`GetStationPosVariableStream` / `GetStationPosVariableStreamResponse` | `status: StatusCode`、`timestamp: int \| None`、`position: list[int] \| None`、`info: StationPulseInfo \| StationUnselectedInfo` |
| `SetByteVariable` / `SetByteVariableResponse`、`SetIntegerVariable` / `SetIntegerVariableResponse`、`SetDoubleVariable` / `SetDoubleVariableResponse`、`SetRealVariable` / `SetRealVariableResponse`、`SetStringVariable` / `SetStringVariableResponse`、`SetRobotPosVariable` / `SetRobotPosVariableResponse`、`SetBasePosVariable` / `SetBasePosVariableResponse`、`SetStationPosVariable` / `SetStationPosVariableResponse` | それぞれのSet応答型で`status: StatusCode`、`timestamp: int \| None`のみ |

位置応答の各属性の意味と付加情報型は[Variable契約](./contracts/ynx-variable-api.md#位置付加情報型)に従う。`info.position_type`と`position`がともに`None`となる条件も同契約に従う。

#### SystemInfo

| RPC / 応答型 | 分割代入順（型・内容） |
|---|---|
| `GetFirmwareVersion` / `GetFirmwareVersionResponse` | `status: StatusCode`、`timestamp: int \| None`、`string_version_firmware: str`（バージョン文字列）、`controller_type: ControllerType \| int`、`version: VersionFirmware` |
| `GetConfiguration` / `GetConfigurationResponse` | `status: StatusCode`、`timestamp: int \| None`、`group_bit: int`、`group_num: int`、`robot_num: int`、`base_num: int`、`station_num: int`（有効グループ・機器構成） |
| `GetGroupProperties` / `GetGroupPropertiesResponse` | `status: StatusCode`、`timestamp: int \| None`、`properties: GroupProperties`（グループ属性） |
| `GetCalendar` / `GetCalendarResponse` | `status: StatusCode`、`timestamp: int \| None`、`year: int`、`month: int`、`day: int`、`hour: int`、`minute: int`、`second: int`、`millisecond: int`（コントローラーのカレンダー各項目） |

`VersionFirmware`と`GroupProperties`の各属性・意味は[SystemInfo契約](./contracts/ynx-system-api.md)に従う。これらの入れ子の属性は応答の分割代入順には含めず、名前付き属性から参照する。

## docstring・IDE表示

各RPCメソッドのdocstringには戻り値の公開型と、応答の全フィールドについて型と内容を記載する。VS Codeのホバー表示で各フィールドが独立した段落になるよう、フィールドの説明間には空行を置く。共通属性と固有属性のどちらも省略しない。

入力の`Args`にも、省略可能な引数を含む全引数の型と用途を記載する。`Args`、`Attributes`、`Returns`の各項目間は空行で区切り、単なる改行だけにしない。長い説明は同じ項目の下にインデントして折り返す。

## 制約・互換性

- 対象の応答に`.as_tuple`を追加しない。dataclass判定、`APIResponse`継承判定、等価比較等は破壊的に変わることを許容する。
- 今回の位置取得の属性名・フィールド順は上記のとおり破壊的に変更する。それ以外の属性名・フィールド順、受信値、未知Enum/int値および未知statusの扱いは維持する。不在メッセージは既定値を維持する。Mode用の未知値エラーを他サービスに広げない。
- RPC入力、RPC呼び出し、通信、エラー、streamの寿命・キャンセル・yieldタイミングは変更しない。
- `APIResponse`は廃止せず、他への想定外の影響を避けるため既存の動作を維持する。
- 応答に含まれる実データ`value`（Variableのスカラー取得結果）は維持する。汎用ラッパーの`value`は設けない。

## 実装状況

実装済み11サービスの各応答は`NamedTuple`であり、`APIResponse`を継承しない。位置取得の上記変更は合意済み仕様であり、実装済みであることを意味しない。

各RPCメソッドのdocstringにおける全フィールドの型・内容の説明と、VS Codeホバー表示の確認は、実装後の手動確認を経て整備する。未実装サービスや対象外RPCには変更を広げない。

## 受け入れ条件

- 今回対象の62 RPCすべてで、RPC固有の各応答が`NamedTuple`となり、`status: StatusCode`、`timestamp: int | None`、表に示した固有属性を直下に公開する。
- 各RPCで属性名、型、実データ値の保持、および既知・未知statusの保持をテストする。受信値がある応答ではstatus失敗時も結果データを保持する。ただしModeの定義外受信値は[Mode契約](./contracts/ynx-mode-api.md)に従いエラーとする。
- 各RPCでtimestampありの整数値とtimestamp不在時の`None`をテストする。
- 成功・失敗statusの双方で不在メッセージからの既定値変換と、指定したoneof・timestampの例外を各サービス契約に従ってモックで検証する。実際のゼロ・空データと不在の区別はできない。
- 各RPCで分割代入でき、要素数・型・順序が表と一致することをテストする。
- 各ストリーミングRPCについて、ストリームからyieldされる各応答が表の属性・型・順序と一致し、結果を保持することをテストする。ストリームの寿命・通信動作のテスト要件は既存サービス契約を維持する。
- 対象62 RPCの応答について、属性アクセス、分割順・型・値と、各RPCに適用される未知Enum/int値・未知status・入力・通信・ストリーム寿命・エラーの従来動作を自動テストで確認する。`APIResponse`自体の既存動作も維持する。
- 代表的な単発RPCとストリームRPCの各応答を直接分割し、VS CodeのPylanceで各変数に位置に対応する型が表示されることを確認する。実機確認は手動で行う。
- Variableの実データ`value`が保持され、汎用ラッパーとしての`value`を追加しないことを確認する。
- docstringの戻り値型と全フィールドの型・内容を確認し、VS Codeで各フィールドの説明が別段落になることを手動確認する。
- 未実装サービス、対象外RPC、ワークフローおよび合意したModeのエラー変更以外の出力設計外の動作が変更されていないことを確認する。

## 実装済みデータ型リファレンス

対象は上記11サービスの入力、応答および応答に内包される独自型・enumである。クライアント、サービス、ストリーム、例外は含めない。以下のモジュールはリポジトリルートをPythonの探索パスに含めて使う。位置取得の新しい付加情報型と使用例は変更実装後の契約であり、現行コードではまだ利用できない。`ynx_lib`の正式な公開import入口はパッケージ化時に決定する。ルートexportは今回変更しない。

### 共通・入力・内包型の一覧

表のモジュールと型名を組み合わせて、例えば `from src.client.types.common import StatusCode` とimportする。リンク先に属性の型・意味またはenumの全メンバーと値を示す。APIごとの入力制約は各契約を参照。

| 現行モジュール | 型 | 用途・属性または値の参照 |
|---|---|---|
| `src.client.types.common` | `StatusCode` | 全応答のstatus、Targetの受信状態。[属性](#共通応答仕様)。`code: int`は番号、`name: str`はRPC固有の名称。通常の未知値は`UNKNOWN_STATUS_<番号>`、Targetの未知の受信状態は`UNKNOWN_RECEIVED_TARGET_STATUS_<番号>`。 |
| `src.client.types.common` | `APIResponse` | 既存の共通メタデータ型。対象応答は継承しない。[共通属性](#共通応答仕様) |
| `src.client.types.position` | `PositionType` | Monitor入力、IncrementMove・Target・Variableの位置種別。[値](./contracts/ynx-monitor-api.md#positiontypepostype-enum) |
| `src.client.types.position` | `TorqueUnit` | Monitorのトルク単位入力。[値](./contracts/ynx-monitor-api.md#torqueunittorqueunittype-enum) |
| `src.client.types.position` | `PulsePos` | IncrementMove・Target・Variableの位置入力。[属性](./contracts/ynx-monitor-api.md#pulsepos) |
| `src.client.types.position` | `AxesPos` | IncrementMove・Target入力。[属性](./contracts/ynx-monitor-api.md#axespos) |
| `src.client.types.position` | `CartesianPos` | IncrementMove・Target・Variable入力。[属性](./contracts/ynx-monitor-api.md#cartesianpos) |
| `src.client.types.position` | `PosConfig` | 直交位置の姿勢設定。[属性と各enumの値](./contracts/ynx-monitor-api.md#posconfig) |
| `src.client.types.position` | `PosConfigSide`、`PosConfigElbow`、`PosConfigFlip`、`PosConfigAngle180` | `PosConfig`の前後・肘・反転・180度区分。[各メンバーと値](./contracts/ynx-monitor-api.md#posconfig) |
| `src.client.services.alarm_control` | `ErrorItem`、`AlarmItem` | `GetAlarmErrorResponse`の各項目。[全属性](#alarmcontrol)と[意味](./contracts/ynx-alarm-api.md#getalarmerror) |
| `src.client.services.io` | `IOWrite` | `set_io_status`の書き込み要求。[属性・制約](./contracts/ynx-io-api.md#setiostatus) |
| `src.client.services.mode_get` | `ModeType`、`SecurityModeType` | Mode取得応答の既知値。[ModeType](./contracts/ynx-mode-api.md#modetype)、[SecurityModeType](./contracts/ynx-mode-api.md#securitymodetype) |
| `src.client.services.increment_move` | `IncrementMoveGroup` | `set_increment_move`のグループごとの入力。[属性](./contracts/ynx-increment-move-api.md#setincrementmove) |
| `src.client.services.target_control` | `JointSpeedAttr`、`LinearSpeedAttr`、`BlendingAttr` | Target送信の速度・ブレンディング入力。[属性と制約](./contracts/ynx-target-control-api.md#位置属性型と検証)。`vj`は関節速度%、`v`は直線速度mm/秒、`vr`は回転速度度/秒、`control`は制御方式、`value`はブレンディング値mm。 |
| `src.client.services.target_control` | `BlendingControl` | `BlendingAttr.control`の既知値。[全メンバーと値](./contracts/ynx-target-control-api.md#位置属性型と検証) |
| `src.client.services.realtime_monitor` | `MonitorCartesianInfo`、`MonitorFeedbackPulseStreamInfo` | Monitor位置応答の付加情報。[全属性](./contracts/ynx-monitor-api.md#位置取得応答の付加情報) |
| `src.client.services.variable` | `RobotCartesianInfo`、`RobotPulseInfo`、`RobotUnselectedInfo`、`BaseCartesianInfo`、`BasePulseInfo`、`BaseUnselectedInfo`、`StationPulseInfo`、`StationUnselectedInfo` | 位置変数応答の付加情報。[全属性](./contracts/ynx-variable-api.md#位置付加情報型) |
| `src.client.services.system_info` | `VersionFirmware`、`GroupProperties` | SystemInfo応答のバージョンとグループ属性。[VersionFirmware](./contracts/ynx-system-api.md#getfirmwareversionresponse)、[GroupProperties](./contracts/ynx-system-api.md#getgrouppropertiesresponse) |
| `src.client.services.system_info` | `ControllerType`、`GroupType`、`AxisType` | SystemInfo応答のコントローラー・グループ・軸種別。[全メンバーと値](./contracts/ynx-system-api.md#公開enum) |

`ErrorItem`と`AlarmItem`の共通属性は`code: int`（コード）、`message: str`（メッセージ）、`control_group: int`（制御グループ番号）、`sub_code: int`（サブコード）、`sub_code_type: str`（サブコード種別のenum名。未知値は`UNKNOWN_<番号>`）、`sub_code_text: str`（サブコードの説明）、`date: str`（発生日時の受信文字列）。`AlarmItem`にはさらに`optional_text: str`（タスク番号などのオプションテキスト）がある。

Targetの入力属性型:

| 型 | 全属性と意味 |
|---|---|
| `JointSpeedAttr` | `vj: float`（関節速度%） |
| `LinearSpeedAttr` | `v: float \| None = None`（直線速度mm/秒）、`vr: float \| None = None`（回転速度度/秒）。入力ではどちらか一方を指定する。 |
| `BlendingAttr` | `control: BlendingControl \| int`（制御方式）、`value: float`（ブレンディング値mm） |

### 応答型の一覧

各行の型は記載のモジュールからimportできる。すべて`NamedTuple`であり、`status`と`timestamp`に加えてリンク先のRPC固有属性を持つ。リンク先は対応するRPC、属性名・型・意味と分割代入順を示す。ストリームの応答型は各yieldの型である。

| 現行モジュール | 応答型と属性・対応RPC |
|---|---|
| `src.client.services.alarm_control` | [AlarmControl](#alarmcontrol): `GetAlarmErrorResponse`、`ClearAlarmErrorResponse`、`SetAlarmResponse` |
| `src.client.services.io` | [IO](#io): `GetIOStatusResponse`、`GetIOStatusStreamResponse`、`SetIOStatusResponse` |
| `src.client.services.job_control` | [JobControl](#jobcontrol): `JobStartResponse`、`WaitForJobEndResponse` |
| `src.client.services.mode_get` | [Mode](#mode): `GetModeResponse`、`GetSecurityModeResponse` |
| `src.client.services.realtime_monitor` | [RealtimeMonitor](#realtimemonitor): `GetPulseResponse`、`GetAxesPosResponse`、`GetCartesianPosResponse`、`GetFeedbackPulseResponse`、`GetFeedbackAxesPosResponse`、`GetFeedbackCartesianPosResponse`、`GetFeedbackTorqueResponse`、`GetPulseStreamResponse`、`GetAxesPosStreamResponse`、`GetCartesianPosStreamResponse`、`GetFeedbackPulseStreamResponse`、`GetFeedbackAxesPosStreamResponse`、`GetFeedbackCartesianPosStreamResponse`、`GetFeedbackTorqueStreamResponse` |
| `src.client.services.motion_control` | [MotionControl](#motioncontrolservopowercontrol): `StartMotionResponse`、`StopMotionResponse`、`AbortMotionResponse` |
| `src.client.services.servo_power_control` | [ServoPowerControl](#motioncontrolservopowercontrol): `PowerOnServosResponse`、`PowerOffServosResponse` |
| `src.client.services.increment_move` | [IncrementMove](#incrementmove): `StartIncrementMoveResponse`、`StopIncrementMoveResponse`、`SetIncrementMoveResponse` |
| `src.client.services.target_control` | [TargetControl](#targetcontrol): `SendJointMotionTargetResponse`、`SendLinearMotionTargetResponse`、`ClearTargetResponse`、`ReceiveTargetResponse` |
| `src.client.services.variable` | [Variable](#variable): `GetByteVariableResponse`、`GetByteVariableStreamResponse`、`SetByteVariableResponse`、`GetIntegerVariableResponse`、`GetIntegerVariableStreamResponse`、`SetIntegerVariableResponse`、`GetDoubleVariableResponse`、`GetDoubleVariableStreamResponse`、`SetDoubleVariableResponse`、`GetRealVariableResponse`、`GetRealVariableStreamResponse`、`SetRealVariableResponse`、`GetStringVariableResponse`、`GetStringVariableStreamResponse`、`SetStringVariableResponse`、`GetRobotPosVariableResponse`、`GetRobotPosVariableStreamResponse`、`SetRobotPosVariableResponse`、`GetBasePosVariableResponse`、`GetBasePosVariableStreamResponse`、`SetBasePosVariableResponse`、`GetStationPosVariableResponse`、`GetStationPosVariableStreamResponse`、`SetStationPosVariableResponse` |
| `src.client.services.system_info` | [SystemInfo](#systeminfo): `GetFirmwareVersionResponse`、`GetConfigurationResponse`、`GetGroupPropertiesResponse`、`GetCalendarResponse` |

### 接続しない使用例

以下は型を直接構築する例であり、クライアント生成や実機接続は行わない。位置応答の例は変更実装後に、依存パッケージがインストールされた環境でリポジトリルートから実行できる。

```python
from src.client.types.common import StatusCode
from src.client.services.mode_get import GetSecurityModeResponse, SecurityModeType

known = GetSecurityModeResponse(
    status=StatusCode(code=1, name="STATUS_SUCCESS"),
    timestamp=None,
    security_mode=SecurityModeType.MANAGEMENT,
)
print(known.status.code, known.status.name)  # 1 STATUS_SUCCESS
status, timestamp, mode = known
print(mode.name, mode.value)  # MANAGEMENT 3
print(mode == SecurityModeType.MANAGEMENT)  # True
```

```python
from src.client.types.common import StatusCode
from src.client.types.position import (
    PositionType, PosConfig, PosConfigSide, PosConfigElbow,
    PosConfigFlip, PosConfigAngle180,
)
from src.client.services.variable import RobotCartesianInfo, GetRobotPosVariableResponse

response = GetRobotPosVariableResponse(
    status=StatusCode(code=1, name="STATUS_SUCCESS"),
    timestamp=None,
    position=[1.0, 2.0, 3.0, 0.0, 0.0, 90.0],
    info=RobotCartesianInfo(
        position_type=PositionType.ROBOT,
        tool_no=0,
        frame_aux_no=0,
        aux=0.0,
        pos_config=PosConfig(
            side=PosConfigSide.UNSPECIFIED, elbow=PosConfigElbow.UNSPECIFIED,
            flip=PosConfigFlip.UNSPECIFIED, r180=PosConfigAngle180.UNSPECIFIED,
            t180=PosConfigAngle180.UNSPECIFIED, s180=PosConfigAngle180.UNSPECIFIED,
            ex1=False, ex2=False,
        ),
    ),
)
status, timestamp, position, info = response
if isinstance(info, RobotCartesianInfo) and position is not None:
    print(position[0], position[5], info.tool_no)  # 1.0 90.0 0
```

## 関連文書

- [ynx_libパッケージ仕様](./ynx_lib-package-spec.md)
- [Python API共通契約](./contracts/ynx-lib-api.md)
- [サービス別契約一覧](./ynx_lib-package-spec.md#メーカーrpcの公開範囲)
