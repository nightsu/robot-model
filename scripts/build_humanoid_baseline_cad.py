"""
Baseline-Aligned Parametric Multi-Part CAD Builder for Humanoid Robot (Blender 5.3.1)
Strictly matches user-approved engineering baseline:
  /Users/ethan/Documents/CodeHub/github/robot-model/assets/references/humanoid_engineering_baseline.jpg

- 0 AI triangles, 0 textures, 7 shared Mat_* analytical PBR materials
- Exact baseline coordinates (H=1.76m, grounded Z=0, facing -Y)
- Exports Draco level 6 GLB to public/models/robot_humanoid.glb
- Renders Orthographic Front/Side/Back + auto-generates 3-row Silhouette Overlay sheet
  + 4 macro close-ups + 3/4 studio + cyber hero render
"""

import os
import sys
import math
import json
import struct
import argparse
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE_PATH = os.path.join(PROJECT_DIR, "assets", "references", "humanoid_engineering_baseline.jpg")
OUT_PATH = os.path.join(PROJECT_DIR, "public", "models", "robot_humanoid.glb")
VERIFY_DIR = os.environ.get("ROBOT_VERIFY_DIR", os.path.join("/tmp", "verify_baseline_humanoid"))

TARGET_HEIGHT = 1.76
N_RING = 48
ORTHO_SCALE = 1.92
ORTHO_Z_CENTER = 0.88
RES = 800


# ---------------------------------------------------------------------------
# Materials (shared 7-material analytical Mat_* contract for RobotSlot.tsx)
# ---------------------------------------------------------------------------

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
    new_bsdf("Mat_BrushedTitanium", (0.50, 0.54, 0.60), roughness=0.25, metallic=0.88, coat=0.0)
    new_bsdf("Mat_BrightGunmetal", (0.17, 0.20, 0.24), roughness=0.31, metallic=0.84, coat=0.0)
    new_bsdf("Mat_ChromePiston", (0.74, 0.78, 0.84), roughness=0.14, metallic=0.95, coat=0.0)
    new_bsdf("Mat_RecessDarkCore", (0.032, 0.038, 0.048), roughness=0.44, metallic=0.68, coat=0.0)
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
    # Multi-head 3D morph materials (all exported as clean analytical Mat_* PBR)
    new_bsdf("Mat_SpiderFabric", (0.64, 0.055, 0.088), roughness=0.58, metallic=0.04, coat=0.0)
    new_bsdf(
        "Mat_SpiderLens",
        (0.95, 0.98, 1.0),
        roughness=0.14,
        metallic=0.0,
        emit=(0.92, 0.97, 1.0),
        emit_s=2.6,
    )
    new_bsdf("Mat_IronCrimson", (0.36, 0.012, 0.020), roughness=0.19, metallic=0.84, coat=0.95, coat_r=0.05)
    new_bsdf("Mat_IronGold", (0.76, 0.45, 0.10), roughness=0.22, metallic=0.88, coat=0.40, coat_r=0.10)
    new_bsdf(
        "Mat_IronEye",
        (0.90, 0.98, 1.0),
        roughness=0.07,
        metallic=0.0,
        emit=(0.86, 0.97, 1.0),
        emit_s=4.2,
    )
    # Spider-Verse Trio materials (Miles Morales & Spider-Gwen)
    new_bsdf("Mat_MilesBlack", (0.032, 0.036, 0.054), roughness=0.62, metallic=0.04, coat=0.0)
    new_bsdf(
        "Mat_MilesRed",
        (0.84, 0.065, 0.125),
        roughness=0.38,
        metallic=0.06,
        emit=(0.45, 0.03, 0.06),
        emit_s=0.38,
    )
    new_bsdf("Mat_GwenWhite", (0.88, 0.91, 0.96), roughness=0.52, metallic=0.02, coat=0.0)
    new_bsdf("Mat_GwenHoodInner", (0.86, 0.085, 0.44), roughness=0.56, metallic=0.04, coat=0.0)
    new_bsdf(
        "Mat_GwenMagenta",
        (0.96, 0.14, 0.56),
        roughness=0.32,
        metallic=0.04,
        emit=(0.85, 0.10, 0.48),
        emit_s=0.82,
    )
    return mats


# ---------------------------------------------------------------------------
# Clean All-Quad CAD Primitives (outward normals guaranteed for Three.js)
# ---------------------------------------------------------------------------

def finalize_object(bm, name, mat, subsurf=0, bevel_w=0.0, bevel_seg=3):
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


def superellipse_ring_z(z, cx, cy, rx, ry_front, ry_back, p=2.4, n=N_RING, z_fn=None):
    """
    Generate (n, 3) ring at height z centered at (cx, cy).
    theta=0 is front (-Y), pi/2 is +X, pi is back (+Y).
    """
    pts = []
    for i in range(n):
        th = 2.0 * math.pi * i / n
        st, ct = math.sin(th), math.cos(th)
        ry = ry_front if ct >= 0.0 else ry_back
        sx = math.copysign(abs(st) ** (2.0 / p), st) * rx
        sy = -math.copysign(abs(ct) ** (2.0 / p), ct) * ry
        zi = z_fn(th, z) if z_fn is not None else z
        pts.append((cx + sx, cy + sy, zi))
    return np.asarray(pts, dtype=np.float64)


def superellipse_ring_axis(p0, p1, t, rx, ry_front, ry_back, p=2.2, n=N_RING):
    v0, v1 = Vector(p0), Vector(p1)
    ax = (v1 - v0).normalized()
    up_hint = Vector((0.0, -1.0, 0.0))
    if abs(ax.dot(up_hint)) > 0.92:
        up_hint = Vector((1.0, 0.0, 0.0))
    u = ax.cross(up_hint).normalized()
    v = ax.cross(u).normalized()
    if v.y < 0.0:
        v = -v
        u = -u
    c = v0.lerp(v1, t)
    pts = []
    for i in range(n):
        th = 2.0 * math.pi * i / n
        st, ct = math.sin(th), math.cos(th)
        ry = ry_front if ct >= 0.0 else ry_back
        du = math.copysign(abs(st) ** (2.0 / p), st) * rx
        dv = -math.copysign(abs(ct) ** (2.0 / p), ct) * ry
        pt = c + u * du + v * dv
        pts.append((pt.x, pt.y, pt.z))
    return np.asarray(pts, dtype=np.float64)


def interp_profile(stations, z_samples):
    """Linear/smooth interpolation of tuple rows keyed by first column z."""
    arr = np.asarray(stations, dtype=np.float64)
    out = np.zeros((len(z_samples), arr.shape[1]), dtype=np.float64)
    out[:, 0] = z_samples
    for c in range(1, arr.shape[1]):
        out[:, c] = np.interp(z_samples, arr[:, 0], arr[:, c])
    # Mild vertical smoothing on interior rows for G2 automotive flow
    for _ in range(2):
        nxt = out.copy()
        nxt[1:-1, 1:] = 0.2 * out[:-2, 1:] + 0.6 * out[1:-1, 1:] + 0.2 * out[2:, 1:]
        out = nxt
    return out


def build_lofted_shell(name, rings_3d, mat, cap_bot=True, cap_top=True, end_bevel=0.0038, subsurf=1, mirror_x=False):
    rings = [np.asarray(r, dtype=np.float64) for r in rings_3d]
    if mirror_x:
        rings = [np.column_stack([-r[:, 0], r[:, 1], r[:, 2]])[::-1] for r in rings]

    m = len(rings[0])
    aug = []
    if cap_bot and end_bevel > 0.0:
        r0, r1 = rings[0], rings[1]
        c0 = r0.mean(axis=0)
        d0 = r0 - r1
        d_dir = d0 / np.maximum(np.linalg.norm(d0, axis=1, keepdims=True), 1e-6)
        avg_r = float(np.mean(np.linalg.norm(r0 - c0, axis=1)))
        in_s = max(0.74, 1.0 - end_bevel / max(avg_r, 0.014))
        aug.append(c0 + (r0 - c0) * (in_s * 0.88) + d_dir * (end_bevel * 0.55))
        aug.append(c0 + (r0 - c0) * in_s + d_dir * (end_bevel * 0.45))
    aug.extend(rings)
    if cap_top and end_bevel > 0.0:
        rt, rp = rings[-1], rings[-2]
        ct = rt.mean(axis=0)
        dt = rt - rp
        d_dir = dt / np.maximum(np.linalg.norm(dt, axis=1, keepdims=True), 1e-6)
        avg_r = float(np.mean(np.linalg.norm(rt - ct, axis=1)))
        in_s = max(0.74, 1.0 - end_bevel / max(avg_r, 0.014))
        aug.append(ct + (rt - ct) * in_s + d_dir * (end_bevel * 0.45))
        aug.append(ct + (rt - ct) * (in_s * 0.88) + d_dir * (end_bevel * 0.55))

    bm = bmesh.new()
    v_rings = [[bm.verts.new(Vector((float(p[0]), float(p[1]), float(p[2])))) for p in ring] for ring in aug]
    for i in range(len(v_rings) - 1):
        ra, rb = v_rings[i], v_rings[i + 1]
        for j in range(m):
            jn = (j + 1) % m
            bm.faces.new((ra[j], ra[jn], rb[jn], rb[j]))

    if cap_bot:
        cb = aug[0].mean(axis=0)
        vb = bm.verts.new(Vector((float(cb[0]), float(cb[1]), float(cb[2]))))
        for j in range(m):
            jn = (j + 1) % m
            bm.faces.new((vb, v_rings[0][jn], v_rings[0][j]))
    if cap_top:
        ct = aug[-1].mean(axis=0)
        vt = bm.verts.new(Vector((float(ct[0]), float(ct[1]), float(ct[2]))))
        for j in range(m):
            jn = (j + 1) % m
            bm.faces.new((vt, v_rings[-1][j], v_rings[-1][jn]))

    return finalize_object(bm, name, mat, subsurf=subsurf)


def add_cylinder(name, center, radius, depth, axis, mat, segs=36, bevel_w=0.002, bevel_seg=3):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=radius, depth=depth
    )
    ax = Vector(axis).normalized()
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(ax)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(center)) @ quat.to_matrix().to_4x4(), verts=bm.verts)
    return finalize_object(bm, name, mat, subsurf=0, bevel_w=bevel_w, bevel_seg=bevel_seg)


def add_taper_cyl(name, center, r_bot, r_top, depth, axis, mat, segs=36, bevel_w=0.002):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r_bot, radius2=r_top, depth=depth
    )
    ax = Vector(axis).normalized()
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(ax)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(center)) @ quat.to_matrix().to_4x4(), verts=bm.verts)
    return finalize_object(bm, name, mat, subsurf=0, bevel_w=bevel_w, bevel_seg=2)


def add_sphere(name, center, scale_xyz, mat, segs=36, rings=22, rot_euler=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    mat_x = (
        Matrix.Translation(Vector(center))
        @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((scale_xyz[0], scale_xyz[1], scale_xyz[2], 1.0))
    )
    bmesh.ops.transform(bm, matrix=mat_x, verts=bm.verts)
    return finalize_object(bm, name, mat, subsurf=0)


def add_capsule_between(name, p0, p1, r0, r1, mat, segs=20, bevel_w=0.0012):
    v0, v1 = Vector(p0), Vector(p1)
    d = v1 - v0
    length = max(d.length, 1e-4)
    mid = (v0 + v1) * 0.5
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=length)
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(d.normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation(mid) @ quat.to_matrix().to_4x4(), verts=bm.verts)
    return finalize_object(bm, name, mat, subsurf=1, bevel_w=bevel_w, bevel_seg=2)


def add_beveled_prism_between(name, p0, p1, w0, t0, w1, t1, dorsal_dir, mat, bevel_w=0.0009, chamfer_frac=0.22):
    """Hard-surface chamfered octagonal/rectangular armored segment between p0 and p1."""
    v0, v1 = Vector(p0), Vector(p1)
    ax = (v1 - v0).normalized()
    nd = (Vector(dorsal_dir) - ax * Vector(dorsal_dir).dot(ax))
    if nd.length < 1e-5:
        nd = ax.cross(Vector((0.0, 1.0, 0.0)))
    nd.normalize()
    nl = ax.cross(nd).normalized()

    def oct_ring(center, hw, ht):
        cw = hw * chamfer_frac
        ct = ht * chamfer_frac
        profile = [
            (-hw + cw, -ht),
            (hw - cw, -ht),
            (hw, -ht + ct),
            (hw, ht - ct),
            (hw - cw, ht),
            (-hw + cw, ht),
            (-hw, ht - ct),
            (-hw, -ht + ct),
        ]
        return [center + nl * u + nd * v for (u, v) in profile]

    bm = bmesh.new()
    r0_v = [bm.verts.new(pt) for pt in oct_ring(v0, w0 * 0.5, t0 * 0.5)]
    r1_v = [bm.verts.new(pt) for pt in oct_ring(v1, w1 * 0.5, t1 * 0.5)]
    m = len(r0_v)
    for i in range(m):
        j = (i + 1) % m
        bm.faces.new((r0_v[i], r0_v[j], r1_v[j], r1_v[i]))
    bm.faces.new(list(reversed(r0_v)))
    bm.faces.new(r1_v)
    return finalize_object(bm, name, mat, subsurf=0, bevel_w=bevel_w, bevel_seg=2)


def create_conformed_insert(target_obj, name, mat, boundary_fn, front_offset=0.0012, back_depth=0.0020, n_seg=48, rings=4, from_back=False):
    def rc(x, z):
        y_start = 0.42 if from_back else -0.42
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
    expected_sign = 1.0 if from_back else -1.0
    front_ny = [f.normal.y for f in bm.faces if (f.calc_center_median().y > loc_c.y - 0.0002 if from_back else f.calc_center_median().y < loc_c.y + 0.0002)]
    if front_ny and (sum(front_ny) / len(front_ny)) * expected_sign < 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.normal_update()

    return finalize_object(bm, name, mat, subsurf=0)


# ---------------------------------------------------------------------------
# Baseline-Aligned Part Builders (1:1 coordinates from humanoid_engineering_baseline.jpg)
# ---------------------------------------------------------------------------

def build_head_and_neck(mats):
    # Exact smooth analytical cranium (zero crown nipple, zero pointed V-chin!)
    # Smooth ellipsoid crown above Z=1.635, sleek rounded jaw cup below Z=1.565
    z_lo, z_hi = 1.504, 1.760
    z_mid = 1.632
    rx_max_h = 0.108
    y_front_mid = -0.152
    y_back_mid = +0.114
    cy_mid = 0.5 * (y_front_mid + y_back_mid)  # -0.019
    ryf_mid = cy_mid - y_front_mid              # 0.133
    ryb_mid = y_back_mid - cy_mid               # 0.133

    def eval_head_sdf(x, y, z):
        # Upper half: pure smooth oblate/spherical dome (C-infinity crown!)
        if z >= z_mid:
            rz_top = z_hi - z_mid  # 0.128
            zn = (z - z_mid) / rz_top
            cy = cy_mid + 0.006 * (zn ** 1.4)
            ry = ryf_mid if y < cy else ryb_mid
            # Slight fuller forehead front curve
            if y < cy:
                ry = ryf_mid * (1.0 - 0.02 * zn)
            else:
                ry = ryb_mid * (1.0 - 0.03 * zn)
            q = (abs(x) / rx_max_h) ** 2.15 + (abs(y - cy) / ry) ** 2.15 + (abs(zn)) ** 2.05
            return q ** (1.0 / 2.08) - 1.0
        # Lower half: sleek tapered jaw & occiput (refined humanoid contour, less round-egg!)
        rz_bot = z_mid - z_lo  # 0.128
        zn = (z_mid - z) / rz_bot
        rx_jaw = rx_max_h * (1.0 - 0.14 * (zn ** 1.35))
        cy = cy_mid - 0.012 * (zn ** 1.2)
        if y < cy:
            ry = ryf_mid * (1.0 - 0.04 * zn)
        else:
            ry = ryb_mid * (1.0 - 0.24 * (zn ** 1.5))
        q = (abs(x) / max(rx_jaw, 0.03)) ** 2.15 + (abs(y - cy) / max(ry, 0.04)) ** 2.15 + (abs(zn)) ** 2.25
        return q ** (1.0 / 2.18) - 1.0

    def sample_head(z):
        zn = max(0.0, min(0.995, (z - z_mid) / (z_hi - z_mid))) if z >= z_mid else max(0.0, min(0.995, (z_mid - z) / (z_mid - z_lo)))
        p_z = 2.05 if z >= z_mid else 2.25
        rad_s = max(0.02, (1.0 - zn ** p_z) ** (1.0 / 2.15))
        if z >= z_mid:
            cy = cy_mid + 0.006 * (zn ** 1.4)
            ryf = ryf_mid * (1.0 - 0.02 * zn) * rad_s
            ryb = ryb_mid * (1.0 - 0.03 * zn) * rad_s
            return (rx_max_h * rad_s, cy, max(0.02, ryf), max(0.02, ryb), 2.15)
        else:
            rx_jaw = rx_max_h * (1.0 - 0.14 * (zn ** 1.35))
            cy = cy_mid - 0.012 * (zn ** 1.2)
            ryf = ryf_mid * (1.0 - 0.04 * zn) * rad_s
            ryb = ryb_mid * (1.0 - 0.24 * (zn ** 1.5)) * rad_s
            return (rx_jaw * rad_s, cy, max(0.02, ryf), max(0.02, ryb), 2.15)

    def front_y_at(x, z):
        rx, cy, ryf, _, p = sample_head(z)
        dx = min(0.992, abs(x) / max(rx, 1e-4))
        dy = (max(0.0, 1.0 - dx ** p)) ** (1.0 / p)
        return cy - dy * ryf

    # Ray-march from interior head core C=(0, -0.019, 1.618) onto cranial surface
    core = Vector((0.0, -0.019, 1.618))

    def ray_head(direction):
        d = direction.normalized()
        lo, hi = 0.015, 0.220
        for _ in range(24):
            mid = 0.5 * (lo + hi)
            p = core + d * mid
            if eval_head_sdf(p.x, p.y, p.z) < 0.0:
                lo = mid
            else:
                hi = mid
        return core + d * (0.5 * (lo + hi))

    # Exact baseline shield-visor contour (Z in [1.513, 1.717], wraps deeper along cheeks!)
    v_cz = 1.615
    rz_v = 0.102
    n_ang = 72
    alphas = np.linspace(0.0, 2.0 * math.pi, n_ang, endpoint=False)
    phi_visor = np.zeros(n_ang, dtype=np.float64)

    for i, a in enumerate(alphas):
        ca, sa = math.cos(a), math.sin(a)
        rx_v = 0.092 * (1.0 + 0.030 * sa - 0.020 * (sa * sa))
        xb = math.copysign(abs(ca) ** (2.0 / 3.00), ca) * rx_v
        zb = v_cz + math.copysign(abs(sa) ** (2.0 / 2.60), sa) * rz_v
        rx_h, _, _, _, _ = sample_head(zb)
        xb = max(-rx_h * 0.97, min(rx_h * 0.97, xb))
        yb = front_y_at(xb, zb)
        vec = Vector((xb, yb, zb)) - core
        vn = vec.normalized()
        phi_visor[i] = math.acos(max(-0.99, min(0.99, -vn.y)))

    # Smooth phi_visor periodically for G2-continuous bezel arc
    for _ in range(3):
        phi_visor = 0.2 * np.roll(phi_visor, 1) + 0.6 * phi_visor + 0.2 * np.roll(phi_visor, -1)

    def dir_from_polar(alpha, phi):
        sp, cp = math.sin(phi), math.cos(phi)
        return Vector((sp * math.cos(alpha), -cp, sp * math.sin(alpha)))

    # 1. Head_HelmetShell (Mat_CeramicWhite): single continuous all-quad cranium with carved chamfered visor rim!
    h_bm = bmesh.new()
    n_h_rings = 26
    h_rings = []
    # Two subtle flush bezel wall rings (flattened step seam: 2.2mm / 0.5mm!)
    rim_in = []
    rim_bev = []
    for i, a in enumerate(alphas):
        pv = float(phi_visor[i])
        p_edge = ray_head(dir_from_polar(float(a), pv))
        in_dir = (core - p_edge).normalized()
        rim_in.append(h_bm.verts.new(p_edge + in_dir * 0.0022))
        rim_bev.append(h_bm.verts.new(p_edge + in_dir * 0.0005))
    h_rings.append(rim_in)
    h_rings.append(rim_bev)

    for ri in range(n_h_rings):
        t = float(ri) / float(n_h_rings)
        # Mildly denser spacing right around the visor rim for crisp bevel
        te = t ** 1.15
        rv = []
        for i, a in enumerate(alphas):
            pv = float(phi_visor[i])
            phi = pv + te * (math.pi - 0.055 - pv)
            rv.append(h_bm.verts.new(ray_head(dir_from_polar(float(a), phi))))
        h_rings.append(rv)

    for ri in range(len(h_rings) - 1):
        ra, rb = h_rings[ri], h_rings[ri + 1]
        for i in range(n_ang):
            j = (i + 1) % n_ang
            h_bm.faces.new((ra[i], ra[j], rb[j], rb[i]))

    # Cap back pole cleanly + close inner visor cavity cleanly inside head
    p_back_pole = ray_head(Vector((0.0, 1.0, 0.0)))
    v_bp = h_bm.verts.new(p_back_pole)
    for i in range(n_ang):
        j = (i + 1) % n_ang
        h_bm.faces.new((h_rings[-1][i], h_rings[-1][j], v_bp))

    v_in_pole = h_bm.verts.new(core + Vector((0.0, -0.04, 0.0)))
    for i in range(n_ang):
        j = (i + 1) % n_ang
        h_bm.faces.new((v_in_pole, h_rings[0][j], h_rings[0][i]))

    finalize_object(h_bm, "Head_HelmetShell", mats["Mat_CeramicWhite"], subsurf=1)

    # 2. Head_VisorGlass (Mat_VisorGlass): nearly flush 0.5mm transition matching cranial curvature!
    v_bm = bmesh.new()
    n_v_rings = 18
    p_f_pole = ray_head(Vector((0.0, -1.0, 0.0)))
    in_f = (core - p_f_pole).normalized()
    v_fp = v_bm.verts.new(p_f_pole + in_f * 0.0005)
    v_rings = []
    for ri in range(1, n_v_rings + 1):
        t = float(ri) / float(n_v_rings)
        rv = []
        for i, a in enumerate(alphas):
            pv = float(phi_visor[i])
            phi = t * (pv * 1.015)
            p_s = ray_head(dir_from_polar(float(a), phi))
            in_d = (core - p_s).normalized()
            recess = 0.0005 if ri < n_v_rings else 0.0018
            rv.append(v_bm.verts.new(p_s + in_d * recess))
        v_rings.append(rv)

    for i in range(n_ang):
        j = (i + 1) % n_ang
        v_bm.faces.new((v_fp, v_rings[0][j], v_rings[0][i]))
    for ri in range(n_v_rings - 1):
        ra, rb = v_rings[ri], v_rings[ri + 1]
        for i in range(n_ang):
            j = (i + 1) % n_ang
            v_bm.faces.new((ra[i], ra[j], rb[j], rb[i]))
    v_back_c = v_bm.verts.new(core + Vector((0.0, -0.045, 0.0)))
    for i in range(n_ang):
        j = (i + 1) % n_ang
        v_bm.faces.new((v_back_c, v_rings[-1][i], v_rings[-1][j]))
    visor = finalize_object(v_bm, "Head_VisorGlass", mats["Mat_VisorGlass"], subsurf=1)

    # 3. Sleeker, sharper confident luminous cyan almond eyes + subtle forehead micro-camera
    bpy.context.view_layer.update()
    for lbl, sgn in (("L", -1.0), ("R", 1.0)):
        cx = sgn * 0.041
        cz = 1.617
        rx, rz = 0.0235, 0.0108
        tilt = math.radians(15.5)

        def almond_fn(th, _cx=cx, _cz=cz, _sgn=sgn, _rx=rx, _rz=rz, _tilt=tilt):
            u0 = math.cos(th) * _rx
            v0 = math.sin(th) * _rz
            # Sharper inner-lower taper, sleek outer brow sweep
            taper = 1.0 + 0.22 * math.cos(th) - 0.16 * (math.cos(th) ** 2)
            v0 *= max(0.50, taper)
            ca, sa = math.cos(_tilt), math.sin(_tilt)
            return (_cx + _sgn * (u0 * ca - v0 * sa), _cz + (u0 * sa + v0 * ca))

        create_conformed_insert(visor, f"Head_Eye_{lbl}", mats["Mat_CyanLED"], almond_fn, front_offset=0.0010, back_depth=0.0022)

    create_conformed_insert(
        visor, "Head_ForeheadCam_Bezel", mats["Mat_BrightGunmetal"],
        lambda th: (math.cos(th) * 0.0068, 1.694 + math.sin(th) * 0.0068),
        front_offset=0.0006, back_depth=0.0020, n_seg=36, rings=2
    )
    create_conformed_insert(
        visor, "Head_ForeheadCam_Lens", mats["Mat_VisorGlass"],
        lambda th: (math.cos(th) * 0.0046, 1.694 + math.sin(th) * 0.0046),
        front_offset=0.0011, back_depth=0.0016, n_seg=36, rings=3
    )

    # 4. Sleek low-profile concentric satin brushed-titanium ear hubs
    for lbl, sgn in (("L", -1.0), ("R", 1.0)):
        add_cylinder(f"Head_EarRing_{lbl}", (sgn * 0.099, +0.008, 1.616), 0.046, 0.020, (sgn, 0.0, 0.0), mats["Mat_BrightGunmetal"], segs=44, bevel_w=0.002)
        add_cylinder(f"Head_EarCap_{lbl}", (sgn * 0.105, +0.008, 1.616), 0.040, 0.012, (sgn, 0.0, 0.0), mats["Mat_BrushedTitanium"], segs=44, bevel_w=0.0022)
        add_cylinder(f"Head_EarInner_{lbl}", (sgn * 0.108, +0.008, 1.616), 0.034, 0.008, (sgn, 0.0, 0.0), mats["Mat_BrushedTitanium"], segs=40, bevel_w=0.0018)

    # 5. Bright brushed-titanium stepped neck collar + narrow dark core + twin front/rear telescopic micro-struts!
    add_taper_cyl("Neck_Base", (0.0, +0.002, 1.464), 0.072, 0.062, 0.024, (0.0, -0.05, 1.0), mats["Mat_BrushedTitanium"], segs=40, bevel_w=0.0025)
    add_cylinder("Neck_InnerCore", (0.0, +0.001, 1.494), 0.038, 0.048, (0.0, -0.05, 1.0), mats["Mat_RecessDarkCore"], segs=32, bevel_w=0.0012)
    add_cylinder("Neck_MidRing", (0.0, +0.001, 1.488), 0.052, 0.014, (0.0, -0.05, 1.0), mats["Mat_BrightGunmetal"], segs=40, bevel_w=0.0020)
    add_cylinder("Neck_TopRing", (0.0, +0.000, 1.508), 0.049, 0.012, (0.0, -0.05, 1.0), mats["Mat_BrushedTitanium"], segs=40, bevel_w=0.0020)
    neck_pistons = []
    for lbl, sgn in (("L", -1.0), ("R", 1.0)):
        for side_tag, p0, p1, r_bar, r_rod in (
            ("F", Vector((sgn * 0.046, -0.034, 1.464)), Vector((sgn * 0.039, -0.032, 1.514)), 0.0072, 0.0044),
            ("B", Vector((sgn * 0.044, +0.034, 1.464)), Vector((sgn * 0.038, +0.032, 1.512)), 0.0068, 0.0042),
        ):
            bar_frac = 0.62
            rod_frac = 0.64
            add_capsule_between(f"Neck_StrutBarrel{side_tag}_{lbl}", p0, p0.lerp(p1, bar_frac), r_bar, r_bar, mats["Mat_BrushedTitanium"], segs=16, bevel_w=0.0006)
            add_capsule_between(f"Neck_StrutRod{side_tag}_{lbl}", p1, p1.lerp(p0, rod_frac), r_rod, r_rod, mats["Mat_ChromePiston"], segs=14, bevel_w=0.0004)
            add_sphere(f"Neck_StrutMountBot{side_tag}_{lbl}", p0, (0.0075, 0.0075, 0.0075), mats["Mat_BrightGunmetal"], segs=14, rings=10)
            add_sphere(f"Neck_StrutMountTop{side_tag}_{lbl}", p1, (0.0075, 0.0075, 0.0075), mats["Mat_BrightGunmetal"], segs=14, rings=10)
            dist0 = (p1 - p0).length
            pname = f"NeckPiston{side_tag}_{lbl}"
            neck_pistons.append({
                "name": pname,
                "barrel_bone": f"{pname}_Barrel",
                "rod_bone": f"{pname}_Rod",
                "bot_parent": "mixamorigSpine2",
                "top_parent": "mixamorigNeck",
                "p_bot_rest": p0.copy(),
                "p_top_rest": p1.copy(),
                "barrel_len": dist0 * bar_frac,
                "rod_len": dist0 * rod_frac,
            })
    return neck_pistons


# ---------------------------------------------------------------------------
# Alternate True-3D Sculpted Heads (Option A: Dual-Mesh Nanotech Morph)
# ---------------------------------------------------------------------------

def add_bolt_ring(prefix, center, axis, ring_r, n_bolts, bolt_r, bolt_depth, mat):
    """Place a ring of n_bolts crisp hexagonal CNC socket bolts flush around a circular cap."""
    ax = Vector(axis).normalized()
    up_hint = Vector((0.0, 0.0, 1.0)) if abs(ax.z) < 0.9 else Vector((0.0, 1.0, 0.0))
    u = ax.cross(up_hint).normalized()
    v = ax.cross(u).normalized()
    c = Vector(center)
    for i in range(n_bolts):
        ang = 2.0 * math.pi * i / n_bolts
        pos = c + (u * math.cos(ang) + v * math.sin(ang)) * ring_r
        add_cylinder(f"{prefix}_{i}", pos, bolt_r, bolt_depth, ax, mat, segs=6, bevel_w=0.0004, bevel_seg=1)


def _build_spiderverse_skull(name, mat, jaw_width_ratio=0.76, chin_squareness=0.85, width_scale=1.0, height_scale=1.0):
    """
    Human-proportioned Spider-Verse mask skull (fixes alien-teardrop shape!).
    Eyes sit naturally at vertical midpoint z~1.634 with strong cheekbone planes,
    defined jaw corners (gonion around z~1.548), balanced chin, and fuller rear occiput.
    """
    z_mid = 1.630
    core = Vector((0.0, -0.012, z_mid))
    rz_top = 0.120 * height_scale   # crown ~ 1.750
    rz_bot = 0.126 * height_scale   # chin ~ 1.504
    rx_base = 0.095 * width_scale
    ry_front = 0.120 * width_scale
    ry_back = 0.122 * width_scale

    def eval_sdf(dx, dy, dz):
        if dz >= 0.0:
            zn = min(1.0, dz / rz_top)
            # Slightly fuller balanced temples (not pointy egg!)
            rx = rx_base * (1.0 - 0.04 * zn)
            ry = (ry_front if dy < 0.0 else ry_back) * (1.0 - 0.03 * zn)
            p_xy = 2.28
            p_z = 2.15
        else:
            zn = min(1.0, -dz / rz_bot)
            # Smooth jaw flare down to gonion (zn~0.62), then clean taper into balanced chin!
            gonion = math.exp(-((zn - 0.56) / 0.28) ** 2) * (0.06 * jaw_width_ratio)
            rx_taper = (1.0 - (1.0 - jaw_width_ratio * 0.68) * (zn ** 1.48)) + gonion
            rx = rx_base * max(0.38, rx_taper)
            if dy < 0.0:
                ry = ry_front * (1.0 - (0.14 - 0.05 * chin_squareness) * (zn ** 1.35))
            else:
                # Occiput tucks neatly behind the jaw toward the neck collar!
                ry = ry_back * (1.0 - 0.36 * (zn ** 1.40))
            p_xy = 2.25 + 0.55 * chin_squareness * (zn ** 1.6)
            p_z = 2.28 + 0.45 * chin_squareness
        q = (abs(dx) / max(rx, 0.025)) ** p_xy + (abs(dy) / max(ry, 0.025)) ** p_xy + (abs(dz) / (rz_top if dz >= 0.0 else rz_bot)) ** p_z
        return q ** (1.0 / (0.5 * (p_xy + p_z))) - 1.0

    def ray_skull(direction):
        d = direction.normalized()
        lo, hi = 0.02, 0.22
        for _ in range(24):
            mid = 0.5 * (lo + hi)
            p = d * mid
            if eval_sdf(p.x, p.y, p.z) < 0.0:
                lo = mid
            else:
                hi = mid
        pt = core + d * (0.5 * (lo + hi))
        if pt.y < core.y:
            front = max(0.0, -(pt.y - core.y) / max(ry_front, 0.04))
            # Natural brow shelf around Z=1.662
            brow = math.exp(-((pt.z - 1.662) / 0.018) ** 2) * math.exp(-(pt.x / 0.068) ** 2) * front
            # Sleek nose bridge from Z=1.576..1.640
            nose = math.exp(-(pt.x / 0.015) ** 2) * math.exp(-((pt.z - 1.608) / 0.030) ** 2) * (front ** 1.45)
            # Subtle cheekbone planes for Spider-Verse comic highlight catching!
            cheek = math.exp(-((abs(pt.x) - 0.056) / 0.022) ** 2) * math.exp(-((pt.z - 1.594) / 0.024) ** 2) * front
            # Slight eye socket depression so 3D frames nest flush
            eye_s = math.exp(-((abs(pt.x) - 0.044) / 0.027) ** 2) * math.exp(-((pt.z - 1.635) / 0.022) ** 2) * front
            # Strong balanced chin forward projection
            chin = math.exp(-(pt.x / (0.024 + 0.014 * chin_squareness)) ** 2) * math.exp(-((pt.z - 1.526) / 0.024) ** 2) * front
            pt.y -= (0.0046 * brow + 0.0095 * nose + 0.0038 * cheek + 0.0068 * chin - 0.0032 * eye_s)
        return pt

    bm = bmesh.new()
    n_u, n_v = 64, 34
    v_top = bm.verts.new(ray_skull(Vector((0.0, 0.0, 1.0))))
    v_bot = bm.verts.new(ray_skull(Vector((0.0, 0.0, -1.0))))
    rings = []
    for vi in range(1, n_v):
        phi = math.pi * (float(vi) / float(n_v))
        sp, cp = math.sin(phi), math.cos(phi)
        rv = []
        for ui in range(n_u):
            th = 2.0 * math.pi * ui / n_u
            rv.append(bm.verts.new(ray_skull(Vector((sp * math.sin(th), -sp * math.cos(th), cp)))))
        rings.append(rv)

    for ui in range(n_u):
        un = (ui + 1) % n_u
        bm.faces.new((v_top, rings[0][ui], rings[0][un]))
        bm.faces.new((v_bot, rings[-1][un], rings[-1][ui]))
    for vi in range(len(rings) - 1):
        ra, rb = rings[vi], rings[vi + 1]
        for ui in range(n_u):
            un = (ui + 1) % n_u
            bm.faces.new((ra[ui], rb[ui], rb[un], ra[un]))

    return finalize_object(bm, name, mat, subsurf=1)


def _add_spiderverse_eye_pair(mask_obj, prefix, mats, ctrl_pts, cx_e, cz_e, frame_mat, trim_mat=None, lens_mat=None, s_outer=1.04, s_mid=0.92, s_lens=0.76):
    for lbl, sgn in (("L", -1.0), ("R", 1.0)):
        def eye_pts(scale_in=1.0, _sgn=sgn, _ctrl=ctrl_pts, _cx=cx_e, _cz=cz_e):
            def fn(th):
                t = ((th % (2.0 * math.pi)) / (2.0 * math.pi)) * len(_ctrl)
                i0 = int(t) % len(_ctrl)
                i1 = (i0 + 1) % len(_ctrl)
                im = (i0 - 1) % len(_ctrl)
                i2 = (i0 + 2) % len(_ctrl)
                f = t - int(t)
                f2, f3 = f * f, f * f * f
                def cr(a, b, c, d):
                    return 0.5 * ((2 * b) + (-a + c) * f + (2 * a - 5 * b + 4 * c - d) * f2 + (-a + 3 * b - 3 * c + d) * f3)
                u = cr(_ctrl[im][0], _ctrl[i0][0], _ctrl[i1][0], _ctrl[i2][0]) * scale_in
                v = cr(_ctrl[im][1], _ctrl[i0][1], _ctrl[i1][1], _ctrl[i2][1]) * scale_in
                return (_sgn * (_cx + u), _cz + v)
            return fn

        if trim_mat is not None:
            create_conformed_insert(
                mask_obj, f"{prefix}_EyeTrim_{lbl}", trim_mat,
                eye_pts(s_outer), front_offset=0.0044, back_depth=0.0042, n_seg=56, rings=3
            )
            create_conformed_insert(
                mask_obj, f"{prefix}_EyeFrame_{lbl}", frame_mat,
                eye_pts(s_mid), front_offset=0.0052, back_depth=0.0032, n_seg=56, rings=3
            )
            create_conformed_insert(
                mask_obj, f"{prefix}_EyeLens_{lbl}", lens_mat or mats["Mat_SpiderLens"],
                eye_pts(s_lens), front_offset=0.0062, back_depth=0.0020, n_seg=56, rings=4
            )
        else:
            create_conformed_insert(
                mask_obj, f"{prefix}_EyeFrame_{lbl}", frame_mat,
                eye_pts(s_outer), front_offset=0.0046, back_depth=0.0040, n_seg=56, rings=3
            )
            create_conformed_insert(
                mask_obj, f"{prefix}_EyeLens_{lbl}", lens_mat or mats["Mat_SpiderLens"],
                eye_pts(s_lens), front_offset=0.0058, back_depth=0.0020, n_seg=56, rings=4
            )


def build_head_spider(mats):
    """Spider-Verse Peter B. Parker: heroic balanced human skull, defined jawline, classic bold black 3D lenses."""
    mask_obj = _build_spiderverse_skull(
        "HeadSpider_MaskShell", mats["Mat_SpiderFabric"],
        jaw_width_ratio=0.78, chin_squareness=0.88, width_scale=1.01, height_scale=1.00
    )
    bpy.context.view_layer.update()
    peter_ctrl = [
        (-0.032, -0.015), (-0.012, -0.025), (0.015, -0.022), (0.032, -0.005),
        (0.036, 0.016), (0.030, 0.031), (0.009, 0.019), (-0.014, 0.004),
    ]
    _add_spiderverse_eye_pair(mask_obj, "HeadSpider", mats, peter_ctrl, 0.044, 1.635, mats["Mat_MatteRubber"], s_outer=1.04, s_lens=0.74)


def _add_faceted_loft(name, stations_pts, mat, bevel_w=0.0014, bevel_seg=2, cap_ends=True):
    """Build hard-surface faceted armor shell from explicit polygon rings (subsurf=0!)."""
    bm = bmesh.new()
    v_rings = [[bm.verts.new(Vector(p)) for p in ring] for ring in stations_pts]
    m = len(v_rings[0])
    for i in range(len(v_rings) - 1):
        ra, rb = v_rings[i], v_rings[i + 1]
        for j in range(m):
            jn = (j + 1) % m
            bm.faces.new((ra[j], ra[jn], rb[jn], rb[j]))
    if cap_ends:
        bm.faces.new(list(reversed(v_rings[0])))
        bm.faces.new(v_rings[-1])
    return finalize_object(bm, name, mat, subsurf=0, bevel_w=bevel_w, bevel_seg=bevel_seg)


def build_head_iron(mats):
    """High-fidelity Iron Man Mk85/Mk46 hard-surface helmet: swept crimson brow flanks,
    tapered forehead gold insert with crest cap, faceted cheekbones, chiseled separate chin plate,
    inverted-trapezoid mouth/jaw seams, razor-trapezoid eye slits, wrapped jaw guards & flush ear discs."""

    # 1. HeadIron_HelmetCrown (Mat_IronCrimson): sleek tapered aerodynamic cranium + V-brow notch
    def crown_ring(z, rx, cy, yf, yb, jaw_notch=0.0, temple_pinch=0.0):
        pts = []
        n = 20
        for i in range(n):
            th = 2.0 * math.pi * i / n
            st, ct = math.sin(th), math.cos(th)
            # Crisp aerodynamic facet shaping around temples & occipital crest
            sx = math.copysign(abs(st) ** 0.84, st) * rx
            if temple_pinch != 0.0 and 0.15 < ct < 0.82:
                sx *= (1.0 - temple_pinch * math.sin(math.pi * (ct - 0.15) / 0.67))
            sy = cy - math.copysign(abs(ct) ** 0.86, ct) * (yf if ct >= 0.0 else yb)
            zi = z
            if ct > 0.20 and jaw_notch != 0.0:
                zi += jaw_notch * ((ct - 0.20) / 0.80) ** 1.25
            pts.append((sx, sy, zi))
        return pts

    crown_stations = [
        crown_ring(1.520, 0.068, +0.014, 0.072, 0.080, jaw_notch=-0.004, temple_pinch=0.04),
        crown_ring(1.564, 0.086, +0.010, 0.088, 0.098, jaw_notch=-0.012, temple_pinch=0.06),
        crown_ring(1.616, 0.098, +0.004, 0.104, 0.118, jaw_notch=-0.006, temple_pinch=0.05),
        crown_ring(1.668, 0.096, +0.002, 0.114, 0.120, jaw_notch=0.016, temple_pinch=0.05),
        crown_ring(1.716, 0.082, +0.004, 0.102, 0.106, jaw_notch=0.016, temple_pinch=0.03),
        crown_ring(1.748, 0.054, +0.010, 0.068, 0.074, jaw_notch=0.008, temple_pinch=0.0),
        crown_ring(1.762, 0.022, +0.018, 0.028, 0.030, jaw_notch=0.0, temple_pinch=0.0),
    ]
    _add_faceted_loft("HeadIron_HelmetCrown", crown_stations, mats["Mat_IronCrimson"], bevel_w=0.0014, bevel_seg=2)

    # 2. HeadIron_CrownRidge (Mat_IronCrimson): central top helmet crest capping gold forehead plate
    ridge_stations = [
        [(-0.020, -0.096, 1.724), (0.0, -0.104, 1.722), (0.020, -0.096, 1.724), (0.018, -0.070, 1.724), (-0.018, -0.070, 1.724)],
        [(-0.022, -0.054, 1.756), (0.0, -0.060, 1.760), (0.022, -0.054, 1.756), (0.020, +0.018, 1.762), (-0.020, +0.018, 1.762)],
        [(-0.018, +0.010, 1.758), (0.0, +0.016, 1.764), (0.018, +0.010, 1.758), (0.016, +0.088, 1.728), (-0.016, +0.088, 1.728)],
    ]
    _add_faceted_loft("HeadIron_CrownRidge", ridge_stations, mats["Mat_IronCrimson"], bevel_w=0.0012, bevel_seg=2)

    # 3. HeadIron_ForeheadPlate (Mat_IronGold): narrower inverted-trapezoid gold brow insert (classic Mk85 silhouette!)
    fh_stations = [
        [(-0.039, -0.119, 1.662), (0.0, -0.130, 1.653), (0.039, -0.119, 1.662), (0.034, -0.096, 1.662), (-0.034, -0.096, 1.662)],
        [(-0.032, -0.114, 1.694), (0.0, -0.124, 1.688), (0.032, -0.114, 1.694), (0.028, -0.092, 1.694), (-0.028, -0.092, 1.694)],
        [(-0.022, -0.098, 1.726), (0.0, -0.106, 1.722), (0.022, -0.098, 1.726), (0.018, -0.078, 1.726), (-0.018, -0.078, 1.726)],
    ]
    _add_faceted_loft("HeadIron_ForeheadPlate", fh_stations, mats["Mat_IronGold"], bevel_w=0.0012, bevel_seg=2)

    # Crisp dark recessed brow flanks framing the inverted-trapezoid forehead plate
    for lbl, sgn in (("L", -1.0), ("R", 1.0)):
        add_beveled_prism_between(
            f"HeadIron_BrowSeam_{lbl}",
            (sgn * 0.041, -0.118, 1.662), (sgn * 0.023, -0.098, 1.726),
            w0=0.0036, t0=0.0055, w1=0.0032, t1=0.0050,
            dorsal_dir=(sgn * 0.55, -0.83, 0.0), mat=mats["Mat_AnodizedGunmetal"], bevel_w=0.0003, chamfer_frac=0.18
        )

    # 4. HeadIron_Faceplate (Mat_IronGold): angular brow hood, nose-bridge spine & sculpted cheekbone facets (Z 1.546..1.666)
    def fp_ring(z, w_in, w_cheek, w_back, y_mid, y_in, y_cheek, y_back, brow_dip=0.0):
        return [
            (0.0, y_mid, z + brow_dip),
            (w_in, y_in, z),
            (w_cheek, y_cheek, z - brow_dip * 0.40),
            (w_back, y_back, z),
            (w_back * 0.68, y_back + 0.026, z),
            (-w_back * 0.68, y_back + 0.026, z),
            (-w_back, y_back, z),
            (-w_cheek, y_cheek, z - brow_dip * 0.40),
            (-w_in, y_in, z),
        ]

    fp_stations = [
        # Crisp beveled upper lip plane (clean split right above chin plate!)
        fp_ring(1.546, 0.025, 0.052, 0.068, -0.130, -0.126, -0.104, -0.068, brow_dip=-0.001),
        # Lower cheek bevel sweeping inward toward jaw
        fp_ring(1.568, 0.030, 0.058, 0.075, -0.133, -0.128, -0.105, -0.064, brow_dip=-0.002),
        # Razor-defined angular cheekbone shelf (hollow inward lower plane vs sharp upper crest!)
        fp_ring(1.594, 0.032, 0.071, 0.086, -0.138, -0.129, -0.108, -0.060, brow_dip=-0.003),
        # Recessed lower eye-slot ledge
        fp_ring(1.616, 0.020, 0.073, 0.090, -0.141, -0.125, -0.104, -0.054, brow_dip=-0.003),
        # Aggressive overhanging brow ridge with deep nose-bridge V-dip
        fp_ring(1.644, 0.028, 0.076, 0.091, -0.144, -0.134, -0.109, -0.056, brow_dip=-0.013),
        # Upper faceplate bezel meeting crimson brow flanks seamlessly
        fp_ring(1.666, 0.038, 0.070, 0.082, -0.132, -0.124, -0.101, -0.056, brow_dip=-0.007),
    ]
    _add_faceted_loft("HeadIron_Faceplate", fp_stations, mats["Mat_IronGold"], bevel_w=0.0012, bevel_seg=2)

    # 5. Separate chiseled lower chin plate (HeadIron_ChinPlate, Z 1.500..1.541)
    chin_stations = [
        [(-0.022, -0.112, 1.500), (0.0, -0.119, 1.498), (0.022, -0.112, 1.500), (0.032, -0.082, 1.504), (-0.032, -0.082, 1.504)],
        [(-0.036, -0.122, 1.520), (0.0, -0.130, 1.519), (0.036, -0.122, 1.520), (0.049, -0.082, 1.522), (-0.049, -0.082, 1.522)],
        [(-0.026, -0.128, 1.541), (0.0, -0.131, 1.541), (0.026, -0.128, 1.541), (0.042, -0.092, 1.542), (-0.042, -0.092, 1.542)],
    ]
    _add_faceted_loft("HeadIron_ChinPlate", chin_stations, mats["Mat_IronGold"], bevel_w=0.0012, bevel_seg=2)

    # 6. Iconic Inverted-Trapezoid Mouth & 45° Jaw Seams (Mat_AnodizedGunmetal)
    add_beveled_prism_between(
        "HeadIron_MouthSlit",
        (-0.022, -0.129, 1.544), (0.022, -0.129, 1.544),
        w0=0.0038, t0=0.0085, w1=0.0038, t1=0.0085,
        dorsal_dir=(0.0, -1.0, 0.0), mat=mats["Mat_AnodizedGunmetal"], bevel_w=0.0003, chamfer_frac=0.18
    )

    for lbl, sgn in (("L", -1.0), ("R", 1.0)):
        # 45°-angled mechanical jaw split groove from mouth corner down-outward to lower chin edge
        add_beveled_prism_between(
            f"HeadIron_JawSeam_{lbl}",
            (sgn * 0.022, -0.129, 1.544), (sgn * 0.044, -0.106, 1.518),
            w0=0.0036, t0=0.0080, w1=0.0032, t1=0.0080,
            dorsal_dir=(sgn * 0.45, -0.89, 0.0), mat=mats["Mat_AnodizedGunmetal"], bevel_w=0.0003, chamfer_frac=0.16
        )

        # 7. Razor-trapezoid recessed eye sockets & glowing ice-white slits (inner narrow, outer flared!)
        def make_eye_trap(x_in, x_out, y_in, y_out, z_in_lo, z_in_hi, z_out_lo, z_out_hi, depth):
            front = [
                (sgn * x_in, y_in, z_in_lo),
                (sgn * x_out, y_out, z_out_lo),
                (sgn * (x_out + 0.005), y_out + 0.006, z_out_hi),
                (sgn * (x_in - 0.001), y_in, z_in_hi),
            ]
            back = [(p[0] * 0.96, p[1] + depth, p[2]) for p in front]
            if sgn < 0.0:
                front = list(reversed(front))
                back = list(reversed(back))
            return [front, back]

        _add_faceted_loft(
            f"HeadIron_EyeSocket_{lbl}",
            make_eye_trap(0.015, 0.059, -0.130, -0.111, 1.613, 1.624, 1.621, 1.637, 0.014),
            mats["Mat_AnodizedGunmetal"], bevel_w=0.0006, bevel_seg=1
        )
        _add_faceted_loft(
            f"HeadIron_Eye_{lbl}",
            make_eye_trap(0.018, 0.055, -0.135, -0.116, 1.616, 1.622, 1.624, 1.633, 0.009),
            mats["Mat_IronEye"], bevel_w=0.0004, bevel_seg=1
        )

        # 8. Integrated swept crimson temple-to-jawline wraps (smoothly hugging gold faceplate!)
        jaw_wrap = [
            [(sgn * 0.036, -0.096, 1.506), (sgn * 0.054, -0.072, 1.508), (sgn * 0.068, -0.034, 1.516), (sgn * 0.050, -0.022, 1.514), (sgn * 0.036, -0.062, 1.506)],
            [(sgn * 0.050, -0.096, 1.546), (sgn * 0.074, -0.068, 1.548), (sgn * 0.088, -0.020, 1.552), (sgn * 0.064, -0.012, 1.550), (sgn * 0.048, -0.060, 1.544)],
            [(sgn * 0.064, -0.094, 1.600), (sgn * 0.088, -0.062, 1.602), (sgn * 0.096, -0.008, 1.604), (sgn * 0.072, -0.002, 1.602), (sgn * 0.058, -0.054, 1.598)],
            [(sgn * 0.068, -0.090, 1.652), (sgn * 0.090, -0.054, 1.654), (sgn * 0.096, +0.000, 1.656), (sgn * 0.074, +0.006, 1.654), (sgn * 0.060, -0.050, 1.650)],
        ]
        if sgn < 0.0:
            jaw_wrap = [list(reversed(r)) for r in jaw_wrap]
        _add_faceted_loft(f"HeadIron_JawSide_{lbl}", jaw_wrap, mats["Mat_IronCrimson"], bevel_w=0.0012, bevel_seg=2)

        # 9. Slim flush Mk85 circular tech ear discs
        add_cylinder(f"HeadIron_EarPod_{lbl}", (sgn * 0.096, +0.004, 1.616), 0.036, 0.013, (sgn, 0.0, 0.0), mats["Mat_IronCrimson"], segs=24, bevel_w=0.0016, bevel_seg=2)
        add_cylinder(f"HeadIron_EarDisc_{lbl}", (sgn * 0.102, +0.004, 1.616), 0.025, 0.010, (sgn, 0.0, 0.0), mats["Mat_IronGold"], segs=24, bevel_w=0.0014, bevel_seg=2)
        add_cylinder(f"HeadIron_EarHub_{lbl}", (sgn * 0.106, +0.004, 1.616), 0.012, 0.008, (sgn, 0.0, 0.0), mats["Mat_AnodizedGunmetal"], segs=20, bevel_w=0.0008, bevel_seg=2)


def build_head_miles(mats):
    """Spider-Verse Miles Morales: youthful athletic black skull + bold red 3D graffiti eye frames + thin ink inner trim."""
    mask_obj = _build_spiderverse_skull(
        "HeadMiles_MaskShell", mats["Mat_MilesBlack"],
        jaw_width_ratio=0.70, chin_squareness=0.62, width_scale=0.98, height_scale=0.99
    )
    bpy.context.view_layer.update()
    # Slightly larger, more expressive dynamic Spider-Verse Miles eye shape
    miles_ctrl = [
        (-0.032, -0.017), (-0.011, -0.027), (0.016, -0.023), (0.034, -0.005),
        (0.038, 0.018), (0.031, 0.035), (0.009, 0.022), (-0.015, 0.006),
    ]
    _add_spiderverse_eye_pair(
        mask_obj, "HeadMiles", mats, miles_ctrl, 0.043, 1.635,
        frame_mat=mats["Mat_MatteRubber"],
        trim_mat=mats["Mat_MilesRed"],
        lens_mat=mats["Mat_SpiderLens"],
        s_outer=1.08, s_mid=0.88, s_lens=0.74,
    )


def build_head_gwen(mats):
    """Across the Spider-Verse Spider-Gwen: clean white feminine mask, pink-trimmed cat-eyes, 3D draped hood + magenta/cyan lining."""
    mask_obj = _build_spiderverse_skull(
        "HeadGwen_MaskShell", mats["Mat_GwenWhite"],
        jaw_width_ratio=0.62, chin_squareness=0.38, width_scale=0.94, height_scale=0.98
    )
    bpy.context.view_layer.update()
    # Sleeker, sharper upswept Spider-Gwen cat-eye lenses
    gwen_ctrl = [
        (-0.030, -0.012), (-0.010, -0.020), (0.015, -0.017), (0.031, -0.002),
        (0.036, 0.017), (0.032, 0.031), (0.010, 0.016), (-0.013, 0.003),
    ]
    _add_spiderverse_eye_pair(
        mask_obj, "HeadGwen", mats, gwen_ctrl, 0.041, 1.634,
        frame_mat=mats["Mat_MatteRubber"],
        trim_mat=mats["Mat_GwenMagenta"],
        lens_mat=mats["Mat_SpiderLens"],
        s_outer=1.08, s_mid=0.94, s_lens=0.72,
    )

    # Signature 3D Sculpted Draped White Hood with vibrant hot-magenta inner lining (clean clearance over torso collar!)
    hood_center = Vector((0.0, -0.002, 1.632))
    n_u, n_v = 56, 20
    # Open face arc around front (-Y): wide enough for full white mask + magenta inner lining visible in Front & 3/4 views!
    phi_open = math.radians(67.0)  # front angle from -Y where hood lip wraps temples/cheeks/chin
    phi_back = math.radians(177.0)

    def hood_point(alpha, phi, offset=0.0):
        # alpha=0 -> +X (right cheek), pi/2 -> +Z (top crown), pi -> -X (left cheek), 3pi/2 -> -Z (collar base)
        sp, cp = math.sin(phi), math.cos(phi)
        ca, sa = math.cos(alpha), math.sin(alpha)
        # Soft athletic hood drape slightly wider at cheeks/lower drape, slight peak at top crown
        rx_h = 0.114 + 0.010 * max(0.0, -sa) + 0.004 * math.sin(phi)
        rz_h = 0.138 + 0.008 * max(0.0, sa)
        ry_f = 0.136
        ry_b = 0.150 + 0.018 * max(0.0, sa)  # subtle draped tail volume at back of head!
        dx = sp * ca * (rx_h + offset)
        dz = sp * sa * (rz_h + offset)
        dy_n = -cp
        dy = dy_n * ((ry_f if dy_n < 0.0 else ry_b) + offset)
        pt = hood_center + Vector((dx, dy, dz))
        # Clamp bottom hood drape cleanly above shoulder/collar (Z >= 1.494) so zero clipping with Torso_ChestShell!
        if pt.z < 1.494:
            pt.z = 1.494 + (pt.z - 1.494) * 0.12
        # Gentle organic peak over forehead & soft forward drape on top lip
        if phi < phi_open + 0.25 and sa > 0.2:
            lip_w = 1.0 - max(0.0, (phi - phi_open) / 0.25)
            pt.y -= 0.009 * lip_w * sa
            pt.z += 0.005 * lip_w * sa
        return pt

    def alpha_phi_open(alpha):
        sa = math.sin(alpha)
        # Slightly pulled back at chin (-Z) & gently draped forward over forehead (+Z)
        return phi_open - 0.11 * max(0.0, sa) + 0.22 * max(0.0, -sa)

    # Build a single clean double-walled closed hood shell? Separate Outer (white), Inner (magenta+cyan web), and front Rim (white)
    # so Three.js applies distinct Spider-Verse textures & halftone shaders cleanly to lining vs outer hood!
    def build_hood_layer(name, mat, offset_r):
        bm = bmesh.new()
        rings = []
        for vi in range(n_v + 1):
            t = float(vi) / float(n_v)
            rv = []
            for ui in range(n_u):
                a = 2.0 * math.pi * ui / n_u
                p_start = alpha_phi_open(a)
                phi = p_start + t * (phi_back - p_start)
                rv.append(bm.verts.new(hood_point(a, phi, offset=offset_r)))
            rings.append(rv)
        for vi in range(n_v):
            ra, rb = rings[vi], rings[vi + 1]
            for ui in range(n_u):
                un = (ui + 1) % n_u
                bm.faces.new((ra[ui], ra[un], rb[un], rb[ui]))
        # Cap back pole cleanly
        vc = bm.verts.new(hood_point(0.0, math.pi, offset=offset_r))
        for ui in range(n_u):
            un = (ui + 1) % n_u
            bm.faces.new((vc, rings[-1][ui], rings[-1][un]))
        return finalize_object(bm, name, mat, subsurf=1)

    build_hood_layer("HeadGwen_HoodOuter", mats["Mat_GwenWhite"], offset_r=0.0045)
    inner_obj = build_hood_layer("HeadGwen_HoodInner", mats["Mat_GwenHoodInner"], offset_r=0.0000)
    # Ensure inner lining normals face inward toward Gwen's face
    bm_in = bmesh.new()
    bm_in.from_mesh(inner_obj.data)
    bmesh.ops.reverse_faces(bm_in, faces=bm_in.faces)
    bm_in.to_mesh(inner_obj.data)
    bm_in.free()
    inner_obj.data.update()

    # Smooth rounded front hood rim lip joining Outer & Inner seamlessly with zero raw open edge
    rim_bm = bmesh.new()
    outer_lip = []
    mid_lip = []
    inner_lip = []
    for ui in range(n_u):
        a = 2.0 * math.pi * ui / n_u
        po = alpha_phi_open(a)
        p_out = hood_point(a, po, offset=0.0046)
        p_in = hood_point(a, po, offset=0.0000)
        p_mid = (p_out + p_in) * 0.5 + (hood_point(a, po - 0.04, offset=0.0023) - (p_out + p_in) * 0.5) * 0.72
        outer_lip.append(rim_bm.verts.new(p_out))
        mid_lip.append(rim_bm.verts.new(p_mid))
        inner_lip.append(rim_bm.verts.new(p_in))
    for ui in range(n_u):
        un = (ui + 1) % n_u
        rim_bm.faces.new((outer_lip[ui], outer_lip[un], mid_lip[un], mid_lip[ui]))
        rim_bm.faces.new((mid_lip[ui], mid_lip[un], inner_lip[un], inner_lip[ui]))
    finalize_object(rim_bm, "HeadGwen_HoodRim", mats["Mat_GwenWhite"], subsurf=1)


def build_torso(mats):
    # Exact baseline broad-clavicle V-taper automotive torso (Z: 1.138..1.456)
    stations = [
        # (z, rx, cy, ry_front, ry_back, p)
        (1.138, 0.128, -0.018, 0.114, 0.112, 2.7),
        (1.178, 0.146, -0.014, 0.126, 0.124, 2.9),
        (1.235, 0.166, -0.008, 0.136, 0.136, 3.1),
        (1.300, 0.180, -0.002, 0.140, 0.140, 3.2),
        (1.365, 0.184, +0.004, 0.126, 0.134, 3.2),
        (1.415, 0.174, +0.010, 0.104, 0.118, 3.0),
        (1.442, 0.142, +0.012, 0.084, 0.096, 2.6),
        (1.456, 0.084, +0.006, 0.064, 0.070, 2.2),
    ]
    z_samp = np.linspace(1.138, 1.456, 20)
    prof = interp_profile(stations, z_samp)
    rings = [superellipse_ring_z(r[0], 0.0, r[2], r[1], r[3], r[4], r[5]) for r in prof]
    torso = build_lofted_shell("Torso_ChestShell", rings, mats["Mat_CeramicWhite"], cap_bot=True, cap_top=True, end_bevel=0.004, subsurf=2)

    # Recessed narrow dark armpit socket tucked tightly INSIDE shoulder junction
    for lbl, sgn in (("L", -1.0), ("R", 1.0)):
        add_cylinder(f"Torso_ArmSocket_{lbl}", (sgn * 0.166, 0.004, 1.358), 0.044, 0.028, (sgn * 0.98, 0.0, 0.14), mats["Mat_RecessDarkCore"], segs=36, bevel_w=0.0025)

    # Lower ribcage bright-gunmetal chassis collar + brushed-titanium trim rim
    lf_rings = [
        superellipse_ring_z(1.124, 0.0, -0.018, 0.120, 0.106, 0.104, p=2.8),
        superellipse_ring_z(1.140, 0.0, -0.018, 0.126, 0.112, 0.110, p=2.8),
        superellipse_ring_z(1.156, 0.0, -0.017, 0.130, 0.115, 0.113, p=2.8),
    ]
    build_lofted_shell("Torso_LowerFrame", lf_rings, mats["Mat_BrightGunmetal"], end_bevel=0.0025, subsurf=1)
    lt_rings = [
        superellipse_ring_z(1.132, 0.0, -0.018, 0.127, 0.113, 0.111, p=2.9),
        superellipse_ring_z(1.142, 0.0, -0.018, 0.129, 0.115, 0.113, p=2.9),
    ]
    build_lofted_shell("Torso_LowerTrim", lt_rings, mats["Mat_BrushedTitanium"], end_bevel=0.0018, subsurf=1)

    # Conform chest cyan LED pill, macro layered chest armor panel seams, and back stadium spine panel!
    bpy.context.view_layer.update()

    def pill(cx, cz, hw, hh, p=3.4):
        def fn(th):
            ct, st = math.cos(th), math.sin(th)
            return (cx + math.copysign(abs(ct) ** (2.0 / p), ct) * hw, cz + math.copysign(abs(st) ** (2.0 / p), st) * hh)
        return fn

    # Subtle beveled front pectoral/sternum layered shield (multi-piece automotive armor look!)
    def chest_shield(inset=0.0):
        def fn(th):
            ct, st = math.cos(th), math.sin(th)
            # Slightly wider at clavicles (st > 0), tapered gracefully toward lower sternum (st < 0)
            taper = 1.0 + 0.18 * st - 0.06 * (st * st)
            hw = max(0.02, (0.104 - inset) * taper)
            hh = max(0.02, 0.098 - inset)
            return (math.copysign(abs(ct) ** (2.0 / 3.4), ct) * hw, 1.304 + math.copysign(abs(st) ** (2.0 / 3.4), st) * hh)
        return fn

    create_conformed_insert(torso, "Torso_ChestSeam", mats["Mat_BrightGunmetal"], chest_shield(inset=0.0), front_offset=0.0012, back_depth=0.0022, n_seg=64, rings=2)
    create_conformed_insert(torso, "Torso_ChestPlate", mats["Mat_CeramicWhite"], chest_shield(inset=0.0040), front_offset=0.0024, back_depth=0.0022, n_seg=64, rings=4)

    create_conformed_insert(torso, "Torso_ChestLED_Bezel", mats["Mat_BrushedTitanium"], pill(0.0, 1.292, 0.032, 0.0068, p=3.2), front_offset=0.0030, back_depth=0.0020, n_seg=48, rings=2)
    create_conformed_insert(torso, "Torso_ChestLED_Core", mats["Mat_CyanLED"], pill(0.0, 1.292, 0.028, 0.0042, p=3.2), front_offset=0.0038, back_depth=0.0018, n_seg=48, rings=3)

    create_conformed_insert(torso, "Torso_BackSeam", mats["Mat_BrightGunmetal"], pill(0.0, 1.310, 0.038, 0.100, p=4.2), front_offset=0.0012, back_depth=0.0030, n_seg=56, rings=2, from_back=True)
    create_conformed_insert(torso, "Torso_BackPlate", mats["Mat_CeramicWhite"], pill(0.0, 1.310, 0.032, 0.094, p=4.2), front_offset=0.0026, back_depth=0.0024, n_seg=56, rings=3, from_back=True)


def build_waist_and_pelvis(mats):
    # COMPLETE REPLACEMENT OF 3 BLACK DONUTS:
    # Sculpted bright-gunmetal & brushed-titanium segmented spine column + twin angled diagonal hydraulic pistons!
    spine_specs = [
        (0.992, 1.038, 0.068, 0.071, -0.015, 0.070, 0.072),
        (1.042, 1.088, 0.071, 0.075, -0.016, 0.074, 0.076),
        (1.092, 1.138, 0.074, 0.078, -0.017, 0.078, 0.080),
    ]
    spine_objs = []
    for idx, (z0, z1, rx0, rx1, cy, ryf, ryb) in enumerate(spine_specs):
        rings = [
            superellipse_ring_z(z0, 0.0, cy, rx0 * 0.96, ryf * 0.96, ryb * 0.96, p=3.3),
            superellipse_ring_z(z0 + (z1 - z0) * 0.25, 0.0, cy, rx0 + (rx1 - rx0) * 0.25, ryf, ryb, p=3.4),
            superellipse_ring_z(z0 + (z1 - z0) * 0.75, 0.0, cy, rx0 + (rx1 - rx0) * 0.75, ryf * 1.01, ryb * 1.01, p=3.4),
            superellipse_ring_z(z1, 0.0, cy, rx1 * 0.95, ryf * 0.95, ryb * 0.95, p=3.3),
        ]
        spine_objs.append(build_lofted_shell(f"Waist_SpineCore_{idx}", rings, mats["Mat_BrightGunmetal"], end_bevel=0.0028, subsurf=1))

    # Recessed narrow inter-vertebral disc gaps + continuous dark inner core (zero daylight gap during flexion!)
    for idx, (zd, rx, ryf, ryb) in enumerate(((0.990, 0.060, 0.062, 0.064), (1.040, 0.062, 0.064, 0.066), (1.090, 0.065, 0.067, 0.069))):
        d_rings = [
            superellipse_ring_z(zd - 0.006, 0.0, -0.016, rx, ryf, ryb, p=3.0),
            superellipse_ring_z(zd + 0.006, 0.0, -0.016, rx, ryf, ryb, p=3.0),
        ]
        build_lofted_shell(f"Waist_Disc_{idx}", d_rings, mats["Mat_RecessDarkCore"], end_bevel=0.0012, subsurf=1)

    # Overlapping 3-segment dark inner core baffles (zero daylight gap during back-arch & zero poking in tuck!)
    for idx, (z0, zm, z1, rx, ryf, ryb, cy) in enumerate((
        (0.976, 1.013, 1.050, 0.056, 0.058, 0.058, -0.016),
        (1.028, 1.065, 1.102, 0.059, 0.061, 0.061, -0.016),
        (1.078, 1.115, 1.152, 0.057, 0.059, 0.059, -0.017),
    )):
        c_rings = [
            superellipse_ring_z(z0, 0.0, cy, rx * 0.90, ryf * 0.90, ryb * 0.90, p=2.6),
            superellipse_ring_z(zm, 0.0, cy, rx, ryf, ryb, p=2.6),
            superellipse_ring_z(z1, 0.0, cy, rx * 0.90, ryf * 0.90, ryb * 0.90, p=2.6),
        ]
        build_lofted_shell(f"Waist_CoreSeg_{idx}", c_rings, mats["Mat_RecessDarkCore"], end_bevel=0.0020, subsurf=1)

    bpy.context.view_layer.update()

    def rect_pill(cx, cz, hw, hh, p=5.0):
        def fn(th):
            ct, st = math.cos(th), math.sin(th)
            return (cx + math.copysign(abs(ct) ** (2.0 / p), ct) * hw, cz + math.copysign(abs(st) ** (2.0 / p), st) * hh)
        return fn

    for idx, zc in enumerate((1.015, 1.065, 1.115)):
        create_conformed_insert(spine_objs[idx], f"Waist_SpinePlateF_{idx}", mats["Mat_BrushedTitanium"], rect_pill(0.0, zc, 0.036, 0.014, p=4.4), front_offset=0.0022, back_depth=0.0025, n_seg=44, rings=2)
        create_conformed_insert(spine_objs[idx], f"Waist_SpinePlateB_{idx}", mats["Mat_BrushedTitanium"], rect_pill(0.0, zc, 0.036, 0.014, p=4.4), front_offset=0.0022, back_depth=0.0025, n_seg=44, rings=2, from_back=True)

    # Twin angled diagonal telescopic hydraulic linear pistons (radially +6mm for +-60 deg martial arts yaw clearance!)
    waist_pistons = []
    for lbl, sgn in (("L", -1.0), ("R", 1.0)):
        for side_tag, y_bot, y_top, x_bot, x_top in (
            ("F", -0.056, -0.054, 0.092, 0.120),
            ("B", +0.054, +0.052, 0.090, 0.118),
        ):
            p0 = Vector((sgn * x_bot, y_bot, 0.990))
            p1 = Vector((sgn * x_top, y_top, 1.138))
            ax_p = (p1 - p0).normalized()
            bar_frac = 0.64
            rod_frac = 0.66
            p_mid = p0.lerp(p1, bar_frac)
            add_capsule_between(f"Waist_PistonBarrel{side_tag}_{lbl}", p0, p_mid, 0.0125, 0.0125, mats["Mat_BrushedTitanium"], segs=22, bevel_w=0.0012)
            add_cylinder(f"Waist_PistonCollar{side_tag}_{lbl}", p_mid, 0.0148, 0.010, ax_p, mats["Mat_BrightGunmetal"], segs=24, bevel_w=0.0012)
            add_capsule_between(f"Waist_PistonRod{side_tag}_{lbl}", p1, p1.lerp(p0, rod_frac), 0.0072, 0.0072, mats["Mat_ChromePiston"], segs=18, bevel_w=0.0006)
            add_sphere(f"Waist_PistonEndBot{side_tag}_{lbl}", p0, (0.013, 0.013, 0.013), mats["Mat_BrightGunmetal"], segs=18, rings=12)
            add_sphere(f"Waist_PistonEndTop{side_tag}_{lbl}", p1, (0.013, 0.013, 0.013), mats["Mat_BrightGunmetal"], segs=18, rings=12)
            dist0 = (p1 - p0).length
            pname = f"WaistPiston{side_tag}_{lbl}"
            waist_pistons.append({
                "name": pname,
                "barrel_bone": f"{pname}_Barrel",
                "rod_bone": f"{pname}_Rod",
                "bot_parent": "mixamorigHips",
                "top_parent": "mixamorigSpine2",
                "p_bot_rest": p0.copy(),
                "p_top_rest": p1.copy(),
                "barrel_len": dist0 * bar_frac,
                "rod_len": dist0 * rod_frac,
            })

    # Athletic-shorts ceramic-white pelvis (Z: 0.836..0.996) — raised anterior-lateral arch & contoured width for high tuck / side kick
    p_stations = [
        (0.836, 0.064, -0.004, 0.100, 0.100, 2.3),
        (0.868, 0.092, -0.004, 0.109, 0.109, 2.5),
        (0.905, 0.116, -0.005, 0.114, 0.114, 2.6),
        (0.945, 0.122, -0.008, 0.113, 0.112, 2.7),
        (0.978, 0.120, -0.012, 0.108, 0.106, 2.6),
        (0.996, 0.118, -0.015, 0.103, 0.099, 2.5),
    ]
    z_samp = np.linspace(0.836, 0.996, 14)
    p_prof = interp_profile(p_stations, z_samp)
    p_rings = []
    for i, r in enumerate(p_prof):
        t = float(i) / float(len(p_prof) - 1)
        def arch_fn(th, z0, _t=t):
            lat = abs(math.sin(th)) ** 1.35
            front_boost = 1.0 + 0.26 * max(0.0, math.cos(th))
            return z0 + ((1.0 - _t) ** 1.25) * 0.098 * lat * front_boost
        p_rings.append(superellipse_ring_z(r[0], 0.0, r[2], r[1], r[3], r[4], r[5], z_fn=arch_fn))

    pelvis = build_lofted_shell("Pelvis_ArmorShell", p_rings, mats["Mat_CeramicWhite"], end_bevel=0.0045, subsurf=2)

    # Stepped brushed-titanium waist reception collar ring atop pelvis
    pc_rings = [
        superellipse_ring_z(0.986, 0.0, -0.015, 0.116, 0.102, 0.098, p=2.6),
        superellipse_ring_z(1.000, 0.0, -0.015, 0.110, 0.097, 0.093, p=2.6),
    ]
    build_lofted_shell("Pelvis_TopCollar", pc_rings, mats["Mat_BrushedTitanium"], end_bevel=0.0020, subsurf=1)

    bpy.context.view_layer.update()
    def pelvis_front_fn(inset=0.0):
        def fn(th):
            ct, st = math.cos(th), math.sin(th)
            taper = 1.0 + 0.42 * st
            hw = max(0.015, (0.058 - inset) * taper)
            hh = max(0.014, 0.036 - inset)
            return (math.copysign(abs(ct) ** (2.0 / 3.0), ct) * hw, 0.934 + math.copysign(abs(st) ** (2.0 / 3.0), st) * hh)
        return fn
    create_conformed_insert(pelvis, "Pelvis_SeamF", mats["Mat_BrightGunmetal"], pelvis_front_fn(inset=0.0), front_offset=0.0012, back_depth=0.0022, n_seg=56, rings=2)
    create_conformed_insert(pelvis, "Pelvis_FrontPlate", mats["Mat_CeramicWhite"], pelvis_front_fn(inset=0.0036), front_offset=0.0023, back_depth=0.0022, n_seg=56, rings=4)

    # Bright-metallic hip chassis & dual stepped brushed-titanium concentric bearing rings (NO black balls!)
    add_cylinder("Pelvis_HipAxle", (0.0, -0.006, 0.874), 0.044, 0.228, (1.0, 0.0, 0.0), mats["Mat_BrightGunmetal"], segs=36, bevel_w=0.002)
    for lbl, sgn in (("L", -1.0), ("R", 1.0)):
        h_ax = Vector((sgn * 0.88, 0.0, -0.47)).normalized()
        add_sphere(f"Hip_Socket_{lbl}", (sgn * 0.112, -0.006, 0.872), (0.056, 0.058, 0.058), mats["Mat_BrightGunmetal"], segs=32, rings=20)
        add_sphere(f"Hip_BallInner_{lbl}", (sgn * 0.122, -0.006, 0.870), (0.058, 0.059, 0.058), mats["Mat_BrightGunmetal"], segs=32, rings=20)
        add_cylinder(f"Hip_Recess_{lbl}", (sgn * 0.111, -0.006, 0.872), 0.0555, 0.007, h_ax, mats["Mat_RecessDarkCore"], segs=32, bevel_w=0.0008)
        add_cylinder(f"Hip_RingA_{lbl}", (sgn * 0.119, -0.006, 0.870), 0.057, 0.012, h_ax, mats["Mat_BrushedTitanium"], segs=36, bevel_w=0.0015)
        add_cylinder(f"Hip_RingB_{lbl}", (sgn * 0.129, -0.006, 0.866), 0.052, 0.014, h_ax, mats["Mat_BrushedTitanium"], segs=36, bevel_w=0.0015)
        add_cylinder(f"Hip_Collar_{lbl}", (sgn * 0.136, -0.006, 0.863), 0.047, 0.024, h_ax, mats["Mat_BrightGunmetal"], segs=36, bevel_w=0.002)
        # Flush circular satin brushed-titanium outer hip disc CONCENTRIC with hip pivot Z=0.872 + inner bridge hub (zero floating gap!)
        add_cylinder(f"Hip_OuterCap_{lbl}", (sgn * 0.172, -0.006, 0.872), 0.044, 0.036, (sgn, 0.0, 0.0), mats["Mat_BrushedTitanium"], segs=40, bevel_w=0.0025)
        add_cylinder(f"Hip_OuterBezel_{lbl}", (sgn * 0.184, -0.006, 0.872), 0.034, 0.016, (sgn, 0.0, 0.0), mats["Mat_BrightGunmetal"], segs=36, bevel_w=0.002)
        add_bolt_ring(f"Hip_Bolt_{lbl}", (sgn * 0.191, -0.006, 0.872), (sgn, 0.0, 0.0), 0.038, 6, 0.0025, 0.0045, mats["Mat_RecessDarkCore"])
    return waist_pistons


def build_arms_and_hands(mats):
    # Exact baseline A-pose landmarks (aligned wrist & fingertip span with baseline!)
    p_sh = Vector((0.236, 0.002, 1.358))
    p_el = Vector((0.312, 0.005, 1.092))
    p_wr = Vector((0.388, -0.036, 0.862))
    finger_bones = {}

    # Deltoid white shoulder dome + bright-gunmetal inner baffle + chamfered brushed-titanium yoke ring & cap!
    for lbl, sgn in (("R", 1.0), ("L", -1.0)):
        sx, sy, sz = sgn * p_sh.x, p_sh.y, p_sh.z
        add_sphere(f"Shoulder_InnerBaffle_{lbl}", (sgn * 0.215, sy, sz), (0.058, 0.058, 0.058), mats["Mat_BrightGunmetal"], segs=32, rings=20)
        add_cylinder(f"Shoulder_Recess_{lbl}", (sgn * 0.194, sy, sz), 0.055, 0.008, (sgn * 0.98, 0.0, 0.14), mats["Mat_RecessDarkCore"], segs=32, bevel_w=0.0010)
        add_cylinder(f"Shoulder_YokeRing_{lbl}", (sgn * 0.204, sy, sz), 0.060, 0.015, (sgn * 0.98, 0.0, 0.14), mats["Mat_BrushedTitanium"], segs=36, bevel_w=0.0018)
        add_sphere(f"Shoulder_Dome_{lbl}", (sx, sy, sz), (0.063, 0.064, 0.063), mats["Mat_CeramicWhite"], segs=40, rings=24)
        add_cylinder(f"Shoulder_Trim_{lbl}", (sx - sgn * 0.009, sy, sz + 0.022), 0.058, 0.008, (sgn * 0.44, 0.0, 0.90), mats["Mat_BrightGunmetal"], segs=36, bevel_w=0.0010)
        # Clean slightly-oversized brushed-titanium floating deltoid cap shell (+5mm outward clearance for overhead swing)
        cap_bm = bmesh.new()
        r_cap = 0.0655
        u_s, v_s = 36, 10
        v_top = cap_bm.verts.new(Vector((0.0, 0.0, r_cap)))
        c_rings = []
        for vi in range(1, v_s + 1):
            phi = (math.pi * 0.34) * (float(vi) / float(v_s))
            sp, cp = math.sin(phi), math.cos(phi)
            rv = []
            for ui in range(u_s):
                th = 2.0 * math.pi * ui / u_s
                rv.append(cap_bm.verts.new(Vector((math.cos(th) * sp * r_cap, math.sin(th) * sp * r_cap, cp * r_cap))))
            c_rings.append(rv)
        for ui in range(u_s):
            un = (ui + 1) % u_s
            cap_bm.faces.new((v_top, c_rings[0][ui], c_rings[0][un]))
        for vi in range(v_s - 1):
            ra, rb = c_rings[vi], c_rings[vi + 1]
            for ui in range(u_s):
                un = (ui + 1) % u_s
                cap_bm.faces.new((ra[ui], rb[ui], rb[un], ra[un]))
        inner_r = 0.92
        in_ring = [cap_bm.verts.new(v.co * inner_r) for v in c_rings[-1]]
        for ui in range(u_s):
            un = (ui + 1) % u_s
            cap_bm.faces.new((c_rings[-1][ui], in_ring[ui], in_ring[un], c_rings[-1][un]))
        v_in_top = cap_bm.verts.new(Vector((0.0, 0.0, r_cap * inner_r)))
        for ui in range(u_s):
            un = (ui + 1) % u_s
            cap_bm.faces.new((v_in_top, in_ring[un], in_ring[ui]))
        xform = Matrix.Translation(Vector((sx + sgn * 0.005, sy, sz))) @ Euler((0.0, -sgn * 0.44, 0.0), "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(cap_bm, matrix=xform, verts=cap_bm.verts)
        finalize_object(cap_bm, f"Shoulder_TopCap_{lbl}", mats["Mat_BrushedTitanium"], subsurf=1)

    # Upper arm split cleanly at mid-bicep with ONE crisp bright-gunmetal seam!
    ua_a_rings = [superellipse_ring_axis(p_sh, p_el, t, rx, ry, ry, p=2.2) for t, rx, ry in [
        (0.08, 0.056, 0.058), (0.22, 0.055, 0.057), (0.36, 0.051, 0.053), (0.49, 0.047, 0.049)
    ]]
    ua_b_rings = [superellipse_ring_axis(p_sh, p_el, t, rx, ry, ry, p=2.2) for t, rx, ry in [
        (0.515, 0.0465, 0.048), (0.64, 0.0445, 0.046), (0.78, 0.042, 0.043), (0.89, 0.039, 0.040)
    ]]
    p_ma, p_mb = p_sh.lerp(p_el, 0.44), p_sh.lerp(p_el, 0.57)
    p_mg0, p_mg1 = p_sh.lerp(p_el, 0.492), p_sh.lerp(p_el, 0.512)

    # Tapered forearm split cleanly at mid-forearm for razor-sharp macro panel seam!
    fa_a_rings = [superellipse_ring_axis(p_el, p_wr, t, rx, ry, ry, p=2.25) for t, rx, ry in [
        (0.11, 0.049, 0.050), (0.28, 0.047, 0.048), (0.50, 0.042, 0.043)
    ]]
    fa_b_rings = [superellipse_ring_axis(p_el, p_wr, t, rx, ry, ry, p=2.25) for t, rx, ry in [
        (0.535, 0.041, 0.042), (0.72, 0.036, 0.037), (0.93, 0.030, 0.031)
    ]]
    p_fa0, p_fa1 = p_el.lerp(p_wr, 0.45), p_el.lerp(p_wr, 0.58)
    p_fc0, p_fc1 = p_el.lerp(p_wr, 0.08), p_el.lerp(p_wr, 0.14)

    for lbl, mir, sgn in (("R", False, 1.0), ("L", True, -1.0)):
        build_lofted_shell(f"UpperArm_A_{lbl}", ua_a_rings, mats["Mat_CeramicWhite"], end_bevel=0.0028, subsurf=2, mirror_x=mir)
        build_lofted_shell(f"UpperArm_B_{lbl}", ua_b_rings, mats["Mat_CeramicWhite"], end_bevel=0.0028, subsurf=2, mirror_x=mir)
        add_capsule_between(f"UpperArm_SeamSleeve_{lbl}", (sgn * p_ma.x, p_ma.y, p_ma.z), (sgn * p_mb.x, p_mb.y, p_mb.z), 0.038, 0.037, mats["Mat_BrightGunmetal"], segs=28, bevel_w=0.0)
        add_capsule_between(f"UpperArm_SeamGroove_{lbl}", (sgn * p_mg0.x, p_mg0.y, p_mg0.z), (sgn * p_mg1.x, p_mg1.y, p_mg1.z), 0.045, 0.0445, mats["Mat_RecessDarkCore"], segs=28, bevel_w=0.0)

        build_lofted_shell(f"Forearm_A_{lbl}", fa_a_rings, mats["Mat_CeramicWhite"], end_bevel=0.0032, subsurf=2, mirror_x=mir)
        build_lofted_shell(f"Forearm_B_{lbl}", fa_b_rings, mats["Mat_CeramicWhite"], end_bevel=0.0032, subsurf=2, mirror_x=mir)
        add_capsule_between(f"Forearm_Seam_{lbl}", (sgn * p_fa0.x, p_fa0.y, p_fa0.z), (sgn * p_fa1.x, p_fa1.y, p_fa1.z), 0.039, 0.038, mats["Mat_BrightGunmetal"], segs=28, bevel_w=0.0)
        add_capsule_between(f"Forearm_Cuff_{lbl}", (sgn * p_fc0.x, p_fc0.y, p_fc0.z), (sgn * p_fc1.x, p_fc1.y, p_fc1.z), 0.046, 0.047, mats["Mat_BrushedTitanium"], segs=30, bevel_w=0.0012)

        # Giant brushed-titanium harmonic-drive side disc + interlocking U-clevis yokes!
        ex, ey, ez = sgn * p_el.x, p_el.y, p_el.z
        el_c = Vector((ex, ey, ez))
        el_ax = Vector((sgn * 0.96, 0.08, 0.26)).normalized()
        el_up_end = Vector((sgn * p_sh.lerp(p_el, 0.85).x, p_sh.lerp(p_el, 0.85).y, p_sh.lerp(p_el, 0.85).z))
        el_lo_end = Vector((sgn * p_el.lerp(p_wr, 0.14).x, p_el.lerp(p_wr, 0.14).y, p_el.lerp(p_wr, 0.14).z))

        add_cylinder(f"Elbow_Drum_{lbl}", el_c, 0.039, 0.070, el_ax, mats["Mat_BrightGunmetal"], segs=40, bevel_w=0.0025)
        for gi, g_off in enumerate((-0.020, +0.020)):
            add_cylinder(f"Elbow_Groove{gi}_{lbl}", el_c + el_ax * g_off, 0.0402, 0.0040, el_ax, mats["Mat_RecessDarkCore"], segs=36, bevel_w=0.0004)
        # Interlocking central brushed-titanium U-clevis bridge (bound to ForeArm)
        add_cylinder(f"Elbow_ClevisCenter_{lbl}", el_c, 0.0422, 0.030, el_ax, mats["Mat_BrushedTitanium"], segs=36, bevel_w=0.0018)
        add_beveled_prism_between(
            f"Elbow_ClevisBridge_{lbl}", el_c, el_lo_end,
            w0=0.032, t0=0.056, w1=0.030, t1=0.048,
            dorsal_dir=el_ax, mat=mats["Mat_BrushedTitanium"], bevel_w=0.0016, chamfer_frac=0.22
        )
        # Upper outer/inner clevis forks descending cleanly onto elbow drum sides (bound to Arm)
        for side_f, f_sgn in (("Out", 1.0), ("In", -1.0)):
            off_v = el_ax * (f_sgn * 0.031)
            add_beveled_prism_between(
                f"Elbow_UpperFork{side_f}_{lbl}", el_up_end + off_v * 0.85, el_c + off_v,
                w0=0.014, t0=0.032, w1=0.015, t1=0.036,
                dorsal_dir=el_ax, mat=mats["Mat_BrushedTitanium"], bevel_w=0.0014, chamfer_frac=0.22
            )
        # Large stepped radial brushed-titanium harmonic-drive outer & inner discs
        add_cylinder(f"Elbow_BezelOut_{lbl}", el_c + el_ax * 0.036, 0.043, 0.010, el_ax, mats["Mat_BrightGunmetal"], segs=40, bevel_w=0.0018)
        add_cylinder(f"Elbow_CapOut_{lbl}", el_c + el_ax * 0.041, 0.040, 0.016, el_ax, mats["Mat_BrushedTitanium"], segs=40, bevel_w=0.0022)
        add_cylinder(f"Elbow_HubGrooveOut_{lbl}", el_c + el_ax * 0.042, 0.031, 0.017, el_ax, mats["Mat_RecessDarkCore"], segs=36, bevel_w=0.0006)
        add_cylinder(f"Elbow_HubOut_{lbl}", el_c + el_ax * 0.0435, 0.029, 0.0185, el_ax, mats["Mat_BrushedTitanium"], segs=36, bevel_w=0.0018)
        add_bolt_ring(f"Elbow_Bolt_{lbl}", el_c + el_ax * 0.051, el_ax, 0.022, 6, 0.0020, 0.004, mats["Mat_RecessDarkCore"])
        add_cylinder(f"Elbow_CapIn_{lbl}", el_c - el_ax * 0.038, 0.036, 0.015, el_ax, mats["Mat_BrushedTitanium"], segs=36, bevel_w=0.0022)

        # Compact wrist cuff + bright-gunmetal hard-surface mechanical 5-finger articulated hand
        wx, wy, wz = sgn * p_wr.x, p_wr.y, p_wr.z
        wr_ax = (sgn * 0.24, -0.22, -0.95)
        add_cylinder(f"Wrist_Collar_{lbl}", (wx, wy, wz), 0.026, 0.026, wr_ax, mats["Mat_BrightGunmetal"], segs=28, bevel_w=0.002)
        add_cylinder(f"Wrist_Ring_{lbl}", (wx, wy, wz + 0.008), 0.0285, 0.008, wr_ax, mats["Mat_BrushedTitanium"], segs=28, bevel_w=0.0010)
        add_sphere(f"Wrist_Ball_{lbl}", (wx + sgn * 0.004, wy - 0.004, wz - 0.014), (0.021, 0.019, 0.019), mats["Mat_BrightGunmetal"], segs=24, rings=16)

        palm_top = Vector((wx + sgn * 0.004, wy - 0.005, wz - 0.018))
        palm_bot = Vector((wx + sgn * 0.013, wy - 0.016, wz - 0.098))
        dorsal_palm = Vector((sgn * 0.98, 0.06, 0.16)).normalized()
        add_beveled_prism_between(
            f"Hand_PalmBack_{lbl}",
            palm_top + dorsal_palm * 0.007,
            palm_bot + dorsal_palm * 0.006,
            w0=0.056, t0=0.015, w1=0.078, t1=0.014,
            dorsal_dir=dorsal_palm,
            mat=mats["Mat_CeramicWhite"],
            bevel_w=0.0018,
            chamfer_frac=0.22,
        )
        add_beveled_prism_between(
            f"Hand_PalmCore_{lbl}",
            palm_top - dorsal_palm * 0.003,
            palm_bot - dorsal_palm * 0.004,
            w0=0.052, t0=0.017, w1=0.072, t1=0.015,
            dorsal_dir=dorsal_palm,
            mat=mats["Mat_BrightGunmetal"],
            bevel_w=0.0012,
            chamfer_frac=0.24,
        )
        add_beveled_prism_between(
            f"Hand_PalmPad_{lbl}",
            palm_top.lerp(palm_bot, 0.16) - dorsal_palm * 0.012,
            palm_top.lerp(palm_bot, 0.88) - dorsal_palm * 0.011,
            w0=0.044, t0=0.007, w1=0.062, t1=0.006,
            dorsal_dir=dorsal_palm,
            mat=mats["Mat_RecessDarkCore"],
            bevel_w=0.0008,
            chamfer_frac=0.26,
        )
        palm_c = Vector((wx + sgn * 0.008, wy - 0.012, wz - 0.056))
        t_mount_0 = palm_c + Vector((-sgn * 0.003, -0.022, 0.018))
        t_mount_1 = palm_c + Vector((-sgn * 0.006, -0.032, -0.008))
        add_beveled_prism_between(
            f"Hand_ThumbMount_{lbl}",
            t_mount_0, t_mount_1,
            w0=0.019, t0=0.016, w1=0.016, t1=0.014,
            dorsal_dir=Vector((sgn * 0.72, -0.68, 0.0)).normalized(),
            mat=mats["Mat_BrightGunmetal"],
            bevel_w=0.0010,
            chamfer_frac=0.22,
        )

        finger_specs = [
            ("Index", -0.030, -0.042, (0.036, 0.027, 0.022), 0.0080, 0.12),
            ("Middle", -0.010, -0.045, (0.039, 0.030, 0.023), 0.0083, 0.16),
            ("Ring", 0.010, -0.043, (0.036, 0.027, 0.022), 0.0078, 0.20),
            ("Pinky", 0.028, -0.037, (0.029, 0.022, 0.018), 0.0068, 0.24),
        ]
        for fname, y_off, z_off, lens, r0, curl0 in finger_specs:
            cur = palm_c + Vector((sgn * 0.004, y_off, z_off))
            for pi, seg_l in enumerate(lens):
                ang_in = curl0 + pi * 0.24
                d = Vector((-sgn * math.sin(ang_in), -0.08, -math.cos(ang_in))).normalized()
                nxt = cur + d * seg_l
                finger_bones[(lbl, fname, pi)] = (cur.copy(), nxt.copy())
                f_dorsal = Vector((sgn * math.cos(ang_in), -0.02, -math.sin(ang_in))).normalized()
                hinge_ax = d.cross(f_dorsal).normalized()
                w_a = r0 * 2.02 * (1.0 - pi * 0.11)
                w_b = r0 * 1.84 * (1.0 - pi * 0.11)
                t_a = r0 * 1.48 * (1.0 - pi * 0.10)
                t_b = r0 * 1.30 * (1.0 - pi * 0.10)
                add_cylinder(
                    f"Hand_{fname}K_{pi}_{lbl}",
                    cur,
                    radius=t_a * 0.44,
                    depth=w_a * 0.96,
                    axis=hinge_ax,
                    mat=mats["Mat_BrushedTitanium"],
                    segs=16,
                    bevel_w=0.0005,
                    bevel_seg=2,
                )
                add_beveled_prism_between(
                    f"Hand_{fname}S_{pi}_{lbl}",
                    cur + d * 0.0028 + f_dorsal * (t_a * 0.12),
                    nxt - d * 0.0018 + f_dorsal * (t_b * 0.12),
                    w0=w_a, t0=t_a * 0.80, w1=w_b, t1=t_b * 0.78,
                    dorsal_dir=f_dorsal,
                    mat=mats["Mat_CeramicWhite"],
                    bevel_w=0.0008,
                    chamfer_frac=0.22,
                )
                add_beveled_prism_between(
                    f"Hand_{fname}Pad_{pi}_{lbl}",
                    cur + d * 0.0038 - f_dorsal * (t_a * 0.30),
                    nxt - d * 0.0028 - f_dorsal * (t_b * 0.28),
                    w0=w_a * 0.84, t0=t_a * 0.44, w1=w_b * 0.82, t1=t_b * 0.42,
                    dorsal_dir=f_dorsal,
                    mat=mats["Mat_BrightGunmetal"],
                    bevel_w=0.0005,
                    chamfer_frac=0.24,
                )
                cur = nxt

        t_cur = palm_c + Vector((-sgn * 0.006, -0.032, -0.006))
        t_dorsal = Vector((sgn * 0.72, -0.68, 0.0)).normalized()
        for pi, (seg_l, dv, tr) in enumerate([
            (0.030, Vector((-sgn * 0.34, -0.56, -0.75)), 0.0086),
            (0.024, Vector((-sgn * 0.44, -0.44, -0.78)), 0.0074),
        ]):
            d = dv.normalized()
            t_nxt = t_cur + d * seg_l
            finger_bones[(lbl, "Thumb", pi)] = (t_cur.copy(), t_nxt.copy())
            nd_t = (t_dorsal - d * t_dorsal.dot(d)).normalized()
            hinge_ax = d.cross(nd_t).normalized()
            w_a = tr * 2.0
            w_b = tr * 1.76
            t_a = tr * 1.48
            t_b = tr * 1.28
            add_cylinder(
                f"Hand_ThumbK_{pi}_{lbl}",
                t_cur,
                radius=t_a * 0.44,
                depth=w_a * 0.94,
                axis=hinge_ax,
                mat=mats["Mat_BrushedTitanium"],
                segs=16,
                bevel_w=0.0005,
                bevel_seg=2,
            )
            add_beveled_prism_between(
                f"Hand_ThumbS_{pi}_{lbl}",
                t_cur + d * 0.0022 + nd_t * (t_a * 0.12),
                t_nxt - d * 0.0014 + nd_t * (t_b * 0.12),
                w0=w_a, t0=t_a * 0.80, w1=w_b, t1=t_b * 0.78,
                dorsal_dir=nd_t,
                mat=mats["Mat_CeramicWhite"],
                bevel_w=0.0008,
                chamfer_frac=0.22,
            )
            add_beveled_prism_between(
                f"Hand_ThumbPad_{pi}_{lbl}",
                t_cur + d * 0.0032 - nd_t * (t_a * 0.28),
                t_nxt - d * 0.0024 - nd_t * (t_b * 0.26),
                w0=w_a * 0.82, t0=t_a * 0.44, w1=w_b * 0.80, t1=t_b * 0.42,
                dorsal_dir=nd_t,
                mat=mats["Mat_BrightGunmetal"],
                bevel_w=0.0005,
                chamfer_frac=0.24,
            )
            t_cur = t_nxt

    return finger_bones


def clip_ring_y(pts_3d, y_cut, keep_ge=True, n_out=44):
    """Clip a closed 3D horizontal ring against y >= y_cut (keep_ge=True) or y <= y_cut (keep_ge=False), resampling uniformly."""
    pts = [(float(p[0]), float(p[1]), float(p[2])) for p in pts_3d]
    m = len(pts)
    def inside(p):
        return p[1] >= y_cut - 1e-7 if keep_ge else p[1] <= y_cut + 1e-7

    out = []
    for i in range(m):
        a = pts[i]
        b = pts[(i + 1) % m]
        ia, ib = inside(a), inside(b)
        if ia:
            out.append(a)
        if ia != ib:
            dy = b[1] - a[1]
            t = (y_cut - a[1]) / dy if abs(dy) > 1e-9 else 0.5
            t = max(0.0, min(1.0, t))
            out.append((a[0] + (b[0] - a[0]) * t, y_cut, a[2] + (b[2] - a[2]) * t))
    if len(out) < 3:
        return None
    # Resample closed polyline by arc-length to exact n_out vertices so loft rings always align cleanly
    segs = []
    total = 0.0
    for i in range(len(out)):
        a = out[i]
        b = out[(i + 1) % len(out)]
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        segs.append((a, b, d, total))
        total += d
    if total < 1e-5:
        return None
    # Anchor index 0 at the vertex closest to front-most (-Y) / center X so twist stays zero across slices
    res = []
    for k in range(n_out):
        s = (total * k) / float(n_out)
        for a, b, d, acc in segs:
            if s <= acc + d + 1e-9:
                t = (s - acc) / max(d, 1e-9)
                t = max(0.0, min(1.0, t))
                res.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t))
                break
    # Start ring at front-most (-Y) mid-X point consistently across Z slices
    best_i = min(range(len(res)), key=lambda idx: (res[idx][1], abs(res[idx][0] - sum(p[0] for p in res) / len(res))))
    res = res[best_i:] + res[:best_i]
    # Guarantee consistent counter-clockwise winding seen from +Z
    area2 = 0.0
    for i in range(len(res)):
        a = res[i]
        b = res[(i + 1) % len(res)]
        area2 += a[0] * b[1] - b[0] * a[1]
    if area2 < 0.0:
        res = [res[0]] + list(reversed(res[1:]))
    return np.asarray(res, dtype=np.float64)


def build_legs_and_boots(mats):
    # 1. Macro-segmented Thighs split at Z=0.697 with crisp recessed bright-gunmetal armor seam!
    # Rear knee folding recess carved smoothly for deep 130-135 deg backflip tuck
    t_stations_lo = [
        (0.548, 0.124, -0.012, 0.062, 0.065, 0.052, 2.35),
        (0.600, 0.123, -0.012, 0.068, 0.072, 0.058, 2.40),
        (0.675, 0.122, -0.012, 0.074, 0.080, 0.068, 2.45),
        (0.694, 0.122, -0.011, 0.075, 0.081, 0.071, 2.45),
    ]
    t_stations_hi = [
        (0.700, 0.122, -0.011, 0.075, 0.0815, 0.073, 2.45),
        (0.755, 0.122, -0.010, 0.078, 0.086, 0.080, 2.45),
        (0.825, 0.124, -0.008, 0.076, 0.086, 0.084, 2.40),
        (0.866, 0.128, -0.006, 0.069, 0.078, 0.078, 2.30),
    ]
    tl_prof = interp_profile(t_stations_lo, np.linspace(0.548, 0.694, 9))
    th_prof = interp_profile(t_stations_hi, np.linspace(0.700, 0.866, 10))
    tl_rings = []
    for i, r in enumerate(tl_prof):
        t = float(i) / float(len(tl_prof) - 1)
        def knee_wrap(th, z0, _t=t):
            if _t < 0.45:
                wb = ((0.45 - _t) / 0.45) ** 1.35
                return z0 - 0.014 * wb * max(0.0, math.cos(th)) + 0.014 * wb * max(0.0, -math.cos(th))
            return z0
        tl_rings.append(superellipse_ring_z(r[0], r[1], r[2], r[3], r[4], r[5], r[6], z_fn=knee_wrap))
    th_rings = []
    for i, r in enumerate(th_prof):
        t = float(i) / float(len(th_prof) - 1)
        def hip_wrap(th, z0, _t=t):
            if _t > 0.35:
                wt = ((_t - 0.35) / 0.65) ** 1.3
                return z0 + 0.013 * wt * math.sin(th)
            return z0
        th_rings.append(superellipse_ring_z(r[0], r[1], r[2], r[3], r[4], r[5], r[6], z_fn=hip_wrap))
    ts_rings = [
        superellipse_ring_z(0.680, 0.122, -0.011, 0.069, 0.075, 0.065, 2.45),
        superellipse_ring_z(0.714, 0.122, -0.011, 0.069, 0.075, 0.065, 2.45),
    ]

    for lbl, mir in (("R", False), ("L", True)):
        build_lofted_shell(f"Thigh_Lower_{lbl}", tl_rings, mats["Mat_CeramicWhite"], end_bevel=0.0038, subsurf=2, mirror_x=mir)
        build_lofted_shell(f"Thigh_Upper_{lbl}", th_rings, mats["Mat_CeramicWhite"], end_bevel=0.0038, subsurf=2, mirror_x=mir)
        build_lofted_shell(f"Thigh_SeamCore_{lbl}", ts_rings, mats["Mat_BrightGunmetal"], end_bevel=0.0015, subsurf=1, mirror_x=mir)

    # 2. Giant stepped brushed-titanium harmonic-drive knee discs + floating half-angle patella bridge!
    for lbl, sgn in (("R", 1.0), ("L", -1.0)):
        kx, ky, kz = sgn * 0.124, -0.012, 0.496
        add_cylinder(f"Knee_Drum_{lbl}", (kx, ky, kz), 0.047, 0.092, (1.0, 0.0, 0.0), mats["Mat_BrightGunmetal"], segs=40, bevel_w=0.003)
        for gi, gx_off in enumerate((-0.025, +0.025)):
            add_cylinder(f"Knee_Groove{gi}_{lbl}", (kx + gx_off, ky, kz), 0.0480, 0.0045, (1.0, 0.0, 0.0), mats["Mat_RecessDarkCore"], segs=36, bevel_w=0.0005)
        # Central titanium actuator ring + floating half-angle patella U-clevis bridge (trimmed to kz+0.032 for 6mm clearance!)
        add_cylinder(f"Knee_Band_{lbl}", (kx, ky, kz), 0.0492, 0.026, (1.0, 0.0, 0.0), mats["Mat_BrushedTitanium"], segs=40, bevel_w=0.0018)
        add_beveled_prism_between(
            f"Knee_ClevisBridge_{lbl}",
            (kx, ky - 0.048, kz - 0.042), (kx, ky - 0.048, kz + 0.032),
            w0=0.036, t0=0.020, w1=0.034, t1=0.020,
            dorsal_dir=(0.0, -1.0, 0.0), mat=mats["Mat_BrushedTitanium"], bevel_w=0.0020, chamfer_frac=0.22
        )
        # Upper & lower clevis fork collars tying Thigh & Calf solidly into Knee drum
        add_beveled_prism_between(
            f"Knee_ClevisTop_{lbl}",
            (kx, ky, kz + 0.062), (kx, ky, kz + 0.022),
            w0=0.088, t0=0.046, w1=0.092, t1=0.048,
            dorsal_dir=(0.0, -1.0, 0.0), mat=mats["Mat_BrightGunmetal"], bevel_w=0.0020, chamfer_frac=0.22
        )
        add_beveled_prism_between(
            f"Knee_ClevisBot_{lbl}",
            (kx, ky, kz - 0.022), (kx, ky, kz - 0.064),
            w0=0.082, t0=0.044, w1=0.080, t1=0.044,
            dorsal_dir=(0.0, -1.0, 0.0), mat=mats["Mat_BrightGunmetal"], bevel_w=0.0020, chamfer_frac=0.22
        )
        # Giant stepped brushed-titanium harmonic-drive side discs
        add_cylinder(f"Knee_BezelOut_{lbl}", (kx + sgn * 0.046, ky, kz), 0.052, 0.012, (sgn, 0.0, 0.0), mats["Mat_BrightGunmetal"], segs=40, bevel_w=0.0022)
        add_cylinder(f"Knee_CapOut_{lbl}", (kx + sgn * 0.052, ky, kz), 0.048, 0.018, (sgn, 0.0, 0.0), mats["Mat_BrushedTitanium"], segs=40, bevel_w=0.0028)
        add_cylinder(f"Knee_DiscGroove_{lbl}", (kx + sgn * 0.053, ky, kz), 0.037, 0.0195, (sgn, 0.0, 0.0), mats["Mat_RecessDarkCore"], segs=36, bevel_w=0.0006)
        add_cylinder(f"Knee_CapOutIn_{lbl}", (kx + sgn * 0.055, ky, kz), 0.035, 0.021, (sgn, 0.0, 0.0), mats["Mat_BrushedTitanium"], segs=36, bevel_w=0.0022)
        add_bolt_ring(f"Knee_Bolt_{lbl}", (kx + sgn * 0.066, ky, kz), (sgn, 0.0, 0.0), 0.027, 6, 0.0024, 0.0042, mats["Mat_RecessDarkCore"])
        add_cylinder(f"Knee_CapIn_{lbl}", (kx - sgn * 0.049, ky, kz), 0.042, 0.016, (sgn, 0.0, 0.0), mats["Mat_BrushedTitanium"], segs=36, bevel_w=0.0025)
        for si, sz in enumerate((kz - 0.012, kz, kz + 0.012)):
            add_cylinder(f"Knee_BackSlat_{lbl}_{si}", (kx, ky + 0.041, sz), 0.0052, 0.070, (1.0, 0.0, 0.0), mats["Mat_BrushedTitanium"], segs=12, bevel_w=0.0)

    # 3. Macro-segmented Calves split at Z=0.310 with rear knee folding recess for deep tuck!
    c_stations_lo = [
        (0.172, 0.132, +0.016, 0.046, 0.049, 0.052, 2.3),
        (0.220, 0.132, +0.016, 0.048, 0.052, 0.056, 2.35),
        (0.295, 0.130, +0.010, 0.057, 0.058, 0.064, 2.4),
        (0.307, 0.129, +0.008, 0.059, 0.059, 0.065, 2.42),
    ]
    c_stations_hi = [
        (0.313, 0.129, +0.007, 0.0595, 0.0595, 0.065, 2.42),
        (0.370, 0.128, -0.001, 0.065, 0.062, 0.066, 2.45),
        (0.420, 0.126, -0.006, 0.063, 0.064, 0.058, 2.4),
        (0.444, 0.124, -0.008, 0.059, 0.062, 0.054, 2.3),
    ]
    cl_prof = interp_profile(c_stations_lo, np.linspace(0.172, 0.307, 8))
    ch_prof = interp_profile(c_stations_hi, np.linspace(0.313, 0.444, 8))
    cl_rings = [superellipse_ring_z(r[0], r[1], r[2], r[3], r[4], r[5], r[6]) for r in cl_prof]
    ch_rings = []
    for i, r in enumerate(ch_prof):
        t = float(i) / float(len(ch_prof) - 1)
        def shin_curve(th, z0, _t=t):
            if _t > 0.50:
                wt = (_t - 0.50) / 0.50
                return z0 + 0.016 * wt * max(0.0, math.cos(th)) - 0.015 * wt * max(0.0, -math.cos(th))
            return z0
        ch_rings.append(superellipse_ring_z(r[0], r[1], r[2], r[3], r[4], r[5], r[6], z_fn=shin_curve))
    cs_rings = [
        superellipse_ring_z(0.296, 0.130, +0.009, 0.054, 0.054, 0.060, 2.4),
        superellipse_ring_z(0.324, 0.129, +0.007, 0.054, 0.054, 0.060, 2.4),
    ]

    for lbl, mir in (("R", False), ("L", True)):
        build_lofted_shell(f"Calf_Lower_{lbl}", cl_rings, mats["Mat_CeramicWhite"], end_bevel=0.0038, subsurf=2, mirror_x=mir)
        build_lofted_shell(f"Calf_Upper_{lbl}", ch_rings, mats["Mat_CeramicWhite"], end_bevel=0.0038, subsurf=2, mirror_x=mir)
        build_lofted_shell(f"Calf_SeamCore_{lbl}", cs_rings, mats["Mat_BrightGunmetal"], end_bevel=0.0014, subsurf=1, mirror_x=mir)

    # 4. Open 2-DOF Mechanical Ankle: fixed leg forks + gimbal core + twin telescopic chrome pistons!
    ankle_pistons = []
    for lbl, sgn in (("R", 1.0), ("L", -1.0)):
        side = "Left" if lbl == "R" else "Right"
        ax, ay, az = sgn * 0.132, 0.016, 0.124
        add_cylinder(f"Ankle_Core_{lbl}", (ax, ay, az + 0.028), 0.019, 0.068, (0.0, 0.0, 1.0), mats["Mat_RecessDarkCore"], segs=24, bevel_w=0.0010)
        # Machined brushed-titanium outer & inner clevis forks (fixed to Leg, stop cleanly at az+0.002 for roll clearance!)
        for side_f, f_sgn in (("Out", 1.0), ("In", -1.0)):
            fx_fork = ax + sgn * f_sgn * 0.041
            add_beveled_prism_between(
                f"Ankle_Fork{side_f}_{lbl}",
                (fx_fork, ay, az + 0.058), (fx_fork, ay, az + 0.002),
                w0=0.015, t0=0.042, w1=0.014, t1=0.048,
                dorsal_dir=(sgn * f_sgn, 0.0, 0.0), mat=mats["Mat_BrushedTitanium"], bevel_w=0.0016, chamfer_frac=0.22
            )
        # Twin angled telescopic hydraulic pistons (front & rear) — gleaming chrome rods inside bright-gunmetal barrels
        for ptag, y_top, y_bot in (("F", ay - 0.028, ay - 0.036), ("B", ay + 0.028, ay + 0.036)):
            p_top = Vector((ax, y_top, az + 0.064))
            p_bot = Vector((ax, y_bot, az - 0.012))
            bar_frac = 0.63
            rod_frac = 0.70
            add_capsule_between(f"Ankle_PistonBarrel{ptag}_{lbl}", p_bot, p_bot.lerp(p_top, bar_frac), 0.0095, 0.0095, mats["Mat_BrightGunmetal"], segs=18, bevel_w=0.0008)
            add_capsule_between(f"Ankle_PistonRod{ptag}_{lbl}", p_top, p_top.lerp(p_bot, rod_frac), 0.0058, 0.0058, mats["Mat_ChromePiston"], segs=16, bevel_w=0.0005)
            add_sphere(f"Ankle_PistonMountTop{ptag}_{lbl}", p_top, (0.0090, 0.0090, 0.0090), mats["Mat_BrushedTitanium"], segs=14, rings=10)
            add_sphere(f"Ankle_PistonMountBot{ptag}_{lbl}", p_bot, (0.0090, 0.0090, 0.0090), mats["Mat_BrushedTitanium"], segs=14, rings=10)
            dist0 = (p_top - p_bot).length
            pname = f"AnklePiston{ptag}_{lbl}"
            ankle_pistons.append({
                "name": pname,
                "barrel_bone": f"{pname}_Barrel",
                "rod_bone": f"{pname}_Rod",
                "bot_parent": f"mixamorig{side}Foot",
                "top_parent": f"mixamorig{side}Leg",
                "p_bot_rest": p_bot.copy(),
                "p_top_rest": p_top.copy(),
                "barrel_len": dist0 * bar_frac,
                "rod_len": dist0 * rod_frac,
            })
        # Compact recessed spherical ankle gimbal core (bound to Foot, clears Leg forks during +-35 deg roll!)
        add_sphere(f"Ankle_Gimbal_{lbl}", (ax, ay, az), (0.030, 0.030, 0.030), mats["Mat_RecessDarkCore"], segs=24, rings=16)
        # Stepped brushed-titanium side bearing discs (bound to Leg)
        add_cylinder(f"Ankle_Drum_{lbl}", (ax, ay, az), 0.036, 0.080, (1.0, 0.0, 0.0), mats["Mat_BrightGunmetal"], segs=36, bevel_w=0.0022)
        add_cylinder(f"Ankle_BezelOut_{lbl}", (ax + sgn * 0.041, ay, az), 0.040, 0.010, (sgn, 0.0, 0.0), mats["Mat_BrightGunmetal"], segs=36, bevel_w=0.0018)
        add_cylinder(f"Ankle_CapOut_{lbl}", (ax + sgn * 0.046, ay, az), 0.037, 0.015, (sgn, 0.0, 0.0), mats["Mat_BrushedTitanium"], segs=36, bevel_w=0.0024)
        add_cylinder(f"Ankle_HubOut_{lbl}", (ax + sgn * 0.049, ay, az), 0.027, 0.016, (sgn, 0.0, 0.0), mats["Mat_BrushedTitanium"], segs=32, bevel_w=0.0018)
        add_bolt_ring(f"Ankle_Bolt_{lbl}", (ax + sgn * 0.058, ay, az), (sgn, 0.0, 0.0), 0.021, 6, 0.0020, 0.0038, mats["Mat_RecessDarkCore"])
        add_cylinder(f"Ankle_CapIn_{lbl}", (ax - sgn * 0.044, ay, az), 0.034, 0.014, (sgn, 0.0, 0.0), mats["Mat_BrushedTitanium"], segs=36, bevel_w=0.0022)

    # 5. Split-Forefoot Athletic Boots (Rear -> Foot, Toe -> ToeBase at Y = -0.105!)
    for lbl, sgn in (("R", 1.0), ("L", -1.0)):
        fx = sgn * 0.136

        def make_sole_ring(zv, sc):
            pts = []
            for ui in range(64):
                th = 2.0 * math.pi * ui / 64
                st, ct = math.sin(th), math.cos(th)
                w = (0.062 if ct >= 0.0 else 0.052) * sc
                y = -(0.194 if ct >= 0.0 else 0.106) * sc * ct
                pts.append((fx + st * w, y, zv))
            return pts

        grip_raw = [make_sole_ring(zv, sc) for zv, sc in ((0.000, 0.96), (0.005, 1.00), (0.009, 1.00))]
        sole_raw = [make_sole_ring(zv, sc) for zv, sc in ((0.008, 1.00), (0.019, 1.00), (0.024, 0.95))]

        build_lofted_shell(f"Boot_GripRear_{lbl}", [clip_ring_y(r, -0.105, True, 44) for r in grip_raw], mats["Mat_RecessDarkCore"], end_bevel=0.0014, subsurf=1)
        build_lofted_shell(f"Boot_GripToe_{lbl}", [clip_ring_y(r, -0.100, False, 44) for r in grip_raw], mats["Mat_RecessDarkCore"], end_bevel=0.0014, subsurf=1)
        build_lofted_shell(f"Boot_SoleRear_{lbl}", [clip_ring_y(r, -0.105, True, 44) for r in sole_raw], mats["Mat_BrightGunmetal"], end_bevel=0.0020, subsurf=1)
        build_lofted_shell(f"Boot_SoleToe_{lbl}", [clip_ring_y(r, -0.100, False, 44) for r in sole_raw], mats["Mat_BrightGunmetal"], end_bevel=0.0020, subsurf=1)

        # Dark anodized metatarsophalangeal hinge cylinder recessed cleanly inside midsole during +45 deg toe bend
        add_cylinder(f"Boot_ToeHinge_{lbl}", (fx, -0.105, 0.022), 0.014, 0.090, (1.0, 0.0, 0.0), mats["Mat_RecessDarkCore"], segs=24, bevel_w=0.0014)

        # Smooth white molded boot upper split into Rear (Foot) and Toe (ToeBase)
        upper_defs = (
            (0.021, 0.96, -0.190, 0.100),
            (0.042, 0.97, -0.180, 0.104),
            (0.064, 0.88, -0.132, 0.102),
            (0.070, 0.84, -0.108, 0.099),
            (0.086, 0.72, -0.052, 0.092),
            (0.100, 0.64, -0.018, 0.078),
        )
        upper_raw = []
        for zv, sc_x, yf, yb in upper_defs:
            y_mid = 0.5 * (yf + yb)
            ry = 0.5 * (yb - yf)
            pts = []
            for ui in range(64):
                th = 2.0 * math.pi * ui / 64
                st, ct = math.sin(th), math.cos(th)
                w = (0.059 if ct >= 0.0 else 0.050) * sc_x
                pts.append((fx + st * w, y_mid - ct * ry, zv))
            upper_raw.append(pts)

        upper_rear = [clip_ring_y(r, -0.105, True, 44) for r in upper_raw]
        upper_toe = [r for r in (clip_ring_y(r, -0.100, False, 44) for r in upper_raw[:4]) if r is not None]
        build_lofted_shell(f"Boot_UpperRear_{lbl}", upper_rear, mats["Mat_CeramicWhite"], end_bevel=0.0028, subsurf=2)
        build_lofted_shell(f"Boot_UpperToe_{lbl}", upper_toe, mats["Mat_CeramicWhite"], end_bevel=0.0028, subsurf=2)

        # Forefoot chamfer trim strap (ToeBase) + brushed-titanium heel counter + narrowed lower collar for 2-DOF roll!
        add_beveled_prism_between(
            f"Boot_Strap_{lbl}",
            (fx - 0.050, -0.114, 0.056), (fx + 0.050, -0.114, 0.056),
            w0=0.012, t0=0.010, w1=0.012, t1=0.010,
            dorsal_dir=(0.0, -0.65, 0.76), mat=mats["Mat_ShellAccent"], bevel_w=0.0012, chamfer_frac=0.25
        )
        add_sphere(f"Boot_HeelTrim_{lbl}", (fx, 0.076, 0.056), (0.048, 0.036, 0.030), mats["Mat_BrushedTitanium"], segs=24, rings=14)
        add_cylinder(f"Boot_Collar_{lbl}", (fx, 0.018, 0.094), 0.034, 0.024, (0.0, 0.20, 1.0), mats["Mat_BrightGunmetal"], segs=32, bevel_w=0.002)

    return ankle_pistons


# ---------------------------------------------------------------------------
# Orthographic Renders, Automatic 3-View Silhouette Overlay & Macro Suite
# ---------------------------------------------------------------------------

def render_and_build_overlay():
    os.makedirs(VERIFY_DIR, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = RES
    scene.render.resolution_y = RES
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"

    world = bpy.data.worlds.new("VerifyWorld")
    scene.world = world
    world.node_tree.nodes.clear()
    bg = world.node_tree.nodes.new("ShaderNodeBackground")
    wo = world.node_tree.nodes.new("ShaderNodeOutputWorld")
    world.node_tree.links.new(bg.outputs[0], wo.inputs[0])
    bg.inputs[0].default_value = (0.54, 0.59, 0.65, 1.0)
    bg.inputs[1].default_value = 1.05

    center = Vector((0.0, 0.0, ORTHO_Z_CENTER))
    lights = []

    def add_area(name, loc, energy, color, size=4.4, aim=center):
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

    # 1. Exact Orthographic Front, RIGHT Side (facing right!), Back
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = ORTHO_SCALE
    ortho_paths = {}
    for vname, loc in (
        ("front", (0.0, -3.8, ORTHO_Z_CENTER)),
        ("side", (-3.8, 0.0, ORTHO_Z_CENTER)),  # camera right = -Y -> robot faces RIGHT matching baseline!
        ("back", (0.0, 3.8, ORTHO_Z_CENTER)),
    ):
        cam.location = loc
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
        p = os.path.join(VERIFY_DIR, f"base_humanoid_{vname}.png")
        scene.render.filepath = p
        bpy.ops.render.render(write_still=True)
        ortho_paths[vname] = p

    # 2. Perspective 3/4 + 4 Macro Close-Ups
    cam_data.type = "PERSP"
    persp_views = [
        ("base_humanoid_threequarter", (2.15, -2.75, 1.04), Vector((0.0, 0.0, 0.88)), 55),
        ("base_humanoid_macro_head_chest", (0.26, -1.08, 1.48), Vector((0.0, -0.04, 1.46)), 65),
        ("base_humanoid_macro_waist_elbow", (0.0, -1.28, 1.05), Vector((0.0, 0.0, 1.03)), 65),
        ("base_humanoid_macro_thigh_knee", (0.0, -1.16, 0.62), Vector((0.0, 0.0, 0.60)), 65),
        ("base_humanoid_macro_back", (0.68, 1.24, 1.26), Vector((0.0, 0.02, 1.18)), 60),
        ("base_humanoid_macro_hand", (0.62, -0.34, 0.81), Vector((0.39, -0.05, 0.77)), 75),
    ]
    for vname, loc, aim, lens in persp_views:
        cam_data.lens = lens
        cam.location = loc
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = os.path.join(VERIFY_DIR, f"{vname}.png")
        bpy.ops.render.render(write_still=True)

    # 3. Cyber Neon Hero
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
    scene.render.filepath = os.path.join(VERIFY_DIR, "base_humanoid_cyber.png")
    bpy.ops.render.render(write_still=True)

    # 4. Auto-composite 3-row Orthographic Silhouette Overlay + 2x Zoomed Head Comparison
    build_silhouette_overlay(ortho_paths)
    build_head_comparison(ortho_paths)


def build_head_comparison(ortho_paths):
    ref_img = bpy.data.images.load(BASELINE_PATH)
    rw, rh = ref_img.size[0], ref_img.size[1]
    rbuf = np.empty(rw * rh * 4, dtype=np.float32)
    ref_img.pixels.foreach_get(rbuf)
    ref_pix = rbuf.reshape((rh, rw, 4))[..., :3]
    bg_ref = np.median(ref_pix[-30:, :30], axis=(0, 1))

    fy_px_lo, fy_px_hi = 23, 718
    m_per_px_ref = TARGET_HEIGHT / float(fy_px_hi - fy_px_lo)
    z_lo_h, z_hi_h = 1.42, 1.79
    x_half_h = 0.185
    tile = 360
    sheet = np.full((tile * 2, tile * 3, 4), 1.0, dtype=np.float32)

    ref_centers = {"front": 274.5, "side": 664.6, "back": 1068.5}
    z_min_win = ORTHO_Z_CENTER - ORTHO_SCALE * 0.5
    z_max_win = ORTHO_Z_CENTER + ORTHO_SCALE * 0.5

    for col, vname in enumerate(("front", "side", "back")):
        xs_w = np.linspace(-x_half_h, x_half_h, tile)
        zs_w = np.linspace(z_lo_h, z_hi_h, tile)
        ix_r = np.clip(np.round(ref_centers[vname] + xs_w / m_per_px_ref).astype(np.int32), 0, rw - 1)
        iy_r = np.clip(np.round(fy_px_lo + zs_w / m_per_px_ref).astype(np.int32), 0, rh - 1)
        ref_crop = ref_pix[iy_r[:, None], ix_r[None, :]]

        ren_img = bpy.data.images.load(ortho_paths[vname])
        bw, bh = ren_img.size[0], ren_img.size[1]
        bbuf = np.empty(bw * bh * 4, dtype=np.float32)
        ren_img.pixels.foreach_get(bbuf)
        ren_pix = bbuf.reshape((bh, bw, 4))[..., :3]
        ix_b = np.clip(np.round((xs_w / ORTHO_SCALE + 0.5) * (bw - 1)).astype(np.int32), 0, bw - 1)
        iy_b = np.clip(np.round(((zs_w - z_min_win) / (z_max_win - z_min_win)) * (bh - 1)).astype(np.int32), 0, bh - 1)
        ren_crop = ren_pix[iy_b[:, None], ix_b[None, :]]

        c0 = col * tile
        sheet[tile:tile * 2, c0:c0 + tile, :3] = ref_crop
        sheet[0:tile, c0:c0 + tile, :3] = ren_crop

    out_p = os.path.join(VERIFY_DIR, "head_baseline_3view.png")
    im = bpy.data.images.new("HeadCompare", width=tile * 3, height=tile * 2, alpha=False)
    im.colorspace_settings.name = "sRGB"
    im.pixels.foreach_set(np.clip(sheet, 0.0, 1.0).ravel())
    im.filepath_raw = out_p
    im.file_format = "PNG"
    im.save()
    print(f"  [HeadCompare] Saved {out_p}")


def build_silhouette_overlay(ortho_paths):
    ref_img = bpy.data.images.load(BASELINE_PATH)
    rw, rh = ref_img.size[0], ref_img.size[1]
    rbuf = np.empty(rw * rh * 4, dtype=np.float32)
    ref_img.pixels.foreach_get(rbuf)
    ref_pix = rbuf.reshape((rh, rw, 4))[..., :3]  # row 0 = bottom (Z=0)
    bg_ref = np.median(ref_pix[-30:, :30], axis=(0, 1))
    ref_fg = np.linalg.norm(ref_pix - bg_ref[None, None, :], axis=2) > 0.045

    # Vertical span of robot in baseline image
    fy_px_lo, fy_px_hi = 23, 718
    m_per_px_ref = TARGET_HEIGHT / float(fy_px_hi - fy_px_lo)
    z_min_win = ORTHO_Z_CENTER - ORTHO_SCALE * 0.5  # -0.08
    z_max_win = ORTHO_Z_CENTER + ORTHO_SCALE * 0.5  # +1.84

    # Crop centers & strict non-overlapping horizontal bounds matching baseline 3-view thirds
    ref_centers = {"front": 274.5, "side": 664.6, "back": 1068.5}
    ref_bounds = {"front": (0, rw // 3), "side": (rw // 3, 2 * rw // 3), "back": (2 * rw // 3, rw)}

    tile = 420
    out_sheet = np.full((tile * 3, tile * 3, 4), 1.0, dtype=np.float32)

    for col, vname in enumerate(("front", "side", "back")):
        cx_ref = ref_centers[vname]
        bx0, bx1 = ref_bounds[vname]
        xs_world = np.linspace(-ORTHO_SCALE * 0.5, ORTHO_SCALE * 0.5, tile)
        zs_world = np.linspace(z_min_win, z_max_win, tile)
        ix_raw = np.round(cx_ref + xs_world / m_per_px_ref).astype(np.int32)
        valid_x = (ix_raw >= bx0) & (ix_raw < bx1)
        ix = np.clip(ix_raw, bx0, bx1 - 1)
        iy = np.clip(np.round(fy_px_lo + zs_world / m_per_px_ref).astype(np.int32), 0, rh - 1)
        ref_crop = np.where(valid_x[None, :, None], ref_pix[iy[:, None], ix[None, :]], bg_ref[None, None, :])
        ref_mask = np.where(valid_x[None, :], ref_fg[iy[:, None], ix[None, :]], False)

        # Load our Blender ortho render
        ren_img = bpy.data.images.load(ortho_paths[vname])
        bw, bh = ren_img.size[0], ren_img.size[1]
        bbuf = np.empty(bw * bh * 4, dtype=np.float32)
        ren_img.pixels.foreach_get(bbuf)
        ren_pix = bbuf.reshape((bh, bw, 4))[..., :3]
        bg_ren = np.median(ren_pix[-20:, :20], axis=(0, 1))
        ren_fg = np.linalg.norm(ren_pix - bg_ren[None, None, :], axis=2) > 0.045

        idx_b = np.clip(np.round(np.linspace(0, bw - 1, tile)).astype(np.int32), 0, bw - 1)
        ren_crop = ren_pix[idx_b[:, None], idx_b[None, :]]
        ren_mask = ren_fg[idx_b[:, None], idx_b[None, :]]

        # IoU metric
        inter = float(np.logical_and(ref_mask, ren_mask).sum())
        union = float(np.logical_or(ref_mask, ren_mask).sum())
        iou = inter / max(union, 1.0)
        print(f"  [Overlay IoU] {vname.upper()}: {iou * 100:.1f}%")

        # Color-coded silhouette overlay:
        # Both = crisp white/light-gray, Reference-only = cyan/blue, 3D CAD-only = orange/red
        ov = np.full((tile, tile, 3), 0.14, dtype=np.float32)
        ov[np.logical_and(ref_mask, ren_mask)] = (0.85, 0.88, 0.90)
        ov[np.logical_and(ref_mask, ~ren_mask)] = (0.12, 0.68, 0.98)
        ov[np.logical_and(~ref_mask, ren_mask)] = (0.98, 0.36, 0.16)
        # Subtle blended interior tone
        ov = ov * 0.72 + (ref_crop * 0.5 + ren_crop * 0.5) * 0.28

        # Place rows in Z-up buffer: row 2 (top) = ref, row 1 (mid) = 3D CAD, row 0 (bot) = overlay
        c0 = col * tile
        out_sheet[tile * 2:tile * 3, c0:c0 + tile, :3] = ref_crop
        out_sheet[tile:tile * 2, c0:c0 + tile, :3] = ren_crop
        out_sheet[0:tile, c0:c0 + tile, :3] = ov

    ov_path = os.path.join(VERIFY_DIR, "overlay_baseline_3view.png")
    ov_img = bpy.data.images.new("OverlaySheet", width=tile * 3, height=tile * 3, alpha=False)
    ov_img.colorspace_settings.name = "sRGB"
    ov_img.pixels.foreach_set(np.clip(out_sheet, 0.0, 1.0).ravel())
    ov_img.filepath_raw = ov_path
    ov_img.file_format = "PNG"
    ov_img.save()
    print(f"  [Overlay] Saved {ov_path}")


# ---------------------------------------------------------------------------
# Rigid Armature Rigging (Mixamo-Compatible 50-Bone Hierarchy) & Locomotion
# ---------------------------------------------------------------------------
# Coordinate convention:
#   Blender robot faces -Y, +Z up (glTF export_yup=True maps to facing +Z, +Y up).
#   Therefore:
#     X > 0 (mesh suffix _R) = Anatomical LEFT  (mixamorigLeft*)
#     X < 0 (mesh suffix _L) = Anatomical RIGHT (mixamorigRight*)

def apply_all_mesh_modifiers():
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in list(bpy.data.objects):
        if obj.type != "MESH" or not obj.modifiers:
            continue
        eval_obj = obj.evaluated_get(depsgraph)
        new_mesh = bpy.data.meshes.new_from_object(eval_obj)
        old_mesh = obj.data
        obj.modifiers.clear()
        obj.data = new_mesh
        new_mesh.name = obj.name
        if old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)
    bpy.context.view_layer.update()


GROUND_BOOT_MESHES = (
    "Boot_GripRear_L", "Boot_GripRear_R",
    "Boot_GripToe_L", "Boot_GripToe_R",
    "Boot_SoleRear_L", "Boot_SoleRear_R",
    "Boot_SoleToe_L", "Boot_SoleToe_R",
)


def build_humanoid_armature(finger_bones, piston_specs):
    arm_data = bpy.data.armatures.new("Armature_Humanoid")
    arm_obj = bpy.data.objects.new("Armature_Humanoid", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def add_bone(name, head, tail, parent=None, roll_vec=Vector((0.0, -1.0, 0.0))):
        b = eb.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        b.use_connect = False
        b.use_deform = True
        if parent is not None:
            b.parent = eb[parent]
        b.align_roll(roll_vec)
        return b

    # Core vertical chain (local +Z -> -Y front, so local +X -> +X; rot_x > 0 leans FORWARD)
    add_bone("mixamorigHips", (0.0, -0.006, 0.920), (0.0, -0.008, 0.996), parent=None)
    add_bone("mixamorigSpine", (0.0, -0.016, 0.996), (0.0, -0.017, 1.044), parent="mixamorigHips")
    add_bone("mixamorigSpine1", (0.0, -0.017, 1.044), (0.0, -0.018, 1.092), parent="mixamorigSpine")
    add_bone("mixamorigSpine2", (0.0, -0.018, 1.092), (0.0, +0.002, 1.456), parent="mixamorigSpine1")
    add_bone("mixamorigNeck", (0.0, +0.002, 1.466), (0.0, -0.006, 1.518), parent="mixamorigSpine2")
    add_bone("mixamorigHead", (0.0, -0.006, 1.518), (0.0, -0.019, 1.760), parent="mixamorigNeck")

    # Limbs (mesh suffix _R is +X = Anatomical Left; mesh suffix _L is -X = Anatomical Right)
    for side, mesh_lbl, sgn in (("Left", "R", +1.0), ("Right", "L", -1.0)):
        p_sh = Vector((sgn * 0.236, 0.002, 1.358))
        p_el = Vector((sgn * 0.312, 0.005, 1.092))
        p_wr = Vector((sgn * 0.388, -0.036, 0.862))
        p_roll = p_el.lerp(p_wr, 0.52)

        # Arms (local +Z -> -Y front, downward -> local +X -> -X; rot_x > 0 swings FORWARD)
        add_bone(f"mixamorig{side}Shoulder", (sgn * 0.090, 0.004, 1.358), p_sh, parent="mixamorigSpine2")
        add_bone(f"ShoulderArmor_{side}", p_sh, p_el, parent=f"mixamorig{side}Shoulder")
        add_bone(f"mixamorig{side}Arm", p_sh, p_el, parent=f"mixamorig{side}Shoulder")
        add_bone(f"mixamorig{side}ForeArm", p_el, p_roll, parent=f"mixamorig{side}Arm")
        add_bone(f"mixamorig{side}ForeArmRoll", p_roll, p_wr, parent=f"mixamorig{side}ForeArm")
        add_bone(f"mixamorig{side}Hand", p_wr, (sgn * 0.396, -0.048, 0.780), parent=f"mixamorig{side}ForeArmRoll")

        for fname, n_segs in (("Thumb", 2), ("Index", 3), ("Middle", 3), ("Ring", 3), ("Pinky", 3)):
            prev_parent = f"mixamorig{side}Hand"
            for pi in range(n_segs):
                p0, p1 = finger_bones[(mesh_lbl, fname, pi)]
                bname = f"mixamorig{side}Hand{fname}{pi + 1}"
                add_bone(bname, p0, p1, parent=prev_parent)
                prev_parent = bname

        # Legs (local +Z -> -Y front; rot_x > 0 swings UpLeg FORWARD, rot_x < 0 flexes Leg/Knee BACKWARD)
        add_bone(f"mixamorig{side}UpLeg", (sgn * 0.124, -0.006, 0.872), (sgn * 0.124, -0.012, 0.496), parent="mixamorigHips")
        add_bone(f"KneePatella_{side}", (sgn * 0.124, -0.012, 0.496), (sgn * 0.124, -0.012, 0.420), parent=f"mixamorig{side}UpLeg")
        add_bone(f"mixamorig{side}Leg", (sgn * 0.124, -0.012, 0.496), (sgn * 0.132, +0.016, 0.124), parent=f"mixamorig{side}UpLeg")
        # Foot/ToeBase (local +Z -> +Z UP; rot_x > 0 points toes UP dorsiflexion)
        add_bone(f"mixamorig{side}Foot", (sgn * 0.132, +0.016, 0.124), (sgn * 0.136, -0.105, 0.024), parent=f"mixamorig{side}Leg", roll_vec=Vector((0.0, 0.0, 1.0)))
        add_bone(f"mixamorig{side}ToeBase", (sgn * 0.136, -0.105, 0.024), (sgn * 0.136, -0.194, 0.018), parent=f"mixamorig{side}Foot", roll_vec=Vector((0.0, 0.0, 1.0)))

    # Telescopic piston helper bone pairs (Barrel on bot_parent, Rod on top_parent)
    piston_bone_names = set()
    for spec in piston_specs:
        add_bone(spec["barrel_bone"], spec["p_bot_rest"], spec["p_top_rest"], parent=spec["bot_parent"], roll_vec=Vector((0.0, -1.0, 0.0)))
        add_bone(spec["rod_bone"], spec["p_top_rest"], spec["p_bot_rest"], parent=spec["top_parent"], roll_vec=Vector((0.0, -1.0, 0.0)))
        piston_bone_names.add(spec["barrel_bone"])
        piston_bone_names.add(spec["rod_bone"])

    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION" if pb.name in piston_bone_names else "XYZ"

    print(f"  [Armature] Built {len(arm_obj.data.bones)} bones ({len(piston_specs)} telescopic pistons + ForeArmRoll + KneePatella + ShoulderArmor).")
    return arm_obj


def map_mesh_to_bone(name):
    if name.startswith(("Head_", "HeadSpider_", "HeadIron_", "HeadMiles_", "HeadGwen_")):
        return "mixamorigHead"
    if name in ("Neck_InnerCore", "Neck_MidRing", "Neck_TopRing"):
        return "mixamorigNeck"
    if name.startswith("Neck_StrutMountBot"):
        return "mixamorigSpine2"
    if name.startswith("Neck_StrutMountTop"):
        return "mixamorigNeck"
    if name.startswith("Neck_StrutBarrel"):
        # Neck_StrutBarrel{F,B}_{L,R}
        tag = name[len("Neck_StrutBarrel"):]
        return f"NeckPiston{tag}_Barrel"
    if name.startswith("Neck_StrutRod"):
        tag = name[len("Neck_StrutRod"):]
        return f"NeckPiston{tag}_Rod"
    if name == "Neck_Base" or name.startswith("Torso_"):
        return "mixamorigSpine2"
    if name in ("Waist_SpineCore_2", "Waist_SpinePlateF_2", "Waist_SpinePlateB_2", "Waist_Disc_2", "Waist_CoreSeg_2"):
        return "mixamorigSpine2"
    if name in ("Waist_SpineCore_1", "Waist_SpinePlateF_1", "Waist_SpinePlateB_1", "Waist_Disc_1", "Waist_CoreSeg_1"):
        return "mixamorigSpine1"
    if name in ("Waist_SpineCore_0", "Waist_SpinePlateF_0", "Waist_SpinePlateB_0", "Waist_Disc_0", "Waist_CoreSeg_0"):
        return "mixamorigSpine"
    if name.startswith("Waist_PistonEndBot"):
        return "mixamorigHips"
    if name.startswith("Waist_PistonEndTop"):
        return "mixamorigSpine2"
    if name.startswith("Waist_PistonBarrel"):
        tag = name[len("Waist_PistonBarrel"):]
        return f"WaistPiston{tag}_Barrel"
    if name.startswith("Waist_PistonCollar"):
        tag = name[len("Waist_PistonCollar"):]
        return f"WaistPiston{tag}_Barrel"
    if name.startswith("Waist_PistonRod"):
        tag = name[len("Waist_PistonRod"):]
        return f"WaistPiston{tag}_Rod"
    if name.startswith(("Pelvis_", "Hip_Socket_", "Hip_BallInner_", "Hip_Recess_", "Hip_RingA_", "Hip_RingB_", "Hip_Collar_")):
        return "mixamorigHips"

    # Anatomical side: mesh suffix _R (+X) -> Left, _L (-X) -> Right
    if name.endswith("_R"):
        side = "Left"
        lbl = "R"
        stem = name[:-2]
    elif name.endswith("_L"):
        side = "Right"
        lbl = "L"
        stem = name[:-2]
    elif "_R_" in name:
        side = "Left"
        lbl = "R"
        stem = name.split("_R_")[0]
    elif "_L_" in name:
        side = "Right"
        lbl = "L"
        stem = name.split("_L_")[0]
    else:
        raise RuntimeError(f"Unmapped mesh object for armature: {name}")

    if stem in ("Hip_OuterCap", "Hip_OuterBezel", "Hip_Bolt", "Thigh_Upper", "Thigh_Lower", "Thigh_SeamCore", "Knee_ClevisTop"):
        return f"mixamorig{side}UpLeg"
    if stem in ("Knee_ClevisBridge", "Knee_BackSlat"):
        return f"KneePatella_{side}"
    if stem.startswith("Knee_") or stem in ("Calf_Upper", "Calf_Lower", "Calf_SeamCore"):
        return f"mixamorig{side}Leg"
    # Ankle forks, core, outer caps & top piston mounts belong to Leg!
    if stem in ("Ankle_Core", "Ankle_ForkOut", "Ankle_ForkIn", "Ankle_BezelOut", "Ankle_CapOut", "Ankle_HubOut", "Ankle_Bolt", "Ankle_CapIn"):
        return f"mixamorig{side}Leg"
    if stem.startswith("Ankle_PistonMountTop"):
        return f"mixamorig{side}Leg"
    if stem.startswith("Ankle_PistonMountBot"):
        return f"mixamorig{side}Foot"
    if stem.startswith("Ankle_PistonBarrel"):
        ptag = stem[len("Ankle_PistonBarrel"):]
        return f"AnklePiston{ptag}_{lbl}_Barrel"
    if stem.startswith("Ankle_PistonRod"):
        ptag = stem[len("Ankle_PistonRod"):]
        return f"AnklePiston{ptag}_{lbl}_Rod"
    if stem in ("Ankle_Drum", "Ankle_Gimbal"):
        return f"mixamorig{side}Foot"
    # Split forefoot boot: Toe parts -> ToeBase, Rear parts -> Foot
    if stem in ("Boot_GripToe", "Boot_SoleToe", "Boot_UpperToe", "Boot_Strap"):
        return f"mixamorig{side}ToeBase"
    if stem.startswith("Boot_"):
        return f"mixamorig{side}Foot"
    if stem in ("Shoulder_InnerBaffle", "Shoulder_Recess", "Shoulder_YokeRing"):
        return f"mixamorig{side}Shoulder"
    if stem in ("Shoulder_TopCap", "Shoulder_Trim"):
        return f"ShoulderArmor_{side}"
    if stem in ("Shoulder_Dome", "Elbow_UpperForkOut", "Elbow_UpperForkIn") or stem.startswith("UpperArm_"):
        return f"mixamorig{side}Arm"
    if stem == "Forearm_B":
        return f"mixamorig{side}ForeArmRoll"
    if stem.startswith(("Forearm", "Elbow_")):
        return f"mixamorig{side}ForeArm"
    if stem.startswith("Wrist_") or stem in ("Hand_PalmBack", "Hand_PalmCore", "Hand_PalmPad", "Hand_ThumbMount"):
        return f"mixamorig{side}Hand"
    if stem.startswith("Hand_"):
        # Hand_{Finger}[KSPad]_{idx}
        for fname in ("Thumb", "Index", "Middle", "Ring", "Pinky"):
            for tag in (f"Hand_{fname}K_", f"Hand_{fname}S_", f"Hand_{fname}Pad_"):
                if stem.startswith(tag):
                    idx = int(stem[len(tag):])
                    return f"mixamorig{side}Hand{fname}{idx + 1}"
    raise RuntimeError(f"Unmapped mesh stem '{stem}' (full name: {name})")


def attach_meshes_to_armature(arm_obj):
    mesh_objs = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.context.view_layer.update()
    for obj in mesh_objs:
        bone_name = map_mesh_to_bone(obj.name)
        assert bone_name in arm_obj.data.bones, f"Missing bone {bone_name} for {obj.name}"
        saved_mw = obj.matrix_world.copy()
        bone = arm_obj.data.bones[bone_name]
        # Blender anchors BONE-parented children to the bone TAIL in armature space
        bone_tail_mat = arm_obj.matrix_world @ bone.matrix_local @ Matrix.Translation((0.0, bone.length, 0.0))
        obj.parent = arm_obj
        obj.parent_type = "BONE"
        obj.parent_bone = bone_name
        obj.matrix_parent_inverse = bone_tail_mat.inverted()
        obj.matrix_basis = saved_mw

    bpy.context.view_layer.update()
    # Mandatory sanity checks: zero unparented meshes & zero rest-pose drift!
    for obj in mesh_objs:
        assert obj.parent == arm_obj, f"Unparented mesh: {obj.name}"
        # Since obj.matrix_basis was initially Identity in world space, matrix_world should be Identity (< 1e-5)
        drift = obj.matrix_world.translation.length
        assert drift < 1e-5, f"Rest-pose drift {drift:.6f} on {obj.name}"
    print(f"  [Rig] Rigidly parented all {len(mesh_objs)} meshes (0 unparented, max rest drift < 1e-5).")


def reset_pose(arm_obj):
    for pb in arm_obj.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()


def solve_helper_bones(arm_obj, piston_specs):
    """Analytically solve KneePatella half-angle, ShoulderArmor lift, and all 12 telescopic pistons."""
    # 1. KneePatella half-angle bisector
    for side in ("Left", "Right"):
        pb_leg = arm_obj.pose.bones[f"mixamorig{side}Leg"]
        pb_pat = arm_obj.pose.bones[f"KneePatella_{side}"]
        pb_pat.rotation_euler = (0.5 * pb_leg.rotation_euler.x, 0.0, 0.0)

    # 2. ShoulderArmor adaptive follow & overhead outward clearance
    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        arm_e = arm_obj.pose.bones[f"mixamorig{side}Arm"].rotation_euler
        sa_rx = max(-0.6, min(1.05, arm_e.x * 0.42))
        sa_ry = arm_e.y * 0.25
        overhead_lift = max(0.0, arm_e.x - 0.85) * 0.35
        sa_rz_raw = arm_e.z * 0.38 + sgn * overhead_lift
        # Prevent armor from diving inward into torso
        if sgn > 0.0:
            sa_rz = max(-0.08, sa_rz_raw)
        else:
            sa_rz = min(+0.08, sa_rz_raw)
        arm_obj.pose.bones[f"ShoulderArmor_{side}"].rotation_euler = (sa_rx, sa_ry, sa_rz)

    # Update transforms before solving telescopic piston vectors
    bpy.context.view_layer.update()

    y_axis = Vector((0.0, 1.0, 0.0))
    for spec in piston_specs:
        pb_bp = arm_obj.pose.bones[spec["bot_parent"]]
        pb_tp = arm_obj.pose.bones[spec["top_parent"]]
        pb_b = arm_obj.pose.bones[spec["barrel_bone"]]
        pb_r = arm_obj.pose.bones[spec["rod_bone"]]

        p_bot_cur = pb_bp.matrix @ (pb_bp.bone.matrix_local.inverted() @ spec["p_bot_rest"])
        p_top_cur = pb_tp.matrix @ (pb_tp.bone.matrix_local.inverted() @ spec["p_top_rest"])
        vec = p_top_cur - p_bot_cur
        dist = max(vec.length, 1e-4)
        u_dir = vec / dist

        # Barrel (anchored on bot_parent, local +Y -> u_dir)
        m_b_rest = pb_bp.matrix @ (pb_bp.bone.matrix_local.inverted() @ pb_b.bone.matrix_local)
        d_local_b = (m_b_rest.to_3x3().inverted() @ u_dir).normalized()
        pb_b.rotation_quaternion = y_axis.rotation_difference(d_local_b)
        sb = min(1.0, max(0.45, (dist - 0.006) / max(spec["barrel_len"], 1e-4)))
        pb_b.scale = (1.0, sb, 1.0)

        # Rod (anchored on top_parent, local +Y -> -u_dir)
        m_r_rest = pb_tp.matrix @ (pb_tp.bone.matrix_local.inverted() @ pb_r.bone.matrix_local)
        d_local_r = (m_r_rest.to_3x3().inverted() @ (-u_dir)).normalized()
        pb_r.rotation_quaternion = y_axis.rotation_difference(d_local_r)
        sr = min(1.0, max(0.45, (dist - 0.006) / max(spec["rod_len"], 1e-4)))
        pb_r.scale = (1.0, sr, 1.0)

    bpy.context.view_layer.update()


def verify_bone_axes(arm_obj):
    reset_pose(arm_obj)

    def test_rot(bone_name, rx=0.0, ry=0.0, rz=0.0):
        pb = arm_obj.pose.bones[bone_name]
        tail_0 = (arm_obj.matrix_world @ pb.tail).copy()
        pb.rotation_euler = (math.radians(rx), math.radians(ry), math.radians(rz))
        bpy.context.view_layer.update()
        delta = (arm_obj.matrix_world @ pb.tail) - tail_0
        pb.rotation_euler = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()
        return delta

    d_spine = test_rot("mixamorigSpine2", rx=+20.0)
    print(f"  [Axis] Spine2(+20°) delta={d_spine}")
    assert d_spine.y < -0.05, f"Spine2 rot_x>0 should lean forward (-Y), got {d_spine}"
    d_hip = test_rot("mixamorigLeftUpLeg", rx=+25.0)
    print(f"  [Axis] LeftUpLeg(+25°) delta={d_hip}")
    assert d_hip.y < -0.05, f"LeftUpLeg rot_x>0 should swing forward (-Y), got {d_hip}"
    d_abd = test_rot("mixamorigLeftUpLeg", rz=+30.0)
    print(f"  [Axis] LeftUpLeg(rz=+30°) delta={d_abd}")
    assert d_abd.x > +0.05, f"LeftUpLeg rz>0 should abduct outward (+X), got {d_abd}"
    d_knee = test_rot("mixamorigLeftLeg", rx=-40.0)
    print(f"  [Axis] LeftLeg(-40°) delta={d_knee}")
    assert d_knee.y > +0.05, f"LeftLeg rot_x<0 should bend backward (+Y), got {d_knee}"
    d_elbow = test_rot("mixamorigRightForeArm", rx=+40.0)
    print(f"  [Axis] RightForeArm(+40°) delta={d_elbow}")
    assert d_elbow.y < -0.05, f"RightForeArm rot_x>0 should bend forward (-Y), got {d_elbow}"
    d_foot = test_rot("mixamorigLeftFoot", rx=+20.0)
    print(f"  [Axis] LeftFoot(+20°) delta={d_foot}")
    assert d_foot.z > +0.01, f"LeftFoot rot_x>0 should dorsiflex upward (+Z), got {d_foot}"
    d_toe = test_rot("mixamorigLeftToeBase", rx=+30.0)
    print(f"  [Axis] LeftToeBase(+30°) delta={d_toe}")
    assert d_toe.z > +0.02, f"LeftToeBase rot_x>0 should lift toe tip upward (+Z), got {d_toe}"

    # Verify ForeArmRoll twists hand without moving elbow drum
    pb_roll = arm_obj.pose.bones["mixamorigLeftForeArmRoll"]
    pb_hand = arm_obj.pose.bones["mixamorigLeftHand"]
    pb_el = arm_obj.pose.bones["mixamorigLeftForeArm"]
    el_0 = (arm_obj.matrix_world @ pb_el.head).copy()
    hand_x0 = (arm_obj.matrix_world @ pb_hand.matrix).to_3x3().col[0].copy()
    pb_roll.rotation_euler = (0.0, math.radians(90.0), 0.0)
    bpy.context.view_layer.update()
    el_drift = ((arm_obj.matrix_world @ pb_el.head) - el_0).length
    hand_x1 = (arm_obj.matrix_world @ pb_hand.matrix).to_3x3().col[0].copy()
    twist_dot = abs(hand_x0.dot(hand_x1))
    pb_roll.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    print(f"  [Axis] ForeArmRoll(ry=+90°) elbow_drift={el_drift:.5f} hand_x_dot={twist_dot:.3f}")
    assert el_drift < 1e-4 and twist_dot < 0.2, "ForeArmRoll must twist hand without shifting elbow!"
    print("  [Rig] All bone flexion & Plan B+ axis checks passed (Spine/Hip/Abd/Knee/Elbow/Roll/Foot/Toe).")


def compute_lowest_z(mesh_names):
    min_z = 1e9
    for mn in mesh_names:
        obj = bpy.data.objects.get(mn)
        if obj is None:
            continue
        mw = obj.matrix_world
        # Check actual vertices for exact sub-millimeter sole grounding
        for v in obj.data.vertices:
            wz = (mw @ v.co).z
            if wz < min_z:
                min_z = wz
    return min_z


def set_bone_rot(arm_obj, bname, rx_deg=0.0, ry_deg=0.0, rz_deg=0.0):
    arm_obj.pose.bones[bname].rotation_euler = (
        math.radians(rx_deg), math.radians(ry_deg), math.radians(rz_deg)
    )


def set_hand_curl(arm_obj, side, amount_deg=18.0, thumb_deg=12.0):
    for fname in ("Index", "Middle", "Ring", "Pinky"):
        for idx, mult in ((1, 0.85), (2, 1.0), (3, 0.80)):
            set_bone_rot(arm_obj, f"mixamorig{side}Hand{fname}{idx}", rx_deg=amount_deg * mult)
    for idx, mult in ((1, 0.65), (2, 0.85)):
        set_bone_rot(arm_obj, f"mixamorig{side}HandThumb{idx}", rx_deg=thumb_deg * mult)


def set_hand_shape(arm_obj, side, shape="relaxed"):
    """Dedicated martial arts hand shapes using the 14-bone/hand mechanical fingers."""
    if shape == "fist":
        set_hand_curl(arm_obj, side, amount_deg=78.0, thumb_deg=48.0)
    elif shape == "palm":
        # Crisp flat open palm (straight fingers, tucked thumb)
        for fname in ("Index", "Middle", "Ring", "Pinky"):
            for idx in (1, 2, 3):
                set_bone_rot(arm_obj, f"mixamorig{side}Hand{fname}{idx}", rx_deg=2.0)
        set_bone_rot(arm_obj, f"mixamorig{side}HandThumb1", rx_deg=16.0, rz_deg=0.0)
        set_bone_rot(arm_obj, f"mixamorig{side}HandThumb2", rx_deg=24.0)
    elif shape == "sword":
        # 剑指: index + middle arrow-straight, ring/pinky/thumb curled tightly
        for fname in ("Index", "Middle"):
            for idx in (1, 2, 3):
                set_bone_rot(arm_obj, f"mixamorig{side}Hand{fname}{idx}", rx_deg=1.0)
        for fname in ("Ring", "Pinky"):
            for idx, mult in ((1, 0.90), (2, 1.05), (3, 0.85)):
                set_bone_rot(arm_obj, f"mixamorig{side}Hand{fname}{idx}", rx_deg=80.0 * mult)
        set_bone_rot(arm_obj, f"mixamorig{side}HandThumb1", rx_deg=38.0)
        set_bone_rot(arm_obj, f"mixamorig{side}HandThumb2", rx_deg=52.0)
    elif shape == "hook":
        # 勾手: tightly pinched beak fingers
        for fname in ("Index", "Middle", "Ring", "Pinky"):
            set_bone_rot(arm_obj, f"mixamorig{side}Hand{fname}1", rx_deg=58.0)
            set_bone_rot(arm_obj, f"mixamorig{side}Hand{fname}2", rx_deg=22.0)
            set_bone_rot(arm_obj, f"mixamorig{side}Hand{fname}3", rx_deg=18.0)
        set_bone_rot(arm_obj, f"mixamorig{side}HandThumb1", rx_deg=34.0)
        set_bone_rot(arm_obj, f"mixamorig{side}HandThumb2", rx_deg=22.0)
    else:
        set_hand_curl(arm_obj, side, amount_deg=18.0, thumb_deg=12.0)


def _blend_pose_dict(a, b, t):
    keys = set(a.keys()) | set(b.keys())
    return {
        k: (
            a.get(k, (0.0, 0.0, 0.0))[0] + (b.get(k, (0.0, 0.0, 0.0))[0] - a.get(k, (0.0, 0.0, 0.0))[0]) * t,
            a.get(k, (0.0, 0.0, 0.0))[1] + (b.get(k, (0.0, 0.0, 0.0))[1] - a.get(k, (0.0, 0.0, 0.0))[1]) * t,
            a.get(k, (0.0, 0.0, 0.0))[2] + (b.get(k, (0.0, 0.0, 0.0))[2] - a.get(k, (0.0, 0.0, 0.0))[2]) * t,
        )
        for k in keys
    }


def _pose_idle(arm_obj, u):
    w = 2.0 * math.pi * u
    breath = math.sin(w)
    sway = math.sin(w * 0.5)
    # Gentle upright poise + subtle breathing (core bones: rot_x > 0 leans FORWARD)
    set_bone_rot(arm_obj, "mixamorigHips", rx_deg=1.0 * breath, ry_deg=1.5 * sway, rz_deg=1.2 * sway)
    set_bone_rot(arm_obj, "mixamorigSpine", rx_deg=0.8 + 0.8 * breath, ry_deg=-0.8 * sway)
    set_bone_rot(arm_obj, "mixamorigSpine1", rx_deg=0.8 + 1.2 * breath, ry_deg=-0.8 * sway)
    set_bone_rot(arm_obj, "mixamorigSpine2", rx_deg=0.6 + 1.6 * breath, ry_deg=-1.0 * sway, rz_deg=-1.0 * sway)
    set_bone_rot(arm_obj, "mixamorigNeck", rx_deg=-1.2 * breath, ry_deg=3.5 * math.sin(w - 0.6))
    set_bone_rot(arm_obj, "mixamorigHead", rx_deg=-1.5 * breath - 1.0 * math.sin(w * 2.0), ry_deg=4.5 * math.sin(w - 0.9))

    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        set_bone_rot(arm_obj, f"mixamorig{side}Shoulder", rz_deg=-sgn * (1.2 * breath))
        set_bone_rot(arm_obj, f"mixamorig{side}Arm", rx_deg=3.0 + 2.0 * breath, rz_deg=sgn * (2.5 + 1.2 * breath))
        set_bone_rot(arm_obj, f"mixamorig{side}ForeArm", rx_deg=11.0 + 3.0 * breath)
        set_hand_curl(arm_obj, side, amount_deg=16.0 + 4.0 * breath, thumb_deg=12.0)
        set_bone_rot(arm_obj, f"mixamorig{side}UpLeg", rx_deg=2.0, rz_deg=sgn * 1.2)
        set_bone_rot(arm_obj, f"mixamorig{side}Leg", rx_deg=-3.5)
        set_bone_rot(arm_obj, f"mixamorig{side}Foot", rx_deg=1.5)
    return 0.0  # ground lift


def _pose_walk(arm_obj, u):
    w = 2.0 * math.pi * u
    # Smooth athletic bipedal gait cycle (counter-phase L/R)
    def leg_angles(phi):
        s = math.sin(phi)
        c = math.cos(phi)
        # Forward leg swing when s > 0: [-18, +26] deg
        hip_x = 4.0 + 22.0 * s
        # Knee bends smoothly during swing (phi ~ 0..pi) and slight cushion on contact
        swing = max(0.0, math.sin(phi + 0.55))
        impact = max(0.0, math.cos(phi - 0.35)) ** 4
        knee_x = -(4.0 + 50.0 * (swing ** 1.25) + 9.0 * impact)
        # Foot pitch compensates to keep heel strike & toe-off natural
        toe_push = max(0.0, -c) * max(0.0, -s)
        foot_x = -0.35 * hip_x - 0.32 * knee_x - 10.0 * toe_push + 3.0
        return hip_x, knee_x, foot_x

    l_hip, l_knee, l_foot = leg_angles(w)
    r_hip, r_knee, r_foot = leg_angles(w + math.pi)

    pelv_yaw = -6.5 * math.sin(w)
    pelv_roll = 3.2 * math.sin(w)
    set_bone_rot(arm_obj, "mixamorigHips", rx_deg=2.5 + 1.2 * math.cos(2.0 * w), ry_deg=pelv_yaw, rz_deg=pelv_roll)
    set_bone_rot(arm_obj, "mixamorigSpine", rx_deg=1.5, ry_deg=-pelv_yaw * 0.45, rz_deg=-pelv_roll * 0.35)
    set_bone_rot(arm_obj, "mixamorigSpine1", rx_deg=1.5, ry_deg=-pelv_yaw * 0.55, rz_deg=-pelv_roll * 0.40)
    set_bone_rot(arm_obj, "mixamorigSpine2", rx_deg=1.5 + 1.0 * math.cos(2.0 * w), ry_deg=-pelv_yaw * 0.65, rz_deg=-pelv_roll * 0.45)
    set_bone_rot(arm_obj, "mixamorigNeck", rx_deg=-2.2, ry_deg=pelv_yaw * 0.35)
    set_bone_rot(arm_obj, "mixamorigHead", rx_deg=-2.2, ry_deg=pelv_yaw * 0.28)

    # Legs
    set_bone_rot(arm_obj, "mixamorigLeftUpLeg", rx_deg=l_hip, rz_deg=1.5)
    set_bone_rot(arm_obj, "mixamorigLeftLeg", rx_deg=l_knee)
    set_bone_rot(arm_obj, "mixamorigLeftFoot", rx_deg=l_foot)
    set_bone_rot(arm_obj, "mixamorigRightUpLeg", rx_deg=r_hip, rz_deg=-1.5)
    set_bone_rot(arm_obj, "mixamorigRightLeg", rx_deg=r_knee)
    set_bone_rot(arm_obj, "mixamorigRightFoot", rx_deg=r_foot)

    # Contra-lateral arms: Right swings forward when Left leg steps forward
    for side, sgn, phi in (("Left", +1.0, w + math.pi), ("Right", -1.0, w)):
        swing = math.sin(phi)
        arm_x = 2.0 + 26.0 * swing
        elbow_x = 24.0 + 14.0 * max(0.0, swing) - 6.0 * max(0.0, -swing)
        set_bone_rot(arm_obj, f"mixamorig{side}Arm", rx_deg=arm_x, rz_deg=sgn * 5.0)
        set_bone_rot(arm_obj, f"mixamorig{side}ForeArm", rx_deg=elbow_x)
        set_hand_curl(arm_obj, side, amount_deg=24.0, thumb_deg=16.0)
    return 0.0


def _pose_run(arm_obj, u):
    w = 2.0 * math.pi * u
    # Energetic athletic run with forward lean, deep knee drive, bent-elbow arm pump & slight flight phase
    def run_leg(phi):
        s = math.sin(phi)
        c = math.cos(phi)
        hip_x = 12.0 + 36.0 * s
        # Deep heel tuck up to ~102 deg on swing recovery
        swing = max(0.0, math.sin(phi + 0.72))
        stance_bend = max(0.0, c) * 0.25
        knee_x = -(10.0 + 92.0 * (swing ** 1.15) + 18.0 * stance_bend)
        foot_x = -0.32 * hip_x - 0.30 * knee_x - 8.0 * max(0.0, -s)
        return hip_x, knee_x, foot_x

    l_hip, l_knee, l_foot = run_leg(w)
    r_hip, r_knee, r_foot = run_leg(w + math.pi)

    pelv_yaw = -10.5 * math.sin(w)
    pelv_roll = 4.0 * math.sin(w)
    set_bone_rot(arm_obj, "mixamorigHips", rx_deg=6.0, ry_deg=pelv_yaw, rz_deg=pelv_roll)
    set_bone_rot(arm_obj, "mixamorigSpine", rx_deg=4.0, ry_deg=-pelv_yaw * 0.50, rz_deg=-pelv_roll * 0.35)
    set_bone_rot(arm_obj, "mixamorigSpine1", rx_deg=4.5, ry_deg=-pelv_yaw * 0.60, rz_deg=-pelv_roll * 0.45)
    set_bone_rot(arm_obj, "mixamorigSpine2", rx_deg=4.5, ry_deg=-pelv_yaw * 0.75, rz_deg=-pelv_roll * 0.50)
    set_bone_rot(arm_obj, "mixamorigNeck", rx_deg=-8.0, ry_deg=pelv_yaw * 0.40)
    set_bone_rot(arm_obj, "mixamorigHead", rx_deg=-9.0, ry_deg=pelv_yaw * 0.35)

    set_bone_rot(arm_obj, "mixamorigLeftUpLeg", rx_deg=l_hip, rz_deg=2.0)
    set_bone_rot(arm_obj, "mixamorigLeftLeg", rx_deg=l_knee)
    set_bone_rot(arm_obj, "mixamorigLeftFoot", rx_deg=l_foot)
    set_bone_rot(arm_obj, "mixamorigRightUpLeg", rx_deg=r_hip, rz_deg=-2.0)
    set_bone_rot(arm_obj, "mixamorigRightLeg", rx_deg=r_knee)
    set_bone_rot(arm_obj, "mixamorigRightFoot", rx_deg=r_foot)

    for side, sgn, phi in (("Left", +1.0, w + math.pi), ("Right", -1.0, w)):
        swing = math.sin(phi)
        arm_x = 4.0 + 44.0 * swing
        elbow_x = 88.0 + 14.0 * max(0.0, swing)
        set_bone_rot(arm_obj, f"mixamorig{side}Arm", rx_deg=arm_x, rz_deg=sgn * 8.0)
        set_bone_rot(arm_obj, f"mixamorig{side}ForeArm", rx_deg=elbow_x)
        set_hand_curl(arm_obj, side, amount_deg=56.0, thumb_deg=32.0)

    # Brief controlled airborne flight phase twice per stride cycle (peak +3.5cm)
    flight = max(0.0, -math.cos(2.0 * w)) ** 2
    return 0.036 * flight


def _pose_wave(arm_obj, u):
    # Smooth ease-in raise -> cheerful double wave -> smooth return
    def smoothstep(t):
        t = max(0.0, min(1.0, t))
        return t * t * (3.0 - 2.0 * t)

    if u < 0.22:
        env = smoothstep(u / 0.22)
    elif u > 0.78:
        env = smoothstep((1.0 - u) / 0.22)
    else:
        env = 1.0

    wave_osc = math.sin(2.0 * math.pi * 2.0 * max(0.0, min(1.0, (u - 0.18) / 0.64))) * env

    set_bone_rot(arm_obj, "mixamorigHips", ry_deg=-2.5 * env, rz_deg=-1.8 * env)
    set_bone_rot(arm_obj, "mixamorigSpine", rx_deg=1.0 * env, rz_deg=1.5 * env)
    set_bone_rot(arm_obj, "mixamorigSpine1", rx_deg=1.0 * env, rz_deg=1.8 * env)
    set_bone_rot(arm_obj, "mixamorigSpine2", rx_deg=1.2 * env, ry_deg=5.0 * env, rz_deg=2.2 * env)
    set_bone_rot(arm_obj, "mixamorigNeck", rx_deg=-1.5 * env, ry_deg=-3.5 * env, rz_deg=-3.0 * env)
    set_bone_rot(arm_obj, "mixamorigHead", rx_deg=-2.0 * env, ry_deg=-5.0 * env, rz_deg=-4.5 * env)

    # Right arm (-X side) raises & waves friendly straight UP overhead!
    set_bone_rot(arm_obj, "mixamorigRightShoulder", rz_deg=10.0 * env)
    set_bone_rot(arm_obj, "mixamorigRightArm", rx_deg=12.0 * env, ry_deg=78.0 * env, rz_deg=-108.0 * env)
    set_bone_rot(arm_obj, "mixamorigRightForeArm", rx_deg=72.0 * env + 22.0 * wave_osc, rz_deg=6.0 * wave_osc)
    set_bone_rot(arm_obj, "mixamorigRightHand", rx_deg=10.0 * wave_osc, rz_deg=-8.0 * env)
    set_hand_curl(arm_obj, "Right", amount_deg=4.0 + 10.0 * (1.0 - env), thumb_deg=6.0)

    # Left arm rests relaxed
    set_bone_rot(arm_obj, "mixamorigLeftArm", rx_deg=4.0, rz_deg=5.0 + 2.0 * env)
    set_bone_rot(arm_obj, "mixamorigLeftForeArm", rx_deg=14.0)
    set_hand_curl(arm_obj, "Left", amount_deg=18.0, thumb_deg=12.0)

    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        set_bone_rot(arm_obj, f"mixamorig{side}UpLeg", rx_deg=2.0, rz_deg=sgn * 2.0)
        set_bone_rot(arm_obj, f"mixamorig{side}Leg", rx_deg=-4.0)
        set_bone_rot(arm_obj, f"mixamorig{side}Foot", rx_deg=2.0)
    return 0.0


def _pose_hero_kneel(arm_obj, u):
    # Iconic single-knee superhero landing pose matching original_reference.jpg!
    breath = math.sin(2.0 * math.pi * u)

    set_bone_rot(arm_obj, "mixamorigHips", rx_deg=30.0, ry_deg=-14.0, rz_deg=0.0)
    set_bone_rot(arm_obj, "mixamorigSpine", rx_deg=11.0 + 0.5 * breath, ry_deg=4.0, rz_deg=2.0)
    set_bone_rot(arm_obj, "mixamorigSpine1", rx_deg=11.0 + 0.6 * breath, ry_deg=5.0, rz_deg=2.0)
    set_bone_rot(arm_obj, "mixamorigSpine2", rx_deg=12.0 + 0.8 * breath, ry_deg=6.0, rz_deg=2.0)
    set_bone_rot(arm_obj, "mixamorigNeck", rx_deg=-28.0 - 0.6 * breath, ry_deg=-2.0, rz_deg=-4.0)
    set_bone_rot(arm_obj, "mixamorigHead", rx_deg=-34.0 - 0.8 * breath, ry_deg=-2.0, rz_deg=-4.0)

    # Anatomical RIGHT leg (-X, viewer's left): planted front foot flat, knee bent high
    set_bone_rot(arm_obj, "mixamorigRightUpLeg", rx_deg=122.0, ry_deg=14.0, rz_deg=-22.0)
    set_bone_rot(arm_obj, "mixamorigRightLeg", rx_deg=-134.0)
    set_bone_rot(arm_obj, "mixamorigRightFoot", rx_deg=14.0)

    # Anatomical LEFT leg (+X, viewer's right): trailing knee grounded, rear toe low
    set_bone_rot(arm_obj, "mixamorigLeftUpLeg", rx_deg=2.0, ry_deg=-8.0, rz_deg=12.0)
    set_bone_rot(arm_obj, "mixamorigLeftLeg", rx_deg=-76.0)
    set_bone_rot(arm_obj, "mixamorigLeftFoot", rx_deg=-14.0)

    # Anatomical LEFT arm (+X): reaches straight down with flat palm kissing ground
    set_bone_rot(arm_obj, "mixamorigLeftShoulder", rx_deg=12.0, rz_deg=-25.0)
    set_bone_rot(arm_obj, "mixamorigLeftArm", rx_deg=64.0 - 0.8 * breath, rz_deg=-10.0)
    set_bone_rot(arm_obj, "mixamorigLeftForeArm", rx_deg=0.0)
    set_bone_rot(arm_obj, "mixamorigLeftHand", rx_deg=-12.0, rz_deg=68.0)
    set_hand_curl(arm_obj, "Left", amount_deg=2.0, thumb_deg=4.0)

    # Anatomical RIGHT arm (-X): poised back-out in a clean superhero fist (clear of front boot!)
    set_bone_rot(arm_obj, "mixamorigRightShoulder", rz_deg=8.0)
    set_bone_rot(arm_obj, "mixamorigRightArm", rx_deg=-30.0 + 1.2 * breath, ry_deg=14.0, rz_deg=-36.0)
    set_bone_rot(arm_obj, "mixamorigRightForeArm", rx_deg=56.0 + 1.2 * breath)
    set_hand_curl(arm_obj, "Right", amount_deg=72.0, thumb_deg=44.0)
    return 0.0


def _smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _eval_standing_leap(arm_obj, u, t_ready, t_squat, t_to, t_ld, t_cush, t_hold, t_rec, h_jump):
    """
    Shared Earth-gravity athletic standing leap (Plan B+ joints):
      Ready -> Counter-movement Squat (flat soles, arms back)
      -> Explosive Triple-Extension Push-Off (accelerating t^1.6, ToeBase flat-forefoot, overhead arms)
      -> CoM Ballistic Parabola + Asymmetric Parkour/Hero Apex (NO T-pose!)
      -> Forefoot-First Touchdown -> Deep Gravity-Absorption Cushion Dip -> Elastic Recovery
    """
    ready = {
        "mixamorigHips": (0, 0, 0),
        "mixamorigSpine": (0, 0, 0),
        "mixamorigSpine1": (0, 0, 0),
        "mixamorigSpine2": (0, 0, 0),
        "mixamorigNeck": (0, 0, 0),
        "mixamorigHead": (0, 0, 0),
        "mixamorigLeftShoulder": (0, 0, 0),
        "mixamorigRightShoulder": (0, 0, 0),
        "mixamorigLeftArm": (4, 0, 6),
        "mixamorigLeftForeArm": (14, 0, 0),
        "mixamorigRightArm": (4, 0, -6),
        "mixamorigRightForeArm": (14, 0, 0),
        "mixamorigLeftUpLeg": (3, 0, 3),
        "mixamorigLeftLeg": (-5, 0, 0),
        "mixamorigLeftFoot": (2, 0, 0),
        "mixamorigLeftToeBase": (0, 0, 0),
        "mixamorigRightUpLeg": (3, 0, -3),
        "mixamorigRightLeg": (-5, 0, 0),
        "mixamorigRightFoot": (2, 0, 0),
        "mixamorigRightToeBase": (0, 0, 0),
    }
    squat = {
        "mixamorigHips": (22, 0, 0),
        "mixamorigSpine": (7, 0, 0),
        "mixamorigSpine1": (7, 0, 0),
        "mixamorigSpine2": (6, 0, 0),
        "mixamorigNeck": (-12, 0, 0),
        "mixamorigHead": (-14, 0, 0),
        "mixamorigLeftShoulder": (0, 0, -4),
        "mixamorigRightShoulder": (0, 0, 4),
        "mixamorigLeftArm": (-62, 0, 14),
        "mixamorigLeftForeArm": (24, 0, 0),
        "mixamorigRightArm": (-62, 0, -14),
        "mixamorigRightForeArm": (24, 0, 0),
        "mixamorigLeftUpLeg": (82, 0, 6),
        "mixamorigLeftLeg": (-96, 0, 0),
        "mixamorigLeftFoot": (14, 0, 0),
        "mixamorigLeftToeBase": (0, 0, 0),
        "mixamorigRightUpLeg": (82, 0, -6),
        "mixamorigRightLeg": (-96, 0, 0),
        "mixamorigRightFoot": (14, 0, 0),
        "mixamorigRightToeBase": (0, 0, 0),
    }
    launch = {
        "mixamorigHips": (-4, 0, 0),
        "mixamorigSpine": (-4, 0, 0),
        "mixamorigSpine1": (-5, 0, 0),
        "mixamorigSpine2": (-5, 0, 0),
        "mixamorigNeck": (-6, 0, 0),
        "mixamorigHead": (-4, 0, 0),
        "mixamorigLeftShoulder": (0, 0, -16),
        "mixamorigRightShoulder": (0, 0, 16),
        "mixamorigLeftArm": (158, 0, 14),
        "mixamorigLeftForeArm": (14, 0, 0),
        "mixamorigRightArm": (158, 0, -14),
        "mixamorigRightForeArm": (14, 0, 0),
        "mixamorigLeftUpLeg": (-6, 0, 4),
        "mixamorigLeftLeg": (-4, 0, 0),
        "mixamorigLeftFoot": (-46, 0, 0),
        "mixamorigLeftToeBase": (44, 0, 0),
        "mixamorigRightUpLeg": (-6, 0, -4),
        "mixamorigRightLeg": (-4, 0, 0),
        "mixamorigRightFoot": (-46, 0, 0),
        "mixamorigRightToeBase": (44, 0, 0),
    }
    apex = {
        "mixamorigHips": (10, 6, 0),
        "mixamorigSpine": (4, -3, 0),
        "mixamorigSpine1": (4, -3, 0),
        "mixamorigSpine2": (3, -3, 0),
        "mixamorigNeck": (-8, 0, 0),
        "mixamorigHead": (-10, 0, 0),
        "mixamorigLeftShoulder": (0, 0, -10),
        "mixamorigRightShoulder": (0, 0, 8),
        "mixamorigLeftArm": (128, 0, 16),
        "mixamorigLeftForeArm": (52, 0, 0),
        "mixamorigRightArm": (-28, 0, -22),
        "mixamorigRightForeArm": (48, 0, 0),
        "mixamorigRightUpLeg": (96, 0, -6),
        "mixamorigRightLeg": (-108, 0, 0),
        "mixamorigRightFoot": (-16, 0, 0),
        "mixamorigRightToeBase": (-6, 0, 0),
        "mixamorigLeftUpLeg": (24, 0, 6),
        "mixamorigLeftLeg": (-78, 0, 0),
        "mixamorigLeftFoot": (-24, 0, 0),
        "mixamorigLeftToeBase": (-6, 0, 0),
    }
    touchdown = {
        "mixamorigHips": (10, 0, 0),
        "mixamorigSpine": (3, 0, 0),
        "mixamorigSpine1": (3, 0, 0),
        "mixamorigSpine2": (3, 0, 0),
        "mixamorigNeck": (-6, 0, 0),
        "mixamorigHead": (-8, 0, 0),
        "mixamorigLeftShoulder": (0, 0, 0),
        "mixamorigRightShoulder": (0, 0, 0),
        "mixamorigLeftArm": (32, 0, 20),
        "mixamorigLeftForeArm": (26, 0, 0),
        "mixamorigRightArm": (32, 0, -20),
        "mixamorigRightForeArm": (26, 0, 0),
        "mixamorigLeftUpLeg": (24, 0, 5),
        "mixamorigLeftLeg": (-26, 0, 0),
        "mixamorigLeftFoot": (-22, 0, 0),
        "mixamorigLeftToeBase": (20, 0, 0),
        "mixamorigRightUpLeg": (24, 0, -5),
        "mixamorigRightLeg": (-26, 0, 0),
        "mixamorigRightFoot": (-22, 0, 0),
        "mixamorigRightToeBase": (20, 0, 0),
    }
    cushion = {
        "mixamorigHips": (22, 0, 0),
        "mixamorigSpine": (8, 0, 0),
        "mixamorigSpine1": (7, 0, 0),
        "mixamorigSpine2": (6, 0, 0),
        "mixamorigNeck": (-12, 0, 0),
        "mixamorigHead": (-14, 0, 0),
        "mixamorigLeftShoulder": (0, 0, 0),
        "mixamorigRightShoulder": (0, 0, 0),
        "mixamorigLeftArm": (56, 0, 20),
        "mixamorigLeftForeArm": (32, 0, 0),
        "mixamorigRightArm": (56, 0, -20),
        "mixamorigRightForeArm": (32, 0, 0),
        "mixamorigLeftUpLeg": (80, 0, 8),
        "mixamorigLeftLeg": (-94, 0, 0),
        "mixamorigLeftFoot": (14, 0, 0),
        "mixamorigLeftToeBase": (0, 0, 0),
        "mixamorigRightUpLeg": (80, 0, -8),
        "mixamorigRightLeg": (-94, 0, 0),
        "mixamorigRightFoot": (14, 0, 0),
        "mixamorigRightToeBase": (0, 0, 0),
    }

    flat_w = 0.0
    mode = "grounded"
    tau = 0.0

    if u < t_ready:
        breath = math.sin(math.pi * (u / max(t_ready, 1e-4)))
        pose = dict(ready)
        pose["mixamorigSpine2"] = (1.5 * breath, 0, 0)
        curl = 18.0
    elif u < t_squat:
        t = _smoothstep((u - t_ready) / (t_squat - t_ready))
        pose = _blend_pose_dict(ready, squat, t)
        flat_w = t
        curl = 18.0 + 30.0 * t
    elif u < t_to:
        # Accelerating push-off (t^1.6) — NO smoothstep stall at liftoff!
        raw = max(0.0, min(1.0, (u - t_squat) / (t_to - t_squat)))
        t = raw ** 1.6
        pose = _blend_pose_dict(squat, launch, t)
        flat_w = max(0.0, 1.0 - raw * 2.4)
        curl = 48.0 - 24.0 * t
    elif u <= t_ld:
        mode = "airborne_jump"
        tau = max(0.0, min(1.0, (u - t_to) / (t_ld - t_to)))
        if tau < 0.46:
            p = tau / 0.46
            pose = _blend_pose_dict(launch, apex, 1.0 - (1.0 - p) ** 2.0)
            curl = 24.0 + 32.0 * p
        elif tau < 0.60:
            pose = dict(apex)
            curl = 56.0
        else:
            p = (tau - 0.60) / 0.40
            pose = _blend_pose_dict(apex, touchdown, p ** 1.5)
            curl = 56.0 - 30.0 * p
    elif u < t_cush:
        # Fast gravity-absorption compression plunge right after forefoot touchdown!
        raw = max(0.0, min(1.0, (u - t_ld) / (t_cush - t_ld)))
        t = 1.0 - (1.0 - raw) ** 2.2
        pose = _blend_pose_dict(touchdown, cushion, t)
        flat_w = t
        curl = 26.0 + 18.0 * t
    elif u < t_hold:
        pose = cushion
        flat_w = 1.0
        curl = 44.0
    elif u < t_rec:
        t = _smoothstep((u - t_hold) / (t_rec - t_hold))
        pose = _blend_pose_dict(cushion, ready, t)
        flat_w = 1.0 - t
        curl = 44.0 - 26.0 * t
    else:
        pose = ready
        curl = 18.0

    for bn, (rx, ry, rz) in pose.items():
        set_bone_rot(arm_obj, bn, rx, ry, rz)
    set_hand_curl(arm_obj, "Right", amount_deg=curl, thumb_deg=curl * 0.6)
    set_hand_curl(arm_obj, "Left", amount_deg=curl, thumb_deg=curl * 0.6)

    # Analytically enforce dead-flat planted soles during counter-movement squat & landing cushion
    if flat_w > 0.001:
        for side in ("Left", "Right"):
            pb_foot = arm_obj.pose.bones[f"mixamorig{side}Foot"]
            orig_e = pb_foot.rotation_euler.copy()
            align_foot_flat_world(arm_obj, side)
            if flat_w < 0.999:
                q_orig = orig_e.to_quaternion()
                q_flat = pb_foot.rotation_euler.to_quaternion()
                pb_foot.rotation_euler = q_orig.slerp(q_flat, flat_w).to_euler("XYZ")
                bpy.context.view_layer.update()

    if mode == "airborne_jump":
        return {"mode": "airborne_jump", "tau": tau, "h_jump": h_jump}
    return {"mode": "grounded", "dx": 0.0, "dy": 0.0}


def _pose_hero_leap(arm_obj, u):
    # Option B: Explosive standing leap (72 frames @ 30fps = 2.40s, T_air=0.70s, H=0.60m -> g=9.80 m/s^2!)
    return _eval_standing_leap(
        arm_obj, u,
        t_ready=0.10, t_squat=0.28, t_to=0.36, t_ld=0.65,
        t_cush=0.73, t_hold=0.78, t_rec=1.00, h_jump=0.60,
    )


def _pose_starlight_burst(arm_obj, u):
    # 14-20.5s reference beat: cradle orb palm-up -> cup at chest -> overhead magician flourish -> grand butterfly reveal!
    def blend_dict(a, b, t):
        keys = set(a.keys()) | set(b.keys())
        return {k: (a.get(k, (0, 0, 0))[0] + (b.get(k, (0, 0, 0))[0] - a.get(k, (0, 0, 0))[0]) * t,
                    a.get(k, (0, 0, 0))[1] + (b.get(k, (0, 0, 0))[1] - a.get(k, (0, 0, 0))[1]) * t,
                    a.get(k, (0, 0, 0))[2] + (b.get(k, (0, 0, 0))[2] - a.get(k, (0, 0, 0))[2]) * t)
                for k in keys}

    cradle = {
        "mixamorigHips": (2, 8, 0),
        "mixamorigSpine": (2, 4, 0),
        "mixamorigSpine1": (2, 4, 0),
        "mixamorigSpine2": (3, 4, 0),
        "mixamorigNeck": (8, 4, 0),
        "mixamorigHead": (12, 8, 0),
        # Left arm (+X) holds glowing orb forward palm-up (elbow bent forward, wrist supinated)
        "mixamorigLeftArm": (22, 0, 4),
        "mixamorigLeftForeArm": (68, 0, 0),
        "mixamorigLeftHand": (-4, -88, 0),
        "mixamorigRightArm": (10, 0, -10),
        "mixamorigRightForeArm": (24, 0, 0),
        "mixamorigLeftUpLeg": (4, 0, 3),
        "mixamorigLeftLeg": (-6, 0, 0),
        "mixamorigLeftFoot": (2, 0, 0),
        "mixamorigRightUpLeg": (4, 0, -3),
        "mixamorigRightLeg": (-6, 0, 0),
        "mixamorigRightFoot": (2, 0, 0),
    }
    cup = {
        "mixamorigHips": (5, 0, 0),
        "mixamorigSpine": (4, 0, 0),
        "mixamorigSpine1": (4, 0, 0),
        "mixamorigSpine2": (4, 0, 0),
        "mixamorigNeck": (8, 0, 0),
        "mixamorigHead": (10, 0, 0),
        "mixamorigLeftArm": (28, 0, -8),
        "mixamorigLeftForeArm": (68, 0, 0),
        "mixamorigLeftHand": (-4, -76, 0),
        "mixamorigRightArm": (28, 0, 8),
        "mixamorigRightForeArm": (68, 0, 0),
        "mixamorigRightHand": (-4, 76, 0),
        "mixamorigLeftUpLeg": (12, 0, 4),
        "mixamorigLeftLeg": (-18, 0, 0),
        "mixamorigLeftFoot": (6, 0, 0),
        "mixamorigRightUpLeg": (12, 0, -4),
        "mixamorigRightLeg": (-18, 0, 0),
        "mixamorigRightFoot": (6, 0, 0),
    }
    flourish = {
        "mixamorigHips": (0, -4, 0),
        "mixamorigSpine": (-2, 0, 0),
        "mixamorigSpine1": (-3, 0, 0),
        "mixamorigSpine2": (-4, -4, 0),
        "mixamorigNeck": (-4, -4, 0),
        "mixamorigHead": (-8, -6, 0),
        "mixamorigRightArm": (14, 72, -138),
        "mixamorigRightForeArm": (62, 0, 0),
        "mixamorigRightHand": (-12, 0, 0),
        "mixamorigLeftArm": (16, -24, 58),
        "mixamorigLeftForeArm": (22, 0, 0),
        "mixamorigLeftUpLeg": (4, 0, 4),
        "mixamorigLeftLeg": (-6, 0, 0),
        "mixamorigLeftFoot": (2, 0, 0),
        "mixamorigRightUpLeg": (4, 0, -4),
        "mixamorigRightLeg": (-6, 0, 0),
        "mixamorigRightFoot": (2, 0, 0),
    }
    reveal = {
        "mixamorigHips": (-2, 0, 0),
        "mixamorigSpine": (-2, 0, 0),
        "mixamorigSpine1": (-3, 0, 0),
        "mixamorigSpine2": (-6, 0, 0),
        "mixamorigNeck": (-6, 0, 0),
        "mixamorigHead": (-10, 0, 0),
        "mixamorigLeftArm": (12, -26, 92),
        "mixamorigLeftForeArm": (14, 0, 0),
        "mixamorigLeftHand": (-10, 0, 0),
        "mixamorigRightArm": (12, 26, -92),
        "mixamorigRightForeArm": (14, 0, 0),
        "mixamorigRightHand": (-10, 0, 0),
        "mixamorigLeftUpLeg": (3, 0, 5),
        "mixamorigLeftLeg": (-4, 0, 0),
        "mixamorigLeftFoot": (2, 0, 0),
        "mixamorigRightUpLeg": (3, 0, -5),
        "mixamorigRightLeg": (-4, 0, 0),
        "mixamorigRightFoot": (2, 0, 0),
    }

    if u < 0.22:
        pose = cradle
    elif u < 0.38:
        pose = blend_dict(cradle, cup, _smoothstep((u - 0.22) / 0.16))
    elif u < 0.56:
        pose = blend_dict(cup, flourish, _smoothstep((u - 0.38) / 0.18))
    elif u < 0.70:
        pose = blend_dict(flourish, reveal, _smoothstep((u - 0.56) / 0.14))
    elif u < 0.84:
        pose = reveal
        # Subtle breathing triumph sway during grand reveal
        sway = math.sin(2.0 * math.pi * (u - 0.70) / 0.14)
        pose["mixamorigSpine2"] = (-6 - 2 * sway, 0, 0)
        pose["mixamorigLeftArm"] = (12, -26, 92 + 4 * sway)
        pose["mixamorigRightArm"] = (12, 26, -92 - 4 * sway)
    else:
        pose = blend_dict(reveal, cradle, _smoothstep((u - 0.84) / 0.16))

    for bn, (rx, ry, rz) in pose.items():
        set_bone_rot(arm_obj, bn, rx, ry, rz)
    set_hand_curl(arm_obj, "Left", amount_deg=8.0 if u < 0.42 else 2.0, thumb_deg=6.0)
    set_hand_curl(arm_obj, "Right", amount_deg=8.0 if u < 0.42 else 2.0, thumb_deg=6.0)
    return 0.0


def _pose_fist_bump(arm_obj, u):
    # 21-23s reference beat: turn toward companion (+X) -> cock fist -> punch contact at u=0.50 -> recoil bounce -> return
    def blend_dict(a, b, t):
        keys = set(a.keys()) | set(b.keys())
        return {k: (a.get(k, (0, 0, 0))[0] + (b.get(k, (0, 0, 0))[0] - a.get(k, (0, 0, 0))[0]) * t,
                    a.get(k, (0, 0, 0))[1] + (b.get(k, (0, 0, 0))[1] - a.get(k, (0, 0, 0))[1]) * t,
                    a.get(k, (0, 0, 0))[2] + (b.get(k, (0, 0, 0))[2] - a.get(k, (0, 0, 0))[2]) * t)
                for k in keys}

    ready = {
        "mixamorigHips": (0, 12, 0),
        "mixamorigSpine": (0, 4, 0),
        "mixamorigSpine1": (0, 4, 0),
        "mixamorigSpine2": (0, 6, 0),
        "mixamorigNeck": (0, 4, 0),
        "mixamorigHead": (0, 8, 0),
        "mixamorigLeftArm": (14, 0, 12),
        "mixamorigLeftForeArm": (32, 0, 0),
        "mixamorigRightArm": (6, 0, -8),
        "mixamorigRightForeArm": (18, 0, 0),
        "mixamorigLeftUpLeg": (3, 0, 3),
        "mixamorigLeftLeg": (-5, 0, 0),
        "mixamorigLeftFoot": (2, 0, 0),
        "mixamorigRightUpLeg": (3, 0, -3),
        "mixamorigRightLeg": (-5, 0, 0),
        "mixamorigRightFoot": (2, 0, 0),
    }
    cock = {
        "mixamorigHips": (2, 16, 0),
        "mixamorigSpine": (1, 5, 0),
        "mixamorigSpine1": (1, 5, 0),
        "mixamorigSpine2": (2, 8, 0),
        "mixamorigNeck": (0, 5, 0),
        "mixamorigHead": (0, 12, -3),
        "mixamorigLeftArm": (32, -16, 36),
        "mixamorigLeftForeArm": (88, 0, 0),
        "mixamorigRightArm": (4, 0, -10),
        "mixamorigRightForeArm": (22, 0, 0),
        "mixamorigLeftUpLeg": (5, 0, 4),
        "mixamorigLeftLeg": (-8, 0, 0),
        "mixamorigLeftFoot": (3, 0, 0),
        "mixamorigRightUpLeg": (5, 0, -4),
        "mixamorigRightLeg": (-8, 0, 0),
        "mixamorigRightFoot": (3, 0, 0),
    }
    impact = {
        "mixamorigHips": (2, 22, 0),
        "mixamorigSpine": (2, 7, 0),
        "mixamorigSpine1": (2, 8, 0),
        "mixamorigSpine2": (3, 12, 0),
        "mixamorigNeck": (-2, 4, 0),
        "mixamorigHead": (-2, 14, -4),
        # Left arm (+X) punches decisively forward-right toward companion at chest height
        "mixamorigLeftArm": (84, 0, 12),
        "mixamorigLeftForeArm": (14, 0, 0),
        "mixamorigRightArm": (-6, 0, -14),
        "mixamorigRightForeArm": (24, 0, 0),
        "mixamorigLeftUpLeg": (6, 0, 5),
        "mixamorigLeftLeg": (-9, 0, 0),
        "mixamorigLeftFoot": (3, 0, 0),
        "mixamorigRightUpLeg": (4, 0, -4),
        "mixamorigRightLeg": (-7, 0, 0),
        "mixamorigRightFoot": (3, 0, 0),
    }
    recoil = {
        "mixamorigHips": (0, 14, 0),
        "mixamorigSpine": (-1, 4, 0),
        "mixamorigSpine1": (-1, 4, 0),
        "mixamorigSpine2": (-2, 6, 0),
        "mixamorigNeck": (-2, 4, 0),
        "mixamorigHead": (-4, 8, 4),
        "mixamorigLeftArm": (52, -12, 34),
        "mixamorigLeftForeArm": (56, 0, 0),
        "mixamorigRightArm": (2, 0, -10),
        "mixamorigRightForeArm": (20, 0, 0),
        "mixamorigLeftUpLeg": (3, 0, 3),
        "mixamorigLeftLeg": (-5, 0, 0),
        "mixamorigLeftFoot": (2, 0, 0),
        "mixamorigRightUpLeg": (3, 0, -3),
        "mixamorigRightLeg": (-5, 0, 0),
        "mixamorigRightFoot": (2, 0, 0),
    }

    if u < 0.24:
        pose = ready
    elif u < 0.44:
        pose = blend_dict(ready, cock, _smoothstep((u - 0.24) / 0.20))
    elif u < 0.52:
        pose = blend_dict(cock, impact, _smoothstep((u - 0.44) / 0.08))
    elif u < 0.70:
        pose = blend_dict(impact, recoil, _smoothstep((u - 0.52) / 0.18))
    else:
        pose = blend_dict(recoil, ready, _smoothstep((u - 0.70) / 0.30))

    for bn, (rx, ry, rz) in pose.items():
        set_bone_rot(arm_obj, bn, rx, ry, rz)
    fist_l = 78.0 if (0.24 <= u <= 0.74) else 32.0
    set_hand_curl(arm_obj, "Left", amount_deg=fist_l, thumb_deg=fist_l * 0.65)
    set_hand_curl(arm_obj, "Right", amount_deg=24.0, thumb_deg=14.0)
    return 0.0


def _pose_star_gift(arm_obj, u):
    # 23.5-30s reference beat: warm subtle bow, anatomical Left arm (+X) offers glowing 5-point star PALM UP!
    if u < 0.18:
        env = _smoothstep(u / 0.18)
    elif u > 0.84:
        env = _smoothstep((1.0 - u) / 0.16)
    else:
        env = 1.0

    breath = math.sin(2.0 * math.pi * u)
    set_bone_rot(arm_obj, "mixamorigHips", rx_deg=2.0 * env, ry_deg=-4.0 * env)
    set_bone_rot(arm_obj, "mixamorigSpine", rx_deg=(1.5 + 0.6 * breath) * env)
    set_bone_rot(arm_obj, "mixamorigSpine1", rx_deg=(1.5 + 0.8 * breath) * env)
    set_bone_rot(arm_obj, "mixamorigSpine2", rx_deg=(2.0 + 1.0 * breath) * env, ry_deg=4.0 * env)
    set_bone_rot(arm_obj, "mixamorigNeck", rx_deg=2.0 * env, ry_deg=-1.0 * env, rz_deg=3.5 * env)
    set_bone_rot(arm_obj, "mixamorigHead", rx_deg=(3.0 + 1.2 * breath) * env, ry_deg=-2.0 * env, rz_deg=7.5 * env)

    # Left arm (+X side) bends STRAIGHT forward toward viewer; hand supinates ry=-90 deg so palm faces UP (+Z)!
    set_bone_rot(arm_obj, "mixamorigLeftShoulder", rz_deg=-4.0 * env)
    set_bone_rot(arm_obj, "mixamorigLeftArm", rx_deg=6.0 + (18.0 + 2.0 * breath) * env, ry_deg=0.0, rz_deg=6.0 * (1.0 - env) - 4.0 * env)
    set_bone_rot(arm_obj, "mixamorigLeftForeArm", rx_deg=18.0 + (48.0 - 2.0 * breath) * env, ry_deg=0.0, rz_deg=0.0)
    set_bone_rot(arm_obj, "mixamorigLeftHand", rx_deg=-6.0 * env, ry_deg=-90.0 * env, rz_deg=0.0)
    set_hand_curl(arm_obj, "Left", amount_deg=20.0 - 12.0 * env, thumb_deg=12.0 - 8.0 * env)

    # Right arm relaxed gently beside hip
    set_bone_rot(arm_obj, "mixamorigRightArm", rx_deg=6.0, rz_deg=-6.0)
    set_bone_rot(arm_obj, "mixamorigRightForeArm", rx_deg=16.0)
    set_hand_curl(arm_obj, "Right", amount_deg=18.0, thumb_deg=10.0)

    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        set_bone_rot(arm_obj, f"mixamorig{side}UpLeg", rx_deg=2.5, rz_deg=sgn * 2.0)
        set_bone_rot(arm_obj, f"mixamorig{side}Leg", rx_deg=-5.0)
        set_bone_rot(arm_obj, f"mixamorig{side}Foot", rx_deg=2.5)
    return 0.0


def _pose_duo_act1_leap(arm_obj, lu):
    # Option B Act 1 for DuoShow (4.5s window: T_air=0.72s, H=0.64m -> g=9.88 m/s^2!)
    return _eval_standing_leap(
        arm_obj, lu,
        t_ready=0.16, t_squat=0.34, t_to=0.42, t_ld=0.58,
        t_cush=0.65, t_hold=0.72, t_rec=0.90, h_jump=0.64,
    )


def _hduo_act2(arm_obj, lu):
    lu = max(0.0, min(1.0, lu))
    turn = math.sin(math.pi * lu)
    set_bone_rot(arm_obj, "mixamorigHips", ry_deg=8.0 * turn)
    set_bone_rot(arm_obj, "mixamorigSpine2", ry_deg=10.0 * turn)
    set_bone_rot(arm_obj, "mixamorigNeck", ry_deg=8.0 * turn)
    set_bone_rot(arm_obj, "mixamorigHead", rx_deg=4.0 * math.sin(2.0 * math.pi * lu), ry_deg=18.0 * turn)
    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        set_bone_rot(arm_obj, f"mixamorig{side}Arm", rx_deg=6.0, rz_deg=sgn * 8.0)
        set_bone_rot(arm_obj, f"mixamorig{side}ForeArm", rx_deg=18.0)
        set_hand_curl(arm_obj, side, amount_deg=20.0, thumb_deg=12.0)
        set_bone_rot(arm_obj, f"mixamorig{side}UpLeg", rx_deg=2.0, rz_deg=sgn * 2.0)
        set_bone_rot(arm_obj, f"mixamorig{side}Leg", rx_deg=-4.0)
        set_bone_rot(arm_obj, f"mixamorig{side}Foot", rx_deg=2.0)
    return 0.0, 0.0


def _hduo_act3(arm_obj, lu):
    lu = max(0.0, min(1.0, lu))
    reach = _smoothstep(min(1.0, lu / 0.45))
    catch_dip = math.sin(math.pi * max(0.0, min(1.0, (lu - 0.65) / 0.25)))
    set_bone_rot(arm_obj, "mixamorigHips", ry_deg=16.0 * reach)
    set_bone_rot(arm_obj, "mixamorigSpine2", rx_deg=3.0 * catch_dip, ry_deg=12.0 * reach)
    set_bone_rot(arm_obj, "mixamorigNeck", rx_deg=6.0 * reach, ry_deg=6.0 * reach)
    set_bone_rot(arm_obj, "mixamorigHead", rx_deg=10.0 * reach, ry_deg=12.0 * reach)
    set_bone_rot(arm_obj, "mixamorigLeftArm", rx_deg=6.0 + 18.0 * reach + 8.0 * catch_dip, rz_deg=8.0)
    set_bone_rot(arm_obj, "mixamorigLeftForeArm", rx_deg=18.0 + 50.0 * reach)
    set_bone_rot(arm_obj, "mixamorigLeftHand", rx_deg=-6.0 * reach, ry_deg=-90.0 * reach)
    set_hand_curl(arm_obj, "Left", amount_deg=20.0 - 12.0 * reach, thumb_deg=12.0 - 8.0 * reach)
    set_bone_rot(arm_obj, "mixamorigRightArm", rx_deg=8.0, rz_deg=-10.0)
    set_bone_rot(arm_obj, "mixamorigRightForeArm", rx_deg=20.0)
    set_hand_curl(arm_obj, "Right", amount_deg=18.0, thumb_deg=10.0)
    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        set_bone_rot(arm_obj, f"mixamorig{side}UpLeg", rx_deg=3.0, rz_deg=sgn * 2.5)
        set_bone_rot(arm_obj, f"mixamorig{side}Leg", rx_deg=-5.0)
        set_bone_rot(arm_obj, f"mixamorig{side}Foot", rx_deg=2.0)
    return 0.0, 0.0


def _hduo_act4(arm_obj, lu):
    return _pose_starlight_burst(arm_obj, max(0.0, min(1.0, lu))), 0.0


def _hduo_act5(arm_obj, lu):
    # Act 5: Lateral 2-step +0.44m inward -> smooth wrist-to-fist -> Left fist bump at u=0.775 -> recoil -> step back!
    lu = max(0.0, min(1.0, lu))
    dx = 0.0
    hand_rx = 0.0
    hand_ry = 0.0
    s_lead = 0.0
    s_trail = 0.0
    if lu < 0.36:
        mt = _smoothstep(lu / 0.36)
        dx = 0.44 * mt
        arm_rx = 22.0 + 10.0 * mt
        fa_rx = 68.0 + 16.0 * mt
        hand_rx = -4.0 * (1.0 - mt)
        hand_ry = -88.0 * (1.0 - mt)
        fist_l = 8.0 + 70.0 * mt
        yaw = 8.0 * (1.0 - mt) + 22.0 * math.sin(math.pi * min(1.0, lu / 0.90))
        s_lead = math.sin(math.pi * min(1.0, max(0.0, lu / 0.20)))
        s_trail = math.sin(math.pi * min(1.0, max(0.0, (lu - 0.14) / 0.22)))
    elif lu < 0.533:
        dx = 0.44
        pt = _smoothstep((lu - 0.36) / 0.173)
        arm_rx = 32.0 + 54.0 * pt
        fa_rx = 84.0 - 68.0 * pt
        fist_l = 78.0
        yaw = 22.0 * math.sin(math.pi * min(1.0, lu / 0.90))
    elif lu < 0.68:
        dx = 0.44
        rt = _smoothstep((lu - 0.533) / 0.147)
        arm_rx = 86.0 - 38.0 * rt
        fa_rx = 16.0 + 42.0 * rt
        fist_l = 78.0
        yaw = 22.0 * math.sin(math.pi * min(1.0, lu / 0.90))
    else:
        bt = _smoothstep((lu - 0.68) / 0.32)
        dx = 0.44 * (1.0 - bt)
        arm_rx = 48.0 * (1.0 - bt) + 6.0 * bt
        fa_rx = 58.0 * (1.0 - bt) + 18.0 * bt
        fist_l = 78.0 - 58.0 * bt
        yaw = 22.0 * math.sin(math.pi * min(1.0, lu / 0.90))
        s_trail = math.sin(math.pi * min(1.0, max(0.0, (lu - 0.68) / 0.18)))
        s_lead = math.sin(math.pi * min(1.0, max(0.0, (lu - 0.80) / 0.20)))

    hip_roll = 2.5 * (s_trail - s_lead)
    set_bone_rot(arm_obj, "mixamorigHips", ry_deg=yaw, rz_deg=hip_roll)
    set_bone_rot(arm_obj, "mixamorigSpine2", ry_deg=yaw * 0.45)
    set_bone_rot(arm_obj, "mixamorigHead", ry_deg=yaw * 0.45)
    set_bone_rot(arm_obj, "mixamorigLeftArm", rx_deg=arm_rx, rz_deg=6.0 + 6.0 * math.sin(math.pi * lu))
    set_bone_rot(arm_obj, "mixamorigLeftForeArm", rx_deg=fa_rx)
    set_bone_rot(arm_obj, "mixamorigLeftHand", rx_deg=hand_rx, ry_deg=hand_ry)
    set_hand_curl(arm_obj, "Left", amount_deg=fist_l, thumb_deg=fist_l * 0.64)
    set_bone_rot(arm_obj, "mixamorigRightArm", rx_deg=6.0, rz_deg=-10.0)
    set_bone_rot(arm_obj, "mixamorigRightForeArm", rx_deg=20.0)
    set_hand_curl(arm_obj, "Right", amount_deg=22.0, thumb_deg=12.0)

    set_bone_rot(arm_obj, "mixamorigLeftUpLeg", rx_deg=3.0 + 18.0 * s_lead, rz_deg=3.0 + 9.0 * s_lead)
    set_bone_rot(arm_obj, "mixamorigLeftLeg", rx_deg=-6.0 - 30.0 * s_lead)
    set_bone_rot(arm_obj, "mixamorigLeftFoot", rx_deg=3.0 + 12.0 * s_lead)
    set_bone_rot(arm_obj, "mixamorigRightUpLeg", rx_deg=3.0 + 18.0 * s_trail, rz_deg=-3.0 - 9.0 * s_trail)
    set_bone_rot(arm_obj, "mixamorigRightLeg", rx_deg=-6.0 - 30.0 * s_trail)
    set_bone_rot(arm_obj, "mixamorigRightFoot", rx_deg=3.0 + 12.0 * s_trail)
    return 0.0, dx


def _hduo_act6(arm_obj, lu):
    return _pose_star_gift(arm_obj, max(0.0, min(1.0, lu))), 0.0


def _blend_humanoid_acts(arm_obj, fn_a, lu_a, fn_b, lu_b, alpha):
    reset_pose(arm_obj)
    lift_a, dx_a = fn_a(arm_obj, lu_a)
    rot_a = {pb.name: Vector(pb.rotation_euler) for pb in arm_obj.pose.bones if pb.rotation_mode == "XYZ"}
    reset_pose(arm_obj)
    lift_b, dx_b = fn_b(arm_obj, lu_b)
    rot_b = {pb.name: Vector(pb.rotation_euler) for pb in arm_obj.pose.bones if pb.rotation_mode == "XYZ"}
    s = _smoothstep(alpha)
    reset_pose(arm_obj)
    for bn, ea in rot_a.items():
        arm_obj.pose.bones[bn].rotation_euler = ea.lerp(rot_b[bn], s)
    return lift_a * (1.0 - s) + lift_b * s, dx_a * (1.0 - s) + dx_b * s


def _pose_duo_show(arm_obj, u):
    """
    24.0s synchronized 6-act duet ("给卡布的星光小魔术") paired with wheeled robot DuoShow.
    Smooth cross-fade blend windows (half_w=0.014, ±0.336s) eliminate all act-boundary snaps!
    """
    if u < 0.1875:
        return _pose_duo_act1_leap(arm_obj, u / 0.1875)

    bounds = (0.1875, 0.3333, 0.5000, 0.7083, 0.8333, 1.0000)
    fns = (_hduo_act2, _hduo_act3, _hduo_act4, _hduo_act5, _hduo_act6)
    half_w = 0.014

    for idx in range(len(fns) - 1):
        b = bounds[idx + 1]
        if (b - half_w) <= u <= (b + half_w):
            lu_a = (u - bounds[idx]) / (b - bounds[idx])
            lu_b = (u - b) / (bounds[idx + 2] - b)
            alpha = (u - (b - half_w)) / (2.0 * half_w)
            return _blend_humanoid_acts(arm_obj, fns[idx], lu_a, fns[idx + 1], lu_b, alpha)

    for idx, fn in enumerate(fns):
        if u < bounds[idx + 1] or idx == len(fns) - 1:
            lu = (u - bounds[idx]) / (bounds[idx + 1] - bounds[idx])
            return fn(arm_obj, lu)
    return 0.0, 0.0


def _pose_backflip(arm_obj, u):
    """
    Explosive standing Backflip (84 frames @ 30fps = 2.80s, seamless loop):
      0.00 -> 0.12 : Athletic ready stance
      0.12 -> 0.27 : Counter-movement squat & arm wind-up back
      0.27 -> 0.36 : Accelerating push-off (t^1.6), plantarflexion + flat-toe, back-arch, overhead arm throw
      0.36 -> 0.61 : Earth-gravity ballistic parabola (T_air=0.70s, H=0.60m -> g=9.80 m/s^2) + -360 deg tuck flip
      0.61 -> 0.69 : Fast gravity-absorption compression dip (1-(1-t)^2.4, zero air-brake stall!)
      0.69 -> 0.74 : Brief heavy shock-absorb settle hold (flat soles)
      0.74 -> 1.00 : Elastic rise to upright stance (Hips rx = -360 deg == 0 deg!)
    """
    ready = {
        "mixamorigHips": (0, 0, 0),
        "mixamorigSpine": (0, 0, 0),
        "mixamorigSpine1": (0, 0, 0),
        "mixamorigSpine2": (0, 0, 0),
        "mixamorigNeck": (0, 0, 0),
        "mixamorigHead": (0, 0, 0),
        "mixamorigLeftShoulder": (0, 0, 0),
        "mixamorigRightShoulder": (0, 0, 0),
        "mixamorigLeftArm": (4, 0, 6),
        "mixamorigLeftForeArm": (14, 0, 0),
        "mixamorigRightArm": (4, 0, -6),
        "mixamorigRightForeArm": (14, 0, 0),
        "mixamorigLeftUpLeg": (3, 0, 3),
        "mixamorigLeftLeg": (-5, 0, 0),
        "mixamorigLeftFoot": (2, 0, 0),
        "mixamorigLeftToeBase": (0, 0, 0),
        "mixamorigRightUpLeg": (3, 0, -3),
        "mixamorigRightLeg": (-5, 0, 0),
        "mixamorigRightFoot": (2, 0, 0),
        "mixamorigRightToeBase": (0, 0, 0),
    }
    squat = {
        "mixamorigHips": (18, 0, 0),
        "mixamorigSpine": (6, 0, 0),
        "mixamorigSpine1": (6, 0, 0),
        "mixamorigSpine2": (6, 0, 0),
        "mixamorigNeck": (-10, 0, 0),
        "mixamorigHead": (-12, 0, 0),
        "mixamorigLeftShoulder": (0, 0, -4),
        "mixamorigRightShoulder": (0, 0, 4),
        "mixamorigLeftArm": (-56, 0, 12),
        "mixamorigLeftForeArm": (18, 0, 0),
        "mixamorigRightArm": (-56, 0, -12),
        "mixamorigRightForeArm": (18, 0, 0),
        "mixamorigLeftUpLeg": (76, 0, 6),
        "mixamorigLeftLeg": (-90, 0, 0),
        "mixamorigLeftFoot": (24, 0, 0),
        "mixamorigLeftToeBase": (-10, 0, 0),
        "mixamorigRightUpLeg": (76, 0, -6),
        "mixamorigRightLeg": (-90, 0, 0),
        "mixamorigRightFoot": (24, 0, 0),
        "mixamorigRightToeBase": (-10, 0, 0),
    }
    launch = {
        "mixamorigHips": (-14, 0, 0),
        "mixamorigSpine": (-10, 0, 0),
        "mixamorigSpine1": (-12, 0, 0),
        "mixamorigSpine2": (-12, 0, 0),
        "mixamorigNeck": (-14, 0, 0),
        "mixamorigHead": (-12, 0, 0),
        "mixamorigLeftShoulder": (0, 0, -18),
        "mixamorigRightShoulder": (0, 0, 18),
        "mixamorigLeftArm": (168, 0, 14),
        "mixamorigLeftForeArm": (10, 0, 0),
        "mixamorigRightArm": (168, 0, -14),
        "mixamorigRightForeArm": (10, 0, 0),
        "mixamorigLeftUpLeg": (-6, 0, 4),
        "mixamorigLeftLeg": (-6, 0, 0),
        "mixamorigLeftFoot": (-46, 0, 0),
        "mixamorigLeftToeBase": (44, 0, 0),
        "mixamorigRightUpLeg": (-6, 0, -4),
        "mixamorigRightLeg": (-6, 0, 0),
        "mixamorigRightFoot": (-46, 0, 0),
        "mixamorigRightToeBase": (44, 0, 0),
    }
    tuck = {
        "mixamorigSpine": (12, 0, 0),
        "mixamorigSpine1": (13, 0, 0),
        "mixamorigSpine2": (13, 0, 0),
        "mixamorigNeck": (10, 0, 0),
        "mixamorigHead": (12, 0, 0),
        "mixamorigLeftShoulder": (0, 0, -6),
        "mixamorigRightShoulder": (0, 0, 6),
        "mixamorigLeftArm": (68, 0, 14),
        "mixamorigLeftForeArm": (82, 0, 0),
        "mixamorigRightArm": (68, 0, -14),
        "mixamorigRightForeArm": (82, 0, 0),
        "mixamorigLeftUpLeg": (118, 0, 8),
        "mixamorigLeftLeg": (-124, 0, 0),
        "mixamorigLeftFoot": (-22, 0, 0),
        "mixamorigLeftToeBase": (-6, 0, 0),
        "mixamorigRightUpLeg": (118, 0, -8),
        "mixamorigRightLeg": (-124, 0, 0),
        "mixamorigRightFoot": (-22, 0, 0),
        "mixamorigRightToeBase": (-6, 0, 0),
    }
    untuck = {
        "mixamorigSpine": (6, 0, 0),
        "mixamorigSpine1": (6, 0, 0),
        "mixamorigSpine2": (6, 0, 0),
        "mixamorigNeck": (-8, 0, 0),
        "mixamorigHead": (-10, 0, 0),
        "mixamorigLeftShoulder": (0, 0, -4),
        "mixamorigRightShoulder": (0, 0, 4),
        "mixamorigLeftArm": (44, 0, 26),
        "mixamorigLeftForeArm": (26, 0, 0),
        "mixamorigRightArm": (44, 0, -26),
        "mixamorigRightForeArm": (26, 0, 0),
        "mixamorigLeftUpLeg": (24, 0, 5),
        "mixamorigLeftLeg": (-26, 0, 0),
        "mixamorigLeftFoot": (-22, 0, 0),
        "mixamorigLeftToeBase": (20, 0, 0),
        "mixamorigRightUpLeg": (24, 0, -5),
        "mixamorigRightLeg": (-26, 0, 0),
        "mixamorigRightFoot": (-22, 0, 0),
        "mixamorigRightToeBase": (20, 0, 0),
    }
    land_crouch = {
        "mixamorigHips": (-340, 0, 0),  # -360 + 20 deg forward lean
        "mixamorigSpine": (7, 0, 0),
        "mixamorigSpine1": (7, 0, 0),
        "mixamorigSpine2": (7, 0, 0),
        "mixamorigNeck": (-12, 0, 0),
        "mixamorigHead": (-14, 0, 0),
        "mixamorigLeftShoulder": (0, 0, 0),
        "mixamorigRightShoulder": (0, 0, 0),
        "mixamorigLeftArm": (52, 0, 20),
        "mixamorigLeftForeArm": (30, 0, 0),
        "mixamorigRightArm": (52, 0, -20),
        "mixamorigRightForeArm": (30, 0, 0),
        "mixamorigLeftUpLeg": (78, 0, 7),
        "mixamorigLeftLeg": (-92, 0, 0),
        "mixamorigLeftFoot": (14, 0, 0),
        "mixamorigLeftToeBase": (0, 0, 0),
        "mixamorigRightUpLeg": (78, 0, -7),
        "mixamorigRightLeg": (-92, 0, 0),
        "mixamorigRightFoot": (14, 0, 0),
        "mixamorigRightToeBase": (0, 0, 0),
    }
    ready_end = dict(ready)
    ready_end["mixamorigHips"] = (-360, 0, 0)

    u_to, u_ld = 0.36, 0.61
    flat_w = 0.0
    if u < 0.12:
        pose = ready
        mode = "grounded"
        hand_amt = 18.0
    elif u < 0.27:
        t = _smoothstep((u - 0.12) / 0.15)
        pose = _blend_pose_dict(ready, squat, t)
        mode = "grounded"
        flat_w = t
        hand_amt = 18.0 + 30.0 * t
    elif u < u_to:
        # Accelerating push-off (raw^1.6) — NO pre-takeoff smoothstep stall!
        raw = max(0.0, min(1.0, (u - 0.27) / (u_to - 0.27)))
        t = raw ** 1.6
        pose = _blend_pose_dict(squat, launch, t)
        mode = "grounded"
        flat_w = max(0.0, 1.0 - raw * 2.4)
        hand_amt = 48.0 - 30.0 * t
    elif u <= u_ld:
        tau = (u - u_to) / (u_ld - u_to)
        # Conservation of angular momentum: faster spin while tightly tucked
        spin_progress = tau - (0.34 / (2.0 * math.pi)) * math.sin(2.0 * math.pi * tau)
        hips_rx = -14.0 + (-340.0 - (-14.0)) * spin_progress
        if tau < 0.16:
            p = tau / 0.16
            pose = _blend_pose_dict(launch, tuck, 1.0 - (1.0 - p) ** 2.0)
        elif tau < 0.64:
            pose = dict(tuck)
        else:
            p = (tau - 0.64) / 0.36
            pose = _blend_pose_dict(tuck, untuck, p ** 1.4)
        pose["mixamorigHips"] = (hips_rx, 0.0, 0.0)
        mode = "airborne"
        hand_amt = 62.0 if (0.14 <= tau <= 0.66) else 22.0
    elif u < 0.69:
        # Fast gravity-absorption compression dip (1-(1-raw)^2.4) — carries downward momentum cleanly!
        raw = max(0.0, min(1.0, (u - u_ld) / 0.08))
        t = 1.0 - (1.0 - raw) ** 2.4
        untuck_end = dict(untuck)
        untuck_end["mixamorigHips"] = (-340, 0, 0)
        pose = _blend_pose_dict(untuck_end, land_crouch, t)
        mode = "grounded"
        flat_w = t
        hand_amt = 22.0 + 20.0 * t
    elif u < 0.74:
        pose = land_crouch
        mode = "grounded"
        flat_w = 1.0
        hand_amt = 42.0
    else:
        t = _smoothstep((u - 0.74) / 0.26)
        pose = _blend_pose_dict(land_crouch, ready_end, t)
        mode = "grounded"
        flat_w = 1.0 - t
        hand_amt = 42.0 - 24.0 * t

    for bn, (rx, ry, rz) in pose.items():
        set_bone_rot(arm_obj, bn, rx, ry, rz)
    set_hand_curl(arm_obj, "Left", amount_deg=hand_amt, thumb_deg=hand_amt * 0.6)
    set_hand_curl(arm_obj, "Right", amount_deg=hand_amt, thumb_deg=hand_amt * 0.6)

    if flat_w > 0.001:
        for side in ("Left", "Right"):
            pb_foot = arm_obj.pose.bones[f"mixamorig{side}Foot"]
            orig_e = pb_foot.rotation_euler.copy()
            align_foot_flat_world(arm_obj, side)
            if flat_w < 0.999:
                q_orig = orig_e.to_quaternion()
                q_flat = pb_foot.rotation_euler.to_quaternion()
                pb_foot.rotation_euler = q_orig.slerp(q_flat, flat_w).to_euler("XYZ")
                bpy.context.view_layer.update()

    if mode == "airborne":
        return {"mode": "airborne", "tau": (u - u_to) / (u_ld - u_to), "u_to": u_to, "u_ld": u_ld, "rx_to_deg": -14.0}
    return {"mode": "grounded", "dx": 0.0, "dy": 0.0}


def align_foot_flat_world(arm_obj, side, yaw_world_deg=None):
    """Analytically set mixamorig{side}Foot local Euler so the boot sole sits strictly parallel to world XY (normal = +Z)."""
    bpy.context.view_layer.update()
    pb_leg = arm_obj.pose.bones[f"mixamorig{side}Leg"]
    pb_foot = arm_obj.pose.bones[f"mixamorig{side}Foot"]
    m_leg_rest = pb_leg.bone.matrix_local.to_3x3()
    m_foot_rest = pb_foot.bone.matrix_local.to_3x3()
    r_leg_delta = pb_leg.matrix.to_3x3() @ m_leg_rest.inverted()

    if yaw_world_deg is None:
        # Preserve current heading of the thigh/leg-foot axis projected on XY
        d_cur = pb_foot.matrix.to_3x3() @ m_foot_rest.inverted()
        fwd = d_cur @ Vector((0.0, -1.0, 0.0))
        yaw_rad = math.atan2(-fwd.x, -fwd.y) if math.hypot(fwd.x, fwd.y) > 1e-4 else 0.0
    else:
        yaw_rad = math.radians(yaw_world_deg)

    # Pure yaw around world +Z keeps sole strictly flat in world XY!
    r_world_target = Euler((0.0, 0.0, yaw_rad), "XYZ").to_matrix()
    r_local = m_foot_rest.inverted() @ (r_leg_delta.inverted() @ r_world_target) @ m_foot_rest
    pb_foot.rotation_euler = r_local.to_euler("XYZ")
    bpy.context.view_layer.update()


def _ease_out_snap(t):
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 2.4


def _pose_wushu_combo(arm_obj, u):
    """
    Bruce Lee / Jeet Kune Do (截拳道) Explosive Strike & Kick Combo (180 frames @ 30fps = 6.00s, seamless loop):
      Beat 1 (0.00 -> 0.14): 截拳道警戒弹步 (Bladed 45 deg JKD on-guard bounce)
      Beat 2 (0.14 -> 0.34): 闪电刺拳 + 寸劲直拳二连击 (Lightning Lead Jab -> Rear Power Cross with waist twist + 180 deg ForeArmRoll!)
      Beat 3 (0.34 -> 0.58): 提膝闪电高位侧踹 (Explosive 85 deg Snap Side Kick!)
      Beat 4 (0.58 -> 0.80): 反手鞭拳 + 高位旋腰鞭腿 (Back-Fist Whip -> High Left Roundhouse Kick!)
      Beat 5 (0.80 -> 1.00): 招牌轻擦鼻尖 + 回落警戒弹步 (Iconic Nose-Flick -> Loop!)
    """
    jkd_guard = {
        "mixamorigHips": (6, 34, 0),
        "mixamorigSpine": (3, 6, 0),
        "mixamorigSpine1": (3, 4, 0),
        "mixamorigSpine2": (3, 4, 0),
        "mixamorigNeck": (-4, -18, 0),
        "mixamorigHead": (-4, -26, 0),
        "mixamorigLeftShoulder": (0, 0, -4),
        "mixamorigRightShoulder": (0, 0, 6),
        # Right power lead hand high protecting centerline
        "mixamorigRightArm": (62, -18, -10),
        "mixamorigRightForeArm": (86, 0, 0),
        "mixamorigRightForeArmRoll": (0, -45, 0),
        "mixamorigRightHand": (0, 0, 0),
        # Left rear fist high guarding jaw
        "mixamorigLeftArm": (46, 24, 10),
        "mixamorigLeftForeArm": (112, 0, 0),
        "mixamorigLeftForeArmRoll": (0, 45, 0),
        "mixamorigLeftHand": (0, 0, 0),
        # Bladed athletic combat stance (Right slightly forward, Left rear ready to spring)
        "mixamorigRightUpLeg": (28, 0, -10),
        "mixamorigRightLeg": (-38, 0, 0),
        "mixamorigRightFoot": (10, 0, 0),
        "mixamorigRightToeBase": (0, 0, 0),
        "mixamorigLeftUpLeg": (-10, 0, 12),
        "mixamorigLeftLeg": (-22, 0, 0),
        "mixamorigLeftFoot": (22, 0, 0),
        "mixamorigLeftToeBase": (0, 0, 0),
    }
    jab_out = {
        "mixamorigHips": (8, 22, 0),
        "mixamorigSpine": (4, 8, 0),
        "mixamorigSpine1": (4, 8, 0),
        "mixamorigSpine2": (4, 10, 0),
        "mixamorigNeck": (-5, -18, 0),
        "mixamorigHead": (-5, -28, 0),
        "mixamorigLeftShoulder": (0, 0, -4),
        "mixamorigRightShoulder": (0, 0, -8),
        "mixamorigRightArm": (92, 12, -4),
        "mixamorigRightForeArm": (4, 0, 0),
        "mixamorigRightForeArmRoll": (0, 95, 0),
        "mixamorigRightHand": (0, 0, 0),
        "mixamorigLeftArm": (50, 26, 10),
        "mixamorigLeftForeArm": (114, 0, 0),
        "mixamorigLeftForeArmRoll": (0, 50, 0),
        "mixamorigRightUpLeg": (34, 0, -10),
        "mixamorigRightLeg": (-42, 0, 0),
        "mixamorigRightFoot": (8, 0, 0),
        "mixamorigLeftUpLeg": (-14, 0, 12),
        "mixamorigLeftLeg": (-18, 0, 0),
        "mixamorigLeftFoot": (24, 0, 0),
        "mixamorigLeftToeBase": (0, 0, 0),
    }
    cross_out = {
        "mixamorigHips": (10, -24, 0),
        "mixamorigSpine": (5, -12, 0),
        "mixamorigSpine1": (6, -14, 0),
        "mixamorigSpine2": (6, -16, 0),
        "mixamorigNeck": (-6, 14, 0),
        "mixamorigHead": (-6, 20, 0),
        "mixamorigLeftShoulder": (0, 0, 8),
        "mixamorigRightShoulder": (0, 0, 6),
        # Explosive Left rear power cross + 180 deg ForeArmRoll spiral!
        "mixamorigLeftArm": (92, -10, 4),
        "mixamorigLeftForeArm": (4, 0, 0),
        "mixamorigLeftForeArmRoll": (0, 95, 0),
        "mixamorigLeftHand": (0, 0, 0),
        # Right hand snaps tight back guarding jaw
        "mixamorigRightArm": (46, -24, -10),
        "mixamorigRightForeArm": (112, 0, 0),
        "mixamorigRightForeArmRoll": (0, -55, 0),
        "mixamorigRightUpLeg": (36, 0, -10),
        "mixamorigRightLeg": (-44, 0, 0),
        "mixamorigRightFoot": (8, 0, 0),
        "mixamorigLeftUpLeg": (-22, 0, 12),
        "mixamorigLeftLeg": (-12, 0, 0),
        "mixamorigLeftFoot": (-14, 0, 0),
        "mixamorigLeftToeBase": (24, 0, 0),
    }
    side_chamber = {
        "mixamorigHips": (4, -8, 14),
        "mixamorigSpine": (2, 4, 6),
        "mixamorigSpine1": (2, 4, 6),
        "mixamorigSpine2": (2, 4, 6),
        "mixamorigNeck": (-4, -16, -8),
        "mixamorigHead": (-4, -28, -10),
        "mixamorigLeftShoulder": (0, 0, -6),
        "mixamorigRightShoulder": (0, 0, 8),
        "mixamorigLeftArm": (50, -14, 60),
        "mixamorigLeftForeArm": (80, 0, 0),
        "mixamorigLeftForeArmRoll": (0, -60, 0),
        "mixamorigRightArm": (46, -12, -32),
        "mixamorigRightForeArm": (74, 0, 0),
        "mixamorigRightForeArmRoll": (0, 60, 0),
        "mixamorigLeftUpLeg": (6, 0, 4),
        "mixamorigLeftLeg": (-10, 0, 0),
        "mixamorigLeftFoot": (0, 0, 0),
        "mixamorigRightUpLeg": (102, -14, -34),
        "mixamorigRightLeg": (-122, 0, 0),
        "mixamorigRightFoot": (18, 0, 0),
    }
    side_kick = {
        "mixamorigHips": (2, -8, 24),
        "mixamorigSpine": (0, 4, 8),
        "mixamorigSpine1": (0, 4, 8),
        "mixamorigSpine2": (0, 4, 8),
        "mixamorigNeck": (-2, -18, -14),
        "mixamorigHead": (-2, -38, -16),
        "mixamorigLeftShoulder": (0, 0, -10),
        "mixamorigRightShoulder": (0, 0, 10),
        "mixamorigLeftArm": (38, -16, 118),
        "mixamorigLeftForeArm": (66, 0, 0),
        "mixamorigLeftForeArmRoll": (0, -85, 0),
        "mixamorigRightArm": (14, 0, -82),
        "mixamorigRightForeArm": (20, 0, 0),
        "mixamorigRightForeArmRoll": (0, 80, 0),
        "mixamorigLeftUpLeg": (4, 0, 4),
        "mixamorigLeftLeg": (-6, 0, 0),
        "mixamorigLeftFoot": (0, 0, 0),
        "mixamorigRightUpLeg": (14, -6, -85),
        "mixamorigRightLeg": (-4, 0, 0),
        "mixamorigRightFoot": (22, 0, 20),
    }
    backfist_chamber = {
        "mixamorigHips": (6, 20, 0),
        "mixamorigSpine": (4, 8, 0),
        "mixamorigSpine1": (4, 8, 0),
        "mixamorigSpine2": (4, 10, 0),
        "mixamorigNeck": (-4, -18, 0),
        "mixamorigHead": (-4, -26, 0),
        "mixamorigLeftShoulder": (0, 0, -4),
        "mixamorigRightShoulder": (0, 0, 6),
        "mixamorigRightArm": (64, 38, -14),
        "mixamorigRightForeArm": (106, 0, 0),
        "mixamorigRightForeArmRoll": (0, -80, 0),
        "mixamorigLeftArm": (48, 22, 10),
        "mixamorigLeftForeArm": (110, 0, 0),
        "mixamorigLeftForeArmRoll": (0, 45, 0),
        "mixamorigRightUpLeg": (28, 0, -10),
        "mixamorigRightLeg": (-36, 0, 0),
        "mixamorigRightFoot": (8, 0, 0),
        "mixamorigLeftUpLeg": (-10, 0, 12),
        "mixamorigLeftLeg": (-20, 0, 0),
        "mixamorigLeftFoot": (20, 0, 0),
    }
    backfist_whip = {
        "mixamorigHips": (6, 8, 0),
        "mixamorigSpine": (3, -6, 0),
        "mixamorigSpine1": (3, -8, 0),
        "mixamorigSpine2": (3, -10, 0),
        "mixamorigNeck": (-4, 8, 0),
        "mixamorigHead": (-4, 12, 0),
        "mixamorigLeftShoulder": (0, 0, -4),
        "mixamorigRightShoulder": (0, 0, -10),
        "mixamorigRightArm": (78, 22, -32),
        "mixamorigRightForeArm": (10, 0, 0),
        "mixamorigRightForeArmRoll": (0, 105, 0),
        "mixamorigLeftArm": (44, 24, 12),
        "mixamorigLeftForeArm": (108, 0, 0),
        "mixamorigLeftForeArmRoll": (0, 45, 0),
        "mixamorigRightUpLeg": (30, 0, -10),
        "mixamorigRightLeg": (-38, 0, 0),
        "mixamorigRightFoot": (8, 0, 0),
        "mixamorigLeftUpLeg": (-10, 0, 12),
        "mixamorigLeftLeg": (-20, 0, 0),
        "mixamorigLeftFoot": (20, 0, 0),
    }
    round_chamber = {
        "mixamorigHips": (4, -12, -12),
        "mixamorigSpine": (2, 4, -5),
        "mixamorigSpine1": (2, 4, -5),
        "mixamorigSpine2": (2, 4, -5),
        "mixamorigNeck": (-4, 12, 8),
        "mixamorigHead": (-4, 22, 8),
        "mixamorigLeftShoulder": (0, 0, -6),
        "mixamorigRightShoulder": (0, 0, 6),
        "mixamorigRightArm": (46, -12, -48),
        "mixamorigRightForeArm": (84, 0, 0),
        "mixamorigRightForeArmRoll": (0, -45, 0),
        "mixamorigLeftArm": (38, 12, 34),
        "mixamorigLeftForeArm": (82, 0, 0),
        "mixamorigLeftForeArmRoll": (0, 45, 0),
        "mixamorigRightUpLeg": (6, 0, -4),
        "mixamorigRightLeg": (-10, 0, 0),
        "mixamorigRightFoot": (0, 0, 0),
        "mixamorigLeftUpLeg": (76, 24, 48),
        "mixamorigLeftLeg": (-116, 0, 0),
        "mixamorigLeftFoot": (-24, 0, 0),
    }
    round_kick = {
        "mixamorigHips": (2, -18, -22),
        "mixamorigSpine": (0, 8, -8),
        "mixamorigSpine1": (0, 8, -8),
        "mixamorigSpine2": (0, 8, -8),
        "mixamorigNeck": (-2, 16, 12),
        "mixamorigHead": (-2, 28, 14),
        "mixamorigLeftShoulder": (0, 0, -10),
        "mixamorigRightShoulder": (0, 0, 10),
        "mixamorigRightArm": (30, -16, -96),
        "mixamorigRightForeArm": (58, 0, 0),
        "mixamorigRightForeArmRoll": (0, -50, 0),
        "mixamorigLeftArm": (14, 14, 72),
        "mixamorigLeftForeArm": (30, 0, 0),
        "mixamorigLeftForeArmRoll": (0, 50, 0),
        "mixamorigRightUpLeg": (4, 0, -4),
        "mixamorigRightLeg": (-6, 0, 0),
        "mixamorigRightFoot": (0, 0, 0),
        "mixamorigLeftUpLeg": (46, 26, 74),
        "mixamorigLeftLeg": (-4, 0, 0),
        "mixamorigLeftFoot": (-32, 0, 0),
    }
    nose_flick = dict(jkd_guard)
    nose_flick["mixamorigHead"] = (-2, -26, -6)
    nose_flick["mixamorigRightArm"] = (62, -18, -6)
    nose_flick["mixamorigRightForeArm"] = (126, 0, 0)
    nose_flick["mixamorigRightForeArmRoll"] = (0, -85, 0)
    nose_flick["mixamorigRightHand"] = (-16, 0, 0)

    flat_left_w = 0.0
    flat_right_w = 0.0
    sh_l, sh_r = "fist", "fist"

    if u < 0.14:
        # Rhythmic JKD dual bounce on-guard
        bounce = math.sin(2.0 * math.pi * 2.0 * (u / 0.14))
        pose = dict(jkd_guard)
        pose["mixamorigRightUpLeg"] = (28 + 6 * bounce, 0, -10)
        pose["mixamorigRightLeg"] = (-38 - 10 * bounce, 0, 0)
        pose["mixamorigLeftUpLeg"] = (-10 + 5 * bounce, 0, 12)
        pose["mixamorigLeftLeg"] = (-22 - 8 * bounce, 0, 0)
        flat_left_w = flat_right_w = 1.0
    elif u < 0.17:
        pose = _blend_pose_dict(jkd_guard, jab_out, _ease_out_snap((u - 0.14) / 0.03))
        flat_left_w = flat_right_w = 1.0
    elif u < 0.20:
        pose = jab_out
        flat_left_w = flat_right_w = 1.0
    elif u < 0.22:
        pose = _blend_pose_dict(jab_out, jkd_guard, _smoothstep((u - 0.20) / 0.02))
        flat_left_w = flat_right_w = 1.0
    elif u < 0.255:
        t = _ease_out_snap((u - 0.22) / 0.035)
        pose = _blend_pose_dict(jkd_guard, cross_out, t)
        flat_right_w = 1.0
        flat_left_w = 1.0 - t
    elif u < 0.30:
        pose = cross_out
        flat_right_w = 1.0
        flat_left_w = 0.0
    elif u < 0.34:
        t = _smoothstep((u - 0.30) / 0.04)
        pose = _blend_pose_dict(cross_out, side_chamber, t)
        flat_left_w = t
        flat_right_w = 1.0 - t
    elif u < 0.40:
        t = _smoothstep((u - 0.34) / 0.06)
        pose = _blend_pose_dict(side_chamber, side_chamber, 1.0)
        flat_left_w = 1.0
    elif u < 0.44:
        pose = _blend_pose_dict(side_chamber, side_kick, _ease_out_snap((u - 0.40) / 0.04))
        sh_l = "palm"
        flat_left_w = 1.0
    elif u < 0.50:
        pose = side_kick
        sh_l = "palm"
        flat_left_w = 1.0
    elif u < 0.54:
        pose = _blend_pose_dict(side_kick, side_chamber, _smoothstep((u - 0.50) / 0.04))
        sh_l = "palm"
        flat_left_w = 1.0
    elif u < 0.58:
        t = _smoothstep((u - 0.54) / 0.04)
        pose = _blend_pose_dict(side_chamber, backfist_chamber, t)
        flat_left_w = 1.0
        flat_right_w = t
    elif u < 0.615:
        pose = _blend_pose_dict(backfist_chamber, backfist_whip, _ease_out_snap((u - 0.58) / 0.035))
        flat_left_w = flat_right_w = 1.0
    elif u < 0.65:
        pose = backfist_whip
        flat_left_w = flat_right_w = 1.0
    elif u < 0.695:
        t = _smoothstep((u - 0.65) / 0.045)
        pose = _blend_pose_dict(backfist_whip, round_chamber, t)
        flat_right_w = 1.0
        flat_left_w = 1.0 - t
    elif u < 0.725:
        pose = _blend_pose_dict(round_chamber, round_kick, _ease_out_snap((u - 0.695) / 0.03))
        flat_right_w = 1.0
    elif u < 0.765:
        pose = round_kick
        flat_right_w = 1.0
    elif u < 0.80:
        pose = _blend_pose_dict(round_kick, round_chamber, _smoothstep((u - 0.765) / 0.035))
        flat_right_w = 1.0
    elif u < 0.86:
        t = _smoothstep((u - 0.80) / 0.06)
        pose = _blend_pose_dict(round_chamber, jkd_guard, t)
        flat_right_w = 1.0
        flat_left_w = t
    elif u < 0.90:
        pose = _blend_pose_dict(jkd_guard, nose_flick, _smoothstep((u - 0.86) / 0.04))
        flat_left_w = flat_right_w = 1.0
    elif u < 0.94:
        pose = nose_flick
        flat_left_w = flat_right_w = 1.0
    else:
        pose = _blend_pose_dict(nose_flick, jkd_guard, _smoothstep((u - 0.94) / 0.06))
        flat_left_w = flat_right_w = 1.0

    for bn, (rx, ry, rz) in pose.items():
        set_bone_rot(arm_obj, bn, rx, ry, rz)
    set_hand_shape(arm_obj, "Left", sh_l)
    set_hand_shape(arm_obj, "Right", sh_r)

    for side, w in (("Left", flat_left_w), ("Right", flat_right_w)):
        if w > 0.001:
            pb_foot = arm_obj.pose.bones[f"mixamorig{side}Foot"]
            orig_e = pb_foot.rotation_euler.copy()
            align_foot_flat_world(arm_obj, side)
            if w < 0.999:
                q_orig = orig_e.to_quaternion()
                q_flat = pb_foot.rotation_euler.to_quaternion()
                pb_foot.rotation_euler = q_orig.slerp(q_flat, w).to_euler("XYZ")
                bpy.context.view_layer.update()
    return 0.0


def bake_animations(arm_obj, piston_specs):
    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()
    # Keep NLA disabled while baking each action independently so prior tracks never blend into the next bake!
    arm_obj.animation_data.use_nla = False

    scene = bpy.context.scene
    scene.render.fps = 30
    ground_meshes = GROUND_BOOT_MESHES
    kneel_ground_meshes = GROUND_BOOT_MESHES + ("Knee_Drum_R", "Knee_CapOut_R", "Knee_CapIn_R")
    all_meshes = tuple(o.name for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith(("HeadSpider_", "HeadMiles_", "HeadGwen_", "HeadIron_")))

    # Pre-compute exact grounded hips height at Backflip takeoff (u=0.36) and landing (u=0.62) for 0.0mm snap!
    def _eval_grounded_hips_z(pose_fn, u_val):
        reset_pose(arm_obj)
        pose_fn(arm_obj, u_val)
        solve_helper_bones(arm_obj, piston_specs)
        min_z = compute_lowest_z(ground_meshes)
        hips = arm_obj.pose.bones["mixamorigHips"]
        hips.location = hips.bone.matrix_local.to_3x3().inverted() @ Vector((0.0, 0.0, -min_z))
        bpy.context.view_layer.update()
        return (arm_obj.matrix_world @ hips.head).z

    bf_z_to = _eval_grounded_hips_z(_pose_backflip, 0.36)
    bf_z_ld = _eval_grounded_hips_z(_pose_backflip, 0.61)
    bf_h_jump = 0.60
    bf_r_com = Vector((0.0, -0.02, 0.02))
    print(f"  [Backflip Setup] z_takeoff={bf_z_to:.4f}m z_land={bf_z_ld:.4f}m H_jump={bf_h_jump:.2f}m")

    hl_z_to = _eval_grounded_hips_z(_pose_hero_leap, 0.36)
    hl_z_ld = _eval_grounded_hips_z(_pose_hero_leap, 0.65)
    duo_z_to = _eval_grounded_hips_z(_pose_duo_act1_leap, 0.42)
    duo_z_ld = _eval_grounded_hips_z(_pose_duo_act1_leap, 0.58)
    print(f"  [HeroLeap Setup] z_to={hl_z_to:.4f}m z_ld={hl_z_ld:.4f}m | DuoAct1 z_to={duo_z_to:.4f}m z_ld={duo_z_ld:.4f}m")

    clip_specs = [
        ("Idle", 120, _pose_idle, ground_meshes),
        ("Walk", 36, _pose_walk, ground_meshes),
        ("Run", 22, _pose_run, ground_meshes),
        ("Wave", 90, _pose_wave, ground_meshes),
        ("HeroKneel", 60, _pose_hero_kneel, kneel_ground_meshes),
        ("HeroLeap", 72, _pose_hero_leap, ground_meshes),
        ("StarlightBurst", 150, _pose_starlight_burst, ground_meshes),
        ("FistBump", 90, _pose_fist_bump, ground_meshes),
        ("StarGift", 120, _pose_star_gift, ground_meshes),
        ("DuoShow", 720, _pose_duo_show, ground_meshes),
        ("Backflip", 84, _pose_backflip, ground_meshes),
        ("WushuCombo", 180, _pose_wushu_combo, ground_meshes),
    ]

    for clip_name, n_frames, pose_fn, ref_meshes in clip_specs:
        action = bpy.data.actions.new(name=clip_name)
        action.use_fake_user = True
        arm_obj.animation_data.action = action
        reset_pose(arm_obj)

        bf_min_z_all = 1e9
        bf_max_hips_z = -1e9
        bf_min_cushion_z = 1e9
        hl_min_z_all = 1e9
        hl_max_hips_z = -1e9
        hl_min_cushion_z = 1e9
        ws_min_z_all = 1e9

        for fi in range(n_frames + 1):
            frame = 1 + fi
            u = float(fi) / float(n_frames)
            scene.frame_set(frame)
            reset_pose(arm_obj)
            res = pose_fn(arm_obj, u)
            hips = arm_obj.pose.bones["mixamorigHips"]
            hips_inv_rot = hips.bone.matrix_local.to_3x3().inverted()

            if isinstance(res, dict) and res.get("mode") == "airborne":
                bpy.context.view_layer.update()
                tau = res["tau"]
                z_com = bf_z_to + (bf_z_ld - bf_z_to) * tau + bf_h_jump * 4.0 * tau * (1.0 - tau)
                theta_flip = hips.rotation_euler.x - math.radians(res["rx_to_deg"])
                r_mat = Euler((theta_flip, 0.0, 0.0), "XYZ").to_matrix()
                hips_off = -(r_mat @ bf_r_com - bf_r_com)
                hips_rest_z = (arm_obj.matrix_world @ hips.bone.head_local).z
                dz_world = (z_com - hips_rest_z) + hips_off.z
                dy_world = hips_off.y
                hips.location = hips_inv_rot @ Vector((hips_off.x, dy_world, dz_world))
                solve_helper_bones(arm_obj, piston_specs)
                min_any = compute_lowest_z(all_meshes)
                bf_min_z_all = min(bf_min_z_all, min_any)
                bf_max_hips_z = max(bf_max_hips_z, (arm_obj.matrix_world @ hips.head).z)
            elif isinstance(res, dict) and res.get("mode") == "airborne_jump":
                bpy.context.view_layer.update()
                tau = res["tau"]
                h_j = float(res["h_jump"])
                z0, z1 = (duo_z_to, duo_z_ld) if clip_name == "DuoShow" else (hl_z_to, hl_z_ld)
                z_com = z0 + (z1 - z0) * tau + h_j * 4.0 * tau * (1.0 - tau)
                hips_rest_z = (arm_obj.matrix_world @ hips.bone.head_local).z
                hips.location = hips_inv_rot @ Vector((0.0, 0.0, z_com - hips_rest_z))
                solve_helper_bones(arm_obj, piston_specs)
                if clip_name == "HeroLeap":
                    hl_min_z_all = min(hl_min_z_all, compute_lowest_z(all_meshes))
                    hl_max_hips_z = max(hl_max_hips_z, (arm_obj.matrix_world @ hips.head).z)
            else:
                if isinstance(res, dict):
                    lift, dx, dy = 0.0, float(res.get("dx", 0.0)), float(res.get("dy", 0.0))
                elif isinstance(res, tuple):
                    lift, dx, dy = res[0], res[1], 0.0
                else:
                    lift, dx, dy = res, 0.0, 0.0

                bpy.context.view_layer.update()
                active_ground = ref_meshes if ref_meshes is not None else ground_meshes
                min_z = compute_lowest_z(active_ground)
                dz = -min_z + lift
                hips.location = hips_inv_rot @ Vector((dx, dy, dz))
                solve_helper_bones(arm_obj, piston_specs)

                if clip_name == "Backflip":
                    cur_hz = (arm_obj.matrix_world @ hips.head).z
                    bf_min_z_all = min(bf_min_z_all, compute_lowest_z(ground_meshes))
                    bf_max_hips_z = max(bf_max_hips_z, cur_hz)
                    if 0.61 < u <= 0.75:
                        bf_min_cushion_z = min(bf_min_cushion_z, cur_hz)
                elif clip_name == "HeroLeap":
                    cur_hz = (arm_obj.matrix_world @ hips.head).z
                    hl_min_z_all = min(hl_min_z_all, compute_lowest_z(ground_meshes))
                    hl_max_hips_z = max(hl_max_hips_z, cur_hz)
                    if 0.65 < u <= 0.80:
                        hl_min_cushion_z = min(hl_min_cushion_z, cur_hz)
                elif clip_name == "WushuCombo":
                    ws_min_z_all = min(ws_min_z_all, compute_lowest_z(ground_meshes))

            hips.keyframe_insert(data_path="location", frame=frame)
            for pb in arm_obj.pose.bones:
                if pb.rotation_mode == "QUATERNION":
                    pb.keyframe_insert(data_path="rotation_quaternion", frame=frame)
                    pb.keyframe_insert(data_path="scale", frame=frame)
                else:
                    pb.keyframe_insert(data_path="rotation_euler", frame=frame)

        if clip_name == "Backflip":
            bf_dip = bf_z_ld - bf_min_cushion_z
            print(f"  [Backflip Check] min_vertex_z={bf_min_z_all:.4f}m peak_hips_z={bf_max_hips_z:.4f}m landing_dip={bf_dip:.3f}m")
            assert bf_min_z_all >= -0.008, f"Backflip ground clip detected: min_z={bf_min_z_all:.4f}m"
            assert bf_max_hips_z > bf_z_to + 0.50, f"Backflip peak too low: {bf_max_hips_z:.4f}m"
            assert bf_dip > 0.24, f"Backflip landing dip too shallow: {bf_dip:.3f}m"
        elif clip_name == "HeroLeap":
            t_air = (0.65 - 0.36) * (72.0 / 30.0)
            g_eff = 8.0 * 0.60 / (t_air ** 2)
            dip = hl_z_ld - hl_min_cushion_z
            print(f"  [HeroLeap Check] g_eff={g_eff:.2f} m/s^2 min_vertex_z={hl_min_z_all:.4f}m peak_hips_z={hl_max_hips_z:.4f}m landing_dip={dip:.3f}m")
            assert hl_min_z_all >= -0.005, f"HeroLeap ground clip detected: min_z={hl_min_z_all:.4f}m"
            assert dip > 0.25, f"HeroLeap landing compression dip too shallow: {dip:.3f}m"
        elif clip_name == "WushuCombo":
            print(f"  [WushuCombo Check] JKD combo min_vertex_z={ws_min_z_all:.4f}m")
            assert ws_min_z_all >= -0.005, f"WushuCombo ground clip: min_z={ws_min_z_all:.4f}m"

        track = arm_obj.animation_data.nla_tracks.new()
        track.name = clip_name
        strip = track.strips.new(name=clip_name, start=1, action=action)
        strip.mute = False
        track.mute = False
        arm_obj.animation_data.action = None
        print(f"  [Anim] Baked '{clip_name}' ({n_frames} frames @ 30fps, NLA track active).")

    reset_pose(arm_obj)
    scene.frame_set(1)


def _read_glb_accessor(glb_bytes, gltf, bin_offset, acc_idx):
    acc = gltf["accessors"][acc_idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    offset = bin_offset + bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    count = acc["count"]
    comp_map = {5126: ("f", 4), 5123: ("H", 2), 5121: ("B", 1)}
    type_n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
    fmt_c, c_sz = comp_map[acc["componentType"]]
    n_c = type_n[acc["type"]]
    stride = bv.get("byteStride", n_c * c_sz)
    out = []
    for i in range(count):
        base = offset + i * stride
        vals = struct.unpack_from("<" + fmt_c * n_c, glb_bytes, base)
        out.append(vals[0] if n_c == 1 else vals)
    return out


def inspect_glb_animations(glb_path):
    with open(glb_path, "rb") as f:
        glb_bytes = f.read()
    magic, version, length = struct.unpack_from("<III", glb_bytes, 0)
    assert magic == 0x46546C67, "Invalid GLB magic"
    chunk_len, chunk_type = struct.unpack_from("<II", glb_bytes, 12)
    assert chunk_type == 0x4E4F534A, "First GLB chunk not JSON"
    gltf = json.loads(glb_bytes[20:20 + chunk_len].decode("utf-8"))
    bin_header = 20 + chunk_len
    bin_len, bin_type = struct.unpack_from("<II", glb_bytes, bin_header)
    assert bin_type == 0x004E4942, "Second GLB chunk not BIN"
    bin_offset = bin_header + 8

    accessors = gltf.get("accessors", [])
    nodes = gltf.get("nodes", [])
    anims = gltf.get("animations", [])
    summary = []
    for a in anims:
        dur = 0.0
        for s in a.get("samplers", []):
            acc = accessors[s["input"]]
            if "max" in acc and acc["max"]:
                dur = max(dur, float(acc["max"][0]))
        summary.append((a.get("name"), len(a.get("channels", [])), round(dur, 2)))
    print(f"  [GLB Check] Embedded animations ({len(anims)}): {summary}")

    # Verify all 12 expected clips & check Backflip quaternion continuity + piston scale tracks!
    anim_names = {a.get("name") for a in anims}
    required = {"Idle", "Walk", "Run", "Wave", "HeroKneel", "HeroLeap", "StarlightBurst", "FistBump", "StarGift", "DuoShow", "Backflip", "WushuCombo"}
    missing = required - anim_names
    assert not missing, f"Missing animations in GLB: {missing}"

    bf_anim = next(a for a in anims if a.get("name") == "Backflip")
    hips_rot_ch = None
    piston_scale_tracks = 0
    for ch in bf_anim.get("channels", []):
        target = ch.get("target", {})
        node_idx = target.get("node")
        if node_idx is None:
            continue
        n_name = nodes[node_idx].get("name", "")
        if n_name == "mixamorigHips" and target.get("path") == "rotation":
            hips_rot_ch = ch
        if ("Piston" in n_name) and target.get("path") == "scale":
            piston_scale_tracks += 1

    print(f"  [GLB Check] Backflip piston scale tracks exported: {piston_scale_tracks} (expect 24)")
    assert hips_rot_ch is not None, "Backflip missing mixamorigHips rotation channel!"
    samp = bf_anim["samplers"][hips_rot_ch["sampler"]]
    quats = _read_glb_accessor(glb_bytes, gltf, bin_offset, samp["output"])
    max_step_deg = 0.0
    total_abs_deg = 0.0
    min_dot = 1.0
    for i in range(1, len(quats)):
        q0, q1 = quats[i - 1], quats[i]
        dot = q0[0]*q1[0] + q0[1]*q1[1] + q0[2]*q1[2] + q0[3]*q1[3]
        min_dot = min(min_dot, abs(dot))
        step_deg = math.degrees(2.0 * math.acos(max(-1.0, min(1.0, abs(dot)))))
        max_step_deg = max(max_step_deg, step_deg)
        total_abs_deg += step_deg
    print(f"  [GLB Check] Backflip Hips quat samples={len(quats)}, max_step={max_step_deg:.2f} deg, total_sweep={total_abs_deg:.1f} deg, min|dot|={min_dot:.4f}")
    assert max_step_deg < 45.0, f"Backflip Hips rotation jump too large: {max_step_deg:.2f} deg"
    assert total_abs_deg > 340.0, f"Backflip Hips total sweep too small: {total_abs_deg:.1f} deg"
    return summary


def render_motion_poses_sheet(arm_obj):
    os.makedirs(VERIFY_DIR, exist_ok=True)
    scene = bpy.context.scene
    # Reuse the studio camera & lights already configured by render_and_build_overlay()
    world = scene.world
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = (0.54, 0.59, 0.65, 1.0)
        bg.inputs[1].default_value = 1.05
    center = Vector((0.0, 0.0, 0.86))
    for obj in scene.objects:
        if obj.type == "LIGHT":
            if obj.name == "Key":
                obj.data.energy = 210
                obj.data.color = (1.0, 0.99, 0.98)
            elif obj.name == "Fill":
                obj.data.energy = 165
                obj.data.color = (0.94, 0.97, 1.0)
                obj.location = (-3.8, -2.2, 2.0)
                obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()
            elif obj.name == "Rim":
                obj.data.energy = 195
                obj.data.color = (1.0, 1.0, 1.0)
                obj.location = (0.2, 3.8, 2.8)
                obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()

    # Add subtle ground reference plane so foot contact at Z=0 is visually unmistakable!
    bpy.ops.mesh.primitive_plane_add(size=4.5, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    fmat = bpy.data.materials.new("TempVerifyFloor")
    fmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.36, 0.40, 0.46, 1.0)
    fmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.85
    floor.data.materials.append(fmat)

    cam = scene.camera
    cam.data.type = "PERSP"
    cam.data.lens = 52
    scene.render.resolution_x = 520
    scene.render.resolution_y = 520

    poses = [
        ("Walk_3q", _pose_walk, 0.25, GROUND_BOOT_MESHES, (2.15, -2.65, 1.05), Vector((0.0, 0.0, 0.88))),
        ("Walk_Side", _pose_walk, 0.25, GROUND_BOOT_MESHES, (-3.05, 0.0, 0.92), Vector((0.0, 0.0, 0.88))),
        ("Wave_3q", _pose_wave, 0.42, GROUND_BOOT_MESHES, (1.85, -2.75, 1.15), Vector((0.0, 0.0, 0.95))),
        ("Run_3q", _pose_run, 0.25, GROUND_BOOT_MESHES, (2.25, -2.65, 1.05), Vector((0.0, 0.0, 0.86))),
        ("Run_Side", _pose_run, 0.25, GROUND_BOOT_MESHES, (-3.05, 0.0, 0.92), Vector((0.0, 0.0, 0.86))),
        ("HeroKneel_3q", _pose_hero_kneel, 0.25, GROUND_BOOT_MESHES + ("Knee_Drum_R", "Knee_CapOut_R", "Knee_CapIn_R"), (1.85, -2.25, 0.72), Vector((0.0, -0.05, 0.56))),
    ]

    tile = 520
    sheet = np.full((tile * 2, tile * 3, 4), 1.0, dtype=np.float32)

    for idx, (pname, fn, u, ref_meshes, loc, aim) in enumerate(poses):
        reset_pose(arm_obj)
        lift = fn(arm_obj, u)
        bpy.context.view_layer.update()
        min_z = compute_lowest_z(ref_meshes)
        hips = arm_obj.pose.bones["mixamorigHips"]
        hips.location = hips.bone.matrix_local.to_3x3().inverted() @ Vector((0.0, 0.0, -min_z + lift))
        bpy.context.view_layer.update()

        cam.location = loc
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        tmp_p = os.path.join(VERIFY_DIR, f"_pose_{pname}.png")
        scene.render.filepath = tmp_p
        bpy.ops.render.render(write_still=True)

        im = bpy.data.images.load(tmp_p)
        buf = np.empty(tile * tile * 4, dtype=np.float32)
        im.pixels.foreach_get(buf)
        arr = buf.reshape((tile, tile, 4))
        row = 1 if idx < 3 else 0  # Blender bottom-up: row 1 = top, row 0 = bottom
        col = idx % 3
        sheet[row * tile:(row + 1) * tile, col * tile:(col + 1) * tile, :] = arr
        bpy.data.images.remove(im)

    out_p = os.path.join(VERIFY_DIR, "motion_poses_sheet.png")
    s_img = bpy.data.images.new("MotionSheet", width=tile * 3, height=tile * 2, alpha=False)
    s_img.colorspace_settings.name = "sRGB"
    s_img.pixels.foreach_set(np.clip(sheet, 0.0, 1.0).ravel())
    s_img.filepath_raw = out_p
    s_img.file_format = "PNG"
    s_img.save()
    print(f"  [MotionSheet] Saved {out_p}")

    # Clean up temporary floor & reset pose
    bpy.data.objects.remove(floor, do_unlink=True)
    reset_pose(arm_obj)


def render_starlight_poses_sheet(arm_obj, piston_specs):
    os.makedirs(VERIFY_DIR, exist_ok=True)
    scene = bpy.context.scene
    cam = scene.camera
    cam.data.type = "PERSP"
    cam.data.lens = 50
    tile = 500
    scene.render.resolution_x = tile
    scene.render.resolution_y = tile

    # Subtle ground plane
    bpy.ops.mesh.primitive_plane_add(size=4.5, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    fmat = bpy.data.materials.new("TempStarlightFloor")
    fmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.36, 0.40, 0.46, 1.0)
    fmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.85
    floor.data.materials.append(fmat)

    def _apply_hl_frame(u_val, z_to_ref):
        reset_pose(arm_obj)
        res = _pose_hero_leap(arm_obj, u_val)
        hips = arm_obj.pose.bones["mixamorigHips"]
        hips_inv = hips.bone.matrix_local.to_3x3().inverted()
        if isinstance(res, dict) and res.get("mode") == "airborne_jump":
            bpy.context.view_layer.update()
            tau = res["tau"]
            z_com = z_to_ref + float(res["h_jump"]) * 4.0 * tau * (1.0 - tau)
            hips_rest_z = (arm_obj.matrix_world @ hips.bone.head_local).z
            hips.location = hips_inv @ Vector((0.0, 0.0, z_com - hips_rest_z))
        else:
            bpy.context.view_layer.update()
            min_z = compute_lowest_z(GROUND_BOOT_MESHES)
            hips.location = hips_inv @ Vector((0.0, 0.0, -min_z))
        solve_helper_bones(arm_obj, piston_specs)

    _apply_hl_frame(0.36, 0.96)
    z_to_ref = (arm_obj.matrix_world @ arm_obj.pose.bones["mixamorigHips"].head).z

    hl_views = [
        ("Squat", 0.28, (-2.35, -1.55, 0.72), Vector((0.0, -0.02, 0.60)), 50),
        ("Launch", 0.36, (-2.85, -0.25, 0.94), Vector((0.0, -0.02, 0.92)), 50),
        ("Apex", 0.50, (2.15, -2.55, 1.48), Vector((0.0, -0.02, 1.38)), 48),
        ("Touchdown", 0.65, (-2.35, -1.55, 0.92), Vector((0.0, -0.02, 0.86)), 50),
        ("DeepCushion", 0.74, (-2.35, -1.55, 0.72), Vector((0.0, -0.02, 0.60)), 50),
        ("CU_LaunchAnkle", 0.36, (-0.68, -0.22, 0.16), Vector((0.0, -0.02, 0.14)), 68),
    ]
    sheet = np.full((tile * 2, tile * 3, 4), 1.0, dtype=np.float32)
    for idx, (tag, u_val, loc, aim, lens) in enumerate(hl_views):
        _apply_hl_frame(u_val, z_to_ref)
        if tag == "CU_LaunchAnkle":
            fp = arm_obj.matrix_world @ arm_obj.pose.bones["mixamorigRightFoot"].head
            aim = fp.copy()
            loc = fp + Vector((-0.62, -0.18, 0.04))
        cam.data.lens = lens
        cam.location = loc
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        tmp_p = os.path.join(VERIFY_DIR, f"_hl_{tag}.png")
        scene.render.filepath = tmp_p
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(tmp_p)
        buf = np.empty(tile * tile * 4, dtype=np.float32)
        im.pixels.foreach_get(buf)
        row = 1 if idx < 3 else 0
        col = idx % 3
        sheet[row * tile:(row + 1) * tile, col * tile:(col + 1) * tile, :] = buf.reshape((tile, tile, 4))
        bpy.data.images.remove(im)

    hl_out = os.path.join(VERIFY_DIR, "hero_leap_sheet.png")
    hl_img = bpy.data.images.new("HeroLeapSheet", width=tile * 3, height=tile * 2, alpha=False)
    hl_img.colorspace_settings.name = "sRGB"
    hl_img.pixels.foreach_set(np.clip(sheet, 0.0, 1.0).ravel())
    hl_img.filepath_raw = hl_out
    hl_img.file_format = "PNG"
    hl_img.save()
    print(f"  [HeroLeapSheet] Saved {hl_out}")

    # Quick StarGift palm-up regression check
    reset_pose(arm_obj)
    _pose_star_gift(arm_obj, 0.50)
    bpy.context.view_layer.update()
    min_z = compute_lowest_z(GROUND_BOOT_MESHES)
    hips = arm_obj.pose.bones["mixamorigHips"]
    hips.location = hips.bone.matrix_local.to_3x3().inverted() @ Vector((0.0, 0.0, -min_z))
    solve_helper_bones(arm_obj, piston_specs)
    core = bpy.data.objects["Hand_PalmCore_R"]
    back = bpy.data.objects["Hand_PalmBack_R"]
    cc = sum((core.matrix_world @ v.co for v in core.data.vertices), Vector()) / len(core.data.vertices)
    bc = sum((back.matrix_world @ v.co for v in back.data.vertices), Vector()) / len(back.data.vertices)
    palm_n = (cc - bc).normalized()
    print(f"  [StarGift Check] Left palm normal = {palm_n} (want Z > 0.70 for palm-UP!)")

    bpy.data.objects.remove(floor, do_unlink=True)
    reset_pose(arm_obj)


def render_5_heads_sheet(arm_obj):
    os.makedirs(VERIFY_DIR, exist_ok=True)
    scene = bpy.context.scene
    cam = scene.camera
    cam.data.type = "PERSP"
    cam.data.lens = 68
    tile = 420
    scene.render.resolution_x = tile
    scene.render.resolution_y = tile
    reset_pose(arm_obj)

    head_sets = [
        ("default", ("Head_",)),
        ("spider", ("HeadSpider_",)),
        ("miles", ("HeadMiles_",)),
        ("gwen", ("HeadGwen_",)),
        ("iron", ("HeadIron_",)),
    ]
    all_prefixes = ("Head_", "HeadSpider_", "HeadMiles_", "HeadGwen_", "HeadIron_")
    sheet = np.full((tile * 2, tile * 5, 4), 1.0, dtype=np.float32)

    for col, (label, active_pfs) in enumerate(head_sets):
        for obj in bpy.data.objects:
            if obj.type == "MESH" and obj.name.startswith(all_prefixes):
                obj.hide_render = not obj.name.startswith(active_pfs)
        for row, (loc, aim) in enumerate((
            ((0.36, -0.62, 1.66), Vector((0.0, -0.01, 1.625))),   # row 0 (bottom): Front-3/4 close-up
            ((0.00, -0.72, 1.635), Vector((0.0, -0.01, 1.625))),  # row 1 (top): Front close-up
        )):
            cam.location = loc
            cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
            tmp_p = os.path.join(VERIFY_DIR, f"_head5_{label}_{row}.png")
            scene.render.filepath = tmp_p
            bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(tmp_p)
            buf = np.empty(tile * tile * 4, dtype=np.float32)
            im.pixels.foreach_get(buf)
            sheet[row * tile:(row + 1) * tile, col * tile:(col + 1) * tile, :] = buf.reshape((tile, tile, 4))
            bpy.data.images.remove(im)

    out_p = os.path.join(VERIFY_DIR, "heads_5styles_sheet.png")
    s_img = bpy.data.images.new("Heads5Sheet", width=tile * 5, height=tile * 2, alpha=False)
    s_img.colorspace_settings.name = "sRGB"
    s_img.pixels.foreach_set(np.clip(sheet, 0.0, 1.0).ravel())
    s_img.filepath_raw = out_p
    s_img.file_format = "PNG"
    s_img.save()
    print(f"  [Heads5Sheet] Saved {out_p}")

    # Restore default-only visibility for remaining baseline renders
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.name.startswith(all_prefixes):
            obj.hide_render = not obj.name.startswith("Head_")


def render_backflip_and_wushu_sheet(arm_obj, piston_specs):
    """Render 2x4 verification sheets for Backflip (incl. piston/tuck close-ups) and WushuCombo (incl. ankle roll & ForeArmRoll close-ups)."""
    os.makedirs(VERIFY_DIR, exist_ok=True)
    scene = bpy.context.scene
    cam = scene.camera
    cam.data.type = "PERSP"
    cam.data.lens = 50
    tile = 440
    scene.render.resolution_x = tile
    scene.render.resolution_y = tile

    bpy.ops.mesh.primitive_plane_add(size=5.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    fmat = bpy.data.materials.new("TempAcroFloor")
    fmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.36, 0.40, 0.46, 1.0)
    fmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.85
    floor.data.materials.append(fmat)

    def _apply_bf_frame(u_val):
        reset_pose(arm_obj)
        res = _pose_backflip(arm_obj, u_val)
        hips = arm_obj.pose.bones["mixamorigHips"]
        hips_inv = hips.bone.matrix_local.to_3x3().inverted()
        if isinstance(res, dict) and res.get("mode") == "airborne":
            bpy.context.view_layer.update()
            tau = res["tau"]
            z_com = 0.96 + 0.60 * 4.0 * tau * (1.0 - tau)
            theta_flip = hips.rotation_euler.x - math.radians(res["rx_to_deg"])
            r_mat = Euler((theta_flip, 0.0, 0.0), "XYZ").to_matrix()
            r_com = Vector((0.0, -0.02, 0.02))
            hips_off = -(r_mat @ r_com - r_com)
            hips_rest_z = (arm_obj.matrix_world @ hips.bone.head_local).z
            hips.location = hips_inv @ Vector((hips_off.x, hips_off.y, (z_com - hips_rest_z) + hips_off.z))
        else:
            bpy.context.view_layer.update()
            min_z = compute_lowest_z(GROUND_BOOT_MESHES)
            hips.location = hips_inv @ Vector((0.0, 0.0, -min_z))
        solve_helper_bones(arm_obj, piston_specs)

    bf_views = [
        ("Squat", 0.27, (-2.85, -0.25, 0.72), Vector((0.0, 0.0, 0.68)), 50),
        ("Launch_Arch", 0.36, (-2.85, -0.20, 0.92), Vector((0.0, 0.0, 0.92)), 50),
        ("Tuck_90", 0.44, (-3.10, -0.15, 1.38), Vector((0.0, 0.0, 1.32)), 48),
        ("Inverted_180", 0.49, (-3.10, -0.15, 1.56), Vector((0.0, 0.0, 1.50)), 48),
        ("Open_270", 0.55, (-3.10, -0.15, 1.44), Vector((0.0, 0.0, 1.38)), 48),
        ("Land_Cushion", 0.69, (-2.85, -0.25, 0.72), Vector((0.0, 0.0, 0.64)), 50),
        ("CU_LaunchAnkle", 0.36, (-0.78, -0.22, 0.16), Vector((0.0, -0.02, 0.14)), 68),
        ("CU_TuckWaistKnee", 0.49, (-1.05, -0.20, 1.56), Vector((0.0, 0.02, 1.52)), 62),
    ]
    bf_sheet = np.full((tile * 2, tile * 4, 4), 1.0, dtype=np.float32)
    for idx, (tag, u_val, loc, aim, lens) in enumerate(bf_views):
        _apply_bf_frame(u_val)
        # Re-aim close-ups dynamically to actual pose bone position
        if tag == "CU_LaunchAnkle":
            fp = arm_obj.matrix_world @ arm_obj.pose.bones["mixamorigRightFoot"].head
            aim = fp.copy()
            loc = fp + Vector((-0.62, -0.18, 0.04))
        elif tag == "CU_TuckWaistKnee":
            hp = arm_obj.matrix_world @ arm_obj.pose.bones["mixamorigHips"].head
            aim = hp + Vector((0.0, -0.02, 0.0))
            loc = aim + Vector((-0.98, -0.22, 0.04))
        cam.data.lens = lens
        cam.location = loc
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        tmp_p = os.path.join(VERIFY_DIR, f"_bf_{tag}.png")
        scene.render.filepath = tmp_p
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(tmp_p)
        buf = np.empty(tile * tile * 4, dtype=np.float32)
        im.pixels.foreach_get(buf)
        row = 1 if idx < 4 else 0
        col = idx % 4
        bf_sheet[row * tile:(row + 1) * tile, col * tile:(col + 1) * tile, :] = buf.reshape((tile, tile, 4))
        bpy.data.images.remove(im)

    bf_out = os.path.join(VERIFY_DIR, "backflip_sheet.png")
    bf_img = bpy.data.images.new("BackflipSheet", width=tile * 4, height=tile * 2, alpha=False)
    bf_img.colorspace_settings.name = "sRGB"
    bf_img.pixels.foreach_set(np.clip(bf_sheet, 0.0, 1.0).ravel())
    bf_img.filepath_raw = bf_out
    bf_img.file_format = "PNG"
    bf_img.save()
    print(f"  [BackflipSheet] Saved {bf_out}")

    ws_views = [
        ("JKD_Guard", 0.06, (1.45, -2.55, 1.05), Vector((0.0, 0.0, 0.88)), 50),
        ("Lead_Jab", 0.18, (1.85, -2.35, 1.05), Vector((0.0, -0.05, 0.92)), 50),
        ("Power_Cross", 0.28, (-1.75, -2.35, 1.05), Vector((0.0, -0.05, 0.92)), 50),
        ("SideKick_3q", 0.47, (1.85, -2.65, 1.05), Vector((-0.18, 0.0, 0.92)), 48),
        ("SideKick_Front", 0.47, (0.0, -2.95, 0.98), Vector((-0.18, 0.0, 0.90)), 48),
        ("BackFist_Whip", 0.63, (1.65, -2.55, 1.08), Vector((0.0, 0.0, 0.92)), 50),
        ("High_Roundhouse", 0.73, (0.45, -2.95, 1.05), Vector((0.12, 0.0, 0.92)), 48),
        ("NoseFlick_Guard", 0.90, (0.95, -2.25, 1.24), Vector((0.0, 0.0, 1.12)), 54),
    ]
    ws_sheet = np.full((tile * 2, tile * 4, 4), 1.0, dtype=np.float32)
    for idx, (tag, u_val, loc, aim, lens) in enumerate(ws_views):
        reset_pose(arm_obj)
        _pose_wushu_combo(arm_obj, u_val)
        bpy.context.view_layer.update()
        min_z = compute_lowest_z(GROUND_BOOT_MESHES)
        hips = arm_obj.pose.bones["mixamorigHips"]
        hips.location = hips.bone.matrix_local.to_3x3().inverted() @ Vector((0.0, 0.0, -min_z))
        solve_helper_bones(arm_obj, piston_specs)

        if tag == "CU_HorseAnkle":
            fp = arm_obj.matrix_world @ arm_obj.pose.bones["mixamorigLeftFoot"].head
            aim = fp + Vector((0.0, -0.02, -0.03))
            loc = aim + Vector((0.28, -0.78, 0.08))
        elif tag == "CU_PunchArm":
            fp = arm_obj.matrix_world @ arm_obj.pose.bones["mixamorigRightForeArm"].head
            hp = arm_obj.matrix_world @ arm_obj.pose.bones["mixamorigRightHand"].head
            aim = fp.lerp(hp, 0.5)
            loc = aim + Vector((-0.68, -0.58, 0.14))

        cam.data.lens = lens
        cam.location = loc
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        tmp_p = os.path.join(VERIFY_DIR, f"_ws_{tag}.png")
        scene.render.filepath = tmp_p
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(tmp_p)
        buf = np.empty(tile * tile * 4, dtype=np.float32)
        im.pixels.foreach_get(buf)
        row = 1 if idx < 4 else 0
        col = idx % 4
        ws_sheet[row * tile:(row + 1) * tile, col * tile:(col + 1) * tile, :] = buf.reshape((tile, tile, 4))
        bpy.data.images.remove(im)

    ws_out = os.path.join(VERIFY_DIR, "wushu_sheet.png")
    ws_img = bpy.data.images.new("WushuSheet", width=tile * 4, height=tile * 2, alpha=False)
    ws_img.colorspace_settings.name = "sRGB"
    ws_img.pixels.foreach_set(np.clip(ws_sheet, 0.0, 1.0).ravel())
    ws_img.filepath_raw = ws_out
    ws_img.file_format = "PNG"
    ws_img.save()
    print(f"  [WushuSheet] Saved {ws_out}")

    bpy.data.objects.remove(floor, do_unlink=True)
    reset_pose(arm_obj)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-draco", action="store_true")
    parser.add_argument("--skip-renders", action="store_true")
    args = parser.parse_args(argv)

    print("\n========== Building Motion-Ready CAD Humanoid Robot (Plan B+) ==========")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = make_materials()

    neck_pistons = build_head_and_neck(mats)
    build_head_spider(mats)
    build_head_miles(mats)
    build_head_gwen(mats)
    build_head_iron(mats)
    build_torso(mats)
    waist_pistons = build_waist_and_pelvis(mats)
    finger_bones = build_arms_and_hands(mats)
    ankle_pistons = build_legs_and_boots(mats)
    piston_specs = neck_pistons + waist_pistons + ankle_pistons

    n_objs = len([o for o in bpy.data.objects if o.type == "MESH"])
    print(f"  [Assembly] Built {n_objs} independent baseline-aligned CAD objects (0 AI triangles, 0 textures, {len(piston_specs)} telescopic pistons).")

    # Apply Bevel/Subsurf modifiers BEFORE bone parenting so export_apply=False exports crisp final meshes!
    apply_all_mesh_modifiers()

    arm_obj = build_humanoid_armature(finger_bones, piston_specs)
    attach_meshes_to_armature(arm_obj)
    verify_bone_axes(arm_obj)
    bake_animations(arm_obj, piston_specs)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    # Keep ALL 5 head sets visible for GLB export!
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            obj.hide_viewport = False
            obj.hide_render = False

    arm_obj.animation_data.use_nla = True
    bpy.ops.export_scene.gltf(
        filepath=OUT_PATH,
        export_format="GLB",
        export_yup=True,
        export_apply=False,
        export_texcoords=False,
        export_normals=True,
        export_materials="EXPORT",
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
        export_nla_strips=True,
        export_bake_animation=True,
        export_optimize_animation_size=True,
        export_draco_mesh_compression_enable=not args.no_draco,
        export_draco_mesh_compression_level=6,
    )
    size_kb = os.path.getsize(OUT_PATH) / 1024.0
    print(f"  [Export] Saved {OUT_PATH} ({size_kb:.1f} KB, draco={not args.no_draco})")
    inspect_glb_animations(OUT_PATH)

    if not args.skip_renders:
        # Hide alternate heads while rendering default baseline IoU & motion sheets
        alt_prefixes = ("HeadSpider_", "HeadMiles_", "HeadGwen_", "HeadIron_")
        for obj in bpy.data.objects:
            if obj.type == "MESH" and obj.name.startswith(alt_prefixes):
                obj.hide_render = True

        # Disable NLA stack evaluation so Rest-Pose overlays & Motion Sheet reflect exact manual poses
        arm_obj.animation_data.use_nla = False
        arm_obj.animation_data.action = None
        reset_pose(arm_obj)
        render_and_build_overlay()
        render_5_heads_sheet(arm_obj)
        render_motion_poses_sheet(arm_obj)
        render_starlight_poses_sheet(arm_obj, piston_specs)
        render_backflip_and_wushu_sheet(arm_obj, piston_specs)
    print("BASELINE_HUMANOID_DONE")


if __name__ == "__main__":
    main()
