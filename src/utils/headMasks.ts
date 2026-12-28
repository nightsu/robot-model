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
