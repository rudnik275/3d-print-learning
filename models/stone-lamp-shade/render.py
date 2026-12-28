# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy", "scipy", "trimesh", "mitsuba", "pillow"]
# ///
"""Preview renders of the lamp shade: daylight and lit. uv run render.py <out_dir> [spp] [lit-front|lit-top|day-front|day-top]

Lit: every wall point passes light by its own thickness, T = 1 / (1 + t / 0.6 mm), a guess for
white PLA (not measured). Bulb: an 18 mm warm ball 25 mm above the sole. A preview, not a photometry.
"""
import sys
from pathlib import Path

import mitsuba as mi
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import lamp

mi.set_variant("scalar_rgb")
from mitsuba import ScalarTransform4f as T  # noqa: E402

out = Path(sys.argv[1])
spp = int(sys.argv[2]) if len(sys.argv) > 2 else 128
BASE = 9.0
WHICH = sys.argv[3] if len(sys.argv) > 3 else "all"


def shell_mesh(name, v, f, bsdf, color=None):
    m = mi.Mesh(name, mi.TensorXu(f.astype(np.uint32)), mi.TensorXf(v.astype(np.float32)),
                mi.TensorXf(np.zeros((0, 3), np.float32)), mi.TensorXf(np.zeros((0, 2), np.float32)))
    if color is not None:
        m.add_attribute("vertex_t", mi.TensorXf(color.astype(np.float32).reshape(-1, 1)))
    path = str(out / f".{name}-{WHICH}.ply")
    m.write_ply(path)
    return {"type": "ply", "filename": path, "face_normals": False, "bsdf": bsdf}


def outer_skin():
    a = np.arange(480) * 2 * np.pi / 480
    s = lamp.rows(0.2)[:-1]
    outer, inner = lamp.skins(s[:, None], a[None])
    t = np.linalg.norm(outer - inner, axis=-1)
    ceil = lamp.crown_ceiling()
    t = np.where(inner[..., 2] > ceil, np.maximum(t, (outer[..., 2] - ceil)), t)
    n = len(a)
    i = np.arange((len(s) - 1) * n)
    j = i + 1 - n * (i % n == n - 1)
    k = np.arange(n)
    v = np.vstack((outer.reshape(-1, 3), [lamp.APEX_X, 0, lamp.H]))
    f = np.vstack((np.c_[i, j, i + n], np.c_[j, j + n, i + n],
                   np.c_[len(i) + k, len(i) + (k + 1) % n, np.full(n, len(v) - 1)]))
    v[:, 2] += BASE
    return v, f, np.r_[t.ravel(), lamp.H - ceil]


v, f, t = outer_skin()


def scene(lit, origin, target, fov, size):
    d = {
        "type": "scene",
        "integrator": {"type": "path", "max_depth": 24 if lit else 8},
        "sensor": {"type": "perspective", "fov": fov, "fov_axis": "x",
                   "to_world": T().look_at(origin=origin, target=target, up=[0, 0, 1]),
                   "film": {"type": "hdrfilm", "width": size[0], "height": size[1], "rfilter": {"type": "gaussian"}},
                   "sampler": {"type": "independent", "sample_count": spp}},
        "floor": {"type": "rectangle", "to_world": T().scale([2000, 2000, 1]),
                  "bsdf": {"type": "diffuse", "reflectance": {"type": "rgb", "value": [0.16, 0.10, 0.06] if lit else [0.45, 0.42, 0.38]}}},
        "base": {"type": "cylinder", "p0": [0, 0, 0], "p1": [0, 0, BASE], "radius": 52,
                 "bsdf": {"type": "twosided", "b": {"type": "diffuse", "reflectance": {"type": "rgb", "value": [0.12, 0.06, 0.03]}}}},
        "plate": {"type": "disk", "to_world": T().translate([0, 0, BASE - 0.05]).scale(58),
                  "bsdf": {"type": "twosided", "b": {"type": "diffuse", "reflectance": {"type": "rgb", "value": [0.6] * 3}}}},
    }
    if lit:
        d["bulb"] = {"type": "sphere", "center": [0, 0, BASE + 25], "radius": 9,
                     "emitter": {"type": "area", "radiance": {"type": "rgb", "value": [34, 19.5, 8.6]}}}
        d["env"] = {"type": "constant", "radiance": {"type": "rgb", "value": [0.022, 0.024, 0.03]}}
        # transmit T, reflect the rest (white PLA absorbs little)
        d["shade"] = shell_mesh("shade", v, f, {
            "type": "principledthin", "roughness": 0.6, "diff_trans": {"type": "mesh_attribute", "name": "vertex_t"},
            "base_color": {"type": "rgb", "value": [0.93, 0.92, 0.89]}, "spec_trans": 0.0, "eta": 1.01},
            2.0 / (1 + t / 0.6))
    else:
        d["key"] = {"type": "rectangle", "to_world": T().look_at(origin=[-420, -260, 420], target=[0, 0, 40], up=[0, 0, 1]).scale(110),
                    "emitter": {"type": "area", "radiance": {"type": "rgb", "value": [11, 10.6, 10]}}}
        d["env"] = {"type": "constant", "radiance": {"type": "rgb", "value": [0.28, 0.29, 0.31]}}
        d["shade"] = shell_mesh("shade", v, f, {"type": "twosided", "b": {"type": "diffuse", "reflectance": {"type": "rgb", "value": [0.8, 0.79, 0.77]}}})
    return mi.load_dict(d)


views = {
    "front": ([0, -620, 105], [0, 0, 56], 19.5, (1100, 800)),
    "top": ([-300, -330, 420], [0, 0, 50], 20, (900, 800)),
}
for lit in (True, False):
    for name, (o, tg, fov, size) in views.items():
        if WHICH not in ("all", f"{'lit' if lit else 'day'}-{name}"):
            continue
        img = mi.render(scene(lit, o, tg, fov, size))
        mi.util.write_bitmap(str(out / f"{'lit' if lit else 'day'}-{name}.png"), img)
        print(lit, name, flush=True)
