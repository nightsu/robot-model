import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import type { MaterialConfig } from '../types'

interface PlaceholderProps {
  config: MaterialConfig
}

function useRobotMaterials(config: MaterialConfig) {
  return useMemo(() => {
    const shellRoughness = THREE.MathUtils.lerp(0.46, 0.24, config.surfaceSheen)
    const whiteShell = new THREE.MeshPhysicalMaterial({
      color: '#dfe3e8',
      roughness: shellRoughness,
      metalness: 0.03,
      clearcoat: THREE.MathUtils.lerp(0.0, 0.35, config.surfaceSheen),
      clearcoatRoughness: 0.24,
      envMapIntensity: 0.78,
    })

    const whiteAccent = new THREE.MeshPhysicalMaterial({
      color: '#cdd3dc',
      roughness: Math.min(0.65, shellRoughness + 0.06),
      metalness: 0.04,
      clearcoat: 0.0,
      envMapIntensity: 0.7,
    })

    const jointMetal = new THREE.MeshStandardMaterial({
      color: '#343a44',
      roughness: 0.45,
      metalness: 0.72,
      envMapIntensity: 0.9,
    })

    const darkRubber = new THREE.MeshStandardMaterial({
      color: '#1b1f26',
      roughness: 0.85,
      metalness: 0.02,
    })

    const visorGlass = new THREE.MeshPhysicalMaterial({
      color: '#0b0f16',
      roughness: 0.05,
      metalness: 0.14,
      clearcoat: 1.0,
      clearcoatRoughness: 0.04,
      envMapIntensity: 1.35,
    })

    const cyanGlow = new THREE.MeshStandardMaterial({
      color: '#9bf4ff',
      emissive: '#35e8ff',
      emissiveIntensity: config.emissiveBoost,
      roughness: 0.15,
      metalness: 0.0,
      toneMapped: false,
    })

    return {
      whiteShell,
      whiteAccent,
      jointMetal,
      darkRubber,
      visorGlass,
      cyanGlow,
    }
  }, [config.surfaceSheen, config.emissiveBoost])
}

/**
 * Stand-in sleek humanoid robot matching the left robot silhouette.
 * Feet rest flush on y = 0, total height ~1.76m.
 */
export function HumanoidPlaceholder({ config }: PlaceholderProps) {
  const upperBodyRef = useRef<THREE.Group>(null)
  const headRef = useRef<THREE.Group>(null)
  const mats = useRobotMaterials(config)

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime()
    if (upperBodyRef.current) {
      upperBodyRef.current.position.y = 0.94 + Math.sin(t * 1.6) * 0.012
      upperBodyRef.current.rotation.z = Math.sin(t * 0.7) * 0.012
    }
    if (headRef.current) {
      headRef.current.rotation.y = Math.sin(t * 0.65) * 0.12
      headRef.current.rotation.x = Math.sin(t * 1.2) * 0.03
    }
  })

  return (
    <group name="humanoid_placeholder">
      {/* Pelvis / Hips */}
      <group position={[0, 0.88, 0]}>
        <mesh material={mats.whiteShell} castShadow receiveShadow scale={[1.15, 0.85, 0.88]}>
          <capsuleGeometry args={[0.105, 0.06, 12, 24]} />
        </mesh>
        <mesh position={[0, 0.08, 0]} material={mats.jointMetal} castShadow receiveShadow>
          <cylinderGeometry args={[0.095, 0.105, 0.075, 24]} />
        </mesh>
      </group>

      {/* Upper Body */}
      <group ref={upperBodyRef} position={[0, 0.94, 0]}>
        {/* Abdomen */}
        <mesh position={[0, 0.11, 0]} material={mats.whiteAccent} castShadow receiveShadow scale={[1.05, 1, 0.78]}>
          <cylinderGeometry args={[0.125, 0.102, 0.16, 24]} />
        </mesh>
        <mesh position={[0, 0.21, 0]} material={mats.jointMetal} castShadow receiveShadow>
          <cylinderGeometry args={[0.118, 0.112, 0.06, 24]} />
        </mesh>

        {/* Chest Armor */}
        <mesh position={[0, 0.34, 0]} material={mats.whiteShell} castShadow receiveShadow scale={[1.25, 1.0, 0.82]}>
          <capsuleGeometry args={[0.145, 0.1, 14, 28]} />
        </mesh>
        {/* Subtle Chest Glowing Indicator */}
        <mesh position={[0, 0.345, 0.132]} material={mats.cyanGlow}>
          <boxGeometry args={[0.09, 0.016, 0.014]} />
        </mesh>

        {/* Neck */}
        <mesh position={[0, 0.51, 0]} material={mats.jointMetal} castShadow receiveShadow>
          <cylinderGeometry args={[0.052, 0.065, 0.1, 20]} />
        </mesh>

        {/* Head */}
        <group ref={headRef} position={[0, 0.65, 0.01]}>
          <mesh material={mats.whiteShell} castShadow receiveShadow scale={[0.92, 1.12, 1.0]}>
            <sphereGeometry args={[0.128, 32, 32]} />
          </mesh>
          {/* Curved Visor Face */}
          <mesh position={[0, -0.004, 0.046]} material={mats.visorGlass} scale={[0.82, 0.94, 0.72]}>
            <sphereGeometry args={[0.112, 32, 24]} />
          </mesh>
          {/* Glowing Cyan Almond Eyes */}
          <mesh
            position={[-0.036, 0.008, 0.124]}
            rotation={[0, -0.22, -0.28]}
            scale={[1.45, 0.65, 0.45]}
            material={mats.cyanGlow}
          >
            <sphereGeometry args={[0.015, 16, 16]} />
          </mesh>
          <mesh
            position={[0.036, 0.008, 0.124]}
            rotation={[0, 0.22, 0.28]}
            scale={[1.45, 0.65, 0.45]}
            material={mats.cyanGlow}
          >
            <sphereGeometry args={[0.015, 16, 16]} />
          </mesh>
        </group>

        {/* Left & Right Arms (A-Pose) */}
        {([-1, 1] as const).map((side) => (
          <group key={side} position={[side * 0.225, 0.415, 0]} rotation={[0, 0, side * 0.34]}>
            {/* Shoulder joint */}
            <mesh material={mats.jointMetal} castShadow receiveShadow>
              <sphereGeometry args={[0.068, 24, 24]} />
            </mesh>
            {/* Shoulder cap */}
            <mesh position={[side * 0.018, 0.02, 0]} material={mats.whiteShell} castShadow receiveShadow>
              <sphereGeometry args={[0.065, 20, 16, 0, Math.PI * 2, 0, Math.PI * 0.6]} />
            </mesh>
            {/* Upper Arm */}
            <mesh position={[0, -0.145, 0]} material={mats.whiteShell} castShadow receiveShadow>
              <capsuleGeometry args={[0.052, 0.14, 12, 20]} />
            </mesh>
            {/* Elbow joint */}
            <mesh position={[0, -0.285, 0]} rotation={[0, 0, Math.PI / 2]} material={mats.jointMetal} castShadow receiveShadow>
              <cylinderGeometry args={[0.044, 0.044, 0.072, 20]} />
            </mesh>
            {/* Forearm */}
            <mesh position={[0, -0.43, 0.018]} rotation={[-0.14, 0, 0]} material={mats.whiteShell} castShadow receiveShadow>
              <capsuleGeometry args={[0.045, 0.16, 12, 20]} />
            </mesh>
            {/* Wrist joint */}
            <mesh position={[0, -0.56, 0.036]} material={mats.jointMetal} castShadow receiveShadow>
              <sphereGeometry args={[0.03, 16, 16]} />
            </mesh>
            {/* Articulated stylized hand */}
            <group position={[0, -0.615, 0.042]} rotation={[-0.1, side * 0.18, 0]}>
              <mesh material={mats.whiteShell} castShadow receiveShadow scale={[0.72, 1.0, 1.1]}>
                <boxGeometry args={[0.052, 0.068, 0.048]} />
              </mesh>
              {[-0.018, -0.006, 0.006, 0.018].map((zOff, i) => (
                <mesh
                  key={i}
                  position={[0, -0.058, zOff]}
                  material={i % 2 === 0 ? mats.whiteShell : mats.jointMetal}
                  castShadow
                >
                  <capsuleGeometry args={[0.0065, 0.036, 6, 10]} />
                </mesh>
              ))}
            </group>
          </group>
        ))}
      </group>

      {/* Left & Right Legs */}
      {([-1, 1] as const).map((side) => (
        <group key={side} position={[side * 0.125, 0, 0]}>
          {/* Hip joint */}
          <mesh position={[0, 0.82, 0]} material={mats.jointMetal} castShadow receiveShadow>
            <sphereGeometry args={[0.068, 20, 20]} />
          </mesh>
          {/* Thigh */}
          <mesh position={[side * 0.015, 0.62, 0.005]} rotation={[0, 0, side * 0.05]} material={mats.whiteShell} castShadow receiveShadow scale={[0.96, 1, 1.05]}>
            <capsuleGeometry args={[0.072, 0.24, 14, 24]} />
          </mesh>
          {/* Knee joint */}
          <mesh position={[side * 0.025, 0.44, 0.012]} rotation={[0, 0, Math.PI / 2]} material={mats.jointMetal} castShadow receiveShadow>
            <cylinderGeometry args={[0.054, 0.054, 0.095, 20]} />
          </mesh>
          {/* Shin */}
          <mesh position={[side * 0.03, 0.26, -0.008]} material={mats.whiteShell} castShadow receiveShadow scale={[0.88, 1, 1.02]}>
            <capsuleGeometry args={[0.06, 0.22, 12, 22]} />
          </mesh>
          {/* Ankle joint */}
          <mesh position={[side * 0.032, 0.09, -0.005]} material={mats.jointMetal} castShadow receiveShadow>
            <sphereGeometry args={[0.042, 16, 16]} />
          </mesh>
          {/* Boot / Foot flush on y = 0 */}
          <group position={[side * 0.032, 0, 0.045]}>
            <mesh position={[0, 0.042, 0]} material={mats.whiteShell} castShadow receiveShadow scale={[0.88, 0.56, 1.55]}>
              <capsuleGeometry args={[0.058, 0.09, 10, 20]} />
            </mesh>
            <mesh position={[0, 0.014, 0]} material={mats.darkRubber} castShadow receiveShadow>
              <boxGeometry args={[0.092, 0.028, 0.225]} />
            </mesh>
          </group>
        </group>
      ))}
    </group>
  )
}

/**
 * Stand-in wheeled bipedal robot matching the right robot silhouette.
 * Wheels rest tangent to y = 0, total height ~1.72m.
 */
export function WheeledPlaceholder({ config }: PlaceholderProps) {
  const torsoRef = useRef<THREE.Group>(null)
  const wheelLeftRef = useRef<THREE.Group>(null)
  const wheelRightRef = useRef<THREE.Group>(null)
  const mats = useRobotMaterials(config)

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime()
    if (torsoRef.current) {
      torsoRef.current.position.y = 0.89 + Math.sin(t * 1.9 + 0.6) * 0.016
      torsoRef.current.rotation.x = Math.sin(t * 0.9) * 0.025
    }
    const wheelTilt = Math.sin(t * 0.9) * 0.08
    if (wheelLeftRef.current) wheelLeftRef.current.rotation.x = wheelTilt
    if (wheelRightRef.current) wheelRightRef.current.rotation.x = wheelTilt
  })

  const wheelRadius = 0.145

  return (
    <group name="wheeled_placeholder">
      {/* Waist Joint */}
      <mesh position={[0, 0.86, 0]} material={mats.jointMetal} castShadow receiveShadow>
        <cylinderGeometry args={[0.11, 0.115, 0.14, 24]} />
      </mesh>

      {/* Capsule Torso */}
      <group ref={torsoRef} position={[0, 0.89, 0]}>
        <mesh position={[0, 0.31, 0]} material={mats.whiteShell} castShadow receiveShadow scale={[1.18, 1.0, 0.92]}>
          <capsuleGeometry args={[0.185, 0.34, 18, 32]} />
        </mesh>

        {/* Subtle Recessed Front Belly Panel */}
        <mesh position={[0, 0.21, 0.165]} material={mats.whiteAccent} castShadow receiveShadow scale={[1.0, 1.15, 0.22]}>
          <capsuleGeometry args={[0.095, 0.1, 10, 20]} />
        </mesh>

        {/* Side Recessed Ports */}
        {([-1, 1] as const).map((side) => (
          <mesh
            key={side}
            position={[side * 0.212, 0.24, 0.02]}
            rotation={[0, 0, Math.PI / 2]}
            material={mats.jointMetal}
          >
            <capsuleGeometry args={[0.024, 0.08, 6, 12]} />
          </mesh>
        ))}

        {/* Curved Black Oval Face Display */}
        <mesh position={[0, 0.48, 0.088]} material={mats.visorGlass} scale={[1.02, 0.88, 0.72]}>
          <sphereGeometry args={[0.158, 32, 24]} />
        </mesh>
        {/* Glowing Vertical Pill Eyes */}
        <mesh position={[-0.044, 0.485, 0.205]} material={mats.cyanGlow}>
          <capsuleGeometry args={[0.015, 0.036, 8, 14]} />
        </mesh>
        <mesh position={[0.044, 0.485, 0.205]} material={mats.cyanGlow}>
          <capsuleGeometry args={[0.015, 0.036, 8, 14]} />
        </mesh>

        {/* Top Binocular Dual-Lens Camera Pod */}
        <group position={[0, 0.725, 0.01]}>
          <mesh position={[0, -0.045, 0]} material={mats.jointMetal} castShadow>
            <boxGeometry args={[0.09, 0.06, 0.07]} />
          </mesh>
          <mesh material={mats.jointMetal} rotation={[0, 0, Math.PI / 2]} castShadow receiveShadow>
            <capsuleGeometry args={[0.052, 0.135, 10, 20]} />
          </mesh>
          {/* Left & Right Camera Lenses */}
          {([-0.056, 0.056] as const).map((xOff, i) => (
            <group key={i} position={[xOff, 0, 0.046]}>
              <mesh rotation={[Math.PI / 2, 0, 0]} material={mats.visorGlass}>
                <cylinderGeometry args={[0.026, 0.026, 0.02, 20]} />
              </mesh>
              <mesh position={[0, 0, 0.009]} rotation={[Math.PI / 2, 0, 0]} material={mats.darkRubber}>
                <cylinderGeometry args={[0.014, 0.014, 0.01, 16]} />
              </mesh>
            </group>
          ))}
        </group>

        {/* Thick Sleek Paddle Arms (no fingers) */}
        {([-1, 1] as const).map((side) => (
          <group key={side} position={[side * 0.245, 0.46, 0]} rotation={[0, 0, side * 0.26]}>
            {/* Shoulder Joint */}
            <mesh material={mats.jointMetal} castShadow receiveShadow>
              <sphereGeometry args={[0.068, 22, 22]} />
            </mesh>
            {/* Upper Arm */}
            <mesh position={[side * 0.02, -0.175, 0]} material={mats.whiteShell} castShadow receiveShadow scale={[0.92, 1.0, 1.12]}>
              <capsuleGeometry args={[0.068, 0.18, 12, 22]} />
            </mesh>
            {/* Forearm Paddle */}
            <group position={[side * 0.045, -0.45, 0.035]} rotation={[-0.16, 0, side * -0.14]}>
              <mesh material={mats.whiteShell} castShadow receiveShadow scale={[0.88, 1.0, 1.3]}>
                <capsuleGeometry args={[0.064, 0.24, 12, 22]} />
              </mesh>
              {/* Dark recessed inner cutout */}
              <mesh position={[side * -0.026, -0.02, 0.015]} material={mats.darkRubber} scale={[0.5, 1.0, 0.9]}>
                <capsuleGeometry args={[0.042, 0.18, 10, 16]} />
              </mesh>
            </group>
          </group>
        ))}
      </group>

      {/* Left & Right Wheeled Legs */}
      {([-1, 1] as const).map((side) => (
        <group key={side} position={[side * 0.17, 0, 0]}>
          {/* Hip Joint */}
          <mesh position={[0, 0.81, 0]} rotation={[0, 0, Math.PI / 2]} material={mats.jointMetal} castShadow receiveShadow>
            <cylinderGeometry args={[0.056, 0.056, 0.11, 20]} />
          </mesh>
          {/* Sculpted Curved Thigh */}
          <mesh position={[side * 0.035, 0.62, 0.055]} rotation={[-0.28, 0, side * 0.08]} material={mats.whiteShell} castShadow receiveShadow scale={[0.95, 1.0, 1.18]}>
            <capsuleGeometry args={[0.082, 0.24, 14, 24]} />
          </mesh>
          {/* Knee Joint */}
          <mesh position={[side * 0.055, 0.44, 0.11]} rotation={[0, 0, Math.PI / 2]} material={mats.jointMetal} castShadow receiveShadow>
            <cylinderGeometry args={[0.054, 0.054, 0.095, 20]} />
          </mesh>
          {/* Lower Shin sweeping back toward wheel axle */}
          <mesh position={[side * 0.075, 0.28, 0.04]} rotation={[0.42, 0, 0]} material={mats.whiteShell} castShadow receiveShadow scale={[0.88, 1.0, 1.08]}>
            <capsuleGeometry args={[0.06, 0.22, 12, 20]} />
          </mesh>

          {/* Wheel Assembly tangent to y = 0 */}
          <group
            ref={side === -1 ? wheelLeftRef : wheelRightRef}
            position={[side * 0.105, wheelRadius, -0.02]}
          >
            {/* Rubber Tire */}
            <mesh rotation={[0, 0, Math.PI / 2]} material={mats.darkRubber} castShadow receiveShadow>
              <cylinderGeometry args={[wheelRadius, wheelRadius, 0.072, 32]} />
            </mesh>
            {/* Inner Metal Rim */}
            <mesh rotation={[0, 0, Math.PI / 2]} material={mats.jointMetal}>
              <cylinderGeometry args={[wheelRadius * 0.72, wheelRadius * 0.72, 0.076, 28]} />
            </mesh>
            {/* Smooth White Outer Hubcap */}
            <mesh position={[side * 0.03, 0, 0]} rotation={[0, 0, Math.PI / 2]} material={mats.whiteShell} castShadow>
              <cylinderGeometry args={[wheelRadius * 0.62, wheelRadius * 0.68, 0.032, 28]} />
            </mesh>
          </group>
        </group>
      ))}
    </group>
  )
}
