import { useCallback, useEffect, useRef, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import * as THREE from 'three'
import { CameraRig } from './components/CameraRig'
import { DuoShowVfx } from './components/DuoShowVfx'
import { HudControls } from './components/HudControls'
import { getColorLuminance, LightingRig } from './components/LightingRig'
import { RobotSlot } from './components/RobotSlot'
import { StageFloor } from './components/StageFloor'
import { loadMocapFile } from './utils/mocapRetarget'
import { SpatialBgmEngine } from './utils/spatialBgm'
import type {
  ActiveRoleTab,
  CameraPreset,
  HeadMaskId,
  LightingMode,
  MaterialConfig,
  ModelSource,
  MotionState,
  RobotSlotId,
  WheeledForm,
} from './types'

const AUTO_MODEL_PATHS: Record<RobotSlotId, string> = {
  humanoid: '/models/robot_humanoid.glb',
  wheeled: '/models/robot_wheeled.glb',
}

async function modelExists(url: string): Promise<boolean> {
  try {
    const res = await fetch(url, { method: 'HEAD' })
    const contentType = res.headers.get('content-type') ?? ''
    // Guard against Vite SPA fallback returning 200 OK text/html for missing files
    return res.ok && !contentType.includes('text/html')
  } catch {
    return false
  }
}

export default function App() {
  const [lightingMode, setLightingMode] = useState<LightingMode>('cyber')
  const [studioBg, setStudioBg] = useState<string>('#4b5563')
  const [activeTab, setActiveTab] = useState<ActiveRoleTab>('duo')
  const [stageRoam, setStageRoam] = useState<boolean>(true)
  const [cameraPreset, setCameraPreset] = useState<CameraPreset>('both')
  const [resetSignal, setResetSignal] = useState(0)
  const [panelOpen, setPanelOpen] = useState(false)
  const [headMask, setHeadMask] = useState<HeadMaskId>('default')
  const [headMaskReplay, setHeadMaskReplay] = useState(0)
  const [bgmEnabled, setBgmEnabled] = useState(true)
  const [bgmPlaying, setBgmPlaying] = useState(false)
  const bgmEngineRef = useRef<SpatialBgmEngine | null>(null)

  const handleSelectHeadMask = useCallback((nextMask: HeadMaskId) => {
    setHeadMask((prev) => {
      if (prev === nextMask) {
        setHeadMaskReplay((n) => n + 1)
      }
      return nextMask
    })
  }, [])

  const [materialConfig, setMaterialConfig] = useState<MaterialConfig>({
    surfaceSheen: 0.15,
    wetness: 0.78,
    emissiveBoost: 2.6,
    autoEnhanceGlb: true,
  })

  const [models, setModels] = useState<Record<RobotSlotId, ModelSource>>({
    humanoid: { url: null, fileName: null, isObjectUrl: false },
    wheeled: { url: null, fileName: null, isObjectUrl: false },
  })

  const [isDragging, setIsDragging] = useState(false)
  const [pendingDropFile, setPendingDropFile] = useState<File | null>(null)

  const [motion, setMotion] = useState<MotionState>({
    activeClip: 'Idle',
    isPlaying: true,
    speed: 1.0,
    customClipName: null,
    vfxEnabled: true,
  })
  const [availableClips, setAvailableClips] = useState<string[]>([])
  const [wheeledClip, setWheeledClip] = useState<string | null>('Idle')
  const [wheeledForm, setWheeledForm] = useState<WheeledForm>('biped')
  const [wheeledTransitioning, setWheeledTransitioning] = useState(false)
  const [wheeledAvailableClips, setWheeledAvailableClips] = useState<string[]>([])
  const [duoShowActive, setDuoShowActive] = useState(false)
  const [syncSignal, setSyncSignal] = useState(0)
  const [customClip, setCustomClip] = useState<THREE.AnimationClip | null>(null)
  const [mocapError, setMocapError] = useState<string | null>(null)
  const [humanoidRoot, setHumanoidRoot] = useState<THREE.Object3D | null>(null)
  const [wheeledRoot, setWheeledRoot] = useState<THREE.Object3D | null>(null)
  const humanoidRootRef = useRef<THREE.Object3D | null>(null)
  const humanoidPosRef = useRef<THREE.Vector3>(new THREE.Vector3(-1.05, 0, 0))
  const wheeledPosRef = useRef<THREE.Vector3>(new THREE.Vector3(1.05, 0, 0))
  const duoPhaseRef = useRef<number>(0)
  const duoTimeRef = useRef<number>(0)

  const handleHumanoidClipsLoaded = useCallback((clips: string[]) => {
    setAvailableClips(clips)
    setMotion((prev) => {
      if (prev.activeClip && !clips.includes(prev.activeClip) && prev.activeClip !== prev.customClipName) {
        return { ...prev, activeClip: clips.includes('Idle') ? 'Idle' : clips[0] ?? null }
      }
      return prev
    })
  }, [])

  const handleWheeledClipsLoaded = useCallback((clips: string[]) => {
    setWheeledAvailableClips(clips)
    setWheeledClip((prev) => (prev && clips.includes(prev) ? prev : clips.includes('Idle') ? 'Idle' : null))
  }, [])

  const handleHumanoidRootReady = useCallback((root: THREE.Object3D | null) => {
    humanoidRootRef.current = root
    setHumanoidRoot(root)
  }, [])

  const handleWheeledRootReady = useCallback((root: THREE.Object3D | null) => {
    setWheeledRoot(root)
  }, [])

  const handleSelectRoleTab = useCallback((tab: ActiveRoleTab) => {
    setActiveTab(tab)
    setCameraPreset(tab === 'duo' ? 'both' : tab)
  }, [])

  const handleStartDuoShow = useCallback(() => {
    setActiveTab('duo')
    setDuoShowActive(true)
    setCameraPreset('both')
    setWheeledForm('biped')
    setWheeledTransitioning(false)
    duoPhaseRef.current = 0
    duoTimeRef.current = 0
    setMotion((prev) => ({ ...prev, activeClip: 'DuoShow', isPlaying: true }))
    setWheeledClip('DuoShow')
    setSyncSignal((n) => n + 1)
  }, [])

  const handleStopDuoShow = useCallback(() => {
    setDuoShowActive(false)
    setWheeledForm('biped')
    setWheeledTransitioning(false)
    setMotion((prev) => ({ ...prev, activeClip: 'Idle', isPlaying: true }))
    setWheeledClip('Idle')
  }, [])

  const handleDualIdle = useCallback(() => {
    setDuoShowActive(false)
    setWheeledForm('biped')
    setWheeledTransitioning(false)
    setMotion((prev) => ({ ...prev, activeClip: 'Idle', isPlaying: true }))
    setWheeledClip('Idle')
  }, [])

  const handleDualPatrol = useCallback(() => {
    setDuoShowActive(false)
    setStageRoam(true)
    setWheeledTransitioning(false)
    setMotion((prev) => ({
      ...prev,
      activeClip: availableClips.includes('Walk') ? 'Walk' : 'Idle',
      isPlaying: true,
    }))
    if (wheeledForm === 'car' && wheeledAvailableClips.includes('CarCruise')) {
      setWheeledClip('CarCruise')
    } else if (wheeledForm === 'dog' && wheeledAvailableClips.includes('DogTrot')) {
      setWheeledClip('DogTrot')
    } else if (wheeledAvailableClips.includes('SpinDrift')) {
      setWheeledForm('biped')
      setWheeledClip('SpinDrift')
    } else {
      setWheeledClip('Idle')
    }
  }, [availableClips, wheeledAvailableClips, wheeledForm])

  const handleHumanoidClipFinished = useCallback((clipName: string) => {
    if (clipName === 'DuoShow') {
      setDuoShowActive(false)
      setWheeledForm('biped')
      setWheeledTransitioning(false)
      setMotion((prev) => ({ ...prev, activeClip: 'Idle', isPlaying: true }))
      setWheeledClip('Idle')
    }
  }, [])

  const handleSelectWheeledForm = useCallback(
    (nextForm: WheeledForm) => {
      if (duoShowActive) {
        setDuoShowActive(false)
        setMotion((prev) => ({ ...prev, activeClip: 'Idle', isPlaying: true }))
      }
      if (nextForm === wheeledForm && !wheeledTransitioning) {
        setWheeledClip(nextForm === 'car' ? 'CarIdle' : nextForm === 'dog' ? 'DogIdle' : 'Idle')
        return
      }

      let transitionClip = 'ToBiped'
      if (wheeledForm === 'biped' && nextForm === 'dog') transitionClip = 'ToDog'
      else if (wheeledForm === 'biped' && nextForm === 'car') transitionClip = 'ToCar'
      else if (wheeledForm === 'dog' && nextForm === 'biped') transitionClip = 'ToBiped'
      else if (wheeledForm === 'dog' && nextForm === 'car') transitionClip = 'DogToCar'
      else if (wheeledForm === 'car' && nextForm === 'biped') transitionClip = 'CarToBiped'
      else if (wheeledForm === 'car' && nextForm === 'dog') transitionClip = 'CarToDog'

      setWheeledForm(nextForm)
      setWheeledTransitioning(true)
      setWheeledClip(transitionClip)
      setMotion((prev) => ({ ...prev, isPlaying: true }))
    },
    [duoShowActive, wheeledForm, wheeledTransitioning]
  )

  const handleWheeledClipFinished = useCallback((clipName: string) => {
    if (clipName === 'ToDog' || clipName === 'CarToDog') {
      setWheeledTransitioning(false)
      setWheeledClip('DogIdle')
    } else if (clipName === 'ToCar' || clipName === 'DogToCar') {
      setWheeledTransitioning(false)
      setWheeledClip('CarIdle')
    } else if (clipName === 'ToBiped' || clipName === 'CarToBiped') {
      setWheeledTransitioning(false)
      setWheeledClip('Idle')
    } else if (clipName === 'DuoShow') {
      setDuoShowActive(false)
      setWheeledForm('biped')
      setWheeledTransitioning(false)
      setMotion((prev) => ({ ...prev, activeClip: 'Idle', isPlaying: true }))
      setWheeledClip('Idle')
    }
  }, [])

  const handleLoadMocapFile = useCallback(async (file: File) => {
    setMocapError(null)
    if (!humanoidRootRef.current) {
      setMocapError('人形机器人模型尚未加载完成。')
      return
    }
    try {
      const clip = await loadMocapFile(file, humanoidRootRef.current)
      setCustomClip(clip)
      setMotion((prev) => ({
        ...prev,
        activeClip: clip.name,
        customClipName: clip.name,
        isPlaying: true,
      }))
    } catch (err) {
      setMocapError(err instanceof Error ? err.message : '动捕文件解析失败。')
    }
  }, [])

  const handleClearCustomClip = useCallback(() => {
    setCustomClip(null)
    setMocapError(null)
    setMotion((prev) => ({
      ...prev,
      customClipName: null,
      activeClip:
        prev.activeClip === prev.customClipName
          ? availableClips.includes('Idle')
            ? 'Idle'
            : null
          : prev.activeClip,
    }))
  }, [availableClips])

  // Initialize procedural sci-fi spatial BGM engine (StrictMode-safe)
  useEffect(() => {
    const engine = new SpatialBgmEngine()
    bgmEngineRef.current = engine
    return () => {
      engine.dispose()
      bgmEngineRef.current = null
    }
  }, [])

  // Adapt BGM filter & shimmer mood to lighting preset and DuoShow state
  useEffect(() => {
    bgmEngineRef.current?.setSceneMood(lightingMode, duoShowActive)
  }, [lightingMode, duoShowActive])

  // Unlock Web Audio playback on first user interaction when BGM is enabled
  useEffect(() => {
    if (!bgmEnabled || bgmPlaying) return

    const unlock = (event: Event) => {
      const target = event.target as Element | null
      if (target?.closest('[data-bgm-toggle]')) return
      const engine = bgmEngineRef.current
      if (!engine) return
      void engine.start().then((ok) => {
        if (ok) setBgmPlaying(true)
      })
    }

    window.addEventListener('pointerdown', unlock, { passive: true })
    window.addEventListener('keydown', unlock, { passive: true })
    return () => {
      window.removeEventListener('pointerdown', unlock)
      window.removeEventListener('keydown', unlock)
    }
  }, [bgmEnabled, bgmPlaying])

  const handleToggleBgm = useCallback(async () => {
    const engine = bgmEngineRef.current
    if (!engine) return
    if (!bgmPlaying) {
      setBgmEnabled(true)
      const ok = await engine.start()
      engine.setMuted(false)
      setBgmPlaying(ok)
    } else {
      setBgmEnabled(false)
      engine.setMuted(true)
      setBgmPlaying(false)
    }
  }, [bgmPlaying])

  // Keep <meta name="color-scheme"> synchronized with lighting mode & studio backdrop contrast
  useEffect(() => {
    const meta = document.querySelector<HTMLMetaElement>('meta[name="color-scheme"]')
    if (meta) {
      if (lightingMode === 'cyber') {
        meta.content = 'dark'
      } else {
        meta.content = getColorLuminance(studioBg) < 0.36 ? 'dark' : 'light'
      }
    }
  }, [lightingMode, studioBg])

  // Auto-detect pre-placed .glb files in public/models/
  useEffect(() => {
    let active = true
    ;(async () => {
      const [hasHumanoid, hasWheeled] = await Promise.all([
        modelExists(AUTO_MODEL_PATHS.humanoid),
        modelExists(AUTO_MODEL_PATHS.wheeled),
      ])
      if (!active) return
      setModels((prev) => ({
        humanoid:
          !prev.humanoid.url && hasHumanoid
            ? {
                url: AUTO_MODEL_PATHS.humanoid,
                fileName: 'robot_humanoid.glb',
                isObjectUrl: false,
              }
            : prev.humanoid,
        wheeled:
          !prev.wheeled.url && hasWheeled
            ? {
                url: AUTO_MODEL_PATHS.wheeled,
                fileName: 'robot_wheeled.glb',
                isObjectUrl: false,
              }
            : prev.wheeled,
      }))
    })()
    return () => {
      active = false
    }
  }, [])

  const loadGlbFile = useCallback((slot: RobotSlotId, file: File) => {
    const objectUrl = URL.createObjectURL(file)
    setModels((prev) => {
      if (prev[slot].isObjectUrl && prev[slot].url) {
        URL.revokeObjectURL(prev[slot].url!)
      }
      return {
        ...prev,
        [slot]: { url: objectUrl, fileName: file.name, isObjectUrl: true },
      }
    })
  }, [])

  const clearModel = useCallback((slot: RobotSlotId) => {
    setModels((prev) => {
      if (prev[slot].isObjectUrl && prev[slot].url) {
        URL.revokeObjectURL(prev[slot].url!)
      }
      return {
        ...prev,
        [slot]: { url: null, fileName: null, isObjectUrl: false },
      }
    })
  }, [])

  // Window-level drag & drop for .glb files
  useEffect(() => {
    let dragCounter = 0

    const onDragEnter = (e: DragEvent) => {
      if (e.dataTransfer?.types.includes('Files')) {
        e.preventDefault()
        dragCounter += 1
        setIsDragging(true)
      }
    }

    const onDragOver = (e: DragEvent) => {
      if (e.dataTransfer?.types.includes('Files')) {
        e.preventDefault()
      }
    }

    const onDragLeave = (e: DragEvent) => {
      if (e.dataTransfer?.types.includes('Files')) {
        dragCounter = Math.max(0, dragCounter - 1)
        if (dragCounter === 0) setIsDragging(false)
      }
    }

    const onDrop = (e: DragEvent) => {
      e.preventDefault()
      dragCounter = 0
      setIsDragging(false)
      const file = e.dataTransfer?.files?.[0]
      if (!file) return
      const lower = file.name.toLowerCase()
      if (!lower.endsWith('.glb') && !lower.endsWith('.gltf')) return

      if (lower.includes('humanoid') || lower.includes('left') || lower.includes('人形')) {
        loadGlbFile('humanoid', file)
      } else if (lower.includes('wheeled') || lower.includes('right') || lower.includes('轮足')) {
        loadGlbFile('wheeled', file)
      } else {
        setPendingDropFile(file)
      }
    }

    window.addEventListener('dragenter', onDragEnter)
    window.addEventListener('dragover', onDragOver)
    window.addEventListener('dragleave', onDragLeave)
    window.addEventListener('drop', onDrop)
    return () => {
      window.removeEventListener('dragenter', onDragEnter)
      window.removeEventListener('dragover', onDragOver)
      window.removeEventListener('dragleave', onDragLeave)
      window.removeEventListener('drop', onDrop)
    }
  }, [loadGlbFile])

  const handleMaterialChange = useCallback((next: Partial<MaterialConfig>) => {
    setMaterialConfig((prev) => ({ ...prev, ...next }))
  }, [])

  return (
    <main className="app-shell">
      <div className="canvas-layer">
        <Canvas
          dpr={[1, 2]}
          camera={{ position: [0, 1.38, 4.35], fov: 40, near: 0.1, far: 60 }}
          gl={{
            antialias: true,
            toneMapping: THREE.ACESFilmicToneMapping,
            toneMappingExposure: lightingMode === 'cyber' ? 1.05 : 1.0,
          }}
        >
          <LightingRig mode={lightingMode} studioBg={studioBg} />

          <RobotSlot
            slotId="humanoid"
            position={[-1.05, 0, 0]}
            rotationY={duoShowActive ? 0 : 0.14}
            modelUrl={models.humanoid.url}
            config={materialConfig}
            lightingMode={lightingMode}
            motion={motion}
            duoShowActive={duoShowActive}
            syncSignal={syncSignal}
            stageRoam={stageRoam}
            livePosRef={humanoidPosRef}
            externalPhaseRef={duoPhaseRef}
            duoMasterTimeRef={duoTimeRef}
            isDuoMaster={true}
            customClip={customClip}
            headMask={headMask}
            headMaskReplay={headMaskReplay}
            oneShotClips={['DuoShow']}
            onClipFinished={handleHumanoidClipFinished}
            onClipsLoaded={handleHumanoidClipsLoaded}
            onRootReady={handleHumanoidRootReady}
          />
          <RobotSlot
            slotId="wheeled"
            position={[1.05, 0, 0]}
            rotationY={duoShowActive ? 0 : -0.16}
            modelUrl={models.wheeled.url}
            config={materialConfig}
            lightingMode={lightingMode}
            motion={{
              activeClip: wheeledClip,
              isPlaying: motion.isPlaying,
              speed: motion.speed,
              customClipName: null,
              vfxEnabled: motion.vfxEnabled,
            }}
            duoShowActive={duoShowActive}
            syncSignal={syncSignal}
            stageRoam={stageRoam}
            livePosRef={wheeledPosRef}
            duoMasterTimeRef={duoTimeRef}
            isDuoMaster={false}
            oneShotClips={['ToDog', 'ToBiped', 'ToCar', 'CarToBiped', 'DogToCar', 'CarToDog', 'DuoShow']}
            onClipFinished={handleWheeledClipFinished}
            onClipsLoaded={handleWheeledClipsLoaded}
            onRootReady={handleWheeledRootReady}
          />

          <DuoShowVfx
            humanoidRoot={humanoidRoot}
            wheeledRoot={wheeledRoot}
            phaseRef={duoPhaseRef}
            active={duoShowActive}
            enabled={motion.vfxEnabled}
            lightingMode={lightingMode}
          />

          <StageFloor
            mode={lightingMode}
            wetness={materialConfig.wetness}
            studioBg={studioBg}
            humanoidPosRef={humanoidPosRef}
            wheeledPosRef={wheeledPosRef}
          />
          <CameraRig
            preset={cameraPreset}
            resetSignal={resetSignal}
            humanoidPosRef={humanoidPosRef}
            wheeledPosRef={wheeledPosRef}
          />
        </Canvas>
      </div>

      <HudControls
        activeTab={activeTab}
        onSelectRoleTab={handleSelectRoleTab}
        stageRoam={stageRoam}
        onToggleStageRoam={() => setStageRoam((v) => !v)}
        lightingMode={lightingMode}
        onLightingModeChange={setLightingMode}
        studioBg={studioBg}
        onStudioBgChange={setStudioBg}
        cameraPreset={cameraPreset}
        onCameraPresetChange={setCameraPreset}
        onResetCamera={() => {
          setCameraPreset('both')
          setResetSignal((n) => n + 1)
        }}
        materialConfig={materialConfig}
        onMaterialConfigChange={handleMaterialChange}
        panelOpen={panelOpen}
        onTogglePanel={() => setPanelOpen((v) => !v)}
        models={models}
        onLoadGlbFile={loadGlbFile}
        onClearModel={clearModel}
        motion={motion}
        availableClips={availableClips}
        wheeledClip={wheeledClip}
        wheeledAvailableClips={wheeledAvailableClips}
        duoShowActive={duoShowActive}
        mocapError={mocapError}
        onSelectClip={(clipName) => {
          setDuoShowActive(false)
          if (wheeledClip === 'DuoShow') setWheeledClip('Idle')
          setMotion((prev) => ({
            ...prev,
            activeClip: clipName,
            isPlaying: clipName !== null,
          }))
        }}
        onSelectWheeledClip={(clipName) => {
          if (duoShowActive) {
            setDuoShowActive(false)
            setMotion((prev) => ({ ...prev, activeClip: 'Idle', isPlaying: true }))
          }
          setWheeledTransitioning(false)
          if (
            clipName === 'CarIdle' ||
            clipName === 'CarCruise' ||
            clipName === 'CarDrift' ||
            clipName === 'ToCar' ||
            clipName === 'DogToCar'
          ) {
            setWheeledForm('car')
          } else if (
            clipName === 'DogIdle' ||
            clipName === 'DogTrot' ||
            clipName === 'DogSitShake' ||
            clipName === 'DogPlayBow' ||
            clipName === 'ToDog' ||
            clipName === 'CarToDog'
          ) {
            setWheeledForm('dog')
          } else {
            setWheeledForm('biped')
          }
          setWheeledClip(clipName)
          if (clipName !== null) {
            setMotion((prev) => ({ ...prev, isPlaying: true }))
          }
        }}
        onStartDuoShow={handleStartDuoShow}
        onStopDuoShow={handleStopDuoShow}
        onDualIdle={handleDualIdle}
        onDualPatrol={handleDualPatrol}
        onTogglePlay={() =>
          setMotion((prev) => ({ ...prev, isPlaying: !prev.isPlaying }))
        }
        onSpeedChange={(speed) => setMotion((prev) => ({ ...prev, speed }))}
        onToggleVfx={(vfxEnabled) => setMotion((prev) => ({ ...prev, vfxEnabled }))}
        bgmPlaying={bgmPlaying}
        onToggleBgm={handleToggleBgm}
        onLoadMocapFile={handleLoadMocapFile}
        onClearCustomClip={handleClearCustomClip}
        headMask={headMask}
        onSelectHeadMask={handleSelectHeadMask}
        wheeledForm={wheeledForm}
        wheeledTransitioning={wheeledTransitioning}
        onSelectWheeledForm={handleSelectWheeledForm}
      />

      {isDragging && (
        <div className="drop-overlay" aria-live="polite">
          <div className="drop-card">
            <h2 className="drop-card-title">松开鼠标导入 .glb 模型</h2>
            <p className="drop-card-desc">
              文件名包含 humanoid/left 或 wheeled/right 将自动匹配，否则可选择替换槽位
            </p>
          </div>
        </div>
      )}

      {pendingDropFile && (
        <div className="drop-overlay" role="dialog" aria-modal="true" aria-label="选择目标机器人槽位">
          <div className="drop-card">
            <h2 className="drop-card-title">选择替换槽位</h2>
            <p className="drop-card-desc">
              已收到文件：<strong>{pendingDropFile.name}</strong>
            </p>
            <div className="drop-slot-buttons">
              <button
                type="button"
                className="hud-btn primary-btn"
                onClick={() => {
                  loadGlbFile('humanoid', pendingDropFile)
                  setPendingDropFile(null)
                }}
              >
                替换左机（人形）
              </button>
              <button
                type="button"
                className="hud-btn primary-btn"
                onClick={() => {
                  loadGlbFile('wheeled', pendingDropFile)
                  setPendingDropFile(null)
                }}
              >
                替换右机（轮足）
              </button>
            </div>
            <button
              type="button"
              className="hud-btn"
              onClick={() => setPendingDropFile(null)}
            >
              取消
            </button>
          </div>
        </div>
      )}
    </main>
  )
}
