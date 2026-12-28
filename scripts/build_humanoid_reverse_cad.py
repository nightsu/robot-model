"""
Direction 1: Industrial Scan-to-CAD Reverse-Engineering for Humanoid Robot (Blender 5.3.1)
  - Discards 100% of the 500k AI triangles and 100% of AI textures.
  - Uses assets/raw_models/robot_humanoid_500k.glb strictly as a 3D laser-scan point cloud.
  - Fits bilateral-symmetric low-harmonic (K <= 3..4) Fourier cross-sections into clean
    all-quad SubD multi-part armor shells + precision CAD mechanical joints.
  - Pure analytical Mat_* PBR materials (zero dirt, zero scuffs, zero wrinkles, zero baked seams).
  - Exports Draco-compressed GLB + renders 9 verification views.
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
VERIFY_DIR = "/Users/ethan/.gemini/antigravity/brain/a3664bde-1695-4d65-9b87-18c70195fd44/verify_reverse_humanoid"

TARGET_HEIGHT = 1.76
N_RING = 48


# ---------------------------------------------------------------------------
# Stage 0: Load 500k Scan as Read-Only Point Cloud & Discard Mesh Immediately
# ---------------------------------------------------------------------------

def load_scan_point_cloud():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=RAW_PATH)
    obj = next(o for o in bpy.data.objects if o.type == "MESH")
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    bbox = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    h = max(v.z for v in bbox) - min(v.z for v in bbox)
    s = TARGET_HEIGHT / max(h, 1e-5)
    obj.scale = (s, s, s)
    bpy.ops.object.transform_apply(scale=True)

    bbox = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    cx = (min(v.x for v in bbox) + max(v.x for v in bbox)) / 2.0
    cy = (min(v.y for v in bbox) + max(v.y for v in bbox)) / 2.0
    mz = min(v.z for v in bbox)
    obj.location = (-cx, -cy, -mz)
    bpy.ops.object.transform_apply(location=True)

    m = obj.data
    n_v = len(m.vertices)
    co = np.empty(n_v * 3, dtype=np.float32)
    m.vertices.foreach_get("co", co)
    co = co.reshape((-1, 3))

    # Sample luminance per vertex strictly for anatomical white-shell vs dark-joint measurement
    img = next(
        n.image for n in m.materials[0].node_tree.nodes
        if n.type == "TEX_IMAGE" and n.image.colorspace_settings.name == "sRGB"
    )
    w, ht = img.size[0], img.size[1]
    buf = np.empty(w * ht * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    pix = buf.reshape((ht, w, 4))

    n_l = len(m.loops)
    lv = np.empty(n_l, dtype=np.int32)
    m.loops.foreach_get("vertex_index", lv)
    uvf = np.empty(n_l * 2, dtype=np.float32)
    m.uv_layers.active.data.foreach_get("uv", uvf)
    uv = uvf.reshape((-1, 2))
    px = np.clip((uv[:, 0] * (w - 1)).astype(np.int32), 0, w - 1)
    py = np.clip((uv[:, 1] * (ht - 1)).astype(np.int32), 0, ht - 1)
    rgb = pix[py, px, :3]

    v_rgb = np.zeros((n_v, 3), dtype=np.float32)
    v_cnt = np.zeros(n_v, dtype=np.float32)
    np.add.at(v_rgb, lv, rgb)
    np.add.at(v_cnt, lv, 1.0)
    v_rgb /= np.maximum(v_cnt[:, None], 1.0)
    lum = 0.2126 * v_rgb[:, 0] + 0.7152 * v_rgb[:, 1] + 0.0722 * v_rgb[:, 2]

    # Completely wipe Blender scene so ZERO AI triangles or textures ever enter output GLB!
    bpy.ops.wm.read_factory_settings(use_empty=True)
    print(f"  [ScanLoad] Extracted {n_v} measurement points; AI mesh & textures completely discarded.")
    return co, lum


# ---------------------------------------------------------------------------
# Stage 1: Math Fitting & Clean All-Quad SubD Loft Primitives
# ---------------------------------------------------------------------------

def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / max(e1 - e0, 1e-6)))
    return t * t * (3.0 - 2.0 * t)


def smooth_series(arr, passes=2):
    out = arr.astype(np.float64, copy=True)
    if len(out) < 3:
        return out
    for _ in range(passes):
        nxt = out.copy()
        nxt[1:-1] = 0.2 * out[:-2] + 0.6 * out[1:-1] + 0.2 * out[2:]
        out = nxt
    return out


def fit_section_fourier(pts_2d, cx, cy, n_harmonics=3, symmetric_x=False, n_bins=N_RING, pct=84.0, min_r=0.006, max_r=0.30):
    """
    Fit a smooth low-harmonic radial Fourier envelope r(theta) to 2D scan points (u, v)
    centered at (cx, cy). theta=0 corresponds to front (-v / -Y), theta=pi/2 to right (+u / +X).
    When symmetric_x=True, sin(k*theta) terms are zeroed for exact bilateral left-right symmetry.
    """
    dx = pts_2d[:, 0] - cx
    dy = pts_2d[:, 1] - cy
    rr = np.sqrt(dx * dx + dy * dy)
    valid = (rr >= min_r) & (rr <= max_r)
    dx, dy, rr = dx[valid], dy[valid], rr[valid]
    if len(rr) < 12:
        return np.full(n_bins, 0.04, dtype=np.float64)

    # theta = atan2(dx, -dy): 0 at front (-Y), +pi/2 at +X, pi at back (+Y), -pi/2 at -X
    ang = np.arctan2(dx, -dy)
    if symmetric_x:
        # Mirror points across X=0 for true bilateral symmetry
        ang = np.concatenate([ang, -ang])
        rr = np.concatenate([rr, rr])

    ang_norm = np.mod(ang, 2.0 * math.pi)
    bin_idx = np.clip((ang_norm / (2.0 * math.pi) * n_bins).astype(np.int32), 0, n_bins - 1)
    r_bins = np.full(n_bins, np.nan, dtype=np.float64)
    for b in range(n_bins):
        vals = rr[bin_idx == b]
        if len(vals) >= 3:
            r_bins[b] = float(np.percentile(vals, pct))
        elif len(vals) >= 1:
            r_bins[b] = float(np.max(vals))

    ok = ~np.isnan(r_bins)
    if ok.sum() < 4:
        return np.full(n_bins, float(np.median(rr)), dtype=np.float64)

    # Periodic linear interpolation across any empty sectors
    thetas = np.linspace(0.0, 2.0 * math.pi, n_bins, endpoint=False)
    ok_th = thetas[ok]
    ok_r = r_bins[ok]
    ext_th = np.concatenate([ok_th - 2.0 * math.pi, ok_th, ok_th + 2.0 * math.pi])
    ext_r = np.concatenate([ok_r, ok_r, ok_r])
    r_interp = np.interp(thetas, ext_th, ext_r)

    # Project onto low-order Fourier harmonics k = 0..n_harmonics (kills all 1-4cm wrinkles!)
    r_fit = np.full(n_bins, np.mean(r_interp), dtype=np.float64)
    for k in range(1, n_harmonics + 1):
        ak = (2.0 / n_bins) * np.sum(r_interp * np.cos(k * thetas))
        r_fit += ak * np.cos(k * thetas)
        if not symmetric_x:
            bk = (2.0 / n_bins) * np.sum(r_interp * np.sin(k * thetas))
            r_fit += bk * np.sin(k * thetas)

    return np.clip(r_fit, min_r, max_r)


def ring_2d_to_3d_z(r_bins, cx, cy, z):
    thetas = np.linspace(0.0, 2.0 * math.pi, len(r_bins), endpoint=False)
    xs = cx + r_bins * np.sin(thetas)
    ys = cy - r_bins * np.cos(thetas)
    zs = np.full_like(xs, z)
    return np.column_stack([xs, ys, zs])


def build_bone_basis(p0, p1):
    axis = (p1 - p0).normalized()
    # Keep local 'front' (-v) aligned as closely as possible to global -Y
    up_hint = Vector((0.0, -1.0, 0.0))
    if abs(axis.dot(up_hint)) > 0.92:
        up_hint = Vector((1.0, 0.0, 0.0))
    u = axis.cross(up_hint).normalized()  # roughly +X / lateral
    v = axis.cross(u).normalized()        # roughly +Y / backward
    if v.y < 0.0:
        v = -v
        u = -u
    return u, v, axis


def fit_bone_loft(co, p0, p1, n_slices=12, max_r=0.088, n_harmonics=3, pct=84.0, t_min=0.0, t_max=1.0, lum=None, lum_min=None, mirror_sym_u=False):
    """
    Slice point cloud perpendicular to bone axis p0->p1, fit smooth low-harmonic envelopes,
    smooth axially, and return list of (N_RING, 3) rings.
    """
    u, v, ax = build_bone_basis(p0, p1)
    seg_len = (p1 - p0).length
    rel = co - np.array(p0[:], dtype=np.float32)
    u_arr = np.array(u[:], dtype=np.float32)
    v_arr = np.array(v[:], dtype=np.float32)
    ax_arr = np.array(ax[:], dtype=np.float32)

    s_coord = rel @ ax_arr
    du = rel @ u_arr
    dv = rel @ v_arr
    dr = np.sqrt(du * du + dv * dv)

    ts = np.linspace(t_min, t_max, n_slices)
    half_band = max(0.012, (t_max - t_min) * seg_len / max(n_slices - 1, 1) * 0.72)

    r_mat = np.zeros((n_slices, N_RING), dtype=np.float64)
    cu_arr = np.zeros(n_slices, dtype=np.float64)
    cv_arr = np.zeros(n_slices, dtype=np.float64)

    for i, t in enumerate(ts):
        sc = t * seg_len
        msk = (np.abs(s_coord - sc) < half_band) & (dr < max_r)
        if lum is not None and lum_min is not None:
            msk_w = msk & (lum >= lum_min)
            if msk_w.sum() >= 25:
                msk = msk_w
        if msk.sum() < 16:
            r_mat[i] = r_mat[i - 1] if i > 0 else 0.035
            cu_arr[i] = cu_arr[i - 1] if i > 0 else 0.0
            cv_arr[i] = cv_arr[i - 1] if i > 0 else 0.0
            continue
        pts_u = du[msk]
        pts_v = dv[msk]
        cu = 0.5 * (float(np.percentile(pts_u, 5)) + float(np.percentile(pts_u, 95)))
        cv = 0.5 * (float(np.percentile(pts_v, 5)) + float(np.percentile(pts_v, 95)))
        cu_arr[i] = cu
        cv_arr[i] = cv
        r_mat[i] = fit_section_fourier(
            np.column_stack([pts_u, pts_v]), cu, cv,
            n_harmonics=n_harmonics, symmetric_x=mirror_sym_u, pct=pct, max_r=max_r
        )

    cu_arr = smooth_series(cu_arr, passes=3)
    cv_arr = smooth_series(cv_arr, passes=3)
    for b in range(N_RING):
        r_mat[:, b] = smooth_series(r_mat[:, b], passes=3)

    thetas = np.linspace(0.0, 2.0 * math.pi, N_RING, endpoint=False)
    rings = []
    for i, t in enumerate(ts):
        sc = t * seg_len
        center = np.array(p0[:], dtype=np.float64) + ax_arr * sc + u_arr * cu_arr[i] + v_arr * cv_arr[i]
        us = r_mat[i] * np.sin(thetas)
        vs = -r_mat[i] * np.cos(thetas)
        ring = center[None, :] + us[:, None] * u_arr[None, :] + vs[:, None] * v_arr[None, :]
        rings.append(ring)
    return rings


def make_materials():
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

    new_bsdf("Mat_CeramicWhite", (0.78, 0.81, 0.85), roughness=0.42, metallic=0.03, coat=0.0)
    new_bsdf("Mat_ShellAccent", (0.68, 0.72, 0.76), roughness=0.45, metallic=0.04, coat=0.0)
    new_bsdf("Mat_TitaniumCap", (0.29, 0.31, 0.34), roughness=0.36, metallic=0.72, coat=0.0)
    new_bsdf("Mat_AnodizedGunmetal", (0.068, 0.075, 0.088), roughness=0.35, metallic=0.78, coat=0.0)
    new_bsdf("Mat_MatteRubber", (0.020, 0.022, 0.026), roughness=0.86, metallic=0.02, coat=0.0)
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


def finalize_object(bm, name, mat, subsurf=1, bevel_w=0.0, bevel_seg=2):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()

    if bevel_w > 0.0:
        bev = obj.modifiers.new("Bevel", "BEVEL")
        bev.width = bevel_w
        bev.segments = bevel_seg
        bev.limit_method = "ANGLE"
        bev.angle_limit = math.radians(38)
        bev.use_clamp_overlap = True

    if subsurf > 0:
        sub = obj.modifiers.new("Subsurf", "SUBSURF")
        sub.levels = subsurf
        sub.render_levels = subsurf
    return obj


def build_lofted_shell(name, rings_3d, mat, cap_bot=True, cap_top=True, end_bevel=0.0038, subsurf=1, mirror_x=False):
    """
    Build a clean closed manifold all-quad shell from a list of (M, 3) rings.
    Adds crisp injection-molded end chamfers + inset flat caps so edges look machined.
    """
    rings = [np.asarray(r, dtype=np.float64) for r in rings_3d]
    if mirror_x:
        # Mirror X and reverse ring index order to preserve clean orientation
        rings = [np.column_stack([-r[:, 0], r[:, 1], r[:, 2]])[::-1] for r in rings]

    m = len(rings[0])
    aug_rings = []

    if cap_bot and end_bevel > 0.0:
        r0 = rings[0]
        r1 = rings[1]
        c0 = r0.mean(axis=0)
        d0 = (r0 - r1)
        dn = np.linalg.norm(d0, axis=1, keepdims=True)
        d_dir = d0 / np.maximum(dn, 1e-6)
        avg_rad = float(np.mean(np.linalg.norm(r0 - c0, axis=1)))
        in_scale = max(0.76, 1.0 - end_bevel / max(avg_rad, 0.015))
        cap_inner = c0 + (r0 - c0) * (in_scale * 0.90) + d_dir * (end_bevel * 0.55)
        bevel_ring = c0 + (r0 - c0) * in_scale + d_dir * (end_bevel * 0.45)
        aug_rings.append(cap_inner)
        aug_rings.append(bevel_ring)
    aug_rings.extend(rings)
    if cap_top and end_bevel > 0.0:
        rt = rings[-1]
        rp = rings[-2]
        ct = rt.mean(axis=0)
        dt = (rt - rp)
        dn = np.linalg.norm(dt, axis=1, keepdims=True)
        d_dir = dt / np.maximum(dn, 1e-6)
        avg_rad = float(np.mean(np.linalg.norm(rt - ct, axis=1)))
        in_scale = max(0.76, 1.0 - end_bevel / max(avg_rad, 0.015))
        bevel_ring = ct + (rt - ct) * in_scale + d_dir * (end_bevel * 0.45)
        cap_inner = ct + (rt - ct) * (in_scale * 0.90) + d_dir * (end_bevel * 0.55)
        aug_rings.append(bevel_ring)
        aug_rings.append(cap_inner)

    bm = bmesh.new()
    v_rings = []
    for ring in aug_rings:
        v_rings.append([bm.verts.new(Vector((float(p[0]), float(p[1]), float(p[2])))) for p in ring])

    for i in range(len(v_rings) - 1):
        ra, rb = v_rings[i], v_rings[i + 1]
        for j in range(m):
            jn = (j + 1) % m
            bm.faces.new((ra[j], ra[jn], rb[jn], rb[j]))

    if cap_bot:
        cb = aug_rings[0].mean(axis=0)
        vb = bm.verts.new(Vector((float(cb[0]), float(cb[1]), float(cb[2]))))
        r_b = v_rings[0]
        for j in range(m):
            jn = (j + 1) % m
            bm.faces.new((vb, r_b[jn], r_b[j]))

    if cap_top:
        ct = aug_rings[-1].mean(axis=0)
        vt = bm.verts.new(Vector((float(ct[0]), float(ct[1]), float(ct[2]))))
        r_t = v_rings[-1]
        for j in range(m):
            jn = (j + 1) % m
            bm.faces.new((vt, r_t[j], r_t[jn]))

    return finalize_object(bm, name, mat, subsurf=subsurf)


def add_cylinder(name, center, radius, depth, axis, mat, segs=36, bevel_w=0.002):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=radius, depth=depth
    )
    ax = Vector(axis).normalized()
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(ax)
    mat_x = Matrix.Translation(Vector(center)) @ quat.to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=mat_x, verts=bm.verts)
    return finalize_object(bm, name, mat, subsurf=0, bevel_w=bevel_w, bevel_seg=3)


def add_sphere(name, center, scale_xyz, mat, segs=32, rings=20, rot_euler=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    from mathutils import Euler
    mat_x = (
        Matrix.Translation(Vector(center))
        @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((scale_xyz[0], scale_xyz[1], scale_xyz[2], 1.0))
    )
    bmesh.ops.transform(bm, matrix=mat_x, verts=bm.verts)
    return finalize_object(bm, name, mat, subsurf=0)


def add_capsule_between(name, p0, p1, r0, r1, mat, segs=24, bevel_w=0.0015):
    v0, v1 = Vector(p0), Vector(p1)
    d = v1 - v0
    length = max(d.length, 1e-4)
    mid = (v0 + v1) * 0.5
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r0, radius2=r1, depth=length
    )
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(d.normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation(mid) @ quat.to_matrix().to_4x4(), verts=bm.verts)
    return finalize_object(bm, name, mat, subsurf=1, bevel_w=bevel_w, bevel_seg=2)


def raycast_front_part(target_obj, x, z, y_start=-0.38):
    bpy.context.view_layer.update()
    hit, loc, norm, _ = target_obj.ray_cast(Vector((x, y_start, z)), Vector((0.0, 1.0, 0.0)))
    if not hit:
        return None, None
    if norm.y > 0.0:
        norm = -norm
    return loc, norm.normalized()


def create_conformed_insert(target_obj, name, mat, boundary_fn, front_offset=0.0012, back_depth=0.0020, n_seg=48, rings=4, from_back=False):
    def rc(x, z):
        y_start = 0.38 if from_back else -0.38
        dir_y = -1.0 if from_back else 1.0
        hit, loc, norm, _ = target_obj.ray_cast(Vector((x, y_start, z)), Vector((0.0, dir_y, 0.0)))
        if not hit:
            raise RuntimeError(f"Raycast missed {target_obj.name} for {name} at x={x:.4f}, z={z:.4f}")
        if (from_back and norm.y < 0.0) or (not from_back and norm.y > 0.0):
            norm = -norm
        return loc, norm.normalized()

    pts = [boundary_fn(2.0 * math.pi * i / n_seg) for i in range(n_seg)]
    cx = sum(p[0] for p in pts) / n_seg
    cz = sum(p[1] for p in pts) / n_seg

    bm = bmesh.new()
    loc_c, norm_c = rc(cx, cz)
    v_center = bm.verts.new(loc_c + norm_c * (front_offset * 1.12))

    ring_verts_front = []
    for ri in range(1, rings + 1):
        t = float(ri) / float(rings)
        edge_lift = front_offset * (1.0 - 0.55 * (t ** 3))
        rv = []
        for (px, pz) in pts:
            x = cx + (px - cx) * t
            z = cz + (pz - cz) * t
            loc, norm = rc(x, z)
            rv.append(bm.verts.new(loc + norm * edge_lift))
        ring_verts_front.append(rv)

    ring_back = []
    for (px, pz) in pts:
        loc, norm = rc(px, pz)
        ring_back.append(bm.verts.new(loc - norm * back_depth))

    r0 = ring_verts_front[0]
    for i in range(n_seg):
        j = (i + 1) % n_seg
        bm.faces.new((v_center, r0[j], r0[i]))

    for ri in range(rings - 1):
        ra, rb = ring_verts_front[ri], ring_verts_front[ri + 1]
        for i in range(n_seg):
            j = (i + 1) % n_seg
            bm.faces.new((ra[i], ra[j], rb[j], rb[i]))

    ro = ring_verts_front[-1]
    for i in range(n_seg):
        j = (i + 1) % n_seg
        bm.faces.new((ro[i], ro[j], ring_back[j], ring_back[i]))

    bm.faces.new(list(reversed(ring_back)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    # Ensure normal faces outward toward camera
    expected_sign = 1.0 if from_back else -1.0
    front_ny = [f.normal.y for f in bm.faces if (f.calc_center_median().y > loc_c.y - 0.0002 if from_back else f.calc_center_median().y < loc_c.y + 0.0002)]
    if front_ny and (sum(front_ny) / len(front_ny)) * expected_sign < 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.normal_update()

    return finalize_object(bm, name, mat, subsurf=0)


# ---------------------------------------------------------------------------
# Stage 2: Build Full Reverse-Engineered Humanoid Robot Assembly
# ---------------------------------------------------------------------------

def build_head_and_neck(co, lum, mats):
    # Sleek slightly-ovoid helmet measured from 500k head (Z: 1.500..1.760, X: +/-0.108, Y: -0.133..+0.136)
    head_pts = co[co[:, 2] > 1.495]
    z_levels = np.linspace(1.508, 1.750, 15)
    cy_base = 0.004
    r_mat = np.zeros((len(z_levels), N_RING), dtype=np.float64)
    cy_arr = np.zeros(len(z_levels), dtype=np.float64)

    for i, zv in enumerate(z_levels):
        msk = np.abs(head_pts[:, 2] - zv) < 0.011
        pts_s = head_pts[msk]
        if len(pts_s) < 20:
            r_mat[i] = r_mat[i - 1] if i > 0 else 0.06
            cy_arr[i] = cy_base
            continue
        cy_i = 0.5 * (float(np.percentile(pts_s[:, 1], 4)) + float(np.percentile(pts_s[:, 1], 96)))
        cy_arr[i] = cy_i
        r_mat[i] = fit_section_fourier(pts_s[:, :2], 0.0, cy_i, n_harmonics=3, symmetric_x=True, pct=88.0, max_r=0.145)

    # Smooth crown nicely to match turnaround ovoid silhouette
    cy_arr = smooth_series(cy_arr, passes=3)
    for b in range(N_RING):
        r_mat[:, b] = smooth_series(r_mat[:, b], passes=3)

    # Taper top crown cleanly into closed dome (avoid flat mushroom top!)
    rings = [ring_2d_to_3d_z(r_mat[i], 0.0, cy_arr[i], z_levels[i]) for i in range(len(z_levels))]
    # Extra rounded dome cap rings
    r_top = r_mat[-1]
    c_top = cy_arr[-1]
    for f, dz in ((0.80, 0.009), (0.50, 0.015), (0.20, 0.0185)):
        rings.append(ring_2d_to_3d_z(r_top * f, 0.0, c_top, z_levels[-1] + dz))
    # Chin underside tuck
    r_bot = r_mat[0]
    c_bot = cy_arr[0]
    rings.insert(0, ring_2d_to_3d_z(r_bot * 0.72, 0.0, c_bot + 0.012, z_levels[0] - 0.008))

    # Build white helmet outer shell
    helmet_obj = build_lofted_shell("Head_Helmet", rings, mats["Mat_CeramicWhite"], cap_bot=True, cap_top=True, end_bevel=0.003, subsurf=2)

    # Pure G-infinity single-piece convex optical visor shield nestled flush onto front face!
    v_cx, v_cz = 0.0, 1.608
    visor_bm = bmesh.new()
    u_seg, v_seg = 48, 28
    # Classic smooth ovoid shield matching turnaround (no widow's peak!)
    rx_max = 0.080
    rz_max = 0.088
    bpy.context.view_layer.update()
    hit_c, loc_c, _, _ = helmet_obj.ray_cast(Vector((0.0, -0.35, 1.610)), Vector((0.0, 1.0, 0.0)))
    y_front_c = loc_c.y if hit_c else -0.126
    y_glass_apex = y_front_c - 0.0110  # pure symmetrical oval clearing BOTH brow and chin cleanly!
    y_center = y_front_c + 0.082

    rings_v = []
    v_ctr = visor_bm.verts.new(Vector((0.0, y_glass_apex, v_cz)))
    for ri in range(1, v_seg + 1):
        t = float(ri) / float(v_seg)
        rv = []
        for ui in range(u_seg):
            th = 2.0 * math.pi * ui / u_seg
            ct, st = math.cos(th), math.sin(th)
            # Clean gentle egg-oval: fuller upper brow, softly tapered chin
            width_mod = 1.0 + 0.05 * st - 0.03 * (st * st)
            x = ct * rx_max * width_mod * t
            z = v_cz + st * rz_max * t
            r2 = min(1.0, (x / 0.104) ** 2 + ((z - v_cz) / 0.122) ** 2)
            y_surf = y_center - math.sqrt(max(0.06, 1.0 - r2)) * (y_center - y_glass_apex)
            # Subtle backward tuck only at very outermost rim hidden inside bezel
            if ri == v_seg:
                y_surf += 0.015
            elif ri == v_seg - 1:
                y_surf += 0.003
            rv.append(visor_bm.verts.new(Vector((x, y_surf, z))))
        rings_v.append(rv)

    for ui in range(u_seg):
        un = (ui + 1) % u_seg
        visor_bm.faces.new((v_ctr, rings_v[0][un], rings_v[0][ui]))
    for ri in range(v_seg - 1):
        ra, rb = rings_v[ri], rings_v[ri + 1]
        for ui in range(u_seg):
            un = (ui + 1) % u_seg
            visor_bm.faces.new((ra[ui], ra[un], rb[un], rb[ui]))
    vb_ctr = visor_bm.verts.new(Vector((0.0, y_center - 0.008, v_cz)))
    ro = rings_v[-1]
    for ui in range(u_seg):
        un = (ui + 1) % u_seg
        visor_bm.faces.new((vb_ctr, ro[ui], ro[un]))

    visor_obj = finalize_object(visor_bm, "Head_VisorGlass", mats["Mat_VisorGlass"], subsurf=1)

    # Flush ceramic-white helmet bezel collar framing the smooth oval optical visor shield!
    bezel_bm = bmesh.new()
    b_seg = 64
    outer_r, inner_r = 1.065, 0.962
    ring_out_f, ring_in_f, ring_out_b, ring_in_b = [], [], [], []
    for ui in range(b_seg):
        th = 2.0 * math.pi * ui / b_seg
        ct, st = math.cos(th), math.sin(th)
        wmod = 1.0 + 0.05 * st - 0.03 * (st * st)
        for t, y_off, tgt in (
            (outer_r, 0.014, ring_out_b),
            (outer_r, -0.001, ring_out_f),
            (inner_r, -0.0015, ring_in_f),
            (inner_r, 0.011, ring_in_b),
        ):
            x = ct * rx_max * wmod * t
            z = v_cz + st * rz_max * t
            r2 = min(1.0, (x / 0.104) ** 2 + ((z - v_cz) / 0.122) ** 2)
            y_surf = y_center - math.sqrt(max(0.06, 1.0 - r2)) * (y_center - y_glass_apex) + y_off
            tgt.append(bezel_bm.verts.new(Vector((x, y_surf, z))))
    for ui in range(b_seg):
        un = (ui + 1) % b_seg
        bezel_bm.faces.new((ring_out_b[ui], ring_out_b[un], ring_out_f[un], ring_out_f[ui]))
        bezel_bm.faces.new((ring_out_f[ui], ring_out_f[un], ring_in_f[un], ring_in_f[ui]))
        bezel_bm.faces.new((ring_in_f[ui], ring_in_f[un], ring_in_b[un], ring_in_b[ui]))
        bezel_bm.faces.new((ring_in_b[ui], ring_in_b[un], ring_out_b[un], ring_out_b[ui]))
    finalize_object(bezel_bm, "Head_VisorBezel", mats["Mat_CeramicWhite"], subsurf=1)

    # Wait for scene update & conform glowing cyan almond eyes + forehead camera onto optical visor!
    bpy.context.view_layer.update()
    for side_label, sgn in (("L", -1.0), ("R", 1.0)):
        cx = sgn * 0.0435
        cz = 1.610
        rx, rz = 0.0205, 0.0108
        tilt = math.radians(12.0)

        def almond_fn(theta, _cx=cx, _cz=cz, _sgn=sgn, _rx=rx, _rz=rz, _tilt=tilt):
            u0 = math.cos(theta) * _rx
            v0 = math.sin(theta) * _rz
            taper = 1.0 + 0.18 * math.cos(theta) - 0.12 * (math.cos(theta) ** 2)
            v0 *= max(0.56, taper)
            ca, sa = math.cos(_tilt), math.sin(_tilt)
            ur = u0 * ca - v0 * sa
            vr = u0 * sa + v0 * ca
            return (_cx + _sgn * ur, _cz + vr)

        create_conformed_insert(visor_obj, f"Head_Eye_{side_label}", mats["Mat_CyanLED"], almond_fn, front_offset=0.0014, back_depth=0.0022)

    # Forehead optical micro-camera (cleanly visible inside the rounded upper visor!)
    create_conformed_insert(
        visor_obj, "Head_ForeheadCam_Bezel", mats["Mat_TitaniumCap"],
        lambda th: (math.cos(th) * 0.0074, 1.668 + math.sin(th) * 0.0074),
        front_offset=0.0009, back_depth=0.0020, n_seg=36, rings=2
    )
    create_conformed_insert(
        visor_obj, "Head_ForeheadCam_Lens", mats["Mat_VisorGlass"],
        lambda th: (math.cos(th) * 0.0046, 1.668 + math.sin(th) * 0.0046),
        front_offset=0.0015, back_depth=0.0016, n_seg=36, rings=3
    )

    # Side sculpted concentric titanium ear hubs seated flush onto helmet sides
    for side_label, sgn in (("L", -1.0), ("R", 1.0)):
        add_cylinder(f"Head_EarRing_{side_label}", (sgn * 0.095, 0.008, 1.608), 0.041, 0.022, (sgn, 0.0, 0.0), mats["Mat_AnodizedGunmetal"], segs=40, bevel_w=0.002)
        add_cylinder(f"Head_EarCap_{side_label}", (sgn * 0.102, 0.008, 1.608), 0.035, 0.016, (sgn, 0.0, 0.0), mats["Mat_TitaniumCap"], segs=40, bevel_w=0.0025)
        add_cylinder(f"Head_EarBezel_{side_label}", (sgn * 0.106, 0.008, 1.608), 0.025, 0.012, (sgn, 0.0, 0.0), mats["Mat_ShellAccent"], segs=36, bevel_w=0.002)

    # Articulated 3-segment neck + side dampers + tucked occipital bridge
    add_cylinder("Neck_Core", (0.0, 0.014, 1.486), 0.046, 0.092, (0.0, -0.05, 1.0), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.002)
    for idx, (zn, rn, hn) in enumerate([(1.460, 0.056, 0.020), (1.484, 0.052, 0.020), (1.508, 0.050, 0.020)]):
        add_cylinder(f"Neck_Collar_{idx}", (0.0, 0.010 + idx * 0.003, zn), rn, hn, (0.0, -0.08, 1.0), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.0025)
    for sgn, lbl in ((-1.0, "L"), (1.0, "R")):
        add_capsule_between(f"Neck_Piston_{lbl}", (sgn * 0.045, 0.004, 1.450), (sgn * 0.039, 0.012, 1.522), 0.010, 0.009, mats["Mat_TitaniumCap"], segs=20)
    # Tucked dark occipital base bridging smoothly under helmet back (no sticking-out bun!)
    add_sphere("Head_Occipital", (0.0, 0.046, 1.514), (0.058, 0.038, 0.026), mats["Mat_AnodizedGunmetal"], segs=28, rings=16)


def build_torso(co, lum, mats):
    # Reverse-engineer clean symmetric V-taper chest/back shell from 500k torso points
    z_levels = np.linspace(1.142, 1.456, 18)
    r_mat = np.zeros((len(z_levels), N_RING), dtype=np.float64)
    cy_arr = np.zeros(len(z_levels), dtype=np.float64)

    for i, zv in enumerate(z_levels):
        t = (zv - 1.142) / (1.456 - 1.142)
        # Exclude arms strictly by tapered torso lateral envelope
        x_lim = 0.148 + 0.040 * math.sin(min(1.0, t * 1.12) * math.pi * 0.85)
        if zv > 1.410:
            x_lim = min(x_lim, 0.168 - (zv - 1.410) * 1.05)
        msk = (np.abs(co[:, 2] - zv) < 0.012) & (np.abs(co[:, 0]) < x_lim)
        msk_w = msk & (lum > 0.45)
        pts_s = co[msk_w if msk_w.sum() >= 30 else msk]
        if len(pts_s) < 16:
            r_mat[i] = r_mat[i - 1] if i > 0 else 0.11
            cy_arr[i] = cy_arr[i - 1] if i > 0 else 0.02
            continue
        cy_i = 0.5 * (float(np.percentile(pts_s[:, 1], 4)) + float(np.percentile(pts_s[:, 1], 96)))
        cy_arr[i] = cy_i
        r_mat[i] = fit_section_fourier(pts_s[:, :2], 0.0, cy_i, n_harmonics=4, symmetric_x=True, pct=84.0, max_r=0.22)

    cy_arr = smooth_series(cy_arr, passes=3)
    for b in range(N_RING):
        r_mat[:, b] = smooth_series(r_mat[:, b], passes=3)

    # Gently pull extreme lateral peaks at armhole height inward so shoulder sockets nest cleanly
    rings = []
    thetas = np.linspace(0.0, 2.0 * math.pi, N_RING, endpoint=False)
    for i, zv in enumerate(z_levels):
        # Smooth V-chest forward curve
        ring = ring_2d_to_3d_z(r_mat[i], 0.0, cy_arr[i], zv)
        # Keep sides crisp & slightly narrower inside armhole zone (Z=1.30..1.43)
        if 1.29 <= zv <= 1.44:
            lat_blend = math.sin(min(1.0, (zv - 1.29) / 0.15) * math.pi)
            max_x = 0.172 - 0.012 * lat_blend
            ring[:, 0] = np.clip(ring[:, 0], -max_x, max_x)
        rings.append(ring)

    # Top shoulder trapezius bevel closing smoothly toward neck collar
    r_top = rings[-1]
    c_top = r_top.mean(axis=0)
    rings.append(c_top + (r_top - c_top) * np.array([0.78, 0.80, 1.0]) + np.array([0.0, 0.0, 0.010]))
    # Bottom lower pectoral tuck
    r_bot = rings[0]
    c_bot = r_bot.mean(axis=0)
    rings.insert(0, c_bot + (r_bot - c_bot) * np.array([0.92, 0.90, 1.0]) + np.array([0.0, 0.0, -0.008]))

    torso_obj = build_lofted_shell("Torso_ChestShell", rings, mats["Mat_CeramicWhite"], cap_bot=True, cap_top=True, end_bevel=0.004, subsurf=2)

    # Recessed metallic neck collar ring
    add_cylinder("Torso_NeckCollarOuter", (0.0, 0.022, 1.454), 0.080, 0.024, (0.0, -0.10, 1.0), mats["Mat_TitaniumCap"], segs=44, bevel_w=0.003)
    add_cylinder("Torso_NeckCollarInner", (0.0, 0.018, 1.458), 0.064, 0.026, (0.0, -0.10, 1.0), mats["Mat_AnodizedGunmetal"], segs=40, bevel_w=0.002)

    # Armhole recessed socket collars (compact, zero protruding toy peg!)
    for sgn, lbl in ((-1.0, "L"), (1.0, "R")):
        add_cylinder(f"Torso_ArmSocket_{lbl}", (sgn * 0.168, 0.044, 1.370), 0.064, 0.046, (sgn * 0.98, 0.04, 0.14), mats["Mat_AnodizedGunmetal"], segs=40, bevel_w=0.003)

    # Flush conformed Chest Cyan Status LED pill + thin dark bezel
    bpy.context.view_layer.update()

    def make_pill_fn(cx, cz, hw, hh, p=3.2):
        def fn(th):
            ct, st = math.cos(th), math.sin(th)
            return (cx + math.copysign(abs(ct) ** (2.0 / p), ct) * hw, cz + math.copysign(abs(st) ** (2.0 / p), st) * hh)
        return fn

    create_conformed_insert(torso_obj, "Torso_ChestLED_Bezel", mats["Mat_AnodizedGunmetal"], make_pill_fn(0.0, 1.304, 0.027, 0.0055), front_offset=0.0006, back_depth=0.0022, n_seg=48, rings=2)
    create_conformed_insert(torso_obj, "Torso_ChestLED_Core", mats["Mat_CyanLED"], make_pill_fn(0.0, 1.304, 0.024, 0.0038), front_offset=0.0014, back_depth=0.0018, n_seg=48, rings=3)

    # Flush conformed Back Scapula Spine Plate + crisp continuous dark seam border
    create_conformed_insert(
        torso_obj, "Torso_BackSeam", mats["Mat_AnodizedGunmetal"],
        make_pill_fn(0.0, 1.305, 0.036, 0.094, p=4.0),
        front_offset=0.0014, back_depth=0.0030, n_seg=56, rings=2, from_back=True
    )
    create_conformed_insert(
        torso_obj, "Torso_BackPlate", mats["Mat_CeramicWhite"],
        make_pill_fn(0.0, 1.305, 0.032, 0.090, p=4.0),
        front_offset=0.0028, back_depth=0.0024, n_seg=56, rings=3, from_back=True
    )
    return torso_obj


def build_waist_and_pelvis(co, lum, mats):
    # 3-Tier Interlocking Athletic Waist (tucked cleanly under chest lip, zero funnel flare!)
    waist_tiers = [
        (1.000, 1.044, 1.00),
        (1.046, 1.092, 0.98),
        (1.094, 1.144, 0.96),
    ]
    waist_objs = []
    for idx, (z0, z1, flare) in enumerate(waist_tiers):
        zs = np.linspace(z0, z1, 4)
        rings = []
        for zv in zs:
            msk = (np.abs(co[:, 2] - zv) < 0.010) & (np.abs(co[:, 0]) < 0.145)
            pts_s = co[msk]
            cy_i = 0.5 * (float(np.percentile(pts_s[:, 1], 5)) + float(np.percentile(pts_s[:, 1], 95))) if len(pts_s) > 20 else 0.004
            r = fit_section_fourier(pts_s[:, :2], 0.0, cy_i, n_harmonics=3, symmetric_x=True, pct=84.0, max_r=0.155)
            step_scale = 0.96 if zv == z0 else (1.02 if zv == z1 else 1.0)
            rings.append(ring_2d_to_3d_z(r * step_scale * flare, 0.0, cy_i, zv))
        for ring in rings:
            ang = np.arctan2(ring[:, 0], -(ring[:, 1] - 0.004))
            ring[:, 2] -= 0.008 * np.maximum(0.0, np.cos(ang)) ** 2
        wobj = build_lofted_shell(f"Waist_Tier_{idx}", rings, mats["Mat_AnodizedGunmetal"], cap_bot=True, cap_top=True, end_bevel=0.0032, subsurf=1)
        waist_objs.append(wobj)

    # Inner dark waist spine column (seals shadow gaps cleanly between tiers)
    add_cylinder("Waist_InnerCore", (0.0, 0.004, 1.072), 0.095, 0.152, (0.0, 0.0, 1.0), mats["Mat_MatteRubber"], segs=36, bevel_w=0.0)
    # Sleek conformed horizontal titanium trim ribs (replaces snowman round buttons!)
    bpy.context.view_layer.update()

    def make_rect_pill(cx, cz, hw, hh, p=5.0):
        def fn(th):
            ct, st = math.cos(th), math.sin(th)
            return (cx + math.copysign(abs(ct) ** (2.0 / p), ct) * hw, cz + math.copysign(abs(st) ** (2.0 / p), st) * hh)
        return fn

    for idx, zc in enumerate((1.018, 1.064, 1.112)):
        create_conformed_insert(waist_objs[idx], f"Waist_FrontPlate_{idx}", mats["Mat_TitaniumCap"], make_rect_pill(0.0, zc - 0.004, 0.028, 0.008, p=5.0), front_offset=0.0014, back_depth=0.0022, n_seg=40, rings=2)
        create_conformed_insert(waist_objs[idx], f"Waist_BackPlate_{idx}", mats["Mat_TitaniumCap"], make_rect_pill(0.0, zc, 0.026, 0.008, p=5.0), front_offset=0.0016, back_depth=0.0022, n_seg=40, rings=2, from_back=True)

    # Sculpted Armored-Shorts Pelvis (Z=0.840..1.004) with rounded athletic hip arches!
    z_levels = np.linspace(0.844, 1.002, 12)
    r_mat = np.zeros((len(z_levels), N_RING), dtype=np.float64)
    cy_arr = np.zeros(len(z_levels), dtype=np.float64)
    for i, zv in enumerate(z_levels):
        msk = (np.abs(co[:, 2] - zv) < 0.011) & (np.abs(co[:, 0]) < 0.168)
        msk_w = msk & (lum > 0.45)
        pts_s = co[msk_w if msk_w.sum() >= 25 else msk]
        if len(pts_s) < 15:
            r_mat[i] = r_mat[i - 1] if i > 0 else 0.105
            cy_arr[i] = cy_arr[i - 1] if i > 0 else 0.012
            continue
        cy_i = 0.5 * (float(np.percentile(pts_s[:, 1], 5)) + float(np.percentile(pts_s[:, 1], 95)))
        cy_arr[i] = cy_i
        r_mat[i] = fit_section_fourier(pts_s[:, :2], 0.0, cy_i, n_harmonics=3, symmetric_x=True, pct=84.0, max_r=0.175)

    cy_arr = smooth_series(cy_arr, passes=3)
    for b in range(N_RING):
        r_mat[:, b] = smooth_series(r_mat[:, b], passes=3)

    thetas = np.linspace(0.0, 2.0 * math.pi, N_RING, endpoint=False)
    pelvis_rings = []
    for i, zv in enumerate(z_levels):
        t = float(i) / float(len(z_levels) - 1)
        lat_factor = np.abs(np.sin(thetas)) ** 1.45
        # Fuller athletic front/crotch width (no skinny cone/bikini triangle!)
        width_scale = np.where(np.abs(np.sin(thetas)) > 0.18, 0.72 + 0.30 * (t ** 0.75), 1.02)
        r_mod = r_mat[i] * width_scale
        ring = ring_2d_to_3d_z(r_mod, 0.0, cy_arr[i], zv)
        # Smooth tailored hip arch hugging pelvis & hips
        z_lift = (1.0 - t) ** 1.25 * 0.074 * lat_factor
        ring[:, 2] += z_lift
        pelvis_rings.append(ring)

    build_lofted_shell("Pelvis_ArmorShell", pelvis_rings, mats["Mat_CeramicWhite"], cap_bot=True, cap_top=True, end_bevel=0.0045, subsurf=2)

    # Recessed dark hip axle housing & ball-socket joints tucked tightly inside rounded hip arches!
    add_cylinder("Pelvis_HipAxle", (0.0, 0.008, 0.878), 0.044, 0.236, (1.0, 0.0, 0.0), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.002)
    for sgn, lbl in ((-1.0, "L"), (1.0, "R")):
        add_sphere(f"Hip_Socket_{lbl}", (sgn * 0.110, 0.008, 0.876), (0.056, 0.058, 0.060), mats["Mat_AnodizedGunmetal"], segs=32, rings=20)
        add_cylinder(f"Hip_Collar_{lbl}", (sgn * 0.126, 0.008, 0.874), 0.048, 0.036, (sgn * 0.90, 0.0, -0.42), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.002)
        # Flush outer titanium hip cap disc nested smoothly on outer thigh crest
        add_cylinder(f"Hip_OuterCap_{lbl}", (sgn * 0.184, 0.008, 0.836), 0.034, 0.016, (sgn, 0.0, 0.0), mats["Mat_TitaniumCap"], segs=36, bevel_w=0.0025)
        add_cylinder(f"Hip_OuterBezel_{lbl}", (sgn * 0.187, 0.008, 0.836), 0.025, 0.014, (sgn, 0.0, 0.0), mats["Mat_ShellAccent"], segs=32, bevel_w=0.002)


def build_arms_and_hands(co, lum, mats):
    # Measure strictly from right arm (+X), mirror symmetrically to left (-X)!
    p_shoulder = Vector((0.226, 0.046, 1.370))
    p_elbow = Vector((0.326, 0.054, 1.116))
    p_wrist = Vector((0.394, -0.008, 0.902))

    arm_pts = co[co[:, 0] > 0.165]

    # Deltoid Shoulder Domes + sculpted upper titanium shoulder caps
    for sgn, lbl in ((1.0, "R"), (-1.0, "L")):
        sx = sgn * p_shoulder.x
        # Compact white shoulder armor sphere-dome seated directly into gunmetal armhole socket
        add_sphere(f"Shoulder_Dome_{lbl}", (sx, p_shoulder.y, p_shoulder.z), (0.064, 0.066, 0.066), mats["Mat_CeramicWhite"], segs=36, rings=22)
        # Outer subtle titanium deltoid cap disc
        add_cylinder(f"Shoulder_CapRing_{lbl}", (sgn * 0.278, p_shoulder.y, p_shoulder.z - 0.002), 0.036, 0.020, (sgn, 0.0, -0.10), mats["Mat_ShellAccent"], segs=36, bevel_w=0.002)
        # Upper gunmetal deltoid hinge strip (matches turnaround top-shoulder curve)
        add_sphere(f"Shoulder_TopAccent_{lbl}", (sgn * 0.214, p_shoulder.y, p_shoulder.z + 0.018), (0.052, 0.048, 0.042), mats["Mat_TitaniumCap"], segs=28, rings=16)

    # Upper Arm (fitted along shoulder->elbow bone axis, split cleanly at mid-bicep with real gap!)
    ua_upper = fit_bone_loft(arm_pts, p_shoulder, p_elbow, n_slices=7, max_r=0.072, n_harmonics=3, pct=84.0, t_min=0.06, t_max=0.49, lum=lum[co[:, 0] > 0.165], lum_min=0.48)
    ua_lower = fit_bone_loft(arm_pts, p_shoulder, p_elbow, n_slices=7, max_r=0.068, n_harmonics=3, pct=84.0, t_min=0.515, t_max=0.88, lum=lum[co[:, 0] > 0.165], lum_min=0.48)
    # Recessed dark inner sleeve bridging the mid-bicep physical seam
    p_mid_a = p_shoulder.lerp(p_elbow, 0.45)
    p_mid_b = p_shoulder.lerp(p_elbow, 0.56)

    for lbl, mir, sgn in (("R", False, 1.0), ("L", True, -1.0)):
        build_lofted_shell(f"UpperArm_A_{lbl}", ua_upper, mats["Mat_CeramicWhite"], end_bevel=0.0028, subsurf=2, mirror_x=mir)
        build_lofted_shell(f"UpperArm_B_{lbl}", ua_lower, mats["Mat_CeramicWhite"], end_bevel=0.0028, subsurf=2, mirror_x=mir)
        add_capsule_between(
            f"UpperArm_SeamSleeve_{lbl}",
            (sgn * p_mid_a.x, p_mid_a.y, p_mid_a.z),
            (sgn * p_mid_b.x, p_mid_b.y, p_mid_b.z),
            0.036, 0.035, mats["Mat_AnodizedGunmetal"], segs=28, bevel_w=0.0
        )

    # Twin-Clevis Mechanical Elbow Joint
    for sgn, lbl in ((1.0, "R"), (-1.0, "L")):
        ex, ey, ez = sgn * p_elbow.x, p_elbow.y, p_elbow.z
        add_cylinder(f"Elbow_Drum_{lbl}", (ex, ey, ez), 0.036, 0.072, (sgn * 0.94, 0.12, 0.30), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.0025)
        add_cylinder(f"Elbow_CapOut_{lbl}", (ex + sgn * 0.036, ey + 0.004, ez + 0.011), 0.029, 0.014, (sgn * 0.94, 0.12, 0.30), mats["Mat_TitaniumCap"], segs=36, bevel_w=0.002)
        add_cylinder(f"Elbow_CapIn_{lbl}", (ex - sgn * 0.036, ey - 0.004, ez - 0.011), 0.027, 0.014, (sgn * 0.94, 0.12, 0.30), mats["Mat_TitaniumCap"], segs=36, bevel_w=0.002)

    # Aerodynamic Tapered Forearm (sleeker, sculpted wrap from elbow to wrist)
    fa_rings = fit_bone_loft(arm_pts, p_elbow, p_wrist, n_slices=10, max_r=0.058, n_harmonics=3, pct=82.0, t_min=0.09, t_max=0.92, lum=lum[co[:, 0] > 0.165], lum_min=0.48)
    for lbl, mir in (("R", False), ("L", True)):
        build_lofted_shell(f"Forearm_{lbl}", fa_rings, mats["Mat_CeramicWhite"], end_bevel=0.0045, subsurf=2, mirror_x=mir)

    # Wrist collar + Articulated 5-Finger Mechanical Hand (natural curved A-pose)
    for sgn, lbl in ((1.0, "R"), (-1.0, "L")):
        wx, wy, wz = sgn * p_wrist.x, p_wrist.y, p_wrist.z
        add_cylinder(f"Wrist_Collar_{lbl}", (wx, wy, wz), 0.025, 0.028, (sgn * 0.25, -0.25, -0.94), mats["Mat_AnodizedGunmetal"], segs=28, bevel_w=0.002)
        add_sphere(f"Wrist_Ball_{lbl}", (wx + sgn * 0.004, wy - 0.005, wz - 0.014), (0.022, 0.020, 0.020), mats["Mat_AnodizedGunmetal"], segs=24, rings=16)

        # Palm (white ceramic back plate + dark mechanical palm core)
        palm_c = Vector((wx + sgn * 0.008, wy - 0.012, wz - 0.052))
        add_sphere(f"Hand_PalmBack_{lbl}", palm_c + Vector((sgn * 0.005, 0.0, 0.0)), (0.017, 0.036, 0.040), mats["Mat_CeramicWhite"], segs=24, rings=16, rot_euler=(0.14, -sgn * 0.24, sgn * 0.08))
        add_sphere(f"Hand_PalmCore_{lbl}", palm_c + Vector((-sgn * 0.004, -0.002, -0.002)), (0.014, 0.033, 0.036), mats["Mat_AnodizedGunmetal"], segs=24, rings=16, rot_euler=(0.14, -sgn * 0.24, sgn * 0.08))

        # 4 articulated fingers (index, middle, ring, pinky) with 3 phalanges + dark knuckle pins
        finger_specs = [
            # (name, y_off, z_off, lengths, base_r, curl_in)
            ("Index", -0.027, -0.036, (0.028, 0.022, 0.017), 0.0072, 0.16),
            ("Middle", -0.009, -0.039, (0.031, 0.024, 0.018), 0.0075, 0.20),
            ("Ring", 0.009, -0.037, (0.028, 0.022, 0.017), 0.0070, 0.24),
            ("Pinky", 0.025, -0.031, (0.023, 0.018, 0.014), 0.0062, 0.28),
        ]
        for fname, y_off, z_off, lens, r0, curl0 in finger_specs:
            cur = palm_c + Vector((sgn * 0.004, y_off, z_off))
            for pi, seg_l in enumerate(lens):
                ang_in = curl0 + pi * 0.28  # gentle inward curve toward thigh
                # Direction vector pointing down (-Z) and curving inward (-sgn*X)
                d = Vector((-sgn * math.sin(ang_in), -0.10, -math.cos(ang_in))).normalized()
                nxt = cur + d * seg_l
                add_sphere(f"Hand_{fname}Knuckle_{pi}_{lbl}", cur, (r0 * 0.92, r0 * 0.92, r0 * 0.92), mats["Mat_AnodizedGunmetal"], segs=12, rings=8)
                add_capsule_between(f"Hand_{fname}Seg_{pi}_{lbl}", cur + d * 0.003, nxt - d * 0.002, r0 * (1.0 - pi * 0.14), r0 * (0.86 - pi * 0.14), mats["Mat_CeramicWhite"], segs=12, bevel_w=0.0)
                cur = nxt

        # Opposable thumb
        t_cur = palm_c + Vector((-sgn * 0.005, -0.030, -0.004))
        for pi, (seg_l, dir_v, tr) in enumerate([
            (0.026, Vector((-sgn * 0.35, -0.58, -0.73)), 0.0082),
            (0.022, Vector((-sgn * 0.45, -0.45, -0.77)), 0.0070),
        ]):
            d = dir_v.normalized()
            t_nxt = t_cur + d * seg_l
            add_sphere(f"Hand_ThumbKnuckle_{pi}_{lbl}", t_cur, (tr * 0.9, tr * 0.9, tr * 0.9), mats["Mat_AnodizedGunmetal"], segs=12, rings=8)
            add_capsule_between(f"Hand_ThumbSeg_{pi}_{lbl}", t_cur, t_nxt, tr, tr * 0.85, mats["Mat_CeramicWhite"], segs=12, bevel_w=0.0)
            t_cur = t_nxt


def build_legs_and_boots(co, lum, mats):
    # Strictly sample right leg (x > 0.025, x < 0.23, z < 0.92) & mirror symmetrically to left!
    leg_msk = (co[:, 0] > 0.025) & (co[:, 0] < 0.23) & (co[:, 2] < 0.92)
    leg_pts = co[leg_msk]
    leg_lum = lum[leg_msk]

    # 1. Sculpted Thigh Shell (Z=0.556..0.858) with diagonal top hip-wrap & ZERO mid-thigh crease!
    tz = np.linspace(0.556, 0.854, 15)
    tr_mat = np.zeros((len(tz), N_RING), dtype=np.float64)
    tcx = np.zeros(len(tz), dtype=np.float64)
    tcy = np.zeros(len(tz), dtype=np.float64)
    for i, zv in enumerate(tz):
        msk = np.abs(leg_pts[:, 2] - zv) < 0.011
        msk_w = msk & (leg_lum > 0.48)
        pts_s = leg_pts[msk_w if msk_w.sum() >= 30 else msk]
        if len(pts_s) < 16:
            tr_mat[i] = tr_mat[i - 1] if i > 0 else 0.068
            tcx[i] = tcx[i - 1] if i > 0 else 0.126
            tcy[i] = tcy[i - 1] if i > 0 else 0.006
            continue
        cxi = 0.5 * (float(np.percentile(pts_s[:, 0], 5)) + float(np.percentile(pts_s[:, 0], 95)))
        cyi = 0.5 * (float(np.percentile(pts_s[:, 1], 5)) + float(np.percentile(pts_s[:, 1], 95)))
        tcx[i], tcy[i] = cxi, cyi
        tr_mat[i] = fit_section_fourier(pts_s[:, :2], cxi, cyi, n_harmonics=3, symmetric_x=False, pct=84.0, max_r=0.115)

    tcx = smooth_series(tcx, passes=4)
    tcy = smooth_series(tcy, passes=4)
    for b in range(N_RING):
        tr_mat[:, b] = smooth_series(tr_mat[:, b], passes=5)  # extra smooth longitudinal curve!

    thetas = np.linspace(0.0, 2.0 * math.pi, N_RING, endpoint=False)
    thigh_rings = []
    for i, zv in enumerate(tz):
        t = float(i) / float(len(tz) - 1)
        # Gently tuck top thigh edge radially inward to hug the hip ball-socket (no flared winged cup!)
        r_scale = 1.0 - (0.08 * ((t - 0.68) / 0.32) ** 1.5 if t > 0.68 else 0.0)
        ring = ring_2d_to_3d_z(tr_mat[i] * r_scale, tcx[i], tcy[i], zv)
        # Soft, tailored diagonal hip wrap hugging pelvis arch cleanly
        if t > 0.50:
            wt = ((t - 0.50) / 0.50) ** 1.35
            z_diag = 0.032 * wt * np.sin(thetas)
            ring[:, 2] += z_diag
        # Subtle curved front knee cap wrap over knee drum
        if t < 0.25:
            wb = ((0.25 - t) / 0.25) ** 1.4
            ring[:, 2] -= 0.015 * wb * np.maximum(0.0, np.cos(thetas))
        thigh_rings.append(ring)

    for lbl, mir in (("R", False), ("L", True)):
        build_lofted_shell(f"Thigh_{lbl}", thigh_rings, mats["Mat_CeramicWhite"], end_bevel=0.0065, subsurf=2, mirror_x=mir)

    # 2. Sculpted Twin-Clevis Mechanical Knee Joint (exact 500k knee Z=0.495, X=+/-0.136, Y=+0.019)
    for sgn, lbl in ((1.0, "R"), (-1.0, "L")):
        kx, ky, kz = sgn * 0.136, 0.019, 0.495
        add_cylinder(f"Knee_Drum_{lbl}", (kx, ky, kz), 0.046, 0.094, (1.0, 0.0, 0.0), mats["Mat_AnodizedGunmetal"], segs=40, bevel_w=0.003)
        add_cylinder(f"Knee_CoreBar_{lbl}", (kx, ky - 0.006, kz), 0.034, 0.106, (1.0, 0.0, 0.0), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.002)
        add_cylinder(f"Knee_CapOut_{lbl}", (kx + sgn * 0.050, ky, kz), 0.038, 0.018, (sgn, 0.0, 0.0), mats["Mat_TitaniumCap"], segs=36, bevel_w=0.003)
        add_cylinder(f"Knee_CapIn_{lbl}", (kx - sgn * 0.048, ky, kz), 0.034, 0.016, (sgn, 0.0, 0.0), mats["Mat_TitaniumCap"], segs=36, bevel_w=0.003)
        # Side clevis yoke arms hugging knee drum into thigh & calf
        for side_dx in (-0.040, 0.040):
            add_capsule_between(f"Knee_Clevis_{lbl}_{'O' if side_dx*sgn>0 else 'I'}", (kx + side_dx, ky, kz + 0.015), (kx + side_dx, ky, kz + 0.068), 0.014, 0.018, mats["Mat_AnodizedGunmetal"], segs=16, bevel_w=0.0)
            add_capsule_between(f"Knee_ClevisLow_{lbl}_{'O' if side_dx*sgn>0 else 'I'}", (kx + side_dx, ky, kz - 0.015), (kx + side_dx, ky, kz - 0.062), 0.014, 0.018, mats["Mat_AnodizedGunmetal"], segs=16, bevel_w=0.0)

    # 3. Muscular Calf / Shin Shell (Z=0.184..0.440) preserving backward gastrocnemius curve!
    cz_lv = np.linspace(0.184, 0.436, 13)
    cr_mat = np.zeros((len(cz_lv), N_RING), dtype=np.float64)
    ccx = np.zeros(len(cz_lv), dtype=np.float64)
    ccy = np.zeros(len(cz_lv), dtype=np.float64)
    for i, zv in enumerate(cz_lv):
        msk = np.abs(leg_pts[:, 2] - zv) < 0.011
        msk_w = msk & (leg_lum > 0.48)
        pts_s = leg_pts[msk_w if msk_w.sum() >= 30 else msk]
        if len(pts_s) < 16:
            cr_mat[i] = cr_mat[i - 1] if i > 0 else 0.052
            ccx[i] = ccx[i - 1] if i > 0 else 0.142
            ccy[i] = ccy[i - 1] if i > 0 else 0.042
            continue
        cxi = 0.5 * (float(np.percentile(pts_s[:, 0], 5)) + float(np.percentile(pts_s[:, 0], 95)))
        cyi = 0.5 * (float(np.percentile(pts_s[:, 1], 5)) + float(np.percentile(pts_s[:, 1], 95)))
        ccx[i], ccy[i] = cxi, cyi
        cr_mat[i] = fit_section_fourier(pts_s[:, :2], cxi, cyi, n_harmonics=3, symmetric_x=False, pct=84.0, max_r=0.100)

    ccx = smooth_series(ccx, passes=4)
    ccy = smooth_series(ccy, passes=4)
    for b in range(N_RING):
        cr_mat[:, b] = smooth_series(cr_mat[:, b], passes=4)

    calf_rings = []
    for i, zv in enumerate(cz_lv):
        t = float(i) / float(len(cz_lv) - 1)
        ring = ring_2d_to_3d_z(cr_mat[i], ccx[i], ccy[i], zv)
        # Subtle upward shin shield curve over lower knee drum
        if t > 0.72:
            wt = (t - 0.72) / 0.28
            ring[:, 2] += 0.016 * wt * np.maximum(0.0, np.cos(thetas))
        calf_rings.append(ring)

    for lbl, mir in (("R", False), ("L", True)):
        build_lofted_shell(f"Calf_{lbl}", calf_rings, mats["Mat_CeramicWhite"], end_bevel=0.004, subsurf=2, mirror_x=mir)

    # 4. Mechanical Ankle Joint (exact 500k ankle Z=0.132, X=+/-0.146, Y=+0.044)
    for sgn, lbl in ((1.0, "R"), (-1.0, "L")):
        ax, ay, az = sgn * 0.146, 0.044, 0.132
        add_cylinder(f"Ankle_Drum_{lbl}", (ax, ay, az), 0.040, 0.092, (1.0, 0.0, 0.0), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.0025)
        add_cylinder(f"Ankle_Stem_{lbl}", (ax, ay, az + 0.028), 0.036, 0.068, (0.0, 0.0, 1.0), mats["Mat_AnodizedGunmetal"], segs=32, bevel_w=0.002)
        add_cylinder(f"Ankle_CapOut_{lbl}", (ax + sgn * 0.048, ay, az), 0.031, 0.016, (sgn, 0.0, 0.0), mats["Mat_TitaniumCap"], segs=32, bevel_w=0.0025)
        add_cylinder(f"Ankle_CapIn_{lbl}", (ax - sgn * 0.046, ay, az), 0.028, 0.014, (sgn, 0.0, 0.0), mats["Mat_TitaniumCap"], segs=32, bevel_w=0.0025)

    # 5. Sculpted Robotic Sneaker-Boots (Z=0.000..0.104, exact 500k foot envelope Y=-0.175..+0.145)
    for sgn, lbl in ((1.0, "R"), (-1.0, "L")):
        fx = sgn * 0.145
        # Flat grounded athletic matte-rubber outsole (Z=0.000..0.022)
        sole_rings = []
        for zv, sc_xy in ((0.000, 0.96), (0.006, 1.00), (0.020, 1.00), (0.024, 0.95)):
            pts = []
            for ui in range(44):
                th = 2.0 * math.pi * ui / 44
                ct, st = math.cos(th), math.sin(th)
                # Wider forefoot, sculpted tapered heel!
                width = 0.056 if ct > 0.0 else 0.049
                x = fx + st * width * sc_xy
                y_raw = -ct * (0.168 if ct > 0.0 else 0.132) * sc_xy - 0.015
                pts.append((x, y_raw, zv))
            sole_rings.append(pts)
        build_lofted_shell(f"Boot_Sole_{lbl}", sole_rings, mats["Mat_MatteRubber"], end_bevel=0.0025, subsurf=1)

        # Clean sculpted ceramic-white sneaker upper shell (Z=0.022..0.098)
        upper_rings = []
        for zv, sc_x, y_front, y_back in (
            (0.022, 0.96, -0.172, 0.114),
            (0.042, 0.98, -0.166, 0.118),
            (0.064, 0.88, -0.125, 0.114),
            (0.088, 0.72, -0.050, 0.104),
            (0.104, 0.62, -0.006, 0.092),
        ):
            y_mid = 0.5 * (y_front + y_back)
            ry = 0.5 * (y_back - y_front)
            pts = []
            for ui in range(44):
                th = 2.0 * math.pi * ui / 44
                ct, st = math.cos(th), math.sin(th)
                w = (0.054 if ct > 0.0 else 0.048) * sc_x
                x = fx + st * w
                y = y_mid - ct * ry
                pts.append((x, y, zv))
            upper_rings.append(pts)
        build_lofted_shell(f"Boot_Upper_{lbl}", upper_rings, mats["Mat_CeramicWhite"], end_bevel=0.003, subsurf=2)

        # Athletic dark heel counter & ankle cuff trim
        add_sphere(f"Boot_HeelCounter_{lbl}", (fx, 0.088, 0.056), (0.046, 0.036, 0.034), mats["Mat_ShellAccent"], segs=24, rings=14)
        add_cylinder(f"Boot_AnkleCuff_{lbl}", (fx, 0.042, 0.096), 0.043, 0.022, (0.0, 0.22, 1.0), mats["Mat_AnodizedGunmetal"], segs=32, bevel_w=0.002)


# ---------------------------------------------------------------------------
# Stage 3: Verification Renders (9 views matching reference + user critique)
# ---------------------------------------------------------------------------

def render_verification():
    os.makedirs(VERIFY_DIR, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 800
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"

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
    cam = bpy.data.objects.new("VerifyCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    views = [
        ("rev_humanoid_front", (0.0, -3.45, 0.90), Vector((0.0, 0.0, 0.88)), 55),
        ("rev_humanoid_side", (-3.45, 0.0, 0.90), Vector((0.0, 0.0, 0.88)), 55),
        ("rev_humanoid_back", (0.0, 3.45, 0.90), Vector((0.0, 0.0, 0.88)), 55),
        ("rev_humanoid_threequarter", (2.15, -2.75, 1.04), Vector((0.0, 0.0, 0.88)), 55),
        ("rev_humanoid_macro_head_chest", (0.28, -1.08, 1.48), Vector((0.0, -0.05, 1.46)), 65),
        ("rev_humanoid_macro_waist_elbow", (0.0, -1.28, 1.06), Vector((0.0, 0.0, 1.04)), 65),
        ("rev_humanoid_macro_thigh_knee", (0.0, -1.16, 0.62), Vector((0.0, 0.0, 0.60)), 65),
        ("rev_humanoid_macro_back", (0.72, 1.24, 1.28), Vector((0.0, 0.02, 1.20)), 60),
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
    scene.render.filepath = os.path.join(VERIFY_DIR, "rev_humanoid_cyber.png")
    bpy.ops.render.render(write_still=True)

    print(f"  [Verify] Rendered 9 views to {VERIFY_DIR}")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-draco", action="store_true")
    args = parser.parse_args(argv)

    print("\n========== Reverse-Engineering Humanoid Robot (Direction 1: Scan-to-CAD) ==========")
    co, lum = load_scan_point_cloud()
    mats = make_materials()

    build_head_and_neck(co, lum, mats)
    build_torso(co, lum, mats)
    build_waist_and_pelvis(co, lum, mats)
    build_arms_and_hands(co, lum, mats)
    build_legs_and_boots(co, lum, mats)

    n_objs = len([o for o in bpy.data.objects if o.type == "MESH"])
    print(f"  [Assembly] Built {n_objs} independent Class-A multi-part CAD objects (0 AI triangles, 0 textures).")

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_PATH,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_texcoords=False,
        export_normals=True,
        export_materials="EXPORT",
        export_draco_mesh_compression_enable=not args.no_draco,
        export_draco_mesh_compression_level=6,
    )
    size_kb = os.path.getsize(OUT_PATH) / 1024.0
    print(f"  [Export] Saved {OUT_PATH} ({size_kb:.1f} KB, draco={not args.no_draco})")

    render_verification()
    print("REVERSE_HUMANOID_DONE")


if __name__ == "__main__":
    main()
