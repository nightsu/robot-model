import * as THREE from 'three'

let cachedRoughnessTexture: THREE.CanvasTexture | null = null
let cachedNormalTexture: THREE.CanvasTexture | null = null

function hash2D(x: number, y: number): number {
  const n = Math.sin(x * 127.1 + y * 311.7) * 43758.5453123
  return n - Math.floor(n)
}

function smoothNoise(x: number, y: number): number {
  const ix = Math.floor(x)
  const iy = Math.floor(y)
  const fx = x - ix
  const fy = y - iy
  const ux = fx * fx * (3 - 2 * fx)
  const uy = fy * fy * (3 - 2 * fy)

  const a = hash2D(ix, iy)
  const b = hash2D(ix + 1, iy)
  const c = hash2D(ix, iy + 1)
  const d = hash2D(ix + 1, iy + 1)

  return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy
}

function fbm(x: number, y: number, octaves = 4): number {
  let value = 0
  let amplitude = 0.5
  let frequency = 1
  for (let i = 0; i < octaves; i++) {
    value += amplitude * smoothNoise(x * frequency, y * frequency)
    frequency *= 2.02
    amplitude *= 0.5
  }
  return value
}

/**
 * Generates a concrete + wet puddle roughness map.
 * Dark values represent glossy mirror-like puddles (~0.06),
 * lighter values represent damp rough concrete (~0.52).
 */
export function createWetFloorRoughnessTexture(): THREE.CanvasTexture {
  if (cachedRoughnessTexture) return cachedRoughnessTexture

  const size = 512
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')!
  const imgData = ctx.createImageData(size, size)
  const data = imgData.data

  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const u = (x / size) * 5.0
      const v = (y / size) * 5.0

      const largePuddle = fbm(u * 0.9 + 1.3, v * 0.9 + 4.7, 4)
      const grain = fbm(u * 6.5, v * 6.5, 3)

      // Smooth threshold for organic puddle edges
      const puddleMask = THREE.MathUtils.smoothstep(largePuddle, 0.36, 0.62)
      // 0.06 in puddle -> 0.54 on damp concrete
      const roughness = THREE.MathUtils.lerp(0.06, 0.44 + grain * 0.16, puddleMask)
      const byte = Math.round(THREE.MathUtils.clamp(roughness, 0.04, 0.92) * 255)

      const idx = (y * size + x) * 4
      data[idx] = byte
      data[idx + 1] = byte
      data[idx + 2] = byte
      data[idx + 3] = 255
    }
  }

  ctx.putImageData(imgData, 0, 0)
  const texture = new THREE.CanvasTexture(canvas)
  texture.wrapS = THREE.RepeatWrapping
  texture.wrapT = THREE.RepeatWrapping
  texture.repeat.set(3, 3)
  texture.anisotropy = 4
  texture.needsUpdate = true

  cachedRoughnessTexture = texture
  return texture
}

/**
 * Generates a subtle normal map combining concrete micro-grain
 * and faint concentric raindrop ripple rings for realistic specular breakup.
 */
export function createWetFloorNormalTexture(): THREE.CanvasTexture {
  if (cachedNormalTexture) return cachedNormalTexture

  const size = 512
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')!
  const imgData = ctx.createImageData(size, size)
  const data = imgData.data

  const heights = new Float32Array(size * size)

  const ripples = [
    { x: 0.22, y: 0.31, r: 0.085, amp: 0.22 },
    { x: 0.68, y: 0.24, r: 0.072, amp: 0.18 },
    { x: 0.47, y: 0.66, r: 0.095, amp: 0.24 },
    { x: 0.81, y: 0.74, r: 0.065, amp: 0.16 },
    { x: 0.15, y: 0.82, r: 0.078, amp: 0.19 },
    { x: 0.56, y: 0.44, r: 0.055, amp: 0.14 },
  ]

  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const nx = x / size
      const ny = y / size

      let h = fbm(nx * 24, ny * 24, 3) * 0.25

      for (const rip of ripples) {
        const dx = nx - rip.x
        const dy = ny - rip.y
        const d = Math.sqrt(dx * dx + dy * dy)
        if (d < rip.r * 1.4) {
          const envelope = Math.exp(-Math.pow((d - rip.r * 0.65) / (rip.r * 0.32), 2))
          h += Math.sin((d / rip.r) * Math.PI * 5.0) * envelope * rip.amp
        }
      }

      heights[y * size + x] = h
    }
  }

  const strength = 2.6
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const xm = (x - 1 + size) % size
      const xp = (x + 1) % size
      const ym = (y - 1 + size) % size
      const yp = (y + 1) % size

      const dx = (heights[y * size + xp] - heights[y * size + xm]) * strength
      const dy = (heights[yp * size + x] - heights[ym * size + x]) * strength
      const dz = 1.0
      const invLen = 1.0 / Math.sqrt(dx * dx + dy * dy + dz * dz)

      const idx = (y * size + x) * 4
      data[idx] = Math.round((-dx * invLen * 0.5 + 0.5) * 255)
      data[idx + 1] = Math.round((-dy * invLen * 0.5 + 0.5) * 255)
      data[idx + 2] = Math.round((dz * invLen * 0.5 + 0.5) * 255)
      data[idx + 3] = 255
    }
  }

  ctx.putImageData(imgData, 0, 0)
  const texture = new THREE.CanvasTexture(canvas)
  texture.wrapS = THREE.RepeatWrapping
  texture.wrapT = THREE.RepeatWrapping
  texture.repeat.set(3, 3)
  texture.anisotropy = 4
  texture.needsUpdate = true

  cachedNormalTexture = texture
  return texture
}
