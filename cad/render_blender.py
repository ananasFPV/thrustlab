"""
Photoreal renders of the ThrustLab assembly with Blender (bpy, Cycles).
Usage: python render_blender.py <out_dir_from_thrustlab.py> <png> <mode: assembled|exploded> [samples] [az] [el] [dist] [res_x] [res_y]
Writes <png> and <png>.labels.json (screen positions of part centres for call-outs).
"""
import json
import math
import os
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

out, png, mode = sys.argv[1], sys.argv[2], sys.argv[3]
samples = int(sys.argv[4]) if len(sys.argv) > 4 else 64
az = float(sys.argv[5]) if len(sys.argv) > 5 else -35
el = float(sys.argv[6]) if len(sys.argv) > 6 else 24
dist = float(sys.argv[7]) if len(sys.argv) > 7 else 0.9
rx = int(sys.argv[8]) if len(sys.argv) > 8 else 1920
ry = int(sys.argv[9]) if len(sys.argv) > 9 else 1200
S = 0.001  # mm -> m

meta = json.load(open(os.path.join(out, "parts.json")))
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------------------------------------------------------------- materials
def hex2rgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c] + [1]


PRESETS = {
    "alu_anod": dict(metal=0.85, rough=0.38), "alu_raw": dict(metal=1.0, rough=0.28),
    "alu_dark": dict(metal=0.8, rough=0.35), "alu_anod_color": dict(metal=0.8, rough=0.3),
    "steel": dict(metal=1.0, rough=0.18), "chrome": dict(metal=1.0, rough=0.08),
    "black_oxide": dict(metal=0.7, rough=0.4), "copper": dict(metal=1.0, rough=0.3),
    "brass": dict(metal=1.0, rough=0.25),
    "petg_orange": dict(metal=0.0, rough=0.42, coat=0.15), "petg_dark": dict(metal=0.0, rough=0.5, coat=0.1),
    "prop_plastic": dict(metal=0.0, rough=0.25, coat=0.4, sss=0.0),
    "rubber": dict(metal=0, rough=0.85), "silicone": dict(metal=0, rough=0.6),
    "pcb_green": dict(metal=0, rough=0.3, coat=0.5), "pcb_black": dict(metal=0, rough=0.3, coat=0.5),
    "pcb_red": dict(metal=0, rough=0.3, coat=0.5), "pcb_blue": dict(metal=0, rough=0.3, coat=0.5),
    "pcb_purple": dict(metal=0, rough=0.3, coat=0.5), "ic": dict(metal=0, rough=0.5),
    "shrink": dict(metal=0, rough=0.35, coat=0.3), "bakelite": dict(metal=0, rough=0.45),
    "cap": dict(metal=0.2, rough=0.35), "glass_dark": dict(metal=0, rough=0.05, coat=1.0),
    "plastic_yellow": dict(metal=0, rough=0.35), "plastic_red": dict(metal=0, rough=0.25, coat=0.4),
    "silicone_wire": dict(metal=0, rough=0.55), "cable": dict(metal=0, rough=0.6),
}
mats = {}


def material(name, color, kind):
    key = (color, kind)
    if key in mats:
        return mats[key]
    m = bpy.data.materials.new(f"{kind}_{color}")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    pr = PRESETS.get(kind, dict(metal=0, rough=0.5))
    b.inputs["Base Color"].default_value = hex2rgb(color)
    b.inputs["Metallic"].default_value = pr["metal"]
    b.inputs["Roughness"].default_value = pr["rough"]
    if "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = pr.get("coat", 0)
    mats[key] = m
    return m


# ---------------------------------------------------------------- import
objs = {}
for p in meta["parts"]:
    if mode == "exploded" and p["group"] == "wires":
        continue
    fn = os.path.join(out, "parts", p["name"] + ".stl")
    bpy.ops.wm.stl_import(filepath=fn)
    o = bpy.context.selected_objects[0]
    o.name = p["name"]
    o.scale = (S, S, S)
    if mode == "exploded":
        o.location = Vector(p["explode"]) * S
    me = o.data
    me.shade_smooth()
    try:
        me.set_sharp_from_angle(angle=math.radians(35))
    except Exception:
        pass
    o.data.materials.append(material(p["name"], p["color"], p["material"]))
    objs[p["name"]] = o

# bounds
bpy.context.view_layer.update()
mn = Vector((1e9, 1e9, 1e9))
mx = -mn
for o in objs.values():
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        mn = Vector(map(min, mn, w))
        mx = Vector(map(max, mx, w))
ctr = (mn + mx) / 2
floor_z = mn.z

# ---------------------------------------------------------------- studio
bpy.ops.mesh.primitive_plane_add(size=20, location=(ctr.x, ctr.y, floor_z))
floor = bpy.context.object
fm = bpy.data.materials.new("floor")
fm.use_nodes = True
fb = fm.node_tree.nodes["Principled BSDF"]
fb.inputs["Base Color"].default_value = (0.82, 0.83, 0.85, 1)
fb.inputs["Roughness"].default_value = 0.6
floor.data.materials.append(fm)
floor.is_shadow_catcher = True

world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (0.9, 0.91, 0.93, 1)
bg.inputs["Strength"].default_value = 0.25


def area(name, loc, energy, size, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.size = size
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(lo)
    lo.location = ctr + Vector(loc)
    d = ctr - lo.location
    lo.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


KEY = float(os.environ.get("KEY", "45"))
ka = math.radians(az - 50)
area("key", (0.6 * math.cos(ka), 0.6 * math.sin(ka), 0.75), KEY, 0.6, (1.0, 0.96, 0.9))
fa = math.radians(az + 70)
area("fill", (0.7 * math.cos(fa), 0.7 * math.sin(fa), 0.3), KEY * 0.35, 1.0, (0.88, 0.94, 1.0))
ra = math.radians(az + 180)
area("rim", (0.6 * math.cos(ra), 0.6 * math.sin(ra), 0.6), KEY * 0.8, 0.5)

# ---------------------------------------------------------------- camera
cam_d = bpy.data.cameras.new("cam")
cam_d.lens = 60
cam_d.sensor_fit = "VERTICAL"
cam_d.sensor_height = 24
cam = bpy.data.objects.new("cam", cam_d)
scene.collection.objects.link(cam)
a, e = math.radians(az), math.radians(el)
radius = (mx - mn).length / 2
if os.environ.get("TGT"):
    ctr = Vector([float(v) for v in os.environ["TGT"].split(",")]) * S
    radius = float(os.environ.get("RAD", "100")) * S
fov = 2 * math.atan(36 / 2 / cam_d.lens) * min(1, ry / rx) if False else 2 * math.atan(24 / 2 / cam_d.lens)
dist = dist * radius / math.sin(fov / 2)
cam.location = ctr + Vector((dist * math.cos(e) * math.cos(a), dist * math.cos(e) * math.sin(a), dist * math.sin(e)))
cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.camera = cam
cam_d.dof.use_dof = False
cam_d.shift_x = float(os.environ.get("SHIFTX", "0"))
cam_d.shift_y = float(os.environ.get("SHIFTY", "0"))

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = samples
scene.cycles.use_denoising = True
scene.render.resolution_x = rx
scene.render.resolution_y = ry
scene.render.film_transparent = True
try:
    scene.view_settings.view_transform = os.environ.get("VT", "AgX")
    scene.view_settings.look = os.environ.get("LOOK", "AgX - Punchy")
    scene.view_settings.exposure = float(os.environ.get("EXPO", "0"))
except Exception:
    pass
scene.render.filepath = png
bpy.ops.render.render(write_still=True)

labels = {}
for p in meta["parts"]:
    if p["name"] not in objs:
        continue
    c = Vector(p["center"]) * S + (Vector(p["explode"]) * S if mode == "exploded" else Vector())
    v = world_to_camera_view(scene, cam, c)
    labels[p["name"]] = dict(x=v.x * rx, y=(1 - v.y) * ry, label=p["label"], depth=v.z)
json.dump(labels, open(png + ".labels.json", "w"), ensure_ascii=False, indent=1)
print("done", png)
