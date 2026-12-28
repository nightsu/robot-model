"""
Pure Mathematical Hard-Surface / Multi-Part CAD Assembly for Right Wheeled Bipedal Robot (Iteration 2)
Key upgrades from Iteration 1 inspection:
  1. Zero poking crown/ear bars — sleek flush curved optical visor + seamless anodized collar rim
  2. Smooth white rounded shoulder armor caps enveloping coaxial shoulder drums (no protruding nubs)
  3. Surface-conforming curved front belly panel, lower hatch, back spine & side ports (flush, zero tablet halo!)
  4. Fuller sculpted Unitree/Agibot-style upper thighs with crisp parallel inner gap
  5. Properly tangent-aligned mid-arm seam rings & flush inner forearm channels (no sticking-out fins)
  6. Precision machined knee/elbow/hip/ankle joint sleeves with clean bevels
  7. True world-space applied transforms & exact wheel bottom flush at Z = 0.000
"""

import os
import math
import bpy
import bmesh
from mathutils import Vector, Matrix

PROJECT_DIR = "/Users/ethan/Documents/CodeHub/github/robot-model"
OUT_PATH = os.path.join(PROJECT_DIR, "public", "models", "robot_wheeled.glb")
VERIFY_DIR = "/Users/ethan/.gemini/antigravity/brain/a3664bde-1695-4d65-9b87-18c70195fd44/verify_cad"


# ---------------------------------------------------------------------------
# Torso Mathematical Surface Function (guarantees 100% flush curved panels!)
# ---------------------------------------------------------------------------
TORSO_PROFILE = [
    # (z, rx, ry_front, ry_back, p, y_off)
    (0.935, 0.088, 0.084, 0.084, 2.4, 0.015),
    (0.955, 0.130, 0.120, 0.122, 2.6, 0.014),
    (0.988, 0.160, 0.148, 0.155, 2.8, 0.012),
    (1.040, 0.178, 0.166, 0.172, 3.0, 0.012),
    (1.120, 0.192, 0.176, 0.182, 3.2, 0.011),
    (1.205, 0.201, 0.184, 0.186, 3.2, 0.008),
    (1.290, 0.202, 0.188, 0.186, 3.0, 0.004),
    (1.370, 0.196, 0.186, 0.182, 2.9, 0.000),
    (1.440, 0.182, 0.178, 0.172, 2.7, -0.003),
    (1.498, 0.160, 0.162, 0.152, 2.5, -0.005),
    (1.542, 0.132, 0.136, 0.126, 2.4, -0.005),
    (1.575, 0.094, 0.100, 0.092, 2.3, -0.004),
    (1.594, 0.044, 0.048, 0.044, 2.2, -0.002),
]


def sample_torso_params(z):
    """Linearly interpolate (rx, ry_front, ry_back, p, y_off) at height z."""
    if z <= TORSO_PROFILE[0][0]:
        return TORSO_PROFILE[0][1:]
    if z >= TORSO_PROFILE[-1][0]:
        return TORSO_PROFILE[-1][1:]
    for i in range(len(TORSO_PROFILE) - 1):
        z0 = TORSO_PROFILE[i][0]
        z1 = TORSO_PROFILE[i + 1][0]
        if z0 <= z <= z1:
            t = (z - z0) / (z1 - z0)
            p0 = TORSO_PROFILE[i][1:]
            p1 = TORSO_PROFILE[i + 1][1:]
            return tuple(a + (b - a) * t for a, b in zip(p0, p1))
    return TORSO_PROFILE[-1][1:]


def torso_surface_y(x, z, side="front"):
    """Exact Y coordinate on the torso superellipse surface at (x, z)."""
    rx, ryf, ryb, p, yoff = sample_torso_params(z)
    ry = ryf if side == "front" else ryb
    ratio = min(0.995, abs(x) / max(rx, 1e-5))
    term = max(0.0, 1.0 - ratio ** p)
    dy = (term ** (1.0 / p)) * ry
    return yoff - dy if side == "front" else yoff + dy


def torso_surface_x(y, z, sgn=1):
    """Exact X coordinate on the torso superellipse surface at (y, z)."""
    rx, ryf, ryb, p, yoff = sample_torso_params(z)
    rel_y = y - yoff
    ry = ryf if rel_y < 0 else ryb
    ratio = min(0.995, abs(rel_y) / max(ry, 1e-5))
    term = max(0.0, 1.0 - ratio ** p)
    dx = (term ** (1.0 / p)) * rx
    return sgn * dx


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------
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
    new_bsdf("Mat_AnodizedGunmetal", (0.045, 0.052, 0.064), roughness=0.35, metallic=0.78, coat=0.0)
    new_bsdf("Mat_MatteRubber", (0.016, 0.018, 0.022), roughness=0.86, metallic=0.02, coat=0.0)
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


# ---------------------------------------------------------------------------
# Geometry Helpers
# ---------------------------------------------------------------------------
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
        ct = math.cos(t)
        st = math.sin(t)
        ax = abs(ct) ** (2.0 / p)
        ay = abs(st) ** (2.0 / p)
        use_rx = rx if (rx_back is None or st < 0) else rx_back
        use_ry = ry if (ry_back is None or st < 0) else ry_back
        x = cx + math.copysign(ax * use_rx, ct)
        y = cy + math.copysign(ay * use_ry, st)
        pts.append(Vector((x, y, cz)))
    return pts


def build_loft(rings, name, mat, cap_bottom=True, cap_top=True, subsurf=1):
    bm = bmesh.new()
    segs = len(rings[0])
    vert_rings = [[bm.verts.new(pt) for pt in ring] for ring in rings]

    for r in range(len(vert_rings) - 1):
        r0 = vert_rings[r]
        r1 = vert_rings[r + 1]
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


def build_curved_torso_panel(
    name,
    width,
    height,
    cz,
    side="front",
    corner_p=4.0,
    thickness=0.008,
    offset=0.002,
    mat=None,
    segs_u=22,
    segs_v=22,
):
    """Build a solid curved panel conformed MATHEMATICALLY to the torso superellipse surface."""
    bm = bmesh.new()
    hw = width * 0.5
    hh = height * 0.5

    # Generate rounded-rectangle 2D normalized grid inside superellipse
    front_grid = []
    back_grid = []
    for iv in range(segs_v + 1):
        v_norm = (iv / segs_v) * 2.0 - 1.0  # -1 .. +1
        z = cz + v_norm * hh
        # Soft corner rounding along X
        max_x_frac = max(0.05, (1.0 - min(0.999, abs(v_norm) ** corner_p)) ** (1.0 / corner_p))
        row_f = []
        row_b = []
        for iu in range(segs_u + 1):
            u_norm = (iu / segs_u) * 2.0 - 1.0
            x = u_norm * hw * max_x_frac
            # Slight edge chamfer inset on outermost ring
            is_edge = (iu == 0 or iu == segs_u or iv == 0 or iv == segs_v)
            surf_y = torso_surface_y(x, z, side=side)
            sgn = -1.0 if side == "front" else 1.0
            out_off = offset - (0.0018 if is_edge else 0.0)
            y_out = surf_y + sgn * out_off
            y_in = surf_y - sgn * thickness
            row_f.append(bm.verts.new((x, y_out, z)))
            row_b.append(bm.verts.new((x, y_in, z)))
        front_grid.append(row_f)
        back_grid.append(row_b)

    # Front faces & back faces
    for iv in range(segs_v):
        for iu in range(segs_u):
            bm.faces.new((
                front_grid[iv][iu],
                front_grid[iv][iu + 1],
                front_grid[iv + 1][iu + 1],
                front_grid[iv + 1][iu],
            ))
            bm.faces.new((
                back_grid[iv][iu + 1],
                back_grid[iv][iu],
                back_grid[iv + 1][iu],
                back_grid[iv + 1][iu + 1],
            ))

    # Stitch outer rim
    for iu in range(segs_u):
        bm.faces.new((back_grid[0][iu], back_grid[0][iu + 1], front_grid[0][iu + 1], front_grid[0][iu]))
        bm.faces.new((front_grid[segs_v][iu], front_grid[segs_v][iu + 1], back_grid[segs_v][iu + 1], back_grid[segs_v][iu]))
    for iv in range(segs_v):
        bm.faces.new((front_grid[iv][0], back_grid[iv][0], back_grid[iv + 1][0], front_grid[iv + 1][0]))
        bm.faces.new((back_grid[iv][segs_u], front_grid[iv][segs_u], front_grid[iv + 1][segs_u], back_grid[iv + 1][segs_u]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finish_obj(bm, name, mat, smooth=True, subsurf=1)


def build_curved_flank_badge(name, height, width_y, cz, cy, sgn=1, thickness=0.008, offset=0.0025, corner_p=3.2, mat=None):
    """Build a crisp curved stadium badge/vent conformed MATHEMATICALLY to the torso left/right flank."""
    bm = bmesh.new()
    segs_u = 16
    segs_v = 18
    hh = height * 0.5
    hy = width_y * 0.5

    out_grid = []
    in_grid = []
    for iv in range(segs_v + 1):
        v_norm = (iv / segs_v) * 2.0 - 1.0
        z = cz + v_norm * hh
        max_y_frac = max(0.05, (1.0 - min(0.999, abs(v_norm) ** corner_p)) ** (1.0 / corner_p))
        row_o = []
        row_i = []
        for iu in range(segs_u + 1):
            u_norm = (iu / segs_u) * 2.0 - 1.0
            y = cy + u_norm * hy * max_y_frac
            surf_x = torso_surface_x(y, z, sgn=sgn)
            is_edge = (iu == 0 or iu == segs_u or iv == 0 or iv == segs_v)
            o_off = offset - (0.0014 if is_edge else 0.0)
            row_o.append(bm.verts.new((surf_x + sgn * o_off, y, z)))
            row_i.append(bm.verts.new((surf_x - sgn * thickness, y, z)))
        out_grid.append(row_o)
        in_grid.append(row_i)

    for iv in range(segs_v):
        for iu in range(segs_u):
            bm.faces.new((out_grid[iv][iu], out_grid[iv][iu + 1], out_grid[iv + 1][iu + 1], out_grid[iv + 1][iu]))
            bm.faces.new((in_grid[iv][iu + 1], in_grid[iv][iu], in_grid[iv + 1][iu], in_grid[iv + 1][iu + 1]))

    for iu in range(segs_u):
        bm.faces.new((in_grid[0][iu], in_grid[0][iu + 1], out_grid[0][iu + 1], out_grid[0][iu]))
        bm.faces.new((out_grid[segs_v][iu], out_grid[segs_v][iu + 1], in_grid[segs_v][iu + 1], in_grid[segs_v][iu]))
    for iv in range(segs_v):
        bm.faces.new((out_grid[iv][0], in_grid[iv][0], in_grid[iv + 1][0], out_grid[iv + 1][0]))
        bm.faces.new((in_grid[iv][segs_u], out_grid[iv][segs_u], out_grid[iv + 1][segs_u], in_grid[iv + 1][segs_u]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finish_obj(bm, name, mat, smooth=True, subsurf=1)


def build_rounded_box(name, size, loc, rot=(0, 0, 0), radius=0.012, segs=4, mat=None, subsurf=0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    bmesh.ops.bevel(
        bm,
        geom=list(bm.edges),
        offset=min(radius, min(sx, sy, sz) * 0.45),
        segments=segs,
        profile=0.5,
        affect="EDGES",
        clamp_overlap=True,
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = finish_obj(bm, name, mat, smooth=True, subsurf=subsurf)
    obj.location = loc
    obj.rotation_euler = rot
    return obj


def build_cylinder(name, radius, depth, loc, rot=(0, 0, 0), segs=48, bevel_w=0.004, bevel_seg=3, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=radius,
        radius2=radius,
        depth=depth,
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = finish_obj(bm, name, mat, smooth=True, bevel_w=bevel_w, bevel_seg=bevel_seg)
    obj.location = loc
    obj.rotation_euler = rot
    return obj


def build_pill_stadium(name, width, height, depth, loc, rot=(0, 0, 0), segs=32, bevel_w=0.006, mat=None):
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


def build_profile_tube(points, radii_xy, segs=36, p=2.6, name="Tube", mat=None, subsurf=1, cap_ends=True):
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
            ct = math.cos(t)
            st = math.sin(t)
            ux = math.copysign((abs(ct) ** (2.0 / p)) * rx, ct)
            uy = math.copysign((abs(st) ** (2.0 / p)) * ry, st)
            ring.append(pt + local_x * ux + local_y * uy)
        rings.append(ring)
    return build_loft(rings, name, mat, cap_bottom=cap_ends, cap_top=cap_ends, subsurf=subsurf)


def build_tangent_collar(name, p0, p1, t_frac, rx, ry, thickness, p=2.6, segs=36, mat=None):
    """Build a crisp flush circumferential seam collar aligned to the exact spine tangent."""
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


def add_machined_drum(name, radius, width, loc, axis="X", mat_body=None, mat_accent=None):
    rot = (0, math.pi / 2, 0) if axis == "X" else (math.pi / 2, 0, 0) if axis == "Y" else (0, 0, 0)
    build_cylinder(f"{name}_Core", radius, width, loc, rot=rot, segs=48, bevel_w=0.004, bevel_seg=3, mat=mat_body)
    for sgn in (-1, 1):
        off = Vector((0, 0, 0))
        if axis == "X":
            off.x = sgn * (width * 0.34)
        elif axis == "Y":
            off.y = sgn * (width * 0.34)
        else:
            off.z = sgn * (width * 0.34)
        build_cylinder(
            f"{name}_Flange_{sgn}",
            radius * 1.04,
            width * 0.14,
            Vector(loc) + off,
            rot=rot,
            segs=48,
            bevel_w=0.0025,
            bevel_seg=2,
            mat=mat_accent or mat_body,
        )


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------
def build_torso_and_head(mats):
    # 1. Main Class-A superellipse capsule torso shell
    rings = [
        superellipse_ring(rx, ryf, p=p, segs=52, cx=0.0, cy=yoff, cz=z, rx_back=rx, ry_back=ryb)
        for z, rx, ryf, ryb, p, yoff in TORSO_PROFILE
    ]
    build_loft(rings, "Torso_MainShell", mats["Mat_CeramicWhite"], cap_bottom=True, cap_top=True, subsurf=2)

    # 2. Flush Curved Front Belly Rounded-Rect Panel (with crisp 2mm dark reveal!)
    build_curved_torso_panel(
        "Torso_BellyRevealSeam", width=0.214, height=0.268, cz=1.186, side="front",
        corner_p=4.2, thickness=0.010, offset=0.0016, mat=mats["Mat_AnodizedGunmetal"],
    )
    build_curved_torso_panel(
        "Torso_BellyPlate", width=0.204, height=0.258, cz=1.186, side="front",
        corner_p=4.2, thickness=0.008, offset=0.0030, mat=mats["Mat_ShellAccent"],
    )

    # Front lower subtle hatch panel (conformed flush)
    build_curved_torso_panel(
        "Torso_LowerHatchSeam", width=0.144, height=0.044, cz=1.028, side="front",
        corner_p=3.4, thickness=0.010, offset=0.0016, mat=mats["Mat_AnodizedGunmetal"],
    )
    build_curved_torso_panel(
        "Torso_LowerHatchPlate", width=0.136, height=0.036, cz=1.028, side="front",
        corner_p=3.4, thickness=0.008, offset=0.0028, mat=mats["Mat_CeramicWhite"],
    )
    # Front bottom intake slot
    build_curved_torso_panel(
        "Torso_FrontIntakeRim", width=0.088, height=0.022, cz=0.985, side="front",
        corner_p=3.0, thickness=0.012, offset=0.0018, mat=mats["Mat_AnodizedGunmetal"],
    )
    build_curved_torso_panel(
        "Torso_FrontIntakeCore", width=0.072, height=0.012, cz=0.985, side="front",
        corner_p=3.0, thickness=0.012, offset=0.0025, mat=mats["Mat_MatteRubber"],
    )

    # 3. Flush Curved Back Service Panels (zero glued-on tablet overhang!)
    build_curved_torso_panel(
        "Torso_BackUpperSeam", width=0.214, height=0.098, cz=1.425, side="back",
        corner_p=4.0, thickness=0.010, offset=0.0016, mat=mats["Mat_AnodizedGunmetal"],
    )
    build_curved_torso_panel(
        "Torso_BackUpperPlate", width=0.204, height=0.090, cz=1.425, side="back",
        corner_p=4.0, thickness=0.008, offset=0.0028, mat=mats["Mat_CeramicWhite"],
    )
    build_curved_torso_panel(
        "Torso_BackSpineSeam", width=0.220, height=0.268, cz=1.228, side="back",
        corner_p=4.4, thickness=0.010, offset=0.0016, mat=mats["Mat_AnodizedGunmetal"],
    )
    build_curved_torso_panel(
        "Torso_BackSpinePlate", width=0.210, height=0.258, cz=1.228, side="back",
        corner_p=4.4, thickness=0.008, offset=0.0028, mat=mats["Mat_CeramicWhite"],
    )
    build_curved_torso_panel(
        "Torso_BackLatchSeam", width=0.148, height=0.068, cz=1.045, side="back",
        corner_p=3.8, thickness=0.010, offset=0.0016, mat=mats["Mat_AnodizedGunmetal"],
    )
    build_curved_torso_panel(
        "Torso_BackLatchPlate", width=0.138, height=0.058, cz=1.045, side="back",
        corner_p=3.8, thickness=0.008, offset=0.0028, mat=mats["Mat_ShellAccent"],
    )

    # 4. Flush Curved Side Flank Ports & Vents
    for sgn in (-1, 1):
        build_curved_flank_badge(
            f"Torso_SideVentBezel_{sgn}", height=0.088, width_y=0.036, cz=1.280, cy=-0.006,
            sgn=sgn, thickness=0.008, offset=0.0020, corner_p=2.8, mat=mats["Mat_AnodizedGunmetal"],
        )
        build_curved_flank_badge(
            f"Torso_SideVentInner_{sgn}", height=0.072, width_y=0.022, cz=1.280, cy=-0.006,
            sgn=sgn, thickness=0.008, offset=0.0028, corner_p=2.8, mat=mats["Mat_CeramicWhite"],
        )
        for idx, (pz, ph, pw) in enumerate([(1.192, 0.044, 0.032), (1.140, 0.032, 0.026)]):
            build_curved_flank_badge(
                f"Torso_SidePortRim_{sgn}_{idx}", height=ph, width_y=pw, cz=pz, cy=-0.004,
                sgn=sgn, thickness=0.008, offset=0.0022, corner_p=2.6, mat=mats["Mat_AnodizedGunmetal"],
            )
            build_curved_flank_badge(
                f"Torso_SidePortCore_{sgn}_{idx}", height=ph * 0.62, width_y=pw * 0.56, cz=pz, cy=-0.004,
                sgn=sgn, thickness=0.008, offset=0.0030, corner_p=2.6, mat=mats["Mat_MatteRubber"],
            )

    # 5. Seamless Waist Collar Ring
    build_cylinder(
        "Torso_WaistCollarRing", 0.130, 0.044, (0.0, 0.014, 0.946),
        segs=48, bevel_w=0.005, bevel_seg=3, mat=mats["Mat_AnodizedGunmetal"],
    )

    # 6. Seamless Curved Mirror-Black Optical Glass Visor (ZERO poking ears!)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=56, v_segments=36, radius=1.0)
    for v in bm.verts:
        v.co.x *= 0.148
        v.co.y *= 0.162
        v.co.z *= 0.150
    # Smoothly crop bottom/rear so it nests tightly into the torso dome
    to_del = [v for v in bm.verts if v.co.z < -0.095 or (v.co.y > 0.088 and v.co.z < 0.018)]
    bmesh.ops.delete(bm, geom=to_del, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    visor = finish_obj(bm, "Head_OpticalVisorGlass", mats["Mat_VisorGlass"], smooth=True, subsurf=1)
    visor.location = (0.0, -0.026, 1.472)

    # Sleek thin anodized crown rim seamlessly matching the top torso contour (no ears!)
    rim_rings = [
        superellipse_ring(0.148, 0.152, p=2.5, segs=48, cx=0.0, cy=-0.006, cz=1.522, ry_back=0.140),
        superellipse_ring(0.136, 0.140, p=2.5, segs=48, cx=0.0, cy=-0.006, cz=1.540, ry_back=0.128),
    ]
    build_loft(rim_rings, "Head_CrownTrimRing", mats["Mat_AnodizedGunmetal"], cap_bottom=True, cap_top=True, subsurf=1)

    # Glowing Vertical Pill Cyan LED Eyes conformed tightly to the front optical glass
    for sgn in (-1, 1):
        build_pill_stadium(
            f"Head_CyanEye_{sgn}",
            width=0.026,
            height=0.058,
            depth=0.014,
            loc=(sgn * 0.044, -0.175, 1.482),
            rot=(-0.15, 0, sgn * 0.24),
            segs=24,
            bevel_w=0.005,
            mat=mats["Mat_CyanLED"],
        )

    # 7. Precision Binocular Dual-Lens Camera Pod (Z = 1.585 .. 1.720)
    build_cylinder(
        "CameraPod_Pedestal", 0.048, 0.058, (0.0, -0.024, 1.602),
        segs=40, bevel_w=0.005, bevel_seg=3, mat=mats["Mat_AnodizedGunmetal"],
    )
    build_pill_stadium(
        "CameraPod_Housing", width=0.208, height=0.098, depth=0.138,
        loc=(0.0, -0.032, 1.668), segs=40, bevel_w=0.018, mat=mats["Mat_AnodizedGunmetal"],
    )
    build_pill_stadium(
        "CameraPod_Faceplate", width=0.180, height=0.072, depth=0.018,
        loc=(0.0, -0.096, 1.668), segs=36, bevel_w=0.005, mat=mats["Mat_VisorGlass"],
    )
    for lname, lx, lr in [("Left", -0.054, 0.025), ("Center", 0.0, 0.014), ("Right", 0.054, 0.025)]:
        build_cylinder(
            f"CameraPod_LensBarrel_{lname}", lr, 0.020, (lx, -0.102, 1.668),
            rot=(math.pi / 2, 0, 0), segs=40, bevel_w=0.0025, bevel_seg=2, mat=mats["Mat_AnodizedGunmetal"],
        )
        build_cylinder(
            f"CameraPod_LensInnerRim_{lname}", lr * 0.78, 0.023, (lx, -0.104, 1.668),
            rot=(math.pi / 2, 0, 0), segs=40, bevel_w=0.0015, mat=mats["Mat_MatteRubber"],
        )
        bm_l = bmesh.new()
        bmesh.ops.create_uvsphere(bm_l, u_segments=28, v_segments=16, radius=lr * 0.62)
        for v in bm_l.verts:
            v.co.y *= 0.40
        bmesh.ops.recalc_face_normals(bm_l, faces=bm_l.faces)
        lens_obj = finish_obj(bm_l, f"CameraPod_LensGlass_{lname}", mats["Mat_VisorGlass"], smooth=True)
        lens_obj.location = (lx, -0.112, 1.668)


def build_arms(mats):
    for sgn in (-1, 1):
        side = "R" if sgn > 0 else "L"
        # Precision shoulder actuator drum bridging torso flank cleanly into upper arm
        add_machined_drum(
            f"ShoulderJoint_{side}", radius=0.068, width=0.118,
            loc=(sgn * 0.228, 0.004, 1.385), axis="X",
            mat_body=mats["Mat_AnodizedGunmetal"], mat_accent=mats["Mat_MatteRubber"],
        )

        # Smooth rounded WHITE shoulder cap dome enveloping upper joint (zero protruding black nub!)
        bm_cap = bmesh.new()
        bmesh.ops.create_uvsphere(bm_cap, u_segments=36, v_segments=24, radius=1.0)
        for v in bm_cap.verts:
            v.co.x *= 0.064
            v.co.y *= 0.078
            v.co.z *= 0.076
        bmesh.ops.recalc_face_normals(bm_cap, faces=bm_cap.faces)
        cap = finish_obj(bm_cap, f"Shoulder_WhiteCap_{side}", mats["Mat_CeramicWhite"], smooth=True)
        cap.location = (sgn * 0.296, 0.004, 1.386)

        # Subtle dark seam groove ring wrapping the shoulder pivot
        build_cylinder(
            f"Shoulder_PivotRing_{side}", 0.066, 0.012, (sgn * 0.264, 0.004, 1.385),
            rot=(0, math.pi / 2, 0), segs=40, bevel_w=0.002, mat=mats["Mat_AnodizedGunmetal"],
        )

        # Upper arm sculpted white fairing sweeping cleanly down to elbow
        arm_pts = [
            (sgn * 0.298, 0.004, 1.388),
            (sgn * 0.314, 0.002, 1.320),
            (sgn * 0.336, -0.003, 1.235),
            (sgn * 0.360, -0.008, 1.145),
            (sgn * 0.382, -0.012, 1.072),
        ]
        arm_radii = [
            (0.056, 0.072),
            (0.054, 0.068),
            (0.050, 0.062),
            (0.045, 0.056),
            (0.040, 0.048),
        ]
        build_profile_tube(
            arm_pts, arm_radii, segs=36, p=2.6,
            name=f"UpperArm_Shell_{side}", mat=mats["Mat_CeramicWhite"], subsurf=1,
        )

        # Tangent-aligned crisp mid-arm circumferential seam collar (ZERO floating slice!)
        build_tangent_collar(
            f"UpperArm_MidSeam_{side}",
            arm_pts[1], arm_pts[3], 0.50,
            rx=0.0525, ry=0.0645, thickness=0.008, p=2.6, segs=36,
            mat=mats["Mat_AnodizedGunmetal"],
        )

        # Precision Elbow Hinge Drum + smooth anodized caps
        add_machined_drum(
            f"ElbowJoint_{side}", radius=0.044, width=0.098,
            loc=(sgn * 0.388, -0.012, 1.050), axis="X",
            mat_body=mats["Mat_AnodizedGunmetal"], mat_accent=mats["Mat_MatteRubber"],
        )

        # Forearm Paddle sweeping sleekly downward (Z = 0.700 .. 1.062)
        fore_pts = [
            (sgn * 0.398, -0.014, 1.060),
            (sgn * 0.412, -0.020, 1.005),
            (sgn * 0.428, -0.028, 0.925),
            (sgn * 0.440, -0.036, 0.835),
            (sgn * 0.444, -0.040, 0.758),
            (sgn * 0.438, -0.040, 0.715),
        ]
        fore_radii = [
            (0.038, 0.056),
            (0.048, 0.070),
            (0.050, 0.076),
            (0.048, 0.072),
            (0.043, 0.062),
            (0.030, 0.044),
        ]
        build_profile_tube(
            fore_pts, fore_radii, segs=36, p=2.7,
            name=f"Forearm_Paddle_{side}", mat=mats["Mat_CeramicWhite"], subsurf=1,
        )

        # Flush recessed dark inner forearm strip conformed to INNER (-sgn) face of paddle (zero fin!)
        build_pill_stadium(
            f"Forearm_InnerChannel_{side}",
            width=0.072, height=0.205, depth=0.026,
            loc=(sgn * 0.392, -0.028, 0.925),
            rot=(-0.08, sgn * -0.14, math.pi / 2),
            segs=28, bevel_w=0.008, mat=mats["Mat_AnodizedGunmetal"],
        )
        # Inner oval grip/sensor slot flush near wrist
        build_pill_stadium(
            f"Forearm_GripSlotBezel_{side}",
            width=0.046, height=0.076, depth=0.026,
            loc=(sgn * 0.408, -0.038, 0.785),
            rot=(-0.06, sgn * -0.04, math.pi / 2),
            segs=24, bevel_w=0.006, mat=mats["Mat_AnodizedGunmetal"],
        )
        build_pill_stadium(
            f"Forearm_GripSlotCore_{side}",
            width=0.026, height=0.052, depth=0.029,
            loc=(sgn * 0.409, -0.039, 0.785),
            rot=(-0.06, sgn * -0.04, math.pi / 2),
            segs=20, bevel_w=0.004, mat=mats["Mat_MatteRubber"],
        )

        # Smooth matte-black elastomer bumper tip capping bottom cleanly
        bm_tip = bmesh.new()
        bmesh.ops.create_uvsphere(bm_tip, u_segments=32, v_segments=20, radius=1.0)
        for v in bm_tip.verts:
            v.co.x *= 0.042
            v.co.y *= 0.058
            v.co.z *= 0.050
        bmesh.ops.recalc_face_normals(bm_tip, faces=bm_tip.faces)
        tip = finish_obj(bm_tip, f"Forearm_TipBumper_{side}", mats["Mat_MatteRubber"], smooth=True)
        tip.location = (sgn * 0.436, -0.040, 0.718)
        tip.rotation_euler = (-0.06, sgn * 0.12, 0)


def build_pelvis_and_waist(mats):
    add_machined_drum(
        "Waist_Column", radius=0.108, width=0.072,
        loc=(0.0, 0.015, 0.910), axis="Z",
        mat_body=mats["Mat_AnodizedGunmetal"], mat_accent=mats["Mat_MatteRubber"],
    )

    pelvis_profile = [
        (0.778, 0.072, 0.066, 0.074, 2.5, 0.026),
        (0.808, 0.108, 0.090, 0.102, 2.7, 0.022),
        (0.848, 0.128, 0.098, 0.114, 2.8, 0.020),
        (0.880, 0.124, 0.096, 0.110, 2.8, 0.018),
        (0.900, 0.098, 0.082, 0.090, 2.5, 0.018),
    ]
    rings = [
        superellipse_ring(rx, ryf, p=p, segs=44, cx=0.0, cy=yoff, cz=z, rx_back=rx, ry_back=ryb)
        for z, rx, ryf, ryb, p, yoff in pelvis_profile
    ]
    build_loft(rings, "Pelvis_MainShell", mats["Mat_CeramicWhite"], cap_bottom=True, cap_top=True, subsurf=2)

    for sgn in (-1, 1):
        side = "R" if sgn > 0 else "L"
        add_machined_drum(
            f"HipJoint_{side}", radius=0.058, width=0.125,
            loc=(sgn * 0.132, 0.020, 0.838), axis="X",
            mat_body=mats["Mat_AnodizedGunmetal"], mat_accent=mats["Mat_MatteRubber"],
        )


def build_legs_and_wheels(mats):
    wheel_r = 0.127
    wheel_w = 0.074
    wheel_y = 0.012

    for sgn in (-1, 1):
        side = "R" if sgn > 0 else "L"

        # Fuller, sculpted aerodynamic white upper thighs matching reference silhouette
        thigh_pts = [
            (sgn * 0.165, 0.036, 0.858),
            (sgn * 0.174, 0.020, 0.785),
            (sgn * 0.186, -0.016, 0.695),
            (sgn * 0.200, -0.066, 0.595),
            (sgn * 0.214, -0.104, 0.515),
            (sgn * 0.218, -0.112, 0.486),
        ]
        thigh_radii = [
            (0.086, 0.092),
            (0.094, 0.104),
            (0.084, 0.096),
            (0.068, 0.080),
            (0.052, 0.062),
            (0.044, 0.052),
        ]
        build_profile_tube(
            thigh_pts, thigh_radii, segs=40, p=3.0,
            name=f"Thigh_Shell_{side}", mat=mats["Mat_CeramicWhite"], subsurf=1,
        )

        # Clean anodized hip pivot housing ring
        build_cylinder(
            f"Thigh_HipSocketRing_{side}", 0.068, 0.042, (sgn * 0.128, 0.024, 0.838),
            rot=(0, math.pi / 2, 0), segs=44, bevel_w=0.004, mat=mats["Mat_AnodizedGunmetal"],
        )

        # Coaxial Knee Actuator Drum
        add_machined_drum(
            f"KneeJoint_{side}", radius=0.050, width=0.104,
            loc=(sgn * 0.218, -0.112, 0.490), axis="X",
            mat_body=mats["Mat_AnodizedGunmetal"], mat_accent=mats["Mat_MatteRubber"],
        )

        # Sculpted Lower Shin Fairing sweeping cleanly to wheel axle
        shin_pts = [
            (sgn * 0.218, -0.112, 0.492),
            (sgn * 0.220, -0.116, 0.440),
            (sgn * 0.226, -0.092, 0.360),
            (sgn * 0.236, -0.042, 0.260),
            (sgn * 0.246, -0.002, 0.175),
            (sgn * 0.252, wheel_y, wheel_r),
        ]
        shin_radii = [
            (0.046, 0.052),
            (0.056, 0.068),
            (0.056, 0.072),
            (0.048, 0.060),
            (0.044, 0.054),
            (0.042, 0.050),
        ]
        build_profile_tube(
            shin_pts, shin_radii, segs=40, p=2.7,
            name=f"Shin_Shell_{side}", mat=mats["Mat_CeramicWhite"], subsurf=1,
        )

        # Ankle Axle Housing bridging shin into wheel rim cleanly
        build_cylinder(
            f"Ankle_AxleHousing_{side}", 0.048, 0.076, (sgn * 0.272, wheel_y, wheel_r),
            rot=(0, math.pi / 2, 0), segs=44, bevel_w=0.004, mat=mats["Mat_AnodizedGunmetal"],
        )

        bm_boss = bmesh.new()
        bmesh.ops.create_uvsphere(bm_boss, u_segments=32, v_segments=20, radius=1.0)
        for v in bm_boss.verts:
            v.co.x *= 0.050
            v.co.y *= 0.060
            v.co.z *= 0.060
        bmesh.ops.recalc_face_normals(bm_boss, faces=bm_boss.faces)
        boss = finish_obj(bm_boss, f"Ankle_Boss_{side}", mats["Mat_CeramicWhite"], smooth=True)
        boss.location = (sgn * 0.246, wheel_y, wheel_r)

        # Precision Wheel Assembly
        wx = sgn * 0.312
        build_cylinder(
            f"Wheel_Tire_{side}", wheel_r, wheel_w, (wx, wheel_y, wheel_r),
            rot=(0, math.pi / 2, 0), segs=64, bevel_w=0.011, bevel_seg=4, mat=mats["Mat_MatteRubber"],
        )
        num_treads = 36
        for ti in range(num_treads):
            ang = (ti / num_treads) * 2.0 * math.pi
            ty = wheel_y + math.cos(ang) * (wheel_r - 0.002)
            tz = wheel_r + math.sin(ang) * (wheel_r - 0.002)
            build_rounded_box(
                f"Wheel_Tread_{side}_{ti}",
                size=(wheel_w * 0.72, 0.006, 0.008),
                loc=(wx, ty, tz),
                rot=(-ang + math.pi / 2, 0, 0),
                radius=0.0015, segs=2, mat=mats["Mat_MatteRubber"],
            )
        build_cylinder(
            f"Wheel_MetalRim_{side}", wheel_r * 0.79, wheel_w + 0.006, (wx, wheel_y, wheel_r),
            rot=(0, math.pi / 2, 0), segs=56, bevel_w=0.003, bevel_seg=3, mat=mats["Mat_AnodizedGunmetal"],
        )
        build_cylinder(
            f"Wheel_WhiteHubcap_{side}", wheel_r * 0.71, 0.022,
            (wx + sgn * (wheel_w * 0.5 - 0.004), wheel_y, wheel_r),
            rot=(0, math.pi / 2, 0), segs=56, bevel_w=0.005, bevel_seg=4, mat=mats["Mat_CeramicWhite"],
        )


def export_glb(out_path, use_draco=True):
    # Apply transforms cleanly across all objects so world bounds are exact
    bpy.ops.object.select_all(action="DESELECT")
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    # Shift so exact world bottom sits at Z = 0.000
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

    world = bpy.data.worlds.new("CadVerifyWorld")
    scene.world = world
    world.node_tree.nodes.clear()
    bg = world.node_tree.nodes.new("ShaderNodeBackground")
    wo = world.node_tree.nodes.new("ShaderNodeOutputWorld")
    world.node_tree.links.new(bg.outputs[0], wo.inputs[0])
    bg.inputs[0].default_value = (0.87, 0.89, 0.92, 1.0)
    bg.inputs[1].default_value = 1.15

    lights = []
    def add_area(name, loc, energy, color, size=4.0, aim=(0, 0, 0.86)):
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

    l_key = add_area("Key", (3.2, -3.8, 3.2), 200, (1.0, 0.99, 0.98), 4.2)
    l_fill = add_area("Fill", (-3.8, -2.0, 2.0), 155, (0.93, 0.96, 1.0), 4.8)
    l_rim = add_area("Rim", (0.2, 3.6, 2.8), 185, (1.0, 1.0, 1.0), 4.4)

    cam_data = bpy.data.cameras.new("CadCam")
    cam_data.lens = 55
    cam = bpy.data.objects.new("CadCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    center = Vector((0.0, 0.0, 0.86))
    dist = 3.50
    views = [
        ("front", (0.0, -dist, 0.90), center),
        ("side", (-dist, 0.0, 0.90), center),
        ("back", (0.0, dist, 0.90), center),
        ("threequarter", (dist * 0.60, -dist * 0.78, 0.98), center),
        ("macro_head", (0.58, -0.78, 1.78), (0.0, -0.02, 1.54)),
        ("macro_torso_front", (0.22, -1.16, 1.18), (0.0, -0.02, 1.18)),
        ("macro_torso_back", (0.58, 1.08, 1.38), (0.0, 0.02, 1.22)),
    ]
    for vname, loc, aim in views:
        cam.location = loc
        cam.rotation_euler = (Vector(aim) - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = os.path.join(VERIFY_DIR, f"cad2_wheeled_{vname}.png")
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

    cam.location = (dist * 0.56, -dist * 0.82, 0.98)
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(VERIFY_DIR, "cad2_wheeled_cyber.png")
    bpy.ops.render.render(write_still=True)

    for lo in lights:
        bpy.data.objects.remove(lo, do_unlink=True)
    bpy.data.objects.remove(cam, do_unlink=True)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = make_materials()
    build_torso_and_head(mats)
    build_arms(mats)
    build_pelvis_and_waist(mats)
    build_legs_and_wheels(mats)
    export_glb(OUT_PATH, use_draco=True)
    render_verification_views()
    print("CAD2_WHEELED_DONE")


if __name__ == "__main__":
    main()
