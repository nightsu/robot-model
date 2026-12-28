import { useEffect, useRef, type ComponentRef } from 'react'
import { OrbitControls } from '@react-three/drei'
import { useFrame, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import type { CameraPreset } from '../types'

interface CameraRigProps {
  preset: CameraPreset
  resetSignal: number
}

const PRESETS: Record<CameraPreset, { pos: [number, number, number]; target: [number, number, number] }> = {
  both: {
    pos: [0, 1.46, 4.65],
    target: [0, 0.98, 0],
  },
  humanoid: {
    pos: [-1.05, 1.42, 3.78],
    target: [-1.05, 1.06, 0],
  },
  wheeled: {
    pos: [1.05, 1.42, 3.78],
    target: [1.05, 1.02, 0],
  },
}

export function CameraRig({ preset, resetSignal }: CameraRigProps) {
  const controlsRef = useRef<ComponentRef<typeof OrbitControls>>(null)
  const { camera } = useThree()

  const goalPos = useRef(new THREE.Vector3(...PRESETS.both.pos))
  const goalTarget = useRef(new THREE.Vector3(...PRESETS.both.target))
  const isTransitioning = useRef(false)

  useEffect(() => {
    const p = PRESETS[preset]
    goalPos.current.set(...p.pos)
    goalTarget.current.set(...p.target)
    isTransitioning.current = true
  }, [preset, resetSignal])

  useFrame((_, delta) => {
    if (!isTransitioning.current || !controlsRef.current) return
    const step = 1 - Math.exp(-delta * 6.5)
    camera.position.lerp(goalPos.current, step)
    controlsRef.current.target.lerp(goalTarget.current, step)
    controlsRef.current.update()

    if (
      camera.position.distanceTo(goalPos.current) < 0.015 &&
      controlsRef.current.target.distanceTo(goalTarget.current) < 0.015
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
      maxDistance={8.5}
      maxPolarAngle={Math.PI / 2 - 0.02}
      onStart={() => {
        isTransitioning.current = false
      }}
    />
  )
}
