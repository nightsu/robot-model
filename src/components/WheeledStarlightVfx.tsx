import { useEffect, useMemo, useRef, type MutableRefObject } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import type { LightingMode } from '../types'

interface WheeledStarlightVfxProps {
  wheeledRoot: THREE.Object3D
  activeClip: string | null
  phaseRef: MutableRefObject<number>
  enabled: boolean
  lightingMode: LightingMode
}

function clamp01(v: number): number {
  return Math.max(0, Math.min(1, v))
}

function smoothstep(t: number): number {
  const x = clamp01(t)
  return x * x * (3 - 2 * x)
}

function seeded(i: number, salt = 0): number {
  const s = Math.sin(i * 12.9898 + salt * 78.233) * 43758.5453
  return s - Math.floor(s)
}

function createSoftGlowTexture(): THREE.CanvasTexture {
  const size = 64
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')!
  const grad = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2)
  grad.addColorStop(0.0, 'rgba(255, 255, 255, 1.0)')
  grad.addColorStop(0.28, 'rgba(210, 250, 255, 0.92)')
  grad.addColorStop(0.62, 'rgba(80, 230, 255, 0.36)')
  grad.addColorStop(1.0, 'rgba(0, 200, 255, 0.0)')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, size, size)
  const tex = new THREE.CanvasTexture(canvas)
  tex.needsUpdate = true
  return tex
}

const CHARGE_PARTICLE_COUNT = 20
const TRAIL_POINT_COUNT = 24
const BURST_SPARK_COUNT = 26

/**
 * Bone-anchored standalone WebGL VFX for 元仔 (wheeled robot):
 *   - OrbToss  : charging starlight orb with converging particles & spinning energy ring
 *                -> parabolic launch with 24-point comet stardust trail
 *                -> aerial starburst shockwave ring & radial sparks
 *   - SpinDrift: dual cyan & magenta neon floor drift rings beneath Hips
 */
export function WheeledStarlightVfx({
  wheeledRoot,
  activeClip,
  phaseRef,
  enabled,
  lightingMode,
}: WheeledStarlightVfxProps) {
  const rootRef = useRef<THREE.Group>(null)

  const orbTossGroupRef = useRef<THREE.Group>(null)
  const orbGroupRef = useRef<THREE.Group>(null)
  const orbRingRef = useRef<THREE.Mesh>(null)
  const chargePointsRef = useRef<THREE.Points>(null)
  const trailPointsRef = useRef<THREE.Points>(null)
  const burstGroupRef = useRef<THREE.Group>(null)
  const burstRingRef = useRef<THREE.Mesh>(null)
  const burstSparksRef = useRef<THREE.Points>(null)

  const driftGroupRef = useRef<THREE.Group>(null)
  const driftRing1Ref = useRef<THREE.Mesh>(null)
  const driftRing2Ref = useRef<THREE.Mesh>(null)

  const launchOriginRef = useRef(new THREE.Vector3(-0.18, 1.12, 0.42))
  const launchTarget = useMemo(() => new THREE.Vector3(-1.12, 1.44, 0.58), [])
  const tmpWorldA = useMemo(() => new THREE.Vector3(), [])
  const tmpWorldB = useMemo(() => new THREE.Vector3(), [])
  const tmpLocalL = useMemo(() => new THREE.Vector3(), [])
  const tmpLocalR = useMemo(() => new THREE.Vector3(), [])
  const tmpMid = useMemo(() => new THREE.Vector3(), [])
  const tmpHipsLocal = useMemo(() => new THREE.Vector3(), [])
  const tmpTrailPos = useMemo(() => new THREE.Vector3(), [])

  const boost = lightingMode === 'cyber' ? 2.4 : 1.35

  const assets = useMemo(() => {
    const glowTex = createSoftGlowTexture()

    const matWhite = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#f4fdff').multiplyScalar(boost * 1.18),
      transparent: true,
      opacity: 0.96,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matCyan = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#3cf2ff').multiplyScalar(boost * 0.88),
      transparent: true,
      opacity: 0.82,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matCyanRing = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#5ef6ff').multiplyScalar(boost * 1.05),
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matViolet = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#8cb2ff').multiplyScalar(boost * 0.92),
      transparent: true,
      opacity: 0.88,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matBurstRing = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#5cf5ff').multiplyScalar(boost * 1.1),
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matDriftMagenta = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#d258ff').multiplyScalar(boost * 0.82),
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matDriftCyan = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#3cf2ff').multiplyScalar(boost * 0.84),
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })

    const geoOrbCore = new THREE.SphereGeometry(0.054, 20, 16)
    const geoOrbHalo = new THREE.SphereGeometry(0.105, 20, 16)
    const geoEnergyRing = new THREE.TorusGeometry(0.092, 0.005, 8, 40)
    const geoMicroSpark = new THREE.SphereGeometry(0.012, 8, 8)
    const geoBurstRing = new THREE.TorusGeometry(0.16, 0.012, 10, 48)
    const geoDriftRing = new THREE.RingGeometry(0.28, 0.42, 48)
    geoDriftRing.rotateX(-Math.PI / 2)

    const chargePos = new Float32Array(CHARGE_PARTICLE_COUNT * 3)
    const geoCharge = new THREE.BufferGeometry()
    geoCharge.setAttribute('position', new THREE.BufferAttribute(chargePos, 3))
    const matCharge = new THREE.PointsMaterial({
      color: new THREE.Color('#9ffaff').multiplyScalar(boost * 1.15),
      map: glowTex,
      size: 0.068,
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      sizeAttenuation: true,
    })
    const chargeSeeds = Array.from({ length: CHARGE_PARTICLE_COUNT }, (_, i) => ({
      angle0: seeded(i, 1) * Math.PI * 2,
      elev: (seeded(i, 2) - 0.5) * 1.4,
      offset: seeded(i, 3),
      spd: 0.85 + seeded(i, 4) * 0.75,
    }))

    const trailPos = new Float32Array(TRAIL_POINT_COUNT * 3)
    const geoTrail = new THREE.BufferGeometry()
    geoTrail.setAttribute('position', new THREE.BufferAttribute(trailPos, 3))
    const matTrail = new THREE.PointsMaterial({
      color: new THREE.Color('#6cf4ff').multiplyScalar(boost * 1.1),
      map: glowTex,
      size: 0.088,
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      sizeAttenuation: true,
    })
    const trailSeeds = Array.from({ length: TRAIL_POINT_COUNT }, (_, i) => ({
      jitterX: (seeded(i, 11) - 0.5) * 0.055,
      jitterY: (seeded(i, 12) - 0.5) * 0.055,
      jitterZ: (seeded(i, 13) - 0.5) * 0.055,
      swirl: seeded(i, 14) * Math.PI * 2,
    }))

    const burstPos = new Float32Array(BURST_SPARK_COUNT * 3)
    const geoBurstSparks = new THREE.BufferGeometry()
    geoBurstSparks.setAttribute('position', new THREE.BufferAttribute(burstPos, 3))
    const matBurstSparks = new THREE.PointsMaterial({
      color: new THREE.Color('#c8fbff').multiplyScalar(boost * 1.28),
      map: glowTex,
      size: 0.084,
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      sizeAttenuation: true,
    })
    const burstDirs = Array.from({ length: BURST_SPARK_COUNT }, (_, i) => {
      const th = seeded(i, 21) * Math.PI * 2
      const ph = (seeded(i, 22) - 0.5) * Math.PI
      const spd = 0.28 + seeded(i, 23) * 0.58
      return new THREE.Vector3(
        Math.cos(ph) * Math.cos(th) * spd,
        Math.sin(ph) * spd,
        Math.cos(ph) * Math.sin(th) * spd
      )
    })

    return {
      glowTex,
      matWhite,
      matCyan,
      matCyanRing,
      matViolet,
      matBurstRing,
      matDriftMagenta,
      matDriftCyan,
      geoOrbCore,
      geoOrbHalo,
      geoEnergyRing,
      geoMicroSpark,
      geoBurstRing,
      geoDriftRing,
      geoCharge,
      matCharge,
      chargeSeeds,
      geoTrail,
      matTrail,
      trailSeeds,
      geoBurstSparks,
      matBurstSparks,
      burstDirs,
    }
  }, [boost])

  useEffect(() => {
    return () => {
      assets.glowTex.dispose()
      assets.matWhite.dispose()
      assets.matCyan.dispose()
      assets.matCyanRing.dispose()
      assets.matViolet.dispose()
      assets.matBurstRing.dispose()
      assets.matDriftMagenta.dispose()
      assets.matDriftCyan.dispose()
      assets.geoOrbCore.dispose()
      assets.geoOrbHalo.dispose()
      assets.geoEnergyRing.dispose()
      assets.geoMicroSpark.dispose()
      assets.geoBurstRing.dispose()
      assets.geoDriftRing.dispose()
      assets.geoCharge.dispose()
      assets.matCharge.dispose()
      assets.geoTrail.dispose()
      assets.matTrail.dispose()
      assets.geoBurstSparks.dispose()
      assets.matBurstSparks.dispose()
    }
  }, [assets])

  useFrame((state) => {
    const group = rootRef.current
    if (!group || !enabled) return

    const u = phaseRef.current
    const t = state.clock.elapsedTime
    const isOrbToss = activeClip === 'OrbToss'
    const isSpinDrift = activeClip === 'SpinDrift'

    if (orbTossGroupRef.current) orbTossGroupRef.current.visible = isOrbToss
    if (driftGroupRef.current) driftGroupRef.current.visible = isSpinDrift

    if (isOrbToss) {
      const lHand = wheeledRoot.getObjectByName('LeftHand')
      const rHand = wheeledRoot.getObjectByName('RightHand')
      if (lHand && rHand) {
        lHand.getWorldPosition(tmpWorldA)
        rHand.getWorldPosition(tmpWorldB)
        group.worldToLocal(tmpLocalL.copy(tmpWorldA))
        group.worldToLocal(tmpLocalR.copy(tmpWorldB))
        tmpMid.addVectors(tmpLocalL, tmpLocalR).multiplyScalar(0.5)
        // Slight offset along the -26° toss facing direction so orb centers right above cupped palms
        tmpMid.x -= 0.03
        tmpMid.y += 0.075
        tmpMid.z += 0.05
      } else {
        tmpMid.set(-0.18, 1.12, 0.42)
      }

      // Phase 1: Charging [0.05, 0.52] & Phase 2: Parabolic Launch [0.52, 0.86]
      const showOrb = u >= 0.05 && u <= 0.86
      if (orbGroupRef.current) {
        orbGroupRef.current.visible = showOrb
        if (showOrb) {
          if (u <= 0.52) {
            const p = clamp01((u - 0.05) / 0.45)
            orbGroupRef.current.position.copy(tmpMid)
            launchOriginRef.current.copy(tmpMid)
            const scale = (0.18 + 0.96 * smoothstep(p)) * (0.94 + 0.12 * Math.sin(t * 15))
            orbGroupRef.current.scale.setScalar(Math.max(0.001, scale))
          } else {
            const p = clamp01((u - 0.52) / 0.34)
            orbGroupRef.current.position.lerpVectors(launchOriginRef.current, launchTarget, p)
            orbGroupRef.current.position.y += Math.sin(Math.PI * p) * 0.64
            const fadeOut = u >= 0.80 ? 1.0 - smoothstep((u - 0.80) / 0.06) : 1.0
            const pulse = 1.06 + 0.12 * Math.sin(t * 18)
            orbGroupRef.current.scale.setScalar(Math.max(0.001, pulse * fadeOut))
          }
          orbGroupRef.current.rotation.y = t * 3.1
          if (orbRingRef.current) {
            orbRingRef.current.rotation.x = Math.PI * 0.35 + Math.sin(t * 2.4) * 0.35
            orbRingRef.current.rotation.y = t * 4.2
          }
        }
      }

      // Converging charge stardust [0.05, 0.52]
      const showCharge = u >= 0.05 && u <= 0.52
      if (chargePointsRef.current) {
        chargePointsRef.current.visible = showCharge
        if (showCharge) {
          const p = clamp01((u - 0.05) / 0.45)
          const env = smoothstep(p / 0.18) * (1.0 - smoothstep((p - 0.88) / 0.12))
          assets.matCharge.opacity = env * (lightingMode === 'cyber' ? 0.92 : 0.72)
          const attr = assets.geoCharge.getAttribute('position') as THREE.BufferAttribute
          const arr = attr.array as Float32Array
          for (let i = 0; i < CHARGE_PARTICLE_COUNT; i++) {
            const s = assets.chargeSeeds[i]
            const cyc = (t * s.spd + s.offset) % 1.0
            const r = 0.26 * (1.0 - cyc) + 0.03 * cyc
            const ang = s.angle0 + cyc * Math.PI * 2.6
            arr[i * 3] = tmpMid.x + Math.cos(ang) * r
            arr[i * 3 + 1] = tmpMid.y + Math.sin(cyc * Math.PI) * 0.06 + s.elev * r * 0.65
            arr[i * 3 + 2] = tmpMid.z + Math.sin(ang) * r
          }
          attr.needsUpdate = true
        }
      }

      // 24-point comet stardust trail [0.52, 0.88]
      const showTrail = u >= 0.52 && u <= 0.88
      if (trailPointsRef.current) {
        trailPointsRef.current.visible = showTrail
        if (showTrail) {
          const p = clamp01((u - 0.52) / 0.34)
          const fadeOut = u > 0.80 ? 1.0 - smoothstep((u - 0.80) / 0.08) : 1.0
          assets.matTrail.opacity = fadeOut * (lightingMode === 'cyber' ? 0.9 : 0.68)
          const attr = assets.geoTrail.getAttribute('position') as THREE.BufferAttribute
          const arr = attr.array as Float32Array
          for (let i = 0; i < TRAIL_POINT_COUNT; i++) {
            const pi = clamp01(p - i * 0.015)
            const s = assets.trailSeeds[i]
            const spread = i / TRAIL_POINT_COUNT
            tmpTrailPos.lerpVectors(launchOriginRef.current, launchTarget, pi)
            tmpTrailPos.y += Math.sin(Math.PI * pi) * 0.64
            arr[i * 3] = tmpTrailPos.x + s.jitterX * spread * Math.cos(t * 4 + s.swirl)
            arr[i * 3 + 1] = tmpTrailPos.y + s.jitterY * spread
            arr[i * 3 + 2] = tmpTrailPos.z + s.jitterZ * spread * Math.sin(t * 4 + s.swirl)
          }
          attr.needsUpdate = true
        }
      }

      // Phase 3: Aerial Starlight Burst [0.79, 0.98]
      const showBurst = u >= 0.79 && u <= 0.98
      if (burstGroupRef.current && burstRingRef.current && burstSparksRef.current) {
        burstGroupRef.current.visible = showBurst
        if (showBurst) {
          const bp = clamp01((u - 0.79) / 0.19)
          const ease = 1.0 - Math.pow(1.0 - bp, 2.4)
          const burstY = launchTarget.y + Math.sin(Math.PI * 0.88) * 0.64 * 0.25
          burstRingRef.current.position.set(launchTarget.x, burstY, launchTarget.z)
          burstRingRef.current.lookAt(state.camera.position)
          burstRingRef.current.scale.setScalar(0.25 + ease * 1.85)
          assets.matBurstRing.opacity = (1.0 - bp) * 0.9
          assets.matBurstSparks.opacity = 1.0 - bp

          const attr = assets.geoBurstSparks.getAttribute('position') as THREE.BufferAttribute
          const arr = attr.array as Float32Array
          for (let i = 0; i < BURST_SPARK_COUNT; i++) {
            const d = assets.burstDirs[i]
            arr[i * 3] = launchTarget.x + d.x * ease
            arr[i * 3 + 1] = burstY + d.y * ease
            arr[i * 3 + 2] = launchTarget.z + d.z * ease
          }
          attr.needsUpdate = true
        }
      }
    }

    if (isSpinDrift) {
      const showDrift = u >= 0.16 && u <= 0.84
      if (driftRing1Ref.current && driftRing2Ref.current) {
        driftRing1Ref.current.visible = showDrift
        driftRing2Ref.current.visible = showDrift
        if (showDrift) {
          const hips = wheeledRoot.getObjectByName('Hips')
          if (hips) {
            hips.getWorldPosition(tmpWorldA)
            group.worldToLocal(tmpHipsLocal.copy(tmpWorldA))
          } else {
            tmpHipsLocal.set(0, 0.8, 0)
          }
          const p = clamp01((u - 0.16) / 0.68)
          const env = Math.sin(Math.PI * p)
          driftRing1Ref.current.position.set(tmpHipsLocal.x, 0.022, tmpHipsLocal.z)
          driftRing2Ref.current.position.set(tmpHipsLocal.x, 0.028, tmpHipsLocal.z)
          driftRing1Ref.current.scale.setScalar(1.0 + p * 0.9)
          driftRing2Ref.current.scale.setScalar(0.8 + ((p * 2.0) % 1.0) * 1.15)
          assets.matDriftMagenta.opacity = env * (lightingMode === 'cyber' ? 0.78 : 0.48)
          assets.matDriftCyan.opacity = env * (lightingMode === 'cyber' ? 0.82 : 0.52)
        }
      }
    }
  })

  if (!enabled) return null

  return (
    <group ref={rootRef}>
      {/* Standalone OrbToss VFX */}
      <group ref={orbTossGroupRef} visible={false}>
        <group ref={orbGroupRef} visible={false}>
          <mesh geometry={assets.geoOrbCore} material={assets.matWhite} />
          <mesh geometry={assets.geoOrbHalo} material={assets.matCyan} />
          <mesh ref={orbRingRef} geometry={assets.geoEnergyRing} material={assets.matCyanRing} />
          <mesh position={[0.11, 0, 0]} geometry={assets.geoMicroSpark} material={assets.matWhite} />
          <mesh position={[-0.095, 0.036, 0.032]} geometry={assets.geoMicroSpark} material={assets.matViolet} />
        </group>
        <points ref={chargePointsRef} geometry={assets.geoCharge} material={assets.matCharge} visible={false} />
        <points ref={trailPointsRef} geometry={assets.geoTrail} material={assets.matTrail} visible={false} />
        <group ref={burstGroupRef} visible={false}>
          <mesh ref={burstRingRef} geometry={assets.geoBurstRing} material={assets.matBurstRing} />
          <points ref={burstSparksRef} geometry={assets.geoBurstSparks} material={assets.matBurstSparks} />
        </group>
      </group>

      {/* Standalone SpinDrift floor glow rings */}
      <group ref={driftGroupRef} visible={false}>
        <mesh ref={driftRing1Ref} geometry={assets.geoDriftRing} material={assets.matDriftMagenta} visible={false} />
        <mesh ref={driftRing2Ref} geometry={assets.geoDriftRing} material={assets.matDriftCyan} visible={false} />
      </group>
    </group>
  )
}
