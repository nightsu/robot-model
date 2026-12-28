import { useEffect, useMemo, useRef, type MutableRefObject } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import type { LightingMode } from '../types'

interface StarlightVfxProps {
  targetRoot: THREE.Object3D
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

function createSoftGlowTexture(): THREE.CanvasTexture {
  const size = 64
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')!
  const grad = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2)
  grad.addColorStop(0.0, 'rgba(255, 255, 255, 1.0)')
  grad.addColorStop(0.28, 'rgba(210, 250, 255, 0.9)')
  grad.addColorStop(0.62, 'rgba(80, 230, 255, 0.35)')
  grad.addColorStop(1.0, 'rgba(0, 200, 255, 0.0)')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, size, size)
  const tex = new THREE.CanvasTexture(canvas)
  tex.needsUpdate = true
  return tex
}

function createStarShape(outerR = 0.068, innerR = 0.029, points = 5): THREE.Shape {
  const shape = new THREE.Shape()
  for (let i = 0; i < points * 2; i++) {
    const angle = (i * Math.PI) / points + Math.PI / 2
    const r = i % 2 === 0 ? outerR : innerR
    const x = Math.cos(angle) * r
    const y = Math.sin(angle) * r
    if (i === 0) shape.moveTo(x, y)
    else shape.lineTo(x, y)
  }
  shape.closePath()
  return shape
}

function findBone(root: THREE.Object3D, name: string): THREE.Object3D | null {
  return root.getObjectByName(name) ?? null
}

/** Deterministic pseudo-random helper for repeatable butterfly & sparkle layouts */
function seeded(i: number, salt = 0): number {
  const s = Math.sin(i * 12.9898 + salt * 78.233) * 43758.5453
  return s - Math.floor(s)
}

const BUTTERFLY_COUNT = 32
const STARDUST_COUNT = 96
const GIFT_SPARK_COUNT = 18

/**
 * Bone-anchored WebGL VFX exclusively for the two locked Starlight Magic moments:
 *   - StarlightBurst: cradled starlight orb -> swirling glowing 3D butterflies + soft bokeh stardust
 *   - StarGift: rotating extruded 3D 5-point star above open palm + rising soft sparkles
 * (HeroLeap is intentionally pure motion with zero VFX; FistBump VFX is reserved for dual-robot choreography.)
 */
export function StarlightVfx({
  targetRoot,
  activeClip,
  phaseRef,
  enabled,
  lightingMode,
}: StarlightVfxProps) {
  const rootRef = useRef<THREE.Group>(null)

  const magicGroupRef = useRef<THREE.Group>(null)
  const orbGroupRef = useRef<THREE.Group>(null)
  const butterflyGroupRef = useRef<THREE.Group>(null)
  const stardustRef = useRef<THREE.Points>(null)

  const giftGroupRef = useRef<THREE.Group>(null)
  const giftStarGroupRef = useRef<THREE.Group>(null)
  const giftSparksRef = useRef<THREE.Points>(null)

  const tmpWorld = useMemo(() => new THREE.Vector3(), [])
  const tmpLeftHand = useMemo(() => new THREE.Vector3(), [])
  const tmpRightHand = useMemo(() => new THREE.Vector3(), [])

  const boost = lightingMode === 'cyber' ? 2.4 : 1.35

  const assets = useMemo(() => {
    const glowTex = createSoftGlowTexture()

    const matCyan = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#3cf2ff').multiplyScalar(boost * 0.85),
      transparent: true,
      opacity: 0.82,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matStarCore = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#eafdff').multiplyScalar(lightingMode === 'cyber' ? 1.48 : 1.1),
      transparent: true,
      opacity: 0.98,
      depthWrite: true,
      toneMapped: false,
    })
    const matWhite = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#f4fdff').multiplyScalar(boost * 1.15),
      transparent: true,
      opacity: 0.95,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matViolet = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#7ca8ff').multiplyScalar(boost * 0.9),
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })

    const geoOrbCore = new THREE.SphereGeometry(0.048, 20, 16)
    const geoOrbHalo = new THREE.SphereGeometry(0.088, 20, 16)
    const geoMicroSpark = new THREE.SphereGeometry(0.011, 8, 8)

    // Butterfly wing geometry
    const wingShape = new THREE.Shape()
    wingShape.moveTo(0, 0)
    wingShape.quadraticCurveTo(0.032, 0.036, 0.048, 0.012)
    wingShape.quadraticCurveTo(0.038, -0.010, 0.018, -0.012)
    wingShape.quadraticCurveTo(0.030, -0.026, 0.012, -0.032)
    wingShape.quadraticCurveTo(0.004, -0.016, 0, 0)
    const geoWing = new THREE.ShapeGeometry(wingShape)

    const butterflySeeds = Array.from({ length: BUTTERFLY_COUNT }, (_, i) => ({
      angle0: seeded(i, 1) * Math.PI * 2,
      speedAng: (seeded(i, 2) * 0.7 + 0.55) * (i % 2 === 0 ? 1 : -1),
      rMax: 0.42 + seeded(i, 3) * 0.98,
      yBase: 0.42 + seeded(i, 4) * 1.42,
      yRise: 0.35 + seeded(i, 5) * 0.65,
      scale: 0.65 + seeded(i, 6) * 0.85,
      flapFreq: 10 + seeded(i, 7) * 6,
      phase: seeded(i, 8) * Math.PI * 2,
      isViolet: i % 3 === 0,
    }))

    // Stardust points
    const dustPos = new Float32Array(STARDUST_COUNT * 3)
    const geoDust = new THREE.BufferGeometry()
    geoDust.setAttribute('position', new THREE.BufferAttribute(dustPos, 3))
    const matDust = new THREE.PointsMaterial({
      color: new THREE.Color('#7cf6ff').multiplyScalar(boost * 1.1),
      map: glowTex,
      size: 0.092,
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      sizeAttenuation: true,
    })
    const dustSeeds = Array.from({ length: STARDUST_COUNT }, (_, i) => ({
      angle0: seeded(i, 11) * Math.PI * 2,
      r0: 0.14 + seeded(i, 12) * 1.15,
      y0: 0.25 + seeded(i, 13) * 1.75,
      speed: 0.8 + seeded(i, 14) * 1.5,
      rise: 0.25 + seeded(i, 15) * 0.55,
    }))

    // Extruded 3D 5-point Star
    const geoStar = new THREE.ExtrudeGeometry(createStarShape(0.068, 0.028, 5), {
      depth: 0.020,
      bevelEnabled: true,
      bevelThickness: 0.008,
      bevelSize: 0.006,
      bevelSegments: 2,
    })
    geoStar.center()
    const geoStarHalo = new THREE.TorusGeometry(0.105, 0.004, 8, 36)

    // Gift rising sparkles
    const giftSparkPos = new Float32Array(GIFT_SPARK_COUNT * 3)
    const geoGiftSparks = new THREE.BufferGeometry()
    geoGiftSparks.setAttribute('position', new THREE.BufferAttribute(giftSparkPos, 3))
    const matGiftSparks = new THREE.PointsMaterial({
      color: new THREE.Color('#c8fbff').multiplyScalar(boost * 1.2),
      map: glowTex,
      size: 0.068,
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      sizeAttenuation: true,
    })
    const giftSeeds = Array.from({ length: GIFT_SPARK_COUNT }, (_, i) => ({
      ang: seeded(i, 31) * Math.PI * 2,
      rad: 0.04 + seeded(i, 32) * 0.14,
      offset: seeded(i, 33),
      spd: 0.32 + seeded(i, 34) * 0.38,
    }))

    return {
      glowTex,
      matCyan,
      matStarCore,
      matWhite,
      matViolet,
      geoOrbCore,
      geoOrbHalo,
      geoMicroSpark,
      geoWing,
      butterflySeeds,
      geoDust,
      matDust,
      dustSeeds,
      geoStar,
      geoStarHalo,
      geoGiftSparks,
      matGiftSparks,
      giftSeeds,
    }
  }, [boost, lightingMode])

  useEffect(() => {
    return () => {
      assets.glowTex.dispose()
      assets.matCyan.dispose()
      assets.matStarCore.dispose()
      assets.matWhite.dispose()
      assets.matViolet.dispose()
      assets.matDust.dispose()
      assets.matGiftSparks.dispose()
      assets.geoOrbCore.dispose()
      assets.geoOrbHalo.dispose()
      assets.geoMicroSpark.dispose()
      assets.geoWing.dispose()
      assets.geoDust.dispose()
      assets.geoStar.dispose()
      assets.geoStarHalo.dispose()
      assets.geoGiftSparks.dispose()
    }
  }, [assets])

  useFrame((state) => {
    const group = rootRef.current
    if (!group || !enabled) return

    const u = phaseRef.current
    const t = state.clock.elapsedTime
    const lHandBone = findBone(targetRoot, 'mixamorigLeftHand')
    const rHandBone = findBone(targetRoot, 'mixamorigRightHand')

    if (lHandBone) {
      lHandBone.getWorldPosition(tmpWorld)
      group.worldToLocal(tmpLeftHand.copy(tmpWorld))
    }
    if (rHandBone) {
      rHandBone.getWorldPosition(tmpWorld)
      group.worldToLocal(tmpRightHand.copy(tmpWorld))
    }

    const isMagic = activeClip === 'StarlightBurst'
    const isGift = activeClip === 'StarGift'

    if (magicGroupRef.current) magicGroupRef.current.visible = isMagic
    if (giftGroupRef.current) giftGroupRef.current.visible = isGift

    if (isMagic) {
      if (orbGroupRef.current) {
        const orbVis = u <= 0.48
        orbGroupRef.current.visible = orbVis
        if (orbVis) {
          const fadeOut = u > 0.38 ? 1.0 - smoothstep((u - 0.38) / 0.10) : 1.0
          const pulse = (0.92 + 0.16 * Math.sin(t * 9)) * (0.65 + 0.55 * fadeOut)
          orbGroupRef.current.position.set(
            tmpLeftHand.x + (u > 0.24 ? (tmpRightHand.x - tmpLeftHand.x) * smoothstep((u - 0.24) / 0.14) * 0.5 : 0),
            tmpLeftHand.y + 0.105 + smoothstep((u - 0.36) / 0.10) * 0.14,
            tmpLeftHand.z + 0.02
          )
          orbGroupRef.current.scale.setScalar(pulse * Math.max(0.01, fadeOut))
          orbGroupRef.current.rotation.y = t * 2.4
        }
      }

      if (butterflyGroupRef.current) {
        const active = u >= 0.38 && u <= 0.99
        butterflyGroupRef.current.visible = active
        if (active) {
          const p = clamp01((u - 0.38) / 0.60)
          const env = smoothstep(p / 0.18) * (1.0 - smoothstep((p - 0.72) / 0.28))
          const children = butterflyGroupRef.current.children
          for (let i = 0; i < children.length && i < assets.butterflySeeds.length; i++) {
            const bf = children[i]
            const s = assets.butterflySeeds[i]
            const r = 0.16 + p * s.rMax
            const ang = s.angle0 + p * s.speedAng * Math.PI * 1.4
            bf.position.set(
              Math.cos(ang) * r,
              s.yBase + Math.sin(p * Math.PI) * s.yRise * 0.65,
              Math.sin(ang) * r
            )
            bf.rotation.y = -ang + Math.PI * 0.5
            bf.rotation.x = 0.25 * Math.sin(t * 3 + s.phase)
            bf.scale.setScalar(s.scale * Math.max(0.001, env))
            const flap = 0.35 + 0.85 * Math.sin(t * s.flapFreq + s.phase)
            if (bf.children[0]) bf.children[0].rotation.y = flap
            if (bf.children[1]) bf.children[1].rotation.y = -flap
          }
        }
      }

      if (stardustRef.current) {
        const active = u >= 0.34 && u <= 0.99
        stardustRef.current.visible = active
        if (active) {
          const p = clamp01((u - 0.34) / 0.64)
          const env = smoothstep(p / 0.18) * (1.0 - smoothstep((p - 0.70) / 0.30))
          assets.matDust.opacity = env * (lightingMode === 'cyber' ? 0.92 : 0.72)
          const attr = assets.geoDust.getAttribute('position') as THREE.BufferAttribute
          const arr = attr.array as Float32Array
          for (let i = 0; i < STARDUST_COUNT; i++) {
            const s = assets.dustSeeds[i]
            const ang = s.angle0 + p * s.speed * Math.PI * 1.6
            const r = s.r0 * (0.28 + 0.88 * smoothstep(p / 0.55))
            arr[i * 3] = Math.cos(ang) * r
            arr[i * 3 + 1] = s.y0 + p * s.rise
            arr[i * 3 + 2] = Math.sin(ang) * r
          }
          attr.needsUpdate = true
        }
      }
    }

    if (isGift) {
      const env = u < 0.14 ? smoothstep(u / 0.14) : u > 0.86 ? 1.0 - smoothstep((u - 0.86) / 0.14) : 1.0
      if (giftStarGroupRef.current) {
        giftStarGroupRef.current.position.set(
          tmpLeftHand.x,
          tmpLeftHand.y + 0.115 + 0.014 * Math.sin(t * 2.8),
          tmpLeftHand.z + 0.015
        )
        giftStarGroupRef.current.rotation.y = t * 1.4
        giftStarGroupRef.current.rotation.z = Math.sin(t * 1.9) * 0.10
        giftStarGroupRef.current.scale.setScalar(Math.max(0.001, env * (0.95 + 0.08 * Math.sin(t * 4.5))))
      }
      if (giftSparksRef.current) {
        assets.matGiftSparks.opacity = env * 0.9
        const attr = assets.geoGiftSparks.getAttribute('position') as THREE.BufferAttribute
        const arr = attr.array as Float32Array
        for (let i = 0; i < GIFT_SPARK_COUNT; i++) {
          const s = assets.giftSeeds[i]
          const cyc = (t * s.spd + s.offset) % 1.0
          const ang = s.ang + t * 0.8
          arr[i * 3] = tmpLeftHand.x + Math.cos(ang) * s.rad * (0.7 + 0.4 * cyc)
          arr[i * 3 + 1] = tmpLeftHand.y + 0.04 + cyc * 0.34
          arr[i * 3 + 2] = tmpLeftHand.z + 0.015 + Math.sin(ang) * s.rad * (0.7 + 0.4 * cyc)
        }
        attr.needsUpdate = true
      }
    }
  })

  if (!enabled) return null

  return (
    <group ref={rootRef}>
      {/* StarlightBurst VFX */}
      <group ref={magicGroupRef} visible={false}>
        <group ref={orbGroupRef}>
          <mesh geometry={assets.geoOrbCore} material={assets.matWhite} />
          <mesh geometry={assets.geoOrbHalo} material={assets.matCyan} />
          <mesh position={[0.095, 0, 0]} geometry={assets.geoMicroSpark} material={assets.matWhite} />
          <mesh position={[-0.085, 0.03, 0.03]} geometry={assets.geoMicroSpark} material={assets.matViolet} />
        </group>
        <group ref={butterflyGroupRef} visible={false}>
          {assets.butterflySeeds.map((s, i) => (
            <group key={i}>
              <mesh
                geometry={assets.geoWing}
                material={s.isViolet ? assets.matViolet : assets.matCyan}
              />
              <mesh
                geometry={assets.geoWing}
                material={s.isViolet ? assets.matViolet : assets.matCyan}
                scale={[-1, 1, 1]}
              />
            </group>
          ))}
        </group>
        <points ref={stardustRef} geometry={assets.geoDust} material={assets.matDust} visible={false} />
      </group>

      {/* StarGift VFX */}
      <group ref={giftGroupRef} visible={false}>
        <group ref={giftStarGroupRef}>
          <mesh geometry={assets.geoStar} material={assets.matStarCore} />
          <mesh geometry={assets.geoStar} material={assets.matCyan} scale={1.12} />
          <mesh geometry={assets.geoStarHalo} material={assets.matCyan} rotation={[Math.PI * 0.5, 0, 0]} />
        </group>
        <points ref={giftSparksRef} geometry={assets.geoGiftSparks} material={assets.matGiftSparks} />
      </group>
    </group>
  )
}
