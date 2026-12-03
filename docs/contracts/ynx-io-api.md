# IO API契約

共通の応答型、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](../low-level-response-interface-spec.md)に従う。

## 対象と利用形態

- 提供側: Pythonパッケージ`ynx_lib`の`IOServiceAPI`。
- 対象gRPCサービス: `IOService`。
- 対象RPC: `GetIOStatus`、`GetIOStatusStream`、`SetIOStatus`。
- PythonライブラリAPIを対象とし、独立したHTTPサーバー/APIは設けない。
- フロントエンド: 不要。
- AI開発: 対象外。
- protobufメッセージ型は公開せず、パッケージ独自型へ変換する。

## 共通規約

各メソッドはgRPC通信の`timeout: float | None = None`を受け取る。
これはコントローラー固有の待ち時間とは別である。

各RPCはRPC固有レスポンス型を返す。レスポンス型は共通の`APIResponse`メタデータを持ち、
`status`、`timestamp`、結果を同じオブジェクトの直下に公開する。
汎用`value`属性やprotobufのメッセージ階層を公開しない。

コントローラーの`status`が失敗を表す場合も通常のレスポンスとして返す。
通信失敗は`YNXTransportError`、入力の型または範囲の不適合は`YNXValidationError`とする。
入力値の暗黙変換、丸め、切り詰め、自動補正を行わない。
根拠資料にない入力制約は追加しない。

すべてのIO RPCで、メーカー応答の`status`を`StatusCode`として公開する。
`timestamp`は`int | None`とし、メーカー応答に存在しない場合は`None`とする。

## IOアドレス範囲

以下の範囲は両端を含む。`GetIOStatus`と`GetIOStatusStream`では取得可能な範囲、
`SetIOStatus`では書き込み可能な範囲を示す。

| アドレス範囲 | 説明 | SetIOStatus |
|---|---|---|
| 10–5127 | 汎用入力#00010～#05127 | 不可 |
| 10010–15127 | 汎用出力#10010～#15127 | 可 |
| 20010–25127 | 外部入力#20010～#25127 | 不可 |
| 30010–35127 | 外部出力#30010～#35127 | 不可 |
| 40010–41607 | 専用入力#40010～#41607 | 不可 |
| 50010–53007 | 専用出力#50010～#53007 | 不可 |
| 60010–60647 | インターフェースパネル#60010～#60647 | 可 |
| 70010–79997 | 補助リレー#70010～#79997 | 不可 |
| 80010–80647 | 制御入力#80010～#80647 | 不可 |
| 82010–82207 | 疑似入力#82010～#82207 | 不可 |
| 27010–29567 | ネットワーク入力#27010～#29567 | 可 |
| 37010–39567 | ネットワーク出力#37010～#39567 | 不可 |
| 1000000–1000999 | レジスタ#1000000～#1000999 | 1000000–1000559のみ可 |

上表以外のアドレスは、RPC送信前に拒否する。

## GetIOStatus

- Pythonメソッド: `get_io_status`
- gRPC RPC: `GetIOStatus`

### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `addresses` | `list[int]` | 必須 | 最大256件。各要素は取得可能なIOアドレス範囲内 |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

マニュアルに最低件数の指定はないため、空の`addresses`をクライアントで拒否せず、
コントローラーへ渡す。

### 出力

戻り値は`GetIOStatusResponse`とする。

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `values` | `list[int]` | メーカーの`io_response[].value`を平坦化した値 |

アドレスは応答に含めない。値と要求アドレスとの対応順は、資料に保証がないため保証しない。

## GetIOStatusStream

- Pythonメソッド: `get_io_status_stream`
- gRPC RPC: `GetIOStatusStream`

### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `addresses` | `list[int]` | 必須 | 最大253件。各要素は取得可能なIOアドレス範囲内 |
| `rate` | `int` または `float` | 必須 | boolを除き、最大250Hz |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

`rate`の単位はHzである。レートにより応答サイクルが決まるが、実際のレートは
ロボットコントローラーの制御期間に応じて変動する。根拠資料にrateの最小値や既定値はないため、
それらの制約を追加しない。

マニュアルに最低件数の指定はないため、空の`addresses`をクライアントで拒否せず、
コントローラーへ渡す。

### 出力

戻り値は反復可能な公開ストリームとし、利用側から`cancel()`で途中終了できる。
各yieldは`GetIOStatusStreamResponse`とする。

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `values` | `list[int]` | メーカーの`io_response[].value`を平坦化した値 |

アドレスは応答に含めない。値と要求アドレスとの対応順は保証しない。
IOストリームは短いパルスを取りこぼす可能性がある。

## SetIOStatus

- Pythonメソッド: `set_io_status`
- gRPC RPC: `SetIOStatus`

### 入力

`writes: list[IOWrite]`を必須引数とする。`IOWrite`はパッケージ独自dataclassで、
protobufの`IORequest`を公開しない。

| `IOWrite`属性 | 公開Python型 | 制約 |
|---|---|---|
| `address` | `int` | SetIOStatusで書き込み可能な範囲内 |
| `value` | `int` | protobufの`uint32`範囲（0～4294967295） |

IO値を0/1に限定する根拠はないため、uint32の範囲を使う。
書き込み件数の上限や最低件数は資料に記載がないため、クライアント独自の件数制限を追加しない。
空の`writes`もクライアントで拒否せず、コントローラーへ渡す。

`timeout: float | None`を任意指定でき、省略時は無制限とする。

### 出力

戻り値は`SetIOStatusResponse`とする。

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `set_num` | `int` | 成功したリクエスト数 |

部分適用、原子性、ロールバックは保証しない。

## status一覧

3 RPCのstatus値は次のとおり。

| 名前 | 値 |
|---|---:|
| `STATUS_UNSPECIFIED` | 0 |
| `STATUS_SUCCESS` | 1 |
| `STATUS_UNKNOWN_ERROR` | 2 |
| `STATUS_ADDRESSES_ARRAY_SIZE_OVER` | 3 |

## 受け入れ条件

- 3 RPCの公開メソッドがそれぞれ専用レスポンス型を返す。
- 全レスポンスは`status`、`timestamp`、結果属性を直下に持ち、汎用`value`属性やprotobuf型を公開しない。
- `GetIOStatus`のアドレス数上限256、`GetIOStatusStream`の上限253を検証する。
- 指定したアドレス範囲の境界値を受け付け、範囲外をRPC送信前に拒否する。
- Streamの`rate`を必須とし、int・floatの250Hzを受け付け、boolと250Hz超過をRPC送信前に拒否する。根拠のないrateの最小値・既定値は追加しない。
- `SetIOStatus`で`IOWrite`の書き込み可能アドレス範囲とuint32値を検証する。
- `SetIOStatus`の値を0/1に限定せず、根拠のない書き込み件数上限を追加しない。
- 空のアドレス・書き込みリストをクライアントで拒否せずコントローラーへ渡す。
- ストリームは反復可能で、`cancel()`によって途中終了できる。
- コントローラーstatus失敗は通常レスポンスとして保持する。

## 参照資料

- [リファレンスマニュアル](../../HW2481228_service_markdown/リファレンスマニュアル.md)のIOService、I/Oアドレス一覧、およびリンク先データ定義、原本p.55～60
- `src/gen/io_api_pb2.py`
- `src/gen/io_api_pb2_grpc.py`
