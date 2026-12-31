import * as THREE from 'three'
import type { HeadMaskId } from '../types'
import {
  getGwenChestEmblemTexture,
  getIronChestReactorTexture,
  getMilesChestEmblemTexture,
  getSpiderChestEmblemTexture,
} from './headMasks'

export interface BodySkinUniforms {
  uPrevSkin: { value: number }
  uNextSkin: { value: number }
  uBodyScanY: { value: number }
  uBodyScanning: { value: number }
  uBodyScanColor: { value: THREE.Color }
  uBodyTime: { value: number }
  uBodyBootFlash: { value: number }
}

export const HEAD_MASK_TO_INDEX: Record<HeadMaskId, number> = {
  default: 0,
  spider: 1,
  miles: 2,
  gwen: 3,
  iron: 4,
}

export function createBodySkinUniforms(initialMask: HeadMaskId = 'default'): BodySkinUniforms {
  const idx = HEAD_MASK_TO_INDEX[initialMask]
  return {
    uPrevSkin: { value: idx },
    uNextSkin: { value: idx },
    uBodyScanY: { value: -0.2 },
    uBodyScanning: { value: 0 },
    uBodyScanColor: { value: new THREE.Color('#38e8ff') },
    uBodyTime: { value: 0 },
    uBodyBootFlash: { value: 0 },
  }
}

/**
 * Semantic body zone mapping for 奇仔's white ceramic armor parts:
 *   0: Torso_ChestPlate (emblem chest shield)
 *   1: Torso_ChestShell, Torso_BackPlate
 *   2: Shoulder_Dome_*
 *   3: UpperArm_A_* (outer upper arm)
 *   4: Forearm_*, Hand_*, Finger_*
 *   5: Pelvis_*
 *   6: Thigh_*
 *   7: Calf_Upper_*
 *   8: UpperArm_B_* (inner upper arm)
 *   9: Calf_Lower_*, Boot_*
 */
export function getHumanoidBodyZone(meshName: string): number {
  if (meshName === 'Torso_ChestPlate') return 0
  if (meshName.startsWith('Torso_')) return 1
  if (meshName.startsWith('Shoulder_Dome_')) return 2
  if (meshName.startsWith('UpperArm_A_')) return 3
  if (meshName.startsWith('UpperArm_B_')) return 8
  if (
    meshName.startsWith('Forearm_') ||
    meshName.startsWith('Hand_') ||
    meshName.startsWith('Finger_')
  ) {
    return 4
  }
  if (meshName.startsWith('Pelvis_')) return 5
  if (meshName.startsWith('Thigh_')) return 6
  if (meshName.startsWith('Calf_Upper_')) return 7
  if (meshName.startsWith('Calf_Lower_') || meshName.startsWith('Boot_')) return 9
  return 1
}

/**
 * Chains a Spider-Verse / Iron Man full-body nano-skin shader onto white armor materials
 * while keeping internal titanium skeleton, dark joints, and hydraulic pistons untouched.
 * Patterns use object-space coordinates so they stay 100% locked to moving bones.
 */
export function attachBodySkinShader(
  mat: THREE.Material,
  zoneId: number,
  uniforms: BodySkinUniforms
): void {
  if (!(mat instanceof THREE.MeshStandardMaterial)) return
  if (mat.userData.__bodySkinAttached) return
  mat.userData.__bodySkinAttached = true

  const prevCompile = mat.onBeforeCompile.bind(mat)
  const prevCacheKey = mat.customProgramCacheKey?.bind(mat)

  const texSpiderChest = getSpiderChestEmblemTexture()
  const texMilesChest = getMilesChestEmblemTexture()
  const texGwenChest = getGwenChestEmblemTexture()
  const texIronChest = getIronChestReactorTexture()

  mat.customProgramCacheKey = () => {
    const base = prevCacheKey ? prevCacheKey() : ''
    return `${base}-skin-v1-z${zoneId}`
  }

  mat.onBeforeCompile = (shader, renderer) => {
    prevCompile(shader, renderer)

    shader.uniforms.uPrevSkin = uniforms.uPrevSkin
    shader.uniforms.uNextSkin = uniforms.uNextSkin
    shader.uniforms.uBodyScanY = uniforms.uBodyScanY
    shader.uniforms.uBodyScanning = uniforms.uBodyScanning
    shader.uniforms.uBodyScanColor = uniforms.uBodyScanColor
    shader.uniforms.uBodyTime = uniforms.uBodyTime
    shader.uniforms.uBodyBootFlash = uniforms.uBodyBootFlash
    shader.uniforms.uSkinZone = { value: zoneId }
    shader.uniforms.uTexSpiderChest = { value: texSpiderChest }
    shader.uniforms.uTexMilesChest = { value: texMilesChest }
    shader.uniforms.uTexGwenChest = { value: texGwenChest }
    shader.uniforms.uTexIronChest = { value: texIronChest }

    shader.vertexShader = shader.vertexShader
      .replace(
        '#include <common>',
        `#include <common>
varying vec3 vSkinObjPos;
varying vec3 vSkinWorldPos;
varying vec3 vSkinViewNorm;`
      )
      .replace(
        '#include <defaultnormal_vertex>',
        `#include <defaultnormal_vertex>
vSkinViewNorm = normalize(transformedNormal);`
      )
      .replace(
        '#include <project_vertex>',
        `vSkinObjPos = position;
vec4 skinWp = modelMatrix * vec4(transformed, 1.0);
vSkinWorldPos = skinWp.xyz;
#include <project_vertex>`
      )

    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
varying vec3 vSkinObjPos;
varying vec3 vSkinWorldPos;
varying vec3 vSkinViewNorm;
uniform float uPrevSkin;
uniform float uNextSkin;
uniform float uBodyScanY;
uniform float uBodyScanning;
uniform vec3 uBodyScanColor;
uniform float uBodyTime;
uniform float uBodyBootFlash;
uniform float uSkinZone;
uniform sampler2D uTexSpiderChest;
uniform sampler2D uTexMilesChest;
uniform sampler2D uTexGwenChest;
uniform sampler2D uTexIronChest;

float skinHexDist(vec2 p) {
  vec2 q = vec2(p.x * 1.1547005, p.y + p.x * 0.5773503);
  vec2 pi = floor(q);
  vec2 pf = fract(q);
  float v = mod(pi.x + pi.y, 3.0);
  float ca = step(1.0, v);
  float cb = step(2.0, v);
  vec2 ma = step(pf.xy, pf.yx);
  return dot(ma, 1.0 - pf.yx + ca * (pf.x + pf.y - 1.0) + cb * (pf.yx - 2.0 * pf.xy));
}

float skinWebLine(vec3 objPos, float freqX, float freqY) {
  float a = abs(sin((objPos.x + objPos.z * 0.6) * freqX));
  float b = abs(sin(objPos.y * freqY));
  float h = 1.0 - smoothstep(0.05, 0.14, skinHexDist(vec2((objPos.x + objPos.z) * 28.0, objPos.y * 28.0)));
  return max(step(0.955, a), step(0.955, b)) * 0.85 + h * 0.16;
}

vec3 evalBodySkin(float skinId, vec3 origCol, vec3 objPos, float zone, out float outRough, out float outMetal, out vec3 outEmit) {
  outRough = 0.42;
  outMetal = 0.04;
  outEmit = vec3(0.0);
  if (skinId < 0.5) {
    return origCol;
  }

  vec2 chestUv = clamp(vec2((objPos.x / 0.104) * 0.5 + 0.5, (objPos.y - 1.205) / 0.198), vec2(0.01), vec2(0.99));

  // 1: Spider-Verse Peter B. Parker (crimson web suit + deep cobalt blue lower/inner)
  if (skinId < 1.5) {
    outRough = 0.60;
    outMetal = 0.02;
    if (zone < 0.5) {
      return texture2D(uTexSpiderChest, chestUv).rgb;
    }
    bool isRed = (zone < 4.5 || zone > 8.5);
    if (isRed) {
      vec3 redBase = vec3(0.76, 0.065, 0.125);
      float web = clamp(skinWebLine(objPos, 54.0, 52.0), 0.0, 1.0);
      return mix(redBase, vec3(0.04, 0.035, 0.06), web * 0.82);
    }
    vec3 blueBase = vec3(0.055, 0.12, 0.36);
    float hex = 1.0 - smoothstep(0.05, 0.15, skinHexDist(vec2((objPos.x + objPos.z) * 34.0, objPos.y * 34.0)));
    return mix(blueBase, vec3(0.02, 0.045, 0.16), hex * 0.35);
  }

  // 2: Spider-Verse Miles Morales (ink-black + graffiti crimson web accents)
  if (skinId < 2.5) {
    outRough = 0.58;
    outMetal = 0.03;
    if (zone < 0.5) {
      return texture2D(uTexMilesChest, chestUv).rgb;
    }
    vec3 blackBase = vec3(0.045, 0.050, 0.078);
    float hex = 1.0 - smoothstep(0.05, 0.15, skinHexDist(vec2((objPos.x + objPos.z) * 32.0, objPos.y * 32.0)));
    vec3 col = mix(blackBase, vec3(0.11, 0.12, 0.18), hex * 0.25);
    if (zone > 1.5 && zone < 2.5 || zone > 3.5 && zone < 4.5 || zone > 8.5) {
      float web = clamp(skinWebLine(objPos, 48.0, 48.0), 0.0, 1.0);
      col = mix(col, vec3(0.95, 0.09, 0.20), web * 0.82);
    }
    return col;
  }

  // 3: Spider-Gwen (pearl-white upper + black lower + magenta/cyan accents + electric teal boots!)
  if (skinId < 3.5) {
    outRough = 0.54;
    outMetal = 0.03;
    if (zone < 0.5) {
      return texture2D(uTexGwenChest, chestUv).rgb;
    }
    if (zone < 3.5) {
      vec3 w = vec3(0.90, 0.92, 0.96);
      float trim = smoothstep(0.86, 0.96, abs(sin(objPos.y * 26.0 + objPos.x * 14.0)));
      return mix(w, vec3(0.96, 0.14, 0.56), trim * 0.18);
    }
    if (zone > 3.5 && zone < 4.5) {
      vec3 b = vec3(0.06, 0.065, 0.10);
      float web = clamp(skinWebLine(objPos, 46.0, 46.0), 0.0, 1.0);
      return mix(b, vec3(0.96, 0.14, 0.56), web * 0.72);
    }
    if (zone > 8.5) {
      // Iconic bright electric-teal/cyan Gwen ballet boots!
      return mix(vec3(0.06, 0.78, 0.92), vec3(0.96, 0.14, 0.56), step(0.115, objPos.y) * 0.45);
    }
    return vec3(0.052, 0.056, 0.088);
  }

  // 4: Iron Man Mk85 (candy-apple metallic crimson + warm champagne titanium-gold + glowing Arc Reactor!)
  outRough = 0.20;
  outMetal = 0.85;
  if (zone < 0.5) {
    vec3 ironCol = texture2D(uTexIronChest, chestUv).rgb;
    float reactorMask = smoothstep(0.62, 0.92, ironCol.b) * smoothstep(0.50, 0.85, ironCol.g) * (1.0 - smoothstep(0.35, 0.72, ironCol.r - ironCol.b));
    outEmit = vec3(0.55, 0.92, 1.0) * reactorMask * 3.8;
    return ironCol;
  }
  bool isGold = (zone > 1.5 && zone < 3.5) || (zone > 5.5 && zone < 6.5) || (zone > 7.5 && zone < 8.5);
  float seam = step(0.975, abs(sin(objPos.y * 28.0))) * 0.55;
  if (isGold) {
    outRough = 0.23;
    outMetal = 0.88;
    return mix(vec3(0.84, 0.56, 0.16), vec3(0.18, 0.14, 0.10), seam);
  }
  return mix(vec3(0.46, 0.024, 0.036), vec3(0.10, 0.04, 0.05), seam);
}`
      )
      .replace(
        '#include <color_fragment>',
        `#include <color_fragment>
float skinUseNext = (uBodyScanning > 0.5) ? step(uBodyScanY, vSkinWorldPos.y) : 1.0;
float skinActiveId = mix(uPrevSkin, uNextSkin, skinUseNext);
float skinRough = 0.42;
float skinMetal = 0.04;
vec3 skinEmit = vec3(0.0);
diffuseColor.rgb = evalBodySkin(skinActiveId, diffuseColor.rgb, vSkinObjPos, uSkinZone, skinRough, skinMetal, skinEmit);`
      )
      .replace(
        '#include <roughnessmap_fragment>',
        `#include <roughnessmap_fragment>
if (skinActiveId > 0.5) {
  roughnessFactor = skinRough;
}`
      )
      .replace(
        '#include <metalnessmap_fragment>',
        `#include <metalnessmap_fragment>
if (skinActiveId > 0.5) {
  metalnessFactor = skinMetal;
}`
      )
      .replace(
        '#include <emissivemap_fragment>',
        `#include <emissivemap_fragment>
totalEmissiveRadiance += skinEmit;
if (uBodyScanning > 0.5) {
  float bDist = abs(vSkinWorldPos.y - uBodyScanY);
  float bCore = exp(-bDist * bDist * 3200.0);
  float bBand = smoothstep(0.11, 0.0, bDist);
  float bHex = 1.0 - smoothstep(0.05, 0.18, skinHexDist(vec2((vSkinWorldPos.x + vSkinWorldPos.z) * 20.0, vSkinWorldPos.y * 22.0 - uBodyTime * 2.0)));
  totalEmissiveRadiance += uBodyScanColor * (bCore * 4.8 + bBand * bHex * 2.0);
}
if (uBodyBootFlash > 0.001) {
  totalEmissiveRadiance += uBodyScanColor * (uBodyBootFlash * 0.42);
}`
      )
      .replace(
        '#include <opaque_fragment>',
        `if (skinActiveId > 0.5 && skinActiveId < 3.5) {
  vec3 skN = normalize(vSkinViewNorm);
  float skNdl = dot(skN, normalize(vec3(0.42, 0.65, 0.62)));
  // Spider-Verse Ben-Day halftone dots in bright highlight zones
  float skHi = smoothstep(0.46, 0.78, skNdl);
  vec2 skRot = vec2(
    gl_FragCoord.x * 0.7071 - gl_FragCoord.y * 0.7071,
    gl_FragCoord.x * 0.7071 + gl_FragCoord.y * 0.7071
  ) * 0.42;
  float skDot = smoothstep(0.28 * skHi + 0.04, 0.12 * skHi, length(fract(skRot) - 0.5));
  vec3 skDotCol = (skinActiveId < 1.5) ? vec3(1.0, 0.80, 0.65) : (skinActiveId < 2.5 ? vec3(1.0, 0.16, 0.28) : vec3(0.24, 0.92, 1.0));
  outgoingLight += skDotCol * (skDot * skHi * 0.18);
  // Hand-inked 45° diagonal shadow hatching
  float skSh = smoothstep(0.26, -0.18, skNdl);
  float skHatch = smoothstep(0.62, 0.88, sin((gl_FragCoord.x + gl_FragCoord.y) * 0.78));
  outgoingLight *= (1.0 - skSh * skHatch * 0.26);
  // Crisp comic ink contour rim + chromatic Spider-Verse accent
  float skRim = 1.0 - abs(skN.z);
  float skInk = smoothstep(0.70, 0.90, skRim);
  outgoingLight = mix(outgoingLight, outgoingLight * 0.26, skInk * 0.65);
  vec3 skAcc = (skinActiveId < 1.5) ? vec3(1.0, 0.22, 0.36) : (skinActiveId < 2.5 ? vec3(1.0, 0.14, 0.26) : vec3(1.0, 0.24, 0.65));
  outgoingLight += skAcc * (smoothstep(0.62, 0.74, skRim) * (1.0 - smoothstep(0.74, 0.86, skRim)) * 0.14);
}
#include <opaque_fragment>`
      )
  }

  mat.needsUpdate = true
}
