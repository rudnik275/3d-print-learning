# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "trimesh"]
# ///
"""Stone lamp shade for the A1 mini: a thin asymmetric pebble with paper-like creases.

uv run lamp.py [out_dir]      mm, sole at z = 0, front faces -Y, crown at +X.

Lit, a crease has to read darker than the band next to it, so the wall is thicker there:
the outside dips into the crease and the inside bulges by more than that. Where the wall
leans over the inside, the bulge shrinks to what prints without support.
"""

import sys
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator

WALL = 0.84  # band thickness = two 0.42 lines
CREASE_EXTRA = 0.60  # extra thickness under a crease, where the slope allows
CREASE_DEPTH = 0.50  # outside dip
PITCH = 3.05  # crease spacing along the surface
BORE = 96.0  # opening for the base, diameter
FLANGE = 1.2  # thickness of the flat ring the shade stands on
MAX_LEAN = 70.0  # inside overhang the bulge may reach, degrees from vertical
CEILING_SLOPE = 14.0  # below this slope the crown closes with a flat bridge
H = 106.2
APEX_X = 40.0

# Silhouette traced from the reference picture (0.303 mm per pixel): z, left, right.
# Only the last 9 mm above the sole are pulled in, to 58 degrees of overhang.
SIL = np.array([
    [0.0, -59.3, 58.6], [3.9, -65.4, 64.3], [6.4, -69.2, 67.9], [8.8, -72.8, 71.0],
    [13.6, -79.0, 76.2], [18.5, -83.0, 79.8], [23.4, -84.8, 82.0], [28.2, -85.1, 83.3],
    [33.1, -84.1, 84.1], [37.9, -82.1, 84.4], [42.7, -79.1, 84.3], [47.6, -75.0, 83.9],
    [57.3, -64.5, 82.2], [67.0, -50.7, 79.5], [76.7, -34.3, 75.7], [86.4, -15.5, 70.9],
    [91.2, -5.4, 67.9], [96.0, 6.0, 64.0], [100.9, 19.0, 57.9], [103.3, 26.4, 53.2],
])


def smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


# Everything is a function of s = sqrt(H) - sqrt(H - z): linear in s at the apex is a round crown.
S1 = np.sqrt(H)
_s = np.r_[S1 - np.sqrt(H - SIL[:, 0]), S1]
_left = CubicSpline(_s, np.r_[SIL[:, 1], APEX_X])
_right = CubicSpline(_s, np.r_[SIL[:, 2], APEX_X])


def half_depth(z):
    lo = 56.5 + 10.0 * np.sin(np.clip(z / 28, 0, 1) * np.pi / 2) ** 0.95
    u = np.clip((z - 28) / (H - 28), 0, 1)
    return np.where(z < 28, lo, 66.5 * (1 - u**2) ** 0.60)


_sd = np.linspace(0, S1, 60)
_depth = CubicSpline(_sd, half_depth(H - (S1 - _sd) ** 2))


def body(s, a):
    """Smooth pebble. s: meridian parameter, a: azimuth."""
    s, a = np.broadcast_arrays(s, a)
    z = H - (S1 - s) ** 2
    l, r, b = _left(s), _right(s), _depth(s)
    x = (l + r) / 2 + (r - l) / 2 * np.cos(a)
    egg = 1 + 0.06 * np.cos(a) * smooth((H - z) / 60)  # fuller towards the crown side
    return np.stack((x, b * np.sin(a) * egg, z), -1)


def normal(s, a, e=1e-4):
    s = np.clip(s, 2 * e, S1 - 0.02)
    ds = body(s + e, a) - body(s - e, a)
    da = body(s, a + e) - body(s, a - e)
    n = np.cross(da, ds)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def _arclength():
    """Surface distance as a function of height, mean of the front and the crown side."""
    s = np.linspace(0, S1, 4000)
    total = 0
    for a in (-np.pi / 2, 0.0):
        p = body(s, np.full_like(s, a))
        total = total + np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))] / 2
    return s, total


_as, _al = _arclength()
arc_of_z = PchipInterpolator(H - (S1 - _as[:-1]) ** 2, _al[:-1])


def crease(p, a):
    """0 on a crease line, 1 in the middle of a band."""
    x, z = p[..., 0], p[..., 2]
    free = smooth((z - 4) / 24)  # parallel to the bed at the sole
    tilt = 0.10 * smooth((z - 45) / 50)  # lines climb towards the crown
    wander = 0.52 * np.sin(2 * a + 1.3 + z / 19) + 0.38 * np.sin(3 * a - z / 13 + 0.4)
    wander = wander + 0.20 * np.sin(5 * a + z / 9) + 0.22 * np.sin(z / 2.9 + 0.8 * np.sin(a + 0.6))
    h = np.clip(z - tilt * (x - APEX_X) - free * wander, 0, H - 0.01)
    f = arc_of_z(h) / PITCH - 0.35
    return 2 * np.abs(f - np.round(f))


def skins(s, a):
    p, n = body(s, a), normal(s, a)
    z = p[..., 2]
    lean = np.degrees(np.arcsin(np.clip(n[..., 2], -1, 1)))  # + leans in, - flares out
    u = crease(p, a)
    fade = smooth((z - 1.5) / 3) * smooth((H - z - 1.2) / 5)
    dip = CREASE_DEPTH - 0.28 * smooth((np.abs(lean) - 20) / 35)

    # Steepest side of a cosine bump of amplitude q is pi q / band width on the surface.
    slope = np.tan(np.radians(np.clip(MAX_LEAN - np.maximum(lean, 0), 0, 55)))
    width = PITCH * np.maximum(1.0, 0.72 / np.maximum(np.cos(np.radians(lean)), 0.2))
    room = slope * width / np.pi
    bulge = np.minimum(dip + CREASE_EXTRA, room)
    dip = np.minimum(dip, 0.6 * bulge)  # a crease is never thinner than the band
    outer = p - (dip * fade * (1 - u) ** 2.4)[..., None] * n
    # Where there is room to spare the bulge gets narrower: a thinner dark line.
    sharp = 1 + 0.9 * smooth((room / (dip + CREASE_EXTRA) - 1) / 0.6)
    q = (0.5 + 0.5 * np.cos(np.pi * u)) ** sharp
    inner = p - (WALL + bulge * fade * q)[..., None] * n
    return outer, inner


def rows(step):
    """Meridian stations equally spaced along the surface."""
    s, l = _arclength()
    return np.interp(np.linspace(0, l[-1], int(l[-1] / step) + 1), l, s)


def trim(col, lo, hi, count):
    """Cut every column of the inner skin at two heights and resample it."""
    n, m, _ = col.shape
    out = np.empty((count, m, 3))
    idx = np.arange(n)
    for j in range(m):
        z = col[:, j, 2]
        i0 = np.nonzero(z > lo)[0][0]
        i1 = np.nonzero(z > hi)[0][0]
        k0 = i0 - 1 + (lo - z[i0 - 1]) / (z[i0] - z[i0 - 1])
        k1 = i1 - 1 + (hi - z[i1 - 1]) / (z[i1] - z[i1 - 1])
        k = np.linspace(k0, k1, count)
        for c in range(3):
            out[:, j, c] = np.interp(k, idx, col[:, j, c])
    out[0, :, 2], out[-1, :, 2] = lo, hi
    return out


def crown_ceiling():
    """Height of the flat roof inside: where the ridge gets flatter than CEILING_SLOPE."""
    s = rows(0.1)
    s = s[s < S1 - 0.03]
    p = body(s, np.full_like(s, np.pi))
    slope = np.degrees(np.arctan2(np.gradient(p[:, 2]), np.abs(np.gradient(p[:, 0]))))
    z = p[(slope < CEILING_SLOPE) & (p[:, 2] > 80), 2][0]
    return round(z - WALL / np.cos(np.radians(CEILING_SLOPE)), 2)


def build(cols=384, step_out=0.2, step_in=0.3):
    import trimesh

    a = np.arange(cols) * 2 * np.pi / cols
    s = rows(step_out)[:-1]
    outer = skins(s[:, None], a[None])[0]
    outer[0, :, 2] = 0

    fine = rows(0.1)
    fine = fine[fine < S1 - 0.03]
    inner_raw = skins(fine[:, None], a[None])[1]
    ceiling = crown_ceiling()
    inner = trim(inner_raw, FLANGE, ceiling, int(_al[-1] / step_in))

    def circle(z):
        return np.stack((BORE / 2 * np.cos(a), BORE / 2 * np.sin(a), np.full(cols, z)), -1)

    # One strip: ceiling down the inside, over the flange, through the bore, up the outside.
    stack = np.concatenate((inner[::-1], circle(FLANGE)[None], circle(0.0)[None], outer))
    v = np.vstack((stack.reshape(-1, 3), inner[-1].mean(0), [APEX_X, 0, H]))
    i = np.arange((len(stack) - 1) * cols)
    j = i + 1 - cols * (i % cols == cols - 1)
    k, k1, o = np.arange(cols), (np.arange(cols) + 1) % cols, len(i)
    f = np.vstack((
        np.c_[i, j, i + cols], np.c_[j, j + cols, i + cols],
        np.c_[k1, k, np.full(cols, len(v) - 2)], np.c_[o + k, o + k1, np.full(cols, len(v) - 1)],
    ))
    mesh = trimesh.Trimesh(v, f, process=False)
    return mesh, outer, inner, ceiling


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent)
    out.mkdir(parents=True, exist_ok=True)
    mesh, outer, inner, ceiling = build()
    assert mesh.is_watertight and mesh.is_winding_consistent and mesh.volume > 0
    size = mesh.extents
    assert (size < 176).all(), size
    span = np.ptp(inner[-1], axis=0)
    print(f"size {size.round(1)}  volume {mesh.volume / 1000:.1f} cm3  {len(mesh.faces)} faces")
    print(f"ceiling z {ceiling}, bridge {span[0]:.0f} x {span[1]:.0f} mm, crown {H - ceiling:.2f} mm thick")
    mesh.export(out / "lamp-shade.stl")
