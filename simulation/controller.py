import asyncio
import json
import math
import websockets
import omni.usd

from enum import Enum
from pxr import UsdPhysics

HOST = "127.0.0.1"
PORT = 8765

ROBOT_PATH = "/World/g1"

# 상체 관절 탐색 키워드
JOINT_KEYWORDS = (
    "shoulder",
    "elbow",
    "torso",
    "waist",
)

# 기본 대기 자세 (단위: degree)
HOME_POSE = {
    "left_shoulder_pitch_joint": 0.0,
    "left_shoulder_roll_joint": 0.0,
    "left_shoulder_yaw_joint": 0.0,
    "left_elbow_pitch_joint": 0.0,
    "left_elbow_roll_joint": 0.0,

    "right_shoulder_pitch_joint": 0.0,
    "right_shoulder_roll_joint": 0.0,
    "right_shoulder_yaw_joint": 0.0,
    "right_elbow_pitch_joint": 0.0,
    "right_elbow_roll_joint": 0.0,

    "torso_joint": 0.0,
}

# 손 흔들기 준비 자세
# 기존에 테스트한 어깨 각도 유지
WAVE_READY = {
    "right_shoulder_pitch_joint": -70.6,
    "right_shoulder_roll_joint": -61.4,
    "right_shoulder_yaw_joint": -63.3,
    "right_elbow_pitch_joint": 10.0,
    "right_elbow_roll_joint": 0.0,
}

# 손 흔들기 자세 A
WAVE_LEFT = {
    **WAVE_READY,
    "right_elbow_pitch_joint": 0.0,
}

# 손 흔들기 자세 B
WAVE_RIGHT = {
    **WAVE_READY,
    "right_elbow_pitch_joint": 20.0,
}

# 양팔 들기 자세 (초기 튜닝 값)
# 실제 시뮬레이션에서 자세와 충돌 여부를 확인한 후 조정
RAISE_ARMS_POSE = {
    "left_shoulder_pitch_joint": -70.0,
    "left_shoulder_roll_joint": 15.0,
    "left_shoulder_yaw_joint": 0.0,
    "left_elbow_pitch_joint": 15.0,
    "left_elbow_roll_joint": 0.0,

    "right_shoulder_pitch_joint": -70.0,
    "right_shoulder_roll_joint": -15.0,
    "right_shoulder_yaw_joint": 0.0,
    "right_elbow_pitch_joint": 15.0,
    "right_elbow_roll_joint": 0.0,
}

# 허리 좌우 회전 자세 (초기 튜닝 값)
# 큰 회전은 링크 간 충돌 위험이 있으므로 작은 범위부터 검증
TORSO_LEFT = {
    "torso_joint": 15.0,
}

TORSO_RIGHT = {
    "torso_joint": -15.0,
}

# 초당 목표 각도 갱신 횟수
MOTION_FPS = 30

# 초당 실제 관절 상태 전송 횟수
FEEDBACK_FPS = 10

# 웹 미리보기용 Isaac Sim 뷰포트 전송 설정
VIEWPORT_FPS = 2
VIEWPORT_MAX_SIZE = (640, 360)
VIEWPORT_JPEG_QUALITY = 60

# 웹에서 선택 가능한 모션 속도
MOTION_SPEED_OPTIONS = (
    0.5,
    1.0,
    1.5,
    2.0,
)


# 로봇 제어 상태
class ControllerState(str, Enum):
    IDLE = "IDLE"
    MOTION_RUNNING = "MOTION_RUNNING"
    RETURNING_HOME = "RETURNING_HOME"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


ACTIVE_STATES = (
    ControllerState.MOTION_RUNNING,
    ControllerState.RETURNING_HOME,
)

COMMANDS_BY_STATE = {
    ControllerState.IDLE: {
        "set_joint", "reset", "wave",
        "raise_arms", "torso_rotation",
    },
    ControllerState.MOTION_RUNNING: {"stop_motion"},
    ControllerState.RETURNING_HOME: {"stop_motion"},
    ControllerState.STOPPED: {
        "set_joint", "reset", "wave",
        "raise_arms", "torso_rotation",
    },
    ControllerState.ERROR: {"reset"},
}

KNOWN_COMMANDS = {
    command
    for commands in COMMANDS_BY_STATE.values()
    for command in commands
}

# 관절 정보 저장
joints = {}

# 현재 실행 중인 모션 작업
motion_task = None

# 현재 로봇 제어 상태
controller_state = ControllerState.IDLE

# 실제 관절 상태를 읽는 Articulation 객체
robot_articulation = None

# 웹 제어 관절 이름과 Articulation DOF 인덱스 매핑
joint_dof_indices = {}


# 클라이언트가 전달한 모션 속도 확인
def get_motion_speed(data):
    speed = float(data.get("speed", 1.0))

    if (
        not math.isfinite(speed)
        or speed not in MOTION_SPEED_OPTIONS
    ):
        raise ValueError("Invalid motion speed")

    return speed


# 기존 모션 시간을 선택한 속도에 맞게 변환
def scaled_duration(duration, speed):
    return duration / speed


# 자동 모션 실행 상태 확인
def is_motion_running():
    return controller_state in ACTIVE_STATES


# ========================================
# 상체 관절 자동 탐색
# ========================================
def read_drive_number(attribute):
    value = attribute.Get()

    if value is None:
        return None

    value = float(value)

    return value if math.isfinite(value) else None


def discover_joints():
    stage = omni.usd.get_context().get_stage()

    joints.clear()

    for prim in stage.Traverse():
        path = str(prim.GetPath())

        # G1 내부 객체만 탐색
        if not path.startswith(ROBOT_PATH + "/"):
            continue

        # 회전 관절만 선택
        if not prim.IsA(UsdPhysics.RevoluteJoint):
            continue

        name = prim.GetName()

        # 상체 관절만 선택
        if not any(
            keyword in name
            for keyword in JOINT_KEYWORDS
        ):
            continue

        joint = UsdPhysics.RevoluteJoint(prim)

        drive = UsdPhysics.DriveAPI.Get(
            prim, "angular"
        )

        if not drive:
            continue

        # 관절 가동 범위 가져오기
        lower = joint.GetLowerLimitAttr().Get()
        upper = joint.GetUpperLimitAttr().Get()

        if lower is None or not math.isfinite(lower):
            lower = -90.0

        if upper is None or not math.isfinite(upper):
            upper = 90.0

        if lower >= upper:
            continue

        # 현재 관절 목표 각도 확인
        target = drive.GetTargetPositionAttr().Get()

        if target is None or not math.isfinite(target):
            target = 0.0

        target = max(lower, min(upper, target))

        # 현재 USD Angular Drive 설정을 읽기만 한다.
        # 제어 성능 비교 전에는 기존 게인을 변경하지 않는다.
        stiffness = read_drive_number(
            drive.GetStiffnessAttr()
        )
        damping = read_drive_number(
            drive.GetDampingAttr()
        )
        max_force_value = drive.GetMaxForceAttr().Get()
        max_force_unlimited = (
            max_force_value is not None
            and math.isinf(float(max_force_value))
        )
        max_force = read_drive_number(
            drive.GetMaxForceAttr()
        )
        drive_type_value = drive.GetTypeAttr().Get()
        drive_type = (
            str(drive_type_value)
            if drive_type_value is not None
            else "unknown"
        )

        # 관절 정보 및 기준 자세 저장
        joints[name] = {
            "name": name,
            "path": path,
            "min": lower,
            "max": upper,
            "default": max(
                lower,
                min(
                    upper,
                    HOME_POSE.get(name, target)
                )
            ),
            "target": target,
            "actual": None,
            "error": None,
            "velocity": None,
            "drive": {
                "type": drive_type,
                "stiffness": stiffness,
                "damping": damping,
                "maxForce": max_force,
                "maxForceUnlimited": max_force_unlimited,
            },
        }

        print(
            f"Found: {name} "
            f"({lower:.1f} ~ {upper:.1f})"
        )

    print(f"Total upper body joints: {len(joints)}")


# ========================================
# 실제 관절 상태 피드백 초기화
# ========================================
def initialize_joint_feedback():
    global robot_articulation, joint_dof_indices

    robot_articulation = None
    joint_dof_indices = {}

    try:
        # Isaac Sim 4.5의 현재 Articulation API
        from isaacsim.core.prims import SingleArticulation

        articulation = SingleArticulation(
            prim_path=ROBOT_PATH,
            name="g1_feedback"
        )
        articulation.initialize()

        dof_indices = {
            name: index
            for index, name in enumerate(
                articulation.dof_names
            )
        }

        joint_dof_indices = {
            name: dof_indices[name]
            for name in joints
            if name in dof_indices
        }

        missing = sorted(
            set(joints) - set(joint_dof_indices)
        )

        if missing:
            print(
                "Joint feedback mapping missing: "
                + ", ".join(missing)
            )

        if not joint_dof_indices:
            raise RuntimeError(
                "No controlled joints matched articulation DOFs"
            )

        robot_articulation = articulation

        print(
            "Joint feedback ready: "
            f"{len(joint_dof_indices)} joints"
        )

    except Exception as e:
        print(f"Joint feedback unavailable: {e}")


# Articulation에서 실제 각도(rad)와 각속도(rad/s)를 읽어
# 웹 표시 단위인 degree와 degree/s로 변환
def read_joint_feedback():
    if robot_articulation is None:
        return []

    positions = robot_articulation.get_joint_positions()
    velocities = robot_articulation.get_joint_velocities()

    if positions is None or velocities is None:
        raise RuntimeError("Joint feedback is not ready")

    feedback = []

    for name, index in joint_dof_indices.items():
        actual = math.degrees(float(positions[index]))
        velocity = math.degrees(float(velocities[index]))
        target = joints[name]["target"]
        error = target - actual

        if not all(math.isfinite(value) for value in (
            actual,
            velocity,
            error,
        )):
            continue

        joints[name]["actual"] = actual
        joints[name]["error"] = error
        joints[name]["velocity"] = velocity

        feedback.append({
            "name": name,
            "target": target,
            "actual": actual,
            "error": error,
            "velocity": velocity,
        })

    return feedback


# ========================================
# 개별 관절 제어
# ========================================
def set_joint(name, angle):
    if name not in joints:
        raise ValueError(f"Unknown joint: {name}")

    if not math.isfinite(angle):
        raise ValueError("Invalid angle")

    info = joints[name]

    # 관절 가동 범위 제한 (Clamping)
    angle = max(
        info["min"],
        min(info["max"], angle)
    )

    stage = omni.usd.get_context().get_stage()

    prim = stage.GetPrimAtPath(info["path"])

    drive = UsdPhysics.DriveAPI.Get(
        prim, "angular"
    )

    if not drive:
        raise ValueError("Joint drive not found")

    # 관절의 목표 각도 설정
    if not drive.GetTargetPositionAttr().Set(angle):
        raise RuntimeError("Failed to set joint target")

    info["target"] = angle

    return angle


# 전체 관절을 Home Pose로 복귀
def reset_joints():
    for name, info in joints.items():
        set_joint(name, info["default"])


# 여러 관절의 목표 각도를 함께 설정
def apply_pose(pose):
    for name, angle in pose.items():
        set_joint(name, angle)


# ========================================
# WebSocket 데이터 전송
# ========================================
async def send_joint_list(websocket):
    if not websocket.closed:
        await websocket.send(json.dumps({
            "type": "joint_list",
            "joints": list(joints.values())
        }))


async def send_motion_status(
    websocket, running, message
):
    if not websocket.closed:
        await websocket.send(json.dumps({
            "type": "motion_status",
            "running": running,
            "state": controller_state.value,
            "message": message
        }))


async def send_joint_feedback(websocket):
    feedback = read_joint_feedback()

    if feedback and not websocket.closed:
        await websocket.send(json.dumps({
            "type": "joint_feedback",
            "joints": feedback
        }))


# 연결된 웹 클라이언트에 실제 관절 상태를 주기적으로 전송
async def stream_joint_feedback(websocket):
    error_reported = False

    while not websocket.closed:
        try:
            await send_joint_feedback(websocket)
            error_reported = False

        except asyncio.CancelledError:
            raise

        except Exception as e:
            if not error_reported:
                print(f"Joint feedback error: {e}")
                error_reported = True

        await asyncio.sleep(1.0 / FEEDBACK_FPS)


# 현재 Isaac Sim 뷰포트를 작은 JPEG 이미지로 변환한다.
async def capture_viewport_frame():
    import base64
    import ctypes
    import io

    from PIL import Image
    from omni.kit.viewport.utility import (
        capture_viewport_to_buffer,
        get_active_viewport,
    )

    encoded_frame = None
    frame_size = None

    def on_capture(
        buffer,
        buffer_size,
        width,
        height,
        byte_format,
    ):
        nonlocal encoded_frame, frame_size

        ctypes.pythonapi.PyCapsule_GetPointer.restype = (
            ctypes.POINTER(ctypes.c_byte * buffer_size)
        )
        ctypes.pythonapi.PyCapsule_GetPointer.argtypes = [
            ctypes.py_object,
            ctypes.c_char_p,
        ]

        pointer = ctypes.pythonapi.PyCapsule_GetPointer(
            buffer,
            None,
        )
        image = Image.frombytes(
            "RGBA",
            (width, height),
            bytes(pointer.contents),
        )
        image.thumbnail(
            VIEWPORT_MAX_SIZE,
            Image.Resampling.LANCZOS,
        )
        image = image.convert("RGB")

        output = io.BytesIO()
        image.save(
            output,
            format="JPEG",
            quality=VIEWPORT_JPEG_QUALITY,
            optimize=True,
        )

        encoded_frame = base64.b64encode(
            output.getvalue()
        ).decode("ascii")
        frame_size = image.size

    viewport = get_active_viewport()

    if viewport is None:
        raise RuntimeError("Active viewport not found")

    capture = capture_viewport_to_buffer(
        viewport,
        on_capture,
    )
    await capture.wait_for_result()

    if encoded_frame is None or frame_size is None:
        raise RuntimeError("Viewport capture returned no image")

    return encoded_frame, frame_size


# 연결된 로컬 웹 클라이언트에 저속 미리보기 프레임 전송
async def stream_viewport(websocket):
    error_reported = False

    while not websocket.closed:
        try:
            frame, (width, height) = (
                await capture_viewport_frame()
            )

            if not websocket.closed:
                await websocket.send(json.dumps({
                    "type": "viewport_frame",
                    "image": (
                        "data:image/jpeg;base64," + frame
                    ),
                    "width": width,
                    "height": height,
                }))

            error_reported = False

        except asyncio.CancelledError:
            raise

        except Exception as e:
            if not error_reported:
                print(f"Viewport stream unavailable: {e}")
                error_reported = True

        await asyncio.sleep(1.0 / VIEWPORT_FPS)


# 상태를 전환하고 React에 현재 상태 전달
async def transition_state(
    websocket, new_state, message
):
    global controller_state

    controller_state = new_state

    await send_motion_status(
        websocket,
        is_motion_running(),
        message
    )


# 실행 중인 자동 모션 중단
async def stop_motion(websocket):
    global motion_task

    if (
        motion_task is None
        or motion_task.done()
        or not is_motion_running()
    ):
        raise ValueError("No motion is running")

    task = motion_task
    task.cancel()

    await asyncio.gather(
        task,
        return_exceptions=True
    )

    if motion_task is task:
        motion_task = None

    # 취소 시점의 마지막 목표 각도를 그대로 유지
    await transition_state(
        websocket,
        ControllerState.STOPPED,
        "Motion stopped - current target held"
    )


# ========================================
# 모션 보간 (Motion Interpolation)
# ========================================

# 시작과 종료 부분을 부드럽게 만드는 보간 함수
def smoothstep(t):
    return t * t * (3.0 - 2.0 * t)


# 현재 목표 자세에서 새로운 목표 자세까지
# 일정 시간 동안 부드럽게 이동
async def interpolate_pose(
    target_pose,
    duration,
    websocket
):
    # 모션 시작 시점의 목표 각도 저장
    start_pose = {
        name: joints[name]["target"]
        for name in target_pose
    }

    # 보간 단계 수 계산
    steps = max(
        1,
        int(duration * MOTION_FPS)
    )

    # 각 단계 사이의 대기 시간
    interval = duration / steps

    for step in range(1, steps + 1):

        # 전체 진행률 (0~1)
        t = step / steps

        # Smoothstep 적용
        alpha = smoothstep(t)

        # 각 관절의 중간 목표 각도 계산
        for name, end_angle in target_pose.items():

            start_angle = start_pose[name]

            angle = (
                start_angle
                + (end_angle - start_angle) * alpha
            )

            set_joint(name, angle)

        # 웹페이지의 목표 각도 갱신
        await send_joint_list(websocket)

        # 이벤트 루프를 차단하지 않고 대기
        await asyncio.sleep(interval)


# ========================================
# Home Pose 복귀 모션
# ========================================
async def play_home_pose(websocket, speed):
    result = "Home Pose finished"
    cancelled = False
    failed = False

    try:
        # 모든 상체 관절을 기준 자세로 부드럽게 복귀
        home = {
            name: info["default"]
            for name, info in joints.items()
        }

        await interpolate_pose(
            home,
            scaled_duration(1.5, speed),
            websocket
        )

    except asyncio.CancelledError:
        # Stop 명령 또는 연결 종료 시 Home Pose 복귀 중단
        cancelled = True
        raise

    except Exception as e:
        failed = True
        result = f"Motion error: {e}"
        print(result)

    finally:
        # 모션 종료 상태 및 최종 목표 각도 전달
        if not websocket.closed:
            await send_joint_list(websocket)

            if failed:
                await transition_state(
                    websocket,
                    ControllerState.ERROR,
                    result
                )
            elif not cancelled:
                await transition_state(
                    websocket,
                    ControllerState.IDLE,
                    result
                )


# ========================================
# 양팔 들기 모션
# ========================================
async def play_raise_arms(websocket, speed):
    result = "Raise Arms motion finished"
    cancelled = False
    failed = False

    try:
        home = {
            name: info["default"]
            for name, info in joints.items()
        }

        # STEP 1. 기준 자세로 부드럽게 이동
        await interpolate_pose(
            home,
            scaled_duration(1.5, speed),
            websocket
        )

        # STEP 2. 양팔을 대칭 방향으로 들어 올리기
        await interpolate_pose(
            RAISE_ARMS_POSE,
            scaled_duration(2.0, speed),
            websocket
        )

        # STEP 3. 들어 올린 자세 유지
        await asyncio.sleep(
            scaled_duration(1.0, speed)
        )

        # STEP 4. 기준 자세로 부드럽게 복귀
        await transition_state(
            websocket,
            ControllerState.RETURNING_HOME,
            f"Raise Arms returning home ({speed:.1f}x)"
        )

        await interpolate_pose(
            home,
            scaled_duration(2.0, speed),
            websocket
        )

    except asyncio.CancelledError:
        # Stop 명령 또는 연결 종료 시 양팔 들기 모션 중단
        cancelled = True
        raise

    except Exception as e:
        failed = True
        result = f"Motion error: {e}"
        print(result)

    finally:
        # 모션 종료 상태 및 최종 목표 각도 전달
        if not websocket.closed:
            await send_joint_list(websocket)

            if failed:
                await transition_state(
                    websocket,
                    ControllerState.ERROR,
                    result
                )
            elif not cancelled:
                await transition_state(
                    websocket,
                    ControllerState.IDLE,
                    result
                )


# ========================================
# 허리 좌우 회전 모션
# ========================================
async def play_torso_rotation(websocket, speed):
    result = "Torso Rotation motion finished"
    cancelled = False
    failed = False

    try:
        home = {
            name: info["default"]
            for name, info in joints.items()
        }

        # STEP 1. 기준 자세로 부드럽게 이동
        await interpolate_pose(
            home,
            scaled_duration(1.5, speed),
            websocket
        )

        # STEP 2. 허리를 한쪽으로 천천히 회전
        await interpolate_pose(
            TORSO_LEFT,
            scaled_duration(1.2, speed),
            websocket
        )

        await asyncio.sleep(
            scaled_duration(0.3, speed)
        )

        # STEP 3. 반대쪽으로 천천히 회전
        await interpolate_pose(
            TORSO_RIGHT,
            scaled_duration(2.0, speed),
            websocket
        )

        await asyncio.sleep(
            scaled_duration(0.3, speed)
        )

        # STEP 4. 기준 자세로 부드럽게 복귀
        await transition_state(
            websocket,
            ControllerState.RETURNING_HOME,
            f"Torso Rotation returning home ({speed:.1f}x)"
        )

        await interpolate_pose(
            home,
            scaled_duration(1.2, speed),
            websocket
        )

    except asyncio.CancelledError:
        # Stop 명령 또는 연결 종료 시 허리 회전 모션 중단
        cancelled = True
        raise

    except Exception as e:
        failed = True
        result = f"Motion error: {e}"
        print(result)

    finally:
        # 모션 종료 상태 및 최종 목표 각도 전달
        if not websocket.closed:
            await send_joint_list(websocket)

            if failed:
                await transition_state(
                    websocket,
                    ControllerState.ERROR,
                    result
                )
            elif not cancelled:
                await transition_state(
                    websocket,
                    ControllerState.IDLE,
                    result
                )


# ========================================
# 손 흔들기 모션
# ========================================
async def play_wave(websocket, speed):
    result = "Wave motion finished"
    cancelled = False
    failed = False

    try:
        # 전체 관절의 기준 자세 가져오기
        home = {
            name: info["default"]
            for name, info in joints.items()
        }

        # STEP 1. 기본 자세로 부드럽게 이동
        await interpolate_pose(
            home,
            scaled_duration(1.5, speed),
            websocket
        )

        # STEP 2. 오른팔을 천천히 들어 올리기
        await interpolate_pose(
            WAVE_READY,
            scaled_duration(2.0, speed),
            websocket
        )

        await asyncio.sleep(
            scaled_duration(0.3, speed)
        )

        # STEP 3. 손 흔들기 3회
        for _ in range(3):

            await interpolate_pose(
                WAVE_LEFT,
                scaled_duration(0.6, speed),
                websocket
            )

            await interpolate_pose(
                WAVE_RIGHT,
                scaled_duration(0.6, speed),
                websocket
            )

        # STEP 4. 기본 자세로 부드럽게 복귀
        await transition_state(
            websocket,
            ControllerState.RETURNING_HOME,
            f"Wave returning home ({speed:.1f}x)"
        )

        await interpolate_pose(
            home,
            scaled_duration(2.0, speed),
            websocket
        )

    except asyncio.CancelledError:
        # Stop 명령 또는 연결 종료 시 자동 모션 중단
        cancelled = True
        raise

    except Exception as e:
        failed = True
        result = f"Motion error: {e}"
        print(result)

    finally:
        # 모션 종료 상태 및 목표 각도 전달
        if not websocket.closed:
            await send_joint_list(websocket)

            if failed:
                await transition_state(
                    websocket,
                    ControllerState.ERROR,
                    result
                )
            elif not cancelled:
                await transition_state(
                    websocket,
                    ControllerState.IDLE,
                    result
                )


# ========================================
# React 클라이언트 연결 및 명령 처리
# ========================================
async def handler(websocket):
    global motion_task, controller_state

    client_motion_task = None
    feedback_task = None
    viewport_task = None

    print("React connected")

    await send_joint_list(websocket)

    await send_motion_status(
        websocket,
        is_motion_running(),
        {
            ControllerState.IDLE: "Ready",
            ControllerState.MOTION_RUNNING: "Motion running",
            ControllerState.RETURNING_HOME: "Returning home",
            ControllerState.STOPPED:
                "Motion stopped - current target held",
            ControllerState.ERROR: "Controller error",
        }[controller_state]
    )

    feedback_task = asyncio.create_task(
        stream_joint_feedback(websocket)
    )

    viewport_task = asyncio.create_task(
        stream_viewport(websocket)
    )

    try:
        async for message in websocket:
            try:
                data = json.loads(message)

                command = data.get("type")

                if command not in KNOWN_COMMANDS:
                    raise ValueError("Unknown command")

                if command not in COMMANDS_BY_STATE[controller_state]:
                    raise ValueError(
                        f"Command not allowed in "
                        f"{controller_state.value} state"
                    )

                # Stop은 실행 중인 모션보다 먼저 처리
                if command == "stop_motion":
                    await stop_motion(websocket)
                    client_motion_task = None
                    continue

                # 개별 관절 제어
                if command == "set_joint":
                    name = data["name"]
                    angle = float(data["angle"])

                    applied = set_joint(name, angle)

                    await websocket.send(json.dumps({
                        "type": "joint_update",
                        "name": name,
                        "angle": applied
                    }))

                    if controller_state == ControllerState.STOPPED:
                        await transition_state(
                            websocket,
                            ControllerState.IDLE,
                            "Manual control ready"
                        )

                # Home Pose 복귀
                elif command == "reset":
                    speed = get_motion_speed(data)

                    await transition_state(
                        websocket,
                        ControllerState.RETURNING_HOME,
                        f"Returning to Home Pose ({speed:.1f}x)"
                    )

                    motion_task = asyncio.create_task(
                        play_home_pose(websocket, speed)
                    )

                    client_motion_task = motion_task

                # 손 흔들기 모션 실행
                elif command == "wave":
                    speed = get_motion_speed(data)

                    await transition_state(
                        websocket,
                        ControllerState.MOTION_RUNNING,
                        f"Wave motion running ({speed:.1f}x)"
                    )

                    motion_task = asyncio.create_task(
                        play_wave(websocket, speed)
                    )

                    client_motion_task = motion_task

                # 양팔 들기 모션 실행
                elif command == "raise_arms":
                    speed = get_motion_speed(data)

                    await transition_state(
                        websocket,
                        ControllerState.MOTION_RUNNING,
                        f"Raise Arms motion running ({speed:.1f}x)"
                    )

                    motion_task = asyncio.create_task(
                        play_raise_arms(websocket, speed)
                    )

                    client_motion_task = motion_task

                # 허리 좌우 회전 모션 실행
                elif command == "torso_rotation":
                    speed = get_motion_speed(data)

                    await transition_state(
                        websocket,
                        ControllerState.MOTION_RUNNING,
                        f"Torso Rotation motion running ({speed:.1f}x)"
                    )

                    motion_task = asyncio.create_task(
                        play_torso_rotation(websocket, speed)
                    )

                    client_motion_task = motion_task

                else:
                    raise ValueError("Unknown command")

            except Exception as e:
                print("Error:", e)

                if not websocket.closed:
                    await websocket.send(json.dumps({
                        "type": "error",
                        "message": str(e)
                    }))

    finally:
        if viewport_task:
            viewport_task.cancel()

            await asyncio.gather(
                viewport_task,
                return_exceptions=True
            )

        if feedback_task:
            feedback_task.cancel()

            await asyncio.gather(
                feedback_task,
                return_exceptions=True
            )

        # 연결 종료 시 해당 클라이언트의 모션 중단
        if (
            client_motion_task
            and not client_motion_task.done()
        ):
            client_motion_task.cancel()

            await asyncio.gather(
                client_motion_task,
                return_exceptions=True
            )

            if motion_task is client_motion_task:
                motion_task = None

            controller_state = ControllerState.STOPPED


# ========================================
# WebSocket 서버 실행
# ========================================
async def start_server():
    discover_joints()

    if not joints:
        print("No upper body joints found")
        return

    initialize_joint_feedback()

    async with websockets.serve(
        handler,
        HOST,
        PORT,
        origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173"
        ]
    ):
        print(
            f"WebSocket server started: "
            f"ws://{HOST}:{PORT}"
        )

        await asyncio.Future()


# Isaac Sim 이벤트 루프에서 서버 실행
server_task = asyncio.ensure_future(start_server())
