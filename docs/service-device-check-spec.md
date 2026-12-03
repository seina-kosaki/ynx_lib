# サービス実機確認スクリプト仕様

## 目的・適用範囲

利用者がVS CodeのPythonデバッグモードで実機確認スクリプトを1つずつ起動し、YNXコントローラーの既存サービスAPIを確認する。応答の合否は利用者が手動で判定する。

- フロントエンド: No。
- 独立したバックエンド/APIサーバー: No。
- 実行コード: 既存のPythonクライアントAPIを使う実機確認スクリプト。
- AI開発: No。
- 対象サービス: AlarmControl、IO、ModeGet、RealtimeMonitor、Variable、SystemInfo。
- 今回の変更対象: IO、ModeGet、RealtimeMonitor、Variable、SystemInfoの確認スクリプト。AlarmControlの既存挙動は変更しない。
- 今回の変更対象外: JobControl、MotionControl、ServoPowerControl、IncrementMove、TargetControl、未実装サービス、ワークフロー。将来の対象サービスの追加時も、この仕様書に反映する。
- 外部API・サービス実装・RCSClientの接続先は変更しない。

各サービスの入力、型、制約、戻り値は[AlarmControl契約](./contracts/ynx-alarm-api.md)、[IO契約](./contracts/ynx-io-api.md)、[Mode契約](./contracts/ynx-mode-api.md)、[Monitor契約](./contracts/ynx-monitor-api.md)、[Variable契約](./contracts/ynx-variable-api.md)、[SystemInfo契約](./contracts/ynx-system-api.md)に従う。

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

Python 3.10〜3.12、`grpcio`、`protobuf`を使用し、リポジトリルートを作業ディレクトリとして各ファイルをVS Codeで開き、Pythonデバッグモードで起動する。`RCSClient`の固定接続先と対応するサービス属性を使用する。既存のログ設定を使用し、標準エラー出力とカレントディレクトリの`logs/app.log`へ出力する。

変更対象の5ファイルは、各`main`内で`RCSClient()`を生成して対応するサービス属性を取得し、対象の全実装済みAPIを下記の記載順に直接呼び出す。選択用API定数や選択のためのif分岐、メニュー、確認プロンプト、操作ガードは設けない。通常実行ではSetを含めて連続実行し、利用者はデバッガーのブレークポイントで1操作ずつ確認する。既存の[AlarmControl実機確認スクリプト](../src/test_service/alarm_control_check.py)は、下記のAlarmControl固有の順序と挙動を維持する。

## 共通入力・設定

- 変更対象の5スクリプトでは、装置依存の引数を実行前にスクリプト内で利用者が設備に合わせて設定する。各設定には変数名、Python型、用途、単位、選択可能な値または該当契約の制約を日本語で説明する。
- 変更対象の5スクリプトでは、実機用の番号、アドレス、値、位置、座標、ツール等に固定の例値を要求しない。動作確認に必要な値が設定されているものとして、そのままサービスAPIへ渡す。確認スクリプト側で追加の入力ガード、確認プロンプト、値の補正を行わない。
- RPC timeoutは全呼び出しで5秒とする。
- IO、RealtimeMonitorとVariableのストリームでは、rateと取得件数をコード内で設定する。各受信応答を出力し、指定件数に達したらストリームをcancelして次のAPIに進む。
- 接続は`RCSClient`を使い、終了・例外・中断時にクライアントを閉じる。

## サービスごとの確認対象

変更対象の5サービスの表は上から下へ、同一行に複数APIがある場合は左から右へ呼び出し順を示す。各応答のフィールドと分割代入順は[共通応答仕様](./low-level-response-interface-spec.md#rpcごとの属性型分割代入順)に従う。

### AlarmControl

既存スクリプトは引数なしで直接起動し、`RCSClient.alarms`を使用する。リポジトリルートから `python src/test_service/alarm_control_check.py` でも起動できる。

| API | コード内で設定する入力 | 確認する応答 |
|---|---|---|
| `get_alarm_error` | timeout以外なし | `GetAlarmErrorResponse`のstatus、timestamp、errors、alarms |
| `clear_alarm_error` | timeout以外なし | `ClearAlarmErrorResponse`のstatus、timestamp |
| `set_alarm` | `alarm_code`、`alarm_message`、`sub_code` | `SetAlarmResponse`のstatus、timestamp |

確認入力やメニューを設けず、取得、クリア、設定の順に実行する。デバッグ時はブレークポイントで個々の操作を確認できる。`set_alarm`の設定値はサービス側で検証されるため、不正値はクリア後に検出される。入力不備、gRPC失敗、成功以外のstatusでは通知して終了し、残りの操作は実行しない。`STATUS_SUCCESS`（数値1）のみ後続操作に進む。この判定は操作の継続可否判断であり、実機結果の自動合否判定や自動復旧ではない。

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

## 出力・エラー・ログ

- 変更対象の5スクリプトは、各API呼び出しの直後に応答を[共通応答仕様](./low-level-response-interface-spec.md)に示す順序で`status`、`timestamp`、各RPC固有フィールドに分割代入し、API名・応答型名と、各フィールドの公開型・名前・値を個別に直接`logger.info`で出力する。公開型は同仕様の型を示し、実行時の値の型だけで代用しない。ストリームではストリーム自体ではなく各受信応答を分割代入し、その都度同様に出力する。汎用`_display`は使わない。既存loggerが画面とログへ出力するため、`print`や標準出力への個別出力は不要。
- AlarmControlは各APIの応答を画面とログに表示し、取得結果のエラー・アラーム一覧と各応答のstatus、timestampを公開属性に従って確認する。ログ以外へ結果を外部保存しない。
- 実機応答値はログに記録してよい。秘密値は出力・記録しない。
- 変更対象の5スクリプトでは非成功statusも表示し、statusによるガードや実機結果の自動合否判定を行わず次に進む。
- 入力例外、通信例外、その他の失敗は明示し、追加APIを呼び出さず終了する。失敗を成功として扱わない。
- ストリームは指定件数に達した時点でcancelし次に進む。例外・中断時にもストリームとRCSClientを解放する。
- 利用者は実行前に設備・周辺の安全と装置・値を確認する。変更対象の5スクリプトはSetを含む全操作を実行し、確認コード側に対話プロンプトや操作ガードを追加しない。

## 検証・受け入れ条件

- 5つのスクリプトが個別にデバッグ起動でき、各`main`で`RCSClient()`と対応サービス属性を取得し、対象の全実装済みAPIをSetを含めて記載順に直接呼び出す。API選択用定数や選択のためのif分岐を設けない。各サービスの呼び出し順をモックで検証する。
- IOは汎用IN/OUT信号に限り、IN/OUTの取得・ストリーム取得・OUT設定を確認できる。
- 装置固有値を設定する場所と項目の意味・型・単位・契約上の制約が明示される。
- 各APIの応答とストリームの各受信応答を共通応答仕様のフィールド順に分割代入し、API名・応答型名と全フィールドの公開型・名前・値が既存loggerから画面とログへ出力されることをモックで確認する。各APIの直後（ストリームでは各受信時）に、汎用`_display`を使わず、各フィールドを個別に直接`logger.info`で出力していることをコードで確認する。
- timeoutが5秒で渡され、ストリームがrate・件数に従い、所定数の応答表示後にcancelされ、次のAPIに進むことをモックで確認する。
- 非成功statusの表示後も後続APIに進み、入力例外・通信例外では後続APIを呼ばず終了すること、例外・中断時を含む接続・ストリーム解放をモックで確認する。実機APIは自動テストで呼び出さない。
- AlarmControlはRCSClientをモックし、3 RPCの直接呼び出し、timeout=5秒、設定値の伝達、取得・クリア・設定の順序を確認する。入力不備・gRPC失敗・成功以外のstatusで後続操作が実行されないこと、終了・エラー・中断時に接続を閉じること、結果とstatusの表示を確認する。
- 実機での最終確認と結果判定は利用者が手動で行う。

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
