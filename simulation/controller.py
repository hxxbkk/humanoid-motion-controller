import asyncio
import json
import math
import websockets
import omni.usd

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

# 웹에서 선택 가능한 모션 속도
MOTION_SPEED_OPTIONS = (
    0.5,
    1.0,
    1.5,
    2.0,
)

# 관절 정보 저장
joints = {}

# 현재 실행 중인 모션 작업
motion_task = None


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


# ========================================
# 상체 관절 자동 탐색
# ========================================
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
        }

        print(
            f"Found: {name} "
            f"({lower:.1f} ~ {upper:.1f})"
        )

    print(f"Total upper body joints: {len(joints)}")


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
            "message": message
        }))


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

    try:
        await send_motion_status(
            websocket,
            True,
            f"Returning to Home Pose ({speed:.1f}x)"
        )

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
        # 연결 종료 시 Home Pose 복귀 중단
        result = "Motion cancelled"
        raise

    except Exception as e:
        result = f"Motion error: {e}"
        print(result)

    finally:
        # 모션 종료 상태 및 최종 목표 각도 전달
        if not websocket.closed:
            await send_joint_list(websocket)

            await send_motion_status(
                websocket,
                False,
                result
            )


# ========================================
# 양팔 들기 모션
# ========================================
async def play_raise_arms(websocket, speed):
    result = "Raise Arms motion finished"

    try:
        await send_motion_status(
            websocket,
            True,
            f"Raise Arms motion running ({speed:.1f}x)"
        )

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
        await interpolate_pose(
            home,
            scaled_duration(2.0, speed),
            websocket
        )

    except asyncio.CancelledError:
        # 연결 종료 시 양팔 들기 모션 중단
        result = "Motion cancelled"
        raise

    except Exception as e:
        result = f"Motion error: {e}"
        print(result)

    finally:
        # 모션 종료 상태 및 최종 목표 각도 전달
        if not websocket.closed:
            await send_joint_list(websocket)

            await send_motion_status(
                websocket,
                False,
                result
            )


# ========================================
# 허리 좌우 회전 모션
# ========================================
async def play_torso_rotation(websocket, speed):
    result = "Torso Rotation motion finished"

    try:
        await send_motion_status(
            websocket,
            True,
            f"Torso Rotation motion running ({speed:.1f}x)"
        )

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
        await interpolate_pose(
            home,
            scaled_duration(1.2, speed),
            websocket
        )

    except asyncio.CancelledError:
        # 연결 종료 시 허리 회전 모션 중단
        result = "Motion cancelled"
        raise

    except Exception as e:
        result = f"Motion error: {e}"
        print(result)

    finally:
        # 모션 종료 상태 및 최종 목표 각도 전달
        if not websocket.closed:
            await send_joint_list(websocket)

            await send_motion_status(
                websocket,
                False,
                result
            )


# ========================================
# 손 흔들기 모션
# ========================================
async def play_wave(websocket, speed):
    result = "Wave motion finished"

    try:
        await send_motion_status(
            websocket,
            True,
            f"Wave motion running ({speed:.1f}x)"
        )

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
        await interpolate_pose(
            home,
            scaled_duration(2.0, speed),
            websocket
        )

    except asyncio.CancelledError:
        # 연결 종료 시 자동 모션 중단
        result = "Motion cancelled"
        raise

    except Exception as e:
        result = f"Motion error: {e}"
        print(result)

    finally:
        # 모션 종료 상태 및 목표 각도 전달
        if not websocket.closed:
            await send_joint_list(websocket)

            await send_motion_status(
                websocket,
                False,
                result
            )


# ========================================
# React 클라이언트 연결 및 명령 처리
# ========================================
async def handler(websocket):
    global motion_task

    client_motion_task = None

    print("React connected")

    await send_joint_list(websocket)

    running = (
        motion_task is not None
        and not motion_task.done()
    )

    await send_motion_status(
        websocket,
        running,
        "Motion running" if running else "Ready"
    )

    try:
        async for message in websocket:
            try:
                data = json.loads(message)

                command = data.get("type")

                # 자동 모션 실행 중 수동 제어 제한
                if motion_task and not motion_task.done():
                    raise ValueError("Motion is running")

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

                # Home Pose 복귀
                elif command == "reset":
                    speed = get_motion_speed(data)

                    motion_task = asyncio.create_task(
                        play_home_pose(websocket, speed)
                    )

                    client_motion_task = motion_task

                # 손 흔들기 모션 실행
                elif command == "wave":
                    speed = get_motion_speed(data)

                    motion_task = asyncio.create_task(
                        play_wave(websocket, speed)
                    )

                    client_motion_task = motion_task

                # 양팔 들기 모션 실행
                elif command == "raise_arms":
                    speed = get_motion_speed(data)

                    motion_task = asyncio.create_task(
                        play_raise_arms(websocket, speed)
                    )

                    client_motion_task = motion_task

                # 허리 좌우 회전 모션 실행
                elif command == "torso_rotation":
                    speed = get_motion_speed(data)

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


# ========================================
# WebSocket 서버 실행
# ========================================
async def start_server():
    discover_joints()

    if not joints:
        print("No upper body joints found")
        return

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
