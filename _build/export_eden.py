"""Export the web models of the Eden project from the source Blender scene.

Run:  Blender -b "<...>/SAMUI 26 DEC.blend" --factory-startup --python _build/export_eden.py

Writes assets/models/eden/drone.glb (DRONE + BOUNDARY, photo texture only) and
units.glb (the villa types V1/V2/V3 with flat colours, instanced 65 times).
After re-exporting, bump the ?v= of data-drone / data-units in projects/eden.html.
"""
import os
import tempfile
import bpy
from mathutils import Matrix

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "models", "eden")
os.makedirs(OUT, exist_ok=True)

scene = bpy.context.scene


def fresh(name):
    col = bpy.data.collections.new(name)
    scene.collection.children.link(col)
    return col


def export(objs, path, **kw):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                              export_cameras=False, export_lights=False, export_animations=False,
                              export_extras=False, **kw)
    print("WROTE", path, round(os.path.getsize(path) / 1e6, 2), "MB")


def baked(src, name, world, col):
    """Copy of src's evaluated mesh with the world transform applied to the vertices."""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(src.evaluated_get(dg), depsgraph=dg)
    me.transform(world)
    if world.determinant() < 0:
        me.flip_normals()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    return o


# --- villas: three coloured prototypes, instanced 65 times ------------------------
# Flat colours sampled from the textures / colorize values of the source materials.
# The viewer keeps materials whose name starts with "v_"; v_glass is see-through.
PALETTE = {
    "v_concrete": ("#d6d3cc", 1.0),   # walls, terraces, soffits
    "v_wood": ("#9d8166", 1.0),       # parquet
    "v_slate": ("#3b3f3e", 1.0),      # roof tiles
    "v_tile": ("#5aaed0", 1.0),       # pool mosaic
    "v_post": ("#6c4b1f", 1.0),       # pergola posts
    "v_frame": ("#1d1a16", 1.0),      # window frames
    "v_glass": ("#a9d2df", 0.22),
    "v_water": ("#3fb6da", 0.85),     # not in the .blend: without it the scanned ground shows inside the basins
}
SOURCE = (("Straight Parquet", "v_wood"), ("Slate Roof", "v_slate"), ("Square Blue", "v_tile"),
          ("Concrete 002_05k.001", "v_post"), ("Concrete 002_05k.003", "v_frame"), ("Glass", "v_glass"),
          ("Concrete", "v_concrete"))


def lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def water(src, world, col):
    """Flat water surface just below the rim, shaped like the pool floor."""
    pts = [world @ v.co for v in src.data.vertices]
    low, rim = min(p.z for p in pts), max(p.z for p in pts)
    verts, faces = [], []
    for f in src.data.polygons:
        if all(pts[i].z < low + 0.05 for i in f.vertices):
            faces.append(range(len(verts), len(verts) + len(f.vertices)))
            verts.extend((pts[i].x, pts[i].y, rim - 0.12) for i in f.vertices)
    me = bpy.data.meshes.new("water")
    me.from_pydata(verts, [], [list(f) for f in faces])
    o = bpy.data.objects.new("water", me)
    col.objects.link(o)
    return o


def flat(name):
    hexa, alpha = PALETTE[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = [lin(int(hexa[i:i + 2], 16) / 255) for i in (1, 3, 5)] + [1]
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.08 if name == "v_glass" else 0.85
    bsdf.inputs["Alpha"].default_value = alpha
    if alpha < 1:
        mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = False
    return mat


flats = {n: flat(n) for n in PALETTE}
NAMES = ("V1", "V2", "V3")
# Bevel only multiplies polygons. The "Auto Smooth" node group on the V2 window frames
# evaluates to an empty mesh headless, so it is switched off too. The .blend is not saved.
for name in NAMES:
    for o in bpy.data.collections[name].all_objects:
        for mod in o.modifiers:
            if mod.type == "BEVEL" or (mod.type == "NODES" and mod.node_group and mod.node_group.name == "Auto Smooth"):
                mod.show_viewport = False
bpy.context.view_layer.update()

ucol = fresh("web_units")
protos = {}
for name in NAMES:
    c = bpy.data.collections[name]
    local = Matrix.Translation(-c.instance_offset)
    parts = []
    for m in c.all_objects:
        if m.type != "MESH":
            continue
        p = baked(m, "part", local @ m.matrix_world, ucol)
        used = [next((new for old, new in SOURCE if mat and mat.name.startswith(old)), "v_concrete")
                for mat in p.data.materials] or ["v_concrete"]
        index = [min(f.material_index, len(used) - 1) for f in p.data.polygons]
        p.data.materials.clear()
        for n in PALETTE:
            p.data.materials.append(flats[n])
        order = list(PALETTE)
        for f, i in zip(p.data.polygons, index):
            f.material_index = order.index(used[i])
        for uv in list(p.data.uv_layers):
            p.data.uv_layers.remove(uv)
        parts.append(p)
        if m.name.startswith("pool"):
            w = water(m, local @ m.matrix_world, ucol)
            for n in PALETTE:
                w.data.materials.append(flats[n])
            for f in w.data.polygons:
                f.material_index = list(PALETTE).index("v_water")
            parts.append(w)
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    protos[name] = joined.data
    protos[name].name = "villa_" + name
    print("PROTO", name, len(protos[name].polygons), "faces")
    bpy.data.objects.remove(joined)

villas = []
for e in [o for o in bpy.data.objects if o.instance_type == "COLLECTION" and o.instance_collection
          and o.instance_collection.name in NAMES]:
    o = bpy.data.objects.new("UNIT", protos[e.instance_collection.name])   # linked data -> one glTF mesh
    ucol.objects.link(o)
    o.matrix_world = e.matrix_world.copy()
    villas.append((o, e.matrix_world.copy()))
bpy.context.view_layer.update()
err = max(abs(o.matrix_world[r][c] - m[r][c]) for o, m in villas for r in range(4) for c in range(4))
export([o for o, _ in villas], os.path.join(OUT, "units.glb"), export_texcoords=False)
print("VILLAS", len(villas), "mirrored", sum(m.determinant() < 0 for _, m in villas), "transform error", round(err, 4))

# --- terrain + plot boundary ----------------------------------------------------
src = {n: bpy.data.objects[n] for n in ("DRONE", "BOUNDARY")}
worlds = {n: o.matrix_world.copy() for n, o in src.items()}
for n, o in src.items():
    o.name = n + "_src"
wcol = fresh("web_site")
drone = baked(src["DRONE"], "DRONE", worlds["DRONE"], wcol)
boundary = baked(src["BOUNDARY"], "BOUNDARY", worlds["BOUNDARY"], wcol)

img = next(n.image for n in src["DRONE"].material_slots[0].material.node_tree.nodes
           if n.type == "TEX_IMAGE" and n.image.name.startswith("1275"))


# re-encode the 4096 px photo texture: same resolution, about half the bytes
small = os.path.join(tempfile.mkdtemp(), "eden_terrain.jpg")
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 72
scene.view_settings.view_transform = "Standard"
img.save_render(small, scene=scene)
img = bpy.data.images.load(small)


def plain(name, image=None, color=(1, 1, 1, 1)):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Base Color"].default_value = color
    if image:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = image
        nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


for o, mat in ((drone, plain("terrain", img)), (boundary, plain("boundary"))):
    o.data.materials.clear()
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.material_index = 0
export([drone, boundary], os.path.join(OUT, "drone.glb"))
