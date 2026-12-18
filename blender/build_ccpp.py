"""
Combined Cycle Power Plant (2-on-1, sea-water cooled) - procedural Blender model.

Run inside Blender (Text Editor > Run, or via MCP):
    exec(compile(open(PATH).read(), PATH, 'exec'), {'__name__': '__main__'})

Creates/rebuilds the scene "CCPP" (other scenes are untouched), then exports
  web/assets/ccpp.glb        - meshes (Y-up glTF)
  web/assets/ccpp_data.json  - flow paths, label anchors (three.js coords)
  blender/ccpp.blend         - only the CCPP scene

Blender axes:  +X east, +Y north (inland), +Z up.  Coast line at y = -60, sea to the south.
"""
import bpy, bmesh, json, os
from math import pi, sin, cos, radians, asin
from mathutils import Vector, Matrix

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) if "__file__" in globals() else \
    r"d:/wemb/workspace/claude sample/Combined Cycle Power Plant"
ASSETS = os.path.join(PROJECT, "web", "assets")
os.makedirs(ASSETS, exist_ok=True)

# ------------------------------------------------------------------ scene ---
SC = "CCPP"
sc = bpy.data.scenes.get(SC)
if sc:
    for ob in list(sc.collection.all_objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for c in list(sc.collection.children_recursive):
        bpy.data.collections.remove(c)
else:
    sc = bpy.data.scenes.new(SC)
bpy.context.window.scene = sc
for me in list(bpy.data.meshes):
    if me.users == 0 and me.get("ccpp"):
        bpy.data.meshes.remove(me)
sc.unit_settings.system = 'METRIC'


def mkcol(name, parent=None):
    c = bpy.data.collections.new(name)
    (parent or sc.collection).children.link(c)
    return c


C_SITE = mkcol("CCPP_Site")
C_A = mkcol("CCPP_A_GasTurbine_HRSG")
C_B = mkcol("CCPP_B_SteamTurbine")
C_C = mkcol("CCPP_C_CoolingWater")
C_P = mkcol("CCPP_Piping")
C_E = mkcol("CCPP_Electrical")

# -------------------------------------------------------------- materials ---


def srgb(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def mat(key, hexcol, metal=0.0, rough=0.55, emit=None, estr=0.0, alpha=1.0):
    name = "CC_" + key
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    col = srgb(hexcol)
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    b.inputs['Alpha'].default_value = alpha
    if emit:
        b.inputs['Emission Color'].default_value = (*srgb(emit), 1)
        b.inputs['Emission Strength'].default_value = estr
    m.diffuse_color = (*col, alpha)
    m.use_backface_culling = False
    if alpha < 1:
        for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
            try:
                setattr(m, attr, val)
            except Exception:
                pass
    return m


M = dict(
    concrete=mat("Concrete", "#b9b6ae", rough=0.9),
    concrete_d=mat("ConcreteDark", "#8d8a84", rough=0.9),
    land=mat("Land", "#d6ccb0", rough=0.95),
    pad=mat("ConcretePad", "#c9c5bc", rough=0.9),
    curb=mat("Curb", "#b8b3a8", rough=0.9),
    marking=mat("Marking", "#f3f1ea", rough=0.7),
    steel_k=mat("SteelBlack", "#2b2f35", metal=0.5, rough=0.55),
    rail=mat("Handrail", "#e8b417", metal=0.3, rough=0.5),
    encl=mat("Enclosure", "#eceff2", metal=0.1, rough=0.6),
    encl_rib=mat("EnclosureRib", "#cfd5db", metal=0.2, rough=0.55),
    hood=mat("WeatherHood", "#dfe3e6", metal=0.3, rough=0.5),
    casing_rib=mat("CasingRib", "#9aa2ab", metal=0.4, rough=0.5),
    crane=mat("Crane", "#f2b705", metal=0.3, rough=0.5),
    window=mat("Window", "#3a5068", metal=0.6, rough=0.15),
    insulation=mat("Insulation", "#d5d9de", metal=0.6, rough=0.35),
    p_green=mat("PipeFireWater", "#c0392b", metal=0.3, rough=0.5),
    p_service=mat("PipeService", "#3f8f4f", metal=0.3, rough=0.5),
    lamp=mat("Lamp", "#fff6d8", emit="#fff2c0", estr=2.0),
    fence=mat("Fence", "#8d949b", metal=0.6, rough=0.5),
    road=mat("Road", "#4a4d52", rough=0.9),
    rock=mat("Rock", "#7a756b", rough=1.0),
    sea=mat("Sea", "#1d4f7a", rough=0.15, alpha=0.92),
    basin_water=mat("BasinWater", "#2a6fa3", rough=0.1, alpha=0.85),
    warm_water=mat("WarmWater", "#2a6fa3", rough=0.1, alpha=0.85),
    plume=mat("Plume", "#d77a4a", rough=0.2, alpha=0.0),
    steel=mat("Steel", "#a9b1ba", metal=0.6, rough=0.45),
    steel_d=mat("SteelDark", "#5c636b", metal=0.6, rough=0.5),
    casing=mat("Casing", "#c9ced6", metal=0.3, rough=0.5),
    gt_casing=mat("GTCasing", "#3f7fc8", metal=0.5, rough=0.35),
    st_casing=mat("STCasing", "#b8c0c8", metal=0.6, rough=0.32),
    rotor=mat("Rotor", "#d9dde2", metal=0.9, rough=0.25),
    blade_hot=mat("BladeHot", "#c49a5a", metal=0.9, rough=0.3),
    cut=mat("CutRim", "#ffc21a", rough=0.4, emit="#ffb000", estr=0.6),
    gen=mat("Generator", "#7ccf3a", metal=0.3, rough=0.4),
    flame=mat("Flame", "#ff6a1a", emit="#ff5a00", estr=0.0),
    filter=mat("FilterHouse", "#e8dcc2", rough=0.7),
    glass=mat("Glass", "#9cc3e6", rough=0.05, alpha=0.18),
    frame=mat("Frame", "#6b7480", metal=0.5, rough=0.5),
    grating=mat("Grating", "#8e979f", metal=0.5, rough=0.5),
    drum=mat("Drum", "#c8352c", metal=0.4, rough=0.4),
    drum_lp=mat("DrumLP", "#e88a2a", metal=0.4, rough=0.4),
    drum_lp2=mat("DrumLP2", "#e8c93a", metal=0.4, rough=0.4),
    sh=mat("TubeSH", "#d9483b", metal=0.5, rough=0.4, emit="#ff3a1a", estr=0.0),
    ev=mat("TubeEV", "#f08a24", metal=0.5, rough=0.4, emit="#ff8a1a", estr=0.0),
    ec=mat("TubeEC", "#e8c93a", metal=0.5, rough=0.4, emit="#ffd21a", estr=0.0),
    lp=mat("TubeLP", "#6cc070", metal=0.5, rough=0.4, emit="#6cff70", estr=0.0),
    stack=mat("Stack", "#d6d3cc", metal=0.2, rough=0.6),
    stack_band=mat("StackBand", "#c43c32", rough=0.6),
    p_steam=mat("PipeSteam", "#d23a3a", metal=0.4, rough=0.4),
    p_fw=mat("PipeFeedwater", "#2f6fd6", metal=0.4, rough=0.4),
    p_cond=mat("PipeCondensate", "#3bb3d6", metal=0.4, rough=0.4),
    p_cw=mat("PipeCW", "#2a5a8a", metal=0.3, rough=0.5),
    p_cw_out=mat("PipeCWOut", "#7a4c9a", metal=0.3, rough=0.5),
    p_fuel=mat("PipeFuel", "#f2d024", metal=0.3, rough=0.5),
    p_bus=mat("BusDuct", "#8a929c", metal=0.5, rough=0.5),
    cnd_shell=mat("CondenserShell", "#7f97a8", metal=0.5, rough=0.45),
    cnd_tubes=mat("CondenserTubes", "#b8c4cc", metal=0.8, rough=0.3),
    wb_in=mat("WaterboxIn", "#2d6fc0", metal=0.4, rough=0.4),
    wb_out=mat("WaterboxOut", "#8a4fb5", metal=0.4, rough=0.4),
    hotwell=mat("Hotwell", "#7fd3ff", rough=0.1, alpha=0.8),
    pump=mat("Pump", "#b0379a", metal=0.4, rough=0.4),
    motor=mat("Motor", "#3a4a8a", metal=0.4, rough=0.4),
    screen=mat("Screen", "#5a6a3a", metal=0.5, rough=0.5),
    trafo=mat("Transformer", "#7d8a74", metal=0.3, rough=0.6),
    insul=mat("Insulator", "#c9b28a", rough=0.5),
    tank=mat("Tank", "#e9ecef", metal=0.2, rough=0.5),
    roof=mat("Roof", "#7c8794", metal=0.3, rough=0.6),
    line=mat("Line", "#2b2b2b", metal=0.8, rough=0.4),
)

# ------------------------------------------------------- geometry helpers ---


def _faces(verts):
    fs = set()
    for v in verts:
        fs.update(v.link_faces)
    return fs


def _setmi(verts, mi, smooth=None):
    for f in _faces(verts):
        f.material_index = mi
        if smooth is not None:
            f.smooth = smooth and len(f.verts) == 4


def add_box(bm, size, c, mi=0, rot=None):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    R = rot.to_4x4() if rot is not None else Matrix()
    bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(c)) @ R @ Matrix.Diagonal((*size, 1)),
                        verts=ret['verts'])
    _setmi(ret['verts'], mi, False)
    return ret['verts']


def add_bbox(bm, x0, x1, y0, y1, z0, z1, mi=0):
    return add_box(bm, (x1 - x0, y1 - y0, z1 - z0), ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), mi)


def add_tube(bm, p0, p1, r, segs=16, mi=0, caps=True, r2=None):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    ret = bmesh.ops.create_cone(bm, cap_ends=caps, cap_tris=False, segments=segs,
                                radius1=r, radius2=r if r2 is None else r2, depth=d.length)
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) / 2) @ q.to_matrix().to_4x4(),
                        verts=ret['verts'])
    _setmi(ret['verts'], mi, True)
    return ret['verts']


def add_ring(bm, c, axis, R, r, segs=24, mi=0):
    """thin torus-like ring made of short tubes"""
    c = Vector(c)
    axis = Vector(axis).normalized()
    u = axis.orthogonal().normalized()
    v = axis.cross(u)
    pts = [c + (u * cos(2 * pi * i / segs) + v * sin(2 * pi * i / segs)) * R for i in range(segs + 1)]
    for i in range(segs):
        add_tube(bm, pts[i], pts[i + 1], r, 6, mi)


def add_shell(bm, x0, x1, r0, r1, cy, cz, segs=32, mi=0, rim_mi=None, cut=True):
    """open cylinder/cone along X. cut=True removes the top-south quadrant (cut-away)."""
    rings = []
    for x, r in ((x0, r0), (x1, r1)):
        rings.append([bm.verts.new((x, cy + r * cos(2 * pi * i / segs), cz + r * sin(2 * pi * i / segs)))
                      for i in range(segs)])
    for i in range(segs):
        a = 2 * pi * (i + 0.5) / segs
        if cut and pi / 2 < a < pi:
            continue
        j = (i + 1) % segs
        f = bm.faces.new((rings[0][i], rings[0][j], rings[1][j], rings[1][i]))
        f.material_index = mi
        f.smooth = True
    if cut and rim_mi is not None:
        for a in (pi / 2, pi):
            add_tube(bm, (x0, cy + r0 * cos(a), cz + r0 * sin(a)), (x1, cy + r1 * cos(a), cz + r1 * sin(a)),
                     0.07, 6, rim_mi)
        for x, r in ((x0, r0), (x1, r1)):
            n = 8
            pts = [(x, cy + r * cos(pi / 2 + pi / 2 * k / n), cz + r * sin(pi / 2 + pi / 2 * k / n)) for k in range(n + 1)]
            for k in range(n):
                add_tube(bm, pts[k], pts[k + 1], 0.07, 6, rim_mi)


def ring_pts_circle(x, cy, cz, r, n):
    return [Vector((x, cy + r * cos(2 * pi * i / n), cz + r * sin(2 * pi * i / n))) for i in range(n)]


def ring_pts_rect(x, cy, cz, hw, hh, n):
    out = []
    for i in range(n):
        a = 2 * pi * i / n
        dy, dz = cos(a), sin(a)
        s = 1.0 / max(abs(dy) / hw, abs(dz) / hh)
        out.append(Vector((x, cy + dy * s, cz + dz * s)))
    return out


def add_loft(bm, A, B, mi=0):
    va = [bm.verts.new(p) for p in A]
    vb = [bm.verts.new(p) for p in B]
    n = len(va)
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((va[i], va[j], vb[j], vb[i]))
        f.material_index = mi


def add_rotor(bm, stages, cy, cz, nbl, mi_hub, mi_blade, chord=0.35, twist=35):
    """stages: list of (x, hub_r, tip_r)"""
    for (x, hr, tip) in stages:
        add_tube(bm, (x - 0.14, cy, cz), (x + 0.14, cy, cz), hr, 24, mi_hub)
        L = tip - hr
        for b in range(nbl):
            a = 2 * pi * b / nbl
            rr = hr + L / 2
            c = Vector((x, cy + rr * cos(a), cz + rr * sin(a)))
            R = Matrix.Rotation(a - pi / 2, 4, 'X') @ Matrix.Rotation(radians(twist), 4, 'Z')
            ret = bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.transform(bm, matrix=Matrix.Translation(c) @ R @ Matrix.Diagonal((chord, 0.05, L, 1)),
                                verts=ret['verts'])
            _setmi(ret['verts'], mi_blade, False)


def add_blade(bm, x, cy, cz, a, r0, r1, c0, c1, st0, st1, cam=0.08, th=0.07, mi=0):
    """twisted, tapered, cambered airfoil blade standing radially at angle a"""
    prof = ((-0.5, 0.0), (-0.28, 1.0), (0.12, 0.8), (0.5, 0.0), (0.12, -0.6), (-0.28, -0.8))
    ca, sa = cos(a), sin(a)
    loops = []
    for r, c, st in ((r0, c0, st0), (r1, c1, st1)):
        s, co = sin(radians(st)), cos(radians(st))
        pts = []
        for u, w in prof:
            v = cam * (1 - 4 * u * u) + w * th
            au, tg = (u * co - v * s) * c, (u * s + v * co) * c
            pts.append(bm.verts.new((x + au, cy + r * ca - tg * sa, cz + r * sa + tg * ca)))
        loops.append(pts)
    n = len(prof)
    fs = [bm.faces.new((loops[0][i], loops[0][(i + 1) % n], loops[1][(i + 1) % n], loops[1][i])) for i in range(n)]
    fs.append(bm.faces.new(loops[0][::-1]))
    fs.append(bm.faces.new(loops[1]))
    for f in fs:
        f.material_index = mi
        f.smooth = False


def in_cut(a):
    a = a % (2 * pi)
    return pi / 2 < a < pi


def add_shell2(bm, x0, x1, r0, r1, t, cy, cz, segs=48, mi=0, cap_mi=None, cut=True):
    """thick-walled cylinder/cone along X with a cut-away quadrant and coloured cut faces"""
    R = {}
    for key, x, r in (("o0", x0, r0), ("o1", x1, r1), ("i0", x0, r0 - t), ("i1", x1, r1 - t)):
        R[key] = [bm.verts.new((x, cy + r * cos(2 * pi * i / segs), cz + r * sin(2 * pi * i / segs)))
                  for i in range(segs)]
    out = []
    for i in range(segs):
        if cut and in_cut(2 * pi * (i + 0.5) / segs):
            continue
        j = (i + 1) % segs
        f1 = bm.faces.new((R["o0"][i], R["o0"][j], R["o1"][j], R["o1"][i]))
        f2 = bm.faces.new((R["i1"][i], R["i1"][j], R["i0"][j], R["i0"][i]))
        f3 = bm.faces.new((R["i0"][i], R["i0"][j], R["o0"][j], R["o0"][i]))
        f4 = bm.faces.new((R["o1"][i], R["o1"][j], R["i1"][j], R["i1"][i]))
        for f in (f1, f2):
            f.material_index, f.smooth = mi, True
        for f in (f3, f4):
            f.material_index = mi
            out.append(f)
    if cut:
        for i in (segs // 4, segs // 2):
            f = bm.faces.new((R["o0"][i], R["o1"][i], R["i1"][i], R["i0"][i]))
            f.material_index = cap_mi if cap_mi is not None else mi
    return out


def add_bolts(bm, x, cy, cz, r, n, mi=0, cut=True, size=0.11, ln=0.42):
    for i in range(n):
        a = 2 * pi * (i + 0.5) / n
        if cut and in_cut(a):
            continue
        add_box(bm, (ln, size, size), (x, cy + r * cos(a), cz + r * sin(a)), mi, Matrix.Rotation(a, 3, 'X'))


def add_bolts_z(bm, x, y, z, r, n, mi=0, size=0.1, ln=0.4):
    for i in range(n):
        a = 2 * pi * (i + 0.5) / n
        add_box(bm, (size, size, ln), (x + r * cos(a), y + r * sin(a), z), mi)


def fillet(points, rad):
    pts = []
    for p in points:
        p = Vector(p)
        if not pts or (p - pts[-1]).length > 1e-4:
            pts.append(p)
    if len(pts) < 3 or rad <= 0:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        d1, d2 = a - b, c - b
        l1, l2 = d1.length, d2.length
        d1n, d2n = d1 / l1, d2 / l2
        if d1n.dot(d2n) < -0.999:
            out.append(b)
            continue
        r = min(rad, l1 * 0.45, l2 * 0.45)
        p0, p1 = b + d1n * r, b + d2n * r
        for k in range(7):
            t = k / 6
            q = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * b + t * t * p1
            if (q - out[-1]).length > 1e-4:
                out.append(q)
    if (pts[-1] - out[-1]).length > 1e-4:
        out.append(pts[-1])
    return out


def add_sweep(bm, pts, r, segs=12, mi=0, caps=True):
    n = len(pts)
    T = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = (pts[i + 1] - pts[i]).normalized() + (pts[i] - pts[i - 1]).normalized()
        T.append(t.normalized())
    up = Vector((0, 0, 1)) if abs(T[0].z) < 0.9 else Vector((1, 0, 0))
    N = T[0].cross(up).normalized()
    rings = []
    for i in range(n):
        if i > 0:
            N = T[i - 1].rotation_difference(T[i]) @ N
            N = (N - T[i] * N.dot(T[i])).normalized()
        B = T[i].cross(N)
        rings.append([bm.verts.new(pts[i] + (N * cos(2 * pi * k / segs) + B * sin(2 * pi * k / segs)) * r)
                      for k in range(segs)])
    for i in range(n - 1):
        for k in range(segs):
            k2 = (k + 1) % segs
            f = bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
            f.smooth = True
            f.material_index = mi
    if caps:
        for ring in (rings[0], rings[-1]):
            f = bm.faces.new(ring)
            f.material_index = mi


def finish(name, bm, mats, col, origin=None, eq=None, role=None):
    if origin is not None:
        bmesh.ops.translate(bm, vec=-Vector(origin), verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me["ccpp"] = 1
    for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if origin is not None:
        ob.location = origin
    if eq:
        ob["eq"] = eq
    if role:
        ob["role"] = role
    return ob


def simple(name, mats, col, fn, origin=None, eq=None, role=None):
    bm = bmesh.new()
    fn(bm)
    return finish(name, bm, mats, col, origin, eq, role)


# --------------------------------------------------- flow path registry -----
FLOWS = {}
LABELS = []


def flow(name, ftype, pts, rad=1.5, event=None, lane=None):
    FLOWS[name] = dict(type=ftype, event=event or ftype, points=[tuple(p) for p in fillet(pts, rad)])


def pipe(name, pts, r, m, col, eq=None, rad=None, segs=12, role="pipe"):
    """role 'pipe' -> the web viewer makes it see-through in cut-away mode so the flow inside shows"""
    bm = bmesh.new()
    add_sweep(bm, fillet(pts, rad if rad is not None else r * 3), r, segs, 0)
    return finish(name, bm, m, col, eq=eq, role=role)


def label(key, text, pos, sub=""):
    LABELS.append(dict(id=key, text=text, sub=sub, pos=tuple(pos)))


# ------------------------------------------------ structural detail kit -----
UP = Vector((0, 0, 1))


def add_bar(bm, p0, p1, s=0.25, mi=0, t=None):
    """square steel member between two points"""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    L = d.length
    if L < 1e-4:
        return
    ret = bmesh.ops.create_cube(bm, size=1.0)
    q = UP.rotation_difference(d.normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) / 2) @ q.to_matrix().to_4x4()
                        @ Matrix.Diagonal((s, t or s, L, 1)), verts=ret['verts'])
    _setmi(ret['verts'], mi, False)


def add_rail(bm, pts, z, mi, closed=False, h=1.1, post=1.8):
    """handrail (posts + top/mid rail) along a 2D polyline at height z"""
    P = [Vector((p[0], p[1], z)) for p in pts]
    if closed:
        P.append(P[0])
    H, Hm = Vector((0, 0, h)), Vector((0, 0, h * 0.5))
    for a, b in zip(P[:-1], P[1:]):
        n = max(1, int((b - a).length / post))
        for i in range(n + 1):
            p = a.lerp(b, i / n)
            add_bar(bm, p, p + H, 0.06, mi)
        add_bar(bm, a + H, b + H, 0.06, mi)
        add_bar(bm, a + Hm, b + Hm, 0.045, mi)


def add_platform(bm, x0, x1, y0, y1, z, mi_g, mi_r, sides="nsew", mi_f=None):
    add_bbox(bm, x0, x1, y0, y1, z - 0.08, z, mi_g)
    if mi_f is not None:
        for y in (y0, y1):
            add_bar(bm, (x0, y, z - 0.25), (x1, y, z - 0.25), 0.2, mi_f)
    edges = dict(s=[(x0, y0), (x1, y0)], n=[(x0, y1), (x1, y1)], w=[(x0, y0), (x0, y1)], e=[(x1, y0), (x1, y1)])
    for s in sides:
        add_rail(bm, edges[s], z, mi_r)


def add_flight(bm, p0, p1, width, mi_s, mi_r):
    """straight stair flight running along X (p0 bottom centre -> p1 top centre)"""
    p0, p1 = Vector(p0), Vector(p1)
    n = max(3, int((p1.z - p0.z) / 0.19))
    run = abs(p1.x - p0.x)
    for i in range(n):
        add_box(bm, (run / n + 0.03, width, 0.05), p0.lerp(p1, (i + 0.5) / n), mi_s)
    H = Vector((0, 0, 1.0))
    for s in (-1, 1):
        o = Vector((0, s * width / 2, 0))
        add_bar(bm, p0 + o, p1 + o, 0.12, mi_s)
        add_bar(bm, p0 + o + H, p1 + o + H, 0.05, mi_r)
        add_bar(bm, p0 + o, p0 + o + H, 0.05, mi_r)
        add_bar(bm, p1 + o, p1 + o + H, 0.05, mi_r)


def add_stair_tower(bm, x0, y0, h, L=5.4, W=2.8, mi_f=0, mi_g=1, mi_r=2, step=3.4):
    """switch-back stair tower, footprint x0..x0+L / y0..y0+W"""
    for x in (x0, x0 + L):
        for y in (y0, y0 + W):
            add_bar(bm, (x, y, 0), (x, y, h + 1.1), 0.2, mi_f)
    land, z, i = 1.2, 0.0, 0
    while z < h - 0.05:
        z2 = min(h, z + step)
        yc = y0 + W * (0.27 if i % 2 == 0 else 0.73)
        if i % 2 == 0:
            add_flight(bm, (x0 + land, yc, z), (x0 + L - land, yc, z2), W * 0.44, mi_g, mi_r)
            xe = x0 + L - land
        else:
            add_flight(bm, (x0 + L - land, yc, z), (x0 + land, yc, z2), W * 0.44, mi_g, mi_r)
            xe = x0
        add_bbox(bm, xe, xe + land, y0, y0 + W, z2 - 0.08, z2, mi_g)
        for y in (y0, y0 + W):
            add_bar(bm, (x0, y, z2 - 0.15), (x0 + L, y, z2 - 0.15), 0.14, mi_f)
        add_bar(bm, (x0, y0, z), (x0 + L, y0, z2), 0.08, mi_f)                  # side bracing
        z, i = z2, i + 1


def add_ladder(bm, x, y, z0, z1, nx, ny, mi, cage=True):
    """vertical ladder with safety cage; (nx, ny) = outward direction"""
    n = Vector((nx, ny, 0)).normalized()
    t = Vector((-n.y, n.x, 0)) * 0.22
    base = Vector((x, y, 0)) + n * 0.2
    Z = lambda z: Vector((0, 0, z))
    for s in (-1, 1):
        add_bar(bm, base + t * s + Z(z0), base + t * s + Z(z1), 0.05, mi)
    z = z0 + 0.3
    while z < z1:
        add_bar(bm, base - t + Z(z), base + t + Z(z), 0.035, mi)
        z += 0.3
    if cage and z1 - z0 > 3:
        c, r, tn = base + n * 0.35, 0.42, t.normalized()
        hp = [c + (tn * cos(a) + n * sin(a)) * r for a in [pi * i / 6 for i in range(7)]]
        z = z0 + 2.4
        while z < z1:
            for a, b in zip(hp[:-1], hp[1:]):
                add_bar(bm, a + Z(z), b + Z(z), 0.04, mi)
            z += 0.9
        for p in hp[1:-1:2]:
            add_bar(bm, p + Z(z0 + 2.4), p + Z(z1), 0.04, mi)


def add_xframe(bm, xs, ys, zs, s, mi, brace_bays=(), brace_mi=None, top_cross=True):
    """columns on a grid + girts at each level along X (both Y lines) + X bracing"""
    bmi = mi if brace_mi is None else brace_mi
    for x in xs:
        for y in ys:
            add_bar(bm, (x, y, 0), (x, y, zs[-1]), s, mi)
            add_bbox(bm, x - s, x + s, y - s, y + s, 0, 0.12, mi)               # base plate
    for z in zs:
        for y in ys:
            add_bar(bm, (xs[0], y, z), (xs[-1], y, z), s * 0.8, mi)
    if top_cross:
        for x in xs:
            add_bar(bm, (x, ys[0], zs[-1]), (x, ys[-1], zs[-1]), s * 0.8, mi)
    for i in brace_bays:
        for y in ys:
            for za, zb in zip([0] + list(zs[:-1]), zs):
                add_bar(bm, (xs[i], y, za), (xs[i + 1], y, zb), s * 0.45, bmi)
                add_bar(bm, (xs[i + 1], y, za), (xs[i], y, zb), s * 0.45, bmi)


def linspace(a, b, n):
    return [a + (b - a) * i / (n - 1) for i in range(n)]


# =================================================================== SITE ===
COAST = -60.0
SEA_Z = -1.5

# land: grid of boxes leaving holes for the ST-building pit and outfall channel
XB = [-210, -110, -90, -70, -10, 21, 29, 130, 260, 390]
YB = [COAST, -48, -38, -4, 150]
HOLES = [(-70, -10, -38, -4), (21, 29, COAST, -48)]


def build_land(bm):
    for i in range(len(XB) - 1):
        for j in range(len(YB) - 1):
            cx, cy = (XB[i] + XB[i + 1]) / 2, (YB[j] + YB[j + 1]) / 2
            if any(h[0] <= cx <= h[1] and h[2] <= cy <= h[3] for h in HOLES):
                continue
            add_bbox(bm, XB[i], XB[i + 1], YB[j], YB[j + 1], -12, 0)


simple("LAND", M['land'], C_SITE, build_land, eq="site", role="land")


def build_seawall(bm):
    for x0, x1 in ((-210, 21), (29, 390)):
        add_box(bm, (x1 - x0, 3.0, 5.0), ((x0 + x1) / 2, COAST - 1.2, -2.2), 0,
                Matrix.Rotation(radians(-25), 3, 'X'))


simple("SEAWALL", M['rock'], C_SITE, build_seawall, eq="site")


def build_sea(bm):
    add_bbox(bm, -600, 500, -500, COAST - 0.5, SEA_Z - 0.05, SEA_Z)


simple("SEA", M['sea'], C_SITE, build_sea, eq="sea", role="sea")


def build_seabed(bm):
    add_bbox(bm, -600, 500, -500, COAST, -14, -12)


simple("SEABED", M['concrete_d'], C_SITE, build_seabed, eq="sea")


def build_roads(bm):
    add_bbox(bm, -210, 390, 2, 8, 0, 0.06)        # E-W road between plant blocks
    add_bbox(bm, 11, 17, -46, 150, 0, 0.06)       # N-S road
    add_bbox(bm, -210, 390, 84, 90, 0, 0.06)      # north road


simple("ROADS", M['road'], C_SITE, build_roads, eq="site")

# ======================================================= A: GT + HRSG x 2 ===
AX = 5.0          # GT shaft height
TRAINS = [(1, 55.0), (2, 25.0)]
ROTOR_ROWS = {}     # rotor name -> blade rows (x, hub, tip, kind) for the web motion-blur discs

# GT hall (glass + steel frame)
HALL = (-120, -56, 14, 66, 0, 16)


def glass_box(bm, x0, x1, y0, y1, z0, z1, open_faces=()):
    faces = dict(
        s=((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)),
        n=((x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)),
        w=((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)),
        e=((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)),
        t=((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)),
    )
    for k, q in faces.items():
        if k in open_faces:
            continue
        bm.faces.new([bm.verts.new(p) for p in q])


def steel_frame(bm, x0, x1, y0, y1, z0, z1, step=8.0, s=0.45, mi=0):
    nx = max(1, round((x1 - x0) / step))
    ny = max(1, round((y1 - y0) / step))
    xs = [x0 + (x1 - x0) * i / nx for i in range(nx + 1)]
    ys = [y0 + (y1 - y0) * j / ny for j in range(ny + 1)]
    for x in xs:
        for y in (y0, y1):
            add_bbox(bm, x - s / 2, x + s / 2, y - s / 2, y + s / 2, z0, z1, mi)
    for y in ys[1:-1]:
        for x in (x0, x1):
            add_bbox(bm, x - s / 2, x + s / 2, y - s / 2, y + s / 2, z0, z1, mi)
    for y in (y0, y1):
        add_bbox(bm, x0, x1, y - s / 2, y + s / 2, z1 - s, z1, mi)
    for x in xs:
        add_bbox(bm, x - s / 2, x + s / 2, y0, y1, z1 - s, z1, mi)
    for x in (x0, x1):
        add_bbox(bm, x - s / 2, x + s / 2, y0, y1, z1 - s, z1, mi)


simple("GT_HALL_GLASS", M['glass'], C_A, lambda bm: glass_box(bm, *HALL), eq="gt_hall", role="glass")
simple("GT_HALL_FRAME", M['frame'], C_A, lambda bm: steel_frame(bm, *HALL), eq="gt_hall")

for k, Y in TRAINS:
    eq_gt, eq_hr = f"GT{k}", f"HRSG{k}"

    # pedestal
    simple(f"GT{k}_PEDESTAL", M['concrete'], C_A,
           lambda bm: add_bbox(bm, -116, -58, Y - 4.5, Y + 4.5, 0, 2.6), eq=eq_gt)

    # generator
    def gen(bm, Y=Y):
        add_tube(bm, (-113, Y, AX), (-100, Y, AX), 2.4, 32, 0)
        add_bbox(bm, -113.5, -99.5, Y - 2.6, Y + 2.6, 2.6, 4.2, 1)
        add_tube(bm, (-114.5, Y, AX), (-113, Y, AX), 1.4, 24, 0)
        for x in (-111, -106.5, -102):
            add_ring(bm, (x, Y, AX), (1, 0, 0), 2.45, 0.08, 32, 1)
    simple(f"GEN{k}", [M['gen'], M['steel_d']], C_A, gen, eq=f"GEN{k}")

    # GT casing (cut-away)
    # ---- GT casing: thick split casing, bolted flanges, cut-away quadrant (yellow cut faces)
    def comp_r(x):      # compressor casing outer radius
        return 2.45 + (1.95 - 2.45) * (x + 96) / 16

    def turb_r(x):      # turbine casing outer radius
        return 2.2 + 0.7 * (x + 75) / 7

    def gt_casing(bm, Y=Y):
        # mi: 0 casing blue, 1 steel, 2 cut, 3 dark steel, 4 fuel
        add_shell2(bm, -98.4, -96, 3.4, 2.45, 0.14, Y, AX, 48, 1, 2, cut=False)          # bellmouth
        add_shell2(bm, -96, -88, 2.45, comp_r(-88), 0.13, Y, AX, 48, 0, 2)               # LP compressor
        add_shell2(bm, -88, -80, comp_r(-88), 1.95, 0.13, Y, AX, 48, 0, 2)               # HP compressor
        add_shell2(bm, -80, -75, 3.2, 3.2, 0.16, Y, AX, 48, 0, 2)                         # combustor wrapper
        add_shell2(bm, -80.05, -79.85, 3.2, 3.2, 1.25, Y, AX, 48, 0, 2)                  # wrapper front wall
        add_shell2(bm, -75, -68, 2.2, 2.9, 0.14, Y, AX, 48, 1, 2)                         # turbine
        add_shell2(bm, -75.15, -74.95, 3.2, 3.2, 1.0, Y, AX, 48, 1, 2)                    # wrapper rear wall
        add_shell2(bm, -68, -58, 2.9, 3.6, 0.12, Y, AX, 48, 1, 2, cut=False)              # exhaust diffuser
        # bolted joint flanges
        for x, r in ((-96, 2.45), (-88, comp_r(-88)), (-80.2, comp_r(-80.2)), (-68, 2.9), (-58.3, 3.6)):
            add_shell2(bm, x - 0.14, x + 0.14, r + 0.32, r + 0.32, 0.34, Y, AX, 48, 1, 2, cut=-79 > x > -97)
            add_bolts(bm, x, Y, AX, r + 0.17, 56, 3, cut=-79 > x > -97)
        for x in (-75.2, -79.8):
            add_shell2(bm, x - 0.14, x + 0.14, 3.55, 3.55, 0.4, Y, AX, 48, 1, 2)
            add_bolts(bm, x, Y, AX, 3.36, 64, 3)
        # stiffener rings on compressor casing
        for x in linspace(-94.5, -81.5, 7):
            add_shell2(bm, x - 0.06, x + 0.06, comp_r(x) + 0.12, comp_r(x) + 0.12, 0.14, Y, AX, 48, 0, 2)
        # horizontal split flanges (lower half on y+ side and cut edge on y- side)
        for s in (1, -1):
            for xa, xb, fr in ((-96, -80.2, comp_r), (-75, -68, turb_r)):
                for x in linspace(xa, xb, 9)[:-1]:
                    xm = x + (xb - xa) / 16
                    r = fr(xm)
                    add_bbox(bm, x, x + (xb - xa) / 8, Y + s * (r - 0.05) - 0.17, Y + s * (r - 0.05) + 0.17,
                             AX - 0.22, AX + 0.02, 1)
                    for xx in linspace(x + 0.2, x + (xb - xa) / 8 - 0.2, 3):
                        add_tube(bm, (xx, Y + s * (r + 0.0), AX - 0.3), (xx, Y + s * (r + 0.0), AX + 0.15),
                                 0.05, 6, 3)
        # inlet struts + exhaust hub / struts / bearing housings
        for i in range(8):
            a = 2 * pi * i / 8
            rot = Matrix.Rotation(a, 3, 'X')
            add_box(bm, (0.55, 0.12, 1.5), (-97.4, Y + 1.9 * cos(a), AX + 1.9 * sin(a)), 1, rot @ Matrix.Rotation(pi / 2, 3, 'X'))
        add_tube(bm, (-67.6, Y, AX), (-59, Y, AX), 1.35, 32, 3, r2=0.75)
        for i in range(6):
            a = 2 * pi * (i + 0.25) / 6
            add_box(bm, (1.1, 0.22, 1.9), (-65.5, Y + 2.25 * cos(a), AX + 2.25 * sin(a)), 3,
                    Matrix.Rotation(a + pi / 2, 3, 'X') @ Matrix.Rotation(radians(18), 3, 'Z'))
        add_tube(bm, (-98.2, Y, AX), (-97.0, Y, AX), 0.78, 24, 3)                         # front bearing
        # supports, base frame, accessory gearbox / skid
        for yy in (Y - 2.2, Y + 2.2):
            add_bbox(bm, -95, -93, yy - 0.3, yy + 0.3, 2.6, AX - 1.5, 1)
            add_bbox(bm, -66, -64, yy - 0.3, yy + 0.3, 2.6, AX - 2.2, 1)
            add_bbox(bm, -97.5, -59, yy - 0.35, yy + 0.35, 2.6, 3.05, 3)
        for x in linspace(-97, -59.5, 9):
            add_bbox(bm, x - 0.18, x + 0.18, Y - 2.55, Y + 2.55, 2.6, 2.95, 3)
        add_bbox(bm, -99.4, -96.8, Y - 4.1, Y - 2.6, 2.6, 4.4, 1)                         # accessory gearbox
        add_tube(bm, (-99.4, Y - 3.35, 4.0), (-100.2, Y - 3.35, 4.0), 0.45, 16, 3)
        add_tube(bm, (-96.8, Y - 3.35, 3.7), (-96.2, Y - 3.35, 3.7), 0.35, 16, 3)
        # fuel gas manifold ring + pigtails to each can end cover
        Rm, xm = 3.8, -82.3
        add_ring(bm, (xm, Y, AX), (1, 0, 0), Rm, 0.11, 48, 4)
        for i in range(12):
            a = 2 * pi * (i + 0.5) / 12
            noz = Vector((-81.85, Y + 3.13 * cos(a), AX + 3.13 * sin(a)))
            ring = Vector((xm, Y + Rm * cos(a), AX + Rm * sin(a)))
            add_tube(bm, ring, noz, 0.06, 8, 4)
        add_sweep(bm, fillet([Vector((xm, Y + Rm, AX)), Vector((xm, Y + 5.0, AX)), Vector((xm, Y + 5.0, 2.8))], 0.4),
                  0.16, 10, 4)
    simple(f"GT{k}_CASING", [M['gt_casing'], M['steel'], M['cut'], M['steel_d'], M['p_fuel']], C_A,
           gt_casing, eq=eq_gt)

    # ---- stationary vanes: IGV, compressor stators, turbine nozzles (inside the casing)
    NC = 16
    cx = [-95.3 + i * 0.86 for i in range(NC)]                 # compressor rotor rows

    def hub_c(x):
        return 0.78 + 0.4 * (x + 96) / 15.5

    def vanes(bm, Y=Y):
        rows = [(-95.85, 1.0, 0.36, 34)] + [(x + 0.43, 0.0, 0.26, 48) for x in cx]
        for x, _, c, n in rows:
            rt = comp_r(x) - 0.13
            rh = hub_c(x) + 0.06
            for b in range(n):
                a = 2 * pi * (b + 0.5) / n
                if in_cut(a):
                    continue
                add_blade(bm, x, Y, AX, a, rt, rh, c, c * 0.8, -38, -24, 0.06, 0.07, 0)
        # stator shroud bands
        for x, _, c, n in rows[1:]:
            add_shell2(bm, x - c * 0.35, x + c * 0.35, hub_c(x) + 0.1, hub_c(x) + 0.1, 0.06, Y, AX, 48, 0, 0)
        # turbine first-stage nozzles etc.
        for x in (-74.75, -73.15, -71.55, -69.95):
            rt = turb_r(x) - 0.14
            for b in range(36):
                a = 2 * pi * (b + 0.5) / 36
                if in_cut(a):
                    continue
                add_blade(bm, x, Y, AX, a, 1.33, rt, 0.55, 0.62, 52, 44, 0.14, 0.1, 1)
            add_shell2(bm, x - 0.25, x + 0.25, 1.33, 1.33, 0.08, Y, AX, 48, 1, 1)
    simple(f"GT{k}_VANES", [M['steel'], M['blade_hot']], C_A, vanes, eq=eq_gt)

    # ---- GT rotor (spins) - origin on axis
    def gt_rotor(bm, Y=Y):
        add_tube(bm, (-100.4, Y, AX), (-67, Y, AX), 0.45, 16, 2)
        add_tube(bm, (-96, Y, AX), (-80.5, Y, AX), 0.78, 32, 2, r2=1.18)                 # compressor drum
        add_tube(bm, (-99.0, Y, AX), (-96.0, Y, AX), 0.12, 24, 0, r2=0.78)               # nose cone
        for i, x in enumerate(cx):
            rh = hub_c(x)
            rt = comp_r(x) - 0.17
            c = 0.56 - 0.016 * i
            add_tube(bm, (x - 0.2, Y, AX), (x + 0.2, Y, AX), rh + 0.05, 32, 2)            # disk rim
            n = 28 if i < 3 else 36 if i < 8 else 44
            for b in range(n):
                a = 2 * pi * b / n
                add_blade(bm, x, Y, AX, a, rh + 0.04, rt, c, c * 0.8, 28, 50, 0.08, 0.06, 0)
        # turbine disks + blades
        add_tube(bm, (-75.2, Y, AX), (-68.4, Y, AX), 1.05, 32, 2)
        for i in range(4):
            x = -74.0 + i * 1.6
            add_tube(bm, (x - 0.32, Y, AX), (x + 0.32, Y, AX), 1.3, 32, 2)
            for b in range(16):                                                          # disk bolts
                a = 2 * pi * b / 16
                add_tube(bm, (x - 0.4, Y + 0.95 * cos(a), AX + 0.95 * sin(a)),
                         (x + 0.4, Y + 0.95 * cos(a), AX + 0.95 * sin(a)), 0.06, 6, 2)
            rt = turb_r(x) - 0.17
            for b in range(44):
                a = 2 * pi * b / 44
                add_blade(bm, x, Y, AX, a, 1.3, rt, 0.6, 0.5, -50, -62, 0.16, 0.1, 1)
            add_shell2(bm, x - 0.27, x + 0.27, rt + 0.04, rt + 0.04, 0.05, Y, AX, 48, 1, 1, cut=False)  # tip shroud
        add_tube(bm, (-101.0, Y, AX), (-100.4, Y, AX), 1.1, 24, 2)                       # coupling
        add_bolts(bm, -100.7, Y, AX, 0.85, 12, 2, cut=False, size=0.12, ln=0.8)
    simple(f"GT{k}_ROTOR", [M['rotor'], M['blade_hot'], M['steel']], C_A, gt_rotor, origin=(-82, Y, AX),
           eq=eq_gt, role="rotor")
    ROTOR_ROWS[f"GT{k}_ROTOR"] = dict(y=Y, z=AX, rows=[[x, hub_c(x) + 0.05, comp_r(x) - 0.17, "c"] for x in cx]
                                     + [[-74.0 + i * 1.6, 1.3, turb_r(-74.0 + i * 1.6) - 0.17, "h"] for i in range(4)])

    # ---- combustor: 12 cans - glowing liners / transition pieces (flame) + steel can heads
    def cans(bm, Y=Y):
        for i in range(12):
            a = 2 * pi * (i + 0.5) / 12
            p0 = Vector((-79.4, Y + 2.65 * cos(a), AX + 2.65 * sin(a)))
            p1 = Vector((-75.6, Y + 1.9 * cos(a), AX + 1.9 * sin(a)))
            add_tube(bm, p0, p1, 0.4, 16, 0, r2=0.3)
    simple(f"GT{k}_FLAME", M['flame'], C_A, cans, eq=eq_gt, role="flame")

    def can_heads(bm, Y=Y):
        for i in range(12):
            a = 2 * pi * (i + 0.5) / 12
            p0 = Vector((-79.4, Y + 2.65 * cos(a), AX + 2.65 * sin(a)))
            p1 = Vector((-75.6, Y + 1.9 * cos(a), AX + 1.9 * sin(a)))
            d = (p1 - p0).normalized()
            h0, h1 = p0 - d * 1.9, p0 - d * 0.1
            add_tube(bm, h0, h1, 0.52, 20, 0)                                           # can casing
            add_tube(bm, h0 - d * 0.22, h0, 0.66, 20, 1)                                 # end cover
            add_tube(bm, h1 - d * 0.12, h1 + d * 0.06, 0.62, 20, 1)                      # can flange
            for j in range(5):                                                          # fuel nozzles
                b = 2 * pi * j / 5
                off = Vector((0, 0.3 * cos(b), 0.3 * sin(b))) if j else Vector()
                add_tube(bm, h0 - d * 0.22 + off, h0 - d * 0.55 + off, 0.07, 8, 1)
            for t in (0.3, 0.9, 1.5):                                                   # crossfire/liner ribs
                add_ring(bm, h0 + d * t, d, 0.55, 0.035, 16, 1)
    simple(f"GT{k}_CANS", [M['steel'], M['steel_d']], C_A, can_heads, eq=eq_gt)

    # air intake filter house: 3-tier weather hoods, support frame, ladder, inlet duct
    def filt(bm, Y=Y):
        x0, x1, y0, y1, z0, z1 = -101, -89, Y - 6, Y + 6, 18, 25
        add_bbox(bm, x0, x1, y0, y1, z0, z1, 0)
        add_bbox(bm, x0 - 0.3, x1 + 0.3, y0 - 0.3, y1 + 0.3, z1, z1 + 0.25, 1)               # roof
        for zt in (19.4, 21.6, 23.8):                                                       # weather hoods
            for s in (-1, 1):
                yy = Y + s * 6
                rot = Matrix.Rotation(radians(-38 * s), 3, 'X')
                add_box(bm, (12.2, 1.6, 0.08), ((x0 + x1) / 2, yy + s * 0.55, zt), 1, rot)
                for x in linspace(x0, x1, 7):
                    add_box(bm, (0.06, 1.15, 1.0), (x, yy + s * 0.5, zt - 0.25), 1)
            for xx, s in ((x0, -1), (x1, 1)):
                rot = Matrix.Rotation(radians(38 * s), 3, 'Y')
                add_box(bm, (1.6, 12.2, 0.08), (xx + s * 0.55, Y, zt), 1, rot)
        add_xframe(bm, [x0 + 0.5, x1 - 0.5], [y0 + 0.5, y1 - 0.5], [17.1, 18.0], 0.3, 2, top_cross=False)
        add_bbox(bm, -99.6, -95.4, Y - 3, Y + 3, 7.6, 18, 0)                                 # down-duct
        for z in linspace(9, 17, 5):
            add_bbox(bm, -99.75, -95.25, Y - 3.15, Y + 3.15, z, z + 0.2, 1)
        add_platform(bm, x0, x1, y1 + 0.3, y1 + 1.8, 18.0, 3, 4, sides="ne")
        add_ladder(bm, x1 - 1.0, y1 + 1.8, 16.0, 18.0, 0, 1, 4, cage=False)
    simple(f"GT{k}_AIRFILTER", [M['filter'], M['hood'], M['steel_k'], M['grating'], M['rail']], C_A, filt,
           eq=f"AIR{k}")

    # acoustic enclosure over the GT (turns translucent in cut-away mode)
    def encl(bm, Y=Y):
        x0, x1, y0, y1, z0, z1 = -99, -58.2, Y - 5.3, Y + 5.3, 2.6, 11.4
        add_bbox(bm, x0, x1, y0, y1, z0, z1, 0)
        for x in linspace(x0, x1, 22):                                                      # panel seams
            for yy in (y0 - 0.06, y1 + 0.06):
                add_bbox(bm, x - 0.06, x + 0.06, yy - 0.05, yy + 0.05, z0, z1, 1)
        for z in (5.5, 8.5):
            for yy in (y0 - 0.07, y1 + 0.07):
                add_bbox(bm, x0, x1, yy - 0.05, yy + 0.05, z - 0.06, z + 0.06, 1)
        for x in (-90, -82, -74, -66):                                                      # roof vent fans
            add_bbox(bm, x - 1.6, x + 1.6, Y - 1.6, Y + 1.6, z1, z1 + 0.8, 1)
            add_tube(bm, (x, Y, z1 + 0.8), (x, Y, z1 + 1.9), 1.0, 20, 1, r2=1.1)
        for x in (-86, -70, -62):                                                           # doors
            add_bbox(bm, x - 0.6, x + 0.6, y0 - 0.09, y0, z0, z0 + 2.3, 2)
    simple(f"GT{k}_ENCLOSURE", [M['encl'], M['encl_rib'], M['steel_d']], C_A, encl, eq=eq_gt, role="shell")

    # generator auxiliaries: air cooler on top, exciter, terminal box
    def genaux(bm, Y=Y):
        add_bbox(bm, -111, -102, Y - 1.7, Y + 1.7, 7.3, 8.6, 0)
        for x in linspace(-110.5, -102.5, 9):
            add_bbox(bm, x - 0.05, x + 0.05, Y - 1.75, Y + 1.75, 7.4, 8.5, 1)
        add_bbox(bm, -116.6, -114.6, Y - 1.1, Y + 1.1, 2.6, 6.6, 0)
        add_bbox(bm, -109, -104, Y - 2.4, Y - 1.6, 2.6, 4.4, 0)
    simple(f"GEN{k}_AUX", [M['gen'], M['steel_d']], C_A, genaux, eq=f"GEN{k}")

    # exhaust transition duct (round -> rectangular HRSG inlet) with stiffener rings
    def trans(bm, Y=Y):
        n = 32
        A = ring_pts_circle(-58, Y, AX, 3.6, n)
        Bq = ring_pts_rect(-46, Y, 12.75, 5.3, 10.25, n)
        add_loft(bm, A, Bq, 0)
        for t in linspace(0.06, 0.94, 10):
            c = Vector((-58 + 12 * t, Y, AX + (12.75 - AX) * t))
            ring = [c + (a.lerp(b, t) - c) * 1.03 for a, b in zip(A, Bq)]
            for i in range(n):
                add_bar(bm, ring[i], ring[(i + 1) % n], 0.16, 1)
        for x in (-55, -51, -47.5):
            for yy in (Y - 3.8, Y + 3.8):
                add_bar(bm, (x, yy, 0), (x, yy, 3.2 + (x + 58) * 0.2), 0.35, 1)
    simple(f"HRSG{k}_INLETDUCT", [M['casing'], M['casing_rib']], C_A, trans, eq=eq_hr, role="shell")

    # HRSG casing with stiffener ribs (translucent in cut-away mode)
    def casing(bm, Y=Y):
        add_bbox(bm, -46, -12, Y - 5.5, Y + 5.5, 2.5, 24, 0)
        for x in linspace(-46, -12, 35):
            for yy in (Y - 5.62, Y + 5.62):
                add_bbox(bm, x - 0.07, x + 0.07, yy - 0.12, yy + 0.12, 2.5, 24, 1)
        for z in linspace(4, 22.5, 6):
            for yy in (Y - 5.66, Y + 5.66):
                add_bbox(bm, -46, -12, yy - 0.12, yy + 0.12, z - 0.1, z + 0.1, 1)
        add_bbox(bm, -46.1, -11.9, Y - 5.6, Y + 5.6, 24, 24.15, 1)
    simple(f"HRSG{k}_CASING", [M['casing'], M['casing_rib']], C_A, casing, eq=eq_hr, role="shell")

    # HRSG structural steel: braced frame, walkways, stair tower, roof platform, drum gantry
    def hframe(bm, Y=Y):
        xs = linspace(-46.3, -11.7, 9)
        ys = (Y - 6.0, Y + 6.0)
        add_xframe(bm, xs, ys, [6.5, 11.0, 15.5, 20.0, 24.2], 0.42, 0, brace_bays=(0, 7), top_cross=True)
        add_platform(bm, -46.3, -11.7, Y - 6.3, Y + 6.3, 24.3, 1, 2)                            # roof
        for z in (9.0, 16.5):                                                                   # walkways
            add_platform(bm, -46.3, -11.7, Y + 6.1, Y + 7.5, z, 1, 2, sides="new", mi_f=0)
            add_platform(bm, -46.3, -11.7, Y - 7.5, Y - 6.1, z, 1, 2, sides="sew", mi_f=0)
        add_stair_tower(bm, -31.0, Y + 7.6, 24.3, 5.4, 2.8, 0, 1, 2)
        for x0 in (-46.0, -19.0):
            add_ladder(bm, x0, Y - 7.5, 9.0, 16.5, 0, -1, 2)
        gx, gy = (-38.5, -15.5), (Y - 5.6, Y + 5.6)                                           # drum gantry
        for x in gx:
            for y in gy:
                add_bar(bm, (x, y, 24.3), (x, y, 30.8), 0.35, 0)
        for x in gx:
            add_bar(bm, (x, gy[0], 30.8), (x, gy[1], 30.8), 0.35, 0)
        for y in gy:
            add_bar(bm, (gx[0], y, 30.8), (gx[1], y, 30.8), 0.35, 0)
            add_bar(bm, (gx[0], y, 24.3), (gx[0] + 6, y, 30.8), 0.16, 0)
            add_bar(bm, (gx[1], y, 24.3), (gx[1] - 6, y, 30.8), 0.16, 0)
        add_platform(bm, -38.5, -15.5, Y - 5.6, Y - 4.2, 29.2, 1, 2, sides="sew", mi_f=0)
        add_ladder(bm, -38.5, Y - 4.9, 24.3, 29.2, -1, 0, 2, cage=False)
    simple(f"HRSG{k}_FRAME", [M['steel_k'], M['grating'], M['rail']], C_A, hframe, eq=eq_hr, role="frame")

    # tube banks (SH / HP EVAP / ECON / LP)
    BANKS = [("SH", -43.5, -39.0, M['sh']), ("EV", -37.0, -31.0, M['ev']),
             ("EC", -29.0, -23.0, M['ec']), ("LP", -21.0, -15.0, M['lp'])]
    for tag, xa, xb, mm in BANKS:
        def bank(bm, xa=xa, xb=xb, Y=Y):
            ncol = int((xb - xa) / 0.75) + 1
            for i in range(ncol):
                x = xa + (xb - xa) * i / max(1, ncol - 1)
                for j in range(10):
                    yy = Y - 4.5 + j * 1.0
                    add_tube(bm, (x, yy, 3.2), (x, yy, 23.3), 0.15, 6, 0, caps=False)
                add_tube(bm, (x, Y - 5.0, 3.1), (x, Y + 5.0, 3.1), 0.25, 8, 0)
                add_tube(bm, (x, Y - 5.0, 23.4), (x, Y + 5.0, 23.4), 0.25, 8, 0)
        simple(f"HRSG{k}_{tag}", mm, C_A, bank, eq=eq_hr, role=f"bank_{tag}")

    # drums: HP / IP / LP with elliptical heads, saddles, risers, safety-valve silencers, vents
    def drums(bm, Y=Y):
        def drum(x, z, r, half, mi):
            add_tube(bm, (x, Y - half, z), (x, Y + half, z), r, 28, mi, caps=False)
            for s in (-1, 1):
                ret = bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=10, radius=1.0)
                bmesh.ops.transform(bm, matrix=Matrix.Translation((x, Y + s * half, z))
                                    @ Matrix.Rotation(pi / 2, 4, 'X') @ Matrix.Diagonal((r, r, r * 0.55, 1)),
                                    verts=ret['verts'])
                _setmi(ret['verts'], mi, True)
            for yy in (Y - half * 0.6, Y + half * 0.6):
                add_bbox(bm, x - r * 0.7, x + r * 0.7, yy - 0.3, yy + 0.3, 24.3, z - r * 0.6, 3)
        drum(-34, 27.0, 1.3, 4.2, 0)
        drum(-26, 26.6, 0.95, 3.6, 1)
        drum(-19, 26.4, 1.0, 3.8, 2)
        for x, top in ((-34, 28.3), (-26, 27.55), (-19, 27.4)):
            for yy in (Y - 2.4, Y + 2.4):                                              # silencers
                add_tube(bm, (x, yy, top - 0.2), (x, yy, top + 2.6), 0.18, 10, 3)
                add_tube(bm, (x, yy, top + 2.6), (x, yy, top + 3.8), 0.38, 14, 3)
                add_tube(bm, (x, yy, top + 3.8), (x, yy, top + 4.0), 0.25, 14, 3)
        for yy in linspace(Y - 3, Y + 3, 4):                                           # risers
            add_tube(bm, (-35.6, yy, 24.3), (-35.6, yy, 26.4), 0.17, 8, 3)
            add_tube(bm, (-27.2, yy, 24.3), (-27.2, yy, 26.0), 0.14, 8, 3)
            add_tube(bm, (-20.3, yy, 24.3), (-20.3, yy, 25.8), 0.14, 8, 3)
        for x in (-32.6, -24.8, -17.7):                                                # downcomers
            add_tube(bm, (x, Y, 24.3), (x, Y, 26.0), 0.3, 10, 3)
    simple(f"HRSG{k}_DRUMS", [M['drum'], M['drum_lp'], M['drum_lp2'], M['steel']], C_A, drums, eq=f"DRUM{k}")

    # outlet duct + stack with caged ladder, platforms, CEMS hut
    def stack(bm, Y=Y):
        add_bbox(bm, -12, -6.5, Y - 4.5, Y + 4.5, 3.0, 20.0, 1)
        for x in linspace(-11.5, -7, 4):
            add_bbox(bm, x - 0.08, x + 0.08, Y - 4.62, Y + 4.62, 3.0, 20.0, 0)
        add_tube(bm, (-4, Y, 0), (-4, Y, 44), 3.0, 40, 1, caps=False)
        add_tube(bm, (-4, Y, 44), (-4, Y, 48), 3.05, 40, 2, caps=False)
        add_tube(bm, (-4, Y, 0), (-4, Y, 1.2), 3.6, 40, 0)
        for z in (12, 24, 36):
            add_ring(bm, (-4, Y, z), (0, 0, 1), 3.07, 0.07, 40, 0)
        for z in (30.0, 44.0):                                                          # platforms
            add_tube(bm, (-4, Y, z - 0.1), (-4, Y, z), 4.3, 40, 3)
            for zz in (z + 0.55, z + 1.1):
                add_ring(bm, (-4, Y, zz), (0, 0, 1), 4.25, 0.045, 40, 4)
            for i in range(16):
                a = 2 * pi * i / 16
                p = (-4 + 4.25 * cos(a), Y + 4.25 * sin(a))
                add_bar(bm, (p[0], p[1], z), (p[0], p[1], z + 1.1), 0.05, 4)
                add_bar(bm, (-4 + 3.0 * cos(a), Y + 3.0 * sin(a), z - 1.6), (p[0], p[1], z - 0.1), 0.1, 0)
        add_ladder(bm, -4, Y + 3.0, 1.2, 44.0, 0, 1, 4)
        add_bbox(bm, -1.0, 2.0, Y - 1.4, Y + 1.4, 0, 2.7, 5)                            # CEMS hut
        add_bbox(bm, -1.2, 2.2, Y - 1.6, Y + 1.6, 2.7, 2.9, 0)
        add_tube(bm, (-1.0, Y, 2.0), (-1.2, Y, 14.0), 0.06, 6, 0)                       # sample line
    simple(f"STACK{k}", [M['frame'], M['stack'], M['stack_band'], M['grating'], M['rail'], M['encl']], C_A, stack,
           eq=f"STACK{k}")

    # isolated-phase bus + transformer
    pipe(f"BUS{k}", [(-114.5, Y, AX), (-127, Y, AX), (-127, Y, 4.5)], 0.6, M['p_bus'], C_E, eq=f"TR{k}", rad=1.0)

    label(f"GEN{k}", f"발전기 #{k}", (-106.5, Y, 9.5), "Generator")
    label(f"GT{k}", f"가스터빈 #{k}", (-80, Y, 12), "Gas Turbine (GTG #%d)" % k)
    label(f"HRSG{k}", f"HRSG #{k}", (-29, Y, 32), "배열회수보일러")
    label(f"STACK{k}", f"연돌 #{k}", (-4, Y, 51), "Stack")


def transformer(name, x, y, eq, col=C_E):
    def tr(bm):
        add_bbox(bm, x - 3, x + 3, y - 2, y + 2, 0, 4.2, 0)
        for i in range(6):
            yy = y - 1.75 + i * 0.7
            for s in (-1, 1):
                add_bbox(bm, x + s * 3.6 - 0.35, x + s * 3.6 + 0.35, yy - 0.04, yy + 0.04, 0.8, 3.8, 0)
        add_bbox(bm, x - 3.2, x + 3.2, y - 2.2, y + 2.2, -0.2, 0.3, 2)
        for i in range(3):
            add_tube(bm, (x - 1.5 + i * 1.5, y, 4.2), (x - 1.5 + i * 1.5, y, 6.6), 0.22, 10, 1, r2=0.12)
    return simple(name, [M['trafo'], M['insul'], M['concrete']], col, tr, eq=eq)


for k, Y in TRAINS:
    transformer(f"TR{k}", -130, Y, f"TR{k}")


def tower(name, x, y, h=24):
    def tw(bm):
        b, t = 3.2, 0.9
        for sx in (-1, 1):
            for sy in (-1, 1):
                add_tube(bm, (x + sx * b, y + sy * b, 0), (x + sx * t, y + sy * t, h), 0.18, 6, 0)
        for z in range(3, int(h), 4):
            f = 1 - z / h
            w = t + (b - t) * f
            for sx in (-1, 1):
                add_tube(bm, (x + sx * w, y - w, z), (x + sx * w, y + w, z), 0.08, 4, 0)
                add_tube(bm, (x - w, y + sx * w, z), (x + w, y + sx * w, z), 0.08, 4, 0)
        add_tube(bm, (x, y - 6, h - 4), (x, y + 6, h - 4), 0.2, 6, 0)
        add_tube(bm, (x, y - 4.5, h), (x, y + 4.5, h), 0.2, 6, 0)
    return simple(name, M['frame'], C_E, tw, eq="tower")


for k, Y in TRAINS:
    tower(f"TOWER{k}", -150, Y)
    pipe(f"LINE{k}", [(-130, Y, 6.6), (-150, Y, 20), (-205, Y, 20)], 0.07, M["line"], C_E, eq="tower", rad=0.1, segs=6, role=None)

# fuel gas metering skid: moved east next to the LNG terminal (see "fuel gas supply" after the LNG section)

# ================================================== B: steam turbine hall ===
SB = (-70, -10, -38, -4)          # footprint
DECK = 10.0
SAX = DECK + 3.5                  # ST shaft height
SY = -21.0

simple("STB_GLASS", M['glass'], C_B, lambda bm: glass_box(bm, -70, -10, -38, -4, 0, 26), eq="st_hall", role="glass")
simple("STB_FRAME", M['frame'], C_B, lambda bm: steel_frame(bm, -70, -10, -38, -4, 0, 26, 7.5), eq="st_hall")


def basement(bm):
    t = 0.6
    add_bbox(bm, -70, -10, -38, -38 + t, -10, 0)
    add_bbox(bm, -70, -10, -4 - t, -4, -10, 0)
    add_bbox(bm, -70, -70 + t, -38, -4, -10, 0)
    add_bbox(bm, -10 - t, -10, -38, -4, -10, 0)
simple("STB_BASEMENT_WALL", M['concrete'], C_B, basement, eq="st_hall", role="shell")
simple("STB_PIT_FLOOR", M['concrete_d'], C_B, lambda bm: add_bbox(bm, -70, -10, -38, -4, -10.6, -10), eq="st_hall")


def deck(bm):
    ox0, ox1, oy0, oy1 = -51, -37, -26, -16
    z0, z1 = DECK - 0.6, DECK
    add_bbox(bm, -70, ox0, -38, -4, z0, z1)
    add_bbox(bm, ox1, -10, -38, -4, z0, z1)
    add_bbox(bm, ox0, ox1, -38, oy0, z0, z1)
    add_bbox(bm, ox0, ox1, oy1, -4, z0, z1)
    # ground-floor slab ring (leaves the pit open around equipment)
    for (x0, x1, y0, y1) in ((-70, -10, -38, -36), (-70, -10, -6, -4)):
        add_bbox(bm, x0, x1, y0, y1, -0.4, 0)
    # table-top foundation columns
    for x in (-66, -28):
        for y in (-27, -15):
            add_bbox(bm, x - 0.7, x + 0.7, y - 0.7, y + 0.7, -10, DECK - 0.6)
    # stairs
    add_bbox(bm, -16, -12, -36, -30, -10, DECK, 1)
simple("STB_DECK", [M['concrete'], M['grating']], C_B, deck, eq="st_hall")


def hp_r(x):        # HP/IP casing outer radius (stepped barrel)
    return 2.0 + 0.3 * (x + 64) / 5.4 if x < -58.6 else 2.35 + 0.3 * (x + 58.6) / 5.6


ST_HP = [-63.3 + i * 0.82 for i in range(6)]          # HP rotor rows
ST_IP = [-58.0 + i * 0.95 for i in range(5)]          # IP rotor rows
ST_LP = [0.95 + i * 1.12 for i in range(5)]           # LP rows: offset from centre (both flows)
LP_TIP = [1.95, 2.2, 2.5, 2.85, 3.25]
LP_HUB = [1.15, 1.12, 1.08, 1.04, 1.0]


def st_casing(bm):
    # mi: 0 casing, 1 steel, 2 cut, 3 dark steel
    add_shell2(bm, -64, -58.6, 2.0, 2.3, 0.2, SY, SAX, 48, 0, 2)                   # HP barrel
    add_shell2(bm, -58.6, -53, 2.35, 2.65, 0.2, SY, SAX, 48, 0, 2)                 # IP barrel
    add_shell2(bm, -64.15, -63.95, 2.0, 2.0, 1.55, SY, SAX, 48, 1, 2)              # HP end wall
    add_shell2(bm, -53.05, -52.85, 2.65, 2.65, 2.15, SY, SAX, 48, 1, 2)            # IP end wall
    for x, r in ((-64, 2.0), (-58.6, 2.35), (-53, 2.65)):                           # joint flanges + bolts
        add_shell2(bm, x - 0.18, x + 0.18, r + 0.38, r + 0.38, 0.4, SY, SAX, 48, 1, 2)
        add_bolts(bm, x, SY, SAX, r + 0.2, 48, 3, size=0.13, ln=0.55)
    for x in linspace(-63.2, -54, 7):                                               # barrel hoops
        add_shell2(bm, x - 0.08, x + 0.08, hp_r(x) + 0.1, hp_r(x) + 0.1, 0.12, SY, SAX, 48, 1, 2)
    # LP outer casing (double flow) with ribs, end walls and inner casing
    add_shell2(bm, -51, -37, 3.6, 3.6, 0.22, SY, SAX, 56, 0, 2)
    for x in (-51.1, -36.9):
        add_shell2(bm, x - 0.12, x + 0.12, 3.6, 3.6, 3.05, SY, SAX, 56, 1, 2)
        add_shell2(bm, x - 0.2, x + 0.2, 4.0, 4.0, 0.42, SY, SAX, 56, 1, 2)
        add_bolts(bm, x, SY, SAX, 3.8, 64, 3, size=0.13, ln=0.6)
    for x in linspace(-49.6, -38.4, 9):
        add_shell2(bm, x - 0.09, x + 0.09, 3.78, 3.78, 0.2, SY, SAX, 56, 1, 2)
    add_shell2(bm, -47.6, -40.4, 2.0, 2.0, 0.15, SY, SAX, 48, 3, 2)                  # inner casing
    # horizontal split flanges with bolts on HP/IP and LP
    for s in (1, -1):
        for xa, xb, rr in ((-64, -58.6, 2.15), (-58.6, -53, 2.5), (-51, -37, 3.6)):
            add_bbox(bm, xa, xb, SY + s * rr - 0.22, SY + s * rr + 0.22, SAX - 0.25, SAX + 0.02, 1)
            for xx in linspace(xa + 0.3, xb - 0.3, max(3, int((xb - xa) / 0.7))):
                add_tube(bm, (xx, SY + s * rr, SAX - 0.35), (xx, SY + s * rr, SAX + 0.2), 0.06, 6, 3)
    # crossover inlet nozzle on top of the LP
    add_tube(bm, (-44, SY, SAX + 3.3), (-44, SY, 17.3), 1.05, 32, 1)
    add_tube(bm, (-44, SY, 17.1), (-44, SY, 17.45), 1.3, 32, 1)
    # bearing pedestals with caps and oil pipes
    for x, hw in ((-65.3, 1.4), (-52.0, 1.6), (-36.0, 1.5)):
        add_bbox(bm, x - 0.9, x + 0.9, SY - hw, SY + hw, DECK, SAX - 0.2, 1)
        add_tube(bm, (x - 0.9, SY, SAX), (x + 0.9, SY, SAX), 1.0, 24, 1)
        add_bbox(bm, x - 1.0, x + 1.0, SY - hw - 0.1, SY + hw + 0.1, SAX - 0.25, SAX - 0.05, 3)
        for s in (-1, 1):
            add_sweep(bm, fillet([Vector((x + 0.3 * s, SY + 0.6, SAX + 0.9)), Vector((x + 0.3 * s, SY + 0.6, SAX + 1.6)),
                                  Vector((x + 0.3 * s, SY + hw + 0.6, SAX + 1.6)),
                                  Vector((x + 0.3 * s, SY + hw + 0.6, DECK))], 0.3), 0.07, 6, 3)
    # sole plates / base frame under HP-IP
    add_bbox(bm, -64, -53, SY - 2.7, SY + 2.7, DECK, DECK + 0.5, 3)
    for x in linspace(-63.5, -53.5, 6):
        add_bbox(bm, x - 0.25, x + 0.25, SY - 2.0, SY + 2.0, DECK + 0.5, SAX - 1.9, 1)
    # yellow handrails around the turbine on the operating deck
    add_rail(bm, [(-67.5, SY - 5.8), (-33.5, SY - 5.8)], DECK, 4)
    add_rail(bm, [(-67.5, SY + 5.8), (-33.5, SY + 5.8)], DECK, 4)
simple("ST_CASING", [M['st_casing'], M['steel'], M['cut'], M['steel_d'], M['rail']], C_B, st_casing, eq="ST")


def st_vanes(bm):
    # diaphragms (fixed blades) - not in the cut-away quadrant
    for x in [x0 - 0.41 for x0 in ST_HP] + [x0 - 0.47 for x0 in ST_IP]:
        rt = hp_r(x) - 0.22
        for b in range(52):
            a = 2 * pi * (b + 0.5) / 52
            if in_cut(a):
                continue
            add_blade(bm, x, SY, SAX, a, 0.98, rt, 0.3, 0.34, 48, 40, 0.12, 0.1, 0)
        add_shell2(bm, x - 0.12, x + 0.12, 0.98, 0.98, 0.1, SY, SAX, 48, 1, 1)
    for i, off in enumerate(ST_LP):
        for s in (-1, 1):
            x = -44 + s * (off - 0.5)
            rt = min(LP_TIP[i] + 0.15, 3.3)
            for b in range(48):
                a = 2 * pi * (b + 0.5) / 48
                if in_cut(a):
                    continue
                add_blade(bm, x, SY, SAX, a, LP_HUB[i] + 0.05, rt, 0.42 + 0.06 * i, 0.5 + 0.08 * i,
                          -s * 50, -s * 38, 0.12, 0.1, 0)
            add_shell2(bm, x - 0.15, x + 0.15, LP_HUB[i] + 0.07, LP_HUB[i] + 0.07, 0.1, SY, SAX, 48, 1, 1)
            add_shell2(bm, x - 0.15, x + 0.15, rt + 0.2, rt + 0.2, 0.2, SY, SAX, 48, 1, 1)
simple("ST_VANES", [M['steel'], M['steel_d']], C_B, st_vanes, eq="ST")


def st_rotor(bm):
    # mi: 0 rotor, 1 hot blade, 2 steel
    add_tube(bm, (-66.2, SY, SAX), (-34.4, SY, SAX), 0.42, 24, 2)                   # shaft
    for x0, x1, r in ((-63.8, -58.9, 0.8), (-58.4, -53.4, 0.88), (-50.4, -37.6, 0.95)):
        add_tube(bm, (x0, SY, SAX), (x1, SY, SAX), r, 32, 2)                         # drums
    for x in (-65.3, -52.0, -36.0):                                                 # journals
        add_tube(bm, (x - 0.5, SY, SAX), (x + 0.5, SY, SAX), 0.55, 24, 0)
    for x in (-64.4, -53.2, -50.8, -37.2):                                          # gland seal teeth
        for k in range(4):
            add_tube(bm, (x - 0.25 + k * 0.15, SY, SAX), (x - 0.2 + k * 0.15, SY, SAX), 0.62, 24, 0)
    for i, x in enumerate(ST_HP + ST_IP):
        hub = 0.84 if x < -58.6 else 0.92
        rt = hp_r(x) - 0.24
        add_tube(bm, (x - 0.16, SY, SAX), (x + 0.16, SY, SAX), hub + 0.05, 32, 2)
        n = 64 if x < -58.6 else 58
        for b in range(n):
            a = 2 * pi * b / n
            add_blade(bm, x, SY, SAX, a, hub + 0.03, rt, 0.3, 0.26, -42, -55, 0.11, 0.09, 1)
        add_shell2(bm, x - 0.13, x + 0.13, rt + 0.04, rt + 0.04, 0.05, SY, SAX, 48, 1, 1, cut=False)  # shroud
    for i, off in enumerate(ST_LP):
        for s in (-1, 1):
            x = -44 + s * off
            add_tube(bm, (x - 0.22, SY, SAX), (x + 0.22, SY, SAX), LP_HUB[i] + 0.04, 32, 2)
            n = [64, 60, 54, 48, 42][i]
            c = 0.42 + 0.07 * i
            for b in range(n):
                a = 2 * pi * b / n
                add_blade(bm, x, SY, SAX, a, LP_HUB[i], LP_TIP[i], c, c * 0.55, s * 25, s * (55 + 5 * i),
                          0.1, 0.08, 0)
    for x in (-52.6, -51.4, -34.9):                                                 # coupling flanges
        add_tube(bm, (x - 0.25, SY, SAX), (x + 0.25, SY, SAX), 1.0, 32, 2)
        add_bolts(bm, x, SY, SAX, 0.8, 12, 0, cut=False, size=0.12, ln=0.7)
simple("ST_ROTOR", [M['rotor'], M['blade_hot'], M['steel']], C_B, st_rotor, origin=(-50, SY, SAX), eq="ST", role="rotor")
ROTOR_ROWS["ST_ROTOR"] = dict(y=SY, z=SAX, rows=[[x, 0.9, hp_r(x) - 0.24, "h"] for x in ST_HP + ST_IP]
                             + [[-44 + s * ST_LP[i], LP_HUB[i], LP_TIP[i], "c"] for i in range(5) for s in (-1, 1)])


def st_gen(bm):
    add_tube(bm, (-33.6, SY, SAX), (-22.4, SY, SAX), 2.3, 40, 0)                    # stator frame
    for x in (-34.0, -22.0):                                                        # end shields
        add_tube(bm, (x - 0.4, SY, SAX), (x + 0.4, SY, SAX), 2.0, 40, 0, r2=2.0)
        add_tube(bm, (x - 0.6 if x < -30 else x + 0.4, SY, SAX), (x - 0.4 if x < -30 else x + 0.6, SY, SAX), 1.0, 24, 1)
    for x in linspace(-33, -23, 9):                                                 # frame ribs
        add_ring(bm, (x, SY, SAX), (1, 0, 0), 2.33, 0.07, 40, 1)
    add_bbox(bm, -34.5, -21.5, SY - 2.6, SY + 2.6, DECK, SAX - 1.6, 1)               # sole plate
    add_bbox(bm, -31.5, -24.5, SY - 1.8, SY + 1.8, SAX + 2.0, SAX + 3.4, 0)          # top cooler
    for x in linspace(-31.2, -24.8, 12):
        add_bbox(bm, x - 0.05, x + 0.05, SY - 1.85, SY + 1.85, SAX + 2.1, SAX + 3.3, 1)
    add_bbox(bm, -26, -23.4, SY + 2.0, SY + 3.2, DECK + 0.3, SAX - 0.3, 1)            # terminal box
    add_bbox(bm, -21.5, -18.5, SY - 1.3, SY + 1.3, DECK, SAX + 1.2, 1)               # exciter
    add_tube(bm, (-21.5, SY, SAX), (-18.5, SY, SAX), 1.1, 24, 0)
simple("GEN3", [M['gen'], M['steel_d']], C_B, st_gen, eq="GEN3")


def lp_hood(bm):
    add_bbox(bm, -50.5, -37.5, SY - 5, SY + 5, 4.0, DECK + 0.5)
simple("ST_LPHOOD", M['st_casing'], C_B, lp_hood, eq="CND", role="shell")


def valves(bm):
    # main stop valve (on the inlet pipe) and control valve on top of the HP
    add_tube(bm, (-60, -15, 15.5), (-60, -15, 19.5), 0.9, 24, 0)
    add_tube(bm, (-60, -15, 19.5), (-60, -15, 21.0), 0.35, 12, 1)
    add_tube(bm, (-60, -15, 21.0), (-60, -15, 21.25), 0.85, 24, 2)
    for z in (15.7, 19.3):
        add_tube(bm, (-60, -15, z - 0.12), (-60, -15, z + 0.12), 1.15, 24, 2)
        add_bolts_z(bm, -60, -15, z, 1.02, 16, 3)
    cz = 18.6
    add_tube(bm, (-60, SY, cz - 0.9), (-60, SY, cz + 0.9), 0.85, 24, 0)              # control valve body
    for z in (cz - 0.9, cz + 0.9):
        add_tube(bm, (-60, SY, z - 0.12), (-60, SY, z + 0.12), 1.05, 24, 2)
        add_bolts_z(bm, -60, SY, z, 0.93, 16, 3)
    add_tube(bm, (-60, SY + 0.8, cz), (-60, SY + 1.6, cz), 0.45, 16, 2)              # bonnet
    for dz in (-0.3, 0.3):                                                           # yoke
        add_tube(bm, (-60, SY + 1.6, cz + dz), (-60, SY + 2.6, cz + dz), 0.07, 8, 2)
    add_tube(bm, (-60, SY + 2.6, cz), (-60, SY + 3.6, cz), 0.55, 20, 1)              # actuator
    add_tube(bm, (-60, SY + 3.6, cz), (-60, SY + 3.75, cz), 0.62, 20, 2)
simple("ST_STOPVALVE", [M['steel'], M['p_steam'], M['steel_d'], M['steel_k']], C_B, valves, eq="ST")

# ---- condenser ----
CX0, CX1, CY0, CY1, CZ0, CZ1 = -54, -34, -29, -13, -9.4, 4.0


def cnd_shell(bm):
    t = 0.3
    add_bbox(bm, CX0, CX1, CY0, CY1, CZ0, CZ0 + t)                          # bottom
    add_bbox(bm, CX0, CX1, CY1 - t, CY1, CZ0, CZ1)                          # back (north)
    for x0, x1 in ((CX0, CX0 + t), (CX1 - t, CX1)):                         # tube sheets
        add_bbox(bm, x0, x1, CY0, CY1, CZ0, CZ1)
    ox0, ox1, oy0, oy1 = -50.5, -37.5, SY - 5, SY + 5                       # top with neck opening
    add_bbox(bm, CX0, ox0, CY0, CY1, CZ1 - t, CZ1)
    add_bbox(bm, ox1, CX1, CY0, CY1, CZ1 - t, CZ1)
    add_bbox(bm, ox0, ox1, CY0, oy0, CZ1 - t, CZ1)
    add_bbox(bm, ox0, ox1, oy1, CY1, CZ1 - t, CZ1)
    for x in (-49, -44, -39):                                               # support plates (ribs only)
        add_bbox(bm, x - 0.1, x + 0.1, CY1 - 0.6, CY1, CZ0, CZ1)
        add_bbox(bm, x - 0.1, x + 0.1, CY0, CY1, CZ0, CZ0 + 0.6)
    # yellow cut rim around the open (south) face
    for a, b in (((CX0, CY0, CZ0), (CX1, CY0, CZ0)), ((CX0, CY0, CZ1), (CX1, CY0, CZ1)),
                 ((CX0, CY0, CZ0), (CX0, CY0, CZ1)), ((CX1, CY0, CZ0), (CX1, CY0, CZ1))):
        add_tube(bm, a, b, 0.12, 6, 1)
    for x, y in ((CX0 + 1, CY0 + 1), (CX1 - 1, CY0 + 1), (CX0 + 1, CY1 - 1), (CX1 - 1, CY1 - 1)):
        add_bbox(bm, x - 0.4, x + 0.4, y - 0.4, y + 0.4, -10, CZ0, 0)
simple("CND_SHELL", [M['cnd_shell'], M['cut']], C_B, cnd_shell, eq="CND")
simple("CND_FRONT", M['cnd_shell'], C_B, lambda bm: add_bbox(bm, CX0, CX1, CY0, CY0 + 0.3, CZ0, CZ1),
       eq="CND", role="shell")


def waterbox(bm, x0, x1):
    add_bbox(bm, x0, x1, CY0 + 0.5, CY1 - 0.5, -7.5, 3.0)
simple("CND_WB_IN", M['wb_in'], C_B, lambda bm: waterbox(bm, -56.6, CX0), eq="CND_WB")
simple("CND_WB_OUT", M['wb_out'], C_B, lambda bm: waterbox(bm, CX1, -31.4), eq="CND_WB")

TUBE_ROWS = [CY0 + 2 + i * 1.5 for i in range(9)]
TUBE_LEVELS = [-6.2 + j * 1.3 for j in range(7)]


def cnd_tubes(bm):
    for y in TUBE_ROWS:
        for z in TUBE_LEVELS:
            add_tube(bm, (CX0 + 0.3, y, z), (CX1 - 0.3, y, z), 0.28, 10, 0, caps=False)
simple("CND_TUBES", M['cnd_tubes'], C_B, cnd_tubes, eq="CND_TUBES", role="cnd_tubes")
simple("CND_HOTWELL", M['hotwell'], C_B,
       lambda bm: add_bbox(bm, CX0 + 0.3, CX1 - 0.3, CY0 + 0.1, CY1 - 0.3, 0.0, 1.4),
       origin=None, eq="HOTWELL", role="hotwell")
# put hotwell origin at its bottom so the web can scale it in height
hw = bpy.data.objects["CND_HOTWELL"]
hw.location = (0, 0, CZ0 + 0.3)

label("ST", "스팀터빈 (STG)", (-50, SY, 21), "HP/IP + LP Turbine")
label("GEN3", "발전기 #3", (-28, SY, 18.5), "ST Generator")
label("CND", "복수기", (-44, CY0, CZ1 + 1.2), "Condenser")
label("HOTWELL", "핫웰", (-44, CY0, -8), "Hotwell")


# pumps
def cep(bm, x=-28, y=-33):
    add_tube(bm, (x, y, -10), (x, y, -6.4), 0.55, 16, 0)
    add_tube(bm, (x, y, -6.4), (x, y, -6.0), 1.0, 16, 0)
    add_tube(bm, (x, y, -6.0), (x, y, -3.6), 0.85, 16, 1)
simple("CEP", [M['pump'], M['motor']], C_B, cep, eq="CEP")


def bfp(bm, y=-33):
    add_bbox(bm, -23.5, -14.8, y - 1.3, y + 1.3, -10, -9.6, 2)
    add_tube(bm, (-20.2, y, -8.8), (-16.2, y, -8.8), 0.95, 16, 0)
    add_tube(bm, (-23.2, y, -8.8), (-20.6, y, -8.8), 0.85, 16, 1)
    add_bbox(bm, -20.6, -16, y - 0.9, y + 0.9, -9.6, -9.2, 2)
simple("BFP", [M['pump'], M['motor'], M['steel_d']], C_B, bfp, eq="BFP")
label("CEP", "복수펌프 (CEP)", (-28, -33, -2.5), "Condensate Extraction Pump")
label("BFP", "급수펌프 (BFP)", (-18, -33, -6.5), "Boiler Feed Pump")

transformer("TR3", -28, -47, "TR3")
pipe("BUS3", [(-28, SY + 2.2, SAX), (-28, -36, SAX), (-28, -47, SAX), (-28, -47, 6.6)], 0.5, M['p_bus'], C_E,
     eq="TR3", rad=1.0)
tower("TOWER3", -75, -47)
tower("TOWER4", -150, -47)
pipe("LINE3", [(-28, -47, 6.6), (-75, -47, 20), (-150, -47, 20), (-205, -47, 20)], 0.07, M['line'], C_E,
     eq="tower", rad=0.1, segs=6, role=None)
label("TR", "주변압기", (-130, 40, 8), "Step-up Transformer")

# ============================================= C: sea water (open loop) =====
IX0, IX1, IY0, IY1 = -112, -88, -78, COAST


def intake(bm):
    t = 1.0
    add_bbox(bm, IX0, IX1, IY0, IY1, -9, -8)                                 # floor
    add_bbox(bm, IX0, IX0 + t, IY0, IY1 + 2, -9, 1.0)                        # side walls
    add_bbox(bm, IX1 - t, IX1, IY0, IY1 + 2, -9, 1.0)
    add_bbox(bm, IX0, IX1, IY1, IY1 + 2, -9, 1.0)                            # back wall
    add_bbox(bm, -100.5, -99.5, IY0 + 4, IY1, -9, 1.0)                       # divider
    add_bbox(bm, IX0, IX1, IY0 + 9, IY1 + 2, 1.0, 1.6, 1)                    # operating deck (pump bay)
    for xx in (IX0 + 2, IX1 - 2):                                            # trash rack / skimmer posts
        add_bbox(bm, xx - 0.4, xx + 0.4, IY0 - 0.4, IY0 + 0.4, -9, 2.0)
    add_bbox(bm, IX0, IX1, IY0 - 0.4, IY0 + 0.4, 0.8, 2.0)
simple("INTAKE_STRUCT", [M['concrete'], M['grating']], C_C, intake, eq="INTAKE")
simple("INTAKE_WATER", M['basin_water'], C_C,
       lambda bm: add_bbox(bm, IX0 + 1, IX1 - 1, IY0, IY1, -8, SEA_Z - 0.02), eq="INTAKE", role="cold_water")


def screens(bm):
    for x in (-108, -104, -96, -92):
        y = IY0 + 6
        add_bbox(bm, x - 1.6, x + 1.6, y - 0.4, y + 0.4, -8, 4.5, 0)
        for z in [-7 + i * 0.8 for i in range(14)]:
            add_bbox(bm, x - 1.4, x + 1.4, y - 0.45, y + 0.45, z, z + 0.15, 1)
        add_bbox(bm, x - 1.8, x + 1.8, y - 1.0, y + 1.0, 4.5, 6.0, 0)
simple("TRAVELING_SCREEN", [M['steel_d'], M['screen']], C_C, screens, eq="SCREEN")


def cwp(bm):
    for x in (-104, -96):
        y = -64
        add_tube(bm, (x, y, -7.2), (x, y, -6.2), 1.1, 16, 0, r2=0.7)         # suction bell
        add_tube(bm, (x, y, -6.2), (x, y, 1.6), 0.75, 16, 0)                 # column
        add_tube(bm, (x, y, 1.6), (x, y, 2.4), 1.2, 16, 0)                   # discharge head
        add_tube(bm, (x, y, 2.4), (x, y, 5.2), 1.0, 16, 1)                   # motor
        add_tube(bm, (x, y, 5.2), (x, y, 5.6), 0.6, 16, 1)
simple("CWP", [M['pump'], M['motor']], C_C, cwp, eq="CWP")
label("INTAKE", "취수구", (-100, IY0, 8), "Intake Structure")
label("CWP", "순환수펌프 (CWP)", (-100, -64, 8.5), "Circulating Water Pump")
label("SCREEN", "회전 스크린", (-100, IY0 + 6, 7.5), "Traveling Screen")

# CW supply / discharge pipes (buried)
CWR = 1.1
CW_COMMON = [(-100, -48, -3), (-100, -42, -3), (-62, -42, -3), (-62, SY, -3), (-56.6, SY, -3)]
CW_A = [(-104, -64, 2.0), (-104, -58, 2.0), (-104, -55, -3), (-100, -48, -3)]
CW_B = [(-96, -64, 2.0), (-96, -58, 2.0), (-96, -55, -3), (-100, -48, -3)]
pipe("CW_SUPPLY_A", CW_A, 0.8, M['p_cw'], C_C, eq="CW_PIPE", rad=1.5)
pipe("CW_SUPPLY_B", CW_B, 0.8, M['p_cw'], C_C, eq="CW_PIPE", rad=1.5)
pipe("CW_SUPPLY", CW_COMMON, CWR, M['p_cw'], C_C, eq="CW_PIPE", rad=3)
CW_OUT = [(-31.4, SY, -3), (25, SY, -3), (25, -50.5, -3), (25, -50.5, -2.2)]
pipe("CW_DISCHARGE", CW_OUT, CWR, M['p_cw_out'], C_C, eq="CW_OUT_PIPE", rad=3)
label("CW_PIPE", "순환수 공급관 (지하)", (-80, -42, 2.5), "CW Supply Line")
label("CW_OUT_PIPE", "순환수 배수관 (지하)", (5, SY, 2.5), "CW Discharge Line")


def outfall(bm):
    add_bbox(bm, 20, 30, -80, -47, -5, -4.4)                                 # floor
    for x0, x1 in ((20, 21), (29, 30)):
        add_bbox(bm, x0, x1, -80, -47, -5, 0.6)
    add_bbox(bm, 20, 30, -48, -47, -5, 0.6)                                  # seal pit end wall
    add_bbox(bm, 21, 29, -53, -52.4, -2.0, 0.6)                              # weir
simple("OUTFALL_STRUCT", M['concrete'], C_C, outfall, eq="OUTFALL")
simple("OUTFALL_WATER", M['warm_water'], C_C,
       lambda bm: add_bbox(bm, 21, 29, -80, -48, -4.4, -1.3), eq="OUTFALL", role="warm_water")


def plume(bm):
    ret = bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((25, -98, SEA_Z + 0.04)) @ Matrix.Diagonal((16, 22, 1, 1)),
                        verts=ret['verts'])
simple("WARM_PLUME", M['plume'], C_C, plume, eq="OUTFALL", role="plume")
label("OUTFALL", "방수로 (온배수 방류)", (25, -70, 5), "Outfall / Discharge")

# ================================================================= piping ===
# main steam: HRSG SH outlets -> Main Steam Header -> ST
HDR_X, HDR_Z = -48.0, 31.0
pipe("MAIN_STEAM_HEADER", [(HDR_X, 58, HDR_Z), (HDR_X, -1, HDR_Z), (-60, -1, HDR_Z), (-60, -1, 18),
                           (-60, -15, 18), (-60, -15, 21)], 0.75, M['p_steam'], C_P, eq="MSH", rad=2.0)
for k, Y in TRAINS:
    pipe(f"SH_OUTLET{k}", [(-42, Y, 24.0), (-42, Y, HDR_Z), (HDR_X, Y, HDR_Z)], 0.55, M['p_steam'], C_P,
         eq="MSH", rad=1.5)
    pipe(f"DRUM_TO_SH{k}", [(-34, Y, 28.3), (-34, Y, 29.6), (-40, Y, 29.6), (-40, Y, 24.0)], 0.4, M['p_steam'],
         C_P, eq=f"DRUM{k}", rad=1.0)
pipe("ST_INLET", [(-60, -15, 21), (-60, -15, 22), (-60, SY, 22), (-60, SY, 15.6)], 0.55, M['p_steam'], C_P,
     eq="ST", rad=1.0)
pipe("ST_CROSSOVER", [(-53.5, SY, 15.6), (-53.5, SY, 20.5), (-44, SY, 20.5), (-44, SY, 17.1)], 0.85, M['st_casing'],
     C_P, eq="ST", rad=2.0)


def racks(bm):
    for y in (45, 40, 15, 10, -1):
        for x in (HDR_X,):
            add_bbox(bm, x - 0.3, x + 0.3, y - 0.3, y + 0.3, 0, HDR_Z - 0.8)
            add_bbox(bm, x - 1.5, x + 1.5, y - 0.25, y + 0.25, HDR_Z - 1.0, HDR_Z - 0.75)
    add_bbox(bm, -60.3, -59.7, -1.3, -0.7, 0, HDR_Z - 0.8)
    for y in (-1, 8, 14, 40, 45):
        add_bbox(bm, -14.25, -13.75, y - 0.25, y + 0.25, 0, 0.6)
simple("PIPE_RACKS", M['frame'], C_P, racks, eq="MSH")
label("MSH", "주증기 모관", (HDR_X, 8, HDR_Z + 3), "Main Steam Header")

# condensate & feedwater
COND = [(-36, -27, -8.6), (-36, -31, -8.6), (-28, -31, -8.6), (-28, -32.4, -8.6)]
pipe("CONDENSATE_SUCTION", COND, 0.3, M['p_cond'], C_P, eq="CEP", rad=0.8)
COND2 = [(-28, -33, -3.6), (-28, -33, -2.5), (-23.5, -33, -2.5), (-23.5, -33, -8.8)]
pipe("CONDENSATE_DISCH", COND2, 0.3, M['p_cond'], C_P, eq="CEP", rad=0.8)
FW = [(-16.2, -33, -8.8), (-14, -33, -8.8), (-14, -33, 1.0), (-14, -2, 1.0)]
pipe("FEEDWATER_MAIN", FW + [(-14, 58, 1.0)], 0.35, M['p_fw'], C_P, eq="BFP", rad=1.0)
for k, Y in TRAINS:
    pipe(f"FEEDWATER_BR{k}", [(-14, Y, 1.0), (-14, Y, 2.6)], 0.3, M['p_fw'], C_P, eq="BFP", rad=0.3)
label("FW", "급수 배관", (-14, 6, 3.5), "Feedwater Line")

# fuel gas branches: FUEL_HEADER (x = -124) -> GT #1 / #2 combustor manifolds
for k, Y in TRAINS:
    pts = [(-124, Y - 8.5, 1.4), (-124, Y - 7, 1.4), (-77.5, Y - 7, 1.4), (-77.5, Y - 7, AX),
           (-77.5, Y - 3.3, AX)]
    pipe(f"FUEL_LINE{k}", pts, 0.22, M['p_fuel'], C_P, eq="FUEL", rad=1.0)

# ================================================================ extras ====
def tanks(bm):
    for (x, y, r, h) in ((45, 40, 6, 12), (45, 58, 6, 12), (62, 49, 4, 9)):
        add_tube(bm, (x, y, 0), (x, y, h), r, 40, 0)
        add_tube(bm, (x, y, h), (x, y, h + 0.6), r * 0.98, 40, 0, r2=r * 0.6)
simple("TANKS", M['tank'], C_SITE, tanks, eq="TANK")
label("TANK", "순수 저장탱크", (45, 49, 16), "Demineralized Water")


def admin(bm):
    add_bbox(bm, 35, 75, 100, 125, 0, 12, 0)
    add_bbox(bm, 34.5, 75.5, 99.5, 125.5, 12, 12.6, 1)
    add_bbox(bm, -40, -20, 100, 118, 0, 8, 0)
    add_bbox(bm, -40.5, -19.5, 99.5, 118.5, 8, 8.5, 1)
simple("BUILDINGS", [M['concrete'], M['roof']], C_SITE, admin, eq="ADMIN")
label("ADMIN", "중앙제어실 / 본관", (55, 112, 16), "Control Building")

# ===================================================== LNG receiving terminal ==
# East of the outfall along the coast: 2 full-containment tanks, 2 spheres, vaporizers,
# pipe rack -> unloading jetty -> LNG carrier (Moss type) moored alongside.
C_L = mkcol("CCPP_LNG_Terminal")
LDX = 100.0                               # whole terminal is drawn at x 70..232, then pushed east by LDX


def lsimple(name, mats, col, fn, eq=None, role=None):
    def shifted(bm):
        fn(bm)
        bmesh.ops.translate(bm, vec=(LDX, 0, 0), verts=bm.verts)
    return simple(name, mats, col, shifted, eq=eq, role=role)


def llabel(key, text, pos, sub=""):
    label(key, text, (pos[0] + LDX, pos[1], pos[2]), sub)

LM = dict(
    shell=mat("LNGShell", "#eef0f1", metal=0.1, rough=0.55),
    band=mat("LNGBand", "#c4302b", rough=0.55),
    sband=mat("SphereBand", "#4b6660", metal=0.2, rough=0.5),
    orv=mat("ORVPanel", "#9fc6cf", metal=0.4, rough=0.4),
    hull=mat("ShipHull", "#1f2326", metal=0.2, rough=0.6),
    deck=mat("ShipDeck", "#2e8b4a", rough=0.7),
    funnel=mat("ShipFunnelTop", "#1a1a1a", rough=0.6),
    antifoul=mat("ShipBottom", "#a8322d", rough=0.6),
    fband=mat("ShipFunnelBand", "#1f5fae", rough=0.5),
    lifeboat=mat("Lifeboat", "#ff7a1a", rough=0.5),
)


def add_dome(bm, c, R, rise, segs=48, rings=8, mi=0):
    """shallow spherical cap: base circle radius R at c, apex rise above it"""
    c = Vector(c)
    Rs = (R * R + rise * rise) / (2 * rise)                    # sphere radius through rim and apex
    a0 = asin(R / Rs)                                          # rim angle from the pole
    zc = c.z + rise - Rs
    rows = []
    for k in range(rings):
        a = a0 * (1 - k / rings)
        rows.append([bm.verts.new((c.x + Rs * sin(a) * cos(2 * pi * i / segs),
                                   c.y + Rs * sin(a) * sin(2 * pi * i / segs), zc + Rs * cos(a)))
                     for i in range(segs)])
    top = bm.verts.new((c.x, c.y, c.z + rise))
    for k in range(rings - 1):
        for i in range(segs):
            j = (i + 1) % segs
            f = bm.faces.new((rows[k][i], rows[k][j], rows[k + 1][j], rows[k + 1][i]))
            f.material_index, f.smooth = mi, True
    for i in range(segs):
        f = bm.faces.new((rows[-1][i], rows[-1][(i + 1) % segs], top))
        f.material_index, f.smooth = mi, True


def add_sphere(bm, c, r, mi=0, u=40, v=24):
    ret = bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=r)
    bmesh.ops.translate(bm, vec=Vector(c), verts=ret['verts'])
    _setmi(ret['verts'], mi, True)
    for f in _faces(ret['verts']):
        f.smooth = True


LNG_T = [(100.0, -28.0), (150.0, -28.0)]   # storage tanks (26 m clear gap between shells)
LNG_TR, LNG_TH = 12.0, 22.0
LNG_S = [(205.0, -14.0), (205.0, -40.0)]  # spheres
LNG_SR, LNG_SZ = 6.5, 11.0
RACK_Y, RACK_Z = -45.0, 5.0
SEND_Y, SEND_Z = RACK_Y + 1.0, RACK_Z + 2.5   # send-out gas collector on the rack top tier
JX = 178.0                                # jetty trestle axis
J0, DXJ = 102.0, JX - 102.0               # jetty / ship are drawn around x=102, then shifted by DXJ
SHIP_Y, SHIP_B, SHIP_D = -107.0, 11.0, 7.0  # centreline, half beam, deck height
SHIP_X0, SHIP_X1 = 40.0, 192.0              # transom / stem at deck (local, before the DXJ shift)
SHIP_KEEL, SHIP_RAKE, BOW_RISE = -6.0, 7.0, 2.5
SHIP_TANKS = (67.0, 89.0, 123.0, 145.0)    # Moss tank covers; manifold gap between #2 and #3
SHIP_COVER_R, SHIP_COVER_Z = 10.0, 3.5     # cover radius, skirt height above deck
SHIP_TRUNK_Y, SHIP_TRUNK_Z = 4.0, SHIP_D + 13.3
MANIFOLD_X = (101.0, 104.5, 108.0, 111.5)  # ship manifold = jetty loading arm positions
SHIP_LOGO_X = 134.0


def lng_yard(bm):
    add_bbox(bm, 70, 232, -57, -2, 0, 0.05, 0)                              # asphalt yard
    for x, y in LNG_T:
        add_bbox(bm, x - 15, x + 15, y - 15, y + 15, 0.05, 0.14, 1)
    for x, y in LNG_S:
        add_bbox(bm, x - 9, x + 9, y - 9, y + 9, 0.05, 0.14, 1)
    add_bbox(bm, 79, 113, -56, -46.5, 0.05, 0.14, 1)                         # vaporizer pad
    add_bbox(bm, 116, 144, -56, -46.5, 0.05, 0.14, 1)                       # BOG / process pad
    for x, y in LNG_T:                                                      # low bund curbs
        for s in ((x - 14.5, y - 14.5, x + 14.5, y - 14.2), (x - 14.5, y + 14.2, x + 14.5, y + 14.5),
                  (x - 14.5, y - 14.5, x - 14.2, y + 14.5), (x + 14.2, y - 14.5, x + 14.5, y + 14.5)):
            add_bbox(bm, s[0], s[2], s[1], s[3], 0.14, 0.9, 2)


lsimple("LNG_YARD", [M['road'], M['pad'], M['curb']], C_L, lng_yard, eq="site")


def lng_tanks(bm):
    for x, y in LNG_T:
        add_tube(bm, (x, y, 0.14), (x, y, LNG_TH), LNG_TR, 64, 0)                    # outer shell
        add_dome(bm, (x, y, LNG_TH), LNG_TR, 3.2, 64, 10, 0)                          # dome roof
        add_tube(bm, (x, y, LNG_TH * 0.7), (x, y, LNG_TH * 0.7 + 1.8), LNG_TR + 0.08, 64, 1)  # red band
        add_tube(bm, (x, y, LNG_TH - 0.5), (x, y, LNG_TH + 0.05), LNG_TR + 0.15, 64, 3)       # top stiffener
        add_tube(bm, (x, y, 0.14), (x, y, 1.0), LNG_TR + 0.4, 64, 4)                          # base ring
        # roof platform with pump columns and rail
        add_bbox(bm, x - 3, x + 3, y - 2.5, y + 2.5, LNG_TH + 3.0, LNG_TH + 3.25, 2)
        add_rail(bm, [(x - 3, y - 2.5), (x + 3, y - 2.5), (x + 3, y + 2.5), (x - 3, y + 2.5)], LNG_TH + 3.25, 3,
                 closed=True)
        for dx in (-1.5, 0, 1.5):
            add_tube(bm, (x + dx, y - 1, LNG_TH + 3.25), (x + dx, y - 1, LNG_TH + 4.6), 0.35, 12, 3)
        add_rail(bm, [(x + LNG_TR * cos(a), y + LNG_TR * sin(a)) for a in [pi * 0.15 + pi * 0.7 * i / 12
                                                                          for i in range(13)]],
                 LNG_TH, 3)
        # stair tower on the north side + walkway onto the roof
        add_stair_tower(bm, x - 2.7, y + LNG_TR + 1.2, LNG_TH, 5.4, 2.8, 5, 2, 3, 3.6)
        add_bbox(bm, x - 0.7, x + 0.7, y + 2.5, y + LNG_TR + 1.2, LNG_TH + 1.6, LNG_TH + 1.75, 2)
        # in/out pipes running down the south side to the rack
        for dx, r in ((-2.2, 0.45), (0.0, 0.55), (2.2, 0.35)):
            pts = [(x + dx, y - 1, LNG_TH + 3.25), (x + dx, y - LNG_TR - 1.2, LNG_TH + 1.0),
                   (x + dx, y - LNG_TR - 1.2, RACK_Z + 0.6), (x + dx, RACK_Y, RACK_Z + 0.6)]
            add_sweep(bm, fillet(pts, 1.2), r, 12, 6)


lsimple("LNG_TANKS", [LM['shell'], LM['band'], M['grating'], M['rail'], M['concrete'], M['steel_k'],
                     M['insulation']], C_L, lng_tanks, eq="LNG_TANK")
for i, (x, y) in enumerate(LNG_T):
    llabel(f"LNG_TANK{i + 1}", f"LNG 저장탱크 #{i + 1}", (x, y, LNG_TH + 8), "LNG Storage Tank")


def lng_spheres(bm):
    for x, y in LNG_S:
        add_sphere(bm, (x, y, LNG_SZ), LNG_SR, 0)
        add_tube(bm, (x, y, LNG_SZ - 0.5), (x, y, LNG_SZ + 0.5), LNG_SR + 0.06, 48, 1)   # equator band
        legs = []
        for i in range(8):
            a = 2 * pi * (i + 0.5) / 8
            p = (x + (LNG_SR - 0.15) * cos(a), y + (LNG_SR - 0.15) * sin(a))
            add_tube(bm, (*p, 0.14), (*p, LNG_SZ), 0.32, 10, 2)
            add_bbox(bm, p[0] - 0.6, p[0] + 0.6, p[1] - 0.6, p[1] + 0.6, 0.14, 0.6, 4)
            legs.append(p)
        for i in range(8):                                                   # X bracing between legs
            a, b = legs[i], legs[(i + 1) % 8]
            add_bar(bm, (*a, 1.0), (*b, LNG_SZ - 3.5), 0.12, 2)
            add_bar(bm, (*b, 1.0), (*a, LNG_SZ - 3.5), 0.12, 2)
        zt = LNG_SZ + LNG_SR
        add_tube(bm, (x, y, zt - 0.3), (x, y, zt + 0.1), 2.0, 24, 3)                     # top platform
        add_rail(bm, [(x + 2.0 * cos(2 * pi * i / 12), y + 2.0 * sin(2 * pi * i / 12)) for i in range(12)],
                 zt + 0.1, 3, closed=True)
        add_tube(bm, (x - 0.8, y, zt + 0.1), (x - 0.8, y, zt + 1.4), 0.3, 10, 2)            # relief valves
        add_tube(bm, (x + 0.8, y, zt + 0.1), (x + 0.8, y, zt + 1.0), 0.3, 10, 2)
        # stair tower on the east side + bridge to the top platform
        add_stair_tower(bm, x + LNG_SR + 1.0, y - 1.4, zt, 5.4, 2.8, 2, 3, 3, 3.4)
        add_bbox(bm, x + 1.8, x + LNG_SR + 1.0, y - 0.6, y + 0.6, zt - 0.08, zt + 0.05, 3)
        add_sweep(bm, fillet([(x - 0.5, y, LNG_SZ - LNG_SR), (x - 0.5, y, 2.5), (x - 9, y, 2.5),
                              (x - 9, y, RACK_Z + 0.6), (x - 9, RACK_Y + 1.5, RACK_Z + 0.6),
                              (JX + 2.5, RACK_Y + 1.5, RACK_Z + 0.6)], 1.0), 0.35, 12, 5)


lsimple("LNG_SPHERES", [LM['shell'], LM['sband'], M['steel_k'], M['grating'], M['concrete'], M['insulation']],
       C_L, lng_spheres, eq="LNG_SPHERE")
llabel("LNG_SPHERE", "구형 저장탱크", (205, -26, 22), "Spherical Gas Holder")


def lng_vaporizers(bm):
    for x in (83.5, 91.5, 99.5, 107.5):                                       # open rack vaporizers (ORV)
        add_bbox(bm, x - 3.2, x + 3.2, -55, -47.5, 0.14, 0.8, 1)                     # trough base
        for i in range(9):                                                   # panel fins
            xx = x - 2.6 + i * 0.65
            add_bbox(bm, xx - 0.08, xx + 0.08, -54.4, -48.1, 0.8, 6.0, 0)
        for y in (-54.6, -47.9):
            for xx in (x - 3.0, x + 3.0):
                add_bbox(bm, xx - 0.15, xx + 0.15, y - 0.15, y + 0.15, 0.8, 6.8, 2)
        add_tube(bm, (x - 3.0, -51.25, 6.4), (x + 3.0, -51.25, 6.4), 0.4, 12, 3)     # gas outlet header
        add_tube(bm, (x - 3.0, -54.7, 1.4), (x + 3.0, -54.7, 1.4), 0.32, 12, 3)      # LNG inlet header
        add_tube(bm, (x, -51.25, 6.4), (x, -51.25, SEND_Z), 0.3, 10, 4)
        add_sweep(bm, fillet([(x, -51.25, SEND_Z), (x, SEND_Y, SEND_Z)], 0.5), 0.3, 10, 4)
    # BOG compressor knock-out drums / recondenser cluster (vertical vessels)
    for x in (122.0, 126.0, 130.0, 134.0, 138.0):
        for y in (-53.5, -49.0):
            add_tube(bm, (x, y, 0.14), (x, y, 1.0), 1.6, 20, 1)
            add_tube(bm, (x, y, 1.0), (x, y, 9.0), 1.4, 24, 5)
            add_dome(bm, (x, y, 9.0), 1.4, 0.7, 24, 4, 5)
            add_tube(bm, (x, y, 9.7), (x, y, 10.4), 0.18, 8, 3)
    add_bbox(bm, 120, 140, -51.6, -50.9, 6.0, 6.15, 6)                          # walkway between rows
    add_rail(bm, [(120, -51.6), (140, -51.6)], 6.15, 2)
    add_rail(bm, [(120, -50.9), (140, -50.9)], 6.15, 2)
    for x in (122.0, 130.0, 138.0):
        add_sweep(bm, fillet([(x, -49.0, 8.0), (x, -47.0, 8.0), (x, RACK_Y, RACK_Z + 1.4)], 0.8), 0.28, 10, 3)


lsimple("LNG_VAPORIZERS", [LM['orv'], M['concrete'], M['steel_k'], M['insulation'], M['p_fuel'], LM['shell'],
                          M['grating']], C_L, lng_vaporizers, eq="LNG_VAP")
llabel("LNG_VAP", "LNG 기화기 (ORV)", (95, -51, 10), "Open Rack Vaporizer")
llabel("LNG_BOG", "BOG 처리설비", (130, -51, 13), "Boil-off Gas Drums")


def lng_piperack(bm):
    xs = linspace(78, 200, 21)
    for x in xs:                                                             # E-W rack along y = RACK_Y
        for y in (RACK_Y - 1.5, RACK_Y + 1.5):
            add_bar(bm, (x, y, 0.1), (x, y, RACK_Z + 2.4), 0.3, 0)
        add_bar(bm, (x, RACK_Y - 1.7, RACK_Z), (x, RACK_Y + 1.7, RACK_Z), 0.3, 0)
        add_bar(bm, (x, RACK_Y - 1.7, RACK_Z + 2.0), (x, RACK_Y + 1.7, RACK_Z + 2.0), 0.25, 0)
    for y in (RACK_Y - 1.5, RACK_Y + 1.5):
        add_bar(bm, (xs[0], y, RACK_Z), (xs[-1], y, RACK_Z), 0.26, 0)
    ys = linspace(RACK_Y - 1.5, -60.5, 4)                                    # N-S leg down to the jetty
    for y in ys[1:]:
        for x in (JX - 1.6, JX + 1.6):
            add_bar(bm, (x, y, 0.1), (x, y, RACK_Z + 0.3), 0.3, 0)
        add_bar(bm, (JX - 1.8, y, RACK_Z), (JX + 1.8, y, RACK_Z), 0.3, 0)
    # pipes to the jetty: unloading lines (insulated), vapour return / service (green)
    run = [(-1.0, 0.6, 1), (0.0, 0.45, 1), (1.0, 0.35, 3), (-0.3, 0.3, 3)]
    for dy, r, mi in run:
        z = RACK_Z + 0.3 + r
        pts = [(80, RACK_Y + dy, z), (JX + dy, RACK_Y + dy, z), (JX + dy, -60.5, z), (JX + dy, -62, 2.2 + r),
               (JX + dy, -85, 2.2 + r)]
        add_sweep(bm, fillet(pts, 2.5), r, 14, mi)
    # send-out gas collector (yellow) on the top tier over the vaporizers; FUEL_SUPPLY takes it to the plant
    add_tube(bm, (80, SEND_Y, SEND_Z), (112, SEND_Y, SEND_Z), 0.35, 12, 2)


lsimple("LNG_PIPERACK", [M['steel_k'], M['insulation'], M['p_fuel'], M['p_service']], C_L, lng_piperack,
       eq="LNG_RACK")


def lng_jetty(bm):
    add_bbox(bm, J0 - 3, J0 + 3, -86, -58, 0.6, 1.2, 0)                       # trestle deck
    for y in linspace(-84, -62, 5):
        for x in (J0 - 2.4, J0 + 2.4):
            add_tube(bm, (x, y, -12), (x, y, 0.6), 0.45, 10, 0)
    add_rail(bm, [(J0 - 3, -58), (J0 - 3, -86)], 1.2, 2)
    add_rail(bm, [(J0 + 3, -58), (J0 + 3, -86)], 1.2, 2)
    add_bbox(bm, 86, 118, -94, -86, 0.4, 1.4, 0)                             # unloading platform
    for x in linspace(88, 116, 5):
        for y in (-92.5, -87.5):
            add_tube(bm, (x, y, -12), (x, y, 0.4), 0.55, 10, 0)
    add_rail(bm, [(86, -86), (86, -94), (118, -94), (118, -86)], 1.4, 2)
    for x in (66.0, 78.0, 126.0, 138.0):                                     # mooring / breasting dolphins
        add_bbox(bm, x - 2.5, x + 2.5, -93.5, -88.5, -3, 1.6, 0)
        add_tube(bm, (x, -94.2, -1.5), (x, -94.2, 1.0), 0.9, 12, 4)             # fender
        add_tube(bm, (x, -90.5, 1.6), (x, -90.5, 2.4), 0.35, 10, 3)             # bollard
        xe = 86 if x < J0 else 118
        add_bbox(bm, min(x, xe) + (2.5 if x < J0 else 0), max(x, xe) - (0 if x < J0 else 2.5),
                 -91.5, -90.5, 1.2, 1.35, 1)                                    # catwalk
    # loading arms (riser + inner boom + outer arm down to the ship manifold)
    for x in MANIFOLD_X:
        y0 = -91.0
        add_tube(bm, (x, y0, 1.4), (x, y0, 11.0), 0.45, 12, 5)
        add_tube(bm, (x, y0, 11.0), (x, y0 - 4.5, 16.0), 0.3, 10, 6)
        add_tube(bm, (x, y0 - 4.5, 16.0), (x, -98.5, SHIP_D + 2.2), 0.28, 10, 6)
        add_bbox(bm, x - 0.5, x + 0.5, y0 + 0.2, y0 + 1.6, 10.2, 11.6, 3)     # counterweight
    add_stair_tower(bm, 88, -93.5, 6.0, 5.4, 2.8, 3, 1, 2, 3.0)               # gangway tower
    add_platform(bm, 88, 93.4, -93.5, -90.7, 6.0, 1, 2, "sw")
    bmesh.ops.translate(bm, vec=(DXJ, 0, 0), verts=bm.verts)


lsimple("LNG_JETTY_STRUCT", [M['concrete'], M['grating'], M['rail'], M['steel_k'], M['rock'], M['steel'],
                            LM['shell']], C_L, lng_jetty, eq="LNG_JETTY")
llabel("LNG_JETTY", "LNG 하역부두", (JX, -90, 19), "Unloading Jetty / Loading Arms")


def ship_hw(u, low=False):
    """half beam at length fraction u (0 stern .. 1 stem); low=True for the finer underwater lines"""
    f = 0.86 + 0.14 * u / 0.04 if u < 0.04 else 1.0
    t0 = 0.70 if low else 0.80
    if u > t0:
        f *= max(0.0, 1 - ((u - t0) / (1 - t0)) ** 2) ** 0.5
    return SHIP_B * max(f, 0.012)


def ship_deck_z(u):
    """main deck height incl. the sheer rising to the forecastle"""
    return SHIP_D + BOW_RISE * max(0.0, (u - 0.8) / 0.2) ** 1.6


def ship_xend(z):
    """stem x at height z (raked stem)"""
    zt = SHIP_D + BOW_RISE
    return SHIP_X1 - SHIP_RAKE * (zt - z) / (zt - SHIP_KEEL)


def ship_u(x, z=SHIP_D):
    return (x - SHIP_X0) / (ship_xend(z) - SHIP_X0)


def ship_side(x):
    return ship_hw(min(1.0, max(0.0, ship_u(x))))


def add_ellipsoid(bm, c, r, mi=0, u=20, v=10):
    ret = bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(c)) @ Matrix.Diagonal((*r, 1)), verts=ret['verts'])
    _setmi(ret['verts'], mi, True)
    for f in _faces(ret['verts']):
        f.smooth = True


GLYPHS = {  # strokes in a unit cell (u right, v up)
    'L': [((0, 0), (0, 1)), ((0, 0), (0.85, 0))],
    'N': [((0, 0), (0, 1)), ((1, 0), (1, 1)), ((0, 1), (1, 0))],
    'G': [((1, 1), (0, 1)), ((0, 1), (0, 0)), ((0, 0), (1, 0)), ((1, 0), (1, 0.45)), ((1, 0.45), (0.5, 0.45))],
}


def lng_ship(bm):
    Y, D, B = SHIP_Y, SHIP_D, SHIP_B
    # ---- hull: rings along the length, raked stem, sheer, rounded bilge; red antifouling below z = 0.5
    prof = [(1.0, None, False), (1.0, 0.5, False), (1.0, -2.5, False), (0.96, -4.5, True), (0.8, -5.6, True),
            (0.45, SHIP_KEEL, True)]
    prof = prof + [(-w, z, lo) for (w, z, lo) in reversed(prof)]
    rings = []
    N = 76
    for i in range(N + 1):
        u = i / N
        ring = []
        for w, z, lo in prof:
            zz = ship_deck_z(u) if z is None else z
            x = SHIP_X0 + u * (ship_xend(zz) - SHIP_X0)
            ring.append(bm.verts.new((x, Y + w * ship_hw(u, lo), zz)))
        rings.append(ring)
    n = len(prof)
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(n - 1):
            f = bm.faces.new((a[k], a[k + 1], b[k + 1], b[k]))
            f.material_index = 0 if min(a[k].co.z, a[k + 1].co.z) >= 0.49 else 8
            f.smooth = 0 < k < n - 2
        f = bm.faces.new((a[0], b[0], b[-1], a[-1]))                            # main deck strip
        f.material_index = 1
    for r in (rings[0], rings[-1]):                                            # transom / stem caps
        f = bm.faces.new(r)
        f.material_index = 0
    # forecastle bulwark (u > 0.8) on both sides
    for side in (0, -1):
        prev = None
        for r in rings:
            v = r[side]
            u = (v.co.x - SHIP_X0) / (ship_xend(v.co.z) - SHIP_X0)
            if u < 0.8:
                continue
            top = bm.verts.new(v.co + Vector((0, 0, 1.3)))
            if prev:
                f = bm.faces.new((prev[0], v, top, prev[1]))
                f.material_index = 0
            prev = (v, top)
    add_ellipsoid(bm, (ship_xend(-4.0) - 2.5, Y, -4.0), (5.0, 1.6, 1.8), 8)    # bulbous bow
    # deck edge rails, side deck piping, bollards
    xs = linspace(SHIP_X0 + 0.5, SHIP_X0 + 0.8 * (SHIP_X1 - SHIP_X0) - 2, 40)
    for s in (-1, 1):
        add_rail(bm, [(x, Y + s * (ship_side(x) - 0.25)) for x in xs], D, 3)
        for z, r in ((D + 0.5, 0.28), (D + 1.1, 0.2)):
            add_tube(bm, (58, Y + s * (B - 1.6), z), (158, Y + s * (B - 1.6), z), r, 10, 3)
        for x in (41.5, 43.0, 58.5, 98.0, 114.0, 160.0, 163.0):
            add_tube(bm, (x, Y + s * (ship_side(x) - 0.9), D), (x, Y + s * (ship_side(x) - 0.9), D + 0.7), 0.25, 8, 4)
    # ---- Moss cargo tanks: skirt + hemispherical cover, dome turret, vent mast, ladder
    for cx in SHIP_TANKS:
        R, zc = SHIP_COVER_R, D + SHIP_COVER_Z
        top = zc + R
        add_tube(bm, (cx, Y, D), (cx, Y, zc), R, 56, 2)
        add_dome(bm, (cx, Y, zc), R, R, 56, 14, 2)
        add_tube(bm, (cx, Y, zc - 0.15), (cx, Y, zc + 0.15), R + 0.08, 56, 3)
        add_tube(bm, (cx, Y, D), (cx, Y, D + 0.4), R + 0.25, 56, 3)
        add_tube(bm, (cx, Y, top - 0.5), (cx, Y, top + 1.3), 2.2, 24, 3)              # dome turret
        add_tube(bm, (cx, Y, top + 1.3), (cx, Y, top + 1.5), 2.6, 24, 5)
        add_rail(bm, [(cx + 2.6 * cos(2 * pi * i / 12), Y + 2.6 * sin(2 * pi * i / 12)) for i in range(12)],
                 top + 1.5, 3, closed=True)
        add_tube(bm, (cx - 1.4, Y - 1.2, top + 1.5), (cx - 1.4, Y - 1.2, top + 8.0), 0.2, 10, 3)   # vent mast
        add_tube(bm, (cx - 1.4, Y - 1.2, top + 8.0), (cx - 1.4, Y - 1.2, top + 8.6), 0.35, 10, 4)
        for dx in (-0.8, 0.8):                                                   # liquid / vapour lines to trunk
            add_sweep(bm, fillet([(cx + dx, Y + 1.5, top + 1.5), (cx + dx, Y + 1.5, SHIP_TRUNK_Z + 0.5),
                                  (cx + dx, Y + SHIP_TRUNK_Y, SHIP_TRUNK_Z + 0.5)], 0.5), 0.18, 8, 3)
        # ladder up the starboard side of the cover (plane x = cx - 3)
        rr, xl = (R * R - 9) ** 0.5 + 0.3, cx - 3.0
        arc = [(Y - rr * cos(a), zc + rr * sin(a)) for a in [radians(5 * i) for i in range(17)]]
        arc = [(Y - R - 0.3, D)] + [(Y - R - 0.3, zc)] + arc
        for s in (-0.4, 0.4):
            for (y0, z0), (y1, z1) in zip(arc[:-1], arc[1:]):
                add_bar(bm, (xl + s, y0, z0), (xl + s, y1, z1), 0.08, 3)
        for (y0, z0) in arc[1::1]:
            add_bar(bm, (xl - 0.4, y0, z0), (xl + 0.4, y0, z0), 0.05, 3)
    # ---- trunk deck over the tank tops + A-frame supports
    tx0, tx1 = SHIP_TANKS[0] - 11, SHIP_TANKS[-1] + 11
    ty, tz = Y + SHIP_TRUNK_Y, SHIP_TRUNK_Z
    add_bbox(bm, tx0, tx1, ty - 1.1, ty + 1.1, tz - 0.15, tz, 5)
    add_rail(bm, [(tx0, ty - 1.1), (tx1, ty - 1.1)], tz, 3)
    add_rail(bm, [(tx0, ty + 1.1), (tx1, ty + 1.1)], tz, 3)
    add_tube(bm, (tx0, ty + 1.6, tz + 0.5), (tx1, ty + 1.6, tz + 0.5), 0.4, 12, 3)
    add_tube(bm, (tx0, ty + 2.4, tz + 0.4), (tx1, ty + 2.4, tz + 0.4), 0.28, 10, 3)
    gaps = [tx0] + [(a + b) / 2 for a, b in zip(SHIP_TANKS[:-1], SHIP_TANKS[1:])] + [tx1]
    for x in gaps:
        for s in (-1, 1):
            add_bar(bm, (x, ty + s * 4.5, D), (x, ty + s * 0.9, tz - 0.2), 0.35, 4)
        add_bar(bm, (x, ty - 2.7, (D + tz) / 2), (x, ty + 2.7, (D + tz) / 2), 0.25, 4)
        add_bar(bm, (x, ty - 1.2, tz - 0.25), (x, ty + 2.8, tz - 0.25), 0.3, 4)
    # ---- cargo manifold amidships (both sides) + hose crane
    for x in MANIFOLD_X:
        add_tube(bm, (x, Y - B + 0.6, D + 2.2), (x, Y + B - 0.6, D + 2.2), 0.3, 10, 3)
        for s in (-1, 1):
            add_tube(bm, (x, Y + s * (B - 0.6), D + 2.2), (x, Y + s * (B - 0.25), D + 2.2), 0.42, 12, 4)  # flange
        add_tube(bm, (x, Y, D), (x, Y, D + 2.2), 0.25, 8, 3)
    mx0, mx1 = MANIFOLD_X[0] - 1.5, MANIFOLD_X[-1] + 1.5
    for s in (-1, 1):
        add_platform(bm, mx0, mx1, *sorted((Y + s * 6.0, Y + s * (B - 0.4))), D + 1.2, 5, 3,
                     "n" if s > 0 else "s")
    add_tube(bm, ((mx0 + mx1) / 2, Y, D), ((mx0 + mx1) / 2, Y, D + 6.5), 0.5, 12, 2)            # hose crane
    add_bar(bm, ((mx0 + mx1) / 2, Y, D + 6.5), ((mx0 + mx1) / 2 + 2, Y + 9, D + 9.5), 0.35, 2)
    # ---- aft accommodation (5 decks) + bridge with wings + radar mast + funnel
    ax0, ax1, aw = 44.0, 56.0, 8.5
    add_bbox(bm, ax0, ax1, Y - aw, Y + aw, D, D + 14, 2)
    for i in range(1, 5):
        z = D + i * 2.8
        add_bbox(bm, ax0 - 0.2, ax1 + 0.25, Y - aw - 0.2, Y + aw + 0.2, z - 0.1, z + 0.12, 3)
    for i in range(5):
        z = D + i * 2.8 + 1.1
        add_bbox(bm, ax1, ax1 + 0.06, Y - aw + 0.8, Y + aw - 0.8, z, z + 1.0, 6)
        for s in (-1, 1):
            add_bbox(bm, ax0 + 0.8, ax1 - 0.8, Y + s * aw - 0.03, Y + s * aw + 0.03, z, z + 1.0, 6)
    add_bbox(bm, 47, ax1 + 0.5, Y - aw, Y + aw, D + 14, D + 16.8, 2)                          # wheelhouse
    for s in (-1, 1):                                                                       # bridge wings
        add_bbox(bm, 53, ax1 + 0.5, *sorted((Y + s * aw, Y + s * (B + 1.2))), D + 14.4, D + 16.8, 2)
        add_bbox(bm, 53.5, 55.5, *sorted((Y + s * aw, Y + s * (B + 1.0))), D + 13.6, D + 14.4, 3)
    add_bbox(bm, ax1 + 0.5, ax1 + 0.56, Y - B - 1.0, Y + B + 1.0, D + 15.0, D + 16.4, 6)     # bridge windows
    add_bbox(bm, 46.6, ax1 + 0.9, Y - B - 1.4, Y + B + 1.4, D + 16.8, D + 17.1, 3)
    add_rail(bm, [(46.6, Y - B - 1.4), (ax1 + 0.9, Y - B - 1.4), (ax1 + 0.9, Y + B + 1.4), (46.6, Y + B + 1.4)],
             D + 17.1, 3, closed=True)
    for dy in (-1.2, 1.2):                                                                  # radar mast
        add_bar(bm, (51.5, Y + dy, D + 17.1), (51.5, Y + dy * 0.4, D + 24), 0.22, 4)
    add_bar(bm, (51.5, Y - 3.5, D + 22.5), (51.5, Y + 3.5, D + 22.5), 0.15, 4)
    add_bbox(bm, 51.1, 51.9, Y - 2.6, Y + 2.6, D + 20.3, D + 20.6, 4)                         # radar scanners
    add_bbox(bm, 51.1, 51.9, Y - 2.0, Y + 2.0, D + 24.0, D + 24.3, 4)
    add_tube(bm, (51.5, Y, D + 24.3), (51.5, Y, D + 27), 0.08, 6, 4)
    add_bbox(bm, 44.4, 48.8, Y - 2.6, Y + 2.6, D + 14, D + 22, 2)                             # funnel
    add_bbox(bm, 44.35, 48.85, Y - 2.65, Y + 2.65, D + 18.6, D + 20.2, 9)
    add_bbox(bm, 44.3, 48.9, Y - 2.7, Y + 2.7, D + 21.5, D + 22.1, 7)
    for dy in (-1.0, 1.0):
        add_tube(bm, (46.2, Y + dy, D + 22.1), (46.2, Y + dy, D + 23.4), 0.4, 12, 4)
    for s in (-1, 1):                                                                       # lifeboats + davits
        add_ellipsoid(bm, (50, Y + s * (aw + 1.4), D + 6.4), (3.2, 1.1, 1.0), 10)
        add_bbox(bm, 47.5, 52.5, *sorted((Y + s * (aw + 0.9), Y + s * (aw + 1.9))), D + 7.3, D + 7.6, 2)
        for x in (47.5, 52.5):
            add_bar(bm, (x, Y + s * aw, D + 5.6), (x, Y + s * (aw + 1.4), D + 7.8), 0.2, 3)
        add_tube(bm, (57.0, Y + s * 9.4, D), (57.0, Y + s * 9.4, D + 4.5), 0.35, 10, 2)        # provision cranes
        add_bar(bm, (57.0, Y + s * 9.4, D + 4.5), (61.0, Y + s * 9.0, D + 7.0), 0.2, 2)
        add_tube(bm, (42.0, Y + s * 4.5, D + 0.8), (42.0, Y + s * 2.5, D + 0.8), 0.6, 12, 4)    # aft mooring winches
    # ---- forecastle: foremast, windlasses, mooring winches, anchors
    def dz(x):
        return ship_deck_z(min(1.0, ship_u(x)))
    fx = SHIP_X1 - 9
    add_tube(bm, (fx, Y, dz(fx)), (fx, Y, dz(fx) + 10), 0.3, 10, 3)
    add_tube(bm, (fx, Y, dz(fx) + 10), (fx, Y, dz(fx) + 10.6), 0.45, 10, 4)
    for s in (-1, 1):
        x = SHIP_X1 - 13
        add_bbox(bm, x - 1.0, x + 1.0, *sorted((Y + s * 2.0, Y + s * 4.2)), dz(x), dz(x) + 0.6, 4)
        add_tube(bm, (x, Y + s * 2.0, dz(x) + 1.0), (x, Y + s * 4.2, dz(x) + 1.0), 0.7, 14, 3)    # windlass
        add_tube(bm, (x + 1.0, Y + s * 3.1, dz(x) + 0.4), (x + 5.0, Y + s * (ship_side(x + 5) - 0.6),
                                                          dz(x + 5) + 0.3), 0.25, 8, 4)          # chain pipe
        for x2 in (164.0, 168.0):
            add_tube(bm, (x2, Y + s * 3.0, D + 0.9), (x2, Y + s * 5.4, D + 0.9), 0.65, 12, 4)    # mooring winches
        xa = SHIP_X1 - 9
        za = SHIP_D - 1.6
        wa = ship_hw(min(1.0, ship_u(xa, za)))
        add_tube(bm, (xa, Y + s * (wa - 0.4), za), (xa, Y + s * (wa + 0.12), za), 0.75, 14, 4)  # hawse pipe
    # ---- "LNG" on both sides, reading correctly from each side
    gw, gh, gap, th = 2.8, 4.0, 1.3, 0.55
    total = 3 * gw + 2 * gap
    for s, dirx in ((-1, 1), (1, -1)):
        yy = Y + s * (B + 0.05)
        for gi, ch in enumerate("LNG"):
            u0 = -total / 2 + gi * (gw + gap)
            for (a, b) in GLYPHS[ch]:
                p0 = Vector((SHIP_LOGO_X + dirx * (u0 + a[0] * gw), yy, 1.3 + a[1] * gh))
                p1 = Vector((SHIP_LOGO_X + dirx * (u0 + b[0] * gw), yy, 1.3 + b[1] * gh))
                d = (p1 - p0).normalized() * th / 2
                add_bar(bm, p0 - d, p1 + d, th, 2)
    bmesh.ops.translate(bm, vec=(DXJ, 0, 0), verts=bm.verts)


lsimple("LNG_SHIP", [LM['hull'], LM['deck'], LM['shell'], M['steel'], M['steel_d'], M['grating'], M['window'],
                     LM['funnel'], LM['antifoul'], LM['fband'], LM['lifeboat']], C_L, lng_ship, eq="LNG_SHIP")
llabel("LNG_SHIP", "LNG 운반선", (JX + 18, SHIP_Y, 26), "LNG Carrier (Moss type)")

# ======================================================== fuel gas supply ==
# LNG send-out collector -> sleepers along y = -9 -> fuel gas skid (east of the N-S road)
# -> pipe bridge over the E-W road -> main pipe rack (y = 12.2 slot) -> x = -124 -> GT branches
FSX0, FSX1, FSY = 36.0, 50.0, -9.0          # skid inlet (east) / outlet (west) on y = FSY
FZ, HZ, HY = 1.4, 6.45, 12.2                # sleeper height, rack tier height, rack slot
SEND_X = 80 + LDX                           # west end of the send-out collector
DROP_X = SEND_X - 5                         # supply drops off the LNG rack here
BRIDGE_X = 32.0
FUEL_SUPPLY = [(SEND_X + 2, SEND_Y, SEND_Z), (DROP_X, SEND_Y, SEND_Z), (DROP_X, SEND_Y, FZ), (DROP_X, FSY, FZ),
               (FSX1 + 0.5, FSY, FZ)]
FUEL_HEADER = [(FSX0 - 0.5, FSY, FZ), (BRIDGE_X, FSY, FZ), (BRIDGE_X, FSY, HZ), (BRIDGE_X, HY, HZ), (-126.5, HY, HZ),
               (-126.5, HY, FZ), (-126.5, 15, FZ), (-124, 15, FZ), (-124, 46.5, FZ)]
pipe("FUEL_SUPPLY", FUEL_SUPPLY, 0.35, M['p_fuel'], C_P, eq="FUEL", rad=1.2)
pipe("FUEL_HEADER", FUEL_HEADER, 0.3, M['p_fuel'], C_P, eq="FUEL", rad=1.0)


def fuel_skid(bm):
    x0, x1, y = FSX0, FSX1, FSY
    add_bbox(bm, x0 - 1, x1 + 1, y - 4, y + 4, 0, 0.4, 1)                               # skid base
    for yy in (y - 1.5, y + 1.5):                                                       # 2 parallel metering runs
        add_tube(bm, (x0 + 1, yy, FZ), (x1 - 1, yy, FZ), 0.35, 12, 0)
    for xx in (x0 + 1, x1 - 1):                                                         # inlet / outlet headers
        add_tube(bm, (xx, y - 1.9, FZ), (xx, y + 1.9, FZ), 0.4, 12, 0)
    add_tube(bm, (x1 - 1, y, FZ), (x1 + 0.6, y, FZ), 0.38, 12, 0)
    add_tube(bm, (x0 - 0.6, y, FZ), (x0 + 1, y, FZ), 0.34, 12, 0)
    for yy in (y - 1.5, y + 1.5):
        add_tube(bm, (x1 - 4, yy, 0.4), (x1 - 4, yy, 3.6), 0.85, 20, 2)                  # filter separators
        add_dome(bm, (x1 - 4, yy, 3.6), 0.85, 0.4, 20, 3, 2)
        add_bbox(bm, x0 + 6.4, x0 + 7.6, yy - 0.55, yy + 0.55, FZ - 0.5, FZ + 0.6, 3)    # ultrasonic meters
        add_tube(bm, (x0 + 3.5, yy, FZ), (x0 + 3.5, yy, FZ + 1.3), 0.15, 8, 0)          # pressure regulators
        add_bbox(bm, x0 + 3.1, x0 + 3.9, yy - 0.4, yy + 0.4, FZ + 1.3, FZ + 1.9, 3)
    for xx in (x0 - 0.5, x1 + 0.5):                                                     # canopy
        for yy in (y - 3.6, y + 3.6):
            add_bar(bm, (xx, yy, 0.4), (xx, yy, 4.8), 0.2, 1)
    add_bbox(bm, x0 - 1, x1 + 1, y - 4, y + 4, 4.8, 5.0, 4)


simple("FUEL_SKID", [M['p_fuel'], M['frame'], M['steel'], M['steel_d'], M['roof']], C_A, fuel_skid, eq="FUEL")
label("FUEL", "연료가스 공급설비", ((FSX0 + FSX1) / 2, FSY, 8), "Fuel Gas Skid")


def fuel_supports(bm):
    for x in range(int(FSX1) + 4, int(DROP_X) - 1, 8):                                  # sleepers along y = FSY
        add_bbox(bm, x - 0.3, x + 0.3, FSY - 1.0, FSY + 1.0, 0, FZ - 0.35, 1)
    for y in range(int(SEND_Y) + 4, int(FSY) - 1, 8):                                   # ... and along x = DROP_X
        add_bbox(bm, DROP_X - 1.0, DROP_X + 1.0, y - 0.3, y + 0.3, 0, FZ - 0.35, 1)
    for y in (FSY + 3.0, -0.8, 10.0):                                                   # pipe bridge over the road
        for dx in (-0.9, 0.9):
            add_bar(bm, (BRIDGE_X + dx, y, 0), (BRIDGE_X + dx, y, HZ - 0.3), 0.3, 0)
            add_bbox(bm, BRIDGE_X + dx - 0.4, BRIDGE_X + dx + 0.4, y - 0.4, y + 0.4, 0, 0.3, 1)
        add_bar(bm, (BRIDGE_X - 1.2, y, HZ - 0.45), (BRIDGE_X + 1.2, y, HZ - 0.45), 0.3, 0)
    for dx in (-0.9, 0.9):
        add_bar(bm, (BRIDGE_X + dx, -0.8, HZ - 0.45), (BRIDGE_X + dx, 10.0, HZ - 0.45), 0.25, 0)
        add_bar(bm, (BRIDGE_X + dx, -0.8, HZ - 2.5), (BRIDGE_X + dx, 10.0, HZ - 0.45), 0.12, 0)
    for x in (27.0, 21.0, 8.0, 2.0, -4.0):                                              # T-posts to the main rack
        add_bar(bm, (x, HY, 0), (x, HY, HZ - 0.3), 0.3, 0)
        add_bbox(bm, x - 0.4, x + 0.4, HY - 0.4, HY + 0.4, 0, 0.3, 1)
        add_bar(bm, (x, HY - 0.9, HZ - 0.45), (x, HY + 0.9, HZ - 0.45), 0.3, 0)
    add_bar(bm, (BRIDGE_X - 0.9, HY, HZ - 0.45), (27.0, HY, HZ - 0.45), 0.2, 0)


simple("FUEL_PIPERACK", [M['steel_k'], M['concrete']], C_P, fuel_supports, eq="FUEL")

# ============================================================== DETAIL =====
C_D = mkcol("CCPP_Detail")


def hall_detail(bm, x0, x1, y0, y1, z1, step, mi_m=0, mi_t=1):
    """curtain-wall mullions + roof trusses + purlins for a glass hall"""
    nx = max(1, round((x1 - x0) / step))
    ny = max(1, round((y1 - y0) / step))
    xs = linspace(x0, x1, nx * 2 + 1)
    ys = linspace(y0, y1, ny * 2 + 1)
    for z in linspace(0, z1, 5)[1:-1]:                                     # horizontal mullions
        for y in (y0, y1):
            add_bar(bm, (x0, y, z), (x1, y, z), 0.12, mi_m)
        for x in (x0, x1):
            add_bar(bm, (x, y0, z), (x, y1, z), 0.12, mi_m)
    for x in xs[1::2]:                                                    # vertical mullions
        for y in (y0, y1):
            add_bar(bm, (x, y, 0), (x, y, z1), 0.1, mi_m)
    for y in ys[1::2]:
        for x in (x0, x1):
            add_bar(bm, (x, y, 0), (x, y, z1), 0.1, mi_m)
    zb = z1 - 2.2                                                         # roof trusses across Y
    for x in xs[::2]:
        add_bar(bm, (x, y0, zb), (x, y1, zb), 0.22, mi_t)
        add_bar(bm, (x, y0, z1 - 0.2), (x, y1, z1 - 0.2), 0.22, mi_t)
        pts = linspace(y0, y1, max(4, int((y1 - y0) / 3)))
        for i, (ya, yb) in enumerate(zip(pts[:-1], pts[1:])):
            add_bar(bm, (x, ya, zb), (x, ya, z1 - 0.2), 0.1, mi_t)
            if i % 2 == 0:
                add_bar(bm, (x, ya, zb), (x, yb, z1 - 0.2), 0.1, mi_t)
            else:
                add_bar(bm, (x, ya, z1 - 0.2), (x, yb, zb), 0.1, mi_t)
    for y in linspace(y0, y1, max(3, int((y1 - y0) / 4))):                # purlins
        add_bar(bm, (x0, y, z1 - 0.05), (x1, y, z1 - 0.05), 0.12, mi_t)


simple("GT_HALL_DETAIL", [M['frame'], M['steel_k']], C_D,
       lambda bm: hall_detail(bm, HALL[0], HALL[1], HALL[2], HALL[3], HALL[5], 8.0), eq="gt_hall")
simple("STB_DETAIL", [M['frame'], M['steel_k']], C_D,
       lambda bm: hall_detail(bm, -70, -10, -38, -4, 26, 7.5), eq="st_hall")


def st_crane(bm):
    for y in (-37.0, -5.0):                                               # runway girders + brackets
        add_bar(bm, (-69.5, y, 21.0), (-10.5, y, 21.0), 0.5, 1)
        for x in linspace(-70, -10, 9):
            add_bar(bm, (x, y, 19.5), (x, y + (0.6 if y < -20 else -0.6), 20.8), 0.25, 1)
    for y in (-36.2, -5.8):                                               # end carriages
        add_bbox(bm, -20.5, -15.5, y - 0.6, y + 0.6, 21.25, 22.0, 0)
    for x in (-19.2, -16.8):                                              # bridge girders
        add_bbox(bm, x - 0.45, x + 0.45, -36.6, -5.4, 21.3, 22.9, 0)
    add_bbox(bm, -20.2, -15.8, -12.5, -8.5, 22.9, 24.0, 0)               # trolley
    add_tube(bm, (-18, -10.5, 22.9), (-18, -10.5, 17.0), 0.05, 6, 2)
    add_bbox(bm, -18.6, -17.4, -11.1, -9.9, 16.1, 17.0, 0)               # hook block
simple("ST_CRANE", [M['crane'], M['steel_k'], M['line']], C_D, st_crane, eq="st_hall")


def st_deck_equipment(bm):
    add_bbox(bm, -68, -62, -36.5, -31.5, DECK, DECK + 1.6, 0)             # lube oil console
    for x in (-66.8, -64.5):
        add_tube(bm, (x, -34, DECK + 1.6), (x, -34, DECK + 3.4), 0.7, 16, 1)
    add_bbox(bm, -61.8, -60.2, -36.0, -32.0, DECK, DECK + 1.2, 2)
    for x in linspace(-36, -14, 12):                                      # electrical cabinets
        add_bbox(bm, x - 0.85, x + 0.85, -37.4, -36.6, DECK, DECK + 2.2, 3)
        add_bbox(bm, x - 0.75, x + 0.75, -36.62, -36.58, DECK + 0.3, DECK + 2.0, 2)
    add_rail(bm, [(-51, -26), (-37, -26), (-37, -16), (-51, -16)], DECK, 4, closed=True)   # opening rail
    add_rail(bm, [(-70, -36), (-10, -36)], -0.0, 4)
simple("ST_DECK_EQUIP", [M['encl'], M['tank'], M['steel_d'], M['encl_rib'], M['rail']], C_D,
       st_deck_equipment, eq="ST")


def piperack(bm):
    y0, y1 = 9.3, 12.7
    xs = [x for x in range(-124, -9, 6)]
    for x in xs:
        for y in (y0, y1):
            add_bar(bm, (x, y, 0), (x, y, 9.3), 0.35, 0)
            add_bbox(bm, x - 0.4, x + 0.4, y - 0.4, y + 0.4, 0, 0.3, 6)
        for z in (6.0, 8.8):
            add_bar(bm, (x, y0 - 0.5, z), (x, y1 + 0.5, z), 0.3, 0)
        add_bar(bm, (x, y0, 4.2), (x, y1, 6.0), 0.12, 0)
    for z in (6.0, 8.8):
        for y in (y0, y1):
            add_bar(bm, (xs[0], y, z), (xs[-1], y, z), 0.26, 0)
    for i in range(0, len(xs) - 1, 3):                                    # longitudinal bracing
        for y in (y0, y1):
            add_bar(bm, (xs[i], y, 0.3), (xs[i + 1], y, 6.0), 0.14, 0)
    lines = [  # (y, tier z, radius, mi)
        (9.7, 6.0, 0.45, 1), (10.6, 6.0, 0.35, 2), (11.4, 6.0, 0.3, 3),   # y 12.2 slot: FUEL_HEADER
        (9.8, 8.8, 0.3, 5), (10.5, 8.8, 0.22, 1), (11.1, 8.8, 0.22, 3)]
    for y, z, r, mi in lines:
        add_tube(bm, (xs[0] - 1, y, z + 0.15 + r), (xs[-1] + 1, y, z + 0.15 + r), r, 14, mi)
    add_bbox(bm, xs[0], xs[-1], 11.6, 12.6, 8.95, 9.1, 7)                 # cable tray
simple("PIPERACK", [M["steel_k"], M["insulation"], M["p_green"], M['p_fw'], M['p_fuel'], M['p_service'],
                    M['concrete'], M['grating']], C_D, piperack, eq="RACK")
label("RACK", "파이프랙", (-70, 11, 12), "Pipe Rack")


def site(bm):
    # concrete pads (mi 0)
    for (x0, x1, y0, y1) in ((-121, -55, 13, 67), (-58, 2, 15, 66), (-140, -120, 18, 62),
                             (30, 72, 30, 96), (-40, -16, -52, -42), (-150, -136, -6, 6)):
        add_bbox(bm, x0, x1, y0, y1, 0, 0.1, 0)
    # curbs (mi 1)
    for y in (1.85, 8.15, 83.85, 90.15):
        add_bbox(bm, -210, 390, y - 0.15, y + 0.15, 0, 0.18, 1)
    for x in (10.85, 17.15):
        add_bbox(bm, x - 0.15, x + 0.15, -46, 150, 0, 0.18, 1)
    # lane markings (mi 2)
    for x in range(-206, 388, 8):
        add_bbox(bm, x, x + 4, 4.93, 5.07, 0.06, 0.075, 2)
        add_bbox(bm, x, x + 4, 86.93, 87.07, 0.06, 0.075, 2)
    for y in range(-44, 148, 8):
        add_bbox(bm, 13.93, 14.07, y, y + 4, 0.06, 0.075, 2)
    for y in linspace(2.5, 7.5, 6):                                       # crosswalks
        add_bbox(bm, 19, 23, y - 0.25, y + 0.25, 0.06, 0.08, 2)
        add_bbox(bm, 3, 7, y - 0.25, y + 0.25, 0.06, 0.08, 2)
    for x in linspace(11.5, 16.5, 6):
        add_bbox(bm, x - 0.25, x + 0.25, 10, 14, 0.06, 0.08, 2)
    # street lights (pole mi 3, lamp mi 4)
    def light(x, y, dx, dy):
        add_tube(bm, (x, y, 0), (x, y, 9), 0.12, 8, 3)
        add_bar(bm, (x, y, 9), (x + dx * 1.8, y + dy * 1.8, 9.2), 0.1, 3)
        add_bbox(bm, x + dx * 1.8 - 0.35, x + dx * 1.8 + 0.35, y + dy * 1.8 - 0.2, y + dy * 1.8 + 0.2, 8.9, 9.15, 4)
    for x in range(-200, 385, 30):
        light(x, 8.8, 0, -1)
        light(x, 83.2, 0, 1)
    for y in range(-40, 145, 30):
        light(18.0, y, -1, 0)
    # switchyard fence (mi 5)
    pts = [(-168, -56), (-138, -56), (-138, 68), (-168, 68), (-168, -56)]
    for a, b in zip(pts[:-1], pts[1:]):
        a, b = Vector((*a, 0)), Vector((*b, 0))
        n = int((b - a).length / 3)
        for i in range(n + 1):
            p = a.lerp(b, i / n)
            add_bar(bm, p, p + Vector((0, 0, 2.4)), 0.08, 5)
        for z in (0.2, 1.2, 2.3):
            add_bar(bm, a + Vector((0, 0, z)), b + Vector((0, 0, z)), 0.05, 5)
    # transformer firewalls (mi 0)
    for Y in (55.0, 25.0):
        for yy in (Y - 4.2, Y + 4.2):
            add_bbox(bm, -134.5, -125.5, yy - 0.2, yy + 0.2, 0, 7.0, 0)
        add_bbox(bm, -134.9, -134.5, Y - 4.4, Y + 4.4, 0, 7.0, 0)
    for xx in (-32.6, -23.4):
        add_bbox(bm, xx - 0.2, xx + 0.2, -51.5, -42.5, 0, 7.0, 0)
simple("SITE_DETAIL", [M['pad'], M['curb'], M['marking'], M['frame'], M['lamp'], M['fence']], C_D, site,
       eq="site")


def wtp(bm):
    x0, x1, y0, y1 = 30, 70, 64, 92
    for x in linspace(34, 66, 7):                                         # process tanks
        for y in (68.5, 74.5):
            add_tube(bm, (x, y, 0.1), (x, y, 4.8), 1.3, 24, 0)
            add_tube(bm, (x, y, 4.8), (x, y, 5.3), 1.3, 24, 0, r2=0.5)
    for x in linspace(35, 65, 9):                                         # filters / ion exchangers
        for y in (81, 86.5):
            add_tube(bm, (x, y, 0.1), (x, y, 3.4), 0.8, 18, 1)
            add_bbox(bm, x - 0.9, x + 0.9, y - 0.9, y + 0.9, 0.1, 0.35, 2)
    for y, z, r in ((71.5, 3.5, 0.18), (78.0, 2.6, 0.15), (83.8, 2.8, 0.15)):  # headers
        add_tube(bm, (33, y, z), (67, y, z), r, 10, 3)
    for x in linspace(34, 66, 7):
        add_tube(bm, (x, 70.0, 3.5), (x, 71.5, 3.5), 0.12, 8, 3)
    add_bbox(bm, 31, 39, 88.5, 91, 0.1, 1.4, 2)                           # pump skid
simple("WTP_EQUIP", [M['tank'], M['p_fw'], M["steel_d"], M["insulation"]], C_D, wtp, eq="WTP")
simple("WTP_GLASS", M['glass'], C_D, lambda bm: glass_box(bm, 30, 70, 64, 92, 0, 9), eq="WTP", role="glass")
simple("WTP_FRAME", [M['frame'], M['steel_k']], C_D,
       lambda bm: (steel_frame(bm, 30, 70, 64, 92, 0, 9, 8.0, 0.35, 0), hall_detail(bm, 30, 70, 64, 92, 9, 8.0)),
       eq="WTP")
label("WTP", "수처리동", (50, 78, 12), "Water Treatment")


def admin_windows(bm):
    for (x0, x1, y0, y1, h) in ((35, 75, 100, 125, 12), (-40, -20, 100, 118, 8)):
        for z in linspace(1.2, h - 2.4, max(2, int(h / 3.5))):
            for y in (y0 - 0.05, y1 + 0.05):
                add_bbox(bm, x0 + 0.8, x1 - 0.8, y - 0.06, y + 0.06, z, z + 1.6)
            for x in (x0 - 0.05, x1 + 0.05):
                add_bbox(bm, x - 0.06, x + 0.06, y0 + 0.8, y1 - 0.8, z, z + 1.6)
simple("BUILDING_WINDOWS", M['window'], C_D, admin_windows, eq="ADMIN")


def intake_rails(bm):
    add_rail(bm, [(IX0 + 0.3, IY0 + 9), (IX0 + 0.3, IY1 + 1.7), (IX1 - 0.3, IY1 + 1.7), (IX1 - 0.3, IY0 + 9)], 1.6, 0)
    add_rail(bm, [(IX0, IY0 + 9), (IX1, IY0 + 9)], 1.6, 0)
    add_rail(bm, [(20.2, -80), (20.2, -47.2), (29.8, -47.2), (29.8, -80)], 0.6, 0)
simple("WATERFRONT_RAILS", M['rail'], C_D, intake_rails, eq="INTAKE")

# ======================================================== flow paths =======
# Coordinates in Blender space; converted to three.js (x, z, -y) on export.
for k, Y in TRAINS:
    # air: both sides of filter house -> duct -> compressor annulus -> combustor
    for s, lane in ((1, "n"), (-1, "s")):
        flow(f"air{k}{lane}", "air", [(-95, Y + s * 10, 22), (-95, Y + s * 6.5, 22), (-97.5, Y + s * 1.5, 17),
                                      (-97.5, Y + s * 1.5, 9), (-97.8, Y, AX + 2.0 * s), (-96, Y, AX + 1.75 * s),
                                      (-80.5, Y, AX + 1.6 * s), (-79.5, Y, AX + 2.6 * s)], 1.2, event="air")
    # LNG send-out -> fuel gas skid -> pipe bridge -> main rack -> GT combustor
    flow(f"fuel{k}", "fuel", FUEL_SUPPLY + FUEL_HEADER[:-1] + [(-124, Y - 7, 1.4), (-77.5, Y - 7, 1.4),
                                                                (-77.5, Y - 7, AX), (-77.5, Y - 3.0, AX)], 1.0)
    for i, s in enumerate((-1, 0, 1)):
        flow(f"exh{k}_{i}", "exhaust",
             [(-76, Y, AX + 2.0), (-68, Y + s * 1.5, AX + 0.8 * s), (-58, Y + s * 2.2, AX + 1.6 * s),
              (-46, Y + s * 3.5, 12.75 + 7 * s), (-13, Y + s * 3.5, 12.75 + 7 * s), (-8, Y + s * 2, 12 + 3 * s),
              (-4 + s, Y, 16), (-4 + s, Y, 48), (-4 + s * 1.5, Y, 62)], 3.0)
    flow(f"hrsgw{k}", "hrsg_water",
         [(-14, Y, 2.6), (-18, Y, 3.6), (-18, Y, 22.6), (-26, Y, 22.6), (-26, Y, 3.6), (-34, Y, 3.6),
          (-34, Y, 25.7)], 1.0)
    flow(f"steam{k}", "steam",
         [(-34, Y, 28.3), (-34, Y, 29.6), (-40, Y, 29.6), (-40, Y, 4.0), (-42, Y, 4.0), (-42, Y, HDR_Z),
          (HDR_X, Y, HDR_Z), (HDR_X, -1, HDR_Z), (-60, -1, HDR_Z), (-60, -1, 18), (-60, -15, 18),
          (-60, -15, 22), (-60, SY, 22), (-60, SY, 15.6)], 1.5)
    flow(f"elec{k}", "elec", [(-106.5, Y, AX + 2.5), (-114.5, Y, AX), (-127, Y, AX), (-127, Y, 4.5),
                              (-130, Y, 6.6), (-150, Y, 20), (-205, Y, 20)], 0.8, event="elec_gt")

flow("st_steam", "steam_st", [(-60, SY, 15.6), (-60, SY, SAX + 1.0), (-54, SY, SAX + 1.0), (-53.5, SY, 16),
                               (-53.5, SY, 20.5), (-44, SY, 20.5), (-44, SY, 17.0), (-44, SY, SAX + 0.4)], 1.5)
for i, s in enumerate((-1, 1)):
    for j, dz in enumerate((-1.6, 1.6)):
        flow(f"st_lp{i}{j}", "steam_st", [(-44, SY, SAX), (-44 + s * 1.0, SY, SAX + dz),
                                          (-44 + s * 6.0, SY + 1.0 * dz, SAX + dz * 1.3),
                                          (-44 + s * 6.3, SY + 0.6 * dz, SAX - 4), (-44 + s * 4.5, SY + dz, 5.0)],
             1.0)
flow("elec3", "elec", [(-28, SY + 2.2, SAX), (-28, -36, SAX), (-28, -47, SAX), (-28, -47, 6.6), (-75, -47, 20),
                       (-150, -47, 20), (-205, -47, 20)], 0.8, event="elec_st")

# sea water
for tag, src in (("a", CW_A), ("b", CW_B)):
    x = src[0][0]
    flow(f"cw_in_{tag}", "cw_cold", [(x, IY0 - 12, -1.8), (x, IY0 + 2, -3.0), (x, IY0 + 10, -5.5),
                                     (x, -64, -7.0), (x, -64, 2.0)] + src[1:] + CW_COMMON[1:], 2.0)
for y in TUBE_ROWS[::2]:
    for z in TUBE_LEVELS[::2]:
        flow(f"cw_tube_{y:.1f}_{z:.1f}", "cw_tube", [(-56.6, SY, -3), (CX0, y, z), (CX1, y, z), (-31.4, SY, -3)], 0.0)
flow("cw_out", "cw_warm", CW_OUT + [(25, -53, -1.6), (25, -80, -1.5), (25, -92, -1.45)], 2.0)
for i, a in enumerate((-40, -15, 0, 15, 40)):
    r = radians(a)
    flow(f"plume{i}", "plume", [(25, -80, -1.45), (25 + sin(r) * 10, -80 - cos(r) * 10, -1.42),
                                (25 + sin(r) * 22, -80 - cos(r) * 30, -1.42)], 4.0)

# condensate & feedwater (closed loop)
flow("condensate", "condensate", [(-36, -24, -8.0)] + COND + [(-28, -33, -6.4), (-28, -33, -3.6)] + COND2[1:]
     + [(-20.5, -33, -8.8)], 0.8)
for k, Y in TRAINS:
    flow(f"feedwater{k}", "feedwater", [(-20.5, -33, -8.8)] + FW[:-1] + [(-14, Y, 1.0), (-14, Y, 2.6)], 1.0)

# ===================================================== HUD callout anchors ==
# Empties that the web HUD (and a compositor, if rendering video) can track.
C_HUD = mkcol("CCPP_HUD_Anchors")
CALLOUTS = []


def callout(key, pos):
    e = bpy.data.objects.new(f"CALLOUT_{key}", None)
    e.empty_display_type = 'SINGLE_ARROW'
    e.empty_display_size = 2.0
    e.location = pos
    C_HUD.objects.link(e)
    CALLOUTS.append(dict(id=key, pos=tuple(pos)))


callout("TIT", (-77.5, 25.0, AX + 3.4))             # combustor GT #2
callout("HEADER", (HDR_X, 25.0, HDR_Z + 0.9))      # header merge point (HRSG #2 branch)
callout("CW_IN", (-55.3, CY0 + 0.5, 3.1))          # condenser inlet waterbox
callout("CW_OUT", (-32.7, CY0 + 0.5, 3.1))         # condenser outlet waterbox

# 60 s @ 30 fps timeline (matches the web HUD frame counter)
sc.render.fps = 30
sc.frame_start = 0
sc.frame_end = 1800

# ============================================================ lights/cam ====
sun_d = bpy.data.lights.new("CCPP_Sun", 'SUN')
sun_d.energy = 4.0
sun = bpy.data.objects.new("CCPP_Sun", sun_d)
sun.rotation_euler = (radians(50), radians(10), radians(35))
sc.collection.objects.link(sun)
cam_d = bpy.data.cameras.new("CCPP_Cam")
cam_d.clip_end = 3000
cam_d.lens = 30
cam = bpy.data.objects.new("CCPP_Cam", cam_d)
cam.location = (120, -260, 150)
cam.rotation_euler = (radians(62), 0, radians(28))
sc.collection.objects.link(cam)
sc.camera = cam
if sc.world is None:
    w = bpy.data.worlds.new("CCPP_World")
    sc.world = w
try:
    sc.world.use_nodes = True
    bg = next(n for n in sc.world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs[0].default_value = (*srgb("#a9b8c8"), 1)
    bg.inputs[1].default_value = 0.8
except Exception as e:
    print("world:", e)


# ================================================================ export ====
def to3(p):
    return [round(p[0], 3), round(p[2], 3), round(-p[1], 3)]


data = dict(
    flows={k: dict(type=v['type'], event=v['event'], points=[to3(p) for p in v['points']]) for k, v in FLOWS.items()},
    labels=[dict(l, pos=to3(l['pos'])) for l in LABELS],
    callouts=[dict(c, pos=to3(c['pos'])) for c in CALLOUTS],
    condenser=dict(min=to3((CX0, CY1, CZ0)), max=to3((CX1, CY0, CZ1)),
                   hood=dict(min=to3((-50, SY + 4.5, 4)), max=to3((-38, SY - 4.5, DECK))),
                   tubeTop=round(TUBE_LEVELS[-1] + 0.6, 3), hotwellTop=round(CZ0 + 1.7, 3)),
    rotorRows={n: dict(center=[d['z'], -d['y']], rows=[[round(r[0], 3), round(r[1], 3), round(r[2], 3), r[3]]
                                                       for r in d['rows']]) for n, d in ROTOR_ROWS.items()},
    steam=dict(axisY=SAX, axisZ=-SY,
               hp=[[round(x, 3), 0.95, round(hp_r(x) - 0.3, 3)] for x in linspace(-63.8, -53.3, 12)],
               lpX=-44.0, lp=[[0.4, 1.2, 1.8]] + [[ST_LP[i], LP_HUB[i] + 0.1, LP_TIP[i] - 0.1] for i in range(5)]
                   + [[6.3, 1.0, 3.3]],
               exhaustY=4.0,
               glands=[to3(p) for p in ((-64.5, SY, SAX), (-52.75, SY, SAX), (-51.45, SY, SAX), (-36.55, SY, SAX))],
               vents=[to3(p) for p in ((-60, -15, 21.3), (-60, SY + 0.9, 19.6))]),
)
with open(os.path.join(ASSETS, "ccpp_data.json"), "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False)

glb = os.path.join(ASSETS, "ccpp.glb")
kw = dict(filepath=glb, export_format='GLB', use_active_scene=True, export_cameras=False,
          export_lights=False, export_extras=True, export_yup=True, export_apply=False)
try:
    bpy.ops.export_scene.gltf(**kw)
except TypeError as e:
    print("export retry:", e)
    kw.pop("use_active_scene", None)
    bpy.ops.export_scene.gltf(**kw)

blend = os.path.join(PROJECT, "blender", "ccpp.blend")
try:
    bpy.data.libraries.write(blend, {sc}, fake_user=True)
except Exception as e:
    print("blend write:", e)

nobj = len(sc.collection.all_objects)
print(f"CCPP built: {nobj} objects, {len(FLOWS)} flows, glb {os.path.getsize(glb) / 1e6:.2f} MB")
