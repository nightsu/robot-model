import { useEffect, useRef, type ComponentRef, type MutableRefObject } from 'react'
import { OrbitControls } from '@react-three/drei'
import { useFrame, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import type { CameraPreset } from '../types'

interface CameraRigProps {
  preset: CameraPreset
  resetSignal: number
  humanoidPosRef?: MutableRefObject<THREE.Vector3>
  wheeledPosRef?: MutableRefObject<THREE.Vector3>
}

function getAdaptedGoal(
  preset: CameraPreset,
  aspect: number,
  humanoidPos?: THREE.Vector3,
  wheeledPos?: THREE.Vector3
): { pos: [number, number, number]; target: [number, number, number] } {
  if (preset === 'both') {
    if (aspect >= 1.25) {
      return {
        pos: [0, 1.46, 4.65],
        target: [0, 0.96, 0],
      }
    }
    const z = THREE.MathUtils.clamp(
      1.75 / (Math.tan(THREE.MathUtils.degToRad(20)) * Math.max(aspect, 0.25)),
      4.65,
      9.8
    )
    return {
      pos: [0, 1.46 + (z - 4.65) * 0.1, z],
      target: [0, 0.84, 0],
    }
  }

  const focusPos = preset === 'humanoid' ? humanoidPos : wheeledPos
  const rx = focusPos ? focusPos.x : preset === 'humanoid' ? -1.05 : 1.05
  const rz = focusPos ? focusPos.z : 0
  const dist =
    aspect < 0.85
      ? THREE.MathUtils.clamp((3.35 / Math.max(aspect, 0.42)) * 0.58, 3.85, 5.35)
      : 3.78
  const targetY = aspect < 0.85 ? 0.96 : 1.04

  return {
    pos: [rx, 1.42, rz + dist],
    target: [rx, targetY, rz],
  }
}

export function CameraRig({
  preset,
  resetSignal,
  humanoidPosRef,
  wheeledPosRef,
}: CameraRigProps) {
  const controlsRef = useRef<ComponentRef<typeof OrbitControls>>(null)
  const { camera, size } = useThree()
  const aspect = size.width / Math.max(size.height, 1)

  const goalPos = useRef(new THREE.Vector3(0, 1.46, 4.65))
  const goalTarget = useRef(new THREE.Vector3(0, 0.96, 0))
  const isTransitioning = useRef(false)
  const lastAspectRef = useRef(aspect)
  const lastPresetRef = useRef<CameraPreset>(preset)
  const lastResetRef = useRef(resetSignal)
  const prevFocusRef = useRef<THREE.Vector3 | null>(null)

  useEffect(() => {
    const aspectChanged = Math.abs(aspect - lastAspectRef.current) > 0.08
    const presetChanged = preset !== lastPresetRef.current
    const resetChanged = resetSignal !== lastResetRef.current
    if (!aspectChanged && !presetChanged && !resetChanged && prevFocusRef.current !== null) {
      return
    }

    lastAspectRef.current = aspect
    lastPresetRef.current = preset
    lastResetRef.current = resetSignal

    const goal = getAdaptedGoal(preset, aspect, humanoidPosRef?.current, wheeledPosRef?.current)
    goalPos.current.set(...goal.pos)
    goalTarget.current.set(...goal.target)
    isTransitioning.current = true

    if (preset === 'humanoid' && humanoidPosRef) {
      prevFocusRef.current = humanoidPosRef.current.clone()
    } else if (preset === 'wheeled' && wheeledPosRef) {
      prevFocusRef.current = wheeledPosRef.current.clone()
    } else {
      prevFocusRef.current = null
    }
  }, [preset, resetSignal, aspect, humanoidPosRef, wheeledPosRef])

  useFrame((_, delta) => {
    const controls = controlsRef.current
    if (!controls) return

    // Follow moving robot seamlessly when locked onto single-robot focus preset
    if (preset === 'humanoid' || preset === 'wheeled') {
      const livePos = preset === 'humanoid' ? humanoidPosRef?.current : wheeledPosRef?.current
      if (livePos) {
        if (!prevFocusRef.current) {
          prevFocusRef.current = livePos.clone()
        } else {
          const dx = livePos.x - prevFocusRef.current.x
          const dz = livePos.z - prevFocusRef.current.z
          if (Math.abs(dx) > 1e-5 || Math.abs(dz) > 1e-5) {
            goalPos.current.x += dx
            goalPos.current.z += dz
            goalTarget.current.x += dx
            goalTarget.current.z += dz
            if (!isTransitioning.current) {
              camera.position.x += dx
              camera.position.z += dz
              controls.target.x += dx
              controls.target.z += dz
              controls.update()
            }
            prevFocusRef.current.copy(livePos)
          }
        }
      }
    }

    if (!isTransitioning.current) return
    const step = 1 - Math.exp(-delta * 6.5)
    camera.position.lerp(goalPos.current, step)
    controls.target.lerp(goalTarget.current, step)
    controls.update()

    if (
      camera.position.distanceTo(goalPos.current) < 0.015 &&
      controls.target.distanceTo(goalTarget.current) < 0.015
    ) {
      isTransitioning.current = false
    }
  })

  return (
    <OrbitControls
      ref={controlsRef}
      makeDefault
      enableDamping
      dampingFactor={0.06}
      minDistance={0.55}
      maxDistance={13.5}
      maxPolarAngle={Math.PI / 2 - 0.02}
      onStart={() => {
        isTransitioning.current = false
      }}
    />
  )
}
