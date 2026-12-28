"""
Option A: Hybrid Humanoid Robot Refinement Pipeline (Blender 5.3.1)
  1. Import 500k raw sculpted humanoid mesh, normalize to 1.76m grounded at Z=0
  2. Weld UV-seam split vertices into a watertight manifold (preserving 100% of loop UVs)
  3. Vectorized feature- & boundary-protected Taubin fairing (zero shrinkage, zero seam tears)
     + dedicated mid-thigh crease smoothing + hands/joints protection
  4. Clean 2048x2048 industrial PBR re-surfacing (ceramic white, titanium cap, gunmetal,
     matte rubber sole, mirror-black optical visor glass; baked eye/chest halos erased)
  5. Raycast-conformed CAD hero optical parts: almond cyan eyes, forehead micro-camera, chest LED bar
  6. Export Draco-compressed GLB + render 9 multi-angle & macro verification views
"""

import os
import sys
import math
import argparse
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix

PROJECT_DIR = "/Users/ethan/Documents/CodeHub/github/robot-model"
RAW_PATH = os.path.join(PROJECT_DIR, "assets", "raw_models", "robot_humanoid_500k.glb")
OUT_PATH = os.path.join(PROJECT_DIR, "public", "models", "robot_humanoid.glb")
VERIFY_DIR = "/Users/ethan/.gemini/antigravity/brain/a3664bde-1695-4d65-9b87-18c70195fd44/verify_hybrid_humanoid"
TEX_DIR = os.path.join(VERIFY_DIR, "textures")

TARGET_HEIGHT = 1.76
TARGET_FACES = 135000
TEX_SIZE = 2048


# ---------------------------------------------------------------------------
# NumPy image & filtering helpers (no scipy / cv2 / PIL required)
# ---------------------------------------------------------------------------

def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def box_blur_1d(arr, radius, axis):
    if radius <= 0:
        return arr
    k = 2 * radius + 1
    pad_width = [(0, 0)] * arr.ndim
    pad_width[axis] = (radius, radius)
    padded = np.pad(arr, pad_width, mode="edge")
    # Prepend a zero slice for exact cumsum window differences
    zero_shape = list(padded.shape)
    zero_shape[axis] = 1
    zeros = np.zeros(zero_shape, dtype=np.float32)
    cs = np.concatenate([zeros, np.cumsum(padded, axis=axis, dtype=np.float32)], axis=axis)
    idx_hi = [slice(None)] * arr.ndim
    idx_lo = [slice(None)] * arr.ndim
    idx_hi[axis] = slice(k, None)
    idx_lo[axis] = slice(None, -k)
    return (cs[tuple(idx_hi)] - cs[tuple(idx_lo)]) / float(k)


def blur_2d(arr, radius=22, passes=2):
    out = arr.astype(np.float32, copy=True)
    for _ in range(passes):
        out = box_blur_1d(out, radius, axis=1)
        out = box_blur_1d(out, radius, axis=0)
    return out


def dilate_mask(mask, radius=4):
    # Separable fast dilation via rolling max (circular-ish via box pass twice or direct)
    if radius <= 0:
        return mask
    h, w = mask.shape
    out = mask.astype(np.float32, copy=True)
    for _ in range(radius):
        tmp = out.copy()
        tmp = np.maximum(tmp, np.roll(out, 1, axis=0))
        tmp = np.maximum(tmp, np.roll(out, -1, axis=0))
        tmp = np.maximum(tmp, np.roll(out, 1, axis=1))
        tmp = np.maximum(tmp, np.roll(out, -1, axis=1))
        # Diagonal connectivity
        tmp = np.maximum(tmp, np.roll(np.roll(out, 1, axis=0), 1, axis=1))
        tmp = np.maximum(tmp, np.roll(np.roll(out, 1, axis=0), -1, axis=1))
        tmp = np.maximum(tmp, np.roll(np.roll(out, -1, axis=0), 1, axis=1))
        tmp = np.maximum(tmp, np.roll(np.roll(out, -1, axis=0), -1, axis=1))
        out = tmp
    return out


def img_to_numpy(img, size=None):
    src_w, src_h = img.size[0], img.size[1]
    if size is not None and (src_w != size or src_h != size):
        img = img.copy()
        img.scale(size, size)
        w, h = size, size
    else:
        w, h = src_w, src_h
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    return buf.reshape((h, w, 4))


def numpy_to_new_img(name, arr, colorspace="sRGB", save_path=None):
    h, w, c = arr.shape
    assert c == 4
    img = bpy.data.images.new(name=name, width=w, height=h, alpha=False, float_buffer=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(np.clip(arr, 0.0, 1.0).astype(np.float32).ravel())
    if save_path:
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        img.filepath_raw = save_path
        img.file_format = "PNG"
        img.save()
        img.pack()
    else:
        img.pack()
    return img


def find_material_textures(mat):
    res = {"base_color": None, "orm": None, "normal": None, "bsdf": None}
    if not mat or not mat.node_tree:
        return res
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    res["bsdf"] = bsdf
    if not bsdf:
        return res

    def trace_image(socket, depth=0):
        if depth > 4 or not socket.links:
            return None
        node = socket.links[0].from_node
        if node.type == "TEX_IMAGE" and node.image:
            return node.image
        for inp in node.inputs:
            found = trace_image(inp, depth + 1)
            if found:
                return found
        return None

    res["base_color"] = trace_image(bsdf.inputs["Base Color"])
    res["orm"] = trace_image(bsdf.inputs["Roughness"]) or trace_image(bsdf.inputs["Metallic"])
    if "Normal" in bsdf.inputs:
        res["normal"] = trace_image(bsdf.inputs["Normal"])
    return res


# ---------------------------------------------------------------------------
# Stage 1 & 2: Import, Weld, Feature-Protected Taubin Fairing, Decimate
# ---------------------------------------------------------------------------

def import_and_normalize():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=RAW_PATH)
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    if not meshes:
        raise RuntimeError("No mesh objects found in raw GLB!")

    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()

    obj = bpy.context.view_layer.objects.active
    obj.name = "Humanoid_Body"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Normalize uniformly to TARGET_HEIGHT grounded flush at Z=0, centered X/Y
    bbox = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    height = max(max(v.z for v in bbox) - min(v.z for v in bbox), 1e-5)
    s = TARGET_HEIGHT / height
    obj.scale = (s, s, s)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    bbox = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    cx = (min(v.x for v in bbox) + max(v.x for v in bbox)) / 2.0
    cy = (min(v.y for v in bbox) + max(v.y for v in bbox)) / 2.0
    mz = min(v.z for v in bbox)
    obj.location = (-cx, -cy, -mz)
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

    mesh = obj.data
    if mesh.has_custom_normals:
        try:
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        except Exception as e:
            print(f"  [Warn] custom split normals clear failed: {e}")

    print(f"  [Import] verts={len(mesh.vertices)}, polys={len(mesh.polygons)}, scale={s:.4f}")
    return obj


def weld_and_taubin_fair(obj, base_rgba_src, pass1_iters=40, pass2_iters=25):
    mesh = obj.data
    raw_verts = len(mesh.vertices)

    # Weld UV-seam split vertices in bmesh while preserving loop UVs
    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv_lay = bm.loops.layers.uv.active
    uv_check_before = sum(l[uv_lay].uv.x + l[uv_lay].uv.y for f in bm.faces[:4000] for l in f.loops)

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.normal_update()

    boundary_edges = sum(1 for e in bm.edges if e.is_boundary)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    uv_check_after = sum(l[uv_lay].uv.x + l[uv_lay].uv.y for f in bm.faces[:4000] for l in f.loops)
    print(
        f"  [Weld] verts: {raw_verts} -> {len(bm.verts)}, edges={len(bm.edges)}, "
        f"boundary_edges={boundary_edges}, non_manifold={non_manifold}, "
        f"uv_diff={abs(uv_check_before - uv_check_after):.6f}"
    )

    n_verts = len(bm.verts)
    n_edges = len(bm.edges)

    # Extract coordinates, undirected edges, and max edge dihedral angle per vertex
    coords = np.empty((n_verts, 3), dtype=np.float32)
    for i, v in enumerate(bm.verts):
        coords[i] = (v.co.x, v.co.y, v.co.z)

    e0 = np.empty(n_edges, dtype=np.int32)
    e1 = np.empty(n_edges, dtype=np.int32)
    max_dihedral = np.zeros(n_verts, dtype=np.float32)
    for i, e in enumerate(bm.edges):
        a, b = e.verts[0].index, e.verts[1].index
        e0[i] = a
        e1[i] = b
        if len(e.link_faces) == 2:
            ang = e.calc_face_angle(0.0)
            if ang > max_dihedral[a]:
                max_dihedral[a] = ang
            if ang > max_dihedral[b]:
                max_dihedral[b] = ang

    # Sample original Base Color luminance & saturation at every welded vertex from loop UVs
    src_h, src_w, _ = base_rgba_src.shape
    bm.to_mesh(mesh)
    bm.free()

    # Fast vectorized loop UV sampling
    n_loops = len(mesh.loops)
    loop_verts = np.empty(n_loops, dtype=np.int32)
    mesh.loops.foreach_get("vertex_index", loop_verts)
    uv_flat = np.empty(n_loops * 2, dtype=np.float32)
    mesh.uv_layers.active.data.foreach_get("uv", uv_flat)
    uv_arr = uv_flat.reshape((-1, 2))

    px = np.clip((uv_arr[:, 0] * (src_w - 1)).astype(np.int32), 0, src_w - 1)
    py = np.clip((uv_arr[:, 1] * (src_h - 1)).astype(np.int32), 0, src_h - 1)
    sampled_rgb = base_rgba_src[py, px, :3]

    v_rgb_sum = np.zeros((n_verts, 3), dtype=np.float32)
    v_cnt = np.zeros(n_verts, dtype=np.float32)
    np.add.at(v_rgb_sum, loop_verts, sampled_rgb)
    np.add.at(v_cnt, loop_verts, 1.0)
    v_rgb = v_rgb_sum / np.maximum(v_cnt[:, None], 1.0)

    r, g, b = v_rgb[:, 0], v_rgb[:, 1], v_rgb[:, 2]
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    max_c = np.maximum(np.maximum(r, g), b)
    min_c = np.minimum(np.minimum(r, g), b)
    sat = np.divide(max_c - min_c, max_c, out=np.zeros_like(max_c), where=max_c > 1e-5)

    # Local edge color contrast (detect armor <-> dark joint boundaries)
    lum_diff = np.abs(lum[e0] - lum[e1])
    max_lum_diff = np.zeros(n_verts, dtype=np.float32)
    np.maximum.at(max_lum_diff, e0, lum_diff)
    np.maximum.at(max_lum_diff, e1, lum_diff)

    x, y, z = coords[:, 0], coords[:, 1], coords[:, 2]
    is_white = (lum > 0.54) & (sat < 0.16)
    is_visor = (z > 1.48) & (y < -0.02) & (lum < 0.24)
    # Include cyan eye painted region on visor so it smooths evenly with the glass dome
    is_visor_cyan = (z > 1.56) & (y < -0.07) & (b > 0.45) & ((b - r) > 0.10)
    is_visor = is_visor | is_visor_cyan
    # Mid-thigh artificial UV-pinch seam / vertical fold band
    is_thigh_band = (z >= 0.54) & (z <= 0.74) & (lum > 0.46)
    is_hands = (z >= 0.68) & (z <= 0.91) & (np.abs(x) > 0.22)
    is_sole = z < 0.036

    # Build per-vertex fairing weight w ∈ [0, 1]
    w = np.full(n_verts, 0.22, dtype=np.float32)  # dark joints / waist ribs baseline
    w[is_white] = 1.0
    w[is_visor] = 1.0
    w[is_thigh_band] = 1.0

    # Color-boundary protection (crisp armor-to-joint lines, EXCEPT white mid-thigh band)
    color_boundary = (max_lum_diff > 0.18) & (~is_thigh_band) & (~is_visor_cyan)
    w[color_boundary] = np.minimum(w[color_boundary], 0.10)

    # Sharp mechanical crease protection (> 26 deg), overridden on mid-thigh band & visor
    sharp_crease = (max_dihedral > math.radians(26.0)) & (~is_thigh_band) & (~is_visor)
    w[sharp_crease] *= 0.25

    # Hands / 5-finger protection
    w[is_hands] = np.minimum(w[is_hands], 0.12)
    w[is_sole] = np.minimum(w[is_sole], 0.15)

    # Precompute vertex degrees for vectorized Laplacian operator
    deg = np.zeros(n_verts, dtype=np.float32)
    np.add.at(deg, e0, 1.0)
    np.add.at(deg, e1, 1.0)
    inv_deg = 1.0 / np.maximum(deg, 1.0)

    def taubin_step(pos, weight, lam, mu):
        # Positive step (shrink/smooth)
        nbr_sum = np.zeros_like(pos)
        np.add.at(nbr_sum, e0, pos[e1])
        np.add.at(nbr_sum, e1, pos[e0])
        lap = nbr_sum * inv_deg[:, None] - pos
        pos = pos + (lam * weight)[:, None] * lap
        # Negative step (inflate/restore volume)
        nbr_sum.fill(0.0)
        np.add.at(nbr_sum, e0, pos[e1])
        np.add.at(nbr_sum, e1, pos[e0])
        lap = nbr_sum * inv_deg[:, None] - pos
        pos = pos + (mu * weight)[:, None] * lap
        return pos

    # Pass 1: Global feature-protected Taubin fairing
    print(
        f"  [Fairing Pass 1] {pass1_iters} Taubin iters | white={int(is_white.sum())}, "
        f"visor={int(is_visor.sum())}, thigh_band={int(is_thigh_band.sum())}, "
        f"boundary={int(color_boundary.sum())}, hands={int(is_hands.sum())}"
    )
    for _ in range(pass1_iters):
        coords = taubin_step(coords, w, lam=0.50, mu=-0.525)

    # Pass 2: Erode interior white armor + visor mask by 2 topological rings for automotive polish
    interior = (is_white | is_visor | is_thigh_band) & (~is_hands) & (~is_sole) & (max_lum_diff <= 0.14)
    for _ in range(2):
        nxt = interior.copy()
        nxt[e0] &= interior[e1]
        nxt[e1] &= interior[e0]
        interior = nxt
    # Ensure mid-thigh interior gets full automotive iron-out
    thigh_inner = (z >= 0.56) & (z <= 0.72) & (lum > 0.45)
    interior = interior | thigh_inner
    w2 = interior.astype(np.float32)

    print(f"  [Fairing Pass 2] {pass2_iters} Taubin iters | interior_polish_verts={int(interior.sum())}")
    for _ in range(pass2_iters):
        coords = taubin_step(coords, w2, lam=0.50, mu=-0.520)

    # Extra focused smoothing on mid-thigh seam ridge (override color diff so seam irons out)
    thigh_w = np.where((z >= 0.54) & (z <= 0.74) & (lum > 0.30), 1.0, 0.0).astype(np.float32)
    for _ in range(36):
        coords = taubin_step(coords, thigh_w, lam=0.50, mu=-0.515)

    # Extra focused polish on back armor plate (Y > 0.04, 1.05 < Z < 1.44, white interior)
    back_w = np.where((z >= 1.06) & (z <= 1.44) & (y > 0.04) & is_white & (~color_boundary), 1.0, 0.0).astype(np.float32)
    for _ in range(18):
        coords = taubin_step(coords, back_w, lam=0.50, mu=-0.515)

    # Project ONLY the recessed eye-socket / forehead-cam interior onto a strictly convex 2nd-order
    # optical ellipsoid quadric (no x^4/z^4 rim flare; zero bezel distortion!)
    cx_cur, cy_cur, cz_cur = coords[:, 0], coords[:, 1], coords[:, 2]
    in_visor_box = (cz_cur > 1.512) & (cz_cur < 1.696) & (cy_cur < -0.068) & (np.abs(cx_cur) < 0.086)
    in_eye_socket = (np.abs(cx_cur) > 0.016) & (np.abs(cx_cur) < 0.084) & (cz_cur > 1.562) & (cz_cur < 1.652)
    in_cam_pit = (np.abs(cx_cur) < 0.022) & (cz_cur > 1.652)
    fit_mask = in_visor_box & (is_visor | (lum < 0.25)) & (cy_cur < -0.095) & (~in_eye_socket) & (~in_cam_pit)
    if int(fit_mask.sum()) >= 60:
        fx = cx_cur[fit_mask]
        fz = cz_cur[fit_mask] - 1.608
        fy = cy_cur[fit_mask]
        A = np.column_stack([np.ones_like(fx), fx ** 2, fz ** 2, fz])
        coef, *_ = np.linalg.lstsq(A, fy, rcond=None)

        vv = in_visor_box & (is_visor | (lum < 0.35) | in_eye_socket | in_cam_pit)
        vx = cx_cur[vv]
        vz = cz_cur[vv] - 1.608
        Av = np.column_stack([np.ones_like(vx), vx ** 2, vz ** 2, vz])
        y_dome = Av @ coef

        # Clamp strictly to recessed pits (0..0.017m) with wide smooth elliptical fade inside visor
        r_ell = np.sqrt((vx / 0.080) ** 2 + (vz / 0.086) ** 2)
        blend = smoothstep(0.98, 0.56, r_ell)
        recess = np.clip(cy_cur[vv] - y_dome, 0.0, 0.017)
        coords[vv, 1] = cy_cur[vv] - recess * blend
        print(
            f"  [VisorDome] fit_verts={int(fit_mask.sum())}, projected={int((recess > 0.001).sum())}, "
            f"max_pull={float(recess.max()):.4f}m"
        )

        # Gentle polish across visor interior & eye-socket rim
        visor_polish_w = np.zeros(n_verts, dtype=np.float32)
        visor_polish_w[vv] = np.clip(blend * 1.15, 0.0, 1.0)
        for _ in range(42):
            coords = taubin_step(coords, visor_polish_w, lam=0.48, mu=-0.495)

    mesh.vertices.foreach_set("co", coords.ravel())
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()

    # Log white-region vertex luminance percentiles for accurate PBR calibration
    white_vals = lum[is_white]
    dark_vals = lum[(~is_white) & (~is_visor) & (~is_sole)]
    print(
        f"  [Lum Stats] white p10/50/90={np.percentile(white_vals, [10,50,90]).round(3)} | "
        f"non-white p10/25/50/75/90={np.percentile(dark_vals, [10,25,50,75,90]).round(3)}"
    )

    # Weld-safe curvature-preserving decimation AFTER fairing
    cur_polys = len(mesh.polygons)
    if cur_polys > TARGET_FACES * 1.08:
        ratio = float(TARGET_FACES) / float(cur_polys)
        mod = obj.modifiers.new("WeldSafeDecimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = max(0.05, min(0.95, ratio))
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        mesh = obj.data
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        mesh.update()
        print(f"  [Decimate] polys: {cur_polys} -> {len(mesh.polygons)}, verts={len(mesh.vertices)}")


# ---------------------------------------------------------------------------
# Stage 3: Clean Industrial 2048x2048 PBR Re-Surfacing
# ---------------------------------------------------------------------------

def rasterize_zone_masks(obj, tex_size=TEX_SIZE):
    mesh = obj.data
    uv_layer = mesh.uv_layers.active
    uv_data = uv_layer.data
    n_verts = len(mesh.vertices)
    verts_co = np.empty(n_verts * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", verts_co)
    verts_co = verts_co.reshape((-1, 3))

    head_front = np.zeros((tex_size, tex_size), dtype=np.float32)
    visor_eye_erase = np.zeros((tex_size, tex_size), dtype=np.float32)
    chest_led = np.zeros((tex_size, tex_size), dtype=np.float32)
    thigh_clean = np.zeros((tex_size, tex_size), dtype=np.float32)
    sole_zone = np.zeros((tex_size, tex_size), dtype=np.float32)

    cnt_h = cnt_e = cnt_c = cnt_t = cnt_s = 0
    for p in mesh.polygons:
        c = verts_co[list(p.vertices)].mean(axis=0)
        cx, cy, cz = float(c[0]), float(c[1]), float(c[2])
        is_h = (cz > 1.48 and cy < -0.015)
        is_e = (1.555 < cz < 1.665 and cy < -0.068 and 0.008 < abs(cx) < 0.083) or (
            1.655 < cz < 1.690 and cy < -0.075 and abs(cx) < 0.025
        )
        is_c = (1.27 < cz < 1.33 and cy < -0.08 and abs(cx) < 0.048)
        is_t = (0.55 < cz < 0.74)
        is_s = (cz < 0.038)
        if not (is_h or is_e or is_c or is_t or is_s):
            continue
        us = [uv_data[li].uv[0] for li in p.loop_indices]
        vs = [uv_data[li].uv[1] for li in p.loop_indices]
        u0 = max(0, min(tex_size - 1, int(math.floor(min(us) * (tex_size - 1)))))
        u1 = max(0, min(tex_size - 1, int(math.ceil(max(us) * (tex_size - 1)))))
        v0 = max(0, min(tex_size - 1, int(math.floor(min(vs) * (tex_size - 1)))))
        v1 = max(0, min(tex_size - 1, int(math.ceil(max(vs) * (tex_size - 1)))))
        if (u1 - u0) > tex_size // 10 or (v1 - v0) > tex_size // 10:
            continue
        if is_h:
            head_front[v0:v1 + 1, u0:u1 + 1] = 1.0
            cnt_h += 1
        if is_e:
            visor_eye_erase[v0:v1 + 1, u0:u1 + 1] = 1.0
            cnt_e += 1
        if is_c:
            chest_led[v0:v1 + 1, u0:u1 + 1] = 1.0
            cnt_c += 1
        if is_t:
            thigh_clean[v0:v1 + 1, u0:u1 + 1] = 1.0
            cnt_t += 1
        if is_s:
            sole_zone[v0:v1 + 1, u0:u1 + 1] = 1.0
            cnt_s += 1

    head_front = dilate_mask(head_front, radius=4)
    visor_eye_erase = dilate_mask(visor_eye_erase, radius=5)
    chest_led = dilate_mask(chest_led, radius=4)
    thigh_clean = dilate_mask(thigh_clean, radius=3)
    sole_zone = dilate_mask(sole_zone, radius=4)
    print(f"  [Zones] head_front={cnt_h}, visor_eye_erase={cnt_e}, chest_led={cnt_c}, thigh_clean={cnt_t}, sole={cnt_s}")
    return head_front, visor_eye_erase, chest_led, thigh_clean, sole_zone


def rebuild_industrial_pbr(obj, tex_info):
    base_img = tex_info["base_color"]
    orm_img = tex_info["orm"]
    norm_img = tex_info["normal"]

    base_rgba = img_to_numpy(base_img, size=TEX_SIZE)
    rgb = np.clip(base_rgba[..., :3], 0.0, 1.0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]

    max_c = np.maximum(np.maximum(r, g), b)
    min_c = np.minimum(np.minimum(r, g), b)
    sat = np.divide(max_c - min_c, max_c, out=np.zeros_like(max_c), where=max_c > 1e-5)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b

    head_front, visor_eye_erase, chest_led, thigh_clean, sole_zone = rasterize_zone_masks(obj, TEX_SIZE)

    # Detect baked cyan LED pixels and dilate aggressively so ZERO cyan halo remains behind CAD LEDs
    cyan_score = (
        smoothstep(0.32, 0.58, b)
        * smoothstep(0.24, 0.52, g)
        * smoothstep(0.05, 0.16, b - r)
        * smoothstep(0.01, 0.10, g - r)
    )
    cyan_erase = dilate_mask((cyan_score > 0.12).astype(np.float32), radius=11)
    print(f"  [CyanErase] raw={float((cyan_score>0.12).mean()*100):.3f}%, dilated={float((cyan_erase>0.5).mean()*100):.3f}%")

    # Material zone masks
    # Force pure visor optical glass inside the eye/forehead-cam boxes (zero gray socket mask leakage!)
    visor_glass = np.clip(
        head_front * (1.0 - smoothstep(0.10, 0.24, lum))
        + head_front * cyan_erase
        + visor_eye_erase,
        0.0,
        1.0,
    )
    rubber_sole = np.clip(
        sole_zone * (1.0 - smoothstep(0.28, 0.46, lum)) * (1.0 - visor_glass),
        0.0,
        1.0,
    )
    # Erase artificial horizontal dark painted dotted seam across mid-thigh white armor
    thigh_white_override = thigh_clean * smoothstep(0.14, 0.30, lum)
    armor_white = np.clip(
        (
            smoothstep(0.49, 0.65, lum) * (1.0 - smoothstep(0.11, 0.25, sat))
            + chest_led * cyan_erase
            + thigh_white_override
        )
        * (1.0 - visor_glass)
        * (1.0 - rubber_sole),
        0.0,
        1.0,
    )
    titanium_cap = np.clip(
        smoothstep(0.28, 0.36, lum)
        * (1.0 - smoothstep(0.47, 0.56, lum))
        * (1.0 - smoothstep(0.14, 0.26, sat))
        * (1.0 - visor_glass)
        * (1.0 - rubber_sole)
        * (1.0 - armor_white),
        0.0,
        1.0,
    )
    gunmetal = np.clip(1.0 - armor_white - titanium_cap - visor_glass - rubber_sole, 0.0, 1.0)

    print(
        f"  [Masks] white={armor_white.mean()*100:.1f}%, titanium={titanium_cap.mean()*100:.1f}%, "
        f"gunmetal={gunmetal.mean()*100:.1f}%, visor={visor_glass.mean()*100:.2f}%, sole={rubber_sole.mean()*100:.2f}%"
    )

    # High-pass structural groove extraction via separable O(N) box blur (radius=22)
    low_lum = blur_2d(lum, radius=22, passes=2)
    hp = lum - low_lum

    # Original ORM AO channel (clean structural shadow crevices)
    if orm_img is not None:
        orig_orm = img_to_numpy(orm_img, size=TEX_SIZE)
        ao = orig_orm[..., 0]
        if float(ao.mean()) < 0.15:
            ao = np.ones_like(lum)
    else:
        ao = np.ones_like(lum)

    # 1. Clean ceramic-white shell: uniform flagship tone modulated ONLY by crisp recessed panel grooves
    groove_white = np.clip(1.0 + np.minimum(hp, 0.0) * 1.40, 0.74, 1.0)
    groove_white = np.where(hp > -0.028, 1.0, groove_white)
    # Remove mid-thigh painted dotted line completely
    groove_white = np.where(thigh_clean > 0.5, 1.0, groove_white)
    c_white = np.array([0.78, 0.81, 0.84], dtype=np.float32) * groove_white[..., None]

    # 2. Dust-free mirror-black optical visor glass (100% uniform optical obsidian)
    c_visor = np.broadcast_to(np.array([0.022, 0.027, 0.036], dtype=np.float32), rgb.shape).copy()

    # 3. Bead-blasted satin titanium joint caps (ear pucks, elbow/knee/ankle discs)
    groove_ti = np.clip(0.95 + np.clip(hp * 0.75, -0.14, 0.08), 0.81, 1.03)
    c_ti = np.array([0.44, 0.46, 0.49], dtype=np.float32) * groove_ti[..., None]

    # 4. CNC anodized charcoal gunmetal skeleton & waist ribs (clean, minimal blotching)
    groove_gun = np.clip(0.94 + np.clip(hp * 0.95, -0.16, 0.10), 0.78, 1.08)
    c_gun = np.array([0.14, 0.155, 0.175], dtype=np.float32) * groove_gun[..., None]

    # 5. Matte black rubber soles
    c_sole = np.array([0.048, 0.052, 0.058], dtype=np.float32) * np.clip(0.90 + hp * 0.6, 0.78, 1.04)[..., None]

    # Composite cleanly
    # Normalize weights to sum to 1.0
    w_sum = np.maximum(armor_white + titanium_cap + gunmetal + visor_glass + rubber_sole, 1e-6)
    final_rgb = (
        c_white * armor_white[..., None]
        + c_ti * titanium_cap[..., None]
        + c_gun * gunmetal[..., None]
        + c_visor * visor_glass[..., None]
        + c_sole * rubber_sole[..., None]
    ) / w_sum[..., None]

    base_out = np.ones((TEX_SIZE, TEX_SIZE, 4), dtype=np.float32)
    base_out[..., :3] = np.clip(final_rgb, 0.0, 1.0)

    # ORM (R=AO, G=Roughness, B=Metallic)
    roughness = (
        0.44 * armor_white
        + 0.36 * titanium_cap
        + 0.38 * gunmetal
        + 0.07 * visor_glass
        + 0.86 * rubber_sole
    ) / w_sum
    metallic = (
        0.03 * armor_white
        + 0.72 * titanium_cap
        + 0.78 * gunmetal
        + 0.14 * visor_glass
        + 0.02 * rubber_sole
    ) / w_sum

    orm_out = np.ones((TEX_SIZE, TEX_SIZE, 4), dtype=np.float32)
    orm_out[..., 0] = np.clip(ao, 0.25, 1.0)
    orm_out[..., 1] = np.clip(roughness, 0.04, 0.95)
    orm_out[..., 2] = np.clip(metallic, 0.0, 0.90)

    # Clearcoat ONLY on optical visor glass
    coat_val = np.clip(visor_glass, 0.0, 1.0)
    coat_out = np.ones((TEX_SIZE, TEX_SIZE, 4), dtype=np.float32)
    coat_out[..., 0] = coat_val
    coat_out[..., 1] = coat_val
    coat_out[..., 2] = coat_val

    # Normal map: 100% FLAT on white armor & visor glass; keep subtle 12% relief on joints/soles
    new_norm_img = None
    if norm_img is not None:
        norm_rgba = img_to_numpy(norm_img, size=TEX_SIZE)
        n_rgb = norm_rgba[..., :3]
        flat_n = np.array([0.5, 0.5, 1.0], dtype=np.float32)
        keep_strength = np.clip((titanium_cap + gunmetal + rubber_sole) * 0.12, 0.0, 0.12)
        norm_out = np.ones((TEX_SIZE, TEX_SIZE, 4), dtype=np.float32)
        norm_out[..., :3] = flat_n * (1.0 - keep_strength[..., None]) + n_rgb * keep_strength[..., None]
        new_norm_img = numpy_to_new_img(
            "humanoid_hybrid_normal",
            norm_out,
            colorspace="Non-Color",
            save_path=os.path.join(TEX_DIR, "humanoid_hybrid_normal.png"),
        )

    new_base_img = numpy_to_new_img(
        "humanoid_hybrid_basecolor",
        base_out,
        colorspace="sRGB",
        save_path=os.path.join(TEX_DIR, "humanoid_hybrid_basecolor.png"),
    )
    new_orm_img = numpy_to_new_img(
        "humanoid_hybrid_orm",
        orm_out,
        colorspace="Non-Color",
        save_path=os.path.join(TEX_DIR, "humanoid_hybrid_orm.png"),
    )
    new_coat_img = numpy_to_new_img(
        "humanoid_hybrid_clearcoat",
        coat_out,
        colorspace="Non-Color",
        save_path=os.path.join(TEX_DIR, "humanoid_hybrid_clearcoat.png"),
    )

    # Rebuild Principled BSDF (NO emissive map on body — all glow comes from CAD LED inserts)
    mat = obj.data.materials[0]
    mat.name = "Material_Hybrid_Body"
    nt = mat.node_tree
    nt.nodes.clear()

    out_node = nt.nodes.new("ShaderNodeOutputMaterial")
    out_node.location = (620, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (250, 0)
    nt.links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    t_base = nt.nodes.new("ShaderNodeTexImage")
    t_base.image = new_base_img
    t_base.location = (-360, 260)
    nt.links.new(t_base.outputs["Color"], bsdf.inputs["Base Color"])

    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = new_orm_img
    t_orm.location = (-360, -20)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-60, -20)
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if "Coat Weight" in bsdf.inputs:
        t_coat = nt.nodes.new("ShaderNodeTexImage")
        t_coat.image = new_coat_img
        t_coat.location = (-360, -320)
        nt.links.new(t_coat.outputs["Color"], bsdf.inputs["Coat Weight"])
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.055
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = 0.0

    if new_norm_img is not None:
        t_norm = nt.nodes.new("ShaderNodeTexImage")
        t_norm.image = new_norm_img
        t_norm.location = (-360, -600)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-60, -600)
        nmap.inputs["Strength"].default_value = 0.55
        nt.links.new(t_norm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])


# ---------------------------------------------------------------------------
# Stage 4: Raycast-Conformed CAD Hero Optical Parts (Mat_* naming contract)
# ---------------------------------------------------------------------------

def make_cad_materials():
    mats = {}

    def new_bsdf(name, color, roughness, metallic=0.0, coat=0.0, coat_r=0.03, emit=None, emit_s=0.0):
        mat = bpy.data.materials.new(name=name)
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = coat
        if "Coat Roughness" in bsdf.inputs:
            bsdf.inputs["Coat Roughness"].default_value = coat_r
        if emit is not None and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emit_s
        mats[name] = mat
        return mat

    new_bsdf("Mat_AnodizedGunmetal", (0.055, 0.062, 0.075), roughness=0.36, metallic=0.78, coat=0.0)
    new_bsdf("Mat_VisorGlass", (0.004, 0.006, 0.011), roughness=0.04, metallic=0.12, coat=1.0, coat_r=0.03)
    new_bsdf(
        "Mat_CyanLED",
        (0.28, 0.92, 1.0),
        roughness=0.10,
        metallic=0.0,
        emit=(0.18, 0.90, 1.0),
        emit_s=3.2,
    )
    return mats


def create_conformed_shell(body_obj, name, mat, boundary_fn, front_offset=0.0013, back_depth=0.0016, n_seg=48, rings=4):
    """
    Build a smooth raycast-conformed curved optical insert:
    - boundary_fn(theta) returns (x, z) along the perimeter in world X-Z plane
    - center is average of boundary points
    - interior rings interpolate smoothly from center to perimeter
    - front surface sits +front_offset along local raycast normal
    - back skirt tucks -back_depth inside body mesh (zero gap from side views)
    """
    def raycast_front(x, z):
        origin = Vector((x, -0.35, z))
        direction = Vector((0.0, 1.0, 0.0))
        hit, loc, norm, _ = body_obj.ray_cast(origin, direction)
        if not hit:
            raise RuntimeError(f"Raycast missed body for {name} at x={x:.4f}, z={z:.4f}")
        # Ensure normal faces forward toward -Y camera
        if norm.y > 0.0:
            norm = -norm
        return loc, norm.normalized()

    pts = [boundary_fn(2.0 * math.pi * i / n_seg) for i in range(n_seg)]
    cx = sum(p[0] for p in pts) / n_seg
    cz = sum(p[1] for p in pts) / n_seg

    bm = bmesh.new()
    loc_c, norm_c = raycast_front(cx, cz)
    v_center = bm.verts.new(loc_c + norm_c * (front_offset * 1.12))

    ring_verts_front = []
    for ri in range(1, rings + 1):
        t = float(ri) / float(rings)
        # Slightly pillow the front profile cleanly toward the edge
        edge_lift = front_offset * (1.0 - 0.55 * (t ** 3))
        rv = []
        for (px, pz) in pts:
            x = cx + (px - cx) * t
            z = cz + (pz - cz) * t
            loc, norm = raycast_front(x, z)
            rv.append(bm.verts.new(loc + norm * edge_lift))
        ring_verts_front.append(rv)

    # Back tucked rim ring
    ring_back = []
    for (px, pz) in pts:
        loc, norm = raycast_front(px, pz)
        ring_back.append(bm.verts.new(loc - norm * back_depth))

    # Front center fan
    r0 = ring_verts_front[0]
    for i in range(n_seg):
        j = (i + 1) % n_seg
        bm.faces.new((v_center, r0[j], r0[i]))

    # Intermediate front quads
    for ri in range(rings - 1):
        ra = ring_verts_front[ri]
        rb = ring_verts_front[ri + 1]
        for i in range(n_seg):
            j = (i + 1) % n_seg
            bm.faces.new((ra[i], ra[j], rb[j], rb[i]))

    # Side skirt tucked into visor/chest
    ro = ring_verts_front[-1]
    for i in range(n_seg):
        j = (i + 1) % n_seg
        bm.faces.new((ro[i], ro[j], ring_back[j], ring_back[i]))

    # Cap back
    bm.faces.new(list(reversed(ring_back)))

    # Guarantee outward-facing front normals for single-sided Three.js/glTF backface culling
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    # Sanity-check front face normals point toward camera (-Y); flip all if somehow inverted
    front_ny = [f.normal.y for f in bm.faces if f.calc_center_median().y < loc_c.y + 0.0002]
    if front_ny and (sum(front_ny) / len(front_ny)) > 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.normal_update()
    print(f"    [NormalCheck] {name}: avg_front_ny={sum(f.normal.y for f in bm.faces if f.calc_center_median().y < loc_c.y + 0.0002)/max(1, sum(1 for f in bm.faces if f.calc_center_median().y < loc_c.y + 0.0002)):+.3f}")
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    return obj


def add_hero_optical_parts(body_obj):
    body_obj.data.update()
    bpy.context.view_layer.update()
    mats = make_cad_materials()

    # 1. Symmetrical fierce almond cyan eyes (matching robot_humanoid_turnaround.jpg)
    # Measured raw eye centers: Left (-0.0528, 1.6083), Right (0.0526, 1.6063)
    for side_label, sgn in (("L", -1.0), ("R", 1.0)):
        cx = sgn * 0.0475
        cz = 1.609
        rx = 0.0225  # total width ~ 4.5 cm
        rz = 0.0114  # sleek fierce almond height
        tilt = math.radians(12.0)  # inward-downward fierce angle

        def almond_fn(theta, _cx=cx, _cz=cz, _sgn=sgn, _rx=rx, _rz=rz, _tilt=tilt):
            # Local coords where +u points outward toward ear, -u points inward toward nose
            u0 = math.cos(theta) * _rx
            v0 = math.sin(theta) * _rz
            # Sleek outer-full, inner-tapered almond shaping
            taper = 1.0 + 0.18 * math.cos(theta) - 0.12 * (math.cos(theta) ** 2)
            v0 *= max(0.58, taper)
            ca, sa = math.cos(_tilt), math.sin(_tilt)
            ur = u0 * ca - v0 * sa
            vr = u0 * sa + v0 * ca
            return (_cx + _sgn * ur, _cz + vr)

        create_conformed_shell(
            body_obj,
            f"CAD_Eye_{side_label}",
            mats["Mat_CyanLED"],
            almond_fn,
            front_offset=0.0011,
            back_depth=0.0020,
            n_seg=48,
            rings=4,
        )

    # 2. Forehead Optical Micro-Camera (top-center of visor)
    cam_cx, cam_cz = 0.0, 1.674

    def cam_bezel_fn(theta):
        return (cam_cx + math.cos(theta) * 0.0074, cam_cz + math.sin(theta) * 0.0074)

    def cam_lens_fn(theta):
        return (cam_cx + math.cos(theta) * 0.0052, cam_cz + math.sin(theta) * 0.0052)

    create_conformed_shell(
        body_obj,
        "CAD_ForeheadCam_Bezel",
        mats["Mat_AnodizedGunmetal"],
        cam_bezel_fn,
        front_offset=0.0005,
        back_depth=0.0020,
        n_seg=36,
        rings=2,
    )
    create_conformed_shell(
        body_obj,
        "CAD_ForeheadCam_Lens",
        mats["Mat_VisorGlass"],
        cam_lens_fn,
        front_offset=0.0010,
        back_depth=0.0016,
        n_seg=36,
        rings=3,
    )

    # 3. Chest Status LED Bar (superellipse pill capsule + whisper-thin bezel)
    chest_cx, chest_cz = 0.0, 1.3025

    def make_pill_fn(hw, hh, p=3.8):
        def fn(theta):
            ct, st = math.cos(theta), math.sin(theta)
            sx = math.copysign(abs(ct) ** (2.0 / p), ct) * hw
            sz = math.copysign(abs(st) ** (2.0 / p), st) * hh
            return (chest_cx + sx, chest_cz + sz)
        return fn

    create_conformed_shell(
        body_obj,
        "CAD_ChestLED_Bezel",
        mats["Mat_AnodizedGunmetal"],
        make_pill_fn(0.0268, 0.0052, p=3.2),
        front_offset=0.0006,
        back_depth=0.0020,
        n_seg=48,
        rings=2,
    )
    create_conformed_shell(
        body_obj,
        "CAD_ChestLED_Core",
        mats["Mat_CyanLED"],
        make_pill_fn(0.0245, 0.0038, p=3.2),
        front_offset=0.0014,
        back_depth=0.0018,
        n_seg=48,
        rings=3,
    )
    print("  [CAD Inserts] Built raycast-conformed eyes, forehead micro-camera, chest LED bar")


# ---------------------------------------------------------------------------
# Verification Renderer (9 angles matching reference + user macro critique)
# ---------------------------------------------------------------------------

def render_verification():
    os.makedirs(VERIFY_DIR, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 800
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"

    # Neutral cool-gray studio backdrop (#b8c1cc linear-approx for high contrast vs ceramic white)
    world = bpy.data.worlds.new("VerifyWorld")
    scene.world = world
    world.node_tree.nodes.clear()
    bg = world.node_tree.nodes.new("ShaderNodeBackground")
    wo = world.node_tree.nodes.new("ShaderNodeOutputWorld")
    world.node_tree.links.new(bg.outputs[0], wo.inputs[0])
    bg.inputs[0].default_value = (0.48, 0.53, 0.60, 1.0)
    bg.inputs[1].default_value = 1.05

    center = Vector((0.0, 0.0, 0.88))
    lights = []

    def add_area(name, loc, energy, color, size=4.2, aim=center):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.color = color
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (aim - lo.location).to_track_quat("-Z", "Y").to_euler()
        lights.append(lo)
        return lo

    l_key = add_area("Key", (3.2, -3.8, 3.2), 210, (1.0, 0.99, 0.98), 4.2)
    l_fill = add_area("Fill", (-3.8, -2.2, 2.0), 165, (0.94, 0.97, 1.0), 4.8)
    l_rim = add_area("Rim", (0.2, 3.8, 2.8), 195, (1.0, 1.0, 1.0), 4.4)

    cam_data = bpy.data.cameras.new("VerifyCam")
    cam_data.lens = 55
    cam = bpy.data.objects.new("VerifyCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    views = [
        ("hybrid_humanoid_front", (0.0, -3.45, 0.90), Vector((0.0, 0.0, 0.88)), 55),
        ("hybrid_humanoid_side", (-3.45, 0.0, 0.90), Vector((0.0, 0.0, 0.88)), 55),
        ("hybrid_humanoid_back", (0.0, 3.45, 0.90), Vector((0.0, 0.0, 0.88)), 55),
        ("hybrid_humanoid_threequarter", (2.15, -2.75, 1.04), Vector((0.0, 0.0, 0.88)), 55),
        ("hybrid_humanoid_macro_head_chest", (0.28, -1.08, 1.48), Vector((0.0, -0.05, 1.46)), 65),
        ("hybrid_humanoid_macro_waist_elbow", (0.0, -1.28, 1.06), Vector((0.0, 0.0, 1.04)), 65),
        ("hybrid_humanoid_macro_thigh_knee", (0.0, -1.16, 0.62), Vector((0.0, 0.0, 0.60)), 65),
        ("hybrid_humanoid_macro_back", (0.72, 1.24, 1.28), Vector((0.0, 0.02, 1.20)), 60),
    ]
    for vname, loc, aim, lens in views:
        cam_data.lens = lens
        cam.location = loc
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = os.path.join(VERIFY_DIR, f"{vname}.png")
        bpy.ops.render.render(write_still=True)

    # Cyber Rainy Night hero view
    bg.inputs[0].default_value = (0.015, 0.025, 0.055, 1.0)
    bg.inputs[1].default_value = 0.65
    l_key.data.energy = 110
    l_key.data.color = (0.78, 0.89, 1.0)
    l_fill.data.energy = 260
    l_fill.data.color = (0.05, 0.85, 1.0)
    l_fill.location = (-3.6, -1.0, 1.9)
    l_fill.rotation_euler = (center - l_fill.location).to_track_quat("-Z", "Y").to_euler()
    l_rim.data.energy = 300
    l_rim.data.color = (0.88, 0.22, 1.0)
    l_rim.location = (3.6, 1.8, 2.0)
    l_rim.rotation_euler = (center - l_rim.location).to_track_quat("-Z", "Y").to_euler()

    cam_data.lens = 55
    cam.location = (1.95, -2.85, 1.00)
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(VERIFY_DIR, "hybrid_humanoid_cyber.png")
    bpy.ops.render.render(write_still=True)

    print(f"  [Verify] Rendered 9 views to {VERIFY_DIR}")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-draco", action="store_true")
    parser.add_argument("--pass1", type=int, default=40)
    parser.add_argument("--pass2", type=int, default=25)
    args = parser.parse_args(argv)

    print("\n========== Building HYBRID Humanoid Robot (Option A) ==========")
    obj = import_and_normalize()
    tex_info = find_material_textures(obj.data.materials[0])
    if not tex_info["base_color"]:
        raise RuntimeError("Missing base color texture on raw humanoid GLB!")

    # Sample original 2048px base color for fairing masks before decimation
    base_rgba_src = img_to_numpy(tex_info["base_color"], size=TEX_SIZE)
    weld_and_taubin_fair(obj, base_rgba_src, pass1_iters=args.pass1, pass2_iters=args.pass2)
    rebuild_industrial_pbr(obj, tex_info)
    add_hero_optical_parts(obj)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_PATH,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_draco_mesh_compression_enable=not args.no_draco,
        export_draco_mesh_compression_level=6,
    )
    size_mb = os.path.getsize(OUT_PATH) / (1024 * 1024)
    print(f"  [Export] Saved {OUT_PATH} ({size_mb:.2f} MB, draco={not args.no_draco})")

    render_verification()
    print("HYBRID_HUMANOID_DONE")


if __name__ == "__main__":
    main()
