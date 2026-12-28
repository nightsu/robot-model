import { useMemo } from 'react'
import { MeshReflectorMaterial } from '@react-three/drei'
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
}

export function StageFloor({ mode, wetness, studioBg }: StageFloorProps) {
  const roughnessMap = useMemo(() => createWetFloorRoughnessTexture(), [])
  const normalMap = useMemo(() => createWetFloorNormalTexture(), [])

  if (mode === 'studio') {
    const lum = getColorLuminance(studioBg)
    const isDark = lum < 0.28
    const ringColor = isDark ? '#cbd5e1' : '#64748b'
    const ringOpacity = isDark ? 0.28 : 0.34

    return (
      <group>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.002, 0]}>
          <planeGeometry args={[32, 32]} />
          <meshStandardMaterial color={studioBg} roughness={0.86} metalness={0.01} />
        </mesh>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[-1.05, 0.003, 0]}>
          <ringGeometry args={[0.56, 0.576, 64]} />
          <meshBasicMaterial color={ringColor} transparent opacity={ringOpacity} />
        </mesh>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[1.05, 0.003, 0]}>
          <ringGeometry args={[0.56, 0.576, 64]} />
          <meshBasicMaterial color={ringColor} transparent opacity={ringOpacity} />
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

      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[-1.05, 0.004, 0]}>
        <ringGeometry args={[0.58, 0.605, 72]} />
        <meshStandardMaterial
          color="#35e8ff"
          emissive="#19d4ff"
          emissiveIntensity={1.35}
          toneMapped={false}
          transparent
          opacity={0.65}
        />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[1.05, 0.004, 0]}>
        <ringGeometry args={[0.58, 0.605, 72]} />
        <meshStandardMaterial
          color="#e879f9"
          emissive="#d938ff"
          emissiveIntensity={1.2}
          toneMapped={false}
          transparent
          opacity={0.6}
        />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.003, 0]}>
        <ringGeometry args={[2.18, 2.205, 96]} />
        <meshStandardMaterial
          color="#64748b"
          emissive="#38bdf8"
          emissiveIntensity={0.45}
          transparent
          opacity={0.4}
        />
      </mesh>
    </group>
  )
}
