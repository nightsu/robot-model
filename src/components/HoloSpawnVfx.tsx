import { useEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import type { LightingMode, RobotSlotId } from '../types'
import type { SpawnRevealUniforms } from '../utils/spawnRevealShader'

export type SpawnPhase = 'loading' | 'materializing' | 'ready' | 'error'

interface HoloSpawnVfxProps {
  slotId: RobotSlotId
  targetHeight: number
  phase: SpawnPhase
  spawnUniforms: SpawnRevealUniforms
  lightingMode: LightingMode
  onMaterializeComplete: () => void
}

const SWEEP_DURATION = 1.35
const BURST_DURATION = 0.42
const PARTICLE_COUNT = 96

function easeInOutCubic(t: number): number {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2
}

export function HoloSpawnVfx({
  slotId,
  targetHeight,
  phase,
  spawnUniforms,
  lightingMode,
  onMaterializeComplete,
}: HoloSpawnVfxProps) {
  const rootRef = useRef<THREE.Group>(null)
  const scanGroupRef = useRef<THREE.Group>(null)
  const haloRef = useRef<THREE.Mesh>(null)
  const beamMeshRef = useRef<THREE.Mesh>(null)
  const padMeshRef = useRef<THREE.Mesh>(null)
  const pointsRef = useRef<THREE.Points>(null)

  const elapsedRef = useRef(0)
  const completedRef = useRef(false)
  const lastPhaseRef = useRef<SpawnPhase>(phase)

  const beamHeight = targetHeight + 0.24
  const staggerDelay = slotId === 'wheeled' ? 0.18 : 0.0

  // Shared GPU resources created once per targetHeight
  const resources = useMemo(() => {
    const padGeo = new THREE.PlaneGeometry(1.45, 1.45)
    const padMat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uColor: { value: new THREE.Color('#34e8ff') },
        uOpacity: { value: 1 },
        uShock: { value: 0 },
        uGain: { value: 1 },
      },
      vertexShader: `
        varying vec2 vUv;
        void main() {
          vUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        varying vec2 vUv;
        uniform float uTime;
        uniform vec3 uColor;
        uniform float uOpacity;
        uniform float uShock;
        uniform float uGain;

        void main() {
          vec2 p = (vUv - 0.5) * 2.0;
          float r = length(p);
          float a = atan(p.y, p.x);

          // Core radial glow
          float core = exp(-r * r * 6.5) * 0.42;

          // Precision concentric rings
          float ring1 = smoothstep(0.022, 0.0, abs(r - 0.46));
          float ring2 = smoothstep(0.014, 0.0, abs(r - 0.68));
          float ring3 = smoothstep(0.012, 0.0, abs(r - 0.86));

          // Rotating segmented tech arcs
          float segA = smoothstep(0.1, 0.25, sin(a * 4.0 + uTime * 1.4));
          float arc1 = smoothstep(0.026, 0.0, abs(r - 0.58)) * segA;
          float segB = smoothstep(0.25, 0.42, sin(a * 6.0 - uTime * 0.95));
          float arc2 = smoothstep(0.018, 0.0, abs(r - 0.77)) * segB;

          // Fine radial tick marks
          float ticks = smoothstep(0.92, 0.985, cos(a * 36.0)) *
                        step(0.64, r) * step(r, 0.71) * 0.55;

          // Expanding completion shockwave ring
          float shockAlpha = 0.0;
          if (uShock > 0.001) {
            float sr = mix(0.28, 1.02, uShock);
            shockAlpha = smoothstep(0.09, 0.0, abs(r - sr)) * (1.0 - uShock) * 1.35;
          }

          float radialMask = smoothstep(1.0, 0.9, r);
          float intensity = (core + ring1 * 0.85 + ring2 * 0.45 + ring3 * 0.3 + arc1 * 0.9 + arc2 * 0.65 + ticks + shockAlpha) * radialMask;
          float alpha = clamp(intensity * uOpacity * uGain, 0.0, 1.0);
          if (alpha < 0.004) discard;
          gl_FragColor = vec4(uColor * (0.95 + core * 0.8 + shockAlpha * 0.6), alpha);
        }
      `,
    })

    const beamGeo = new THREE.CylinderGeometry(0.4, 0.45, beamHeight, 56, 1, true)
    const beamMat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uColor: { value: new THREE.Color('#34e8ff') },
        uOpacity: { value: 1 },
        uGain: { value: 1 },
        uBeamHeight: { value: beamHeight },
        uScanY: { value: -0.15 },
        uScanClipActive: { value: 0 },
      },
      vertexShader: `
        varying vec2 vUv;
        varying vec3 vNormalView;
        varying vec3 vViewPos;
        varying float vWorldY;
        void main() {
          vUv = uv;
          vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
          vViewPos = -mvPos.xyz;
          vNormalView = normalize(normalMatrix * normal);
          vWorldY = (modelMatrix * vec4(position, 1.0)).y;
          gl_Position = projectionMatrix * mvPos;
        }
      `,
      fragmentShader: `
        varying vec2 vUv;
        varying vec3 vNormalView;
        varying vec3 vViewPos;
        varying float vWorldY;
        uniform float uTime;
        uniform vec3 uColor;
        uniform float uOpacity;
        uniform float uGain;
        uniform float uBeamHeight;
        uniform float uScanY;
        uniform float uScanClipActive;

        void main() {
          vec3 n = normalize(vNormalView);
          vec3 v = normalize(vViewPos);
          float fresnel = pow(1.0 - abs(dot(n, v)), 1.75);

          // Vertical energy ribbons
          float ribbons = 0.55 + 0.45 * sin(vUv.x * 62.8318 + uTime * 1.1) *
                                         sin(vUv.x * 18.8495 - uTime * 0.7);
          // Fine upward scanlines
          float scanlines = 0.72 + 0.28 * sin(vUv.y * 120.0 - uTime * 10.0);

          // Smooth top & bottom envelope
          float botFade = smoothstep(0.0, 0.14, vUv.y);
          float topFade = smoothstep(1.0, 0.62, vUv.y);
          float env = botFade * topFade;

          // During materialization, cleanly fade out below uScanY so solid robot is unobstructed
          float clipFade = 1.0;
          if (uScanClipActive > 0.5) {
            clipFade = smoothstep(uScanY - 0.08, uScanY + 0.14, vWorldY);
          }

          float glow = (0.14 + fresnel * 0.62) * ribbons * scanlines * env * clipFade;
          float alpha = clamp(glow * uOpacity * uGain, 0.0, 0.92);
          if (alpha < 0.004) discard;
          gl_FragColor = vec4(uColor * (0.9 + fresnel * 0.7), alpha);
        }
      `,
    })

    const scanDiscGeo = new THREE.RingGeometry(0.18, 0.48, 64)
    const scanDiscMat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uColor: { value: new THREE.Color('#34e8ff') },
        uOpacity: { value: 1 },
        uGain: { value: 1 },
      },
      vertexShader: `
        varying vec2 vUv;
        varying vec3 vPos;
        void main() {
          vUv = uv;
          vPos = position;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        varying vec2 vUv;
        varying vec3 vPos;
        uniform float uTime;
        uniform vec3 uColor;
        uniform float uOpacity;
        uniform float uGain;

        void main() {
          float r = length(vPos.xy);
          float a = atan(vPos.y, vPos.x);
          float outerRim = smoothstep(0.032, 0.0, abs(r - 0.455));
          float innerRim = smoothstep(0.022, 0.0, abs(r - 0.20));
          float grid = (0.5 + 0.5 * sin(r * 75.0 - uTime * 8.0)) *
                       (0.55 + 0.45 * cos(a * 16.0 + uTime * 2.5));
          float body = smoothstep(0.48, 0.32, r) * smoothstep(0.17, 0.25, r) * grid * 0.38;
          float intensity = outerRim * 1.35 + innerRim * 0.7 + body;
          float alpha = clamp(intensity * uOpacity * uGain, 0.0, 1.0);
          if (alpha < 0.004) discard;
          gl_FragColor = vec4(uColor * (1.2 + outerRim * 0.9), alpha);
        }
      `,
    })

    const scanRimGeo = new THREE.TorusGeometry(0.47, 0.0055, 8, 96)
    const scanRimMat = new THREE.MeshBasicMaterial({
      color: new THREE.Color('#34e8ff'),
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      toneMapped: false,
    })

    const haloGeo = new THREE.TorusGeometry(0.43, 0.004, 8, 96)
    const haloMat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uColor: { value: new THREE.Color('#34e8ff') },
        uOpacity: { value: 1 },
        uGain: { value: 1 },
      },
      vertexShader: `
        varying vec2 vUv;
        void main() {
          vUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        varying vec2 vUv;
        uniform float uTime;
        uniform vec3 uColor;
        uniform float uOpacity;
        uniform float uGain;
        void main() {
          float dash = smoothstep(0.32, 0.55, sin(vUv.x * 62.8318 * 0.5 + uTime * 3.0));
          float alpha = dash * 0.85 * uOpacity * uGain;
          if (alpha < 0.01) discard;
          gl_FragColor = vec4(uColor * 1.35, alpha);
        }
      `,
    })

    const pGeo = new THREE.BufferGeometry()
    const positions = new Float32Array(PARTICLE_COUNT * 3)
    const seeds = new Float32Array(PARTICLE_COUNT * 4) // angle, radius, speed, heightOffset
    for (let i = 0; i < PARTICLE_COUNT; i++) {
      seeds[i * 4 + 0] = Math.random() * Math.PI * 2
      seeds[i * 4 + 1] = 0.14 + Math.random() * 0.31
      seeds[i * 4 + 2] = 0.25 + Math.random() * 0.55
      seeds[i * 4 + 3] = Math.random()
    }
    pGeo.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    pGeo.setAttribute('aSeed', new THREE.BufferAttribute(seeds, 4))

    const pMat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uColor: { value: new THREE.Color('#34e8ff') },
        uOpacity: { value: 1 },
        uGain: { value: 1 },
        uBeamHeight: { value: beamHeight },
        uScanY: { value: -0.15 },
        uScanFocus: { value: 0 },
        uSpread: { value: 1 },
      },
      vertexShader: `
        attribute vec4 aSeed;
        uniform float uTime;
        uniform float uBeamHeight;
        uniform float uScanY;
        uniform float uScanFocus;
        uniform float uSpread;
        varying float vAlpha;

        void main() {
          float angle = aSeed.x + uTime * (0.45 + aSeed.z * 0.5);
          float h = fract(aSeed.w + uTime * aSeed.z * 0.32) * uBeamHeight;
          float r = aSeed.y * uSpread;

          // Brighter cluster near scan plane while materializing
          float distScan = abs(h - uScanY);
          float nearScan = exp(-distScan * distScan * 18.0);
          float edgeFade = smoothstep(0.0, 0.16, h) * smoothstep(uBeamHeight, uBeamHeight - 0.24, h);
          vAlpha = mix(edgeFade * (0.45 + 0.55 * nearScan), (0.18 + 0.92 * nearScan) * edgeFade, uScanFocus);

          vec3 pos = vec3(cos(angle) * r, h, sin(angle) * r);
          vec4 mvPos = modelViewMatrix * vec4(pos, 1.0);
          gl_PointSize = clamp((16.0 + nearScan * 14.0 * uScanFocus) / max(-mvPos.z, 0.5), 2.0, 18.0);
          gl_Position = projectionMatrix * mvPos;
        }
      `,
      fragmentShader: `
        uniform vec3 uColor;
        uniform float uOpacity;
        uniform float uGain;
        varying float vAlpha;

        void main() {
          float d = length(gl_PointCoord - 0.5);
          float glow = smoothstep(0.5, 0.05, d);
          float alpha = glow * vAlpha * uOpacity * uGain;
          if (alpha < 0.01) discard;
          gl_FragColor = vec4(uColor * 1.4, alpha);
        }
      `,
    })

    return {
      padGeo,
      padMat,
      beamGeo,
      beamMat,
      scanDiscGeo,
      scanDiscMat,
      scanRimGeo,
      scanRimMat,
      haloGeo,
      haloMat,
      pGeo,
      pMat,
    }
  }, [beamHeight])

  useEffect(() => {
    return () => {
      resources.padGeo.dispose()
      resources.padMat.dispose()
      resources.beamGeo.dispose()
      resources.beamMat.dispose()
      resources.scanDiscGeo.dispose()
      resources.scanDiscMat.dispose()
      resources.scanRimGeo.dispose()
      resources.scanRimMat.dispose()
      resources.haloGeo.dispose()
      resources.haloMat.dispose()
      resources.pGeo.dispose()
      resources.pMat.dispose()
    }
  }, [resources])

  useFrame(({ clock }, rawDelta) => {
    const dt = Math.min(rawDelta, 0.05)
    const t = clock.getElapsedTime()
    const root = rootRef.current
    if (!root) return

    if (lastPhaseRef.current !== phase) {
      lastPhaseRef.current = phase
      elapsedRef.current = 0
      if (phase === 'loading' || phase === 'materializing') {
        completedRef.current = false
      }
    }

    if (phase === 'ready') {
      spawnUniforms.uSpawnActive.value = 0
      spawnUniforms.uSpawnFlash.value = 0
      root.visible = false
      return
    }

    root.visible = true
    elapsedRef.current += dt

    const isError = phase === 'error'
    const isStudio = lightingMode === 'studio'
    const hex = isError ? '#f59e0b' : isStudio ? '#14b8e8' : '#34e8ff'
    const gain = isError ? 0.55 : isStudio ? 0.72 : 1.0

    spawnUniforms.uSpawnColor.value.set(hex)
    spawnUniforms.uSpawnTime.value = t

    resources.padMat.uniforms.uColor.value.set(hex)
    resources.padMat.uniforms.uGain.value = gain
    resources.padMat.uniforms.uTime.value = t

    resources.beamMat.uniforms.uColor.value.set(hex)
    resources.beamMat.uniforms.uGain.value = gain
    resources.beamMat.uniforms.uTime.value = t

    resources.scanDiscMat.uniforms.uColor.value.set(hex)
    resources.scanDiscMat.uniforms.uGain.value = gain
    resources.scanDiscMat.uniforms.uTime.value = t

    resources.scanRimMat.color.set(hex)

    resources.haloMat.uniforms.uColor.value.set(hex)
    resources.haloMat.uniforms.uGain.value = gain
    resources.haloMat.uniforms.uTime.value = t

    resources.pMat.uniforms.uColor.value.set(hex)
    resources.pMat.uniforms.uGain.value = gain
    resources.pMat.uniforms.uTime.value = t

    if (phase === 'loading' || isError) {
      spawnUniforms.uSpawnActive.value = 1
      spawnUniforms.uSpawnY.value = -0.15
      spawnUniforms.uSpawnFlash.value = 0

      const probeY = isError
        ? 0.22 + 0.08 * Math.sin(t * 1.4)
        : (0.14 + (0.5 + 0.5 * Math.sin(t * 1.35)) * (targetHeight * 0.78))
      const baseOp = isError ? 0.42 : 0.92

      resources.padMat.uniforms.uOpacity.value = baseOp
      resources.padMat.uniforms.uShock.value = 0

      resources.beamMat.uniforms.uOpacity.value = isError ? 0.22 : 0.78
      resources.beamMat.uniforms.uScanClipActive.value = 0
      resources.beamMat.uniforms.uScanY.value = -0.15

      resources.scanDiscMat.uniforms.uOpacity.value = baseOp
      resources.scanRimMat.opacity = baseOp * 0.85 * gain
      resources.haloMat.uniforms.uOpacity.value = isError ? 0.35 : 0.85

      resources.pMat.uniforms.uOpacity.value = isError ? 0.28 : 0.9
      resources.pMat.uniforms.uScanFocus.value = 0
      resources.pMat.uniforms.uSpread.value = 1

      if (beamMeshRef.current) {
        beamMeshRef.current.scale.set(1, isError ? 0.35 : 1, 1)
        beamMeshRef.current.position.y = (beamHeight * (isError ? 0.35 : 1)) * 0.5
      }
      if (scanGroupRef.current) {
        scanGroupRef.current.position.y = probeY
        scanGroupRef.current.scale.setScalar(1)
        scanGroupRef.current.rotation.y = t * 0.65
      }
      if (haloRef.current) {
        haloRef.current.rotation.z = -t * 1.15
        haloRef.current.position.y = 0.075
      }
      return
    }

    // phase === 'materializing'
    const e = elapsedRef.current - staggerDelay
    if (e < 0) {
      // Staggered hold: keep full loading beam active before sweep starts
      spawnUniforms.uSpawnActive.value = 1
      spawnUniforms.uSpawnY.value = -0.15
      spawnUniforms.uSpawnFlash.value = 0
      resources.padMat.uniforms.uOpacity.value = 0.95
      resources.padMat.uniforms.uShock.value = 0
      resources.beamMat.uniforms.uOpacity.value = 0.82
      resources.beamMat.uniforms.uScanClipActive.value = 0
      resources.scanDiscMat.uniforms.uOpacity.value = 0.95
      resources.scanRimMat.opacity = 0.85 * gain
      resources.haloMat.uniforms.uOpacity.value = 0.88
      resources.pMat.uniforms.uOpacity.value = 0.95
      resources.pMat.uniforms.uScanFocus.value = 0.2
      resources.pMat.uniforms.uSpread.value = 1
      if (beamMeshRef.current) {
        beamMeshRef.current.scale.set(1, 1, 1)
        beamMeshRef.current.position.y = beamHeight * 0.5
      }
      if (scanGroupRef.current) {
        scanGroupRef.current.position.y = 0.08
        scanGroupRef.current.scale.setScalar(1)
        scanGroupRef.current.rotation.y = t * 1.2
      }
      if (haloRef.current) {
        haloRef.current.rotation.z = -t * 1.6
        haloRef.current.position.y = 0.075
      }
      return
    }

    if (e < SWEEP_DURATION) {
      const p = e / SWEEP_DURATION
      const eased = easeInOutCubic(p)
      const scanY = THREE.MathUtils.lerp(-0.04, targetHeight + 0.14, eased)

      spawnUniforms.uSpawnActive.value = 1
      spawnUniforms.uSpawnY.value = scanY
      spawnUniforms.uSpawnFlash.value = 0

      // Gently narrow ring past the head near the end of sweep
      const headTaper = p > 0.82 ? THREE.MathUtils.lerp(1, 0.42, (p - 0.82) / 0.18) : 1
      const endFade = p > 0.9 ? THREE.MathUtils.lerp(1, 0.25, (p - 0.9) / 0.1) : 1

      resources.padMat.uniforms.uOpacity.value = 0.95 * (1 - p * 0.25)
      resources.padMat.uniforms.uShock.value = 0

      resources.beamMat.uniforms.uOpacity.value = 0.85 * endFade
      resources.beamMat.uniforms.uScanClipActive.value = 1
      resources.beamMat.uniforms.uScanY.value = scanY

      resources.scanDiscMat.uniforms.uOpacity.value = 1.0 * endFade
      resources.scanRimMat.opacity = 0.95 * endFade * gain
      resources.haloMat.uniforms.uOpacity.value = 0.92 * endFade

      resources.pMat.uniforms.uOpacity.value = 1.0 * endFade
      resources.pMat.uniforms.uScanY.value = scanY
      resources.pMat.uniforms.uScanFocus.value = 1.0
      resources.pMat.uniforms.uSpread.value = headTaper

      if (beamMeshRef.current) {
        beamMeshRef.current.scale.set(1, 1, 1)
        beamMeshRef.current.position.y = beamHeight * 0.5
      }
      if (scanGroupRef.current) {
        scanGroupRef.current.position.y = Math.max(0.02, scanY)
        scanGroupRef.current.scale.setScalar(headTaper)
        scanGroupRef.current.rotation.y = t * 1.4
      }
      if (haloRef.current) {
        haloRef.current.rotation.z = -t * 2.1
        haloRef.current.position.y = 0.065
      }
      return
    }

    const b = e - SWEEP_DURATION
    if (b < BURST_DURATION) {
      const bp = b / BURST_DURATION
      const fadeOut = 1 - bp
      spawnUniforms.uSpawnActive.value = 0
      spawnUniforms.uSpawnFlash.value = Math.sin(Math.PI * bp)

      resources.padMat.uniforms.uOpacity.value = fadeOut * 0.95
      resources.padMat.uniforms.uShock.value = bp

      resources.beamMat.uniforms.uOpacity.value = fadeOut * 0.25
      resources.scanDiscMat.uniforms.uOpacity.value = fadeOut * 0.35
      resources.scanRimMat.opacity = fadeOut * 0.35 * gain
      resources.haloMat.uniforms.uOpacity.value = fadeOut * 0.35
      resources.pMat.uniforms.uOpacity.value = fadeOut * 0.85
      resources.pMat.uniforms.uSpread.value = 1 + bp * 0.9

      if (scanGroupRef.current) {
        scanGroupRef.current.position.y = targetHeight + 0.14 + bp * 0.18
        scanGroupRef.current.scale.setScalar(Math.max(0.05, 0.42 * fadeOut))
      }
      return
    }

    // Complete
    spawnUniforms.uSpawnActive.value = 0
    spawnUniforms.uSpawnFlash.value = 0
    root.visible = false
    if (!completedRef.current) {
      completedRef.current = true
      onMaterializeComplete()
    }
  })

  return (
    <group ref={rootRef} name={`${slotId}_holo_spawn`}>
      {/* 1. Floor Emitter Pad */}
      <mesh
        ref={padMeshRef}
        geometry={resources.padGeo}
        material={resources.padMat}
        position={[0, 0.004, 0]}
        rotation={[-Math.PI / 2, 0, 0]}
        renderOrder={10}
      />

      {/* 2. Volumetric Holographic Summon Beam */}
      <mesh
        ref={beamMeshRef}
        geometry={resources.beamGeo}
        material={resources.beamMat}
        position={[0, beamHeight * 0.5, 0]}
        renderOrder={11}
      />

      {/* 3. Active Laser Scan Ring + Counter-Rotating Calibration Halo */}
      <group ref={scanGroupRef} position={[0, 0.25, 0]}>
        <mesh
          geometry={resources.scanDiscGeo}
          material={resources.scanDiscMat}
          rotation={[-Math.PI / 2, 0, 0]}
          renderOrder={12}
        />
        <mesh
          geometry={resources.scanRimGeo}
          material={resources.scanRimMat}
          rotation={[-Math.PI / 2, 0, 0]}
          renderOrder={12}
        />
        <mesh
          ref={haloRef}
          geometry={resources.haloGeo}
          material={resources.haloMat}
          position={[0, 0.075, 0]}
          rotation={[Math.PI / 2, 0, 0]}
          renderOrder={12}
        />
      </group>

      {/* 4. Rising Quantum Data Motes */}
      <points
        ref={pointsRef}
        geometry={resources.pGeo}
        material={resources.pMat}
        renderOrder={13}
      />
    </group>
  )
}
