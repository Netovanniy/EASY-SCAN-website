"""Export the web models of the Eden project from the source Blender scene.

Run:  Blender -b "<...>/SAMUI 26 DEC.blend" --factory-startup --python _build/export_eden.py

Writes assets/models/eden/drone.glb (DRONE + BOUNDARY, photo texture only) and
units.glb (the villa instances V1/V2/V3 joined into one mesh).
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


# --- villa instances -> one mesh ------------------------------------------------
ucol = fresh("web_units")
parts = []
# Web massing: window frames (wireframe/bevel) collapse to flat glazing panes and the
# skin-modifier trellis is dropped, otherwise 65 villas weigh 14 MB. The .blend is not saved.
for name in ("V1", "V2", "V3"):
    for o in bpy.data.collections[name].all_objects:
        for mod in o.modifiers:
            if mod.type in ("WIREFRAME", "BEVEL", "SKIN"):
                mod.show_viewport = False
bpy.context.view_layer.update()
for e in [o for o in bpy.data.objects if o.instance_type == "COLLECTION" and o.instance_collection
          and o.instance_collection.name in ("V1", "V2", "V3")]:
    c = e.instance_collection
    base = e.matrix_world @ Matrix.Translation(-c.instance_offset)
    for m in c.all_objects:
        if m.type == "MESH":
            parts.append(baked(m, "part", base @ m.matrix_world, ucol))
count = len([o for o in bpy.data.objects if o.instance_type == "COLLECTION" and o.instance_collection
             and o.instance_collection.name in ("V1", "V2", "V3")])
for p in parts:
    p.data.materials.clear()
    for uv in list(p.data.uv_layers):
        p.data.uv_layers.remove(uv)
bpy.ops.object.select_all(action="DESELECT")
for p in parts:
    p.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
bpy.ops.object.join()
units = bpy.context.view_layer.objects.active
units.name = "UNITS"
export([units], os.path.join(OUT, "units.glb"), export_materials="NONE", export_texcoords=False)
print("VILLAS", count)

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
