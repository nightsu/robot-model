import * as THREE from 'three'
import type { LightingMode, MaterialConfig } from '../types'

const TEX_RES = 512

let beadblastCache: THREE.CanvasTexture | null = null
let brushedCache: THREE.CanvasTexture | null = null
let ceramicGrainCache: THREE.CanvasTexture | null = null

function makeTileableCanvas(): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const c = document.createElement('canvas')
  c.width = TEX_RES
  c.height = TEX_RES
  return [c, c.getContext('2d')!]
}

function finalizeLinearTex(canvas: HTMLCanvasElement): THREE.CanvasTexture {
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.NoColorSpace
  tex.wrapS = THREE.RepeatWrapping
  tex.wrapT = THREE.RepeatWrapping
  tex.generateMipmaps = true
  tex.minFilter = THREE.LinearMipmapLinearFilter
  tex.magFilter = THREE.LinearFilter
  tex.anisotropy = 4
  tex.needsUpdate = true
  return tex
}

/** Seeded deterministic PRNG so micro-surfaces are identical every reload */
function mulberry32(seed: number) {
  let a = seed >>> 0
  return () => {
    a |= 0
    a = (a + 0x6d2b79f5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Fine CNC beadblasted anodized aluminum micro-grain + subtle horizontal lathe rings */
export function getBeadblastTexture(): THREE.CanvasTexture {
  if (beadblastCache) return beadblastCache
  const [c, ctx] = makeTileableCanvas()
  const img = ctx.createImageData(TEX_RES, TEX_RES)
  const rng = mulberry32(1337)
  const rowBias = new Float32Array(TEX_RES)
  for (let y = 0; y < TEX_RES; y++) {
    rowBias[y] = (rng() - 0.5) * 34 + Math.sin(y * 0.65) * 10
  }
  for (let y = 0; y < TEX_RES; y++) {
    for (let x = 0; x < TEX_RES; x++) {
      const fine = (rng() - 0.5) * 92
      const v = Math.max(0, Math.min(255, Math.round(128 + fine + rowBias[y])))
      const idx = (y * TEX_RES + x) * 4
      img.data[idx] = v
      img.data[idx + 1] = v
      img.data[idx + 2] = v
      img.data[idx + 3] = 255
    }
  }
  ctx.putImageData(img, 0, 0)
  beadblastCache = finalizeLinearTex(c)
  return beadblastCache
}

/** Anisotropic satin brushed-titanium micro-streaks */
export function getBrushedMetalTexture(): THREE.CanvasTexture {
  if (brushedCache) return brushedCache
  const [c, ctx] = makeTileableCanvas()
  ctx.fillStyle = '#808080'
  ctx.fillRect(0, 0, TEX_RES, TEX_RES)
  const rng = mulberry32(4242)
  for (let i = 0; i < 2400; i++) {
    const y = rng() * TEX_RES
    const lum = Math.round(70 + rng() * 116)
    ctx.strokeStyle = `rgba(${lum}, ${lum}, ${lum}, ${0.18 + rng() * 0.25})`
    ctx.lineWidth = 0.6 + rng() * 1.4
    ctx.beginPath()
    ctx.moveTo(0, y)
    ctx.lineTo(TEX_RES, y)
    ctx.stroke()
  }
  // Subtle micro-speckle for metallic satin realism
  for (let i = 0; i < 1800; i++) {
    const lum = rng() > 0.5 ? 210 : 50
    ctx.fillStyle = `rgba(${lum}, ${lum}, ${lum}, 0.09)`
    ctx.fillRect(rng() * TEX_RES, rng() * TEX_RES, 1.5, 1.5)
  }
  brushedCache = finalizeLinearTex(c)
  return brushedCache
}

/** Ultra-delicate aerospace matte-satin pearl-ceramic micro-grain breakup */
export function getCeramicGrainTexture(): THREE.CanvasTexture {
  if (ceramicGrainCache) return ceramicGrainCache
  const [c, ctx] = makeTileableCanvas()
  const img = ctx.createImageData(TEX_RES, TEX_RES)
  const rng = mulberry32(9001)
  for (let i = 0; i < TEX_RES * TEX_RES; i++) {
    const n = (rng() - 0.5) * 44
    const v = Math.max(0, Math.min(255, Math.round(128 + n)))
    const idx = i * 4
    img.data[idx] = v
    img.data[idx + 1] = v
    img.data[idx + 2] = v
    img.data[idx + 3] = 255
  }
  ctx.putImageData(img, 0, 0)
  ceramicGrainCache = finalizeLinearTex(c)
  return ceramicGrainCache
}

type IndTier = 'rubber' | 'gunmetal' | 'titanium' | 'ceramic'

function attachTriplanarMicroSurface(
  mat: THREE.MeshPhysicalMaterial,
  tier: IndTier,
  scale: number,
  roughVar: number,
  albedoVar: number,
  bumpStrength: number
) {
  const tex =
    tier === 'gunmetal'
      ? getBeadblastTexture()
      : tier === 'titanium'
        ? getBrushedMetalTexture()
        : getCeramicGrainTexture()

  mat.customProgramCacheKey = () => `cad-triplanar-v1-${tier}`
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uMicroMap = { value: tex }
    shader.uniforms.uMicroScale = { value: scale }
    shader.uniforms.uRoughVar = { value: roughVar }
    shader.uniforms.uAlbedoVar = { value: albedoVar }
    shader.uniforms.uBumpStrength = { value: bumpStrength }

    shader.vertexShader = shader.vertexShader
      .replace(
        '#include <common>',
        `#include <common>
varying vec3 vIndPos;
varying vec3 vIndNorm;`
      )
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
vIndPos = position;
vIndNorm = normalize(objectNormal);`
      )

    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
varying vec3 vIndPos;
varying vec3 vIndNorm;
uniform sampler2D uMicroMap;
uniform float uMicroScale;
uniform float uRoughVar;
uniform float uAlbedoVar;
uniform float uBumpStrength;

float sampleTriplanarMicro(vec3 p, vec3 n) {
  vec3 w = pow(abs(n), vec3(4.0));
  w /= max(w.x + w.y + w.z, 0.0001);
  float mx = texture2D(uMicroMap, p.zy * uMicroScale).r;
  float my = texture2D(uMicroMap, p.xz * uMicroScale).r;
  float mz = texture2D(uMicroMap, p.xy * uMicroScale).r;
  return (mx * w.x + my * w.y + mz * w.z) - 0.5;
}`
      )
      .replace(
        '#include <color_fragment>',
        `#include <color_fragment>
float indMicro = sampleTriplanarMicro(vIndPos, normalize(vIndNorm));
diffuseColor.rgb *= (1.0 + indMicro * uAlbedoVar);`
      )
      .replace(
        '#include <roughnessmap_fragment>',
        `#include <roughnessmap_fragment>
roughnessFactor = clamp(roughnessFactor + indMicro * uRoughVar, 0.06, 0.98);`
      )
      .replace(
        '#include <normal_fragment_maps>',
        `#include <normal_fragment_maps>
if (uBumpStrength > 0.0001) {
  vec3 indPx = dFdx(vViewPosition);
  vec3 indPy = dFdy(vViewPosition);
  float indHx = dFdx(indMicro);
  float indHy = dFdy(indMicro);
  vec3 indR1 = cross(indPy, normal);
  vec3 indR2 = cross(normal, indPx);
  float indDet = dot(indPx, indR1);
  if (abs(indDet) > 1e-8) {
    vec3 indGrad = sign(indDet) * (indHx * indR1 + indHy * indR2);
    normal = normalize(abs(indDet) * normal - indGrad * uBumpStrength);
  }
}`
      )
  }
}

export function buildIndustrialCadMaterial(
  orig: THREE.MeshStandardMaterial,
  config: MaterialConfig,
  lightingMode: LightingMode
): THREE.MeshPhysicalMaterial {
  const isStudio = lightingMode === 'studio'
  const mName = orig.name || ''

  const mat =
    orig instanceof THREE.MeshPhysicalMaterial
      ? orig.clone()
      : new THREE.MeshPhysicalMaterial({
          name: orig.name,
          color: orig.color.clone(),
          roughness: orig.roughness,
          metalness: orig.metalness,
          emissive: orig.emissive.clone(),
          emissiveIntensity: orig.emissiveIntensity,
        })

  if (mName === 'Mat_VisorGlass') {
    mat.roughness = 0.04
    mat.metalness = 0.14
    mat.clearcoat = 1.0
    mat.clearcoatRoughness = 0.03
    mat.envMapIntensity = isStudio ? 1.2 : 1.48
    return mat
  }

  if (mName === 'Mat_CyanLED' || mName === 'Mat_DogEyeLED') {
    mat.emissive.set('#2ee6ff')
    mat.emissiveIntensity = mName === 'Mat_DogEyeLED' ? 0 : config.emissiveBoost
    mat.toneMapped = false
    mat.roughness = 0.1
    mat.metalness = 0.0
    return mat
  }

  if (mName === 'Mat_EyeTransferStrip') {
    mat.color.set('#050a14')
    mat.roughness = 0.12
    mat.metalness = 0.14
    mat.clearcoat = 0.9
    mat.clearcoatRoughness = 0.06
    mat.emissive.set('#2ee6ff')
    mat.emissiveIntensity = 0
    mat.toneMapped = false
    return mat
  }

  if (mName === 'Mat_BrushedTitanium') {
    // Macro upgrade Tier 2: Bright satin brushed titanium-silver primary joint frame
    mat.color.set('#bcc6d4')
    mat.roughness = 0.25
    mat.metalness = 0.88
    mat.clearcoat = 0.0
    mat.envMapIntensity = isStudio ? 1.35 : 1.48
    attachTriplanarMicroSurface(mat, 'titanium', 20.0, 0.14, 0.09, 0.00032)
    return mat
  }

  if (mName === 'Mat_BrightGunmetal') {
    // Macro upgrade Tier 3: Medium-bright anodized gunmetal structural drums & seam grooves
    mat.color.set('#6e7a8a')
    mat.roughness = 0.30
    mat.metalness = 0.84
    mat.clearcoat = 0.0
    mat.envMapIntensity = isStudio ? 1.30 : 1.42
    attachTriplanarMicroSurface(mat, 'gunmetal', 26.0, 0.14, 0.09, 0.00030)
    return mat
  }

  if (mName === 'Mat_ChromePiston') {
    // Polished stainless chrome hydraulic piston rods
    mat.color.set('#dde6f2')
    mat.roughness = 0.14
    mat.metalness = 0.95
    mat.clearcoat = 0.15
    mat.clearcoatRoughness = 0.08
    mat.envMapIntensity = isStudio ? 1.45 : 1.55
    return mat
  }

  if (mName === 'Mat_RecessDarkCore') {
    // Deep recessed crevice core ONLY (<15% area)
    mat.color.set('#2a313c')
    mat.roughness = 0.44
    mat.metalness = 0.68
    mat.clearcoat = 0.0
    mat.envMapIntensity = isStudio ? 0.85 : 1.0
    attachTriplanarMicroSurface(mat, 'gunmetal', 28.0, 0.12, 0.08, 0.00025)
    return mat
  }

  if (mName === 'Mat_MatteRubber') {
    // Tier 1: Deep matte carbon-black dust-seal rubber (zero shiny plastic highlight!)
    mat.color.set('#0c0f15')
    mat.roughness = 0.90
    mat.metalness = 0.02
    mat.clearcoat = 0.0
    mat.envMapIntensity = isStudio ? 0.36 : 0.52
    attachTriplanarMicroSurface(mat, 'rubber', 28.0, 0.14, 0.12, 0.00055)
    return mat
  }

  if (mName === 'Mat_AnodizedGunmetal') {
    // Tier 2: CNC beadblasted anodized dark aluminum (real metal reflections, no plastic sheen!)
    mat.color.set('#202630')
    mat.roughness = 0.34
    mat.metalness = 0.88
    mat.clearcoat = 0.0
    mat.envMapIntensity = isStudio ? 1.25 : 1.38
    attachTriplanarMicroSurface(mat, 'gunmetal', 26.0, 0.17, 0.12, 0.00038)
    return mat
  }

  if (mName === 'Mat_TitaniumCap') {
    // Tier 3: Satin brushed CNC titanium端盖/筋条/紧固件
    mat.color.set('#848e9c')
    mat.roughness = 0.26
    mat.metalness = 0.90
    mat.clearcoat = 0.0
    mat.envMapIntensity = isStudio ? 1.32 : 1.45
    attachTriplanarMicroSurface(mat, 'titanium', 20.0, 0.16, 0.11, 0.00036)
    return mat
  }

  // Tier 4: Aerospace satin pearl-ceramic white shell (Mat_CeramicWhite / Mat_ShellAccent)
  mat.roughness = THREE.MathUtils.lerp(0.42, 0.22, config.surfaceSheen)
  mat.metalness = 0.04
  mat.clearcoat = THREE.MathUtils.lerp(0.10, 0.34, config.surfaceSheen)
  mat.clearcoatRoughness = 0.25
  mat.envMapIntensity = isStudio ? 0.72 : 0.96
  attachTriplanarMicroSurface(mat, 'ceramic', 26.0, 0.10, 0.045, 0.00022)
  return mat
}
