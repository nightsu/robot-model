import { useEffect, useMemo, useRef, type MutableRefObject } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import type { LightingMode } from '../types'

interface DuoShowVfxProps {
  humanoidRoot: THREE.Object3D | null
  wheeledRoot: THREE.Object3D | null
  phaseRef: MutableRefObject<number>
  active: boolean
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
  grad.addColorStop(0.28, 'rgba(210, 250, 255, 0.92)')
  grad.addColorStop(0.62, 'rgba(80, 230, 255, 0.36)')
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

function seeded(i: number, salt = 0): number {
  const s = Math.sin(i * 12.9898 + salt * 78.233) * 43758.5453
  return s - Math.floor(s)
}

const BUTTERFLY_COUNT = 44
const STARDUST_COUNT = 120
const SPARK_COUNT = 32
const GIFT_SPARK_COUNT = 20

/**
 * World-space synchronized 6-act VFX for the 24.0s Dual-Robot 《给卡布的星光小魔术》 Show:
 *   Act 1 [0.000, 0.1875]: 奇仔 Spider-Man leap (pure motion, zero VFX)
 *   Act 2 [0.1875, 0.333]: 元仔 360° spin drift with glowing cyan-magenta wheel trail rings
 *   Act 3 [0.333, 0.500] : Glowing starlight orb charged by 元仔 -> parabolic arc -> caught by 奇仔!
 *   Act 4 [0.500, 0.708] : Stage-wide 44 flapping 3D butterflies + 120 bokeh stardust vortex
 *   Act 5 [0.708, 0.833] : True dual-robot fist bump at stage center -> double shockwave ring + radial sparks
 *   Act 6 [0.833, 1.000] : Spinning 3D 5-point star above 奇仔's palm + rising sparkles
 */
export function DuoShowVfx({
  humanoidRoot,
  wheeledRoot,
  phaseRef,
  active,
  enabled,
  lightingMode,
}: DuoShowVfxProps) {
  const driftGroupRef = useRef<THREE.Group>(null)
  const driftRing1Ref = useRef<THREE.Mesh>(null)
  const driftRing2Ref = useRef<THREE.Mesh>(null)

  const orbGroupRef = useRef<THREE.Group>(null)
  const butterflyGroupRef = useRef<THREE.Group>(null)
  const stardustRef = useRef<THREE.Points>(null)

  const bumpGroupRef = useRef<THREE.Group>(null)
  const bumpOuterRef = useRef<THREE.Mesh>(null)
  const bumpInnerRef = useRef<THREE.Mesh>(null)
  const bumpSparksRef = useRef<THREE.Points>(null)
  const bumpOriginRef = useRef(new THREE.Vector3(0, 1.18, 0.32))

  const giftGroupRef = useRef<THREE.Group>(null)
  const giftStarRef = useRef<THREE.Group>(null)
  const giftSparksRef = useRef<THREE.Points>(null)

  const hLeftHand = useMemo(() => new THREE.Vector3(-0.75, 1.18, 0.25), [])
  const wLeftHand = useMemo(() => new THREE.Vector3(0.75, 1.05, 0.25), [])
  const wRightHand = useMemo(() => new THREE.Vector3(0.65, 1.05, 0.25), [])
  const wHips = useMemo(() => new THREE.Vector3(1.05, 0.80, 0), [])
  const tmpA = useMemo(() => new THREE.Vector3(), [])
  const tmpB = useMemo(() => new THREE.Vector3(), [])
  const rootGroupRef = useRef<THREE.Group>(null)
  const prewarmedRef = useRef(false)

  // Cache bone references once per loaded GLB (zero per-frame DFS traversal!)
  const cachedBones = useMemo(
    () => ({
      hl: humanoidRoot?.getObjectByName('mixamorigLeftHand') ?? null,
      wl: wheeledRoot?.getObjectByName('LeftHand') ?? null,
      wr: wheeledRoot?.getObjectByName('RightHand') ?? null,
      wh: wheeledRoot?.getObjectByName('Hips') ?? null,
    }),
    [humanoidRoot, wheeledRoot]
  )

  const boost = lightingMode === 'cyber' ? 2.4 : 1.35

  const assets = useMemo(() => {
    const glowTex = createSoftGlowTexture()

    const matCyan = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#3cf2ff').multiplyScalar(boost * 0.85),
      transparent: true,
      opacity: 0.84,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matMagenta = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#c054ff').multiplyScalar(boost * 0.82),
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matWhite = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#f4fdff').multiplyScalar(boost * 1.18),
      transparent: true,
      opacity: 0.96,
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
    const matViolet = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#7ca8ff').multiplyScalar(boost * 0.9),
      transparent: true,
      opacity: 0.86,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matRing = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#47f0ff').multiplyScalar(boost * 1.05),
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })
    const matRingInner = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#ffffff').multiplyScalar(boost * 1.25),
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      side: THREE.DoubleSide,
    })

    const geoDriftRing = new THREE.RingGeometry(0.28, 0.42, 48)
    geoDriftRing.rotateX(-Math.PI / 2)
    const geoBumpRing = new THREE.TorusGeometry(0.16, 0.011, 10, 48)
    const geoOrbCore = new THREE.SphereGeometry(0.056, 20, 16)
    const geoOrbHalo = new THREE.SphereGeometry(0.106, 20, 16)
    const geoMicroSpark = new THREE.SphereGeometry(0.013, 8, 8)

    const wingShape = new THREE.Shape()
    wingShape.moveTo(0, 0)
    wingShape.quadraticCurveTo(0.036, 0.040, 0.054, 0.014)
    wingShape.quadraticCurveTo(0.042, -0.012, 0.020, -0.014)
    wingShape.quadraticCurveTo(0.032, -0.028, 0.014, -0.036)
    wingShape.quadraticCurveTo(0.005, -0.018, 0, 0)
    const geoWing = new THREE.ShapeGeometry(wingShape)

    const butterflySeeds = Array.from({ length: BUTTERFLY_COUNT }, (_, i) => ({
      angle0: seeded(i, 1) * Math.PI * 2,
      speedAng: (seeded(i, 2) * 0.65 + 0.5) * (i % 2 === 0 ? 1 : -1),
      rMax: 0.65 + seeded(i, 3) * 1.55,
      yBase: 0.40 + seeded(i, 4) * 1.55,
      yRise: 0.35 + seeded(i, 5) * 0.65,
      scale: 0.72 + seeded(i, 6) * 0.85,
      flapFreq: 10 + seeded(i, 7) * 6,
      phase: seeded(i, 8) * Math.PI * 2,
      isViolet: i % 3 === 0,
    }))

    const dustPos = new Float32Array(STARDUST_COUNT * 3)
    const geoDust = new THREE.BufferGeometry()
    geoDust.setAttribute('position', new THREE.BufferAttribute(dustPos, 3))
    const matDust = new THREE.PointsMaterial({
      color: new THREE.Color('#7cf6ff').multiplyScalar(boost * 1.1),
      map: glowTex,
      size: 0.098,
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      sizeAttenuation: true,
    })
    const dustSeeds = Array.from({ length: STARDUST_COUNT }, (_, i) => ({
      angle0: seeded(i, 11) * Math.PI * 2,
      r0: 0.25 + seeded(i, 12) * 1.85,
      y0: 0.25 + seeded(i, 13) * 1.85,
      speed: 0.7 + seeded(i, 14) * 1.4,
      rise: 0.25 + seeded(i, 15) * 0.55,
    }))

    const bumpSparkPos = new Float32Array(SPARK_COUNT * 3)
    const geoBumpSparks = new THREE.BufferGeometry()
    geoBumpSparks.setAttribute('position', new THREE.BufferAttribute(bumpSparkPos, 3))
    const matBumpSparks = new THREE.PointsMaterial({
      color: new THREE.Color('#c2fbff').multiplyScalar(boost * 1.3),
      map: glowTex,
      size: 0.088,
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      sizeAttenuation: true,
    })
    const bumpDirs = Array.from({ length: SPARK_COUNT }, (_, i) => {
      const th = seeded(i, 21) * Math.PI * 2
      const ph = (seeded(i, 22) - 0.5) * Math.PI
      const spd = 0.34 + seeded(i, 23) * 0.62
      return new THREE.Vector3(
        Math.cos(ph) * Math.cos(th) * spd,
        Math.sin(ph) * spd,
        Math.cos(ph) * Math.sin(th) * spd
      )
    })

    const geoStar = new THREE.ExtrudeGeometry(createStarShape(0.072, 0.030, 5), {
      depth: 0.020,
      bevelEnabled: true,
      bevelThickness: 0.008,
      bevelSize: 0.006,
      bevelSegments: 2,
    })
    geoStar.center()
    const geoStarHalo = new THREE.TorusGeometry(0.112, 0.0045, 8, 36)

    const giftSparkPos = new Float32Array(GIFT_SPARK_COUNT * 3)
    const geoGiftSparks = new THREE.BufferGeometry()
    geoGiftSparks.setAttribute('position', new THREE.BufferAttribute(giftSparkPos, 3))
    const matGiftSparks = new THREE.PointsMaterial({
      color: new THREE.Color('#c8fbff').multiplyScalar(boost * 1.2),
      map: glowTex,
      size: 0.070,
      transparent: true,
      opacity: 0.0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
      sizeAttenuation: true,
    })
    const giftSeeds = Array.from({ length: GIFT_SPARK_COUNT }, (_, i) => ({
      ang: seeded(i, 31) * Math.PI * 2,
      rad: 0.045 + seeded(i, 32) * 0.14,
      offset: seeded(i, 33),
      spd: 0.32 + seeded(i, 34) * 0.38,
    }))

    return {
      glowTex,
      matCyan,
      matMagenta,
      matWhite,
      matStarCore,
      matViolet,
      matRing,
      matRingInner,
      matDust,
      matBumpSparks,
      matGiftSparks,
      geoDriftRing,
      geoBumpRing,
      geoOrbCore,
      geoOrbHalo,
      geoMicroSpark,
      geoWing,
      butterflySeeds,
      geoDust,
      dustSeeds,
      geoBumpSparks,
      bumpDirs,
      geoStar,
      geoStarHalo,
      geoGiftSparks,
      giftSeeds,
    }
  }, [boost, lightingMode])

  useEffect(() => {
    return () => {
      assets.glowTex.dispose()
      assets.matCyan.dispose()
      assets.matMagenta.dispose()
      assets.matWhite.dispose()
      assets.matStarCore.dispose()
      assets.matViolet.dispose()
      assets.matRing.dispose()
      assets.matRingInner.dispose()
      assets.matDust.dispose()
      assets.matBumpSparks.dispose()
      assets.matGiftSparks.dispose()
      assets.geoDriftRing.dispose()
      assets.geoBumpRing.dispose()
      assets.geoOrbCore.dispose()
      assets.geoOrbHalo.dispose()
      assets.geoMicroSpark.dispose()
      assets.geoWing.dispose()
      assets.geoDust.dispose()
      assets.geoBumpSparks.dispose()
      assets.geoStar.dispose()
      assets.geoStarHalo.dispose()
      assets.geoGiftSparks.dispose()
    }
  }, [assets])

  useFrame((state) => {
    const root = rootGroupRef.current
    if (!root) return

    // Pre-warm all 6 acts' shaders/buffers at microscopic scale on frame 1 so act switches never hitch
    if (!prewarmedRef.current) {
      prewarmedRef.current = true
      root.visible = true
      root.scale.setScalar(0.0001)
      if (driftGroupRef.current) driftGroupRef.current.visible = true
      if (orbGroupRef.current) orbGroupRef.current.visible = true
      if (butterflyGroupRef.current) butterflyGroupRef.current.visible = true
      if (stardustRef.current) stardustRef.current.visible = true
      if (bumpGroupRef.current) bumpGroupRef.current.visible = true
      if (giftGroupRef.current) giftGroupRef.current.visible = true
      return
    }

    if (!active || !enabled) {
      root.visible = false
      root.scale.setScalar(1)
      return
    }

    root.visible = true
    root.scale.setScalar(1)
    const u = phaseRef.current
    const t = state.clock.elapsedTime

    if (cachedBones.hl) cachedBones.hl.getWorldPosition(hLeftHand)
    if (cachedBones.wl) cachedBones.wl.getWorldPosition(wLeftHand)
    if (cachedBones.wr) cachedBones.wr.getWorldPosition(wRightHand)
    if (cachedBones.wh) cachedBones.wh.getWorldPosition(wHips)

    // Act 2: 元仔 360° drift glow rings on wet floor
    const isDrift = u >= 0.195 && u <= 0.335
    if (driftGroupRef.current) {
      driftGroupRef.current.visible = isDrift
      if (isDrift && driftRing1Ref.current && driftRing2Ref.current) {
        const p = clamp01((u - 0.195) / 0.14)
        const env = Math.sin(Math.PI * p)
        driftRing1Ref.current.position.set(wHips.x, 0.025, wHips.z)
        driftRing2Ref.current.position.set(wHips.x, 0.030, wHips.z)
        driftRing1Ref.current.scale.setScalar(1.0 + p * 0.9)
        driftRing2Ref.current.scale.setScalar(0.8 + ((p * 2.0) % 1.0) * 1.15)
        assets.matMagenta.opacity = env * 0.78
      }
    }

    // Act 3: Orb charged by 元仔 -> parabolic toss -> caught by 奇仔!
    const isOrb = u >= 0.340 && u <= 0.600
    if (orbGroupRef.current) {
      orbGroupRef.current.visible = isOrb
      if (isOrb) {
        if (u < 0.420) {
          const p = clamp01((u - 0.340) / 0.080)
          tmpA.addVectors(wLeftHand, wRightHand).multiplyScalar(0.5)
          orbGroupRef.current.position.set(tmpA.x, tmpA.y + 0.06, tmpA.z + 0.05)
          orbGroupRef.current.scale.setScalar((0.35 + 0.85 * p) * (0.94 + 0.12 * Math.sin(t * 14)))
        } else if (u < 0.478) {
          // Smooth parabolic arc from 元仔 hands to 奇仔 LeftHand!
          const p = clamp01((u - 0.420) / 0.058)
          tmpA.addVectors(wLeftHand, wRightHand).multiplyScalar(0.5)
          tmpB.copy(hLeftHand)
          tmpB.y += 0.10
          orbGroupRef.current.position.lerpVectors(tmpA, tmpB, p)
          orbGroupRef.current.position.y += Math.sin(Math.PI * p) * 0.46
          orbGroupRef.current.scale.setScalar(1.15 + 0.14 * Math.sin(t * 18))
        } else {
          // Cradled above 奇仔 palm until burst
          const fadeOut = u > 0.565 ? 1.0 - smoothstep((u - 0.565) / 0.035) : 1.0
          orbGroupRef.current.position.set(hLeftHand.x, hLeftHand.y + 0.11, hLeftHand.z + 0.02)
          orbGroupRef.current.scale.setScalar(Math.max(0.001, (0.95 + 0.14 * Math.sin(t * 10)) * fadeOut))
        }
        orbGroupRef.current.rotation.y = t * 2.8
      }
    }

    // Act 4: Stage-wide swirling glowing 3D butterflies + soft bokeh stardust enveloping BOTH robots!
    const isMagic = u >= 0.565 && u <= 0.720
    if (butterflyGroupRef.current) {
      butterflyGroupRef.current.visible = isMagic
      if (isMagic) {
        const p = clamp01((u - 0.565) / 0.155)
        const env = smoothstep(p / 0.16) * (1.0 - smoothstep((p - 0.74) / 0.26))
        const children = butterflyGroupRef.current.children
        for (let i = 0; i < children.length && i < assets.butterflySeeds.length; i++) {
          const bf = children[i]
          const s = assets.butterflySeeds[i]
          const r = 0.20 + p * s.rMax
          const ang = s.angle0 + p * s.speedAng * Math.PI * 1.5
          bf.position.set(
            Math.cos(ang) * r,
            s.yBase + Math.sin(p * Math.PI) * s.yRise * 0.6,
            Math.sin(ang) * r * 0.65
          )
          bf.rotation.y = -ang + Math.PI * 0.5
          bf.rotation.x = 0.24 * Math.sin(t * 3 + s.phase)
          bf.scale.setScalar(s.scale * Math.max(0.001, env))
          const flap = 0.35 + 0.85 * Math.sin(t * s.flapFreq + s.phase)
          if (bf.children[0]) bf.children[0].rotation.y = flap
          if (bf.children[1]) bf.children[1].rotation.y = -flap
        }
      }
    }
    if (stardustRef.current) {
      stardustRef.current.visible = isMagic
      if (isMagic) {
        const p = clamp01((u - 0.565) / 0.155)
        const env = smoothstep(p / 0.16) * (1.0 - smoothstep((p - 0.72) / 0.28))
        assets.matDust.opacity = env * (lightingMode === 'cyber' ? 0.94 : 0.72)
        const attr = assets.geoDust.getAttribute('position') as THREE.BufferAttribute
        const arr = attr.array as Float32Array
        for (let i = 0; i < STARDUST_COUNT; i++) {
          const s = assets.dustSeeds[i]
          const ang = s.angle0 + p * s.speed * Math.PI * 1.6
          const r = s.r0 * (0.28 + 0.88 * smoothstep(p / 0.5))
          arr[i * 3] = Math.cos(ang) * r
          arr[i * 3 + 1] = s.y0 + p * s.rise
          arr[i * 3 + 2] = Math.sin(ang) * r * 0.7
        }
        attr.needsUpdate = true
      }
    }

    // Act 5: TRUE dual-robot fist bump shockwave right at live midpoint of both hands!
    if (u >= 0.768 && u <= 0.782) {
      bumpOriginRef.current.addVectors(hLeftHand, wRightHand).multiplyScalar(0.5)
    }
    const isBump = u >= 0.772 && u <= 0.848
    if (bumpGroupRef.current && bumpOuterRef.current && bumpInnerRef.current && bumpSparksRef.current) {
      bumpGroupRef.current.visible = isBump
      if (isBump) {
        const p = clamp01((u - 0.772) / 0.076)
        const ease = 1 - Math.pow(1 - p, 2.5)
        const o = bumpOriginRef.current
        bumpOuterRef.current.position.copy(o)
        bumpInnerRef.current.position.copy(o)
        bumpOuterRef.current.lookAt(state.camera.position)
        bumpInnerRef.current.lookAt(state.camera.position)
        bumpOuterRef.current.scale.setScalar(0.35 + ease * 3.2)
        bumpInnerRef.current.scale.setScalar(0.28 + ease * 2.2)
        assets.matRing.opacity = (1 - p) * 0.96
        assets.matRingInner.opacity = (1 - p) * 0.92
        assets.matBumpSparks.opacity = 1 - p
        const attr = assets.geoBumpSparks.getAttribute('position') as THREE.BufferAttribute
        const arr = attr.array as Float32Array
        for (let i = 0; i < SPARK_COUNT; i++) {
          const d = assets.bumpDirs[i]
          arr[i * 3] = o.x + d.x * ease
          arr[i * 3 + 1] = o.y + d.y * ease
          arr[i * 3 + 2] = o.z + d.z * ease
        }
        attr.needsUpdate = true
      }
    }

    // Act 6: Spinning 3D 5-point star above 奇仔's upward-facing palm!
    const isGift = u >= 0.845 && u <= 0.998
    if (giftGroupRef.current && giftStarRef.current && giftSparksRef.current) {
      giftGroupRef.current.visible = isGift
      if (isGift) {
        const env = u < 0.87 ? smoothstep((u - 0.845) / 0.025) : u > 0.97 ? 1.0 - smoothstep((u - 0.97) / 0.028) : 1.0
        giftStarRef.current.position.set(
          hLeftHand.x,
          hLeftHand.y + 0.115 + 0.014 * Math.sin(t * 2.8),
          hLeftHand.z + 0.015
        )
        giftStarRef.current.rotation.y = t * 1.4
        giftStarRef.current.rotation.z = Math.sin(t * 1.9) * 0.10
        giftStarRef.current.scale.setScalar(Math.max(0.001, env * (0.95 + 0.08 * Math.sin(t * 4.5))))
        assets.matGiftSparks.opacity = env * 0.92
        const attr = assets.geoGiftSparks.getAttribute('position') as THREE.BufferAttribute
        const arr = attr.array as Float32Array
        for (let i = 0; i < GIFT_SPARK_COUNT; i++) {
          const s = assets.giftSeeds[i]
          const cyc = (t * s.spd + s.offset) % 1.0
          const ang = s.ang + t * 0.8
          arr[i * 3] = hLeftHand.x + Math.cos(ang) * s.rad * (0.7 + 0.4 * cyc)
          arr[i * 3 + 1] = hLeftHand.y + 0.04 + cyc * 0.34
          arr[i * 3 + 2] = hLeftHand.z + 0.015 + Math.sin(ang) * s.rad * (0.7 + 0.4 * cyc)
        }
        attr.needsUpdate = true
      }
    }
  })

  return (
    <group ref={rootGroupRef}>
      {/* Act 2: 元仔 drift floor rings */}
      <group ref={driftGroupRef} visible={false}>
        <mesh ref={driftRing1Ref} geometry={assets.geoDriftRing} material={assets.matMagenta} frustumCulled={false} />
        <mesh ref={driftRing2Ref} geometry={assets.geoDriftRing} material={assets.matCyan} frustumCulled={false} />
      </group>

      {/* Act 3: Starlight Orb */}
      <group ref={orbGroupRef} visible={false}>
        <mesh geometry={assets.geoOrbCore} material={assets.matWhite} frustumCulled={false} />
        <mesh geometry={assets.geoOrbHalo} material={assets.matCyan} frustumCulled={false} />
        <mesh position={[0.11, 0, 0]} geometry={assets.geoMicroSpark} material={assets.matWhite} frustumCulled={false} />
        <mesh position={[-0.095, 0.035, 0.035]} geometry={assets.geoMicroSpark} material={assets.matViolet} frustumCulled={false} />
      </group>

      {/* Act 4: Stage-wide Butterflies & Bokeh Stardust */}
      <group ref={butterflyGroupRef} visible={false}>
        {assets.butterflySeeds.map((s, i) => (
          <group key={i}>
            <mesh geometry={assets.geoWing} material={s.isViolet ? assets.matViolet : assets.matCyan} frustumCulled={false} />
            <mesh geometry={assets.geoWing} material={s.isViolet ? assets.matViolet : assets.matCyan} scale={[-1, 1, 1]} frustumCulled={false} />
          </group>
        ))}
      </group>
      <points ref={stardustRef} geometry={assets.geoDust} material={assets.matDust} visible={false} frustumCulled={false} />

      {/* Act 5: Dual Fist-Bump Shockwave */}
      <group ref={bumpGroupRef} visible={false}>
        <mesh ref={bumpOuterRef} geometry={assets.geoBumpRing} material={assets.matRing} frustumCulled={false} />
        <mesh ref={bumpInnerRef} geometry={assets.geoBumpRing} material={assets.matRingInner} frustumCulled={false} />
        <points ref={bumpSparksRef} geometry={assets.geoBumpSparks} material={assets.matBumpSparks} frustumCulled={false} />
      </group>

      {/* Act 6: 3D 5-Point Star Finale */}
      <group ref={giftGroupRef} visible={false}>
        <group ref={giftStarRef}>
          <mesh geometry={assets.geoStar} material={assets.matStarCore} frustumCulled={false} />
          <mesh geometry={assets.geoStar} material={assets.matCyan} scale={1.12} frustumCulled={false} />
          <mesh geometry={assets.geoStarHalo} material={assets.matCyan} rotation={[Math.PI * 0.5, 0, 0]} frustumCulled={false} />
        </group>
        <points ref={giftSparksRef} geometry={assets.geoGiftSparks} material={assets.matGiftSparks} frustumCulled={false} />
      </group>
    </group>
  )
}
