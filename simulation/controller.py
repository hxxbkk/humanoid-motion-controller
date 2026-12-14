import asyncio
import json
import math
import websockets
import omni.usd

from pxr import UsdPhysics

HOST = "127.0.0.1"
PORT = 8765

ROBOT_PATH = "/World/g1"

# 제어할 상체 관절의 이름 패턴
JOINT_KEYWORDS = (
    "shoulder",
    "elbow",
    "torso",
    "waist",
)

# 탐색한 관절 정보를 저장하는 딕셔너리
joints = {}


# 상체 관절 자동 탐색
def discover_joints():
    stage = omni.usd.get_context().get_stage()

    joints.clear()

    # Stage 내부의 모든 객체 순회
    for prim in stage.Traverse():
        path = str(prim.GetPath())

        # G1 로봇 내부 객체만 탐색
        if not path.startswith(ROBOT_PATH + "/"):
            continue

        # 회전 관절만 탐색
        if not prim.IsA(UsdPhysics.RevoluteJoint):
            continue

        name = prim.GetName()

        # 어깨, 팔꿈치, 허리 관절만 선택
        if not any(
            keyword in name
            for keyword in JOINT_KEYWORDS
        ):
            continue

        joint = UsdPhysics.RevoluteJoint(prim)

        drive = UsdPhysics.DriveAPI.Get(
            prim, "angular"
        )

        # 제어 가능한 Drive가 없는 관절 제외
        if not drive:
            continue

        # 모델에 정의된 관절 가동 범위 가져오기
        lower = joint.GetLowerLimitAttr().Get()
        upper = joint.GetUpperLimitAttr().Get()

        # 무한하거나 정의되지 않은 범위 처리
        if lower is None or not math.isfinite(lower):
            lower = -90.0

        if upper is None or not math.isfinite(upper):
            upper = 90.0

        if lower >= upper:
            continue

        # 서버 시작 시 설정된 목표 각도를 기준 자세로 저장
        target = drive.GetTargetPositionAttr().Get()

        if target is None or not math.isfinite(target):
            target = 0.0

        target = max(lower, min(upper, target))

        joints[name] = {
            "name": name,
            "path": path,
            "min": lower,
            "max": upper,
            "default": target,
            "target": target,
        }

        print(f"Found: {name} ({lower:.1f} ~ {upper:.1f})")

    print(f"Total upper body joints: {len(joints)}")


# 관절 목표 각도 설정
def set_joint(name, angle):
    if name not in joints:
        raise ValueError(f"Unknown joint: {name}")

    if not math.isfinite(angle):
        raise ValueError("Invalid angle")

    info = joints[name]

    # 관절 가동 범위를 벗어나지 않도록 제한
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


# 모든 상체 관절을 기준 자세로 복귀
def reset_joints():
    for name, info in joints.items():
        set_joint(name, info["default"])


# React 클라이언트와의 통신 처리
async def handler(websocket):
    print("React connected")

    # 연결 직후 전체 관절 정보를 React에 전달
    await websocket.send(json.dumps({
        "type": "joint_list",
        "joints": list(joints.values())
    }))

    async for message in websocket:
        try:
            data = json.loads(message)

            command = data.get("type")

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

            # 전체 기준 자세 복귀
            elif command == "reset":
                reset_joints()

                await websocket.send(json.dumps({
                    "type": "joint_list",
                    "joints": list(joints.values())
                }))

            else:
                raise ValueError("Unknown command")

        except Exception as e:
            print("Error:", e)

            await websocket.send(json.dumps({
                "type": "error",
                "message": str(e)
            }))


# WebSocket 서버 실행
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
            f"WebSocket server started: ws://{HOST}:{PORT}"
        )

        await asyncio.Future()


server_task = asyncio.ensure_future(start_server())