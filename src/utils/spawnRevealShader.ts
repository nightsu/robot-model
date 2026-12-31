import * as THREE from 'three'

export interface SpawnRevealUniforms {
  uSpawnActive: { value: number }
  uSpawnY: { value: number }
  uSpawnColor: { value: THREE.Color }
  uSpawnTime: { value: number }
  uSpawnFlash: { value: number }
}

export function createSpawnRevealUniforms(colorHex = '#34e8ff'): SpawnRevealUniforms {
  return {
    uSpawnActive: { value: 1 },
    uSpawnY: { value: -0.15 },
    uSpawnColor: { value: new THREE.Color(colorHex) },
    uSpawnTime: { value: 0 },
    uSpawnFlash: { value: 0 },
  }
}

/**
 * Chains a bottom-to-top holographic materialization reveal onto any MeshStandardMaterial
 * (including MeshPhysicalMaterial), preserving existing onBeforeCompile shaders such as
 * industrial triplanar micro-surfaces and HeadMaskSystem morph shaders.
 */
export function attachSpawnRevealShader(
  mat: THREE.Material,
  uniforms: SpawnRevealUniforms
): void {
  if (!(mat instanceof THREE.MeshStandardMaterial)) return
  if (mat.userData.__spawnRevealAttached) return
  mat.userData.__spawnRevealAttached = true

  const prevCompile = mat.onBeforeCompile.bind(mat)
  const prevCacheKey = mat.customProgramCacheKey?.bind(mat)

  mat.customProgramCacheKey = () => {
    const base = prevCacheKey ? prevCacheKey() : ''
    return `${base}-spawn-v1`
  }

  mat.onBeforeCompile = (shader, renderer) => {
    prevCompile(shader, renderer)

    shader.uniforms.uSpawnActive = uniforms.uSpawnActive
    shader.uniforms.uSpawnY = uniforms.uSpawnY
    shader.uniforms.uSpawnColor = uniforms.uSpawnColor
    shader.uniforms.uSpawnTime = uniforms.uSpawnTime
    shader.uniforms.uSpawnFlash = uniforms.uSpawnFlash

    shader.vertexShader = shader.vertexShader
      .replace(
        '#include <common>',
        `#include <common>
varying vec3 vSpawnWorldPos;`
      )
      .replace(
        '#include <project_vertex>',
        `vec4 spawnWp = modelMatrix * vec4(transformed, 1.0);
vSpawnWorldPos = spawnWp.xyz;
#include <project_vertex>`
      )

    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
varying vec3 vSpawnWorldPos;
uniform float uSpawnActive;
uniform float uSpawnY;
uniform vec3 uSpawnColor;
uniform float uSpawnTime;
uniform float uSpawnFlash;

float spawnHexDist(vec2 p) {
  vec2 q = vec2(p.x * 1.1547005, p.y + p.x * 0.5773503);
  vec2 pi = floor(q);
  vec2 pf = fract(q);
  float v = mod(pi.x + pi.y, 3.0);
  float ca = step(1.0, v);
  float cb = step(2.0, v);
  vec2 ma = step(pf.xy, pf.yx);
  return dot(ma, 1.0 - pf.yx + ca * (pf.x + pf.y - 1.0) + cb * (pf.yx - 2.0 * pf.xy));
}`
      )
      .replace(
        '#include <clipping_planes_fragment>',
        `#include <clipping_planes_fragment>
float spawnDy = 0.0;
float spawnLeadingEdge = 0.0;
if (uSpawnActive > 0.5) {
  spawnDy = vSpawnWorldPos.y - uSpawnY;
  if (spawnDy > 0.085) discard;
  if (spawnDy > 0.0) {
    float sHx = spawnHexDist(vec2(vSpawnWorldPos.x * 18.0, vSpawnWorldPos.y * 24.0 - uSpawnTime * 2.0));
    float sHz = spawnHexDist(vec2(vSpawnWorldPos.z * 18.0, vSpawnWorldPos.y * 24.0 - uSpawnTime * 2.0));
    float sEdge = min(sHx, sHz);
    float sScanStrip = fract(vSpawnWorldPos.y * 52.0 - uSpawnTime * 2.4);
    if (sEdge > 0.17 && sScanStrip < 0.72) discard;
    spawnLeadingEdge = 1.0 - smoothstep(0.0, 0.085, spawnDy);
  }
}`
      )
      .replace(
        '#include <emissivemap_fragment>',
        `#include <emissivemap_fragment>
if (uSpawnActive > 0.5) {
  float sCore = exp(-spawnDy * spawnDy * 2400.0);
  float sTrailBand = smoothstep(-0.26, 0.01, spawnDy) * (1.0 - step(0.001, spawnDy));
  float sTrailHx = spawnHexDist(vec2(vSpawnWorldPos.x * 18.0, vSpawnWorldPos.y * 24.0 - uSpawnTime * 2.0));
  float sTrailHz = spawnHexDist(vec2(vSpawnWorldPos.z * 18.0, vSpawnWorldPos.y * 24.0 - uSpawnTime * 2.0));
  float sHexLine = 1.0 - smoothstep(0.05, 0.17, min(sTrailHx, sTrailHz));
  float sShim = 0.72 + 0.28 * sin(uSpawnTime * 16.0 + (vSpawnWorldPos.x + vSpawnWorldPos.z) * 14.0);
  totalEmissiveRadiance += uSpawnColor * (sCore * 4.6 + sTrailBand * sHexLine * 1.9 * sShim + spawnLeadingEdge * 2.6);
}
if (uSpawnFlash > 0.001) {
  float sPulse = 0.60 + 0.40 * sin(vSpawnWorldPos.y * 7.5 - uSpawnTime * 14.0);
  totalEmissiveRadiance += uSpawnColor * (uSpawnFlash * 0.65 * sPulse);
}`
      )
  }

  mat.needsUpdate = true
}
