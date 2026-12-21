# Humanoid Motion Controller

NVIDIA Isaac Sim의 Unitree G1 휴머노이드를 React 웹 인터페이스에서 제어하고,
관절 상태와 모션 성능을 실시간으로 확인하는 시뮬레이션 기반 로봇 제어 프로젝트입니다.

## Live Demo

**[배포된 데모 바로가기](https://humanoid-motion-controller.vercel.app/)**

배포 사이트는 Isaac Sim 없이 사용할 수 있는 **Demo Mode**입니다. 각 모션 버튼을
누르면 실제 Isaac Sim에서 녹화한 해당 동작이 재생됩니다. 로컬 **Live Mode**에서는
WebSocket을 통해 Isaac Sim을 직접 제어하고 실시간 관절 피드백을 확인할 수 있습니다.

## Live Control Video

아래 영상은 녹화 영상을 재생하는 Demo Mode가 아니라, 로컬 웹에서 Isaac Sim을
WebSocket으로 직접 제어한 **실제 Live Mode 실행 화면**입니다. 왼쪽의 Isaac Sim과
오른쪽의 웹 컨트롤러가 동시에 동작하며 모션 실행, 상태 전환, 관절 피드백과 그래프를
확인할 수 있습니다.

[![Isaac Sim과 웹 컨트롤러 실시간 연동 영상](docs/live-control-demo.png)](https://humanoid-motion-controller.vercel.app/live-control-demo.webm)

*이미지를 클릭하면 전체 실시간 연동 영상이 재생됩니다.*

## 주요 기능

### Motion Control

- 상체 11개 관절 자동 탐색 및 Joint Limit 적용
- 개별 관절 목표 각도 제어 및 Home Pose 복귀
- Wave, Raise Arms, Torso Rotation 모션 프리셋
- 0.5x, 1.0x, 1.5x, 2.0x 모션 속도 조절
- Smoothstep 기반 모션 보간
- 실행 중인 모션을 즉시 중단하는 Stop Motion
- `IDLE`, `MOTION_RUNNING`, `RETURNING_HOME`, `STOPPED`, `ERROR` 상태 머신

### Feedback & Visualization

- 목표 각도, 실제 각도, 오차, 관절 속도 실시간 표시
- Position, Position Error, Joint Velocity 그래프
- USD Angular Drive의 Type, Stiffness, Damping, Force Limit 표시
- Overshoot, Settling Time, Final Error 계산
- Isaac Sim 뷰포트의 저속 실시간 미리보기
- 상세 관절 제어를 분리한 Advanced Joint Control 패널
- 데스크톱과 모바일 화면에 대응하는 반응형 UI

### Interactive Demo

- 배포 환경에서 자동으로 Demo Mode 사용
- 버튼별 Isaac Sim 녹화 영상 재생
- 영상 재생과 함께 컨트롤러 상태 표시
- Demo Stop 기능
- Isaac Sim이 없는 환경에서도 핵심 모션 확인 가능

## Live Mode와 Demo Mode

| 구분 | Live Mode | Demo Mode |
|---|---|---|
| 실행 환경 | 로컬 React + Isaac Sim | Vercel 배포 사이트 |
| 로봇 제어 | WebSocket 실시간 제어 | 버튼별 녹화 영상 재생 |
| 관절 피드백 | 실제 값 및 그래프 표시 | 비활성화 |
| 뷰포트 | Isaac Sim 화면 실시간 전송 | 녹화된 시뮬레이션 |
| 용도 | 개발 및 제어 검증 | 포트폴리오 및 기능 체험 |

> Demo Mode의 영상은 실시간 시뮬레이션 스트리밍이 아닙니다. 실제 실시간 제어는
> Isaac Sim과 함께 실행하는 Local Live Mode에서 제공됩니다.

## 시스템 구조

```text
Live Mode

React Web Interface
        │
        │ WebSocket / JSON
        ▼
Python Controller inside Isaac Sim
        │
        ▼
USD Physics Angular Drive API
        │
        ▼
Unitree G1

        ▲
        └── Joint feedback + Controller state + Viewport preview
```

```text
Demo Mode

Vercel Static Site
        │
        └── Motion button → Recorded Isaac Sim video
```

별도의 FastAPI 서버는 사용하지 않습니다. Python WebSocket 서버는 Isaac Sim 내부
이벤트 루프에서 실행되며 React 클라이언트와 직접 통신합니다.

## 기술 스택

| 영역 | 기술 |
|---|---|
| Simulation | NVIDIA Isaac Sim 4.5.0 |
| Robot | Unitree G1 |
| Robot Control | Python, USD Physics Angular Drive API |
| Communication | WebSocket, JSON |
| Frontend | React, TypeScript, Vite |
| Visualization | SVG 기반 실시간 차트 |
| Deployment | Vercel |
| Development Environment | Ubuntu 22.04, NVIDIA RTX 3080 Ti |

## 프로젝트 구조

```text
humanoid-motion-controller/
├── docs/
│   └── live-control-demo.png
├── frontend/
│   ├── public/
│   │   ├── live-control-demo.webm
│   │   ├── demo-wave.webm
│   │   ├── demo-raise-arms.webm
│   │   ├── demo-torso-rotation.webm
│   │   └── demo-home.webm
│   └── src/
│       ├── App.tsx
│       └── App.css
├── simulation/
│   ├── controller.py
│   └── g1_scene.usd
└── README.md
```

- `simulation/controller.py`: 관절 탐색, 모션 실행, FSM, 피드백 및 WebSocket 서버
- `simulation/g1_scene.usd`: Unitree G1 시뮬레이션 장면
- `frontend/src/App.tsx`: Live/Demo Mode, 모션 UI, 상태 및 피드백 관리
- `frontend/src/App.css`: 대시보드 및 반응형 스타일

## 로컬 실행 방법

### 1. 저장소 복제 및 프런트엔드 설치

```bash
git clone https://github.com/hxxbkk/humanoid-motion-controller.git
cd humanoid-motion-controller/frontend
npm install
```

### 2. Isaac Sim 실행

1. Isaac Sim 4.5.0을 실행합니다.
2. `simulation/g1_scene.usd`를 엽니다.
3. Timeline의 Play 버튼을 누릅니다.
4. Isaac Sim Script Editor에서 `simulation/controller.py`를 실행합니다.
5. 콘솔에서 WebSocket 서버가 시작되었는지 확인합니다.

WebSocket 서버 주소는 `ws://127.0.0.1:8765`입니다.

### 3. Live Mode 실행

```bash
cd frontend
npm run dev
```

브라우저에서 `http://localhost:5173`에 접속합니다. 개발 환경의 기본 모드는
Live Mode이며, Isaac Sim 연결에 성공하면 `Connected` 상태가 표시됩니다.

### 4. Demo Mode 로컬 확인

프런트엔드를 실행한 상태에서 아래 주소에 접속합니다.

```text
http://localhost:5173/?mode=demo
```

Demo Mode에서는 Isaac Sim을 실행하지 않아도 모션 버튼별 녹화 영상을 확인할 수
있습니다. Production build는 기본적으로 Demo Mode를 사용합니다.

## 검증

```bash
cd frontend
npm run lint
npm run build
```

다음 항목을 실제 Isaac Sim과 웹 화면을 나란히 두고 검증했습니다.

- 웹 모션 명령과 시뮬레이터 동작의 동기화
- Wave, Raise Arms, Torso Rotation, Home Pose
- Stop Motion과 FSM 상태 전환
- 상체 11개 관절의 목표값과 실제값 피드백
- 관절 그래프와 모션 성능 지표
- Isaac Sim 뷰포트의 웹 전송

## 개발 현황

- [x] 상체 11개 관절 실시간 제어
- [x] 모션 프리셋 및 속도 조절
- [x] Smoothstep 모션 보간
- [x] FSM 및 Stop Motion
- [x] 실시간 관절 피드백과 그래프
- [x] Angular Drive 파라미터 및 모션 성능 지표
- [x] Isaac Sim 뷰포트 웹 연동
- [x] 배포용 Interactive Demo Mode

## 제한 사항

- 실제 로봇 하드웨어가 아닌 Isaac Sim 환경에서만 검증했습니다.
- Live Mode는 현재 로컬 `127.0.0.1` WebSocket 연결을 사용합니다.
- 뷰포트 미리보기는 제어 상태 확인을 위한 저속 JPEG 전송 방식입니다.
- 배포된 Demo Mode는 녹화 영상을 사용하며 실제 원격 제어 기능은 제공하지 않습니다.
