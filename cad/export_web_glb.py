"""Build a light, coloured GLB for web viewers (decimated). Usage: python export_web_glb.py <out_dir> <glb>"""
import json, math, os, sys
import bpy
out, glb = sys.argv[1], sys.argv[2]
meta = json.load(open(os.path.join(out, "parts.json")))
bpy.ops.wm.read_factory_settings(use_empty=True)
def lin(h):
    h = h.lstrip("#"); c = [int(h[i:i+2], 16)/255 for i in (0, 2, 4)]
    return [((x+0.055)/1.055)**2.4 if x > 0.04045 else x/12.92 for x in c] + [1]
METAL = {"alu_anod":.8,"alu_raw":1,"alu_dark":.8,"alu_anod_color":.8,"steel":1,"chrome":1,"black_oxide":.6,"copper":1,"brass":1}
mats = {}
for p in meta["parts"]:
    bpy.ops.wm.stl_import(filepath=os.path.join(out, "parts", p["name"] + ".stl"))
    o = bpy.context.selected_objects[0]; o.name = p["name"]
    o.scale = (0.001,)*3
    n = len(o.data.polygons)
    if n > 3000:
        m = o.modifiers.new("dec", "DECIMATE"); m.ratio = max(0.08, 3000 / n)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier="dec")
    o.data.shade_smooth()
    try: o.data.set_sharp_from_angle(angle=math.radians(35))
    except Exception: pass
    k = (p["color"], p["material"])
    if k not in mats:
        mt = bpy.data.materials.new(p["material"] + p["color"]); mt.use_nodes = True
        b = mt.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = lin(p["color"])
        b.inputs["Metallic"].default_value = METAL.get(p["material"], 0)
        b.inputs["Roughness"].default_value = 0.35
        mats[k] = mt
    o.data.materials.append(mats[k])
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.transform_apply(scale=True)
bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", use_selection=False, export_yup=True)
print("glb", os.path.getsize(glb))
