# YNX Pythonライブラリ（ynx_lib）

YNXコントローラーのgRPCサービスをPythonから利用するライブラリです。次の2層のAPIを提供します。

| 層 | クラス | 用途 |
|---|---|---|
| 中レイヤ | `YNXClient` | YAML設定を読み込み、サーボON/OFF、ジョブ、IO、変数、増分移動、位置・トルク監視などを簡潔なメソッドで呼び出す |
| 低レイヤ | `RCSClient` | コントローラーのgRPCサービスをサービスごとの属性（`client.monitor`など）からほぼそのまま呼び出す |

## 文書

| 文書 | 内容 |
|---|---|
| [中レイヤAPIガイド](docs/mid-level-api.md) | `YNXClient`の使い方、YAML設定の全項目、エラーとtimeoutの扱い |
| [低レイヤAPIガイド](docs/low-level-api.md) | `RCSClient`の接続、各サービスのメソッド、応答とstatus、例外 |
| [APIリファレンス（API_INDEX.md）](API_INDEX.md) | 公開クラス・メソッドのシグネチャとdocstring（型スタブから自動生成） |

## 動作環境

| 項目 | 内容 |
|---|---|
| Python | 3.10 / 3.11 / 3.12 |
| OS・アーキテクチャ | Windows x64、Linux x64 |
| 実行時依存 | `grpcio`、`protobuf`、`PyYAML`（インストール時に自動で導入） |
| 接続先 | YNXコントローラー `192.168.1.253:50300`（固定、非暗号化gRPC） |

配布形式はバイナリwheelのみです。上記以外のPythonバージョン・OSでは利用できません。型情報（`py.typed`と`.pyi`）を同梱しているため、mypyやPylanceで型補完・型チェックができます。

## インストール

`ynx_lib`はAzure Artifactsのフィード`AGRI_SYSTEM/agkaia-shared-packages`（プロジェクト`AGRI_SYSTEM`、フィード`agkaia-shared-packages`）で配布しています。フィードのURLと認証方法は、Azure DevOpsの該当フィードの「フィードに接続」画面（pip）で確認してください。アクセストークンなどの認証情報をコマンド、スクリプト、設定ファイルに直接書き込まないでください。

pipの場合:

```console
python -m pip install ynx_lib --index-url https://pkgs.dev.azure.com/Yaskawa-GlobalDev/AGRI_SYSTEM/_packaging/agkaia-shared-packages/pypi/simple/
```

uvの場合:

```console
uv pip install ynx_lib --index-url https://pkgs.dev.azure.com/Yaskawa-GlobalDev/AGRI_SYSTEM/_packaging/agkaia-shared-packages/pypi/simple/
```

特定のバージョンを使う場合は`ynx_lib==<バージョン>`のように指定します。依存パッケージ（`grpcio`、`protobuf`、`PyYAML`）はフィードのアップストリーム（PyPI）から取得されます。フィードでアップストリームを利用できない環境では、依存パッケージを先にPyPIからインストールしてください。

インストール後、コントローラーに接続せずにimportを確認できます。

```console
python -c "from ynx_lib import RCSClient, YNXClient, YNXError; print('ok')"
```

## 公開API

ルート`ynx_lib`から次をimportできます。

| 区分 | 名前 |
|---|---|
| クライアント | `YNXClient`、`RCSClient` |
| 例外 | `YNXError`（中レイヤ）、`YNXClientError`、`YNXTransportError`、`YNXValidationError`（低レイヤ） |
| 共通型 | `StatusCode`、`APIResponse` |
| 位置関連の型 | `PositionType`、`TorqueUnit`、`PulsePos`、`AxesPos`、`CartesianPos`、`PosConfig`、`PosConfigSide`、`PosConfigElbow`、`PosConfigFlip`、`PosConfigAngle180` |

```python
from ynx_lib import CartesianPos, PositionType, RCSClient, StatusCode, YNXClient, YNXError
```

各サービスの応答型や入力型（例: `IOWrite`、`ErrorItem`、`ModeType`）はルートからexportされていません。必要な場合は`ynx_lib.client.services.<モジュール名>`からimportします。モジュール名は[APIリファレンス](API_INDEX.md)を参照してください。

<a id="config-sample"></a>
## 設定YAMLのサンプル

`YNXClient`はYAML設定ファイルのパスを受け取ります。設定ファイルはwheelに同梱されないため、利用者が作成して任意の場所に置いてください。文字コードはUTF-8です。以下は全セクションを記載した例です。値は設備に合わせて確認・変更してください。

```yaml
# 各RPCの通信タイムアウト（秒）
rpc_timeout_seconds: 5
servo:
  # REMOTEモードの再確認間隔（秒）
  remote_poll_interval_seconds: 1
  # サーボON前に確認するIOアドレスと期待値
  # io_conditions:
  #   80053: 1
  # 待機を有効にする場合の最大待機時間（秒）
  remote_wait_timeout_seconds: 30

job:
  # start_jobでline_noを省略した場合の開始行番号
  line_no: 0
  # wait_job_endでtask_noを省略した場合に使用する値
  task_no: 0
  # wait_job_endでwait_timeを省略した場合の待機時間（-1は無期限）
  wait_time: -1

robot:
  # 単一制御グループの番号
  group_no: 0
  # 使用するツール番号
  tool_no: 0
  # USER / TOOL座標で必要な場合のフレーム番号
  frame_aux_no: 0
  # 冗長軸を使用する場合はtrueにする
  use_redundant_axis: false
  # 冗長軸使用時のaux値
  aux: 0.0
  # 直交位置の既定姿勢。設備に合わせて設定する
  pos_config:
    side: FRONT
    elbow: UPPER
    flip: NO_FLIP
    r180: LESS_THAN_180
    t180: LESS_THAN_180
    s180: LESS_THAN_180
    ex1: false
    ex2: false

increment_move_set:
  # コントローラーに渡す動作タイムアウト（通信タイムアウトとは別）
  operation_timeout: 1000

monitor:
  # 直交位置監視の座標種別
  pos_type: BASE
  # フィードバックトルクの単位
  unit_type: NM
  # ストリーム受信レート（Hz）
  stream_rate_hz: 20

io:
  # IOストリーム受信レート（Hz）
  stream_rate_hz: 20

variable:
  # 変数ストリーム受信レート（Hz）
  stream_rate_hz: 20
```

必須は`rpc_timeout_seconds`と`servo.remote_poll_interval_seconds`です。その他のセクションは使用する機能に応じて記載します。各項目の型・既定値・省略時の動作は[中レイヤAPIガイドのYAML設定](docs/mid-level-api.md#yaml-config)を参照してください。

## 基本的な使い方

### 中レイヤ（YNXClient）

```python
from ynx_lib import YNXClient, YNXError

client = YNXClient("ynx.yaml")  # 作成した設定ファイルのパス
try:
    status, timestamp, position, info = client.read_feedback_cartesian_pos()
    if status.code == 1:
        print(position, info.tool_no)
    else:
        print("失敗:", status.name)
except YNXError as exc:
    print("エラー:", exc, exc.status)
finally:
    client.close()
```

`YNXClient`は生成時に設定を検証してコントローラーへ接続します。サーボONなど装置状態を変える操作は自動では行いません。詳細は[中レイヤAPIガイド](docs/mid-level-api.md)を参照してください。

### 低レイヤ（RCSClient）

```python
from ynx_lib import RCSClient

with RCSClient() as client:
    response = client.system.get_firmware_version(timeout=5)
    if response.status.code == 1:
        print(response.string_version_firmware)
    else:
        print("失敗:", response.status.code, response.status.name)
```

低レイヤはコントローラーの失敗statusも応答として返します。成否は`status`で判定してください。詳細は[低レイヤAPIガイド](docs/low-level-api.md)を参照してください。

## 安全上の注意

- クライアントの生成時に固定アドレス`192.168.1.253:50300`へ暗号化なしで接続します。接続先は変更できません。
- 実機に接続する前に、設備と周辺の安全、ネットワーク環境、設定値を確認してください。
- サーボ、ジョブ、IO・変数の書き込み、増分移動、モーション・ターゲット操作などは装置状態を変えます。ロボット動作中に変数を書き換えると予期しない動作をするおそれがあります。
- `servo_on()`の事前確認（REMOTE、アラーム、IO条件）は、確認後の状態変化を防ぐ安全インターロックではありません。
- ライブラリは失敗時に自動再試行、自動サーボOFF、自動停止を行いません。

## 開発者向け情報（リポジトリ利用時のみ）

この節はソースリポジトリで開発する場合の情報です。パッケージ利用者には不要です。

- ソースツリーではimport名が`src`です。リポジトリルートで`python -c "from src import RCSClient, YNXClient, YNXError"`を実行すると、接続せずにimportを確認できます。
- `API_INDEX.md`はリポジトリには含まれず、wheelビルド時に`dist/ynx-lib/API_INDEX.md`として生成され、利用者向け文書パッケージ`ynx-lib-docs`に同梱されます。
- パッケージ仕様・開発用契約書はリポジトリの`docs/ynx_lib-package-spec.md`と`docs/contracts/`にあります（`ynx-lib-docs`には含まれません）。
