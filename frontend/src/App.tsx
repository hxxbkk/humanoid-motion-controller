import { useEffect, useRef, useState } from 'react'
import './App.css'

function App() {
  // WebSocket 연결 객체 저장
  // 화면이 다시 렌더링되어도 연결 객체를 유지
  const socket = useRef<WebSocket | null>(null)

  // WebSocket 서버 연결 상태
  const [connected, setConnected] = useState(false)

  // 사용자가 설정한 목표 관절 각도
  const [angle, setAngle] = useState(45)

  // 서버로부터 받은 명령 처리 결과
  const [status, setStatus] = useState('')

  // 컴포넌트가 마운트될 때 WebSocket 연결 생성
  useEffect(() => {
    const ws = new WebSocket('ws://127.0.0.1:8765')

    socket.current = ws

    // 서버 연결 성공
    ws.onopen = () => setConnected(true)

    // 서버 연결 종료
    ws.onclose = () => setConnected(false)

    // 통신 오류 발생
    ws.onerror = () => setConnected(false)

    // Isaac Sim에서 반환한 메시지 수신
    ws.onmessage = (event) => {
      // JSON 문자열을 JavaScript 객체로 변환
      const data = JSON.parse(event.data)

      // 명령 성공 여부 및 설정된 목표 각도 표시
      setStatus(
        data.status === 'ok'
          ? `Applied target: ${data.angle}°`
          : data.message
      )
    }

    // 컴포넌트 제거 시 WebSocket 연결 종료
    return () => ws.close()
  }, [])

  // 사용자 입력에 따른 관절 제어 명령 전송
  const moveJoint = (value: number) => {
    // 화면에 표시되는 목표 각도 업데이트
    setAngle(value)

    // WebSocket이 연결된 경우에만 명령 전송
    if (socket.current?.readyState === WebSocket.OPEN) {
      // 각도 데이터를 JSON 문자열로 변환하여 전송
      socket.current.send(
        JSON.stringify({ angle: value })
      )
    }
  }

  return (
    <main className="controller">
      <h1>Humanoid Motion Controller</h1>
      <p>Unitree G1 · Isaac Sim</p>

      {/* WebSocket 연결 상태 표시 */}
      <div className={connected ? 'online' : 'offline'}>
        {connected ? '● Connected' : '● Disconnected'}
      </div>

      {/* 오른쪽 팔꿈치 관절 제어 영역 */}
      <section className="joint-card">
        <h2>Right Elbow</h2>

        {/* 현재 설정된 목표 각도 표시 */}
        <div className="angle">{angle}°</div>

        {/* 슬라이더를 이용한 목표 각도 입력 */}
        <input
          type="range"
          min={0}
          max={90}
          step={1}
          value={angle}
          disabled={!connected}
          onChange={(e) => moveJoint(Number(e.target.value))}
        />

        <div className="range-labels">
          <span>0°</span>
          <span>90°</span>
        </div>

        {/* 테스트 기준 각도인 45도로 복귀 */}
        <button
          disabled={!connected}
          onClick={() => moveJoint(45)}
        >
          Reset Position
        </button>

        {/* 서버의 명령 처리 결과 표시 */}
        <p>{status}</p>
      </section>
    </main>
  )
}

export default App