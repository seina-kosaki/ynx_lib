# SystemInfo API契約

共通の応答型、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](../low-level-response-interface-spec.md)に従う。

## 目的と範囲

`SystemInfoService`からコントローラーのバージョン、構成、グループ特性、カレンダーを取得する独立した低レイヤーPython gRPCクライアントAPIを提供する。

- 配置: `src/client/services/system_info.py`の`SystemInfoAPI`とサービス固有の公開型・変換。共通型は`src/client/types/common.py`。
- 対象は下記4 unary RPC。`SystemInfoAPI(channel)`はgRPCチャネルを受け取る。
- `RCSClient`統合では`client.system`として登録する。ワークフロー追加は対象外とし、詳細は[Python API共通契約](./ynx-lib-api.md#今回のrcsclient統合)に従う。
- フロントエンド: No。独立バックエンド/API: No。Python gRPCクライアントAPI: Yes。
- AI開発: No。
- 共通規約は[Python API共通契約](./ynx-lib-api.md)と[パッケージ共通仕様](../ynx_lib-package-spec.md)に従う。

## RPCと入力

| Pythonメソッド | gRPC RPC | protobuf request | 返却型 | 用途 |
|---|---|---|---|---|
| `get_firmware_version(timeout: float \| None = None)` | `GetFirmwareVersion` | 空の`GetFirmwareVersionRequest` | `GetFirmwareVersionResponse` | コントローラー形式とソフトウェアバージョン |
| `get_configuration(timeout: float \| None = None)` | `GetConfiguration` | 空の`GetConfigurationRequest` | `GetConfigurationResponse` | コントローラー構成 |
| `get_group_properties(group_no: int, timeout: float \| None = None)` | `GetGroupProperties` | `GetGroupPropertiesRequest` | `GetGroupPropertiesResponse` | 指定グループの特性 |
| `get_calendar(timeout: float \| None = None)` | `GetCalendar` | 空の`GetCalendarRequest` | `GetCalendarResponse` | コントローラーのカレンダー情報 |

RPCはいずれも`SystemInfoService`に属する。

| 引数 | 必須性・型・既定値 | 検証と送信 |
|---|---|---|
| `group_no` | `get_group_properties`の必須`int` | protobuf `int32`、厳密な`int`のみ。`bool`、`IntEnum`を含むその他の型と、範囲外（−2147483648未満または2147483647超）を拒否する。値をそのままrequestの`group_no`へ設定する。資料に追加の範囲指定はない。省略はPythonの`TypeError`。 |
| `timeout` | 全メソッドで任意、注釈`float \| None`、既定`None` | gRPC通信timeout（秒）。実行時は`int`、`float`、`None`を受け付け、`bool`やその他の型は拒否する。値域を独自に制限せず、そのままgRPCへ渡す。省略・`None`は無制限。requestには含めない。 |

値・型の不正はRPC送信前に`YNXValidationError`とし、対象引数と期待する条件を日本語で通知する。入力の暗黙変換・丸め・自動補正を行わない。

## 共通出力・エラー

各RPCは対応する独自の`NamedTuple`レスポンス型を1つ返す。全型は共通属性として次の属性を直下に持つ。protobuf型や汎用`value`は公開しない。

| 属性 | 型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | `code: int`にメーカーstatus番号、`name: str`にメーカーstatus名を保持する。 |
| `timestamp` | `int \| None` | 応答にメッセージが存在すればメーカー`int64`値を保持し、不在なら`None`。コントローラー起動後の経過時間でI/Oサイクルごとに増加する。 |

全RPC共通のstatusは`STATUS_UNSPECIFIED` = 0、`STATUS_SUCCESS` = 1、`STATUS_UNKNOWN_ERROR` = 2。`GetGroupProperties`にはさらに`STATUS_GROUP_NO_OUTRANGE` = 3がある。未知のstatusは受信番号と`UNKNOWN_STATUS_<番号>`を保持する。コントローラーの失敗statusも例外にせず、他の応答フィールドとともに返す。gRPC接続・通信・タイムアウト失敗は`YNXTransportError`とする。

## RPC固有の出力

以下の属性はそれぞれ上記共通属性に加えてレスポンス直下に公開する。スカラー値はメーカー応答の値をそのまま返す。

### `GetFirmwareVersionResponse`

| 属性 | 型 | 内容 |
|---|---|---|
| `string_version_firmware` | `str` | ファームウェアバージョン文字列。 |
| `controller_type` | `ControllerType \| int` | コントローラー種別。未知値は元の`int`。 |
| `version` | `VersionFirmware` | versionメッセージを独自型に変換する。不在なら全属性が`0`の`VersionFirmware`。 |

`VersionFirmware`の全属性はいずれもメーカー`int32`を保持する`int`。

| 属性 | 意味 |
|---|---|
| `major_version` | メジャーバージョン |
| `minor_version` | マイナーバージョン |
| `user_version` | ユーザーバージョン |
| `user_code` | ユーザーコード |

### `GetConfigurationResponse`

| 属性 | 型 | 内容 |
|---|---|---|
| `group_bit` | `int` | メーカー`uint32`。有効グループのビット列。LSBがグループ0。 |
| `group_num` | `int` | メーカー`int32`。有効な制御グループの合計数。 |
| `robot_num` | `int` | メーカー`int32`。有効なロボットの合計数。 |
| `base_num` | `int` | メーカー`int32`。有効なベースの合計数。 |
| `station_num` | `int` | メーカー`int32`。有効なステーションの合計数。 |

### `GetGroupPropertiesResponse`

| 属性 | 型 | 内容 |
|---|---|---|
| `properties` | `GroupProperties` | propertiesメッセージを独自型に変換する。不在時の値は下記のとおり。 |

`GroupProperties`の全属性:

| 属性 | 型 | 内容 |
|---|---|---|
| `group_name` | `str` | グループ名。 |
| `group_type` | `GroupType \| int` | グループ種別。未知値は元の`int`。 |
| `robot_no` | `int \| None` | メーカー`int32`。oneofで選択されたロボット番号。未選択なら`None`。 |
| `base_no` | `int \| None` | メーカー`int32`。oneofで選択されたベース番号。未選択なら`None`。 |
| `station_no` | `int \| None` | メーカー`int32`。oneofで選択されたステーション番号。未選択なら`None`。 |
| `axis_num` | `int` | メーカー`int32`。軸数。 |
| `axis_bit` | `int` | メーカー`uint32`。配列中の有効軸を示すビット。LSBは最初の軸。 |
| `axis_types` | `list[AxisType \| int]` | 軸種別の配列。未知値は元の`int`。 |
| `max_linear_speed` | `float` | メーカー`double`。直動最高速度（mm/sec）。 |
| `max_rotational_speed` | `float` | メーカー`double`。回転動作最高速度（degree/sec）。 |
| `max_joint_speeds` | `list[float]` | メーカー`double`配列。関節動作最大速度。回転軸はdegree/sec、直線軸はmm/sec。資料では配列サイズは8固定。 |
| `max_axis_limits` | `list[float]` | メーカー`double`配列。最大軸限度。回転軸は度、直線軸はmm。 |
| `min_axis_limits` | `list[float]` | メーカー`double`配列。最小軸限度。 |

3つの番号はprotobufのoneof `no`に属する。選択された値は0でも保持し、残りを`None`とする。いずれも未選択なら全て`None`。配列は`axis_bit`でフィルターしたり長さを補正したりせず、受信した要素・順序をそのままlistで返す。

properties不在時は`group_name=""`、`group_type=GroupType.UNSPECIFIED`、3つの番号はすべて`None`、`axis_num=0`、`axis_bit=0`、`axis_types=[]`、`max_linear_speed=0.0`、`max_rotational_speed=0.0`、`max_joint_speeds=[]`、`max_axis_limits=[]`、`min_axis_limits=[]`とする。statusの成否によらず同じ変換を行う。

### `GetCalendarResponse`

| 属性 | 型 | 内容 |
|---|---|---|
| `year` | `int` | 年 |
| `month` | `int` | 月 |
| `day` | `int` | 日 |
| `hour` | `int` | 時 |
| `minute` | `int` | 分 |
| `second` | `int` | 秒 |
| `millisecond` | `int` | ミリ秒 |

各属性はメーカー`int32`をそのまま保持する。`datetime`への変換、妥当性の検証・補正はしない。

## 公開Enum

独自`IntEnum`の既知値は対応メンバーに変換し、未知数値は元の`int`で保持する。

| 型 | メンバーと値 |
|---|---|
| `ControllerType` | `UNSPECIFIED` = 0、`YNX1000` = 1 |
| `GroupType` | `UNSPECIFIED` = 0、`ROBOT` = 1、`BASE` = 2、`STATION` = 3 |
| `AxisType` | `UNSPECIFIED` = 0、`UNKNOWN` = 1、`ROTATE` = 2、`LINEAR` = 3 |

## 受け入れ条件

- 4 RPCそれぞれのモックテストで、対応requestとtimeoutの送信、固有レスポンス型、すべての応答フィールドを確認する。
- timeoutの省略・`None`・`int`・`float`をそのまま渡し、`bool`等の不正型を送信前に拒否する。`group_no`はint32両端とその外側、不正型（`bool`、`IntEnum`を含む）、省略時を確認する。
- 各RPCで成功・失敗・未知statusの番号と名前を保持し、失敗statusでも例外にしない。timestampの有無と値、gRPC通信失敗とtimeout失敗時の`YNXTransportError`を確認する。
- versionとpropertiesが不在の場合、成功・失敗statusのそれぞれで上記の全既定値と型を確認し、明示的なゼロ・空データとの区別ができないことを確認する。存在時の値、各oneof選択（値0を含む）と未選択、既知・未知Enum、全配列の要素と順序を保持する。カレンダーの各値は補正せず返す。
- 公開入出力にprotobufを露出しない。型情報の整備とワークフローは後続工程とし、`RCSClient`統合は共通契約の受け入れ条件に従う。
- 実機確認は今回行わず、ユーザーが別途安全に実施する。今回のモック受け入れに含めず、実機確認済みとは扱わない。

## 対象外の将来ToDo

`GetGroupId`と`GetGroupPropertiesEx`は生成stubにあるが現行マニュアルに記載がないため今回対象外とする。将来、根拠資料と要件を確認する。全stub RPC公開の全体目標および実装開始ゲートは、今回これらの実装を要求しない。

## 根拠

- [メーカー資料 §11 SystemInfoService](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-1-SystemInfoService): API定義§11.2、[calendar request](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-1-GetCalendarRequest)・[response](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-2-GetCalendarResponse)、[configuration request](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-3-GetConfigurationRequest)・[response](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-4-GetConfigurationResponse)、[firmware request](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-5-GetFirmwareVersionRequest)・[response](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-6-GetFirmwareVersionResponse)、[group request](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-7-GetGroupPropertiesRequest)・[response](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-8-GetGroupPropertiesResponse)。
- [GroupProperties](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-9-GroupProperties)、[VersionFirmware](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-10-VersionFirmware)、statusとEnumは同資料§11.3.11–17、[Timestamp](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-18-Timestamp)。
- 生成[protobuf](../../src/gen/system_info_pb2.py)・[stub](../../src/gen/system_info_pb2_grpc.py)・[timestamp定義](../../src/gen/timestamp_pb2.py)。資料のフィールド・Enum値と生成定義は一致する。timestampの存在判定と番号oneofの選択判定はprotobuf定義に基づく。versionとpropertiesの不在にはprotobuf既定値を使う。
- 対象・公開API・入力検証・変換・受け入れ条件はユーザー合意に基づく。
