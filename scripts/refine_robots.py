"""
Blender 5.3.1 Robot Refinement & Multi-Angle Verification Pipeline (v2: Flagship Matte-Satin)
Usage:
  /opt/homebrew/bin/blender --background --python scripts/refine_robots.py
  Optional args after '--': --only humanoid|wheeled  --no-draco
"""

import os
import sys
import argparse
import numpy as np
import bpy
import mathutils

PROJECT_DIR = "/Users/ethan/Documents/CodeHub/github/robot-model"
RAW_DIR = os.path.join(PROJECT_DIR, "assets", "raw_models")
OUT_DIR = os.path.join(PROJECT_DIR, "public", "models")
VERIFY_DIR = "/Users/ethan/.gemini/antigravity/brain/a3664bde-1695-4d65-9b87-18c70195fd44/verify"
TEX_TMP_DIR = os.path.join(VERIFY_DIR, "tex_debug")

ROBOT_SPECS = {
    "humanoid": {
        "raw_file": "robot_humanoid_500k.glb",
        "out_file": "robot_humanoid.glb",
        "target_height": 1.76,
        "target_faces": 90000,
    },
    "wheeled": {
        "raw_file": "robot_wheeled_500k.glb",
        "out_file": "robot_wheeled.glb",
        "target_height": 1.72,
        "target_faces": 95000,
    },
}


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def dilate_mask(mask, radius=3):
    out = mask.copy()
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dx == 0 and dy == 0:
                continue
            shifted = np.roll(np.roll(mask, dy, axis=0), dx, axis=1)
            out = np.maximum(out, shifted)
    return out


def img_to_numpy(img, size=2048):
    if img.size[0] != size or img.size[1] != size:
        img.scale(size, size)
    buf = np.empty(size * size * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    return buf.reshape((size, size, 4))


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


def cleanup_and_normalize_mesh(target_height, target_faces):
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    if not meshes:
        raise RuntimeError("No mesh objects found in imported GLB!")

    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()

    obj = bpy.context.view_layer.objects.active
    mesh = obj.data

    orig_verts = len(mesh.vertices)
    orig_polys = len(mesh.polygons)
    print(f"  [Geometry] Imported: verts={orig_verts}, polys={orig_polys}")

    # Clear broken custom split normals & force smooth shading across all polygons
    if mesh.has_custom_normals:
        try:
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        except Exception as e:
            print(f"  [Warning] Could not clear custom normals: {e}")

    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()

    # NOTE: Do NOT apply vertex-moving Smooth/Laplacian modifiers on Hunyuan3D raw exports
    # because UV islands have split open boundary vertices; vertex smoothing pulls adjacent
    # UV islands apart and causes dark seam cracks. Surface ripple flattening is handled
    # cleanly in shader/normal space (82% normal denoising + uniform matte-satin roughness).

    # Curvature-preserving decimation to smooth WebGL budget
    if orig_polys > target_faces * 1.15:
        ratio = float(target_faces) / float(orig_polys)
        mod = obj.modifiers.new(name="SmoothDecimate", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = max(0.05, min(0.95, ratio))
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        mesh = obj.data
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        mesh.update()
        print(f"  [Geometry] After Decimate: verts={len(mesh.vertices)}, polys={len(mesh.polygons)}")
    else:
        print(f"  [Geometry] Keeping full polygon count ({orig_polys})")

    # Re-center origin, scale uniformly to target_height, rest bottom flush at Z=0
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bbox = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
    height = max(max(v.z for v in bbox) - min(v.z for v in bbox), 1e-5)
    scale = target_height / height
    obj.scale = (scale, scale, scale)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    bbox = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
    cx = (min(v.x for v in bbox) + max(v.x for v in bbox)) / 2.0
    cy = (min(v.y for v in bbox) + max(v.y for v in bbox)) / 2.0
    min_z = min(v.z for v in bbox)
    obj.location = (-cx, -cy, -min_z)
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

    bbox = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
    print(
        f"  [Bounds] X:[{min(v.x for v in bbox):.3f},{max(v.x for v in bbox):.3f}] "
        f"Y:[{min(v.y for v in bbox):.3f},{max(v.y for v in bbox):.3f}] "
        f"Z:[{min(v.z for v in bbox):.3f},{max(v.z for v in bbox):.3f}]"
    )
    return obj


def rasterize_3d_zone_masks(obj, kind, tex_size=2048):
    """
    Rasterize normalized 3D polygon locations into UV masks so optical glass
    clearcoat stays strictly on the head front visor/camera pod and rubber
    roughness stays strictly on tires/soles.
    """
    mesh = obj.data
    uv_layer = mesh.uv_layers.active
    if not uv_layer:
        zeros = np.zeros((tex_size, tex_size), dtype=np.float32)
        return zeros, zeros

    uv_data = uv_layer.data
    polys = mesh.polygons
    n_polys = len(polys)

    # Read centers & vertices
    verts_co = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", verts_co)
    verts_co = verts_co.reshape((-1, 3))

    head_mask = np.zeros((tex_size, tex_size), dtype=np.float32)
    tire_mask = np.zeros((tex_size, tex_size), dtype=np.float32)

    head_hits = 0
    tire_hits = 0

    for p in polys:
        center = verts_co[list(p.vertices)].mean(axis=0)
        cx, cy, cz = float(center[0]), float(center[1]), float(center[2])

        if kind == "humanoid":
            is_head_front = (cz > 1.40 and cy < 0.03)
            is_tire_sole = (cz < 0.045)
        else:
            is_head_front = (cz > 1.18 and cy < 0.09)
            is_tire_sole = (cz < 0.34 and abs(cx) > 0.16)

        if not (is_head_front or is_tire_sole):
            continue

        # UV bounding box for polygon
        us = []
        vs = []
        for li in p.loop_indices:
            uv = uv_data[li].uv
            us.append(uv[0])
            vs.append(uv[1])
        u0 = max(0, min(tex_size - 1, int(np.floor(min(us) * (tex_size - 1)))))
        u1 = max(0, min(tex_size - 1, int(np.ceil(max(us) * (tex_size - 1)))))
        v0 = max(0, min(tex_size - 1, int(np.floor(min(vs) * (tex_size - 1)))))
        v1 = max(0, min(tex_size - 1, int(np.ceil(max(vs) * (tex_size - 1)))))

        # Guard against huge seam-wrapping triangles
        if (u1 - u0) > tex_size // 8 or (v1 - v0) > tex_size // 8:
            continue

        if is_head_front:
            head_mask[v0:v1 + 1, u0:u1 + 1] = 1.0
            head_hits += 1
        if is_tire_sole:
            tire_mask[v0:v1 + 1, u0:u1 + 1] = 1.0
            tire_hits += 1

    # Slight dilation to seal tiny UV seam margins
    head_mask = dilate_mask(head_mask, radius=3)
    tire_mask = dilate_mask(tire_mask, radius=3)
    print(
        f"  [ZoneMasks] polys={n_polys}, head_front={head_hits} ({head_mask.mean()*100:.2f}% UV), "
        f"tire_sole={tire_hits} ({tire_mask.mean()*100:.2f}% UV)"
    )
    return head_mask, tire_mask


def upgrade_pbr_materials(kind, obj):
    tex_size = 2048
    if not obj.data.materials:
        print("  [Warning] No materials found on mesh.")
        return

    mat = obj.data.materials[0]
    info = find_material_textures(mat)
    bsdf = info["bsdf"]
    base_img = info["base_color"]
    orm_img = info["orm"]
    norm_img = info["normal"]

    if not bsdf or not base_img:
        print("  [Warning] Missing Principled BSDF or BaseColor texture; skipping pixel upgrade.")
        return

    print(f"  [Texture] Processing {mat.name}: base={base_img.size[0]}x{base_img.size[1]}, cs={base_img.colorspace_settings.name}")
    base_rgba = img_to_numpy(base_img, size=tex_size)
    rgb = np.clip(base_rgba[..., :3], 0.0, 1.0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]

    max_c = np.maximum(np.maximum(r, g), b)
    min_c = np.minimum(np.minimum(r, g), b)
    sat = np.divide(max_c - min_c, max_c, out=np.zeros_like(max_c), where=max_c > 1e-5)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b

    # 3D-space UV zone masks (strict separation of visor glass vs tires vs body)
    head_front_mask, tire_sole_mask = rasterize_3d_zone_masks(obj, kind, tex_size=tex_size)

    # 1. Cyan LED Emissive Mask Extraction
    cyan_score = (
        smoothstep(0.42, 0.72, b)
        * smoothstep(0.32, 0.62, g)
        * smoothstep(0.08, 0.22, b - r)
        * smoothstep(0.02, 0.14, g - r)
    )
    cyan_pct = float(np.mean(cyan_score > 0.25)) * 100.0
    if cyan_pct > 1.5:
        cyan_score = (
            smoothstep(0.58, 0.85, b)
            * smoothstep(0.46, 0.75, g)
            * smoothstep(0.18, 0.32, b - r)
        )
        cyan_pct = float(np.mean(cyan_score > 0.25)) * 100.0
    print(f"  [Emissive] Detected cyan LED pixel coverage: {cyan_pct:.3f}%")

    emissive_rgba = np.ones((tex_size, tex_size, 4), dtype=np.float32)
    emissive_rgba[..., 0] = cyan_score * 0.18
    emissive_rgba[..., 1] = cyan_score * 0.90
    emissive_rgba[..., 2] = cyan_score * 1.00

    # 2. Strict 4-Zone Surface Masks
    # Visor optical glass: ONLY dark pixels inside head-front zone
    visor_glass = head_front_mask * (1.0 - smoothstep(0.08, 0.20, lum)) * (1.0 - cyan_score)
    # Rubber tires & soles: ONLY dark/mid-dark pixels inside tire/sole zone
    rubber_mask = tire_sole_mask * (1.0 - smoothstep(0.28, 0.46, lum)) * (1.0 - cyan_score)
    # White engineering shell: bright low-saturation pixels outside LEDs
    armor_mask = smoothstep(0.50, 0.68, lum) * (1.0 - smoothstep(0.10, 0.24, sat)) * (1.0 - cyan_score)
    # Anodized bead-blasted gunmetal joints: mid-dark neutral pixels outside visor/rubber/armor
    metal_mask = (
        smoothstep(0.07, 0.15, lum)
        * (1.0 - smoothstep(0.38, 0.52, lum))
        * (1.0 - smoothstep(0.12, 0.25, sat))
        * (1.0 - visor_glass)
        * (1.0 - rubber_mask)
        * (1.0 - cyan_score)
    )

    print(
        f"  [4-Zone Coverage] armor={armor_mask.mean()*100:.1f}%, metal={metal_mask.mean()*100:.1f}%, "
        f"rubber={rubber_mask.mean()*100:.2f}%, visor_glass={visor_glass.mean()*100:.2f}%"
    )

    # 3. BaseColor De-blotching (Uniform Flagship Ceramic-White Engineering Shell)
    # Compress uneven AI shadow blotches smoothly toward clean neutral-cool white (0.85, 0.87, 0.89),
    # while keeping darker seam grooves untouched (armor_mask drops near dark panel lines).
    target_white = np.array([0.85, 0.87, 0.89], dtype=np.float32)
    deblotched = rgb * 0.40 + target_white * 0.60
    lifted_rgb = rgb * (1.0 - armor_mask[..., None]) + deblotched * armor_mask[..., None]

    # Slightly deepen bead-blasted gunmetal joints for crisp hardware contrast
    lifted_rgb = lifted_rgb * (1.0 - metal_mask[..., None] * 0.14)
    # Keep rubber tire blacks rich & clean
    lifted_rgb = lifted_rgb * (1.0 - rubber_mask[..., None] * 0.18)

    base_out_rgba = np.ones((tex_size, tex_size, 4), dtype=np.float32)
    base_out_rgba[..., :3] = lifted_rgb

    # 4. Strict 4-Zone ORM Map (glTF: R=AO, G=Roughness, B=Metallic)
    if orm_img is not None:
        orig_orm = img_to_numpy(orm_img, size=tex_size)
        ao = orig_orm[..., 0]
        if float(np.mean(ao)) < 0.1:
            ao = np.ones_like(lum)
    else:
        ao = np.ones_like(lum)

    # Base default: soft matte-satin engineering plastic
    roughness = np.full_like(lum, 0.48)
    metallic = np.full_like(lum, 0.04)

    # White armor: velvety matte-satin PC/ABS / bead-blasted ceramic white
    roughness = roughness * (1.0 - armor_mask) + 0.46 * armor_mask
    metallic = metallic * (1.0 - armor_mask) + 0.03 * armor_mask

    # Gunmetal joints: anodized bead-blasted aluminum (NO chrome grease!)
    roughness = roughness * (1.0 - metal_mask) + 0.45 * metal_mask
    metallic = metallic * (1.0 - metal_mask) + 0.72 * metal_mask

    # Rubber tires & soles: pure matte black rubber
    roughness = roughness * (1.0 - rubber_mask) + 0.85 * rubber_mask
    metallic = metallic * (1.0 - rubber_mask) + 0.02 * rubber_mask

    # Visor / Face Screen: ONLY mirror-glossy smoked optical glass
    roughness = roughness * (1.0 - visor_glass) + 0.05 * visor_glass
    metallic = metallic * (1.0 - visor_glass) + 0.12 * visor_glass

    # Cyan LED eyes / chest bar
    roughness = roughness * (1.0 - cyan_score) + 0.12 * cyan_score
    metallic = metallic * (1.0 - cyan_score) + 0.0 * cyan_score

    orm_out_rgba = np.ones((tex_size, tex_size, 4), dtype=np.float32)
    orm_out_rgba[..., 0] = ao
    orm_out_rgba[..., 1] = np.clip(roughness, 0.04, 0.95)
    orm_out_rgba[..., 2] = np.clip(metallic, 0.0, 0.90)

    # 5. Per-Pixel Clearcoat Texture (ONLY visor optical glass = 1.0, everything else = 0.0!)
    clearcoat_val = np.clip(visor_glass, 0.0, 1.0)
    clearcoat_rgba = np.ones((tex_size, tex_size, 4), dtype=np.float32)
    clearcoat_rgba[..., 0] = clearcoat_val
    clearcoat_rgba[..., 1] = clearcoat_val
    clearcoat_rgba[..., 2] = clearcoat_val

    # 6. Normal Map Denoising (flatten wavy ripples on white shells, preserve seams/joints/treads)
    new_norm_img = None
    if norm_img is not None:
        norm_rgba = img_to_numpy(norm_img, size=tex_size)
        n_rgb = norm_rgba[..., :3]
        flat_n = np.array([0.5, 0.5, 1.0], dtype=np.float32)
        dampen = armor_mask[..., None] * 0.82 + visor_glass[..., None] * 0.70
        norm_out = np.ones((tex_size, tex_size, 4), dtype=np.float32)
        norm_out[..., :3] = n_rgb * (1.0 - dampen) + flat_n * dampen
        new_norm_img = numpy_to_new_img(
            f"{kind}_normal_refined",
            norm_out,
            colorspace="Non-Color",
            save_path=os.path.join(TEX_TMP_DIR, f"{kind}_normal.png"),
        )
        print("  [Normal] Dampened noisy bumps 82% on white shells & 70% on visor glass")

    os.makedirs(TEX_TMP_DIR, exist_ok=True)
    new_base_img = numpy_to_new_img(
        f"{kind}_basecolor_refined",
        base_out_rgba,
        colorspace="sRGB",
        save_path=os.path.join(TEX_TMP_DIR, f"{kind}_basecolor.png"),
    )
    new_orm_img = numpy_to_new_img(
        f"{kind}_orm_refined",
        orm_out_rgba,
        colorspace="Non-Color",
        save_path=os.path.join(TEX_TMP_DIR, f"{kind}_orm.png"),
    )
    new_emit_img = numpy_to_new_img(
        f"{kind}_emissive_refined",
        emissive_rgba,
        colorspace="sRGB",
        save_path=os.path.join(TEX_TMP_DIR, f"{kind}_emissive.png"),
    )
    new_coat_img = numpy_to_new_img(
        f"{kind}_clearcoat_refined",
        clearcoat_rgba,
        colorspace="Non-Color",
        save_path=os.path.join(TEX_TMP_DIR, f"{kind}_clearcoat.png"),
    )

    # Rebuild clean glTF-friendly Principled BSDF node tree
    nt = mat.node_tree
    nt.nodes.clear()

    out_node = nt.nodes.new("ShaderNodeOutputMaterial")
    out_node.location = (620, 0)

    bsdf_node = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf_node.location = (250, 0)
    nt.links.new(bsdf_node.outputs["BSDF"], out_node.inputs["Surface"])

    tex_base = nt.nodes.new("ShaderNodeTexImage")
    tex_base.image = new_base_img
    tex_base.location = (-360, 280)
    nt.links.new(tex_base.outputs["Color"], bsdf_node.inputs["Base Color"])

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = new_orm_img
    tex_orm.location = (-360, -20)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-60, -20)
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf_node.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf_node.inputs["Metallic"])

    tex_emit = nt.nodes.new("ShaderNodeTexImage")
    tex_emit.image = new_emit_img
    tex_emit.location = (-360, -320)
    nt.links.new(tex_emit.outputs["Color"], bsdf_node.inputs["Emission Color"])
    bsdf_node.inputs["Emission Strength"].default_value = 2.6

    if "Coat Weight" in bsdf_node.inputs:
        tex_coat = nt.nodes.new("ShaderNodeTexImage")
        tex_coat.image = new_coat_img
        tex_coat.location = (-360, -600)
        nt.links.new(tex_coat.outputs["Color"], bsdf_node.inputs["Coat Weight"])
    if "Coat Roughness" in bsdf_node.inputs:
        bsdf_node.inputs["Coat Roughness"].default_value = 0.05

    if new_norm_img is not None:
        tex_norm = nt.nodes.new("ShaderNodeTexImage")
        tex_norm.image = new_norm_img
        tex_norm.location = (-360, -880)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-60, -880)
        nmap.inputs["Strength"].default_value = 0.45
        nt.links.new(tex_norm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf_node.inputs["Normal"])


def render_verification_views(kind, obj):
    os.makedirs(VERIFY_DIR, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 768
    scene.render.resolution_y = 768
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"

    bbox = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
    min_z = min(v.z for v in bbox)
    max_z = max(v.z for v in bbox)
    center = mathutils.Vector((0.0, 0.0, (min_z + max_z) / 2.0))
    h = max_z - min_z

    # Large wrap-around soft product studio world
    world = bpy.data.worlds.new("VerifyWorld")
    scene.world = world
    world.node_tree.nodes.clear()
    bg = world.node_tree.nodes.new("ShaderNodeBackground")
    wo = world.node_tree.nodes.new("ShaderNodeOutputWorld")
    world.node_tree.links.new(bg.outputs[0], wo.inputs[0])
    bg.inputs[0].default_value = (0.86, 0.88, 0.90, 1.0)
    bg.inputs[1].default_value = 1.15

    lights = []

    def add_area(name, loc, energy, color, size=4.0, aim=center):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.color = color
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = loc
        direction = aim - lo.location
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        lights.append(lo)
        return lo

    l_key = add_area("Key", (3.2, -3.8, 3.2), 200, (1.0, 0.99, 0.98), 4.2)
    l_fill = add_area("Fill", (-3.8, -2.2, 2.0), 160, (0.94, 0.97, 1.0), 4.8)
    l_rim = add_area("Rim", (0.2, 3.8, 2.8), 180, (1.0, 1.0, 1.0), 4.4)

    cam_data = bpy.data.cameras.new("VerifyCam")
    cam_data.lens = 55
    cam = bpy.data.objects.new("VerifyCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    dist = h * 2.05
    studio_angles = [
        ("front", (0.0, -dist, center.z + 0.04), center),
        ("side", (-dist, 0.0, center.z + 0.04), center),
        ("back", (0.0, dist, center.z + 0.04), center),
        ("threequarter", (dist * 0.62, -dist * 0.78, center.z + 0.14), center),
        # Close-up back/side 3/4 matching user's uploaded critique screenshot angle
        (
            "closeup_back",
            (dist * 0.44, dist * 0.48, center.z + 0.36),
            mathutils.Vector((0.0, 0.0, center.z + 0.24)),
        ),
    ]
    for aname, loc, aim in studio_angles:
        cam.location = loc
        direction = aim - cam.location
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = os.path.join(VERIFY_DIR, f"{kind}_refined_{aname}.png")
        bpy.ops.render.render(write_still=True)

    # Cyber Neon 3/4 Hero Verification Render
    bg.inputs[0].default_value = (0.015, 0.025, 0.055, 1.0)
    bg.inputs[1].default_value = 0.65
    l_key.data.energy = 110
    l_key.data.color = (0.78, 0.89, 1.0)
    l_fill.data.energy = 260
    l_fill.data.color = (0.05, 0.85, 1.0)
    l_fill.location = (-3.6, -1.0, 1.9)
    l_fill.data.size = 4.5
    l_fill.rotation_euler = (center - l_fill.location).to_track_quat("-Z", "Y").to_euler()
    l_rim.data.energy = 300
    l_rim.data.color = (0.88, 0.22, 1.0)
    l_rim.location = (3.6, 1.8, 2.0)
    l_rim.data.size = 4.5
    l_rim.rotation_euler = (center - l_rim.location).to_track_quat("-Z", "Y").to_euler()

    cam.location = (dist * 0.56, -dist * 0.82, center.z + 0.12)
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(VERIFY_DIR, f"{kind}_refined_cyber.png")
    bpy.ops.render.render(write_still=True)

    for lo in lights:
        bpy.data.objects.remove(lo, do_unlink=True)
    bpy.data.objects.remove(cam, do_unlink=True)


def process_robot(kind, use_draco=True):
    spec = ROBOT_SPECS[kind]
    raw_path = os.path.join(RAW_DIR, spec["raw_file"])
    out_path = os.path.join(OUT_DIR, spec["out_file"])

    if not os.path.exists(raw_path):
        raise FileNotFoundError(f"Raw GLB not found: {raw_path}")

    print(f"\n========== Refining {kind.upper()} (v2 Flagship Matte-Satin) ==========")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=raw_path)

    obj = cleanup_and_normalize_mesh(spec["target_height"], spec["target_faces"])
    upgrade_pbr_materials(kind, obj)

    os.makedirs(OUT_DIR, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_draco_mesh_compression_enable=use_draco,
        export_draco_mesh_compression_level=6,
    )
    size_mb = os.path.getsize(out_path) / (1024 * 1024)
    print(f"  [Export] Saved {out_path} ({size_mb:.2f} MB, draco={use_draco})")

    render_verification_views(kind, obj)
    print(f"  [Verify] Rendered 6 angles for {kind} to {VERIFY_DIR}")


def main():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []

    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["humanoid", "wheeled"], default=None)
    parser.add_argument("--no-draco", action="store_true")
    args = parser.parse_args(argv)

    targets = [args.only] if args.only else ["wheeled", "humanoid"]
    for kind in targets:
        process_robot(kind, use_draco=not args.no_draco)

    print("\nALL_REFINED_V2_DONE")


if __name__ == "__main__":
    main()
