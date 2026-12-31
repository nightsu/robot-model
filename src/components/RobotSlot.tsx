import {
  Component,
  Suspense,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type MutableRefObject,
  type ReactNode,
} from 'react'
import { useFrame } from '@react-three/fiber'
import { useGLTF } from '@react-three/drei'
import * as THREE from 'three'
import { clone as skeletonClone } from 'three/examples/jsm/utils/SkeletonUtils.js'
import type { HeadMaskId, LightingMode, MaterialConfig, MotionState, RobotSlotId } from '../types'
import { buildIndustrialCadMaterial } from '../utils/industrialMaterials'
import {
  attachBodySkinShader,
  createBodySkinUniforms,
  getHumanoidBodyZone,
  type BodySkinUniforms,
} from '../utils/bodySkinShader'
import {
  attachSpawnRevealShader,
  createSpawnRevealUniforms,
  type SpawnRevealUniforms,
} from '../utils/spawnRevealShader'
import { HoloSpawnVfx, type SpawnPhase } from './HoloSpawnVfx'
import { HeadMaskSystem } from './HeadMaskSystem'
import { StarlightVfx } from './StarlightVfx'
import { WheeledEyeTransferVfx } from './WheeledEyeTransferVfx'
import { WheeledStarlightVfx } from './WheeledStarlightVfx'

const DRACO_DECODER_PATH = '/draco/'

interface ErrorBoundaryState {
  hasError: boolean
}

class ModelErrorBoundary extends Component<
  { resetKey: string | null; onError?: () => void; children: ReactNode },
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { hasError: false }

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true }
  }

  componentDidCatch() {
    this.props.onError?.()
  }

  componentDidUpdate(prevProps: { resetKey: string | null }) {
    if (prevProps.resetKey !== this.props.resetKey && this.state.hasError) {
      this.setState({ hasError: false })
    }
  }

  render() {
    if (this.state.hasError) return null
    return this.props.children
  }
}

interface NormalizedGlbProps {
  slotId: RobotSlotId
  url: string
  targetHeight: number
  config: MaterialConfig
  lightingMode: LightingMode
  spawnUniforms: SpawnRevealUniforms
  bodySkinUniforms?: BodySkinUniforms
  onReadyToReveal: () => void
  steerAngleRef?: MutableRefObject<number>
  duoMasterTimeRef?: MutableRefObject<number>
  isDuoMaster?: boolean
  motion?: MotionState
  duoShowActive?: boolean
  syncSignal?: number
  externalPhaseRef?: MutableRefObject<number>
  customClip?: THREE.AnimationClip | null
  headMask?: HeadMaskId
  headMaskReplay?: number
  oneShotClips?: string[]
  onClipFinished?: (clipName: string) => void
  onClipsLoaded?: (clips: string[]) => void
  onRootReady?: (root: THREE.Object3D | null) => void
}

interface SavedTransform {
  obj: THREE.Object3D
  pos: THREE.Vector3
  quat: THREE.Quaternion
  scale: THREE.Vector3
}

function buildEnhancedMaterial(
  orig: THREE.Material,
  config: MaterialConfig,
  lightingMode: LightingMode
): THREE.Material {
  if (!(orig instanceof THREE.MeshStandardMaterial)) return orig

  const isStudio = lightingMode === 'studio'
  const envIntensity = isStudio ? 0.62 : 0.95
  const roughnessMult = THREE.MathUtils.lerp(1.08, 0.58, config.surfaceSheen)

  const mName = orig.name || ''
  const isCadNamed = mName.startsWith('Mat_')

  // Dedicated handling for multi-material analytical CAD GLBs (4-tier Triplanar industrial PBR)
  if (isCadNamed) {
    return buildIndustrialCadMaterial(orig, config, lightingMode)
  }

  // Textured Blender-refined GLBs
  if (orig instanceof THREE.MeshPhysicalMaterial) {
    const mat = orig.clone()
    if (mat.clearcoatMap) {
      mat.clearcoat = 1.0
      mat.clearcoatRoughness = 0.05
    } else if (config.autoEnhanceGlb) {
      mat.clearcoat = THREE.MathUtils.lerp(0.0, 0.35, config.surfaceSheen)
      mat.clearcoatRoughness = THREE.MathUtils.lerp(0.45, 0.18, config.surfaceSheen)
    }

    if (mat.roughnessMap) {
      mat.roughness = roughnessMult
    }
    mat.envMapIntensity = envIntensity

    if (mat.emissiveMap) {
      mat.emissive.set('#ffffff')
      mat.emissiveIntensity = config.emissiveBoost
      mat.toneMapped = false
    } else if (mat.emissiveIntensity > 0.1) {
      mat.emissiveIntensity = Math.max(mat.emissiveIntensity, config.emissiveBoost * 0.85)
      mat.toneMapped = false
    }
    return mat
  }

  if (!config.autoEnhanceGlb && !orig.emissiveMap) return orig

  const phys = new THREE.MeshPhysicalMaterial({
    color: orig.color.clone(),
    map: orig.map,
    normalMap: orig.normalMap,
    normalScale: orig.normalScale.clone(),
    roughnessMap: orig.roughnessMap,
    metalnessMap: orig.metalnessMap,
    aoMap: orig.aoMap,
    aoMapIntensity: orig.aoMapIntensity,
    emissive: orig.emissiveMap ? new THREE.Color('#ffffff') : orig.emissive.clone(),
    emissiveMap: orig.emissiveMap,
    emissiveIntensity: orig.emissiveMap ? config.emissiveBoost : orig.emissiveIntensity,
    roughness: orig.roughnessMap
      ? roughnessMult
      : THREE.MathUtils.lerp(0.48, 0.28, config.surfaceSheen),
    metalness: orig.metalness,
    clearcoat: THREE.MathUtils.lerp(0.0, 0.25, config.surfaceSheen),
    clearcoatRoughness: THREE.MathUtils.lerp(0.42, 0.22, config.surfaceSheen),
    envMapIntensity: envIntensity,
  })
  if (orig.emissiveMap) {
    phys.toneMapped = false
  }
  return phys
}

function NormalizedGlb({
  slotId,
  url,
  targetHeight,
  config,
  lightingMode,
  spawnUniforms,
  bodySkinUniforms,
  onReadyToReveal,
  steerAngleRef,
  duoMasterTimeRef,
  isDuoMaster = false,
  motion,
  duoShowActive = false,
  syncSignal = 0,
  externalPhaseRef,
  customClip,
  headMask = 'default',
  headMaskReplay = 0,
  oneShotClips,
  onClipFinished,
  onClipsLoaded,
  onRootReady,
}: NormalizedGlbProps) {
  const { scene, animations } = useGLTF(url, DRACO_DECODER_PATH)
  const mixerRef = useRef<THREE.AnimationMixer | null>(null)
  const activeActionRef = useRef<THREE.AnimationAction | null>(null)
  const lastSyncSignalRef = useRef<number>(syncSignal)
  const lastRevealedRootRef = useRef<THREE.Object3D | null>(null)
  const localPhaseRef = useRef<number>(0)
  const phaseRef = externalPhaseRef ?? localPhaseRef

  // 1. Clone hierarchy & normalize scale/grounding ONCE per GLB source (never resets animations!)
  const { normalized, restPose, origMaterials } = useMemo(() => {
    const clone = skeletonClone(scene)
    clone.visible = false
    const savedMaterials = new Map<THREE.Mesh, THREE.Material | THREE.Material[]>()

    clone.traverse((child) => {
      if ((child as THREE.Mesh).isMesh) {
        const mesh = child as THREE.Mesh
        mesh.castShadow = false
        mesh.receiveShadow = false
        savedMaterials.set(mesh, mesh.material)
      }
    })

    // Normalize scale & ground placement flush on y = 0
    const box = new THREE.Box3().setFromObject(clone)
    const size = new THREE.Vector3()
    box.getSize(size)

    const maxAxis = Math.max(size.y, 0.001)
    const scale = targetHeight / maxAxis
    clone.scale.setScalar(scale)

    const scaledBox = new THREE.Box3().setFromObject(clone)
    const scaledCenter = new THREE.Vector3()
    scaledBox.getCenter(scaledCenter)

    clone.position.x -= scaledCenter.x
    clone.position.z -= scaledCenter.z
    clone.position.y -= scaledBox.min.y

    const poseSnapshot: SavedTransform[] = []
    clone.traverse((obj) => {
      poseSnapshot.push({
        obj,
        pos: obj.position.clone(),
        quat: obj.quaternion.clone(),
        scale: obj.scale.clone(),
      })
    })

    return { normalized: clone, restPose: poseSnapshot, origMaterials: savedMaterials }
  }, [scene, targetHeight])

  // Expose normalized root for external BVH/GLB mocap retargeting
  useEffect(() => {
    onRootReady?.(normalized)
    return () => onRootReady?.(null)
  }, [normalized, onRootReady])

  // Report embedded animation clip names
  useEffect(() => {
    if (onClipsLoaded) {
      onClipsLoaded(animations.map((a) => a.name))
    }
  }, [animations, onClipsLoaded])

  // 2. Apply PBR material enhancements + spawn reveal shader synchronously before first paint
  useLayoutEffect(() => {
    const createdMats: THREE.Material[] = []
    origMaterials.forEach((origMat, mesh) => {
      // Let HeadMaskSystem own ALL 5 sculpted 3D head sets on the humanoid robot
      if (
        slotId === 'humanoid' &&
        (mesh.name.startsWith('Head_') ||
          mesh.name.startsWith('HeadSpider_') ||
          mesh.name.startsWith('HeadMiles_') ||
          mesh.name.startsWith('HeadGwen_') ||
          mesh.name.startsWith('HeadIron_'))
      ) {
        return
      }
      if (Array.isArray(origMat)) {
        const nextArr = origMat.map((m) => {
          let next = buildEnhancedMaterial(m, config, lightingMode)
          if (next === m && next instanceof THREE.MeshStandardMaterial) {
            next = next.clone()
          }
          if (next !== m) createdMats.push(next)
          if (
            slotId === 'humanoid' &&
            bodySkinUniforms &&
            (m.name === 'Mat_CeramicWhite' || m.name === 'Mat_ShellAccent')
          ) {
            attachBodySkinShader(next, getHumanoidBodyZone(mesh.name), bodySkinUniforms)
          }
          attachSpawnRevealShader(next, spawnUniforms)
          return next
        })
        mesh.material = nextArr
      } else if (origMat) {
        let next = buildEnhancedMaterial(origMat, config, lightingMode)
        if (next === origMat && next instanceof THREE.MeshStandardMaterial) {
          next = next.clone()
        }
        if (next !== origMat) createdMats.push(next)
        if (
          slotId === 'humanoid' &&
          bodySkinUniforms &&
          (origMat.name === 'Mat_CeramicWhite' || origMat.name === 'Mat_ShellAccent')
        ) {
          attachBodySkinShader(next, getHumanoidBodyZone(mesh.name), bodySkinUniforms)
        }
        attachSpawnRevealShader(next, spawnUniforms)
        mesh.material = next
      }
    })

    normalized.visible = true
    if (lastRevealedRootRef.current !== normalized) {
      lastRevealedRootRef.current = normalized
      onReadyToReveal()
    }

    return () => {
      for (const m of createdMats) {
        m.dispose()
      }
    }
  }, [
    slotId,
    normalized,
    origMaterials,
    lightingMode,
    spawnUniforms,
    bodySkinUniforms,
    onReadyToReveal,
    config.autoEnhanceGlb,
    config.surfaceSheen,
    config.emissiveBoost,
  ])

  // 3. Manage AnimationMixer lifecycle
  useEffect(() => {
    const mixer = new THREE.AnimationMixer(normalized)
    mixerRef.current = mixer
    activeActionRef.current = null
    return () => {
      mixer.stopAllAction()
      mixer.uncacheRoot(normalized)
      mixerRef.current = null
      activeActionRef.current = null
    }
  }, [normalized])

  // 4. Smoothly cross-fade between built-in clips, custom mocap clip, or clean Rest pose
  useEffect(() => {
    const mixer = mixerRef.current
    if (!mixer || !motion) return

    const targetClip =
      motion.activeClip && customClip && motion.activeClip === customClip.name
        ? customClip
        : motion.activeClip
          ? animations.find((a) => a.name === motion.activeClip) ?? null
          : null

    if (!targetClip) {
      mixer.stopAllAction()
      activeActionRef.current = null
      for (const item of restPose) {
        item.obj.position.copy(item.pos)
        item.obj.quaternion.copy(item.quat)
        item.obj.scale.copy(item.scale)
      }
      return
    }

    const isOneShot = Boolean(oneShotClips?.includes(targetClip.name))
    const nextAction = mixer.clipAction(targetClip)
    if (isOneShot) {
      nextAction.setLoop(THREE.LoopOnce, 1)
      nextAction.clampWhenFinished = true
    } else {
      nextAction.setLoop(THREE.LoopRepeat, Infinity)
      nextAction.clampWhenFinished = false
    }
    nextAction.enabled = true

    const prevAction = activeActionRef.current
    const syncChanged = syncSignal !== lastSyncSignalRef.current
    lastSyncSignalRef.current = syncSignal
    if (prevAction === nextAction && !syncChanged) {
      nextAction.paused = !motion.isPlaying
      return
    }

    nextAction.reset()
    nextAction.setEffectiveWeight(1)
    nextAction.setEffectiveTimeScale(1)
    nextAction.play()

    if (prevAction && prevAction !== nextAction) {
      prevAction.crossFadeTo(nextAction, duoShowActive ? 0.32 : isOneShot ? 0.18 : 0.28, false)
    }
    // Evaluate initial frame immediately even if paused
    mixer.update(0)
    phaseRef.current = 0
    nextAction.paused = !motion.isPlaying
    activeActionRef.current = nextAction

    if (isOneShot && onClipFinished) {
      const finishedName = targetClip.name
      const handleFinished = (e: { action: THREE.AnimationAction }) => {
        if (e.action === nextAction) {
          onClipFinished(finishedName)
        }
      }
      mixer.addEventListener('finished', handleFinished)
      return () => {
        mixer.removeEventListener('finished', handleFinished)
      }
    }
  }, [
    animations,
    customClip,
    duoShowActive,
    motion?.activeClip,
    motion?.isPlaying,
    onClipFinished,
    oneShotClips,
    phaseRef,
    restPose,
    syncSignal,
  ])

  const steerBonesRef = useRef<{ left: THREE.Object3D | null; right: THREE.Object3D | null }>({
    left: null,
    right: null,
  })
  const steerQuat = useMemo(() => new THREE.Quaternion(), [])
  const steerAxisY = useMemo(() => new THREE.Vector3(0, 1, 0), [])

  useEffect(() => {
    if (slotId !== 'wheeled') return
    let left: THREE.Object3D | null = null
    let right: THREE.Object3D | null = null
    normalized.traverse((obj) => {
      if (obj.name === 'LeftFrontWheelSteer') left = obj
      else if (obj.name === 'RightFrontWheelSteer') right = obj
    })
    steerBonesRef.current = { left, right }
  }, [slotId, normalized])

  useFrame((_, delta) => {
    const mixer = mixerRef.current
    const act = activeActionRef.current
    if (duoShowActive && motion?.activeClip === 'DuoShow' && act && duoMasterTimeRef) {
      const dur = act.getClip().duration
      if (isDuoMaster) {
        if (mixer && motion.isPlaying) {
          mixer.update(Math.min(delta, 0.05) * motion.speed)
        }
        duoMasterTimeRef.current = Math.min(act.time, Math.max(0, dur - 0.001))
      } else if (mixer) {
        act.time = Math.min(duoMasterTimeRef.current, Math.max(0, dur - 0.001))
        mixer.update(0)
      }
    } else if (mixer && motion?.activeClip && motion.isPlaying) {
      mixer.update(Math.min(delta, 0.05) * motion.speed)
    }
    if (slotId === 'wheeled' && motion?.activeClip === 'CarCruise' && steerAngleRef) {
      const ang = steerAngleRef.current
      if (Math.abs(ang) > 0.001) {
        steerQuat.setFromAxisAngle(steerAxisY, ang)
        if (steerBonesRef.current.left) steerBonesRef.current.left.quaternion.multiply(steerQuat)
        if (steerBonesRef.current.right) steerBonesRef.current.right.quaternion.multiply(steerQuat)
      }
    }
    if (act) {
      const dur = act.getClip().duration
      if (dur > 0.001) {
        phaseRef.current = ((act.time % dur) + dur) % dur / dur
      }
    } else {
      phaseRef.current = 0
    }
  })

  return (
    <>
      <primitive object={normalized} />
      {slotId === 'humanoid' && (
        <HeadMaskSystem
          humanoidRoot={normalized}
          activeMask={headMask}
          replaySignal={headMaskReplay}
          config={config}
          lightingMode={lightingMode}
          spawnUniforms={spawnUniforms}
          bodySkinUniforms={bodySkinUniforms}
        />
      )}
      {slotId === 'humanoid' && !duoShowActive && (
        <StarlightVfx
          targetRoot={normalized}
          activeClip={motion?.activeClip ?? null}
          phaseRef={phaseRef}
          enabled={Boolean(motion?.vfxEnabled)}
          lightingMode={lightingMode}
        />
      )}
      {slotId === 'wheeled' && (
        <WheeledEyeTransferVfx
          wheeledRoot={normalized}
          activeClip={motion?.activeClip ?? null}
          phaseRef={phaseRef}
          emissiveBoost={config.emissiveBoost}
        />
      )}
      {slotId === 'wheeled' && !duoShowActive && (
        <WheeledStarlightVfx
          wheeledRoot={normalized}
          activeClip={motion?.activeClip ?? null}
          phaseRef={phaseRef}
          enabled={Boolean(motion?.vfxEnabled)}
          lightingMode={lightingMode}
        />
      )}
    </>
  )
}

interface RobotSlotProps {
  slotId: RobotSlotId
  position: [number, number, number]
  rotationY?: number
  modelUrl: string | null
  config: MaterialConfig
  lightingMode: LightingMode
  motion?: MotionState
  duoShowActive?: boolean
  syncSignal?: number
  stageRoam?: boolean
  livePosRef?: MutableRefObject<THREE.Vector3>
  externalPhaseRef?: MutableRefObject<number>
  duoMasterTimeRef?: MutableRefObject<number>
  isDuoMaster?: boolean
  customClip?: THREE.AnimationClip | null
  headMask?: HeadMaskId
  headMaskReplay?: number
  oneShotClips?: string[]
  onClipFinished?: (clipName: string) => void
  onClipsLoaded?: (clips: string[]) => void
  onRootReady?: (root: THREE.Object3D | null) => void
}

function shortestAngleDiff(from: number, to: number): number {
  let diff = ((to - from + Math.PI) % (Math.PI * 2)) - Math.PI
  if (diff < -Math.PI) diff += Math.PI * 2
  return diff
}

export function RobotSlot({
  slotId,
  position,
  rotationY = 0,
  modelUrl,
  config,
  lightingMode,
  motion,
  duoShowActive = false,
  syncSignal,
  stageRoam = true,
  livePosRef,
  externalPhaseRef,
  duoMasterTimeRef,
  isDuoMaster,
  customClip,
  headMask,
  headMaskReplay,
  oneShotClips,
  onClipFinished,
  onClipsLoaded,
  onRootReady,
}: RobotSlotProps) {
  const slotGroupRef = useRef<THREE.Group>(null)
  const internalPhaseRef = useRef<number>(0)
  const steerAngleRef = useRef<number>(0)
  const phaseRef = externalPhaseRef ?? internalPhaseRef

  const locoRef = useRef({
    x: position[0],
    z: position[2],
    yaw: rotationY,
    bank: 0,
    ovalPsi: 0,
    wasRoam: false,
  })

  useEffect(() => {
    if (slotGroupRef.current) {
      slotGroupRef.current.rotation.order = 'YXZ'
    }
  }, [])

  useFrame((_, rawDelta) => {
    const group = slotGroupRef.current
    if (!group) return
    const dt = Math.min(rawDelta, 0.05)
    const loco = locoRef.current
    const clip = motion?.activeClip ?? null
    const isPlaying = Boolean(motion?.isPlaying)
    const speedMult = motion?.speed ?? 1
    const homeX = position[0]
    const homeZ = position[2]

    // Non-overlapping left/right oval patrol lanes inside the 2.72m stage ring
    const cx = slotId === 'humanoid' ? -1.14 : 1.14
    const cz = 0.04
    const rx = 0.54
    const rz = 1.02
    const dirSign = slotId === 'humanoid' ? 1 : -1

    const isOvalRoam =
      stageRoam &&
      !duoShowActive &&
      ((slotId === 'humanoid' && (clip === 'Walk' || clip === 'Run' || clip === 'HeroLeap')) ||
        (slotId === 'wheeled' && (clip === 'DogTrot' || clip === 'CarCruise')))

    if (duoShowActive || !stageRoam) {
      const step = 1 - Math.exp(-dt * 6.5)
      loco.x += (homeX - loco.x) * step
      loco.z += (homeZ - loco.z) * step
      loco.yaw += shortestAngleDiff(loco.yaw, rotationY) * step
      loco.bank += (0 - loco.bank) * step
      steerAngleRef.current += (0 - steerAngleRef.current) * step
      loco.wasRoam = false
    } else if (isOvalRoam) {
      if (!loco.wasRoam) {
        const dx = (loco.x - cx) * dirSign
        const dz = loco.z - cz
        loco.ovalPsi = Math.atan2(dz / rz, dx / rx)
        loco.wasRoam = true
      }

      const u = phaseRef.current
      let linearSpeed = 0
      let maxBank = 0.03
      if (clip === 'Walk') {
        linearSpeed = 0.86 * speedMult
        maxBank = 0.025
      } else if (clip === 'Run') {
        linearSpeed = 1.82 * speedMult
        maxBank = 0.065
      } else if (clip === 'DogTrot') {
        linearSpeed = 0.96 * speedMult
        maxBank = 0.045
      } else if (clip === 'CarCruise') {
        linearSpeed = 1.68 * speedMult
        maxBank = 0.075
      } else if (clip === 'HeroLeap') {
        // Match exact airborne window [0.36, 0.65] with constant-vx ballistic cruise profile
        if (u >= 0.36 && u <= 0.65) {
          const p = (u - 0.36) / 0.29
          const edge = Math.min(1, p / 0.12, (1 - p) / 0.12)
          const cruise = edge * edge * (3 - 2 * edge)
          linearSpeed = 1.75 * cruise * speedMult
          maxBank = 0.03
        }
      }

      const arcDeriv = Math.hypot(rx * Math.sin(loco.ovalPsi), rz * Math.cos(loco.ovalPsi))
      if (isPlaying && linearSpeed > 0.001) {
        loco.ovalPsi += (linearSpeed * dt) / Math.max(arcDeriv, 0.1)
      }

      const tx = cx + dirSign * rx * Math.cos(loco.ovalPsi)
      const tz = cz + rz * Math.sin(loco.ovalPsi)
      const dtx = -dirSign * rx * Math.sin(loco.ovalPsi)
      const dtz = rz * Math.cos(loco.ovalPsi)
      const targetYaw = Math.atan2(dtx, dtz)

      const posStep = 1 - Math.exp(-dt * (clip === 'HeroLeap' ? 7.5 : 5.5))
      const yawStep = 1 - Math.exp(-dt * 7.5)
      if (isPlaying || clip !== 'HeroLeap') {
        loco.x += (tx - loco.x) * posStep
        loco.z += (tz - loco.z) * posStep
      }
      const yawDiff = shortestAngleDiff(loco.yaw, targetYaw)
      loco.yaw += yawDiff * yawStep

      const targetSteer =
        clip === 'CarCruise' && isPlaying
          ? THREE.MathUtils.clamp(yawDiff * 1.35, -0.42, 0.42)
          : 0
      steerAngleRef.current += (targetSteer - steerAngleRef.current) * (1 - Math.exp(-dt * 8.0))

      const targetBank =
        isPlaying && linearSpeed > 0.05
          ? THREE.MathUtils.clamp(-yawDiff * 0.28, -maxBank, maxBank)
          : 0
      loco.bank += (targetBank - loco.bank) * (1 - Math.exp(-dt * 6.0))
    } else if (slotId === 'wheeled' && clip === 'CarDrift') {
      loco.wasRoam = false
      steerAngleRef.current += (0 - steerAngleRef.current) * (1 - Math.exp(-dt * 8.0))
      const u = phaseRef.current
      let targetX = homeX
      let targetZ = homeZ
      let targetBank = 0
      if (u >= 0.12 && u <= 0.86) {
        const p = (u - 0.12) / 0.74
        const env = Math.sin(Math.PI * p)
        targetX = homeX - 0.46 * env * Math.sin(2 * Math.PI * p)
        targetZ = homeZ + 0.42 * env * (1 - Math.cos(2 * Math.PI * p)) * 0.5
        targetBank = 0.075 * env * Math.cos(2 * Math.PI * p)
      }
      const step = 1 - Math.exp(-dt * 7.5)
      loco.x += (targetX - loco.x) * step
      loco.z += (targetZ - loco.z) * step
      loco.yaw += shortestAngleDiff(loco.yaw, rotationY) * step
      loco.bank += (targetBank - loco.bank) * step
    } else if (slotId === 'wheeled' && clip === 'SpinDrift') {
      loco.wasRoam = false
      const u = phaseRef.current
      let targetX = homeX
      let targetZ = homeZ
      let targetBank = 0
      if (u >= 0.16 && u <= 0.82) {
        const p = (u - 0.16) / 0.66
        const env = Math.sin(Math.PI * p)
        targetX = homeX - 0.38 * env * Math.sin(2 * Math.PI * p)
        targetZ = homeZ + 0.34 * env * (1 - Math.cos(2 * Math.PI * p)) * 0.5
        targetBank = 0.055 * env * Math.cos(2 * Math.PI * p)
      }
      const step = 1 - Math.exp(-dt * 7.0)
      loco.x += (targetX - loco.x) * step
      loco.z += (targetZ - loco.z) * step
      loco.yaw += shortestAngleDiff(loco.yaw, rotationY) * step
      loco.bank += (targetBank - loco.bank) * step
    } else if (slotId === 'wheeled' && clip === 'Idle') {
      loco.wasRoam = false
      const u = phaseRef.current
      const sway = 0.024 * Math.sin(u * Math.PI * 2)
      const targetX = homeX + Math.sin(rotationY) * sway
      const targetZ = homeZ + Math.cos(rotationY) * sway
      const step = 1 - Math.exp(-dt * 5.5)
      loco.x += (targetX - loco.x) * step
      loco.z += (targetZ - loco.z) * step
      loco.yaw += shortestAngleDiff(loco.yaw, rotationY) * step
      loco.bank += (0 - loco.bank) * step
    } else {
      loco.wasRoam = false
      const step = 1 - Math.exp(-dt * 6.0)
      loco.x += (homeX - loco.x) * step
      loco.z += (homeZ - loco.z) * step
      loco.yaw += shortestAngleDiff(loco.yaw, rotationY) * step
      loco.bank += (0 - loco.bank) * step
    }

    group.position.set(loco.x, position[1], loco.z)
    group.rotation.set(0, loco.yaw, loco.bank)
    if (livePosRef) {
      livePosRef.current.set(loco.x, 0, loco.z)
    }
  })

  const targetHeight = slotId === 'humanoid' ? 1.76 : 1.66
  const spawnUniformsRef = useRef<SpawnRevealUniforms | null>(null)
  if (!spawnUniformsRef.current) {
    spawnUniformsRef.current = createSpawnRevealUniforms('#34e8ff')
  }
  const bodySkinUniformsRef = useRef<BodySkinUniforms | null>(null)
  if (slotId === 'humanoid' && !bodySkinUniformsRef.current) {
    bodySkinUniformsRef.current = createBodySkinUniforms(headMask ?? 'default')
  }
  const [spawnPhase, setSpawnPhase] = useState<SpawnPhase>('loading')

  useLayoutEffect(() => {
    const u = spawnUniformsRef.current!
    u.uSpawnActive.value = 1
    u.uSpawnY.value = -0.15
    u.uSpawnFlash.value = 0
    setSpawnPhase('loading')
  }, [modelUrl])

  const handleReadyToReveal = useCallback(() => {
    setSpawnPhase('materializing')
  }, [])

  const handleMaterializeComplete = useCallback(() => {
    setSpawnPhase('ready')
  }, [])

  const handleModelError = useCallback(() => {
    setSpawnPhase('error')
  }, [])

  return (
    <group ref={slotGroupRef} position={position} rotation={[0, rotationY, 0]}>
      <HoloSpawnVfx
        slotId={slotId}
        targetHeight={targetHeight}
        phase={spawnPhase}
        spawnUniforms={spawnUniformsRef.current}
        lightingMode={lightingMode}
        onMaterializeComplete={handleMaterializeComplete}
      />
      {modelUrl && (
        <ModelErrorBoundary resetKey={modelUrl} onError={handleModelError}>
          <Suspense fallback={null}>
            <NormalizedGlb
              slotId={slotId}
              url={modelUrl}
              targetHeight={targetHeight}
              config={config}
              lightingMode={lightingMode}
              spawnUniforms={spawnUniformsRef.current}
              bodySkinUniforms={bodySkinUniformsRef.current ?? undefined}
              onReadyToReveal={handleReadyToReveal}
              steerAngleRef={steerAngleRef}
              duoMasterTimeRef={duoMasterTimeRef}
              isDuoMaster={isDuoMaster}
              motion={motion}
              duoShowActive={duoShowActive}
              syncSignal={syncSignal}
              externalPhaseRef={phaseRef}
              customClip={customClip}
              headMask={headMask}
              headMaskReplay={headMaskReplay}
              oneShotClips={oneShotClips}
              onClipFinished={onClipFinished}
              onClipsLoaded={onClipsLoaded}
              onRootReady={onRootReady}
            />
          </Suspense>
        </ModelErrorBoundary>
      )}
    </group>
  )
}
