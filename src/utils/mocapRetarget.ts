import * as THREE from 'three'
import { BVHLoader } from 'three/examples/jsm/loaders/BVHLoader.js'
import { DRACOLoader } from 'three/examples/jsm/loaders/DRACOLoader.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'

const DRACO_DECODER_PATH = '/draco/'

/**
 * Normalize common mocap bone names (Mixamo, CMU/BVH, Unreal, generic humanoid)
 * to a canonical lowercase token for fuzzy matching against our `mixamorig*` nodes.
 */
function canonicalBoneKey(raw: string): string {
  const s = raw
    .replace(/^mixamorig\d*:?/i, '')
    .replace(/[^a-zA-Z0-9]/g, '')
    .toLowerCase()

  const aliases: Record<string, string> = {
    pelvis: 'hips',
    root: 'hips',
    hips: 'hips',
    hip: 'hips',
    lowerback: 'spine',
    spine: 'spine',
    spine0: 'spine',
    spine1: 'spine1',
    chest: 'spine1',
    upperback: 'spine2',
    spine2: 'spine2',
    upperchest: 'spine2',
    neck: 'neck',
    neck1: 'neck',
    head: 'head',
    leftclavicle: 'leftshoulder',
    leftcollar: 'leftshoulder',
    lcollar: 'leftshoulder',
    lclavicle: 'leftshoulder',
    lshoulder: 'leftarm',
    leftuparm: 'leftarm',
    lupperarm: 'leftarm',
    leftarm: 'leftarm',
    leftlowerarm: 'leftforearm',
    leftelbow: 'leftforearm',
    lforearm: 'leftforearm',
    leftforearm: 'leftforearm',
    lhand: 'lefthand',
    lefthand: 'lefthand',
    leftwrist: 'lefthand',
    rightclavicle: 'rightshoulder',
    rightcollar: 'rightshoulder',
    rcollar: 'rightshoulder',
    rclavicle: 'rightshoulder',
    rshoulder: 'rightarm',
    rightuparm: 'rightarm',
    rupperarm: 'rightarm',
    rightarm: 'rightarm',
    rightlowerarm: 'rightforearm',
    rightelbow: 'rightforearm',
    rforearm: 'rightforearm',
    rightforearm: 'rightforearm',
    rhand: 'righthand',
    righthand: 'righthand',
    rightwrist: 'righthand',
    lhip: 'leftupleg',
    lthigh: 'leftupleg',
    leftthigh: 'leftupleg',
    leftupleg: 'leftupleg',
    lknee: 'leftleg',
    lshin: 'leftleg',
    leftcalf: 'leftleg',
    leftshin: 'leftleg',
    leftleg: 'leftleg',
    lankle: 'leftfoot',
    lfoot: 'leftfoot',
    leftfoot: 'leftfoot',
    ltoe: 'lefttoebase',
    lefttoe: 'lefttoebase',
    lefttoebase: 'lefttoebase',
    rhip: 'rightupleg',
    rthigh: 'rightupleg',
    rightthigh: 'rightupleg',
    rightupleg: 'rightupleg',
    rknee: 'rightleg',
    rshin: 'rightleg',
    rightcalf: 'rightleg',
    rightshin: 'rightleg',
    rightleg: 'rightleg',
    rankle: 'rightfoot',
    rfoot: 'rightfoot',
    rightfoot: 'rightfoot',
    rtoe: 'righttoebase',
    righttoe: 'righttoebase',
    righttoebase: 'righttoebase',
  }
  return aliases[s] ?? s
}

function buildTargetBoneLookup(targetRoot: THREE.Object3D): Map<string, THREE.Object3D> {
  const map = new Map<string, THREE.Object3D>()
  targetRoot.traverse((obj) => {
    if (!obj.name) return
    const key = canonicalBoneKey(obj.name)
    if (!map.has(key)) {
      map.set(key, obj)
    }
    map.set(obj.name.toLowerCase(), obj)
  })
  return map
}

function computeRestHipHeight(root: THREE.Object3D, fallback: number): number {
  const lookup = buildTargetBoneLookup(root)
  const hips = lookup.get('hips')
  if (!hips) return fallback
  const p = new THREE.Vector3()
  hips.getWorldPosition(p)
  return Math.max(Math.abs(p.y), 0.1)
}

/**
 * Retarget an external AnimationClip (from Mixamo GLB or standard BVH)
 * onto our target humanoid node hierarchy, locking horizontal XZ root motion
 * ("In-Place") while preserving scaled vertical bounce.
 */
function retargetClipToTarget(
  sourceClip: THREE.AnimationClip,
  targetRoot: THREE.Object3D,
  sourceHipHeight: number,
  clipName: string
): THREE.AnimationClip {
  const lookup = buildTargetBoneLookup(targetRoot)
  const targetHipHeight = computeRestHipHeight(targetRoot, 0.92)
  const heightScale = THREE.MathUtils.clamp(targetHipHeight / Math.max(sourceHipHeight, 0.1), 0.005, 5.0)
  const targetHips = lookup.get('hips')
  const restHipLocalPos = targetHips ? targetHips.position.clone() : new THREE.Vector3(0, 0.92, 0)

  const tracks: THREE.KeyframeTrack[] = []
  let matchedBones = 0

  for (const track of sourceClip.tracks) {
    const dotIdx = track.name.lastIndexOf('.')
    if (dotIdx <= 0) continue
    const rawNodeName = track.name.slice(0, dotIdx)
    const prop = track.name.slice(dotIdx + 1)

    const targetNode =
      lookup.get(rawNodeName.toLowerCase()) ??
      lookup.get(canonicalBoneKey(rawNodeName))
    if (!targetNode) continue

    if (prop === 'quaternion' && track instanceof THREE.QuaternionKeyframeTrack) {
      matchedBones += 1
      tracks.push(
        new THREE.QuaternionKeyframeTrack(
          `${targetNode.name}.quaternion`,
          track.times.slice(),
          track.values.slice()
        )
      )
    } else if (prop === 'position' && targetNode === targetHips && track instanceof THREE.VectorKeyframeTrack) {
      // Scale vertical Y bounce and preserve bounded horizontal XZ motion (max radius 1.4m)
      const values = new Float32Array(track.values.length)
      const baseX = track.values[0] ?? 0
      const baseY = track.values[1] ?? sourceHipHeight
      const baseZ = track.values[2] ?? 0
      const frameCount = Math.max(1, Math.floor(track.values.length / 3))
      let sumDx = 0
      let sumDz = 0
      let maxRawRadius = 0

      for (let i = 0; i < track.values.length; i += 3) {
        const dx = (track.values[i] - baseX) * heightScale
        const dz = (track.values[i + 2] - baseZ) * heightScale
        sumDx += dx
        sumDz += dz
        const r = Math.hypot(dx, dz)
        if (r > maxRawRadius) maxRawRadius = r
      }

      const maxBound = 1.4
      const shouldCenter = maxRawRadius > maxBound
      const meanDx = shouldCenter ? sumDx / frameCount : 0
      const meanDz = shouldCenter ? sumDz / frameCount : 0
      let maxCenteredRadius = 0
      if (shouldCenter) {
        for (let i = 0; i < track.values.length; i += 3) {
          const dx = (track.values[i] - baseX) * heightScale - meanDx
          const dz = (track.values[i + 2] - baseZ) * heightScale - meanDz
          const r = Math.hypot(dx, dz)
          if (r > maxCenteredRadius) maxCenteredRadius = r
        }
      }
      const xzScale = shouldCenter && maxCenteredRadius > maxBound ? maxBound / maxCenteredRadius : 1

      for (let i = 0; i < track.values.length; i += 3) {
        const dx = ((track.values[i] - baseX) * heightScale - meanDx) * xzScale
        const dy = (track.values[i + 1] - baseY) * heightScale
        const dz = ((track.values[i + 2] - baseZ) * heightScale - meanDz) * xzScale
        values[i] = restHipLocalPos.x + dx
        values[i + 1] = restHipLocalPos.y + dy
        values[i + 2] = restHipLocalPos.z + dz
      }
      tracks.push(
        new THREE.VectorKeyframeTrack(
          `${targetNode.name}.position`,
          track.times.slice(),
          values
        )
      )
    }
  }

  if (tracks.length === 0 || matchedBones === 0) {
    throw new Error('未在动捕文件中匹配到兼容的人形骨骼名称（支持 Mixamo mixamorig* 或标准 BVH）。')
  }

  return new THREE.AnimationClip(clipName, sourceClip.duration, tracks)
}

export async function loadMocapFile(
  file: File,
  targetRoot: THREE.Object3D
): Promise<THREE.AnimationClip> {
  const lower = file.name.toLowerCase()
  const baseName = file.name.replace(/\.(bvh|glb|gltf)$/i, '')
  const buffer = await file.arrayBuffer()

  if (lower.endsWith('.bvh')) {
    const text = new TextDecoder().decode(buffer)
    const loader = new BVHLoader()
    const bvh = loader.parse(text)
    const firstBone = bvh.skeleton.bones[0]
    const hipY = firstBone ? Math.max(Math.abs(firstBone.position.y), 1.0) : 95.0
    return retargetClipToTarget(bvh.clip, targetRoot, hipY, `Mocap:${baseName}`)
  }

  if (lower.endsWith('.glb') || lower.endsWith('.gltf')) {
    const gltfLoader = new GLTFLoader()
    const dracoLoader = new DRACOLoader()
    dracoLoader.setDecoderPath(DRACO_DECODER_PATH)
    gltfLoader.setDRACOLoader(dracoLoader)

    return new Promise<THREE.AnimationClip>((resolve, reject) => {
      gltfLoader.parse(
        buffer,
        '',
        (gltf) => {
          dracoLoader.dispose()
          if (!gltf.animations || gltf.animations.length === 0) {
            reject(new Error('该 .glb/.gltf 文件中不包含任何骨骼动画轨。'))
            return
          }
          try {
            const hipH = computeRestHipHeight(gltf.scene, 0.92)
            const clip = retargetClipToTarget(gltf.animations[0], targetRoot, hipH, `Mocap:${baseName}`)
            resolve(clip)
          } catch (err) {
            reject(err)
          }
        },
        (err) => {
          dracoLoader.dispose()
          reject(err instanceof Error ? err : new Error('解析 .glb/.gltf 动捕文件失败。'))
        }
      )
    })
  }

  throw new Error('仅支持导入 .bvh、.glb 或 .gltf 动捕动作文件。')
}
