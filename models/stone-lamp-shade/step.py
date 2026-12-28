# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy", "scipy", "build123d"]
# ///
"""Light STEP of the shade without creases, for fitting the base in CAD. uv run step.py <out_dir>"""
import sys
from pathlib import Path

import numpy as np
from build123d import Cylinder, Edge, Pos, Solid, Vertex, Wire, export_step

import lamp

CEILING = lamp.crown_ceiling()
a = np.arange(48) * 2 * np.pi / 48
s = lamp.rows(0.1)
s = s[s < lamp.S1 - 0.03]
skin = lamp.body(s[:, None], a[None])
inside = skin - lamp.WALL * lamp.normal(s[:, None], a[None])


def section(col, z):
    p = [(np.interp(z, col[:, j, 2], col[:, j, 0]), np.interp(z, col[:, j, 2], col[:, j, 1]), z) for j in range(len(a))]
    return Wire([Edge.make_spline([tuple(map(float, q)) for q in p], periodic=True)])


zo = np.r_[0, 3, 7, 12, 18, 24, 30, 38, 47, 57, 67, 76, 84, 91, 96, 100, 103, 104.8, 105.8]
zi = np.r_[lamp.FLANGE, 3.5, 7, 12, 18, 24, 30, 38, 47, 57, 67, 76, 84, 91, 96, 100, 102.3, CEILING]
outer = Solid.loft([section(skin, z) for z in zo] + [Vertex(lamp.APEX_X, 0, lamp.H)])
inner = Solid.loft([section(inside, z) for z in zi])
shade = outer - inner - Pos(0, 0, lamp.FLANGE / 2) * Cylinder(lamp.BORE / 2, lamp.FLANGE * 2)
assert shade.is_valid and len(shade.solids()) == 1
print("STEP", shade.bounding_box().size, f"{shade.volume / 1000:.1f} cm3", len(shade.faces()), "faces")
export_step(shade, str(Path(sys.argv[1]) / "lamp-shade-smooth.step"))
