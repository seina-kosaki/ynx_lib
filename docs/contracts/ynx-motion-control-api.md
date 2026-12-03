# MotionControl API契約

共通の応答型、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](../low-level-response-interface-spec.md)に従う。

## 目的と範囲

`MotionControlService`の動作開始・停止をPython gRPCクライントの低レイヤーAPIとして提供する。対象は同サービスの全3 RPCで、ワークフローは設けない。ターゲット送信は対象外。

- 配置: `src/client/services/motion_control.py`の`MotionControlAPI`。共通型は既存の`src/client/types/common.py`を使う。
- `RCSClient`統合では`client.motion`として登録する。詳細は[Python API共通契約](./ynx-lib-api.md#今回のrcsclient統合)に従う。
- フロントエンド: No。独立したバックエンド/API: No。Python gRPCクライアントAPI: Yes。
- AI開発: No。

## RPC

3 RPCはいずれもunary RPCで、メーカーのリクエストメッセージは空。必須引数はなく、各メソッドは`timeout: float | None = None`を任意に受け取る。

| Pythonメソッド | gRPC RPC | protobufリクエスト | 独自レスポンス型 | 動作 |
|---|---|---|---|---|
| `start_motion(timeout: float | None = None)` | `MotionControlService.StartMotion` | `StartMotionRequest` | `StartMotionResponse` | キューのターゲットを取得して動作を開始する。キューが空になり停止した後も、新しいターゲットを送ると再度開始する。 |
| `stop_motion(timeout: float | None = None)` | `MotionControlService.StopMotion` | `StopMotionRequest` | `StopMotionResponse` | ターゲット実行を中断して動作を停止する。 |
| `abort_motion(timeout: float | None = None)` | `MotionControlService.AbortMotion` | `AbortMotionRequest` | 動作を停止してサーボ電源をオフにする。ターゲットキューは消去しない。 |

ロボットの移動には、事前または`StartMotion`後にTargetControlによるターゲット送信が必要。

## 全RPC共通の入出力・エラー

- `timeout`はgRPC通信のtimeoutで、`None`なら無制限としてそのままgRPCへ渡す。既存サービスに準じ`int`、`float`、`None`を受け付け、`bool`や文字列などは送信前に`YNXValidationError`とする。暗黙変換や根拠のない値域制限は行わない。
- 各RPCは対応する独自レスポンス型を返す。共通`APIResponse`メタデータの`status: StatusCode`と`timestamp: int | None`を直下に公開し、汎用`value`やprotobuf型を公開しない。timestampが応答に存在しない場合は`None`。
- 各レスポンスのメーカーstatus定義は共通で、`STATUS_UNSPECIFIED` = 0、`STATUS_SUCCESS` = 1、`STATUS_UNKNOWN_ERROR` = 2。`StatusCode`は番号とメーカー名を保持し、未知の番号は`UNKNOWN_STATUS_<番号>`という名前で保持する。
- コントローラーstatusが失敗でも例外にせず応答に保持する。gRPC接続・通信・タイムアウト失敗は`YNXTransportError`とする。
- 以上は3 RPCすべてに適用し、その他は[Python API共通契約](./ynx-lib-api.md)と[パッケージ共通仕様](../ynx_lib-package-spec.md)に従う。

## 受け入れ条件

- 3 RPCそれぞれのモック検証で、空リクエストとtimeoutの送信、正常応答の固有型・status・timestamp、timestamp不在時の`None`を確認する。
- 各RPCでコントローラーstatus失敗を応答として保持し、既知statusの番号・名称と未知statusの番号・名称を保持すること、gRPCエラーが`YNXTransportError`になることを確認する。
- 各RPCでtimeoutの省略・`None`・数値を確認し、`bool`や文字列などの不正入力はRPC送信前に`YNXValidationError`となることを確認する。
- ワークフローは今回追加せず、`RCSClient`統合は共通契約の受け入れ条件に従う。
- 本サービスの実機確認は今回延期する。ユーザーが別途実機確認を行うため、今回のモック受け入れには実機確認を含めず、実機確認済みとは扱わない。共通仕様の実機確認方針は変更しない。

## 根拠

- [リファレンスマニュアル §8](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-8-1-MotionControlService)、[Start request](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-28-StartMotionRequest)、[Start response](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-29-StartMotionResponse)、[Stop request](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-32-StopMotionRequest)、[Stop response](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-33-StopMotionResponse)、[Abort request](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-1-AbortMotionRequest)、[Abort response](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-2-AbortMotionResponse)。
- メーカーstatus定義: [Start](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-50-StartMotionResponse.Status)、[Stop](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-52-StopMotionResponse.Status)、[Abort](../../HW2481228_service_markdown/リファレンスマニュアル.md#sec-10-3-38-AbortMotionResponse.Status)。
- 生成protobuf・stub: [`motion_api_pb2.py`](../../src/gen/motion_api_pb2.py)、[`motion_api_pb2_grpc.py`](../../src/gen/motion_api_pb2_grpc.py)。既存サービスの規約: [`mode_get.py`](../../src/client/services/mode_get.py)。
