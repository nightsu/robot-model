import { useEffect, useMemo, useRef, type MutableRefObject } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'

interface WheeledEyeTransferVfxProps {
  wheeledRoot: THREE.Object3D
  activeClip: string | null
  phaseRef: MutableRefObject<number>
  emissiveBoost: number
}

function clamp01(v: number) {
  return v < 0 ? 0 : v > 1 ? 1 : v
}

export function WheeledEyeTransferVfx({
  wheeledRoot,
  activeClip,
  phaseRef,
  emissiveBoost,
}: WheeledEyeTransferVfxProps) {
  const orbGroupRef = useRef<THREE.Group | null>(null)
  const orbCoreMatRef = useRef<THREE.MeshBasicMaterial | null>(null)
  const orbHaloMatRef = useRef<THREE.MeshBasicMaterial | null>(null)

  const worldStart = useMemo(() => new THREE.Vector3(), [])
  const worldEnd = useMemo(() => new THREE.Vector3(), [])
  const worldPos = useMemo(() => new THREE.Vector3(), [])
  const localPos = useMemo(() => new THREE.Vector3(), [])
  const localOffset = useMemo(() => new THREE.Vector3(), [])
  const invParent = useMemo(() => new THREE.Matrix4(), [])

  const refs = useMemo(() => {
    const chestEyeMats: THREE.MeshStandardMaterial[] = []
    const dogEyeMats: THREE.MeshStandardMaterial[] = []
    const stripMats: THREE.MeshStandardMaterial[] = []
    let torsoObj: THREE.Object3D | null = null
    let headPodObj: THREE.Object3D | null = null
    let chestEyeL: THREE.Object3D | null = null
    let chestEyeR: THREE.Object3D | null = null
    let dogEyeL: THREE.Object3D | null = null
    let dogEyeR: THREE.Object3D | null = null
    const seen = new Set<THREE.Material>()

    wheeledRoot.traverse((obj) => {
      if (obj.name === 'Torso') torsoObj = obj
      else if (obj.name === 'HeadPod') headPodObj = obj
      else if (obj.name === 'Eye_Left') chestEyeL = obj
      else if (obj.name === 'Eye_Right') chestEyeR = obj
      else if (obj.name === 'HeadPod_Eye_Left') dogEyeL = obj
      else if (obj.name === 'HeadPod_Eye_Right') dogEyeR = obj

      if (!(obj as THREE.Mesh).isMesh) return
      const mesh = obj as THREE.Mesh
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
      for (const m of mats) {
        if (!(m instanceof THREE.MeshStandardMaterial) || seen.has(m)) continue
        seen.add(m)
        if (m.name === 'Mat_CyanLED') chestEyeMats.push(m)
        else if (m.name === 'Mat_DogEyeLED') dogEyeMats.push(m)
        else if (m.name === 'Mat_EyeTransferStrip') stripMats.push(m)
      }
    })

    return {
      chestEyeMats,
      dogEyeMats,
      stripMats,
      torsoObj: torsoObj as THREE.Object3D | null,
      headPodObj: headPodObj as THREE.Object3D | null,
      chestEyeL: chestEyeL as THREE.Object3D | null,
      chestEyeR: chestEyeR as THREE.Object3D | null,
      dogEyeL: dogEyeL as THREE.Object3D | null,
      dogEyeR: dogEyeR as THREE.Object3D | null,
    }
  }, [wheeledRoot])

  useEffect(() => {
    return () => {
      // Restore defaults on unmount
      for (const m of refs.chestEyeMats) m.emissiveIntensity = emissiveBoost
      for (const m of refs.dogEyeMats) m.emissiveIntensity = 0
      for (const m of refs.stripMats) m.emissiveIntensity = 0
    }
  }, [refs, emissiveBoost])

  useFrame(() => {
    const u = phaseRef.current
    const boost = emissiveBoost
    let chestIntensity = boost
    let dogIntensity = 0
    let stripPulse = 0
    let orbProgress: number | null = null

    if (activeClip === 'ToDog') {
      const t = clamp01((u - 0.54) / 0.20)
      chestIntensity = (1 - t) * boost
      dogIntensity = t * boost
      const bell = Math.sin(Math.PI * t)
      stripPulse = bell * bell * 5.2
      if (u >= 0.53 && u <= 0.75) {
        orbProgress = t
      }
    } else if (activeClip === 'ToCar') {
      const t = clamp01((u - 0.50) / 0.20)
      chestIntensity = (1 - t) * boost
      dogIntensity = t * boost * 1.12
      const bell = Math.sin(Math.PI * t)
      stripPulse = bell * bell * 5.4
      if (u >= 0.49 && u <= 0.71) {
        orbProgress = t
      }
    } else if (activeClip === 'ToBiped') {
      const t = clamp01((u - 0.26) / 0.20)
      dogIntensity = (1 - t) * boost
      chestIntensity = t * boost
      const bell = Math.sin(Math.PI * t)
      stripPulse = bell * bell * 5.2
      if (u >= 0.25 && u <= 0.47) {
        orbProgress = 1 - t
      }
    } else if (activeClip === 'CarToBiped') {
      const t = clamp01((u - 0.30) / 0.20)
      dogIntensity = (1 - t) * boost * 1.12
      chestIntensity = t * boost
      const bell = Math.sin(Math.PI * t)
      stripPulse = bell * bell * 5.4
      if (u >= 0.29 && u <= 0.51) {
        orbProgress = 1 - t
      }
    } else if (
      activeClip === 'DogIdle' ||
      activeClip === 'DogTrot' ||
      activeClip === 'DogSitShake' ||
      activeClip === 'DogPlayBow' ||
      activeClip === 'DogToCar' ||
      activeClip === 'CarToDog'
    ) {
      chestIntensity = 0
      dogIntensity = boost
      stripPulse = 0
    } else if (activeClip === 'CarIdle' || activeClip === 'CarCruise' || activeClip === 'CarDrift') {
      chestIntensity = 0
      dogIntensity = boost * 1.18
      stripPulse = 0
    }

    for (const m of refs.chestEyeMats) m.emissiveIntensity = chestIntensity
    for (const m of refs.dogEyeMats) m.emissiveIntensity = dogIntensity
    for (const m of refs.stripMats) m.emissiveIntensity = stripPulse

    const orbGroup = orbGroupRef.current
    if (!orbGroup) return

    if (orbProgress === null || !refs.torsoObj || !refs.headPodObj) {
      orbGroup.visible = false
      return
    }

    // Determine chest visor top & HeadPod front in world coordinates
    wheeledRoot.updateMatrixWorld(true)
    if (refs.chestEyeL && refs.chestEyeR) {
      refs.chestEyeL.getWorldPosition(worldStart)
      refs.chestEyeR.getWorldPosition(worldPos)
      worldStart.add(worldPos).multiplyScalar(0.5)
    } else {
      refs.torsoObj.getWorldPosition(worldStart)
      localOffset.set(0, 0.35, 0.14).applyQuaternion(refs.torsoObj.getWorldQuaternion(new THREE.Quaternion()))
      worldStart.add(localOffset)
    }

    if (refs.dogEyeL && refs.dogEyeR) {
      refs.dogEyeL.getWorldPosition(worldEnd)
      refs.dogEyeR.getWorldPosition(worldPos)
      worldEnd.add(worldPos).multiplyScalar(0.5)
    } else {
      refs.headPodObj.getWorldPosition(worldEnd)
    }

    worldPos.lerpVectors(worldStart, worldEnd, orbProgress)
    // Gentle forward arc along the curved forehead conduit
    const arc = Math.sin(Math.PI * orbProgress)
    worldPos.y += arc * 0.025

    const parent = orbGroup.parent
    if (parent) {
      parent.updateMatrixWorld(true)
      invParent.copy(parent.matrixWorld).invert()
      localPos.copy(worldPos).applyMatrix4(invParent)
      orbGroup.position.copy(localPos)
    } else {
      orbGroup.position.copy(worldPos)
    }

    const scale = 0.55 + arc * 0.85
    orbGroup.scale.setScalar(scale)
    orbGroup.visible = true
    if (orbCoreMatRef.current) orbCoreMatRef.current.opacity = 0.35 + arc * 0.65
    if (orbHaloMatRef.current) orbHaloMatRef.current.opacity = 0.18 + arc * 0.45
  })

  return (
    <group ref={orbGroupRef} visible={false}>
      <mesh>
        <sphereGeometry args={[0.024, 16, 12]} />
        <meshBasicMaterial
          ref={orbCoreMatRef}
          color="#a8f7ff"
          transparent
          opacity={0.9}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
          toneMapped={false}
        />
      </mesh>
      <mesh>
        <sphereGeometry args={[0.056, 16, 12]} />
        <meshBasicMaterial
          ref={orbHaloMatRef}
          color="#1ee6ff"
          transparent
          opacity={0.45}
          blending={THREE.AdditiveBlending}
          depthWrite={false}
          toneMapped={false}
        />
      </mesh>
    </group>
  )
}
