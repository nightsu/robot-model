import { useRef, useState } from 'react'
import {
  Camera,
  Dog,
  Moon,
  Pause,
  Play,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
  Sun,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import {
  BASIC_MOTION_PRESETS,
  HEAD_MASK_PRESETS,
  STARLIGHT_MOTION_PRESETS,
  STUDIO_BACKDROP_PRESETS,
  WHEELED_DOG_MOTION_PRESETS,
  WHEELED_MOTION_PRESETS,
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
  onTogglePlay: () => void
  onSpeedChange: (speed: number) => void
  onToggleVfx: (enabled: boolean) => void
  onLoadMocapFile: (file: File) => void
  onClearCustomClip: () => void
  headMask: HeadMaskId
  onSelectHeadMask: (mask: HeadMaskId) => void
  wheeledForm: WheeledForm
  wheeledTransitioning: boolean
  onSelectWheeledForm: (form: WheeledForm) => void
}

export function HudControls({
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
  onTogglePlay,
  onSpeedChange,
  onToggleVfx,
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
  const [maskPopoverOpen, setMaskPopoverOpen] = useState(false)
  const [morphPopoverOpen, setMorphPopoverOpen] = useState(false)
  const activeMaskPreset =
    HEAD_MASK_PRESETS.find((m) => m.id === headMask) ?? HEAD_MASK_PRESETS[0]
  const hasDogMorph =
    wheeledAvailableClips.includes('ToDog') && wheeledAvailableClips.includes('DogIdle')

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

  return (
    <>
      {/* Top-Left Brand & Status */}
      <header className="hud-top-left">
        <div className="brand-card">
          <span className="brand-dot" aria-hidden="true" />
          <div>
            <h1 className="brand-title">启元 · 未来具身 3D 检视台</h1>
            <p className="brand-subtitle">
              {lightingMode === 'cyber' ? '赛博雨夜棚拍光' : '纯净工业白棚光'} · WebGL PBR
            </p>
          </div>
        </div>
        <div className="status-row" aria-live="polite">
          <span className="status-pill">
            <span
              className={`status-pill-dot ${models.humanoid.url ? 'active' : ''}`}
              aria-hidden="true"
            />
            左机：{models.humanoid.fileName ?? '占位原型'}
          </span>
          <span className="status-pill">
            <span
              className={`status-pill-dot ${models.wheeled.url ? 'active' : ''}`}
              aria-hidden="true"
            />
            右机：{models.wheeled.fileName ?? '占位原型'}
          </span>
        </div>
      </header>

      {/* Top-Center Motion Bar (Humanoid Skeletal Animation + Starlight Story Highlights) */}
      {availableClips.length > 0 && (
        <nav className="hud-top-center" aria-label="人形机器人动作控制">
          {BASIC_MOTION_PRESETS.filter(
            (p) =>
              p.id === null ||
              p.id === 'Idle' ||
              p.id === 'Walk' ||
              p.id === 'Run' ||
              p.id === 'HeroLeap'
          )
            .filter((p) => p.id === null || availableClips.includes(p.id))
            .map((preset) => (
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

          {STARLIGHT_MOTION_PRESETS.some((p) => availableClips.includes(p.id)) && (
            <>
              <span className="dock-divider" aria-hidden="true" />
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
            </>
          )}

          {availableClips.includes('DuoShow') && wheeledAvailableClips.includes('DuoShow') && (
            <>
              <span className="dock-divider" aria-hidden="true" />
              <button
                type="button"
                className={`hud-btn hud-btn-motion hud-btn-duoshow ${duoShowActive ? 'active' : ''}`}
                aria-pressed={duoShowActive}
                title="播放 24 秒双机联动《给卡布的星光小魔术》"
                onClick={onStartDuoShow}
              >
                🎬 星光小魔术
              </button>
            </>
          )}

          {motion.customClipName && (
            <button
              type="button"
              className={`hud-btn hud-btn-motion ${motion.activeClip === motion.customClipName ? 'active' : ''}`}
              aria-pressed={motion.activeClip === motion.customClipName}
              onClick={() => onSelectClip(motion.customClipName)}
              title={motion.customClipName}
            >
              动捕
            </button>
          )}
          <span className="dock-divider" aria-hidden="true" />
          <button
            type="button"
            className="hud-btn hud-icon-btn"
            disabled={!motion.activeClip}
            aria-label={motion.isPlaying ? '暂停动作' : '播放动作'}
            title={motion.isPlaying ? '暂停' : '播放'}
            onClick={onTogglePlay}
          >
            {motion.isPlaying ? <Pause size={13} aria-hidden="true" /> : <Play size={13} aria-hidden="true" />}
          </button>
        </nav>
      )}

      {/* Top-Right Mask Switcher, Wheeled Dog Morph & Collapsible Drawer */}
      <aside className="hud-top-right">
        <div className="top-right-actions">
          {hasDogMorph && (
            <button
              type="button"
              className={`hud-btn brand-card ${morphPopoverOpen ? 'active' : ''}`}
              style={{ padding: '8px 13px', gap: '7px' }}
              onClick={() => {
                setMorphPopoverOpen((v) => {
                  const next = !v
                  if (next) {
                    setMaskPopoverOpen(false)
                    if (panelOpen) onTogglePanel()
                  }
                  return next
                })
              }}
              aria-expanded={morphPopoverOpen}
              aria-controls="wheeled-morph-popover"
            >
              <Dog size={14} aria-hidden="true" />
              元仔变形
            </button>
          )}

          <button
            type="button"
            className={`hud-btn brand-card ${maskPopoverOpen ? 'active' : ''}`}
            style={{ padding: '8px 13px', gap: '8px' }}
            onClick={() => {
              setMaskPopoverOpen((v) => {
                const next = !v
                if (next) {
                  setMorphPopoverOpen(false)
                  if (panelOpen) onTogglePanel()
                }
                return next
              })
            }}
            aria-expanded={maskPopoverOpen}
            aria-controls="head-mask-popover"
          >
            <span
              className="mask-swatch-dot"
              style={{ background: activeMaskPreset.swatchGradient }}
              aria-hidden="true"
            />
            <Sparkles size={14} aria-hidden="true" />
            换脸
          </button>

          <button
            type="button"
            className={`hud-btn brand-card ${panelOpen ? 'active' : ''}`}
            style={{ padding: '8px 14px' }}
            onClick={() => {
              if (!panelOpen) {
                setMaskPopoverOpen(false)
                setMorphPopoverOpen(false)
              }
              onTogglePanel()
            }}
            aria-expanded={panelOpen}
            aria-controls="material-model-drawer"
          >
            <SlidersHorizontal size={15} aria-hidden="true" />
            材质与模型
          </button>
        </div>

        {morphPopoverOpen && hasDogMorph && (
          <section
            id="wheeled-morph-popover"
            className="mask-popover"
            aria-label="元仔机器狗变形面板"
          >
            <div className="drawer-header">
              <h2 className="drawer-title">元仔 · 机械折叠变形</h2>
              <button
                type="button"
                className="hud-btn hud-icon-btn"
                onClick={() => setMorphPopoverOpen(false)}
                aria-label="收起变形面板"
              >
                <X size={14} aria-hidden="true" />
              </button>
            </div>
            <div className="mask-list" role="radiogroup" aria-label="选择元仔形态">
              <button
                type="button"
                role="radio"
                aria-checked={wheeledForm === 'biped'}
                className={`mask-item ${wheeledForm === 'biped' ? 'active' : ''}`}
                style={
                  wheeledForm === 'biped'
                    ? { borderColor: '#38e8ff', boxShadow: '0 0 14px #38e8ff38' }
                    : undefined
                }
                onClick={() => onSelectWheeledForm('biped')}
              >
                <span
                  className="mask-item-swatch"
                  style={{ background: 'linear-gradient(135deg, #edf1f6 0%, #475569 60%, #38e8ff 100%)' }}
                  aria-hidden="true"
                />
                <span className="mask-item-meta">
                  <span className="mask-item-title">双足轮式形态</span>
                  <span className="mask-item-sub">直立平衡 · 胸屏发光双目</span>
                </span>
                {wheeledForm === 'biped' && (
                  <span className="mask-active-tag">
                    {wheeledTransitioning ? '起身中' : '当前'}
                  </span>
                )}
              </button>

              <button
                type="button"
                role="radio"
                aria-checked={wheeledForm === 'dog'}
                className={`mask-item ${wheeledForm === 'dog' ? 'active' : ''}`}
                style={
                  wheeledForm === 'dog'
                    ? { borderColor: '#22e5ff', boxShadow: '0 0 14px #22e5ff38' }
                    : undefined
                }
                onClick={() => onSelectWheeledForm('dog')}
              >
                <span
                  className="mask-item-swatch"
                  style={{ background: 'linear-gradient(135deg, #1e293b 0%, #0ea5e9 52%, #a5f3fc 100%)' }}
                  aria-hidden="true"
                />
                <span className="mask-item-meta">
                  <span className="mask-item-title">四足机器狗形态</span>
                  <span className="mask-item-sub">前机械爪 + 后双轮 · 狗头双目</span>
                </span>
                {wheeledForm === 'dog' && (
                  <span className="mask-active-tag">
                    {wheeledTransitioning ? '折叠中' : '当前'}
                  </span>
                )}
              </button>
            </div>

            <span className="section-label" style={{ marginTop: '2px' }}>
              {wheeledForm === 'dog' ? '机器狗动作' : '双足轮式动作'}
            </span>
            <div className="clip-chip-grid" role="group" aria-label="元仔当前形态动作">
              {wheeledForm === 'dog'
                ? WHEELED_DOG_MOTION_PRESETS.filter((p) => wheeledAvailableClips.includes(p.id)).map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      className={`hud-btn hud-btn-compact ${!duoShowActive && wheeledClip === p.id ? 'active' : ''}`}
                      onClick={() => onSelectWheeledClip(p.id)}
                    >
                      {p.label}
                    </button>
                  ))
                : WHEELED_MOTION_PRESETS.filter((p) => p.id === null || wheeledAvailableClips.includes(p.id)).map((p) => (
                    <button
                      key={p.id ?? 'wm-rest'}
                      type="button"
                      className={`hud-btn hud-btn-compact ${!duoShowActive && wheeledClip === p.id ? 'active' : ''}`}
                      onClick={() => onSelectWheeledClip(p.id)}
                    >
                      {p.label}
                    </button>
                  ))}
            </div>

            <p className="drop-hint">
              通过真实刚体骨骼连续折叠，变形瞬间触发 0.3s 胸屏至头顶狗头青色眼神迁移。
            </p>
          </section>
        )}

        {maskPopoverOpen && (
          <section
            id="head-mask-popover"
            className="mask-popover"
            aria-label="奇仔全息换脸面板"
          >
            <div className="drawer-header">
              <h2 className="drawer-title">奇仔 · 全息面具换肤</h2>
              <button
                type="button"
                className="hud-btn hud-icon-btn"
                onClick={() => setMaskPopoverOpen(false)}
                aria-label="收起换脸面板"
              >
                <X size={14} aria-hidden="true" />
              </button>
            </div>
            <div className="mask-list" role="radiogroup" aria-label="选择面具皮肤">
              {HEAD_MASK_PRESETS.map((preset) => {
                const isActive = preset.id === headMask
                return (
                  <button
                    key={preset.id}
                    type="button"
                    role="radio"
                    aria-checked={isActive}
                    className={`mask-item ${isActive ? 'active' : ''}`}
                    style={
                      isActive
                        ? { borderColor: preset.accentColor, boxShadow: `0 0 14px ${preset.accentColor}38` }
                        : undefined
                    }
                    onClick={() => onSelectHeadMask(preset.id)}
                  >
                    <span
                      className="mask-item-swatch"
                      style={{ background: preset.swatchGradient }}
                      aria-hidden="true"
                    />
                    <span className="mask-item-meta">
                      <span className="mask-item-title">{preset.label}</span>
                      <span className="mask-item-sub">{preset.subtitle}</span>
                    </span>
                    {isActive && <span className="mask-active-tag">重放</span>}
                  </button>
                )
              })}
            </div>
            <p className="drop-hint">
              点击任意皮肤触发 1.25s 纳米激光扫描换脸；再次点击当前皮肤可重放特效。
            </p>
          </section>
        )}

        {panelOpen && (
          <section
            id="material-model-drawer"
            className="drawer-panel"
            aria-label="材质与模型控制面板"
          >
            <div className="drawer-header">
              <h2 className="drawer-title">质感与 .glb 管理</h2>
              <button
                type="button"
                className="hud-btn hud-icon-btn"
                onClick={onTogglePanel}
                aria-label="收起面板"
              >
                <X size={14} aria-hidden="true" />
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
                  <label htmlFor="slider-emissive">蓝眼发光强度 (Emissive)</label>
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

              <span className="section-label" style={{ marginTop: '4px' }}>奇仔全息面具</span>
              <div className="mask-chip-grid" role="group" aria-label="奇仔面具皮肤">
                {HEAD_MASK_PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    className={`hud-btn hud-btn-compact ${headMask === preset.id ? 'active' : ''}`}
                    onClick={() => onSelectHeadMask(preset.id)}
                  >
                    <span
                      className="mask-swatch-dot"
                      style={{ background: preset.swatchGradient, width: '10px', height: '10px' }}
                      aria-hidden="true"
                    />
                    {preset.label.slice(0, 2)}
                  </button>
                ))}
              </div>
            </div>

            <div className="drawer-section">
              <span className="section-label">动作与动捕 (.bvh / .glb)</span>

              {availableClips.length > 0 && (
                <div className="clip-chip-grid" role="group" aria-label="全部内置动作">
                  {BASIC_MOTION_PRESETS.filter((p) => p.id === null || availableClips.includes(p.id)).map((p) => (
                    <button
                      key={p.id ?? 'rest-d'}
                      type="button"
                      className={`hud-btn hud-btn-compact ${motion.activeClip === p.id ? 'active' : ''}`}
                      onClick={() => onSelectClip(p.id)}
                    >
                      {p.label}
                    </button>
                  ))}
                  {STARLIGHT_MOTION_PRESETS.filter((p) => availableClips.includes(p.id)).map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      className={`hud-btn hud-btn-compact hud-btn-starlight ${motion.activeClip === p.id ? 'active' : ''}`}
                      onClick={() => onSelectClip(p.id)}
                    >
                      {p.shortLabel}
                    </button>
                  ))}
                </div>
              )}

              {wheeledAvailableClips.length > 0 && (
                <>
                  <span className="section-label" style={{ marginTop: '4px' }}>元仔（轮足机）单独动作</span>
                  <div className="clip-chip-grid" role="group" aria-label="元仔轮足机动作">
                    {WHEELED_MOTION_PRESETS.filter((p) => p.id === null || wheeledAvailableClips.includes(p.id)).map((p) => (
                      <button
                        key={p.id ?? 'w-rest'}
                        type="button"
                        className={`hud-btn hud-btn-compact ${!duoShowActive && wheeledClip === p.id ? 'active' : ''}`}
                        onClick={() => onSelectWheeledClip(p.id)}
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                </>
              )}

              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={motion.vfxEnabled}
                  onChange={(e) => onToggleVfx(e.target.checked)}
                />
                <span>开启星光小魔术 3D 特效 (VFX)</span>
              </label>

              <div className="control-row">
                <div className="control-label-row">
                  <label htmlFor="slider-speed">播放倍速 (Speed)</label>
                  <span className="control-value">{motion.speed.toFixed(2)}x</span>
                </div>
                <input
                  id="slider-speed"
                  className="studio-slider"
                  type="range"
                  min={0.25}
                  max={1.75}
                  step={0.05}
                  value={motion.speed}
                  onChange={(e) => onSpeedChange(parseFloat(e.target.value))}
                />
              </div>

              <input
                ref={mocapInputRef}
                type="file"
                accept=".bvh,.glb,.gltf"
                hidden
                onChange={handleMocapChange}
              />

              <div className="upload-slot-card">
                <div className="upload-slot-info">
                  <span className="upload-slot-name">外部动捕动作</span>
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

              {mocapError && <p className="mocap-error">{mocapError}</p>}
              <p className="drop-hint">
                内置 50 根 <code>mixamorig*</code> 刚体骨骼，可直接导入 Mixamo 动作库或标准 <code>.bvh</code> 原地循环播放。
              </p>
            </div>

            <div className="drawer-section">
              <span className="section-label">导入 .glb 模型</span>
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

              <div className="upload-grid">
                <div className="upload-slot-card">
                  <div className="upload-slot-info">
                    <span className="upload-slot-name">左机 · 人形机</span>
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
                        title="恢复占位原型"
                        aria-label="清除左机模型并恢复占位原型"
                        onClick={() => onClearModel('humanoid')}
                      >
                        <Trash2 size={13} aria-hidden="true" />
                      </button>
                    )}
                  </div>
                </div>

                <div className="upload-slot-card">
                  <div className="upload-slot-info">
                    <span className="upload-slot-name">右机 · 轮足机</span>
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
                        title="恢复占位原型"
                        aria-label="清除右机模型并恢复占位原型"
                        onClick={() => onClearModel('wheeled')}
                      >
                        <Trash2 size={13} aria-hidden="true" />
                      </button>
                    )}
                  </div>
                </div>
              </div>

              <p className="drop-hint">
                可将 <code>.glb</code> 文件直接拖入网页任意位置，或放入{' '}
                <code>public/models/</code> 目录自动加载。
              </p>
            </div>

            {lightingMode === 'studio' && (
              <div className="drawer-section">
                <span className="section-label">影棚背景色</span>
                <div className="swatch-row">
                  {STUDIO_BACKDROP_PRESETS.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      className={`bg-swatch ${studioBg.toLowerCase() === p.color ? 'active' : ''}`}
                      style={{ background: p.color }}
                      title={p.label}
                      aria-label={`影棚背景：${p.label}`}
                      aria-pressed={studioBg.toLowerCase() === p.color}
                      onClick={() => onStudioBgChange(p.color)}
                    />
                  ))}
                  <input
                    type="color"
                    className="bg-color-picker"
                    value={studioBg}
                    aria-label="自定义影棚背景色"
                    title="自定义颜色"
                    onChange={(e) => onStudioBgChange(e.target.value)}
                  />
                </div>
              </div>
            )}
          </section>
        )}
      </aside>

      {lightingMode === 'studio' && (
        <div className="studio-bg-bar" role="group" aria-label="影棚背景色切换">
          <span className="studio-bg-label">影棚背景</span>
          <div className="swatch-row">
            {STUDIO_BACKDROP_PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                className={`bg-swatch ${studioBg.toLowerCase() === p.color ? 'active' : ''}`}
                style={{ background: p.color }}
                title={p.label}
                aria-label={`影棚背景：${p.label}`}
                aria-pressed={studioBg.toLowerCase() === p.color}
                onClick={() => onStudioBgChange(p.color)}
              />
            ))}
            <input
              type="color"
              className="bg-color-picker"
              value={studioBg}
              aria-label="自定义影棚背景色"
              title="自定义颜色"
              onChange={(e) => onStudioBgChange(e.target.value)}
            />
          </div>
        </div>
      )}

      <div
        className="hud-hint-bottom"
        style={{ bottom: lightingMode === 'studio' ? '120px' : '72px' }}
      >
        左键拖拽旋转 · 滚轮缩放 · 右键平移 · 支持拖拽 .glb 替换模型
      </div>

      {/* Bottom Glass Dock */}
      <nav className="hud-bottom-dock" aria-label="场景与视角控制">
        <button
          type="button"
          className={`hud-btn ${lightingMode === 'cyber' ? 'active' : ''}`}
          aria-pressed={lightingMode === 'cyber'}
          onClick={() => onLightingModeChange('cyber')}
        >
          <Moon size={14} aria-hidden="true" />
          赛博雨夜
        </button>
        <button
          type="button"
          className={`hud-btn ${lightingMode === 'studio' ? 'active' : ''}`}
          aria-pressed={lightingMode === 'studio'}
          onClick={() => onLightingModeChange('studio')}
        >
          <Sun size={14} aria-hidden="true" />
          纯净白棚
        </button>

        <span className="dock-divider" aria-hidden="true" />

        <button
          type="button"
          className={`hud-btn ${cameraPreset === 'both' ? 'active' : ''}`}
          aria-pressed={cameraPreset === 'both'}
          onClick={() => onCameraPresetChange('both')}
        >
          <Camera size={14} aria-hidden="true" />
          双机全景
        </button>
        <button
          type="button"
          className={`hud-btn ${cameraPreset === 'humanoid' ? 'active' : ''}`}
          aria-pressed={cameraPreset === 'humanoid'}
          onClick={() => onCameraPresetChange('humanoid')}
        >
          左·人形机
        </button>
        <button
          type="button"
          className={`hud-btn ${cameraPreset === 'wheeled' ? 'active' : ''}`}
          aria-pressed={cameraPreset === 'wheeled'}
          onClick={() => onCameraPresetChange('wheeled')}
        >
          右·轮足机
        </button>

        <span className="dock-divider" aria-hidden="true" />

        <button
          type="button"
          className="hud-btn"
          onClick={onResetCamera}
          title="重置视角"
          aria-label="重置视角"
        >
          <RotateCcw size={14} aria-hidden="true" />
          重置
        </button>
      </nav>
    </>
  )
}
