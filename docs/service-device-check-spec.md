# サービス実機確認スクリプト仕様

## 目的・適用範囲

利用者がVS CodeのPythonデバッグモードで実機確認スクリプトを1つずつ起動し、YNXコントローラーの既存サービスAPIを確認する。応答の合否は利用者が手動で判定する。

- フロントエンド: No。
- 独立したバックエンド/APIサーバー: No。
- 実行コード: 既存のPythonクライアントAPIを使う実機確認スクリプト。
- AI開発: No。
- 対象サービス: AlarmControl、IO、ModeGet、RealtimeMonitor、Variable、SystemInfo、ServoPowerControl、JobControl、IncrementMove、MotionControl、TargetControl。
- 対象の確認スクリプト: IO、ModeGet、RealtimeMonitor、Variable、SystemInfo、ガード付きサーボON、YNXClientによるサーボON/OFF、YNXClientによるロボット位置変数書き込み、ガード付きジョブ実行、ガード付き増分移動、YNXClientによる増分移動、および3点のターゲット移動。AlarmControlの既存挙動は変更しない。
- 今回の変更対象外: 未実装サービス、その他のワークフロー。将来の対象サービスの追加時も、この仕様書に反映する。
- 外部API・サービス実装・RCSClientの接続先は変更しない。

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

YNXClientを使う確認スクリプトは`src/test_client/`に置き、リポジトリルートを作業ディレクトリとしてwheelを使わず現行ソースから単独で直接起動する。各スクリプトの入力と低レイヤAPI利用の有無は、以下の個別仕様に従う。

IO、ModeGet、RealtimeMonitor、Variable、SystemInfoの5ファイルは、各`main`内で`RCSClient()`を生成して対応するサービス属性を取得し、対象の全実装済みAPIを下記の記載順に直接呼び出す。選択用API定数や選択のためのif分岐、メニュー、確認プロンプト、操作ガードは設けない。通常実行ではSetを含めて連続実行し、利用者はデバッガーのブレークポイントで1操作ずつ確認する。ServoPowerControlとJobControlのガードおよび操作順は、それぞれの専用節に従う。既存の[AlarmControl実機確認スクリプト](../src/test_service/alarm_control_check.py)は、下記のAlarmControl固有の順序と挙動を維持する。

## 共通入力・設定

- IO、ModeGet、RealtimeMonitor、Variable、SystemInfoの5スクリプトでは、装置依存の引数を実行前にスクリプト内で利用者が設備に合わせて設定する。各設定には変数名、Python型、用途、単位、選択可能な値または該当契約の制約を日本語で説明する。
- 上記5スクリプトでは、実機用の番号、アドレス、値、位置、座標、ツール等に固定の例値を要求しない。動作確認に必要な値が設定されているものとして、そのままサービスAPIへ渡す。確認スクリプト側で追加の入力ガード、確認プロンプト、値の補正を行わない。サーボON用のIOアドレスとガードは「ServoPowerControl：ガード付きサーボON」に従う。
- JobControlは`JOB_NAME`、`TASK_NO`、`LINE_NO`を実行前にスクリプト内で設定する。ジョブ名は空でない文字列、番号は32ビット整数とし、コントローラーで有効な値を利用者が事前確認する。未設定値ではサーボON前に停止する。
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

`increment_move_check.py`は単独で直接起動する。利用者は実行前に`GROUP_NO`（0〜31の整数）、`TOOL_NO`（uint32）、`SEND_COUNT`（1以上の整数）と`POSITION_DATA`（BASE用`CartesianPos`）をスクリプト内に設定する。未設定を初期値とし、不備は接続前に理由をログして終了する。`pos`は有限floatの`[x, y, z, rx, ry, rz]`、XYZはmm（0.001 mm = 1 µm）、回転は度。`aux`は有限float、`pos_config`は既存型の各フィールドに従う。番号と位置設定の実機での有効性は利用者が確認する。Startの`control_group_bit`は`1 << GROUP_NO`とする。

JobControlと同じサーボON前ガード（ModeGetの成功と整数remote 1、アラーム取得成功と両リスト空、IO 80053取得成功と整数1の1件）を確認し、不成立・取得失敗時はONもStartも行わない。サーボON後にStartし、成功応答のtask_noで同じ移動量のSetを指定回数送る。Set開始同士は4ms以上空け、遅れを詰めない。前回のSet開始からの経過時間に応じて次の送信まで待つ。単調時計を使用するが、Windows/Pythonと通信にリアルタイム保証はない。利用者は実行前に周囲の安全と遅延・途絶時のコントローラー動作を確認する。事前ガードはインターロックではない。

ON、Start、Set、Stop、OFFのgRPC timeoutは5秒、Setの`operation_timeout`は1000（単位は推測しない）。成功はstatus codeが整数1。Start成功後は成功時もSetの失敗・中断時もStopを一度試し、その直後にOFFを一度試す。Startが失敗・途絶・中断した場合はSet/Stopを行わずOFFを試す。サーボONの通信失敗・中断時もOFFを試す。サーボONの不成功statusではJOBと同様にOFFせず終了する。Stop失敗・途絶・中断でもOFFを試し、OFFは再試行しない。異常は非0、すべて成功した場合のみ0。安全上の不確実性があれば状態不明を警告し設備の確認を促す。接続は例外・中断時も閉じる。

実機を動かさないモックテストで設定、ガード、順序、回数・移動量、フェイク単調時計による開始間隔、失敗・例外・中断時のStop/OFFと終了コード、接続解放を確認する。実機での最終確認は利用者が行う。APIの詳細は[IncrementMove契約](./contracts/ynx-increment-move-api.md)に従う。

### MotionControl / TargetControl：3点のターゲット移動

`motion_target_check.py`を単独で直接起動する。利用者は3点のBASE絶対位置を`CartesianPos`（各点の姿勢、aux、pos_configを含む）で設定し、共通の直線速度、グループ番号、ツール番号、および対象の`clear_target`用`control_group_bit`を個別に指定する。消去対象ビットは番号から推測せず、利用者が実機仕様を確認して設定する。3点・姿勢・auxは有限値、速度は正の有限float、番号と設定型はAPI契約に適合させる。未設定・不正な場合は接続前に終了する。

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

利用者は実行前に設備周辺の安全を確認する。この確認はインターロックではない。スクリプトは次の順で処理する。

1. 既存のlogger設定を使用して実行ログを出し、`YNXClient`を初期化する。
2. `servo_on()`を呼び出し、成功時は返却された`status`と`timestamp`をログに記録する。`servo_on()`が失敗した場合（事前条件のエラー・通信途絶を含む）は自動で`servo_off()`を呼ばず、既存loggerで失敗を通知し、得られる場合は`status`と`timestamp`も記録してサーボ状態の確認を促し、異常終了する。
3. ON成功後に3秒待機してから`servo_off()`を呼び出し、成功時は返却された`status`と`timestamp`をログに記録する。待機が中断された場合もOFFを試行し、異常終了する。OFFの失敗も既存loggerで通知し、得られる場合は`status`と`timestamp`を記録して異常終了する。
4. 初期化後は、正常終了・失敗・中断のいずれの経路でも`close()`を呼び出す。ON、待機、OFFがすべて成功した場合のみ終了コード0とし、それ以外は非0で終了する。

モック自動テストで、ON成功後の3秒待機とOFF、ON失敗時にOFFしないこと、待機中断時のOFF試行と異常終了、各失敗通知および接続解放を確認する。実機での手動確認は利用者が行い、実機操作を自動テストに含めない。既存の低レイヤ契約・コードは変更しない。YNXClientの入出力・設定・エラー契約は[Python API共通契約](./contracts/ynx-lib-api.md#今回のynxclient中レイヤ)に従う。

### YNXClient：ガード付き増分移動

`src/test_client/increment_move_check.py`を単独で直接起動し、現行ソースの`YNXClient`を`configs/ynx.yaml`で初期化する。YNXClientの`servo_on()` / `servo_off()`および増分移動Start・Set・Stopを使う。

利用者は実行前にスクリプト内で位置種別を`PULSE`、`ANGLE`、`BASE`、`ROBOT`から1つ選び、その種別に対応する移動量を設定する。初期状態では位置種別と移動量を未設定とする。位置データの型・範囲・形状は[IncrementMove API契約](./contracts/ynx-increment-move-api.md#ynxclient増分移動set簡易api)に従い、浮動小数点の移動量は有限値のみ受け付ける。`increment_move_set.group_no`はStartとSetで共用し、Startの対象bitを作れる整数0〜31であることを接続前に検証する。位置種別・移動量と、選択したSetに必要なYAML設定の不備は理由をログして接続前に終了する。`aux`等のYAML設定は既存API契約に従い、同契約にない追加の値域制限を設けない。

位置種別と使用メソッドの対応は`PULSE`→`set_increment_move_pulse`、`ANGLE`→`set_increment_move_angle`、`BASE`→`set_increment_move_base`、`ROBOT`→`set_increment_move_robot`とする。

実行順は次のとおり。

1. 設定を検証した後に`YNXClient`を初期化する。`servo_on()`で既存のREMOTE、アラーム、およびYAML設定のIO条件を確認し、条件不成立・取得失敗の事前確認で停止した場合はサーボ操作を行わない。
2. サーボON成功後、YNXClientの`start_increment_move`を呼び出す。Start/Set/Stopは`status.code`が整数1の場合のみ成功とする。
3. Start成功応答から有効なtask_noを得た場合、選択した1種類のYNXClient Setメソッドで同一の移動量を10回送る。Set開始同士は単調時計で4ms以上空ける。送信間隔にリアルタイム保証はない。Start/Setの詳細設定と`operation_timeout`はYAMLおよび既存API契約に従う。
4. 有効なtask_noが確定した後は、全Set成功時もSet失敗・通信途絶・中断時もYNXClientの`stop_increment_move`を1回試す。その後、Stopの成否によらず`servo_off()`を1回試す。

Start失敗または通信途絶・中断により有効なtask_noを確定できない場合はStopを呼ばず、サーボOFFを試みて状態不明を通知する。サーボON要求の通信途絶・中断時もサーボOFFを試み、状態不明を通知する。実際にサーボON要求を開始したかの識別は内部実装上の手段で行い、公開APIは変更しない。サーボON要求の不成功statusでは既存の[`src/test_service/increment_move_check.py`](../../src/test_service/increment_move_check.py)と同じくOFFを行わず、事前確認で停止した場合もサーボ操作を行わない。Set失敗時は残りのSetを中止する。各応答と失敗をログし、失敗後も必要なStop・OFF・接続終了を試みる。初期化後はすべての終了経路で`close()`を試みる。操作または接続終了に失敗した場合は非0、すべて成功した場合のみ0で終了する。利用者は実行前に設備と周囲の安全を確保する。

実機を使わないモックで、位置種別・移動量・YAMLグループ番号の接続前検証、選択したSetメソッドの呼び出しと同一値10回の順序、フェイク単調時計による開始間隔、成功・status失敗・通信途絶・中断時のStop/OFF、事前確認失敗時にサーボ操作しないこと、接続解放および終了コードを検証する。実機確認は利用者が設備と周囲の安全を確保して手動で行う。

### YNXClient：ロボット位置変数の実機確認

このPythonクライアントAPI確認スクリプトは、現行ソースの`YNXClient`と既存の`configs/ynx.yaml`を使う。独立したバックエンド/APIサーバーおよびフロントエンドは設けず、AI開発には該当しない。既存の公開API契約・実装は変更しない。

実行前に、利用者がスクリプト内で次の4種類それぞれの変数番号と位置データを個別に設定する。未設定値または既存契約に適合しない型・範囲の値があれば、その理由をログに出してYNXClient接続前に終了する。数値・座標の例値や設備固有の範囲は仕様で定めない。

| 呼び出し順 | YNXClientメソッド | 位置データ |
|---|---|---|
| 1 | `set_robot_pos_pulse` | `list[int]`。各要素はboolを除くint32。要素数の追加制限は設けない。 |
| 2 | `set_robot_pos_base` | `[x, y, z, rx, ry, rz]`順の6要素の`list[float]`。 |
| 3 | `set_robot_pos_robot` | `[x, y, z, rx, ry, rz]`順の6要素の`list[float]`。 |
| 4 | `set_robot_pos_tool` | `[x, y, z, rx, ry, rz]`順の6要素の`list[float]`。 |

4つの変数番号はboolを除くint32とする。直交位置の各要素はint/boolを除くfloatとし、追加の値域制限は設けない。ツール番号、姿勢設定、冗長軸関連設定等は`configs/ynx.yaml`の設定を使用し、メソッド呼び出し時に上書きしない。4メソッドで使用するYAML設定も含め、必要な設定の有無と型・範囲を接続前に検証する。検証は[Variable API契約](./contracts/ynx-variable-api.md)および[Python API共通契約](./contracts/ynx-lib-api.md#ロボット位置変数の書き込み)に従う。設備に未作成のUSER変数は対象外とする。

利用者は実機実行前に安全を確認し、承認後に手動で起動する。このスクリプトは位置変数を書き込むだけで、変数を読み戻さず、書き込み値を戻さず、サーボ操作やロボット移動を行わない。

各呼び出し成功時は返却された`status`と`timestamp`をloggerで表示する。例外・失敗時は理由をloggerで表示し、得られる`status`・`timestamp`も記録する。最初の失敗で後続の書き込みを中止する。通信途絶・timeout時は書き込み結果が不明な可能性を通知し、自動再試行はしない。YNXClient初期化後は`finally`等で接続を終了する。4呼び出しと接続終了がすべて成功した場合のみ終了コード0とし、それ以外（接続終了失敗を含む）は非0とする。

実機を使わないモックテストで、4種類の値および使用するYAML設定の事前検証と接続前停止、呼び出し順・引数、失敗・中断時の後続停止、ログ対象、接続解放および終了コードを確認する。実機通信は自動テストに含めず、実機確認は利用者が安全確認後に行う。

## 出力・エラー・ログ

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
- YNXClientの実機サーボON/OFF確認は、専用節に記載したソース利用・設定、呼び出し順、3秒待機、ON失敗時のOFF抑止、待機中断時のOFF試行、失敗通知と接続解放をモックで検証し、実機での確認は利用者が手動で行う。
- YNXClientによる増分移動は、位置種別・移動量・YAMLグループ番号の接続前検証、選択したメソッドで同一値を10回送ること、Start/Set/Stopとサーボ操作の順序、フェイク単調時計によるSet開始間隔、失敗・通信途絶・中断ごとのStop/OFF条件、ログ、接続解放および終了コードをモックで検証する。実機APIは自動テストで呼び出さず、実機確認は利用者が設備と周囲の安全を確保して手動で行う。
- YNXClientのロボット位置変数確認は、専用節に記載した4種類の事前設定と接続前検証、呼び出し順・引数、失敗時の後続停止、結果・失敗理由のログ、接続解放、終了コードをモックで検証する。実機APIは自動テストで呼び出さず、実機での確認は利用者が安全確認後に行う。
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
