# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy", "scipy", "trimesh", "mitsuba"]
# ///
"""Preview renders of the lamp shade. uv run render.py <out_dir> [spp] [lit-front|lit-top|day-front|day-top]

Lit: every wall point passes light by its own thickness, T = 0.8 exp(-t / 1.17 mm). The 1.17 comes from a
photo of the first print (crown 2.23 mm thick against 0.84 around it), so treat brightness as approximate.
"""
import sys
from pathlib import Path

import mitsuba as mi
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lamp

mi.set_variant("scalar_rgb")
from mitsuba import ScalarTransform4f as T  # noqa: E402

out = Path(sys.argv[1])
spp = int(sys.argv[2]) if len(sys.argv) > 2 else 64
which = sys.argv[3] if len(sys.argv) > 3 else "all"
BASE = 9.0


def skin():
    g = lamp.design(cols=300)
    keep = np.r_[np.arange(0, len(g["z"]), 2)]
    outer, z = g["outer"][keep], g["z"][keep]
    across = np.maximum(np.cos(np.radians(g["lean"])), 0.12)
    t = (g["width"] * across)[keep]
    t[z > g["ceiling"]] = lamp.H - g["ceiling"]
    n = outer.shape[1]
    v = np.concatenate((outer, np.broadcast_to(z[:, None, None], (*outer.shape[:2], 1))), -1).reshape(-1, 3)
    v = np.vstack((v, [lamp.APEX_X, 0, lamp.H]))
    i = np.arange((len(z) - 1) * n)
    j = i + 1 - n * (i % n == n - 1)
    k = np.arange(n)
    f = np.vstack((np.c_[i, j, i + n], np.c_[j, j + n, i + n], np.c_[len(i) + k, len(i) + (k + 1) % n, np.full(n, len(v) - 1)]))
    v[:, 2] += BASE
    return v, f, np.r_[t.ravel(), lamp.H - g["ceiling"]]


def shell(v, f, bsdf, name, color=None):
    m = mi.Mesh(name, mi.TensorXu(f.astype(np.uint32)), mi.TensorXf(v.astype(np.float32)),
                mi.TensorXf(np.zeros((0, 3), np.float32)), mi.TensorXf(np.zeros((0, 2), np.float32)))
    if color is not None:
        m.add_attribute("vertex_t", mi.TensorXf(color.astype(np.float32).reshape(-1, 1)))
    path = str(out / f".{name}.ply")
    m.write_ply(path)
    return {"type": "ply", "filename": path, "face_normals": False, "bsdf": bsdf}


def scene(mode, origin, target, fov, size, parts):
    v, f, t = parts
    lit = mode.startswith("lit")
    rgb = lambda *c: {"type": "rgb", "value": list(c)}  # noqa: E731
    d = {
        "type": "scene",
        "integrator": {"type": "path", "max_depth": 24 if lit else 8},
        "sensor": {"type": "perspective", "fov": fov, "fov_axis": "x",
                   "to_world": T().look_at(origin=origin, target=target, up=[0, 0, 1]),
                   "film": {"type": "hdrfilm", "width": size[0], "height": size[1], "rfilter": {"type": "gaussian"}},
                   "sampler": {"type": "independent", "sample_count": spp}},
        "floor": {"type": "rectangle", "to_world": T().scale([2000, 2000, 1]),
                  "bsdf": {"type": "diffuse", "reflectance": rgb(0.16, 0.10, 0.06) if lit else rgb(0.45, 0.42, 0.38)}},
        "base": {"type": "cylinder", "p0": [0, 0, 0], "p1": [0, 0, BASE], "radius": 52,
                 "bsdf": {"type": "twosided", "b": {"type": "diffuse", "reflectance": rgb(0.12, 0.06, 0.03)}}},
        "plate": {"type": "disk", "to_world": T().translate([0, 0, BASE - 0.05]).scale(58),
                  "bsdf": {"type": "twosided", "b": {"type": "diffuse", "reflectance": rgb(0.6, 0.6, 0.6)}}},
    }
    if lit:
        d["bulb"] = {"type": "sphere", "center": [0, 0, BASE + 25], "radius": 14,
                     "emitter": {"type": "area", "radiance": rgb(15, 8.8, 4.0)}}
        d["env"] = {"type": "constant", "radiance": rgb(0.022, 0.024, 0.03)}
        d["shade"] = shell(v, f, {
            "type": "principledthin", "roughness": 0.6, "diff_trans": {"type": "mesh_attribute", "name": "vertex_t"},
            "base_color": rgb(0.93, 0.92, 0.89), "spec_trans": 0.0, "eta": 1.01}, mode, 1.6 * np.exp(-t / 1.17))
    else:
        d["key"] = {"type": "rectangle", "to_world": T().look_at(origin=[-420, -260, 420], target=[0, 0, 40], up=[0, 0, 1]).scale(110),
                    "emitter": {"type": "area", "radiance": rgb(11, 10.6, 10)}}
        d["env"] = {"type": "constant", "radiance": rgb(0.28, 0.29, 0.31)}
        d["shade"] = shell(v, f, {"type": "twosided", "b": {"type": "diffuse", "reflectance": rgb(0.8, 0.79, 0.77)}}, mode)
    return mi.load_dict(d)


views = {"front": ([0, -620, 105], [0, 0, 56], 19.5, (1100, 800)), "top": ([-300, -330, 420], [0, 0, 50], 20, (900, 800))}
parts = skin()
for mode in [f"{a}-{b}" for a in ("lit", "day") for b in views]:
    if which in ("all", mode):
        mi.util.write_bitmap(str(out / f"{mode}.png"), mi.render(scene(mode, *views[mode[4:]], parts)))
        print(mode, flush=True)
