#!/usr/bin/env python3
"""
Detailed GLB model of a Cascade Microtech Summit 11K/12K style probe station (v2).
Pure Python, standard library only.

    python make_probe_station_glb.py [output.glb]

Units: meters, Y-up, machine front faces +Z.
Each sub-assembly is its own named node (Cabinet, Platen, MicroChamber, RollOutStage,
Gantry, Microscope, Positioners, Cables, Controller ...) so you can hide/move parts in Blender.
Tweak the constants just below to change the pose / wafer size.
"""
import sys, struct, json, math

TRAY_Z = 0.0         # how far the roll-out stage sits forward (0 = fully retracted under scope)
WAFER_R = 0.100      # 200 mm wafer
DIE = 0.012          # die pitch on wafer

# name: (r,g,b,a, metallic, roughness, emissive_rgb or None)
MATERIALS = {
    "black":   (0.04, 0.04, 0.05, 1, 0.3, 0.55, None),
    "dark":    (0.13, 0.13, 0.15, 1, 0.4, 0.45, None),
    "steel":   (0.62, 0.63, 0.66, 1, 0.8, 0.30, None),
    "chrome":  (0.88, 0.88, 0.92, 1, 1.0, 0.12, None),
    "brass":   (0.80, 0.62, 0.25, 1, 1.0, 0.25, None),
    "rubber":  (0.02, 0.02, 0.02, 1, 0.0, 0.85, None),
    "wafer":   (0.45, 0.50, 0.62, 1, 0.9, 0.18, None),
    "grid":    (0.12, 0.13, 0.18, 1, 0.5, 0.40, None),
    "label":   (0.92, 0.92, 0.90, 1, 0.0, 0.70, None),
    "blue":    (0.02, 0.12, 0.65, 1, 0.1, 0.50, None),
    "glass":   (0.60, 0.80, 0.90, 0.30, 0.0, 0.05, None),
    "display": (0.05, 0.30, 0.10, 1, 0.0, 0.40, (0.2, 1.0, 0.4)),
}

# ------------------------------------------------------------------ geometry store
GROUPS = {}          # group -> {material: (verts, indices)}
_cur = None

def group(name):
    global _cur
    _cur = GROUPS.setdefault(name, {})

def _store(m):
    return _cur.setdefault(m, ([], []))

def _sub(a, b): return (a[0]-b[0], a[1]-b[1], a[2]-b[2])
def _add(a, b): return (a[0]+b[0], a[1]+b[1], a[2]+b[2])
def _mul(a, s): return (a[0]*s, a[1]*s, a[2]*s)
def _dot(a, b): return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]
def _cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def _norm(a):
    l = math.sqrt(_dot(a, a)) or 1.0
    return (a[0]/l, a[1]/l, a[2]/l)

def tri(m, a, b, c, na=None, nb=None, nc=None):
    """Triangle; winding is auto-fixed to agree with the supplied normals."""
    verts, idx = _store(m)
    g = _cross(_sub(b, a), _sub(c, a))
    if na is None:
        n = _norm(g); na = nb = nc = n
    else:
        avg = _add(_add(na, nb), nc)
        if _dot(g, avg) < 0:
            b, c = c, b; nb, nc = nc, nb
    s = len(verts)
    verts.extend([(a, na), (b, nb), (c, nc)])
    idx.extend([s, s+1, s+2])

def quad(m, a, b, c, d, n=None):
    if n is None:
        tri(m, a, b, c); tri(m, a, c, d)
    else:
        tri(m, a, b, c, n, n, n); tri(m, a, c, d, n, n, n)

# ------------------------------------------------------------------ primitives
def box(m, center, size, yaw=0.0):
    """Box; yaw in degrees about Y."""
    x, y, z = center
    hx, hy, hz = (s/2 for s in size)
    cs, sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    def p(i, j, k):
        lx, lz = hx*i, hz*k
        return (x + lx*cs + lz*sn, y + hy*j, z - lx*sn + lz*cs)
    def nrm(v): return (v[0]*cs + v[2]*sn, v[1], -v[0]*sn + v[2]*cs)
    quad(m, p(1,-1,-1), p(1,1,-1), p(1,1,1), p(1,-1,1), nrm((1,0,0)))
    quad(m, p(-1,-1,1), p(-1,1,1), p(-1,1,-1), p(-1,-1,-1), nrm((-1,0,0)))
    quad(m, p(-1,1,-1), p(-1,1,1), p(1,1,1), p(1,1,-1), (0,1,0))
    quad(m, p(-1,-1,1), p(-1,-1,-1), p(1,-1,-1), p(1,-1,1), (0,-1,0))
    quad(m, p(-1,-1,1), p(1,-1,1), p(1,1,1), p(-1,1,1), nrm((0,0,1)))
    quad(m, p(1,-1,-1), p(-1,-1,-1), p(-1,1,-1), p(1,1,-1), nrm((0,0,-1)))

def cyl_between(m, p0, p1, r0, r1=None, seg=24, caps=True, smooth=True):
    """Cylinder/cone/tube from p0 to p1 with radii r0 -> r1."""
    r1 = r0 if r1 is None else r1
    w = _sub(p1, p0)
    L = math.sqrt(_dot(w, w))
    if L < 1e-9: return
    w = _mul(w, 1/L)
    a = (0, 1, 0) if abs(w[1]) < 0.9 else (1, 0, 0)
    u = _norm(_cross(a, w)); v = _cross(w, u)
    def ring(i, p, r):
        t = 2*math.pi*i/seg
        d = _add(_mul(u, math.cos(t)), _mul(v, math.sin(t)))
        return _add(p, _mul(d, r)), d
    for i in range(seg):
        A0, d0 = ring(i, p0, r0); A1, d1 = ring(i+1, p0, r0)
        B0, _ = ring(i, p1, r1);  B1, _ = ring(i+1, p1, r1)
        if smooth:
            tri(m, A0, A1, B1, d0, d1, d1); tri(m, A0, B1, B0, d0, d1, d0)
        else:
            dm = _norm(_add(d0, d1))
            tri(m, A0, A1, B1, dm, dm, dm); tri(m, A0, B1, B0, dm, dm, dm)
        if caps:
            if r1 > 0: tri(m, p1, B0, B1, w, w, w)
            if r0 > 0: tri(m, p0, A1, A0, _mul(w, -1), _mul(w, -1), _mul(w, -1))

def cylinder(m, c, r, h, seg=32, axis="y", r_top=None, smooth=True):
    d = {"x": (1,0,0), "y": (0,1,0), "z": (0,0,1)}[axis]
    p0 = _sub(c, _mul(d, h/2)); p1 = _add(c, _mul(d, h/2))
    cyl_between(m, p0, p1, r, r_top, seg, True, smooth)

def prism_tri(m, pts, y, h):
    """Flat triangle prism in XZ plane (for logos)."""
    (x0,z0),(x1,z1),(x2,z2) = pts
    a=(x0,y,z0); b=(x1,y,z1); c=(x2,y,z2)
    up=(0,h,0)
    tri(m, _add(a,up), _add(b,up), _add(c,up), (0,1,0),(0,1,0),(0,1,0))
    for p,q in ((a,b),(b,c),(c,a)):
        quad(m, p, q, _add(q,up), _add(p,up))

def plate_with_hole(m, cx, cz, w, d, y0, y1, hole_r, seg=96):
    """Rectangular plate (w x d, y0..y1) with a true circular hole of radius hole_r."""
    hw, hd = w/2, d/2
    ca = math.atan2(hd, hw)
    angs = sorted(set([2*math.pi*k/seg for k in range(seg)] + [ca, math.pi-ca, math.pi+ca, 2*math.pi-ca]))
    def outer(t):
        c, s_ = math.cos(t), math.sin(t)
        k = min(hw/abs(c) if abs(c) > 1e-9 else 1e9, hd/abs(s_) if abs(s_) > 1e-9 else 1e9)
        return (cx + c*k, cz + s_*k)
    def inner(t): return (cx + hole_r*math.cos(t), cz + hole_r*math.sin(t))
    n = len(angs)
    for i in range(n):
        t0, t1 = angs[i], angs[(i+1) % n]
        if i == n-1: t1 += 2*math.pi
        tm = (t0+t1)/2
        o0, o1, i0, i1 = outer(t0), outer(t1), inner(t0), inner(t1)
        P = lambda q, y: (q[0], y, q[1])
        quad(m, P(o0,y1), P(o1,y1), P(i1,y1), P(i0,y1), (0,1,0))
        quad(m, P(o0,y0), P(o1,y0), P(i1,y0), P(i0,y0), (0,-1,0))
        quad(m, P(i0,y0), P(i1,y0), P(i1,y1), P(i0,y1), (-math.cos(tm), 0, -math.sin(tm)))
        om = outer(tm)
        nrm_ = (1 if om[0] > cx else -1, 0, 0) if abs(abs(om[0]-cx)-hw) < 1e-6 else (0, 0, 1 if om[1] > cz else -1)
        quad(m, P(o0,y0), P(o1,y0), P(o1,y1), P(o0,y1), nrm_)

def tube(m, pts, r, seg=10):
    for i in range(len(pts)-1):
        cyl_between(m, pts[i], pts[i+1], r, r, seg, caps=False)

def bezier(p0, p1, p2, p3, n=18):
    out = []
    for i in range(n+1):
        t = i/n; k = 1-t
        out.append(tuple(k**3*p0[j] + 3*k*k*t*p1[j] + 3*k*t*t*p2[j] + t**3*p3[j] for j in range(3)))
    return out

# 7-segment digit lying on a horizontal surface (for the controller display)
_SEG = {"0":"abcdef","1":"bc","2":"abged","3":"abgcd","4":"fgbc","5":"afgcd","6":"afgedc","7":"abc","8":"abcdefg","9":"abcdfg"}
def digit(ch, cx, y, cz, w=0.009, h=0.016, t=0.0016):
    for s in _SEG[ch]:
        pos = {"a":(0,-h/2,w,t),"g":(0,0,w,t),"d":(0,h/2,w,t),
               "f":(-w/2,-h/4,t,h/2),"b":(w/2,-h/4,t,h/2),
               "e":(-w/2,h/4,t,h/2),"c":(w/2,h/4,t,h/2)}[s]
        box("display", (cx+pos[0], y, cz+pos[1]), (pos[2], 0.0008, pos[3]))

# ------------------------------------------------------------------ MODEL
PLATEN_TOP = 0.54

def build_cabinet():
    group("Cabinet")
    for sx in (-1, 1):
        for sz in (-1, 1):
            cylinder("rubber", (sx*0.32, 0.02, sz*0.26), 0.028, 0.04, 20)       # feet
    box("black", (0, 0.12, 0), (0.72, 0.16, 0.62))                               # lower body
    for sx in (-1, 1):
        box("black", (sx*0.315, 0.35, 0), (0.09, 0.30, 0.62))                    # side pillars
    box("black", (0, 0.35, -0.26), (0.54, 0.30, 0.10))                           # rear wall
    box("dark", (0, 0.35, -0.205), (0.54, 0.28, 0.01))                           # chamber back panel
    box("steel", (0, 0.205, 0.0), (0.54, 0.01, 0.50))                            # chamber floor
    # panel seams & vent slots
    for sx in (-1, 1):
        for i in range(7):
            box("dark", (sx*0.3605, 0.08 + i*0.0, -0.18 + i*0.045), (0.002, 0.10, 0.012))
    box("dark", (0, 0.20, 0.3105), (0.72, 0.003, 0.002))
    # Cascade logo plate
    box("dark", (0, 0.11, 0.3105), (0.16, 0.05, 0.003))
    prism_tri("blue" and "blue", [(-0.012, 0.3125), (0.012, 0.3125), (0.0, 0.3125)], 0, 0) if False else None
    box("blue", (0, 0.10, 0.3125), (0.02, 0.02, 0.002))
    box("label", (0.045, 0.10, 0.3125), (0.06, 0.008, 0.002))
    # front controls on pillars
    cylinder("chrome", (-0.315, 0.40, 0.315), 0.012, 0.014, 20, "z")             # power switch collar
    box("black", (-0.315, 0.40, 0.327), (0.006, 0.02, 0.006))                    # toggle
    cylinder("black", (0.315, 0.38, 0.320), 0.022, 0.024, 28, "z")               # lift knob
    cylinder("chrome", (0.315, 0.38, 0.334), 0.016, 0.004, 28, "z")
    box("label", (0.315, 0.31, 0.3105), (0.06, 0.02, 0.002))
    # side handle bars
    for sx in (-1, 1):
        cylinder("chrome", (sx*0.372, 0.30, 0.0), 0.007, 0.20, 12, "z")
        for z in (-0.09, 0.09):
            cylinder("chrome", (sx*0.366, 0.30, z), 0.006, 0.014, 12, "x")

HOLE_R = 0.13   # probing hole through the platen

def build_platen():
    group("Platen")
    plate_with_hole("steel", 0, 0, 0.80, 0.70, PLATEN_TOP-0.04, PLATEN_TOP, HOLE_R)       # plate
    plate_with_hole("dark", 0, 0, 0.78, 0.68, PLATEN_TOP-0.055, PLATEN_TOP-0.04, HOLE_R)  # underside lip
    # bolt holes
    for ix in range(-6, 7):
        for iz in (-1, 1):
            if abs(ix) % 2 == 0:
                cylinder("dark", (ix*0.06, PLATEN_TOP+0.0006, iz*0.325), 0.006, 0.0012, 12)
    for iz in range(-4, 5):
        for sx in (-1, 1):
            if iz % 2 == 0:
                cylinder("dark", (sx*0.375, PLATEN_TOP+0.0006, iz*0.07), 0.006, 0.0012, 12)
    # edge trim
    box("chrome", (0, PLATEN_TOP+0.0005, 0.35), (0.80, 0.003, 0.004))

def build_microchamber():
    group("MicroChamber")
    # frame around the opening
    for sx in (-1, 1):
        box("steel", (sx*0.272, 0.35, 0.31), (0.014, 0.29, 0.014))
    box("steel", (0, 0.49, 0.31), (0.55, 0.014, 0.014))
    box("steel", (0, 0.21, 0.31), (0.55, 0.014, 0.014))
    box("steel", (0, 0.35, 0.31), (0.004, 0.28, 0.004))      # center bar of the access door
    box("glass", (0, 0.35, 0.312), (0.53, 0.27, 0.002))      # glass door pane
    # door hinges / latches
    for sx in (-1, 1):
        for y in (0.26, 0.44):
            cylinder("chrome", (sx*0.272, y, 0.322), 0.007, 0.03, 12, "y")
    cylinder("black", (0.0, 0.35, 0.32), 0.01, 0.012, 16, "z")

def build_stage():
    group("RollOutStage")
    z = TRAY_Z
    box("steel", (0, 0.215, z+0.04), (0.54, 0.014, 0.40))                        # tray
    box("dark", (0, 0.2265, z+0.235), (0.54, 0.03, 0.012))                       # front lip
    for sx in (-1, 1):
        box("dark", (sx*0.265, 0.2265, z+0.04), (0.012, 0.03, 0.40))             # side rails
        box("chrome", (sx*0.25, 0.200, 0.05), (0.014, 0.012, 0.55))              # slide rails
    # handle
    for sx in (-1, 1):
        cylinder("chrome", (sx*0.14, 0.222, z+0.275), 0.008, 0.05, 12, "z")
    cylinder("black", (0, 0.222, z+0.30), 0.011, 0.30, 16, "x")
    # labels
    box("label", (-0.17, 0.2225, z+0.20), (0.07, 0.001, 0.025), yaw=0)
    box("label", (0.17, 0.2225, z+0.20), (0.07, 0.001, 0.025))
    box("label", (0.0, 0.2225, z+0.215), (0.10, 0.001, 0.020))
    # XY-theta stack, raised so the chuck rises through the platen hole
    DY = 0.187
    cylinder("dark", (0, (0.222+0.4145)/2, z), 0.085, 0.4145-0.222, 48)                   # pedestal
    box("dark", (0, 0.250+DY, z), (0.24, 0.045, 0.24))
    box("steel", (0, 0.285+DY, z), (0.21, 0.025, 0.21))
    box("black", (0.0, 0.253+DY, z+0.121), (0.10, 0.03, 0.004))
    box("label", (0.0, 0.253+DY, z+0.1235), (0.08, 0.02, 0.001))
    cylinder("steel", (0, 0.3075+DY, z), 0.115, 0.020, 64)                                # theta ring
    cylinder("dark", (0, 0.3245+DY, z), 0.108, 0.014, 64)
    # chuck
    ytop = 0.3315 + DY
    cylinder("steel", (0, ytop+0.0105, z), 0.112, 0.021, 72)
    cylinder("chrome", (0, ytop+0.0215, z), 0.113, 0.002, 72)
    for k, r in enumerate((0.105, 0.080, 0.055, 0.030)):                                  # vacuum grooves
        cylinder("dark", (0, ytop+0.0225, z), r, 0.0008, 72)
        cylinder("steel", (0, ytop+0.0228, z), r-0.002, 0.0008, 72)
    # wafer
    wy = ytop + 0.0235
    cylinder("wafer", (0, wy+0.0015, z), WAFER_R, 0.003, 72)
    # flat at the front of the wafer (visual notch)
    box("steel", (0, wy+0.0016, z+WAFER_R-0.001), (0.03, 0.0032, 0.003))
    # die grid
    n = int(WAFER_R/DIE)
    for k in range(-n, n+1):
        c = k*DIE
        hc = math.sqrt(max(WAFER_R**2 - c**2, 0)) - 0.002
        if hc > 0.005:
            box("grid", (c, wy+0.0032, z), (0.0004, 0.0004, 2*hc))
            box("grid", (0, wy+0.0032, z+c), (2*hc, 0.0004, 0.0004))
    # chuck lifter / theta knob (on the pedestal)
    cylinder("black", (0.10, 0.285, z+0.05), 0.016, 0.03, 20, "x")
    cylinder("chrome", (0.12, 0.285, z+0.05), 0.010, 0.012, 20, "x")

def build_gantry():
    group("Gantry")
    for sx in (-1, 1):
        box("black", (sx*0.355, 0.755, -0.16), (0.075, 0.43, 0.26))              # uprights
        box("dark", (sx*0.355, 0.56, -0.025), (0.08, 0.03, 0.01))
    box("black", (0, 0.935, -0.16), (0.80, 0.10, 0.26))                          # crossbeam
    box("dark", (0, 0.935, -0.027), (0.78, 0.07, 0.006))                         # front rail plate
    box("chrome", (0, 0.905, -0.021), (0.72, 0.006, 0.006))                      # guide rail
    box("chrome", (0, 0.965, -0.021), (0.72, 0.006, 0.006))
    # top connector shelves with BNC/triax connectors
    for sx in (-1, 1):
        box("black", (sx*0.26, 1.0, -0.19), (0.22, 0.05, 0.20))
        box("dark", (sx*0.26, 1.0, -0.087), (0.22, 0.05, 0.006))
        for i in range(4):
            x = sx*0.26 + (i-1.5)*0.045
            cylinder("brass", (x, 1.0, -0.08), 0.009, 0.014, 16, "z")
            cylinder("dark", (x, 1.0, -0.073), 0.005, 0.006, 12, "z")
    # lever on left shelf
    cyl_between("chrome", (-0.33, 1.03, -0.14), (-0.28, 1.14, -0.20), 0.004, 0.004, 10)
    cylinder("black", (-0.28, 1.143, -0.205), 0.008, 0.016, 12)
    # small side knobs on pillars
    for sx in (-1, 1):
        cylinder("black", (sx*0.36, 0.64, 0.0), 0.02, 0.02, 20, "z")

def build_microscope():
    group("Microscope")
    box("black", (0, 0.84, -0.10), (0.16, 0.52, 0.17))                           # main column
    box("black", (0, 1.115, -0.10), (0.18, 0.06, 0.19))                          # top cap
    box("dark", (0, 0.66, -0.05), (0.07, 0.07, 0.12))                            # nose block
    # logo plate (white with blue triangle)
    box("label", (0, 1.02, -0.0145), (0.07, 0.05, 0.002))
    prism_tri_z = [(-0.020, 1.005), (0.020, 1.005), (0.0, 1.040)]
    pts = prism_tri_z
    # triangle on front face (XY plane): build manually
    a=(pts[0][0],pts[0][1],-0.0128); b=(pts[1][0],pts[1][1],-0.0128); c=(pts[2][0],pts[2][1],-0.0128)
    tri("blue", a, b, c, (0,0,-1),(0,0,-1),(0,0,-1))
    # binocular head
    box("dark", (0, 0.96, -0.01), (0.15, 0.10, 0.10))
    box("black", (0, 0.925, 0.025), (0.10, 0.05, 0.05))
    for sx in (-1, 1):
        p0 = (sx*0.03, 0.97, 0.03); p1 = (sx*0.045, 1.02, 0.10)
        cyl_between("black", p0, p1, 0.018, 0.018, 20)
        cyl_between("rubber", p1, _add(p1, _mul(_norm(_sub(p1,p0)), 0.025)), 0.023, 0.023, 20)
        cyl_between("glass", _add(p1, _mul(_norm(_sub(p1,p0)), 0.0255)), _add(p1, _mul(_norm(_sub(p1,p0)), 0.026)), 0.016, 0.016, 16)
    # side knobs on head
    for sx in (-1, 1):
        cylinder("black", (sx*0.095, 0.96, -0.01), 0.018, 0.02, 20, "x")
    # turret + objective
    cylinder("dark", (0, 0.635, -0.01), 0.040, 0.030, 32)
    cylinder("steel", (0, 0.612, 0.0), 0.026, 0.040, 28)
    cylinder("black", (0, 0.590, 0.0), 0.020, 0.008, 28)
    cyl_between("chrome", (0, 0.586, 0.0), (0, 0.570, 0.0), 0.016, 0.009, 24)
    cyl_between("glass", (0, 0.5695, 0.0), (0, 0.569, 0.0), 0.0085, 0.0085, 16)
    # second (lower magnification) objective on turret
    cyl_between("steel", (0.025, 0.612, -0.025), (0.025, 0.585, -0.025), 0.012, 0.008, 18)
    # light guide
    cyl_between("rubber", (0.0, 1.0, -0.195), (0.0, 1.1, -0.195), 0.007, 0.007, 10)
    tube("rubber", bezier((0.0,1.14,-0.12),(0.0,1.25,-0.12),(0.1,1.28,-0.20),(0.16,1.20,-0.24)), 0.006)
    # focus knobs on column sides
    for sx in (-1, 1):
        cylinder("black", (sx*0.09, 0.80, -0.10), 0.025, 0.02, 24, "x")
        cylinder("chrome", (sx*0.103, 0.80, -0.10), 0.012, 0.006, 20, "x")

POS_CONN = []   # connector positions for cabling

def positioner(name, x, z, s, tip):
    """One micro-positioner. s=+1 mounted on right side, -1 left. tip=(tx,tz) probe tip location."""
    group(name)
    y0 = PLATEN_TOP
    box("steel", (x, y0+0.006, z), (0.13, 0.012, 0.15))
    cylinder("dark", (x-s*0.04, y0+0.013, z+0.05), 0.01, 0.002, 12)
    box("dark", (x, y0+0.032, z), (0.105, 0.04, 0.125))
    box("steel", (x, y0+0.060, z), (0.092, 0.016, 0.112))
    box("black", (x, y0+0.090, z), (0.080, 0.044, 0.100))
    box("dark", (x-s*0.0, y0+0.118, z), (0.060, 0.012, 0.080))
    # micrometer knobs: X (side), Y (back), Z (top)
    cylinder("black", (x+s*0.063, y0+0.032, z), 0.021, 0.030, 24, "x")
    cylinder("chrome", (x+s*0.088, y0+0.032, z), 0.008, 0.040, 16, "x")
    cylinder("black", (x, y0+0.032, z-0.075), 0.021, 0.030, 24, "z")
    cylinder("chrome", (x, y0+0.032, z-0.100), 0.008, 0.040, 16, "z")
    cylinder("black", (x, y0+0.142, z), 0.020, 0.030, 24)
    cylinder("chrome", (x, y0+0.164, z), 0.008, 0.016, 16)
    for k in range(6):                                  # knurl lines on knobs
        a = 2*math.pi*k/6
        cylinder("dark", (x+s*0.063, y0+0.032+0.021*math.cos(a), z+0.021*math.sin(a)), 0.002, 0.030, 6, "x")
    # triax connector at the back
    cylinder("brass", (x, y0+0.090, z-0.060), 0.010, 0.020, 16, "z")
    POS_CONN.append((x, y0+0.090, z-0.076))
    # probe arm, holder and needle
    tx, tz = tip
    p0 = (x - s*0.03, y0+0.118, z+0.045)
    p1 = (tx + s*0.05, y0+0.052, tz)
    cyl_between("chrome", p0, p1, 0.0045, 0.0045, 12)
    cyl_between("steel", p1, (tx+s*0.012, y0+0.0345, tz), 0.0045, 0.0030, 12)
    cyl_between("chrome", (tx+s*0.012, y0+0.0345, tz), (tx, y0+0.0130, tz), 0.0030, 0.00035, 10)
    box("dark", (tx+s*0.05, y0+0.052, tz), (0.014, 0.010, 0.014))

def build_positioners():
    positioner("Positioner_L1", -0.255, 0.115, -1, (-0.012, 0.012))
    positioner("Positioner_L2", -0.275, -0.085, -1, (-0.020, -0.012))
    positioner("Positioner_R1", 0.255, 0.125, 1, (0.014, 0.010))
    positioner("Positioner_R2", 0.275, -0.030, 1, (0.020, -0.012))

def build_ring():
    group("OctagonRing")
    c = (0.285, PLATEN_TOP, -0.19)
    cylinder("steel", (c[0], c[1]+0.035, c[2]), 0.092, 0.070, 8, smooth=False)
    cylinder("dark", (c[0], c[1]+0.072, c[2]), 0.075, 0.006, 8, smooth=False)
    cylinder("black", (c[0], c[1]+0.060, c[2]), 0.062, 0.050, 32)                # inner well
    for k in range(16):                                                          # cooling fins
        a = 2*math.pi*(k+0.5)/16
        cylinder("chrome", (c[0]+0.078*math.cos(a), c[1]+0.040, c[2]+0.078*math.sin(a)), 0.0045, 0.060, 8)
    cylinder("steel", (c[0], c[1]+0.0725, c[2]), 0.030, 0.050, 8, smooth=False)  # center hub
    cylinder("chrome", (c[0], c[1]+0.100, c[2]), 0.022, 0.004, 24)
    for k in range(8):
        a = 2*math.pi*k/8
        cylinder("dark", (c[0]+0.085*math.cos(a), c[1]+0.0735, c[2]+0.085*math.sin(a)), 0.004, 0.002, 10)

def build_cables():
    group("Cables")
    # gantry connectors (front of the shelves) -> positioner connectors
    left_ports  = [(-0.26+(i-1.5)*0.045, 1.0, -0.07) for i in range(4)]
    right_ports = [( 0.26+(i-1.5)*0.045, 1.0, -0.07) for i in range(4)]
    pairs = [(left_ports[0], POS_CONN[1]), (left_ports[2], POS_CONN[0]), (right_ports[1], POS_CONN[2]), (right_ports[3], POS_CONN[3])]
    for src, dst in pairs:
        s = -1 if src[0] < 0 else 1
        pts = bezier(src, _add(src, (s*0.02, 0.0, 0.10)), _add(dst, (s*0.04, 0.16, -0.10)), dst, 22)
        tube("rubber", pts, 0.0042, 10)
        tube("black", pts[:3], 0.0055, 10)
        tube("black", pts[-3:], 0.0055, 10)
    # spare coax stubs on the unused ports
    for p in (left_ports[1], left_ports[3], right_ports[0], right_ports[2]):
        cyl_between("rubber", p, (p[0], p[1]-0.02, p[2]+0.04), 0.0035, 0.0035, 8, caps=False)

def build_controller():
    group("Controller")
    c = (-0.485, 0.075, 0.27)
    box("dark", c, (0.19, 0.06, 0.16))
    box("black", (c[0], c[1]+0.031, c[2]), (0.17, 0.004, 0.14))
    y = c[1] + 0.034
    box("black", (c[0]-0.01, y, c[2]-0.04), (0.10, 0.002, 0.045))               # LED window
    for i, ch in enumerate("915"):
        digit(ch, c[0]-0.035 + i*0.022 + (0.006 if i > 0 else 0), y+0.0012, c[2]-0.04)
    cylinder("display", (c[0]-0.0165, y+0.0012, c[2]-0.048), 0.0012, 0.0008, 8)  # colon dots
    cylinder("display", (c[0]-0.0165, y+0.0012, c[2]-0.032), 0.0012, 0.0008, 8)
    for ix in range(5):                                                          # buttons
        for iz in range(2):
            box("steel", (c[0]-0.06+ix*0.03, y+0.002, c[2]+0.015+iz*0.03), (0.018, 0.004, 0.018))
    box("label", (c[0]+0.07, y+0.0008, c[2]-0.05), (0.03, 0.001, 0.012))
    cylinder("rubber", (c[0]+0.095, c[1], c[2]-0.02), 0.006, 0.03, 8, "x")
    tube("rubber", bezier((c[0]+0.095,c[1],c[2]-0.02),(-0.36,0.04,0.22),(-0.34,0.04,0.30),(-0.30,0.08,0.38),12), 0.005)

def build_all():
    build_cabinet(); build_platen(); build_microchamber(); build_stage()
    build_gantry(); build_microscope(); build_positioners(); build_ring()
    build_cables(); build_controller()

# ------------------------------------------------------------------ GLB writer
def write_glb(path):
    buf = bytearray(); views = []; accs = []; meshes = []; nodes = []
    mat_names = list(MATERIALS)
    mats = []
    for n in mat_names:
        r, g, b, a, me, ro, em = MATERIALS[n]
        d = {"name": n, "doubleSided": True,
             "pbrMetallicRoughness": {"baseColorFactor": [r, g, b, a], "metallicFactor": me, "roughnessFactor": ro}}
        if a < 1: d["alphaMode"] = "BLEND"
        if em: d["emissiveFactor"] = list(em)
        mats.append(d)
    def pad():
        while len(buf) % 4: buf.append(0)
    for gname, mdict in GROUPS.items():
        prims = []
        for mname, (verts, idx) in mdict.items():
            if not verts: continue
            pad(); off = len(buf)
            for pos, nrm in verts: buf.extend(struct.pack("<6f", *pos, *nrm))
            views.append({"buffer": 0, "byteOffset": off, "byteLength": len(verts)*24, "byteStride": 24, "target": 34962})
            xs, ys, zs = zip(*[v[0] for v in verts])
            accs.append({"bufferView": len(views)-1, "componentType": 5126, "count": len(verts), "type": "VEC3",
                         "min": [min(xs), min(ys), min(zs)], "max": [max(xs), max(ys), max(zs)]})
            accs.append({"bufferView": len(views)-1, "byteOffset": 12, "componentType": 5126, "count": len(verts), "type": "VEC3"})
            pa = len(accs)-2
            pad(); off = len(buf)
            buf.extend(struct.pack("<%dI" % len(idx), *idx))
            views.append({"buffer": 0, "byteOffset": off, "byteLength": len(idx)*4, "target": 34963})
            accs.append({"bufferView": len(views)-1, "componentType": 5125, "count": len(idx), "type": "SCALAR"})
            prims.append({"attributes": {"POSITION": pa, "NORMAL": pa+1}, "indices": len(accs)-1,
                          "material": mat_names.index(mname)})
        meshes.append({"name": gname, "primitives": prims})
        nodes.append({"name": gname, "mesh": len(meshes)-1})
    pad()
    nodes.insert(0, {"name": "SummitProbeStation", "children": list(range(1, len(nodes)+1))})
    doc = {"asset": {"version": "2.0", "generator": "make_probe_station_glb.py v2"},
           "scene": 0, "scenes": [{"nodes": [0]}], "nodes": nodes, "meshes": meshes,
           "materials": mats, "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(buf)}]}
    # node mesh indices were assigned before the root insert; fix up (children keep order)
    js = json.dumps(doc).encode(); js += b" " * ((4 - len(js) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(buf)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))
    return total, sum(len(v[0])//3 for g in GROUPS.values() for v in g.values())

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "summit_probe_station.glb"
    build_all()
    size, tris = write_glb(out)
    print(f"Wrote {out}: {size/1024:.0f} KB, {tris} triangles, {len(GROUPS)} parts")
