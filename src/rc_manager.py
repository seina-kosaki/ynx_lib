"""
File: rc_manager.py
Author: Seina Kosaki
Adress: Seina.Kosaki@yaskawa.co.jp
Date: 2025-09-09
Version: 1.0.0
Description:
    ACUのRCSでサポートされているAPIを使用するためのマネージャークラス

    RCVariableManager:
        P変数、B変数、I変数、汎用入出力のwrite/readを行う

    IncrementManager:
        IncrementMoveを実行するためのクラス
        ここで力覚センサと組み合わせた力制御による移動量の送信を行う

    JobManegar:
        JOBを実行するためのクラス
        サーボおよびモードの管理、JOBの実行および完了待ちを行う
"""


import cProfile
import logging
import os
import pstats
import sys
import time
import traceback
from typing import Any, Dict, Iterator, List, Optional, Tuple, Union

import yaml

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__))))
from client.rcs_client import BlendingControl, CartesianPos, PosType, RCSClient, SpeedAttr
from client.io_service import IOWrite
from logger_setup import get_logger, log_exception
from rc_variable import RegisteredValue, RobotVariables

CONFIG_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config")


logger = get_logger(__name__)


def load_config(path: str) -> Any:
    """YAMLファイルから設定を読み込む。

    Args:
        path (str): YAMLファイルのパス。

    Returns:
        Dict[str, Any]: パースされた設定データ。
    """
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


class RCManager:
    """
    ACUのRCSでサポートされているAPIを使用するためのマネージャークラス
    """
    def __init__(self, config_path: str, variables: RobotVariables):
        """
            RCManagerの初期化
        Args:
            config_path (str): ロボットコントローラの設定ファイル
        """
        config = load_config(os.path.join(config_path))
        tool_no = config["tool"]["number"]

        self.rcs = RCSClient()
        self.var_mgr = RCVariableManager(self.rcs, tool_no, variables)
        self.job_mgr = JobManegar(self.rcs)
        self.inc_mgr = IncrementManager(self.rcs, tool_no)
        self.motion_mgr = MotionControlManager(self.rcs, tool_no, variables)


class RobotVariableSync:
    """
    ローカル変数とRobot Control Service(RCS)との同期を行うクラス。

    Attributes:
        client (VariableAPI): RCSとの通信を行うAPIクライアント。
        variables (RobotVariables): ローカルで管理されるロボット変数群。
    """

    def __init__(self, rcs: RCSClient, robot_variables: RobotVariables, tool_no: int) -> None:
        """
        RobotVariableSync を初期化する。

        Args:
            rcs (VariableAPI): RCSの変数APIクライアント
            robot_variables (RobotVariables): ローカル変数管理クラス。
        """
        self.var_client = rcs.variable
        self.io_client = rcs.io
        self.variables = robot_variables

        self._store = {}
        self._writable_flags = {}
        self.tool_no = tool_no

        # ローカルで設定したP変数とRC内のP変数が一致しているかを確認
        self.verify_readonly_p_variables()

    def send(self, name: str) -> None:
        """
        指定した変数の値をRCSに送信する。

        Args:
            name (str): 変数名(例: "B1", "I10", "P5")

        Raises:
            KeyError: 未登録の変数名。
            PermissionError: 書き込み禁止の変数。
            TypeError: 未対応の型。
        """
        if not self.variables.is_registered(name):
            raise KeyError(f"{name} は登録されていません")

        if not self.variables.is_writable(name):
            raise PermissionError(f"{name} は書き換え禁止です")

        value = self.variables.get_value(name)
        var_type = self.variables.get_type(name)
        index = self.variables.get_index(name)

        if var_type == "B":
            self.var_client.set_byte(index, value)
        elif var_type == "I":
            self.var_client.set_integer(index, value)
        elif var_type == "P":
            status = self.var_client.set_robot_pos(index, value, tool_no=self.tool_no)
            if status != 'STATUS_SUCCESS':
                raise TypeError(f"{name} が登録できません")
        elif var_type == "OUT":
            if not value:
                value = 0
            else:
                value = 1
            # print(f"index : {index}, value : {value}")
            status = self.io_client.set_io_status([IOWrite(index, value)]).status.name
            # print(f'set_io_status : {status}')
        else:
            raise TypeError(f"{name} の型 {var_type} は送信に対応していません")

    def send_all(self) -> None:
        """
        書き込み可能なすべての変数をRCSに送信する。
        """
        for name, value in self.variables.get_all():
            if not self.variables.is_writable(name):
                continue

            var_type: str = self.variables.get_type(name)
            index: int = self.variables.get_index(name)

            if var_type == "B":
                self.var_client.set_byte(index, value)
            elif var_type == "I":
                self.var_client.set_integer(index, value)
            elif var_type == "P":
                self.var_client.set_robot_pos(index, value)
            # 他の型があればここに追加

    def receive_all(self) -> None:
        """
        RCSからすべての変数の値を取得し、ローカルに反映する。
        """
        # print("登録済み変数一覧:")

        for name, _ in self.variables.get_all():

            var_type = self.variables.get_type(name)
            index = self.variables.get_index(name)

            if var_type == "B":
                status, val = self.var_client.get_byte(index)
                self.variables.register(name, val, writable=self.variables.is_writable(getattr(self.variables, name)))
                # print(f"{name} : {val}")

            elif var_type == "I":
                status, val = self.var_client.get_integer(index)
                self.variables.register(name, val, writable=self.variables.is_writable(getattr(self.variables, name)))
                # print(f"{name} : {val}")

            elif var_type == "P":
                status, val, frame_aux_no, tool_no = self.var_client.get_robot_pos(index)
                try:
                    pos = [val.x, val.y, val.z, val.rx, val.ry, val.rz]
                    mode = getattr(self.variables, name).mode
                    self.variables.register(name, pos, mode=mode, writable=self.variables.is_writable(getattr(self.variables, name)))
                    # print(f"{name} : {pos} [mode={mode}]")
                except Exception as e:
                    log_exception(logger, e)
                    # print(f"{name} : 例外が発生しました")

    def receive(self, name: str) -> RegisteredValue:
        """指定した変数名の値をRCSから取得し、ローカルに反映する。


        Args:
            name (str): 変数名(例: "B1", "I10", "P5")

        Raises:
            KeyError: 未登録の変数名。
            ValueError: 未対応の型。

        Returns:
            RegisteredValue: 対応する値。
        """
        if not self.variables.is_registered(name):
            raise KeyError(f"{name} は登録されていません")

        var_type: str = self.variables.get_type(name)
        index: int = self.variables.get_index(name)

        if var_type == "B":
            _, val = self.var_client.get_byte(index)
            self.variables.write_value(name, val)
            value = self.variables.get_value(name)

            return value

        elif var_type == "I":
            _, val = self.var_client.get_integer(index)
            self.variables.write_value(name, val)
            value = self.variables.get_value(name)

            return value

        elif var_type == "P":
            status, val, frame_aux_no, tool_no = self.var_client.get_robot_pos(index)
            pos = [val.x, val.y, val.z, val.rx, val.ry, val.rz]
            # self.variables.write_value(name, pos)
            # value = self.variables.get_value(name)

            return pos

        elif var_type == "IN":
            response = self.io_client.get_io_status([index])
            value = response.values[0]

            return value

        else:
            raise ValueError(f"{name} の型 {var_type} は未対応です")

    def verify_readonly_p_variables(self) -> List[str]:
        """
        writable=False の P変数について、RCS側とローカルの値が一致しているかを検証する。

        Returns:
            list[str]: 一致しなかった変数名のリスト(空ならすべて一致)
        """
        mismatches = []

        for name, local_value in self.variables.get_all():
            if self.variables.get_type(name) != "P":
                continue
            if self.variables.is_writable(name):  # writable=True は対象外
                continue

            index = self.variables.get_index(name)
            status, remote_value, frame_aux_no, tool_no = self.var_client.get_robot_pos(index)

            # ローカル値を展開
            local_pos = [
                local_value.x, local_value.y, local_value.z,
                local_value.rx, local_value.ry, local_value.rz
            ]
            remote_pos = [
                remote_value.x, remote_value.y, remote_value.z,
                remote_value.rx, remote_value.ry, remote_value.rz
            ]

            # 誤差許容なしで完全一致を確認(必要なら誤差許容を追加)
            if local_pos != remote_pos:
                mismatches.append(name)
            # else:
                logger.warning('%s', name)
                logger.warning('local_pos: %s', local_pos)
                logger.warning('remote_pos: %s', remote_pos)

        if mismatches != []:
            logger.warning('%sがロボットコントローラと一致していません', mismatches)
            logger.warning('rc_constansts.py内の変数を確認してください')
            # print('local_pos : ', local_pos)
            # print('remote_pos : ', remote_pos)

            sys.exit(1)
        else:
            logger.info('rc_constanstsとロボットコントローラ内の変数は一致')

        return mismatches


class RCVariableManager:
    """
    ロボットの変数管理とRCS同期を統括するコントローラクラス。
    """

    def __init__(self, rcs: RCSClient, tool_no: int, variables: RobotVariables):
        """
            初期化処理
        Args:
            rcs (RCSClient): RCSと通信するためのクライアント
        """
        self.variables = variables
        self.sync = RobotVariableSync(rcs, self.variables, tool_no)
        self.monitor_client = rcs.monitor
        self.tool_no = tool_no

    def write_value(self, name: str, value: Union[float, list]) -> None:
        """
        rc_constansts.pyで設定した変数に対して更新を行い、
        変数の種類に応じてYNXに送信する

        Args:
            name (str): 変数名
            value (Union[float, list]): 変数に登録する値
        """
        self.variables.write_value(name, value)
        self.sync.send(name)

    def read_value(self, name: str) -> RegisteredValue:
        """
        YNX内の変数を読み込む

        Args:
            name (str): 変数名

        Returns:
            value(RegisteredValue):変数の値
        """
        value = self.sync.receive(name)

        return value

    def read_position(self) -> List[float]:
        """ロボットの現在位置を取得する
        Returns:
            List[float]: 現在位置
        """
        status, pose, _ = self.monitor_client.get_cartesian_pos(group_no=0, tool_no=self.tool_no, pos_type=PosType.BASE)

        pose_list = []
        if status != 'STATUS_SUCCESS':
            raise TypeError(f"read_position : {status}")

        pose_list = [pose.x, pose.y, pose.z, pose.rx, pose.ry, pose.rz]

        return pose_list


class IncrementManager:
    """
    RCS上でIncrementMoveを実行するクラス
    """

    def __init__(self, rcs: RCSClient, tool_no: int) -> None:
        """初期化処理

        Args:
            rcs (RCSClient): RCSのクライアント。
            tool_no(int):ツール番号
        """
        self.increment_movee_client = rcs.increment
        self.tool_no = tool_no

    def start_increment_move(self) -> int:
        """
        incrementmoveの初期化

        Raises:
            TypeError: statusが成功しなかった場合の例外処理

        Returns:
            task_no(int): タスク番号
        """
        status, task_no = self.increment_movee_client.start_increment_move()
        if status != 'STATUS_SUCCESS':
            raise TypeError(f"start_increment_move : {status}")
        # print("start_increment_move")
        return task_no

    def stop_increment_move(self, task_no: int) -> None:
        """
        incrementmoveの終了指令

        Args:
            task_no (int): タスク番号

        Raises:
            TypeError: statusが成功しなかった場合の例外処理
        """
        status = self.increment_movee_client.stop_increment_move(task_no=task_no)
        if status != 'STATUS_SUCCESS':
            raise TypeError(f"stop_increment_move : {status}")
        # print("stop_increment_move")

    def set_increment_move(self, mode: str, data: List[float], task_no: int) -> None:
        """
        incrementmoveの移動量を設定

        Args:
            mode (str): 移動させる際の座標系
            data (List[float]): 移動量
            task_no (int): タスク番号
        """
        if mode == "base":
            send_data = CartesianPos(
                mode="base",
                x=data[0], y=data[1], z=data[2],
                rx=data[3], ry=data[4], rz=data[5])

        self.increment_movee_client.set_increment_move(data=send_data, group_no=0, task_no=task_no, tool_no=self.tool_no, timeout=1000)


class MotionControlManager:
    """
    RCS上でMotionControlを実行するクラス
    """

    def __init__(self, rcs: RCSClient, tool_no: int, variables: RobotVariables) -> None:
        """初期化処理

        Args:
            rcs (RCSClient): RCSのクライアント。
        """
        self.motion_control_client = rcs.motion
        self.target_control_client = rcs.target
        self.variables = variables
        self.tool_no = tool_no

    def start_motion(self) -> None:
        """
        動作を開始

        Raises:
            TypeError: statusが成功しなかった場合の例外処理


        """
        status = self.motion_control_client.start_motion()
        if status != 'STATUS_SUCCESS':
            raise TypeError(f"start_motion : {status}")
        logger.info('start_motion : %s', status)

    def stop_motion(self) -> None:
        """
        動作を停止（中断）

        Raises:
            TypeError: statusが成功しなかった場合の例外処理


        """
        status = self.motion_control_client.stop_motion()
        if status != 'STATUS_SUCCESS':
            raise TypeError(f"stop_motion : {status}")
        logger.info('stop_motion : %s', status)

    def clear_target(self) -> None:
        """キューのtargetsが消去

        Raises:
            TypeError: statusが成功しなかった場合の例外処理
        """
        status = self.target_control_client.clear_target()
        if status != 'STATUS_SUCCESS':
            raise TypeError(f"start_motion : {status}")
        logger.info('clear_target: %s', status)

    def receive_target(self, target_id: int) -> None:
        """のステータスが取得

        Raises:
            TypeError: statusが成功しなかった場合の例外処理
        """
        status, received_target_status = self.target_control_client.receive_target(
            group_no=0,
            target_id=target_id,
            timeout=-1
            )
        # if status != 'STATUS_SUCCESS':
        #     raise TypeError(f"receive_target : {status}")
        logger.info('receive_target %s', status)
        logger.info('received_target_status %s', received_target_status)

    def move_j(self, pose: CartesianPos, speed: float, acc: float = 100, dec: float = 100, blending_control: Optional[bool] = False, blending_value: Optional[int] = None) -> int:
        """MOVJ指令

        Args:
            pose (CartesianPos): P変数
            speed (float): 動作速度[%]
            acc (float, optional): 加速度[%] Defaults to 100.
            dec (float, optional): 減速度[%]. Defaults to 100.
            blending_control (Optional[bool], optional): PL指定の有無. Defaults to False.
            blending_value (Optional[int], optional): PL使用時の番号. Defaults to None.

        Raises:
            KeyError: _description_
            TypeError: _description_
            TypeError: _description_
            TypeError: _description_

        Returns:
            target_id: 監視するターゲットID
        """
        # --- ① pose が文字列なら RobotVariables から取得 ---
        if isinstance(pose, str):
            if not self.variables.is_registered(pose):
                raise KeyError(f"{pose} は RobotVariables に登録されていません")

            value = self.variables.get_value(pose)
            if not isinstance(value, CartesianPos):
                raise TypeError(f"{pose} は CartesianPos 型ではありません（P型変数ではない可能性）")

            pose = value  # CartesianPos に置き換え

        # --- ② CartesianPos であることを保証 ---
        if not isinstance(pose, CartesianPos):
            raise TypeError("pose は CartesianPos または P型変数名(str)である必要があります")

        if blending_control:
            blending_control = BlendingControl(2)

            status, result = self.target_control_client.send_joint_motion_target(
                group_no=0,
                data=pose,
                speed=SpeedAttr(vj=speed),
                tool_no=self.tool_no,
                acc=acc,
                dec=dec,
                blending_control=blending_control,
                blending_value=blending_value
            )

        else:

            status, result = self.target_control_client.send_joint_motion_target(
                group_no=0,
                data=pose,
                speed=SpeedAttr(vj=speed),
                tool_no=self.tool_no,
                acc=acc,
                dec=dec,
            )

        if status != 'SEND_TARGET_RESPONSE_STATUS_SUCCESS':
            raise TypeError(f"move_j : {status}")

        target_id = result.target_id

        return target_id

    def move_l(self, pose: CartesianPos, speed: float, acc: float = 100, dec: float = 100, blending_control: Optional[bool] = False, blending_value: Optional[int] = None) -> int:
        """MOVL指令

        Args:
            pose (CartesianPos): P変数
            speed (float): 動作速度[mm/sec]
            acc (float, optional): 加速度[%] Defaults to 100.
            dec (float, optional): 減速度[%]. Defaults to 100.
            blending_control (Optional[bool], optional): PL指定の有無. Defaults to False.
            blending_value (Optional[int], optional): PL使用時の番号. Defaults to None.

        Raises:
            KeyError: _description_
            TypeError: _description_
            TypeError: _description_
            TypeError: _description_

        Returns:
            target_id: 監視するターゲットID
        """
        # --- ① pose が文字列なら RobotVariables から取得 ---
        if isinstance(pose, str):
            if not self.variables.is_registered(pose):
                raise KeyError(f"{pose} は RobotVariables に登録されていません")

            value = self.variables.get_value(pose)
            if not isinstance(value, CartesianPos):
                raise TypeError(f"{pose} は CartesianPos 型ではありません（P型変数ではない可能性）")

            pose = value  # CartesianPos に置き換え

        # --- ② CartesianPos であることを保証 ---
        if not isinstance(pose, CartesianPos):
            raise TypeError("pose は CartesianPos または P型変数名(str)である必要があります")

        if blending_control:
            blending_control = BlendingControl(2)

            status, result = self.target_control_client.send_linear_motion_target(
                group_no=0,
                data=pose,
                speed=SpeedAttr(v=speed),
                tool_no=self.tool_no,
                acc=acc,
                dec=dec,
                blending_control=blending_control,
                blending_value=blending_value
            )

        else:

            status, result = self.target_control_client.send_linear_motion_target(
                group_no=0,
                data=pose,
                speed=SpeedAttr(v=speed),
                tool_no=self.tool_no,
                acc=acc,
                dec=dec,
            )

        if status != 'SEND_TARGET_RESPONSE_STATUS_SUCCESS':
            raise TypeError(f"move_j : {status}")

        target_id = result.target_id

        return target_id


class JobManegar:
    """
    JOBの実行およびJOB実行にあたりモード、サーボを管理するマネージャークラス
    """
    def __init__(self, rcs: RCSClient):
        """
        初期化処理
        必要なAPIのクライアントの設定

        Args:
            rcs (RCSClient): RCSのAPIクライアント

        Raises:
            RuntimeError: YNX上でエラーが発生していないかの確認
        """
        self.job_client = rcs.job
        self.alarm_client = rcs.alarm
        self.mode_client = rcs.mode
        self.servo_power_client = rcs.servo

        timeout_sec = 120
        self.start_time = time.perf_counter()

        error, code, message = self.check_error()

        if error:
            raise RuntimeError(f"アラームの消去に失敗しました: code={code}, message={message}")

    def check_error(self) -> Tuple[bool, str, str]:
        """エラーおよびアラームの状態を確認し、故障種別に応じた処理を行います。

        重故障（コード 0000〜1999）の場合は例外を送出します。
        軽故障（コード 4000〜6999）の場合はアラームのクリアを試行し、
        クリア後もアラームが消えない場合は (True, code, message) を返します。
        正常時やクリアに成功した場合は (False, "", "") を返します。

        Returns:
            Tuple[bool, str, str]:
                (成功フラグ, 該当コード, メッセージ) の形式。
                - 正常/クリア成功時: (False, "", "")
                - アラームが消えなかった場合: (True, code, message)

        Raises:
            RuntimeError: 初期化失敗時、または重故障（0000〜0999）が検出された場合。
        """
        alarm_response = self.alarm_client.get_alarm_error()
        errors = alarm_response.errors
        alarms = alarm_response.alarms

        # エラーがある場合は例外を投げて終了
        if errors:
            raise RuntimeError(f"初期化失敗: エラー検出 {errors}")

        # アラームがない場合は True と空文字を返す
        if not alarms:
            return False, "", ""

        for alarm in alarms:
            code_str = str(alarm.code)
            message = alarm.message

            logger.error("code=%s", code_str)
            logger.error("message=%s", message)

            # コードを数値に変換して範囲判定を行う
            try:
                code_int: int = int(code_str)
            except ValueError:
                code_int = -1

            # 0000 ~ 1999 は重故障
            if 0 <= code_int <= 1999:
                raise RuntimeError(f"重故障検出: code={code_str}, message={message}")

            # 4000 ~ 6999 は軽故障
            elif 4000 <= code_int <= 6999:
                self.alarm_client.clear_alarm_error()
                time.sleep(1)  # 少し待って再取得

                # アラームが消えたか再確認するため最新の状態を取得
                updated_alarms = self.alarm_client.get_alarm_error().alarms

                # 該当コードのアラームがまだ残っているか判定
                still_exists: bool = any(
                    str(item.code) == code_str for item in updated_alarms
                )
                if still_exists:
                    return True, code_str, message

        # すべての軽故障のクリアが正常に確認できた場合
        return False, "", ""

    def servo_on(self) -> None:
        """
        YNXにサーボON指令を送信
        ただし、リモートモードであり、非常停止状態でないこと
        """
        timeout_sec = 120
        start_time = time.perf_counter()

        while True:
            remote = self.mode_client.get_mode().remote
            if remote == 1:
                status = self.servo_power_client.power_on_servos()

                if status != 'STATUS_SUCCESS':
                    logger.info('power_on_servos : %s', status)
                    time.sleep(1)

                else:
                    break

            else:
                logger.info('リモートモードに変更してください')
                time.sleep(1)

            if time.perf_counter() - start_time > timeout_sec:
                logger.warning('サーボオン タイムアウト')
                sys.exit(1)  # 強制終了

    def servo_off(self) -> None:
        """
        YNXにサーボOOFF指令を送信
        """
        status = self.servo_power_client.power_off_servos()
        if status != 'STATUS_SUCCESS':
            logger.info('servo_off: %s', status)

    def start_job(self, job_name: str) -> None:
        """
        YNXにJOBの実行指令
        """
        self.wait_job_end()

        logger.info('start_job: %s', job_name)
        status = self.job_client.start_job(job_name).status.name
        if status != 'STATUS_SUCCESS':
            logger.info('start_job: %s : %s : ', status, job_name)
        self.start_time = time.perf_counter()
        # print(f"start_job : {status}")

    def wait_job_end(self, task_no: int = 0) -> None:
        """
        JOBの完了待ち

        Args:
            task_no (int, optional): タスク番号
        """
        # print("ジョブ完了待機")
        # end_time = time.perf_counter()
        # wait_time = end_time - self.start_time
        # if wait_time < 0.3:
        #    time.sleep(0.3 - wait_time)

        while True:
            wait_time = time.perf_counter() - self.start_time
            if wait_time > 0.3:
                break
            time.sleep(0.05)

        status = self.job_client.wait_for_job_end(task_no).status.name
        # print(status)

        if status == 'STATUS_SERVO_OFF_STATUS':
            logger.warning('サーボオフ')
            # sys.exit(1)
        elif status == 'STATUS_TIMEOUT':
            logger.warning("ジョブ監視 タイムアウト")
            # sys.exit(1)
        elif status in {'STATUS_SUCCESS', 'STATUS_JOB_NOT_BUSY'}:
            # print("\nジョブ完了")
            pass
        else:
            logger.info(f"wait_job_end : {status}")
            # sys.exit(1)


if __name__ == '__main__':
    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "standard_arch", "hardware"))
    from robot_controller.ynx.rc_variable import RegisteredValue, RobotVariables
    variables = RobotVariables()

    from pathlib import Path

    SYSTEM_ROOT = Path(r"C:\work\agkaia_soft")
    SRC_ROOT = SYSTEM_ROOT / "src"
    CONFIG_ROOT = SRC_ROOT / "config"

    rc_mgr = RCManager(os.path.join(CONFIG_ROOT, "hardware/robot.yaml"), variables)
