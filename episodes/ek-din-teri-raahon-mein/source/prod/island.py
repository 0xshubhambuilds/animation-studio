"""Island space: floating rock island (5 cm voxels, present from frame 0) and the terrace set (2.5 cm voxels,
built cube by cube). Terrace floor top at y = 0.05. The easel faces -Z... (canvas front normal = +Z).

Returns static models + 'elements' (built models with metadata for the build choreography).
"""
import numpy as np

from sculpt import Part, sd_box, sd_capsule, sd_cyl_y, sd_ellipsoid, sd_sphere, vhash

VSR = 0.05   # rock island voxel
VST = 0.025  # terrace set voxel
FLOOR_Y = 0.05
CANVAS_W, CANVAS_H = 1.0, 1.8
CANVAS_C = np.array([0.0, 0.12 + CANVAS_H / 2, -0.55])  # centre of painted surface
CANVAS_N = np.array([0.0, 0.0, 1.0])  # front normal (faces the girl/camera)
GIRL_POS = np.array([-0.36, FLOOR_Y, 0.40])


def palette(M):
    P = {}
    P['grass'] = M.add('isl_grass', '#5f8f3a', jitter=0.12)
    P['grass2'] = M.add('isl_grass2', '#7aa646', jitter=0.12)
    P['grass3'] = M.add('isl_grass3', '#4c7a31', jitter=0.10)
    P['dirt'] = M.add('isl_dirt', '#6f4a33', jitter=0.10)
    P['dirt2'] = M.add('isl_dirt2', '#5a3a28', jitter=0.10)
    P['rock'] = M.add('isl_rock', '#6c6472', jitter=0.10)
    P['rock2'] = M.add('isl_rock2', '#57505f', jitter=0.10)
    P['rock3'] = M.add('isl_rock3', '#8a7f86', jitter=0.08)
    P['root'] = M.add('isl_root', '#4a3324', jitter=0.08)
    P['flower_w'] = M.add('isl_flw', '#f4efe2', jitter=0.05)
    P['flower_p'] = M.add('isl_flp', '#e889b0', jitter=0.05)
    P['tile'] = M.add('tile', '#b6603f', jitter=0.07)
    P['tile2'] = M.add('tile2', '#a5553a', jitter=0.07)
    P['grout'] = M.add('grout', '#d8c3a5', jitter=0.04)
    P['plaster'] = M.add('plaster', '#e9d9c0', jitter=0.05)
    P['plaster2'] = M.add('plaster2', '#d9c4a6', jitter=0.05)
    P['ochre'] = M.add('ochre', '#d9973e', jitter=0.06)
    P['clay'] = M.add('clay', '#a9553a', jitter=0.06)
    P['clay2'] = M.add('clay2', '#c46b45', jitter=0.06)
    P['soil'] = M.add('soil', '#3d2a20', jitter=0.08)
    P['leaf'] = M.add('isl_leaf', '#3e7a33', jitter=0.12)
    P['leaf2'] = M.add('isl_leaf2', '#5c9a3d', jitter=0.12)
    P['tulsi'] = M.add('tulsi', '#4f7d3a', jitter=0.12)
    P['mari'] = M.add('isl_mari', '#ff8f1c', jitter=0.10)
    P['mari2'] = M.add('isl_mari2', '#ffb52e', jitter=0.10)
    P['bamboo'] = M.add('bamboo', '#c9a46a', jitter=0.08)
    P['bamboo2'] = M.add('bamboo2', '#a98650', jitter=0.08)
    P['wood'] = M.add('wood', '#7a4b2c', jitter=0.08)
    P['wood2'] = M.add('wood2', '#654026', jitter=0.08)
    P['frame'] = M.add('frame_gold', '#d6a443', kind=2, rough=0.28, jitter=0.05)
    P['frame2'] = M.add('frame_gold2', '#a8782c', kind=2, rough=0.35, jitter=0.05)
    P['canvas'] = M.add('canvas', '#efe7d6', jitter=0.03)
    P['canvas_back'] = M.add('canvas_back', '#cdbb9b', jitter=0.04)
    P['jar_r'] = M.add('jar_r', '#c8243a', kind=3, spec=0.06, rough=0.05)
    P['jar_b'] = M.add('jar_b', '#2b6fb5', kind=3, spec=0.06, rough=0.05)
    P['jar_y'] = M.add('jar_y', '#f0b429', kind=3, spec=0.06, rough=0.05)
    P['brush'] = M.add('brush', '#e8d7b0', jitter=0.05)
    P['wire'] = M.add('wire', '#2a2420', jitter=0.02)
    P['bulb_off'] = M.add('bulb_off', '#e9d8b4', kind=3, spec=0.1, rough=0.05)
    P['bulb_on'] = M.add('bulb_on', '#ffd9a0', kind=1, emit=(7.0, 4.2, 1.6))
    P['rug'] = M.add('rug', '#8e2b3d', jitter=0.05)
    P['rug2'] = M.add('rug2', '#d9a441', jitter=0.05)
    P['rug3'] = M.add('rug3', '#1f5e6b', jitter=0.05)
    P['cloud'] = M.add('cloud', '#fbe9e2', jitter=0.03, bevel=0.2)
    P['cloud2'] = M.add('cloud2', '#f6dcd6', jitter=0.03, bevel=0.2)
    P['mote'] = M.add('mote', '#ffe2a8', kind=1, emit=(3.2, 2.2, 0.9))
    return P


def rock_island(P, seed=3):
    """irregular floating chunk, top surface (grass) at y = 0 (top of voxels), 5 cm voxels"""
    rng = np.random.default_rng(seed)
    p = Part((-2.6, -3.6, -2.6), (2.6, 0.0, 2.6), VSR, 'island')
    X, Y, Z = p.P()
    ang = np.arctan2(Z, X)
    r = np.sqrt(X ** 2 + Z ** 2)
    wob = 0.10 * np.sin(5 * ang + 0.7) + 0.07 * np.sin(9 * ang + 2.1) + 0.05 * np.sin(17 * ang)
    rad_top = 2.30 + wob * 1.8
    depth = np.clip(-Y / 3.4, 0, 1)
    shape = rad_top * (1 - depth ** 1.35) ** 0.85 + 0.25 * np.sin(Y * 4.0 + ang * 3.0) * depth
    solid = r < shape
    # bumps in the underside
    for _ in range(14):
        c = (rng.uniform(-1.3, 1.3), rng.uniform(-2.8, -1.0), rng.uniform(-1.3, 1.3))
        solid |= sd_sphere(p.P(), c, rng.uniform(0.35, 0.7)) <= 0
    solid &= Y < -0.0
    surf_y = -0.025
    h = vhash(X, Y, Z, 5)
    mats = np.where(h < 0.5, P['rock'], P['rock2'])
    mats = np.where((h > 0.93), P['rock3'], mats)
    band = Y > -0.55
    mats = np.where(band, np.where(vhash(X, Y, Z, 6) < 0.5, P['dirt'], P['dirt2']), mats)
    top = Y > -0.06
    g = vhash(X, Y, Z, 7)
    mats = np.where(top, np.where(g < 0.33, P['grass'], np.where(g < 0.66, P['grass2'], P['grass3'])), mats)
    p.put(solid, mats.astype(np.uint16))
    # grass overhang lip (1 voxel down the outer edge)
    sh = p.shell()
    p.put(sh & (Y > -0.16) & (Y < -0.04) & (vhash(X, Y, Z, 8) < 0.6), P['grass3'])
    # hanging roots
    for _ in range(26):
        a = rng.uniform(0, 2 * np.pi)
        rr = rng.uniform(1.2, 2.1)
        x0, z0 = rr * np.cos(a), rr * np.sin(a)
        y0 = -rng.uniform(0.5, 1.6)
        L = rng.uniform(0.3, 0.9)
        seg = sd_capsule(p.P(), (x0, y0, z0), (x0 * 1.04, y0 - L, z0 * 1.04), 0.03)
        p.put((seg <= 0) & (p.mats == 0), P['root'])
    return p


def tuft_layer(P, seed=4):
    """small grass tufts and wild flowers on the island top (5 cm voxels) outside the terrace"""
    rng = np.random.default_rng(seed)
    p = Part((-2.6, 0.0, -2.6), (2.6, 0.25, 2.6), VSR, 'tufts')
    X, Y, Z = p.P()
    r = np.sqrt(X ** 2 + Z ** 2)
    outside = (np.maximum(np.abs(X), np.abs(Z)) > 1.68) & (r < 2.15)
    h = vhash(X, np.zeros_like(Y), Z, 11)
    tall = (h < 0.22) & outside
    ht = (vhash(X, np.zeros_like(Y), Z, 12) * 3).astype(int) + 1
    k = np.round(Y / VSR - 0.5).astype(int)
    m = tall & (k < ht)
    p.put(m, np.where(vhash(X, Y, Z, 13) < 0.5, P['grass2'], P['grass']).astype(np.uint16))
    fl = outside & (h > 0.97) & (k == 0)
    p.put(fl, np.where(vhash(X, Y, Z, 14) < 0.5, P['flower_w'], P['flower_p']).astype(np.uint16))
    return p


def terrace_floor(P):
    p = Part((-1.6, 0.0, -1.6), (1.6, FLOOR_Y, 1.6), VST, 'floor')
    X, Y, Z = p.P()
    i = np.floor((X + 1.6) / VST).astype(int)
    j = np.floor((Z + 1.6) / VST).astype(int)
    grout = (i % 12 == 0) | (j % 12 == 0)
    tile_id = (i // 12) * 31 + (j // 12)
    alt = (tile_id * 2654435761 % 7) < 3
    m = np.where(grout, P['grout'], np.where(alt, P['tile'], P['tile2']))
    p.put(np.ones_like(X, bool), m.astype(np.uint16))
    return p


def parapet(P):
    """low parapet on the back (-Z) and left (-X) edges with a jali band"""
    p = Part((-1.6, FLOOR_Y, -1.6), (1.6, FLOOR_Y + 0.55, 1.6), VST, 'parapet')
    X, Y, Z = p.P()
    yy = Y - FLOOR_Y
    back = (Z < -1.6 + 0.15) & (np.abs(X) < 1.6)
    left = (X < -1.6 + 0.15) & (Z < 0.9)
    wall = (back | left) & (yy < 0.48)
    # jali: pattern of holes in the middle band
    band = (yy > 0.16) & (yy < 0.36)
    ii = np.floor((X + 1.6) / VST).astype(int)
    jj = np.floor((Z + 1.6) / VST).astype(int)
    kk = np.floor(yy / VST).astype(int)
    hole_b = back & band & ((ii % 4) == 1) & ((kk % 4) != 0)
    hole_l = left & band & ((jj % 4) == 1) & ((kk % 4) != 0)
    wall &= ~(hole_b | hole_l)
    m = np.where(vhash(X, Y, Z, 15) < 0.5, P['plaster'], P['plaster2'])
    cap = yy >= 0.40
    m = np.where(cap, P['ochre'], m)
    m = np.where(yy < 0.05, P['ochre'], m)
    p.put(wall, m.astype(np.uint16))
    # cap slightly wider
    capm = ((Z < -1.6 + 0.175) & (np.abs(X) < 1.6) | (X < -1.6 + 0.175) & (Z < 0.925)) & (yy >= 0.45) & (yy < 0.5)
    p.put(capm, P['ochre'])
    return p


def pot(P, c, r=0.16, h=0.26, plant='mari', seed=0):
    rng = np.random.default_rng(seed)
    c = np.asarray(c, float)
    p = Part(c + [-0.35, 0, -0.35], c + [0.35, 0.85, 0.35], VST, 'pot')
    X, Y, Z = p.P()
    yy = Y - c[1]
    rr = np.sqrt((X - c[0]) ** 2 + (Z - c[2]) ** 2)
    prof = r * (0.75 + 0.35 * np.sin(np.clip(yy / h, 0, 1) * np.pi * 0.85))
    body = (rr < prof) & (yy < h)
    rim = (rr < r + 0.03) & (yy >= h - 0.04) & (yy < h)
    p.put(body | rim, np.where(np.abs(yy - h * 0.55) < 0.02, P['clay2'], P['clay']).astype(np.uint16))
    p.put((rr < r - 0.01) & (yy >= h - 0.04) & (yy < h - 0.0), P['soil'])
    if plant == 'mari':
        for k in range(16):
            a = rng.uniform(0, 2 * np.pi)
            d = rng.uniform(0, r * 0.9)
            top = c + [d * np.cos(a), h + rng.uniform(0.12, 0.38), d * np.sin(a)]
            st = sd_capsule(p.P(), c + [d * 0.4 * np.cos(a), h - 0.02, d * 0.4 * np.sin(a)], top, 0.012)
            p.put((st <= 0) & (p.mats == 0), P['leaf'])
            for _ in range(3):
                lc = top + [rng.uniform(-0.07, 0.07), rng.uniform(-0.12, -0.03), rng.uniform(-0.07, 0.07)]
                p.put((sd_ellipsoid(p.P(), lc, (0.045, 0.02, 0.045)) <= 0) & (p.mats == 0), P['leaf2'])
            p.put(sd_sphere(p.P(), top, 0.042) <= 0,
                  np.where(vhash(X, Y, Z, k) < 0.5, P['mari'], P['mari2']).astype(np.uint16))
    else:
        # tulsi: bushy cluster of small leaves
        for k in range(40):
            lc = c + [rng.normal(0, r * 0.45), h + rng.uniform(0.05, 0.45), rng.normal(0, r * 0.45)]
            p.put((sd_sphere(p.P(), lc, rng.uniform(0.03, 0.05)) <= 0) & (p.mats == 0),
                  np.where(vhash(X, Y, Z, 30 + k) < 0.5, P['tulsi'], P['leaf']).astype(np.uint16))
        for k in range(8):
            lc = c + [rng.normal(0, r * 0.35), h + rng.uniform(0.3, 0.5), rng.normal(0, r * 0.35)]
            p.put(sd_capsule(p.P(), lc, lc + [0, 0.08, 0], 0.012) <= 0, P['leaf2'])
    return p


def tulsi_planter(P, c):
    """square tulsi chaura (raised planter) with ochre trim"""
    c = np.asarray(c, float)
    p = Part(c + [-0.3, 0, -0.3], c + [0.3, 1.1, 0.3], VST, 'tulsi')
    X, Y, Z = p.P()
    yy = Y - c[1]
    body = (np.abs(X - c[0]) < 0.22) & (np.abs(Z - c[2]) < 0.22) & (yy < 0.48)
    m = np.where((yy > 0.40) | (yy < 0.06), P['ochre'], P['plaster'])
    m = np.where((np.abs(yy - 0.24) < 0.06) & (np.abs(np.abs(X - c[0]) - 0.0) < 0.08), P['clay2'], m)
    p.put(body, m.astype(np.uint16))
    p.put((np.abs(X - c[0]) < 0.19) & (np.abs(Z - c[2]) < 0.19) & (yy >= 0.46) & (yy < 0.48), P['soil'])
    q = pot(P, c + [0, 0.48 - 0.26, 0], r=0.18, h=0.26, plant='tulsi', seed=5)
    # merge tulsi leaves (from pot generator) into this part where empty
    leaves = q.mats
    # q lattice is aligned to the same VST lattice; paste by world position
    off = np.round((q.lo - p.lo) / VST).astype(int)
    sl = tuple(slice(max(0, off[i]), min(p.n[i], off[i] + q.n[i])) for i in range(3))
    sq = tuple(slice(sl[i].start - off[i], sl[i].stop - off[i]) for i in range(3))
    sub = p.mats[sl]
    lv = leaves[sq]
    sub[(sub == 0) & (lv != 0) & (lv != P['clay']) & (lv != P['clay2']) & (lv != P['soil'])] = \
        lv[(sub == 0) & (lv != 0) & (lv != P['clay']) & (lv != P['clay2']) & (lv != P['soil'])]
    return p


def bamboo_pole(P, c, h=2.15):
    c = np.asarray(c, float)
    p = Part(c + [-0.06, 0, -0.06], c + [0.06, h, 0.06], VST, 'pole')
    X, Y, Z = p.P()
    rr = np.sqrt((X - c[0]) ** 2 + (Z - c[2]) ** 2)
    node = (np.floor((Y - c[1]) / VST).astype(int) % 14) == 0
    p.put(rr < 0.03, np.where(node, P['bamboo2'], P['bamboo']).astype(np.uint16))
    return p


def easel_and_frame(P):
    """big studio easel holding a door-sized canvas in a gilded frame; canvas painted surface at CANVAS_C"""
    cz = CANVAS_C[2]
    p = Part((-0.75, FLOOR_Y, cz - 0.75), (0.75, 2.25, cz + 0.30), VST, 'easel')
    X, Y, Z = p.P()
    w2, h2 = CANVAS_W / 2, CANVAS_H / 2
    cy = CANVAS_C[1]
    # frame: 9 cm wide moulding around the canvas, 5 cm deep, ornate corners
    fw = 0.09
    inner = (np.abs(X) < w2) & (np.abs(Y - cy) < h2)
    outer = (np.abs(X) < w2 + fw) & (np.abs(Y - cy) < h2 + fw)
    frame_z = (Z > cz - 0.045) & (Z < cz + 0.035)
    fr = outer & ~inner & frame_z
    # bevelled profile: inner lip steps back
    dist_in = np.minimum(np.abs(np.abs(X) - w2), np.abs(np.abs(Y - cy) - h2))
    lip = fr & (dist_in < 0.026) & (Z > cz + 0.01)
    fr &= ~lip | (dist_in >= 0.026)
    orn = ((np.floor(X / VST).astype(int) + np.floor(Y / VST).astype(int)) % 3 == 0)
    m = np.where(orn & (Z > cz + 0.01), P['frame2'], P['frame'])
    p.put(fr, m.astype(np.uint16))
    for sx in (-1, 1):
        for sy in (-1, 1):
            cc = (sx * (w2 + fw * 0.5), cy + sy * (h2 + fw * 0.5), cz + 0.03)
            p.put(sd_sphere(p.P(), cc, 0.06) <= 0, P['frame'])
    # canvas backing (behind the painted surface): stretched canvas back + stretcher bars
    back = inner & (Z > cz - 0.05) & (Z < cz - 0.026)
    p.put(back, P['canvas_back'])
    bars = inner & (Z > cz - 0.075) & (Z <= cz - 0.05) & ((np.abs(X) > w2 - 0.05) | (np.abs(Y - cy) > h2 - 0.05) |
                                                          (np.abs(Y - cy) < 0.03))
    p.put(bars, P['wood2'])
    # easel: two front legs (A-frame) + back leg + tray + top clamp
    tray_y = 0.12
    for sx in (-1, 1):
        a = (sx * 0.62, FLOOR_Y, cz + 0.16)
        b = (sx * 0.30, 2.22, cz - 0.10)
        p.put(sd_capsule(p.P(), a, b, 0.026) <= 0, P['wood'])
    p.put(sd_capsule(p.P(), (0, FLOOR_Y, cz - 0.70), (0, 2.12, cz - 0.10), 0.024) <= 0, P['wood2'])
    p.put(sd_box(p.P(), (0, tray_y - 0.02, cz + 0.05), (0.62, 0.02, 0.07)) <= 0, P['wood'])
    p.put(sd_box(p.P(), (0, tray_y + 0.01, cz + 0.11), (0.62, 0.012, 0.012)) <= 0, P['wood2'])
    p.put(sd_box(p.P(), (0, 2.08, cz + 0.0), (0.38, 0.03, 0.05)) <= 0, P['wood'])
    p.put(sd_box(p.P(), (0, 1.05, cz - 0.06), (0.36, 0.025, 0.025)) <= 0, P['wood2'])
    return p


def blank_canvas(P):
    """white gesso surface (2 voxels thick) filling the canvas opening, front at CANVAS_C z"""
    cz = CANVAS_C[2]
    p = Part((-CANVAS_W / 2, CANVAS_C[1] - CANVAS_H / 2, cz - 0.01), (CANVAS_W / 2, CANVAS_C[1] + CANVAS_H / 2, cz),
             0.01, 'canvas')
    p.put(np.ones(p.mats.shape, bool), P['canvas'])
    return p


def stool_and_paints(P, c):
    c = np.asarray(c, float)
    p = Part(c + [-0.3, 0, -0.3], c + [0.3, 0.62, 0.3], VST, 'stool')
    X, Y, Z = p.P()
    yy = Y - c[1]
    p.put(sd_cyl_y(p.P(), c + [0, 0.44, 0], 0.2, 0.025) <= 0, P['wood'])
    for k in range(3):
        a = k * 2 * np.pi / 3 + 0.4
        p.put(sd_capsule(p.P(), c + [0.17 * np.cos(a), 0.0, 0.17 * np.sin(a)],
                         c + [0.12 * np.cos(a), 0.43, 0.12 * np.sin(a)], 0.018) <= 0, P['wood2'])
    for k, (dx, dz, m) in enumerate(((-0.08, -0.05, 'jar_r'), (0.05, -0.08, 'jar_b'), (0.06, 0.07, 'jar_y'))):
        p.put(sd_cyl_y(p.P(), c + [dx, 0.51, dz], 0.04, 0.045) <= 0, P[m])
    # brushes in a jar
    for k in range(3):
        p.put(sd_capsule(p.P(), c + [-0.08, 0.5, -0.05], c + [-0.08 + 0.03 * (k - 1), 0.62, -0.05 + 0.02 * k], 0.008)
              <= 0, P['brush'])
    return p


def rug(P, c):
    c = np.asarray(c, float)
    p = Part(c + [-0.55, 0, -0.38], c + [0.55, VST, 0.38], VST, 'rug')
    X, Y, Z = p.P()
    i = np.floor((X - c[0] + 0.55) / VST).astype(int)
    j = np.floor((Z - c[2] + 0.38) / VST).astype(int)
    m = np.full(X.shape, P['rug'], np.uint16)
    m[(i < 2) | (i > 41) | (j < 2) | (j > 27)] = P['rug2']
    m[((i + j) % 8 == 0) & (i > 4) & (i < 39) & (j > 4) & (j < 25)] = P['rug3']
    m[((i - j) % 8 == 0) & (i > 4) & (i < 39) & (j > 4) & (j < 25)] = P['rug2']
    p.put(np.ones(X.shape, bool), m)
    return p


def light_string(a, b, n, sag=0.25):
    """bulb positions along a catenary-ish curve between a and b"""
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    pts = []
    for k in range(n):
        t = (k + 0.5) / n
        p = a + (b - a) * t
        p[1] -= sag * 4 * t * (1 - t)
        pts.append(p)
    return np.array(pts)


def cloud_puff(P, seed, size=(9.0, 2.8, 6.0), vs=0.25):
    rng = np.random.default_rng(seed)
    sx, sy, sz = size
    p = Part((-sx / 2, -sy / 2, -sz / 2), (sx / 2, sy / 2 + 1.0, sz / 2), vs, 'cloud')
    X, Y, Z = p.P()
    m = np.zeros(p.mats.shape, bool)
    for _ in range(9):
        c = (rng.uniform(-sx * 0.35, sx * 0.35), rng.uniform(-0.2, sy * 0.25), rng.uniform(-sz * 0.3, sz * 0.3))
        r = (rng.uniform(1.2, 2.4), rng.uniform(0.8, 1.4), rng.uniform(1.0, 2.0))
        m |= sd_ellipsoid(p.P(), c, r) <= 0
    m &= Y > -sy * 0.35  # flat-ish bottom
    h = vhash(X, Y, Z, seed)
    p.put(m, np.where(h < 0.5, P['cloud'], P['cloud2']).astype(np.uint16))
    return p


def build_set(M):
    P = palette(M)
    static = [rock_island(P), tuft_layer(P)]
    el = []
    el.append(('floor', terrace_floor(P)))
    el.append(('parapet', parapet(P)))
    el.append(('rug', rug(P, (0.35, FLOOR_Y, 0.45))))
    el.append(('pot1', pot(P, (-1.25, FLOOR_Y, -1.2), plant='mari', seed=1)))
    el.append(('pot2', pot(P, (-1.25, FLOOR_Y, 0.55), r=0.13, h=0.22, plant='mari', seed=2)))
    el.append(('pot3', pot(P, (1.25, FLOOR_Y, -1.25), r=0.14, h=0.24, plant='mari', seed=3)))
    el.append(('tulsi', tulsi_planter(P, (1.15, FLOOR_Y, 1.05))))
    el.append(('pole1', bamboo_pole(P, (-1.38, FLOOR_Y, -0.72))))
    el.append(('pole2', bamboo_pole(P, (1.35, FLOOR_Y, -1.40), h=2.25)))
    el.append(('stool', stool_and_paints(P, (0.95, FLOOR_Y, 0.05))))
    el.append(('easel', easel_and_frame(P)))
    # string lights: pole1 top -> easel top -> pole2 top, plus a deeper garland pole1 -> pole2 behind the canvas
    top1 = (-1.38, 2.15, -0.72)
    top_e = (0.0, 2.24, CANVAS_C[2] - 0.05)
    top2 = (1.35, 2.25, -1.40)
    s1 = light_string(top1, top_e, 7, sag=0.20)
    s2 = light_string(top_e, top2, 7, sag=0.22)
    s3 = light_string(top1, top2, 9, sag=0.38)
    bulbs = np.concatenate([s1, s2, s3])
    wires = [(top1, top_e, 0.20), (top_e, top2, 0.22), (top1, top2, 0.38)]
    return static, el, bulbs, wires, P
