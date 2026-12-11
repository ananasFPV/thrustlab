"""
ThrustLab — simplified VERTICAL thrust stand (motor pushes down into the table).

Why vertical: a bar load cell is made for vertical loads; the motor sits directly on its free end,
so there is no lever, no bearings, no shaft (their friction / play was the main error source of v1).
Calibration = put a known weight on the motor plate. Motor weight is simply tared.
The propeller blows air UP, so the table is on the inflow side (no ground effect on the outflow).
Prop plane is >= 1 prop diameter above the table for props up to 10".

CadQuery 2.x.   python thrustlab_v2.py [outdir]
Outputs outdir/parts/*.stl (assembled position), outdir/print/*.stl|.step (printable parts at origin),
outdir/thrustlab_v2_assembly.step, outdir/parts.json (colour, explode vector, label).
Coordinates: Z up, table top at Z = 0, motor axis on X = Y = 0. Units mm.
"""
import json
import math
import os
import sys

import cadquery as cq

P = dict(
    base=(240.0, 160.0, 10.0),   # printed base plate L x W x T (clamps to table with 2 C-clamps)
    col_x=-92.0,                 # 2020 column position
    col_top=200.0,
    cell_len=80.0, cell_w=12.7,  # TAL220-type bar load cell, 5 kg
    cell_z=212.0,                # load cell centre height
    prop_d=177.8,                # 7" prop for the render (stand works up to 10")
    guard_clear=25.0,
)
parts = []


def add(name, shape, color, label=None, explode=(0, 0, 0), printed=False, opacity=1.0):
    parts.append(dict(name=name, shape=shape, color=color, label=label, explode=list(explode),
                      printed=printed, opacity=opacity))


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cz(r, z0, z1, x=0.0, y=0.0):
    return cq.Workplane("XY").circle(r).extrude(z1 - z0).translate((x, y, z0))


def cx(r, x0, x1, y=0.0, z=0.0):
    return cq.Workplane("YZ").circle(r).extrude(x1 - x0).translate((x0, y, z))


def cy(r, y0, y1, x=0.0, z=0.0):
    return cq.Workplane("XZ").circle(r).extrude(-(y1 - y0)).translate((x, y0, z))


L, Wd, T = P["base"]
BX0, BX1 = -135.0, -135.0 + L
CW, CL, CZ = P["cell_w"], P["cell_len"], P["cell_z"]
CELL_X1 = 6.0 + 12.5                     # free end (motor axis at x=0 over the free-end screw pair)
CELL_X0 = CELL_X1 - CL
COLX = P["col_x"]

# ---------------------------------------------------------------- base plate (printed)
base = box(BX0, BX1, -Wd / 2, Wd / 2, 0, T).edges("|Z").fillet(14).edges(">Z").fillet(1.5)
base = base.cut(box(COLX - 10.2, COLX + 10.2, -10.2, 10.2, T - 4, T + 1))          # column pocket
for (x, y) in [(BX0 + 18, -Wd / 2 + 18), (BX0 + 18, Wd / 2 - 18)]:
    base = base.cut(box(x - 12, x + 12, y - 6, y + 6, -1, T + 1).edges("|Z").fillet(5))  # C-clamp windows
# ribs/lightening pockets underneath
for x in (-20, 40):
    base = base.cut(box(x - 22, x + 22, -55, 55, -1, 5).edges("|Z").fillet(6))
add("base", base, "#ff6a13", "Основа PETG (кріпиться до столу струбцинами)", (0, 0, -60), True)
for (x, y) in [(BX0 + 15, 0), (BX1 - 15, -Wd / 2 + 15), (BX1 - 15, Wd / 2 - 15), (BX0 + 45, -Wd / 2 + 15)]:
    add(f"foot_{int(x)}_{int(y)}", cz(8, -4, 0, x, y), "#1b1b1b", "Гумові ніжки", (0, 0, -80))


# ---------------------------------------------------------------- 2020 column + foot gusset
def extrusion(z0, z1):
    s = cq.Workplane("XY").rect(20, 20).extrude(z1 - z0)
    for ang in (0, 90, 180, 270):
        slot = box(7, 11, -3.1, 3.1, -1, z1 - z0 + 1).rotate((0, 0, 0), (0, 0, 1), ang)
        s = s.cut(slot)
    s = s.cut(cz(2.1, -1, z1 - z0 + 1))
    return s.edges("|Z").fillet(0.8).translate((COLX, 0, z0))


add("column", extrusion(T - 4, P["col_top"]), "#c9ccd1", "Стійка: профіль 2020 × 200 мм", (-70, 0, 0))
gus = (cq.Workplane("XZ").polyline([(0, 0), (34, 0), (0, 40)]).close().extrude(6).translate((0, 3, 0)))
for ang in (0, 180):
    g = gus.rotate((0, 0, 0), (0, 0, 1), ang).translate((COLX + (10 if ang == 0 else -10), 0, T))
    add(f"gusset_{ang}", g, "#ff6a13", "Косинки стійки PETG", (-70, 0, -30), True)

# ---------------------------------------------------------------- top block: clamps fixed end of the cell
TB_Z0, TB_Z1 = P["col_top"] - 30, CZ + CW / 2 + 8
tb = box(COLX - 16, CELL_X0 + 26, -16, 16, TB_Z0, TB_Z1).edges("|Z").fillet(4)
tb = tb.cut(box(COLX - 10.3, COLX + 10.3, -10.3, 10.3, TB_Z0 - 1, P["col_top"]))   # sits on column
tb = tb.cut(box(CELL_X0 - 1, CELL_X0 + 25.5, -CW / 2 - .2, CW / 2 + .2, CZ - CW / 2 - .2, CZ + CW / 2 + .2))
tb = tb.cut(box(CELL_X0 + 25, CELL_X0 + 40, -20, 20, CZ - CW / 2 - 0.2, TB_Z1 + 1))  # clearance over gauge area
for xs in (CELL_X0 + 5, CELL_X0 + 20):
    tb = tb.cut(cz(2.7, CZ - 30, TB_Z1 + 1, xs, 0)).cut(cz(4.6, TB_Z1 - 5, TB_Z1 + 1, xs, 0))
add("top_block", tb, "#ff6a13", "Тримач датчика PETG (фіксований кінець)", (-60, 0, 30), True)


# ---------------------------------------------------------------- load cell (horizontal, senses Z)
def load_cell():
    c = box(CELL_X0, CELL_X1, -CW / 2, CW / 2, CZ - CW / 2, CZ + CW / 2).edges("|X").fillet(0.6)
    for x in (CELL_X0 + 5, CELL_X0 + 20, CELL_X1 - 20, CELL_X1 - 5):
        c = c.cut(cz(2.5, CZ - CW, CZ + CW, x, 0))
    mid = (CELL_X0 + CELL_X1) / 2
    c = c.cut(cy(5.0, -CW, CW, mid - 5, CZ)).cut(cy(5.0, -CW, CW, mid + 5, CZ))
    c = c.cut(box(mid - 5, mid + 5, -CW, CW, CZ - 1.2, CZ + 1.2))
    return c


add("load_cell", load_cell(), "#b8bcc2", "Тензодатчик 5 кг (вимір тяги)", (0, 0, 40))
mid = (CELL_X0 + CELL_X1) / 2
add("cell_gauge", box(mid - 9, mid + 9, -4.5, 4.5, CZ + CW / 2, CZ + CW / 2 + 1.2), "#f1eee2", None, (0, 0, 40))
for xs in (CELL_X0 + 5, CELL_X0 + 20):
    s = cz(4, TB_Z1 - 5, TB_Z1, xs, 0).union(cz(2.45, CZ - 14, TB_Z1 - 5, xs, 0))
    add(f"screw_fix_{int(xs)}", s, "#1b1b1b", "Гвинти M5", (-60, 0, 70))

# ---------------------------------------------------------------- motor adapter on free end (printed)
AD_Z0 = CZ + CW / 2
spacer = box(CELL_X1 - 25, CELL_X1, -12, 12, AD_Z0, AD_Z0 + 10).edges("|Z").fillet(3)
plate = cz(31, AD_Z0 + 10, AD_Z0 + 15, 0, 0)
ad = spacer.union(plate)
for a in range(0, 360, 90):        # universal slots 9x9 ... 30.5x30.5 motor patterns
    sl = box(4.5, 17.5, -1.6, 1.6, AD_Z0 + 9, AD_Z0 + 16).edges("|Z").fillet(1.5)
    ad = ad.cut(sl.rotate((0, 0, 0), (0, 0, 1), a + 45))
ad = ad.cut(cz(5, AD_Z0 + 9, AD_Z0 + 16))
for xs in (CELL_X1 - 20, CELL_X1 - 5):
    ad = ad.cut(cz(2.7, AD_Z0 - 1, AD_Z0 + 16, xs, 0))
add("motor_adapter", ad, "#2b2f36", "Перехідник мотора PETG (сюди ж кладуть гирі для калібрування)", (0, 0, 70), True)
add("accel", box(14, 30, -9, 9, AD_Z0 + 15, AD_Z0 + 16.6), "#1d6fd1", "Акселерометр ADXL345 (вібрація)", (0, 0, 75))

# ---------------------------------------------------------------- motor (axis +Z) and propeller
MZ0 = AD_Z0 + 15
mb = cz(13.5, MZ0, MZ0 + 4)
bell = cz(14.2, MZ0 + 5, MZ0 + 26).cut(cz(13.0, MZ0 + 4, MZ0 + 24))
for k in range(6):
    bell = bell.cut(box(-3, 3, 10, 16, MZ0 + 8, MZ0 + 15).rotate((0, 0, 0), (0, 0, 1), 60 * k))
stator = cz(12.9, MZ0 + 4, MZ0 + 22)
shaft = cz(2.5, MZ0 + 26, MZ0 + 44)
add("motor_base", mb, "#30333a", "Мотор, що тестується", (0, 0, 90))
add("motor_bell", bell, "#202226", "Мотор, що тестується", (0, 0, 90))
add("motor_stator", stator, "#b87333", None, (0, 0, 90))
add("motor_shaft", shaft, "#e6e8eb", None, (0, 0, 90))
add("motor_ring", cz(14.4, MZ0 + 17, MZ0 + 20).cut(cz(13, MZ0 + 16, MZ0 + 21)), "#1fb5c9", None, (0, 0, 90))


def airfoil(chord, thick, n=14):
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x = chord / 2 * math.cos(t)
        y = thick / 2 * math.sin(t) * (1.0 + 0.35 * math.cos(t)) + 0.06 * chord * (1 - (2 * x / chord) ** 2)
        pts.append((x, y))
    return pts


def blade(R_tip, r_root=7.0, stations=9):
    wires = []
    for i in range(stations):
        f = i / (stations - 1)
        r = r_root + (R_tip - r_root) * f
        chord = 7.0 if i == stations - 1 else 11.5 + 5.5 * math.sin(math.pi * min(f * 1.5, 1.0)) - 3.5 * f ** 2
        thick, pitch = 3.6 - 2.4 * f, math.radians(38 - 24 * f)
        pts = [cq.Vector(x * math.cos(pitch) - y * math.sin(pitch) - 0.18 * chord * f,
                         x * math.sin(pitch) + y * math.cos(pitch), r) for (x, y) in airfoil(chord, thick)]
        wires.append(cq.Wire.assembleEdges([cq.Edge.makeSpline(pts + [pts[0]], periodic=False)]))
    return cq.Solid.makeLoft(wires, False)


def propeller():
    hub = cq.Workplane("XY").circle(7).extrude(8).translate((0, 0, -4)).edges().fillet(1.2)
    prop = hub
    for k in range(3):
        b = cq.Workplane("XY").add(blade(P["prop_d"] / 2)).rotate((0, 0, 0), (1, 0, 0), -90)
        prop = prop.union(b.rotate((0, 0, 0), (0, 0, 1), 120 * k))
    return prop.cut(cz(2.6, -10, 10))


# blades: airfoil chord in X-Z, axial = Z. Mirror so the prop pulls air UP (thrust pushes motor DOWN).
PZ = MZ0 + 33
prop = propeller().mirror("XY").translate((0, 0, PZ))
add("propeller", prop, "#39414d", "Пропелер (дує вгору, мотор тисне в стіл)", (0, 0, 125))
nut = cz(5.5, PZ + 4, PZ + 11).intersect(cq.Workplane("XY").polygon(6, 12).extrude(7).translate((0, 0, PZ + 4)))
add("prop_nut", nut, "#1fb5c9", None, (0, 0, 135))

# ---------------------------------------------------------------- guard ring around the prop disc
GR = P["prop_d"] / 2 + P["guard_clear"]
ring = cz(GR + 3, PZ - 7, PZ + 7).cut(cz(GR, PZ - 8, PZ + 8))
post_x = -GR - 1.5
post = box(post_x - 9, post_x + 7, -8, 8, TB_Z1 - 12, PZ + 7)
post = post.union(box(post_x - 9, COLX + 16, -8, 8, TB_Z1 - 12, TB_Z1))
ring = ring.union(post)
add("guard", ring, "#ff6a13", "Кільце-захист пропелера PETG", (0, 0, 150), True)

# ---------------------------------------------------------------- IR thermometer on a bracket
br = box(COLX + 16, -40, 12, 18, TB_Z1 - 10, TB_Z1 - 2).union(box(-46, -40, 12, 18, TB_Z1 - 2, MZ0 + 18))
add("mlx_bracket", br, "#2b2f36", None, (-30, 40, 30), True)
mlx = cx(4.5, -40, -30, 15, MZ0 + 14)
add("mlx", mlx, "#3b8f4f", "ІЧ-термометр MLX90614 (температура мотора)", (-30, 40, 30))

# ---------------------------------------------------------------- electronics box on the base
EX0, EX1, EY0, EY1, EZ1 = 10.0, 98.0, -72.0, -2.0, T + 42
eb = box(EX0, EX1, EY0, EY1, T, EZ1).edges("|Z").fillet(6)
eb = eb.cut(box(EX0 + 2.4, EX1 - 2.4, EY0 + 2.4, EY1 - 2.4, T + 2.4, EZ1 + 1).edges("|Z").fillet(4))
eb = eb.cut(cy(4, EY1 - 3, EY1 + 1, EX0 + 20, T + 15)).cut(cy(4, EY1 - 3, EY1 + 1, EX0 + 40, T + 15))
add("ebox", eb, "#2b2f36", "Блок електроніки: ESP32-S3, HX711, INA226", (60, -60, 0), True)
lid = box(EX0, EX1, EY0, EY1, EZ1, EZ1 + 3).edges("|Z").fillet(6)
lid = lid.cut(box(EX0 + 10, EX0 + 44, EY0 + 30, EY0 + 52, EZ1 - 1, EZ1 + 4))           # OLED window
lid = lid.cut(cz(3.6, EZ1 - 1, EZ1 + 4, EX0 + 27, EY0 + 15)).cut(cz(11.2, EZ1 - 1, EZ1 + 4, EX1 - 22, EY0 + 45))
lid = lid.cut(cz(3.2, EZ1 - 1, EZ1 + 4, EX1 - 22, EY0 + 15))
add("ebox_lid", lid, "#ff6a13", None, (60, -60, 50), True)
add("oled", box(EX0 + 10, EX0 + 44, EY0 + 30, EY0 + 52, EZ1 + 1.6, EZ1 + 2.6), "#0b1a2a", "OLED 1.3\" + енкодер", (60, -60, 55))
knob = cz(7, EZ1 + 3, EZ1 + 15, EX0 + 27, EY0 + 15).edges(">Z").fillet(1.5)
add("knob", knob, "#1b1b1b", "OLED 1.3\" + енкодер", (60, -60, 60))
stop = cz(11, EZ1 + 3, EZ1 + 13, EX1 - 22, EY0 + 45).union(cz(15, EZ1 + 13, EZ1 + 22, EX1 - 22, EY0 + 45)).edges(">Z").fillet(4)
add("estop", stop, "#d9261c", "Аварійна кнопка STOP (апаратно глушить газ)", (60, -60, 65))
add("arm", cz(3, EZ1 + 3, EZ1 + 14, EX1 - 22, EY0 + 15), "#c9ccd1", "Тумблер ARM", (60, -60, 60))

# ---------------------------------------------------------------- ESC + shunt on the base
add("esc", box(-70, -25, 40, 66, T, T + 9).edges("|Z").fillet(2), "#1b1b1b", "ESC команди (DShot + телеметрія обертів)", (0, 60, 20))
add("esc_label", box(-62, -33, 46, 60, T + 9, T + 9.4), "#1fb5c9", None, (0, 60, 20))
sh = box(10, 70, 30, 44, T, T + 4).union(box(14, 24, 30, 44, T + 4, T + 14)).union(box(56, 66, 30, 44, T + 4, T + 14))
add("shunt", sh, "#b87333", "Шунт 100 А + XT60 (струм і напруга)", (40, 60, 20))
for (x, y) in [(2, 37), (78, 37)]:
    add(f"xt60_{x}", box(x - 8, x + 8, y - 4, y + 4, T, T + 8), "#e8c21c", None, (40, 60, 20))


def main(out):
    os.makedirs(os.path.join(out, "parts"), exist_ok=True)
    os.makedirs(os.path.join(out, "print"), exist_ok=True)
    assy = cq.Assembly(name="ThrustLab_v2")
    meta = []
    for p in parts:
        shp = p["shape"]
        cq.exporters.export(shp, os.path.join(out, "parts", p["name"] + ".stl"), tolerance=0.05, angularTolerance=0.1)
        c = p["color"].lstrip("#")
        assy.add(shp, name=p["name"], color=cq.Color(*[int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]))
        if p["printed"]:
            bb = shp.val().BoundingBox()
            pr = shp.translate((-bb.center.x, -bb.center.y, -bb.zmin))
            cq.exporters.export(pr, os.path.join(out, "print", p["name"] + ".stl"), tolerance=0.03, angularTolerance=0.08)
            cq.exporters.export(pr, os.path.join(out, "print", p["name"] + ".step"))
        meta.append({k: p[k] for k in ("name", "color", "label", "explode", "printed", "opacity")})
    assy.export(os.path.join(out, "thrustlab_v2_assembly.step"))
    json.dump(dict(params=P, prop_height_mm=PZ, parts=meta), open(os.path.join(out, "parts.json"), "w"),
              ensure_ascii=False, indent=1)
    print("prop plane height above table:", round(PZ), "mm =", round(PZ / P["prop_d"], 2), "x prop diameter (7\")")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out_v2")
