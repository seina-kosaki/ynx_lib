# ServoPowerControl API契約

共通の応答型、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](../low-level-response-interface-spec.md)に従う。

## 目的と範囲

`ServoPowerControlService`のサーボ電源ON/OFFを、独立した低レイヤーPython gRPCクライアントAPIとして提供する。対象は同サービスの全2 unary RPC。

- 配置: `src/client/services/servo_power_control.py`の`ServoPowerControlAPI`。サービス固有レスポンス型・変換は同モジュール、共通型は既存の`src/client/types/common.py`を使う。
- `RCSClient`統合では`client.servo`として登録する。ワークフローは追加しない。詳細は[Python API共通契約](./ynx-lib-api.md#今回のrcsclient統合)に従う。
- フロントエンド: No。独立したバックエンド/API: No。Python gRPCクライアントAPI: Yes（Python）。
- AI開発: No。
- 共通の接続・設定・公開型規約は[Python API共通契約](./ynx-lib-api.md)と[パッケージ共通仕様](../ynx_lib-package-spec.md)に従う。入力・レスポンス・エラー規約は[MotionControl API契約](./ynx-motion-control-api.md)と同じとする。

## RPCと動作

| Pythonメソッド | gRPC RPC | protobufリクエスト | 独自レスポンス型 | 動作 |
|---|---|---|---|---|
| `power_on_servos(timeout: float \| None = None)` | `ServoPowerControlService.PowerOnServos` | `PowerOnServosRequest` | `PowerOnServosResponse` | コントローラーに接続されたロボットのサーボ電源を有効化する。サーボON条件を満たさない場合はメーカーの失敗statusを返す。 |
| `power_off_servos(timeout: float \| None = None)` | `ServoPowerControlService.PowerOffServos` | `PowerOffServosRequest` | `PowerOffServosResponse` | コントローラーに接続されたロボットのサーボ電源を無効化する。 |

両方のメーカーrequestは空で、必須引数・リクエストフィールドはない。制御グループ等の引数は追加しない。

処理はtimeout検証、対応する空requestによるRPC呼び出し、独自レスポンスへの変換の順とする。サーボON条件の判定結果をクライアントで成功に偽装せず、コントローラーのstatusを保持する。

## 入力・設定

| 引数 | 公開Python型（注釈） | 必須性・既定値 | 動作 |
|---|---|---|---|
| `timeout` | `float \| None` | 任意・`None` | gRPC通信timeout（秒）。実行時は`int`、`float`、`None`を受け付け、値をそのままgRPCへ渡す。省略・`None`は無制限。メーカーrequestには含めない。 |

`bool`、文字列などはRPC送信前に`YNXValidationError`とする。日本語で対象引数と期待する型が分かるように通知する。暗黙変換・自動補正・根拠のない値域制限は行わない。

## 出力・status・エラー

各RPCは対応する独自レスポンス型を1つ返す。両型とも共通`APIResponse`メタデータとして次の全属性を直下に公開し、汎用`value`やprotobuf型を公開しない。

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | `code: int`にメーカーstatus番号、`name: str`にメーカーstatus名を保持する。 |
| `timestamp` | `int \| None` | メーカーの`rcs.v1.Timestamp.time`値を保持し、不在なら`None`。 |

`timestamp`のメーカー値は`int64`で、意味はコントローラー起動後の経過時間、I/Oサイクルごとに増加する。

両RPCのメーカーstatus定義は共通で、資料・protobufともに以下の3値で一致する。

| 番号 | メーカーstatus名 |
|---|---|
| 0 | `STATUS_UNSPECIFIED` |
| 1 | `STATUS_SUCCESS` |
| 2 | `STATUS_UNKNOWN_ERROR` |

- 未知のstatus番号も保持し、名前を`UNKNOWN_STATUS_<番号>`とする。
- コントローラーの失敗statusは例外にせず、対応レスポンスに保持する。サーボON条件失敗を独自のstatus番号へ割り当てず、返された値をそのまま扱う。
- gRPC接続・通信・タイムアウト失敗は`YNXTransportError`とする。
- timeoutの入力検証失敗は`YNXValidationError`とし、RPCを送信しない。

## 受け入れ条件

以下を2 RPCそれぞれのモックテストで確認する。

- 対応RPCへ、対応する空requestを送信する。
- timeoutの省略・明示的な`None`・`int`・`float`で、値をそのままgRPCへ渡す。`bool`や文字列などは送信前に`YNXValidationError`となる。
- 正常応答はRPC固有の独自レスポンス型となり、全既知statusの番号・名称、未知statusの番号と`UNKNOWN_STATUS_<番号>`を保持する。
- 既知の失敗statusは例外にせず応答に保持し、サーボON条件失敗を成功に偽装しない。
- timestampが存在する場合はその値、不在の場合は`None`を返す。公開入出力にprotobuf型や汎用`value`を露出しない。
- gRPC通信失敗とタイムアウト失敗を`YNXTransportError`にする。

`RCSClient`統合は共通契約の受け入れ条件に従い、ワークフローは今回追加しない。

本サービスの実機確認は今回行わず、ユーザーが別途実施する。今回のモック受け入れに実機確認を含めず、実機確認済みとは扱わない。[共通の実機確認方針](../ynx_lib-package-spec.md#サービス実装工程共通規約)は変更しない。

## 契約と根拠資料の対応

メーカー資料と生成protobuf/stubを照合し、全2 RPC、空request、応答フィールド、status定義の一致を確認した。

| 契約項目 | メーカー資料 | 生成定義 |
|---|---|---|
| 全2 unary RPC・サーボON条件失敗を含む動作 | [§9 ServoPowerControlService](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-9-1-ServoPowerControlService)（§9.2.1、§9.2.2） | [`motion_api_pb2.py`](../../src/gen/motion_api_pb2.py)の`ServoPowerControlService`、[`motion_api_pb2_grpc.py`](../../src/gen/motion_api_pb2_grpc.py)の`ServoPowerControlServiceStub` |
| PowerOnの空request・応答 | [§10.3.14 request](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-14-PowerOnServosRequest)、[§10.3.15 response](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-15-PowerOnServosResponse)、[§10.3.43 status](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-43-PowerOnServosResponse.Status) | [`motion_api_pb2.py`](../../src/gen/motion_api_pb2.py)の`PowerOnServosRequest`、`PowerOnServosResponse`、同`Status` |
| PowerOffの空request・応答 | [§10.3.12 request](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-12-PowerOffServosRequest)、[§10.3.13 response](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-13-PowerOffServosResponse)、[§10.3.42 status](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-42-PowerOffServosResponse.Status) | [`motion_api_pb2.py`](../../src/gen/motion_api_pb2.py)の`PowerOffServosRequest`、`PowerOffServosResponse`、同`Status` |
| timestampの型・意味 | [§11.3.18 Timestamp](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-11-3-18-Timestamp) | [`timestamp_pb2.py`](../../src/gen/timestamp_pb2.py)の`Timestamp.time` |

公開メソッド名、配置、timeout、独自レスポンス、例外、受け入れ条件はユーザー合意に基づく。共通型は[`types/common.py`](../../src/client/types/common.py)、既存規約の実装は[`motion_control.py`](../../src/client/services/motion_control.py)を参照する。
