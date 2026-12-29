import { useEffect, useMemo, useRef, type MutableRefObject } from 'react'
import { MeshReflectorMaterial } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import type { LightingMode } from '../types'
import { getColorLuminance } from './LightingRig'
import {
  createWetFloorNormalTexture,
  createWetFloorRoughnessTexture,
} from '../utils/proceduralTextures'

interface StageFloorProps {
  mode: LightingMode
  wetness: number
  studioBg: string
  humanoidPosRef?: MutableRefObject<THREE.Vector3>
  wheeledPosRef?: MutableRefObject<THREE.Vector3>
}

function createContactShadowTexture(): THREE.CanvasTexture {
  const size = 128
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')!
  const grad = ctx.createRadialGradient(size / 2, size / 2, size * 0.06, size / 2, size / 2, size * 0.5)
  grad.addColorStop(0.0, 'rgba(0, 0, 0, 0.85)')
  grad.addColorStop(0.42, 'rgba(0, 0, 0, 0.42)')
  grad.addColorStop(0.75, 'rgba(0, 0, 0, 0.12)')
  grad.addColorStop(1.0, 'rgba(0, 0, 0, 0.0)')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, size, size)
  const tex = new THREE.CanvasTexture(canvas)
  tex.needsUpdate = true
  return tex
}

export function StageFloor({
  mode,
  wetness,
  studioBg,
  humanoidPosRef,
  wheeledPosRef,
}: StageFloorProps) {
  const roughnessMap = useMemo(() => createWetFloorRoughnessTexture(), [])
  const normalMap = useMemo(() => createWetFloorNormalTexture(), [])
  const shadowTex = useMemo(() => createContactShadowTexture(), [])
  const leftFootprintRef = useRef<THREE.Group>(null)
  const rightFootprintRef = useRef<THREE.Group>(null)

  useEffect(() => {
    return () => {
      roughnessMap.dispose()
      normalMap.dispose()
      shadowTex.dispose()
    }
  }, [roughnessMap, normalMap, shadowTex])

  useFrame(() => {
    if (leftFootprintRef.current && humanoidPosRef) {
      leftFootprintRef.current.position.set(humanoidPosRef.current.x, 0, humanoidPosRef.current.z)
    }
    if (rightFootprintRef.current && wheeledPosRef) {
      rightFootprintRef.current.position.set(wheeledPosRef.current.x, 0, wheeledPosRef.current.z)
    }
  })

  if (mode === 'studio') {
    const lum = getColorLuminance(studioBg)
    const isDark = lum < 0.28
    const ringColor = isDark ? '#cbd5e1' : '#e2e8f0'
    const ringOpacity = isDark ? 0.30 : 0.36
    const outerRingOpacity = isDark ? 0.18 : 0.24

    return (
      <group>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.002, 0]}>
          <planeGeometry args={[32, 32]} />
          <meshStandardMaterial color={studioBg} roughness={0.86} metalness={0.01} />
        </mesh>

        {/* Dynamic contact shadow + subtle ring following 奇仔 */}
        <group ref={leftFootprintRef} position={[-1.05, 0, 0]}>
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.0015, 0]}>
            <circleGeometry args={[0.56, 40]} />
            <meshBasicMaterial
              map={shadowTex}
              transparent
              opacity={0.44}
              depthWrite={false}
            />
          </mesh>
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.003, 0]}>
            <ringGeometry args={[0.54, 0.556, 64]} />
            <meshBasicMaterial color="#38e8ff" transparent opacity={ringOpacity} />
          </mesh>
        </group>

        {/* Dynamic contact shadow + subtle ring following 元仔 */}
        <group ref={rightFootprintRef} position={[1.05, 0, 0]}>
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.0015, 0]}>
            <circleGeometry args={[0.56, 40]} />
            <meshBasicMaterial
              map={shadowTex}
              transparent
              opacity={0.44}
              depthWrite={false}
            />
          </mesh>
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.003, 0]}>
            <ringGeometry args={[0.54, 0.556, 64]} />
            <meshBasicMaterial color="#94a3b8" transparent opacity={ringOpacity} />
          </mesh>
        </group>

        {/* Subtle outer stage boundary ring enclosing patrol lanes */}
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.0025, 0]}>
          <ringGeometry args={[2.72, 2.744, 96]} />
          <meshBasicMaterial color={ringColor} transparent opacity={outerRingOpacity} />
        </mesh>
      </group>
    )
  }

  const mixStrength = THREE.MathUtils.lerp(0.65, 2.35, wetness)
  const floorRoughness = THREE.MathUtils.lerp(0.95, 0.42, wetness)
  const normalScaleVal = THREE.MathUtils.lerp(0.06, 0.24, wetness)

  return (
    <group>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]}>
        <planeGeometry args={[32, 32]} />
        <MeshReflectorMaterial
          blur={[320, 120]}
          resolution={1024}
          mixBlur={0.85}
          mixStrength={mixStrength}
          roughness={floorRoughness}
          roughnessMap={roughnessMap}
          normalMap={normalMap}
          normalScale={new THREE.Vector2(normalScaleVal, normalScaleVal)}
          depthScale={1.05}
          minDepthThreshold={0.4}
          maxDepthThreshold={1.4}
          color="#111722"
          metalness={0.58}
          mirror={0.62}
        />
      </mesh>

      {/* Dynamic footprint ring + contact shadow following 奇仔 */}
      <group ref={leftFootprintRef} position={[-1.05, 0, 0]}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.0015, 0]}>
          <circleGeometry args={[0.56, 40]} />
          <meshBasicMaterial
            map={shadowTex}
            transparent
            opacity={0.30}
            depthWrite={false}
          />
        </mesh>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.004, 0]}>
          <ringGeometry args={[0.55, 0.576, 72]} />
          <meshStandardMaterial
            color="#35e8ff"
            emissive="#19d4ff"
            emissiveIntensity={1.35}
            toneMapped={false}
            transparent
            opacity={0.65}
          />
        </mesh>
      </group>

      {/* Dynamic footprint ring + contact shadow following 元仔 */}
      <group ref={rightFootprintRef} position={[1.05, 0, 0]}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.0015, 0]}>
          <circleGeometry args={[0.56, 40]} />
          <meshBasicMaterial
            map={shadowTex}
            transparent
            opacity={0.30}
            depthWrite={false}
          />
        </mesh>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.004, 0]}>
          <ringGeometry args={[0.55, 0.576, 72]} />
          <meshStandardMaterial
            color="#e879f9"
            emissive="#d938ff"
            emissiveIntensity={1.2}
            toneMapped={false}
            transparent
            opacity={0.6}
          />
        </mesh>
      </group>

      {/* Expanded stage boundary ring enclosing patrol lanes */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.003, 0]}>
        <ringGeometry args={[2.72, 2.748, 96]} />
        <meshStandardMaterial
          color="#64748b"
          emissive="#38bdf8"
          emissiveIntensity={0.45}
          transparent
          opacity={0.42}
        />
      </mesh>
    </group>
  )
}
