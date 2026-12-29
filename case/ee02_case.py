"""EE02 board case and LP103395 battery cradle. Run: .venv/bin/python case/ee02_case.py

The lid is exported in print orientation (outer face on the bed).
Coordinates are board-relative, component side up, origin at the board's bottom-left
corner (KiCad y flipped). Board data comes from the EE02 V1.0 KiCad PCB.
"""
from pathlib import Path

import numpy as np
import trimesh
from manifold3d import Manifold

OUT = Path(__file__).resolve().parent / "stl"

BOARD_W, BOARD_H, PCB_T = 41.2, 80.0, 1.6
CLR = 0.4
WALL = 2.0
FLOOR = 2.0
STANDOFF = 1.5
INNER_Z = 9.0
LID_T = 1.6
FLANGE = 12.0
M3 = 3.4

BOARD_Z = FLOOR + STANDOFF
PCB_TOP = BOARD_Z + PCB_T
SIDE_GAP = 1.4 + 0.6
IX0, IX1 = -SIDE_GAP, BOARD_W + CLR
IY0, IY1 = -CLR, BOARD_H + CLR
WALL_TOP = BOARD_Z + INNER_Z


def ky(y):
    return BOARD_H - y


KEYS = {"KEY1": ky(31.6), "KEY2": ky(40.9), "KEY3": ky(50.3)}
RESET_Y = ky(59.6)
SW1 = (1.4, 4.9, ky(74.2), ky(65.2))
USB_Y = ky(14.4)
JST_X = (24.2, 32.3)
FPC_Y = (ky(73.5) - 2, ky(40.0) + 2)
LEDS = [(40.4, ky(12.6)), (1.1, ky(26.2))]
PRESS_POSTS = [(10.0, ky(78.0)), (30.0, ky(78.0)), (37.0, ky(3.0))]
SWITCH_Z = PCB_TOP + 1.75


def box(x0, y0, z0, x1, y1, z1):
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def cyl(x, y, z0, h, r, seg=32):
    return Manifold.cylinder(h, r, r, seg).translate([x, y, z0])


def flange_plate(x0, y0, x1, y1, holes):
    plate = box(x0, y0 - FLANGE, 0, x1, y1 + FLANGE, FLOOR)
    for hx, hy in holes:
        plate -= cyl(hx, hy, -1, FLOOR + 2, M3 / 2)
    return plate


def base():
    ox0, oy0, ox1, oy1 = IX0 - WALL, IY0 - WALL, IX1 + WALL + 6.0, IY1 + WALL
    cx = (ox0 + ox1) / 2
    holes = [(ox0 + 8, oy0 - FLANGE / 2), (ox1 - 8, oy0 - FLANGE / 2),
             (ox0 + 8, oy1 + FLANGE / 2), (ox1 - 8, oy1 + FLANGE / 2)]
    body = flange_plate(ox0, oy0, ox1, oy1, holes)
    body += box(ox0, oy0, 0, ox1, oy1, WALL_TOP)
    body -= box(IX0, IY0, FLOOR, IX1 + 6.0, IY1, WALL_TOP + 1)
    for x0, x1 in [(2, 8), (BOARD_W - 8, BOARD_W - 2)]:
        for y0, y1 in [(2, 8), (BOARD_H - 8, BOARD_H - 2)]:
            body += box(x0, y0, FLOOR - 0.01, x1, y1, BOARD_Z)
    body += box(BOARD_W + CLR, IY0, FLOOR - 0.01, BOARD_W + CLR + 1.2, FPC_Y[0], WALL_TOP)
    body += box(BOARD_W + CLR, FPC_Y[1], FLOOR - 0.01, BOARD_W + CLR + 1.2, IY1, WALL_TOP)

    body -= box(IX1 + 0.6, FPC_Y[0], -1, IX1 + 5.4, FPC_Y[1], FLOOR + 1)
    body -= box(IX1 + 4, FPC_Y[0], BOARD_Z, ox1 + 1, FPC_Y[1], WALL_TOP + 1)

    body -= box(ox0 - 1, USB_Y - 6.5, PCB_TOP - 1.0, IX0 + 0.1, USB_Y + 6.5, WALL_TOP + 1)
    body -= box(JST_X[0] - 1.5, IY1 - 0.1, PCB_TOP - 0.5, JST_X[1] + 1.5, oy1 + 1, WALL_TOP + 1)

    tab_w, slot = 6.0, 0.7
    for y in KEYS.values():
        body -= box(ox0 - 1, y - tab_w / 2 - slot, FLOOR + 1.0, IX0 + 0.1, y + tab_w / 2 + slot, WALL_TOP + 1)
        tab = box(IX0 - 1.1, y - tab_w / 2, FLOOR + 1.0 - 0.01, IX0, y + tab_w / 2, WALL_TOP - 0.6)
        tab += box(IX0 - 0.01, y - 1.5, SWITCH_Z - 1.2, IX0 + 0.5, y + 1.5, SWITCH_Z + 1.2)
        tab += Manifold.sphere(2.2, 32).scale([0.8, 1, 1]).translate([IX0 - 1.1, y, SWITCH_Z])
        body += tab
    body -= Manifold.cylinder(WALL + 2, 1.0, 1.0, 24).rotate([0, 90, 0]).translate([ox0 - 1, RESET_Y, SWITCH_Z])
    return body


def lid():
    ox0, oy0, ox1, oy1 = IX0 - WALL, IY0 - WALL, IX1 + WALL + 6.0, IY1 + WALL
    t = 0.2
    body = box(ox0, oy0, 0, ox1, oy1, LID_T)
    lip = box(IX0 + t, IY0 + t, LID_T - 0.01, IX1 + 6.0 - t, IY1 - t, LID_T + 2.0)
    lip -= box(IX0 + t + 1.2, IY0 + t + 1.2, LID_T - 1, IX1 + 6.0 - t - 1.2, IY1 - t - 1.2, LID_T + 3)
    lip -= box(IX0 - 1, FPC_Y[0], LID_T - 1, IX1 + 7, FPC_Y[1], LID_T + 3)
    lip -= box(IX0 - 1, USB_Y - 7, LID_T - 1, IX0 + 2, USB_Y + 7, LID_T + 3)
    lip -= box(JST_X[0] - 2, IY1 - 2, LID_T - 1, JST_X[1] + 2, IY1 + 1, LID_T + 3)
    for y in KEYS.values():
        lip -= box(IX0 - 1, y - 4, LID_T - 1, IX0 + 2, y + 4, LID_T + 3)
    body += lip
    post_h = WALL_TOP - PCB_TOP
    for x, y in PRESS_POSTS:
        body += cyl(x, y, LID_T - 0.01, post_h, 1.25)
    for x, y in LEDS:
        body -= cyl(x, y, -1, LID_T + 2, 1.2)
    x0, x1, y0, y1 = SW1
    body -= box(x0 - 0.5, y0 - 0.5, -1, x1 + 0.5, y1 + 0.5, LID_T + 4)
    for n, y in enumerate(KEYS.values(), start=1):
        for i in range(n):
            body -= cyl(IX0 + 4.0 + i * 2.6, y, -0.5, 1.0, 0.8)
    return body.mirror([0, 1, 0])


def battery_cradle(cell=(95.0, 33.0, 10.0)):
    L, W, H = cell[0] + 2.0, cell[1] + 2.0, cell[2] - 2.0
    w = 1.6
    holes = [(-w + 8, -w - FLANGE / 2), (L + w - 8, -w - FLANGE / 2),
             (-w + 8, W + w + FLANGE / 2), (L + w - 8, W + w + FLANGE / 2)]
    body = flange_plate(-w, -w, L + w, W + w, holes)
    body += box(-w, -w, 0, L + w, W + w, FLOOR + H)
    body -= box(0, 0, FLOOR, L, W, FLOOR + H + 1)
    body -= box(L - 1, W / 2 - 5, FLOOR, L + w + 1, W / 2 + 5, FLOOR + H + 1)
    for x in (L * 0.25, L * 0.75):
        body -= box(x - 6, -w - FLANGE + 2, -1, x + 6, -w - FLANGE + 5, FLOOR + 1)
        body -= box(x - 6, W + w + FLANGE - 5, -1, x + 6, W + w + FLANGE - 2, FLOOR + 1)
    return body


def save(m, name):
    mesh = m.to_mesh()
    tm = trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts))
    OUT.mkdir(exist_ok=True)
    tm.export(OUT / f"{name}.stl")
    lo, hi = tm.bounds
    print(f"{name}.stl  {hi[0]-lo[0]:.1f} x {hi[1]-lo[1]:.1f} x {hi[2]-lo[2]:.1f} mm  watertight={tm.is_watertight}")


if __name__ == "__main__":
    save(base(), "ee02_case_base")
    save(lid(), "ee02_case_lid")
    save(battery_cradle(), "battery_cradle")
