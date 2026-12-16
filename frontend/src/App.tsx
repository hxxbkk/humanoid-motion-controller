import { useEffect, useRef, useState } from 'react'
import './App.css'

// 서버에서 전달받는 관절 정보 타입
interface Joint {
  name: string
  path: string
  min: number
  max: number
  default: number
  target: number
}

function App() {
  // WebSocket 연결 객체 유지
  const socket = useRef<WebSocket | null>(null)

  // 연결 상태 및 관절 정보 관리
  const [connected, setConnected] = useState(false)
  const [joints, setJoints] = useState<Joint[]>([])
  const [status, setStatus] = useState('')

  // 자동 모션 실행 상태
  const [isMoving, setIsMoving] = useState(false)

  // 자동 모션 실행 전에 선택하는 속도
  const [motionSpeed, setMotionSpeed] = useState(1.0)

  // Isaac Sim WebSocket 서버 연결
  useEffect(() => {
    const ws = new WebSocket('ws://127.0.0.1:8765')

    socket.current = ws
    let active = true

    // 서버 연결 성공
    ws.onopen = () => {
      if (!active) return

      setConnected(true)
      setStatus('Connected to Isaac Sim')
    }

    // 서버 연결 종료
    ws.onclose = () => {
      if (!active) return

      setConnected(false)
      setIsMoving(false)
      setStatus('Connection closed')
    }

    // 통신 오류 처리
    ws.onerror = () => {
      if (!active) return

      setConnected(false)
      setIsMoving(false)
      setStatus('Connection error')
    }

    // Isaac Sim에서 전달한 메시지 처리
    ws.onmessage = (event) => {
      if (!active) return

      const data = JSON.parse(event.data)

      // 전체 관절 정보 수신
      if (data.type === 'joint_list') {
        setJoints(data.joints)
      }

      // 개별 관절 목표 각도 업데이트
      if (data.type === 'joint_update') {
        setJoints((prev) =>
          prev.map((joint) =>
            joint.name === data.name
              ? { ...joint, target: data.angle }
              : joint
          )
        )
      }

      // 자동 모션 실행 상태 수신
      if (data.type === 'motion_status') {
        setIsMoving(data.running)
        setStatus(data.message)
      }

      // 서버 오류 메시지 수신
      if (data.type === 'error') {
        setStatus(data.message)
      }
    }

    // 컴포넌트 제거 시 WebSocket 연결 정리
    return () => {
      active = false
      ws.close()
    }
  }, [])

  // 개별 관절 제어 명령 전송
  const moveJoint = (name: string, angle: number) => {
    if (
      socket.current?.readyState !== WebSocket.OPEN ||
      isMoving
    ) {
      return
    }

    // 화면의 관절 목표 각도 업데이트
    setJoints((prev) =>
      prev.map((joint) =>
        joint.name === name
          ? { ...joint, target: angle }
          : joint
      )
    )

    // Isaac Sim에 관절 이름과 목표 각도 전달
    socket.current.send(
      JSON.stringify({
        type: 'set_joint',
        name,
        angle,
      })
    )
  }

  // 전체 관절을 Home Pose로 부드럽게 복귀
  const returnHome = () => {
    if (
      socket.current?.readyState === WebSocket.OPEN &&
      !isMoving
    ) {
      socket.current.send(
        JSON.stringify({
          type: 'reset',
          speed: motionSpeed,
        })
      )
    }
  }

  // 손 흔들기 모션 실행 명령
  const playWave = () => {
    if (
      socket.current?.readyState === WebSocket.OPEN &&
      !isMoving
    ) {
      socket.current.send(
        JSON.stringify({
          type: 'wave',
          speed: motionSpeed,
        })
      )
    }
  }

  // 양팔 들기 모션 실행 명령
  const playRaiseArms = () => {
    if (
      socket.current?.readyState === WebSocket.OPEN &&
      !isMoving
    ) {
      socket.current.send(
        JSON.stringify({
          type: 'raise_arms',
          speed: motionSpeed,
        })
      )
    }
  }

  // 허리 좌우 회전 모션 실행 명령
  const playTorsoRotation = () => {
    if (
      socket.current?.readyState === WebSocket.OPEN &&
      !isMoving
    ) {
      socket.current.send(
        JSON.stringify({
          type: 'torso_rotation',
          speed: motionSpeed,
        })
      )
    }
  }

  // 관절 이름을 화면에 표시하기 좋은 형태로 변환
  const formatName = (name: string) => {
    return name
      .replace(/^(left_|right_)/, '')
      .replace(/_joint$/, '')
      .replace(/_/g, ' ')
  }

  // 관절을 왼팔, 오른팔, 허리로 분류
  const groups = [
    {
      title: 'Left Arm',
      joints: joints.filter((j) =>
        j.name.startsWith('left_')
      ),
    },
    {
      title: 'Right Arm',
      joints: joints.filter((j) =>
        j.name.startsWith('right_')
      ),
    },
    {
      title: 'Torso',
      joints: joints.filter(
        (j) =>
          !j.name.startsWith('left_') &&
          !j.name.startsWith('right_')
      ),
    },
  ]

  return (
    <main className="controller">

      {/* 프로젝트 제목 및 연결 상태 */}
      <header className="header">
        <h1>Humanoid Motion Controller</h1>
        <p>Unitree G1 · Isaac Sim</p>

        <div className={connected ? 'online' : 'offline'}>
          {connected ? '● Connected' : '● Disconnected'}
        </div>
      </header>

      {/* 전체 관절 수 */}
      <div className="toolbar">
        <span>Upper Body · {joints.length} Joints</span>
      </div>

      {/* 자동 모션 제어 영역 */}
      <section className="motion-panel">
        <h2>Motion Presets</h2>

        <div className="motion-speed">
          <label htmlFor="motion-speed">Motion Speed</label>

          <select
            id="motion-speed"
            value={motionSpeed}
            disabled={!connected || isMoving}
            onChange={(event) =>
              setMotionSpeed(Number(event.target.value))
            }
          >
            <option value={0.5}>0.5x</option>
            <option value={1.0}>1.0x</option>
            <option value={1.5}>1.5x</option>
            <option value={2.0}>2.0x</option>
          </select>
        </div>

        <div className="motion-buttons">
          <button
            disabled={
              !connected || isMoving || joints.length === 0
            }
            onClick={playWave}
          >
            👋 Wave
          </button>

          <button
            disabled={
              !connected || isMoving || joints.length === 0
            }
            onClick={playRaiseArms}
          >
            Raise Arms
          </button>

          <button
            disabled={
              !connected || isMoving || joints.length === 0
            }
            onClick={playTorsoRotation}
          >
            Torso Rotation
          </button>

          <button
            disabled={
              !connected || isMoving || joints.length === 0
            }
            onClick={returnHome}
          >
            Home Pose
          </button>
        </div>

        {/* 현재 모션 실행 상태 */}
        <p>
          {!connected
            ? 'Disconnected'
            : isMoving
              ? 'Motion Running...'
              : 'Ready'}
        </p>
      </section>

      {/* 관절별 수동 제어 영역 */}
      <div className="joint-grid">
        {groups.map((group) => (
          <section
            className="joint-card"
            key={group.title}
          >
            <h2>{group.title}</h2>

            {/* 관절 정보를 이용해 슬라이더 동적 생성 */}
            {group.joints.map((joint) => (
              <div className="joint-item" key={joint.name}>
                <div className="joint-header">
                  <span>{formatName(joint.name)}</span>

                  <strong>
                    {joint.target.toFixed(1)}°
                  </strong>
                </div>

                {/* 자동 모션 실행 중에는 수동 제어 제한 */}
                <input
                  type="range"
                  min={joint.min}
                  max={joint.max}
                  step={0.1}
                  value={joint.target}
                  disabled={!connected || isMoving}
                  onChange={(e) =>
                    moveJoint(
                      joint.name,
                      Number(e.target.value)
                    )
                  }
                />

                {/* 관절별 최소 및 최대 각도 표시 */}
                <div className="range-labels">
                  <span>{joint.min.toFixed(1)}°</span>
                  <span>{joint.max.toFixed(1)}°</span>
                </div>
              </div>
            ))}
          </section>
        ))}
      </div>

      {/* 서버에서 전달받은 처리 결과 */}
      <p className="status">{status}</p>
    </main>
  )
}

export default App
