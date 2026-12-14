import asyncio
import json
import math
import websockets
import omni.usd
from pxr import UsdPhysics

# WebSocket 서버 접속 주소 및 포트
# 127.0.0.1은 현재 컴퓨터 내부에서만 접속 가능
HOST = "127.0.0.1"
PORT = 8765

# 제어할 G1 오른쪽 팔꿈치 관절의 USD 경로
JOINT_PATH = (
    "/World/g1/right_shoulder_yaw_link/"
    "right_elbow_pitch_joint"
)


# React 클라이언트의 연결 및 제어 명령 처리
async def handler(websocket):
    print("React connected")

    # 연결을 유지하면서 클라이언트의 메시지를 수신
    async for message in websocket:
        try:
            # JSON 문자열을 Python 데이터로 변환
            data = json.loads(message)
            angle = float(data["angle"])

            # NaN, Infinity 등 비정상적인 각도 입력 방지
            if not math.isfinite(angle):
                raise ValueError("Invalid angle")

            # 현재 Isaac Sim의 USD Stage 가져오기
            stage = omni.usd.get_context().get_stage()

            # 지정된 경로를 통해 제어할 관절 객체 탐색
            prim = stage.GetPrimAtPath(JOINT_PATH)

            # 회전 관절 및 각도 제어용 Drive API 가져오기
            joint = UsdPhysics.RevoluteJoint(prim)
            drive = UsdPhysics.DriveAPI.Get(
                prim, "angular"
            )

            # 관절 또는 Drive가 존재하는지 확인
            if not joint or not drive:
                raise ValueError("Joint or drive not found")

            # 모델의 관절 제한과 테스트 범위(0~90도)를 적용
            lower = max(
                0.0, joint.GetLowerLimitAttr().Get()
            )
            upper = min(
                90.0, joint.GetUpperLimitAttr().Get()
            )

            if lower > upper:
                raise ValueError("Invalid joint range")

            # 허용 범위를 벗어난 입력값 제한 (Clamping)
            angle = max(lower, min(upper, angle))

            # 관절의 목표 각도 설정 (단위: degree)
            # 실제 움직임은 Isaac Sim의 물리 엔진이 계산
            drive.GetTargetPositionAttr().Set(angle)

            # React에 명령 처리 결과 반환
            # 실제 측정 각도가 아닌 설정된 목표 각도
            await websocket.send(json.dumps({
                "status": "ok",
                "angle": angle
            }))

        except Exception as e:
            # 명령 처리 중 발생한 오류 출력
            print("Error:", e)

            # React에 오류 메시지 전달
            await websocket.send(json.dumps({
                "status": "error",
                "message": str(e)
            }))


# 비동기 WebSocket 서버 실행
async def start_server():
    async with websockets.serve(
        handler,
        HOST,
        PORT,

        # 허용할 프론트엔드 접속 출처
        origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173"
        ]
    ):
        print(
            f"WebSocket server started: ws://{HOST}:{PORT}"
        )

        # 서버가 종료되지 않도록 실행 상태 유지
        await asyncio.Future()


# Isaac Sim의 이벤트 루프에서 서버를 비동기 실행
server_task = asyncio.ensure_future(start_server())