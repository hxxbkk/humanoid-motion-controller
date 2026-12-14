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
  // WebSocket 연결 객체
  const socket = useRef<WebSocket | null>(null)

  // 연결 상태 및 전체 관절 정보 관리
  const [connected, setConnected] = useState(false)
  const [joints, setJoints] = useState<Joint[]>([])
  const [status, setStatus] = useState('')

  useEffect(() => {
    const ws = new WebSocket('ws://127.0.0.1:8765')

    socket.current = ws
    let active = true

    ws.onopen = () => {
      if (!active) return

      setConnected(true)
      setStatus('Connected to Isaac Sim')
    }

    ws.onclose = () => {
      if (!active) return

      setConnected(false)
      setStatus('Connection closed')
    }

    ws.onerror = () => {
      if (!active) return

      setConnected(false)
      setStatus('Connection error')
    }

    // Isaac Sim에서 전달한 메시지 처리
    ws.onmessage = (event) => {
      if (!active) return

      const data = JSON.parse(event.data)

      // 전체 관절 정보 수신
      if (data.type === 'joint_list') {
        setJoints(data.joints)
        setStatus(`${data.joints.length} joints loaded`)
      }

      // 개별 관절에 적용된 목표 각도 업데이트
      if (data.type === 'joint_update') {
        setJoints((prev) =>
          prev.map((joint) =>
            joint.name === data.name
              ? { ...joint, target: data.angle }
              : joint
          )
        )
      }

      if (data.type === 'error') {
        setStatus(data.message)
      }
    }

    // 컴포넌트 제거 시 기존 연결 정리
    return () => {
      active = false
      ws.close()
    }
  }, [])

  // 개별 관절 제어 명령 전송
  const moveJoint = (name: string, angle: number) => {
    if (socket.current?.readyState !== WebSocket.OPEN) {
      return
    }

    setJoints((prev) =>
      prev.map((joint) =>
        joint.name === name
          ? { ...joint, target: angle }
          : joint
      )
    )

    socket.current.send(
      JSON.stringify({
        type: 'set_joint',
        name,
        angle,
      })
    )
  }

  // 전체 기준 자세 복귀 명령 전송
  const resetAll = () => {
    if (socket.current?.readyState === WebSocket.OPEN) {
      socket.current.send(
        JSON.stringify({ type: 'reset' })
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
      <header className="header">
        <h1>Humanoid Motion Controller</h1>
        <p>Unitree G1 · Isaac Sim</p>

        <div className={connected ? 'online' : 'offline'}>
          {connected ? '● Connected' : '● Disconnected'}
        </div>
      </header>

      <div className="toolbar">
        <span>Upper Body · {joints.length} Joints</span>

        <button
          disabled={!connected || joints.length === 0}
          onClick={resetAll}
        >
          Reset All
        </button>
      </div>

      <div className="joint-grid">
        {groups.map((group) => (
          <section
            className="joint-card"
            key={group.title}
          >
            <h2>{group.title}</h2>

            {group.joints.map((joint) => (
              <div className="joint-item" key={joint.name}>
                <div className="joint-header">
                  <span>{formatName(joint.name)}</span>

                  <strong>
                    {joint.target.toFixed(1)}°
                  </strong>
                </div>

                <input
                  type="range"
                  min={joint.min}
                  max={joint.max}
                  step={0.1}
                  value={joint.target}
                  disabled={!connected}
                  onChange={(e) =>
                    moveJoint(
                      joint.name,
                      Number(e.target.value)
                    )
                  }
                />

                <div className="range-labels">
                  <span>{joint.min.toFixed(1)}°</span>
                  <span>{joint.max.toFixed(1)}°</span>
                </div>
              </div>
            ))}
          </section>
        ))}
      </div>

      <p className="status">{status}</p>
    </main>
  )
}

export default App