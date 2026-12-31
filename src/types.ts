export type LightingMode = 'cyber' | 'studio'

export type CameraPreset = 'both' | 'humanoid' | 'wheeled'

export type ActiveRoleTab = 'duo' | 'humanoid' | 'wheeled'

export type RobotSlotId = 'humanoid' | 'wheeled'

export interface StudioBackdropPreset {
  id: string
  label: string
  color: string
}

export const STUDIO_BACKDROP_PRESETS: StudioBackdropPreset[] = [
  { id: 'obsidian', label: '曜石黑', color: '#181d26' },
  { id: 'deep-navy', label: '深蓝灰', color: '#243042' },
  { id: 'pine-slate', label: '暗松灰', color: '#243331' },
  { id: 'warm-charcoal', label: '暖炭灰', color: '#383330' },
  { id: 'slate', label: '岩灰', color: '#4b5563' },
]

export interface MaterialConfig {
  /** 0 = pure matte-satin engineering plastic (Unitree/Agibot style), 1 = sleek satin sheen */
  surfaceSheen: number
  wetness: number
  emissiveBoost: number
  autoEnhanceGlb: boolean
}

export interface ModelSource {
  url: string | null
  fileName: string | null
  isObjectUrl: boolean
}

export interface MotionState {
  activeClip: string | null // null = Rest pose
  isPlaying: boolean
  speed: number
  customClipName: string | null
  vfxEnabled: boolean
}

export const BASIC_MOTION_PRESETS: Array<{ id: string | null; label: string }> = [
  { id: null, label: '静止' },
  { id: 'Idle', label: '待机' },
  { id: 'Walk', label: '行走' },
  { id: 'Run', label: '奔跑' },
  { id: 'HeroLeap', label: '跃起' },
  { id: 'Backflip', label: '后空翻' },
  { id: 'WushuCombo', label: '武术连招' },
  { id: 'Wave', label: '挥手' },
  { id: 'HeroKneel', label: '单膝跪地' },
]

export const STARLIGHT_MOTION_PRESETS: Array<{ id: string; label: string; shortLabel: string }> = [
  { id: 'StarlightBurst', label: '星光魔术', shortLabel: '✨魔术' },
  { id: 'StarGift', label: '掌心献星', shortLabel: '✨献星' },
]

export type WheeledForm = 'biped' | 'dog' | 'car'

export const WHEELED_MOTION_PRESETS: Array<{ id: string | null; label: string }> = [
  { id: null, label: '静止' },
  { id: 'Idle', label: '待机平衡' },
  { id: 'SpinDrift', label: '360°漂移' },
  { id: 'OrbToss', label: '抛星光球' },
  { id: 'WaveSmile', label: '挥手眨眼' },
  { id: 'WheelHop', label: '原地小跳' },
  { id: 'SaluteBow', label: '欠身敬礼' },
]

export const WHEELED_DOG_MOTION_PRESETS: Array<{ id: string; label: string }> = [
  { id: 'DogIdle', label: '狗态待机' },
  { id: 'DogTrot', label: '前爪小跑' },
  { id: 'DogSitShake', label: '坐下握手' },
  { id: 'DogPlayBow', label: '撒娇俯身' },
]

export const WHEELED_CAR_MOTION_PRESETS: Array<{ id: string; label: string }> = [
  { id: 'CarIdle', label: '低趴怠速' },
  { id: 'CarCruise', label: '四轮巡航' },
  { id: 'CarDrift', label: '四轮漂移' },
]

export const HUMANOID_MOTION_PRESETS = BASIC_MOTION_PRESETS

export type HeadMaskId = 'default' | 'spider' | 'miles' | 'gwen' | 'iron'

export interface HeadMaskPreset {
  id: HeadMaskId
  label: string
  subtitle: string
  accentColor: string
  scanColor: string
  swatchGradient: string
}

export const HEAD_MASK_PRESETS: HeadMaskPreset[] = [
  {
    id: 'default',
    label: '经典启元',
    subtitle: '平顺白盔 · 曜黑面屏',
    accentColor: '#38e8ff',
    scanColor: '#38e8ff',
    swatchGradient: 'linear-gradient(135deg, #dce3ec 0%, #334155 58%, #38e8ff 100%)',
  },
  {
    id: 'spider',
    label: '彼得·帕克',
    subtitle: '平行宇宙 · 经典红黑蛛网',
    accentColor: '#ff2a4b',
    scanColor: '#ff3b5c',
    swatchGradient: 'linear-gradient(135deg, #e11d48 0%, #881337 56%, #f8fafc 100%)',
  },
  {
    id: 'miles',
    label: '迈尔斯',
    subtitle: '平行宇宙 · 黑红涂鸦蛛网',
    accentColor: '#ff1f40',
    scanColor: '#ff1f40',
    swatchGradient: 'linear-gradient(135deg, #0f172a 0%, #1e1b2e 48%, #ff1f40 100%)',
  },
  {
    id: 'gwen',
    label: '格温幽灵',
    subtitle: '平行宇宙 · 白兜帽粉青内衬',
    accentColor: '#ff3da5',
    scanColor: '#22e5ff',
    swatchGradient: 'linear-gradient(135deg, #f8fafc 0%, #ff3da5 56%, #22e5ff 100%)',
  },
  {
    id: 'iron',
    label: '钢铁侠',
    subtitle: '硬核折面 · 3D 钛金机甲',
    accentColor: '#fbbf24',
    scanColor: '#fbbf24',
    swatchGradient: 'linear-gradient(135deg, #991b1b 0%, #d97706 50%, #fef08a 100%)',
  },
]
