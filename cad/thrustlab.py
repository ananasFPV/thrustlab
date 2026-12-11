"""
ThrustLab — parametric 3D model of an affordable FPV motor & propeller thrust/torque stand.

CadQuery 2.x. Run:  python thrustlab.py  [outdir]
Outputs:
  outdir/parts/<name>.stl        every part, in assembled position (for rendering)
  outdir/print/<name>.stl        3D-printable parts, at origin, ready for slicer
  outdir/thrustlab_assembly.step full coloured assembly (STEP AP214)
  outdir/thrustlab_assembly.glb  web-viewable assembly
  outdir/parts.json              name, colour/material, explode vector, BOM link

Coordinate system: X = thrust axis (propeller at -X), Y = left/right, Z = up. Units: mm.
"""
import json
import math
import os
import sys

import cadquery as cq

# ----------------------------------------------------------------------------
# PARAMETERS (change these to adapt the stand)
# ----------------------------------------------------------------------------
P = dict(
    rail_len=260.0,        # 2020 aluminium extrusions
    rail_y=50.0,           # rail centre distance from Y=0
    foot_h=8.0,            # printed feet thickness
    cell_w=12.7,           # bar load cell cross-section (5 kg / 1 kg TAL220-type)
    cell_len=80.0,
    clamp_len=25.0,        # how much of the load cell end is clamped
    free_len=30.0,         # free (measuring) length of thrust cell between clamps
    housing_r=21.0,        # torque cartridge housing radius
    housing_len=50.0,
    shaft_d=8.0,           # cartridge shaft (608 bearings)
    torque_arm=40.0,       # lever arm length -> torque = F * arm
    plate_d=60.0,          # universal motor plate
    slot_r_min=4.5,        # covers 9x9 ... 32x32 mm motor patterns
    slot_r_max=17.0,
    prop_d=177.8,          # 7 inch propeller for the render
    box=(95.0, 120.0, 52.0),  # electronics box outer L x W x H
)

RAIL_TOP = P["foot_h"] + 20.0                      # 28
PILLAR_TOP = RAIL_TOP + 8 + 57                     # flange 8 + column 57 = 93
CELL_Z0 = PILLAR_TOP - P["clamp_len"] - 5          # 63
CELL_Z1 = CELL_Z0 + P["cell_len"]                  # 143
H = CELL_Z1 + 7 + P["housing_r"]                   # thrust axis height = 171
CX = 25.0                                          # thrust cell x centre

parts = []  # list of dicts


def add(name, shape, color, material, explode=(0, 0, 0), printed=False, group="", label=None, print_rot=None):
    parts.append(dict(name=name, shape=shape, color=color, material=material,
                      explode=list(explode), printed=printed, group=group,
                      label=label, print_rot=print_rot))


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cyl_x(r, x0, x1, y=0.0, z=0.0):
    return cq.Workplane("YZ").circle(r).extrude(x1 - x0).translate((x0, y, z))


def cyl_y(r, y0, y1, x=0.0, z=0.0):
    return cq.Workplane("XZ").circle(r).extrude(-(y1 - y0)).translate((x, y0, z))


def cyl_z(r, z0, z1, x=0.0, y=0.0):
    return cq.Workplane("XY").circle(r).extrude(z1 - z0).translate((x, y, z0))


def socket_screw(d, length, head_d=None, head_h=None):
    """Socket head cap screw, head at z in [0, head_h], shank going to -length. Axis = Z."""
    head_d = head_d or 1.6 * d
    head_h = head_h or d
    head = cq.Workplane("XY").circle(head_d / 2).extrude(head_h).edges(">Z").fillet(head_h * 0.15)
    head = head.cut(cq.Workplane("XY").polygon(6, d * 0.9).extrude(head_h * 0.6).translate((0, 0, head_h * 0.45)))
    shank = cq.Workplane("XY").circle(d / 2 * 0.98).extrude(-length)
    return head.union(shank)


def orient(wp, direction):
    """Rotate a Z-axis-built shape so its +Z points along direction ('+X','-X','+Y','-Y','+Z','-Z')."""
    rot = {
        "+Z": None,
        "-Z": ((1, 0, 0), 180),
        "+X": ((0, 1, 0), 90),
        "-X": ((0, 1, 0), -90),
        "+Y": ((1, 0, 0), -90),
        "-Y": ((1, 0, 0), 90),
    }[direction]
    if rot is None:
        return wp
    return wp.rotate((0, 0, 0), rot[0], rot[1])


# ----------------------------------------------------------------------------
# BASE: 2020 extrusions + printed feet
# ----------------------------------------------------------------------------
def extrusion_2020(length):
    prof = cq.Workplane("YZ").rect(20, 20).extrude(length)
    # T-slots on four faces
    for (dy, dz, w, h) in [(0, 10, 6.2, 4.0), (0, -10, 6.2, 4.0), (10, 0, 4.0, 6.2), (-10, 0, 4.0, 6.2)]:
        prof = prof.cut(cq.Workplane("YZ").center(dy, dz).rect(w, h).extrude(length))
    for (dy, dz, w, h) in [(0, 6.2, 11, 3.6), (0, -6.2, 11, 3.6), (6.2, 0, 3.6, 11), (-6.2, 0, 3.6, 11)]:
        prof = prof.cut(cq.Workplane("YZ").center(dy, dz).rect(w, h).extrude(length))
    prof = prof.cut(cq.Workplane("YZ").circle(2.1).extrude(length))
    return prof


X0, X1 = -30.0, -30.0 + P["rail_len"]
for s, nm in [(-1, "rail_right"), (1, "rail_left")]:
    r = extrusion_2020(P["rail_len"]).translate((X0, s * P["rail_y"], P["foot_h"] + 10))
    add(nm, r, "#c9ccd1", "alu_anod", (0, 0, 0), group="base", label="Профіль 2020 (алюміній)")


def foot(x0, x1):
    f = box(x0, x1, -82, 82, 0, P["foot_h"])
    f = f.edges("|Z").fillet(6)
    # clamp / screw slots
    for sy in (-1, 1):
        f = f.cut(box(x0 + 9, x1 - 9, sy * 72 - 3.2, sy * 72 + 3.2, -1, 20).edges("|Z").fillet(3.1))
    # rail seats (2 mm pockets) and M5 holes
    for sy in (-1, 1):
        f = f.cut(cyl_z(2.7, -1, 20, (x0 + x1) / 2, sy * P["rail_y"]))
    f = f.cut(cq.Workplane("XY").text("ThrustLab", 7, -0.8, font="DejaVu Sans", kind="bold")
              .translate(((x0 + x1) / 2, 0, P["foot_h"])).rotate(((x0 + x1) / 2, 0, 0), ((x0 + x1) / 2, 0, 1), 90)) \
        if x0 > 0 else f
    return f


add("foot_front", foot(X0, X0 + 30), "#2b2e34", "petg_dark", (0, 0, -25), printed=True, group="base",
    label="Передня опора (друк)")
add("foot_rear", foot(X1 - 30, X1), "#2b2e34", "petg_dark", (0, 0, -25), printed=True, group="base",
    label="Задня опора (друк)")
for i, (sx, x) in enumerate([(-1, X0 + 15), (1, X1 - 15)]):
    for sy in (-1, 1):
        pad = cyl_z(9, -2.5, 0, x, sy * 72)
        add(f"rubber_pad_{i}{'LR'[sy > 0]}", pad, "#151515", "rubber", (0, 0, -42), group="base")

# ----------------------------------------------------------------------------
# PILLAR (printed) — holds bottom of thrust load cell
# ----------------------------------------------------------------------------
pz0 = RAIL_TOP
pillar = box(0, 50, -62, 62, pz0, pz0 + 8).edges("|Z").fillet(5)
pillar = pillar.union(box(10, 40, -18, 18, pz0 + 8, PILLAR_TOP).edges("|Z").fillet(3))
for sy in (-1, 1):
    gus = (cq.Workplane("YZ").polyline([(sy * 18, pz0 + 8), (sy * 56, pz0 + 8), (sy * 18, PILLAR_TOP - 10)]).close()
           .extrude(16).translate((17, 0, 0)))
    pillar = pillar.union(gus)
# pocket for load cell
cw = P["cell_w"] + 0.3
pillar = pillar.cut(box(CX - cw / 2, CX + cw / 2, -cw / 2, cw / 2, CELL_Z0, PILLAR_TOP + 1))
# M5 bolt holes through front wall into the cell + counterbores
for z in (CELL_Z0 + 5, CELL_Z0 + 20):
    pillar = pillar.cut(cyl_x(2.7, 0, CX, 0, z))
# rail screws (M4) with counterbores
for x in (5, 45):
    for sy in (-1, 1):
        pillar = pillar.cut(cyl_z(2.2, pz0 - 1, pz0 + 9, x, sy * P["rail_y"]))
add("pillar", pillar, "#e8560c", "petg_orange", (0, 0, 22), printed=True, group="frame",
    label="Стійка тензодатчика тяги (друк)")

for x in (5, 45):
    for sy in (-1, 1):
        s = socket_screw(4, 12).translate((x, sy * P["rail_y"], pz0 + 8))
        add(f"screw_pillar_{x}{'LR'[sy > 0]}", s, "#1a1a1a", "black_oxide", (0, 0, 55), group="frame")

# ----------------------------------------------------------------------------
# LOAD CELL (bar type, 80 x 12.7 x 12.7, holes along sensing axis)
# ----------------------------------------------------------------------------
def bar_load_cell(axis_len_dir="Z", sense_dir="X"):
    """Built along Z (length) sensing along X, origin at bottom centre."""
    L, w = P["cell_len"], P["cell_w"]
    c = box(-w / 2, w / 2, -w / 2, w / 2, 0, L).edges("|Z").fillet(0.6)
    for z in (5, 20, L - 20, L - 5):
        c = c.cut(cyl_x(2.5, -w, w, 0, z))
    # dual-bending-beam binocular hole
    mid = L / 2
    c = c.cut(cyl_x(5.0, -w, w, 0, mid - 5)).cut(cyl_x(5.0, -w, w, 0, mid + 5))
    c = c.cut(box(-w, w, -1.2, 1.2, mid - 5, mid + 5).rotate((0, 0, 0), (0, 0, 1), 90))
    c = c.cut(box(-w, w, -5.0, 5.0, mid - 5, mid + 5).rotate((0, 0, 0), (0, 0, 1), 90))
    return c


def gauge_blob():
    L = P["cell_len"]
    return box(P["cell_w"] / 2, P["cell_w"] / 2 + 1.4, -4.5, 4.5, L / 2 - 9, L / 2 + 9).edges().fillet(0.6)


cell = bar_load_cell().translate((CX, 0, CELL_Z0))
add("thrust_cell", cell, "#b8bcc2", "alu_raw", (0, 0, 50), group="sensor", label="Тензодатчик тяги 5 кг")
add("thrust_cell_gauge", gauge_blob().translate((CX, 0, CELL_Z0)), "#f2f0e6", "silicone", (0, 0, 50), group="sensor")
for z in (CELL_Z0 + 5, CELL_Z0 + 20):
    s = orient(socket_screw(5, 16), "-X").translate((10 - 0.0, 0, z))
    s = orient(socket_screw(5, 16), "+X").rotate((0, 0, 0), (0, 0, 1), 180)
    s = orient(socket_screw(5, 16), "-X")  # head along +X? fix below
    # build explicitly: head at x in [5,10], shank toward +X
    s = cq.Workplane("YZ").circle(4).extrude(5).translate((5, 0, 0))
    s = s.cut(cq.Workplane("YZ").polygon(6, 4).extrude(3).translate((4.9, 0, 0)))
    s = s.union(cq.Workplane("YZ").circle(2.45).extrude(22).translate((10, 0, 0)))
    s = s.translate((0, 0, z))
    add(f"screw_cell_bot_{int(z)}", s, "#1a1a1a", "black_oxide", (-40, 0, 22), group="frame")

# ----------------------------------------------------------------------------
# CARRIAGE: top clamp of thrust cell + torque cartridge housing + torque cell bracket
# ----------------------------------------------------------------------------
R = P["housing_r"]
car = box(10, 40, -18, 18, CELL_Z1 - P["clamp_len"], H - R + 4).edges("|Z").fillet(3)
car = car.union(cyl_x(R, 0, P["housing_len"], 0, H))
# ribs on housing
for x in (12, 25, 38):
    car = car.union(cyl_x(R + 1.6, x - 1.5, x + 1.5, 0, H))
# torque-cell bracket arm (+Y side)
TCY = P["torque_arm"]                       # torque cell centre y
TC_TOP = H - 5.0
TC_BOT = TC_TOP - P["cell_w"]
car = car.union(box(-15, 12, TCY - 9, TCY + 9, TC_BOT - 8, TC_BOT).edges("|Z").fillet(2))
car = car.union(box(0, 12, 0, TCY, TC_BOT - 8, TC_BOT))
# cut cell pocket
car = car.cut(box(CX - cw / 2, CX + cw / 2, -cw / 2, cw / 2, CELL_Z1 - P["clamp_len"] - 1, CELL_Z1))
for z in (CELL_Z1 - 20, CELL_Z1 - 5):
    car = car.cut(cyl_x(2.7, 0, CX, 0, z))
# bearing seats + shaft clearance
car = car.cut(cyl_x(11.05, -1, 7, 0, H)).cut(cyl_x(11.05, P["housing_len"] - 7, P["housing_len"] + 1, 0, H))
car = car.cut(cyl_x(5.0, -1, P["housing_len"] + 1, 0, H))
# torque cell bracket holes
for x in (-10, 5):
    car = car.cut(cyl_z(2.2, TC_BOT - 10, TC_BOT + 1, x, TCY))
# MLX bracket mount holes on top
car = car.cut(cyl_z(1.6, H + 10, H + R + 3, 25, 0))
add("carriage", car, "#e8560c", "petg_orange", (0, 0, 92), printed=True, group="frame",
    label="Каретка з корпусом підшипників (друк)")
for z in (CELL_Z1 - 20, CELL_Z1 - 5):
    s = cq.Workplane("YZ").circle(4).extrude(5).translate((5, 0, 0))
    s = s.cut(cq.Workplane("YZ").polygon(6, 4).extrude(3).translate((4.9, 0, 0)))
    s = s.union(cq.Workplane("YZ").circle(2.45).extrude(22).translate((10, 0, 0)))
    add(f"screw_cell_top_{int(z)}", s.translate((0, 0, z)), "#1a1a1a", "black_oxide", (-40, 0, 92), group="frame")

# ----------------------------------------------------------------------------
# 608ZZ bearings + shaft
# ----------------------------------------------------------------------------
def bearing_608():
    outer = cq.Workplane("YZ").circle(11).circle(9.3).extrude(7)
    inner = cq.Workplane("YZ").circle(5.6).circle(4).extrude(7)
    shield = cq.Workplane("YZ").circle(9.3).circle(5.6).extrude(5.6).translate((0.7, 0, 0))
    return outer.union(inner).union(shield)


add("bearing_front", bearing_608().translate((0, 0, H)), "#d9dde2", "steel", (-22, 0, 92), group="cartridge",
    label="Підшипник 608ZZ ×2")
add("bearing_rear", bearing_608().translate((P["housing_len"] - 7, 0, H)), "#d9dde2", "steel", (22, 0, 92),
    group="cartridge")
shaft = cyl_x(4, -22, 64, 0, H).faces("<X or >X").chamfer(0.5)
shaft = shaft.cut(box(-22, -2, -4, 4, H + 3.3, H + 5))     # D-flat for set screws (front)
shaft = shaft.cut(box(52, 64, -4, 4, H + 3.3, H + 5))      # rear
add("shaft", shaft, "#e6e8eb", "chrome", (-36, 0, 92), group="cartridge", label="Вал Ø8 (сталь)")

# ----------------------------------------------------------------------------
# Torque arm (printed) + torque load cell (1 kg)
# ----------------------------------------------------------------------------
arm = cyl_x(9, 52, 64, 0, H)
arm = arm.union(box(56, 64, 0, TCY + 7, H - 5, H + 5).edges("|X").fillet(2))
arm = arm.cut(cyl_x(4.05, 50, 66, 0, H))
arm = arm.cut(cyl_z(2.2, H - 6, H + 6, 60, TCY))
arm = arm.cut(cyl_z(1.6, H + 2, H + 10, 58, 0))  # set screw
add("torque_arm", arm, "#2b2e34", "petg_dark", (40, 0, 92), printed=True, group="cartridge",
    label="Важіль моменту (друк)")
tcell = bar_load_cell().rotate((0, 0, 0), (0, 1, 0), 90).rotate((0, 0, 0), (1, 0, 0), 0)
# after rotate about Y by 90: length along +X, sensing along -Z
tcell = tcell.translate((-15, TCY, TC_BOT + P["cell_w"] / 2))
add("torque_cell", tcell, "#b8bcc2", "alu_raw", (0, 38, 150), group="sensor", label="Тензодатчик моменту 1 кг")
tg = gauge_blob().rotate((0, 0, 0), (0, 1, 0), 90).translate((-15, TCY, TC_BOT + P["cell_w"] / 2))
add("torque_cell_gauge", tg, "#f2f0e6", "silicone", (0, 38, 150), group="sensor")
for x in (-10, 5):
    s = orient(socket_screw(4, 14), "-Z").translate((x, TCY, TC_BOT - 8))
    add(f"screw_tcell_{x}", s, "#1a1a1a", "black_oxide", (0, 38, 112), group="cartridge")
s = socket_screw(4, 16).translate((60, TCY, H + 5))
add("screw_arm_tip", s, "#1a1a1a", "black_oxide", (40, 0, 135), group="cartridge")

# ----------------------------------------------------------------------------
# Universal motor plate (cage type, printed PETG-CF or milled aluminium)
# ----------------------------------------------------------------------------
PD = P["plate_d"]
front = cyl_x(PD / 2, -27, -22, 0, H)
for k in range(4):
    a = math.radians(45 + 90 * k)
    slot = (cq.Workplane("YZ").slot2D(P["slot_r_max"] - P["slot_r_min"] + 3.4, 3.4, angle=45 + 90 * k)
            .extrude(10).translate((-30, 0, 0)))
    rm = (P["slot_r_max"] + P["slot_r_min"]) / 2
    front = front.cut(slot.translate((0, rm * math.cos(a), H + rm * math.sin(a))))
front = front.cut(cyl_x(5, -30, -20, 0, H))
for k in range(4):  # lightening windows
    a = math.radians(90 * k)
    front = front.cut(cyl_x(4.2, -30, -20, 23 * math.cos(a + math.pi / 4) * 0 + 24.5 * math.cos(a), H + 24.5 * math.sin(a))) if False else front
rear = cyl_x(22, -14, -10, 0, H).union(cyl_x(8.5, -14, -2, 0, H))
posts = None
for k in range(4):
    a = math.radians(90 * k)
    pst = cyl_x(4, -22, -14, 24 * math.cos(a), H + 24 * math.sin(a))
    posts = pst if posts is None else posts.union(pst)
plate = front.union(rear).union(posts)
plate = plate.cut(cyl_x(4.05, -15, 0, 0, H))
plate = plate.cut(cyl_z(1.6, H, H + 12, -7, 0))
plate = plate.faces("<X").edges().fillet(1.0)
add("motor_plate", plate, "#e8560c", "petg_orange", (-72, 0, 92), printed=True, group="cartridge",
    label="Універсальна плита мотора 9–32 мм (друк)")
for k in range(4):
    a = math.radians(45 + 90 * k)
    s = orient(socket_screw(3, 8), "-X").translate((-22 + 0.0, 9.5 * math.cos(a), H + 9.5 * math.sin(a)))
    s = s.translate((3, 0, 0))
    add(f"screw_motor_{k}", s, "#1a1a1a", "black_oxide", (-50, 0, 92), group="cartridge")

# ----------------------------------------------------------------------------
# Motor (generic 2207 class) + 7" tri-blade propeller
# ----------------------------------------------------------------------------
def motor():
    base = cyl_x(13.5, -31, -27, 0, H)
    base = base.union(cyl_x(6, -33, -31, 0, H))
    bell = cyl_x(14.25, -53, -32, 0, H)
    bell = bell.cut(cyl_x(13.0, -51, -31, 0, H))
    # bell cooling windows
    for k in range(6):
        a = 60 * k
        w = box(-50, -42, -3, 3, 10, 16).rotate((0, 0, 0), (1, 0, 0), a).translate((0, 0, H))
        bell = bell.cut(w)
    stator = cyl_x(12.9, -50, -33, 0, H)
    for k in range(12):
        a = 30 * k
        g = box(-50, -33, -0.8, 0.8, 11.5, 13.2).rotate((0, 0, 0), (1, 0, 0), a).translate((0, 0, H))
        stator = stator.cut(g)
    shaft_m = cyl_x(2.5, -70, -50, 0, H)
    accent = cyl_x(14.4, -45, -41, 0, H).cut(cyl_x(13.0, -46, -40, 0, H))
    return base, bell, stator, shaft_m, accent


mb, mbell, mst, msh, macc = motor()
add("motor_base", mb, "#30333a", "alu_dark", (-115, 0, 92), group="motor", label="Мотор (тестований)")
add("motor_bell", mbell, "#202226", "alu_dark", (-115, 0, 92), group="motor")
add("motor_stator", mst, "#b87333", "copper", (-115, 0, 92), group="motor")
add("motor_shaft", msh, "#e6e8eb", "chrome", (-115, 0, 92), group="motor")
add("motor_accent", macc, "#1fb5c9", "alu_anod_color", (-115, 0, 92), group="motor")


def airfoil(chord, thick, n=14):
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x = chord / 2 * math.cos(t)
        y = thick / 2 * math.sin(t) * (1.0 + 0.35 * math.cos(t)) if True else 0
        y += 0.06 * chord * (1 - (2 * x / chord) ** 2)  # camber
        pts.append((x, y))
    return pts


def blade(R_tip, r_root=7.0, stations=9):
    wires = []
    for i in range(stations):
        f = i / (stations - 1)
        r = r_root + (R_tip - r_root) * f
        chord = 11.5 + 5.5 * math.sin(math.pi * min(f * 1.5, 1.0)) - 3.5 * f ** 2
        if i == stations - 1:
            chord = 7.0
        thick = 3.6 - 2.4 * f
        pitch = math.radians(38 - 24 * f)
        pts = []
        for (x, y) in airfoil(chord, thick):
            xr = x * math.cos(pitch) - y * math.sin(pitch)
            yr = x * math.sin(pitch) + y * math.cos(pitch)
            pts.append(cq.Vector(xr - 0.18 * chord * f, yr, r))  # slight sweep
        e = cq.Edge.makeSpline(pts + [pts[0]], periodic=False)
        wires.append(cq.Wire.assembleEdges([e]))
    return cq.Solid.makeLoft(wires, False)


def propeller():
    Rt = P["prop_d"] / 2
    hub = cq.Workplane("XY").circle(7).extrude(8).translate((0, 0, -4)).edges().fillet(1.2)
    prop = hub
    for k in range(3):
        b = cq.Workplane("XY").add(blade(Rt)).rotate((0, 0, 0), (0, 0, 1), 0)
        # blade built radial along +Z with chord in XY; map: radial -> Y axis of prop disc
        b = b.rotate((0, 0, 0), (1, 0, 0), -90)  # radial now along +Y, chord in XZ
        b = b.rotate((0, 0, 0), (0, 0, 1), 0)
        b = b.rotate((0, 0, 0), (0, 0, 1), 0)
        # rotate around prop axis (Z) after mapping chord plane properly: chord in X-Z where Z is axial
        b = b.rotate((0, 0, 0), (0, 0, 1), 0)
        b = b.rotate((0, 0, 0), (0, 0, 1), 0)
        b = b.rotate((0, 0, 0), (0, 0, 1), 120 * k)
        prop = prop.union(b)
    prop = prop.cut(cq.Workplane("XY").circle(2.6).extrude(20).translate((0, 0, -10)))
    return prop


# prop built with axis along Z; blades radial in XY? -> after rotate(-90 about X) radial is along +Y and
# the airfoil chord lies in X-Z plane, so Z is the axial (thrust) direction. Map Z -> -X.
prop = propeller().rotate((0, 0, 0), (0, 1, 0), -90).translate((-62, 0, H))
add("propeller", prop, "#39414d", "prop_plastic", (-155, 0, 92), group="motor", label="Пропелер 7\" (тестований)")
nut = cyl_x(5.2, -73, -66, 0, H).intersect(
    cq.Workplane("YZ").polygon(6, 11.5).extrude(7).translate((-73, 0, H)))
nut = nut.union(cq.Workplane("YZ").sphere(4.2).translate((-73, 0, H)).intersect(box(-80, -73, -6, 6, H - 6, H + 6)))
add("prop_nut", nut, "#1fb5c9", "alu_anod_color", (-178, 0, 92), group="motor")

# ----------------------------------------------------------------------------
# MLX90614 IR temperature sensor bracket (watches the motor bell) + accelerometer
# ----------------------------------------------------------------------------
TOPZ = H + R
mlx_b = box(20, 30, -5, 5, TOPZ - 1, TOPZ + 32).edges("|Z").fillet(2)
mlx_b = mlx_b.union(box(-48, 30, -5, 5, TOPZ + 24, TOPZ + 32).edges("|X").fillet(2))
mlx_b = mlx_b.union(cyl_z(8, TOPZ + 18, TOPZ + 32, -42, 0))
mlx_b = mlx_b.cut(cyl_z(4.7, TOPZ + 10, TOPZ + 40, -42, 0))
mlx_b = mlx_b.cut(cyl_z(1.6, TOPZ - 2, TOPZ + 40, 25, 0))
add("mlx_bracket", mlx_b, "#2b2e34", "petg_dark", (0, 0, 128), printed=True, group="sensor",
    label="Кронштейн ІЧ-термометра (друк)")
mlx = cyl_z(4.6, TOPZ + 14, TOPZ + 26, -42, 0).union(cyl_z(5.0, TOPZ + 25, TOPZ + 26.5, -42, 0))
mlx = mlx.union(cyl_z(1.5, TOPZ + 13.4, TOPZ + 14.1, -42, 0))
add("mlx90614", mlx, "#cfd3d8", "steel", (0, 0, 146), group="sensor", label="ІЧ-термометр MLX90614")
acc = box(15, 35, -19.6, -18, CELL_Z1 - 22, CELL_Z1 - 6)
add("accel_pcb", acc, "#5a2d82", "pcb_purple", (0, -30, 92), group="sensor", label="Акселерометр ADXL345 (вібрація)")
acc_chip = box(22, 28, -20.6, -19.6, CELL_Z1 - 17, CELL_Z1 - 11)
add("accel_chip", acc_chip, "#111111", "ic", (0, -30, 92), group="sensor")

# ----------------------------------------------------------------------------
# ESC tray, ESC, shunt, capacitor
# ----------------------------------------------------------------------------
tray = box(60, 112, -62, 62, RAIL_TOP, RAIL_TOP + 4).edges("|Z").fillet(4)
for x in (66, 106):
    for sy in (-1, 1):
        tray = tray.cut(cyl_z(2.2, RAIL_TOP - 1, RAIL_TOP + 5, x, sy * P["rail_y"]))
# zip-tie slots
for y in (-16, 16):
    tray = tray.cut(box(80, 90, y - 1.5, y + 1.5, RAIL_TOP - 1, RAIL_TOP + 5))
add("esc_tray", tray, "#2b2e34", "petg_dark", (0, 0, 0), printed=True, group="power", label="Площадка ESC (друк)")
esc = box(66, 106, -11, 11, RAIL_TOP + 4, RAIL_TOP + 12).edges().fillet(2.5)
add("esc", esc, "#2f5fd0", "shrink", (0, 0, 28), group="power", label="ESC 60 A (AM32, двонапрямний DShot)")
shunt_base = box(86, 98, 14, 60, RAIL_TOP + 4, RAIL_TOP + 8)
shunt_blk = box(87, 97, 14, 24, RAIL_TOP + 8, RAIL_TOP + 18).union(box(87, 97, 50, 60, RAIL_TOP + 8, RAIL_TOP + 18))
shunt_strip = None
for i in range(3):
    st = box(88 + i * 3, 89 + i * 3, 24, 50, RAIL_TOP + 14, RAIL_TOP + 16)
    shunt_strip = st if shunt_strip is None else shunt_strip.union(st)
add("shunt_base", shunt_base, "#2a1d14", "bakelite", (0, 0, 32), group="power", label="Шунт 100 A / 75 мВ")
add("shunt_terminals", shunt_blk, "#c9a227", "brass", (0, 0, 32), group="power")
add("shunt_manganin", shunt_strip, "#a8a8a0", "steel", (0, 0, 32), group="power")
cap = cyl_x(5, 70, 92, -28, RAIL_TOP + 9.5)
add("capacitor", cap, "#141414", "cap", (0, 0, 28), group="power", label="Конденсатор low-ESR")
cap_band = cyl_x(5.05, 70, 74, -28, RAIL_TOP + 9.5)
add("capacitor_band", cap_band, "#b0b4ba", "alu_raw", (0, 0, 28), group="power")

# ----------------------------------------------------------------------------
# Electronics box + lid + PCB stack + controls
# ----------------------------------------------------------------------------
BL, BW, BH = P["box"]
bx0, bx1 = X1 - 30 - BL + 15, X1 - 15          # 120 .. 215
bz0, bz1 = RAIL_TOP, RAIL_TOP + BH
ebox = box(bx0, bx1, -BW / 2, BW / 2, bz0, bz1).edges("|Z").fillet(6)
ebox = ebox.cut(box(bx0 + 3, bx1 - 3, -BW / 2 + 3, BW / 2 - 3, bz0 + 3, bz1 + 1).edges("|Z").fillet(3))
for i in range(6):                              # vents
    for sy in (-1, 1):
        ebox = ebox.cut(box(bx0 + 25 + i * 9, bx0 + 29 + i * 9, sy * BW / 2 - 4, sy * BW / 2 + 4, bz0 + 15, bz0 + 38)
                        .edges("|Y").fillet(1.9))
ebox = ebox.cut(box(bx1 - 4, bx1 + 1, -28, -12, bz0 + 14, bz0 + 23))    # XT60 in
ebox = ebox.cut(box(bx1 - 4, bx1 + 1, 18, 28, bz0 + 15, bz0 + 19.5))    # USB-C
ebox = ebox.cut(cyl_x(6, bx0 - 1, bx0 + 4, 0, bz0 + 18))                # cable gland front
ebox = ebox.cut(cyl_x(3, bx0 - 1, bx0 + 4, 30, bz0 + 30))
ebox = ebox.cut(cyl_x(3, bx0 - 1, bx0 + 4, 45, bz0 + 30))
for (x, y) in [(bx0 + 7, -BW / 2 + 7), (bx0 + 7, BW / 2 - 7), (bx1 - 7, -BW / 2 + 7), (bx1 - 7, BW / 2 - 7)]:
    ebox = ebox.union(cyl_z(4.5, bz0, bz1, x, y).cut(cyl_z(1.6, bz0 + 5, bz1 + 1, x, y)))
add("ebox", ebox, "#2b2e34", "petg_dark", (0, 0, 0), printed=True, group="electronics", label="Корпус електроніки (друк)")

lid = box(bx0, bx1, -BW / 2, BW / 2, bz1, bz1 + 4).edges("|Z").fillet(6).faces(">Z").edges().fillet(1.2)
OLED = (bx0 + 30, -28)
ENC = (bx0 + 30, 22)
ESTOP = (bx0 + 70, 28)
ARM = (bx0 + 70, -28)
lid = lid.cut(box(OLED[0] - 13, OLED[0] + 13, OLED[1] - 16, OLED[1] + 16, bz1 - 1, bz1 + 5).edges("|Z").fillet(1.5))
lid = lid.cut(cyl_z(3.6, bz1 - 1, bz1 + 5, *ENC)).cut(cyl_z(11.2, bz1 - 1, bz1 + 5, *ESTOP))
lid = lid.cut(cyl_z(6.1, bz1 - 1, bz1 + 5, *ARM))
for (x, y) in [(bx0 + 7, -BW / 2 + 7), (bx0 + 7, BW / 2 - 7), (bx1 - 7, -BW / 2 + 7), (bx1 - 7, BW / 2 - 7)]:
    lid = lid.cut(cyl_z(1.8, bz1 - 1, bz1 + 5, x, y))
lid = lid.cut(cq.Workplane("XY").text("ThrustLab", 9, -0.6, font="DejaVu Sans", kind="bold")
              .rotate((0, 0, 0), (0, 0, 1), 90).translate((bx0 + 50, 2, bz1 + 4)))
add("lid", lid, "#e8560c", "petg_orange", (0, 0, 105), printed=True, group="electronics", label="Кришка з органами керування (друк)")
for i, (x, y) in enumerate([(bx0 + 7, -BW / 2 + 7), (bx0 + 7, BW / 2 - 7), (bx1 - 7, -BW / 2 + 7), (bx1 - 7, BW / 2 - 7)]):
    add(f"screw_lid_{i}", socket_screw(3, 10).translate((x, y, bz1 + 4)), "#1a1a1a", "black_oxide", (0, 0, 140),
        group="electronics")

PCBZ = bz0 + 10
pcb = box(bx0 + 6, bx1 - 6, -BW / 2 + 14, BW / 2 - 14, PCBZ, PCBZ + 1.6)
add("pcb_main", pcb, "#1d6b3a", "pcb_green", (0, 0, 52), group="electronics", label="Плата: ESP32-S3 + 2×HX711 + INA226")
esp = box(bx0 + 12, bx0 + 81, -40, -14, PCBZ + 3.6, PCBZ + 5.2)
add("esp32_board", esp, "#111318", "pcb_black", (0, 0, 52), group="electronics", label="ESP32-S3 DevKit")
esp_can = box(bx0 + 14, bx0 + 32, -36, -18, PCBZ + 5.2, PCBZ + 8.2)
add("esp32_can", esp_can, "#c4c8cc", "steel", (0, 0, 52), group="electronics")
hdr = box(bx0 + 14, bx0 + 79, -41, -38.5, PCBZ + 1.6, PCBZ + 3.6).union(box(bx0 + 14, bx0 + 79, -15.5, -13, PCBZ + 1.6, PCBZ + 3.6))
add("esp32_headers", hdr, "#0d0d0d", "ic", (0, 0, 52), group="electronics")
for i, y0 in enumerate((0, 22)):
    hx = box(bx0 + 12, bx0 + 36, y0 - 2, y0 + 14, PCBZ + 3.6, PCBZ + 5.2)
    add(f"hx711_{i}", hx, "#c0262d", "pcb_red", (0, 0, 52), group="electronics",
        label="АЦП HX711 ×2 (80 Гц)" if i == 0 else None)
    add(f"hx711_chip_{i}", box(bx0 + 20, bx0 + 28, y0 + 3, y0 + 9, PCBZ + 5.2, PCBZ + 6.4), "#111111", "ic",
        (0, 0, 52), group="electronics")
ina = box(bx0 + 46, bx0 + 66, 4, 28, PCBZ + 3.6, PCBZ + 5.2)
add("ina226", ina, "#5a2d82", "pcb_purple", (0, 0, 52), group="electronics", label="INA226 (струм/напруга)")
buck = box(bx0 + 70, bx0 + 86, 4, 26, PCBZ + 3.6, PCBZ + 5.2)
add("buck", buck, "#1b4fa8", "pcb_blue", (0, 0, 52), group="electronics", label="DC-DC 5 В")
coil = cyl_z(3.5, PCBZ + 5.2, PCBZ + 9.2, bx0 + 78, 18)
add("buck_coil", coil, "#2a2a2a", "ic", (0, 0, 52), group="electronics")

oled = box(OLED[0] - 14, OLED[0] + 14, OLED[1] - 17, OLED[1] + 17, bz1 - 3.2, bz1 - 1.6)
add("oled_pcb", oled, "#1b4fa8", "pcb_blue", (0, 0, 80), group="electronics", label="Дисплей OLED 1.3\"")
oled_g = box(OLED[0] - 11, OLED[0] + 11, OLED[1] - 15, OLED[1] + 13, bz1 - 1.6, bz1 - 0.2)
add("oled_glass", oled_g, "#050608", "glass_dark", (0, 0, 80), group="electronics")
knob = cyl_z(7.5, bz1 + 4.5, bz1 + 19, *ENC).edges(">Z").fillet(1.5)
for k in range(24):
    a = 2 * math.pi * k / 24
    knob = knob.cut(cyl_z(0.7, bz1 + 6, bz1 + 20, ENC[0] + 7.6 * math.cos(a), ENC[1] + 7.6 * math.sin(a)))
add("encoder_knob", knob, "#3a3d44", "alu_dark", (0, 0, 128), group="electronics", label="Енкодер з кнопкою")
est_base = cyl_z(14, bz1 + 4, bz1 + 12, *ESTOP)
add("estop_ring", est_base, "#f2c200", "plastic_yellow", (0, 0, 128), group="electronics", label="Аварійна кнопка STOP")
dome = cq.Workplane("XY").sphere(20).intersect(box(-25, 25, -25, 25, 12, 25)).translate((ESTOP[0], ESTOP[1], bz1))
dome = dome.union(cyl_z(9, bz1 + 12, bz1 + 20, *ESTOP))
add("estop_dome", dome, "#d01f1f", "plastic_red", (0, 0, 128), group="electronics")
tog = cyl_z(6, bz1 + 4, bz1 + 9, *ARM).union(
    cyl_z(1.6, bz1 + 9, bz1 + 24, *ARM).rotate((ARM[0], ARM[1], bz1 + 9), (ARM[0] + 1, ARM[1], bz1 + 9), 18))
add("arm_switch", tog, "#d9dde2", "chrome", (0, 0, 128), group="electronics", label="Ключ ARM (взведення)")

# XT60 input connector with battery lead
xt = box(bx1 - 1, bx1 + 15, -26, -14, bz0 + 15, bz0 + 22).edges("|X").fillet(1.2)
add("xt60_in", xt, "#f2c200", "plastic_yellow", (30, 0, 0), group="power", label="Вхід живлення XT60 (2–6S)")


def wire(points, r, color, name, material="silicone_wire", explode=(0, 0, 0), group="wires"):
    pts = [cq.Vector(*p) for p in points]
    path = cq.Workplane("XY").spline(pts, includeCurrent=False)
    t = pts[1] - pts[0]
    t = t.normalized()
    plane = cq.Plane(origin=pts[0], xDir=(t.cross(cq.Vector(0, 0, 1)) if abs(t.z) < 0.9 else cq.Vector(1, 0, 0)), normal=t)
    w = cq.Workplane(plane).circle(r).sweep(path, transition="round")
    add(name, w, color, material, explode, group=group)


# battery lead
for i, (col, dy) in enumerate([("#c81e1e", -23), ("#151515", -17)]):
    wire([(bx1 + 15, dy, bz0 + 18.5), (bx1 + 35, dy, bz0 + 18), (bx1 + 55, dy * 1.4, bz0 + 4), (bx1 + 70, dy * 1.8, bz0 - 10)],
         2.0, col, f"wire_batt_{i}", explode=(40, 0, 0))
# ESC power (box -> esc)
for i, (col, dy) in enumerate([("#c81e1e", 4), ("#151515", -4)]):
    wire([(bx0 + 2, dy * 0.6, bz0 + 18), (bx0 - 6, dy, bz0 + 14), (112, dy, RAIL_TOP + 9), (106.5, dy, RAIL_TOP + 8)],
         1.6, col, f"wire_esc_pwr_{i}")
# motor phase wires (slack loop on -Y side)
for i, col in enumerate(["#1c1c1c", "#2a2a2a", "#3a3a3a"]):
    dy = (i - 1) * 3.2
    wire([(66, dy, RAIL_TOP + 8), (58, -12 + dy, RAIL_TOP + 14), (55, -42 + dy, 70), (35, -44 + dy, 120),
          (-5, -36 + dy, 150), (-25, -16 + dy, H - 6), (-31, -4 + dy, H - 6)],
         0.9, col, f"wire_phase_{i}")
# load cell cables
wire([(CX, -6.5, CELL_Z0 + 40), (CX + 2, -14, CELL_Z0 + 30), (50, -26, 60), (90, -34, 50), (bx0 - 2, 30, bz0 + 30), (bx0 + 3, 30, bz0 + 30)],
     1.4, "#8a8f96", "cable_thrust_cell", material="cable")
wire([(66, TCY, TC_BOT + 6), (78, TCY + 4, 140), (96, 50, 90), (bx0 - 2, 45, bz0 + 30), (bx0 + 3, 45, bz0 + 30)],
     1.4, "#8a8f96", "cable_torque_cell", material="cable")


# ----------------------------------------------------------------------------
# EXPORT
# ----------------------------------------------------------------------------
def main(out):
    os.makedirs(os.path.join(out, "parts"), exist_ok=True)
    os.makedirs(os.path.join(out, "print"), exist_ok=True)
    assy = cq.Assembly(name="ThrustLab")
    meta = []
    for p in parts:
        shp = p["shape"]
        fn = os.path.join(out, "parts", p["name"] + ".stl")
        cq.exporters.export(shp, fn, tolerance=0.03, angularTolerance=0.08)
        c = p["color"].lstrip("#")
        rgb = tuple(int(c[i:i + 2], 16) / 255 for i in range(0, 6, 2))
        assy.add(shp, name=p["name"], color=cq.Color(*rgb))
        if p["printed"]:
            bb = shp.val().BoundingBox()
            pr = shp.translate((-bb.center.x, -bb.center.y, -bb.zmin))
            cq.exporters.export(pr, os.path.join(out, "print", p["name"] + ".stl"), tolerance=0.02, angularTolerance=0.05)
            cq.exporters.export(pr, os.path.join(out, "print", p["name"] + ".step"))
        bb = shp.val().BoundingBox()
        meta.append(dict(name=p["name"], color=p["color"], material=p["material"], explode=p["explode"],
                         printed=p["printed"], group=p["group"], label=p["label"],
                         center=[bb.center.x, bb.center.y, bb.center.z]))
        print("ok", p["name"])
    assy.export(os.path.join(out, "thrustlab_assembly.step"))
    try:
        assy.export(os.path.join(out, "thrustlab_assembly.glb"))
    except Exception as e:  # pragma: no cover
        print("glb export failed:", e)
    json.dump(dict(params=P, axis_height=H, parts=meta), open(os.path.join(out, "parts.json"), "w"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out")
