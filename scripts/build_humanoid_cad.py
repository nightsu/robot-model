"""
Pure Mathematical Hard-Surface / Multi-Part CAD Assembly for Left Humanoid Robot (Iteration 2)
Key upgrades from Iteration 1 inspection:
  1. Fierce inward-angled cyan almond eyes tucked flush onto curved visor glass (flipped tilt sign!)
  2. Clean white deltoid shoulder caps with ZERO dark clipping sliver
  3. Seamless outer hip titanium discs (removed duplicate protruding HipJoint puck)
  4. Athletic, flatter-fronted sculpted pelvis + wider 3-rib waist (eliminated wasp-waist / bowl look)
  5. Sleeker oval helmet proportions + smoother cuff termination around elbows/knees
"""

import os
import math
import bpy
import bmesh
from mathutils import Vector

PROJECT_DIR = "/Users/ethan/Documents/CodeHub/github/robot-model"
OUT_PATH = os.path.join(PROJECT_DIR, "public", "models", "robot_humanoid.glb")
VERIFY_DIR = "/Users/ethan/.gemini/antigravity/brain/a3664bde-1695-4d65-9b87-18c70195fd44/verify_cad_humanoid"


CHEST_PROFILE = [
    # (z, rx, ry_front, ry_back, p, y_off)
    (1.135, 0.130, 0.098, 0.098, 2.7, 0.012),
    (1.175, 0.146, 0.114, 0.112, 2.9, 0.012),
    (1.230, 0.162, 0.128, 0.126, 3.1, 0.014),
    (1.300, 0.174, 0.136, 0.134, 3.2, 0.018),
    (1.365, 0.176, 0.128, 0.128, 3.1, 0.022),
    (1.415, 0.160, 0.106, 0.108, 2.8, 0.026),
    (1.450, 0.124, 0.082, 0.084, 2.5, 0.026),
    (1.468, 0.082, 0.056, 0.056, 2.3, 0.024),
]


def sample_chest_params(z):
    if z <= CHEST_PROFILE[0][0]:
        return CHEST_PROFILE[0][1:]
    if z >= CHEST_PROFILE[-1][0]:
        return CHEST_PROFILE[-1][1:]
    for i in range(len(CHEST_PROFILE) - 1):
        z0, z1 = CHEST_PROFILE[i][0], CHEST_PROFILE[i + 1][0]
        if z0 <= z <= z1:
            t = (z - z0) / (z1 - z0)
            p0, p1 = CHEST_PROFILE[i][1:], CHEST_PROFILE[i + 1][1:]
            return tuple(a + (b - a) * t for a, b in zip(p0, p1))
    return CHEST_PROFILE[-1][1:]


def chest_surface_y(x, z, side="front"):
    rx, ryf, ryb, p, yoff = sample_chest_params(z)
    ry = ryf if side == "front" else ryb
    ratio = min(0.995, abs(x) / max(rx, 1e-5))
    term = max(0.0, 1.0 - ratio ** p)
    dy = (term ** (1.0 / p)) * ry
    return yoff - dy if side == "front" else yoff + dy


def make_materials():
    mats = {}

    def new_bsdf(name, color, roughness, metallic=0.0, coat=0.0, coat_r=0.04, emit=None, emit_s=0.0):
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
    new_bsdf("Mat_TitaniumCap", (0.26, 0.28, 0.31), roughness=0.38, metallic=0.72, coat=0.0)
    new_bsdf("Mat_AnodizedGunmetal", (0.055, 0.062, 0.075), roughness=0.36, metallic=0.78, coat=0.0)
    new_bsdf("Mat_MatteRubber", (0.018, 0.020, 0.024), roughness=0.86, metallic=0.02, coat=0.0)
    new_bsdf("Mat_VisorGlass", (0.004, 0.006, 0.011), roughness=0.04, metallic=0.10, coat=1.0, coat_r=0.03)
    new_bsdf(
        "Mat_CyanLED",
        (0.28, 0.92, 1.0),
        roughness=0.10,
        metallic=0.0,
        emit=(0.18, 0.90, 1.0),
        emit_s=3.2,
    )
    return mats


def finish_obj(bm, name, mat, smooth=True, subsurf=0, bevel_w=0.0, bevel_seg=3):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        mesh.update()

    if bevel_w > 0.0:
        bev = obj.modifiers.new("Bevel", "BEVEL")
        bev.width = bevel_w
        bev.segments = bevel_seg
        bev.limit_method = "ANGLE"
        bev.angle_limit = math.radians(34)
        bev.use_clamp_overlap = True

    if subsurf > 0:
        sub = obj.modifiers.new("Subsurf", "SUBSURF")
        sub.levels = subsurf
        sub.render_levels = subsurf

    return obj


def superellipse_ring(rx, ry, p=2.4, segs=48, cx=0.0, cy=0.0, cz=0.0, rx_back=None, ry_back=None):
    pts = []
    for i in range(segs):
        t = (i / segs) * 2.0 * math.pi
        ct, st = math.cos(t), math.sin(t)
        ax = abs(ct) ** (2.0 / p)
        ay = abs(st) ** (2.0 / p)
        use_rx = rx if (rx_back is None or st < 0) else rx_back
        use_ry = ry if (ry_back is None or st < 0) else ry_back
        pts.append(Vector((cx + math.copysign(ax * use_rx, ct), cy + math.copysign(ay * use_ry, st), cz)))
    return pts


def build_loft(rings, name, mat, cap_bottom=True, cap_top=True, subsurf=1):
    bm = bmesh.new()
    segs = len(rings[0])
    vert_rings = [[bm.verts.new(pt) for pt in ring] for ring in rings]

    for r in range(len(vert_rings) - 1):
        r0, r1 = vert_rings[r], vert_rings[r + 1]
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))

    if cap_bottom:
        c = sum(rings[0], Vector((0, 0, 0))) / segs
        vc = bm.verts.new(c)
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((vert_rings[0][ni], vert_rings[0][i], vc))

    if cap_top:
        c = sum(rings[-1], Vector((0, 0, 0))) / segs
        vc = bm.verts.new(c)
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((vert_rings[-1][i], vert_rings[-1][ni], vc))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finish_obj(bm, name, mat, smooth=True, subsurf=subsurf)


def build_curved_chest_panel(name, width, height, cz, side="front", corner_p=3.8, thickness=0.008, offset=0.0022, mat=None):
    bm = bmesh.new()
    segs_u, segs_v = 20, 20
    hw, hh = width * 0.5, height * 0.5
    front_grid, back_grid = [], []
    sgn = -1.0 if side == "front" else 1.0

    for iv in range(segs_v + 1):
        v_norm = (iv / segs_v) * 2.0 - 1.0
        z = cz + v_norm * hh
        max_x_frac = max(0.05, (1.0 - min(0.999, abs(v_norm) ** corner_p)) ** (1.0 / corner_p))
        row_f, row_b = [], []
        for iu in range(segs_u + 1):
            u_norm = (iu / segs_u) * 2.0 - 1.0
            x = u_norm * hw * max_x_frac
            is_edge = (iu == 0 or iu == segs_u or iv == 0 or iv == segs_v)
            surf_y = chest_surface_y(x, z, side=side)
            out_off = offset - (0.0014 if is_edge else 0.0)
            row_f.append(bm.verts.new((x, surf_y + sgn * out_off, z)))
            row_b.append(bm.verts.new((x, surf_y - sgn * thickness, z)))
        front_grid.append(row_f)
        back_grid.append(row_b)

    for iv in range(segs_v):
        for iu in range(segs_u):
            bm.faces.new((front_grid[iv][iu], front_grid[iv][iu + 1], front_grid[iv + 1][iu + 1], front_grid[iv + 1][iu]))
            bm.faces.new((back_grid[iv][iu + 1], back_grid[iv][iu], back_grid[iv + 1][iu], back_grid[iv + 1][iu + 1]))
    for iu in range(segs_u):
        bm.faces.new((back_grid[0][iu], back_grid[0][iu + 1], front_grid[0][iu + 1], front_grid[0][iu]))
        bm.faces.new((front_grid[segs_v][iu], front_grid[segs_v][iu + 1], back_grid[segs_v][iu + 1], back_grid[segs_v][iu]))
    for iv in range(segs_v):
        bm.faces.new((front_grid[iv][0], back_grid[iv][0], back_grid[iv + 1][0], front_grid[iv + 1][0]))
        bm.faces.new((back_grid[iv][segs_u], front_grid[iv][segs_u], front_grid[iv + 1][segs_u], back_grid[iv + 1][segs_u]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finish_obj(bm, name, mat, smooth=True, subsurf=1)


def build_cylinder(name, radius, depth, loc, rot=(0, 0, 0), segs=44, bevel_w=0.0035, bevel_seg=3, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=radius, depth=depth,
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = finish_obj(bm, name, mat, smooth=True, bevel_w=bevel_w, bevel_seg=bevel_seg)
    obj.location = loc
    obj.rotation_euler = rot
    return obj


def build_sphere(name, radius_xyz, loc, rot=(0, 0, 0), u_seg=36, v_seg=24, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u_seg, v_segments=v_seg, radius=1.0)
    rx, ry, rz = radius_xyz
    for v in bm.verts:
        v.co.x *= rx
        v.co.y *= ry
        v.co.z *= rz
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = finish_obj(bm, name, mat, smooth=True)
    obj.location = loc
    obj.rotation_euler = rot
    return obj


def build_pill_stadium(name, width, height, depth, loc, rot=(0, 0, 0), segs=28, bevel_w=0.005, mat=None):
    bm = bmesh.new()
    r = min(width, height) * 0.5
    hx = max(0.0, width - 2 * r) * 0.5
    hz = max(0.0, height - 2 * r) * 0.5
    contour = []
    q = max(4, segs // 4)
    corners = [
        (hx, hz, 0.0, math.pi * 0.5),
        (-hx, hz, math.pi * 0.5, math.pi),
        (-hx, -hz, math.pi, math.pi * 1.5),
        (hx, -hz, math.pi * 1.5, math.pi * 2.0),
    ]
    for cx, cz, a0, a1 in corners:
        for i in range(q):
            a = a0 + (a1 - a0) * (i / q)
            contour.append((cx + math.cos(a) * r, cz + math.sin(a) * r))
    front_v = [bm.verts.new((x, -depth * 0.5, z)) for x, z in contour]
    back_v = [bm.verts.new((x, depth * 0.5, z)) for x, z in contour]
    n = len(contour)
    for i in range(n):
        ni = (i + 1) % n
        bm.faces.new((front_v[i], front_v[ni], back_v[ni], back_v[i]))
    bm.faces.new(front_v)
    bm.faces.new(list(reversed(back_v)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = finish_obj(bm, name, mat, smooth=True, bevel_w=bevel_w, bevel_seg=3)
    obj.location = loc
    obj.rotation_euler = rot
    return obj


def build_profile_tube(points, radii_xy, segs=36, p=2.4, name="Tube", mat=None, subsurf=1, cap_ends=True):
    rings = []
    n = len(points)
    for idx in range(n):
        pt = Vector(points[idx])
        if idx == 0:
            tangent = (Vector(points[1]) - pt).normalized()
        elif idx == n - 1:
            tangent = (pt - Vector(points[-2])).normalized()
        else:
            tangent = (Vector(points[idx + 1]) - Vector(points[idx - 1])).normalized()
        ref_x = Vector((1, 0, 0))
        if abs(tangent.dot(ref_x)) > 0.9:
            ref_x = Vector((0, 1, 0))
        local_y = tangent.cross(ref_x).normalized()
        local_x = local_y.cross(tangent).normalized()

        rx, ry = radii_xy[idx]
        ring = []
        for s in range(segs):
            t = (s / segs) * 2.0 * math.pi
            ct, st = math.cos(t), math.sin(t)
            ux = math.copysign((abs(ct) ** (2.0 / p)) * rx, ct)
            uy = math.copysign((abs(st) ** (2.0 / p)) * ry, st)
            ring.append(pt + local_x * ux + local_y * uy)
        rings.append(ring)
    return build_loft(rings, name, mat, cap_bottom=cap_ends, cap_top=cap_ends, subsurf=subsurf)


def build_tangent_collar(name, p0, p1, t_frac, rx, ry, thickness, p=2.4, segs=36, mat=None):
    v0, v1 = Vector(p0), Vector(p1)
    pt = v0.lerp(v1, t_frac)
    tangent = (v1 - v0).normalized()
    ref_x = Vector((1, 0, 0))
    if abs(tangent.dot(ref_x)) > 0.9:
        ref_x = Vector((0, 1, 0))
    local_y = tangent.cross(ref_x).normalized()
    local_x = local_y.cross(tangent).normalized()
    rings = []
    for off in (-thickness * 0.5, thickness * 0.5):
        c = pt + tangent * off
        ring = []
        for s in range(segs):
            t = (s / segs) * 2.0 * math.pi
            ct, st = math.cos(t), math.sin(t)
            ux = math.copysign((abs(ct) ** (2.0 / p)) * rx, ct)
            uy = math.copysign((abs(st) ** (2.0 / p)) * ry, st)
            ring.append(c + local_x * ux + local_y * uy)
        rings.append(ring)
    return build_loft(rings, name, mat, cap_bottom=True, cap_top=True, subsurf=1)


def add_titanium_joint(name, radius, width, loc, axis="X", mat_body=None, mat_cap=None, mat_ring=None):
    rot = (0, math.pi / 2, 0) if axis == "X" else (math.pi / 2, 0, 0) if axis == "Y" else (0, 0, 0)
    build_cylinder(f"{name}_Core", radius, width, loc, rot=rot, segs=48, bevel_w=0.004, bevel_seg=3, mat=mat_body)
    for sgn in (-1, 1):
        off = Vector((0, 0, 0))
        if axis == "X":
            off.x = sgn * (width * 0.42)
        elif axis == "Y":
            off.y = sgn * (width * 0.42)
        else:
            off.z = sgn * (width * 0.42)
        build_cylinder(
            f"{name}_Seal_{sgn}", radius * 1.03, width * 0.10, Vector(loc) + off,
            rot=rot, segs=48, bevel_w=0.002, bevel_seg=2, mat=mat_ring or mat_body,
        )
        if mat_cap is not None:
            cap_off = Vector((0, 0, 0))
            if axis == "X":
                cap_off.x = sgn * (width * 0.50)
            elif axis == "Y":
                cap_off.y = sgn * (width * 0.50)
            else:
                cap_off.z = sgn * (width * 0.50)
            build_cylinder(
                f"{name}_Cap_{sgn}", radius * 0.78, width * 0.14, Vector(loc) + cap_off,
                rot=rot, segs=44, bevel_w=0.003, bevel_seg=3, mat=mat_cap,
            )


def build_bone_segment(name, p0, p1, r0, r1, mat):
    v0, v1 = Vector(p0), Vector(p1)
    mid = (v0 + v1) * 0.5
    diff = v1 - v0
    length = max(diff.length, 1e-4)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=16,
        radius1=r0, radius2=r1, depth=length,
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = finish_obj(bm, name, mat, smooth=True, bevel_w=min(r0, r1) * 0.25, bevel_seg=2)
    obj.location = mid
    obj.rotation_euler = diff.normalized().to_track_quat("Z", "Y").to_euler()
    return obj


# ---------------------------------------------------------------------------
# Sub-Assembly Builders
# ---------------------------------------------------------------------------
def build_head_and_neck(mats):
    build_cylinder(
        "Neck_BaseSocket", 0.068, 0.028, (0.0, 0.016, 1.462),
        segs=40, bevel_w=0.004, mat=mats["Mat_MatteRubber"],
    )
    for idx, (nz, nr, nh) in enumerate([(1.482, 0.056, 0.024), (1.506, 0.052, 0.022), (1.528, 0.048, 0.020)]):
        build_cylinder(
            f"Neck_Ring_{idx}", nr, nh, (0.0, 0.010, nz),
            segs=40, bevel_w=0.003, mat=mats["Mat_AnodizedGunmetal"],
        )

    # Sleeker oval athletic helmet (narrower width, slightly taller silhouette)
    build_sphere(
        "Head_HelmetShell", (0.109, 0.130, 0.136), (0.0, 0.008, 1.630),
        u_seg=56, v_seg=36, mat=mats["Mat_CeramicWhite"],
    )
    build_cylinder(
        "Head_JawBaseTrim", 0.070, 0.028, (0.0, -0.002, 1.518),
        segs=40, bevel_w=0.004, mat=mats["Mat_AnodizedGunmetal"],
    )
    for sgn in (-1, 1):
        side = "R" if sgn > 0 else "L"
        build_cylinder(
            f"Head_EarBezel_{side}", 0.040, 0.020, (sgn * 0.102, 0.012, 1.625),
            rot=(0, math.pi / 2, 0), segs=40, bevel_w=0.003, mat=mats["Mat_AnodizedGunmetal"],
        )
        build_cylinder(
            f"Head_EarCap_{side}", 0.030, 0.026, (sgn * 0.105, 0.012, 1.625),
            rot=(0, math.pi / 2, 0), segs=40, bevel_w=0.0035, mat=mats["Mat_TitaniumCap"],
        )

    # Smooth curved mirror-black Optical Visor Glass
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=56, v_segments=36, radius=1.0)
    for v in bm.verts:
        v.co.x *= 0.091
        v.co.y *= 0.090
        v.co.z *= 0.110
    to_del = [v for v in bm.verts if v.co.y > 0.015]
    bmesh.ops.delete(bm, geom=to_del, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    visor = finish_obj(bm, "Head_OpticalVisorGlass", mats["Mat_VisorGlass"], smooth=True, subsurf=1)
    visor.location = (0.0, -0.048, 1.626)

    build_pill_stadium(
        "Head_ForeheadCamRim", 0.016, 0.016, 0.014, (0.0, -0.116, 1.696),
        segs=20, bevel_w=0.002, mat=mats["Mat_AnodizedGunmetal"],
    )
    build_cylinder(
        "Head_ForeheadCamLens", 0.0055, 0.018, (0.0, -0.118, 1.696),
        rot=(math.pi / 2, 0, 0), segs=24, bevel_w=0.001, mat=mats["Mat_MatteRubber"],
    )

    # Fierce inward-angled glowing cyan almond eyes mathematically seated 2mm proud of visor (-0.1314)!
    for sgn in (-1, 1):
        side = "R" if sgn > 0 else "L"
        build_pill_stadium(
            f"Head_CyanEye_{side}",
            width=0.044,
            height=0.018,
            depth=0.010,
            loc=(sgn * 0.034, -0.1335, 1.631),
            rot=(-0.05, -sgn * 0.34, sgn * 0.36),
            segs=28,
            bevel_w=0.0045,
            mat=mats["Mat_CyanLED"],
        )


def build_torso_and_pelvis(mats):
    rings = [
        superellipse_ring(rx, ryf, p=p, segs=52, cx=0.0, cy=yoff, cz=z, rx_back=rx, ry_back=ryb)
        for z, rx, ryf, ryb, p, yoff in CHEST_PROFILE
    ]
    build_loft(rings, "Torso_ChestShell", mats["Mat_CeramicWhite"], cap_bottom=True, cap_top=True, subsurf=2)

    build_curved_chest_panel(
        "Torso_ChestAccentPlate", width=0.195, height=0.188, cz=1.300, side="front",
        corner_p=3.6, thickness=0.008, offset=0.0018, mat=mats["Mat_CeramicWhite"],
    )
    chest_y = chest_surface_y(0.0, 1.326, side="front")
    build_pill_stadium(
        "Torso_ChestLightBezel", width=0.070, height=0.016, depth=0.014,
        loc=(0.0, chest_y - 0.002, 1.326), rot=(-0.05, 0, 0),
        segs=24, bevel_w=0.0025, mat=mats["Mat_AnodizedGunmetal"],
    )
    build_pill_stadium(
        "Torso_ChestCyanLED", width=0.056, height=0.0085, depth=0.016,
        loc=(0.0, chest_y - 0.004, 1.326), rot=(-0.05, 0, 0),
        segs=20, bevel_w=0.002, mat=mats["Mat_CyanLED"],
    )

    build_curved_chest_panel(
        "Torso_BackSpineSeam", width=0.098, height=0.228, cz=1.305, side="back",
        corner_p=4.0, thickness=0.009, offset=0.0016, mat=mats["Mat_AnodizedGunmetal"],
    )
    build_curved_chest_panel(
        "Torso_BackSpinePlate", width=0.088, height=0.218, cz=1.305, side="back",
        corner_p=4.0, thickness=0.008, offset=0.0028, mat=mats["Mat_ShellAccent"],
    )

    # Wider athletic 3-rib waist column (Z = 1.010 .. 1.142)
    waist_ribs = [
        (1.116, 0.132, 0.102, 0.030),
        (1.076, 0.124, 0.095, 0.030),
        (1.036, 0.118, 0.092, 0.030),
    ]
    for idx, (wz, wrx, wry, wh) in enumerate(waist_ribs):
        r_low = superellipse_ring(wrx * 0.96, wry * 0.96, p=2.8, segs=44, cy=0.014, cz=wz - wh * 0.5)
        r_hi = superellipse_ring(wrx, wry, p=2.8, segs=44, cy=0.014, cz=wz + wh * 0.5)
        build_loft([r_low, r_hi], f"Waist_Rib_{idx}", mats["Mat_AnodizedGunmetal"], cap_bottom=True, cap_top=True, subsurf=1)
        g_low = superellipse_ring(wrx * 0.88, wry * 0.88, p=2.7, segs=40, cy=0.014, cz=wz - wh * 0.82)
        g_hi = superellipse_ring(wrx * 0.88, wry * 0.88, p=2.7, segs=40, cy=0.014, cz=wz - wh * 0.42)
        build_loft([g_low, g_hi], f"Waist_Gap_{idx}", mats["Mat_MatteRubber"], cap_bottom=True, cap_top=True, subsurf=0)

    for sgn_y in (-1, 1):
        for idx, (wz, _, wry, _) in enumerate(waist_ribs):
            build_pill_stadium(
                f"Waist_Latch_{sgn_y}_{idx}", 0.048, 0.014, 0.014,
                loc=(0.0, 0.014 + sgn_y * (wry - 0.002), wz),
                segs=16, bevel_w=0.002, mat=mats["Mat_TitaniumCap"],
            )

    # Athletic flatter-fronted sculpted pelvis pod (less rounded bowl!)
    pelvis_profile = [
        (0.858, 0.056, 0.064, 0.072, 2.6, 0.016),
        (0.892, 0.098, 0.084, 0.096, 3.0, 0.016),
        (0.942, 0.136, 0.092, 0.106, 3.2, 0.014),
        (0.992, 0.150, 0.096, 0.106, 3.2, 0.013),
        (1.018, 0.130, 0.090, 0.098, 2.9, 0.013),
    ]
    p_rings = [
        superellipse_ring(rx, ryf, p=p, segs=48, cx=0.0, cy=yoff, cz=z, rx_back=rx, ry_back=ryb)
        for z, rx, ryf, ryb, p, yoff in pelvis_profile
    ]
    build_loft(p_rings, "Pelvis_MainShell", mats["Mat_CeramicWhite"], cap_bottom=True, cap_top=True, subsurf=2)

    # Hip actuator drums WITHOUT protruding outer puck caps (flush thigh cap handles outer detail!)
    for sgn in (-1, 1):
        side = "R" if sgn > 0 else "L"
        add_titanium_joint(
            f"HipJoint_{side}", radius=0.056, width=0.096,
            loc=(sgn * 0.114, 0.010, 0.882), axis="X",
            mat_body=mats["Mat_AnodizedGunmetal"], mat_cap=None, mat_ring=mats["Mat_MatteRubber"],
        )


def build_arms_and_hands(mats):
    for sgn in (-1, 1):
        side = "R" if sgn > 0 else "L"

        # Slightly tucked shoulder drum so ZERO dark sliver clips through the white deltoid cap
        add_titanium_joint(
            f"ShoulderJoint_{side}", radius=0.060, width=0.082,
            loc=(sgn * 0.186, 0.026, 1.372), axis="X",
            mat_body=mats["Mat_AnodizedGunmetal"], mat_cap=None, mat_ring=mats["Mat_MatteRubber"],
        )
        build_sphere(
            f"Shoulder_DeltoidCap_{side}", (0.062, 0.066, 0.070),
            (sgn * 0.242, 0.028, 1.372), mat=mats["Mat_CeramicWhite"],
        )
        build_cylinder(
            f"Shoulder_OuterTiDisc_{side}", 0.036, 0.014,
            (sgn * 0.296, 0.028, 1.372), rot=(0, math.pi / 2, 0),
            segs=36, bevel_w=0.003, mat=mats["Mat_TitaniumCap"],
        )

        ua_pts = [
            (sgn * 0.248, 0.028, 1.358),
            (sgn * 0.268, 0.030, 1.295),
            (sgn * 0.290, 0.032, 1.215),
            (sgn * 0.312, 0.032, 1.132),
        ]
        ua_radii = [
            (0.056, 0.060),
            (0.052, 0.056),
            (0.048, 0.050),
            (0.044, 0.048),
        ]
        build_profile_tube(
            ua_pts, ua_radii, segs=40, p=2.3,
            name=f"UpperArm_Shell_{side}", mat=mats["Mat_CeramicWhite"], subsurf=1,
        )
        build_tangent_collar(
            f"UpperArm_BicepSeam_{side}", ua_pts[1], ua_pts[2], 0.55,
            rx=0.0505, ry=0.0535, thickness=0.007, p=2.3, segs=36, mat=mats["Mat_AnodizedGunmetal"],
        )

        add_titanium_joint(
            f"ElbowJoint_{side}", radius=0.045, width=0.096,
            loc=(sgn * 0.320, 0.030, 1.102), axis="X",
            mat_body=mats["Mat_AnodizedGunmetal"], mat_cap=mats["Mat_TitaniumCap"], mat_ring=mats["Mat_MatteRubber"],
        )

        fa_pts = [
            (sgn * 0.326, 0.028, 1.078),
            (sgn * 0.348, 0.014, 1.010),
            (sgn * 0.372, -0.004, 0.930),
            (sgn * 0.394, -0.020, 0.858),
        ]
        fa_radii = [
            (0.046, 0.050),
            (0.048, 0.052),
            (0.042, 0.045),
            (0.033, 0.035),
        ]
        build_profile_tube(
            fa_pts, fa_radii, segs=40, p=2.4,
            name=f"Forearm_Shell_{side}", mat=mats["Mat_CeramicWhite"], subsurf=1,
        )

        wrist_pt = Vector((sgn * 0.400, -0.026, 0.838))
        build_tangent_collar(
            f"Wrist_Cuff_{side}", fa_pts[2], fa_pts[3], 0.96,
            rx=0.034, ry=0.036, thickness=0.016, p=2.4, segs=32, mat=mats["Mat_AnodizedGunmetal"],
        )
        build_sphere(
            f"Wrist_Ball_{side}", (0.028, 0.028, 0.028),
            wrist_pt, u_seg=28, v_seg=20, mat=mats["Mat_AnodizedGunmetal"],
        )

        hand_origin = wrist_pt + Vector((sgn * 0.010, -0.008, -0.050))
        build_pill_stadium(
            f"Hand_DorsalPalm_{side}", 0.028, 0.078, 0.068,
            loc=hand_origin + Vector((sgn * 0.008, 0.0, 0.0)),
            rot=(0.06, sgn * 0.24, 0),
            segs=24, bevel_w=0.006, mat=mats["Mat_CeramicWhite"],
        )
        build_pill_stadium(
            f"Hand_InnerPalm_{side}", 0.024, 0.072, 0.062,
            loc=hand_origin + Vector((sgn * -0.004, 0.0, 0.0)),
            rot=(0.06, sgn * 0.24, 0),
            segs=24, bevel_w=0.005, mat=mats["Mat_AnodizedGunmetal"],
        )

        finger_specs = [
            ("Index", -0.026, 0.032, 0.024, 0.019, 0.0072),
            ("Middle", -0.008, 0.036, 0.027, 0.020, 0.0074),
            ("Ring", 0.010, 0.033, 0.025, 0.019, 0.0070),
            ("Pinky", 0.027, 0.027, 0.020, 0.016, 0.0062),
        ]
        for fname, y_off, l1, l2, l3, fr in finger_specs:
            base = hand_origin + Vector((sgn * 0.004, y_off, -0.038))
            p0 = base
            p1 = p0 + Vector((sgn * -0.004, 0.0, -l1))
            p2 = p1 + Vector((sgn * -0.012, 0.0, -l2 * 0.94))
            p3 = p2 + Vector((sgn * -0.016, 0.0, -l3 * 0.85))
            for k, kp in enumerate((p0, p1, p2)):
                build_sphere(
                    f"Hand_{side}_{fname}_Knuckle_{k}", (fr * 1.08, fr * 1.08, fr * 1.08),
                    kp, u_seg=14, v_seg=10, mat=mats["Mat_AnodizedGunmetal"],
                )
            build_bone_segment(f"Hand_{side}_{fname}_P1", p0, p1, fr, fr * 0.92, mats["Mat_CeramicWhite"])
            build_bone_segment(f"Hand_{side}_{fname}_P2", p1, p2, fr * 0.90, fr * 0.82, mats["Mat_CeramicWhite"])
            build_bone_segment(f"Hand_{side}_{fname}_P3", p2, p3, fr * 0.80, fr * 0.68, mats["Mat_MatteRubber"])

        t0 = hand_origin + Vector((sgn * -0.004, -0.032, 0.010))
        t1 = t0 + Vector((sgn * -0.012, -0.022, -0.026))
        t2 = t1 + Vector((sgn * -0.016, -0.016, -0.024))
        for k, tp in enumerate((t0, t1)):
            build_sphere(
                f"Hand_{side}_Thumb_Knuckle_{k}", (0.0085, 0.0085, 0.0085),
                tp, u_seg=14, v_seg=10, mat=mats["Mat_AnodizedGunmetal"],
            )
        build_bone_segment(f"Hand_{side}_Thumb_P1", t0, t1, 0.0082, 0.0074, mats["Mat_CeramicWhite"])
        build_bone_segment(f"Hand_{side}_Thumb_P2", t1, t2, 0.0072, 0.0062, mats["Mat_MatteRubber"])


def build_legs_and_boots(mats):
    for sgn in (-1, 1):
        side = "R" if sgn > 0 else "L"

        th_pts = [
            (sgn * 0.128, 0.012, 0.882),
            (sgn * 0.132, 0.008, 0.790),
            (sgn * 0.134, 0.006, 0.680),
            (sgn * 0.136, 0.008, 0.575),
            (sgn * 0.136, 0.012, 0.506),
        ]
        th_radii = [
            (0.072, 0.084),
            (0.074, 0.086),
            (0.068, 0.078),
            (0.058, 0.068),
            (0.050, 0.058),
        ]
        build_profile_tube(
            th_pts, th_radii, segs=40, p=2.5,
            name=f"Thigh_Shell_{side}", mat=mats["Mat_CeramicWhite"], subsurf=1,
        )
        # Flush circular brushed-titanium hip pivot cap nestled cleanly on outer upper thigh
        build_cylinder(
            f"Thigh_OuterHipCap_{side}", 0.038, 0.018,
            (sgn * 0.199, 0.012, 0.858), rot=(0, math.pi / 2, 0),
            segs=40, bevel_w=0.003, mat=mats["Mat_TitaniumCap"],
        )
        build_tangent_collar(
            f"Thigh_MidSeam_{side}", th_pts[1], th_pts[2], 0.65,
            rx=0.070, ry=0.0805, thickness=0.007, p=2.5, segs=40, mat=mats["Mat_AnodizedGunmetal"],
        )

        add_titanium_joint(
            f"KneeJoint_{side}", radius=0.050, width=0.108,
            loc=(sgn * 0.136, 0.012, 0.486), axis="X",
            mat_body=mats["Mat_AnodizedGunmetal"], mat_cap=mats["Mat_TitaniumCap"], mat_ring=mats["Mat_MatteRubber"],
        )

        sh_pts = [
            (sgn * 0.136, 0.012, 0.472),
            (sgn * 0.138, 0.024, 0.390),
            (sgn * 0.140, 0.028, 0.305),
            (sgn * 0.142, 0.022, 0.215),
            (sgn * 0.144, 0.016, 0.130),
        ]
        sh_radii = [
            (0.052, 0.060),
            (0.060, 0.076),
            (0.058, 0.074),
            (0.049, 0.062),
            (0.042, 0.048),
        ]
        build_profile_tube(
            sh_pts, sh_radii, segs=40, p=2.4,
            name=f"Shin_Shell_{side}", mat=mats["Mat_CeramicWhite"], subsurf=1,
        )

        add_titanium_joint(
            f"AnkleJoint_{side}", radius=0.042, width=0.092,
            loc=(sgn * 0.144, 0.018, 0.112), axis="X",
            mat_body=mats["Mat_AnodizedGunmetal"], mat_cap=mats["Mat_TitaniumCap"], mat_ring=mats["Mat_MatteRubber"],
        )

        sole_pts = [
            (sgn * 0.144, 0.095, 0.012),
            (sgn * 0.144, 0.025, 0.012),
            (sgn * 0.144, -0.055, 0.012),
            (sgn * 0.144, -0.145, 0.012),
            (sgn * 0.144, -0.172, 0.012),
        ]
        sole_radii = [
            (0.042, 0.012),
            (0.054, 0.012),
            (0.058, 0.012),
            (0.050, 0.012),
            (0.030, 0.012),
        ]
        build_profile_tube(
            sole_pts, sole_radii, segs=32, p=2.8,
            name=f"Boot_Sole_{side}", mat=mats["Mat_MatteRubber"], subsurf=1,
        )

        boot_pts = [
            (sgn * 0.144, 0.098, 0.052),
            (sgn * 0.144, 0.025, 0.068),
            (sgn * 0.144, -0.048, 0.060),
            (sgn * 0.144, -0.128, 0.044),
            (sgn * 0.144, -0.168, 0.030),
        ]
        boot_radii = [
            (0.046, 0.038),
            (0.056, 0.052),
            (0.056, 0.044),
            (0.048, 0.028),
            (0.028, 0.016),
        ]
        build_profile_tube(
            boot_pts, boot_radii, segs=36, p=2.5,
            name=f"Boot_UpperShell_{side}", mat=mats["Mat_CeramicWhite"], subsurf=1,
        )
        build_tangent_collar(
            f"Boot_InstepSeam_{side}", boot_pts[1], boot_pts[2], 0.55,
            rx=0.057, ry=0.048, thickness=0.008, p=2.5, segs=32, mat=mats["Mat_AnodizedGunmetal"],
        )


def export_glb(out_path, use_draco=True):
    bpy.ops.object.select_all(action="DESELECT")
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    min_z = min((o.matrix_world @ Vector(c)).z for o in meshes for c in o.bound_box)
    max_z = max((o.matrix_world @ Vector(c)).z for o in meshes for c in o.bound_box)
    print(f"[Raw World Z] min={min_z:.4f}, max={max_z:.4f}")
    if abs(min_z) > 1e-4:
        for o in meshes:
            o.location.z -= min_z

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_texcoords=False,
        export_normals=True,
        export_materials="EXPORT",
        export_draco_mesh_compression_enable=use_draco,
        export_draco_mesh_compression_level=6,
    )
    size_mb = os.path.getsize(out_path) / (1024 * 1024)
    total_polys = sum(len(o.data.polygons) for o in meshes)
    print(f"[Export] Saved {out_path}: {size_mb:.2f} MB | parts={len(meshes)} | base_polys={total_polys}")


def render_verification_views():
    os.makedirs(VERIFY_DIR, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 800
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"

    world = bpy.data.worlds.new("CadHumanVerifyWorld")
    scene.world = world
    world.node_tree.nodes.clear()
    bg = world.node_tree.nodes.new("ShaderNodeBackground")
    wo = world.node_tree.nodes.new("ShaderNodeOutputWorld")
    world.node_tree.links.new(bg.outputs[0], wo.inputs[0])
    bg.inputs[0].default_value = (0.55, 0.61, 0.69, 1.0)
    bg.inputs[1].default_value = 1.05

    lights = []
    def add_area(name, loc, energy, color, size=4.0, aim=(0, 0, 0.88)):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.color = color
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (Vector(aim) - lo.location).to_track_quat("-Z", "Y").to_euler()
        lights.append(lo)
        return lo

    l_key = add_area("Key", (3.2, -3.8, 3.2), 210, (1.0, 0.99, 0.98), 4.2)
    l_fill = add_area("Fill", (-3.8, -2.0, 2.0), 150, (0.92, 0.96, 1.0), 4.8)
    l_rim = add_area("Rim", (0.2, 3.6, 2.8), 195, (1.0, 1.0, 1.0), 4.4)

    cam_data = bpy.data.cameras.new("CadHumanCam")
    cam_data.lens = 55
    cam = bpy.data.objects.new("CadHumanCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    center = Vector((0.0, 0.0, 0.88))
    dist = 3.55
    views = [
        ("front", (0.0, -dist, 0.92), center),
        ("threequarter", (dist * 0.60, -dist * 0.78, 1.00), center),
        ("macro_head_chest", (0.48, -0.96, 1.56), (0.0, 0.0, 1.46)),
        ("macro_waist_elbow", (0.76, -1.02, 1.05), (0.14, 0.0, 0.98)),
        ("macro_thigh_knee", (0.58, 1.04, 0.92), (0.0, 0.0, 0.86)),
    ]
    for vname, loc, aim in views:
        cam.location = loc
        cam.rotation_euler = (Vector(aim) - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = os.path.join(VERIFY_DIR, f"cad2_humanoid_{vname}.png")
        bpy.ops.render.render(write_still=True)

    bg.inputs[0].default_value = (0.015, 0.025, 0.055, 1.0)
    bg.inputs[1].default_value = 0.60
    l_key.data.energy = 115
    l_key.data.color = (0.78, 0.89, 1.0)
    l_fill.data.energy = 260
    l_fill.data.color = (0.05, 0.85, 1.0)
    l_fill.location = (-3.6, -1.0, 1.9)
    l_fill.rotation_euler = (center - l_fill.location).to_track_quat("-Z", "Y").to_euler()
    l_rim.data.energy = 300
    l_rim.data.color = (0.88, 0.22, 1.0)
    l_rim.location = (3.6, 1.8, 2.0)
    l_rim.rotation_euler = (center - l_rim.location).to_track_quat("-Z", "Y").to_euler()

    cam.location = (dist * 0.56, -dist * 0.82, 1.00)
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(VERIFY_DIR, "cad2_humanoid_cyber.png")
    bpy.ops.render.render(write_still=True)

    for lo in lights:
        bpy.data.objects.remove(lo, do_unlink=True)
    bpy.data.objects.remove(cam, do_unlink=True)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = make_materials()
    build_head_and_neck(mats)
    build_torso_and_pelvis(mats)
    build_arms_and_hands(mats)
    build_legs_and_boots(mats)
    export_glb(OUT_PATH, use_draco=True)
    render_verification_views()
    print("CAD2_HUMANOID_DONE")


if __name__ == "__main__":
    main()
