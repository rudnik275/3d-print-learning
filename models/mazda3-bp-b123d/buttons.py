# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["build123d", "trimesh", "numpy", "networkx", "scipy", "lxml"]
# ///
"""Mazda 3 BP (2020) steering-wheel button caps, build123d. mm.

Driver's view of the LEFT spoke: X right, Y into the wheel (front face Y=0), Z up.
Right spoke = mirror image with its own legends.
    uv run buttons.py [outdir]

Where the numbers come from (no factory drawing exists):
  [S] August STL set steering-buttons-petg (hand-measured outline and catch depth)
  [P] ratios on the photos of the open sockets (reddit r/mazda3 1xgafj8, 1m1rykw)
  [M] v2: several photos of the open sockets with an ISO ID-1 card (85.60 mm) for scale, solved together, about
      +-0.3 mm along X; the length of the printed v1 cap in place agrees with the card within 2 %
  [D] design choice
"""
import math, pathlib, sys
from dataclasses import dataclass, replace
from build123d import *

OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()


@dataclass
class Clip:
    x: float              # window centre [S], checked by [P]
    width: float          # window is ~2.2 wide [P]
    t_root: float
    t_tip: float
    barb: float           # lower hook: overhang past the neck
    barb_up: float        # upper hook; smaller at the sloping tip, where the prong is short
    skin: float           # front wall the prongs grow from


@dataclass
class Hook:
    """Strong variant: one thick hook per window instead of two prongs. Wide root inside the cap, narrow in the window."""
    x: float
    width: float          # in the window
    root: tuple           # x0, x1 at the front wall; limited by the rocker's pegs
    side: int             # +1 catches the upper ledge, -1 the lower one; the two ends oppose each other
    t_root: float
    t_tip: float
    barb: float
    skin: float


@dataclass
class Cap:
    height: float         # channel minus clearance
    depth: float          # front face to back plane [S]
    catch: float          # front face to the hook's holding face [S]
    clips: tuple
    pegs: tuple           # (x0, x1) relief for the rocker's locating pegs [P]
    frame: tuple          # x0, x1, height, depth: relief for the light window rim [P]
    well: tuple           # x0, x1, height: light well up to SKIN behind the legend
    pads: tuple           # x of the anti-rattle pads
    legend_x: float


NECK = 2.60               # both prongs together; narrow part of the window ~2.85 [P], [S] RES
HOOK = 1.00               # hook length past the holding face [S]
PLAY = 0.10               # added to catch so the hook can click past the ledge [D]
SKIN = 1.25               # plastic left in front of every pocket; 0.85 = two lines under the legend [D]
RELIEF = 0.30             # side gap prong - body [D]
PAD = 0.25                # [S] the measured part stood on 0.25-0.3 ribs
LEFT = 0.55               # SOURCE/CANCEL end at mid height; at 0 it hung over the slit [M]
PEG_H = 2.80              # peg is ~1.6 with a ~2.2 collar [P]
PEG_DEPTH = 3.00          # [S]
ENGRAVE = 0.50
LID_GAP = 0.40            # air between the upper prong and the lid that hides its relief [D]
EDGE_R = 0.45

OUTER = Cap(              # MUTE / RES
    height=4.20, depth=4.10, catch=6.10,
    clips=(Clip(3.50, 1.6, 0.80, 0.65, 0.50, 0.40, 1.30),
           Clip(25.55, 1.6, 0.85, 0.70, 0.55, 0.55, 1.35)),
    pegs=((4.60, 9.30), (20.40, 25.00)),       # [M] pegs at 7.65 and 23.6; v1 ended at 8.25 and the peg pushed the cap right
    frame=(11.9, 20.5, 3.20, 1.20), well=(12.9, 19.0, 2.60),
    pads=(10.6,), legend_x=15.3)
INNER = Cap(              # SOURCE / CANCEL
    height=4.85, depth=4.40, catch=7.20,
    clips=(Clip(2.55, 1.6, 0.95, 0.75, 0.55, 0.55, 1.60),
           Clip(20.60, 1.5, 0.95, 0.75, 0.55, 0.55, 1.90)),   # narrow: window spacing is known to +-0.5 only [M]
    pegs=((3.60, 7.10), (21.60, 24.70)),       # [M] left peg at 5.75
    frame=(5.80, 19.80, 3.75, 1.50), well=(7.0, 18.0, 2.80),
    pads=(), legend_x=12.0)

STRONG = {
    "OUTER": (Hook(3.50, 1.8, (2.30, 5.30), -1, 1.35, 1.15, 0.50, 1.05), Hook(25.55, 1.6, (24.75, 27.15), 1, 1.35, 1.15, 0.55, 1.05)),
    "INNER": (Hook(2.55, 1.8, (1.70, 4.40), 1, 1.70, 1.45, 0.55, 1.20), Hook(20.60, 1.6, (19.30, 21.80), -1, 1.70, 1.45, 0.55, 1.20))}
FLARE = 0.40              # root fillet on the inner side of a hook

NAMES = {"L-MUTE": OUTER, "L-SOURCE": INNER, "R-CANCEL": INNER, "R-RES": OUTER}
NAMES |= {n + "-strong": replace(c, clips=STRONG["OUTER" if c is OUTER else "INNER"]) for n, c in NAMES.items()}
FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"   # stems ~0.5 mm; regular Arial closes up in the slicer


def box(x0, x1, y0, y1, h, z=0.0):
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, z) * Box(x1 - x0, y1 - y0, h)


def levels(h):
    """Z stations and how far the front edge is rolled in there (radius EDGE_R)."""
    r, n = EDGE_R, 6
    roll = [(h - r + r * math.sin(i * math.pi / 2 / n), r - r * math.cos(i * math.pi / 2 / n)) for i in range(n + 1)]
    return [(-z, d) for z, d in reversed(roll)] + roll


def body_outer(c):
    """Tip on the left rolls back into the bezel; right end leans like '/'."""
    h = c.height / 2

    def prof(z, d):
        k = (z + h) / c.height
        tip, end = -0.70 + 2.2 * k + 0.8 * k ** 8 + 0.35 * (1 - k) ** 10, 28.05 + 0.6 * k  # both corners of the tip rounded
        q = d * 0.75
        a, m, f = (tip + 2.75 + q, 0.85 + q), (tip + 3.48 + q * .6, 0.25 + d * .9), (tip + 4.35, d)
        e = Polyline(f, (end - .25 , d), (end, d + .25), (end, c.depth), (tip, c.depth), a)
        e += ThreePointArc(a, m, f)
        return Pos(0, 0, z) * make_face(e)

    return loft([prof(z, d) for z, d in levels(h)], ruled=True)


def body_inner(c):
    """Flat front, then the return around the spoke's shoulder."""
    h = c.height / 2

    def prof(z, d):
        s = 0.18 * z       # both ends lean the same way
        p = lambda x, y: (x + s, y)
        outer = Spline(p(22.3, d), p(24.8 - .35 * d, 0.90 + .94 * d), p(27.8 - .86 * d, 5.10 + .5 * d), p(29.15 - d, 10.9),
                       tangents=((1, 0), (0.12, 1)))
        inner = Spline(p(27.65, 11.0), p(26.35, 6.6), p(24.5, c.depth),
                       tangents=((-0.12, -1), (-1, -0.35)))
        e = Polyline(p(24.5, c.depth), p(LEFT, c.depth), p(LEFT, d + .25), p(LEFT + .25, d), p(22.3, d))
        e += outer
        e += Line(p(29.15 - d, 10.9), p(27.65, 11.0))
        e += inner
        return Pos(0, 0, z) * make_face(e)

    return loft([prof(z, d) for z, d in levels(h)], ruled=True)


def prong(c, k, barb):
    """Upper prong, YZ profile extruded across the window. Root sits in the relief's front wall."""
    n, b = NECK / 2, NECK / 2 + barb
    y0 = k.skin - 0.40
    a = c.catch + PLAY
    t = a + HOOK
    pts = [(y0, n - k.t_root), (a, n - k.t_tip), (t - 0.15, n - k.t_tip), (t, n - k.t_tip + 0.15),
           (t, n - 0.20), (a + 0.40, b), (a + 0.05, b), (a, b - 0.05), (a, n), (y0, n)]
    f = make_face(Plane.YZ * Polyline(*pts, close=True))
    return Pos(k.x - k.width / 2, 0, 0) * extrude(f, amount=k.width, dir=(1, 0, 0))


def plan(c, k, grow=0.0):
    """Hook seen from above: root width at the front wall, window width from just before the back plane."""
    a, b, y = k.x - k.width / 2 - grow, k.x + k.width / 2 + grow, c.depth - 0.25
    p = Polyline((k.root[0] - grow, -1), (k.root[1] + grow, -1), (k.root[1] + grow, k.skin + 0.6), (b, y), (b, 20), (a, 20),
                 (a, y), (k.root[0] - grow, k.skin + 0.6), close=True)
    return Pos(0, 0, -5) * extrude(make_face(p), amount=10, dir=(0, 0, 1))


def hook(c, k):
    n, b = NECK / 2, NECK / 2 + k.barb
    y0, a = k.skin - 0.40, c.catch + PLAY
    t, i = a + HOOK, n - k.t_tip
    pts = [(y0, n - k.t_root - FLARE), (k.skin, n - k.t_root - FLARE), (k.skin + 0.9, n - k.t_root), (a, i), (t - 0.2, i),
           (t, i + 0.2), (t, n - 0.25), (a + 0.40, b), (a + 0.05, b), (a, b - 0.05), (a, n), (y0, n)]
    f = make_face(Plane.YZ * Polyline(*pts, close=True))
    h = (Pos(-5, 0, 0) * extrude(f, amount=45, dir=(1, 0, 0))) & plan(c, k)
    return h if k.side > 0 else mirror(h, about=Plane.XY)


def cap(c, wrap):
    m = body_inner(c) if wrap else body_outer(c)
    whole = m
    back = c.depth + 0.5
    x0, x1, fh, fd = c.frame
    m -= box(x0, x1, c.depth - fd, back, fh)
    x0, x1, wh = c.well
    m -= box(x0, x1, SKIN, back, wh)
    for a, b in c.pegs:
        m -= box(a, b, c.depth - PEG_DEPTH, back, PEG_H) - (whole - Pos(0, 0.90, 0) * whole)   # 0.90: the bend of SOURCE starts over its peg
    for k in c.clips:
        strong = isinstance(k, Hook)
        w = k.width / 2 + RELIEF
        # everything deeper than `skin` behind the real front surface, open above and below
        rel = plan(c, k, RELIEF) & box(-5, 40, -1, back, 10) if strong else box(k.x - w, k.x + w, -1, back, 10)
        # lid: without it the relief shows as a notch in the top edge
        rel -= box(k.x - w - 4, k.x + w + 4, -1, c.depth - 0.6, 4, NECK / 2 + LID_GAP + 2)
        m -= rel - (whole - Pos(0, k.skin, 0) * whole)
    for k in c.clips:
        for q in (hook(c, k),) if isinstance(k, Hook) else (prong(c, k, k.barb_up), mirror(prong(c, k, k.barb), about=Plane.XY)):
            # the root overlap must never poke through the front
            m += (q & whole) + (q & box(-5, 40, c.depth - 0.2, 20, 10))
    for x in c.pads:
        for s in (1, -1):
            m += box(x - 1, x + 1, c.depth - 0.2, c.depth + PAD, 0.9, s * (c.height / 2 - 0.65))
    return m


def legend(name, c):
    x = c.legend_x
    pl = Plane(origin=(x, ENGRAVE, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))
    if name.startswith("L-MUTE"):
        # solid speaker and a cross: the original's outline with a slash does not survive a 0.4 nozzle (v1 read as "<")
        spk = make_face(Polyline((-2.35, -.70), (-1.35, -.70), (.05, -1.50), (.05, 1.50), (-1.35, .70), (-2.35, .70), close=True))
        x_ = sum((Pos(1.65, 0) * Rot(0, 0, a) * Rectangle(2.5, 0.55) for a in (45, -45)), Sketch())
        return extrude(pl * (Sketch() + spk + x_), amount=2)
    word = name[2:].split("-")[0]
    size, gap = 3.40, 0.50
    if word == "RES": size = 3.2
    glyphs = [Text(ch, font_size=size, font_path=FONT, align=None) for ch in word]
    total = sum(g.bounding_box().size.X for g in glyphs) + gap * (len(word) - 1)
    pos, out = -total / 2, None
    hh = glyphs[0].bounding_box()
    for g in glyphs:
        bb = g.bounding_box()
        s = extrude(pl * (Pos(pos - bb.min.X, -(bb.min.Y + bb.max.Y) / 2) * g), amount=2)
        pos += bb.size.X + gap
        out = s if out is None else out + s
    return out


def support_boxes(name):
    """Where the slicer may put support: under the prongs, and under the long shelf of SOURCE/CANCEL."""
    c = NAMES[name]
    ext = lambda k: k.root if isinstance(k, Hook) else (k.x - k.width / 2, k.x + k.width / 2)
    b = [(ext(k)[0] - .2, ext(k)[1] + .2, k.skin + .2, c.catch + PLAY + HOOK + .3) for k in c.clips]
    if c.height == INNER.height:
        b.append((c.frame[0], c.frame[1] - .4, c.depth - c.frame[3] + .15, c.depth + .4))
    if name.startswith("R"):
        b = [(-x1, -x0, y0, y1) for x0, x1, y0, y1 in b]
    h = c.height / 2
    top = [-1.2 if getattr(k, "side", 1) < 0 else 0.9 for k in c.clips] + [h]           # stop below the lid: its short bridge must not get support on the prong
    return [((x0, y0, -h), (x1, y1, t)) for (x0, x1, y0, y1), t in zip(b, top)]


def build(name):
    c = NAMES[name]
    m = cap(c, c.height == INNER.height)
    if name.startswith("R"):
        m = mirror(m, about=Plane.YZ)
        c = Cap(**{**c.__dict__, "legend_x": -c.legend_x})
    m = m - legend(name, c)
    s = m.solids()
    assert len(s) == 1, (name, [round(q.volume, 3) for q in s])
    s = s[0]
    assert s.is_valid, name
    s.label = name
    return s


def front_y(c, x, z):
    """Front surface of the MUTE/RES tip (same construction as body_outer)."""
    if c.height == INNER.height:
        return 0.0
    u = x - (-0.70 + 2.2 * (z + c.height / 2) / c.height)
    if u >= 4.35: return 0.0
    if u >= 2.75: return 0.85 * ((4.35 - u) / 1.6) ** 2
    return 0.85 + (2.75 - u) / 2.75 * (c.depth - 0.85)


def report():
    print("prong bending past a 2.85 mm ledge, straight-beam estimate 1.5*t*d/L^2 (mean L | shortest side):")
    print(f"  August STL t 0.60 L 2.25: {1.5 * 0.6 * 0.475 / 2.25 ** 2:.1%}")
    for n, c in (("MUTE/RES", OUTER), ("SOURCE/CANCEL", INNER)):
        for k in c.clips:
            tot = 0
            for side, barb, z in (("up", k.barb_up, 0.9), ("low", k.barb, -0.9)):
                ls = [c.catch + PLAY + .2 - k.skin - front_y(c, k.x + e * k.width / 2, z) for e in (-1, 1)]
                t, d = (k.t_root * 2 + k.t_tip) / 3, NECK / 2 + barb - 2.85 / 2
                tot += d
                f = lambda L: 1.5 * t * d / L ** 2
                print(f"  {n:13s} x={k.x:5.2f} {side:3s} t {k.t_root}->{k.t_tip} L {sum(ls)/2:.2f} d {d:.2f}: {f(sum(ls)/2):.1%} | {f(min(ls)):.1%}")
            assert NECK - 2 * k.t_tip > tot, "prongs would touch before clearing the ledge"


def report_strong():
    """Tapered-beam integral: root strain that gives the needed deflection at the hook, and pull-out bending strength."""
    for n, c, ks in (("MUTE/RES", OUTER, STRONG["OUTER"]), ("SOURCE/CANCEL", INNER, STRONG["INNER"])):
        for k in ks:
            z = 0.9 * k.side
            y0 = k.skin + front_y(c, k.x, z)
            y1, e, L = c.catch + PLAY + .2, c.depth - .25, 0
            L = y1 - y0
            N, worst, comp = 400, 0, 0
            for i in range(N):
                u = L * (i + .5) / N; y = y0 + u
                t = k.t_root + (k.t_tip - k.t_root) * u / L + max(0, FLARE * (1 - u / .9))
                q = min(1, max(0, (y - k.skin - .6) / (e - k.skin - .6)))
                w = (k.root[1] - k.root[0]) * (1 - q) + k.width * q
                m = L - u
                comp += m * m / (w * t ** 3 / 12) * L / N
                worst = max(worst, m * t / 2 / (w * t ** 3 / 12))
            d = NECK / 2 + k.barb - 2.85 / 2
            print(f"  strong {n:13s} x={k.x:5.2f} side {k.side:+d} L {L:.2f} d {d:.2f}: strain {d * worst / comp:.1%}, force at the ledge {1800 * d / comp:.0f} N (E 1.8 GPa)")
            assert NECK / 2 - k.t_tip - d > -2.85 / 2 + .1, "no room to bend"


def write_plate(path):
    """One Orca/Bambu project: v2 prongs in the back half of the plate, strong hooks in the front half; eight objects, each with its support enforcers."""
    import trimesh, zipfile
    pos = {"L-MUTE": (62, 104), "R-RES": (118, 104), "L-SOURCE": (62, 84), "R-CANCEL": (118, 84)}
    pos = {n: (x, y + 18) for n, (x, y) in pos.items()} | {n + "-strong": (x, y - 32) for n, (x, y) in pos.items()}
    res, items, conf, i = "", "", "", 1
    for n, (px, py) in pos.items():
        m = trimesh.load(OUT / f"{n}.stl")
        cx, cy = m.bounds.mean(axis=0)[:2]
        parts = [("normal_part", n, m)] + [("support_enforcer", f"support {j+1}", trimesh.creation.box(bounds=b))
                                           for j, b in enumerate(support_boxes(n))]
        comp, pc = "", ""
        for kind, label, q in parts:
            v = q.vertices - [cx, cy, 0]
            res += (f'<object id="{i}" type="model"><mesh><vertices>'
                    + "".join('<vertex x="%.5f" y="%.5f" z="%.5f"/>' % tuple(p) for p in v) + "</vertices><triangles>"
                    + "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(f) for f in q.faces)
                    + "</triangles></mesh></object>")
            comp += f'<component objectid="{i}"/>'
            pc += (f'<part id="{i}" subtype="{kind}"><metadata key="name" value="{label}"/>'
                   '<metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/></part>')
            i += 1
        res += f'<object id="{i}" type="model"><components>{comp}</components></object>'
        items += f'<item objectid="{i}" transform="1 0 0 0 1 0 0 0 1 {px} {py} {NAMES[n].height / 2}"/>'
        conf += f'<object id="{i}"><metadata key="name" value="{n}"/><metadata key="extruder" value="1"/>{pc}</object>'
        i += 1
    head = '<?xml version="1.0" encoding="UTF-8"?>\n'
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", head + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", head + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", head + '<model unit="millimeter" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:BambuStudio="http://schemas.bambulab.com/package/2021"><metadata name="Application">BambuStudio-02.05.00.00</metadata><metadata name="BambuStudio:3mfVersion">1</metadata><resources>'
                   + res + f"</resources><build>{items}</build></model>")
        z.writestr("Metadata/model_settings.config", head + f"<config>{conf}</config>")


if __name__ == "__main__":
    import trimesh
    OUT.mkdir(parents=True, exist_ok=True)
    report()
    report_strong()
    for n in sys.argv[2:] or NAMES:
        s = build(n)
        export_step(s, str(OUT / f"{n}.step"))
        export_stl(s, str(OUT / f"{n}.stl"), tolerance=0.01, angular_tolerance=0.1)
        t = trimesh.load(OUT / f"{n}.stl")
        assert t.is_volume and t.body_count == 1, n
        print(n, t.extents.round(2), f"{t.volume:.0f} mm3 watertight")
    if all((OUT / f"{n}.stl").exists() for n in NAMES):
        write_plate(OUT / "plate.3mf")
