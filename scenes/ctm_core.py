"""
ctm_core.py -- low level helpers for the Chongqing / Chaotianmen rainy-dusk scene.

Everything here is procedural: no image textures, no external assets.
Target: Blender 4.0 - 4.5 (Cycles, CPU, headless).

Author: Operit (for JeanWenzelCN)
"""

import bpy
import math
import random
from mathutils import Vector, Matrix


# --------------------------------------------------------------------- colour
def s2l(u):
    """sRGB (0..1) -> scene linear."""
    u = max(0.0, min(1.0, u))
    return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4


def C(r, g, b, m=1.0):
    """Perceptual sRGB triple -> linear tuple, optional brightness scale."""
    return (s2l(r) * m, s2l(g) * m, s2l(b) * m)


def sc(c, k):
    """Scale a colour tuple."""
    return (c[0] * k, c[1] * k, c[2] * k)


# ----------------------------------------------------------------- node utils
def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    return m, nt


def m_out(nt, x=1000):
    o = nt.nodes.new('ShaderNodeOutputMaterial')
    o.location = (x, 0)
    return o


def set_in(node, names, val):
    """Set the default value of the first matching input socket."""
    if isinstance(names, str):
        names = [names]
    for nm in names:
        if nm in node.inputs:
            try:
                node.inputs[nm].default_value = val
                return True
            except Exception:
                pass
    return False


def out_sock(node, names, idx=0):
    """Get an output socket by (several possible) names, falling back to index."""
    if isinstance(names, str):
        names = [names]
    for nm in names:
        if nm in node.outputs:
            return node.outputs[nm]
    return node.outputs[min(idx, len(node.outputs) - 1)]


def in_sock(node, names, idx=0):
    if isinstance(names, str):
        names = [names]
    for nm in names:
        if nm in node.inputs:
            return node.inputs[nm]
    return node.inputs[min(idx, len(node.inputs) - 1)]


def math_node(nt, op, a=None, b=None, c=None, clamp=False, loc=None):
    n = nt.nodes.new('ShaderNodeMath')
    n.operation = op
    n.use_clamp = clamp
    if loc:
        n.location = loc
    for i, v in enumerate((a, b, c)):
        if v is not None and not hasattr(v, 'is_linked'):
            try:
                n.inputs[i].default_value = v
            except Exception:
                pass
    return n


def principled(nt, base=(0.02, 0.02, 0.02), rough=0.5, metal=0.0,
               emit=None, estr=0.0, spec=0.5, ior=1.45, trans=0.0, loc=None):
    b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    if loc:
        b.location = loc
    set_in(b, 'Base Color', (base[0], base[1], base[2], 1.0))
    set_in(b, 'Roughness', rough)
    set_in(b, 'Metallic', metal)
    set_in(b, 'Specular IOR Level', spec)
    set_in(b, 'Specular', spec)
    try:
        set_in(b, 'IOR', ior)
    except Exception:
        pass
    if trans:
        set_in(b, ['Transmission Weight', 'Transmission'], trans)
    if emit is not None:
        set_in(b, ['Emission Color', 'Emission'], (emit[0], emit[1], emit[2], 1.0))
        set_in(b, 'Emission Strength', estr)
    return b


def emission_node(nt, color, strength):
    e = nt.nodes.new('ShaderNodeEmission')
    e.inputs['Color'].default_value = (color[0], color[1], color[2], 1.0)
    e.inputs['Strength'].default_value = strength
    return e


# ----------------------------------------------------------------- mesh utils
def mesh_obj(name, verts, faces, mat=None, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate(verbose=False)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    return ob


def box(name, sx, sy, sz, loc, rz=0.0, mat=None, base_at_bottom=True):
    """Axis aligned box built with *real world* dimensions in mesh space
    (so that procedural 'Object' texture coordinates stay in metres)."""
    hx, hy = sx * 0.5, sy * 0.5
    z0 = 0.0 if base_at_bottom else -sz * 0.5
    z1 = z0 + sz
    v = [(-hx, -hy, z0), (hx, -hy, z0), (hx, hy, z0), (-hx, hy, z0),
         (-hx, -hy, z1), (hx, -hy, z1), (hx, hy, z1), (-hx, hy, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
         (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = mesh_obj(name, v, f, mat)
    ob.location = loc
    if rz:
        ob.rotation_euler = (0.0, 0.0, rz)
    return ob


def cyl(name, r, h, loc, segs=12, mat=None, r_top=None, rot=None, smooth=True):
    """Cylinder / cone with base at z=0 in local space."""
    if r_top is None:
        r_top = r
    verts = []
    for i in range(segs):
        a = math.tau * i / segs
        verts.append((math.cos(a) * r, math.sin(a) * r, 0.0))
    for i in range(segs):
        a = math.tau * i / segs
        verts.append((math.cos(a) * r_top, math.sin(a) * r_top, h))
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((i, j, j + segs, i + segs))
    faces.append(tuple(range(segs - 1, -1, -1)))
    faces.append(tuple(range(segs, 2 * segs)))
    ob = mesh_obj(name, verts, faces, mat, smooth=smooth)
    ob.location = loc
    if rot is not None:
        ob.rotation_euler = rot
    return ob


def tent_roof(name, sx, sy, h, loc, mat=None, rz=0.0):
    """Simple ridge (tent) roof, base at z=0."""
    hx, hy = sx * 0.5, sy * 0.5
    v = [(-hx, -hy, 0), (hx, -hy, 0), (hx, hy, 0), (-hx, hy, 0),
         (-hx * 0.28, 0.0, h), (hx * 0.28, 0.0, h)]
    f = [(0, 1, 5, 4), (2, 3, 4, 5), (1, 2, 5), (3, 0, 4)]
    ob = mesh_obj(name, v, f, mat)
    ob.location = loc
    if rz:
        ob.rotation_euler = (0.0, 0.0, rz)
    return ob


def ellipse_tower(name, rx, ry, height, loc, rings=9, segs=20, taper=0.82,
                  bend_x=0.0, bend_y=0.0, mat=None, rz=0.0):
    """Tapered / gently bending oval tower. Real world size, local z 0..height."""
    verts = []
    for i in range(rings + 1):
        t = i / rings
        s = 1.0 + (taper - 1.0) * t
        z = t * height
        ox = bend_x * t * t
        oy = bend_y * t * t
        for j in range(segs):
            a = math.tau * j / segs
            verts.append((math.cos(a) * rx * s + ox,
                          math.sin(a) * ry * s + oy,
                          z))
    faces = []
    for i in range(rings):
        for j in range(segs):
            a = i * segs + j
            b = i * segs + (j + 1) % segs
            c = (i + 1) * segs + (j + 1) % segs
            d = (i + 1) * segs + j
            faces.append((a, b, c, d))
    faces.append(tuple(range(segs - 1, -1, -1)))
    faces.append(tuple((rings * segs + j) for j in range(segs)))
    ob = mesh_obj(name, verts, faces, mat, smooth=True)
    ob.location = loc
    if rz:
        ob.rotation_euler = (0.0, 0.0, rz)
    return ob


def cone_between(name, p0, p1, r0, r1, mat=None, segs=16):
    """Cone / cylinder running from p0 to p1 (real world size in mesh space)."""
    a = Vector(p0)
    b = Vector(p1)
    d = b - a
    length = max(1e-4, d.length)
    ob = cyl(name, r0, length, tuple(a), segs=segs, mat=mat, r_top=r1)
    ob.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    return ob


def curve_obj(name, splines, bevel, mat=None, res=2, loc=(0, 0, 0)):
    """Curve object made of POLY splines with a round bevel (cables, tubes)."""
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = bevel
    cu.bevel_resolution = res
    cu.use_fill_caps = True
    cu.resolution_u = 1
    for pts in splines:
        sp = cu.splines.new('POLY')
        sp.points.add(len(pts) - 1)
        for i, p in enumerate(pts):
            sp.points[i].co = (p[0], p[1], p[2], 1.0)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    if mat is not None:
        cu.materials.append(mat)
    return ob


def polygon_prism(name, poly, z_top, z_bot, mat=None):
    """Extrude a 2D polygon (list of (x,y)) between two heights."""
    pts = list(poly)
    area = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        area += (x1 * y2 - x2 * y1)
    if area < 0:
        pts.reverse()
    n = len(pts)
    verts = [(x, y, z_top) for x, y in pts] + [(x, y, z_bot) for x, y in pts]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, j + n, i + n))
    return mesh_obj(name, verts, faces, mat)


# ------------------------------------------------------------------- placement
def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def pt_seg_dist(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    l2 = vx * vx + vy * vy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, (wx * vx + wy * vy) / l2))
    dx = wx - t * vx
    dy = wy - t * vy
    return math.hypot(dx, dy)


def poly_edge_dist(x, y, poly):
    d = 1e9
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        dd = pt_seg_dist(x, y, ax, ay, bx, by)
        if dd < d:
            d = dd
    return d


def poly_y_range(poly, x):
    ys = []
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        if (ax - x) * (bx - x) <= 0 and abs(bx - ax) > 1e-6:
            t = (x - ax) / (bx - ax)
            ys.append(ay + t * (by - ay))
    if not ys:
        return (0.0, 0.0)
    return (min(ys), max(ys))


# ------------------------------------------------------------------- materials
def mat_simple(name, base, rough=0.5, metal=0.0, spec=0.5, emit=None, estr=0.0,
               ior=1.45):
    m, nt = new_mat(name)
    out = m_out(nt)
    b = principled(nt, base=base, rough=rough, metal=metal, spec=spec,
                   emit=emit, estr=estr, ior=ior)
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


def mat_emit(name, color, strength):
    m, nt = new_mat(name)
    out = m_out(nt)
    e = emission_node(nt, color, strength)
    nt.links.new(e.outputs[0], out.inputs[0])
    return m


def mat_facade(name, cell_w=2.9, floor_h=3.5, lit=0.42, strength=12.0,
               warm=(1.0, 0.62, 0.30), cool=(0.66, 0.82, 1.0),
               glass=(0.030, 0.034, 0.042), rough=0.22, metal=0.3,
               mortar=0.09, mullion=True):
    """Curtain-wall / window grid material, fully procedural.

    Uses object-space coordinates so every building shows a real window scale.
    Brick texture gives per-window randomness; normals mask out the roofs.
    """
    m, nt = new_mat(name)
    links = nt.links
    out = m_out(nt)
    b = principled(nt, base=glass, rough=rough, metal=metal)
    links.new(b.outputs[0], out.inputs[0])

    tc = nt.nodes.new('ShaderNodeTexCoord')
    tc.location = (-1400, 0)
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.location = (-1200, 0)
    set_in(mp, 'Scale', (1.0 / cell_w, 1.0 / cell_w, 1.0 / floor_h))
    links.new(tc.outputs['Object'], mp.inputs['Vector'])

    br = nt.nodes.new('ShaderNodeTexBrick')
    br.location = (-980, 0)
    try:
        br.offset = 0.0
    except Exception:
        pass
    set_in(br, 'Scale', 1.0)
    set_in(br, 'Brick Width', 1.0)
    set_in(br, 'Row Height', 1.0)
    set_in(br, 'Mortar Size', mortar)
    set_in(br, 'Mortar Smooth', 0.15)
    set_in(br, 'Bias', 0.0)
    set_in(br, 'Color1', (0.0, 0.0, 0.0, 1.0))
    set_in(br, 'Color2', (1.0, 1.0, 1.0, 1.0))
    set_in(br, 'Mortar', (0.0, 0.0, 0.0, 1.0))
    links.new(mp.outputs['Vector'], br.inputs['Vector'])

    sep = nt.nodes.new('ShaderNodeSeparateColor')
    sep.location = (-760, 0)
    links.new(out_sock(br, 'Color', 0), sep.inputs[0])
    rand = sep.outputs[0]

    # --- emission colour ramp: dark -> warm dim -> warm -> cool -> warm dim
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.location = (-520, 0)
    links.new(rand, ramp.inputs[0])
    cr = ramp.color_ramp
    cr.interpolation = 'CONSTANT'
    warm_l = C(*warm)
    cool_l = C(*cool)
    p1 = max(0.05, 1.0 - lit)
    e = cr.elements
    e[0].position = 0.0
    e[0].color = (0.0, 0.0, 0.0, 1.0)
    e[1].position = min(0.995, p1 + 0.30)
    e[1].color = (*sc(cool_l, 0.55), 1.0)
    for pos, c in ((p1, sc(warm_l, 0.45)),
                   (p1 + 0.04, sc(warm_l, 1.0)),
                   (p1 + 0.13, sc(cool_l, 1.0)),
                   (p1 + 0.20, sc(warm_l, 0.8))):
        if pos < 0.99:
            el = cr.elements.new(pos)
            el.color = (*c, 1.0)

    # --- masks
    inv_m = math_node(nt, 'SUBTRACT', 1.0, None, loc=(-520, -300))
    inv_m.use_clamp = True
    links.new(out_sock(br, 'Fac', 1), inv_m.inputs[1])

    geo = nt.nodes.new('ShaderNodeNewGeometry')
    geo.location = (-760, -320)
    sepxyz = nt.nodes.new('ShaderNodeSeparateXYZ')
    sepxyz.location = (-560, -420)
    links.new(geo.outputs['Normal'], sepxyz.inputs[0])
    absz = math_node(nt, 'ABSOLUTE', None, loc=(-380, -420))
    links.new(sepxyz.outputs[2], absz.inputs[0])
    roofm = math_node(nt, 'LESS_THAN', None, 0.55, loc=(-220, -420))
    links.new(absz.outputs[0], roofm.inputs[0])

    oi = nt.nodes.new('ShaderNodeObjectInfo')
    oi.location = (-760, -600)
    thr = math_node(nt, 'MULTIPLY_ADD', None, 0.34, 0.30, loc=(-380, -600))
    links.new(oi.outputs['Random'], thr.inputs[0])
    litm = math_node(nt, 'GREATER_THAN', None, None, loc=(-220, -600))
    links.new(rand, litm.inputs[0])
    links.new(thr.outputs[0], litm.inputs[1])

    mm = math_node(nt, 'MULTIPLY', None, None, loc=(-40, -420))
    links.new(inv_m.outputs[0], mm.inputs[0])
    links.new(roofm.outputs[0], mm.inputs[1])
    mm2 = math_node(nt, 'MULTIPLY', None, None, loc=(140, -520))
    links.new(mm.outputs[0], mm2.inputs[0])
    links.new(litm.outputs[0], mm2.inputs[1])

    vm = nt.nodes.new('ShaderNodeVectorMath')
    vm.operation = 'SCALE'
    vm.location = (340, -260)
    links.new(ramp.outputs['Color'], vm.inputs[0])
    links.new(mm2.outputs[0], vm.inputs[3])

    es = in_sock(b, ['Emission Color', 'Emission'])
    links.new(vm.outputs[0], es)
    set_in(b, 'Emission Strength', strength)
    return m


def mat_water(name, base=(0.006, 0.010, 0.016)):
    m, nt = new_mat(name)
    links = nt.links
    out = m_out(nt)
    b = principled(nt, base=base, rough=0.05, metal=0.0, spec=0.62, ior=1.33)
    links.new(b.outputs[0], out.inputs[0])

    tc = nt.nodes.new('ShaderNodeTexCoord')
    tc.location = (-1300, 0)

    # long swell (stretched across the river)
    mp1 = nt.nodes.new('ShaderNodeMapping')
    mp1.location = (-1100, 120)
    set_in(mp1, 'Scale', (1.0, 2.6, 1.0))
    links.new(tc.outputs['Object'], mp1.inputs['Vector'])
    n1 = nt.nodes.new('ShaderNodeTexNoise')
    n1.location = (-900, 120)
    set_in(n1, 'Scale', 0.028)
    set_in(n1, 'Detail', 6.0)
    set_in(n1, 'Roughness', 0.55)
    links.new(mp1.outputs['Vector'], n1.inputs['Vector'])
    bump1 = nt.nodes.new('ShaderNodeBump')
    bump1.location = (-660, 120)
    set_in(bump1, 'Strength', 0.16)
    set_in(bump1, 'Distance', 1.4)
    links.new(out_sock(n1, 'Fac', 0), bump1.inputs['Height'])

    # rain ripples
    n2 = nt.nodes.new('ShaderNodeTexNoise')
    n2.location = (-900, -180)
    set_in(n2, 'Scale', 1.15)
    set_in(n2, 'Detail', 2.0)
    set_in(n2, 'Roughness', 0.5)
    links.new(tc.outputs['Object'], n2.inputs['Vector'])
    bump2 = nt.nodes.new('ShaderNodeBump')
    bump2.location = (-660, -180)
    set_in(bump2, 'Strength', 0.22)
    set_in(bump2, 'Distance', 0.045)
    links.new(out_sock(n2, 'Fac', 0), bump2.inputs['Height'])
    links.new(bump1.outputs['Normal'], bump2.inputs['Normal'])
    links.new(bump2.outputs['Normal'], b.inputs['Normal'])

    # wetness / roughness variation
    n3 = nt.nodes.new('ShaderNodeTexNoise')
    n3.location = (-900, -480)
    set_in(n3, 'Scale', 0.055)
    set_in(n3, 'Detail', 3.0)
    links.new(tc.outputs['Object'], n3.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.location = (-660, -480)
    cr = ramp.color_ramp
    cr.elements[0].position = 0.35
    cr.elements[0].color = (0.02, 0.02, 0.02, 1.0)
    cr.elements[1].position = 0.72
    cr.elements[1].color = (0.22, 0.22, 0.22, 1.0)
    links.new(out_sock(n3, 'Fac', 0), ramp.inputs[0])
    links.new(ramp.outputs['Color'], b.inputs['Roughness'])
    return m


def mat_rain(name, strength=1.0):
    m, nt = new_mat(name)
    links = nt.links
    out = m_out(nt)
    attr = nt.nodes.new('ShaderNodeAttribute')
    attr.attribute_name = 'RainCol'
    try:
        attr.attribute_type = 'GEOMETRY'
    except Exception:
        pass
    vm = nt.nodes.new('ShaderNodeVectorMath')
    vm.operation = 'SCALE'
    links.new(out_sock(attr, 'Color', 0), vm.inputs[0])
    vm.inputs[3].default_value = strength
    e = nt.nodes.new('ShaderNodeEmission')
    links.new(vm.outputs[0], e.inputs['Color'])
    e.inputs['Strength'].default_value = 1.0
    links.new(e.outputs[0], out.inputs[0])
    return m


def mat_volume(name, color=(0.72, 0.78, 0.90), density=0.0006, anisotropy=0.55,
               noise_scale=0.0, noise_lo=0.3, noise_hi=1.0,
               z_fade=None, noise_detail=3.0):
    """Principled Volume; optional noise-modulated density and vertical fade.

    z_fade = (object_z_low, object_z_high) in local object space: density is
    full at z_low and fades to zero at z_high.
    """
    m, nt = new_mat(name)
    links = nt.links
    out = m_out(nt)
    pv = nt.nodes.new('ShaderNodeVolumePrincipled')
    pv.location = (500, 0)
    set_in(pv, 'Color', (color[0], color[1], color[2], 1.0))
    set_in(pv, 'Anisotropy', anisotropy)
    set_in(pv, 'Density', density)
    links.new(pv.outputs[0], out.inputs['Volume'])

    dens_socket = pv.inputs['Density']
    cur = None

    if noise_scale > 0.0:
        tc = nt.nodes.new('ShaderNodeTexCoord')
        tc.location = (-1200, 0)
        nz = nt.nodes.new('ShaderNodeTexNoise')
        nz.location = (-980, 0)
        set_in(nz, 'Scale', noise_scale)
        set_in(nz, 'Detail', noise_detail)
        set_in(nz, 'Roughness', 0.55)
        links.new(tc.outputs['Object'], nz.inputs['Vector'])
        mr = nt.nodes.new('ShaderNodeMapRange')
        mr.location = (-760, 0)
        set_in(mr, 'From Min', 0.38)
        set_in(mr, 'From Max', 0.68)
        set_in(mr, 'To Min', noise_lo)
        set_in(mr, 'To Max', noise_hi)
        try:
            mr.clamp = True
        except Exception:
            pass
        links.new(out_sock(nz, 'Fac', 0), mr.inputs[0])
        mul = math_node(nt, 'MULTIPLY', None, density, loc=(-520, 0))
        links.new(mr.outputs[0], mul.inputs[0])
        cur = mul.outputs[0]

    if z_fade is not None:
        zlo, zhi = z_fade
        tc2 = nt.nodes.new('ShaderNodeTexCoord')
        tc2.location = (-1200, -320)
        sx = nt.nodes.new('ShaderNodeSeparateXYZ')
        sx.location = (-980, -320)
        links.new(tc2.outputs['Object'], sx.inputs[0])
        mr2 = nt.nodes.new('ShaderNodeMapRange')
        mr2.location = (-760, -320)
        set_in(mr2, 'From Min', zlo)
        set_in(mr2, 'From Max', zhi)
        set_in(mr2, 'To Min', 1.0)
        set_in(mr2, 'To Max', 0.0)
        try:
            mr2.clamp = True
        except Exception:
            pass
        links.new(sx.outputs[2], mr2.inputs[0])
        mul2 = math_node(nt, 'MULTIPLY', None, None, loc=(-300, -200))
        if cur is not None:
            links.new(cur, mul2.inputs[0])
        else:
            mul2.inputs[0].default_value = density
        links.new(mr2.outputs[0], mul2.inputs[1])
        cur = mul2.outputs[0]

    if cur is not None:
        links.new(cur, dens_socket)
    return m
