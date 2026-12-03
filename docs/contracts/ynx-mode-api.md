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

各RPCはRPC固有レスポンス型を返す。レスポンス型は`APIResponse`を継承し、
`status`、`timestamp`、結果を同じオブジェクトの直下に公開する。
汎用`value`属性やprotobufのメッセージ階層を公開しない。

- `status`はメーカー応答の値を`StatusCode`として公開する。
- `timestamp`は`int | None`とし、メーカー応答に存在しない場合は`None`とする。
- コントローラーの`status`が失敗(`STATUS_UNKNOWN_ERROR`など)でも通常のレスポンスとして返す。
  この場合も`mode`、`remote`、`security_mode`はレスポンスの値を下記の変換規則でそのまま返し、補正しない。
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
- Enumに無い未知の数値は、例外にせず素の`int`で返す。
- `remote`は`int`でcontrollerの値をそのまま返す。bool変換や範囲検証はせず、0/1以外でも例外にしない。

## GetMode

- Pythonメソッド: `get_mode(timeout: float | None = None)`
- gRPC RPC: `GetMode`

### 入力

| 引数 | 公開Python型 | 必須性 | 既定値・制約 |
|---|---|---|---|
| `timeout` | `float | None` | 任意 | `None`(無制限)。数値または`None`のみ許可し、`bool`は不可 |

### 出力

戻り値は`GetModeResponse`とする。

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `mode` | `ModeType | int` | 動作モード。未知の値は`int` |
| `remote` | `int` | リモート。`0`=OFF、`1`=ON(説明のみ。変換・検証しない) |

## GetSecurityMode

- Pythonメソッド: `get_security_mode(timeout: float | None = None)`
- gRPC RPC: `GetSecurityMode`

### 入力

| 引数 | 公開Python型 | 必須性 | 既定値・制約 |
|---|---|---|---|
| `timeout` | `float | None` | 任意 | `None`(無制限)。数値または`None`のみ許可し、`bool`は不可 |

### 出力

戻り値は`GetSecurityModeResponse`とする。

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `security_mode` | `SecurityModeType | int` | セキュリティモード。未知の値は`int` |

## データ項目の意味と根拠

| 項目 | 資料上の型 | 意味 | 根拠 |
|---|---|---|---|
| `mode` | `GetModeResponse.Mode` | 動作モード(`MODE_UNSPECIFIED`=0、`MODE_TEACH`=1、`MODE_PLAY`=2) | p.68 |
| `remote` | `int32` | リモート。0:OFF、1:ON | p.68 |
| `security_mode` | `GetSecurityModeResponse.SecurityMode` | セキュリティモード。値0-5は上表のとおり | p.69 |
| `status` | `Status` | `STATUS_UNSPECIFIED`=0、`STATUS_SUCCESS`=1、`STATUS_UNKNOWN_ERROR`=2 | p.68-69 |
| `timestamp` | `Timestamp` | 応答時刻。資料に説明なし | p.68-69 |

## 互換性への影響(破壊的変更)

- 既存`get_mode`のタプル戻り値`(status, remote, mode)`を`GetModeResponse`へ変更する。
- `src/test/test_rsc.py`の`get_mode`呼び出しは戻り値の形が変わるため影響範囲に含める。
- 公開型・シグネチャの変更に伴い、`py.typed`、`.pyi`、ルートexportを同期する。

## 受け入れ条件

- 全RPC(`GetMode`、`GetSecurityMode`)のモックテストで次を確認する。
  - 正常系。
  - controller statusが失敗の場合に、値を補正せず返しつつ`status`が失敗であること。
  - 通信失敗で`YNXTransportError`(API名`ModeGetService.GetMode`/`ModeGetService.GetSecurityMode`)となること。
  - `timeout`の型不一致(`bool`や文字列)で`YNXValidationError`となること。
  - `ModeType`、`SecurityModeType`の各Enum値と、`StatusCode`の既知の番号・名称および未知の`status`の`UNKNOWN_STATUS_<n>`。
  - 未知の`mode`/`security_mode`値が素の`int`で返ること。
  - `remote`が0、1、その他の値でそのまま`int`で返ること。
  - `timestamp`がない応答で`None`となること。
- `.pyi`とルートexportが公開型・シグネチャと同期していること。

