# サービス実機確認スクリプト仕様

## 目的・適用範囲

利用者がVS CodeのPythonデバッグモードで実機確認スクリプトのAPIを1つずつ実行し、statusを見てYNXコントローラーの既存サービスAPIの動作を確認する。

また、`src/test_client/`配下の全Pythonスクリプトについて、中レイヤ機能追加および新規実機確認スクリプト作成時にも同じ問題を繰り返さないための責務分離・公開API利用・型補完・終了処理の共通規約を定める。この規約は今回の既存スクリプト整理だけでなく、今後追加する確認スクリプトにも適用する。

- フロントエンド: No。
- 独立したバックエンド/APIサーバー: No。
- バックエンド/API: Yes（Pythonの中レイヤAPIと確認スクリプト）。
- 実行コード: 既存のPythonクライアントAPIを使う実機確認スクリプト。
- AI開発: No。
- 対象サービス: AlarmControl、IO、ModeGet、RealtimeMonitor、Variable、SystemInfo、ServoPowerControl、JobControl、IncrementMove、MotionControl、TargetControl。
- 対象の確認スクリプト: IO、ModeGet、RealtimeMonitor、Variable、SystemInfo、ガード付きサーボON、YNXClientによるサーボON/OFF、YNXClientによるロボット位置変数書き込み、ガード付きジョブ実行、ガード付き増分移動、YNXClientによる増分移動、および3点のターゲット移動。低レイヤ`src/test_service/`のAlarmControl既存挙動は変更しない。`src/test_client/`のAlarm確認は共通規約に従う。
- 今回の変更対象外: 未実装サービス、その他のワークフロー。将来の対象サービスの追加時も、この仕様書に反映する。
- スクリプトは[中レイヤAPI変更](./mid-level-api.md)の新名称とstatus判定に追従改修する。低レイヤ契約とRCSClientの接続先は変更しない。
- Monitor中レイヤ拡張は[Python API契約](./contracts/ynx-lib-api.md#monitor位置トルクの取得監視)に従う。既存公開動作、低レイヤ契約およびDB契約は維持する。SQLおよびDBは対象外とする。

## `src/test_client`確認スクリプト共通規約

### 分類・配置・命名

中レイヤ確認スクリプトは、確認対象の粒度により次の2種へ必ず分類する。低レイヤ個別サービス確認の`src/test_service/`とは責務を分離する。

| 分類 | 目的 | 配置・命名 |
|---|---|---|
| サービス確認／機能確認 | 同じ公開機能に属するGet/Stream/Writeを所定順ですべて確認する | `src/test_client/services/<対象>_check.py` |
| ワークフロー確認 | 複数の公開操作、状態遷移、安全停止、順序制約を含む一連の処理を確認する | `src/test_client/workflows/<対象>_workflow_check.py` |

サービス確認は対象サービスの公開APIをサービス単位で網羅し、独立した機能確認をワークフローへ分割しない。P変数の5種類の書き込みも独立した機能確認である。

共通処理のみを持つ非エントリーポイントは`src/test_client/_common/`へ置き、ファイル名を`_`で開始する。確認スクリプトとは別に独立起動入口を増やす場合は、この仕様の分類に従う。各エントリーポイントは引数なしで単独起動でき、`if __name__ == "__main__": sys.exit(main())`から終了コードを伝播する。

現行ファイルは後続リファクタリングで次の分類・配置へ移行する。

| 現行ファイル | 分類 | リファクタリング後の位置 |
|---|---|---|
| `alarm_check.py` | サービス確認 | `services/alarm_check.py` |
| `io_check.py` | サービス確認 | `services/io_check.py` |
| `variable_check.py` | サービス確認 | `services/variable_check.py` |
| `p_variable_check.py` | サービス確認 | `services/p_variable_check.py` |
| `monitor_check.py` | サービス確認 | `services/monitor_check.py` |
| `servo_on_off_check.py` | ワークフロー確認 | `workflows/servo_on_off_workflow_check.py` |
| `increment_move_check.py` | ワークフロー確認 | `workflows/increment_move_workflow_check.py` |
| `robot_pos_variable_check.py` | サービス確認に統合 | `services/p_variable_check.py` |
| `job_control_check.py` | ワークフロー確認 | `workflows/job_control_workflow_check.py` |

`_client_check_common.py`と`_stream_check.py`は共通責務として`_common/`へ移行する。今後サービスまたはワークフローに分類できない確認を追加する場合は、実装前にユーザーと分類を合意する。

### 公開API利用

`YNXClient`を使う確認スクリプトは、`YNXClient`の公開メソッドだけを呼び出す。少なくとも次を禁止する。

- `_from_config`、`_load_config`、アンダースコアで始まる操作クラス、公開契約にないメソッド・属性。
- `src/client/services/`などの内部ヘルパー、内部型変換関数、内部バリデーション関数。
- `YNXClient`内部の設定辞書・タプル、保持中タスク番号、低レイヤサービス属性を用いた中レイヤ処理の再実装。
- 低レイヤ`RCSClient`の呼び出しによる中レイヤ確認の代替。

クライアントは公開コンストラクター`YNXClient("configs/ynx.yaml")`相当で生成する。入力・YAMLの型、値域、設定の検証と既定値解決はAPIに委ね、スクリプトで再実装しない。APIが初期化時に行う検証はそのまま維持する。

`_common/`内の確認スクリプト共通関数は、確認コード専用のヘルパーであるため使用できる。ただし公開APIの内部状態や非公開実装への依存を隠す用途には使わない。

### 関数責務

全エントリーポイントの`main()`に確認対象の公開API呼び出しを順番に直接記述し、単発応答を直接分割代入する。`check_*`関数や共通runnerで呼び出しを隠さず、起動時にAPIを選ぶif/switchも設けない。ただし[YNXClient増分移動ワークフロー](#ynxclientガード付き増分移動)では、選択した位置種別のSetを呼び出す分岐を設ける。ログの補助関数やストリームの安全な受信・キャンセル処理は利用できる。安全停止・ストリーム・接続の寿命管理は維持する。

```python
status, timestamp = client.write_p_value_pulse(PULSE_NO, PULSE_POSITION)
```

`require_int32(...)`や`validate_*`でAPI引数を包まず、APIが受け付ける型の引数を直接渡す。型を偽装する`cast`は使わない。不要になった共通コードを整理する。

クライアントは1起動につき1回生成し、所有者である`main()`の起動側が`finally`相当の共通後始末で`close()`を試みる。安全停止APIは機能固有のワークフロー関数が責任を持ち、単なる接続終了と混同しない。安全停止の要否・実行条件・失敗時挙動は各ワークフロー節に従い、`close()`はサーボOFFやジョブ停止の代替にしない。開始・停止・後始末の途中で例外または中断が発生しても、各ワークフローの合意済み安全規則に従って必要な後始末を試み、失敗があれば終了コードを非0にする。

### 戻り値・型補完

単発RPCは、属性アクセスを新たな標準とせず、必ず戻り値を公開の分割代入順で直接受け取る。

```python
status, timestamp = client.servo_on()
status, timestamp, position, info = client.read_p_value(no)
```

RPCの位置、要素数、公開型は[実装済み低レベルサービス応答設計仕様](./low-level-response-interface-spec.md#rpcごとの属性型分割代入順)および各API契約に従う。ストリーム自体はタプル化せず、`for`等で得た各応答を同じ規則で分割代入する。応答を一度`response`へ格納して属性参照するだけの既存形式は、この規約へ統一する対象とする。

公開APIの応答型は既存契約どおり`NamedTuple`とし、スクリプト自身の関数引数・戻り値・状態保持値にもPython型注釈を付ける。少なくとも`main() -> int`、公開クライアントを受ける関数の`YNXClient`引数型、補助関数の入力型と戻り値型を明示する。型を失う`Any`の追加や、位置情報を失う裸の`tuple`への変換を確認コードへ新設しない。

VS Code Pylanceで、各公開メソッドの戻り値を直接分割した変数に位置対応する公開型が表示され、`status.code`、`status.name`およびRPC固有フィールドが補完されることを受け入れ条件とする。実行時の値確認や型の推測だけで代用しない。

### 実行責務フローと入出力

全スクリプトのエントリーポイントから各責務への標準フローは次の順序とする。

```text
main
  -> ログ初期化
  -> 設定値・スクリプト入力の取得
  -> 安全警告、クライアント生成
  -> 各APIをmainで所定順に直接実行し応答を表示
  -> 例外・中断の通知
  -> 必要な安全停止、ストリーム終了およびclient.close
  -> 終了コード
```

- 入力: 既存の`configs/ynx.yaml`、ファイル内で利用者が設定する設備依存値。危険な既定値を設定しない。CLI引数は個別仕様で合意した場合を除き追加しない。
- 実行前の警告: 利用者に設備・周囲の安全と設定内容の確認を求める。確認はインターロックではない。
- 出力: loggerへの操作名、`status`、`timestamp`、公開API固有データ、例外・状態不明・終了理由。標準終了コードは成功`0`、入力・通信・操作・安全停止・接続終了の失敗`非0`。
- 設定・入力エラー: APIの初期化時または該当呼び出し時に検出される。後続の入力不備の発覚前に、それ以前の書き込みや移動が実行され得る。
- 返却された失敗statusはそのまま表示し、後続の確認APIへ進む。例外として通知された失敗はstatusを捏造せず停止し、利用可能なstatusとtimestampを表示する。安全停止の条件はstatusの表示・継続と混同しない。
- 例外・通信エラー: 成功扱いにせず、再試行せず、個別仕様の安全規則へ従って停止・後始末する。
- ユーザー中断: 通知して個別仕様の安全規則へ従い、接続解放を試みる。
- 秘密値: ログ、標準出力、外部保存へ出力しない。

### 後続実装の静的検証

既存スクリプトのリファクタリングおよび新規追加時は、次を後続検証として必須とする。実機接続は自動検証の対象にしない。

- Ruff: 対象Pythonファイルでエラーがない。
- Mypy: 対象ファイルで公開APIの引数型・戻り値型・分割代入型の不整合がない。
- pytest等の対象自動テスト: 実行順、公開APIの引数・型、失敗status後の続行、ログ、例外・中断時の停止と安全停止、ストリーム解放、`client.close()`、終了コードをモックで検証する。
- Pylance: 本節の直接分割代入と型注釈について補完表示を確認する。
- 構造確認: 全スクリプトが上表のいずれかに分類され、配置・命名が一致し、非公開参照や重複入力検証、型偽装castを含まず、API呼び出しが`main()`に見え、単発RPCが直接分割代入される。

各サービスの入力、型、制約、戻り値は[AlarmControl契約](./contracts/ynx-alarm-api.md)、[IO契約](./contracts/ynx-io-api.md)、[Mode契約](./contracts/ynx-mode-api.md)、[Monitor契約](./contracts/ynx-monitor-api.md)、[Variable契約](./contracts/ynx-variable-api.md)、[SystemInfo契約](./contracts/ynx-system-api.md)、[ServoPowerControl契約](./contracts/ynx-servo-power-control-api.md)、[JobControl契約](./contracts/ynx-job-api.md)に従う。

## 配置・起動

`src/test_service/`にサービス単位で次のファイルを置く。各ファイルは単独で直接起動でき、pytestのテストモジュールとしては実行しない。

| サービス | ファイル |
|---|---|
| AlarmControl | `alarm_control_check.py`（既存） |
| IO | `io_check.py` |
| ModeGet | `mode_get_check.py` |
| RealtimeMonitor | `realtime_monitor_check.py` |
| Variable | `variable_check.py` |
| SystemInfo | `system_info_check.py` |
| ServoPowerControl | `servo_power_control_check.py` |
| JobControl | `job_control_check.py` |
| IncrementMove | `increment_move_check.py` |
| MotionControl / TargetControl | `motion_target_check.py` |

Python 3.10〜3.12、`grpcio`、`protobuf`を使用し、リポジトリルートを作業ディレクトリとして各ファイルをVS Codeで開き、Pythonデバッグモードで起動する。`RCSClient`の固定接続先と対応するサービス属性を使用する。既存のログ設定を使用し、標準エラー出力とカレントディレクトリの`logs/app.log`へ出力する。

YNXClientを使う確認スクリプトは、前節の分類に従って`src/test_client/services/`または`src/test_client/workflows/`へ置き、リポジトリルートを作業ディレクトリとしてwheelを使わず現行ソースから単独で直接起動する。後続リファクタリング前の現行ファイル名を個別節で参照する場合、その節の「新規・配置」よりも前節の移行先を優先する。各スクリプトの入力は、以下の個別仕様に従う。

IO、ModeGet、RealtimeMonitor、Variable、SystemInfoの5ファイルは、各`main`内で`RCSClient()`を生成して対応するサービス属性を取得し、対象の全実装済みAPIを下記の記載順に直接呼び出す。選択用API定数や選択のためのif分岐、メニュー、確認プロンプト、操作ガードは設けない。通常実行ではSetを含めて連続実行し、利用者はデバッガーのブレークポイントで1操作ずつ確認する。ServoPowerControlとJobControlのガードおよび操作順は、それぞれの専用節に従う。既存の[AlarmControl実機確認スクリプト](../src/test_service/alarm_control_check.py)は、下記のAlarmControl固有の順序と挙動を維持する。

## 共通入力・設定

- IO、ModeGet、RealtimeMonitor、Variable、SystemInfoの5スクリプトでは、装置依存の引数を実行前にスクリプト内で利用者が設備に合わせて設定する。各設定には変数名、Python型、用途、単位、選択可能な値または該当契約の制約を日本語で説明する。
- 上記5スクリプトでは、実機用の番号、アドレス、値、位置、座標、ツール等に固定の例値を要求しない。動作確認に必要な値が設定されているものとして、そのままサービスAPIへ渡す。確認スクリプト側で追加の入力ガード、確認プロンプト、値の補正を行わない。サーボON用のIOアドレスとガードは「ServoPowerControl：ガード付きサーボON」に従う。
- 低レイヤJobControl確認スクリプトでは`JOB_NAME`、`TASK_NO`、`LINE_NO`を実行前にスクリプト内で設定する。ジョブ名は空でない文字列、番号は32ビット整数とし、コントローラーで有効な値を利用者が事前確認する。未設定値ではサーボON前に停止する。YNXClientを使うジョブ確認スクリプトは、後述の個別仕様に従う。
- IncrementMoveの入力と実行条件は専用節に従う。
- MotionControl / TargetControlの入力と実行条件は専用節に従う。
- RPC timeoutは通常5秒とする。JobControlの`wait_for_job_end`のみコントローラー待機時間を`-1`、gRPC timeoutを`None`に設定する。
- IO、RealtimeMonitorとVariableのストリームでは、rateと取得件数をコード内で設定する。各受信応答を出力し、指定件数に達したらストリームをcancelして次のAPIに進む。
- 接続は`RCSClient`を使い、終了・例外・中断時にクライアントを閉じる。

## サービスごとの確認対象

IO、ModeGet、RealtimeMonitor、Variable、SystemInfoの5サービスの表は上から下へ、同一行に複数APIがある場合は左から右へ呼び出し順を示す。各応答のフィールドと分割代入順は[共通応答仕様](./low-level-response-interface-spec.md#rpcごとの属性型分割代入順)に従う。ServoPowerControlとJobControlの順序は各専用節に記載する。

### AlarmControl

既存スクリプトは引数なしで直接起動し、`RCSClient.alarms`を使用する。リポジトリルートから `python src/test_service/alarm_control_check.py` でも起動できる。

| API | コード内で設定する入力 | 確認する応答 |
|---|---|---|
| `get_alarm_error` | timeout以外なし | `GetAlarmErrorResponse`のstatus、timestamp、errors、alarms |
| `clear_alarm_error` | timeout以外なし | `ClearAlarmErrorResponse`のstatus、timestamp |
| `set_alarm` | `alarm_code`、`alarm_message`、`sub_code` | `SetAlarmResponse`のstatus、timestamp |

確認入力やメニューを設けず、取得、クリア、設定の順に実行する。デバッグ時はブレークポイントで個々の操作を確認できる。`set_alarm`の設定値はサービス側で検証されるため、不正値はクリア後に検出される。入力不備、gRPC失敗、成功以外のstatusでは通知して終了し、残りの操作は実行しない。`STATUS_SUCCESS`（数値1）のみ後続操作に進む。この判定は操作の継続可否判断であり、実機結果の自動合否判定や自動復旧ではない。

### JobControl：ガード付きジョブ実行

`job_control_check.py`は単独で直接起動し、既存の`RCSClient`を使う。実行前に`JOB_NAME`、`TASK_NO`、`LINE_NO`を対象設備に合わせて設定する。未設定値ではサーボON前に停止する。各通常RPCのtimeoutは5秒。

1. サーボON前にModeGet成功かつ`remote == 1`、アラーム取得成功かつ`errors`・`alarms`が空、IO取得成功かつIO 80053が整数値1の1件であることを確認する。条件不成立または取得失敗時は停止する。
2. `client.servo.power_on_servos`を呼び出し、`status.code == 1`の場合のみ続行する。
3. `client.jobs.start_job(JOB_NAME, line_no=LINE_NO)`を呼び出し、`STATUS_SUCCESS`の場合のみ続行する。
4. 開始成功応答後に0.3秒待ち、`client.jobs.wait_for_job_end(TASK_NO, wait_time=-1, timeout=None)`を呼び出す。`STATUS_SUCCESS`または`STATUS_JOB_NOT_BUSY`をジョブ完了として扱う。
5. 完了応答後に3秒待ってから`client.servo.power_off_servos`を呼び出す。完了後の待機が中断・失敗した場合もOFFを試行する。OFF成功は`status.code == 1`とする。

サーボON成功後にジョブ完了を確認できない場合（ジョブ開始失敗、開始後の待機中断、完了待機の失敗・通信エラー・中断など）は、ジョブが継続中かもしれないためサーボOFFを行わず、非0で終了して状態確認を促す。完了後のサーボOFF失敗は再試行せず、非0で終了してサーボ状態の確認を促す。全工程成功時のみ0で終了する。各終了経路で`RCSClient`を閉じる。実行前に利用者がジョブ・タスク、実行中ジョブ、設備周囲の安全を確認し、この事前チェックが強いインターロックではないことに留意する。

各API応答と失敗理由はloggerで表示する。実機を使わないモックテストで、呼び出し順、入力、ガード、完了status、待機、完了未確認時のOFF抑止、OFF失敗・中断時の動作、接続解放を確認する。実機での最終確認は利用者が行う。

### IncrementMove：ガード付き増分移動

`increment_move_check.py`は単独で直接起動する。利用者は実行前に`GROUP_NO`（0〜31の整数）、`TOOL_NO`（uint32）、`SEND_COUNT`（1以上の整数）と`POSITION_DATA`（BASE用`CartesianPos`）をスクリプト内に設定する。未設定を初期値とし、不備は接続前に理由をログして終了する。`pos`は有限のintまたはfloatの`[x, y, z, rx, ry, rz]`、XYZはmm（0.001 mm = 1 µm）、回転は度。`aux`は有限のintまたはfloat、`pos_config`は既存型の各フィールドに従う。番号と位置設定の実機での有効性は利用者が確認する。Startの`control_group_bit`は`1 << GROUP_NO`とする。

JobControlと同じサーボON前ガード（ModeGetの成功と整数remote 1、アラーム取得成功と両リスト空、IO 80053取得成功と整数1の1件）を確認し、不成立・取得失敗時はONもStartも行わない。サーボON後にStartし、成功応答のtask_noで同じ移動量のSetを指定回数送る。Set開始同士は4ms以上空け、遅れを詰めない。前回のSet開始からの経過時間に応じて次の送信まで待つ。単調時計を使用するが、Windows/Pythonと通信にリアルタイム保証はない。利用者は実行前に周囲の安全と遅延・途絶時のコントローラー動作を確認する。事前ガードはインターロックではない。

ON、Start、Set、Stop、OFFのgRPC timeoutは5秒、Setの`operation_timeout`は1000（単位は推測しない）。成功はstatus codeが整数1。Start成功後は成功時もSetの失敗・中断時もStopを一度試し、その直後にOFFを一度試す。Startが失敗・途絶・中断した場合はSet/Stopを行わずOFFを試す。サーボONの通信失敗・中断時もOFFを試す。サーボONの不成功statusではJOBと同様にOFFせず終了する。Stop失敗・途絶・中断でもOFFを試し、OFFは再試行しない。異常は非0、すべて成功した場合のみ0。安全上の不確実性があれば状態不明を警告し設備の確認を促す。接続は例外・中断時も閉じる。

実機を動かさないモックテストで設定、ガード、順序、回数・移動量、フェイク単調時計による開始間隔、失敗・例外・中断時のStop/OFFと終了コード、接続解放を確認する。実機での最終確認は利用者が行う。APIの詳細は[IncrementMove契約](./contracts/ynx-increment-move-api.md)に従う。

### MotionControl / TargetControl：3点のターゲット移動

`motion_target_check.py`を単独で直接起動する。利用者は3点のBASE絶対位置を`CartesianPos`（各点の姿勢、aux、pos_configを含む）で設定し、共通の直線速度、グループ番号、ツール番号、および対象の`clear_target`用`control_group_bit`を個別に指定する。消去対象ビットは番号から推測せず、利用者が実機仕様を確認して設定する。3点・姿勢・auxは有限値、速度は正の有限intまたはfloat、番号と設定型はAPI契約に適合させる。未設定・不正な場合は接続前に終了する。

利用者は実行前に動作範囲、位置、姿勢、速度、周辺の安全、MotionControlが停止状態でキューが空であることを確認し、他の操作を排除する。以前の`start_motion`が有効な場合、ターゲット登録によって直ちに動き出す可能性がある。これらの確認や事前ガードはインターロックではない。

1. `send_linear_motion_target`で3点を順番に登録し、各点の`target_id`を保存する。成功応答であってもID 0は結果不在と区別できないため中止し、IDの重複時も個々の点を識別できないため中止する。
2. 3点登録後、サーボON直前にJOBと同じガード（ModeGet成功かつ整数`remote == 1`、アラーム取得成功かつ`errors`・`alarms`が空、IO 80053の取得成功かつ唯一の値が整数1）を行い、成立時にサーボONする。
3. `start_motion`で動作を開始し、3つのIDについて順番に`receive_target`で`STATUS_SUCCESS`と`RECEIVED_TARGET_STATUS_COMPLETE`を確認する。これはターゲットの実行完了を示すものであり、実停止や厳密な位置到達を保証しない。確認中に次の点へ進む可能性がある。
4. 3点完了後は`stop_motion`、対象キューの`clear_target`、サーボOFFを順に行う。それぞれ1回試し、いずれかが失敗しても後続処理を試し、状態不明を警告して非0で終了する。

各RPCのgRPC timeoutは5秒。`receive_target`のコントローラー側`operation_timeout`は1000で、単位は推測しない。待機が失敗した場合の再試行は行わない。

登録中の失敗・通信途絶・中断、ガード不成立またはサーボONの失敗・通信途絶時は、サーボOFF、対象キューの消去を順に各1回試行する。MotionControl開始時または完了待機中の失敗・通信途絶・中断時は`abort_motion`（停止とサーボOFF）と対象キュー消去を順に各1回試行する。いずれも先の処理が失敗しても後続を試行し、非0で終了する。通信途絶時は登録・停止・サーボ状態が不明な可能性を警告して設備の確認を促す。キュー消去は対象グループの既存ターゲットにも影響する。全工程・終了処理が成功した場合のみ0で終了し、接続を閉じる。

実機を使わないモックテストで入力検証、登録順とID、ガード、到達状態、正常・異常時の後始末、接続解放を検証する。実機での最終確認は利用者が行う。詳細は[MotionControl契約](./contracts/ynx-motion-control-api.md)と[TargetControl契約](./contracts/ynx-target-control-api.md)に従う。

### IO

`RCSClient.io`を使用する。対象は汎用入力、汎用出力の信号に限る。Get、GetStream、Setをこの順に実行する。アドレスと値は利用者が対象設備に合わせて設定し、自身で信号を書き換えて確認する。ネットワーク入力、外部信号、専用信号、パネル、補助リレー、制御入力、疑似入力、レジスタは対象外とする。

| API | コード内で設定する入力 | 確認する応答 |
|---|---|---|
| `get_io_status` | 汎用入力または汎用出力アドレス一覧 | `GetIOStatusResponse`のstatus、timestamp、values |
| `get_io_status_stream` | 汎用入力または汎用出力アドレス一覧、rate、取得件数 | 各`GetIOStatusStreamResponse`のstatus、timestamp、values |
| `set_io_status` | 汎用出力アドレスとuint32値からなる`IOWrite`一覧 | `SetIOStatusResponse`のstatus、timestamp、set_num |

アドレス範囲、件数、値の制約はIO契約に従う。入力信号への書き込みは行わない。

### ModeGet

`RCSClient.mode`を使用し、以下の順に実行する。

| API | コード内で設定する入力 | 確認する応答 |
|---|---|---|
| `get_mode` | timeout以外なし | `GetModeResponse`のstatus、timestamp、mode、remote |
| `get_security_mode` | timeout以外なし | `GetSecurityModeResponse`のstatus、timestamp、security_mode |

両応答を直接分割し、[Mode契約](./contracts/ynx-mode-api.md)の公開型・値を表示する。定義外のモード値は同契約の`ValueError`として扱う。実機での確認と結果判定は利用者が手動で行い、自動テストでは実機操作を行わない。

### RealtimeMonitor

`RCSClient.monitor`を使用し、全14 APIを以下の順に実行する。取得対象の`group_no`、`tool_no`、`pos_type`、条件付きの`frame_aux_no`、`unit_type`を対象APIに応じて設定する。ストリームにはrateと取得件数も設定する。型、選択肢、条件はMonitor契約に従う。

| API | 設定する主な入力 |
|---|---|
| `get_pulse` / `get_pulse_stream` | `group_no`。Streamはrate、取得件数 |
| `get_axes_pos` / `get_axes_pos_stream` | `group_no`。Streamはrate、取得件数 |
| `get_cartesian_pos` / `get_cartesian_pos_stream` | `group_no`、`tool_no`、`pos_type`、必要な場合`frame_aux_no`。Streamはrate、取得件数 |
| `get_feedback_pulse` / `get_feedback_pulse_stream` | `group_no`。Streamはrate、取得件数 |
| `get_feedback_axes_pos` / `get_feedback_axes_pos_stream` | `group_no`。Streamはrate、取得件数 |
| `get_feedback_cartesian_pos` / `get_feedback_cartesian_pos_stream` | `group_no`、`tool_no`、`pos_type`、必要な場合`frame_aux_no`。Streamはrate、取得件数 |
| `get_feedback_torque` / `get_feedback_torque_stream` | `group_no`、`unit_type`。Streamはrate、取得件数 |

### Variable

`RCSClient.variables`を使用し、全24 APIを以下の順に実行する。`no`は全APIで設定する。Set APIは対象種別に応じた`value`、または対象APIに必要な`position_type`、位置、`tool_no`、`frame_aux_no`を設定する。Stream APIはrateと取得件数も設定する。設定型・値域・位置データ要件はVariable契約に従う。

| 変数種別 | API |
|---|---|
| Byte | `get_byte_variable`、`get_byte_variable_stream`、`set_byte_variable` |
| Integer | `get_integer_variable`、`get_integer_variable_stream`、`set_integer_variable` |
| Double | `get_double_variable`、`get_double_variable_stream`、`set_double_variable` |
| Real | `get_real_variable`、`get_real_variable_stream`、`set_real_variable` |
| String | `get_string_variable`、`get_string_variable_stream`、`set_string_variable` |
| RobotPos | `get_robot_pos_variable`、`get_robot_pos_variable_stream`、`set_robot_pos_variable` |
| BasePos | `get_base_pos_variable`、`get_base_pos_variable_stream`、`set_base_pos_variable` |
| StationPos | `get_station_pos_variable`、`get_station_pos_variable_stream`、`set_station_pos_variable` |

Setはコントローラーの変数を書き換える。位置変数の書き込みを含め、値と対象番号は利用者が設定する。

### SystemInfo

`RCSClient.system`を使用し、以下の順に実行する。

| API | コード内で設定する入力 | 確認する応答 |
|---|---|---|
| `get_firmware_version` | timeout以外なし | `GetFirmwareVersionResponse`のstatus、timestamp、string_version_firmware、controller_type、version |
| `get_configuration` | timeout以外なし | `GetConfigurationResponse`のstatus、timestamp、group_bit、group_num、robot_num、base_num、station_num |
| `get_group_properties` | `group_no` | `GetGroupPropertiesResponse`のstatus、timestamp、properties |
| `get_calendar` | timeout以外なし | `GetCalendarResponse`のstatus、timestamp、year、month、day、hour、minute、second、millisecond |

### ServoPowerControl：ガード付きサーボON

`servo_power_control_check.py`は単独で直接起動し、既存の`RCSClient`を使う。以下を順に実行し、最初の不成立で停止する。各RPCのtimeoutは5秒。

1. `client.mode.get_mode`の`status.code == 1`と`remote == 1`を確認する。TEACH/PLAYは条件にしない。未定義のmode値による取得例外を含め、取得失敗や不明なremoteでは停止する。
2. `client.alarms.get_alarm_error`の`status.code == 1`と`errors`・`alarms`の両方が空であることを確認する。
3. `client.io.get_io_status([80053])`の`status.code == 1`と、`values`がちょうど1件の整数値1であることを確認する。
4. `client.servo.power_on_servos`を呼び出し、`status.code == 1`を成功とする。成功時のみ3秒待機して`client.servo.power_off_servos`を呼び出す。

各応答の取得値と、失敗時の理由をログに表示する。アラームクリアとIO書き込みは行わない。ON失敗時はOFFを呼び出さず、ON成功後に待機が中断された場合もOFFを試行する。OFFを含むいずれかの取得・操作が失敗した場合は非0、すべて成功した場合は0で終了し、接続を閉じる。状態取得からON要求までの競合を防止する強いインターロックではないため、実行前に利用者が設備・周辺の安全を確認する。

実機を使わないモックテストで、呼び出し順と入力、成功、各不成立・取得失敗・ON失敗での停止、待機中断時のOFF試行、OFF失敗、接続の解放を確認する。実機での最終確認と結果判定は利用者が行う。

### YNXClient：実機サーボON/OFF確認

このサーボON/OFF確認スクリプトは、現行ソースの`YNXClient`を`configs/ynx.yaml`で初期化する。入力はこの設定ファイルのみで、追加の設備入力や低レイヤAPIの直接呼び出しは行わない。

利用者は実行前に設備周辺の安全と設定内容を確認する。この確認はインターロックではない。スクリプトは次の順で処理する。

1. 既存のlogger設定を使用して実行ログを出し、`YNXClient`を初期化する。
2. `servo_on()`を呼び出し、返却された`status`と`timestamp`をログに記録する。`servo_on()`が例外となった場合（事前条件のエラー・通信途絶を含む）は自動で`servo_off()`を呼ばず、既存loggerで失敗を通知し、得られる場合は`status`と`timestamp`も記録してサーボ状態の確認を促し、異常終了する。中レイヤはONの失敗statusを例外として通知する。
3. ON成功後に3秒待機してから`servo_off()`を呼び出し、返却された`status`を判定する。成功時は`status`と`timestamp`をログに記録する。待機が中断された場合もOFFを試行し、異常終了する。OFFの失敗statusや通信例外は既存loggerで通知し、得られる場合は`status`と`timestamp`を記録して異常終了する。
4. 初期化後は、正常終了・失敗・中断のいずれの経路でも`close()`を呼び出す。ON、待機、OFFがすべて成功した場合のみ終了コード0とし、それ以外は非0で終了する。

モック自動テストで、ON成功後の3秒待機とOFF、ONの例外時にOFFしないこと、待機中断時のOFF試行と異常終了、各失敗通知および接続解放を確認する。実機での手動確認は利用者が行い、実機操作を自動テストに含めない。既存の低レイヤ契約・コードは変更しない。YNXClientの入出力・設定・エラー契約は[Python API共通契約](./contracts/ynx-lib-api.md#今回のynxclient中レイヤ)に従う。

### YNXClient：ガード付き増分移動

`src/test_client/workflows/increment_move_workflow_check.py`を単独で直接起動し、現行ソースの`YNXClient`を公開コンストラクターと`configs/ynx.yaml`で初期化する。YNXClientの`servo_on()` / `servo_off()`および増分移動Start・Set・Stopを使う。

利用者は実行前にスクリプト内の`MOVE_TYPE`に`PULSE`、`ANGLE`、`BASE`、`ROBOT`から1つを必ず設定し、選択した種別に対応する`PULSE_POSITION`、`ANGLE_POSITION`、`BASE_POSITION`、`ROBOT_POSITION`のいずれか1つを設備に合わせて設定する。他の種別の移動量は不要。`MOVE_TYPE`の未設定・不正値または選択した移動量の未設定はログに通知し、クライアント作成前に非0で終了する。位置データとYAML設定の型・範囲・形状は[IncrementMove API契約](./contracts/ynx-increment-move-api.md#ynxclient増分移動set簡易api)に従い、APIによる検証に委ねる。

`main()`は、選択した位置種別に対応する`set_increment_move_*`を分岐して直接呼び出す。共通dispatch関数は設けない。

実行順は次のとおり。

1. `YNXClient`を初期化する。`servo_on()`で既存のREMOTE、アラーム、およびYAML設定のIO条件を確認し、条件不成立・取得失敗の事前確認で停止した場合はサーボ操作を行わない。ただし、`servo_on()`呼び出し中の`KeyboardInterrupt`は後述の中断時の扱いに従う。
2. サーボON成功後、YNXClientの`start_increment_move()`を呼び出す。グループ番号と通信timeoutは中レイヤがYAML設定を使用する。Start/Set/Stopは`status.code`が整数1の場合のみ成功とする。
3. Start成功応答から有効なtask_noを得た場合、選択したYNXClient Setメソッドで同一の移動量を10回送る。Set開始同士は単調時計で4ms以上空ける。送信間隔にリアルタイム保証はない。Start/Setの詳細設定と`operation_timeout`はYAMLおよび既存API契約に従う。
4. 有効なtask_noが確定した後は、全Set成功時もSetの例外・通信途絶・中断時もYNXClientの`stop_increment_move()`を1回試す。通信timeoutは中レイヤがYAML設定を使用する。その後、Stopの成否によらず`servo_off()`を1回試す。

Startの例外または通信途絶・中断により有効なtask_noを確定できない場合はStopを呼ばず、サーボOFFを試みて状態不明を通知する。サーボON要求の通信途絶時もサーボOFFを試み、状態不明を通知する。`servo_on()`呼び出し中に`KeyboardInterrupt`が発生した場合は、事前確認中かON要求中かを識別できないため、要求前を含めサーボOFFを試み、状態不明を通知する。StartとStopは呼ばず、非0で終了する。サーボON要求の不成功statusが例外として通知された場合はOFFを行わず、中断以外の事前確認で停止した場合もサーボ操作を行わない。Setの例外・中断時は残りのSetを中止する。APIが失敗statusを返した場合は共通規約どおり表示して続行し、例外の場合と区別する。各応答と失敗をログし、返却されたサーボOFFのstatusも表示する。必要なStop・OFF・接続終了を試みる。初期化後はすべての終了経路で`close()`を試みる。操作または接続終了に失敗した場合は非0、すべて成功した場合のみ0で終了する。利用者は実行前に設備と周囲の安全を確保する。

実機を使わないモックで、4種それぞれの選択時に対応するSetだけを同一値で10回呼ぶこと、選択外の移動量は不要なこと、種別の未設定・不正値と選択した移動量の未設定でクライアント作成前に非0終了すること、フェイク単調時計による開始間隔、返却失敗status後の続行、例外・通信途絶・中断時のStop/OFF、中断以外の事前確認失敗時にサーボ操作しないこと、接続解放および終了コードを検証する。`servo_on()`内の事前確認中とON要求中それぞれの`KeyboardInterrupt`について、OFFの試行、状態不明の通知、Start/Stopを呼ばないこと、接続解放および非0終了を検証する。実機確認は利用者が設備と周囲の安全を確保して手動で行う。

### YNXClient：ロボット位置変数の実機確認

このPythonクライアントAPI確認スクリプトは、現行ソースの`YNXClient`と既存の`configs/ynx.yaml`を使う。独立したバックエンド/APIサーバーおよびフロントエンドは設けず、AI開発には該当しない。

`src/test_client/services/p_variable_check.py`でP変数の全7公開APIを確認する。実行前に、利用者が読み取りとUSER書き込みに共用する`NO`、USERの`POSITION`、および次の4種類それぞれの変数番号と位置データを個別に設定する。数値・座標の例値や設備固有の範囲は仕様で定めない。

| 呼び出し順 | YNXClientメソッド | 位置データ |
|---|---|---|
| 1 | `write_p_value_pulse` | `list[int]`。各要素はboolを除くint32。要素数の追加制限は設けない。 |
| 2 | `write_p_value_base` | `[x, y, z, rx, ry, rz]`順の6要素の`list[float]`。 |
| 3 | `write_p_value_robot` | `[x, y, z, rx, ry, rz]`順の6要素の`list[float]`。 |
| 4 | `write_p_value_user` | `[x, y, z, rx, ry, rz]`順の6要素の`list[float]`。 |
| 5 | `write_p_value_tool` | `[x, y, z, rx, ry, rz]`順の6要素の`list[float]`。 |

すべての変数番号はboolを除くint32とする。直交位置の各要素はboolを除くintまたはfloatとし、追加の値域制限は設けない。ツール番号、姿勢設定、冗長軸関連設定、USERに必須のframe_aux_no等は`configs/ynx.yaml`の設定を使用し、メソッド呼び出し時に上書きしない。入力・設定の検証は[Variable API契約](./contracts/ynx-variable-api.md)および[Python API共通契約](./contracts/ynx-lib-api.md#ロボット位置変数の書き込み)に従いAPIへ委ねる。対象USER変数を含め設備上での有効性は利用者が確認する。

利用者は実機実行前に安全を確認し、承認後に手動で起動する。Get、Streamの後に5種類を書き込む。書き込み値を戻さず、サーボ操作やロボット移動を行わない。書き込み前に安全警告を表示する。

各応答の`status`と`timestamp`をloggerで表示し、失敗statusでも後続の書き込みに進む。例外・中断時は後続を中止し、理由と得られる`status`・`timestamp`を記録する。通信途絶・timeout・中断などで書き込み結果が不明な可能性を通知し、自動再試行はしない。YNXClient初期化後は`finally`で接続を終了する。全操作と接続終了が成功した場合のみ終了コード0とし、それ以外（接続終了失敗を含む）は非0とする。

実機を使わないモックテストで、7メソッドの呼び出し順・引数、失敗status後の続行、例外・中断時の後続停止、ログ対象、接続解放および終了コードを確認する。実機通信は自動テストに含めず、実機確認は利用者が安全確認後に行う。

### YNXClient：未確認中レイヤAPIの実機確認

この節は、`src/test_client/`の`YNXClient`中レイヤAPI確認の仕様である。フロントエンド: No。独立したバックエンド/APIサーバー: No。実行コード: Pythonスクリプト。AI開発: No。DB: No。サーボと増分移動のワークフロー、およびP変数の全APIはそれぞれ対応するスクリプトで確認する。低レイヤ個別確認の`src/test_service/`も対象外とする。

| リファクタリング後のファイル | `main()`から指定順に実行するAPI |
|---|---|
| `src/test_client/services/alarm_check.py` | `read_alarm_error`、`clear_alarm_error` |
| `src/test_client/services/io_check.py` | IOのGet、GetStream、Write |
| `src/test_client/services/variable_check.py` | B/I/D/R/Sの各Get、GetStream、Write |
| `src/test_client/services/p_variable_check.py` | PのGet、GetStream、PULSE/BASE/ROBOT/USER/TOOL書き込み |
| `src/test_client/services/monitor_check.py` | 下記のMonitor全7種類の単発、各直後のStream |
| `src/test_client/workflows/job_control_workflow_check.py` | 下記のジョブ一連処理（複数APIの例外） |

API名・シグネチャ・入出力・入力制約は[中レイヤAPIガイド](./mid-level-api.md)とリンク先の契約に従う。Alarmの`set_alarm`とPのBasePos/StationPosは中レイヤ未実装のため対象外とする。

各ファイルはリポジトリルートから現行ソースを使って単独起動し、既存の`configs/ynx.yaml`を使用する。新しいCLI引数や設定ファイルは追加しない。全スクリプトの`main()`で表のAPIを順番に直接呼ぶ。設備依存値は各ファイル内で利用者が設定し、危険な既定値を設けない。Monitorの設定はYAMLを使用し、単発には引数を渡さず、ストリームには`timeout=5`のみを渡す。実機確認用の`monitor.unit_type`は`NM`とする。入力と設定は共通規約どおりAPIの検証に委ねる。単発RPCの通信timeoutは`rpc_timeout_seconds`に従う。IO・変数のrateはAPI引数の指定を優先し、省略時はYAML設定を中レイヤAPIが使用する。ストリームには下記の5秒deadlineを明示する。入力形式・値域の詳細は、[中レイヤ契約](./contracts/ynx-lib-api.md#alarmio変数)、[ロボット位置変数の書き込み](./contracts/ynx-lib-api.md#ロボット位置変数の書き込み)、[IO契約](./contracts/ynx-io-api.md)、[Variable契約](./contracts/ynx-variable-api.md)、[Monitor中レイヤ契約](./contracts/ynx-lib-api.md#monitor位置トルクの取得監視)を参照する。

確認対象とログする固有データは次のとおり。

| API群・対象API | 入力 | 各応答で確認・表示する項目 |
|---|---|---|
| Alarm: `read_alarm_error`、`clear_alarm_error` | 取得後にクリア | Getは`status`、`timestamp`、`errors`、`alarms`。Clearは`status`、`timestamp` |
| IO: `read_io_value`、`read_io_value_stream`、`write_io_value` | 対象アドレス、Write時のアドレスと値。Streamではアドレスとrate | Get/Streamは`status`、`timestamp`、`values`。Writeは`status`、`timestamp`、`set_num` |
| B/I/D/R/S変数: `read_{b,i,d,r,s}_value`、`read_{b,i,d,r,s}_value_stream`、`write_{b,i,d,r,s}_value` | 種別ごとのGet/Stream/WriteをB、I、D、R、S順 | Get/Streamは`status`、`timestamp`、`value`。Writeは`status`、`timestamp` |
| P変数: `read_p_value`、`read_p_value_stream`、`write_p_value_{pulse,base,robot,user,tool}` | Get、Stream、5種類の書き込み | Get/Streamは`status`、`timestamp`、`position`、`info`。Writeは`status`、`timestamp` |
| Monitor: `read_pulse`, `read_axes_pos`, `read_cartesian_pos`, `read_feedback_pulse`, `read_feedback_axes_pos`, `read_feedback_cartesian_pos`, `read_feedback_torque`と各`_stream` | この順序で各単発の直後に対応Stream、計14呼び出し | 各応答の`status`、`timestamp`、固有属性。型・順序は[Monitor中レイヤ契約](./contracts/ynx-lib-api.md#monitor位置トルクの取得監視) |

ストリームは共通`run_stream`と同じく取得開始から5秒経過または5件受信のいずれか早い時点で終了し、`cancel()`する。5秒はストリーム全体のdeadlineとして指定し、通常の単発RPC用`rpc_timeout_seconds`とは別に扱う。各応答を受信ごとに表示する。deadline到達は通常の終了理由として記録し、意図したdeadlineの`DEADLINE_EXCEEDED`と、それ以外の通信失敗を区別する。5秒以内に正常終了した場合も、受信件数と終了理由を記録する。0件の場合は失敗として利用者に通知する。通信失敗は例外として通知し、成功扱いにしない。例外・中断を含め終了時にストリームをキャンセルし、接続を閉じる。

コントローラーstatusとtimestamp、およびAPI固有データをloggerで表示する。返却された失敗statusでも後続APIへ進み、自動再試行しない。ストリーム0件は失敗として停止する。WriteおよびAlarm消去も指定順で実行し、利用者は起動前に対象設備と安全を確認する。

#### ジョブ一連確認

ジョブ確認は明示的に複数APIを連携し、`servo_on()` → `start_job()` → `wait_job_end()` → `servo_off()`の順に実行する。利用者はファイル内で`JOB_NAME`を明示し、対象設備での有効性を事前確認する。入力と`configs/ynx.yaml`の`job`設定の検証・既定値解決はAPIに委ねる。実行時は`start_job(JOB_NAME)`および`wait_job_end()`と呼び出す。引数の省略または`None`はYAML値を使い、明示値はYAML値に優先する。通常時の`wait_job_end`は`timeout=None`（無期限）とする。

`servo_on()`が既存のREMOTE・アラーム/エラー・設定済みIO条件の確認を行うため、スクリプトで低レイヤの事前確認を重複実行しない。開始成功応答からwait RPC開始までの最低300ms待機も`YNXClient`に委譲し、スクリプトで重ねて待たない。`wait_job_end`のstatus code 1または9を受け取ったらstatusを表示し、code 9はジョブの正常終了を保証しないことを明示して利用者の確認を促す。code 9でも合意どおり3秒待機後に`servo_off()`を実行する。

サーボON、`start_job`または`wait_job_end`の例外・通信失敗・中断などでジョブ完了を確認できない場合は自動で`servo_off()`を実行しない。設備状態の確認を促す。返却された失敗statusは共通規約どおり表示して後続へ進み、安全停止の条件とは区別する。ジョブ完了応答後の3秒待機が中断された場合は`servo_off()`を試す。OFFの失敗statusまたは通信失敗を通知し、再試行しない。初期化後はどの終了経路でも`close()`を行う。実行前にジョブ・タスク・実行中ジョブおよび設備周囲の安全を確認する。`servo_on()`の確認を含む事前条件はインターロックではない。

#### 受け入れ条件

- 後続リファクタリング後のスクリプトで、例外・中断や安全停止条件がない場合、表に列挙した全APIを1起動で指定順に直接実行することをASTとモックで確認する。
- Monitor以外の設備依存入力はファイル内で指定できる。Monitorの取得設定は既存`configs/ynx.yaml`を使用する。新CLIを追加せず、APIが行う検証を重複しない。
- 単発・ストリーム応答の`status`、`timestamp`、固有データが表示され、返却失敗statusの後も続行する。通信失敗は例外として通知し停止する。
- ストリームについて、5件終了、5秒経過時の終了判定、0件失敗、キャンセル、通常終了、意図したdeadlineと通信失敗の区別、および例外・中断時の解放をモックで検証する。Monitorの14呼び出し順、単発の引数省略、ストリームの`timeout=5`のみの指定、失敗status後の続行、通信例外・中断・0件時の後続中止と接続終了を検証する。
- ジョブについて、サーボONの既存ガード委譲、API順序、YNXClient管理の300ms待機、無期限wait、status code 1/9の表示、code 9でも3秒後のOFF、完了未確認時のOFF抑止、完了後待機中断時のOFF、OFF失敗時の再試行抑止、接続終了をモックで検証する。
- ジョブ確認スクリプトについて、JOB_NAMEの明示、設定引数を省略した呼び出しとYNXClientによるYAML値および旧YAML既定値の解決をモックで検証する。
- 自動テストはすべてモックとし、実機接続・操作を行わない。実機での最終確認は利用者が安全確認後に手動で行う。

## 出力・エラー・ログ

この節と次節の低レイヤサービス固有規定は`src/test_service/`に適用する。`src/test_client/`は上記の共通規約とYNXClient個別節に従う。

- IO、ModeGet、RealtimeMonitor、Variable、SystemInfoの5スクリプトは、各API呼び出しの直後に応答を[共通応答仕様](./low-level-response-interface-spec.md)に示す順序で`status`、`timestamp`、各RPC固有フィールドに分割代入し、API名・応答型名と、各フィールドの公開型・名前・値を個別に直接`logger.info`で出力する。公開型は同仕様の型を示し、実行時の値の型だけで代用しない。ストリームではストリーム自体ではなく各受信応答を分割代入し、その都度同様に出力する。汎用`_display`は使わない。既存loggerが画面とログへ出力するため、`print`や標準出力への個別出力は不要。ServoPowerControlとJobControlの出力要件は各専用節に従う。
- AlarmControlは各APIの応答を画面とログに表示し、取得結果のエラー・アラーム一覧と各応答のstatus、timestampを公開属性に従って確認する。ログ以外へ結果を外部保存しない。
- 実機応答値はログに記録してよい。秘密値は出力・記録しない。
- 上記5スクリプトでは非成功statusも表示し、statusによるガードや実機結果の自動合否判定を行わず次に進む。ServoPowerControlとJobControlは専用節に記載したstatusと安全条件のガードを行う。
- 入力例外、通信例外、その他の失敗は明示し、追加APIを呼び出さず終了する。失敗を成功として扱わない。
- ストリームは指定件数に達した時点でcancelし次に進む。例外・中断時にもストリームとRCSClientを解放する。
- 利用者は実行前に設備・周辺の安全と装置・値を確認する。上記5スクリプトはSetを含む全操作を実行し、確認コード側に対話プロンプトや操作ガードを追加しない。サーボONおよびジョブ実行前のガードは専用節に従う。

## 検証・受け入れ条件

- IO、ModeGet、RealtimeMonitor、Variable、SystemInfoの5つのスクリプトが個別にデバッグ起動でき、各`main`で`RCSClient()`と対応サービス属性を取得し、対象の全実装済みAPIをSetを含めて記載順に直接呼び出す。API選択用定数や選択のためのif分岐を設けない。各サービスの呼び出し順をモックで検証する。
- IOは汎用IN/OUT信号に限り、IN/OUTの取得・ストリーム取得・OUT設定を確認できる。
- 装置固有値を設定する場所と項目の意味・型・単位・契約上の制約が明示される。
- 各APIの応答とストリームの各受信応答を共通応答仕様のフィールド順に分割代入し、API名・応答型名と全フィールドの公開型・名前・値が既存loggerから画面とログへ出力されることをモックで確認する。各APIの直後（ストリームでは各受信時）に、汎用`_display`を使わず、各フィールドを個別に直接`logger.info`で出力していることをコードで確認する。
- timeoutが5秒で渡され、ストリームがrate・件数に従い、所定数の応答表示後にcancelされ、次のAPIに進むことをモックで確認する。
- 非成功statusの表示後も後続APIに進み、入力例外・通信例外では後続APIを呼ばず終了すること、例外・中断時を含む接続・ストリーム解放をモックで確認する。実機APIは自動テストで呼び出さない。
- AlarmControlはRCSClientをモックし、3 RPCの直接呼び出し、timeout=5秒、設定値の伝達、取得・クリア・設定の順序を確認する。入力不備・gRPC失敗・成功以外のstatusで後続操作が実行されないこと、終了・エラー・中断時に接続を閉じること、結果とstatusの表示を確認する。
- 実機での最終確認と結果判定は利用者が手動で行う。
- ServoPowerControlは、専用節に記載した呼び出し順、3秒待機後のOFF、ON失敗時にOFFしないこと、待機中断時のOFF試行、OFF失敗時の非0終了、接続解放をモックで検証する。実機APIは自動テストで呼び出さない。
- YNXClientの実機サーボON/OFF確認は、専用節に記載したソース利用・設定、呼び出し順、3秒待機、ONの例外時のOFF抑止、待機中断時のOFF試行、失敗通知と接続解放をモックで検証し、実機での確認は利用者が手動で行う。
- YNXClientによる増分移動は、種別ごとに選択したSetだけを同一値10回送ること、必須入力の未設定・不正値によるクライアント作成前の終了、Start/Set/Stopとサーボ操作の順序、フェイク単調時計によるSet開始間隔、返却失敗status後の続行、例外・通信途絶・中断ごとのStop/OFF条件、ログ、接続解放および終了コードをモックで検証する。実機APIは自動テストで呼び出さず、実機確認は利用者が設備と周囲の安全を確保して手動で行う。
- YNXClientのロボット位置変数確認は、専用節に記載した設定、呼び出し順・引数、失敗status後の続行と例外時の後続停止、結果・失敗理由のログ、接続解放、終了コードをモックで検証する。実機APIは自動テストで呼び出さず、実機での確認は利用者が安全確認後に行う。
- JobControlは、専用節に記載した設定検証、呼び出し順、0.3秒以上の開始後待機、完了status、完了後3秒待機とOFF、未完了時にOFFしないこと、OFF失敗・中断時の動作、接続解放をモックで検証する。実機APIは自動テストで呼び出さない。
- IncrementMoveは専用節に記載した設定・ガード・送信間隔と全終了経路をモックで検証し、実機APIは自動テストで呼び出さない。
- MotionControl / TargetControlは専用節に記載した3点登録・確認と正常時および異常時の後始末をモックで検証し、実機APIは自動テストで呼び出さない。

## 関連文書

- [AlarmControl API契約](./contracts/ynx-alarm-api.md)
- [ynx_libパッケージ仕様](./ynx_lib-package-spec.md)
- [Python API共通契約](./contracts/ynx-lib-api.md)
- [実装済み低レベルサービス応答設計仕様](./low-level-response-interface-spec.md)
- [IO API契約](./contracts/ynx-io-api.md)
- [Mode API契約](./contracts/ynx-mode-api.md)
- [Monitor API契約](./contracts/ynx-monitor-api.md)
- [Variable API契約](./contracts/ynx-variable-api.md)
- [SystemInfo API契約](./contracts/ynx-system-api.md)
- [ServoPowerControl API契約](./contracts/ynx-servo-power-control-api.md)
- [JobControl API契約](./contracts/ynx-job-api.md)
- [IncrementMove API契約](./contracts/ynx-increment-move-api.md)
- [MotionControl API契約](./contracts/ynx-motion-control-api.md)
- [TargetControl API契約](./contracts/ynx-target-control-api.md)
