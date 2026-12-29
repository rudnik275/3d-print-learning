# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "trimesh"]
# ///
"""Stone lamp shade for the A1 mini, v2: a thin asymmetric pebble with paper-like creases.

uv run lamp.py [out_dir]     mm, sole at z = 0, front faces -Y, crown at +X.

The mesh is a stack of flat contours, one per printed layer, so what the slicer cuts is exactly
what is designed here:
- creases run level with the layers: no stair-steps where a crease would cross a layer;
- in every layer the wall is a whole number of extrusion lines all the way round (WINDOWS),
  so no line starts or stops halfway, which showed as dashes when lit;
- a crease is one line thicker than the band, so it glows darker.
"""

import sys
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator

WALL = 0.84  # band thickness, across the wall
WALL_CROWN = 0.65  # same, where the crown closes
CREASE_EXTRA = 0.52  # extra thickness under a crease
CREASE_DEPTH = 0.50  # outside dip of a crease
PITCH = 3.05  # crease spacing along the surface
BORE = 96.0  # opening for the base, diameter
FLANGE = 1.2  # flat ring the shade stands on
H = 106.2
APEX_X = 40.0

LAYER, FIRST = 0.08, 0.20
CEILING_SLOPE = 12.0  # below this slope the crown closes with a small flat bridge
REACH = 0.28  # how far the inside may step over air from one layer to the next

# Wall widths at which Orca's Arachne switches to 2, 3, 4 ... lines: both wall line widths 0.60,
# layer 0.08, measured on a sliced wedge. Wide lines let two loops cover 0.7 to 1.5 mm.
WINDOWS = [0.69, 1.54, 1.86, 2.70, 3.02]

# Silhouette traced from the reference picture: z, left, right.
SIL = np.array([
    [0.0, -59.3, 58.6], [3.9, -65.4, 64.3], [6.4, -69.2, 67.9], [8.8, -72.8, 71.0],
    [13.6, -79.0, 76.2], [18.5, -83.0, 79.8], [23.4, -84.8, 82.0], [28.2, -85.1, 83.3],
    [33.1, -84.1, 84.1], [37.9, -82.1, 84.4], [42.7, -79.1, 84.3], [47.6, -75.0, 83.9],
    [57.3, -64.5, 82.2], [67.0, -50.7, 79.5], [76.7, -34.3, 75.7], [86.4, -15.5, 70.9],
    [91.2, -5.4, 67.9], [96.0, 6.0, 64.0], [98.5, 12.0, 61.3], [100.9, 18.2, 57.9], [103.3, 25.2, 52.9],
    [105.2, 32.2, 47.4],
])


def windows():
    """Range of wall widths for every line count, kept clear of the switching points."""
    edges = np.array(WINDOWS)
    while edges[-1] < 9:
        edges = np.r_[edges, edges[-2] + WINDOWS[-1] - WINDOWS[-3]]
    return {n + 2: (edges[n] + 0.05, edges[n + 1] - 0.05) for n in range(len(edges) - 1)}


def smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


S1 = np.sqrt(H)
_s = np.r_[S1 - np.sqrt(H - SIL[:, 0]), S1]
_left = CubicSpline(_s, np.r_[SIL[:, 1], APEX_X])
_right = CubicSpline(_s, np.r_[SIL[:, 2], APEX_X])


def _half_depth(z):
    lo = 56.5 + 10.0 * np.sin(np.clip(z / 28, 0, 1) * np.pi / 2) ** 0.95
    u = np.clip((z - 28) / (H - 28), 0, 1)
    return np.where(z < 28, lo, 66.5 * (1 - u**2) ** 0.60)


_sd = np.linspace(0, S1, 60)
_depth = CubicSpline(_sd, _half_depth(H - (S1 - _sd) ** 2))


def body(s, a):
    """Smooth pebble. s: meridian parameter, linear at the apex; a: azimuth."""
    s, a = np.broadcast_arrays(s, a)
    z = H - (S1 - s) ** 2
    l, r, b = _left(s), _right(s), _depth(s)
    egg = 1 + 0.06 * np.cos(a) * smooth((H - z) / 60)
    return np.stack(((l + r) / 2 + (r - l) / 2 * np.cos(a), b * np.sin(a) * egg, z), -1)


def s_of(z):
    return S1 - np.sqrt(np.maximum(H - z, 0))


def normal(s, a, e=1e-4):
    s = np.clip(s, 2 * e, S1 - 0.02)
    n = np.cross(body(s, a + e) - body(s, a - e), body(s + e, a) - body(s - e, a))
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def _arclength():
    s = np.linspace(0, S1, 4000)
    total = 0
    for a in (-np.pi / 2, 0.0):  # mean of the front and the crown side
        p = body(s, np.full_like(s, a))
        total = total + np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))] / 2
    return s, total


_as, _al = _arclength()
arc_of_z = PchipInterpolator(H - (S1 - _as[:-1]) ** 2, _al[:-1])


def layers():
    """Middle height and thickness of every printed layer."""
    n = round((H - FIRST) / LAYER)
    return np.r_[FIRST / 2, FIRST + LAYER * (np.arange(n) + 0.5)], np.r_[FIRST, np.full(n, LAYER)]


def design(cols=300):
    """Outer and inner contour of every layer, ceiling height."""
    z, th = layers()
    a = np.arange(cols) * 2 * np.pi / cols
    s = s_of(z)
    p, n3 = body(s[:, None], a[None]), normal(s[:, None], a[None])
    lean = np.degrees(np.arcsin(np.clip(n3[..., 2], -1, 1)))  # + leans in, - flares out
    cosl = np.maximum(np.cos(np.radians(lean)), 0.12)
    nh = n3[..., :2] / np.linalg.norm(n3[..., :2], axis=-1, keepdims=True)

    # Creases sit on layer middles; the spacing breathes a little, as if folded by hand.
    arc = arc_of_z(np.clip(z, 0, H - 0.01))
    k = np.arange(1, int(arc[-1] / PITCH) + 1)
    at = PITCH * (k + 0.10 * np.sin(2.3 * k) + 0.07 * np.sin(1.1 * k + 1))
    at = np.array([arc[np.argmin(abs(arc - q))] for q in at])
    near = np.argmin(abs(arc[:, None] - at[None]), axis=1)
    d = abs(arc - at[near])
    u = np.clip(d / (PITCH / 2), 0, 1)
    band = np.searchsorted(at, arc)

    fade = smooth((z - 1.5) / 3) * smooth((H - z - 1.0) / 5)
    dip = CREASE_DEPTH - 0.34 * smooth((abs(lean) - 20) / 38)
    dip = dip * (fade * (1 - u) ** 2.4)[:, None] / cosl
    outer = p[..., :2] - dip[..., None] * nh

    q = np.exp(-((d / 0.42) ** 2)) * fade
    wall = WALL - (WALL - WALL_CROWN) * smooth((lean - 68) / 11)
    extra = CREASE_EXTRA * (1 - 0.45 * smooth((lean - 45) / 20))
    base = wall / cosl
    want = base + extra * q[:, None] / cosl

    # Whole lines: one count for a band, one more in its creases.
    width = np.empty_like(want)
    count = np.empty(len(z), int)

    def fit(w, c, win):  # error in the thickness light has to cross
        return (np.abs(w - np.clip(w, *win)) * c).mean() + 0.01 * abs(w.mean() - sum(win) / 2)

    win = windows()
    for i in range(len(z)):
        same = (band == band[i]) & (u > 0.5)
        near_top = z[i] > H - 9 or not same.any()
        row, across = (want[i], cosl[i]) if near_top else (base[same], cosl[same])
        m = min(win, key=lambda c: fit(row, across, win[c]))
        if q[i] > 0.45 and not near_top:
            peak = want[np.argmax(q * (near == near[i]))]
            m = min((m, m + 1), key=lambda c: fit(peak, cosl[i], win[c]))
        count[i] = m
        width[i] = np.clip(want[i], *win[m])

    # The inside may step only so far over air: a crease swells over several layers,
    # starting below it (first pass) and, where that is not enough, ending later (second pass).
    move = np.zeros_like(width)
    move[1:] = ((outer[:-1] - outer[1:]) * nh[1:]).sum(-1)
    drift = np.zeros_like(width)
    drift[1:] = ((p[:-1, :, :2] - p[1:, :, :2]) * nh[1:]).sum(-1)
    reach = np.maximum(REACH, drift + 0.06)
    lo = np.array([win[c][0] for c in count])
    hi = np.array([win[c][1] for c in count])
    for i in range(len(z) - 1, 1, -1):
        width[i - 1] = np.clip(np.maximum(width[i - 1], width[i] + move[i] - reach[i]), lo[i - 1], hi[i - 1])
    for i in range(1, len(z)):
        width[i] = np.maximum(np.minimum(width[i], width[i - 1] + reach[i] - move[i]), lo[i])

    # The crown closes with a flat bridge where the ridge gets flatter than the limit.
    ridge = body(s, np.full_like(s, np.pi))
    slope = np.degrees(np.arctan2(np.gradient(ridge[:, 2]), abs(np.gradient(ridge[:, 0]))))
    top = np.nonzero((slope < CEILING_SLOPE) & (z > 80))[0][0]
    ceiling = z[top - 1] + th[top - 1] / 2
    inner = outer - width[..., None] * nh
    return {"z": z, "th": th, "a": a, "outer": outer, "inner": inner[:top], "nh": nh, "lean": lean,
            "width": width, "count": count, "u": u, "ceiling": ceiling, "top": top}


def build(g):
    import trimesh

    a, cols, top = g["a"], len(g["a"]), g["top"]

    def ring(xy, z):
        return np.c_[xy, np.full(cols, z)]

    circle = BORE / 2 * np.c_[np.cos(a), np.sin(a)]
    edge = np.cumsum(g["th"])
    floor = int(np.argmin(abs(edge - FLANGE))) + 1
    lip = edge[floor - 1]
    stack = [ring(g["inner"][top - 1], g["ceiling"])]
    stack += [ring(g["inner"][i], g["z"][i]) for i in range(top - 1, floor - 1, -1)]
    stack += [ring(g["inner"][floor], lip), ring(circle, lip), ring(circle, 0), ring(g["outer"][0], 0)]
    stack += [ring(g["outer"][i], g["z"][i]) for i in range(len(g["z"]))]
    stack = np.stack(stack)
    v = np.vstack((stack.reshape(-1, 3), stack[0].mean(0), [APEX_X, 0, H]))
    i = np.arange((len(stack) - 1) * cols)
    j = i + 1 - cols * (i % cols == cols - 1)
    k, k1, o = np.arange(cols), (np.arange(cols) + 1) % cols, len(i)
    f = np.vstack((
        np.c_[i, j, i + cols], np.c_[j, j + cols, i + cols],
        np.c_[k1, k, np.full(cols, len(v) - 2)], np.c_[o + k, o + k1, np.full(cols, len(v) - 1)],
    ))
    return trimesh.Trimesh(v, f, process=False)


def report(g):
    z, top = g["z"], g["top"]
    inn = -((g["inner"][1:] - g["inner"][:-1]) * g["nh"][1:top]).sum(-1)
    out = ((g["outer"][1:] - g["outer"][:-1]) * g["nh"][1:]).sum(-1)
    across = g["width"] * np.maximum(np.cos(np.radians(g["lean"])), 0.12)
    print(" z   lines  | wall across: band min..max | crease mean | step over air, mm: outside, inside p95 / max")
    for lo in range(0, 106, 9):
        m = (z >= lo) & (z < lo + 9)
        mi = m[1:top] & (z[1:top] > 1.4)
        b, c = across[m & (g["u"] > 0.6)], across[m & (g["u"] < 0.1)]
        print(f"{lo:3d}  {min(g['count'][m])}..{max(g['count'][m])}  | {b.min():.2f}..{b.max():.2f} mean {b.mean():.2f} | "
              f"{c.mean() if c.size else 0:.2f} | {max(out[m[1:]].max(), 0):.2f}  "
              f"{np.percentile(inn[mi], 95) if mi.any() else 0:.2f} / {inn[mi].max() if mi.any() else 0:.2f}")
    hole = np.ptp(g["inner"][-1], axis=0)
    print(f"crown: ceiling {g['ceiling']:.2f}, middle {H - g['ceiling']:.2f} mm thick, bridge {hole[0]:.0f} x {hole[1]:.0f} mm")


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent)
    out.mkdir(parents=True, exist_ok=True)
    g = design()
    report(g)
    mesh = build(g)
    assert mesh.is_watertight and mesh.is_winding_consistent and mesh.volume > 0
    assert (mesh.extents < 176).all(), mesh.extents
    print(f"size {mesh.extents.round(1)}  {mesh.volume / 1000:.1f} cm3  {len(mesh.faces)} faces  {len(g['z'])} layers")
    mesh.export(out / "lamp-shade.stl")
