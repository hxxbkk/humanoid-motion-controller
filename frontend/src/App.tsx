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
  actual: number | null
  error: number | null
  velocity: number | null
  drive?: DriveSettings
}

interface DriveSettings {
  type: string
  stiffness: number | null
  damping: number | null
  maxForce: number | null
  maxForceUnlimited: boolean
}

interface JointFeedback {
  name: string
  target: number
  actual: number
  error: number
  velocity: number
}

interface FeedbackSample {
  timestamp: number
  target: number
  actual: number
  error: number
  velocity: number
}

interface PerformanceTracker {
  lastTarget: number
  changing: boolean
  tracking: boolean
  stableSamples: number
  startTime: number
  startActual: number
  finalTarget: number
  maximumActual: number
  minimumActual: number
  settledSamples: number
  settledWindowStart: number
}

interface MotionPerformance {
  overshoot: number | null
  settlingTime: number
  finalError: number
  target: number
}

type FeedbackKey =
  | 'target'
  | 'actual'
  | 'error'
  | 'velocity'

interface ChartSeries {
  key: FeedbackKey
  label: string
  color: string
}

type ControllerState =
  | 'IDLE'
  | 'MOTION_RUNNING'
  | 'RETURNING_HOME'
  | 'STOPPED'
  | 'ERROR'

type DemoMotion = 'wave' | 'raiseArms' | 'torsoRotation' | 'home'

const DEMO_MOTIONS: Record<
  DemoMotion,
  { label: string; src: string }
> = {
  wave: {
    label: 'Wave',
    src: '/demo-wave.webm',
  },
  raiseArms: {
    label: 'Raise Arms',
    src: '/demo-raise-arms.webm',
  },
  torsoRotation: {
    label: 'Torso Rotation',
    src: '/demo-torso-rotation.webm',
  },
  home: {
    label: 'Home Pose',
    src: '/demo-home.webm',
  },
}

const MAX_FEEDBACK_SAMPLES = 120
const TARGET_CHANGE_EPSILON = 0.05
const STABLE_TARGET_SAMPLES = 2
const SETTLING_TOLERANCE = 1.0
const SETTLING_CONFIRM_SAMPLES = 5
const MINIMUM_STEP_SIZE = 0.5
const APP_MODE = new URLSearchParams(window.location.search).get(
  'mode'
) ?? import.meta.env.VITE_APP_MODE ?? (
  import.meta.env.PROD ? 'demo' : 'live'
)
const IS_DEMO_MODE = APP_MODE === 'demo'

function updatePerformanceTracker(
  trackers: Record<string, PerformanceTracker>,
  feedback: JointFeedback,
  timestamp: number
): MotionPerformance | null {
  const tracker = trackers[feedback.name]

  if (!tracker) {
    trackers[feedback.name] = {
      lastTarget: feedback.target,
      changing: false,
      tracking: false,
      stableSamples: 0,
      startTime: timestamp,
      startActual: feedback.actual,
      finalTarget: feedback.target,
      maximumActual: feedback.actual,
      minimumActual: feedback.actual,
      settledSamples: 0,
      settledWindowStart: 0,
    }

    return null
  }

  const targetChanged =
    Math.abs(feedback.target - tracker.lastTarget) >
    TARGET_CHANGE_EPSILON

  if (targetChanged) {
    if (!tracker.changing) {
      tracker.startTime = timestamp
      tracker.startActual = feedback.actual
      tracker.maximumActual = feedback.actual
      tracker.minimumActual = feedback.actual
    }

    tracker.changing = true
    tracker.tracking = false
    tracker.stableSamples = 0
    tracker.settledSamples = 0
    tracker.settledWindowStart = 0
    tracker.lastTarget = feedback.target
  } else if (tracker.changing) {
    tracker.stableSamples += 1

    if (tracker.stableSamples >= STABLE_TARGET_SAMPLES) {
      tracker.changing = false
      tracker.tracking = true
      tracker.finalTarget = feedback.target
      tracker.settledSamples = 0
      tracker.settledWindowStart = 0
    }
  }

  if (!tracker.changing && !tracker.tracking) {
    return null
  }

  tracker.maximumActual = Math.max(
    tracker.maximumActual,
    feedback.actual
  )
  tracker.minimumActual = Math.min(
    tracker.minimumActual,
    feedback.actual
  )

  if (!tracker.tracking) return null

  if (Math.abs(feedback.error) <= SETTLING_TOLERANCE) {
    if (tracker.settledSamples === 0) {
      tracker.settledWindowStart = timestamp
    }

    tracker.settledSamples += 1
  } else {
    tracker.settledSamples = 0
    tracker.settledWindowStart = 0
  }

  if (tracker.settledSamples < SETTLING_CONFIRM_SAMPLES) {
    return null
  }

  const stepSize = tracker.finalTarget - tracker.startActual
  let overshoot: number | null = null

  if (Math.abs(stepSize) >= MINIMUM_STEP_SIZE) {
    const beyondTarget = stepSize > 0
      ? Math.max(0, tracker.maximumActual - tracker.finalTarget)
      : Math.max(0, tracker.finalTarget - tracker.minimumActual)

    overshoot = (beyondTarget / Math.abs(stepSize)) * 100
  }

  tracker.tracking = false

  return {
    overshoot,
    settlingTime:
      (tracker.settledWindowStart - tracker.startTime) / 1000,
    finalError: Math.abs(feedback.error),
    target: tracker.finalTarget,
  }
}

interface FeedbackChartProps {
  title: string
  unit: string
  samples: FeedbackSample[]
  series: ChartSeries[]
}

function FeedbackChart({
  title,
  unit,
  samples,
  series,
}: FeedbackChartProps) {
  const width = 600
  const height = 190
  const padding = {
    top: 16,
    right: 16,
    bottom: 24,
    left: 48,
  }

  const values = samples.flatMap((sample) =>
    series.map((item) => sample[item.key])
  )

  let minimum = values.length ? Math.min(...values) : -1
  let maximum = values.length ? Math.max(...values) : 1

  if (minimum === maximum) {
    minimum -= 1
    maximum += 1
  } else {
    const margin = (maximum - minimum) * 0.12
    minimum -= margin
    maximum += margin
  }

  const plotWidth = width - padding.left - padding.right
  const plotHeight = height - padding.top - padding.bottom
  const range = maximum - minimum

  const x = (index: number) => {
    if (samples.length <= 1) return padding.left

    return (
      padding.left +
      (index / (samples.length - 1)) * plotWidth
    )
  }

  const y = (value: number) => {
    return (
      padding.top +
      ((maximum - value) / range) * plotHeight
    )
  }

  const zeroY = minimum <= 0 && maximum >= 0
    ? y(0)
    : null

  return (
    <section className="chart-card">
      <div className="chart-card-header">
        <h3>{title}</h3>

        <div className="chart-legend">
          {series.map((item) => (
            <span key={item.key}>
              <i style={{ background: item.color }} />
              {item.label}
            </span>
          ))}
        </div>
      </div>

      {samples.length === 0 ? (
        <div className="chart-empty">
          Waiting for joint feedback...
        </div>
      ) : (
        <svg
          className="feedback-chart"
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label={`${title} real-time chart`}
        >
          <line
            className="chart-grid-line"
            x1={padding.left}
            x2={width - padding.right}
            y1={padding.top}
            y2={padding.top}
          />
          <line
            className="chart-grid-line"
            x1={padding.left}
            x2={width - padding.right}
            y1={height - padding.bottom}
            y2={height - padding.bottom}
          />

          {zeroY !== null && (
            <line
              className="chart-zero-line"
              x1={padding.left}
              x2={width - padding.right}
              y1={zeroY}
              y2={zeroY}
            />
          )}

          <text
            className="chart-axis-label"
            x={padding.left - 8}
            y={padding.top + 4}
            textAnchor="end"
          >
            {maximum.toFixed(1)}{unit}
          </text>
          <text
            className="chart-axis-label"
            x={padding.left - 8}
            y={height - padding.bottom + 4}
            textAnchor="end"
          >
            {minimum.toFixed(1)}{unit}
          </text>

          {series.map((item) => (
            <polyline
              key={item.key}
              fill="none"
              stroke={item.color}
              strokeWidth="2.5"
              strokeLinejoin="round"
              strokeLinecap="round"
              points={samples
                .map(
                  (sample, index) =>
                    `${x(index)},${y(sample[item.key])}`
                )
                .join(' ')}
            />
          ))}
        </svg>
      )}
    </section>
  )
}

function App() {
  // WebSocket 연결 객체 유지
  const socket = useRef<WebSocket | null>(null)
  const demoVideo = useRef<HTMLVideoElement | null>(null)
  const performanceTrackers = useRef<
    Record<string, PerformanceTracker>
  >({})

  // 연결 상태 및 관절 정보 관리
  const [connected, setConnected] = useState(false)
  const [joints, setJoints] = useState<Joint[]>([])
  const [status, setStatus] = useState(
    IS_DEMO_MODE ? 'Recorded Isaac Sim demonstration' : ''
  )
  const [selectedJoint, setSelectedJoint] = useState('')
  const [feedbackHistory, setFeedbackHistory] = useState<
    Record<string, FeedbackSample[]>
  >({})
  const [performanceByJoint, setPerformanceByJoint] = useState<
    Record<string, MotionPerformance>
  >({})
  const [viewportFrame, setViewportFrame] = useState('')
  const [demoMotion, setDemoMotion] =
    useState<DemoMotion>('wave')
  const [demoPlaybackKey, setDemoPlaybackKey] = useState(0)

  // 자동 모션 실행 상태
  const [isMoving, setIsMoving] = useState(false)
  const [controllerState, setControllerState] =
    useState<ControllerState>('IDLE')

  // 자동 모션 실행 전에 선택하는 속도
  const [motionSpeed, setMotionSpeed] = useState(1.0)

  const playDemoMotion = (motion: DemoMotion) => {
    const demo = DEMO_MOTIONS[motion]

    setDemoMotion(motion)
    setDemoPlaybackKey((key) => key + 1)
    setIsMoving(true)
    setControllerState('MOTION_RUNNING')
    setStatus(`Playing ${demo.label} demonstration`)
  }

  const finishDemoMotion = () => {
    setIsMoving(false)
    setControllerState('IDLE')
    setStatus(`${DEMO_MOTIONS[demoMotion].label} demonstration complete`)
  }

  // Isaac Sim WebSocket 서버 연결
  useEffect(() => {
    if (IS_DEMO_MODE) {
      return
    }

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
      setControllerState('STOPPED')
      setStatus('Connection closed')
    }

    // 통신 오류 처리
    ws.onerror = () => {
      if (!active) return

      setConnected(false)
      setIsMoving(false)
      setControllerState('STOPPED')
      setStatus('Connection error')
    }

    // Isaac Sim에서 전달한 메시지 처리
    ws.onmessage = (event) => {
      if (!active) return

      const data = JSON.parse(event.data)

      // 전체 관절 정보 수신
      if (data.type === 'joint_list') {
        const nextJoints = data.joints.map((joint: Joint) => ({
          ...joint,
          actual: joint.actual ?? null,
          error: joint.error ?? null,
          velocity: joint.velocity ?? null,
        }))

        setJoints(nextJoints)
        setSelectedJoint((prev) => {
          const selectionExists = nextJoints.some(
            (joint: Joint) => joint.name === prev
          )

          if (selectionExists) return prev

          return (
            nextJoints.find(
              (joint: Joint) =>
                joint.name === 'right_elbow_pitch_joint'
            )?.name ?? nextJoints[0]?.name ?? ''
          )
        })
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

      // Isaac Sim Articulation에서 읽은 실제 관절 상태
      if (data.type === 'joint_feedback') {
        const timestamp = Date.now()
        const performanceUpdates: Record<
          string,
          MotionPerformance
        > = {}
        const feedbackByName = new Map<string, JointFeedback>(
          data.joints.map((feedback: JointFeedback) => [
            feedback.name,
            feedback,
          ])
        )

        setJoints((prev) =>
          prev.map((joint) => {
            const feedback = feedbackByName.get(joint.name)

            return feedback
              ? { ...joint, ...feedback }
              : joint
          })
        )

        data.joints.forEach((feedback: JointFeedback) => {
          const result = updatePerformanceTracker(
            performanceTrackers.current,
            feedback,
            timestamp
          )

          if (result) {
            performanceUpdates[feedback.name] = result
          }
        })

        if (Object.keys(performanceUpdates).length > 0) {
          setPerformanceByJoint((prev) => ({
            ...prev,
            ...performanceUpdates,
          }))
        }

        setFeedbackHistory((prev) => {
          const next = { ...prev }

          data.joints.forEach((feedback: JointFeedback) => {
            const samples = prev[feedback.name] ?? []

            next[feedback.name] = [
              ...samples,
              {
                timestamp,
                target: feedback.target,
                actual: feedback.actual,
                error: feedback.error,
                velocity: feedback.velocity,
              },
            ].slice(-MAX_FEEDBACK_SAMPLES)
          })

          return next
        })
      }

      // 자동 모션 실행 상태 수신
      if (data.type === 'motion_status') {
        setIsMoving(data.running)
        setControllerState(
          data.state ??
            (data.running ? 'MOTION_RUNNING' : 'IDLE')
        )
        setStatus(data.message)
      }

      // Isaac Sim의 현재 뷰포트 미리보기 프레임
      if (data.type === 'viewport_frame') {
        setViewportFrame(data.image)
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
      isMoving ||
      controllerState === 'ERROR'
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
    if (IS_DEMO_MODE) {
      playDemoMotion('home')
      return
    }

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
    if (IS_DEMO_MODE) {
      playDemoMotion('wave')
      return
    }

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
    if (IS_DEMO_MODE) {
      playDemoMotion('raiseArms')
      return
    }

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
    if (IS_DEMO_MODE) {
      playDemoMotion('torsoRotation')
      return
    }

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

  // 현재 자동 모션을 즉시 중단하고 마지막 목표 자세 유지
  const stopMotion = () => {
    if (IS_DEMO_MODE) {
      demoVideo.current?.pause()
      setIsMoving(false)
      setControllerState('STOPPED')
      setStatus('Demo playback stopped')
      return
    }

    if (
      socket.current?.readyState === WebSocket.OPEN &&
      isMoving
    ) {
      socket.current.send(
        JSON.stringify({ type: 'stop_motion' })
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

  const formatFeedback = (
    value: number | null,
    unit: string
  ) => {
    return value === null ? '—' : `${value.toFixed(1)}${unit}`
  }

  const formatJointOption = (name: string) => {
    return name
      .replace(/_joint$/, '')
      .replace(/_/g, ' ')
      .replace(/\b\w/g, (letter) => letter.toUpperCase())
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

  const canRunPreset =
    IS_DEMO_MODE || (
      connected &&
      !isMoving &&
      joints.length > 0 &&
      controllerState !== 'ERROR'
    )

  const canReturnHome =
    IS_DEMO_MODE || (
      connected && !isMoving && joints.length > 0
    )

  const canUseManualControl =
    connected &&
    !isMoving &&
    controllerState !== 'ERROR'

  const selectedSamples =
    feedbackHistory[selectedJoint] ?? []

  const selectedJointInfo = joints.find(
    (joint) => joint.name === selectedJoint
  )

  const selectedPerformance = performanceByJoint[selectedJoint]

  const formatDriveValue = (value: number | null) => {
    if (value === null) return '—'

    return value.toLocaleString(undefined, {
      maximumFractionDigits: 2,
    })
  }

  return (
    <main className="controller">

      {/* 프로젝트 제목 및 연결 상태 */}
      <header className="header">
        <div>
          <h1>Humanoid Motion Controller</h1>
          <p>Unitree G1 · Isaac Sim</p>
        </div>

        <div
          className={
            IS_DEMO_MODE
              ? 'demo-status'
              : connected
                ? 'online'
                : 'offline'
          }
        >
          {IS_DEMO_MODE
            ? '● Demo Mode'
            : connected
              ? '● Connected'
              : '● Disconnected'}
        </div>
      </header>

      {/* 배포 환경에서는 녹화 영상, 로컬에서는 제어 연결 안내 */}
      <section className="simulation-viewer">
        {IS_DEMO_MODE ? (
          <video
            key={`${demoMotion}-${demoPlaybackKey}`}
            ref={demoVideo}
            src={DEMO_MOTIONS[demoMotion].src}
            autoPlay={demoPlaybackKey > 0}
            muted
            playsInline
            controls
            onEnded={finishDemoMotion}
          />
        ) : (
          viewportFrame ? (
            <img
              src={viewportFrame}
              alt="Live Isaac Sim viewport"
            />
          ) : (
            <div className="live-viewer-placeholder">
              <strong>Waiting for Isaac Sim Viewport</strong>
              <span>
                Start or restart the controller in Isaac Sim.
              </span>
            </div>
          )
        )}

        <div className="viewer-footer">
          <span>
            {IS_DEMO_MODE
              ? `● ${DEMO_MOTIONS[demoMotion].label} Demo`
              : connected
                ? '● Live Controller'
                : '● Waiting for Isaac Sim'}
          </span>
          <small>
            {IS_DEMO_MODE
              ? 'Recorded simulation'
              : 'WebSocket control'}
          </small>
        </div>
      </section>

      {/* 자동 모션 제어 영역 */}
      <section className="motion-panel">
        <h2>Motion Presets</h2>

        <div
          className={`controller-state state-${controllerState.toLowerCase()}`}
        >
          <span>Controller State</span>
          <strong>{controllerState}</strong>
        </div>

        <div className="motion-speed">
          <label htmlFor="motion-speed">Motion Speed</label>

          <select
            id="motion-speed"
            value={motionSpeed}
            disabled={IS_DEMO_MODE || !connected || isMoving}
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
            disabled={!canRunPreset}
            onClick={playWave}
          >
            👋 Wave
          </button>

          <button
            disabled={!canRunPreset}
            onClick={playRaiseArms}
          >
            Raise Arms
          </button>

          <button
            disabled={!canRunPreset}
            onClick={playTorsoRotation}
          >
            Torso Rotation
          </button>

          <button
            disabled={!canReturnHome}
            onClick={returnHome}
          >
            Home Pose
          </button>
        </div>

        <button
          className="stop-motion"
          disabled={
            IS_DEMO_MODE
              ? !isMoving
              : !connected || !isMoving
          }
          onClick={stopMotion}
        >
          Stop Motion
        </button>

        {/* 현재 모션 실행 상태 */}
        <p>
          {IS_DEMO_MODE
            ? isMoving
              ? `Playing ${DEMO_MOTIONS[demoMotion].label} demo...`
              : controllerState === 'STOPPED'
                ? 'Demo playback stopped'
                : 'Choose a motion to play its recorded demo'
            : !connected
            ? 'Disconnected'
            : isMoving
              ? 'Motion Running...'
              : controllerState === 'STOPPED'
                ? 'Stopped · Manual control available'
                : controllerState === 'ERROR'
                  ? 'Error · Use Home Pose to recover'
                  : 'Ready'}
        </p>
      </section>

      <details className="advanced-control">
        <summary>
          <span>⚙ Advanced Joint Control</span>
          <small>
            {IS_DEMO_MODE
              ? 'Local Live Mode'
              : `${joints.length} joints`}
          </small>
        </summary>

        <div className="advanced-content">
          <div className="toolbar">
            <span>Upper Body · {joints.length} Joints</span>
            <strong>{controllerState}</strong>
          </div>

      {/* 선택한 관절의 최근 실시간 피드백 그래프 */}
      <section className="feedback-panel">
        <div className="feedback-panel-header">
          <div>
            <h2>Joint Feedback</h2>
            <p>
              Recent 12 seconds · 10 Hz · 120 sample limit
            </p>
          </div>

          <label>
            <span>Joint</span>
            <select
              value={selectedJoint}
              disabled={joints.length === 0}
              onChange={(event) =>
                setSelectedJoint(event.target.value)
              }
            >
              {joints.map((joint) => (
                <option key={joint.name} value={joint.name}>
                  {formatJointOption(joint.name)}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="drive-summary">
          <div>
            <span>Drive Type</span>
            <strong>
              {selectedJointInfo?.drive?.type ?? '—'}
            </strong>
          </div>

          <div>
            <span>Stiffness</span>
            <strong>
              {formatDriveValue(
                selectedJointInfo?.drive?.stiffness ?? null
              )}
            </strong>
          </div>

          <div>
            <span>Damping</span>
            <strong>
              {formatDriveValue(
                selectedJointInfo?.drive?.damping ?? null
              )}
            </strong>
          </div>

          <div>
            <span>Force Limit</span>
            <strong>
              {selectedJointInfo?.drive?.maxForceUnlimited
                ? 'Unlimited'
                : formatDriveValue(
                    selectedJointInfo?.drive?.maxForce ?? null
                  )}
            </strong>
          </div>
        </div>

        <div className="performance-header">
          <h3>Motion Performance</h3>

          <span>
            {selectedPerformance
              ? `Target ${selectedPerformance.target.toFixed(1)}°`
              : '±1° · 0.5s settling rule'}
          </span>
        </div>

        <div className="performance-summary">
          <div>
            <span>Overshoot</span>
            <strong>
              {!selectedPerformance
                ? '—'
                : selectedPerformance.overshoot === null
                  ? 'N/A'
                  : `${selectedPerformance.overshoot.toFixed(1)}%`}
            </strong>
          </div>

          <div>
            <span>Settling Time</span>
            <strong>
              {selectedPerformance
                ? `${selectedPerformance.settlingTime.toFixed(2)}s`
                : '—'}
            </strong>
          </div>

          <div>
            <span>Final Error</span>
            <strong>
              {selectedPerformance
                ? `${selectedPerformance.finalError.toFixed(2)}°`
                : '—'}
            </strong>
          </div>

        </div>

        <div className="chart-grid">
          <FeedbackChart
            title="Position"
            unit="°"
            samples={selectedSamples}
            series={[
              {
                key: 'target',
                label: 'Target',
                color: '#60a5fa',
              },
              {
                key: 'actual',
                label: 'Actual',
                color: '#4ade80',
              },
            ]}
          />

          <FeedbackChart
            title="Position Error"
            unit="°"
            samples={selectedSamples}
            series={[
              {
                key: 'error',
                label: 'Error',
                color: '#fbbf24',
              },
            ]}
          />

          <FeedbackChart
            title="Joint Velocity"
            unit="°/s"
            samples={selectedSamples}
            series={[
              {
                key: 'velocity',
                label: 'Velocity',
                color: '#c084fc',
              },
            ]}
          />
        </div>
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
                </div>

                <div className="joint-feedback">
                  <div>
                    <span>Target</span>
                    <strong>{joint.target.toFixed(1)}°</strong>
                  </div>

                  <div>
                    <span>Actual</span>
                    <strong>
                      {formatFeedback(joint.actual, '°')}
                    </strong>
                  </div>

                  <div>
                    <span>Error</span>
                    <strong className="error-value">
                      {formatFeedback(joint.error, '°')}
                    </strong>
                  </div>

                  <div>
                    <span>Velocity</span>
                    <strong>
                      {formatFeedback(joint.velocity, '°/s')}
                    </strong>
                  </div>
                </div>

                {/* 자동 모션 실행 중에는 수동 제어 제한 */}
                <input
                  type="range"
                  min={joint.min}
                  max={joint.max}
                  step={0.1}
                  value={joint.target}
                  disabled={!canUseManualControl}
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
        </div>
      </details>

      {/* 서버에서 전달받은 처리 결과 */}
      <p className="status">{status}</p>
    </main>
  )
}

export default App
