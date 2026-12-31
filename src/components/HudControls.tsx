import { useEffect, useRef, useState } from 'react'
import {
  Car,
  ChevronDown,
  ChevronUp,
  Compass,
  Dog,
  Film,
  MapPin,
  Maximize2,
  Moon,
  Pause,
  Play,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
  Square,
  Sun,
  Trash2,
  Upload,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react'
import {
  BASIC_MOTION_PRESETS,
  HEAD_MASK_PRESETS,
  STARLIGHT_MOTION_PRESETS,
  STUDIO_BACKDROP_PRESETS,
  WHEELED_CAR_MOTION_PRESETS,
  WHEELED_DOG_MOTION_PRESETS,
  WHEELED_MOTION_PRESETS,
  type ActiveRoleTab,
  type CameraPreset,
  type HeadMaskId,
  type LightingMode,
  type MaterialConfig,
  type ModelSource,
  type MotionState,
  type RobotSlotId,
  type WheeledForm,
} from '../types'

interface HudControlsProps {
  activeTab: ActiveRoleTab
  onSelectRoleTab: (tab: ActiveRoleTab) => void
  stageRoam: boolean
  onToggleStageRoam: () => void
  lightingMode: LightingMode
  onLightingModeChange: (mode: LightingMode) => void
  studioBg: string
  onStudioBgChange: (color: string) => void
  cameraPreset: CameraPreset
  onCameraPresetChange: (preset: CameraPreset) => void
  onResetCamera: () => void
  materialConfig: MaterialConfig
  onMaterialConfigChange: (next: Partial<MaterialConfig>) => void
  panelOpen: boolean
  onTogglePanel: () => void
  models: Record<RobotSlotId, ModelSource>
  onLoadGlbFile: (slot: RobotSlotId, file: File) => void
  onClearModel: (slot: RobotSlotId) => void
  motion: MotionState
  availableClips: string[]
  wheeledClip: string | null
  wheeledAvailableClips: string[]
  duoShowActive: boolean
  mocapError: string | null
  onSelectClip: (clipName: string | null) => void
  onSelectWheeledClip: (clipName: string | null) => void
  onStartDuoShow: () => void
  onStopDuoShow: () => void
  onDualIdle: () => void
  onDualPatrol: () => void
  onTogglePlay: () => void
  onSpeedChange: (speed: number) => void
  onToggleVfx: (enabled: boolean) => void
  bgmPlaying: boolean
  onToggleBgm: () => void
  onLoadMocapFile: (file: File) => void
  onClearCustomClip: () => void
  headMask: HeadMaskId
  onSelectHeadMask: (mask: HeadMaskId) => void
  wheeledForm: WheeledForm
  wheeledTransitioning: boolean
  onSelectWheeledForm: (form: WheeledForm) => void
}

const SPEED_STEPS = [0.5, 1.0, 1.5]

export function HudControls({
  activeTab,
  onSelectRoleTab,
  stageRoam,
  onToggleStageRoam,
  lightingMode,
  onLightingModeChange,
  studioBg,
  onStudioBgChange,
  cameraPreset,
  onCameraPresetChange,
  onResetCamera,
  materialConfig,
  onMaterialConfigChange,
  panelOpen,
  onTogglePanel,
  models,
  onLoadGlbFile,
  onClearModel,
  motion,
  availableClips,
  wheeledClip,
  wheeledAvailableClips,
  duoShowActive,
  mocapError,
  onSelectClip,
  onSelectWheeledClip,
  onStartDuoShow,
  onStopDuoShow,
  onDualIdle,
  onDualPatrol,
  onTogglePlay,
  onSpeedChange,
  onToggleVfx,
  bgmPlaying,
  onToggleBgm,
  onLoadMocapFile,
  onClearCustomClip,
  headMask,
  onSelectHeadMask,
  wheeledForm,
  wheeledTransitioning,
  onSelectWheeledForm,
}: HudControlsProps) {
  const leftInputRef = useRef<HTMLInputElement>(null)
  const rightInputRef = useRef<HTMLInputElement>(null)
  const mocapInputRef = useRef<HTMLInputElement>(null)
  const [consoleCollapsed, setConsoleCollapsed] = useState(false)

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return
      const target = e.target as HTMLElement | null
      if (
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable)
      ) {
        return
      }
      if (e.key.toLowerCase() === 'h') {
        setConsoleCollapsed((v) => !v)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  const hasDogMorph =
    wheeledAvailableClips.includes('ToDog') && wheeledAvailableClips.includes('DogIdle')
  const hasCarMorph =
    wheeledAvailableClips.includes('ToCar') && wheeledAvailableClips.includes('CarIdle')
  const hasDuoShow =
    availableClips.includes('DuoShow') && wheeledAvailableClips.includes('DuoShow')

  const handleFileChange = (slot: RobotSlotId, e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) onLoadGlbFile(slot, file)
    e.target.value = ''
  }

  const handleMocapChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) onLoadMocapFile(file)
    e.target.value = ''
  }

  const handleCycleSpeed = () => {
    const idx = SPEED_STEPS.findIndex((s) => Math.abs(s - motion.speed) < 0.05)
    const next = SPEED_STEPS[(idx + 1) % SPEED_STEPS.length]
    onSpeedChange(next)
  }

  const canPlayPause =
    duoShowActive ||
    (activeTab === 'humanoid'
      ? motion.activeClip !== null
      : activeTab === 'wheeled'
        ? wheeledClip !== null
        : motion.activeClip !== null || wheeledClip !== null)

  const activeHumanoidLabel =
    motion.activeClip === null
      ? '静止'
      : motion.activeClip === motion.customClipName
        ? '外部动捕'
        : BASIC_MOTION_PRESETS.find((p) => p.id === motion.activeClip)?.label ??
          STARLIGHT_MOTION_PRESETS.find((p) => p.id === motion.activeClip)?.label ??
          motion.activeClip

  const activeWheeledLabel =
    wheeledClip === null
      ? '静止'
      : WHEELED_MOTION_PRESETS.find((p) => p.id === wheeledClip)?.label ??
        WHEELED_DOG_MOTION_PRESETS.find((p) => p.id === wheeledClip)?.label ??
        WHEELED_CAR_MOTION_PRESETS.find((p) => p.id === wheeledClip)?.label ??
        wheeledClip

  const collapsedSummary = duoShowActive
    ? '双机合作秀'
    : activeTab === 'humanoid'
      ? `奇仔 · ${activeHumanoidLabel}`
      : activeTab === 'wheeled'
        ? `元仔 · ${activeWheeledLabel}`
        : '双机控制台'

  return (
    <div className="hud-shell">
      {/* Zone 1: Flow-laid Top Header & Stage Environment Bar */}
      <header className="hud-top-bar">
        <div className="brand-cluster">
          <div className="brand-card">
            <span className="brand-dot" aria-hidden="true" />
            <div className="brand-text">
              <h1 className="brand-title">启元 · 具身双机 3D 舞台</h1>
              <p className="brand-subtitle">
                {lightingMode === 'cyber' ? '赛博雨夜棚拍光' : '高对比工业影棚光'} · WebGL PBR
              </p>
            </div>
          </div>
          <div className="status-row" aria-live="polite">
            <span
              className="status-pill"
              title={`奇仔（人形）：${models.humanoid.fileName ?? '占位原型'}`}
            >
              <span
                className={`status-pill-dot ${models.humanoid.url ? 'active' : ''}`}
                aria-hidden="true"
              />
              奇仔
            </span>
            <span
              className="status-pill"
              title={`元仔（轮足）：${models.wheeled.fileName ?? '占位原型'}`}
            >
              <span
                className={`status-pill-dot ${models.wheeled.url ? 'active' : ''}`}
                aria-hidden="true"
              />
              元仔
            </span>
          </div>
        </div>

        <div className="stage-controls-wrap">
          <div className="stage-toolbar" role="toolbar" aria-label="舞台环境与工程设置">
            <div className="seg-group" role="group" aria-label="灯光模式">
              <button
                type="button"
                className={`hud-btn hud-btn-sm ${lightingMode === 'cyber' ? 'active' : ''}`}
                aria-pressed={lightingMode === 'cyber'}
                onClick={() => onLightingModeChange('cyber')}
                title="赛博雨夜"
              >
                <Moon size={14} aria-hidden="true" />
                <span className="toolbar-label">赛博雨夜</span>
              </button>
              <button
                type="button"
                className={`hud-btn hud-btn-sm ${lightingMode === 'studio' ? 'active' : ''}`}
                aria-pressed={lightingMode === 'studio'}
                onClick={() => onLightingModeChange('studio')}
                title="工业影棚"
              >
                <Sun size={14} aria-hidden="true" />
                <span className="toolbar-label">工业影棚</span>
              </button>
            </div>

            <span className="dock-divider" aria-hidden="true" />

            <button
              type="button"
              className={`hud-btn hud-btn-sm ${stageRoam ? 'active' : ''}`}
              aria-pressed={stageRoam}
              onClick={onToggleStageRoam}
              title={stageRoam ? '当前：舞台走位（点击切换为原地检视）' : '当前：原地检视（点击开启舞台走位）'}
            >
              {stageRoam ? <Compass size={14} aria-hidden="true" /> : <MapPin size={14} aria-hidden="true" />}
              <span className="toolbar-label">{stageRoam ? '舞台走位' : '原地检视'}</span>
            </button>

            <span className="dock-divider" aria-hidden="true" />

            <button
              type="button"
              data-bgm-toggle="true"
              className={`hud-btn hud-btn-sm bgm-btn ${bgmPlaying ? 'active' : ''}`}
              aria-pressed={bgmPlaying}
              onClick={onToggleBgm}
              title={bgmPlaying ? '关闭科技空间背景乐' : '开启科技空间背景乐'}
            >
              {bgmPlaying ? <Volume2 size={14} aria-hidden="true" /> : <VolumeX size={14} aria-hidden="true" />}
              <span className="toolbar-label">空间乐</span>
              {bgmPlaying && (
                <span className="bgm-eq" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </span>
              )}
            </button>

            <span className="dock-divider" aria-hidden="true" />

            <button
              type="button"
              className={`hud-btn hud-btn-sm ${panelOpen ? 'active' : ''}`}
              onClick={onTogglePanel}
              aria-expanded={panelOpen}
              aria-controls="material-model-drawer"
              title="工程设置（PBR 材质与模型导入）"
            >
              <SlidersHorizontal size={14} aria-hidden="true" />
              <span className="toolbar-label">工程设置</span>
            </button>
          </div>

          {lightingMode === 'studio' && (
            <div className="studio-backdrop-pill" role="group" aria-label="影棚幕布色">
              <span className="studio-bg-label">幕布</span>
              <div className="swatch-row">
                {STUDIO_BACKDROP_PRESETS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    className={`bg-swatch ${studioBg.toLowerCase() === p.color ? 'active' : ''}`}
                    style={{ background: p.color }}
                    title={p.label}
                    aria-label={`影棚幕布：${p.label}`}
                    aria-pressed={studioBg.toLowerCase() === p.color}
                    onClick={() => onStudioBgChange(p.color)}
                  />
                ))}
              </div>
            </div>
          )}
        </div>
      </header>

      {/* Zone 2: Low-Frequency Engineering & Asset Drawer */}
      {panelOpen && (
        <>
          <div
            className="drawer-scrim"
            aria-hidden="true"
            onClick={onTogglePanel}
          />
          <aside
            id="material-model-drawer"
            className="drawer-panel"
            aria-label="工程设置面板"
          >
            <div className="drawer-header">
              <h2 className="drawer-title">工程设置 · 材质与资产</h2>
              <button
                type="button"
                className="hud-btn hud-icon-btn"
                onClick={onTogglePanel}
                aria-label="收起工程设置"
              >
                <X size={15} aria-hidden="true" />
              </button>
            </div>

            <div className="drawer-section">
              <span className="section-label">PBR 质感微调</span>

              <div className="control-row">
                <div className="control-label-row">
                  <label htmlFor="slider-sheen">外壳光泽度 (哑光 ↔ 缎面)</label>
                  <span className="control-value">{materialConfig.surfaceSheen.toFixed(2)}</span>
                </div>
                <input
                  id="slider-sheen"
                  className="studio-slider"
                  type="range"
                  min={0}
                  max={1}
                  step={0.02}
                  value={materialConfig.surfaceSheen}
                  onChange={(e) =>
                    onMaterialConfigChange({ surfaceSheen: parseFloat(e.target.value) })
                  }
                />
              </div>

              <div className="control-row">
                <div className="control-label-row">
                  <label htmlFor="slider-wetness">展台湿润度 (Wetness)</label>
                  <span className="control-value">{materialConfig.wetness.toFixed(2)}</span>
                </div>
                <input
                  id="slider-wetness"
                  className="studio-slider"
                  type="range"
                  min={0}
                  max={1}
                  step={0.02}
                  value={materialConfig.wetness}
                  onChange={(e) =>
                    onMaterialConfigChange({ wetness: parseFloat(e.target.value) })
                  }
                />
              </div>

              <div className="control-row">
                <div className="control-label-row">
                  <label htmlFor="slider-emissive">眼灯发光强度 (Emissive)</label>
                  <span className="control-value">{materialConfig.emissiveBoost.toFixed(1)}</span>
                </div>
                <input
                  id="slider-emissive"
                  className="studio-slider"
                  type="range"
                  min={0.6}
                  max={4.5}
                  step={0.1}
                  value={materialConfig.emissiveBoost}
                  onChange={(e) =>
                    onMaterialConfigChange({ emissiveBoost: parseFloat(e.target.value) })
                  }
                />
              </div>

              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={materialConfig.autoEnhanceGlb}
                  onChange={(e) =>
                    onMaterialConfigChange({ autoEnhanceGlb: e.target.checked })
                  }
                />
                <span>导入普通 .glb 时自动应用微磨砂缎面质感</span>
              </label>
            </div>

            <div className="drawer-section">
              <span className="section-label">模型与动捕资产导入</span>
              <input
                ref={leftInputRef}
                type="file"
                accept=".glb,.gltf"
                hidden
                onChange={(e) => handleFileChange('humanoid', e)}
              />
              <input
                ref={rightInputRef}
                type="file"
                accept=".glb,.gltf"
                hidden
                onChange={(e) => handleFileChange('wheeled', e)}
              />
              <input
                ref={mocapInputRef}
                type="file"
                accept=".bvh,.glb,.gltf"
                hidden
                onChange={handleMocapChange}
              />

              <div className="upload-grid">
                <div className="upload-slot-card">
                  <div className="upload-slot-info">
                    <span className="upload-slot-name">奇仔 · 人形机 (.glb)</span>
                    <span className="upload-slot-file">
                      {models.humanoid.fileName ?? '等待 robot_humanoid.glb'}
                    </span>
                  </div>
                  <div className="upload-slot-actions">
                    <button
                      type="button"
                      className="hud-btn hud-btn-compact"
                      onClick={() => leftInputRef.current?.click()}
                    >
                      <Upload size={12} aria-hidden="true" />
                      导入
                    </button>
                    {models.humanoid.url && (
                      <button
                        type="button"
                        className="hud-btn hud-icon-btn"
                        title="恢复奇仔占位原型"
                        aria-label="清除奇仔模型并恢复占位原型"
                        onClick={() => onClearModel('humanoid')}
                      >
                        <Trash2 size={13} aria-hidden="true" />
                      </button>
                    )}
                  </div>
                </div>

                <div className="upload-slot-card">
                  <div className="upload-slot-info">
                    <span className="upload-slot-name">元仔 · 轮足机 (.glb)</span>
                    <span className="upload-slot-file">
                      {models.wheeled.fileName ?? '等待 robot_wheeled.glb'}
                    </span>
                  </div>
                  <div className="upload-slot-actions">
                    <button
                      type="button"
                      className="hud-btn hud-btn-compact"
                      onClick={() => rightInputRef.current?.click()}
                    >
                      <Upload size={12} aria-hidden="true" />
                      导入
                    </button>
                    {models.wheeled.url && (
                      <button
                        type="button"
                        className="hud-btn hud-icon-btn"
                        title="恢复元仔占位原型"
                        aria-label="清除元仔模型并恢复占位原型"
                        onClick={() => onClearModel('wheeled')}
                      >
                        <Trash2 size={13} aria-hidden="true" />
                      </button>
                    )}
                  </div>
                </div>

                <div className="upload-slot-card">
                  <div className="upload-slot-info">
                    <span className="upload-slot-name">奇仔外部动捕 (.bvh / .glb)</span>
                    <span className="upload-slot-file">
                      {motion.customClipName ?? '支持 Mixamo .glb / 标准 .bvh'}
                    </span>
                  </div>
                  <div className="upload-slot-actions">
                    <button
                      type="button"
                      className="hud-btn hud-btn-compact"
                      onClick={() => mocapInputRef.current?.click()}
                    >
                      <Upload size={12} aria-hidden="true" />
                      导入
                    </button>
                    {motion.customClipName && (
                      <button
                        type="button"
                        className="hud-btn hud-icon-btn"
                        title="清除外部动捕动作"
                        aria-label="清除外部动捕动作"
                        onClick={onClearCustomClip}
                      >
                        <Trash2 size={13} aria-hidden="true" />
                      </button>
                    )}
                  </div>
                </div>
              </div>

              {mocapError && <p className="mocap-error">{mocapError}</p>}
              <p className="drop-hint">
                可将 <code>.glb</code> 文件直接拖入网页任意位置替换模型；外部动捕导入后将在「奇仔 · 人形」面板中显示并保留有界舞台步幅。
              </p>
            </div>
          </aside>
        </>
      )}

      {/* Zone 3: Bottom Role-Tabbed Command Console */}
      <footer className="hud-bottom-area">
        {consoleCollapsed ? (
          <div className="hud-bottom-pill" role="region" aria-label="已收起的控制台">
            <button
              type="button"
              className="hud-btn hud-icon-btn"
              disabled={!canPlayPause}
              aria-label={motion.isPlaying ? '暂停动作' : '播放动作'}
              title={motion.isPlaying ? '暂停' : '播放'}
              onClick={onTogglePlay}
            >
              {motion.isPlaying ? (
                <Pause size={13} aria-hidden="true" />
              ) : (
                <Play size={13} aria-hidden="true" />
              )}
            </button>
            <span className="hud-bottom-pill-label">{collapsedSummary}</span>
            <span className="dock-divider dock-divider-sm" aria-hidden="true" />
            <button
              type="button"
              className="hud-btn hud-btn-xs"
              onClick={() => setConsoleCollapsed(false)}
              title="展开底部控制台 (快捷键 H)"
              aria-label="展开底部控制台"
            >
              <ChevronUp size={13} aria-hidden="true" />
              <span>展开</span>
            </button>
          </div>
        ) : (
          <>
            <div className="hud-hint-bottom">
              左键拖拽旋转 · 滚轮缩放 · 右键平移 · 支持拖拽 .glb 替换模型 · H 键收起面板
            </div>

            <section className="hud-bottom-console" aria-label="角色操控与演出控制台">
          <div className="console-header">
            <div className="role-tabs" role="tablist" aria-label="选择控制对象">
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === 'duo'}
                className={`hud-btn role-tab ${activeTab === 'duo' ? 'active' : ''}`}
                onClick={() => onSelectRoleTab('duo')}
              >
                <Film size={13} aria-hidden="true" />
                <span>双机剧场</span>
                {duoShowActive && <span className="live-dot" aria-label="合作秀播放中" />}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === 'humanoid'}
                className={`hud-btn role-tab ${activeTab === 'humanoid' ? 'active' : ''}`}
                onClick={() => onSelectRoleTab('humanoid')}
              >
                <span>奇仔 · 人形</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === 'wheeled'}
                className={`hud-btn role-tab ${activeTab === 'wheeled' ? 'active' : ''}`}
                onClick={() => onSelectRoleTab('wheeled')}
              >
                <span>元仔 · 轮足</span>
              </button>
            </div>

            <div className="console-utils" role="group" aria-label="镜头与播放控制">
              <button
                type="button"
                className={`hud-btn hud-btn-xs ${cameraPreset === 'both' ? 'active' : ''}`}
                aria-pressed={cameraPreset === 'both'}
                onClick={() => onCameraPresetChange('both')}
                title="切换至双机全景机位"
              >
                <Maximize2 size={12} aria-hidden="true" />
                <span className="util-label">全景</span>
              </button>
              <button
                type="button"
                className="hud-btn hud-icon-btn"
                onClick={onResetCamera}
                title="重置视角"
                aria-label="重置视角"
              >
                <RotateCcw size={13} aria-hidden="true" />
              </button>

              <span className="dock-divider dock-divider-sm" aria-hidden="true" />

              <button
                type="button"
                className="hud-btn hud-icon-btn"
                disabled={!canPlayPause}
                aria-label={motion.isPlaying ? '暂停动作' : '播放动作'}
                title={motion.isPlaying ? '暂停' : '播放'}
                onClick={onTogglePlay}
              >
                {motion.isPlaying ? (
                  <Pause size={13} aria-hidden="true" />
                ) : (
                  <Play size={13} aria-hidden="true" />
                )}
              </button>
              <button
                type="button"
                className="hud-btn hud-btn-xs speed-btn"
                onClick={handleCycleSpeed}
                title="点击切换播放倍速 (0.5x / 1.0x / 1.5x)"
                aria-label={`当前倍速 ${motion.speed.toFixed(1)} 倍，点击切换`}
              >
                {motion.speed.toFixed(1)}x
              </button>
              <button
                type="button"
                className={`hud-btn hud-icon-btn ${motion.vfxEnabled ? 'active' : ''}`}
                aria-pressed={motion.vfxEnabled}
                onClick={() => onToggleVfx(!motion.vfxEnabled)}
                title={motion.vfxEnabled ? '关闭 3D 星光特效' : '开启 3D 星光特效'}
                aria-label="切换 3D 星光特效"
              >
                <Sparkles size={13} aria-hidden="true" />
              </button>

              <span className="dock-divider dock-divider-sm" aria-hidden="true" />

              <button
                type="button"
                className="hud-btn hud-icon-btn"
                onClick={() => setConsoleCollapsed(true)}
                title="收起底部控制台 (快捷键 H)"
                aria-label="收起底部控制台"
              >
                <ChevronDown size={14} aria-hidden="true" />
              </button>
            </div>
          </div>

          <div className="console-deck" role="tabpanel">
            {activeTab === 'duo' && (
              <div className="deck-row deck-row-duo">
                {hasDuoShow && (
                  duoShowActive ? (
                    <>
                      <button
                        type="button"
                        className="hud-btn hud-btn-duoshow active"
                        onClick={onStopDuoShow}
                      >
                        <Square size={12} aria-hidden="true" />
                        <span>停止合作秀</span>
                      </button>
                      <button
                        type="button"
                        className="hud-btn hud-btn-motion"
                        onClick={onStartDuoShow}
                        title="从头重新播放 24 秒合作秀"
                      >
                        <RotateCcw size={12} aria-hidden="true" />
                        <span>重播</span>
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      className="hud-btn hud-btn-duoshow"
                      onClick={onStartDuoShow}
                      title="播放 24 秒双机联动《星光小魔术》，演完自动回待机"
                    >
                      <Film size={13} aria-hidden="true" />
                      <span>播放《星光小魔术》双机合作秀</span>
                    </button>
                  )
                )}
                <span className="dock-divider dock-divider-sm" aria-hidden="true" />
                <button
                  type="button"
                  className={`hud-btn hud-btn-motion ${!duoShowActive && motion.activeClip === 'Idle' && wheeledClip === 'Idle' ? 'active' : ''}`}
                  onClick={onDualIdle}
                >
                  双机同步待机
                </button>
                <button
                  type="button"
                  className={`hud-btn hud-btn-motion ${!duoShowActive && stageRoam && motion.activeClip === 'Walk' && (wheeledClip === 'DogTrot' || wheeledClip === 'CarCruise' || wheeledClip === 'SpinDrift') ? 'active' : ''}`}
                  onClick={onDualPatrol}
                >
                  双机同台巡游
                </button>
                <span className="deck-note">
                  {duoShowActive ? '演出中 · 结束后自动待机' : '24s 单次演出 · 结束后自动待机'}
                </span>
              </div>
            )}

            {activeTab === 'humanoid' && (
              <div className="deck-stack">
                <div className="deck-row">
                  <span className="deck-label">动作</span>
                  <div className="chip-strip">
                    {BASIC_MOTION_PRESETS.filter(
                      (p) => p.id === null || availableClips.includes(p.id)
                    ).map((preset) => (
                      <button
                        key={preset.id ?? 'rest'}
                        type="button"
                        className={`hud-btn hud-btn-motion ${!duoShowActive && motion.activeClip === preset.id ? 'active' : ''}`}
                        aria-pressed={!duoShowActive && motion.activeClip === preset.id}
                        onClick={() => onSelectClip(preset.id)}
                      >
                        {preset.label}
                      </button>
                    ))}
                    {STARLIGHT_MOTION_PRESETS.filter((p) => availableClips.includes(p.id)).map(
                      (preset) => (
                        <button
                          key={preset.id}
                          type="button"
                          className={`hud-btn hud-btn-motion hud-btn-starlight ${!duoShowActive && motion.activeClip === preset.id ? 'active' : ''}`}
                          aria-pressed={!duoShowActive && motion.activeClip === preset.id}
                          title={preset.label}
                          onClick={() => onSelectClip(preset.id)}
                        >
                          {preset.shortLabel}
                        </button>
                      )
                    )}
                    {motion.customClipName && (
                      <button
                        type="button"
                        className={`hud-btn hud-btn-motion ${!duoShowActive && motion.activeClip === motion.customClipName ? 'active' : ''}`}
                        aria-pressed={!duoShowActive && motion.activeClip === motion.customClipName}
                        title={motion.customClipName}
                        onClick={() => onSelectClip(motion.customClipName)}
                      >
                        动捕
                      </button>
                    )}
                  </div>
                </div>

                <div className="deck-row">
                  <span className="deck-label">换脸</span>
                  <div className="chip-strip" role="radiogroup" aria-label="奇仔全息面具">
                    {HEAD_MASK_PRESETS.map((preset) => {
                      const isActive = preset.id === headMask
                      return (
                        <button
                          key={preset.id}
                          type="button"
                          role="radio"
                          aria-checked={isActive}
                          className={`hud-btn hud-btn-motion mask-pill ${isActive ? 'active' : ''}`}
                          style={
                            isActive
                              ? {
                                  borderColor: preset.accentColor,
                                  boxShadow: `0 0 12px ${preset.accentColor}44`,
                                }
                              : undefined
                          }
                          title={`${preset.label}（${preset.subtitle}），再次点击可重放扫描特效`}
                          onClick={() => onSelectHeadMask(preset.id)}
                        >
                          <span
                            className="mask-swatch-dot"
                            style={{ background: preset.swatchGradient }}
                            aria-hidden="true"
                          />
                          <span>{preset.label}</span>
                        </button>
                      )
                    })}
                  </div>
                </div>
              </div>
            )}

            {activeTab === 'wheeled' && (
              <div className="deck-stack">
                {hasDogMorph && (
                  <div className="deck-row">
                    <span className="deck-label">形态</span>
                    <div className="chip-strip" role="radiogroup" aria-label="元仔形态">
                      <button
                        type="button"
                        role="radio"
                        aria-checked={wheeledForm === 'biped'}
                        className={`hud-btn hud-btn-motion ${wheeledForm === 'biped' ? 'active' : ''}`}
                        onClick={() => onSelectWheeledForm('biped')}
                      >
                        <span>双足轮式</span>
                        {wheeledForm === 'biped' && wheeledTransitioning && (
                          <span className="mask-active-tag">起身中…</span>
                        )}
                      </button>
                      <button
                        type="button"
                        role="radio"
                        aria-checked={wheeledForm === 'dog'}
                        className={`hud-btn hud-btn-motion ${wheeledForm === 'dog' ? 'active' : ''}`}
                        onClick={() => onSelectWheeledForm('dog')}
                      >
                        <Dog size={13} aria-hidden="true" />
                        <span>四足机器狗</span>
                        {wheeledForm === 'dog' && wheeledTransitioning && (
                          <span className="mask-active-tag">变形中…</span>
                        )}
                      </button>
                      {hasCarMorph && (
                        <button
                          type="button"
                          role="radio"
                          aria-checked={wheeledForm === 'car'}
                          className={`hud-btn hud-btn-motion ${wheeledForm === 'car' ? 'active' : ''}`}
                          onClick={() => onSelectWheeledForm('car')}
                        >
                          <Car size={13} aria-hidden="true" />
                          <span>四轮巡航车</span>
                          {wheeledForm === 'car' && wheeledTransitioning && (
                            <span className="mask-active-tag">变形中…</span>
                          )}
                        </button>
                      )}
                    </div>
                  </div>
                )}

                <div className="deck-row">
                  <span className="deck-label">动作</span>
                  <div className="chip-strip" role="group" aria-label="元仔当前形态动作">
                    {wheeledForm === 'car'
                      ? WHEELED_CAR_MOTION_PRESETS.filter((p) =>
                          wheeledAvailableClips.includes(p.id)
                        ).map((p) => (
                          <button
                            key={p.id}
                            type="button"
                            className={`hud-btn hud-btn-motion ${!duoShowActive && wheeledClip === p.id ? 'active' : ''}`}
                            aria-pressed={!duoShowActive && wheeledClip === p.id}
                            onClick={() => onSelectWheeledClip(p.id)}
                          >
                            {p.label}
                          </button>
                        ))
                      : wheeledForm === 'dog'
                        ? WHEELED_DOG_MOTION_PRESETS.filter((p) =>
                            wheeledAvailableClips.includes(p.id)
                          ).map((p) => (
                            <button
                              key={p.id}
                              type="button"
                              className={`hud-btn hud-btn-motion ${!duoShowActive && wheeledClip === p.id ? 'active' : ''}`}
                              aria-pressed={!duoShowActive && wheeledClip === p.id}
                              onClick={() => onSelectWheeledClip(p.id)}
                            >
                              {p.label}
                            </button>
                          ))
                        : WHEELED_MOTION_PRESETS.filter(
                            (p) => p.id === null || wheeledAvailableClips.includes(p.id)
                          ).map((p) => (
                            <button
                              key={p.id ?? 'wm-rest'}
                              type="button"
                              className={`hud-btn hud-btn-motion ${!duoShowActive && wheeledClip === p.id ? 'active' : ''}`}
                              aria-pressed={!duoShowActive && wheeledClip === p.id}
                              onClick={() => onSelectWheeledClip(p.id)}
                            >
                              {p.label}
                            </button>
                          ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </section>
          </>
        )}
      </footer>
    </div>
  )
}
