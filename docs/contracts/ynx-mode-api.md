# Mode API契約

共通の応答型、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](../low-level-response-interface-spec.md)に従う。

## 対象と利用形態

- 提供側: Pythonパッケージ`ynx_lib`の`ModeGetAPI`(`client.mode`)。
- 対象gRPCサービス: `ModeGetService`。
- 対象RPC: `GetMode`、`GetSecurityMode`。
- 根拠: [リファレンスマニュアル](../../HW2481228_service_markdown/リファレンスマニュアル.md)のModeGetServiceとリンク先データ定義(資料p.65-69)、`src/gen/mode_get_pb2*.py`。
- 共通規約は`docs/ynx_lib-package-spec.md`の「サービス実装工程(共通規約)」「サービス別引数規約」「RPCフィールド・入力制約記述規約」「戻り値とstatus」に従う。
- PythonライブラリAPIを対象とし、独立したHTTPサーバー/APIは設けない。
- フロントエンド: 不要。バックエンド: Pythonパッケージ。AI開発: 対象外。
- protobufメッセージ型は公開せず、パッケージ独自型へ変換する。
- 参照実装: `src/client/services/job_control.py`。書式は[ynx-job-api.md](ynx-job-api.md)に合わせる。

## 配置

| 対象 | 配置 |
|---|---|
| 共通型`APIResponse`、`StatusCode` | `src/client/types/common.py` |
| Mode固有の型・helper・変換、`ModeGetAPI` | `src/client/services/mode_get.py` |
| 接続管理と`client.mode`属性の公開のみ | `src/client/rcs_client.py` |

- 旧`rcs_client.py`内の`ModeGetAPI`は`mode_get.py`へ移設し、`rcs_client.py`からimportする。
- `rcs_client.Mode`との名前衝突を避けるため、Mode列挙型の名称は`ModeType`とする。

## 共通規約

各メソッドはgRPC通信の`timeout: float | None = None`を任意に受け取る。既定は無制限とする。
Requestは空であり、必須引数はない。

各RPCはRPC固有の`NamedTuple`レスポンス型を返す。`APIResponse`は継承せず、
`status`、`timestamp`、結果を同じオブジェクトの直下に公開する。
汎用`value`属性やprotobufのメッセージ階層を公開しない。

- `status`はメーカー応答の値を`StatusCode`として公開する。
- `timestamp`は`int | None`とし、メーカー応答に存在しない場合は`None`とする。
- コントローラーの`status`が失敗(`STATUS_UNKNOWN_ERROR`など)でも、モード値が定義済みなら通常のレスポンスとして返す。
  この場合も`mode`、`remote`、`security_mode`は下記の変換規則に従い、補正しない。
  成否は`status`で判断する。
- gRPC接続・通信・タイムアウト失敗は`YNXTransportError`とする。API名は`ModeGetService.GetMode`形式で示す。
- 入力の不適合は`YNXValidationError`(日本語メッセージ)とする。
- 暗黙の変換、丸め、補正を行わない。根拠資料にない範囲制約を追加しない。

## 公開型

### StatusCode

| 名前 | 値 |
|---|---:|
| `STATUS_UNSPECIFIED` | 0 |
| `STATUS_SUCCESS` | 1 |
| `STATUS_UNKNOWN_ERROR` | 2 |

未知の値は`UNKNOWN_STATUS_<n>`(`<n>`は受信した数値)として公開する。

### ModeType

| 名前 | 値 |
|---|---:|
| `UNSPECIFIED` | 0 |
| `TEACH` | 1 |
| `PLAY` | 2 |

### SecurityModeType

| 名前 | 値 |
|---|---:|
| `UNSPECIFIED` | 0 |
| `OPERATION` | 1 |
| `EDIT` | 2 |
| `MANAGEMENT` | 3 |
| `SAFETY` | 4 |
| `ONETIME_MANAGEMENT` | 5 |

### 値の変換規則

- 定義済みの値は対応する独自Enumメンバーへ変換する。
- `*_UNSPECIFIED(0)`は加工せずEnumメンバー(`UNSPECIFIED`)として返す。
- `mode`または`security_mode`がEnumにない数値の場合は、statusの成否にかかわらず、フィールド名と受信値を示す`ValueError`を送出する。
- `remote`は`int`でcontrollerの値をそのまま返す。bool変換や範囲検証はせず、0/1以外でも例外にしない。

## GetMode

- Pythonメソッド: `get_mode(timeout: float | None = None)`
- gRPC RPC: `GetMode`

### 入力

| 引数 | 公開Python型 | 必須性 | 既定値・制約 |
|---|---|---|---|
| `timeout` | `float \| None` | 任意 | `None`(無制限)。数値または`None`のみ許可し、`bool`は不可 |

### 出力

戻り値は`GetModeResponse`とする。

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int \| None` | メーカー応答時刻 |
| `mode` | `ModeType` | 動作モード |
| `remote` | `int` | リモート。`0`=OFF、`1`=ON(説明のみ。変換・検証しない) |

## GetSecurityMode

- Pythonメソッド: `get_security_mode(timeout: float | None = None)`
- gRPC RPC: `GetSecurityMode`

### 入力

| 引数 | 公開Python型 | 必須性 | 既定値・制約 |
|---|---|---|---|
| `timeout` | `float \| None` | 任意 | `None`(無制限)。数値または`None`のみ許可し、`bool`は不可 |

### 出力

戻り値は`GetSecurityModeResponse`とする。

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int \| None` | メーカー応答時刻 |
| `security_mode` | `SecurityModeType` | セキュリティモード |

## データ項目の意味と根拠

| 項目 | 資料上の型 | 意味 | 根拠 |
|---|---|---|---|
| `mode` | `GetModeResponse.Mode` | 動作モード(`MODE_UNSPECIFIED`=0、`MODE_TEACH`=1、`MODE_PLAY`=2) | p.68 |
| `remote` | `int32` | リモート。0:OFF、1:ON | p.68 |
| `security_mode` | `GetSecurityModeResponse.SecurityMode` | セキュリティモード。値0-5は上表のとおり | p.69 |
| `status` | `Status` | `STATUS_UNSPECIFIED`=0、`STATUS_SUCCESS`=1、`STATUS_UNKNOWN_ERROR`=2 | p.68-69 |
| `timestamp` | `Timestamp` | 応答時刻。資料に説明なし | p.68-69 |

## 互換性への影響(破壊的変更)

- `GetModeResponse`と`GetSecurityModeResponse`はfrozen dataclassおよび`APIResponse`継承ではなくなる。既存の属性名、分割代入順、status、timestampは維持する。`.as_tuple`は追加しない。
- 定義外のモード値を素の`int`で返していた動作を`ValueError`に変更する。他サービスは変更しない。
- RPC入力と通信動作は維持する。公開型情報は変更後の型と整合させる。

## 受け入れ条件

- 全RPC(`GetMode`、`GetSecurityMode`)のモックテストで次を確認する。
  - 正常系。
  - controller statusが失敗の場合に、値を補正せず返しつつ`status`が失敗であること。
  - 通信失敗で`YNXTransportError`(API名`ModeGetService.GetMode`/`ModeGetService.GetSecurityMode`)となること。
  - `timeout`の型不一致(`bool`や文字列)で`YNXValidationError`となること。
  - `ModeType`、`SecurityModeType`の各Enum値と、`StatusCode`の既知の番号・名称および未知の`status`の`UNKNOWN_STATUS_<n>`。
  - 定義外の`mode`/`security_mode`値で、フィールド名と受信値を示す`ValueError`が発生すること。成功・失敗statusのいずれでも検証する。
  - `remote`が0、1、その他の値でそのまま`int`で返ること。
  - `timestamp`がない応答で`None`となること。
- 応答が`NamedTuple`であり、属性アクセスと直接分割の値・順序・型が[共通応答仕様](../low-level-response-interface-spec.md#mode)に一致することをモックで確認する。
- VS CodeのPylanceで、両メソッドの戻り値を直接分割した各変数に、順序に対応する型が表示されることを確認する。
- [実機確認スクリプト仕様](../service-device-check-spec.md#modeget)に従い手動確認できること。実機操作は自動テストに含めない。

