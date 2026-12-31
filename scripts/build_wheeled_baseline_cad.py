"""
Baseline-Aligned Parametric Multi-Part CAD Builder + 19-Bone Rigid Armature
for Right Wheeled Robot ("元仔", Blender 5.3.1).

Strictly aligned to:
  /Users/ethan/Documents/CodeHub/github/robot-model/assets/references/robot_wheeled_turnaround.jpg

- 0 AI triangles, 0 textures, shared 7-material analytical Mat_* PBR contract
- Exact height H = 1.66m, grounded wheel bottoms flush on Z = 0.000, facing -Y
- 19-bone rigid armature (Armature_Wheeled, +X = Anatomical Left, -X = Anatomical Right)
- 5 embedded 30fps NLA animations: Idle, SpinDrift, OrbToss, WaveSmile, DuoShow (24.0s)
- Exports Draco level 6 GLB to public/models/robot_wheeled.glb
- Renders Orthographic Front/Side/Back + 3-row Silhouette Overlay (IoU) + poses contact sheet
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
from mathutils import Vector, Matrix, Euler, Quaternion

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF_PATH = os.path.join(PROJECT_DIR, "assets", "references", "robot_wheeled_turnaround.jpg")
OUT_PATH = os.path.join(PROJECT_DIR, "public", "models", "robot_wheeled.glb")
VERIFY_DIR = os.environ.get("ROBOT_VERIFY_DIR", os.path.join("/tmp", "verify_baseline_wheeled"))

TARGET_HEIGHT = 1.66
N_RING = 48
ORTHO_SCALE = 1.88
ORTHO_Z_CENTER = 0.84
RES = 800


# ---------------------------------------------------------------------------
# Materials (shared 7-material Mat_* analytical PBR contract matching humanoid)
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
    new_bsdf("Mat_AnodizedGunmetal", (0.062, 0.070, 0.082), roughness=0.35, metallic=0.78, coat=0.0)
    new_bsdf("Mat_MatteRubber", (0.018, 0.020, 0.024), roughness=0.86, metallic=0.02, coat=0.0)
    new_bsdf("Mat_VisorGlass", (0.004, 0.006, 0.011), roughness=0.04, metallic=0.12, coat=1.0, coat_r=0.03)
    new_bsdf(
        "Mat_CyanLED",
        (0.28, 0.92, 1.0),
        roughness=0.10,
        metallic=0.0,
        emit=(0.18, 0.90, 1.0),
        emit_s=3.2,
    )
    new_bsdf(
        "Mat_DogEyeLED",
        (0.28, 0.92, 1.0),
        roughness=0.10,
        metallic=0.0,
        emit=(0.18, 0.90, 1.0),
        emit_s=3.2,
    )
    new_bsdf(
        "Mat_EyeTransferStrip",
        (0.015, 0.030, 0.050),
        roughness=0.12,
        metallic=0.15,
        coat=0.9,
        coat_r=0.06,
        emit=(0.18, 0.90, 1.0),
        emit_s=0.0,
    )
    return mats


# ---------------------------------------------------------------------------
# Clean All-Quad CAD Primitives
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


def interp_profile(stations, z_samples):
    arr = np.asarray(stations, dtype=np.float64)
    out = np.zeros((len(z_samples), arr.shape[1]), dtype=np.float64)
    out[:, 0] = z_samples
    for c in range(1, arr.shape[1]):
        out[:, c] = np.interp(z_samples, arr[:, 0], arr[:, c])
    for _ in range(2):
        nxt = out.copy()
        nxt[1:-1, 1:] = 0.2 * out[:-2, 1:] + 0.6 * out[1:-1, 1:] + 0.2 * out[2:, 1:]
        out = nxt
    return out


def superellipse_ring_z(z, cx, cy, rx, ry_front, ry_back, p=2.5, n=N_RING, z_fn=None):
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


def superellipse_ring_axis(p0, p1, t, rx, ry_front, ry_back, p=2.3, n=N_RING):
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


def build_lofted_shell(name, rings_3d, mat, cap_bot=True, cap_top=True, end_bevel=0.004, subsurf=1, mirror_x=False):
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


def add_rounded_box(name, center, half_xyz, mat, bevel_w=0.012, bevel_seg=4, rot_euler=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((half_xyz[0], half_xyz[1], half_xyz[2], 1.0)), verts=bm.verts)
    xform = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=xform, verts=bm.verts)
    return finalize_object(bm, name, mat, subsurf=1, bevel_w=bevel_w, bevel_seg=bevel_seg)


def add_fender_arc(name, center_xyz, r_in, r_out, width, ang_start_deg, ang_end_deg, mat, n_seg=28):
    """Build a closed curved wheel-arch fender / gauntlet shell wrapped around the X axle."""
    cx, cy, cz = center_xyz
    hw = width * 0.5
    angs = np.linspace(math.radians(ang_start_deg), math.radians(ang_end_deg), n_seg + 1)
    bm = bmesh.new()
    rings = []
    for a in angs:
        ca, sa = math.cos(float(a)), math.sin(float(a))
        v_in_l = bm.verts.new(Vector((cx - hw, cy + ca * r_in, cz + sa * r_in)))
        v_out_l = bm.verts.new(Vector((cx - hw, cy + ca * r_out, cz + sa * r_out)))
        v_out_r = bm.verts.new(Vector((cx + hw, cy + ca * r_out, cz + sa * r_out)))
        v_in_r = bm.verts.new(Vector((cx + hw, cy + ca * r_in, cz + sa * r_in)))
        rings.append((v_in_l, v_out_l, v_out_r, v_in_r))
    for i in range(n_seg):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new((rings[0][3], rings[0][2], rings[0][1], rings[0][0]))
    bm.faces.new((rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finalize_object(bm, name, mat, subsurf=1, bevel_w=0.0012, bevel_seg=1)


def create_conformed_insert(target_obj, name, mat, boundary_fn, front_offset=0.0012, back_depth=0.0022, n_seg=48, rings=4, axis_mode="front"):
    """axis_mode: 'front' (-Y->+Y), 'back' (+Y->-Y), 'left' (+X->-X), 'right' (-X->+X)."""
    def rc(u, v):
        if axis_mode == "front":
            org, d = Vector((u, -0.45, v)), Vector((0.0, 1.0, 0.0))
            expected = Vector((0.0, -1.0, 0.0))
        elif axis_mode == "back":
            org, d = Vector((u, 0.45, v)), Vector((0.0, -1.0, 0.0))
            expected = Vector((0.0, 1.0, 0.0))
        elif axis_mode == "left":
            org, d = Vector((0.45, u, v)), Vector((-1.0, 0.0, 0.0))
            expected = Vector((1.0, 0.0, 0.0))
        else:
            org, d = Vector((-0.45, u, v)), Vector((1.0, 0.0, 0.0))
            expected = Vector((-1.0, 0.0, 0.0))
        hit, loc, norm, _ = target_obj.ray_cast(org, d)
        if not hit:
            raise RuntimeError(f"Raycast missed {target_obj.name} for {name} ({axis_mode}) at u={u:.4f}, v={v:.4f}")
        if norm.dot(expected) < 0.0:
            norm = -norm
        return loc, norm.normalized()

    pts = [boundary_fn(2.0 * math.pi * i / n_seg) for i in range(n_seg)]
    cu = sum(p[0] for p in pts) / n_seg
    cv = sum(p[1] for p in pts) / n_seg

    bm = bmesh.new()
    loc_c, norm_c = rc(cu, cv)
    v_center = bm.verts.new(loc_c + norm_c * (front_offset * 1.12))

    ring_verts_front = []
    for ri in range(1, rings + 1):
        t = float(ri) / float(rings)
        edge_lift = front_offset * (1.0 - 0.55 * (t ** 3))
        rv = []
        for (pu, pv) in pts:
            loc, norm = rc(cu + (pu - cu) * t, cv + (pv - cv) * t)
            rv.append(bm.verts.new(loc + norm * edge_lift))
        ring_verts_front.append(rv)

    ring_back = []
    for (pu, pv) in pts:
        loc, norm = rc(pu, pv)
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

    expected_dir = {
        "front": Vector((0.0, -1.0, 0.0)),
        "back": Vector((0.0, 1.0, 0.0)),
        "left": Vector((1.0, 0.0, 0.0)),
        "right": Vector((-1.0, 0.0, 0.0)),
    }[axis_mode]
    front_dots = [f.normal.dot(expected_dir) for f in bm.faces if (f.calc_center_median() - loc_c).dot(expected_dir) >= -0.0002]
    if front_dots and (sum(front_dots) / len(front_dots)) < 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.normal_update()

    return finalize_object(bm, name, mat, subsurf=0)


# ---------------------------------------------------------------------------
# Wheeled Robot ("元仔") CAD Part Builders
# ---------------------------------------------------------------------------

def build_torso_and_pod(mats):
    # Sleek egg-capsule torso strictly matching robot_wheeled_turnaround.jpg (Z: 0.905..1.525)
    stations = [
        # (z, rx, cy, ry_front, ry_back, p)
        (0.905, 0.112, +0.012, 0.105, 0.105, 2.4),
        (0.935, 0.148, +0.012, 0.136, 0.140, 2.6),
        (0.985, 0.172, +0.010, 0.156, 0.162, 2.8),
        (1.060, 0.188, +0.008, 0.170, 0.174, 3.0),
        (1.160, 0.198, +0.004, 0.178, 0.178, 3.1),
        (1.265, 0.200, +0.000, 0.178, 0.176, 3.1),
        (1.360, 0.190, -0.004, 0.170, 0.166, 2.9),
        (1.435, 0.164, -0.006, 0.150, 0.146, 2.6),
        (1.488, 0.126, -0.006, 0.118, 0.114, 2.4),
        (1.520, 0.072, -0.004, 0.070, 0.068, 2.2),
    ]
    z_samp = np.linspace(0.905, 1.520, 28)
    prof = interp_profile(stations, z_samp)
    rings = [superellipse_ring_z(r[0], 0.0, r[2], r[1], r[3], r[4], r[5]) for r in prof]
    torso = build_lofted_shell("Torso_Shell", rings, mats["Mat_CeramicWhite"], end_bevel=0.004, subsurf=2)

    bpy.context.view_layer.update()

    # Single-surface flush curved glossy black visor hood (Z: 1.295..1.505, sleek turnaround shield!)
    def visor_fn(th):
        ct, st = math.cos(th), math.sin(th)
        p = 3.1
        # Slightly wider across brow, smoothly rounded bottom smile curve
        hw = 0.140 * (1.0 - 0.14 * max(0.0, -st))
        hh = 0.106
        return (
            math.copysign(abs(ct) ** (2.0 / p), ct) * hw,
            1.402 + math.copysign(abs(st) ** (2.0 / 2.6), st) * hh,
        )

    visor = create_conformed_insert(
        torso, "Torso_VisorGlass", mats["Mat_VisorGlass"],
        visor_fn, front_offset=0.0038, back_depth=0.0042, n_seg=80, rings=5, axis_mode="front"
    )
    bpy.context.view_layer.update()

    # Independent cute rounded vertical pill cyan eyes (saved exact world centers for blink bones!)
    eye_centers = {}
    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        cx = sgn * 0.052
        cz = 1.388

        def eye_pill(th, _cx=cx, _cz=cz):
            ct, st = math.cos(th), math.sin(th)
            return (_cx + math.copysign(abs(ct) ** 0.65, ct) * 0.0155, _cz + math.copysign(abs(st) ** 0.65, st) * 0.0255)

        e_obj = create_conformed_insert(
            visor, f"Eye_{side}", mats["Mat_CyanLED"],
            eye_pill, front_offset=0.0014, back_depth=0.0020, n_seg=36, rings=3, axis_mode="front"
        )
        verts_w = [e_obj.matrix_world @ v.co for v in e_obj.data.vertices]
        eye_centers[side] = sum(verts_w, Vector()) / len(verts_w)

    # Subtle conformed front belly pocket, lower dark vent slot, side oval ports & back seam plate
    def rpill(cx, cz, hw, hh, p=4.0):
        def fn(th):
            ct, st = math.cos(th), math.sin(th)
            return (cx + math.copysign(abs(ct) ** (2.0 / p), ct) * hw, cz + math.copysign(abs(st) ** (2.0 / p), st) * hh)
        return fn

    create_conformed_insert(torso, "Torso_BellyBezel", mats["Mat_ShellAccent"], rpill(0.0, 1.135, 0.098, 0.120, p=3.8), front_offset=0.0006, back_depth=0.0022, n_seg=56, rings=2, axis_mode="front")
    create_conformed_insert(torso, "Torso_BellyPlate", mats["Mat_CeramicWhite"], rpill(0.0, 1.135, 0.092, 0.114, p=3.8), front_offset=0.0018, back_depth=0.0022, n_seg=56, rings=3, axis_mode="front")
    create_conformed_insert(torso, "Torso_LowerHatch", mats["Mat_ShellAccent"], rpill(0.0, 0.972, 0.056, 0.017, p=3.6), front_offset=0.0007, back_depth=0.0020, n_seg=44, rings=2, axis_mode="front")
    create_conformed_insert(torso, "Torso_VentSlot", mats["Mat_AnodizedGunmetal"], rpill(0.0, 0.928, 0.036, 0.0085, p=3.2), front_offset=0.0009, back_depth=0.0024, n_seg=36, rings=2, axis_mode="front")

    # Side ports matching Side View (tall pill + dual small circles)
    for side, mode in (("Left", "left"), ("Right", "right")):
        create_conformed_insert(torso, f"Torso_SidePortRim_{side}", mats["Mat_AnodizedGunmetal"], rpill(0.016, 1.185, 0.017, 0.044, p=3.4), front_offset=0.0008, back_depth=0.0022, n_seg=40, rings=2, axis_mode=mode)
        create_conformed_insert(torso, f"Torso_SidePortIn_{side}", mats["Mat_CeramicWhite"], rpill(0.016, 1.185, 0.012, 0.038, p=3.4), front_offset=0.0016, back_depth=0.0020, n_seg=40, rings=2, axis_mode=mode)
        for pi, pz in enumerate((1.095, 1.052)):
            create_conformed_insert(torso, f"Torso_SideSocket_{side}_{pi}", mats["Mat_AnodizedGunmetal"], rpill(0.002, pz, 0.012, 0.012, p=2.4), front_offset=0.0009, back_depth=0.0022, n_seg=28, rings=2, axis_mode=mode)

    # Clean back spine panel matching Back View
    create_conformed_insert(torso, "Torso_BackSeam", mats["Mat_ShellAccent"], rpill(0.0, 1.185, 0.092, 0.145, p=4.2), front_offset=0.0008, back_depth=0.0022, n_seg=56, rings=2, axis_mode="back")
    create_conformed_insert(torso, "Torso_BackPlate", mats["Mat_CeramicWhite"], rpill(0.0, 1.185, 0.086, 0.138, p=4.2), front_offset=0.0018, back_depth=0.0022, n_seg=56, rings=3, axis_mode="back")

    # Sleek vertical dark-glass light conduit connecting chest visor top up into HeadPod neck (pulses cyan during 0.3s eye transfer!)
    add_rounded_box(
        "Torso_EyeTransferStrip",
        (0.0, -0.072, 1.500),
        (0.008, 0.006, 0.044),
        mats["Mat_EyeTransferStrip"],
        bevel_w=0.003,
        bevel_seg=2,
        rot_euler=(-0.56, 0.0, 0.0),
    )

    # Top Stereo Camera Pod ("元仔" dog-head ready rounded pill unit, Z: 1.52..1.66m)
    add_cylinder("HeadPod_Neck", (0.0, -0.004, 1.535), 0.052, 0.042, (0.0, 0.0, 1.0), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.002)
    add_rounded_box("HeadPod_Shell", (0.0, -0.006, 1.600), (0.108, 0.060, 0.042), mats["Mat_AnodizedGunmetal"], bevel_w=0.030, bevel_seg=5)
    add_rounded_box("HeadPod_FacePlate", (0.0, -0.060, 1.600), (0.094, 0.014, 0.030), mats["Mat_VisorGlass"], bevel_w=0.012, bevel_seg=3)
    dog_eye_centers = {}
    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        add_cylinder(f"HeadPod_LensRim_{side}", (sgn * 0.062, -0.068, 1.600), 0.016, 0.012, (0.0, -1.0, 0.0), mats["Mat_TitaniumCap"], segs=32, bevel_w=0.002)
        add_cylinder(f"HeadPod_LensGlass_{side}", (sgn * 0.062, -0.072, 1.600), 0.011, 0.008, (0.0, -1.0, 0.0), mats["Mat_VisorGlass"], segs=32, bevel_w=0.0015)
        ec = Vector((sgn * 0.026, -0.0725, 1.600))
        add_rounded_box(
            f"HeadPod_Eye_{side}",
            ec,
            (0.0115, 0.0045, 0.0155),
            mats["Mat_DogEyeLED"],
            bevel_w=0.0055,
            bevel_seg=3,
        )
        dog_eye_centers[side] = ec

    return eye_centers, dog_eye_centers


def build_arms(mats):
    p_sh = Vector((0.268, 0.000, 1.335))
    p_el = Vector((0.354, +0.014, 1.032))
    p_wr = Vector((0.418, -0.048, 0.720))

    ua_rings = [superellipse_ring_axis(p_sh, p_el, t, rx, ry, ry, p=2.3) for t, rx, ry in [
        (0.06, 0.068, 0.068), (0.24, 0.066, 0.066), (0.48, 0.060, 0.060), (0.72, 0.053, 0.054), (0.90, 0.048, 0.050)
    ]]
    fa_rings = [superellipse_ring_axis(p_el, p_wr, t, rx, ry, ry, p=2.5) for t, rx, ry in [
        (0.08, 0.054, 0.064), (0.30, 0.054, 0.068), (0.58, 0.050, 0.062), (0.82, 0.042, 0.052), (0.97, 0.030, 0.036)
    ]]

    for side, sgn, mir in (("Left", +1.0, False), ("Right", -1.0, True)):
        # Dark recessed shoulder axle drum + inner anti-gap baffle
        add_cylinder(f"Shoulder_Drum_{side}", (sgn * 0.222, 0.0, 1.335), 0.068, 0.088, (sgn, 0.0, 0.0), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.003)
        add_sphere(f"Shoulder_Baffle_{side}", (sgn * 0.248, 0.0, 1.335), (0.064, 0.064, 0.064), mats["Mat_AnodizedGunmetal"], segs=28, rings=18)
        add_sphere(f"Shoulder_Cap_{side}", (sgn * p_sh.x, p_sh.y, p_sh.z), (0.070, 0.072, 0.070), mats["Mat_CeramicWhite"], segs=32, rings=20)
        build_lofted_shell(f"UpperArm_{side}", ua_rings, mats["Mat_CeramicWhite"], end_bevel=0.0035, subsurf=2, mirror_x=mir)

        ex, ey, ez = sgn * p_el.x, p_el.y, p_el.z
        add_cylinder(f"Elbow_Drum_{side}", (ex, ey, ez), 0.042, 0.078, (sgn * 0.96, 0.04, 0.24), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.0025)
        add_cylinder(f"Elbow_CapOut_{side}", (ex + sgn * 0.038, ey, ez + 0.009), 0.034, 0.014, (sgn * 0.96, 0.04, 0.24), mats["Mat_TitaniumCap"], segs=36, bevel_w=0.002)

        build_lofted_shell(f"Forearm_{side}", fa_rings, mats["Mat_CeramicWhite"], end_bevel=0.004, subsurf=2, mirror_x=mir)

        # Signature dark oval inner/front forearm accent cap matching turnaround!
        mid_fa = p_el.lerp(p_wr, 0.56)
        add_rounded_box(
            f"Forearm_Inlay_{side}",
            (sgn * (mid_fa.x - 0.034), mid_fa.y - 0.012, mid_fa.z),
            (0.016, 0.034, 0.106),
            mats["Mat_AnodizedGunmetal"],
            bevel_w=0.012,
            bevel_seg=3,
            rot_euler=(-0.18, -sgn * 0.15, 0.0),
        )
        # Option B: Sleek sculpted mechanical front paw (tucked firmly onto forearm tip, flat rubber pad grounded!)
        px, py, pz = sgn * p_wr.x, p_wr.y, p_wr.z
        add_sphere(f"Elbow_WristBall_{side}", (px, py, pz), (0.030, 0.033, 0.030), mats["Mat_AnodizedGunmetal"], segs=24, rings=16)
        add_cylinder(f"Hand_PawTrim_{side}", (px, py - 0.001, pz + 0.002), 0.031, 0.016, (0.0, -0.18, -1.0), mats["Mat_TitaniumCap"], segs=28, bevel_w=0.0020)
        add_rounded_box(
            f"Hand_PawCore_{side}",
            (px, py - 0.007, pz - 0.016),
            (0.037, 0.043, 0.028),
            mats["Mat_AnodizedGunmetal"],
            bevel_w=0.016,
            bevel_seg=4,
            rot_euler=(-0.18, 0.0, 0.0),
        )
        add_rounded_box(
            f"Hand_PawPad_{side}",
            (px, py - 0.013, pz - 0.037),
            (0.034, 0.038, 0.011),
            mats["Mat_MatteRubber"],
            bevel_w=0.006,
            bevel_seg=3,
            rot_euler=(-0.18, 0.0, 0.0),
        )
        for ti, tx_off in enumerate((-0.019, 0.0, 0.019)):
            add_rounded_box(
                f"Hand_PawToe_{side}_{ti}",
                (px + tx_off, py - 0.041, pz - 0.031),
                (0.0088, 0.014, 0.011),
                mats["Mat_AnodizedGunmetal"],
                bevel_w=0.005,
                bevel_seg=2,
                rot_euler=(-0.18, 0.0, 0.0),
            )

        # Scheme A: Forearm-mounted deployable front wheel pod + integrated wheel-arch fender gauntlet
        p_dep = Vector((sgn * 0.446, -0.032, 0.798))
        p_fw = Vector((sgn * 0.464, -0.014, 0.895))
        fw_r = 0.098
        fw_w = 0.048

        # 1. Forearm hinge boss (stays fixed to ForeArm)
        add_cylinder(
            f"FrontWheel_PivotBoss_{side}",
            (sgn * 0.434, -0.032, 0.798),
            0.024,
            0.036,
            (sgn, 0.0, 0.0),
            mats["Mat_TitaniumCap"],
            segs=30,
            bevel_w=0.002,
        )
        # 2. Structural deploy arm strut + inner knuckle drum (rides FrontWheelDeploy)
        dep_vec = p_fw - p_dep
        add_cylinder(
            f"FrontWheel_DeployArm_{side}",
            p_dep.lerp(p_fw, 0.5),
            0.015,
            dep_vec.length + 0.010,
            dep_vec.normalized(),
            mats["Mat_AnodizedGunmetal"],
            segs=24,
            bevel_w=0.0018,
        )
        add_cylinder(
            f"FrontWheel_DeployArmKnuckle_{side}",
            (sgn * 0.446, -0.014, 0.895),
            0.026,
            0.036,
            (1.0, 0.0, 0.0),
            mats["Mat_AnodizedGunmetal"],
            segs=28,
            bevel_w=0.002,
        )
        # 3. Integrated curved wheel-arch fender / gauntlet + outer titanium lip (rides FrontWheelSteer)
        add_fender_arc(
            f"FrontWheel_Fender_{side}",
            (p_fw.x, p_fw.y, p_fw.z),
            r_in=0.104,
            r_out=0.114,
            width=0.056,
            ang_start_deg=22.0,
            ang_end_deg=158.0,
            mat=mats["Mat_CeramicWhite"],
            n_seg=28,
        )
        add_fender_arc(
            f"FrontWheel_FenderTrim_{side}",
            (sgn * 0.484, p_fw.y, p_fw.z),
            r_in=0.109,
            r_out=0.117,
            width=0.016,
            ang_start_deg=28.0,
            ang_end_deg=152.0,
            mat=mats["Mat_TitaniumCap"],
            n_seg=28,
        )
        # 4. Steering knuckle axle (rides FrontWheelSteer)
        add_cylinder(
            f"FrontWheel_Axle_{side}",
            (sgn * 0.448, p_fw.y, p_fw.z),
            0.022,
            0.044,
            (1.0, 0.0, 0.0),
            mats["Mat_AnodizedGunmetal"],
            segs=28,
            bevel_w=0.0018,
        )
        # 5. Staggered front wheel assembly (R=0.098m, ~74% of rear wheel, rides FrontWheel)
        add_cylinder(
            f"FrontWheel_Tire_{side}",
            p_fw,
            fw_r,
            fw_w,
            (1.0, 0.0, 0.0),
            mats["Mat_MatteRubber"],
            segs=44,
            bevel_w=0.005,
            bevel_seg=3,
        )
        add_cylinder(
            f"FrontWheel_RimDark_{side}",
            p_fw,
            fw_r * 0.79,
            fw_w + 0.004,
            (1.0, 0.0, 0.0),
            mats["Mat_AnodizedGunmetal"],
            segs=36,
            bevel_w=0.0025,
        )
        add_cylinder(
            f"FrontWheel_HubWhite_{side}",
            (sgn * 0.474, p_fw.y, p_fw.z),
            fw_r * 0.69,
            0.038,
            (1.0, 0.0, 0.0),
            mats["Mat_CeramicWhite"],
            segs=36,
            bevel_w=0.003,
        )
        add_cylinder(
            f"FrontWheel_HubCap_{side}",
            (sgn * 0.483, p_fw.y, p_fw.z),
            0.024,
            0.024,
            (1.0, 0.0, 0.0),
            mats["Mat_TitaniumCap"],
            segs=28,
            bevel_w=0.002,
        )
        for ti in range(16):
            ang = 2.0 * math.pi * ti / 16.0
            ry = p_fw.y + math.cos(ang) * (fw_r - 0.003)
            rz = p_fw.z + math.sin(ang) * (fw_r - 0.003)
            add_rounded_box(
                f"FrontWheel_Tread_{side}_{ti}",
                (p_fw.x, ry, rz),
                (0.020, 0.007, 0.0042),
                mats["Mat_AnodizedGunmetal"],
                bevel_w=0.001,
                bevel_seg=1,
                rot_euler=(ang, 0.0, 0.0),
            )


def build_waist_pelvis_legs_wheels(mats):
    # Compact dark articulated waist collar (Z: 0.855..0.922)
    add_cylinder("Waist_Ring", (0.0, +0.012, 0.892), 0.118, 0.068, (0.0, 0.0, 1.0), mats["Mat_AnodizedGunmetal"], segs=40, bevel_w=0.003)
    add_cylinder("Waist_Trim", (0.0, +0.012, 0.916), 0.126, 0.024, (0.0, 0.0, 1.0), mats["Mat_TitaniumCap"], segs=40, bevel_w=0.002)

    # White sculpted saddle pelvis (Z: 0.720..0.868)
    p_stations = [
        (0.720, 0.088, +0.010, 0.095, 0.098, 2.3),
        (0.768, 0.124, +0.012, 0.114, 0.118, 2.5),
        (0.822, 0.146, +0.012, 0.122, 0.124, 2.7),
        (0.865, 0.132, +0.012, 0.112, 0.114, 2.6),
    ]
    z_samp = np.linspace(0.720, 0.865, 14)
    p_prof = interp_profile(p_stations, z_samp)
    p_rings = []
    for i, r in enumerate(p_prof):
        t = float(i) / float(len(p_prof) - 1)
        def arch_fn(th, z0, _t=t):
            lat = abs(math.sin(th)) ** 1.35
            return z0 + ((1.0 - _t) ** 1.2) * 0.066 * lat
        p_rings.append(superellipse_ring_z(r[0], 0.0, r[2], r[1], r[3], r[4], r[5], z_fn=arch_fn))
    build_lofted_shell("Pelvis_Shell", p_rings, mats["Mat_CeramicWhite"], end_bevel=0.004, subsurf=2)
    add_cylinder("Pelvis_HipAxle", (0.0, +0.012, 0.790), 0.048, 0.300, (1.0, 0.0, 0.0), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.002)

    # Iconic digitigrade wheel-leg geometry matching Side View (compact sleek wheels R=0.132m)!
    p_hip = Vector((0.184, +0.012, 0.790))
    p_knee = Vector((0.198, -0.118, 0.445))
    p_hub = Vector((0.214, +0.042, 0.132))
    wheel_r = 0.132

    thigh_rings = [superellipse_ring_axis(p_hip, p_knee, t, rx, ryf, ryb, p=2.5) for t, rx, ryf, ryb in [
        (0.04, 0.072, 0.088, 0.084), (0.28, 0.076, 0.094, 0.088), (0.56, 0.070, 0.086, 0.080), (0.82, 0.056, 0.068, 0.062), (0.94, 0.048, 0.056, 0.052)
    ]]
    shin_rings = [superellipse_ring_axis(p_knee, p_hub, t, rx, ryf, ryb, p=2.4) for t, rx, ryf, ryb in [
        (0.08, 0.052, 0.064, 0.062), (0.34, 0.054, 0.068, 0.066), (0.64, 0.048, 0.058, 0.058), (0.92, 0.042, 0.052, 0.052)
    ]]

    for side, sgn, mir in (("Left", +1.0, False), ("Right", -1.0, True)):
        add_sphere(f"Hip_Drum_{side}", (sgn * 0.156, +0.012, 0.790), (0.060, 0.064, 0.064), mats["Mat_AnodizedGunmetal"], segs=30, rings=18)
        build_lofted_shell(f"Thigh_{side}", thigh_rings, mats["Mat_CeramicWhite"], end_bevel=0.005, subsurf=2, mirror_x=mir)

        kx, ky, kz = sgn * p_knee.x, p_knee.y, p_knee.z
        add_cylinder(f"Knee_Drum_{side}", (kx, ky, kz), 0.046, 0.098, (1.0, 0.0, 0.0), mats["Mat_AnodizedGunmetal"], segs=36, bevel_w=0.0025)
        add_cylinder(f"Knee_Cap_{side}", (kx + sgn * 0.050, ky, kz), 0.036, 0.014, (sgn, 0.0, 0.0), mats["Mat_TitaniumCap"], segs=36, bevel_w=0.002)

        build_lofted_shell(f"Shin_{side}", shin_rings, mats["Mat_CeramicWhite"], end_bevel=0.004, subsurf=2, mirror_x=mir)

        # Precision hub wheel (R = 0.165, center Z = 0.165 -> tire bottom flush at Z = 0.000!)
        wx = sgn * 0.278
        wy, wz = p_hub.y, p_hub.z
        add_cylinder(f"Wheel_Axle_{side}", (sgn * 0.236, wy, wz), 0.034, 0.072, (1.0, 0.0, 0.0), mats["Mat_AnodizedGunmetal"], segs=32, bevel_w=0.002)
        add_cylinder(f"Wheel_Tire_{side}", (wx, wy, wz), wheel_r, 0.072, (1.0, 0.0, 0.0), mats["Mat_MatteRubber"], segs=48, bevel_w=0.006, bevel_seg=4)
        add_cylinder(f"Wheel_RimDark_{side}", (wx, wy, wz), wheel_r * 0.80, 0.076, (1.0, 0.0, 0.0), mats["Mat_AnodizedGunmetal"], segs=40, bevel_w=0.003)
        add_cylinder(f"Wheel_HubWhite_{side}", (wx + sgn * 0.016, wy, wz), wheel_r * 0.72, 0.058, (1.0, 0.0, 0.0), mats["Mat_CeramicWhite"], segs=40, bevel_w=0.004)

        # Subtle radial tread ribs so wheel spinning & 360 drift read unmistakably!
        for ti in range(20):
            ang = 2.0 * math.pi * ti / 20.0
            ry = wy + math.cos(ang) * (wheel_r - 0.004)
            rz = wz + math.sin(ang) * (wheel_r - 0.004)
            add_rounded_box(
                f"Wheel_Tread_{side}_{ti}",
                (wx, ry, rz),
                (0.031, 0.009, 0.0055),
                mats["Mat_AnodizedGunmetal"],
                bevel_w=0.001,
                bevel_seg=1,
                rot_euler=(ang, 0.0, 0.0),
            )


# ---------------------------------------------------------------------------
# Rigid 19-Bone Armature & Grounded Animations
# ---------------------------------------------------------------------------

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


def build_wheeled_armature(eye_centers, dog_eye_centers):
    arm_data = bpy.data.armatures.new("Armature_Wheeled")
    arm_obj = bpy.data.objects.new("Armature_Wheeled", arm_data)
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

    # Core vertical chain (rot_x > 0 leans FORWARD -Y)
    add_bone("Hips", (0.0, +0.012, 0.800), (0.0, +0.012, 0.900), parent=None)
    add_bone("Torso", (0.0, +0.012, 0.900), (0.0, -0.004, 1.520), parent="Hips")
    add_bone("HeadPod", (0.0, -0.004, 1.520), (0.0, -0.006, 1.660), parent="Torso")

    for side in ("Left", "Right"):
        ec = eye_centers[side]
        # Centered right on eye centroid so scaling Y/Z blinks symmetrically!
        add_bone(f"Eye{side[0]}", ec, ec + Vector((0.0, 0.0, 0.04)), parent="Torso")
        dec = dog_eye_centers[side]
        add_bone(f"DogEye{side[0]}", dec, dec + Vector((0.0, 0.0, 0.03)), parent="HeadPod")

    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        add_bone(f"{side}Shoulder", (sgn * 0.160, 0.0, 1.335), (sgn * 0.268, 0.0, 1.335), parent="Torso")
        add_bone(f"{side}Arm", (sgn * 0.268, 0.0, 1.335), (sgn * 0.354, +0.014, 1.032), parent=f"{side}Shoulder")
        add_bone(f"{side}ForeArm", (sgn * 0.354, +0.014, 1.032), (sgn * 0.418, -0.048, 0.720), parent=f"{side}Arm")
        add_bone(f"{side}Hand", (sgn * 0.418, -0.048, 0.720), (sgn * 0.418, -0.052, 0.650), parent=f"{side}ForeArm")
        # Deployable front wheel bones (Scheme A: forearm hinge -> vertical steering kingpin -> rolling hub)
        add_bone(f"{side}FrontWheelDeploy", (sgn * 0.446, -0.032, 0.798), (sgn * 0.464, -0.014, 0.895), parent=f"{side}ForeArm", roll_vec=Vector((0.0, -1.0, 0.0)))
        add_bone(f"{side}FrontWheelSteer", (sgn * 0.464, -0.014, 0.895), (sgn * 0.464, -0.014, 0.955), parent=f"{side}FrontWheelDeploy", roll_vec=Vector((0.0, -1.0, 0.0)))
        add_bone(f"{side}FrontWheel", (sgn * 0.464, -0.014, 0.895), (sgn * 0.464 + 0.06, -0.014, 0.895), parent=f"{side}FrontWheelSteer", roll_vec=Vector((0.0, 0.0, 1.0)))

        # Digitigrade wheel legs (rot_x > 0 swings thigh FORWARD, rot_x < 0 bends knee BACKWARD)
        add_bone(f"{side}Hip", (sgn * 0.184, +0.012, 0.790), (sgn * 0.198, -0.118, 0.445), parent="Hips")
        add_bone(f"{side}Knee", (sgn * 0.198, -0.118, 0.445), (sgn * 0.214, +0.042, 0.132), parent=f"{side}Hip")
        # Wheel axle along X (local +Y = +X axle -> rot_y rolls wheel forward/back!)
        add_bone(f"{side}Wheel", (sgn * 0.278, +0.042, 0.132), (sgn * 0.278 + 0.06, +0.042, 0.132), parent=f"{side}Knee", roll_vec=Vector((0.0, 0.0, 1.0)))

    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"

    print(f"  [Armature] Built {len(arm_obj.data.bones)} articulated wheeled bones.")
    return arm_obj


def map_mesh_to_bone(name):
    if name == "Eye_Left":
        return "EyeL"
    if name == "Eye_Right":
        return "EyeR"
    if name == "HeadPod_Eye_Left":
        return "DogEyeL"
    if name == "HeadPod_Eye_Right":
        return "DogEyeR"
    if name.startswith("HeadPod_"):
        return "HeadPod"
    if name.startswith("Torso_") or name == "Waist_Trim":
        return "Torso"
    if name in ("Waist_Ring", "Pelvis_Shell", "Pelvis_HipAxle") or name.startswith("Hip_Drum_"):
        return "Hips"
    for side in ("Left", "Right"):
        if name.endswith(f"_{side}") or f"_{side}_" in name:
            if name.startswith("Shoulder_Drum_") or name.startswith("Shoulder_Baffle_"):
                return f"{side}Shoulder"
            if name.startswith("Shoulder_Cap_") or name.startswith("UpperArm_"):
                return f"{side}Arm"
            if name.startswith("FrontWheel_PivotBoss_"):
                return f"{side}ForeArm"
            if name.startswith("FrontWheel_DeployArm"):
                return f"{side}FrontWheelDeploy"
            if name.startswith("FrontWheel_Fender") or name.startswith("FrontWheel_Axle_"):
                return f"{side}FrontWheelSteer"
            if name.startswith("FrontWheel_"):
                return f"{side}FrontWheel"
            if name.startswith("Elbow_") or name.startswith("Forearm_"):
                return f"{side}ForeArm"
            if name.startswith("Hand_"):
                return f"{side}Hand"
            if name.startswith("Thigh_"):
                return f"{side}Hip"
            if name.startswith("Knee_") or name.startswith("Shin_") or name.startswith("Wheel_Axle_"):
                return f"{side}Knee"
            if name.startswith("Wheel_"):
                return f"{side}Wheel"
    raise RuntimeError(f"Unmapped wheeled mesh: {name}")


def attach_meshes_to_armature(arm_obj):
    mesh_objs = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.context.view_layer.update()
    for obj in mesh_objs:
        bname = map_mesh_to_bone(obj.name)
        saved_mw = obj.matrix_world.copy()
        bone = arm_obj.data.bones[bname]
        bone_tail_mat = arm_obj.matrix_world @ bone.matrix_local @ Matrix.Translation((0.0, bone.length, 0.0))
        obj.parent = arm_obj
        obj.parent_type = "BONE"
        obj.parent_bone = bname
        obj.matrix_parent_inverse = bone_tail_mat.inverted()
        obj.matrix_basis = saved_mw
    bpy.context.view_layer.update()
    for obj in mesh_objs:
        assert obj.parent == arm_obj, f"Unparented mesh: {obj.name}"
        drift = obj.matrix_world.translation.length
        assert drift < 1e-5, f"Rest-pose drift {drift:.6f} on {obj.name}"
    print(f"  [Rig] Rigidly parented all {len(mesh_objs)} wheeled meshes (max drift < 1e-5).")


def reset_pose(arm_obj):
    for pb in arm_obj.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()


def verify_axes(arm_obj):
    reset_pose(arm_obj)

    def test_rot_x(bn, deg):
        pb = arm_obj.pose.bones[bn]
        t0 = (arm_obj.matrix_world @ pb.tail).copy()
        pb.rotation_euler = (math.radians(deg), 0.0, 0.0)
        bpy.context.view_layer.update()
        d = (arm_obj.matrix_world @ pb.tail) - t0
        pb.rotation_euler = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()
        return d

    d_t = test_rot_x("Torso", +20.0)
    d_h = test_rot_x("LeftHip", +25.0)
    d_k = test_rot_x("LeftKnee", -35.0)
    d_a = test_rot_x("LeftArm", +30.0)
    d_f = test_rot_x("LeftForeArm", +35.0)
    d_fd = test_rot_x("LeftFrontWheelDeploy", +90.0)
    print(f"  [Axis] Torso(+20)={d_t.y:.3f} Hip(+25)={d_h.y:.3f} Knee(-35)={d_k.y:.3f} Arm(+30)={d_a.y:.3f} ForeArm(+35)={d_f.y:.3f} FWDeploy(+90)={d_fd.y:.3f}")
    assert d_t.y < -0.05 and d_h.y < -0.05 and d_k.y > 0.04 and d_a.y < -0.05 and d_f.y < -0.05 and d_fd.y < -0.05
    print("  [Rig] Wheeled flexion sign checks passed.")


def set_rot(arm_obj, bn, rx=0.0, ry=0.0, rz=0.0):
    arm_obj.pose.bones[bn].rotation_euler = (math.radians(rx), math.radians(ry), math.radians(rz))


def set_chest_eyes(arm_obj, visible_amt, blink_amt=0.0):
    if visible_amt <= 0.01:
        sc = (0.001, 0.001, 0.001)
    else:
        sc_z = max(0.18, 1.0 - 0.80 * blink_amt) * visible_amt
        sc_x = (1.0 + 0.14 * blink_amt) * visible_amt
        sc = (sc_x, sc_z, max(0.05, visible_amt))
    for bn in ("EyeL", "EyeR"):
        arm_obj.pose.bones[bn].scale = sc


def set_dog_eyes(arm_obj, visible_amt, blink_amt=0.0):
    if visible_amt <= 0.01:
        sc = (0.001, 0.001, 0.001)
    else:
        sc_z = max(0.18, 1.0 - 0.78 * blink_amt) * visible_amt
        sc_x = (1.0 + 0.14 * blink_amt) * visible_amt
        sc = (sc_x, sc_z, max(0.05, visible_amt))
    for bn in ("DogEyeL", "DogEyeR"):
        arm_obj.pose.bones[bn].scale = sc


def set_blink(arm_obj, amount):
    # Upright mode: chest eyes active, HeadPod dog eyes cleanly tucked
    set_chest_eyes(arm_obj, 1.0, amount)
    set_dog_eyes(arm_obj, 0.0, 0.0)


def _smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def compute_lowest_z(mesh_names):
    min_z = 1e9
    for mn in mesh_names:
        obj = bpy.data.objects.get(mn)
        if obj is None:
            continue
        mw = obj.matrix_world
        for v in obj.data.vertices:
            wz = (mw @ v.co).z
            if wz < min_z:
                min_z = wz
    return min_z


def _pose_idle(arm_obj, u):
    w = 2.0 * math.pi * u
    bob = math.sin(w)
    # Cute double-blink around u=0.45 and u=0.82
    blink = max(
        math.exp(-((u - 0.45) / 0.025) ** 2),
        math.exp(-((u - 0.82) / 0.022) ** 2),
    )
    set_rot(arm_obj, "Hips", rx=1.5 * bob, ry=2.5 * math.sin(w * 0.5))
    set_rot(arm_obj, "Torso", rx=1.8 * bob, ry=-1.5 * math.sin(w * 0.5))
    set_rot(arm_obj, "HeadPod", rx=2.5 * math.sin(w - 0.4), ry=10.0 * math.sin(w * 0.5 - 0.3))
    set_blink(arm_obj, blink)

    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        set_rot(arm_obj, f"{side}Arm", rx=3.0 + 2.0 * bob, rz=sgn * (4.0 + 1.5 * bob))
        set_rot(arm_obj, f"{side}ForeArm", rx=14.0 + 3.0 * bob)
        set_rot(arm_obj, f"{side}Hip", rx=6.0 * bob)
        set_rot(arm_obj, f"{side}Knee", rx=-10.0 * bob)
        set_rot(arm_obj, f"{side}Wheel", ry=6.0 * math.sin(w))
    return 0.0, 0.0


def _pose_spin_drift(arm_obj, u):
    # Squat coil -> blazing 360° counter-wheel spin drift -> sharp lean brake -> proud bounce!
    if u < 0.16:
        t = _smoothstep(u / 0.16)
        squat = t
        spin = 0.0
        lean = 0.0
        blink = 0.0
    elif u < 0.72:
        t = _smoothstep((u - 0.16) / 0.56)
        squat = 1.0 - 0.35 * math.sin(math.pi * t)
        spin = 360.0 * t
        lean = 12.0 * math.sin(math.pi * t)
        blink = 0.35 * math.sin(math.pi * t)
    elif u < 0.86:
        t = _smoothstep((u - 0.72) / 0.14)
        squat = 1.0 - 0.5 * t
        spin = 360.0
        lean = -8.0 * math.sin(math.pi * t)
        blink = 0.0
    else:
        t = _smoothstep((u - 0.86) / 0.14)
        squat = 0.5 * (1.0 - t)
        spin = 360.0
        lean = 0.0
        blink = math.exp(-((u - 0.92) / 0.025) ** 2)

    set_rot(arm_obj, "Hips", rx=4.0 * squat, ry=spin, rz=lean)
    set_rot(arm_obj, "Torso", rx=8.0 * squat, rz=-lean * 0.45)
    set_rot(arm_obj, "HeadPod", rx=-5.0 * squat, ry=-lean * 0.8)
    set_blink(arm_obj, blink)

    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        set_rot(arm_obj, f"{side}Arm", rx=14.0 * squat, rz=sgn * (28.0 * squat + 6.0))
        set_rot(arm_obj, f"{side}ForeArm", rx=28.0 * squat + 12.0)
        set_rot(arm_obj, f"{side}Hip", rx=22.0 * squat)
        set_rot(arm_obj, f"{side}Knee", rx=-38.0 * squat)
        set_rot(arm_obj, f"{side}Wheel", ry=sgn * spin * 2.0)
    return 0.0, 0.0


def _pose_orb_toss(arm_obj, u):
    # Pivot left toward 奇仔 (-X), cup both arms & wrists with coil anticipation, toss orb along parabolic arc!
    if u < 0.18:
        env = _smoothstep(u / 0.18)
        toss = 0.0
    elif u < 0.50:
        env = 1.0
        toss = 0.0
    elif u < 0.68:
        env = 1.0
        toss = _smoothstep((u - 0.50) / 0.18)
    elif u < 0.84:
        env = 1.0
        toss = 1.0 - 0.12 * _smoothstep((u - 0.68) / 0.16)
    else:
        env = _smoothstep((1.0 - u) / 0.16)
        toss = 0.88 * env

    coil = math.sin(math.pi * max(0.0, min(1.0, (u - 0.32) / 0.20))) * env * (1.0 - toss)
    charge_bob = math.sin(2.0 * math.pi * 2.5 * u) * (1.0 - toss) * env
    cup = (1.0 - toss) * env

    # Turn toward 奇仔 on -X side (ry < 0 turns front -Y toward -X!)
    set_rot(arm_obj, "Hips", rx=(4.0 + 5.0 * coil - 3.0 * toss) * env, ry=-26.0 * env)
    set_rot(arm_obj, "Torso", rx=(8.0 + 6.0 * coil - 16.0 * toss + 2.0 * charge_bob) * env, ry=-18.0 * env)
    # Tilt down to watch charging orb, then lift head tracking high parabolic release arc
    set_rot(arm_obj, "HeadPod", rx=(10.0 + 4.0 * coil - 28.0 * toss) * env, ry=-10.0 * env)
    set_blink(arm_obj, 0.72 * math.exp(-((u - 0.64) / 0.055) ** 2))

    # Cupped arms & wrists cradle the orb inward, then flare open releasing upward
    set_rot(
        arm_obj,
        "LeftArm",
        rx=(38.0 - 6.0 * coil + 42.0 * toss) * env,
        ry=-14.0 * cup,
        rz=(-6.0 * (1.0 - toss) + 22.0 * toss) * env,
    )
    set_rot(arm_obj, "LeftForeArm", rx=(64.0 + 8.0 * coil - 34.0 * toss) * env)
    set_rot(arm_obj, "LeftHand", rx=(-14.0 * (1.0 - toss) + 20.0 * toss) * env, rz=-16.0 * cup)

    set_rot(
        arm_obj,
        "RightArm",
        rx=(38.0 - 6.0 * coil + 42.0 * toss) * env,
        ry=14.0 * cup,
        rz=(6.0 * (1.0 - toss) - 22.0 * toss) * env,
    )
    set_rot(arm_obj, "RightForeArm", rx=(64.0 + 8.0 * coil - 34.0 * toss) * env)
    set_rot(arm_obj, "RightHand", rx=(-14.0 * (1.0 - toss) + 20.0 * toss) * env, rz=16.0 * cup)

    # Springy wheel-leg coil & subtle wheel counter-roll on toss push-off
    for side in ("Left", "Right"):
        set_rot(arm_obj, f"{side}Hip", rx=(14.0 + 11.0 * coil - 11.0 * toss) * env)
        set_rot(arm_obj, f"{side}Knee", rx=(-24.0 - 18.0 * coil + 20.0 * toss) * env)
        set_rot(arm_obj, f"{side}Wheel", ry=(-16.0 * coil + 24.0 * toss) * env)
    return 0.0, 0.0


def _pose_wave_smile(arm_obj, u):
    # Raise outer LEFT arm (+X) high overhead waving happily + joyful squint blink + knee bounce!
    if u < 0.20:
        env = _smoothstep(u / 0.20)
    elif u > 0.80:
        env = _smoothstep((1.0 - u) / 0.20)
    else:
        env = 1.0

    wave = math.sin(2.0 * math.pi * 2.5 * max(0.0, min(1.0, (u - 0.16) / 0.68))) * env
    bounce = math.sin(2.0 * math.pi * 2.0 * u) * env
    blink = 0.85 * math.exp(-((u - 0.50) / 0.18) ** 2)

    set_rot(arm_obj, "Hips", rx=2.0 * bounce, ry=4.0 * env, rz=3.0 * wave)
    set_rot(arm_obj, "Torso", rx=-2.0 * env, rz=-4.0 * wave)
    set_rot(arm_obj, "HeadPod", rx=-4.0 * env, rz=-6.0 * wave)
    set_blink(arm_obj, blink)

    # Outer Left arm (+X) waves cleanly OUT beside stereo pod!
    set_rot(arm_obj, "LeftArm", rx=14.0 * env, ry=-68.0 * env, rz=104.0 * env)
    set_rot(arm_obj, "LeftForeArm", rx=52.0 * env + 20.0 * wave)
    set_rot(arm_obj, "RightArm", rx=6.0, rz=-8.0)
    set_rot(arm_obj, "RightForeArm", rx=16.0)

    for side in ("Left", "Right"):
        set_rot(arm_obj, f"{side}Hip", rx=6.0 * max(0.0, bounce))
        set_rot(arm_obj, f"{side}Knee", rx=-10.0 * max(0.0, bounce))
    return 0.0, 0.0


def _wduo_act1(arm_obj, lu):
    lu = max(0.0, min(1.0, lu))
    admire = math.sin(math.pi * lu)
    set_rot(arm_obj, "Hips", rx=3.0 * (1.0 - admire), ry=-18.0)
    set_rot(arm_obj, "Torso", rx=4.0 - 8.0 * admire, ry=-12.0)
    set_rot(arm_obj, "HeadPod", rx=6.0 - 20.0 * admire, ry=-12.0)
    set_rot(arm_obj, "LeftArm", rx=10.0, rz=10.0)
    set_rot(arm_obj, "LeftForeArm", rx=22.0)
    set_rot(arm_obj, "RightArm", rx=10.0, rz=-10.0)
    set_rot(arm_obj, "RightForeArm", rx=22.0)
    set_blink(arm_obj, math.exp(-((lu - 0.75) / 0.06) ** 2) * 0.7)
    return 0.0, 0.0


def _wduo_act2(arm_obj, lu):
    return _pose_spin_drift(arm_obj, max(0.0, min(1.0, lu)))


def _wduo_act3(arm_obj, lu):
    return _pose_orb_toss(arm_obj, max(0.0, min(1.0, lu)))


def _wduo_act4(arm_obj, lu):
    lu = max(0.0, min(1.0, lu))
    bounce = math.sin(2.0 * math.pi * 2.5 * lu)
    set_rot(arm_obj, "Hips", rx=3.0 * max(0.0, bounce), ry=-14.0)
    set_rot(arm_obj, "Torso", rx=-5.0 * math.sin(math.pi * lu), ry=-10.0)
    set_rot(arm_obj, "HeadPod", rx=-14.0 * math.sin(math.pi * lu), ry=-10.0 + 18.0 * math.sin(2.0 * math.pi * lu))
    set_rot(arm_obj, "LeftArm", rx=12.0 + 12.0 * math.sin(math.pi * lu), rz=22.0 * math.sin(math.pi * lu) + 6.0)
    set_rot(arm_obj, "LeftForeArm", rx=28.0)
    set_rot(arm_obj, "RightArm", rx=12.0 + 12.0 * math.sin(math.pi * lu), rz=-22.0 * math.sin(math.pi * lu) - 6.0)
    set_rot(arm_obj, "RightForeArm", rx=28.0)
    set_blink(arm_obj, 0.7 * math.exp(-((lu - 0.65) / 0.12) ** 2))
    for side in ("Left", "Right"):
        set_rot(arm_obj, f"{side}Hip", rx=8.0 * max(0.0, bounce))
        set_rot(arm_obj, f"{side}Knee", rx=-14.0 * max(0.0, bounce))
    return 0.0, 0.0


def _wduo_act5(arm_obj, lu):
    lu = max(0.0, min(1.0, lu))
    dx = 0.0
    if lu < 0.36:
        move_t = _smoothstep(lu / 0.36)
        dx = -0.44 * move_t
        arm_rx = 16.0 * move_t
        fa_rx = 30.0 + 48.0 * move_t
    elif lu < 0.533:
        dx = -0.44
        pt = _smoothstep((lu - 0.36) / 0.173)
        arm_rx = 16.0 + 70.0 * pt
        fa_rx = 78.0 - 60.0 * pt
    elif lu < 0.68:
        dx = -0.44
        rt = _smoothstep((lu - 0.533) / 0.147)
        arm_rx = 86.0 - 38.0 * rt
        fa_rx = 18.0 + 42.0 * rt
    else:
        back_t = _smoothstep((lu - 0.68) / 0.32)
        dx = -0.44 * (1.0 - back_t)
        arm_rx = 48.0 * (1.0 - back_t) + 6.0 * back_t
        fa_rx = 60.0 * (1.0 - back_t) + 16.0 * back_t

    yaw = -24.0 * math.sin(math.pi * min(1.0, lu / 0.90))
    set_rot(arm_obj, "Hips", ry=yaw)
    set_rot(arm_obj, "Torso", ry=yaw * 0.45)
    set_rot(arm_obj, "HeadPod", ry=yaw * 0.35)
    set_rot(arm_obj, "RightArm", rx=arm_rx, rz=-12.0 * math.sin(math.pi * lu))
    set_rot(arm_obj, "RightForeArm", rx=fa_rx)
    set_rot(arm_obj, "LeftArm", rx=8.0, rz=8.0)
    set_rot(arm_obj, "LeftForeArm", rx=18.0)
    wheel_spin = (dx / 0.132) * (180.0 / math.pi)
    set_rot(arm_obj, "LeftWheel", ry=wheel_spin)
    set_rot(arm_obj, "RightWheel", ry=wheel_spin)
    set_blink(arm_obj, 0.75 * math.exp(-((lu - 0.56) / 0.08) ** 2))
    return 0.0, dx


def _wduo_act6(arm_obj, lu):
    return _pose_wave_smile(arm_obj, max(0.0, min(1.0, lu)))


def _wrap_angle_diff(a, b):
    return (b - a + math.pi) % (2.0 * math.pi) - math.pi


def _blend_wheeled_acts(arm_obj, fn_a, lu_a, fn_b, lu_b, alpha):
    reset_pose(arm_obj)
    lift_a, dx_a = fn_a(arm_obj, lu_a)
    rot_a = {pb.name: Vector(pb.rotation_euler) for pb in arm_obj.pose.bones}
    sc_a = {pb.name: Vector(pb.scale) for pb in arm_obj.pose.bones if pb.name in ("EyeL", "EyeR", "DogEyeL", "DogEyeR")}

    reset_pose(arm_obj)
    lift_b, dx_b = fn_b(arm_obj, lu_b)
    rot_b = {pb.name: Vector(pb.rotation_euler) for pb in arm_obj.pose.bones}
    sc_b = {pb.name: Vector(pb.scale) for pb in arm_obj.pose.bones if pb.name in ("EyeL", "EyeR", "DogEyeL", "DogEyeR")}

    s = _smoothstep(alpha)
    reset_pose(arm_obj)
    for bn, ea in rot_a.items():
        eb = rot_b[bn]
        if bn in ("Hips", "LeftWheel", "RightWheel"):
            ry = ea.y + _wrap_angle_diff(ea.y, eb.y) * s
            arm_obj.pose.bones[bn].rotation_euler = (
                ea.x + (eb.x - ea.x) * s,
                ry,
                ea.z + (eb.z - ea.z) * s,
            )
        else:
            arm_obj.pose.bones[bn].rotation_euler = ea.lerp(eb, s)
    for bn, sa in sc_a.items():
        arm_obj.pose.bones[bn].scale = sa.lerp(sc_b[bn], s)
    return lift_a * (1.0 - s) + lift_b * s, dx_a * (1.0 - s) + dx_b * s


def _pose_duo_show(arm_obj, u):
    """
    24.0s synchronized 6-act duet ("给卡布的星光小魔术") paired with humanoid DuoShow.
    Smooth cross-fade blend windows (half_w=0.014, ±0.336s) across ALL 5 act boundaries!
    """
    bounds = (0.0, 0.1875, 0.3333, 0.5000, 0.7083, 0.8333, 1.0000)
    fns = (_wduo_act1, _wduo_act2, _wduo_act3, _wduo_act4, _wduo_act5, _wduo_act6)
    half_w = 0.014

    for idx in range(len(fns) - 1):
        b = bounds[idx + 1]
        if (b - half_w) <= u <= (b + half_w):
            lu_a = (u - bounds[idx]) / (b - bounds[idx])
            lu_b = (u - b) / (bounds[idx + 2] - b)
            alpha = (u - (b - half_w)) / (2.0 * half_w)
            return _blend_wheeled_acts(arm_obj, fns[idx], lu_a, fns[idx + 1], lu_b, alpha)

    for idx, fn in enumerate(fns):
        if u < bounds[idx + 1] or idx == len(fns) - 1:
            lu = (u - bounds[idx]) / (bounds[idx + 1] - bounds[idx])
            return fn(arm_obj, lu)
    return 0.0, 0.0


# Calibrated dog stance angles populated by calibrate_dog_stance_angles()
DOG_STANCE = {
    "hips_rx": 22.0,
    "torso_rx": 63.0,
    "head_rx": -89.0,
    "hip_rx": 42.0,
    "knee_rx": -64.0,
    "arm_rx": 68.0,
    "arm_rz": -15.0,
    "fa_rx": 10.0,
    "hand_rx": 0.0,
}


def _apply_dog_fold_pose(
    arm_obj,
    fold,
    torso_rx_extra=0.0,
    head_rx_extra=0.0,
    head_ry=0.0,
    head_rz=0.0,
    hip_extra=0.0,
    knee_extra=0.0,
    arm_l_extra=(0.0, 0.0, 0.0),
    arm_r_extra=(0.0, 0.0, 0.0),
    fa_l_extra=0.0,
    fa_r_extra=0.0,
    hand_l_extra=0.0,
    hand_r_extra=0.0,
    wheel_spin_l=0.0,
    wheel_spin_r=0.0,
):
    s = DOG_STANCE
    h_rx = s["hips_rx"] * fold
    t_rx = (s["torso_rx"] + torso_rx_extra) * fold
    set_rot(arm_obj, "Hips", rx=h_rx)
    set_rot(arm_obj, "Torso", rx=t_rx)
    set_rot(arm_obj, "HeadPod", rx=s["head_rx"] * fold + head_rx_extra, ry=head_ry, rz=head_rz)

    set_rot(arm_obj, "LeftHip", rx=(s["hip_rx"] + hip_extra) * fold)
    set_rot(arm_obj, "RightHip", rx=(s["hip_rx"] + hip_extra) * fold)
    set_rot(arm_obj, "LeftKnee", rx=(s["knee_rx"] + knee_extra) * fold)
    set_rot(arm_obj, "RightKnee", rx=(s["knee_rx"] + knee_extra) * fold)

    l_arm_rx = s["arm_rx"] * fold + arm_l_extra[0]
    r_arm_rx = s["arm_rx"] * fold + arm_r_extra[0]
    l_fa_rx = s["fa_rx"] * fold + fa_l_extra
    r_fa_rx = s["fa_rx"] * fold + fa_r_extra
    set_rot(arm_obj, "LeftArm", rx=l_arm_rx, ry=arm_l_extra[1], rz=+s["arm_rz"] * fold + arm_l_extra[2])
    set_rot(arm_obj, "RightArm", rx=r_arm_rx, ry=arm_r_extra[1], rz=-s["arm_rz"] * fold + arm_r_extra[2])
    set_rot(arm_obj, "LeftForeArm", rx=l_fa_rx)
    set_rot(arm_obj, "RightForeArm", rx=r_fa_rx)

    # Keep mechanical paw soles flat on ground plane as limbs fold/swing
    l_hand_rx = (h_rx + t_rx) - l_arm_rx - l_fa_rx + hand_l_extra
    r_hand_rx = (h_rx + t_rx) - r_arm_rx - r_fa_rx + hand_r_extra
    set_rot(arm_obj, "LeftHand", rx=l_hand_rx * fold)
    set_rot(arm_obj, "RightHand", rx=r_hand_rx * fold)

    set_rot(arm_obj, "LeftWheel", ry=wheel_spin_l)
    set_rot(arm_obj, "RightWheel", ry=wheel_spin_r)


def calibrate_dog_stance_angles(arm_obj):
    """Exact bisection solving arm_rx so front paw pads and rear tires sit flush on Z=0.000."""
    lo, hi = 45.0, 125.0
    paw_z = 0.0
    wheel_z = 0.0
    for _ in range(18):
        mid = 0.5 * (lo + hi)
        DOG_STANCE["arm_rx"] = mid
        reset_pose(arm_obj)
        _apply_dog_fold_pose(arm_obj, 1.0)
        bpy.context.view_layer.update()
        paw_z = compute_lowest_z(("Hand_PawPad_Left", "Hand_PawPad_Right"))
        wheel_z = compute_lowest_z(("Wheel_Tire_Left", "Wheel_Tire_Right"))
        # Higher arm_rx swings front paws forward-and-UP (increasing paw_z); lower drops paw_z toward floor
        if paw_z > wheel_z:
            hi = mid
        else:
            lo = mid
    # Verify direction wasn't inverted; fallback linear sweep if needed
    if abs(paw_z - wheel_z) > 0.004:
        best_a, best_d, best_pz, best_wz = DOG_STANCE["arm_rx"], 1e9, paw_z, wheel_z
        for a in np.linspace(35.0, 125.0, 91):
            DOG_STANCE["arm_rx"] = float(a)
            reset_pose(arm_obj)
            _apply_dog_fold_pose(arm_obj, 1.0)
            bpy.context.view_layer.update()
            pz = compute_lowest_z(("Hand_PawPad_Left", "Hand_PawPad_Right"))
            wz = compute_lowest_z(("Wheel_Tire_Left", "Wheel_Tire_Right"))
            d = abs(pz - wz)
            if d < best_d:
                best_d, best_a, best_pz, best_wz = d, float(a), pz, wz
        DOG_STANCE["arm_rx"] = best_a
        paw_z, wheel_z = best_pz, best_wz
    reset_pose(arm_obj)
    diff_mm = abs(paw_z - wheel_z) * 1000.0
    print(f"  [DogCalib] arm_rx={DOG_STANCE['arm_rx']:.2f}deg paw_z={paw_z:.4f} wheel_z={wheel_z:.4f} diff={diff_mm:.2f}mm")
    assert diff_mm < 3.5, f"Dog 4-point grounding diff too large: {diff_mm:.2f}mm"


def _pose_to_dog(arm_obj, u):
    # Rear crouch anticipation -> smooth forward fold -> 0.3s eye transfer -> bouncy dog settle + blink!
    fold = _smoothstep(min(1.0, max(0.0, (u - 0.08) / 0.72)))
    crouch = math.sin(math.pi * min(1.0, u / 0.30)) * 10.0 * (1.0 - fold)
    settle = math.sin(math.pi * max(0.0, (u - 0.78) / 0.22)) * -2.2
    _apply_dog_fold_pose(
        arm_obj,
        fold,
        torso_rx_extra=settle,
        head_rx_extra=-4.0 * settle,
        hip_extra=crouch,
        knee_extra=-crouch * 1.4,
        wheel_spin_l=42.0 * fold,
        wheel_spin_r=42.0 * fold,
    )
    # 0.3s eye transfer across u in [0.54, 0.74]
    if u < 0.54:
        set_chest_eyes(arm_obj, 1.0, 0.0)
        set_dog_eyes(arm_obj, 0.0, 0.0)
    elif u < 0.74:
        t = (u - 0.54) / 0.20
        set_chest_eyes(arm_obj, 1.0 - t, 0.0)
        set_dog_eyes(arm_obj, t, 0.0)
    else:
        blink = math.exp(-((u - 0.90) / 0.032) ** 2)
        set_chest_eyes(arm_obj, 0.0, 0.0)
        set_dog_eyes(arm_obj, 1.0, blink)
    return 0.0, 0.0


def _pose_dog_idle(arm_obj, u):
    w = 2.0 * math.pi * u
    bob = math.sin(w)
    blink = max(
        math.exp(-((u - 0.38) / 0.025) ** 2),
        math.exp(-((u - 0.76) / 0.022) ** 2),
    )
    _apply_dog_fold_pose(
        arm_obj,
        1.0,
        torso_rx_extra=1.8 * bob,
        head_rx_extra=-2.2 * bob,
        head_ry=14.0 * math.sin(w * 0.5 - 0.2),
        head_rz=6.0 * math.sin(w - 0.4),
        hip_extra=2.0 * bob,
        knee_extra=-3.2 * bob,
        arm_l_extra=(-1.5 * bob, 0.0, 0.0),
        arm_r_extra=(-1.5 * bob, 0.0, 0.0),
    )
    set_chest_eyes(arm_obj, 0.0, 0.0)
    set_dog_eyes(arm_obj, 1.0, blink)
    return 0.0, 0.0


def _pose_dog_trot(arm_obj, u):
    w = 2.0 * math.pi * u
    # Alternating front paw lift & stride while rear wheels roll forward continuously!
    stride_l = math.sin(w)
    stride_r = math.sin(w + math.pi)
    lift_l = max(0.0, stride_l)
    lift_r = max(0.0, stride_r)
    bounce = math.sin(2.0 * w)
    wheel_spin = 360.0 * 2.0 * u  # forward rolling along wheel axle

    _apply_dog_fold_pose(
        arm_obj,
        1.0,
        torso_rx_extra=3.2 * bounce,
        head_rx_extra=-4.5 * bounce - 4.0,
        head_ry=6.0 * math.sin(w),
        hip_extra=4.5 * bounce,
        knee_extra=-7.5 * bounce,
        arm_l_extra=(12.0 * stride_l + 6.0 * lift_l, 0.0, 0.0),
        arm_r_extra=(12.0 * stride_r + 6.0 * lift_r, 0.0, 0.0),
        fa_l_extra=16.0 * lift_l,
        fa_r_extra=16.0 * lift_r,
        wheel_spin_l=wheel_spin,
        wheel_spin_r=wheel_spin,
    )
    blink = math.exp(-((u - 0.62) / 0.05) ** 2) * 0.75
    set_chest_eyes(arm_obj, 0.0, 0.0)
    set_dog_eyes(arm_obj, 1.0, blink)
    return 0.0, 0.0


def _pose_to_biped(arm_obj, u):
    # Smooth push-off from dog paws -> torso rises -> 0.3s reverse eye transfer -> upright settle + blink!
    fold = 1.0 - _smoothstep(min(1.0, max(0.0, (u - 0.08) / 0.76)))
    settle = math.sin(math.pi * max(0.0, (u - 0.84) / 0.16)) * -2.0
    _apply_dog_fold_pose(
        arm_obj,
        fold,
        torso_rx_extra=settle,
        wheel_spin_l=-42.0 * (1.0 - fold),
        wheel_spin_r=-42.0 * (1.0 - fold),
    )
    if u < 0.26:
        set_dog_eyes(arm_obj, 1.0, 0.0)
        set_chest_eyes(arm_obj, 0.0, 0.0)
    elif u < 0.46:
        t = (u - 0.26) / 0.20
        set_dog_eyes(arm_obj, 1.0 - t, 0.0)
        set_chest_eyes(arm_obj, t, 0.0)
    else:
        blink = math.exp(-((u - 0.90) / 0.032) ** 2)
        set_dog_eyes(arm_obj, 0.0, 0.0)
        set_chest_eyes(arm_obj, 1.0, blink)
    return 0.0, 0.0


# ---------------------------------------------------------------------------
# Scheme A: 4-Wheel Low-Slung Car/Rover Stance & Calibration
# ---------------------------------------------------------------------------

WHEEL_RATIO_R_TO_F = 0.132 / 0.098  # rear/front tread speed matching

CAR_STANCE = {
    "hips_rx": 26.0,
    "torso_rx": 64.0,
    "head_rx": -86.0,
    "hip_rx": 56.0,
    "knee_rx": -88.0,
    "arm_rx": 92.0,     # calibrated analytically by calibrate_car_stance_angles()
    "arm_rz": -14.0,
    "fa_rx": 22.0,
    "hand_rx": -78.0,   # paw tucked cleanly under forearm as front skid guard
    "deploy_rx": 168.0,
}


def align_front_wheel_upright(arm_obj, side, steer_deg=0.0, blend=1.0):
    """Analytically keep FrontWheelSteer kingpin strictly vertical (+Z) with 0° camber."""
    steer_pb = arm_obj.pose.bones[f"{side}FrontWheelSteer"]
    if blend <= 0.001:
        steer_pb.rotation_euler = (0.0, 0.0, 0.0)
        return
    dep_pb = arm_obj.pose.bones[f"{side}FrontWheelDeploy"]
    bpy.context.view_layer.update()

    arm_r = arm_obj.matrix_world.to_3x3()
    parent_curr_w = (arm_r @ dep_pb.matrix.to_3x3()).normalized()
    rel_rest = (
        steer_pb.bone.parent.matrix_local.to_3x3().normalized().transposed()
        @ steer_pb.bone.matrix_local.to_3x3().normalized()
    )
    steer_rest_w = (arm_r @ steer_pb.bone.matrix_local.to_3x3()).normalized()
    target_w = Matrix.Rotation(math.radians(steer_deg), 3, "Z") @ steer_rest_w
    local_mat = (parent_curr_w @ rel_rest).normalized().transposed() @ target_w
    q_target = local_mat.to_quaternion().normalized()
    if q_target.w < 0.0:
        q_target = -q_target
    q_out = Quaternion((1.0, 0.0, 0.0, 0.0)).slerp(q_target, max(0.0, min(1.0, blend)))
    steer_pb.rotation_euler = q_out.to_euler("XYZ")


def _apply_car_stance_pose(
    arm_obj,
    fold=1.0,
    deploy=1.0,
    hips_ry=0.0,
    hips_rz=0.0,
    torso_rx_extra=0.0,
    torso_rz=0.0,
    head_rx_extra=0.0,
    head_ry=0.0,
    head_rz=0.0,
    hip_extra=0.0,
    knee_extra=0.0,
    arm_extra=0.0,
    fa_extra=0.0,
    hand_extra=0.0,
    steer_l_deg=0.0,
    steer_r_deg=0.0,
    rear_spin_l=0.0,
    rear_spin_r=0.0,
    front_spin_l=0.0,
    front_spin_r=0.0,
):
    c = CAR_STANCE
    set_rot(arm_obj, "Hips", rx=c["hips_rx"] * fold, ry=hips_ry, rz=hips_rz)
    set_rot(arm_obj, "Torso", rx=(c["torso_rx"] + torso_rx_extra) * fold, rz=torso_rz)
    set_rot(arm_obj, "HeadPod", rx=c["head_rx"] * fold + head_rx_extra, ry=head_ry, rz=head_rz)

    set_rot(arm_obj, "LeftHip", rx=(c["hip_rx"] + hip_extra) * fold)
    set_rot(arm_obj, "RightHip", rx=(c["hip_rx"] + hip_extra) * fold)
    set_rot(arm_obj, "LeftKnee", rx=(c["knee_rx"] + knee_extra) * fold)
    set_rot(arm_obj, "RightKnee", rx=(c["knee_rx"] + knee_extra) * fold)

    set_rot(arm_obj, "LeftArm", rx=(c["arm_rx"] + arm_extra) * fold, rz=+c["arm_rz"] * fold)
    set_rot(arm_obj, "RightArm", rx=(c["arm_rx"] + arm_extra) * fold, rz=-c["arm_rz"] * fold)
    set_rot(arm_obj, "LeftForeArm", rx=(c["fa_rx"] + fa_extra) * fold)
    set_rot(arm_obj, "RightForeArm", rx=(c["fa_rx"] + fa_extra) * fold)

    paw_fold = deploy
    set_rot(arm_obj, "LeftHand", rx=(c["hand_rx"] + hand_extra) * paw_fold)
    set_rot(arm_obj, "RightHand", rx=(c["hand_rx"] + hand_extra) * paw_fold)

    set_rot(arm_obj, "LeftFrontWheelDeploy", rx=c["deploy_rx"] * deploy)
    set_rot(arm_obj, "RightFrontWheelDeploy", rx=c["deploy_rx"] * deploy)

    align_front_wheel_upright(arm_obj, "Left", steer_deg=steer_l_deg, blend=deploy)
    align_front_wheel_upright(arm_obj, "Right", steer_deg=steer_r_deg, blend=deploy)

    set_rot(arm_obj, "LeftWheel", ry=rear_spin_l)
    set_rot(arm_obj, "RightWheel", ry=rear_spin_r)
    set_rot(arm_obj, "LeftFrontWheel", ry=front_spin_l)
    set_rot(arm_obj, "RightFrontWheel", ry=front_spin_r)


def calibrate_car_stance_angles(arm_obj):
    """Exact bisection + fallback sweep solving arm_rx so front and rear tires sit flush on Z=0.000."""
    lo, hi = 55.0, 135.0
    fw_z = 0.0
    rw_z = 0.0
    for _ in range(18):
        mid = 0.5 * (lo + hi)
        CAR_STANCE["arm_rx"] = mid
        reset_pose(arm_obj)
        _apply_car_stance_pose(arm_obj, fold=1.0, deploy=1.0)
        bpy.context.view_layer.update()
        fw_z = compute_lowest_z(("FrontWheel_Tire_Left", "FrontWheel_Tire_Right"))
        rw_z = compute_lowest_z(("Wheel_Tire_Left", "Wheel_Tire_Right"))
        if fw_z > rw_z:
            hi = mid
        else:
            lo = mid
    if abs(fw_z - rw_z) > 0.004:
        best_a, best_d, best_fw, best_rw = CAR_STANCE["arm_rx"], 1e9, fw_z, rw_z
        for a in np.linspace(45.0, 145.0, 101):
            CAR_STANCE["arm_rx"] = float(a)
            reset_pose(arm_obj)
            _apply_car_stance_pose(arm_obj, fold=1.0, deploy=1.0)
            bpy.context.view_layer.update()
            fz = compute_lowest_z(("FrontWheel_Tire_Left", "FrontWheel_Tire_Right"))
            rz = compute_lowest_z(("Wheel_Tire_Left", "Wheel_Tire_Right"))
            d = abs(fz - rz)
            if d < best_d:
                best_d, best_a, best_fw, best_rw = d, float(a), fz, rz
        CAR_STANCE["arm_rx"] = best_a
        fw_z, rw_z = best_fw, best_rw

    reset_pose(arm_obj)
    _apply_car_stance_pose(arm_obj, fold=1.0, deploy=1.0)
    bpy.context.view_layer.update()
    paw_z = compute_lowest_z(("Hand_PawPad_Left", "Hand_PawPad_Right"))
    fw_z = compute_lowest_z(("FrontWheel_Tire_Left", "FrontWheel_Tire_Right"))
    rw_z = compute_lowest_z(("Wheel_Tire_Left", "Wheel_Tire_Right"))
    diff_mm = abs(fw_z - rw_z) * 1000.0
    paw_clearance_mm = (paw_z - fw_z) * 1000.0
    print(f"  [CarCalib] arm_rx={CAR_STANCE['arm_rx']:.2f}deg fw_z={fw_z:.4f} rw_z={rw_z:.4f} diff={diff_mm:.2f}mm paw_clear={paw_clearance_mm:.1f}mm")
    assert diff_mm < 3.5, f"Car 4-wheel grounding diff too large: {diff_mm:.2f}mm"
    assert paw_clearance_mm > 20.0, f"Car tucked paw clearance too small: {paw_clearance_mm:.1f}mm"
    reset_pose(arm_obj)


# ---------------------------------------------------------------------------
# New Biped, Dog & 4-Wheel Car Animations (11 New Clips)
# ---------------------------------------------------------------------------

def _pose_wheel_hop(arm_obj, u):
    # Springy crouch -> Earth-gravity ballistic hop (H=0.24m) -> damped landing dip -> happy blink!
    lift = 0.0
    if u < 0.28:
        t = _smoothstep(u / 0.28)
        squat = t
        air = 0.0
        wheel_spin = -18.0 * t
        blink = 0.0
    elif u < 0.60:
        p = (u - 0.28) / 0.32
        lift = 4.0 * 0.24 * p * (1.0 - p)
        squat = -0.35 * math.sin(math.pi * p)
        air = math.sin(math.pi * p)
        wheel_spin = 180.0 * p
        blink = 0.45 * math.exp(-((p - 0.5) / 0.16) ** 2)
    elif u < 0.82:
        t = (u - 0.60) / 0.22
        squat = (1.0 - (1.0 - t) ** 2.2) * (1.0 - t) * 2.1
        air = 0.0
        wheel_spin = 180.0 + 25.0 * (1.0 - t)
        blink = 0.0
    else:
        t = _smoothstep((u - 0.82) / 0.18)
        squat = -0.10 * math.sin(math.pi * t)
        air = 0.0
        wheel_spin = 180.0
        blink = math.exp(-((u - 0.90) / 0.03) ** 2)

    set_rot(arm_obj, "Hips", rx=4.0 * max(0.0, squat))
    set_rot(arm_obj, "Torso", rx=9.0 * max(0.0, squat) - 6.0 * air)
    set_rot(arm_obj, "HeadPod", rx=-5.0 * squat - 8.0 * air)
    set_blink(arm_obj, blink)

    for side, sgn in (("Left", +1.0), ("Right", -1.0)):
        set_rot(arm_obj, f"{side}Arm", rx=14.0 * max(0.0, squat) - 10.0 * air, rz=sgn * (12.0 + 36.0 * air + 10.0 * max(0.0, squat)))
        set_rot(arm_obj, f"{side}ForeArm", rx=24.0 + 26.0 * air + 16.0 * max(0.0, squat))
        set_rot(arm_obj, f"{side}Hip", rx=22.0 * squat - 10.0 * air)
        set_rot(arm_obj, f"{side}Knee", rx=-38.0 * squat + 18.0 * air)
        set_rot(arm_obj, f"{side}Wheel", ry=wheel_spin)
    return lift, 0.0


def _pose_salute_bow(arm_obj, u):
    # Graceful forward bow (u: 0..0.52) -> upright crisp futuristic salute (u: 0.52..0.88) -> settle
    if u < 0.24:
        bow = _smoothstep(u / 0.24)
        sal = 0.0
    elif u < 0.42:
        bow = 1.0
        sal = 0.0
    elif u < 0.56:
        t = _smoothstep((u - 0.42) / 0.14)
        bow = 1.0 - t
        sal = t
    elif u < 0.84:
        bow = 0.0
        sal = 1.0
    else:
        bow = 0.0
        sal = 1.0 - _smoothstep((u - 0.84) / 0.16)

    blink = max(
        0.85 * math.exp(-((u - 0.34) / 0.07) ** 2),
        0.72 * math.exp(-((u - 0.72) / 0.04) ** 2),
    )
    set_rot(arm_obj, "Hips", rx=6.0 * bow, ry=-8.0 * bow + 4.0 * sal)
    set_rot(arm_obj, "Torso", rx=26.0 * bow - 3.0 * sal, ry=-4.0 * bow)
    set_rot(arm_obj, "HeadPod", rx=14.0 * bow - 6.0 * sal, rz=-6.0 * sal)
    set_blink(arm_obj, blink)

    # Right arm sweeps gracefully across chest during bow, holds calm at side during salute
    set_rot(arm_obj, "RightArm", rx=38.0 * bow + 8.0 * sal, ry=34.0 * bow, rz=-16.0 * bow - 8.0 * sal)
    set_rot(arm_obj, "RightForeArm", rx=74.0 * bow + 16.0 * sal)

    # Left arm opens gently on bow, then snaps cleanly into crisp temple salute!
    set_rot(arm_obj, "LeftArm", rx=10.0 * bow + 58.0 * sal, ry=-24.0 * sal, rz=26.0 * bow + 72.0 * sal)
    set_rot(arm_obj, "LeftForeArm", rx=18.0 * bow + 92.0 * sal)
    set_rot(arm_obj, "LeftHand", rx=-14.0 * sal, rz=-12.0 * sal)

    for side in ("Left", "Right"):
        set_rot(arm_obj, f"{side}Hip", rx=8.0 * bow)
        set_rot(arm_obj, f"{side}Knee", rx=-14.0 * bow)
    return 0.0, 0.0


def _pose_dog_sit_shake(arm_obj, u):
    # Sit back on rear wheels, left front paw planted, right front paw lifts & shakes 3 times!
    if u < 0.22:
        sit = _smoothstep(u / 0.22)
        wave = 0.0
    elif u < 0.78:
        sit = 1.0
        wt = (u - 0.22) / 0.56
        wave = math.sin(2.0 * math.pi * 3.0 * wt)
    else:
        sit = 1.0 - _smoothstep((u - 0.78) / 0.22)
        wave = 0.0

    blink = max(
        math.exp(-((u - 0.36) / 0.03) ** 2),
        math.exp(-((u - 0.68) / 0.03) ** 2),
    )
    _apply_dog_fold_pose(
        arm_obj,
        1.0,
        torso_rx_extra=-34.0 * sit,
        head_rx_extra=32.0 * sit,
        head_ry=-12.0 * sit,
        head_rz=10.0 * sit + 5.0 * wave * sit,
        hip_extra=12.0 * sit,
        knee_extra=-18.0 * sit,
        arm_l_extra=(-18.0 * sit, 0.0, 0.0),
        fa_l_extra=14.0 * sit,
        arm_r_extra=(24.0 * sit + 8.0 * wave * sit, 0.0, 0.0),
        fa_r_extra=34.0 * sit + 22.0 * wave * sit,
        hand_r_extra=24.0 * wave * sit,
    )
    set_chest_eyes(arm_obj, 0.0, 0.0)
    set_dog_eyes(arm_obj, 1.0, blink)
    return 0.0, 0.0


def _pose_dog_play_bow(arm_obj, u):
    # Cute puppy play-bow: drop front shoulders low, lift & wag rear haunches playfully!
    if u < 0.24:
        env = _smoothstep(u / 0.24)
        wag = 0.0
    elif u < 0.76:
        env = 1.0
        wag = math.sin(2.0 * math.pi * 2.5 * (u - 0.24) / 0.52)
    else:
        env = 1.0 - _smoothstep((u - 0.76) / 0.24)
        wag = 0.0

    _apply_dog_fold_pose(
        arm_obj,
        1.0,
        torso_rx_extra=18.0 * env,
        head_rx_extra=-30.0 * env,
        head_rz=8.0 * wag * env,
        hip_extra=-10.0 * env,
        knee_extra=14.0 * env,
        arm_l_extra=(-18.0 * env, 0.0, 8.0 * env),
        arm_r_extra=(-18.0 * env, 0.0, -8.0 * env),
        fa_l_extra=34.0 * env,
        fa_r_extra=34.0 * env,
        hand_l_extra=-16.0 * env,
        hand_r_extra=-16.0 * env,
    )
    hips_pb = arm_obj.pose.bones["Hips"]
    hips_pb.rotation_euler.y = math.radians(10.0 * wag * env)
    hips_pb.rotation_euler.z = math.radians(6.0 * wag * env)
    blink = 0.85 * math.exp(-((u - 0.50) / 0.08) ** 2)
    set_chest_eyes(arm_obj, 0.0, 0.0)
    set_dog_eyes(arm_obj, 1.0, blink)
    return 0.0, 0.0


def _pose_to_car(arm_obj, u):
    # Crouch -> fold body into low-slung car stance -> deploy front wheels -> steer check & eye transfer!
    fold = _smoothstep((u - 0.06) / 0.60)
    deploy = _smoothstep((u - 0.34) / 0.44)
    settle = math.sin(math.pi * max(0.0, (u - 0.78) / 0.16)) * -2.8
    steer = 18.0 * math.sin(2.0 * math.pi * max(0.0, min(1.0, (u - 0.80) / 0.18)))

    _apply_car_stance_pose(
        arm_obj,
        fold=fold,
        deploy=deploy,
        torso_rx_extra=settle,
        head_rx_extra=-3.0 * settle,
        steer_l_deg=steer,
        steer_r_deg=steer,
        rear_spin_l=48.0 * fold,
        rear_spin_r=48.0 * fold,
        front_spin_l=48.0 * WHEEL_RATIO_R_TO_F * deploy,
        front_spin_r=48.0 * WHEEL_RATIO_R_TO_F * deploy,
    )
    # 0.3s cyan eye transfer across u in [0.50, 0.70]
    if u < 0.50:
        set_chest_eyes(arm_obj, 1.0, 0.0)
        set_dog_eyes(arm_obj, 0.0, 0.0)
    elif u < 0.70:
        t = (u - 0.50) / 0.20
        set_chest_eyes(arm_obj, 1.0 - t, 0.0)
        set_dog_eyes(arm_obj, t, 0.0)
    else:
        blink = math.exp(-((u - 0.90) / 0.03) ** 2)
        set_chest_eyes(arm_obj, 0.0, 0.0)
        set_dog_eyes(arm_obj, 1.0, blink)
    return 0.0, 0.0


def _pose_car_to_biped(arm_obj, u):
    # Retract front wheels onto gauntlets -> rise upright -> reverse eye transfer -> blink settle!
    deploy = 1.0 - _smoothstep((u - 0.06) / 0.40)
    fold = 1.0 - _smoothstep((u - 0.22) / 0.62)
    settle = math.sin(math.pi * max(0.0, (u - 0.84) / 0.16)) * -2.2

    _apply_car_stance_pose(
        arm_obj,
        fold=fold,
        deploy=deploy,
        torso_rx_extra=settle,
        rear_spin_l=-48.0 * (1.0 - fold),
        rear_spin_r=-48.0 * (1.0 - fold),
    )
    if u < 0.30:
        set_dog_eyes(arm_obj, 1.0, 0.0)
        set_chest_eyes(arm_obj, 0.0, 0.0)
    elif u < 0.50:
        t = (u - 0.30) / 0.20
        set_dog_eyes(arm_obj, 1.0 - t, 0.0)
        set_chest_eyes(arm_obj, t, 0.0)
    else:
        blink = math.exp(-((u - 0.90) / 0.03) ** 2)
        set_dog_eyes(arm_obj, 0.0, 0.0)
        set_chest_eyes(arm_obj, 1.0, blink)
    return 0.0, 0.0


def _lerp_dog_car(arm_obj, t, deploy, arm_lift=0.0, steer=0.0, torso_extra=0.0):
    d, c = DOG_STANCE, CAR_STANCE
    def lv(k):
        return d[k] * (1.0 - t) + c[k] * t

    set_rot(arm_obj, "Hips", rx=lv("hips_rx"))
    set_rot(arm_obj, "Torso", rx=lv("torso_rx") + torso_extra)
    set_rot(arm_obj, "HeadPod", rx=lv("head_rx") - 2.0 * torso_extra)
    set_rot(arm_obj, "LeftHip", rx=lv("hip_rx"))
    set_rot(arm_obj, "RightHip", rx=lv("hip_rx"))
    set_rot(arm_obj, "LeftKnee", rx=lv("knee_rx"))
    set_rot(arm_obj, "RightKnee", rx=lv("knee_rx"))

    l_arm = lv("arm_rx") + arm_lift
    l_fa = lv("fa_rx")
    set_rot(arm_obj, "LeftArm", rx=l_arm, rz=+lv("arm_rz"))
    set_rot(arm_obj, "RightArm", rx=l_arm, rz=-lv("arm_rz"))
    set_rot(arm_obj, "LeftForeArm", rx=l_fa)
    set_rot(arm_obj, "RightForeArm", rx=l_fa)

    # Paw stays flat in dog stance, tucks smoothly under forearm as front wheel deploys
    dog_hand = (d["hips_rx"] + d["torso_rx"]) - d["arm_rx"] - d["fa_rx"]
    hand_rx = dog_hand * (1.0 - deploy) + c["hand_rx"] * deploy
    set_rot(arm_obj, "LeftHand", rx=hand_rx)
    set_rot(arm_obj, "RightHand", rx=hand_rx)

    set_rot(arm_obj, "LeftFrontWheelDeploy", rx=c["deploy_rx"] * deploy)
    set_rot(arm_obj, "RightFrontWheelDeploy", rx=c["deploy_rx"] * deploy)
    align_front_wheel_upright(arm_obj, "Left", steer_deg=steer, blend=deploy)
    align_front_wheel_upright(arm_obj, "Right", steer_deg=steer, blend=deploy)

    # HeadPod eyes stay continuously lit across Dog <-> Car morph!
    set_chest_eyes(arm_obj, 0.0, 0.0)
    set_dog_eyes(arm_obj, 1.0, 0.0)


def _pose_dog_to_car(arm_obj, u):
    t = _smoothstep(u)
    deploy = _smoothstep((u - 0.14) / 0.56)
    arm_lift = -10.0 * math.sin(math.pi * _smoothstep((u - 0.12) / 0.58))
    settle = math.sin(math.pi * max(0.0, (u - 0.72) / 0.24)) * -2.6
    steer = 14.0 * math.sin(2.0 * math.pi * max(0.0, min(1.0, (u - 0.74) / 0.24)))
    _lerp_dog_car(arm_obj, t, deploy, arm_lift=arm_lift, steer=steer, torso_extra=settle)
    return 0.0, 0.0


def _pose_car_to_dog(arm_obj, u):
    t = 1.0 - _smoothstep(u)
    deploy = 1.0 - _smoothstep((u - 0.08) / 0.52)
    arm_lift = -10.0 * math.sin(math.pi * _smoothstep((u - 0.08) / 0.54))
    settle = math.sin(math.pi * max(0.0, (u - 0.78) / 0.22)) * -2.0
    _lerp_dog_car(arm_obj, t, deploy, arm_lift=arm_lift, steer=0.0, torso_extra=settle)
    return 0.0, 0.0


def _pose_car_idle(arm_obj, u):
    # Low-slung 4-wheel stance with subtle engine-idle breathing + steering self-test (+22/-22/0)!
    w = 2.0 * math.pi * u
    breath = math.sin(2.0 * w)
    # Steering self-test across u in [0.16, 0.72]
    if 0.16 <= u <= 0.72:
        st = (u - 0.16) / 0.56
        steer = 22.0 * math.sin(2.0 * math.pi * st)
    else:
        steer = 0.0
    roll = -steer * 0.10

    _apply_car_stance_pose(
        arm_obj,
        fold=1.0,
        deploy=1.0,
        torso_rx_extra=1.1 * breath,
        torso_rz=roll,
        head_rx_extra=-1.6 * breath,
        head_ry=12.0 * math.sin(w) + steer * 0.35,
        hip_extra=1.2 * breath,
        knee_extra=-2.0 * breath,
        steer_l_deg=steer,
        steer_r_deg=steer,
    )
    blink = max(
        math.exp(-((u - 0.42) / 0.025) ** 2),
        math.exp(-((u - 0.84) / 0.025) ** 2),
    )
    set_chest_eyes(arm_obj, 0.0, 0.0)
    set_dog_eyes(arm_obj, 1.0, blink)
    return 0.0, 0.0


def _pose_car_cruise(arm_obj, u):
    # High-speed synchronized 4-wheel rolling with road-ripple suspension micro-bounce!
    w = 2.0 * math.pi * u
    ripple = math.sin(2.0 * w)
    rear_spin = 720.0 * u
    front_spin = rear_spin * WHEEL_RATIO_R_TO_F

    _apply_car_stance_pose(
        arm_obj,
        fold=1.0,
        deploy=1.0,
        torso_rx_extra=1.8 + 1.4 * ripple,
        head_rx_extra=-6.0 - 1.5 * ripple,
        hip_extra=1.8 * ripple,
        knee_extra=-2.8 * ripple,
        rear_spin_l=rear_spin,
        rear_spin_r=rear_spin,
        front_spin_l=front_spin,
        front_spin_r=front_spin,
    )
    set_chest_eyes(arm_obj, 0.0, 0.0)
    set_dog_eyes(arm_obj, 1.0, 0.0)
    return 0.0, 0.0


def _pose_car_drift(arm_obj, u):
    # Sharp entry turn-in -> blazing 360° fishtail burnout drift -> crisp snap-straight exit!
    if u < 0.18:
        t = _smoothstep(u / 0.18)
        yaw = -18.0 * t
        steer = 24.0 * t
        roll = 6.5 * t
        squat = 1.0 * t
        burn_t = 0.12 * t
    elif u < 0.78:
        t = _smoothstep((u - 0.18) / 0.60)
        yaw = -18.0 + 378.0 * t
        steer = -24.0 * math.sin(math.pi * min(1.0, t * 1.12))
        roll = -9.0 * math.sin(math.pi * t)
        squat = 1.0 - 0.25 * math.sin(math.pi * t)
        burn_t = 0.12 + 0.82 * t
    else:
        t = _smoothstep((u - 0.78) / 0.22)
        yaw = 360.0
        steer = 6.0 * math.sin(math.pi * t)
        roll = 3.0 * math.sin(math.pi * t) * (1.0 - t)
        squat = 0.75 * (1.0 - t)
        burn_t = 0.94 + 0.06 * t

    rear_spin = 1080.0 * burn_t
    front_spin = 720.0 * burn_t * WHEEL_RATIO_R_TO_F

    _apply_car_stance_pose(
        arm_obj,
        fold=1.0,
        deploy=1.0,
        hips_ry=yaw,
        hips_rz=roll * 0.45,
        torso_rx_extra=4.0 * squat,
        torso_rz=roll * 0.65,
        head_rx_extra=-6.0 * squat,
        head_ry=-steer * 0.7,
        hip_extra=5.0 * squat,
        knee_extra=-8.0 * squat,
        steer_l_deg=steer,
        steer_r_deg=steer,
        rear_spin_l=rear_spin,
        rear_spin_r=rear_spin,
        front_spin_l=front_spin,
        front_spin_r=front_spin,
    )
    set_chest_eyes(arm_obj, 0.0, 0.0)
    set_dog_eyes(arm_obj, 1.0, 0.25 * math.sin(math.pi * max(0.0, min(1.0, (u - 0.18) / 0.60))))
    return 0.0, 0.0


def bake_animations(arm_obj):
    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()
    arm_obj.animation_data.use_nla = False

    scene = bpy.context.scene
    scene.render.fps = 30
    ground_wheels = ("Wheel_Tire_Left", "Wheel_Tire_Right")
    ground_all = ("Wheel_Tire_Left", "Wheel_Tire_Right", "Hand_PawPad_Left", "Hand_PawPad_Right")
    ground_car = ("Wheel_Tire_Left", "Wheel_Tire_Right", "FrontWheel_Tire_Left", "FrontWheel_Tire_Right")
    ground_all_6 = (
        "Wheel_Tire_Left", "Wheel_Tire_Right",
        "FrontWheel_Tire_Left", "FrontWheel_Tire_Right",
        "Hand_PawPad_Left", "Hand_PawPad_Right",
    )
    ground_dog_sit = ("Wheel_Tire_Left", "Wheel_Tire_Right", "Hand_PawPad_Left")

    clip_specs = [
        ("Idle", 120, _pose_idle, ground_wheels),
        ("SpinDrift", 105, _pose_spin_drift, ground_wheels),
        ("OrbToss", 120, _pose_orb_toss, ground_wheels),
        ("WaveSmile", 90, _pose_wave_smile, ground_wheels),
        ("WheelHop", 60, _pose_wheel_hop, ground_wheels),
        ("SaluteBow", 96, _pose_salute_bow, ground_wheels),
        ("DuoShow", 720, _pose_duo_show, ground_wheels),
        ("ToDog", 66, _pose_to_dog, ground_all),
        ("DogIdle", 120, _pose_dog_idle, ground_all),
        ("DogTrot", 36, _pose_dog_trot, ground_all),
        ("DogSitShake", 105, _pose_dog_sit_shake, ground_dog_sit),
        ("DogPlayBow", 96, _pose_dog_play_bow, ground_all),
        ("ToBiped", 66, _pose_to_biped, ground_all),
        ("ToCar", 72, _pose_to_car, ground_all_6),
        ("CarToBiped", 72, _pose_car_to_biped, ground_all_6),
        ("DogToCar", 54, _pose_dog_to_car, ground_all_6),
        ("CarToDog", 54, _pose_car_to_dog, ground_all_6),
        ("CarIdle", 120, _pose_car_idle, ground_car),
        ("CarCruise", 36, _pose_car_cruise, ground_car),
        ("CarDrift", 96, _pose_car_drift, ground_car),
    ]

    for clip_name, n_frames, pose_fn, g_meshes in clip_specs:
        action = bpy.data.actions.new(name=clip_name)
        action.use_fake_user = True
        arm_obj.animation_data.action = action
        reset_pose(arm_obj)

        for fi in range(n_frames + 1):
            frame = 1 + fi
            u = float(fi) / float(n_frames)
            scene.frame_set(frame)
            reset_pose(arm_obj)
            lift, dx = pose_fn(arm_obj, u)
            bpy.context.view_layer.update()

            min_z = compute_lowest_z(g_meshes)
            hips = arm_obj.pose.bones["Hips"]
            hips_inv_rot = hips.bone.matrix_local.to_3x3().inverted()
            hips.location = hips_inv_rot @ Vector((dx, 0.0, -min_z + lift))
            bpy.context.view_layer.update()

            hips.keyframe_insert(data_path="location", frame=frame)
            for pb in arm_obj.pose.bones:
                pb.keyframe_insert(data_path="rotation_euler", frame=frame)
                if pb.name in ("EyeL", "EyeR", "DogEyeL", "DogEyeR"):
                    pb.keyframe_insert(data_path="scale", frame=frame)

        track = arm_obj.animation_data.nla_tracks.new()
        track.name = clip_name
        strip = track.strips.new(name=clip_name, start=1, action=action)
        strip.mute = False
        track.mute = False
        arm_obj.animation_data.action = None
        print(f"  [Anim] Baked '{clip_name}' ({n_frames} frames @ 30fps, NLA active).")

    reset_pose(arm_obj)
    scene.frame_set(1)


def inspect_glb_animations(glb_path):
    with open(glb_path, "rb") as f:
        magic, _, _ = struct.unpack("<III", f.read(12))
        assert magic == 0x46546C67
        chunk_len, chunk_type = struct.unpack("<II", f.read(8))
        assert chunk_type == 0x4E4F534A
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))
    accessors = gltf.get("accessors", [])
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


# ---------------------------------------------------------------------------
# Verification Renders & 3-View Silhouette Overlay vs Turnaround
# ---------------------------------------------------------------------------

def render_and_verify(arm_obj):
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
    bg.inputs[0].default_value = (0.58, 0.62, 0.67, 1.0)
    bg.inputs[1].default_value = 1.05

    center = Vector((0.0, 0.0, ORTHO_Z_CENTER))

    def add_area(name, loc, energy, color, size=4.2):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.color = color
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (center - lo.location).to_track_quat("-Z", "Y").to_euler()
        return lo

    add_area("Key", (3.2, -3.8, 3.2), 210, (1.0, 0.99, 0.98))
    add_area("Fill", (-3.8, -2.2, 2.0), 165, (0.94, 0.97, 1.0))
    add_area("Rim", (0.2, 3.8, 2.8), 195, (1.0, 1.0, 1.0))

    cam_data = bpy.data.cameras.new("VerifyCam")
    cam = bpy.data.objects.new("VerifyCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    # 1. Orthographic Front / Side / Back
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = ORTHO_SCALE
    ortho_paths = {}
    for vname, loc in (
        ("front", (0.0, -3.8, ORTHO_Z_CENTER)),
        ("side", (-3.8, 0.0, ORTHO_Z_CENTER)),
        ("back", (0.0, 3.8, ORTHO_Z_CENTER)),
    ):
        cam.location = loc
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
        p = os.path.join(VERIFY_DIR, f"wheeled_{vname}.png")
        scene.render.filepath = p
        bpy.ops.render.render(write_still=True)
        ortho_paths[vname] = p

    # 2. Auto Silhouette Overlay vs robot_wheeled_turnaround.jpg
    ref_img = bpy.data.images.load(REF_PATH)
    rw, rh = ref_img.size[0], ref_img.size[1]
    rbuf = np.empty(rw * rh * 4, dtype=np.float32)
    ref_img.pixels.foreach_get(rbuf)
    ref_pix = rbuf.reshape((rh, rw, 4))[..., :3]
    bg_ref = np.median(ref_pix[-25:, :25], axis=(0, 1))
    ref_fg = np.linalg.norm(ref_pix - bg_ref[None, None, :], axis=2) > 0.045

    tile = 420
    sheet = np.full((tile * 3, tile * 3, 4), 1.0, dtype=np.float32)
    z_min_win = ORTHO_Z_CENTER - ORTHO_SCALE * 0.5
    z_max_win = ORTHO_Z_CENTER + ORTHO_SCALE * 0.5

    for col, vname in enumerate(("front", "side", "back")):
        bx0 = col * (rw // 3)
        bx1 = (col + 1) * (rw // 3) if col < 2 else rw
        sub_fg = ref_fg[:, bx0:bx1]
        ys, xs = np.where(sub_fg)
        y_lo, y_hi = int(ys.min()), int(ys.max())
        cx_ref = bx0 + 0.5 * (float(xs.min()) + float(xs.max()))
        m_per_px = TARGET_HEIGHT / max(float(y_hi - y_lo), 1.0)

        xs_w = np.linspace(-ORTHO_SCALE * 0.5, ORTHO_SCALE * 0.5, tile)
        zs_w = np.linspace(z_min_win, z_max_win, tile)
        ix_raw = np.round(cx_ref + xs_w / m_per_px).astype(np.int32)
        valid_x = (ix_raw >= bx0) & (ix_raw < bx1)
        ix = np.clip(ix_raw, bx0, bx1 - 1)
        iy = np.clip(np.round(y_lo + zs_w / m_per_px).astype(np.int32), 0, rh - 1)
        ref_crop = np.where(valid_x[None, :, None], ref_pix[iy[:, None], ix[None, :]], bg_ref[None, None, :])
        ref_mask = np.where(valid_x[None, :], ref_fg[iy[:, None], ix[None, :]], False)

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

        inter = float(np.logical_and(ref_mask, ren_mask).sum())
        union = float(np.logical_or(ref_mask, ren_mask).sum())
        print(f"  [Overlay IoU] {vname.upper()}: {(inter / max(union, 1.0)) * 100:.1f}%")

        ov = np.full((tile, tile, 3), 0.14, dtype=np.float32)
        ov[np.logical_and(ref_mask, ren_mask)] = (0.85, 0.88, 0.90)
        ov[np.logical_and(ref_mask, ~ren_mask)] = (0.12, 0.68, 0.98)
        ov[np.logical_and(~ref_mask, ren_mask)] = (0.98, 0.36, 0.16)
        ov = ov * 0.72 + (ref_crop * 0.5 + ren_crop * 0.5) * 0.28

        c0 = col * tile
        sheet[tile * 2:tile * 3, c0:c0 + tile, :3] = ref_crop
        sheet[tile:tile * 2, c0:c0 + tile, :3] = ren_crop
        sheet[0:tile, c0:c0 + tile, :3] = ov

    ov_path = os.path.join(VERIFY_DIR, "overlay_wheeled_3view.png")
    im = bpy.data.images.new("WheeledOverlay", width=tile * 3, height=tile * 3, alpha=False)
    im.colorspace_settings.name = "sRGB"
    im.pixels.foreach_set(np.clip(sheet, 0.0, 1.0).ravel())
    im.filepath_raw = ov_path
    im.file_format = "PNG"
    im.save()
    print(f"  [Overlay] Saved {ov_path}")

    # 3. 2x2 Poses Contact Sheet (Rest 3/4, SpinDrift, OrbToss, WaveSmile)
    cam_data.type = "PERSP"
    cam_data.lens = 50
    ptile = 540
    scene.render.resolution_x = ptile
    scene.render.resolution_y = ptile
    psheet = np.full((ptile * 2, ptile * 2, 4), 1.0, dtype=np.float32)

    bpy.ops.mesh.primitive_plane_add(size=4.5, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    fmat = bpy.data.materials.new("TempWFloor")
    fmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.36, 0.40, 0.46, 1.0)
    floor.data.materials.append(fmat)

    poses = [
        ("Rest_3q", lambda a, u: (set_blink(a, 0.0) or (0.0, 0.0)), 0.0, (2.05, -2.55, 1.05), Vector((0.0, 0.0, 0.84))),
        ("SpinDrift", _pose_spin_drift, 0.38, (2.05, -2.55, 1.05), Vector((0.0, 0.0, 0.82))),
        ("OrbToss", _pose_orb_toss, 0.62, (-1.45, -2.55, 1.15), Vector((0.0, 0.0, 0.96))),
        ("WaveSmile", _pose_wave_smile, 0.45, (1.55, -2.65, 1.18), Vector((0.0, 0.0, 0.98))),
    ]
    for idx, (pname, fn, u, loc, aim) in enumerate(poses):
        reset_pose(arm_obj)
        lift, dx = fn(arm_obj, u)
        bpy.context.view_layer.update()
        min_z = compute_lowest_z(("Wheel_Tire_Left", "Wheel_Tire_Right"))
        hips = arm_obj.pose.bones["Hips"]
        hips.location = hips.bone.matrix_local.to_3x3().inverted() @ Vector((dx, 0.0, -min_z + lift))
        bpy.context.view_layer.update()
        cam.location = loc
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        tmp_p = os.path.join(VERIFY_DIR, f"_w_{pname}.png")
        scene.render.filepath = tmp_p
        bpy.ops.render.render(write_still=True)
        wimg = bpy.data.images.load(tmp_p)
        buf = np.empty(ptile * ptile * 4, dtype=np.float32)
        wimg.pixels.foreach_get(buf)
        row = 1 if idx < 2 else 0
        col = idx % 2
        psheet[row * ptile:(row + 1) * ptile, col * ptile:(col + 1) * ptile, :] = buf.reshape((ptile, ptile, 4))
        bpy.data.images.remove(wimg)

    p_out = os.path.join(VERIFY_DIR, "wheeled_poses_sheet.png")
    pim = bpy.data.images.new("WheeledPoses", width=ptile * 2, height=ptile * 2, alpha=False)
    pim.colorspace_settings.name = "sRGB"
    pim.pixels.foreach_set(np.clip(psheet, 0.0, 1.0).ravel())
    pim.filepath_raw = p_out
    pim.file_format = "PNG"
    pim.save()
    print(f"  [PosesSheet] Saved {p_out}")

    # 4. 2x2 Dog-Morph Verification Sheet (ToDog mid-fold, DogIdle 3/4, DogIdle exact Side, DogTrot mid-stride)
    dsheet = np.full((ptile * 2, ptile * 2, 4), 1.0, dtype=np.float32)
    dog_poses = [
        ("ToDog_Mid", _pose_to_dog, 0.48, (1.85, -2.05, 0.88), Vector((0.0, -0.22, 0.62))),
        ("DogIdle_3q", _pose_dog_idle, 0.25, (1.72, -1.95, 0.72), Vector((0.0, -0.28, 0.42))),
        ("DogIdle_Side", _pose_dog_idle, 0.0, (-2.35, -0.28, 0.46), Vector((0.0, -0.28, 0.40))),
        ("DogTrot_Mid", _pose_dog_trot, 0.25, (1.72, -1.95, 0.72), Vector((0.0, -0.28, 0.42))),
    ]
    ground_all = ("Wheel_Tire_Left", "Wheel_Tire_Right", "Hand_PawPad_Left", "Hand_PawPad_Right")
    for idx, (pname, fn, u, loc, aim) in enumerate(dog_poses):
        reset_pose(arm_obj)
        lift, dx = fn(arm_obj, u)
        bpy.context.view_layer.update()
        min_z = compute_lowest_z(ground_all)
        hips = arm_obj.pose.bones["Hips"]
        hips.location = hips.bone.matrix_local.to_3x3().inverted() @ Vector((dx, 0.0, -min_z + lift))
        bpy.context.view_layer.update()
        cam.location = loc
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        tmp_p = os.path.join(VERIFY_DIR, f"_d_{pname}.png")
        scene.render.filepath = tmp_p
        bpy.ops.render.render(write_still=True)
        dimg = bpy.data.images.load(tmp_p)
        buf = np.empty(ptile * ptile * 4, dtype=np.float32)
        dimg.pixels.foreach_get(buf)
        row = 1 if idx < 2 else 0
        col = idx % 2
        dsheet[row * ptile:(row + 1) * ptile, col * ptile:(col + 1) * ptile, :] = buf.reshape((ptile, ptile, 4))
        bpy.data.images.remove(dimg)

    d_out = os.path.join(VERIFY_DIR, "wheeled_dog_morph_sheet.png")
    dim = bpy.data.images.new("WheeledDogMorph", width=ptile * 2, height=ptile * 2, alpha=False)
    dim.colorspace_settings.name = "sRGB"
    dim.pixels.foreach_set(np.clip(dsheet, 0.0, 1.0).ravel())
    dim.filepath_raw = d_out
    dim.file_format = "PNG"
    dim.save()
    print(f"  [DogMorphSheet] Saved {d_out}")

    # 5. 2x2 Car-Morph Verification Sheet (ToCar_Mid, CarIdle_3q steered, CarIdle_Side, CarDrift_Mid)
    csheet = np.full((ptile * 2, ptile * 2, 4), 1.0, dtype=np.float32)
    ground_car = ("Wheel_Tire_Left", "Wheel_Tire_Right", "FrontWheel_Tire_Left", "FrontWheel_Tire_Right")
    ground_all_6 = ground_all + ("FrontWheel_Tire_Left", "FrontWheel_Tire_Right")
    car_poses = [
        ("ToCar_Mid", _pose_to_car, 0.55, (1.95, -2.15, 0.90), Vector((0.0, -0.22, 0.54)), ground_all_6),
        ("CarIdle_3q", _pose_car_idle, 0.30, (1.68, -1.92, 0.68), Vector((0.0, -0.26, 0.36)), ground_car),
        ("CarIdle_Side", _pose_car_idle, 0.0, (-2.35, -0.28, 0.42), Vector((0.0, -0.28, 0.34)), ground_car),
        ("CarDrift_Mid", _pose_car_drift, 0.42, (2.25, -2.55, 0.88), Vector((0.0, -0.08, 0.34)), ground_car),
    ]
    for idx, (pname, fn, u, loc, aim, gset) in enumerate(car_poses):
        reset_pose(arm_obj)
        lift, dx = fn(arm_obj, u)
        bpy.context.view_layer.update()
        min_z = compute_lowest_z(gset)
        hips = arm_obj.pose.bones["Hips"]
        hips.location = hips.bone.matrix_local.to_3x3().inverted() @ Vector((dx, 0.0, -min_z + lift))
        bpy.context.view_layer.update()
        cam.location = loc
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        tmp_p = os.path.join(VERIFY_DIR, f"_c_{pname}.png")
        scene.render.filepath = tmp_p
        bpy.ops.render.render(write_still=True)
        cimg = bpy.data.images.load(tmp_p)
        buf = np.empty(ptile * ptile * 4, dtype=np.float32)
        cimg.pixels.foreach_get(buf)
        row = 1 if idx < 2 else 0
        col = idx % 2
        csheet[row * ptile:(row + 1) * ptile, col * ptile:(col + 1) * ptile, :] = buf.reshape((ptile, ptile, 4))
        bpy.data.images.remove(cimg)

    c_out = os.path.join(VERIFY_DIR, "wheeled_car_morph_sheet.png")
    cim = bpy.data.images.new("WheeledCarMorph", width=ptile * 2, height=ptile * 2, alpha=False)
    cim.colorspace_settings.name = "sRGB"
    cim.pixels.foreach_set(np.clip(csheet, 0.0, 1.0).ravel())
    cim.filepath_raw = c_out
    cim.file_format = "PNG"
    cim.save()
    print(f"  [CarMorphSheet] Saved {c_out}")

    # 6. 2x2 New Motions Sheet (WheelHop_Apex, SaluteBow_Mid, DogSitShake_Mid, DogPlayBow_Mid)
    nsheet = np.full((ptile * 2, ptile * 2, 4), 1.0, dtype=np.float32)
    ground_wheels = ("Wheel_Tire_Left", "Wheel_Tire_Right")
    ground_dog_sit = ("Wheel_Tire_Left", "Wheel_Tire_Right", "Hand_PawPad_Left")
    new_poses = [
        ("WheelHop_Apex", _pose_wheel_hop, 0.44, (2.05, -2.65, 1.15), Vector((0.0, 0.0, 0.96)), ground_wheels),
        ("SaluteBow_Mid", _pose_salute_bow, 0.68, (1.55, -2.55, 1.16), Vector((0.0, 0.0, 0.96)), ground_wheels),
        ("DogSitShake_Mid", _pose_dog_sit_shake, 0.48, (1.72, -1.95, 0.78), Vector((0.0, -0.22, 0.48)), ground_dog_sit),
        ("DogPlayBow_Mid", _pose_dog_play_bow, 0.48, (1.75, -1.95, 0.70), Vector((0.0, -0.26, 0.38)), ground_all),
    ]
    for idx, (pname, fn, u, loc, aim, gset) in enumerate(new_poses):
        reset_pose(arm_obj)
        lift, dx = fn(arm_obj, u)
        bpy.context.view_layer.update()
        min_z = compute_lowest_z(gset)
        hips = arm_obj.pose.bones["Hips"]
        hips.location = hips.bone.matrix_local.to_3x3().inverted() @ Vector((dx, 0.0, -min_z + lift))
        bpy.context.view_layer.update()
        cam.location = loc
        cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
        tmp_p = os.path.join(VERIFY_DIR, f"_n_{pname}.png")
        scene.render.filepath = tmp_p
        bpy.ops.render.render(write_still=True)
        nimg = bpy.data.images.load(tmp_p)
        buf = np.empty(ptile * ptile * 4, dtype=np.float32)
        nimg.pixels.foreach_get(buf)
        row = 1 if idx < 2 else 0
        col = idx % 2
        nsheet[row * ptile:(row + 1) * ptile, col * ptile:(col + 1) * ptile, :] = buf.reshape((ptile, ptile, 4))
        bpy.data.images.remove(nimg)

    n_out = os.path.join(VERIFY_DIR, "wheeled_new_motions_sheet.png")
    nim = bpy.data.images.new("WheeledNewMotions", width=ptile * 2, height=ptile * 2, alpha=False)
    nim.colorspace_settings.name = "sRGB"
    nim.pixels.foreach_set(np.clip(nsheet, 0.0, 1.0).ravel())
    nim.filepath_raw = n_out
    nim.file_format = "PNG"
    nim.save()
    print(f"  [NewMotionsSheet] Saved {n_out}")

    bpy.data.objects.remove(floor, do_unlink=True)
    reset_pose(arm_obj)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-draco", action="store_true")
    parser.add_argument("--skip-renders", action="store_true")
    args = parser.parse_args(argv)

    print("\n========== Building Baseline-Aligned CAD Wheeled Robot ('元仔') ==========")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = make_materials()

    eye_centers, dog_eye_centers = build_torso_and_pod(mats)
    build_arms(mats)
    build_waist_pelvis_legs_wheels(mats)

    n_objs = len([o for o in bpy.data.objects if o.type == "MESH"])
    print(f"  [Assembly] Built {n_objs} independent CAD parts for 元仔 (0 AI triangles, 0 textures).")

    apply_all_mesh_modifiers()
    arm_obj = build_wheeled_armature(eye_centers, dog_eye_centers)
    attach_meshes_to_armature(arm_obj)
    verify_axes(arm_obj)
    calibrate_dog_stance_angles(arm_obj)
    calibrate_car_stance_angles(arm_obj)
    bake_animations(arm_obj)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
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
        arm_obj.animation_data.use_nla = False
        arm_obj.animation_data.action = None
        reset_pose(arm_obj)
        render_and_verify(arm_obj)
    print("WHEELED_DONE")


if __name__ == "__main__":
    main()
