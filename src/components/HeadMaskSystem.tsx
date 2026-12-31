import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { HEAD_MASK_PRESETS, type HeadMaskId, type LightingMode, type MaterialConfig } from '../types'
import { HEAD_MASK_TO_INDEX, type BodySkinUniforms } from '../utils/bodySkinShader'
import { attachSpawnRevealShader, type SpawnRevealUniforms } from '../utils/spawnRevealShader'
import {
  getGwenHoodInnerTexture,
  getGwenWhiteMaskTexture,
  getMilesWebTexture,
  getNanoSparkTexture,
  getSpiderWebTexture,
} from '../utils/headMasks'

const SCAN_DURATION = 0.58
const BODY_SCAN_START = 0.44
const BODY_SCAN_END = 1.65
const BOOT_FLASH_DURATION = 0.30
const SPARK_COUNT = 56

const CHEST_LED_STYLE: Record<HeadMaskId, { color: string; mult: number }> = {
  default: { color: '#2ee6ff', mult: 1.0 },
  spider: { color: '#ff3350', mult: 1.1 },
  miles: { color: '#ff1f40', mult: 1.1 },
  gwen: { color: '#22e5ff', mult: 1.1 },
  iron: { color: '#d8f8ff', mult: 1.65 },
}

type TexMode = 'none' | 'spider' | 'miles' | 'gwenFace' | 'gwenHoodInner'

interface SetUniforms {
  uClipMode: { value: number } // 0 = full visible, 1 = dissolving old head, 2 = materializing new head
  uScanY: { value: number }
  uScanColor: { value: THREE.Color }
  uBootFlash: { value: number }
  uTime: { value: number }
  uEmissiveBoost: { value: number }
  uHeadMinY: { value: number }
  uHeadMaxY: { value: number }
  uHeadCenter: { value: THREE.Vector3 }
  uVisorCenter: { value: THREE.Vector3 }
  uVisorSize: { value: THREE.Vector3 }
  uFrontSign: { value: number }
}

interface HeadSetBundle {
  meshes: THREE.Mesh[]
  materials: THREE.MeshPhysicalMaterial[]
  emissiveMaterials: Array<{ mat: THREE.MeshPhysicalMaterial; baseIntensity: number }>
  uniforms: SetUniforms
}

function getScanColorFor(id: HeadMaskId): string {
  return HEAD_MASK_PRESETS.find((p) => p.id === id)?.scanColor ?? '#38e8ff'
}

function buildMorphMaterial(
  orig: THREE.Material,
  meshName: string,
  maskId: HeadMaskId,
  shared: SetUniforms,
  lightingMode: LightingMode
): { mat: THREE.MeshPhysicalMaterial; baseEmissive: number; isEmissive: boolean } {
  const isStudio = lightingMode === 'studio'
  const std = orig instanceof THREE.MeshStandardMaterial ? orig : null
  const mName = orig.name || ''

  const isLed =
    mName === 'Mat_CyanLED' ||
    mName === 'Mat_SpiderLens' ||
    mName === 'Mat_IronEye'

  let texMode: TexMode = 'none'
  if (meshName === 'HeadSpider_MaskShell') texMode = 'spider'
  else if (meshName === 'HeadMiles_MaskShell') texMode = 'miles'
  else if (meshName === 'HeadGwen_MaskShell' || meshName === 'HeadGwen_HoodOuter' || meshName === 'HeadGwen_HoodRim') {
    texMode = 'gwenFace'
  } else if (meshName === 'HeadGwen_HoodInner') {
    texMode = 'gwenHoodInner'
  }

  // Unified Spider-Verse halftone Ben-Day dots + ink hatching across ALL 3 Spider-Verse heads!
  const isSpiderVerse =
    (maskId === 'spider' || maskId === 'miles' || maskId === 'gwen') && !isLed
  const isGwenInner = meshName === 'HeadGwen_HoodInner'

  const baseColor = std ? std.color.clone() : new THREE.Color('#cfd6e0')
  let roughness = std ? std.roughness : 0.42
  let metalness = std ? std.metalness : 0.04
  let clearcoat = orig instanceof THREE.MeshPhysicalMaterial ? orig.clearcoat : 0.0
  let clearcoatRoughness = orig instanceof THREE.MeshPhysicalMaterial ? orig.clearcoatRoughness : 0.08
  let envMapIntensity = isStudio ? 0.78 : 1.18
  let emissive = std ? std.emissive.clone() : new THREE.Color('#000000')
  let baseEmissive = std ? std.emissiveIntensity : 0.0

  if (mName === 'Mat_VisorGlass') {
    roughness = 0.04
    metalness = 0.14
    clearcoat = 1.0
    clearcoatRoughness = 0.03
    envMapIntensity = isStudio ? 1.15 : 1.48
  } else if (mName === 'Mat_SpiderFabric' || mName === 'Mat_MilesBlack' || mName === 'Mat_GwenWhite') {
    roughness = 0.62
    metalness = 0.02
    clearcoat = 0.0
    envMapIntensity = isStudio ? 0.56 : 0.92
  } else if (mName === 'Mat_GwenHoodInner') {
    roughness = 0.58
    metalness = 0.03
    clearcoat = 0.0
    envMapIntensity = isStudio ? 0.62 : 0.95
  } else if (mName === 'Mat_MilesRed') {
    roughness = 0.36
    metalness = 0.06
    emissive.set('#9e1125')
    baseEmissive = 0.32
  } else if (mName === 'Mat_GwenMagenta') {
    roughness = 0.30
    metalness = 0.04
    emissive.set('#f02082')
    baseEmissive = 0.55
  } else if (mName === 'Mat_IronGold') {
    baseColor.set('#e6b65c')
    roughness = 0.22
    metalness = 0.88
    clearcoat = 0.40
    clearcoatRoughness = 0.10
    envMapIntensity = isStudio ? 1.25 : 1.65
  } else if (mName === 'Mat_IronCrimson') {
    baseColor.set('#9e0c18')
    roughness = 0.19
    metalness = 0.84
    clearcoat = 0.95
    clearcoatRoughness = 0.05
    envMapIntensity = isStudio ? 1.15 : 1.55
  } else if (mName === 'Mat_AnodizedGunmetal' || mName === 'Mat_TitaniumCap') {
    envMapIntensity = isStudio ? 0.78 : 1.18
  } else if (mName === 'Mat_MatteRubber') {
    roughness = 0.86
    metalness = 0.02
    clearcoat = 0.0
    envMapIntensity = isStudio ? 0.42 : 0.62
  } else if (mName === 'Mat_CeramicWhite') {
    roughness = 0.44
    metalness = 0.03
    clearcoat = 0.0
    envMapIntensity = isStudio ? 0.62 : 0.96
  } else if (isLed) {
    if (mName === 'Mat_CyanLED') {
      emissive.set('#2ee6ff')
      baseEmissive = 2.6
    } else if (mName === 'Mat_SpiderLens') {
      emissive.set('#f6fbff')
      baseEmissive = 1.9
    } else if (mName === 'Mat_IronEye') {
      emissive.set('#dff6ff')
      baseEmissive = 3.1
    }
    roughness = 0.09
    metalness = 0.0
  }

  const mat = new THREE.MeshPhysicalMaterial({
    name: `${mName}_${meshName}`,
    color: baseColor,
    roughness,
    metalness,
    clearcoat,
    clearcoatRoughness,
    emissive,
    emissiveIntensity: baseEmissive,
    envMapIntensity,
    side: THREE.DoubleSide,
    toneMapped: !isLed,
  })

  const extraUniforms: Record<string, { value: unknown }> = {
    uClipMode: shared.uClipMode,
    uScanY: shared.uScanY,
    uScanColor: shared.uScanColor,
    uBootFlash: shared.uBootFlash,
    uTime: shared.uTime,
    uEmissiveBoost: shared.uEmissiveBoost,
    uHeadMinY: shared.uHeadMinY,
    uHeadMaxY: shared.uHeadMaxY,
    uHeadCenter: shared.uHeadCenter,
    uVisorCenter: shared.uVisorCenter,
    uVisorSize: shared.uVisorSize,
    uFrontSign: shared.uFrontSign,
    uSvDotColor: {
      value: new THREE.Color(
        maskId === 'miles' ? '#ff2a48' : maskId === 'gwen' ? '#3beeff' : '#ffd2a8'
      ),
    },
    uSvAccentColor: {
      value: new THREE.Color(
        maskId === 'miles' ? '#ff2442' : maskId === 'gwen' ? '#ff3da5' : '#ff3b5c'
      ),
    },
  }

  if (texMode === 'spider') extraUniforms.uMapA = { value: getSpiderWebTexture() }
  else if (texMode === 'miles') extraUniforms.uMapA = { value: getMilesWebTexture() }
  else if (texMode === 'gwenFace') extraUniforms.uMapA = { value: getGwenWhiteMaskTexture() }
  else if (texMode === 'gwenHoodInner') extraUniforms.uMapA = { value: getGwenHoodInnerTexture() }

  mat.customProgramCacheKey = () =>
    `hm-sv-v4-${texMode}-${isSpiderVerse ? 'sv' : 'pbr'}-${isGwenInner ? 'gi' : 'no'}`

  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, extraUniforms)

    shader.vertexShader = shader.vertexShader
      .replace(
        '#include <common>',
        `#include <common>
varying vec3 vHmLocal;
varying vec3 vHmViewNormal;`
      )
      .replace(
        '#include <defaultnormal_vertex>',
        `#include <defaultnormal_vertex>
vHmViewNormal = normalize(transformedNormal);`
      )
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
vHmLocal = position;`
      )

    const mapDecl = texMode === 'none' ? '' : 'uniform sampler2D uMapA;'
    const colorInject =
      texMode === 'none' ? '' : `diffuseColor.rgb = texture2D(uMapA, hmUv).rgb;`

    const gwenInnerBoost = isGwenInner
      ? `totalEmissiveRadiance += texture2D(uMapA, hmUv).rgb * 0.48;`
      : ''

    const svBlock = isSpiderVerse
      ? `
vec3 svN = normalize(vHmViewNormal);
float svNdl = dot(svN, normalize(vec3(0.42, 0.65, 0.62)));
// 1. Spider-Verse Ben-Day halftone dots in bright comic highlight zones
float svHi = smoothstep(0.46, 0.78, svNdl);
vec2 svRot = vec2(
  gl_FragCoord.x * 0.7071 - gl_FragCoord.y * 0.7071,
  gl_FragCoord.x * 0.7071 + gl_FragCoord.y * 0.7071
) * 0.42;
vec2 svCell = fract(svRot) - 0.5;
float svDot = smoothstep(0.30 * svHi + 0.04, 0.14 * svHi, length(svCell));
outgoingLight += uSvDotColor * (svDot * svHi * 0.22);

// 2. Hand-inked 45-degree diagonal comic shadow hatching
float svSh = smoothstep(0.28, -0.18, svNdl);
float svStripe = smoothstep(0.62, 0.88, sin((gl_FragCoord.x + gl_FragCoord.y) * 0.78));
outgoingLight *= (1.0 - svSh * svStripe * 0.30);

// 3. Subtle comic ink contour rim + faint Spider-Verse chromatic accent
float svRim = 1.0 - abs(svN.z);
float svInk = smoothstep(0.68, 0.88, svRim);
outgoingLight = mix(outgoingLight, outgoingLight * 0.22, svInk * 0.72);
outgoingLight += uSvAccentColor * (smoothstep(0.60, 0.74, svRim) * (1.0 - smoothstep(0.74, 0.86, svRim)) * 0.16);
`
      : ''

    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
varying vec3 vHmLocal;
varying vec3 vHmViewNormal;
uniform float uClipMode;
uniform float uScanY;
uniform vec3 uScanColor;
uniform vec3 uSvDotColor;
uniform vec3 uSvAccentColor;
uniform float uBootFlash;
uniform float uTime;
uniform float uEmissiveBoost;
uniform float uHeadMinY;
uniform float uHeadMaxY;
uniform vec3 uHeadCenter;
uniform vec3 uVisorCenter;
uniform vec3 uVisorSize;
uniform float uFrontSign;
${mapDecl}

float hmHexPattern(vec2 p) {
  vec2 q = vec2(p.x * 2.0 * 0.5773503, p.y + p.x * 0.5773503);
  vec2 pi = floor(q);
  vec2 pf = fract(q);
  float v = mod(pi.x + pi.y, 3.0);
  float ca = step(1.0, v);
  float cb = step(2.0, v);
  vec2 ma = step(pf.xy, pf.yx);
  float e = dot(ma, 1.0 - pf.yx + ca * (pf.x + pf.y - 1.0) + cb * (pf.yx - 2.0 * pf.xy));
  return smoothstep(0.08, 0.22, e);
}`
      )
      .replace(
        '#include <clipping_planes_fragment>',
        `#include <clipping_planes_fragment>
float hmNormY = clamp((vHmLocal.y - uHeadMinY) / max(uHeadMaxY - uHeadMinY, 0.001), 0.0, 1.0);
if (uClipMode > 0.5 && uClipMode < 1.5 && hmNormY > uScanY) discard;
if (uClipMode > 1.5 && hmNormY < uScanY) discard;`
      )
      .replace(
        '#include <color_fragment>',
        `#include <color_fragment>
vec3 hmD = normalize((vHmLocal - uHeadCenter) * vec3(1.0, 1.0, uFrontSign));
vec2 hmUv = clamp(vec2(atan(hmD.x, hmD.z) / 6.2831853 + 0.5, asin(clamp(hmD.y, -1.0, 1.0)) / 3.14159265 + 0.5), vec2(0.002), vec2(0.998));
${colorInject}`
      )
      .replace(
        '#include <emissivemap_fragment>',
        `#include <emissivemap_fragment>
${gwenInnerBoost}
if (uClipMode > 0.5) {
  float hmDist = abs(hmNormY - uScanY);
  float hmCore = exp(-hmDist * hmDist * 4500.0);
  float hmBand = smoothstep(0.095, 0.0, hmDist);
  float hmHex = 1.0 - hmHexPattern(vec2(hmUv.x * 32.0, hmNormY * 22.0 - uTime * 0.8));
  float hmShim = 0.72 + 0.28 * sin(uTime * 18.0 + hmUv.x * 32.0);
  totalEmissiveRadiance += uScanColor * (hmCore * 5.2 + hmBand * hmHex * 2.4 * hmShim);
}`
      )
      .replace(
        '#include <opaque_fragment>',
        `${svBlock}
#include <opaque_fragment>`
      )
  }

  return { mat, baseEmissive, isEmissive: isLed }
}

interface HeadMaskSystemProps {
  humanoidRoot: THREE.Object3D | null
  activeMask: HeadMaskId
  replaySignal?: number
  config: MaterialConfig
  lightingMode: LightingMode
  spawnUniforms?: SpawnRevealUniforms
  bodySkinUniforms?: BodySkinUniforms
}

const HEAD_SET_PREFIXES: Record<HeadMaskId, string> = {
  default: 'Head_',
  spider: 'HeadSpider_',
  miles: 'HeadMiles_',
  gwen: 'HeadGwen_',
  iron: 'HeadIron_',
}

export function HeadMaskSystem({
  humanoidRoot,
  activeMask,
  replaySignal = 0,
  config,
  lightingMode,
  spawnUniforms,
  bodySkinUniforms,
}: HeadMaskSystemProps) {
  const bundlesRef = useRef<Record<HeadMaskId, HeadSetBundle> | null>(null)
  const anchorMeshRef = useRef<THREE.Mesh | null>(null)
  const chestLedMeshRef = useRef<THREE.Mesh | null>(null)
  const headBoundsRef = useRef<{ minY: number; maxY: number; center: THREE.Vector3 }>({
    minY: 1.494,
    maxY: 1.768,
    center: new THREE.Vector3(0, 1.632, 0.014),
  })

  const prevMaskRef = useRef<HeadMaskId>(activeMask)
  const currentMaskRef = useRef<HeadMaskId>(activeMask)
  const scanTimerRef = useRef<number>(-1)
  const flashTimerRef = useRef<number>(-1)

  const scanGroupRef = useRef<THREE.Group>(null)
  const ringGroupRef = useRef<THREE.Group>(null)
  const ringOuterRef = useRef<THREE.Mesh>(null)
  const ringDiscRef = useRef<THREE.Mesh>(null)
  const sparksRef = useRef<THREE.Points>(null)
  const bodyRingGroupRef = useRef<THREE.Group>(null)
  const bodyRingTorusRef = useRef<THREE.Mesh>(null)
  const bodyRingDiscRef = useRef<THREE.Mesh>(null)

  const tempPos = useMemo(() => new THREE.Vector3(), [])
  const tempQuat = useMemo(() => new THREE.Quaternion(), [])
  const tempScale = useMemo(() => new THREE.Vector3(), [])
  const tempMat = useMemo(() => new THREE.Matrix4(), [])

  const sparkGeo = useMemo(() => {
    const geo = new THREE.BufferGeometry()
    const positions = new Float32Array(SPARK_COUNT * 3)
    const phases = new Float32Array(SPARK_COUNT * 3)
    for (let i = 0; i < SPARK_COUNT; i++) {
      phases[i * 3] = (i / SPARK_COUNT) * Math.PI * 2 + (Math.random() - 0.5) * 0.2
      phases[i * 3 + 1] = 0.8 + Math.random() * 1.4
      phases[i * 3 + 2] = (Math.random() - 0.5) * 0.055
    }
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    geo.setAttribute('aMeta', new THREE.BufferAttribute(phases, 3))
    return geo
  }, [])

  const sparkTex = useMemo(() => getNanoSparkTexture(), [])

  useLayoutEffect(() => {
    if (!humanoidRoot) return

    let defaultHelmet: THREE.Mesh | null = null
    let defaultVisor: THREE.Mesh | null = null
    let chestLed: THREE.Mesh | null = null
    const rawBuckets: Record<HeadMaskId, THREE.Mesh[]> = {
      default: [],
      spider: [],
      miles: [],
      gwen: [],
      iron: [],
    }

    humanoidRoot.traverse((obj) => {
      if (!(obj as THREE.Mesh).isMesh) return
      const mesh = obj as THREE.Mesh
      if (mesh.name === 'Head_HelmetShell') defaultHelmet = mesh
      if (mesh.name === 'Head_VisorGlass') defaultVisor = mesh
      if (mesh.name === 'Torso_ChestLED_Core') chestLed = mesh
      for (const id of Object.keys(HEAD_SET_PREFIXES) as HeadMaskId[]) {
        if (mesh.name.startsWith(HEAD_SET_PREFIXES[id])) {
          rawBuckets[id].push(mesh)
          break
        }
      }
    })
    chestLedMeshRef.current = chestLed

    if (!defaultHelmet || !defaultVisor) return
    const hMesh = defaultHelmet as THREE.Mesh
    const vMesh = defaultVisor as THREE.Mesh
    hMesh.geometry.computeBoundingBox()
    vMesh.geometry.computeBoundingBox()
    const hBox = hMesh.geometry.boundingBox!.clone()
    const vBox = vMesh.geometry.boundingBox!.clone()

    const headCenter = new THREE.Vector3()
    const visorCenter = new THREE.Vector3()
    const visorSize = new THREE.Vector3()
    hBox.getCenter(headCenter)
    vBox.getCenter(visorCenter)
    vBox.getSize(visorSize)
    const frontSign = visorCenter.z >= headCenter.z ? 1.0 : -1.0

    // Slight vertical padding covers Gwen's draped white hood smoothly during morph sweep
    const minY = hBox.min.y - 0.012
    const maxY = hBox.max.y + 0.012
    anchorMeshRef.current = hMesh
    headBoundsRef.current = { minY, maxY, center: headCenter.clone() }

    const createdBundles = {} as Record<HeadMaskId, HeadSetBundle>
    const allDisposable: THREE.MeshPhysicalMaterial[] = []

    for (const id of Object.keys(HEAD_SET_PREFIXES) as HeadMaskId[]) {
      const uniforms: SetUniforms = {
        uClipMode: { value: 0.0 },
        uScanY: { value: -0.1 },
        uScanColor: { value: new THREE.Color(getScanColorFor(id)) },
        uBootFlash: { value: 0.0 },
        uTime: { value: 0.0 },
        uEmissiveBoost: { value: config.emissiveBoost },
        uHeadMinY: { value: minY },
        uHeadMaxY: { value: maxY },
        uHeadCenter: { value: headCenter.clone() },
        uVisorCenter: { value: visorCenter.clone() },
        uVisorSize: { value: visorSize.clone() },
        uFrontSign: { value: frontSign },
      }
      const materials: THREE.MeshPhysicalMaterial[] = []
      const emissiveMaterials: Array<{ mat: THREE.MeshPhysicalMaterial; baseIntensity: number }> = []
      const meshes = rawBuckets[id]

      for (const mesh of meshes) {
        const orig = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material
        const { mat, baseEmissive, isEmissive } = buildMorphMaterial(orig, mesh.name, id, uniforms, lightingMode)
        if (spawnUniforms) {
          attachSpawnRevealShader(mat, spawnUniforms)
        }
        mesh.material = mat
        mesh.visible = id === currentMaskRef.current
        materials.push(mat)
        allDisposable.push(mat)
        if (isEmissive) emissiveMaterials.push({ mat, baseIntensity: baseEmissive })
      }

      createdBundles[id] = { meshes, materials, emissiveMaterials, uniforms }
    }

    bundlesRef.current = createdBundles

    return () => {
      for (const m of allDisposable) m.dispose()
      bundlesRef.current = null
      anchorMeshRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [humanoidRoot])

  useEffect(() => {
    const bundles = bundlesRef.current
    if (!bundles) return
    const isStudio = lightingMode === 'studio'
    for (const id of Object.keys(bundles) as HeadMaskId[]) {
      bundles[id].uniforms.uEmissiveBoost.value = config.emissiveBoost
      for (const m of bundles[id].materials) {
        if (m.name.startsWith('Mat_VisorGlass')) m.envMapIntensity = isStudio ? 1.15 : 1.48
        else if (m.name.startsWith('Mat_IronGold')) m.envMapIntensity = isStudio ? 1.15 : 1.55
        else if (m.name.startsWith('Mat_IronCrimson')) m.envMapIntensity = isStudio ? 1.05 : 1.45
        else if (m.name.startsWith('Mat_MatteRubber')) m.envMapIntensity = isStudio ? 0.42 : 0.62
        else if (m.name.startsWith('Mat_CeramicWhite')) m.envMapIntensity = isStudio ? 0.62 : 0.96
        else m.envMapIntensity = isStudio ? 0.56 : 0.92
      }
      for (const e of bundles[id].emissiveMaterials) {
        e.mat.emissiveIntensity = e.baseIntensity * (config.emissiveBoost / 2.6)
      }
    }
  }, [lightingMode, config.emissiveBoost])

  const lastTriggerRef = useRef<{ mask: HeadMaskId; replay: number }>({
    mask: activeMask,
    replay: replaySignal,
  })

  useEffect(() => {
    const bundles = bundlesRef.current
    if (!bundles) return
    const changedMask = lastTriggerRef.current.mask !== activeMask
    const changedReplay = lastTriggerRef.current.replay !== replaySignal
    if (!changedMask && !changedReplay) return

    const prevId: HeadMaskId = changedMask
      ? currentMaskRef.current
      : activeMask === 'default'
        ? 'spider'
        : 'default'

    prevMaskRef.current = prevId
    currentMaskRef.current = activeMask
    lastTriggerRef.current = { mask: activeMask, replay: replaySignal }

    const scanHex = getScanColorFor(activeMask)
    if (bodySkinUniforms) {
      bodySkinUniforms.uPrevSkin.value = HEAD_MASK_TO_INDEX[prevId]
      bodySkinUniforms.uNextSkin.value = HEAD_MASK_TO_INDEX[activeMask]
      bodySkinUniforms.uBodyScanning.value = 1.0
      bodySkinUniforms.uBodyScanY.value = 1.56
      bodySkinUniforms.uBodyScanColor.value.set(scanHex)
      bodySkinUniforms.uBodyBootFlash.value = 0.0
    }

    for (const id of Object.keys(bundles) as HeadMaskId[]) {
      const b = bundles[id]
      if (id === prevId && id !== activeMask) {
        b.uniforms.uClipMode.value = 1.0
        b.uniforms.uScanY.value = 1.08
        b.uniforms.uScanColor.value.set(scanHex)
        for (const m of b.meshes) m.visible = true
      } else if (id === activeMask) {
        b.uniforms.uClipMode.value = 2.0
        b.uniforms.uScanY.value = 1.08
        b.uniforms.uScanColor.value.set(scanHex)
        for (const m of b.meshes) m.visible = true
      } else {
        b.uniforms.uClipMode.value = 0.0
        for (const m of b.meshes) m.visible = false
      }
    }

    scanTimerRef.current = 0
    flashTimerRef.current = -1
  }, [activeMask, replaySignal])

  useFrame((state, delta) => {
    const dt = Math.min(delta, 0.05)
    const bundles = bundlesRef.current
    const anchor = anchorMeshRef.current
    if (!bundles || !anchor) return

    const tNow = state.clock.elapsedTime
    for (const id of Object.keys(bundles) as HeadMaskId[]) {
      bundles[id].uniforms.uTime.value = tNow
    }
    if (bodySkinUniforms) {
      bodySkinUniforms.uBodyTime.value = tNow
    }

    // Keep chest LED core color synced with active skin (Arc Reactor ice-blue for Iron Man)
    const chestLed = chestLedMeshRef.current
    if (chestLed && chestLed.material instanceof THREE.MeshStandardMaterial) {
      const st = CHEST_LED_STYLE[currentMaskRef.current]
      chestLed.material.emissive.set(st.color)
      chestLed.material.emissiveIntensity = config.emissiveBoost * st.mult
    }

    const prevId = prevMaskRef.current
    const nextId = currentMaskRef.current
    const scanHex = getScanColorFor(nextId)

    let isScanning = false
    let isBodyScanning = false
    let bodyScanY = 1.52
    let bodyScanP = 0
    let scanP = 1.0

    if (scanTimerRef.current >= 0) {
      scanTimerRef.current += dt
      const elapsed = scanTimerRef.current

      // Phase 1: Head helmet scan (0.00 -> SCAN_DURATION)
      const rawP = Math.min(1, elapsed / SCAN_DURATION)
      scanP = rawP < 0.5 ? 2 * rawP * rawP : 1 - Math.pow(-2 * rawP + 2, 2) / 2
      isScanning = rawP < 1

      const scanY = THREE.MathUtils.lerp(1.08, -0.08, scanP)
      if (bundles[prevId] && prevId !== nextId) bundles[prevId].uniforms.uScanY.value = scanY
      if (bundles[nextId]) bundles[nextId].uniforms.uScanY.value = scanY

      if (!isScanning) {
        if (bundles[prevId] && prevId !== nextId) {
          bundles[prevId].uniforms.uClipMode.value = 0.0
          for (const m of bundles[prevId].meshes) m.visible = false
        }
        if (bundles[nextId]) {
          bundles[nextId].uniforms.uClipMode.value = 0.0
          for (const m of bundles[nextId].meshes) m.visible = true
        }
      }

      // Phase 2: Continuous body nano-skin sweep (BODY_SCAN_START -> BODY_SCAN_END)
      if (elapsed >= BODY_SCAN_START && elapsed < BODY_SCAN_END) {
        isBodyScanning = true
        const bp = (elapsed - BODY_SCAN_START) / (BODY_SCAN_END - BODY_SCAN_START)
        bodyScanP = bp < 0.5 ? 2 * bp * bp : 1 - Math.pow(-2 * bp + 2, 2) / 2
        bodyScanY = THREE.MathUtils.lerp(1.52, -0.06, bodyScanP)
        if (bodySkinUniforms) {
          bodySkinUniforms.uBodyScanning.value = 1.0
          bodySkinUniforms.uBodyScanY.value = bodyScanY
        }
      } else if (elapsed < BODY_SCAN_START) {
        if (bodySkinUniforms) {
          bodySkinUniforms.uBodyScanning.value = 1.0
          bodySkinUniforms.uBodyScanY.value = 1.56
        }
      } else {
        if (bodySkinUniforms) {
          bodySkinUniforms.uBodyScanning.value = 0.0
          bodySkinUniforms.uBodyScanY.value = -0.2
          bodySkinUniforms.uPrevSkin.value = HEAD_MASK_TO_INDEX[nextId]
          bodySkinUniforms.uNextSkin.value = HEAD_MASK_TO_INDEX[nextId]
        }
        scanTimerRef.current = -1
        flashTimerRef.current = 0
      }
    }

    if (bodyRingGroupRef.current) {
      bodyRingGroupRef.current.visible = isBodyScanning
      if (isBodyScanning) {
        const prof = Math.sin(Math.PI * THREE.MathUtils.clamp(bodyScanP, 0.02, 0.98))
        const rad = THREE.MathUtils.lerp(0.36, 0.28, bodyScanP) * (0.92 + 0.14 * prof)
        bodyRingGroupRef.current.position.set(0, Math.max(0.02, bodyScanY), 0)
        if (bodyRingTorusRef.current) {
          bodyRingTorusRef.current.scale.set(rad, rad * 0.85, 1)
          const bm = bodyRingTorusRef.current.material as THREE.MeshBasicMaterial
          bm.color.set(scanHex)
          bm.opacity = 0.92 * prof
        }
        if (bodyRingDiscRef.current) {
          bodyRingDiscRef.current.scale.set(rad * 0.95, rad * 0.82, 1)
          const dm = bodyRingDiscRef.current.material as THREE.MeshBasicMaterial
          dm.color.set(scanHex)
          dm.opacity = 0.22 * prof
        }
      }
    }

    if (flashTimerRef.current >= 0) {
      flashTimerRef.current += dt
      const fp = flashTimerRef.current / BOOT_FLASH_DURATION
      const nextBundle = bundles[nextId]
      if (fp >= 1) {
        if (nextBundle) {
          nextBundle.uniforms.uBootFlash.value = 0.0
          for (const e of nextBundle.emissiveMaterials) {
            e.mat.emissiveIntensity = e.baseIntensity * (config.emissiveBoost / 2.6)
          }
        }
        if (bodySkinUniforms) bodySkinUniforms.uBodyBootFlash.value = 0.0
        flashTimerRef.current = -1
      } else {
        const pulse = Math.sin(Math.PI * fp)
        if (nextBundle) {
          nextBundle.uniforms.uBootFlash.value = pulse
          for (const e of nextBundle.emissiveMaterials) {
            e.mat.emissiveIntensity = e.baseIntensity * (config.emissiveBoost / 2.6) * (1.0 + pulse * 1.15)
          }
        }
        if (bodySkinUniforms) bodySkinUniforms.uBodyBootFlash.value = pulse
      }
    }

    if (scanGroupRef.current && ringGroupRef.current) {
      scanGroupRef.current.visible = isScanning
      if (isScanning) {
        anchor.updateWorldMatrix(true, false)
        const parent = scanGroupRef.current.parent
        if (parent) {
          parent.updateWorldMatrix(true, false)
          tempMat.copy(parent.matrixWorld).invert().multiply(anchor.matrixWorld)
          tempMat.decompose(tempPos, tempQuat, tempScale)
        } else {
          anchor.matrixWorld.decompose(tempPos, tempQuat, tempScale)
        }
        scanGroupRef.current.position.copy(tempPos)
        scanGroupRef.current.quaternion.copy(tempQuat)
        scanGroupRef.current.scale.copy(tempScale)

        const { minY, maxY, center } = headBoundsRef.current
        const yLocal = THREE.MathUtils.lerp(maxY + 0.02, minY - 0.02, scanP)
        const sinProfile = Math.sin(THREE.MathUtils.clamp(scanP, 0.06, 0.94) * Math.PI)
        const rX = 0.148 * (0.64 + 0.42 * sinProfile)
        const rZ = 0.172 * (0.64 + 0.42 * sinProfile)

        ringGroupRef.current.position.set(center.x, yLocal, center.z)
        if (ringOuterRef.current) {
          ringOuterRef.current.scale.set(rX, rZ, 1)
          const mat = ringOuterRef.current.material as THREE.MeshBasicMaterial
          mat.color.set(scanHex)
          mat.opacity = 0.94 * Math.sin(Math.PI * Math.min(1, scanP * 0.98 + 0.01))
        }
        if (ringDiscRef.current) {
          ringDiscRef.current.scale.set(rX * 0.96, rZ * 0.96, 1)
          const mat = ringDiscRef.current.material as THREE.MeshBasicMaterial
          mat.color.set(scanHex)
          mat.opacity = 0.24 * sinProfile
        }
        if (sparksRef.current) {
          const posAttr = sparksRef.current.geometry.getAttribute('position') as THREE.BufferAttribute
          const metaAttr = sparksRef.current.geometry.getAttribute('aMeta') as THREE.BufferAttribute
          for (let i = 0; i < SPARK_COUNT; i++) {
            const ang = metaAttr.getX(i) + tNow * 3.8 * metaAttr.getY(i)
            const radMul = 1.0 + 0.12 * Math.sin(tNow * 10 + i * 1.3)
            const yJit = metaAttr.getZ(i) + 0.015 * Math.sin(tNow * 12 + i)
            posAttr.setXYZ(i, Math.cos(ang) * rX * radMul, yJit, Math.sin(ang) * rZ * radMul)
          }
          posAttr.needsUpdate = true
          const smat = sparksRef.current.material as THREE.PointsMaterial
          smat.color.set(scanHex)
          smat.opacity = 0.92 * sinProfile
        }
      }
    }
  })

  return (
    <>
      <group ref={scanGroupRef} visible={false}>
        <group ref={ringGroupRef}>
          <mesh ref={ringOuterRef} rotation={[Math.PI / 2, 0, 0]}>
            <torusGeometry args={[1, 0.022, 12, 64]} />
            <meshBasicMaterial
              color="#38e8ff"
              transparent
              opacity={0.92}
              blending={THREE.AdditiveBlending}
              depthWrite={false}
              toneMapped={false}
            />
          </mesh>
          <mesh ref={ringDiscRef} rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[0.72, 1.0, 48]} />
            <meshBasicMaterial
              color="#38e8ff"
              side={THREE.DoubleSide}
              transparent
              opacity={0.22}
              blending={THREE.AdditiveBlending}
              depthWrite={false}
              toneMapped={false}
            />
          </mesh>
          <points ref={sparksRef} geometry={sparkGeo}>
            <pointsMaterial
              map={sparkTex}
              color="#38e8ff"
              size={0.032}
              transparent
              opacity={0.92}
              blending={THREE.AdditiveBlending}
              depthWrite={false}
              toneMapped={false}
              sizeAttenuation
            />
          </points>
        </group>
      </group>
      <group ref={bodyRingGroupRef} visible={false}>
        <mesh ref={bodyRingTorusRef} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[1, 0.026, 12, 72]} />
          <meshBasicMaterial
            color="#38e8ff"
            transparent
            opacity={0.9}
            blending={THREE.AdditiveBlending}
            depthWrite={false}
            toneMapped={false}
          />
        </mesh>
        <mesh ref={bodyRingDiscRef} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.62, 1.0, 56]} />
          <meshBasicMaterial
            color="#38e8ff"
            side={THREE.DoubleSide}
            transparent
            opacity={0.2}
            blending={THREE.AdditiveBlending}
            depthWrite={false}
            toneMapped={false}
          />
        </mesh>
      </group>
    </>
  )
}
