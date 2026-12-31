import * as THREE from 'three'

const TEX_SIZE = 1024

let spiderTexCache: THREE.CanvasTexture | null = null
let milesTexCache: THREE.CanvasTexture | null = null
let gwenFaceTexCache: THREE.CanvasTexture | null = null
let gwenHoodInnerCache: THREE.CanvasTexture | null = null
let nanoSparkTexCache: THREE.CanvasTexture | null = null

function makeCanvas(): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const c = document.createElement('canvas')
  c.width = TEX_SIZE
  c.height = TEX_SIZE
  return [c, c.getContext('2d')!]
}

function finishTexture(canvas: HTMLCanvasElement, repeat = false): THREE.CanvasTexture {
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.wrapS = repeat ? THREE.RepeatWrapping : THREE.ClampToEdgeWrapping
  tex.wrapT = repeat ? THREE.RepeatWrapping : THREE.ClampToEdgeWrapping
  tex.anisotropy = 4
  tex.needsUpdate = true
  return tex
}

function drawHexGrid(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  radius: number,
  strokeStyle: string,
  lineWidth: number
) {
  const dx = radius * 1.5
  const dy = radius * Math.sqrt(3)
  ctx.save()
  ctx.strokeStyle = strokeStyle
  ctx.lineWidth = lineWidth
  ctx.beginPath()
  for (let col = -1; col < w / dx + 2; col++) {
    for (let row = -1; row < h / dy + 2; row++) {
      const cx = col * dx
      const cy = row * dy + (col % 2 === 0 ? 0 : dy / 2)
      for (let i = 0; i < 6; i++) {
        const ang = (Math.PI / 3) * i
        const px = cx + Math.cos(ang) * radius
        const py = cy + Math.sin(ang) * radius
        if (i === 0) ctx.moveTo(px, py)
        else ctx.lineTo(px, py)
      }
      ctx.closePath()
    }
  }
  ctx.stroke()
  ctx.restore()
}

function drawSpiderWeb(
  ctx: CanvasRenderingContext2D,
  cx: number,
  cy: number,
  rays: number,
  rings: number,
  maxR: number,
  color: string,
  lineW: number,
  sagFactor = 0.085,
  glowColor?: string
) {
  ctx.save()
  ctx.strokeStyle = color
  ctx.lineWidth = lineW
  ctx.lineCap = 'round'
  if (glowColor) {
    ctx.shadowColor = glowColor
    ctx.shadowBlur = 10
  }

  for (let i = 0; i < rays; i++) {
    const a = (Math.PI * 2 * i) / rays
    ctx.beginPath()
    ctx.moveTo(cx, cy)
    ctx.lineTo(cx + Math.cos(a) * maxR, cy + Math.sin(a) * maxR)
    ctx.stroke()
  }

  for (let r = 1; r <= rings; r++) {
    const rad = Math.pow(r / rings, 1.04) * maxR
    ctx.beginPath()
    for (let i = 0; i < rays; i++) {
      const a0 = (Math.PI * 2 * i) / rays
      const a1 = (Math.PI * 2 * (i + 1)) / rays
      const am = 0.5 * (a0 + a1)
      const x0 = cx + Math.cos(a0) * rad
      const y0 = cy + Math.sin(a0) * rad
      const x1 = cx + Math.cos(a1) * rad
      const y1 = cy + Math.sin(a1) * rad
      const xm = cx + Math.cos(am) * rad * (1 - sagFactor)
      const ym = cy + Math.sin(am) * rad * (1 - sagFactor)
      if (i === 0) ctx.moveTo(x0, y0)
      ctx.quadraticCurveTo(xm, ym, x1, y1)
    }
    ctx.closePath()
    ctx.stroke()
  }
  ctx.restore()
}

/** Spider-Verse Peter B. Parker: vibrant scarlet suit, fine weave & bold comic-ink web centered at nose bridge */
export function getSpiderWebTexture(): THREE.CanvasTexture {
  if (spiderTexCache) return spiderTexCache
  const [c, ctx] = makeCanvas()
  const rg = ctx.createRadialGradient(512, 500, 24, 512, 512, 680)
  rg.addColorStop(0.0, '#e02138')
  rg.addColorStop(0.55, '#b91529')
  rg.addColorStop(1.0, '#780b19')
  ctx.fillStyle = rg
  ctx.fillRect(0, 0, TEX_SIZE, TEX_SIZE)

  drawHexGrid(ctx, TEX_SIZE, TEX_SIZE, 12, 'rgba(35, 0, 8, 0.22)', 1.2)
  // Bold Spider-Verse ink web aligned cleanly to the new eye-line (cy=505)
  drawSpiderWeb(ctx, 512, 505, 22, 11, 760, 'rgba(10, 10, 16, 0.94)', 5.2, 0.085)

  spiderTexCache = finishTexture(c, false)
  return spiderTexCache
}

/** Spider-Verse Miles Morales: ink-black suit with cool indigo undertone & bold graffiti crimson web */
export function getMilesWebTexture(): THREE.CanvasTexture {
  if (milesTexCache) return milesTexCache
  const [c, ctx] = makeCanvas()
  const rg = ctx.createRadialGradient(512, 495, 20, 512, 512, 680)
  rg.addColorStop(0.0, '#181a2a')
  rg.addColorStop(0.55, '#10121d')
  rg.addColorStop(1.0, '#090a12')
  ctx.fillStyle = rg
  ctx.fillRect(0, 0, TEX_SIZE, TEX_SIZE)

  drawHexGrid(ctx, TEX_SIZE, TEX_SIZE, 13, 'rgba(65, 70, 110, 0.16)', 1.2)
  // Subtle Brooklyn spray-paint crimson mist around eyes/temples
  const mg = ctx.createRadialGradient(512, 490, 40, 512, 490, 340)
  mg.addColorStop(0.0, 'rgba(255, 24, 52, 0.16)')
  mg.addColorStop(1.0, 'rgba(255, 24, 52, 0.0)')
  ctx.fillStyle = mg
  ctx.fillRect(0, 0, TEX_SIZE, TEX_SIZE)

  // Signature Miles bold crimson spray-ink spider web
  drawSpiderWeb(ctx, 512, 506, 20, 10, 760, '#ff1e3c', 5.8, 0.09, 'rgba(255, 30, 60, 0.55)')

  milesTexCache = finishTexture(c, false)
  return milesTexCache
}

/** Across the Spider-Verse Spider-Gwen: clean pearl-white mask with subtle pastel cyan/pink comic print edge */
export function getGwenWhiteMaskTexture(): THREE.CanvasTexture {
  if (gwenFaceTexCache) return gwenFaceTexCache
  const [c, ctx] = makeCanvas()
  const rg = ctx.createRadialGradient(512, 485, 60, 512, 512, 620)
  rg.addColorStop(0.0, '#f8fafc')
  rg.addColorStop(0.65, '#edf2f9')
  rg.addColorStop(1.0, '#dde6f5')
  ctx.fillStyle = rg
  ctx.fillRect(0, 0, TEX_SIZE, TEX_SIZE)

  // Very subtle pastel Spider-Verse cyan/pink edge blush on temples (zero black webs on face!)
  const pink = ctx.createRadialGradient(180, 520, 20, 180, 520, 280)
  pink.addColorStop(0.0, 'rgba(255, 61, 165, 0.11)')
  pink.addColorStop(1.0, 'rgba(255, 61, 165, 0.0)')
  ctx.fillStyle = pink
  ctx.fillRect(0, 0, TEX_SIZE, TEX_SIZE)

  const cyan = ctx.createRadialGradient(844, 520, 20, 844, 520, 280)
  cyan.addColorStop(0.0, 'rgba(34, 229, 255, 0.12)')
  cyan.addColorStop(1.0, 'rgba(34, 229, 255, 0.0)')
  ctx.fillStyle = cyan
  ctx.fillRect(0, 0, TEX_SIZE, TEX_SIZE)

  gwenFaceTexCache = finishTexture(c, false)
  return gwenFaceTexCache
}

/** Across the Spider-Verse Spider-Gwen hood inner lining: vibrant hot-magenta with electric cyan spider-web! */
export function getGwenHoodInnerTexture(): THREE.CanvasTexture {
  if (gwenHoodInnerCache) return gwenHoodInnerCache
  const [c, ctx] = makeCanvas()
  const rg = ctx.createLinearGradient(0, 0, TEX_SIZE, TEX_SIZE)
  rg.addColorStop(0.0, '#f01f84')
  rg.addColorStop(0.5, '#d6146f')
  rg.addColorStop(1.0, '#9e0b53')
  ctx.fillStyle = rg
  ctx.fillRect(0, 0, TEX_SIZE, TEX_SIZE)

  // Crisp electric cyan Spider-Verse lining web repeating nicely inside the hood opening!
  drawSpiderWeb(ctx, 512, 512, 18, 9, 760, '#29eeff', 6.5, 0.08, 'rgba(41, 238, 255, 0.5)')
  drawHexGrid(ctx, TEX_SIZE, TEX_SIZE, 22, 'rgba(255, 255, 255, 0.10)', 1.2)

  gwenHoodInnerCache = finishTexture(c, false)
  return gwenHoodInnerCache
}

export function getNanoSparkTexture(): THREE.CanvasTexture {
  if (nanoSparkTexCache) return nanoSparkTexCache
  const c = document.createElement('canvas')
  c.width = 128
  c.height = 128
  const ctx = c.getContext('2d')!
  const g = ctx.createRadialGradient(64, 64, 2, 64, 64, 62)
  g.addColorStop(0.0, 'rgba(255, 255, 255, 1.0)')
  g.addColorStop(0.28, 'rgba(180, 245, 255, 0.9)')
  g.addColorStop(0.65, 'rgba(56, 232, 255, 0.25)')
  g.addColorStop(1.0, 'rgba(56, 232, 255, 0.0)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, 128, 128)
  const tex = new THREE.CanvasTexture(c)
  tex.needsUpdate = true
  nanoSparkTexCache = tex
  return tex
}

const CHEST_SIZE = 512
let spiderChestCache: THREE.CanvasTexture | null = null
let milesChestCache: THREE.CanvasTexture | null = null
let gwenChestCache: THREE.CanvasTexture | null = null
let ironChestCache: THREE.CanvasTexture | null = null

function makeChestCanvas(): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const c = document.createElement('canvas')
  c.width = CHEST_SIZE
  c.height = CHEST_SIZE
  return [c, c.getContext('2d')!]
}

function drawClassicSpiderEmblem(
  ctx: CanvasRenderingContext2D,
  cx: number,
  cy: number,
  scale: number,
  fill: string,
  stroke?: string
) {
  ctx.save()
  ctx.translate(cx, cy)
  ctx.scale(scale, scale)
  ctx.fillStyle = fill
  ctx.strokeStyle = stroke ?? fill
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'

  // Legs (4 per side)
  const legs: Array<Array<[number, number]>> = [
    [[14, -22], [38, -56], [56, -110], [66, -138]],
    [[18, -8], [58, -32], [86, -80], [98, -112]],
    [[18, 10], [64, 2], [94, 52], [100, 108]],
    [[12, 24], [48, 36], [68, 92], [58, 148]],
  ]
  for (const sgn of [-1, 1]) {
    ctx.lineWidth = 10
    for (const pts of legs) {
      ctx.beginPath()
      ctx.moveTo(sgn * pts[0][0], pts[0][1])
      for (let i = 1; i < pts.length; i++) {
        ctx.lineTo(sgn * pts[i][0], pts[i][1])
      }
      ctx.stroke()
    }
  }

  // Head/thorax
  ctx.beginPath()
  ctx.ellipse(0, -18, 18, 22, 0, 0, Math.PI * 2)
  ctx.fill()
  // Abdomen
  ctx.beginPath()
  ctx.ellipse(0, 26, 22, 34, 0, 0, Math.PI * 2)
  ctx.fill()
  ctx.restore()
}

function drawGraffitiSpiderEmblem(
  ctx: CanvasRenderingContext2D,
  cx: number,
  cy: number,
  scale: number
) {
  ctx.save()
  ctx.translate(cx, cy)
  ctx.scale(scale, scale)

  // Soft Brooklyn spray mist halo
  const mist = ctx.createRadialGradient(0, 0, 12, 0, 0, 145)
  mist.addColorStop(0.0, 'rgba(255, 30, 62, 0.36)')
  mist.addColorStop(1.0, 'rgba(255, 30, 62, 0.0)')
  ctx.fillStyle = mist
  ctx.beginPath()
  ctx.arc(0, 0, 145, 0, Math.PI * 2)
  ctx.fill()

  ctx.strokeStyle = '#ff1f42'
  ctx.fillStyle = '#ff1f42'
  ctx.lineJoin = 'miter'
  ctx.lineCap = 'square'

  // Angular sharp Miles Spider-Verse spray emblem legs
  const legs: Array<Array<[number, number]>> = [
    [[12, -26], [36, -68], [52, -138]],
    [[16, -8], [62, -40], [104, -104]],
    [[18, 8], [68, 20], [108, 96]],
    [[12, 22], [44, 52], [58, 152]],
  ]
  for (const sgn of [-1, 1]) {
    ctx.lineWidth = 11
    for (const pts of legs) {
      ctx.beginPath()
      ctx.moveTo(sgn * pts[0][0], pts[0][1])
      for (let i = 1; i < pts.length; i++) ctx.lineTo(sgn * pts[i][0], pts[i][1])
      ctx.stroke()
    }
  }

  // Sharp angular diamond body
  ctx.beginPath()
  ctx.moveTo(0, -48)
  ctx.lineTo(22, -8)
  ctx.lineTo(14, 10)
  ctx.lineTo(26, 32)
  ctx.lineTo(0, 74)
  ctx.lineTo(-26, 32)
  ctx.lineTo(-14, 10)
  ctx.lineTo(-22, -8)
  ctx.closePath()
  ctx.fill()

  // Subtle graffiti paint spatter
  for (let i = 0; i < 16; i++) {
    const a = (i * 2.3999) % (Math.PI * 2)
    const r = 55 + ((i * 37) % 85)
    ctx.beginPath()
    ctx.arc(Math.cos(a) * r, Math.sin(a) * r, 2 + (i % 4), 0, Math.PI * 2)
    ctx.fill()
  }
  ctx.restore()
}

/** Peter B. Parker Spider-Verse chest shield: crimson web + bold black spider emblem */
export function getSpiderChestEmblemTexture(): THREE.CanvasTexture {
  if (spiderChestCache) return spiderChestCache
  const [c, ctx] = makeChestCanvas()
  const rg = ctx.createRadialGradient(256, 256, 20, 256, 256, 360)
  rg.addColorStop(0.0, '#e3243b')
  rg.addColorStop(0.65, '#bc162b')
  rg.addColorStop(1.0, '#7a0c1b')
  ctx.fillStyle = rg
  ctx.fillRect(0, 0, CHEST_SIZE, CHEST_SIZE)

  drawHexGrid(ctx, CHEST_SIZE, CHEST_SIZE, 10, 'rgba(30, 0, 8, 0.22)', 1.0)
  drawSpiderWeb(ctx, 256, 256, 18, 8, 380, 'rgba(12, 10, 18, 0.92)', 3.6, 0.085)
  drawClassicSpiderEmblem(ctx, 256, 260, 0.96, '#0d0d14')

  spiderChestCache = finishTexture(c, false)
  return spiderChestCache
}

/** Miles Morales Spider-Verse chest shield: ink-black + graffiti crimson spider + shoulder slashes */
export function getMilesChestEmblemTexture(): THREE.CanvasTexture {
  if (milesChestCache) return milesChestCache
  const [c, ctx] = makeChestCanvas()
  const rg = ctx.createRadialGradient(256, 240, 24, 256, 256, 360)
  rg.addColorStop(0.0, '#1a1c2d')
  rg.addColorStop(0.6, '#10121e')
  rg.addColorStop(1.0, '#090a12')
  ctx.fillStyle = rg
  ctx.fillRect(0, 0, CHEST_SIZE, CHEST_SIZE)

  drawHexGrid(ctx, CHEST_SIZE, CHEST_SIZE, 12, 'rgba(70, 74, 118, 0.16)', 1.0)

  // Signature Miles red upper V-slash shoulder accents
  ctx.fillStyle = 'rgba(255, 26, 58, 0.85)'
  ctx.beginPath()
  ctx.moveTo(0, 0)
  ctx.lineTo(130, 0)
  ctx.lineTo(0, 150)
  ctx.closePath()
  ctx.fill()
  ctx.beginPath()
  ctx.moveTo(CHEST_SIZE, 0)
  ctx.lineTo(CHEST_SIZE - 130, 0)
  ctx.lineTo(CHEST_SIZE, 150)
  ctx.closePath()
  ctx.fill()

  drawGraffitiSpiderEmblem(ctx, 256, 262, 1.04)

  milesChestCache = finishTexture(c, false)
  return milesChestCache
}

/** Spider-Gwen chest shield: pearl-white torso + black side/shoulder framing + magenta/cyan accent lines */
export function getGwenChestEmblemTexture(): THREE.CanvasTexture {
  if (gwenChestCache) return gwenChestCache
  const [c, ctx] = makeChestCanvas()
  const rg = ctx.createRadialGradient(256, 230, 40, 256, 256, 340)
  rg.addColorStop(0.0, '#f8fafc')
  rg.addColorStop(0.7, '#ebf0f8')
  rg.addColorStop(1.0, '#d5dfef')
  ctx.fillStyle = rg
  ctx.fillRect(0, 0, CHEST_SIZE, CHEST_SIZE)

  // Signature Gwen black athletic side rib panels
  ctx.fillStyle = '#12131d'
  ctx.beginPath()
  ctx.moveTo(0, 110)
  ctx.quadraticCurveTo(96, 260, 62, 512)
  ctx.lineTo(0, 512)
  ctx.closePath()
  ctx.fill()
  ctx.beginPath()
  ctx.moveTo(CHEST_SIZE, 110)
  ctx.quadraticCurveTo(CHEST_SIZE - 96, 260, CHEST_SIZE - 62, 512)
  ctx.lineTo(CHEST_SIZE, 512)
  ctx.closePath()
  ctx.fill()

  // Hot-magenta & electric-cyan edge piping
  ctx.lineWidth = 10
  ctx.strokeStyle = '#ff2a94'
  ctx.beginPath()
  ctx.moveTo(6, 108)
  ctx.quadraticCurveTo(104, 260, 70, 512)
  ctx.stroke()
  ctx.strokeStyle = '#22e5ff'
  ctx.beginPath()
  ctx.moveTo(CHEST_SIZE - 6, 108)
  ctx.quadraticCurveTo(CHEST_SIZE - 104, 260, CHEST_SIZE - 70, 512)
  ctx.stroke()

  // Sleek subtle top collar trim
  ctx.fillStyle = '#ff2a94'
  ctx.fillRect(0, 0, CHEST_SIZE, 22)
  ctx.fillStyle = '#22e5ff'
  ctx.fillRect(0, 22, CHEST_SIZE, 8)

  gwenChestCache = finishTexture(c, false)
  return gwenChestCache
}

/** Iron Man Mk85 chest armor shield: deep metallic crimson + warm gold trim panels + glowing Arc Reactor core */
export function getIronChestReactorTexture(): THREE.CanvasTexture {
  if (ironChestCache) return ironChestCache
  const [c, ctx] = makeChestCanvas()
  const rg = ctx.createLinearGradient(0, 0, 0, CHEST_SIZE)
  rg.addColorStop(0.0, '#9f0d1b')
  rg.addColorStop(0.5, '#7c0813')
  rg.addColorStop(1.0, '#4f040b')
  ctx.fillStyle = rg
  ctx.fillRect(0, 0, CHEST_SIZE, CHEST_SIZE)

  // Warm gold angular Mk85 pectoral border framing
  ctx.strokeStyle = '#e6b65c'
  ctx.lineWidth = 18
  ctx.beginPath()
  ctx.moveTo(30, 56)
  ctx.lineTo(185, 36)
  ctx.lineTo(256, 72)
  ctx.lineTo(327, 36)
  ctx.lineTo(482, 56)
  ctx.lineTo(458, 355)
  ctx.lineTo(340, 480)
  ctx.lineTo(172, 480)
  ctx.lineTo(54, 355)
  ctx.closePath()
  ctx.stroke()

  // Fine dark panel seams
  ctx.strokeStyle = 'rgba(12, 10, 14, 0.72)'
  ctx.lineWidth = 5
  ctx.beginPath()
  ctx.moveTo(256, 72)
  ctx.lineTo(256, 175)
  ctx.moveTo(256, 338)
  ctx.lineTo(256, 480)
  ctx.moveTo(54, 256)
  ctx.lineTo(160, 256)
  ctx.moveTo(352, 256)
  ctx.lineTo(458, 256)
  ctx.stroke()

  // Iconic glowing Mk85 rounded-triangular/circular Arc Reactor at exact center (256, 256)
  const glow = ctx.createRadialGradient(256, 256, 16, 256, 256, 130)
  glow.addColorStop(0.0, 'rgba(235, 252, 255, 1.0)')
  glow.addColorStop(0.45, 'rgba(92, 224, 255, 0.85)')
  glow.addColorStop(0.75, 'rgba(40, 165, 255, 0.22)')
  glow.addColorStop(1.0, 'rgba(40, 165, 255, 0.0)')
  ctx.fillStyle = glow
  ctx.beginPath()
  ctx.arc(256, 256, 130, 0, Math.PI * 2)
  ctx.fill()

  // Dark housing bezel
  ctx.fillStyle = '#18202c'
  ctx.beginPath()
  ctx.moveTo(256, 342)
  ctx.lineTo(166, 206)
  ctx.lineTo(346, 206)
  ctx.closePath()
  ctx.fill()
  ctx.lineWidth = 10
  ctx.strokeStyle = '#e6b65c'
  ctx.stroke()

  // Inner bright cyan-white reactor core
  ctx.fillStyle = '#d8faff'
  ctx.beginPath()
  ctx.moveTo(256, 322)
  ctx.lineTo(186, 218)
  ctx.lineTo(326, 218)
  ctx.closePath()
  ctx.fill()

  // Reactor outer luminous circle ring
  ctx.strokeStyle = '#e8fbff'
  ctx.lineWidth = 9
  ctx.beginPath()
  ctx.arc(256, 252, 34, 0, Math.PI * 2)
  ctx.stroke()

  ironChestCache = finishTexture(c, false)
  return ironChestCache
}
