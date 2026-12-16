# RealtimeMonitor API契約

共通の応答型、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](../low-level-response-interface-spec.md)に従う。

## 対象と利用形態

- 提供側: Pythonパッケージ`ynx_lib`の`RealtimeMonitorAPI`(`client.monitor`)。
- 対象gRPCサービス: `RealtimeMonitorService`。
- 対象RPC: 14個（単発7個、ストリーム7個）。
  - 単発: `GetPulse`、`GetAxesPos`、`GetCartesianPos`、`GetFeedbackPulse`、`GetFeedbackAxesPos`、`GetFeedbackCartesianPos`、`GetFeedbackTorque`
  - ストリーム: `GetPulseStream`、`GetAxesPosStream`、`GetCartesianPosStream`、`GetFeedbackPulseStream`、`GetFeedbackAxesPosStream`、`GetFeedbackCartesianPosStream`、`GetFeedbackTorqueStream`
- 根拠: [リファレンスマニュアル](../../HW2481228_service_markdown/リファレンスマニュアル.md)のRealtimeMonitorServiceとリンク先データ定義(資料p.71-86)、`src/gen/position_types_pb2.py`、`src/gen/monitor_api_pb2*.py`。
- 共通規約は`docs/ynx_lib-package-spec.md`に従う。
- PythonライブラリAPIを対象とし、独立したHTTPサーバー/APIは設けない。
- フロントエンド: 不要。バックエンド: Pythonパッケージ。AI開発: 対象外。
- protobufメッセージ型は公開せず、パッケージ独自型へ変換する。

## 配置

| 対象 | 配置 |
|---|---|
| 共有位置型`PulsePos`、`AxesPos`、`CartesianPos`、`PosConfig`、関連enum | `src/client/types/position.py` |
| Monitor固有の型・helper・変換、`RealtimeMonitorAPI` | `src/client/services/realtime_monitor.py` |
| 接続管理と`client.monitor`属性の公開のみ | `src/client/rcs_client.py` |

位置型は複数サービス（Target、Variable）で共有するため、`types/position.py`に集約する。

## 共通規約

各メソッドはgRPC通信の`timeout: float | None = None`を任意に受け取る。既定は無制限とする。

各RPCの応答はRPC固有の`NamedTuple`レスポンス型とし、
`status`、`timestamp`、結果を同じオブジェクトの直下に公開する。
汎用`value`属性やprotobufのメッセージ階層を公開しない。

- `status`はメーカー応答の値を`StatusCode`として公開する。
- `timestamp`は`int | None`とし、メーカー応答に存在しない場合は`None`とする。
- コントローラーの`status`が失敗でも通常のレスポンスとして返す。この場合も結果属性（位置、トルクなど）をそのまま返す。成否は`status`で判断する。
- gRPC接続・通信・タイムアウト失敗は`YNXTransportError`とする。API名は`RealtimeMonitorService.GetPulse`形式で示す。
- 入力の不適合は`YNXValidationError`(日本語メッセージ)とする。
- 暗黙の変換、丸め、補正を行わない。根拠資料にない範囲制約を追加しない。
- 直交座標の4 RPCでは`pos_type`がUSERまたはTOOLのとき`frame_aux_no`が必須。省略した場合はRPC送信前に`YNXValidationError`とする。それ以外では省略可能で、指定された値は座標系を問わず送信する。
- マニュアルの対応座標系一覧にはTOOLがない一方、`frame_aux_no`の説明にはTOOLがある。TOOLの対応可否はコントローラーの応答に委ね、クライアントは追加の禁止を設けない。

## 公開型

### StatusCode

| 名前 | 値 |
|---|---:|
| `STATUS_UNSPECIFIED` | 0 |
| `STATUS_SUCCESS` | 1 |
| `STATUS_UNKNOWN_ERROR` | 2 |

上記は全RPC共通。その他は各RPCのprotobufレスポンスの`Status`定義に従いメーカー名を保持し、そのRPCで未定義の値は`UNKNOWN_STATUS_<n>`(`<n>`は受信した数値)として公開する。

### PositionType（PosType enum）

| 名前 | 値 |
|---|---:|
| `UNSPECIFIED` | 0 |
| `PULSE` | 1 |
| `ANGLE` | 2 |
| `BASE` | 3 |
| `ROBOT` | 4 |
| `USER` | 5 |
| `TOOL` | 6 |

### TorqueUnit（TorqueUnitType enum）

| 名前 | 値 |
|---|---:|
| `UNSPECIFIED` | 0 |
| `NM` | 1 |
| `KGF_CM` | 2 |

### PulsePos

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `pos` | `list[int]` | パルス座標（int32 repeated） |

### AxesPos

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `pos` | `list[float]` | 軸角度座標（float repeated） |

### CartesianPos

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `pos` | `list[float]` | 直交座標 [x, y, z, rx, ry, rz]（Frame平坦化） |
| `aux` | `float` | 補助情報（常に設定） |
| `pos_config` | `PosConfig` | 位置設定（常に設定） |

`PulsePos`、`AxesPos`、`CartesianPos`は位置入力用の既存型であり、今回の取得応答の`position`には使用しない。入力とSetの契約は変更しない。

### PosConfig

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `side` | `PosConfigSide \| int` | Side: UNSPECIFIED(0), FRONT(1), BACK(2)。未知値は`int` |
| `elbow` | `PosConfigElbow \| int` | Elbow: UNSPECIFIED(0), UPPER(1), LOWER(2)。未知値は`int` |
| `flip` | `PosConfigFlip \| int` | Flip: UNSPECIFIED(0), FLIP(1), NO_FLIP(2)。未知値は`int` |
| `r180` | `PosConfigAngle180 \| int` | R180: UNSPECIFIED(0), LESS_THAN_180(1), GREATER_THAN_OR_EQUAL_180(2)。未知値は`int` |
| `t180` | `PosConfigAngle180 \| int` | T180: 同上 |
| `s180` | `PosConfigAngle180 \| int` | S180: 同上 |
| `ex1` | `bool` | 拡張フラグ1 |
| `ex2` | `bool` | 拡張フラグ2 |

**補足**: r180、t180、s180は同一の値セットのため、共通enum `PosConfigAngle180`を使用する。

## 値の変換規則

- 定義済みの値は対応する独自Enumメンバーへ変換する。
- `*_UNSPECIFIED(0)`は加工せずEnumメンバーとして返す。
- Enumに無い未知の数値は、例外にせず素の`int`で返す。
- Frameは`position`として[x, y, z, rx, ry, rz]のリスト形式で返す。
- パルス・軸配列は`position`として受信順・受信要素数のまま返す（S/L/U/R/B/T軸の解釈は行わない）。
- Torque（trq）は`list[float]`で返す。

### 位置取得応答の付加情報

`src.client.services.realtime_monitor`からimportする以下の型はfrozen dataclassで、名前付き属性で参照し、分割代入は提供しない。内部の`PosConfig`も既存のfrozen dataclass。レスポンス自体はNamedTupleであり、`position`のlistは変更可能。

| 型 | 全属性 | 対象 |
|---|---|---|
| `MonitorCartesianInfo` | `aux: float`、`pos_config: PosConfig`、`tool_no: int` | 直交の単発・ストリーム各応答 |
| `MonitorFeedbackPulseStreamInfo` | `tool_no: int` | フィードバックパルスストリーム各応答のみ |

`aux`は直交位置の補助情報、`pos_config`は姿勢設定、`tool_no`は応答のツール番号。表にない付加情報は生成しない。

直交の`position`は応答の`cartesian_pos.pos.point.x/y/z`、`orient.rx/ry/rz`、`info.aux`と`info.pos_config`は応答の`cartesian_pos`から変換する。`info.tool_no`はリクエスト値ではなく各protobuf応答の`tool_no`。フィードバックパルス単発には`tool_no`も`info`もない。パルス・軸角度は応答の`pulse_pos.pos`・`axes_pos.pos`をそれぞれ直接listにする。

位置メッセージや入れ子が不在なら従来どおりprotobuf既定値を使用する。パルス・軸は空list、直交の不在部分は0.0、`aux`は0.0、`pos_config`は各enumがUNSPECIFIED、`ex1`と`ex2`がFalse。presenceのない`tool_no`は未設定と0を区別せず受信値を使う。部分的な不在も対応部分だけ既定値とし、未知の`PosConfig` enum値はintで保持する。成否による変換の差はない。

## RPC仕様

### GetPulse

- Pythonメソッド: `get_pulse(group_no: int, timeout: float | None = None) -> GetPulseResponse`
- gRPC RPC: `GetPulse`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

#### 出力

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `position` | `list[int]` | パルス座標 |

### GetAxesPos

- Pythonメソッド: `get_axes_pos(group_no: int, timeout: float | None = None) -> GetAxesPosResponse`
- gRPC RPC: `GetAxesPos`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

#### 出力

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `position` | `list[float]` | 軸角度座標 |

### GetCartesianPos

- Pythonメソッド: `get_cartesian_pos(group_no: int, tool_no: int, pos_type: PositionType | int, frame_aux_no: int | None = None, timeout: float | None = None) -> GetCartesianPosResponse`
- gRPC RPC: `GetCartesianPos`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `tool_no` | `int` | 必須 | 範囲検証なし |
| `pos_type` | `PositionType \| int` | 必須 | PositionType Enum値のみ受け入れ。未知値は`YNXValidationError` |
| `frame_aux_no` | `int \| None` | 条件付き必須 | USERまたはTOOLの場合は必須。それ以外は省略可能。指定値は送信する |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

**補足**: `pos_type` が UNSPECIFIED、PULSE、ANGLE、BASE、ROBOT の場合、`frame_aux_no` は不要。USER または TOOL の場合に必要。

#### 出力

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `position` | `list[float]` | 直交座標 |
| `info` | `MonitorCartesianInfo` | 付加情報 |

### GetFeedbackPulse

- Pythonメソッド: `get_feedback_pulse(group_no: int, timeout: float | None = None) -> GetFeedbackPulseResponse`
- gRPC RPC: `GetFeedbackPulse`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

#### 出力

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `position` | `list[int]` | フィードバック パルス座標 |

### GetFeedbackAxesPos

- Pythonメソッド: `get_feedback_axes_pos(group_no: int, timeout: float | None = None) -> GetFeedbackAxesPosResponse`
- gRPC RPC: `GetFeedbackAxesPos`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

#### 出力

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `position` | `list[float]` | フィードバック 軸角度座標 |

### GetFeedbackCartesianPos

- Pythonメソッド: `get_feedback_cartesian_pos(group_no: int, tool_no: int, pos_type: PositionType | int, frame_aux_no: int | None = None, timeout: float | None = None) -> GetFeedbackCartesianPosResponse`
- gRPC RPC: `GetFeedbackCartesianPos`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `tool_no` | `int` | 必須 | 範囲検証なし |
| `pos_type` | `PositionType \| int` | 必須 | PositionType Enum値のみ受け入れ。未知値は`YNXValidationError` |
| `frame_aux_no` | `int \| None` | 条件付き必須 | USERまたはTOOLの場合は必須。それ以外は省略可能。指定値は送信する |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

#### 出力

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `position` | `list[float]` | フィードバック 直交座標 |
| `info` | `MonitorCartesianInfo` | 付加情報 |

### GetFeedbackTorque

- Pythonメソッド: `get_feedback_torque(group_no: int, unit_type: TorqueUnit | int, timeout: float | None = None) -> GetFeedbackTorqueResponse`
- gRPC RPC: `GetFeedbackTorque`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `unit_type` | `TorqueUnit \| int` | 必須 | TorqueUnit Enum値のみ受け入れ。未知値は`YNXValidationError` |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

#### 出力

| 属性 | 公開Python型 | 内容 |
|---|---|---|
| `status` | `StatusCode` | メーカーのstatus |
| `timestamp` | `int | None` | メーカー応答時刻 |
| `trq` | `list[float]` | トルク値配列（double repeated） |

## ストリーム RPC仕様

ストリームは反復可能な公開ストリームオブジェクトで、利用側から`cancel()`で途中終了でき、`with`コンテキストマネージャーに対応する。

```python
stream = client.monitor.get_pulse_stream(group_no=0, rate=50.0)
with stream:
    for response in stream:
        print(response.position)
        if error_condition:
            stream.cancel()
```

各yieldは対応するレスポンス型。失敗 status もそのまま yield（YNXStatusError にしない）。ユーザーが`response.status`で判定する。
通信エラーは`YNXTransportError`で終了、再接続しない。

サーバー正常終了または自分の`cancel()`による終了は反復終了。自分のcancel後のgRPC `CANCELLED`だけは正常終了とし、サーバー側CANCELLEDと同時で原因を判別できない場合も同様。それ以外のgRPCエラー（cancel前のCANCELLED、cancel後のdeadlineや通信エラーを含む）は`YNXTransportError`。応答の引き渡し確定とcancelは同じロックで順序を決める。cancelが先なら未確定の応答を返さない。応答の確定が先なら、実際に応答が届く前にcancelが終了していても、その応答は返す。with終了時はcancelする。

全Streamの`rate`は必須で既定値を設けず、省略はPythonの`TypeError`とする。boolを除くintまたはfloatを受け付け、有限値かつ250Hz以下とする。0以下も受け付ける。protobuf float32で表現できない有限値、NaN、無限大は送信前に`YNXValidationError`。float32変換の精度変化（極小有限値が0になる場合を含む）は許容する。これはNaN・負の無限大等を拒否せず、cancel後に全RpcErrorを抑制していた既存実装からの意図的な変更である。

### GetPulseStream

- Pythonメソッド: `get_pulse_stream(group_no: int, rate: int | float, timeout: float | None = None) -> RealtimeMonitorStream[GetPulseStreamResponse]`
- gRPC RPC: `GetPulseStream`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `rate` | `int \| float` | 必須 | 共通rate検証に従う |
| `timeout` | `float | None` | 任意 | 省略時は無制限。全体デッドライン（gRPC deadline）として機能 |

### GetAxesPosStream

- Pythonメソッド: `get_axes_pos_stream(group_no: int, rate: int | float, timeout: float | None = None) -> RealtimeMonitorStream[GetAxesPosStreamResponse]`
- gRPC RPC: `GetAxesPosStream`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `rate` | `int \| float` | 必須 | 共通rate検証に従う |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

### GetCartesianPosStream

- Pythonメソッド: `get_cartesian_pos_stream(group_no: int, tool_no: int, pos_type: PositionType | int, rate: int | float, frame_aux_no: int | None = None, timeout: float | None = None) -> RealtimeMonitorStream[GetCartesianPosStreamResponse]`
- gRPC RPC: `GetCartesianPosStream`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `tool_no` | `int` | 必須 | 範囲検証なし |
| `pos_type` | `PositionType \| int` | 必須 | PositionType Enum値のみ受け入れ。未知値は`YNXValidationError` |
| `rate` | `int \| float` | 必須 | 共通rate検証に従う |
| `frame_aux_no` | `int \| None` | 条件付き必須 | USERまたはTOOLの場合は必須。それ以外は省略可能。指定値は送信する |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

### GetFeedbackPulseStream

- Pythonメソッド: `get_feedback_pulse_stream(group_no: int, rate: int | float, timeout: float | None = None) -> RealtimeMonitorStream[GetFeedbackPulseStreamResponse]`
- gRPC RPC: `GetFeedbackPulseStream`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `rate` | `int \| float` | 必須 | 共通rate検証に従う |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

**出力**: `status, timestamp, position, info`。`position: list[int]`、`info: MonitorFeedbackPulseStreamInfo`。単発にはtool_noがないが、Stream版では応答から取得できる。

### GetFeedbackAxesPosStream

- Pythonメソッド: `get_feedback_axes_pos_stream(group_no: int, rate: int | float, timeout: float | None = None) -> RealtimeMonitorStream[GetFeedbackAxesPosStreamResponse]`
- gRPC RPC: `GetFeedbackAxesPosStream`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `rate` | `int \| float` | 必須 | 共通rate検証に従う |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

### GetFeedbackCartesianPosStream

- Pythonメソッド: `get_feedback_cartesian_pos_stream(group_no: int, tool_no: int, pos_type: PositionType | int, rate: int | float, frame_aux_no: int | None = None, timeout: float | None = None) -> RealtimeMonitorStream[GetFeedbackCartesianPosStreamResponse]`
- gRPC RPC: `GetFeedbackCartesianPosStream`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `tool_no` | `int` | 必須 | 範囲検証なし |
| `pos_type` | `PositionType \| int` | 必須 | PositionType Enum値のみ受け入れ。未知値は`YNXValidationError` |
| `rate` | `int \| float` | 必須 | 共通rate検証に従う |
| `frame_aux_no` | `int \| None` | 条件付き必須 | USERまたはTOOLの場合は必須。それ以外は省略可能。指定値は送信する |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

### GetFeedbackTorqueStream

- Pythonメソッド: `get_feedback_torque_stream(group_no: int, unit_type: TorqueUnit | int, rate: int | float, timeout: float | None = None) -> RealtimeMonitorStream[GetFeedbackTorqueStreamResponse]`
- gRPC RPC: `GetFeedbackTorqueStream`

#### 入力

| 引数 | 公開Python型 | 必須性 | 制約 |
|---|---|---|---|
| `group_no` | `int` | 必須 | 範囲検証なし |
| `unit_type` | `TorqueUnit \| int` | 必須 | TorqueUnit Enum値のみ受け入れ。未知値は`YNXValidationError` |
| `rate` | `int \| float` | 必須 | 共通rate検証に従う |
| `timeout` | `float | None` | 任意 | 省略時は無制限 |

## 互換性への影響（破壊的変更）

- 位置取得応答の旧`pulse_pos.pos`、`axes_pos.pos`、`cartesian_pos.pos`は`position`へ、旧直交`cartesian_pos.aux`・`.pos_config`と応答直下`tool_no`は`info`内へ移る。フィードバックパルスStreamの応答直下`tool_no`も`info.tool_no`へ移る。応答の分割要素数・型が変わる場合があり、呼び出し側の属性アクセスと分割代入を更新する。
- 旧`MonitorAPI`（`rcs_client.py`）を削除する。
- 旧型（CartesianPos の s/l/u/r/b/t 軸属性を持つ実装）は削除し、新型に置き換える。
- Cartesian系ストリーム2メソッドの`rate`は必須となり、`frame_aux_no`より前に移動する。トルクストリームの`rate`も必須となる。
- 直交座標の4 RPCではUSER/TOOL時に`frame_aux_no`を省略できなくなる。

## 受け入れ条件

- 全14 RPCの公開メソッドがそれぞれ専用レスポンス型または専用ストリーム型を返す。
- 全レスポンスは`status`、`timestamp`、結果属性を直下に持ち、汎用`value`属性やprotobuf型を公開しない。
- `pos_type`と`unit_type`の Enum チェック：未知値は`YNXValidationError`を送出。
- `rate`を必須とし、250Hz超過は送信前に拒否する。根拠のない最小値・既定値は追加しない。
- 全Streamでrateのint/float、bool、NaN・無限大、float32範囲外の有限値、精度変化、0以下、250と超過を検証する。
- 直交座標の4 RPCそれぞれで、USER/TOOLの`frame_aux_no`省略は送信前に`YNXValidationError`となり、指定値は送信される。それ以外では省略可能で、指定した場合はその値を送信する。TOOLの対応可否はコントローラーの応答に委ねる。
- 変更対象の3ストリームで`rate`省略を拒否し、指定値を送信することを確認する。
- 対象12 RPCの単発応答・各yieldについて、[応答設計仕様](../low-level-response-interface-spec.md#realtimemonitor)の属性名、型、分割順、付加情報の型・属性とfrozen性を確認する。パルス・角度は空・6要素以外を含む受信配列をそのまま返す。
- 全対象RPCで成功・失敗・未知status、timestamp存在・不在、位置メッセージ不在、通信失敗をモックで検証する。入力とストリーム制御は従来どおりとする。
- 直交の4 RPCでpoint/orientの順序、部分・全体の欠損時の既定値、aux、既知・未知pos_config、応答由来tool_noを成功・失敗statusで検証する。フィードバックパルス単発にtool_noを追加せず、Streamは応答由来tool_noを保持することを確認する。
- PosConfig の各enum（side、elbow、flip、r180、t180、s180）は`Enum | int`で未知値を素の int で返す。
- Torque（trq）は`list[float]`で返す。
- ストリームは反復可能で、`cancel()`による途中終了と `with` コンテキストマネージャーに対応する。
- ストリーム内のコントローラー status 失敗も yield（YNXStatusError にしない）し、ユーザーが`response.status`で判定する。
- 通信失敗で`YNXTransportError`を送出し、再接続しない。
- 自分のcancel後のCANCELLEDと同時CANCELLEDは正常終了、cancel前CANCELLEDおよびcancel後の非CANCELLEDエラーは例外とする。応答引き渡しの確定とcancelの両方の順序をモックで検証する。
- controller status 失敗は通常レスポンスとして保持する。値補正・範囲補正を行わない。
- 7個の単発 RPC と 7個のストリーム RPC のモックテストで、正常系、各 enum 値、未知値、status 失敗、型違い、通信失敗、ストリーム cancel、with コンテキストをカバーする。
- `.pyi`、ルートexport、`py.typed`の整備は今回対象外とし、後続のパッケージ統合時に対応する。

## 参照資料

- [リファレンスマニュアル](../../HW2481228_service_markdown/リファレンスマニュアル.md)のRealtimeMonitorServiceとリンク先データ定義、原本p.71～86
- `src/gen/position_types_pb2.py`
- `src/gen/monitor_api_pb2.py`
- `src/gen/monitor_api_pb2_grpc.py`