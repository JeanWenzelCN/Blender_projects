"""
chaotianmen_rain.py
===================
Chongqing · Chaotianmen (朝天门) · rainy dusk · ~2 km around the confluence
of the Jialing (嘉陵江) and Yangtze (长江).

Fully procedural bpy scene (no textures, no external assets) built for
Blender 4.2 LTS  /  Cycles CPU  /  headless GitHub Actions rendering.

Scene contents
--------------
  * 朝天门广场 + 码头 (stepped plaza, docks, lamp posts, umbrella silhouettes)
  * 重庆来福士广场 Raffles City: 8 curved towers + 300 m "水晶连廊" (Crystal)
    skybridge with its cantilevered tip
  * 千厮门大桥 / 东水门大桥 : single-pylon cable-stayed twins
  * 朝天门长江大桥 : steel arch bridge far downstream
  * 洪崖洞 Hongyadong : 11 tiers of stilted golden houses on the Jialing cliff
  * 重庆大剧院 (angular glass shards, north bank)
  * 长江过江索道 cable car
  * 两江游 cruise boats, sampans, wakes
  * ~600 procedurally placed towers (brick-texture window grids, neon strips)
  * volumetric haze + low river mist, ~20k rain streaks, wet reflective water
  * neon signs ("朝天门", "重庆", "洪崖洞", "来福士", "两江游")
  * drone camera move: low over the water -> rise through fog -> crane up
    towards the Crystal, with handheld shake and a slow lens zoom.

Usage
-----
    blender -b -P scenes/chaotianmen_rain.py

Environment / CLI (`-- key=value`)
----------------------------------
    mode=still|anim|both     still_w / still_samples / anim_w / anim_samples
    frames / exposure / out / budget / preview

Author: Operit  (for JeanWenzelCN)
"""

import bpy
import math
import os
import sys
import time
import random
import traceback
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ctm_core as K
from ctm_core import (C, sc, box, cyl, mesh_obj, curve_obj, ellipse_tower,
                      tent_roof, polygon_prism, mat_facade, mat_water, mat_rain,
                      mat_volume, mat_emit, mat_simple, point_in_poly,
                      poly_edge_dist, poly_y_range)

T0 = time.time()


def LOG(*a):
    print("[CTM]", *a, flush=True)


# ============================================================================
#  CONFIG
# ============================================================================
def parse_cfg():
    cfg = dict(
        mode=os.environ.get('RENDER_MODE', 'both'),
        still_w=int(os.environ.get('STILL_W', '960')),
        still_samples=int(os.environ.get('STILL_SAMPLES', '40')),
        anim_w=int(os.environ.get('ANIM_W', '480')),
        anim_samples=int(os.environ.get('ANIM_SAMPLES', '16')),
        frames=int(os.environ.get('ANIM_FRAMES', '72')),
        exposure=float(os.environ.get('EXPOSURE', '0.0')),
        out=os.environ.get('OUT_DIR', 'render_out'),
        budget=int(os.environ.get('TIME_BUDGET_S', '4200')),
        preview=int(os.environ.get('PREVIEW', '0')),
        seed=int(os.environ.get('SEED', '20240719')),
        fog=float(os.environ.get('FOG_AMOUNT', '1.0')),
        rain=float(os.environ.get('RAIN_AMOUNT', '1.0')),
    )
    if '--' in sys.argv:
        for a in sys.argv[sys.argv.index('--') + 1:]:
            if '=' in a:
                k, v = a.split('=', 1)
                k = k.lstrip('-')
                if k in cfg:
                    try:
                        cfg[k] = type(cfg[k])(v)
                    except Exception:
                        cfg[k] = v
    if str(cfg['mode']) == 'preview':
        cfg['preview'] = 1
    if cfg['preview']:
        cfg['mode'] = 'still'
        cfg['still_w'] = 360
        cfg['still_samples'] = 10
        cfg['anim_w'] = 240
        cfg['anim_samples'] = 6
        cfg['frames'] = 4
    return cfg


CFG = parse_cfg()

# ============================================================================
#  WORLD LAYOUT  (metres, +X = east / downstream, +Y = north / Jialing side)
# ============================================================================
WATER_Z = 0.0
PEN_TOP = 16.0
NORTH_TOP = 14.0
SOUTH_TOP = 12.0

# Yuzhong peninsula (渝中半岛) : tip at ~x=345
PEN = [(-2400, 520), (-1500, 420), (-800, 330), (-350, 250), (0, 190),
       (170, 160), (300, 70), (345, 10), (300, -70), (170, -160), (0, -210),
       (-400, -310), (-800, -370), (-1400, -440), (-2400, -520)]

# 江北嘴 / Jiangbeizui (north bank of the Jialing)
NORTH = [(-2400, 560), (-1400, 500), (-700, 480), (-350, 460), (0, 480),
         (300, 530), (700, 650), (1500, 780), (2400, 900), (2400, 3200),
         (-2400, 3200)]

# 南岸 / Nan'an (south bank of the Yangtze)
SOUTH = [(-2400, -760), (-1400, -740), (-700, -720), (-300, -700), (100, -690),
         (500, -720), (1000, -800), (1800, -900), (2400, -980), (2400, -3400),
         (-2400, -3400)]

PEN_TIERS = [(-1150, -420, 40.0), (-1750, -1150, 66.0), (-2400, -1750, 96.0)]
NORTH_TIERS = [(-1500, -500, 38.0), (-2400, -1500, 62.0), (500, 1700, 40.0)]
SOUTH_TIERS = [(-1000, 300, 34.0), (300, 1400, 40.0), (-2400, -1000, 58.0)]

AVOID = [
    (-250, -215, 330, 235),     # Raffles City footprint
    (195, -125, 350, 130),      # Chaotianmen plaza
    (-575, 170, -350, 320),     # Hongyadong cliff
    (-440, 150, -330, 620),     # Qiansimen bridge approach
    (-330, -720, -190, -120),   # Dongshuimen bridge approach
    (-660, -215, -555, -130),   # cable-car station
    (380, 55, 470, 165),        # dock terminal
]


def z_pen(x, y):
    z = PEN_TOP
    for x0, x1, tz in PEN_TIERS:
        if x0 <= x <= x1:
            z = max(z, tz)
    return z


def z_north(x, y):
    z = NORTH_TOP
    for x0, x1, tz in NORTH_TIERS:
        if x0 <= x <= x1:
            z = max(z, tz)
    return z


def z_south(x, y):
    z = SOUTH_TOP
    for x0, x1, tz in SOUTH_TIERS:
        if x0 <= x <= x1:
            z = max(z, tz)
    return z


# ============================================================================
#  MATERIALS
# ============================================================================
def build_materials():
    M = {}

    M['water'] = mat_water('CTM_water')
    M['land'] = mat_simple('CTM_land', (0.020, 0.021, 0.025), rough=0.55)
    M['quay'] = mat_simple('CTM_quay', (0.045, 0.046, 0.050), rough=0.42)
    M['metal'] = mat_simple('CTM_metal', (0.030, 0.032, 0.038), rough=0.38, metal=0.85)
    M['deck'] = mat_simple('CTM_deck', (0.022, 0.022, 0.026), rough=0.28)
    M['hull'] = mat_simple('CTM_hull', (0.015, 0.016, 0.020), rough=0.35)
    M['roof'] = mat_simple('CTM_roof', (0.012, 0.012, 0.015), rough=0.6)
    M['wood'] = mat_simple('CTM_wood', (0.030, 0.020, 0.014), rough=0.55)
    M['hill'] = mat_simple('CTM_hill', (0.006, 0.008, 0.009), rough=0.95)
    M['cloth'] = mat_simple('CTM_cloth', (0.030, 0.032, 0.038), rough=0.65)

    # --- building facade variants ------------------------------------------
    M['facades'] = [
        mat_facade('CTM_fac_warm', cell_w=2.9, floor_h=3.5, lit=0.24, strength=1.6,
                   warm=(1.0, 0.60, 0.28), cool=(0.72, 0.84, 1.0)),
        mat_facade('CTM_fac_cool', cell_w=2.6, floor_h=3.8, lit=0.20, strength=1.5,
                   warm=(1.0, 0.68, 0.38), cool=(0.60, 0.80, 1.0), glass=(0.022, 0.028, 0.040)),
        mat_facade('CTM_fac_old', cell_w=3.4, floor_h=3.1, lit=0.32, strength=1.3,
                   warm=(1.0, 0.55, 0.22), cool=(0.85, 0.86, 0.80), glass=(0.018, 0.017, 0.016),
                   metal=0.05, rough=0.45),
        mat_facade('CTM_fac_office', cell_w=2.4, floor_h=4.0, lit=0.16, strength=1.7,
                   warm=(1.0, 0.74, 0.46), cool=(0.56, 0.78, 1.0), glass=(0.016, 0.020, 0.030),
                   metal=0.55, rough=0.14),
    ]

    # --- hero tower cladding (Raffles) -------------------------------------
    M['hero_tower'] = mat_facade('CTM_raffles_tower', cell_w=3.3, floor_h=4.1, lit=0.28,
                                 strength=1.3, warm=(0.92, 0.95, 1.0), cool=(1.0, 0.86, 0.62),
                                 glass=(0.020, 0.026, 0.038), rough=0.10, metal=0.72,
                                 mortar=0.14)

    # --- crystal skybridge glass (glowing warm interior) --------------------
    m, nt = K.new_mat('CTM_crystal')
    L = nt.links
    out = K.m_out(nt)
    b = K.principled(nt, base=(0.02, 0.024, 0.032), rough=0.07, metal=0.55)
    L.new(b.outputs[0], out.inputs[0])
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping')
    K.set_in(mp, 'Scale', (1.0 / 2.4, 1.0 / 2.4, 1.0 / 1.8))
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    br = nt.nodes.new('ShaderNodeTexBrick')
    br.offset = 0.0
    K.set_in(br, 'Scale', 1.0)
    K.set_in(br, 'Brick Width', 1.0)
    K.set_in(br, 'Row Height', 1.0)
    K.set_in(br, 'Mortar Size', 0.18)
    K.set_in(br, 'Color1', (1.0, 0.86, 0.66, 1.0))
    K.set_in(br, 'Color2', (0.55, 0.44, 0.30, 1.0))
    K.set_in(br, 'Mortar', (0.0, 0.0, 0.0, 1.0))
    L.new(mp.outputs['Vector'], br.inputs['Vector'])
    vm = nt.nodes.new('ShaderNodeVectorMath')
    vm.operation = 'SCALE'
    L.new(K.out_sock(br, 'Color', 0), vm.inputs[0])
    vm.inputs[3].default_value = 1.0
    L.new(vm.outputs[0], K.in_sock(b, ['Emission Color', 'Emission']))
    K.set_in(b, 'Emission Strength', 1.0)
    M['crystal'] = m

    # --- neon palette ------------------------------------------------------
    M['neon'] = [
        mat_emit('neon_cyan', C(0.30, 0.90, 1.0), 7.0),
        mat_emit('neon_magenta', C(1.0, 0.28, 0.72), 6.0),
        mat_emit('neon_red', C(1.0, 0.20, 0.14), 7.5),
        mat_emit('neon_amber', C(1.0, 0.66, 0.22), 6.5),
        mat_emit('neon_green', C(0.32, 1.0, 0.55), 5.5),
        mat_emit('neon_white', C(0.86, 0.92, 1.0), 5.0),
    ]
    M['lamp'] = mat_emit('lamp_warm', C(1.0, 0.74, 0.42), 10.0)
    M['lamp_cool'] = mat_emit('lamp_cool', C(0.82, 0.90, 1.0), 3.4)
    M['avlight'] = mat_emit('av_red', C(1.0, 0.12, 0.06), 13.0)
    M['trail_red'] = mat_emit('trail_red', C(1.0, 0.13, 0.06), 3.0)
    M['trail_white'] = mat_emit('trail_white', C(1.0, 0.86, 0.62), 3.0)
    M['foam'] = mat_simple('CTM_foam', (0.30, 0.34, 0.38), rough=0.5,
                           emit=C(0.6, 0.7, 0.8), estr=0.03)
    M['rain'] = mat_rain('CTM_rain', strength=1.0 if CFG['rain'] <= 1.0 else 1.4)
    return M


# ============================================================================
#  WORLD / SKY
# ============================================================================
def build_world(sc):
    w = bpy.data.worlds.new('CTM_dusk')
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    L = nt.links
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    L.new(bg.outputs[0], out.inputs['Surface'])
    bg.inputs['Strength'].default_value = 1.0

    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    L.new(tc.outputs['Generated'], sep.inputs[0])
    # -1..1  ->  0..1
    fmap = nt.nodes.new('ShaderNodeMath')
    fmap.operation = 'MULTIPLY_ADD'
    fmap.inputs[1].default_value = 0.5
    fmap.inputs[2].default_value = 0.5
    L.new(sep.outputs[2], fmap.inputs[0])

    ramp = nt.nodes.new('ShaderNodeValToRGB')
    L.new(fmap.outputs[0], ramp.inputs[0])
    cr = ramp.color_ramp
    cr.interpolation = 'EASE'
    stops = [
        (0.00, K.sc(C(0.06, 0.06, 0.08), 0.60)),
        (0.44, K.sc(C(0.10, 0.10, 0.13), 0.60)),
        (0.492, K.sc(C(0.60, 0.34, 0.22), 0.76)),
        (0.515, K.sc(C(0.85, 0.50, 0.28), 0.86)),
        (0.545, K.sc(C(0.42, 0.30, 0.42), 0.60)),
        (0.60, K.sc(C(0.15, 0.19, 0.36), 0.60)),
        (0.74, K.sc(C(0.045, 0.065, 0.16), 0.60)),
        (1.00, K.sc(C(0.012, 0.020, 0.055), 0.55)),
    ]
    cr.elements[0].position = stops[0][0]
    cr.elements[0].color = (*stops[0][1], 1.0)
    cr.elements[1].position = stops[-1][0]
    cr.elements[1].color = (*stops[-1][1], 1.0)
    for pos, col in stops[1:-1]:
        el = cr.elements.new(pos)
        el.color = (*col, 1.0)

    # --- clouds: dark patchy stratus lit from below by the city
    cmap = nt.nodes.new('ShaderNodeMapping')
    K.set_in(cmap, 'Scale', (2.4, 2.4, 7.0))
    L.new(tc.outputs['Generated'], cmap.inputs['Vector'])
    cn = nt.nodes.new('ShaderNodeTexNoise')
    K.set_in(cn, 'Scale', 1.0)
    K.set_in(cn, 'Detail', 5.0)
    K.set_in(cn, 'Roughness', 0.58)
    L.new(cmap.outputs['Vector'], cn.inputs['Vector'])
    cramp = nt.nodes.new('ShaderNodeValToRGB')
    L.new(K.out_sock(cn, 'Fac', 0), cramp.inputs[0])
    cc = cramp.color_ramp
    cc.elements[0].position = 0.42
    cc.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    cc.elements[1].position = 0.66
    cc.elements[1].color = (0.34, 0.34, 0.36, 1.0)

    mul = nt.nodes.new('ShaderNodeVectorMath')
    mul.operation = 'MULTIPLY'
    L.new(ramp.outputs['Color'], mul.inputs[0])
    L.new(cramp.outputs['Color'], mul.inputs[1])

    # --- warm sun-glow lobe low in the west
    sun_dir = Vector((0.93, -0.20, 0.10)).normalized()
    dot = nt.nodes.new('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    L.new(tc.outputs['Generated'], dot.inputs[0])
    dot.inputs[1].default_value = sun_dir
    dclamp = nt.nodes.new('ShaderNodeMath')
    dclamp.operation = 'MAXIMUM'
    dclamp.inputs[1].default_value = 0.0
    L.new(dot.outputs['Value'], dclamp.inputs[0])
    dpow = nt.nodes.new('ShaderNodeMath')
    dpow.operation = 'POWER'
    dpow.inputs[1].default_value = 12.0
    L.new(dclamp.outputs[0], dpow.inputs[0])
    gscale = nt.nodes.new('ShaderNodeVectorMath')
    gscale.operation = 'SCALE'
    gscale.inputs[0].default_value = C(1.0, 0.48, 0.22)
    L.new(dpow.outputs[0], gscale.inputs[3])
    add = nt.nodes.new('ShaderNodeVectorMath')
    add.operation = 'ADD'
    L.new(mul.outputs[0], add.inputs[0])
    L.new(gscale.outputs[0], add.inputs[1])
    L.new(add.outputs[0], bg.inputs['Color'])
    return w, sun_dir


# ============================================================================
#  TERRAIN + WATER
# ============================================================================
def build_ground(M):
    water = mesh_obj('WATER', [(-9000, -9000, WATER_Z), (9000, -9000, WATER_Z),
                              (9000, 9000, WATER_Z), (-9000, 9000, WATER_Z)],
                     [(0, 1, 2, 3)], mat=M['water'])
    water.location = (0, 0, WATER_Z)

    polygon_prism('PENINSULA', PEN, PEN_TOP, -8.0, mat=M['land'])
    polygon_prism('NORTH_BANK', NORTH, NORTH_TOP, -8.0, mat=M['land'])
    polygon_prism('SOUTH_BANK', SOUTH, SOUTH_TOP, -8.0, mat=M['land'])

    # hillside terraces
    for i, (x0, x1, tz) in enumerate(PEN_TIERS):
        y0, y1 = poly_y_range(PEN, x0 + 40)
        y0b, y1b = poly_y_range(PEN, x1 - 40)
        y0 = max(y0, y0b) + 30
        y1 = min(y1, y1b) - 30
        if y1 - y0 < 60.0:
            continue
        box('pen_tier%d' % i, x1 - x0, y1 - y0, tz + 6, ((x0 + x1) * 0.5, (y0 + y1) * 0.5, -6),
            mat=M['land'])
    for i, (x0, x1, tz) in enumerate(NORTH_TIERS):
        box('north_tier%d' % i, x1 - x0, 1300.0, tz + 6, ((x0 + x1) * 0.5, 1150.0, -6),
            mat=M['land'])
    for i, (x0, x1, tz) in enumerate(SOUTH_TIERS):
        box('south_tier%d' % i, x1 - x0, 1100.0, tz + 6, ((x0 + x1) * 0.5, -1250.0, -6),
            mat=M['land'])

    # quay walls / promenade edge along the peninsula
    for y_side in (1, -1):
        for x in range(-1200, 360, 120):
            yr0 = poly_y_range(PEN, x)
            yr1 = poly_y_range(PEN, x + 110)
            if y_side > 0:
                ya, yb = yr0[1], yr1[1]
            else:
                ya, yb = yr0[0], yr1[0]
            xa, xb = x, x + 110
            length = math.hypot(xb - xa, yb - ya)
            ang = math.atan2(yb - ya, xb - xa)
            box('quay', length, 16.0, 9.0, ((xa + xb) * 0.5, (ya + yb) * 0.5, PEN_TOP - 9.0),
                rz=ang, mat=M['quay'])

    # distant mountains (silhouettes in the fog)
    rnd = random.Random(11)
    for i in range(16):
        ang = math.tau * i / 16.0 + rnd.uniform(-0.1, 0.1)
        dist = rnd.uniform(2100, 3600)
        x = math.cos(ang) * dist
        y = math.sin(ang) * dist
        if x > 400 and abs(y) < 1100:
            continue
        if abs(x) < 700 and abs(y) < 700:
            continue
        h = rnd.uniform(260, 640)
        r = rnd.uniform(520, 1150)
        cyl('hill%d' % i, r, h, (x, y, -10), segs=8, mat=M['hill'],
            r_top=r * 0.18, rot=(0, 0, rnd.uniform(0, 1.0)))


# ============================================================================
#  RAFFLES CITY  (重庆来福士) + CRYSTAL SKYBRIDGE (水晶连廊)
# ============================================================================
def build_raffles(M):
    tower_mat = M['hero_tower']
    towers = [  # x, y, height, rx, ry, bend_y
        (-165, 88, 296, 17, 25, -10),
        (-25, 100, 332, 18, 26, -14),
        (100, 82, 356, 18, 26, -14),
        (215, 30, 322, 17, 24, -10),
        (-175, -88, 276, 17, 25, 10),
        (-35, -100, 310, 18, 26, 14),
        (90, -82, 338, 18, 26, 14),
        (205, -30, 300, 17, 24, 10),
    ]
    for i, (x, y, h, rx, ry, by) in enumerate(towers):
        ellipse_tower('RFT%d' % i, rx, ry, h, (x, y, PEN_TOP), rings=12, segs=24,
                      taper=0.80, bend_y=by, mat=tower_mat)
        # podium / base block
        box('RFT_pod%d' % i, rx * 2.6, ry * 2.4, 26.0, (x, y, PEN_TOP - 6.0), mat=M['facades'][3])
        # vertical LED strips on the 4 "corners"
        for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if sx:
                box('RFT_strip', 1.1, 1.1, h * 0.92, (x + sx * rx * 0.97, y, PEN_TOP + 4),
                    mat=M['lamp_cool'])
            else:
                box('RFT_strip', 1.1, 1.1, h * 0.92, (x, y + sy * ry * 0.97, PEN_TOP + 4),
                    mat=M['lamp_cool'])
        # crown ring + aviation light
        cyl('RFT_crown', rx * 0.86, 7.0, (x, y, PEN_TOP + h - 4.0), segs=24, mat=M['lamp_cool'])
        box('RFT_av', 2.4, 2.4, 2.4, (x, y, PEN_TOP + h + 5.0), mat=M['avlight'])

    # ---- the Crystal: curved 300 m tube resting on the north row ---------
    path = [(-205, 90, 244), (-140, 96, 247), (-25, 101, 251), (40, 96, 252),
            (100, 83, 252), (160, 61, 250), (215, 31, 246), (272, 13, 240),
            (330, 0, 234)]
    pl = [[(p[0], p[1], p[2]) for p in path]]
    curve_obj('CRYSTAL', pl, 12.0, mat=M['crystal'], res=6)
    # cantilevered tip
    K.cone_between('CRYSTAL_tip', Vector((330, 0, 234)), Vector((402, -10, 227)),
                   12.0, 1.2, mat=M['crystal'], segs=20)
    # mullion ribs along the tube (visual structure)
    for i in range(0, len(path) - 1):
        p0 = Vector(path[i])
        p1 = Vector(path[i + 1])
        seg = p1 - p0
        n = int(seg.length / 26.0) + 1
        for j in range(n):
            c = p0 + seg * (j / n)
            box('CRY_rib', 1.0, 1.0, 2.0, (c.x, c.y, c.z + 11.5), mat=M['metal'])


# ============================================================================
#  CITY BLOCKS
# ============================================================================
def add_building(M, rnd, x, y, w, d, zbase, h, tag='bld'):
    ob = box(tag, w, d, h + 10.0, (x, y, zbase - 10.0), rz=rnd.uniform(-0.06, 0.06),
             mat=rnd.choice(M['facades']))
    # occasional neon sign strip facing the confluence (+X)
    if h > 45 and rnd.random() < 0.20:
        nh = rnd.uniform(12.0, min(30.0, h * 0.35))
        nz = zbase + rnd.uniform(h * 0.30, max(h * 0.35, h - nh - 8.0))
        box(tag + '_neon', 0.6, rnd.uniform(1.4, 2.6), nh,
            (x + w * 0.5 + 0.5, y + rnd.uniform(-d * 0.3, d * 0.3), nz),
            mat=rnd.choice(M['neon']))
    # horizontal LED band
    if h > 90 and rnd.random() < 0.18:
        box(tag + '_band', 0.5, d * 0.9, 1.4,
            (x + w * 0.5 + 0.4, y, zbase + h * rnd.uniform(0.65, 0.9)),
            mat=rnd.choice(M['neon']))
    # antenna + aviation light on very tall ones
    if h > 160 and rnd.random() < 0.5:
        ah = rnd.uniform(12.0, 26.0)
        cyl(tag + '_ant', 0.4, ah, (x, y, zbase + h), segs=6, mat=M['metal'])
        box(tag + '_av', 1.8, 1.8, 1.8, (x, y, zbase + h + ah), mat=M['avlight'])
    return ob


def place_city(M, rnd, poly, zfun, count, xr, yr, hmin, hmax, avoid,
               shore=24.0, wmin=18.0, wmax=36.0, tag='bld'):
    placed = []
    tries = 0
    while len(placed) < count and tries < count * 60:
        tries += 1
        x = rnd.uniform(xr[0], xr[1])
        y = rnd.uniform(yr[0], yr[1])
        if not point_in_poly(x, y, poly):
            continue
        if poly_edge_dist(x, y, poly) < shore:
            continue
        bad = False
        for ax0, ay0, ax1, ay1 in avoid:
            if ax0 <= x <= ax1 and ay0 <= y <= ay1:
                bad = True
                break
        if bad:
            continue
        w = rnd.uniform(wmin, wmax)
        d = rnd.uniform(wmin, wmax)
        for px, py, pw, pd in placed:
            if abs(x - px) < (w + pw) * 0.52 and abs(y - py) < (d + pd) * 0.52:
                bad = True
                break
        if bad:
            continue
        h = rnd.uniform(hmin, hmax)
        zb = zfun(x, y)
        add_building(M, rnd, x, y, w, d, zb, h, tag)
        placed.append((x, y, w, d))
    return placed


def build_city(M):
    rnd = random.Random(CFG['seed'])

    # Yuzhong peninsula (behind Raffles)
    place_city(M, rnd, PEN, z_pen, 130, (-2200, 170), (-520, 330), 55, 210, AVOID,
               tag='pen_bld')
    # Jiangbeizui financial district (north bank)
    place_city(M, rnd, NORTH, z_north, 190, (-1500, 1700), (440, 1900), 70, 290, AVOID,
               shore=30, tag='north_bld')
    # Nan'an (south bank)
    place_city(M, rnd, SOUTH, z_south, 150, (-1500, 1700), (-1900, -680), 55, 230, AVOID,
               tag='south_bld')
    # far, cheap skyline filler
    place_city(M, rnd, NORTH, z_north, 120, (-2300, 2300), (1400, 3000), 60, 200, AVOID,
               shore=10, wmin=26, wmax=48, tag='far_bld')
    place_city(M, rnd, SOUTH, z_south, 120, (-2300, 2300), (-3000, -1700), 60, 200, AVOID,
               shore=10, wmin=26, wmax=48, tag='far_bld')
    place_city(M, rnd, PEN, z_pen, 60, (-2350, -1200), (-500, 420), 60, 180, AVOID,
               shore=20, wmin=24, wmax=44, tag='far_bld')
    LOG('city placed')


# ============================================================================
#  HONGYADONG  (洪崖洞)  -- 11 tiers of golden stilted houses
# ============================================================================
def build_hongyadong(M):
    rnd = random.Random(303)
    x0, x1 = -560.0, -360.0
    n_tiers = 11
    for i in range(n_tiers):
        y_front = 300.0 - i * 9.5
        z = 8.0 + i * 6.2
        ymid = y_front - 7.0
        n = 9
        for j in range(n):
            bx = x0 + (x1 - x0) * (j + rnd.uniform(-0.1, 0.1)) / n
            bw = rnd.uniform(17.0, 22.0)
            bh = rnd.uniform(7.5, 12.5)
            box('hyd_house', bw, 13.0, bh, (bx, ymid, z),
                rz=rnd.uniform(-0.03, 0.03), mat=M['facades'][2])
            tent_roof('hyd_roof', bw + 2.4, 16.0, rnd.uniform(2.6, 4.2),
                      (bx, ymid, z + bh), mat=M['roof'])
            # vertical warm lanterns
            if rnd.random() < 0.5:
                box('hyd_lan', 0.8, 0.8, 3.0, (bx + bw * 0.4, ymid + 7.2, z + bh * 0.4),
                    mat=M['neon'][3])
        # horizontal red lantern string along each tier
        for j in range(14):
            lx = x0 + (x1 - x0) * j / 13.0
            box('hyd_str', 1.3, 1.3, 1.3, (lx, y_front + 2.5, z + 6.5), mat=M['neon'][2])
    # vertical circulation towers
    for cx in (x0 + 30, (x0 + x1) * 0.5, x1 - 30):
        box('hyd_core', 9.0, 12.0, 78.0, (cx, 275.0, 8.0), mat=M['facades'][2])
        box('hyd_core_lit', 9.4, 1.0, 72.0, (cx, 281.5, 10.0), mat=M['lamp'])


# ============================================================================
#  BRIDGES
# ============================================================================
def light_trail(name, p0, p1, mat, w=1.3, h=0.45):
    v = Vector(p1) - Vector(p0)
    ang = math.atan2(v.y, v.x)
    box(name, v.length, w, h, (p0.x, p0.y, p0.z), rz=ang, mat=mat)


def cable_bridge(name, M, x, y0, y1, deck_z, width, pylon_y, pylon_h,
                 pylon_w=7.0, cables=11, traffic=True):
    # deck
    length = abs(y1 - y0)
    cy = (y0 + y1) * 0.5
    box(name + '_deck', width, length, 2.6, (x, cy, deck_z), mat=M['deck'])
    for s in (-1, 1):
        box(name + '_par', 0.9, length, 1.5, (x + s * (width * 0.5 - 0.4), cy, deck_z + 2.6),
            mat=M['metal'])
    # pylon: two curved legs meeting at the top (the "wind sail")
    span = pylon_w * 2.6
    legA = [(x - span * 0.5, pylon_y, deck_z - 22.0),
            (x - span * 0.46, pylon_y, deck_z + pylon_h * 0.55),
            (x - span * 0.20, pylon_y, deck_z + pylon_h * 0.88),
            (x + 0.6, pylon_y, deck_z + pylon_h)]
    legB = [(2 * x - p[0], p[1], p[2]) for p in legA]
    curve_obj(name + '_pylon', [legA, legB], pylon_w * 0.42, mat=M['metal'], res=3)
    # pylon light strip
    box(name + '_pyl_light', 1.2, 1.2, pylon_h * 0.8, (x, pylon_y, deck_z + 6.0),
        mat=M['lamp_cool'])
    # cables (fan)
    socks = []
    for i in range(cables):
        for s in (-1, 1):
            dy = 26.0 + i * (length * 0.42 / cables)
            if s > 0:
                ay = pylon_y + dy
            else:
                ay = pylon_y - dy
            if ay < min(y0, y1) or ay > max(y0, y1):
                continue
            top_z = deck_z + pylon_h * (0.96 - 0.02 * i)
            socks.append([(x, pylon_y, top_z), (x, ay, deck_z + 3.0)])
    if socks:
        curve_obj(name + '_cables', socks, 0.22, mat=M['metal'], res=1)
    # deck lamps
    for i in range(int(length / 42.0) + 1):
        ly = min(y0, y1) + i * 42.0
        for s in (-1, 1):
            box(name + '_dl', 1.0, 1.0, 1.0,
                (x + s * (width * 0.5 - 0.6), ly, deck_z + 4.2), mat=M['lamp'])
    # traffic light trails
    if traffic:
        for i in range(int(length / 110.0)):
            a = min(y0, y1) + i * 110.0
            b = a + 95.0
            light_trail(name + '_tr_w', Vector((x + width * 0.22, a, deck_z + 2.7)),
                        Vector((x + width * 0.22, b, deck_z + 2.7)), M['trail_white'])
            light_trail(name + '_tr_r', Vector((x - width * 0.22, b, deck_z + 2.7)),
                        Vector((x - width * 0.22, a, deck_z + 2.7)), M['trail_red'])


def build_bridges(M):
    # 千厮门大桥  (Jialing, north of the peninsula)
    cable_bridge('QSMB', M, x=-380.0, y0=-60.0, y1=620.0, deck_z=40.0, width=26.0,
                 pylon_y=455.0, pylon_h=126.0, cables=12)
    # 东水门大桥  (Yangtze, south-west)
    cable_bridge('DSMB', M, x=-268.0, y0=-120.0, y1=-820.0, deck_z=46.0, width=26.0,
                 pylon_y=-700.0, pylon_h=132.0, cables=12)
    # 朝天门长江大桥  (steel arch, far downstream)
    x = 1560.0
    y0, y1 = -900.0, 760.0
    deck_z = 76.0
    box('CTM_arch_deck', 30.0, y1 - y0, 3.2, (x, (y0 + y1) * 0.5, deck_z), mat=M['deck'])
    ribbons = []
    for s in (-1, 1):
        pts = []
        for i in range(41):
            t = i / 40.0
            y = y0 + 90 + t * (y1 - y0 - 180)
            hh = math.sin(math.pi * t) ** 1.4 * 96.0
            pts.append((x + s * 15.0, y, deck_z + 4.0 + hh))
        ribbons.append(pts)
    curve_obj('CTM_arch_rib', ribbons, 2.4, mat=M['metal'], res=3)
    hangers = []
    for i in range(1, 20):
        t = i / 20.0
        y = y0 + 90 + t * (y1 - y0 - 180)
        hh = math.sin(math.pi * t) ** 1.4 * 96.0
        for s in (-1, 1):
            hangers.append([(x + s * 15.0, y, deck_z + 4.0 + hh), (x + s * 15.0, y, deck_z + 3.5)])
    curve_obj('CTM_arch_hang', hangers, 0.3, mat=M['metal'], res=1)
    for i in range(30):
        ly = y0 + i * 55.0
        for s in (-1, 1):
            box('CTM_arch_lamp', 1.4, 1.4, 1.4, (x + s * 14.0, ly, deck_z + 5.0), mat=M['lamp'])
    light_trail('CTM_arch_tw', Vector((x + 6.0, y0, deck_z + 3.5)),
                Vector((x + 6.0, y1, deck_z + 3.5)), M['trail_white'], w=1.6)
    light_trail('CTM_arch_tr', Vector((x - 6.0, y1, deck_z + 3.5)),
                Vector((x - 6.0, y0, deck_z + 3.5)), M['trail_red'], w=1.6)
    LOG('bridges built')


# ============================================================================
#  CABLE CAR + BOATS
# ============================================================================
def build_cablecar(M):
    p0 = Vector((-618.0, -160.0, 86.0))
    p1 = Vector((-642.0, -700.0, 98.0))
    cables = []
    for s in (-1.0, 1.0):
        a = p0 + Vector((s * 5.0, 0, 0))
        b = p1 + Vector((s * 5.0, 0, 0))
        mid = (a + b) * 0.5 + Vector((0, 0, -16.0))
        cables.append([tuple(a), tuple(mid), tuple(b)])
    curve_obj('cable_car_cables', cables, 0.14, mat=M['metal'], res=1)
    # station boxes
    box('cc_station_s', 26.0, 30.0, 16.0, (-612.0, -168.0, 70.0), mat=M['facades'][3])
    box('cc_station_n', 26.0, 30.0, 14.0, (-640.0, -706.0, 84.0), mat=M['facades'][3])
    # cabin
    t = 0.4
    c = p0.lerp(p1, t) + Vector((0, 0, -11.0))
    box('cc_cabin', 9.0, 4.2, 4.0, (c.x, c.y, c.z), mat=M['metal'])
    box('cc_cabin_win', 8.4, 4.4, 1.6, (c.x, c.y, c.z + 1.4), mat=M['lamp'])
    box('cc_cabin_av', 1.0, 1.0, 1.0, (c.x, c.y, c.z + 4.5), mat=M['neon'][0])


def build_boat(M, name, x, y, length, heading, decks=3, lit_strength=None,
               sign=False):
    rz = heading
    ca, sa = math.cos(rz), math.sin(rz)

    def off(lx, ly):
        return (x + lx * ca - ly * sa, y + lx * sa + ly * ca)

    box(name + '_hull', length, length * 0.24, 4.2, (x, y, WATER_Z - 1.4), rz=rz, mat=M['hull'])
    for d in range(decks):
        dz = 2.8 + d * 3.4
        w = length * (0.80 - 0.10 * d)
        cx, cy = off(-length * 0.03 * d, 0)
        box(name + '_deck', w, length * 0.21, 3.2, (cx, cy, dz), rz=rz, mat=M['facades'][2])
        # LED edge
        for s in (-1, 1):
            ex, ey = off(-length * 0.03 * d, s * length * 0.105)
            box(name + '_edge', w, 0.5, 0.5, (ex, ey, dz + 3.2), rz=rz,
                mat=M['neon'][(d + (0 if s > 0 else 1)) % len(M['neon'])])
    # warm glow strip + mast
    cx, cy = off(0, 0)
    cyl(name + '_mast', 0.5, 12.0, (cx, cy, 2.8 + decks * 3.4), segs=8, mat=M['metal'])
    box(name + '_toplight', 1.6, 1.6, 1.6, (cx, cy, 2.8 + decks * 3.4 + 12.0), mat=M['neon'][0])
    # wake
    wx, wy = off(-length * 0.62, 0)
    box(name + '_wake', length * 0.9, length * 0.18, 0.15, (wx, wy, WATER_Z + 0.1),
        rz=rz, mat=M['foam'])
    wx2, wy2 = off(-length * 1.0, 0)
    box(name + '_wake2', length * 0.7, length * 0.30, 0.15, (wx2, wy2, WATER_Z + 0.1),
        rz=rz, mat=M['foam'])
    return off(0, 0)


def build_boats(M):
    build_boat(M, 'boat_a', 430.0, 300.0, 82.0, math.radians(196.0), decks=4)
    build_boat(M, 'boat_b', 180.0, 430.0, 60.0, math.radians(150.0), decks=3)
    build_boat(M, 'boat_c', -230.0, -470.0, 52.0, math.radians(20.0), decks=2)
    rnd = random.Random(77)
    for i in range(7):
        bx = rnd.uniform(-400, 1500)
        by = rnd.uniform(-600, 560)
        if abs(by) < 120 and bx < 500:
            continue
        L = rnd.uniform(18, 36)
        box('sampan', L, L * 0.3, 2.6, (bx, by, WATER_Z - 0.6), rz=rnd.uniform(0, 3.14),
            mat=M['hull'])
        box('sampan_l', L * 0.3, L * 0.32, 2.2, (bx, by, 2.0), mat=M['lamp'])


# ============================================================================
#  PLAZA / DOCKS
# ============================================================================
def build_plaza(M):
    rnd = random.Random(505)
    box('plaza', 175.0, 245.0, 2.2, (258.0, 0.0, 16.0), mat=M['quay'])
    # steps down to the dock
    steps = [(340.0, 14.0, 150.0), (362.0, 10.5, 150.0), (384.0, 7.6, 150.0)]
    for i, (sx, sz, sy) in enumerate(steps):
        box('plaza_step%d' % i, 22.0, sy, 3.0, (sx, 0.0, sz - 3.0), mat=M['quay'])
    box('dock', 86.0, 172.0, 1.6, (444.0, 0.0, 5.4), mat=M['quay'])

    # dock terminal building
    box('terminal', 44.0, 92.0, 22.0, (424.0, 112.0, 5.0), mat=M['facades'][3])
    box('terminal_band', 45.0, 93.0, 1.6, (424.0, 112.0, 27.0), mat=M['lamp_cool'])

    # lamp posts on the plaza
    for i in range(11):
        py = -110.0 + i * 22.0
        for px in (208.0, 330.0):
            if px == 208.0 and i % 2:
                continue
            cyl('lamp_pole', 0.22, 8.5, (px, py, 18.2), segs=8, mat=M['metal'])
            box('lamp_globe', 1.7, 1.7, 1.7, (px, py, 26.6), mat=M['lamp'])
    # promenade lights along both river edges of the peninsula
    for x in range(-1400, 340, 46):
        y_rng = poly_y_range(PEN, x)
        for sy in (y_rng[1] - 16.0, y_rng[0] + 16.0):
            box('prom_light', 1.0, 1.0, 1.0, (x, sy, PEN_TOP + 5.0), mat=M['lamp'])

    # umbrella silhouettes (people) on the plaza / dock
    for i in range(26):
        px = rnd.uniform(215.0, 340.0)
        py = rnd.uniform(-110.0, 110.0)
        z = 18.2
        hgt = rnd.uniform(1.55, 1.8)
        cyl('person', 0.26, hgt, (px, py, z), segs=6, mat=M['cloth'])
        cyl('umbrella', 1.05, 0.42, (px, py, z + hgt + 0.25), segs=10, mat=M['cloth'],
            r_top=0.05)
    for i in range(10):
        px = rnd.uniform(400.0, 490.0)
        py = rnd.uniform(-80.0, 80.0)
        cyl('person2', 0.26, 1.7, (px, py, 7.0), segs=6, mat=M['cloth'])
        cyl('umbrella2', 1.05, 0.42, (px, py, 9.0), segs=10, mat=M['cloth'], r_top=0.05)


# ============================================================================
#  NEON SIGNS (Chinese text, needs a CJK font)
# ============================================================================
FONT = None


def load_font():
    global FONT
    cands = [os.environ.get('CJK_FONT', ''),
             os.path.join(HERE, 'fonts', 'cjk.otf'),
             os.path.join(HERE, 'fonts', 'cjk.ttf'),
             '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',
             '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
             '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
             '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
             '/usr/share/fonts/truetype/arphic/uming.ttc']
    for p in cands:
        if p and os.path.exists(p):
            try:
                FONT = bpy.data.fonts.load(p)
                LOG('CJK font loaded:', p)
                return FONT
            except Exception as e:
                LOG('font load failed:', p, e)
    LOG('WARNING: no CJK font found - text signs are skipped')
    return None


def add_text(body, loc, size, mat, normal=(0, 1, 0), up=(0, 0, 1), extrude=0.25,
             align='CENTER'):
    if FONT is None:
        return None
    cu = bpy.data.curves.new('sign', 'FONT')
    cu.body = body
    cu.size = size
    cu.align_x = align
    cu.align_y = 'CENTER'
    cu.extrude = extrude
    cu.font = FONT
    ob = bpy.data.objects.new('sign_' + body[:6], cu)
    bpy.context.scene.collection.objects.link(ob)
    cu.materials.append(mat)
    n = Vector(normal).normalized()
    u = Vector(up).normalized()
    x = u.cross(n).normalized()
    y = n.cross(x).normalized()
    mtx = Matrix((x, y, n)).transposed().to_4x4()
    mtx.translation = Vector(loc)
    ob.matrix_world = mtx
    return ob


def build_signs(M):
    if FONT is None:
        return
    # 朝天门 on the dock terminal, facing the confluence
    add_text('朝天门', (448.0, 112.0, 34.0), 13.0, mat_emit('txt_ctm', C(0.55, 0.95, 1.0), 7.0),
             normal=(1, 0, 0))
    # 来福士 on the Crystal (north face)
    add_text('来福士', (-30.0, 118.0, 251.0), 11.0, mat_emit('txt_rfs', C(0.85, 0.95, 1.0), 6.0),
             normal=(0, 1, 0))
    # 洪崖洞 above the stilted houses
    add_text('洪崖洞', (-460.0, 302.0, 82.0), 12.0, mat_emit('txt_hyd', C(1.0, 0.62, 0.22), 6.0),
             normal=(0, 1, 0))
    # 重庆 on a Nan'an tower across the Yangtze
    add_text('重庆', (620.0, -800.0, 176.0), 58.0, mat_emit('txt_cq', C(1.0, 0.36, 0.18), 8.0),
             normal=(0, 1, 0))
    # 两江游 on the big cruise boat
    add_text('两江游', (404.0, 306.0, 19.0), 8.0, mat_emit('txt_ljy', C(1.0, 0.32, 0.78), 6.0),
             normal=(0, 1, 0))
    # 重庆大剧院 on the north bank theatre
    add_text('大剧院', (330.0, 610.0, 62.0), 14.0, mat_emit('txt_djy', C(0.42, 0.92, 1.0), 5.5),
             normal=(0, -1, 0))
    # 火锅 on a low riverside building
    add_text('火锅', (150.0, -420.0, 44.0), 9.0, mat_emit('txt_hg', C(1.0, 0.24, 0.2), 5.5),
             normal=(0, 1, 0))


def build_theatre(M):
    """重庆大剧院 - angular glass shards on the north bank."""
    box('theatre_base', 220.0, 130.0, 18.0, (350.0, 640.0, NORTH_TOP), mat=M['quay'])
    shards = [(-70, -10, 96, 24, -0.25), (-20, 5, 132, 30, -0.10),
              (34, -8, 104, 26, 0.12), (86, 12, 88, 22, 0.22)]
    for i, (dx, dy, h, w, rz) in enumerate(shards):
        ob = box('theatre_shard%d' % i, w, w * 0.8, h, (350.0 + dx, 640.0 + dy, NORTH_TOP + 18.0),
                 rz=rz, mat=M['facades'][3])
        ob.rotation_euler[1] = math.radians(8.0 if i % 2 else -8.0)
        box('theatre_band%d' % i, w + 0.6, w * 0.6, 1.4,
            (350.0 + dx, 640.0 + dy + w * 0.4, NORTH_TOP + 18.0 + h * 0.7), mat=M['lamp_cool'])


# ============================================================================
#  ROAD TRAFFIC TRAILS (long exposure look)
# ============================================================================
def build_traffic(M):
    # peninsula north riverside road
    roads = [
        [(300.0, 120.0), (150.0, 150.0), (0.0, 175.0), (-200.0, 215.0), (-420.0, 240.0)],
        [(300.0, -100.0), (140.0, -140.0), (0.0, -175.0), (-200.0, -230.0), (-400.0, -280.0)],
    ]
    for ri, pts in enumerate(roads):
        for i in range(len(pts) - 1):
            a = Vector((pts[i][0], pts[i][1], PEN_TOP + 1.0))
            b = Vector((pts[i + 1][0], pts[i + 1][1], PEN_TOP + 1.0))
            d = (b - a).normalized()
            side = Vector((-d.y, d.x, 0.0)) * 4.0
            light_trail('road_w%d_%d' % (ri, i), a + side, b + side, M['trail_white'], w=1.6)
            light_trail('road_r%d_%d' % (ri, i), b - side, a - side, M['trail_red'], w=1.6)
    # road on the north bank riverside
    npts = [(-500.0, 520.0), (0.0, 520.0), (300.0, 560.0), (700.0, 690.0), (1200.0, 760.0)]
    for i in range(len(npts) - 1):
        a = Vector((npts[i][0], npts[i][1], NORTH_TOP + 1.0))
        b = Vector((npts[i + 1][0], npts[i + 1][1], NORTH_TOP + 1.0))
        d = (b - a).normalized()
        side = Vector((-d.y, d.x, 0.0)) * 5.0
        light_trail('nroad_w%d' % i, a + side, b + side, M['trail_white'], w=1.8)
        light_trail('nroad_r%d' % i, b - side, a - side, M['trail_red'], w=1.8)
    # south bank
    spts = [(-400.0, -700.0), (0.0, -690.0), (420.0, -720.0), (900.0, -790.0), (1500.0, -870.0)]
    for i in range(len(spts) - 1):
        a = Vector((spts[i][0], spts[i][1], SOUTH_TOP + 1.0))
        b = Vector((spts[i + 1][0], spts[i + 1][1], SOUTH_TOP + 1.0))
        d = (b - a).normalized()
        side = Vector((-d.y, d.x, 0.0)) * 5.0
        light_trail('sroad_w%d' % i, a + side, b + side, M['trail_white'], w=1.8)
        light_trail('sroad_r%d' % i, b - side, a - side, M['trail_red'], w=1.8)


# ============================================================================
#  ATMOSPHERE: fog volumes + rain
# ============================================================================
def build_fog(M):
    f = CFG['fog']
    # global haze
    m1 = mat_volume('CTM_haze', color=(0.66, 0.72, 0.86), density=0.00032 * f,
                    anisotropy=0.55)
    ob = box('HAZE', 9000.0, 9000.0, 1200.0, (0, 0, -100), mat=m1)
    # low river mist (noise modulated, fades out with height)
    m2 = mat_volume('CTM_mist', color=(0.78, 0.82, 0.92), density=0.0026 * f,
                    anisotropy=0.72, noise_scale=0.0022, noise_lo=0.10, noise_hi=1.0,
                    z_fade=(0.0, 130.0))
    box('MIST', 6000.0, 6000.0, 130.0, (0, 0, 0), mat=m2)


def build_rain(M, rig=None, counts=19000):
    rnd = random.Random(9)
    count = int(counts * max(0.2, min(1.5, CFG['rain'])))
    r_min, r_max = 2.5, 46.0
    z_min, z_max = -40.0, 150.0
    verts, faces, cols = [], [], []
    for i in range(count):
        a = rnd.random() * math.tau
        r = math.sqrt(rnd.uniform(r_min * r_min, r_max * r_max))
        x = math.cos(a) * r
        y = math.sin(a) * r
        z = rnd.uniform(z_min, z_max)
        L = rnd.uniform(0.45, 1.5)
        w = rnd.uniform(0.004, 0.012)
        dx = rnd.uniform(-0.16, 0.04) * L
        dy = rnd.uniform(-0.16, 0.04) * L
        val = rnd.random() ** 2.2
        c = (0.70 * val, 0.95 * val, 1.40 * val, 1.0)
        for k in range(2):
            if k == 0:
                ox, oy = w, 0.0
            else:
                ox, oy = 0.0, w
            b = len(verts)
            verts.extend([(x - ox, y - oy, z), (x + ox, y + oy, z),
                          (x + ox + dx, y + oy + dy, z + L), (x - ox + dx, y - oy + dy, z + L)])
            faces.append((b, b + 1, b + 2, b + 3))
            cols.extend([c, c, c, c])
    ob = mesh_obj('RAIN', verts, faces, mat=M['rain'])
    me = ob.data
    try:
        attr = me.color_attributes.new(name='RainCol', type='FLOAT_COLOR', domain='CORNER')
        for i, c in enumerate(cols[:len(attr.data)]):
            attr.data[i].color = c
    except Exception as e:
        LOG('rain colour attribute failed:', e)

    # follow the camera rig, fall with a driver
    root = bpy.data.objects.new('RAIN_ROOT', None)
    bpy.context.scene.collection.objects.link(root)
    if rig is not None:
        con = root.constraints.new('COPY_LOCATION')
        con.target = rig
    fall = bpy.data.objects.new('RAIN_FALL', None)
    bpy.context.scene.collection.objects.link(fall)
    fall.parent = root
    ob.parent = fall
    drv = fall.driver_add('location', 2).driver
    drv.expression = '-((frame * 0.55) % 60.0)'
    drv2 = fall.driver_add('location', 0).driver
    drv2.expression = 'sin(frame * 0.03) * 1.2'
    return ob


# ============================================================================
#  LIGHTS
# ============================================================================
def add_spot(name, loc, target, energy, color, size=5.0, angle=42.0, blend=0.7):
    d = bpy.data.lights.new(name, 'SPOT')
    d.energy = energy
    d.color = color
    d.spot_size = math.radians(angle)
    d.spot_blend = blend
    try:
        d.shadow_soft_size = size
    except Exception:
        pass
    ob = bpy.data.objects.new(name, d)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return ob


def add_point(name, loc, energy, color, radius=1.2):
    d = bpy.data.lights.new(name, 'POINT')
    d.energy = energy
    d.color = color
    try:
        d.shadow_soft_size = radius
    except Exception:
        pass
    ob = bpy.data.objects.new(name, d)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    return ob


def build_lights(sc, sun_dir):
    # low warm sun (just above the horizon, behind the towers)
    sd = bpy.data.lights.new('SUN', 'SUN')
    sd.energy = 1.2
    sd.color = (1.0, 0.52, 0.28)
    sd.angle = math.radians(7.0)
    sun = bpy.data.objects.new('SUN', sd)
    sc.collection.objects.link(sun)
    sun.rotation_euler = sun_dir.to_track_quat('-Z', 'Y').to_euler()

    # Raffles facade uplights (volumetric shafts)
    for i, (x, y) in enumerate([(-150, 60), (0, 90), (140, 50), (240, 0)]):
        add_spot('RFT_uplight%d' % i, (x, y - 4, PEN_TOP + 2.0),
                 (x, y - 10, PEN_TOP + 200.0), 5000.0, (0.82, 0.90, 1.0),
                 size=6.0, angle=30.0)
    # plaza warm floods
    add_spot('plaza_flood', (250.0, 0.0, 70.0), (300.0, 0.0, 18.0), 22000.0,
             (1.0, 0.78, 0.5), size=4.0, angle=55.0)
    # Hongyadong warm wash
    add_spot('hyd_wash', (-460.0, 360.0, 96.0), (-460.0, 250.0, 30.0), 45000.0,
             (1.0, 0.62, 0.3), size=8.0, angle=60.0)
    # lamp point lights on the plaza
    for i in range(6):
        py = -100.0 + i * 40.0
        add_point('pl%d' % i, (250.0, py, 24.0), 320.0, (1.0, 0.78, 0.5), radius=1.0)
    for i in range(4):
        add_point('dk%d' % i, (440.0, -60.0 + i * 40.0, 14.0), 180.0, (1.0, 0.8, 0.55))
    # bridge glow (a couple of soft fills, cheap)
    add_point('qs_glow', (-380.0, 455.0, 150.0), 14000.0, (0.85, 0.92, 1.0), radius=10.0)
    add_point('ds_glow', (-268.0, -700.0, 165.0), 14000.0, (0.85, 0.92, 1.0), radius=10.0)
    # boat lights
    add_point('boat_a_l', (404.0, 306.0, 14.0), 3500.0, (1.0, 0.8, 0.55), radius=4.0)
    add_point('boat_b_l', (180.0, 430.0, 12.0), 2500.0, (1.0, 0.8, 0.55), radius=4.0)


# ============================================================================
#  CAMERA + MOVE
# ============================================================================
def catmull(pts, t):
    n = len(pts) - 1
    u = max(0.0, min(0.999999, t)) * n
    i = int(u)
    f = u - i
    p0 = pts[max(i - 1, 0)]
    p1 = pts[i]
    p2 = pts[min(i + 1, n)]
    p3 = pts[min(i + 2, n)]
    return 0.5 * ((2.0 * p1) + (-p0 + p2) * f +
                  (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * (f * f) +
                  (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * (f * f * f))


def setup_camera(sc, n_frames):
    rig = bpy.data.objects.new('CAM_RIG', None)
    sc.collection.objects.link(rig)
    tgt = bpy.data.objects.new('CAM_TGT', None)
    sc.collection.objects.link(tgt)

    cd = bpy.data.cameras.new('CAM')
    cd.lens = 24.0
    cd.sensor_width = 36.0
    cd.clip_start = 0.4
    cd.clip_end = 40000.0
    cam = bpy.data.objects.new('CAM', cd)
    sc.collection.objects.link(cam)
    cam.parent = rig
    con = cam.constraints.new('TRACK_TO')
    con.target = tgt
    con.track_axis = 'TRACK_NEGATIVE_Z'
    con.up_axis = 'UP_Y'
    try:
        cd.dof.use_dof = True
        cd.dof.focus_object = tgt
        cd.dof.aperture_fstop = 4.0
    except Exception:
        pass
    sc.camera = cam

    # ---- the move: low over the confluence -> glide in -> crane up
    rig_keys = [Vector((930.0, 300.0, 5.0)),
                Vector((760.0, 215.0, 12.0)),
                Vector((560.0, 90.0, 28.0)),
                Vector((390.0, -60.0, 52.0)),
                Vector((250.0, -150.0, 82.0)),
                Vector((150.0, -205.0, 112.0))]
    tgt_keys = [Vector((60.0, 20.0, 110.0)),
                Vector((40.0, 25.0, 130.0)),
                Vector((10.0, 30.0, 160.0)),
                Vector((-20.0, 20.0, 195.0)),
                Vector((-60.0, 10.0, 225.0)),
                Vector((-110.0, 0.0, 255.0))]

    # keyframe every 2 frames, with smoothstep-ish easing + handheld shake
    frames = list(range(1, n_frames + 1, 2))
    if frames[-1] != n_frames:
        frames.append(n_frames)
    for f in frames:
        t = (f - 1) / max(1.0, n_frames - 1.0)
        te = t * 0.68 + 0.32 * (t * t * (3.0 - 2.0 * t))
        p = catmull(rig_keys, te)
        q = catmull(tgt_keys, te)
        # handheld: three low-frequency sines per axis
        s1 = math.sin(t * 21.0 + 0.3) * 0.6 + math.sin(t * 47.0 + 1.9) * 0.3 + math.sin(t * 83.0) * 0.16
        s2 = math.sin(t * 17.0 + 2.2) * 0.6 + math.sin(t * 39.0 + 0.7) * 0.3 + math.sin(t * 71.0 + 2.9) * 0.16
        s3 = math.sin(t * 13.0 + 4.1) * 0.6 + math.sin(t * 31.0 + 3.3) * 0.3 + math.sin(t * 59.0 + 1.1) * 0.16
        rig.location = (p.x + s1 * 0.10, p.y + s2 * 0.10, p.z + s3 * 0.06)
        rig.keyframe_insert('location', frame=f)
        tgt.location = (q.x + s2 * 0.55, q.y + s1 * 0.55, q.z + s3 * 0.30)
        tgt.keyframe_insert('location', frame=f)
        cd.lens = 23.0 + 11.0 * (t * t * (3.0 - 2.0 * t))
        cd.keyframe_insert('lens', frame=f)

    sc.frame_start = 1
    sc.frame_end = n_frames
    sc.frame_set(1)
    return cam, rig, tgt


# ============================================================================
#  RENDER SETUP
# ============================================================================
def exposure_for_frame(f, n_frames):
    """Auto-exposure ramp: the camera starts low over the dark river (needs
    more exposure) and ends right next to the lit towers (needs less)."""
    t = (f - 1) / max(1.0, n_frames - 1.0)
    return CFG['exposure'] + 0.70 - 1.20 * t


def setup_render(sc, samples, w, h, anim=False, exposure=0.0):
    sc.render.engine = 'CYCLES'
    sc.render.resolution_x = w
    sc.render.resolution_y = max(2, int(round(w * 9.0 / 16.0)))
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    sc.render.image_settings.color_depth = '8'
    try:
        sc.render.image_settings.compression = 25
    except Exception:
        pass
    c = sc.cycles
    c.device = 'CPU'
    c.samples = samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.12 if anim else 0.035
    try:
        c.adaptive_min_samples = max(2, min(samples - 1, 6))
    except Exception:
        pass
    c.use_denoising = True
    try:
        c.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    try:
        c.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
    except Exception:
        pass
    c.max_bounces = 8
    c.diffuse_bounces = 3
    c.glossy_bounces = 4
    c.transmission_bounces = 4
    c.volume_bounces = 2
    c.transparent_max_bounces = 8
    c.sample_clamp_indirect = 6.0
    try:
        c.blur_glossy = 1.0
    except Exception:
        pass
    try:
        c.caustics_reflective = False
        c.caustics_refractive = False
    except Exception:
        pass
    try:
        c.use_light_tree = True
    except Exception:
        pass
    try:
        sc.render.use_persistent_data = bool(anim)
    except Exception:
        pass
    # motion blur only for the animated move (camera + rain)
    sc.render.use_motion_blur = bool(anim)
    try:
        sc.render.motion_blur_shutter = 0.5
    except Exception:
        pass

    try:
        sc.display_settings.display_device = 'sRGB'
    except Exception:
        pass
    for vt in ('AgX', 'Filmic', 'Standard'):
        try:
            sc.view_settings.view_transform = vt
            break
        except Exception:
            continue
    for look in ('AgX - Medium High Contrast', 'Medium High Contrast', 'AgX - High Contrast'):
        try:
            sc.view_settings.look = look
            break
        except Exception:
            continue
    try:
        sc.view_settings.exposure = exposure
    except Exception:
        pass


def setup_compositor(sc):
    try:
        sc.use_nodes = True
        nt = sc.node_tree
        nt.nodes.clear()
        rl = nt.nodes.new('CompositorNodeRLayers')
        comp = nt.nodes.new('CompositorNodeComposite')
        gl = nt.nodes.new('CompositorNodeGlare')
        for gt in ('BLOOM', 'FOG_GLOW'):
            try:
                gl.glare_type = gt
                break
            except Exception:
                continue
        K.set_in(gl, 'Quality', 'HIGH')
        try:
            gl.quality = 'HIGH'
        except Exception:
            pass
        try:
            gl.threshold = 1.0
        except Exception:
            pass
        try:
            gl.size = 8
        except Exception:
            pass
        try:
            gl.mix = 0.0
        except Exception:
            pass
        ld = nt.nodes.new('CompositorNodeLensdist')
        K.set_in(ld, 'Distort', -0.012)
        K.set_in(ld, 'Dispersion', 0.018)
        nt.links.new(rl.outputs['Image'], gl.inputs['Image'])
        nt.links.new(gl.outputs[0], ld.inputs[0])
        nt.links.new(ld.outputs[0], comp.inputs[0])
        LOG('compositor ready')
    except Exception as e:
        LOG('compositor setup failed:', e)
        try:
            sc.use_nodes = False
        except Exception:
            pass


# ============================================================================
#  RENDER
# ============================================================================
def render_still(sc, frame, path, w, samples, exposure):
    setup_render(sc, samples, w, 0, anim=False, exposure=exposure)
    sc.frame_set(frame)
    try:
        sc.view_settings.exposure = exposure_for_frame(frame, sc.frame_end)
    except Exception:
        pass
    LOG('still f=%d  exposure %.2f EV' % (frame, sc.view_settings.exposure))
    sc.render.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t
    LOG('STILL f=%d %.0fs -> %s' % (frame, dt, path))
    return dt


def main():
    LOG('config:', CFG)
    t_build = time.time()

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    sc.unit_settings.scale_length = 1.0

    world, sun_dir = build_world(sc)
    M = build_materials()
    build_ground(M)
    build_raffles(M)
    build_city(M)
    build_hongyadong(M)
    build_bridges(M)
    build_cablecar(M)
    build_boats(M)
    build_plaza(M)
    build_theatre(M)
    build_traffic(M)
    load_font()
    build_signs(M)
    build_lights(sc, sun_dir)
    build_fog(M)

    n_frames = max(2, CFG['frames'])
    cam, rig, tgt = setup_camera(sc, n_frames)
    build_rain(M, rig=rig)

    setup_compositor(sc)

    # ---- stats
    nobj = len(sc.objects)
    tris = 0
    try:
        dg = bpy.context.evaluated_depsgraph_get()
        for ob in sc.objects:
            if ob.type == 'MESH':
                me = ob.evaluated_get(dg).data
                try:
                    me.calc_loop_triangles()
                    tris += len(me.loop_triangles)
                except Exception:
                    tris += len(me.polygons)
    except Exception as e:
        LOG('stat error', e)
    LOG('BUILD DONE  objects=%d  tris~%d  in %.1fs' % (nobj, tris, time.time() - t_build))

    out = CFG['out']
    os.makedirs(out, exist_ok=True)
    os.makedirs(os.path.join(out, 'anim'), exist_ok=True)

    timings = []
    t_render = time.time()

    # ---- stills
    if CFG['mode'] in ('still', 'both'):
        picks = sorted(set([1, max(1, n_frames // 2), n_frames]))
        for f in picks:
            p = os.path.join(out, 'still_%04d.png' % f)
            dt = render_still(sc, f, p, CFG['still_w'], CFG['still_samples'], CFG['exposure'])
            timings.append(('still_%d' % f, dt))

    # ---- animation frames
    if CFG['mode'] in ('anim', 'both'):
        setup_render(sc, CFG['anim_samples'], CFG['anim_w'], 0, anim=True,
                     exposure=CFG['exposure'])
        budget = CFG['budget']
        s = CFG['anim_samples']
        w = CFG['anim_w']
        for f in range(1, n_frames + 1):
            p = os.path.join(out, 'anim', 'frame_%04d.png' % f)
            sc.frame_set(f)
            try:
                sc.view_settings.exposure = exposure_for_frame(f, n_frames)
            except Exception:
                pass
            sc.render.filepath = p
            t = time.time()
            bpy.ops.render.render(write_still=True)
            dt = time.time() - t
            el = time.time() - t_render
            remaining = n_frames - f
            left = budget - el
            timings.append(('frame_%d' % f, dt))
            LOG('ANIM %d/%d  %.0fs  elapsed %.0fs' % (f, n_frames, dt, el))
            if remaining > 0 and dt > 0:
                projected = dt * remaining
                if projected > left:
                    # degrade gracefully to finish inside the budget
                    if s > 6:
                        s = max(6, s // 2)
                        sc.cycles.samples = s
                        LOG('budget guard: samples -> %d' % s)
                    elif w > 240:
                        w = max(240, int(w * 0.7))
                        sc.render.resolution_x = w
                        sc.render.resolution_y = int(round(w * 9.0 / 16.0))
                        LOG('budget guard: width -> %d' % w)

    # ---- manifest
    try:
        import json
        with open(os.path.join(out, 'manifest.json'), 'w') as fh:
            json.dump({'config': CFG,
                       'objects': nobj,
                       'triangles': tris,
                       'build_seconds': round(t_build - T0, 1),
                       'render_seconds': round(time.time() - t_render, 1),
                       'timings': [(a, round(b, 1)) for a, b in timings]}, fh, indent=1)
    except Exception as e:
        LOG('manifest error', e)

    LOG('ALL DONE in %.0fs' % (time.time() - T0))


if __name__ == '__main__':
    try:
        main()
    except Exception:
        traceback.print_exc()
        print('[CTM] FATAL ERROR', flush=True)
        sys.exit(1)
