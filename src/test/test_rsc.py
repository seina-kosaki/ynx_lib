"""

作成者　小崎

作成日　2025/08/28

rcs_clientのtestコード

"""

import os
import sys
import time

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from client.rcs_client import (
    AlarmControlAPI,
    AxesPos,
    BlendingControl,
    CartesianPos,
    IncrementMoveAPI,
    IOServiceAPI,
    JobControlAPI,
    Mode,
    ModeGetAPI,
    MonitorAPI,
    MotionControlAPI,
    PosType,
    PulsePos,
    RCSClient,
    ServoPowerControlAPI,
    SpeedAttr,
    TargetControlAPI,
    TorqueUnitType,
    VariableAPI,
)
from client.io_service import IOWrite


def test_alarm_api():
    rcs_client = RCSClient()
    alarm_client = AlarmControlAPI(rcs_client.channel)

    print("\n get_alarm_error")
    alarm_response = alarm_client.get_alarm_error()
    status = alarm_response.status.name
    errors = alarm_response.errors
    alarms = alarm_response.alarms
    print(f"status : {status}")
    print(f"errors : {errors}")
    print(f"alarms : {alarms}")

    print("\n clear_alarm_error")
    status = alarm_client.clear_alarm_error().status.name
    print(f"status : {status}")

def test_io_api():
    rcs_client = RCSClient()
    io_client = IOServiceAPI(rcs_client.channel)

    print("\n get_io_status")
    response = io_client.get_io_status([10, 11, 12])
    print(f"status : {response.status.name}")
    print(f"values : {response.values}")

    print("\n set_io_status")
    response = io_client.set_io_status([IOWrite(address=10010, value=0)])
    print(f"status : {response.status.name}")

def test_mode_api():
    rcs_client = RCSClient()
    mode_client = ModeGetAPI(rcs_client.channel)

    print("\n get_mode")
    response = mode_client.get_mode()
    status, remote, mode = response.status.name, response.remote, response.mode
    print(f"status : {status}")
    print(f"remote : {remote}")
    print(f"mode : {mode}")

def test_servo_power_api():
    rcs_client = RCSClient()
    alarm_client = AlarmControlAPI(rcs_client.channel)
    mode_client = ModeGetAPI(rcs_client.channel)
    servo_power_client = ServoPowerControlAPI(rcs_client.channel)

    alarm_response = alarm_client.get_alarm_error()
    errors = alarm_response.errors
    alarms = alarm_response.alarms
    if not errors and not alarms:

        remote = mode_client.get_mode().remote
        if remote == 1:

            print("\n power_on_servos")
            status = servo_power_client.power_on_servos()
            print(f"status : {status}")

            if status == "STATUS_SUCCESS":
                time.sleep(3)
                servo_power_client.power_off_servos()
            else:
                raise RuntimeError(f"power_on_servos_status : {status}")
        else:
            raise RuntimeError("リモートモードに設定してください")

    else:
        raise RuntimeError("アラームもしくはエラーが発生しています")

def test_monitor_api():
    rcs_client = RCSClient()
    monitor_client = MonitorAPI(rcs_client.channel)

    status, pose, tool_no = monitor_client.get_cartesian_pos(0,2,PosType.BASE)
    print(f"status : {status}")
    print(f"pose : {pose}")
    print(f"tool_no : {tool_no}")
    print([pose.x, pose.y])

    # status, pose, tool_no = monitor_client.get_feedback_cartesian_pos(0,2,PosType.BASE)
    # print(f"status : {status}")
    # print(f"pose : {pose}")
    # print(f"tool_no : {tool_no}")

    # status, pulse_pos = monitor_client.get_pulse(0)
    # print(f"status : {status}")
    # print(f"pulse_pos : {pulse_pos}")

    # status, pulse_pos = monitor_client.get_feedback_pulse(0)
    # print(f"status : {status}")
    # print(f"pulse_pos : {pulse_pos}")

    # status, axes_pos = monitor_client.get_axes_pos(0)
    # print(f"status : {status}")
    # print(f"axes_pos : {axes_pos}")

    # status, axes_pos = monitor_client.get_feedback_axes_pos(0)
    # print(f"status : {status}")
    # print(f"axes_pos : {axes_pos}")

    # status, trq = monitor_client.get_feedback_torque(0,TorqueUnitType.PERCENTAGE)
    # print(f"status : {status}")
    # print(f"trq : {trq}")

def test_variable_api():
    rcs_client = RCSClient()
    variable_client = VariableAPI(rcs_client.channel)

    status = variable_client.set_byte(0,10)
    print(f"status : {status}")

    status, value = variable_client.get_byte(0)
    print(f"status : {status}")
    print(f"value : {value}")

    status = variable_client.set_integer(0,10)
    print(f"status : {status}")

    status, value = variable_client.get_integer(0)
    print(f"status : {status}")
    print(f"value : {value}")

    # data = CartesianPos(mode="base", x=0.1, y=10, z=20, rx=10, ry=30, rz=20)
    # data=PulsePos(mode="pulse", S=10, L=10, U=10, R=20, B=20, T=30)
    data=CartesianPos(mode="tool", x=0.1, y=10, z=20, rx=10, ry=30, rz=20)

    status = variable_client.set_robot_pos(90,data,2)
    print(f"status : {status}")

    status, pose, frame_aux_no, tool_no = variable_client.get_robot_pos(90)
    print(f"status : {status}")
    print(f"pose : {pose}")

def test_increment_move_api() -> None:
    """inc_moveのテストコード

    Raises:
        RuntimeError: _description_
        RuntimeError: _description_
        RuntimeError: _description_
    """
    rcs_client = RCSClient()
    alarm_client = rcs_client.alarm
    mode_client = rcs_client.mode
    servo_power_client = rcs_client.servo
    increment_client = rcs_client.increment

    alarm_response = alarm_client.get_alarm_error()
    errors = alarm_response.errors
    alarms = alarm_response.alarms
    if not errors and not alarms:

        remote = mode_client.get_mode().remote
        if remote == 1:

            status = servo_power_client.power_on_servos()


            if status == "STATUS_SUCCESS":
                status, task_no = increment_client.start_increment_move()
                N = 300
                cycle_time = 0.004  # 4ms
                total_elapsed = 0.0  # 処理時間の累積

                for i in range(N):
                    start = time.perf_counter()
                    # 座標更新処理
                    data=CartesianPos(mode="base", x=0, y=0, z=-0.2, rx=0, ry=0, rz=0)

                    increment_client.set_increment_move(data=data,group_no=0,task_no=task_no,tool_no=2,timeout=1000)

                    end = time.perf_counter()
                    elapsed = end - start
                    total_elapsed += elapsed

                    # 周期維持のための待機
                    sleep_time = cycle_time - elapsed
                    if sleep_time > 0:
                        time.sleep(sleep_time)

                increment_client.stop_increment_move(task_no=task_no)
                avg_time_ms = (total_elapsed / N) * 1000  # 平均時間（ms）
                print(f"\n平均処理時間: {avg_time_ms:.3f} ms")

                time.sleep(2)
                servo_power_client.power_off_servos()
            else:
                raise RuntimeError(f"power_on_servos_status : {status}")
        else:
            raise RuntimeError("リモートモードに設定してください")

    else:
        raise RuntimeError("アラームもしくはエラーが発生しています")


def test_motion_api():
    rcs_client = RCSClient()
    alarm_client = AlarmControlAPI(rcs_client.channel)
    mode_client = ModeGetAPI(rcs_client.channel)
    servo_power_client = ServoPowerControlAPI(rcs_client.channel)
    motion_control_client = MotionControlAPI(rcs_client.channel)
    target_control_client = TargetControlAPI(rcs_client.channel)

    alarm_response = alarm_client.get_alarm_error()
    errors = alarm_response.errors
    alarms = alarm_response.alarms
    if not errors and not alarms:

        remote = mode_client.get_mode().remote
        if remote == 1:

            print("\n power_on_servos")
            status = servo_power_client.power_on_servos()
            print(f"status : {status}")

            if status == "STATUS_SUCCESS":

                data_0 = CartesianPos(mode="base", x=345, y=-18, z=-27, rx=180, ry=0, rz=0)
                status, result = target_control_client.send_linear_motion_target(
                    group_no=0,
                    data=data_0,
                    task_no=0,
                    tool_no=2,
                )
                print(f"status : {status}")
                print(f"result : {result}")



            else:
                raise RuntimeError(f"power_on_servos_status : {status}")
        else:
            raise RuntimeError("リモートモードに設定してください")

    else:
        raise RuntimeError("アラームもしくはエラーが発生しています")


def _test_motion_api():
    rcs_client = RCSClient()
    alarm_client = AlarmControlAPI(rcs_client.channel)
    mode_client = ModeGetAPI(rcs_client.channel)
    servo_power_client = ServoPowerControlAPI(rcs_client.channel)
    motion_control_client = MotionControlAPI(rcs_client.channel)
    target_control_client = TargetControlAPI(rcs_client.channel)


    data_0 = CartesianPos(mode="base", x=345, y=-18, z=-27, rx=180, ry=0, rz=0)
    status, result = target_control_client.send_linear_motion_target(
        group_no=0,
        data=data_0,
        speed=SpeedAttr(v=10),
        task_no=0,
        tool_no=2,
    )
    print(f"status : {status}")
    print(f"result : {result}")

    # status, received_target_status = target_control_client.receive_target(
    #     group_no=0,
    #     target_id=1,
    #     timeout=1000,
    # )
    # print(f"status : {status}")
    # print(f"received_target_status : {received_target_status}")

    status = target_control_client.clear_target()
    print(f"status : {status}")


if __name__=="__main__":
    test_monitor_api()
