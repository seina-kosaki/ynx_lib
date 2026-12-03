# 実装済み低レベルサービス応答設計仕様

## 目的・適用範囲

AlarmControlで定めた出力設計を、実装済みの低レベルサービスに共通化する。対象は既存サービスのPythonクライアントAPIが返すunary応答と、ストリームがyieldする各応答である。ストリームオブジェクト自体は対象にしない。

- フロントエンド: No
- 独立したバックエンド/APIサーバー: No
- API: PythonクライアントAPI
- AI開発: No（学習・評価・推論はいずれも対象外）
- 対象サービス: AlarmControl、IO、JobControl、Mode、RealtimeMonitor、MotionControl、ServoPowerControl、IncrementMove、TargetControl、Variable、SystemInfo
- 対象外: 未実装サービス、RPC、ワークフロー。既存の入力、通信、エラー、ストリーム寿命その他の出力設計以外の動作も変更しない。

各サービスの入力、サービス固有の動作・エラー・設定の詳細は、[パッケージ仕様](./ynx_lib-package-spec.md)および[サービス契約一覧](./ynx_lib-package-spec.md#メーカーrpcの公開範囲)から参照する。この文書は、実装済みサービス全体に共通する応答形状と、RPCごとの分割代入順を定める。

## 共通応答仕様

各RPCはRPC固有のfrozen dataclass応答型を1つ返し、その型は`APIResponse`を継承する。応答の共通属性とRPC固有のデータは同一オブジェクトの直下に置き、汎用ラッパーとしての`value`属性やprotobufメッセージ階層を追加しない。

| 属性 | 型 | 意味 |
|---|---|---|
| `status` | `StatusCode` | コントローラーのstatus番号と名称。既知の値はメーカー定義名、未知の値も番号と`UNKNOWN_STATUS_<番号>`形式の名称を保持する。 |
| `timestamp` | `int \| None` | 応答にtimestampがあればメーカーの`timestamp.time`値を整数で保持する。不在なら`None`。 |
| RPC固有属性 | 下記一覧の型 | メーカーの応答データを対応するパッケージ型に変換して保持する。属性の意味は各サービス契約に従う。 |

コントローラーstatusの成否にかかわらず、受信したRPC固有データを保った応答を返す。通信失敗等のエラー動作は各サービス契約に従う。

### 属性アクセスと分割代入

応答は属性アクセスと分割代入の両方を提供する。各応答型は`__iter__`を実装し、要素数と型は下記の順序どおりとする。

1. `status`
2. `timestamp`
3. その応答型で宣言されているRPC固有属性を、下記の表に示す順で並べる。

ストリーミングRPCではストリーム自体をタプル化しない。ストリームがyieldする各応答型に、同じ属性アクセス・分割代入仕様を適用する。

### RPCごとの属性型・分割代入順

表の「分割代入順」は全属性を省略せず記す。`status`と`timestamp`の後は、現行の応答型にあるRPC固有フィールド宣言順を維持する。共通属性は常に先頭に置く。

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
| `GetMode` / `GetModeResponse` | `status: StatusCode`、`timestamp: int \| None`、`mode: ModeType \| int`（動作モード。未知値は整数）、`remote: int`（コントローラーの値） |
| `GetSecurityMode` / `GetSecurityModeResponse` | `status: StatusCode`、`timestamp: int \| None`、`security_mode: SecurityModeType \| int`（セキュリティモード。未知値は整数） |

#### RealtimeMonitor

以下の全RPCで共通属性の後に記すフィールドが応答データである。位置型の内容は[Monitor契約](./contracts/ynx-monitor-api.md)を参照。

| RPC / 応答型 | 分割代入順（型・内容） |
|---|---|
| `GetPulse` / `GetPulseResponse` | `status: StatusCode`、`timestamp: int \| None`、`pulse_pos: PulsePos`（パルス座標） |
| `GetAxesPos` / `GetAxesPosResponse` | `status: StatusCode`、`timestamp: int \| None`、`axes_pos: AxesPos`（軸角度座標） |
| `GetCartesianPos` / `GetCartesianPosResponse` | `status: StatusCode`、`timestamp: int \| None`、`cartesian_pos: CartesianPos`（直交座標）、`tool_no: int`（応答のツール番号） |
| `GetFeedbackPulse` / `GetFeedbackPulseResponse` | `status: StatusCode`、`timestamp: int \| None`、`pulse_pos: PulsePos`（フィードバックパルス座標） |
| `GetFeedbackAxesPos` / `GetFeedbackAxesPosResponse` | `status: StatusCode`、`timestamp: int \| None`、`axes_pos: AxesPos`（フィードバック軸角度座標） |
| `GetFeedbackCartesianPos` / `GetFeedbackCartesianPosResponse` | `status: StatusCode`、`timestamp: int \| None`、`cartesian_pos: CartesianPos`（フィードバック直交座標）、`tool_no: int`（応答のツール番号） |
| `GetFeedbackTorque` / `GetFeedbackTorqueResponse` | `status: StatusCode`、`timestamp: int \| None`、`trq: list[float]`（トルク値配列） |
| `GetPulseStream` / `GetPulseStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`pulse_pos: PulsePos`（パルス座標） |
| `GetAxesPosStream` / `GetAxesPosStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`axes_pos: AxesPos`（軸角度座標） |
| `GetCartesianPosStream` / `GetCartesianPosStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`cartesian_pos: CartesianPos`（直交座標）、`tool_no: int`（応答のツール番号） |
| `GetFeedbackPulseStream` / `GetFeedbackPulseStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`pulse_pos: PulsePos`（フィードバックパルス座標）、`tool_no: int`（応答のツール番号） |
| `GetFeedbackAxesPosStream` / `GetFeedbackAxesPosStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`axes_pos: AxesPos`（フィードバック軸角度座標） |
| `GetFeedbackCartesianPosStream` / `GetFeedbackCartesianPosStreamResponse`（各yield） | `status: StatusCode`、`timestamp: int \| None`、`cartesian_pos: CartesianPos`（フィードバック直交座標）、`tool_no: int`（応答のツール番号） |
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
| `SendJointMotionTarget` / `SendJointMotionTargetResponse` | `status: StatusCode`、`timestamp: int \| None`、`target_id: int \| None`（応答resultがあればそのID） |
| `SendLinearMotionTarget` / `SendLinearMotionTargetResponse` | `status: StatusCode`、`timestamp: int \| None`、`target_id: int \| None`（応答resultがあればそのID） |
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
| `GetRobotPosVariable` / `GetRobotPosVariableResponse`、`GetRobotPosVariableStream` / `GetRobotPosVariableStreamResponse` | `status: StatusCode`、`timestamp: int \| None`、`position_type: PositionType \| None`、`position: PulsePos \| CartesianPositionData \| None`、`tool_no: int`、`frame_aux_no: int` |
| `GetBasePosVariable` / `GetBasePosVariableResponse`、`GetBasePosVariableStream` / `GetBasePosVariableStreamResponse` | `status: StatusCode`、`timestamp: int \| None`、`position_type: PositionType \| None`、`position: PulsePos \| CartesianPositionData \| None` |
| `GetStationPosVariable` / `GetStationPosVariableResponse`、`GetStationPosVariableStream` / `GetStationPosVariableStreamResponse` | `status: StatusCode`、`timestamp: int \| None`、`position_type: PositionType \| None`、`position: PulsePos \| None` |
| `SetByteVariable` / `SetByteVariableResponse`、`SetIntegerVariable` / `SetIntegerVariableResponse`、`SetDoubleVariable` / `SetDoubleVariableResponse`、`SetRealVariable` / `SetRealVariableResponse`、`SetStringVariable` / `SetStringVariableResponse`、`SetRobotPosVariable` / `SetRobotPosVariableResponse`、`SetBasePosVariable` / `SetBasePosVariableResponse`、`SetStationPosVariable` / `SetStationPosVariableResponse` | それぞれのSet応答型で`status: StatusCode`、`timestamp: int \| None`のみ |

位置応答の各属性の意味と入れ子データ型は[Variable契約](./contracts/ynx-variable-api.md)に従う。`position_type`と`position`がともに`None`となる条件も同契約に従う。

#### SystemInfo

| RPC / 応答型 | 分割代入順（型・内容） |
|---|---|
| `GetFirmwareVersion` / `GetFirmwareVersionResponse` | `status: StatusCode`、`timestamp: int \| None`、`string_version_firmware: str`（バージョン文字列）、`controller_type: ControllerType \| int`、`version: VersionFirmware \| None` |
| `GetConfiguration` / `GetConfigurationResponse` | `status: StatusCode`、`timestamp: int \| None`、`group_bit: int`、`group_num: int`、`robot_num: int`、`base_num: int`、`station_num: int`（有効グループ・機器構成） |
| `GetGroupProperties` / `GetGroupPropertiesResponse` | `status: StatusCode`、`timestamp: int \| None`、`properties: GroupProperties \| None`（グループ属性。応答メッセージがなければNone） |
| `GetCalendar` / `GetCalendarResponse` | `status: StatusCode`、`timestamp: int \| None`、`year: int`、`month: int`、`day: int`、`hour: int`、`minute: int`、`second: int`、`millisecond: int`（コントローラーのカレンダー各項目） |

`VersionFirmware`と`GroupProperties`の各属性・意味は[SystemInfo契約](./contracts/ynx-system-api.md)に従う。これらの入れ子の属性は応答の分割代入順には含めず、名前付き属性から参照する。

## docstring・IDE表示

各RPCメソッドのdocstringには戻り値の公開型と、応答の全フィールドについて型と内容を記載する。VS Codeのホバー表示で各フィールドが独立した段落になるよう、フィールドの説明間には空行を置く。共通属性と固有属性のどちらも省略しない。

## 制約・互換性

- 応答型はfrozen dataclassとする。
- 既存の旧戻り値形式との互換性を設けず、旧形式を残さない。
- RPC入力、RPC呼び出し、通信エラー、streamの寿命・キャンセル・yieldタイミングなど、出力設計以外の既存動作はこの仕様によって変更しない。
- 応答に含まれる実データ`value`（Variableのスカラー取得結果）は維持する。汎用ラッパーの`value`は設けない。

## 現行実装と将来仕様の区別

この文書は合意済みの将来仕様であり、現行コードがすでに満たすと示すものではない。現行の応答定義を調査した時点では、`APIResponse.timestamp`の型注釈は`int | None`だが、複数サービスの変換処理は`Timestamp(...)`オブジェクトを生成しようとしており、現行の`src/client/types/common.py`にはその型定義がない。また、分割代入用`__iter__`の実装はAlarmControl応答に限られ、RealtimeMonitor応答型は独自の共通属性も宣言している。従来のサービス契約には`Timestamp | None`や異なる応答属性順の記述があったが、本変更で合意済みの将来型・順序に更新した。

これらは現行実装・契約の不整合として記録したものであり、将来仕様の型・順序を変えるものではない。今回はコードを変更しない。後続のコード変更と同時に、対象サービスの契約・実装・docstring・関連型情報をこの仕様に整合させる。未実装サービスや対象外RPCにこの変更を広げない。

## 受け入れ条件

- 対象11サービスの64 RPCすべてで、RPC固有のfrozen dataclass応答型が`APIResponse`を継承し、`status: StatusCode`、`timestamp: int | None`、表に示した固有属性を直下に公開する。
- 各RPCで属性名、型、実データ値の保持、および既知・未知statusの保持をテストする。受信値がある応答ではstatus失敗時も結果データを保持する。
- 各RPCでtimestampありの整数値とtimestamp不在時の`None`をテストする。
- 各RPCで分割代入でき、要素数・型・順序が表と一致することをテストする。
- 各ストリーミングRPCについて、ストリームからyieldされる各応答が表の属性・型・順序と一致し、結果を保持することをテストする。ストリームの寿命・通信動作のテスト要件は既存サービス契約を維持する。
- Variableの実データ`value`が保持され、汎用ラッパーとしての`value`を追加しないことを確認する。
- docstringの戻り値型と全フィールドの型・内容を確認し、VS Codeで各フィールドの説明が別段落になることを手動確認する。
- 未実装サービス、対象外RPC、ワークフローおよび出力設計以外の動作が変更されていないことを確認する。

## 関連文書

- [ynx_libパッケージ仕様](./ynx_lib-package-spec.md)
- [Python API共通契約](./contracts/ynx-lib-api.md)
- [サービス別契約一覧](./ynx_lib-package-spec.md#メーカーrpcの公開範囲)
