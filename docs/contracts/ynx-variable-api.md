# Variable API契約

共通の応答型、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](../low-level-response-interface-spec.md)に従う。

## 目的と範囲

ロボットコントローラーの変数をPython gRPCクライアントで取得・継続取得・設定する。`src/client/services/variable.py`の`VariableAPI`はgRPC channelを受け取り、[今回のRCSClient統合](./ynx-lib-api.md#今回のrcsclient統合)では`client.variables`として登録する。ワークフロー追加は対象外。

対象は以下の24 RPC。生成stubにある`GetVariableByName`・`SetVariableByName`はメーカー資料にないため今回対象外とし、資料と要件の確認を将来のToDoとする。フロントエンド: No。独立バックエンド/APIサーバー: No。バックエンド言語: Python（低レイヤークライアント）。AI開発: No。

**操作上の注意:** ロボット動作中にAPIで変数を書き換えると、予期しない動作をするおそれがある。

## 共通入力とエラー

- 必須引数の省略はPythonの`TypeError`、送信前の型・範囲・位置指定の不適合は`YNXValidationError`。根拠のない範囲制限や補正は追加しない。
- `no: int`は全RPCで必須、protobuf `int32`（-2147483648〜2147483647）。`no`、整数の`value`、`tool_no`、`frame_aux_no`はbool・IntEnumを除く厳密なintとし、protobuf整数幅を検証する。位置型と`PosConfig`のenum相当値、rate、timeoutはそれぞれの規則に従う。
- `timeout: float | None = None`はgRPC通信timeout。実行時はboolを除くint、float、Noneを受け付け、独自の値域制限なしにgRPCへ渡す。Noneは無制限。Get、Stream、スカラーSetでは位置引数でも指定可能。位置Setではkeyword-only。
- Streamの`rate: int | float`は必須、protobuf float32、Hz。bool・非有限値・250超・float32で表現できない有限値は`YNXValidationError`。0以下も受け付けコントローラーに委ねる。float32変換による精度変化（極小値が0になる場合を含む）は許容する。実際の応答周期はコントローラーの制御周期に応じて変動する。
- gRPC通信・deadline失敗は`YNXTransportError`。コントローラーの失敗statusは例外にせず結果とともに保持する。protobufメッセージは公開しない。

## 24 RPCと公開メソッド

表の各行につきGet、GetStream、Setの3 RPC。RPC名に`Response`を付けた名前がそのRPC固有の公開レスポンス型名。Streamはその型の各応答を`VariableStream`からyieldする。各引数の検証と結果属性は以下の節に従う。

| 種別 | Get RPC / Pythonメソッド | Stream RPC / Pythonメソッド | Set RPC / Pythonメソッド |
|---|---|---|---|
| Byte | `GetByteVariable` / `get_byte_variable` | `GetByteVariableStream` / `get_byte_variable_stream` | `SetByteVariable` / `set_byte_variable` |
| Integer | `GetIntegerVariable` / `get_integer_variable` | `GetIntegerVariableStream` / `get_integer_variable_stream` | `SetIntegerVariable` / `set_integer_variable` |
| Double | `GetDoubleVariable` / `get_double_variable` | `GetDoubleVariableStream` / `get_double_variable_stream` | `SetDoubleVariable` / `set_double_variable` |
| Real | `GetRealVariable` / `get_real_variable` | `GetRealVariableStream` / `get_real_variable_stream` | `SetRealVariable` / `set_real_variable` |
| String | `GetStringVariable` / `get_string_variable` | `GetStringVariableStream` / `get_string_variable_stream` | `SetStringVariable` / `set_string_variable` |
| RobotPos | `GetRobotPosVariable` / `get_robot_pos_variable` | `GetRobotPosVariableStream` / `get_robot_pos_variable_stream` | `SetRobotPosVariable` / `set_robot_pos_variable` |
| BasePos | `GetBasePosVariable` / `get_base_pos_variable` | `GetBasePosVariableStream` / `get_base_pos_variable_stream` | `SetBasePosVariable` / `set_base_pos_variable` |
| StationPos | `GetStationPosVariable` / `get_station_pos_variable` | `GetStationPosVariableStream` / `get_station_pos_variable_stream` | `SetStationPosVariable` / `set_station_pos_variable` |

全Getは`get_*(no, timeout=None)`、全Streamは`get_*_stream(no, rate, timeout=None)`。スカラーSetは`set_*(no, value, timeout=None)`。それぞれ表の実際のメソッド名を使い、timeoutはkeyword-onlyではない。Getは対応する`Get...Response`、Setは`Set...Response`、Streamは`VariableStream[Get...StreamResponse]`を返す。

### スカラー値

Setの`value`は必須。Get/Streamの`value`は以下のPython型で直接公開する。

| 種別 | protobuf型 | Python型 | Set入力の制約 |
|---|---|---|---|
| Byte | uint32 | int | 0〜4294967295 |
| Integer | int32 | int | -2147483648〜2147483647 |
| Double | int32 | int | -2147483648〜2147483647。浮動小数点ではない |
| Real | float（float32） | float | intまたはfloat、boolは不可。非有限値は許可。float32で表現できない有限値は拒否し、変換による精度変化は許容 |
| String | string | str | UTF-8にエンコードでき、エンコード後48バイト以下 |

整数の厳密な型検証は共通入力に従う。UTF-8化できない文字列も`YNXValidationError`。

### 位置Set

```python
set_robot_pos_variable(no, position_type, position, tool_no, *, frame_aux_no=None, timeout=None)
set_base_pos_variable(no, position_type, position, *, timeout=None)
set_station_pos_variable(no, position, *, timeout=None)
```

各メソッドは対応するRPC固有Setレスポンスを返す。`position_type`は既存`PositionType`のみで、生の整数は受け付けない。位置入力検証は[TargetControl契約](./ynx-target-control-api.md#位置属性型と検証)に従い、既存`PulsePos`、`CartesianPos`、`PosConfig`を使用する。

直交位置とauxはboolを除くint・floatを受け付け、入力リストを変更せずfloatへ変換する。変換不能な巨大整数は送信前に入力エラーとする。取得応答の型は変更しない。

| RPC | 必須入力とprotobuf対応 | optional |
|---|---|---|
| SetRobotPosVariable | `no: int`、`position_type: PositionType`、`position: PulsePos \| CartesianPos`、`tool_no: int`（int32）。PULSEは`pulse: PulsePos`、BASE/ROBOT/USER/TOOLはそれぞれ同名の`CartesianPos` oneof | `frame_aux_no: int \| None = None`（optional int32）。USERでは必須、それ以外は任意。Noneなら未設定 |
| SetBasePosVariable | `no: int`、`position_type: PositionType`、`position: PulsePos \| CartesianPos`。PULSEは`pulse`、BASEは`base` oneof | timeoutのみ |
| SetStationPosVariable | `no: int`、`position: PulsePos`を`pulse` oneofへ設定 | timeoutのみ |

位置型と値の対応が不一致、未対応の位置型、またはUSERで`frame_aux_no`がない場合は入力エラー。各Setは位置oneofの該当フィールドをちょうど一つ設定する。`tool_no`・`frame_aux_no`はint32幅を検証し、資料にない追加条件を設けない。

## 応答とstatus

全24のRPC固有レスポンスは`NamedTuple`であり、`status: StatusCode`と`timestamp: int | None`を直接持つ。timestampがprotobufで不在ならNone。Set応答はこの2属性のみ。GetとStreamの結果属性は以下のとおりで、失敗statusでも受信値を保持する。各応答の分割代入順は共通属性、続いて下表のRPC固有属性順とする。

| Get / Stream種別 | 共通属性に加える全属性 |
|---|---|
| Byte、Integer、Double | `value: int` |
| Real | `value: float` |
| String | `value: str` |
| RobotPos | `position: list[int] \| list[float] \| None`、`info: RobotCartesianInfo \| RobotPulseInfo \| RobotUnselectedInfo` |
| BasePos | `position: list[int] \| list[float] \| None`、`info: BaseCartesianInfo \| BasePulseInfo \| BaseUnselectedInfo` |
| StationPos | `position: list[int] \| None`、`info: StationPulseInfo \| StationUnselectedInfo` |

位置oneofは排他的。選択された`pulse`は`PositionType.PULSE`と受信順・受信要素数の`list[int]`、`base`/`robot`/`user`/`tool`は対応するPositionTypeと直交`list[float]`に変換する。RobotPosは全5選択肢、BasePosはpulse/base、StationPosはpulseを持つ。未選択なら`info.position_type`と`position`はともにNone。成功statusでも未選択を扱う。RobotPosの`tool_no`と`frame_aux_no`はpresenceのない応答スカラーであり、未設定と0を区別せず、位置未選択時も受信値を保持する。

### 位置付加情報型

以下の型はすべて`src.client.services.variable`からimportするfrozen dataclassで、名前付き属性で参照し、分割代入は提供しない。`PosConfig`も既存のfrozen dataclass。レスポンス自体はNamedTupleで、`position`のlistは変更可能。同じAPIでも選択に応じて型を変え、表にない属性を設けない。

| 型 | 対象 | 全属性 |
|---|---|---|
| `RobotCartesianInfo` | RobotPos直交 | `position_type: PositionType`、`tool_no: int`、`frame_aux_no: int`、`aux: float`、`pos_config: PosConfig` |
| `RobotPulseInfo` | RobotPosパルス | `position_type: PositionType`、`tool_no: int`、`frame_aux_no: int` |
| `RobotUnselectedInfo` | RobotPos未選択 | `position_type: None`、`tool_no: int`、`frame_aux_no: int` |
| `BaseCartesianInfo` | BasePos直交 | `position_type: PositionType`、`aux: float`、`pos_config: PosConfig` |
| `BasePulseInfo` | BasePosパルス | `position_type: PositionType` |
| `BaseUnselectedInfo` | BasePos未選択 | `position_type: None` |
| `StationPulseInfo` | StationPosパルス | `position_type: PositionType` |
| `StationUnselectedInfo` | StationPos未選択 | `position_type: None` |

`position_type`は選択された座標種別、`tool_no`は応答のツール番号、`frame_aux_no`は応答の補助座標フレーム番号、`aux`は直交位置の補助情報、`pos_config`は姿勢設定。BasePos・StationPosには応答に存在しないツール番号や補助フレーム番号を追加しない。

直交`position`は選択されたoneofの`pos.point.x`、`point.y`、`point.z`、`pos.orient.rx`、`orient.ry`、`orient.rz`順の固定6要素。`info.aux`と`info.pos_config`は選択された直交値から得る。パルスは選択された`pulse.pos`をlistにする。単発とストリーム各応答で同じ形を使う。入力用の`CartesianPos`・`PulsePos`およびSet入力は変更しない。

選択済み直交位置の`pos`、`point`、`orient`が不在の場合、不在部分をprotobuf既定値として扱い、`position`の該当要素を`0.0`にする。`pos_config`が不在なら`side=PosConfigSide.UNSPECIFIED`、`elbow=PosConfigElbow.UNSPECIFIED`、`flip=PosConfigFlip.UNSPECIFIED`、`r180`、`t180`、`s180`は各`PosConfigAngle180.UNSPECIFIED`、`ex1=False`、`ex2=False`とする。`aux`はpresenceのないスカラーであり受信値をそのまま保持し、未設定時は`0.0`。個々の入れ子が存在すれば、その受信値と不在部分の既定値をそれぞれ保持する。`PosConfig`のenum値は既存型に従い、未知値はintで保持する。statusの成否によらず同じ変換を行い、不在と実際のゼロ・空データは区別できない。oneof自体が未選択の場合は、`info.position_type`と`position`をともにNoneとする。

これは破壊的変更。旧`position.pos`は直接`position`に、旧直交`position.aux`・`.pos_config`および応答直下`position_type`・RobotPosの`tool_no`・`frame_aux_no`は`info`の属性に移る。旧`CartesianPositionData`は対象応答に使わない。呼び出し側は属性アクセスと分割代入を更新する。

`StatusCode`は番号とメーカー名を保持し、未知の番号の名前は`UNKNOWN_STATUS_<番号>`。全RPC共通で0 `STATUS_UNSPECIFIED`、1 `STATUS_SUCCESS`、2 `STATUS_UNKNOWN_ERROR`、3 `STATUS_NO_OUTRANGE`。追加の定義は位置Get/Streamで4 `STATUS_NOT_INITIALIZED`、String Setで4 `STATUS_STRING_LENGTH_OVER`、位置Setで4 `STATUS_POS_TYPE_UNKNOWN`・5 `STATUS_POS_TYPE_UNSUPPORTED`、RobotPos Setのみ6 `STATUS_TOOL_NO_OUTRANGE`・7 `STATUS_FRAME_AUX_NO_MISSING`・8 `STATUS_FRAME_AUX_NO_OUTRANGE`。

## ストリーム寿命

`VariableStream`は反復、`cancel()`、`with`に対応し、with終了時にキャンセルする。サーバー正常終了または自分のcancelによる終了は反復終了。自分のcancel後のgRPC `CANCELLED`だけは正常終了とし、サーバー側CANCELLEDと同時で原因を判別できない場合も同様。それ以外のgRPCエラー（cancel前のCANCELLED、cancel後のdeadlineや通信エラーを含む）は`YNXTransportError`。応答の引き渡し確定とcancelは同じロックで順序を決める。cancelが先なら未確定の応答を返さない。応答の確定が先なら、実際に応答が届く前にcancelが終了していても、その応答は返す。失敗statusもyieldし、再接続しない。timeoutはストリーム全体のgRPC deadline。

## 受け入れ条件

- 24 RPCについてモックで正しいrequest、stub、全結果属性とRPC固有レスポンス型を検証し、protobufを公開しない。
- 各入力の型・境界・範囲外、int32/uint32、UTF-8の48バイト境界と変換不能文字、Realのint・float入力とbool拒否、Real/rateの非有限値・float32範囲と精度変化、rateの0以下・250・超過を検証する。
- 全位置oneofと型の対応、USERのframe_aux_no必須、入力None時の未設定、成功・失敗statusの未選択時に`info.position_type`と`position`がNoneとなることを検証する。RobotPos・BasePosのGetとStreamで成功・失敗statusそれぞれについて、選択済みCartesianの`pos`、`point`、`orient`、`pos_config`を個別に不在とした場合と全て不在の場合の型・既定値、部分的に存在する値、実際のゼロ値との区別不能、既知・未知Enumの保持を検証する。選択済みpulseの空・6要素以外を含む受信配列、未選択時を含むRobotPosスカラーの保持も確認する。
- 全位置Get・Streamで4要素の属性アクセス・分割順、選択に応じたinfo型・全属性・frozen性、パルスと未選択に`aux`・`pos_config`がないことを確認する。RobotPos・BasePos直交の`position`が`list[float]`の固定6要素でprotobufの`point.x/y/z`、`orient.rx/ry/rz`順、`info.aux`と`info.pos_config`が受信由来であることを確認する。入力用位置型とSet入力は変更しない。
- 各RPCの成功・失敗・未知status、timestamp存在・不在、通信失敗を検証する。Streamは反復、失敗statusのyield、正常終了、cancel、with、再接続なしを検証する。
- 自分のcancel後のCANCELLEDと同時CANCELLEDは正常終了、cancel前CANCELLEDおよびcancel後の非CANCELLEDエラーは例外とする。応答引き渡しの確定とcancelの両方の順序をモックで検証する。
- `.pyi`の整備は当面不要。ルートexportと`py.typed`は低レイヤー完成後のパッケージ統合時に対応する。
- 実機確認は今回行わず、別途安全に実施する。

## 根拠

- [メーカー資料 §12.1–12.3](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-12-1-VariableService-Overview): 全24 RPC、request/response、status、操作上の注意。[位置型 §10.3.53–10.3.64](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-54-CartesianPos)。
- [生成protobuf](../../src/gen/variable_api_pb2.py)、[stub](../../src/gen/variable_api_pb2_grpc.py)、[位置protobuf](../../src/gen/position_types_pb2.py)、[共有位置型](../../src/client/types/position.py)。
- [Python API共通契約](./ynx-lib-api.md)、[パッケージ仕様](../ynx_lib-package-spec.md)、[RealtimeMonitor契約](./ynx-monitor-api.md)。
