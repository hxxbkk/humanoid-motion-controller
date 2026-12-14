# Humanoid Motion & Interaction Controller

## 프로젝트 소개

NVIDIA Isaac Sim의 Unitree G1 휴머노이드 로봇을 웹 인터페이스에서 실시간으로 제어하는 프로젝트입니다.

React와 Isaac Sim을 WebSocket으로 연결하여 별도의 강화학습 없이 관절 제어, 모션 생성 및 사용자 인터랙션 기능을 구현하는 것을 목표로 합니다.

## 기술 스택

- Frontend: React, TypeScript, Vite
- Simulation: NVIDIA Isaac Sim 4.5.0
- Robot: Unitree G1
- Control: Python, USD Physics API
- Communication: WebSocket
- Environment: Ubuntu 22.04

## 시스템 구조

React → WebSocket → Python Controller → Isaac Sim → Unitree G1

## 구현 기능

### Phase 1 — Real-time Joint Control

- [x] Unitree G1 모델 로드
- [x] Fixed Joint를 이용한 골반 고정
- [x] 관절 이름 및 USD 경로 탐색
- [x] Python 기반 관절 목표 각도 제어
- [x] WebSocket 양방향 통신
- [x] React 기반 실시간 오른쪽 팔꿈치 제어
- [x] 관절 가동 범위 제한
- [x] 연결 상태 및 명령 처리 결과 표시
- [x] 기준 각도 복귀 기능

### Phase 2 — Motion Control

- [ ] 전체 상체 관절 제어
- [ ] 관절 정보 및 가동 범위 자동 탐색
- [ ] 전체 초기 자세 복귀
- [ ] 손 흔들기 및 인사 모션
- [ ] 모션 보간 (Interpolation)
- [ ] PD 제어 및 게인 조정
- [ ] 상태 머신 (FSM)
- [ ] 실제 관절 각도 피드백 및 시각화

### Phase 3 — Human-Robot Interaction

- [ ] 웹 기반 시뮬레이션 영상 스트리밍
- [ ] 카메라 기반 사람 감지
- [ ] 사용자 접근에 따른 자동 인사

## 실행 방법

### Isaac Sim

1. Isaac Sim 4.5.0 실행
2. Unitree G1 모델 로드
3. Fixed Joint를 이용한 골반 고정
4. Play 버튼 클릭
5. Script Editor에서 simulation/controller.py 실행

WebSocket 서버 주소: ws://127.0.0.1:8765

### Frontend

    cd frontend
    npm install
    npm run dev

브라우저 접속: http://localhost:5173

## 학습 목표

- Joint Control
- Joint Limit
- PD Control
- Motion Interpolation
- Finite State Machine
- Real-time Communication
- Human-Robot Interaction

## 개발 현황

현재 Phase 1 개발을 완료하였으며, 웹 인터페이스를 통한 단일 관절 제어를 검증했습니다.

본 프로젝트는 시뮬레이션 기반으로 개발되며, 실제 로봇 하드웨어 연동 및 검증은 수행하지 않았습니다.