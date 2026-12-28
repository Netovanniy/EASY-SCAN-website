"""Export the 360° viewpoints of the Eden project from the source Blender scene.

Run:  Blender -b "<...>/SAMUI 26 DEC.blend" --factory-startup --python _build/export_panos.py

In the .blend each viewpoint is an object "POS <n>" (collection PAN POS) and a World
environment texture labelled "POS <n>" whose Mapping node holds the panorama rotation.
Writes assets/models/eden/panos.json and web copies of the panoramas (4096x2048,
metadata stripped) to assets/img/eden-pano/. Needs cwebp, macOS sips and jpegoptim.
After re-exporting, bump VER here and the ?v= of data-panos in projects/eden.html.
"""
import json
import math
import os
import subprocess
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

VER = 1
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "img", "eden-pano")
os.makedirs(OUT, exist_ok=True)

drone = bpy.data.objects["DRONE"]
dg = bpy.context.evaluated_depsgraph_get()
me = drone.evaluated_get(dg).to_mesh()
terrain = BVHTree.FromPolygons([drone.matrix_world @ v.co for v in me.vertices], [list(p.vertices) for p in me.polygons])

points = []
textures = [n for n in bpy.data.worlds["World"].node_tree.nodes if n.type == "TEX_ENVIRONMENT"]
for tex in sorted(textures, key=lambda n: int(n.label.split()[-1])):
    n = int(tex.label.split()[-1])
    mapping = tex.inputs["Vector"].links[0].from_node
    pos = bpy.data.objects["POS %d" % n].matrix_world.translation
    ground = terrain.ray_cast(Vector((pos.x, pos.y, 500)), Vector((0, 0, -1)))[0]
    # a point at or below the scanned surface would see it from inside when villas are overlaid
    eye = max(pos.z, ground.z + 1.2) if ground else pos.z
    name = "%02d.webp" % n
    src = bpy.path.abspath(tex.image.filepath)
    # WebP from the 12000 px original: about half the bytes of JPEG at the same look
    subprocess.run(["cwebp", "-quiet", "-q", "65", "-m", "6", "-sharp_yuv", "-resize", "4096", "2048",
                    "-metadata", "none", src, "-o", os.path.join(OUT, name)], check=True)
    thumb = "t%02d.jpg" % n
    subprocess.run(["sips", "-Z", "256", "-s", "format", "jpeg", "-s", "formatOptions", "60", src,
                    "--out", os.path.join(OUT, thumb)], check=True, capture_output=True)
    subprocess.run(["jpegoptim", "-q", "--strip-all", os.path.join(OUT, thumb)], check=True)
    points.append({
        "n": n,
        "p": [round(pos.x, 3), round(eye, 3), round(-pos.y, 3)],                      # glTF axes
        "r": [round(math.degrees(a), 2) for a in mapping.inputs["Rotation"].default_value],  # Blender XYZ euler
        "img": "/assets/img/eden-pano/%s?v=%d" % (name, VER),
        "t": "/assets/img/eden-pano/%s?v=%d" % (thumb, VER),
    })

with open(os.path.join(ROOT, "assets", "models", "eden", "panos.json"), "w") as f:
    json.dump(points, f, separators=(",", ":"))
print("PANOS", len(points), round(sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT)) / 1e6, 1), "MB")
