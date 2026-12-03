# AlarmControl API契約

共通の応答型、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](../low-level-response-interface-spec.md)に従う。

## 対象

`AlarmControlService`の次のRPCを公開する。

- `GetAlarmError`
- `ClearAlarmError`
- `SetAlarm`

## GetAlarmError

### 入力

リクエストフィールドはない。
引数は不要。
gRPC通信の`timeout`を任意指定でき、省略時は無制限とする。

### 出力

戻り値は`GetAlarmErrorResponse`とする。エラー・アラーム一覧は`value`に包まず、
レスポンス直下の属性として公開する。

| 属性 | 型 |
|---|---|
| `status` | `StatusCode` |
| `timestamp` | `int \| None` |
| `errors` | `list[ErrorItem]` |
| `alarms` | `list[AlarmItem]` |

`Error`項目は次を含む。

- `code`
- `message`
- `control_group`
- `sub_code`
- `sub_code_type`
- `sub_code_text`
- `date`

`Alarm`項目は次を含む。

- `code`
- `message`
- `control_group`
- `sub_code`
- `sub_code_type`
- `sub_code_text`
- `optional_text`
- `date`

## ClearAlarmError

### 入力

リクエストフィールドはない。
引数は不要。
gRPC通信の`timeout`を任意指定でき、省略時は無制限とする。

### 出力

`ClearAlarmErrorResponse`を返す。結果データはなく、共通応答属性のみを持つ。

| 属性 | 型 |
|---|---|
| `status` | `StatusCode` |
| `timestamp` | `int \| None` |

## SetAlarm

### 入力

| 引数 | 型 | 必須性 | 説明 |
|---|---|---|---|
| `alarm_code` | int | 必須 | 設定するアラームコード。8000〜8999 |
| `alarm_message` | str | 必須 | アラームに表示するメッセージ。最大32バイト |
| `sub_code` | int | 必須 | サブコード。0〜255 |

`timeout`はgRPC通信に対する任意のtimeout秒数であり、省略時は無制限とする。
コントローラーAPI固有の待ち時間とは区別する。

### 出力

`SetAlarmResponse`を返す。結果データはなく、共通応答属性のみを持つ。

| 属性 | 型 |
|---|---|
| `status` | `StatusCode` |
| `timestamp` | `int \| None` |

`sub_code`は参照資料と生成済みリクエスト定義にoptional指定がないため必須とする。

## 参照資料との対応

- `GetAlarmErrorResponse`, `ClearAlarmErrorResponse`, `SetAlarmResponse`のtimestampとstatusは、それぞれ公開レスポンスへ含める。
- `SetAlarmRequest`の`alarm_code`、`alarm_message`、`sub_code`はすべて必須引数として扱う。
- `alarm_code`の範囲は8000〜8999、`alarm_message`の最大長は32バイト、`sub_code`の範囲は0〜255。
- 参照: [リファレンスマニュアル](../../HW2481228_service_markdown/リファレンスマニュアル.md)のAlarmControlServiceとリンク先データ定義、原本p.36〜40。

