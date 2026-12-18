# YNX Pythonライブラリ仕様

## 目的

YNXコントローラーを操作するPythonライブラリ `ynx_lib` をwheelとして配布する。
メーカーが提供するgRPC stubで定義されたすべてのRPCを、利用しやすいPython型で公開する。

対象範囲:

- フロントエンド: No
- バックエンド/API: 独立HTTPサーバー/APIはNo。PythonパッケージAPIはYes（Python）
- AI開発: No（学習・評価・推論はいずれも対象外）

## 今回の中レイヤ

今回の対象は、`YNXClient`の既存機能に加え、Alarm・IO・VariableおよびMonitorの中レイヤ拡張、既存メソッドの改名と戻り値の統一、および既存実機確認スクリプトの追従改修とする。Monitorの全14操作と設定は[Monitor中レイヤ契約](./contracts/ynx-lib-api.md#monitor位置トルクの取得監視)に従う。実機操作の実行は含まない。
使用方法、YAML設定、事前確認、戻り値と受け入れ条件は[Python API共通契約](./contracts/ynx-lib-api.md#今回のynxclient中レイヤ)に従う。ジョブ開始・完了待ちの公開API契約は[ジョブ開始・完了待ち](./contracts/ynx-lib-api.md#ジョブ開始完了待ち)を参照する。
増分移動Set簡易APIの詳細は[IncrementMove API契約](./contracts/ynx-increment-move-api.md#ynxclient増分移動set簡易api)を参照する。低レベルIncrementMove APIと複数グループSetの契約は同契約書の既存定義に従う。
中レイヤ自体は低レイヤのAPIと契約を変更しない。別途合意した位置取得応答の変更は[応答設計仕様](./low-level-response-interface-spec.md)および[Monitor](./contracts/ynx-monitor-api.md)・[Variable](./contracts/ynx-variable-api.md)契約に従う。

`YNXClient`はファサードとして機能別責務へ委譲し、公開操作は`client.method(...)`形式とする。共有接続と既存の`*_service`属性を維持し、機能別namespaceは追加しない。BasePos・StationPosおよびAlarmのset操作は中レイヤに追加せず、低レイヤは引き続き利用できる。公開名の変更は破壊的変更であり、対象と移行先は[中レイヤ公開メソッドの型補完](./contracts/ynx-lib-api.md#中レイヤ公開メソッドの型補完)を参照する。

その他の中レイヤ機能と共有メモリは今回の対象外とする。
パッケージ化にあたり、`rc_manager.py`と`rc_variable.py`を削除し、旧APIとの互換性は設けない。

中レイヤのNamedTuple戻り値、失敗statusの扱いと型補完は[Python API共通契約](./contracts/ynx-lib-api.md#中レイヤ公開メソッドの型補完)に従う。

今後、中レイヤに機能を追加する際は責務ごとにクラスを分け、`YNXClient`で接続を共有する既存構成と、サーボ・ジョブの内部責務分割を維持する。責務の切り分けが不明な場合は実装前にユーザーへ確認する。関数ごとのクラス化や新しい外部APIの追加を一律に求めない。

既存および今後の実機確認スクリプトは、中レイヤ公開APIだけを使い、サービス確認とワークフロー確認を分離する。`main`での直接API呼び出し、入力検証の委譲、直接分割代入、Pylance型補完、失敗statusと例外の扱い、後始末・検証方法は[サービス実機確認スクリプト仕様](./service-device-check-spec.md#srctest_client確認スクリプト共通規約)に従う。

## パッケージ要件

### 配布物

- 配布形式: Cythonによるbinary wheel（ソース秘匿）。sdistは作成しない。
- 配布名: `ynx_lib`
- Python import名: `ynx_lib`
- 初期バージョン: `0.1.0`（`build_profiles.py`に静的記載する。現状の`0.0.0`から変更）
- バージョン方式: セマンティックバージョニング
- 対応Python: `>=3.10,<3.13`
- 対象wheel: 次の6種

  | OS | アーキテクチャ | Python |
  |---|---|---|
  | Windows | x64 | 3.10 / 3.11 / 3.12 |
  | Linux | x64 | 3.10 / 3.11 / 3.12 |

- Linux wheel: Ubuntu 22.04でビルドし、プラットフォームタグは`linux_x86_64`のままとする（manylinux化しない）。
- 実行時依存: `grpcio`、`protobuf`、`PyYAML`（いずれもバージョン指定なし）。`grpcio-tools`は含めない。
- ライセンス: 社内専用。classifierは`License :: Other/Proprietary License`とし、LICENSEファイルは置かない。
- 型情報: wheelに`ynx_lib/py.typed`と`.pyi`を同梱する。
- TLS: 初期版では利用しない

開発時の確認済みバージョンは`grpcio==1.46.0`、stub再生成用は`grpcio-tools==1.46.0`とする。`grpcio-tools`はstub再生成や開発時にのみ使用し、利用者の実行環境には含めない。

wheelの収録対象:

| 区分 | 対象 | 収録形式 |
|---|---|---|
| Cython化 | `src/client/`配下の`.py`（`__init__.py`を除く） | 拡張モジュールのみ（`.py`ソースは含めない） |
| `.py`のまま同梱 | 各パッケージの`__init__.py`、`src/gen/*_pb2*.py` | `.py` |
| 型情報 | `py.typed`、ビルド時に生成した`.pyi` | そのまま |
| 除外 | `src/test`、`src/test_client`、`src/test_service`、`src/logger_setup.py`、`src/logging_config.py`、`configs/ynx.yaml` | 収録しない |

### 公開API（ルートexport）

ルート`ynx_lib`から次をexportする。

- `YNXClient`、`YNXError`、`RCSClient`
- `src/client/exceptions.py`で定義する公開例外クラス（現行: `YNXClientError`、`YNXTransportError`、`YNXValidationError`）
- `src/client/types/`の公開型（先頭`_`の非公開モジュール・名前を除く）

protobuf型と非公開helperはルートexportに含めない。

### ソース修正要件

- ソース配置は現状維持とする。`src/__init__.py`、`src/client/`、`src/gen/`を、`build_wheel.py`がビルド時に`ynx_lib/`配下へ組み替える。
- `src/client/services/`の`sys.path.append`を撤廃し、genの参照をパッケージ内の`gen`（wheelでは`ynx_lib.gen`）への相対importにする。`client/services/`のモジュールから`ynx_lib.gen`を指す相対importは`from ...gen import ...`となる。
- `src/gen/`内の`from gen import X`を`from . import X`に変更する。
- `src/client/types/_position_conversion.py`のgen参照も同様に相対import（`from ...gen import ...`）にする。
- `sys.path`を書き換えるコードを残さない。
- protocでstubを再生成した後に、`src/gen/`のimportを上記の相対import形式へ自動で書き換えるスクリプトを用意する。
- 公開APIの属性・変数に型注釈を補い、生成した`.pyi`の公開部分に`Incomplete`が残らないようにする。ビルド時に検査する。

### ビルド

- 既存の`build_wheel.py`と`build_profiles.py`を継続利用する。
- `build_profiles.py`のプロファイルは`ynx-lib`のみとする（`async-data-layer`プロファイルは削除済み）。`build_wheel.py`の既定`--target all`では`ynx-lib`のみをビルドする。
- `build_profiles.py`の`ynx-lib`プロファイルを次のとおり変更する。
  - `default_build_mode=BuildMode.BINARY`
  - `version="0.1.0"`
  - `make_py_typed=True`
- `.pyi`はビルド時にmypyの`stubgen --include-docstrings`で`src/client/`配下のモジュールから自動生成し、wheelに同梱する。生成した`.pyi`はリポジトリにコミットしない。注釈のない属性は`Incomplete`として生成されるため、前節の型注釈で解消する。

### 開発・検証環境（venv）

`C:\work\ynx_lib\venv`配下に次の3環境を置き、各環境に`pyproject.toml`と`uv.lock`を持たせる。現状の他プロジェクトからのコピーを置き換える。リポジトリルートには`pyproject.toml`を作らない。

| 環境 | 用途 | 内容 |
|---|---|---|
| `venv/build_env` | wheelビルド | setuptools、wheel、cython、mypy（stubgen） |
| `venv/test_env` | 開発時の実行・単体テスト | grpcio、protobuf、PyYAML、pytest。pytestの`testpaths`を`src/test`に限定し、実機テスト`tests/`は対象外とする |
| `venv/ynx_lib_env` | パッケージ化後の動作確認 | distのwheelをpath参照でインストールし、importと型（mypy）を確認する |

`.github/workflows/tests.yml`は`venv/test_env`を使うよう修正する。

### CI・公開

`azure-pipelines.yaml`をasync-data-layer用からynx_lib用に書き換える。

- `main`ブランチとPR: ビルドとテストのみ行い、公開しない。
- `v*`タグ: ビルド・テストに加えて次を各1回公開する。
  - wheel: twineでAzure Artifacts `AGRI_SYSTEM/agkaia-shared-packages`へ公開する。
  - 利用者向け文書: Universal Packageとして`AGRI_SYSTEM/agkaia-shared-api-reference`へ、パッケージ名`ynx-lib-docs`、wheelと同じバージョンで公開する。

### 利用者向け文書（ynx-lib-docs）

`ynx-lib-docs`の内容は次とする。

| ファイル | 内容 |
|---|---|
| `README.md` | インストール手順と設定YAMLのサンプルを記載する |
| `docs/mid-level-api.md` | 中レイヤAPIガイド |
| `docs/low-level-api.md` | 低レイヤAPIガイド |
| `API_INDEX.md` | `.pyi`から公開クラス・メソッドのシグネチャとdocstringを自動生成する |

- 開発用の契約書（`docs/contracts/`）と応答仕様（`docs/low-level-response-interface-spec.md`）は公開しない。
- 公開するガイドから契約書等へのリンクは、`API_INDEX.md`の該当箇所への参照に置き換える。ガイド単体で説明が不足する箇所は本文に追記する。
- `API_INDEX.md`のモジュール・クラス・関数の各見出しの直前行に明示アンカー`<a id="..."></a>`を付与する。IDはドット区切りのモジュール名の`.`を`-`に置換して次の形式とする。同一IDが重複する場合（`@overload`等）は2つ目以降に`-2`、`-3`…を付ける。
  - モジュール: `module-<モジュール>`（例: `module-ynx_lib-client-rcs_client`）
  - クラス: `class-<モジュール>-<クラス名>`（例: `class-ynx_lib-client-rcs_client-RCSClient`）
  - 関数: `function-<モジュール>-<関数名>`
- README、`low-level-api.md`、`mid-level-api.md`の本文更新は実装工程で行う。

## 接続仕様

接続先は固定し、利用者のコンストラクター引数で変更しない。

- ホスト: `192.168.1.253`
- ポート: `50300`
- アドレス: `192.168.1.253:50300`

```python
from ynx_lib import RCSClient

client = RCSClient()
```

接続確立、切断、gRPC通信失敗、タイムアウトはライブラリが処理する。
今回の`RCSClient`統合における接続待ち時間、解放方法、サービス属性および受け入れ条件は[Python API共通契約](./contracts/ynx-lib-api.md#今回のrcsclient統合)に従う。
各RPCは任意の呼び出しtimeoutを受け付ける。既定値は無制限とする。

コントローラーAPI固有の待ち時間は、gRPC通信timeoutとは別に扱う。

## 制御コンテキスト

制御グループ、ツール、補助座標フレームは共通コンテキストで扱う。

- `group_no`: 制御グループ番号
- `tool_no`: ツール番号
- `frame_aux_no`: 補助座標フレーム番号

クライアント初期化時にツール番号、補助座標フレーム、制御グループ番号などの任意引数を設定しない。
これらは対応するメソッドの仕様に応じて必須またはoptionalの引数として指定する。

```python
position = rcs_client.monitor.get_cartesian_pos(
   group_no=0,
   tool_no=2,
   pos_type=PositionType.BASE,
)
```

呼び出し時に任意引数が省略された場合は、そのAPIの既定値またはメーカーの既定値を使用する。
必須引数が省略された場合は推測せず検証エラーを送出する。
複数ツールはメソッド引数または操作ごとの値で切り替える。
複数コントローラーは接続先ごとに`RCSClient`インスタンスを作成する。

## 公開API構造

### 実装済みデータ型の参照

実装済みAPIの入力・応答で公開する独自データ型と列挙型を対象に、型の用途、全属性の名前・型・意味、列挙値の名前・数値を利用者が確認できるようにする。型のdocstringに記載し、VS Codeのホバーでも確認できるよう各項目を空行で区切る。

利用者向けの一覧と使用例を既存文書に整備し、現在利用可能なimportパス、各型が使われるAPI、ネストした属性の参照方法を示す。Modeの列挙型は`name`・`value`の使用例を示し、`StatusCode`の`code`・`name`も説明する。実装済みの入力・応答型、応答内に含まれる型を対象とし、クライアント、サービス、ストリーム、例外クラスは対象外とする。

利用者向けの[型一覧と接続しない使用例](./low-level-response-interface-spec.md#実装済みデータ型リファレンス)を参照する。

型リファレンスの整備自体では公開exportを変更しない。Modeの型・挙動の変更は[Mode契約](./contracts/ynx-mode-api.md)に従う。実機接続は自動検証で行わない。

受け入れ条件:

- 各対象型のdocstringと一覧を、実装の定義・型・値と照合する。応答型の共通属性、ネストする型、未知値を保持する型も対象とする。
- 使用例のimportと属性参照を、実機接続せず検証する。Modeの定義外受信値はMode契約に従う。
- `Args`、`Attributes`、`Returns`の各項目は空行で区切る。

パッケージは低レベルサービス層とワークフロー層を併設する。ワークフローは後続工程で提供する。

```python
rcs_client.variables.get_byte_variable(no=1)
rcs_client.jobs.start_job("MAIN_JOB")
rcs_client.motion.start_motion()
```

上記のnamespace形式は低レイヤ`RCSClient`のサービスAPIであり、`YNXClient`の公開操作は直下のメソッドである。中レイヤの呼び出し例:

```python
ynx_client.start_job("MAIN_JOB")
ynx_client.wait_job_end()
```

利用者向けの主要属性は次とする。

| 属性 | 対象 |
|---|---|
| `alarms` | アラームとエラー |
| `variables` | 全変数型の読み書きとストリーム |
| `jobs` | ジョブ制御 |
| `monitor` | 現在値とフィードバック値 |
| `mode` | 動作モードとセキュリティモード |
| `motion` | モーション開始・停止・中止 |
| `servo` | サーボ電源 |
| `target` | モーションターゲット |
| `increment` | 増分移動 |
| `io` | 入出力 |
| `files` | ファイル、工具、座標系、干渉エリア |
| `events` | イベント |
| `system` | システム情報 |
| `workflows.jobs` | ジョブの組み合わせ処理 |
| `workflows.motion` | モーションの組み合わせ処理 |
| `workflows.variables` | 型付き変数の読み書き |

ルートモジュールからは、クライアント、例外および公開型を公開する。対象は[公開API（ルートexport）](#公開apiルートexport)に従う。

```python
from ynx_lib import RCSClient, YNXClient, YNXError
```

## メーカーRPCの公開範囲

`src/gen`に存在するすべてのRPCを低レベルサービスへ公開する。
これは全体目標であり、今回の対象範囲と延期事項は各サービス契約および[Python API共通契約](./contracts/ynx-lib-api.md)に従う。

### サービス別仕様書

各サービスの必須引数、optional引数、レスポンス、status、ストリーム仕様は、対応する契約書で個別に定める。
サービスの実装は、対象サービスの全RPCについて契約書の内容が確定した後に開始する。

| サービス | 契約書 |
|---|---|
| AlarmControl | [Alarm API契約](./contracts/ynx-alarm-api.md) |
| IO | [IO API契約](./contracts/ynx-io-api.md) |
| JobControl | [JobControl API契約](./contracts/ynx-job-api.md) |
| Mode | [Mode API契約](./contracts/ynx-mode-api.md) |
| RealtimeMonitor | [Monitor API契約](./contracts/ynx-monitor-api.md) |
| MotionControl | [MotionControl API契約](./contracts/ynx-motion-control-api.md) |
| ServoPowerControl | [ServoPowerControl API契約](./contracts/ynx-servo-power-control-api.md) |
| IncrementMove | [IncrementMove API契約](./contracts/ynx-increment-move-api.md) |
| TargetControl | [TargetControl API契約](./contracts/ynx-target-control-api.md) |
| Variable | [Variable API契約](./contracts/ynx-variable-api.md) |
| FileAccess | [File API契約](./contracts/ynx-file-api.md) |
| SystemInfo | [SystemInfo API契約](./contracts/ynx-system-api.md) |
| Event | [Event API契約](./contracts/ynx-event-api.md) |

今回の対象は実装済み11サービスの`RCSClient`への統合と、[Monitor契約](./contracts/ynx-monitor-api.md)に定める入力条件の変更とする。旧クライアントとの互換性は不要とする。対象属性、見送り対象および受け入れ条件は[Python API共通契約](./contracts/ynx-lib-api.md#今回のrcsclient統合)に従う。

FileAccess低レイヤーとワークフローは後続工程に行う。wheel、ルートexportおよび型情報は[パッケージ要件](#パッケージ要件)に従って整備する。パッケージ全体としての公開・配布目標は維持する。

## サービス実装工程（共通規約）

サービスはサービス単位で仕様を確定し、順次実装する。サービス間の固定実装順は定めない。

1. **根拠確認と契約確定:** [リファレンスマニュアル](../HW2481228_service_markdown/リファレンスマニュアル.md)で対象サービスの該当RPCとリンク先のデータ定義を確認し、対応するprotobuf定義とgRPC stubを`src/gen/`で照合する。参照先の欠落や資料間の不一致がある場合は推測せず、契約の確定と実装を止めて確認する。
2. **実装開始ゲート:** 当該サービスの全stub RPCについて、契約書に入出力、必須/optional、公開型、根拠のある型・範囲、出力属性、status/timestamp、受入条件が確定してから実装する。API契約とコードを変更する場合は同じ変更内で整合させる。
3. **責務と配置:** `src/client/rcs_client.py` は接続管理とサービスAPI属性を担う。サービス実装は `src/client/services/<service>.py` に置き、AlarmControlは `alarm_control.py`、IOは `io.py` とする。`src/client/types/common.py` には複数サービスで共有する型だけを置き、サービス固有型・helper・変換はサービス実装モジュールに内包する。複数サービスで共有するドメイン型は `types/position.py` 等の型別モジュールに置く。
4. **公開APIと型情報:** `src/gen/` の全stub RPCをサービスAPIとして公開し、protobuf型を利用者向け引数・戻り値・互換exportから露出しない。公開型・シグネチャの変更時は `py.typed`、対応する `.pyi`、ルート公開exportを同期する。`.pyi`はビルド時に生成し、ルートexportは[公開API（ルートexport）](#公開apiルートexport)に従う。既に利用されている旧import経路の移動では必要最小限の互換shimを残してよいが、protobuf再exportは禁止する。非公開helperはstub・ルートexportに含めない。外部APIを変えない純粋な内部ファイル分割は契約変更を伴わない。
5. **テストと受入ゲート:** 新規ロジックにはRPC単位のモックテストを設け、正常系、適用される範囲の境界値・範囲外、型不一致、controller status失敗、通信失敗を確認する。streamがあるRPCは反復処理、cancel()メソッド、with コンテキストマネージャー、失敗 status の yield、通信エラー時の YNXTransportError 送出を確認する。これらの単体テストはCI対象とする。実機確認は手動で安全に行い、実機操作を伴うテストを一般自動テストには含めない。契約との一致、テスト、公開型情報の同期を確認してサービスを受け入れる。

## サービス別引数規約

引数の必須・optionalを判断する際、全サービス共通の規則で決定してはならない。
`src/gen`に定義された各リクエストのフィールドと、各フィールドを使用するメーカーAPIの意味を、サービスごとに確認する。

- `RCSClient`のコンストラクターでは制御グループ、ツール、補助座標フレームなどの任意引数を設定しない。
- 対応するメソッドの引数として`group_no`、`tool_no`、`frame_aux_no`を指定する。
- 必須フィールドは必須引数とする。
- リクエスト定義上optionalまたは省略可能なフィールドは、デフォルト値または`None`を使ってoptional引数とする。
- 新たに定める引数順は、基本的に必須引数を前半、optional引数を後半とする。
- 同じフィールド名でも、サービスまたはRPCごとに必須条件が異なる場合があるため個別に判定する。
- gRPC通信timeout、JobなどのAPI固有wait時間、ストリームレート、増分移動の`sync`は、互いに別の引数として扱う。

**後続工程:** 関連サービスの共通引数をメーカー資料・生成protobuf・既存契約と照合して棚卸しし、同じ引数は基本的に仕様を統一する。RPC固有の意味とメーカー上の制約差異は保持する。今回のMonitorの`rate`と`frame_aux_no`の条件は[Monitor契約](./contracts/ynx-monitor-api.md)に従う。

### 入力型・範囲の検証規約

クライアントは、RPC送信前に利用者入力を検証する。入力が仕様で定めた型や範囲に合わない場合、コントローラーへ送信せず、原因が分かる例外を送出する。

- protobuf定義を入力フィールドの型・構造の基準とする。
- 値の最小値、最大値、文字列長、単位、要素数、Enum候補などは、[リファレンスマニュアル](../HW2481228_service_markdown/リファレンスマニュアル.md)の該当RPCとリンク先のデータ定義を確認し、`src/gen/`の定義と照合する。
- 参照先が欠落している場合やマニュアルと生成コードに不一致がある場合は、独自に解釈せず、契約確定と実装を止めて確認する。
- 型、範囲、長さ、要素数、Enum値などの制約を仕様根拠なく追加しない。
- 根拠資料に範囲制約がない場合、範囲を推測せず、確認できた型・構造だけを検証する。
- 値の暗黙変換、丸め、切り詰め、範囲への自動補正を行わない。
- 入力エラーは日本語で、対象引数、不適合の内容、期待する型・範囲または単位が分かるように通知する。
- 同一の値でもRPCごとに制約が異なる場合があるため、検証は各メソッドの仕様に従う。

### 制御番号の規約

| 引数 | 基本規約 |
|---|---|
| `group_no` | 制御グループを使用するRPCでは必須またはRPC固有の既定値を採用する |
| `tool_no` | 直交位置、ターゲット、位置変数の設定で必要なRPCでは必須、不要なRPCでは公開しない |
| `frame_aux_no` | 補助座標フレームが必要な座標系または位置設定でoptionalまたは必須として扱う |

この表は初期の分類であり、各サービス仕様書で個別の必須条件を確定する。
直交位置のUSER座標やtool座標、P変数のUSER座標などは、RPCごとのフィールド定義を確認してから確定する。

### RPCフィールド・入力制約記述規約

各サービス仕様書は、実装時に次の項目を記載する。

1. 対応するgRPCサービス名とRPC名。
2. リクエストフィールド名、protobuf型、公開Python型、必須性、既定値。
3. 利用者向けPythonメソッド名と引数。
4. Optional引数の省略時の動作。
5. 各入力の許容範囲、文字列長、要素数、単位、Enum値など、根拠資料で確認できた制約。
6. 各制約の根拠となるリファレンスマニュアルの該当RPC・リンク先データ定義と、対応するprotobuf定義。
7. 型・範囲外の入力に対する検証動作と利用者に通知するエラー内容。
8. レスポンスの公開型、timestamp、status。
9. コントローラーから返されたstatus失敗時の扱い。
10. ストリーミングRPCのレート、終了条件、キャンセル方法。
11. 必要なdataclass、Enum、レスポンス型。
12. 受け入れ条件。少なくとも正常境界値、境界外の代表例、型不一致を含める。

サービス仕様書では、protobufメッセージを利用者向けの入力・出力として直接公開しない。
protobuf固有のフィールド名は、公開Python引数がより自然な場合のみ名称を変更する。

### AlarmControl

- アラーム・エラー取得
- アラーム・エラークリア
- アラーム設定

### IO

- 入出力ステータス取得
- 入出力ステータスストリーム取得
- 入出力ステータス設定

### JobControl

- ジョブ開始
- ジョブ完了待ち

### Mode

- モード取得
- セキュリティモード取得

### RealtimeMonitor

**単発RPC (7個):**
- `GetPulse`: パルス座標取得
- `GetAxesPos`: 軸角度座標取得
- `GetCartesianPos`: 直交座標取得（pos_type必須、frame_aux_no optional）
- `GetFeedbackPulse`: フィードバック パルス座標取得
- `GetFeedbackAxesPos`: フィードバック 軸角度座標取得
- `GetFeedbackCartesianPos`: フィードバック 直交座標取得（pos_type必須、frame_aux_no optional）
- `GetFeedbackTorque`: トルクフィードバック取得

**ストリーム RPC (7個):**
- `GetPulseStream`: パルス座標ストリーム（rate必須）
- `GetAxesPosStream`: 軸角度座標ストリーム（rate必須）
- `GetCartesianPosStream`: 直交座標ストリーム（rate必須、pos_type必須、frame_aux_no optional）
- `GetFeedbackPulseStream`: フィードバック パルス座標ストリーム（rate必須）
- `GetFeedbackAxesPosStream`: フィードバック 軸角度座標ストリーム（rate必須）
- `GetFeedbackCartesianPosStream`: フィードバック 直交座標ストリーム（rate必須、pos_type必須、frame_aux_no optional）
- `GetFeedbackTorqueStream`: トルクフィードバック ストリーム（rate必須、unit_type必須）

**共通引数:**
- `rate`: ストリーム周期。単位Hz、最大250Hz。ストリームRPCで必須。
- `pos_type`: 直交座標系の種類（PositionType enum）。GetCartesianPos系で必須。
- `unit_type`: トルク単位（TorqueUnit enum）。GetFeedbackTorque系で必須。
- `frame_aux_no`: Frame補助番号（int）。USER/TOOLでは必須、それ以外では省略可能。指定値は座標系にかかわらず送信する。

### Motion

- サーボON/OFF
- モーション開始・停止・中止
- 単一ターゲット送信
- 複数ターゲット送信
- ターゲットクリア
- ターゲット受信
- 増分移動の開始・停止・設定
- 増分移動バッファの開始・停止・送信

### Variable

- BYTE、INTEGER、DOUBLE、REAL、STRING変数の取得・設定
- 各変数ストリームの取得
- Robot/Base/Station位置変数の取得・設定
- 各位置変数ストリームの取得
- 名前指定変数の取得・設定は今回対象外（[Variable API契約](./contracts/ynx-variable-api.md)参照）

### FileAccess

- 工具、工具中心点、工具負荷の読み取り
- ユーザー座標フレームの読み書き
- 干渉エリアの読み書きとクリア

### SystemInfo

- ファームウェアバージョン取得
- コントローラー構成取得
- 制御グループ特性取得
- カレンダー取得
- 拡張制御グループ特性取得は今回対象外（[SystemInfo API契約](./contracts/ynx-system-api.md)参照）

### Event

- イベント登録
- イベントストリーム受信
- イベントキュークリア

## 公開型

メーカーprotobufメッセージは公開せず、次のパッケージ独自型へ変換する。

- `RCSClient`
- `CartesianPos`
- `PulsePos`
- `AxesPos`
- `PosConfig`
- `PosConfigSide`
- `PosConfigElbow`
- `PosConfigFlip`
- `PosConfigAngle180`
- `PositionType`
- `SpeedAttributes`
- `TorqueUnit`
- `BlendingControl`
- `TypedVariable`
- `APIResponse`
- `StatusCode`
- `GetAlarmErrorResponse`
- `ClearAlarmErrorResponse`
- `SetAlarmResponse`
- `AlarmItem`
- `ErrorItem`
- `YNXClientError`
- `YNXTransportError`
- `YNXStatusError`
- `YNXValidationError`

応答型の共通形状、属性型および分割代入順は[実装済み低レベルサービス応答設計仕様](./low-level-response-interface-spec.md)に従う。

### 位置型群

**PulsePos / AxesPos:**
- 入力型の`pos` 属性は素のリスト形式（int または float）。
- 軸の順序は protobuf 定義に従う。軸名 (S/L/U/R/B/T) との対応は利用側で行う。

**CartesianPos:**
- `pos` 属性は常に6要素リスト `[x, y, z, rx, ry, rz]`で提供される。
- 入力時は protobuf の Frame（Point + Euler）に展開する。
- `aux` は補助情報。入力はboolを除くintまたはfloatでfloatへ変換し、取得応答はfloat。常に設定。
- `pos_config` は位置設定。常に設定。

Monitor・Variableの位置取得結果は上記の入力型ではなく直接`position`リストと、対象に応じた`info`を返す。詳細は[応答設計仕様](./low-level-response-interface-spec.md#rpcごとの属性型分割代入順)に従う。

**PosConfig:**
- `side`, `elbow`, `flip`: 各々独立した enum。未知値は int で返す。
- `r180`, `t180`, `s180`: 同じ値セット（UNSPECIFIED/LESS_THAN_180/GREATER_THAN_OR_EQUAL_180）の enum を共有。
- `ex1`, `ex2`: 拡張フラグ（bool）。

公開型は最初から完全ではなく、参照するメーカー定義または利用要件を実装した時点で随時追加する。
型追加時は、実装、型注釈（生成`.pyi`に`Incomplete`を残さない）、ルート公開シンボル、対応するテストを同じ変更に含める。
現状の型一覧を網羅した仕様として扱わず、新規RPC・データ構造・列挙の追加時に更新する.

## TypedVariable

`TypedVariable`は、変数種別、番号または名称、位置設定を明示する任意機能である。
ローカルキャッシュは持たない。

初回版で扱う種別は次とする。

- BYTE
- INTEGER
- DOUBLE
- REAL
- STRING
- ROBOT_POSITION
- BASE_POSITION
- STATION_POSITION
- PULSE_POSITION
- AXES_POSITION
- IO_ADDRESS
- NAME_RESOLVED

```python
robot_position = TypedVariable.robot_position(no=90)
```

次の動作は含めない。

- 名前から変数型を推測する
- P変数の座標系を推測する
- プロジェクト固有の変数レジストリを提供する
- ローカルキャッシュとYNX側の値を同期する
- 書き込み可否を変数名規則から自動決定する

## ワークフロー

ワークフローは複数の低レベルRPCを組み合わせる任意機能である。
ワークフローを使わなくても低レベルサービスを直接利用できる。

### ジョブ

- ジョブ開始
- ジョブ完了待ち
- ジョブ開始から完了待ちまでの一連処理

サーボON、モード変更、アラーム消去は暗黙に実行しない。

### モーション

- 関節移動ターゲット送信
- 直線移動ターゲット送信
- ターゲット完了待ち
- ターゲットキュークリア

モーション開始・停止・サーボ制御は明示的な低レベルまたはワークフローAPIとして公開する。

### 増分移動

- セッション開始
- 増分位置送信
- セッション停止
- 増分移動バッファの開始・停止・送信

### 変数

- `TypedVariable`の単発読み取り
- `TypedVariable`の単発書き込み
- 型検証済みのリスト操作

一括操作は変数ごとの明示的な順序で実行する。

## ストリーム型仕様

ストリーム RPC は反復可能なストリームオブジェクトを返す。ストリームは次の機能を備える：

**インターフェース:**
- `__iter__()`: 反復可能。各要素はストリームRPC固有のレスポンス型。
- `cancel()`: ストリーム途中で終了。
- `__enter__()`, `__exit__()`: with コンテキストマネージャー対応。

**動作:**
- 失敗 status（controller応答の失敗）もそのまま yield する。status で成否を判定する。
- 通信エラー（gRPC失敗）は `YNXTransportError` で終了。
- cancel() 呼び出しまたは反復終了後、ストリームは停止する。
- VariableとRealtimeMonitorのcancel競合時の扱いは、それぞれの[Variable契約](./contracts/ynx-variable-api.md#ストリーム寿命)と[Monitor契約](./contracts/ynx-monitor-api.md#ストリーム-rpc仕様)に従う。

**使用例:**

```python
# 反復処理
for response in rcs_client.monitor.get_pulse_stream(group_no=1, rate=50.0):
    print(response.position)
    
# with 文での自動終了
with rcs_client.monitor.get_pulse_stream(group_no=1, rate=50.0) as stream:
    for response in stream:
        print(response.position)
        if should_stop:
            stream.cancel()
            break
```

## 戻り値とstatus

各単発RPCはそのRPC固有のレスポンス型を返し、ストリームRPCは各応答をyieldする。実装済み11サービスの各応答は`NamedTuple`で`APIResponse`を継承せず、直接分割の位置ごとに静的型推論できる。変更対象・互換性・受け入れ条件は[応答設計仕様](./low-level-response-interface-spec.md)に従う。
共通属性は`status: StatusCode`と`timestamp: int | None`。RPC固有結果も同じ応答の直下に名前付き属性として公開し、分割代入順は共通メタデータに続けてRPC固有フィールド宣言順とする。RPC別の型・順序は[実装済み低レベルサービス応答設計仕様](./low-level-response-interface-spec.md)を参照する。
`APIResponse`は共通メタデータを表す型であり、`value`で応答内容を包む汎用ラッパーとしては使わない。Variableのスカラー取得応答にある`value`は実データであり、そのまま維持する。

```python
from typing import NamedTuple

class GetAlarmErrorResponse(NamedTuple):
    status: StatusCode
    timestamp: int | None
    errors: list[ErrorItem]
    alarms: list[AlarmItem]
```

応答データは、利用者が意味のある値を少ない段数で取得できる形で公開する。
位置取得では座標リストをレスポンス直下の`position`として公開し、付加情報がある場合は`info`として公開する。
複数の独立した結果（例: `errors`と`alarms`）はレスポンス直下の名前付きフィールドとする。
メーカーprotobufのメッセージ階層やフィールド階層をそのまま公開型へ複製してはならない。

アラーム・エラー情報は、メーカーから返された本文を独自型へ移したうえで保持する。

statusの扱いは次とする。

- コントローラーstatusが成功: RPC固有のレスポンス型に結果、status、timestampを含めて返す。
- コントローラーstatusが失敗: 低レベルAPIではレスポンスのstatusとして返す。ただしModeの定義外受信値は[Mode契約](./contracts/ynx-mode-api.md)に従い例外とする。
- 接続・通信・タイムアウト失敗: 通信例外を送出する。
- 入力検証失敗: 検証例外を送出する。
- Modeの定義外受信値: [Mode契約](./contracts/ynx-mode-api.md)に従い`ValueError`を送出する。
- ワークフローで処理継続不能: `YNXStatusError`を送出する。

未知のstatusは数値とメーカーのstatus名を保持する。
マニュアルの日本語説明はエラー例外へ含めない。

## 例外

公開例外は次とする。

- `YNXClientError`: ライブラリ共通基底
- `YNXTransportError`: 接続、タイムアウト、gRPC通信失敗
- `YNXStatusError`: コントローラーstatusによる処理停止
- `YNXValidationError`: 引数、型、範囲、必須コンテキストの検証失敗

例外メッセージは日本語とする。
例外には可能な場合、API名、status名、数値status、元の通信エラーを含める。

## パッケージ構造

リポジトリのソース配置（現状維持）と、`build_wheel.py`がビルド時に組み替えるwheel内の配置は次のとおり。

| ソース | wheel内 | 責務 |
|---|---|---|
| `src/__init__.py` | `ynx_lib/__init__.py` | ルートexport |
| `src/client/rcs_client.py` | `ynx_lib/client/rcs_client` | 低レイヤ`RCSClient`。接続管理とサービス属性 |
| `src/client/ynx_client.py`、`src/client/_*_operations.py` | `ynx_lib/client/` | 中レイヤ`YNXClient`と機能別の内部責務 |
| `src/client/exceptions.py` | `ynx_lib/client/exceptions` | 公開例外 |
| `src/client/services/` | `ynx_lib/client/services/` | メーカーRPCのサービスAPI。protobufと公開型の変換 |
| `src/client/types/` | `ynx_lib/client/types/` | 利用者向け公開型 |
| `src/gen/` | `ynx_lib/gen/` | メーカー提供のprotobuf・gRPC stub（`.py`のまま） |
| — | `ynx_lib/py.typed` | 型情報を提供するパッケージの目印 |

```text
ynx_lib/
├── __init__.py
├── py.typed
├── client/
│   ├── __init__.py
│   ├── <module>.<拡張子>   # Cython拡張モジュール
│   ├── <module>.pyi
│   ├── services/            # 同上（__init__.py、拡張モジュール、.pyi）
│   └── types/               # 同上（__init__.py、拡張モジュール、.pyi）
└── gen/
    ├── __init__.py
    └── *_pb2*.py
```

- wheel最上位には`ynx_lib/`のみを置き、`gen`、`src`、`test*`を置かない。
- protobuf型はサービス実装と内部変換からのみ参照し、利用者へ再公開しない。

## rc_variable.pyとrc_manager.py

旧`rc_variable.py`の`RobotVariables`はB/I/P/IN/OUTに限定され、変数名から型を推測するため、S/Dなどの型や座標設定へ拡張しにくい。この変数管理APIは削除し、汎用ライブラリでは提供しない。

旧`rc_manager.py`はプロジェクト固有のラップレイヤーであるため削除する。
利用側でプロジェクト固有の変数定義や制御手順が必要な場合は、利用側のパッケージでラップする。

## 受け入れ条件

- Python 3.10、3.11、3.12でwheelをインポートできる。
- wheelに`py.typed`と公開モジュールに対応する`.pyi`を含める。
- `src/gen`の全RPCを低レベルサービスから呼び出せる。
- 接続先ホストをコンストラクター引数で変更できない。
- 対応メソッドの任意引数は省略できる。
- 複数ツールを呼び出しごとに切り替えられる。
- `frame_aux_no`のみを公開する
- timestampとstatusをレスポンスへ含める。
- 各RPCはRPC固有レスポンス型を返し、結果を汎用`value`フィールドの内側に置かない。
- protobufの入れ子構造を利用者向けレスポンス型へそのまま露出しない。
- 低レベルAPIでコントローラーstatus失敗をレスポンスとして返せる。
- 接続・タイムアウト・gRPC通信失敗を例外で通知できる。
- アラーム・エラー本文をメーカー応答の値から変更せず返せる。
- プロジェクト固有の変数定義、設定、ローカルキャッシュを含めない。
- メーカーprotobuf型をルート公開しない。

### パッケージ化の受け入れ条件

- 対象6種（Windows x64 / Linux x64 × Python 3.10/3.11/3.12）のbinary wheelが生成される。
- 各環境の新規venv（`venv/ynx_lib_env`）でwheelをインストールし、実機接続なしで`from ynx_lib import RCSClient, YNXClient, YNXError`が成功する。
- wheelに`ynx_lib/py.typed`と`.pyi`を含む。
- wheelの`ynx_lib/client/`配下は、`__init__.py`を除き`.py`ソースを含まず、拡張モジュールのみである。
- wheelの最上位に`gen`、`src`、`test*`を含まない。
- `sys.path`を書き換えるコードが残っていない。
- wheelメタデータの依存が`grpcio`、`protobuf`、`PyYAML`のみであり、`grpcio-tools`を含まない。
- 公開部分の`.pyi`に`Incomplete`が残っていない。
- `venv/test_env`で`src/test`の単体テストが成功し、実機テスト（`tests/`）は実行されない。
- mypyがインストール済み`ynx_lib`の型を認識する。
- パイプラインは`main`とPRではビルド・テストのみ行い、`v*`タグ時のみwheelと`ynx-lib-docs`を各1回公開する。

## 後続の検討事項（パッケージ化の対象外）

以下はパッケージ化の要件・受け入れ条件に影響しない既存の検討事項であり、本パッケージ化では扱わない。

- 各RPCの未登録または未確認status一覧
- ストリームのキャンセル、再接続、バックプレッシャー仕様
- 複数コントローラーインスタンス間で接続チャネルを共有するか
