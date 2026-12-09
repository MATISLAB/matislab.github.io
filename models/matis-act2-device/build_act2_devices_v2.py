#!/usr/bin/env python3
"""
MATIS Lab - Act II Refined Device Models v2 (build_act2_devices_v2.py)
Dependencies: numpy, pillow (PIL), geom_core.py (your existing file, unchanged)

Drop-in replacement for build_act2_devices.py. Same four filenames, same plug-and-play
contract (base at y=0, centred, +Z primary face, original Anchor_* names kept), plus the
extra geometry the physics needs (see act2_device_physics.py):

  hfox-rram.glb                    clean MIM cube (no filament, as in your Act 1->2 plan)
  hfox-rram-filament.glb           24 Fil_Slice_xx frusta (0.5 nm each, root at BE, necked near tip)
                                   + oxygen-vacancy cloud + Anchor_Gap_Tip. Overlay at same origin.
  fefet-hzo.glb                    TiN gate / HZO / SiO2 IL / p-Si, spacers, silicide, contact plugs,
                                   emissive Inversion_Channel, 25 individually rotatable
                                   Dipole_rXcY arrow nodes (5x5 domain map)
  aos-fet.glb                      bottom-gate AOS TFT: Au back gate, high-k, translucent AOS slab with
                                   atomic lattice, emissive Accumulation_Layer, electron lane anchors
  siox-volatile-rram.glb           clean Ag / SiO2-x / Pt cube
  siox-volatile-rram-filament.glb  12 AgFil_Seg_xx dendrite segments + 12 Ag_Cluster_xx nanoparticles,
                                   root at the Ag TE and growing toward the Pt BE
  act2_manifest.json               dimensions, nm->scene scale, node groups, anchors, physics mapping

Thickness note: real layers are 1-12 nm. Scene units are exaggerated, but every layer keeps
its true ordering and the key ratios (FE:IL ~ 11:1, HfOx 12 nm = 1.12 units); the manifest
gives the exact nm->scene mapping so Three.js can place the physics gap g(t) correctly.

Usage:
    python3 build_act2_devices_v2.py --out ./public/models
"""

import argparse
import json
import math
import os
import struct

import numpy as np
from PIL import Image, ImageDraw

from geom_core import (
    GLBSceneBuilder,
    _flat_normals_with_uv,
    chamfer_box,
    merge_meshes,
    plain_box,
    spline_tube,
    textured_quad,
    transform_mesh,
)


# =============================================================================
# 1. New mesh primitives (all return the geom_core mesh tuple (v, n, uv, idx))
# =============================================================================

def lathe(profile, segments=28, cap_ends=True):
    """Surface of revolution about +Y. profile = [(radius, y), ...] ordered bottom -> top.
    Smooth shading around the axis, one normal per profile segment (ideal for frusta / necks)."""
    prof = np.asarray(profile, dtype=np.float64)
    K = len(prof)
    V, N, UV, I = [], [], [], []
    for k in range(K - 1):
        r0, y0 = prof[k]
        r1, y1 = prof[k + 1]
        dr, dy = r1 - r0, y1 - y0
        L = math.hypot(dr, dy) or 1e-9
        nr, ny = dy / L, -dr / L
        base = len(V)
        for j in range(segments + 1):
            a = 2.0 * math.pi * j / segments
            c, s = math.cos(a), math.sin(a)
            V.append([r0 * c, y0, r0 * s]); N.append([nr * c, ny, nr * s]); UV.append([j / segments, k / (K - 1)])
            V.append([r1 * c, y1, r1 * s]); N.append([nr * c, ny, nr * s]); UV.append([j / segments, (k + 1) / (K - 1)])
        for j in range(segments):
            a_, b_, c_, d_ = base + 2 * j, base + 2 * j + 1, base + 2 * j + 2, base + 2 * j + 3
            I.extend([a_, d_, c_, a_, b_, d_])
    parts = [(np.array(V, np.float32), np.array(N, np.float32), np.array(UV, np.float32), np.array(I, np.uint32))]

    def cap(r, y, up):
        ang = np.linspace(0, 2 * math.pi, segments, endpoint=False)
        ring = [[r * math.cos(a), y, r * math.sin(a)] for a in ang]
        verts = np.array([[0.0, y, 0.0]] + ring, dtype=np.float32)
        tris = []
        for k in range(segments):
            kn = (k + 1) % segments
            tris.append([0, 1 + kn, 1 + k] if up else [0, 1 + k, 1 + kn])
        return _flat_normals_with_uv(verts, np.array(tris, dtype=np.uint32))

    if cap_ends:
        if prof[0][0] > 1e-6:
            parts.append(cap(prof[0][0], prof[0][1], up=False))
        if prof[-1][0] > 1e-6:
            parts.append(cap(prof[-1][0], prof[-1][1], up=True))
    return merge_meshes(parts)


def cyl(r_bot, r_top, height, segments=28):
    """Capped cylinder / cone centred on the origin along Y, built on lathe() so the side walls
    face outward (geom_core.cylinder smooth sides currently wind inward and get back-face culled)."""
    return lathe([(r_bot, -height * 0.5), (r_top, height * 0.5)], segments=segments, cap_ends=True)


def icosphere(radius=0.05, subdiv=1):
    t = (1.0 + math.sqrt(5.0)) / 2.0
    verts = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
             (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
             (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5),
             (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    verts = [np.array(v, dtype=np.float64) / np.linalg.norm(v) for v in verts]
    for _ in range(subdiv):
        cache, nf = {}, []

        def mid(i, j):
            key = (min(i, j), max(i, j))
            if key not in cache:
                m = (verts[i] + verts[j]) * 0.5
                verts.append(m / np.linalg.norm(m))
                cache[key] = len(verts) - 1
            return cache[key]

        for a, b, c in faces:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            nf.extend([(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)])
        faces = nf
    V = np.array(verts, dtype=np.float32)
    uv = np.stack([0.5 + np.arctan2(V[:, 2], V[:, 0]) / (2 * math.pi), 0.5 - np.arcsin(np.clip(V[:, 1], -1, 1)) / math.pi], 1)
    return (V * radius, V.copy(), uv.astype(np.float32), np.array(faces, dtype=np.uint32).ravel())


def arrow_up(length=0.34, shaft_r=0.028, head_r=0.062, head_len=0.12, segments=14):
    """Polarisation arrow along +Y, centred on the origin (rotate the node by pi about Z to flip P)."""
    shaft_len = length - head_len
    shaft = transform_mesh(cyl(shaft_r, shaft_r, shaft_len, segments=segments),
                           translate=(0.0, -length * 0.5 + shaft_len * 0.5, 0.0))
    head = transform_mesh(cyl(head_r, 0.002, head_len, segments=segments),
                          translate=(0.0, length * 0.5 - head_len * 0.5, 0.0))
    return merge_meshes([shaft, head])


def make_cube_edge_frame(w, h, d, bar_t=0.024):
    """12-strut frame outlining a glass cube without obstructing the interior."""
    hx, hy, hz = w * 0.5, h * 0.5, d * 0.5
    parts = []
    for sx in (-1, 1):
        for sz in (-1, 1):
            parts.append(transform_mesh(plain_box(bar_t, h, bar_t), translate=(sx * hx, 0.0, sz * hz)))
    for sy in (-1, 1):
        for sz in (-1, 1):
            parts.append(transform_mesh(plain_box(w + bar_t, bar_t, bar_t), translate=(0.0, sy * hy, sz * hz)))
    for sy in (-1, 1):
        for sx in (-1, 1):
            parts.append(transform_mesh(plain_box(bar_t, bar_t, d + bar_t), translate=(sx * hx, sy * hy, 0.0)))
    return merge_meshes(parts)


def make_aos_lattice_texture():
    """Transparent amorphous-oxide network: cobalt-blue cations + gold oxygen anions + bonds."""
    W, H = 512, 512
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(17)
    cols, rows = 14, 14
    dx, dy = W / cols, H / rows
    pts = []
    for r in range(rows + 1):
        pts.append([((c + (0.5 if r % 2 else 0.0)) * dx + rng.uniform(-3.2, 3.2), r * dy + rng.uniform(-3.2, 3.2))
                    for c in range(cols + 1)])
    for r in range(rows):
        for c in range(cols):
            p0 = pts[r][c]
            nb = [pts[r][c + 1], pts[r + 1][c]]
            if r % 2 == 0 and c > 0:
                nb.append(pts[r + 1][c - 1])
            elif r % 2 == 1 and c + 1 <= cols:
                nb.append(pts[r + 1][c + 1])
            for pn in nb:
                d.line([p0, pn], fill=(125, 195, 245, 215), width=3)
    for r in range(rows + 1):
        for c in range(cols + 1):
            x, y = pts[r][c]
            ox = ((r + c) % 2 == 0)
            rad = 7 if ox else 9
            fill, outl, hi = ((242, 188, 48, 255), (168, 112, 18, 255), (255, 242, 185, 255)) if ox else \
                             ((42, 108, 232, 255), (18, 52, 142, 255), (168, 210, 255, 255))
            d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=fill, outline=outl, width=2)
            d.ellipse([x - rad * 0.45, y - rad * 0.55, x + rad * 0.15, y - rad * 0.05], fill=hi)
    return img


def make_octa_atom(radius=0.042):
    verts = np.array([[0, radius, 0], [radius, 0, 0], [0, 0, radius], [-radius, 0, 0], [0, 0, -radius], [0, -radius, 0]],
                     dtype=np.float32)
    tris = np.array([[0, 2, 1], [0, 3, 2], [0, 4, 3], [0, 1, 4], [5, 1, 2], [5, 2, 3], [5, 3, 4], [5, 4, 1]],
                    dtype=np.uint32)
    return _flat_normals_with_uv(verts, tris)


# =============================================================================
# 2. GLB post-processing: node instances (shared mesh, own translation) + validation
# =============================================================================

def _read_glb(path):
    data = open(path, "rb").read()
    jlen, _ = struct.unpack("<II", data[12:20])
    gj = json.loads(data[20:20 + jlen].decode("utf-8"))
    off = 20 + jlen
    blen, _ = struct.unpack("<II", data[off:off + 8])
    return gj, data[off + 8:off + 8 + blen]


def _write_glb(path, gj, binchunk):
    jb = json.dumps(gj, separators=(",", ":")).encode("utf-8")
    jb += b" " * ((4 - len(jb) % 4) % 4)
    total = 12 + 8 + len(jb) + 8 + len(binchunk)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(jb), 0x4E4F534A))
        f.write(jb)
        f.write(struct.pack("<II", len(binchunk), 0x004E4942))
        f.write(binchunk)


def add_instances(path, instances, hide_sources=()):
    """instances = [(new_node_name, source_mesh_node_name, (x, y, z))]. Each new node shares the
    source mesh data (no duplication) and carries its own translation, so Three.js can rotate or
    tint every instance independently around its own centre."""
    gj, binchunk = _read_glb(path)
    idx = {n.get("name"): i for i, n in enumerate(gj["nodes"])}
    for new, src, t in instances:
        gj["nodes"].append({"name": new, "mesh": gj["nodes"][idx[src]]["mesh"],
                            "translation": [float(t[0]), float(t[1]), float(t[2])]})
    hidden = set(hide_sources)
    gj["scenes"][0]["nodes"] = [i for i, n in enumerate(gj["nodes"]) if n.get("name") not in hidden]
    _write_glb(path, gj, binchunk)


def validate_glb(path):
    """Structural check: every accessor lies inside its bufferView, every bufferView inside the BIN."""
    gj, binchunk = _read_glb(path)
    size = {5126: 4, 5125: 4, 5123: 2}
    ncomp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
    for bv in gj["bufferViews"]:
        assert bv["byteOffset"] + bv["byteLength"] <= len(binchunk), "bufferView out of range"
    for a in gj["accessors"]:
        bv = gj["bufferViews"][a["bufferView"]]
        assert a["count"] * size[a["componentType"]] * ncomp[a["type"]] <= bv["byteLength"], "accessor overflow"
    for n in gj["nodes"]:
        if "mesh" in n:
            assert n["mesh"] < len(gj["meshes"])
    return True


# =============================================================================
# 3. Shared material palette
# =============================================================================

def register_device_materials(b: GLBSceneBuilder):
    b.add_material("MAT_Substrate_pSi",      (0.74, 0.75, 0.77, 1.0), metallic=0.30, roughness=0.42)
    b.add_material("MAT_Substrate_Purple",   (0.36, 0.16, 0.44, 1.0), metallic=0.32, roughness=0.34)
    b.add_material("MAT_Metal_NavyBE",       (0.10, 0.14, 0.30, 1.0), metallic=0.86, roughness=0.22)
    b.add_material("MAT_Metal_BurgundyTE",   (0.54, 0.11, 0.14, 1.0), metallic=0.84, roughness=0.24)
    b.add_material("MAT_Metal_DopedSD",      (0.16, 0.22, 0.34, 1.0), metallic=0.65, roughness=0.32)
    b.add_material("MAT_Metal_GateNavy",     (0.08, 0.14, 0.26, 1.0), metallic=0.88, roughness=0.20)
    b.add_material("MAT_Metal_Gold",         (0.94, 0.72, 0.18, 1.0), metallic=0.96, roughness=0.16)
    b.add_material("MAT_Metal_Silver",       (0.84, 0.86, 0.89, 1.0), metallic=0.95, roughness=0.16)
    b.add_material("MAT_Metal_CobaltAtom",   (0.18, 0.44, 0.92, 1.0), metallic=0.85, roughness=0.18)
    b.add_material("MAT_Metal_AgCluster",    (0.90, 0.92, 0.95, 1.0), metallic=1.00, roughness=0.10)
    b.add_material("MAT_Metal_CubeFrame",    (0.58, 0.68, 0.86, 1.0), metallic=0.90, roughness=0.22)
    b.add_material("MAT_Metal_CubeFrameAg",  (0.76, 0.84, 0.86, 1.0), metallic=0.92, roughness=0.20)
    b.add_material("MAT_Glass_CubeClear",    (0.42, 0.72, 1.00, 0.16), metallic=0.05, roughness=0.06, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_DiffusiveCube", (0.52, 0.88, 0.72, 0.16), metallic=0.05, roughness=0.06, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_TiOx_OEL",     (0.96, 0.68, 0.30, 0.34), metallic=0.05, roughness=0.10, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_IL_Mint",      (0.34, 0.90, 0.76, 0.48), metallic=0.05, roughness=0.10, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_FE_HZO",       (0.76, 0.78, 0.84, 0.30), metallic=0.08, roughness=0.12, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_HighK",        (0.24, 0.68, 0.96, 0.42), metallic=0.05, roughness=0.08, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_Spacer_SiN",   (0.55, 0.58, 0.64, 0.55), metallic=0.05, roughness=0.20, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_AOS_Slab",     (0.30, 0.78, 0.70, 0.20), metallic=0.05, roughness=0.10, alpha_mode="BLEND", double_sided=True)
    # Emissive "physics" materials (Three.js can modulate emissiveIntensity from the simulation JSON)
    b.add_material("MAT_Emissive_Filament",  (1.00, 0.52, 0.12, 1.0), metallic=0.30, roughness=0.35, emissive=(1.0, 0.42, 0.06))
    b.add_material("MAT_Emissive_Vo",        (1.00, 0.84, 0.30, 1.0), metallic=0.10, roughness=0.40, emissive=(0.95, 0.70, 0.12))
    b.add_material("MAT_Emissive_Inversion", (0.30, 0.90, 1.00, 0.85), metallic=0.00, roughness=0.30, emissive=(0.10, 0.75, 1.00),
                   alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Emissive_Accumulation", (0.35, 1.00, 0.85, 0.85), metallic=0.00, roughness=0.30, emissive=(0.12, 0.95, 0.75),
                   alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Emissive_Dipole",    (0.20, 0.88, 0.45, 1.0), metallic=0.10, roughness=0.35, emissive=(0.05, 0.55, 0.22))


# =============================================================================
# 4. Device 1: HfOx filamentary RRAM (+ filament overlay)
# =============================================================================

W_CUBE, D_CUBE = 2.20, 2.20
ELEC_H, OX_H = 0.34, 1.12
TOX_NM = 12.0
FIL_SLICES = 24                      # 12 nm / 0.5 nm


def _mim_cube(b, name_be, name_ox, name_te, mat_ox, mat_frame, mat_te, ox_label):
    cy = ELEC_H + OX_H * 0.5
    b.add_mesh(name_be, transform_mesh(chamfer_box(W_CUBE, ELEC_H, D_CUBE, 0.032), translate=(0.0, ELEC_H * 0.5, 0.0)),
               "MAT_Metal_NavyBE")
    b.add_mesh(ox_label, transform_mesh(plain_box(W_CUBE - 0.04, OX_H, D_CUBE - 0.04), translate=(0.0, cy, 0.0)), mat_ox)
    b.add_mesh("Oxide_Cube_Frame",
               transform_mesh(make_cube_edge_frame(W_CUBE - 0.03, OX_H, D_CUBE - 0.03, 0.024), translate=(0.0, cy, 0.0)),
               mat_frame)
    te_y = ELEC_H + OX_H + ELEC_H * 0.5
    b.add_mesh(name_te, transform_mesh(chamfer_box(W_CUBE, ELEC_H, D_CUBE, 0.032), translate=(0.0, te_y, 0.0)), mat_te)
    b.add_anchor("Anchor_BE_Interface", (0.0, ELEC_H, 0.0))
    b.add_anchor("Anchor_Cavity_Center", (0.0, cy, 0.0))
    b.add_anchor("Anchor_TE_Interface", (0.0, ELEC_H + OX_H, 0.0))
    b.add_anchor("Anchor_Crossbar_Origin", (0.0, cy, 0.0))
    b.add_anchor("Anchor_Camera_Focus", (0.0, cy, 0.0))


def build_hfox_rram(out_path):
    b = GLBSceneBuilder("HfOx_3Layer_MIM_Cube")
    register_device_materials(b)
    _mim_cube(b, "BE_BottomElectrode", "Oxide_Cube_HfOx", "TE_TopElectrode",
              "MAT_Glass_CubeClear", "MAT_Metal_CubeFrame", "MAT_Metal_BurgundyTE", "Oxide_Cube_HfOx")
    # Thin TiOx-like oxygen-exchange layer hugging the TE (the oxygen scavenger that makes V_O)
    b.add_mesh("OEL_TiOx_Layer",
               transform_mesh(plain_box(W_CUBE - 0.06, 0.07, D_CUBE - 0.06), translate=(0.0, ELEC_H + OX_H - 0.035 - 0.002, 0.0)),
               "MAT_Glass_TiOx_OEL")
    return b.export_glb(out_path)


def build_hfox_filament(out_path, seed=11):
    """Filament overlay. Slice i spans [i, i+1] * 0.5 nm up from the BE. Visible slices for a
    simulated gap g(nm):  n = floor((TOX_NM - g) / 0.5).  Radius profile: wide root, neck near the tip
    (the constriction where Joule heating concentrates), slight flare at the very tip."""
    b = GLBSceneBuilder("HfOx_Filament_Overlay")
    register_device_materials(b)
    dh = OX_H / FIL_SLICES

    def radius_at(u):                               # u: 0 (BE) .. 1 (TE side)
        root = 0.150 * (1.0 - u) ** 0.65 + 0.062
        neck = 0.030 * math.exp(-((u - 0.80) / 0.10) ** 2)
        return max(root - neck, 0.028)

    for i in range(FIL_SLICES):
        u0, u1 = i / FIL_SLICES, (i + 1) / FIL_SLICES
        y0 = ELEC_H + i * dh
        m = lathe([(radius_at(u0), y0), (radius_at(u1), y0 + dh)], segments=24, cap_ends=(i == 0 or i == FIL_SLICES - 1))
        b.add_mesh(f"Fil_Slice_{i:02d}", m, "MAT_Emissive_Filament")

    # Oxygen-vacancy cloud: denser near the TE/OEL side where V_O are generated, thinning toward the BE
    rng = np.random.default_rng(seed)
    vo = []
    unit = icosphere(0.016, 0)
    for _ in range(90):
        y = ELEC_H + OX_H * (1.0 - rng.beta(1.0, 2.2))
        r = abs(rng.normal(0.0, 0.42))
        a = rng.uniform(0, 2 * math.pi)
        x, z = r * math.cos(a), r * math.sin(a)
        if abs(x) < 0.95 and abs(z) < 0.95:
            vo.append(transform_mesh(unit, translate=(x, y, z)))
    b.add_mesh("Vacancies_Vo", merge_meshes(vo), "MAT_Emissive_Vo")

    b.add_anchor("Anchor_Fil_Root", (0.0, ELEC_H, 0.0))
    b.add_anchor("Anchor_Fil_Neck", (0.0, ELEC_H + OX_H * 0.80, 0.0))
    b.add_anchor("Anchor_Gap_Tip", (0.0, ELEC_H + OX_H, 0.0))
    return b.export_glb(out_path)


# =============================================================================
# 5. Device 2: HZO FeFET (MFIS)
# =============================================================================

FE_Y0, FE_Y1 = 0.72, 1.48          # FE 10 nm
IL_Y0, IL_Y1 = 0.65, 0.72          # IL  ~1 nm (exaggerated, FE:IL ~ 11:1)
GATE_Y1 = 1.82
DIPOLE_GRID = 5


def build_fefet_hzo(out_path):
    b = GLBSceneBuilder("FeFET_HZO_Stack")
    register_device_materials(b)

    psi_lower = transform_mesh(chamfer_box(3.60, 0.34, 2.50, 0.04), translate=(0.0, 0.17, 0.0))
    psi_chan = transform_mesh(chamfer_box(1.48, 0.32, 2.48, 0.03), translate=(0.0, 0.48, 0.0))
    b.add_mesh("Substrate_pSi", merge_meshes([psi_lower, psi_chan]), "MAT_Substrate_pSi")

    b.add_mesh("Source_Drain_Doped", merge_meshes([
        transform_mesh(chamfer_box(1.06, 0.31, 2.46, 0.03), translate=(-1.27, 0.495, 0.0)),
        transform_mesh(chamfer_box(1.06, 0.31, 2.46, 0.03), translate=(+1.27, 0.495, 0.0)),
    ]), "MAT_Metal_DopedSD")

    b.add_mesh("Source_Drain_Silicide", merge_meshes([
        transform_mesh(chamfer_box(0.84, 0.07, 2.16, 0.02), translate=(-1.30, 0.685, 0.0)),
        transform_mesh(chamfer_box(0.84, 0.07, 2.16, 0.02), translate=(+1.30, 0.685, 0.0)),
    ]), "MAT_Metal_Silver")

    plugs = []
    for sx in (-1, 1):
        plugs.append(transform_mesh(cyl(0.13, 0.13, 0.46), translate=(sx * 1.30, 0.97, 0.0)))
        plugs.append(transform_mesh(cyl(0.19, 0.19, 0.05), translate=(sx * 1.30, 1.225, 0.0)))
    b.add_mesh("Contact_Plugs_SD", merge_meshes(plugs), "MAT_Metal_Gold")

    b.add_mesh("Spacers_SiN", merge_meshes([
        transform_mesh(chamfer_box(0.12, GATE_Y1 - 0.65 - 0.34, 2.40, 0.015), translate=(sx * 0.80, 0.65 + (GATE_Y1 - 0.65 - 0.34) * 0.5, 0.0))
        for sx in (-1, 1)]), "MAT_Glass_Spacer_SiN")

    # Inversion channel: emissive sheet just under the IL, bridging S -> D (scale alpha/Y from Qinv(t))
    b.add_mesh("Inversion_Channel",
               transform_mesh(chamfer_box(1.70, 0.018, 2.34, 0.006), translate=(0.0, 0.659, 0.0)),
               "MAT_Emissive_Inversion")

    b.add_mesh("Interfacial_Layer_IL",
               transform_mesh(chamfer_box(1.48, IL_Y1 - IL_Y0, 2.46, 0.015), translate=(0.0, 0.5 * (IL_Y0 + IL_Y1), 0.0)),
               "MAT_Glass_IL_Mint")
    b.add_mesh("Ferroelectric_HZO",
               transform_mesh(chamfer_box(1.44, FE_Y1 - FE_Y0, 2.42, 0.03), translate=(0.0, 0.5 * (FE_Y0 + FE_Y1), 0.0)),
               "MAT_Glass_FE_HZO")
    b.add_mesh("Gate_Cap_TiN",
               transform_mesh(chamfer_box(1.48, GATE_Y1 - FE_Y1, 2.46, 0.04), translate=(0.0, 0.5 * (FE_Y1 + GATE_Y1), 0.0)),
               "MAT_Metal_GateNavy")
    b.add_mesh("Gate_Contact_Stub",
               transform_mesh(cyl(0.15, 0.15, 0.16), translate=(0.0, GATE_Y1 + 0.08, 0.0)),
               "MAT_Metal_Gold")

    # 5x5 ferroelectric domain map: one arrow mesh, 25 instance nodes (Dipole_rXcY), each rotatable
    b.add_mesh("Dipole_Arrow", arrow_up(), "MAT_Emissive_Dipole")
    cy = 0.5 * (FE_Y0 + FE_Y1)
    xs = np.linspace(-0.50, 0.50, DIPOLE_GRID)
    zs = np.linspace(-0.92, 0.92, DIPOLE_GRID)
    inst, grid = [], []
    for r, zr in enumerate(zs):
        for c, xc in enumerate(xs):
            inst.append((f"Dipole_r{r}c{c}", "Dipole_Arrow", (xc, cy, zr)))
            grid.append((f"Dipole_r{r}c{c}", [float(xc), float(cy), float(zr)]))

    b.add_anchor("Anchor_FE_Cavity_Center", (0.0, cy, 0.0))
    b.add_anchor("Anchor_Channel_Center", (0.0, 0.66, 0.0))
    b.add_anchor("Anchor_Source_Edge", (-0.74, 0.66, 0.0))
    b.add_anchor("Anchor_Drain_Edge", (+0.74, 0.66, 0.0))
    b.add_anchor("Anchor_Gate_Top", (0.0, GATE_Y1, 0.0))
    b.add_anchor("Anchor_Camera_Focus", (0.0, 1.05, 0.0))
    res = b.export_glb(out_path)
    add_instances(out_path, inst, hide_sources=("Dipole_Arrow",))
    return res, grid


# =============================================================================
# 6. Device 3: Back-gated AOS TFT
# =============================================================================

def build_aos_fet(out_path):
    b = GLBSceneBuilder("AOS_BackGated_Transistor")
    register_device_materials(b)
    b.add_texture_pil("Tex_AOSLattice", make_aos_lattice_texture())
    b.add_material("MAT_Channel_AOS_Sheet", (1.0, 1.0, 1.0, 1.0), metallic=0.25, roughness=0.22,
                   alpha_mode="BLEND", double_sided=True, base_texture="Tex_AOSLattice")

    sub_bot = transform_mesh(chamfer_box(3.80, 0.24, 2.40, 0.04), translate=(0.0, 0.12, 0.0))
    sub_left = transform_mesh(chamfer_box(1.20, 0.22, 2.40, 0.03), translate=(-1.30, 0.33, 0.0))
    sub_right = transform_mesh(chamfer_box(1.20, 0.22, 2.40, 0.03), translate=(+1.30, 0.33, 0.0))
    b.add_mesh("Substrate_Si_Purple", merge_meshes([sub_bot, sub_left, sub_right]), "MAT_Substrate_Purple")
    b.add_mesh("BackGate_Patterned_Au", transform_mesh(chamfer_box(1.38, 0.20, 2.42, 0.025), translate=(0.0, 0.34, 0.0)),
               "MAT_Metal_Gold")
    b.add_mesh("Gate_Dielectric_HighK", transform_mesh(chamfer_box(3.76, 0.22, 2.36, 0.035), translate=(0.0, 0.55, 0.0)),
               "MAT_Glass_HighK")
    b.add_mesh("Adhesion_Pads_Ti", merge_meshes([
        transform_mesh(chamfer_box(0.98, 0.09, 2.16, 0.02), translate=(sx * 1.32, 0.705, 0.0)) for sx in (-1, 1)]),
        "MAT_Metal_Silver")
    b.add_mesh("Source_Drain_Au", merge_meshes([
        transform_mesh(chamfer_box(0.84, 0.36, 1.98, 0.045), translate=(sx * 1.34, 0.93, 0.0)) for sx in (-1, 1)]),
        "MAT_Metal_Gold")

    # Translucent AOS film (10 nm) with the atomic lattice inside, plus the gate-induced electron sheet
    b.add_mesh("AOS_Channel_Slab", transform_mesh(plain_box(1.86, 0.10, 1.88), translate=(0.0, 0.72, 0.0)),
               "MAT_Glass_AOS_Slab")
    b.add_mesh("Accumulation_Layer", transform_mesh(plain_box(1.86, 0.014, 1.88), translate=(0.0, 0.673, 0.0)),
               "MAT_Emissive_Accumulation")
    sheet_bot = transform_mesh(textured_quad(1.86, 1.88), translate=(0.0, 0.695, 0.0), rotate_xyz=(-math.pi / 2, 0, 0))
    sheet_top = transform_mesh(textured_quad(1.86, 1.88), translate=(0.0, 0.765, 0.0), rotate_xyz=(-math.pi / 2, 0, 0))
    b.add_mesh("AOS_Channel_Lattice_Sheets", merge_meshes([sheet_bot, sheet_top]), "MAT_Channel_AOS_Sheet")

    rng = np.random.default_rng(7)
    unit_o, unit_m = make_octa_atom(0.036), make_octa_atom(0.046)
    gold, blue = [], []
    for ix in range(8):
        for iz in range(7):
            ax = -0.78 + ix * (1.56 / 7.0) + rng.uniform(-0.03, 0.03)
            az = -0.78 + iz * (1.56 / 6.0) + rng.uniform(-0.03, 0.03)
            ay = 0.74 + rng.uniform(-0.025, 0.035)
            (gold if (ix + iz) % 2 == 0 else blue).append(transform_mesh(unit_o if (ix + iz) % 2 == 0 else unit_m,
                                                                         translate=(ax, ay, az)))
    b.add_mesh("AOS_Atoms_Oxygen_Au", merge_meshes(gold), "MAT_Metal_Gold")
    b.add_mesh("AOS_Atoms_Cation_Blue", merge_meshes(blue), "MAT_Metal_CobaltAtom")

    b.add_anchor("Anchor_Channel_Center", (0.0, 0.76, 0.0))
    b.add_anchor("Anchor_Source_Edge", (-0.88, 0.69, 0.0))
    b.add_anchor("Anchor_Drain_Edge", (+0.88, 0.69, 0.0))
    b.add_anchor("Anchor_BackGate_Center", (0.0, 0.34, 0.0))
    b.add_anchor("Anchor_Camera_Focus", (0.0, 0.68, 0.0))
    for k, z in enumerate(np.linspace(-0.72, 0.72, 5)):          # electron drift lanes (S -> D)
        b.add_anchor(f"Anchor_Electron_Lane_{k}", (-0.88, 0.69, float(z)))
    return b.export_glb(out_path)


# =============================================================================
# 7. Device 4: SiOx/Ag diffusive memristor (+ Ag dendrite overlay)
# =============================================================================

AG_SEGS = 12


def build_siox_volatile_rram(out_path):
    b = GLBSceneBuilder("SiOx_3Layer_MIM_Cube")
    register_device_materials(b)
    _mim_cube(b, "BE_Inert_Pt", "Oxide_Cube_SiOx", "TE_Active_Ag",
              "MAT_Glass_DiffusiveCube", "MAT_Metal_CubeFrameAg", "MAT_Metal_Silver", "Oxide_Cube_SiOx")
    return b.export_glb(out_path)


def build_siox_filament(out_path, seed=5):
    """Ag dendrite grown from the Ag TE toward the Pt BE. Segment i (0 = at the TE) is visible when
    the simulated gap g gives bridged length L = gmax_nm - g (see manifest); Ag_Cluster_i are the
    nanoparticles that coalesce into the bridge and dissolve first when the device relaxes."""
    b = GLBSceneBuilder("SiOx_Ag_Dendrite_Overlay")
    register_device_materials(b)
    rng = np.random.default_rng(seed)
    y_top, y_bot = ELEC_H + OX_H, ELEC_H
    ys = np.linspace(y_top, y_bot, AG_SEGS + 1)
    wander = np.cumsum(rng.normal(0.0, 0.05, (AG_SEGS + 1, 2)), axis=0)
    wander -= np.linspace(0, 1, AG_SEGS + 1)[:, None] * wander[-1][None, :]         # land on the axis
    wander *= np.sin(np.linspace(0, math.pi, AG_SEGS + 1))[:, None]                  # pinned at both ends
    trunk = np.stack([wander[:, 0], ys, wander[:, 1]], axis=1)

    for i in range(AG_SEGS):
        t = i / (AG_SEGS - 1)
        r_seg = 0.040 - 0.016 * t
        a, c = trunk[i], trunk[i + 1]
        mid = 0.5 * (a + c) + np.array([rng.normal(0, 0.012), 0.0, rng.normal(0, 0.012)])
        parts = [spline_tube([a, mid, c], radius=r_seg, radial_seg=10, samples_per_seg=5)]
        for _ in range(rng.integers(1, 3)):                                           # side branches
            ang = rng.uniform(0, 2 * math.pi)
            d1 = np.array([math.cos(ang), -0.55, math.sin(ang)])
            d1 /= np.linalg.norm(d1)
            p0 = mid
            p1 = p0 + d1 * rng.uniform(0.06, 0.10)
            p2 = p1 + (d1 + np.array([rng.normal(0, .3), -0.2, rng.normal(0, .3)])) * rng.uniform(0.05, 0.09)
            parts.append(spline_tube([p0, p1, p2], radius=r_seg * 0.45, radial_seg=8, samples_per_seg=4))
        b.add_mesh(f"AgFil_Seg_{i:02d}", merge_meshes(parts), "MAT_Metal_AgCluster")

    for i in range(AG_SEGS):
        t = i / (AG_SEGS - 1)
        rad = 0.062 - 0.026 * t + rng.uniform(-0.006, 0.006)
        cpos = trunk[i] + np.array([rng.normal(0, 0.012), 0.0, rng.normal(0, 0.012)])
        b.add_mesh(f"Ag_Cluster_{i:02d}", transform_mesh(icosphere(rad, 1), translate=tuple(cpos)), "MAT_Metal_AgCluster")

    b.add_anchor("Anchor_Ag_Root", (0.0, y_top, 0.0))
    b.add_anchor("Anchor_Dendrite_Tip", (float(trunk[-1][0]), y_bot, float(trunk[-1][2])))
    b.add_anchor("Anchor_Cavity_Center", (0.0, 0.5 * (y_top + y_bot), 0.0))
    return b.export_glb(out_path)


# =============================================================================
# 8. Manifest + CLI
# =============================================================================

def build_manifest(dipole_grid):
    ox_nm_to_scene = OX_H / TOX_NM
    return {
        "generator": "MATIS Lab Act II refined device builder v2",
        "contract": {"base_y": 0.0, "centre": [0, 0], "primary_face": "+Z"},
        "devices": {
            "hfox_rram": {
                "files": {"base": "hfox-rram.glb", "overlay": "hfox-rram-filament.glb"},
                "physics_key": "hfox_rram",
                "size": [W_CUBE, ELEC_H * 2 + OX_H, D_CUBE],
                "oxide": {"y0": ELEC_H, "y1": ELEC_H + OX_H, "thickness_nm": TOX_NM, "nm_to_scene": ox_nm_to_scene},
                "filament": {"root": "BE", "slice_nodes": [f"Fil_Slice_{i:02d}" for i in range(FIL_SLICES)],
                             "slice_nm": TOX_NM / FIL_SLICES,
                             "visible_slices": "floor((thickness_nm - gap_nm) / slice_nm)",
                             "emissive_from": "T_K (iv.T_K) or fill (iv.fill)"},
                "other_nodes": ["Vacancies_Vo", "OEL_TiOx_Layer"],
            },
            "siox_diffusive": {
                "files": {"base": "siox-volatile-rram.glb", "overlay": "siox-volatile-rram-filament.glb"},
                "physics_key": "siox_diffusive",
                "size": [W_CUBE, ELEC_H * 2 + OX_H, D_CUBE],
                "oxide": {"y0": ELEC_H, "y1": ELEC_H + OX_H, "thickness_nm": 10.0, "nm_to_scene": OX_H / 10.0},
                "dendrite": {"root": "TE", "segment_nodes": [f"AgFil_Seg_{i:02d}" for i in range(AG_SEGS)],
                             "cluster_nodes": [f"Ag_Cluster_{i:02d}" for i in range(AG_SEGS)],
                             "visible_segments": "round(fill * segment_count)  (fill = iv.fill)"},
            },
            "fefet_hzo": {
                "files": {"base": "fefet-hzo.glb"},
                "physics_key": "fefet_hzo",
                "stack_y": {"IL": [IL_Y0, IL_Y1], "FE": [FE_Y0, FE_Y1], "gate": [FE_Y1, GATE_Y1]},
                "dipole_nodes": [g[0] for g in dipole_grid],
                "dipole_positions": {g[0]: g[1] for g in dipole_grid},
                "dipole_rule": "node r,c <- physics cycle.cells[frame][r*5+c] in [-1,1]: rotate about Z by pi*(1-p)/2",
                "inversion_node": "Inversion_Channel",
                "inversion_rule": "scale/alpha ~ Qinv; use iv.Id or cycle.Id (log scale)",
            },
            "aos_tft": {
                "files": {"base": "aos-fet.glb"},
                "physics_key": "aos_tft",
                "accumulation_node": "Accumulation_Layer",
                "accumulation_rule": "alpha ~ log10(transfer.sheet_cm2); profile n(y) in profiles.n_cm3",
                "electron_lane_anchors": [f"Anchor_Electron_Lane_{k}" for k in range(5)],
            },
        },
    }


def main():
    ap = argparse.ArgumentParser(description="Build refined MATIS Lab Act II device .glb assets + manifest.")
    ap.add_argument("--out", default="./act2_glbs", help="Output directory")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    grid = None
    jobs = [
        ("hfox-rram.glb", build_hfox_rram),
        ("hfox-rram-filament.glb", build_hfox_filament),
        ("fefet-hzo.glb", build_fefet_hzo),
        ("aos-fet.glb", build_aos_fet),
        ("siox-volatile-rram.glb", build_siox_volatile_rram),
        ("siox-volatile-rram-filament.glb", build_siox_filament),
    ]
    print(f"Building {len(jobs)} refined Act II .glb files into {args.out}/\n")
    for fname, fn in jobs:
        path = os.path.join(args.out, fname)
        res = fn(path)
        if fname == "fefet-hzo.glb":
            res, grid = res
        size_b, tris, nodes, anchors = res
        validate_glb(path)
        print(f"  OK  {fname:34s} {size_b / 1024:7.1f} KB | {tris:6d} tris | {nodes:3d} meshes | {anchors:2d} anchors | valid")

    mp = os.path.join(args.out, "act2_manifest.json")
    with open(mp, "w") as f:
        json.dump(build_manifest(grid), f, indent=2)
    print(f"\n  OK  act2_manifest.json  ({os.path.getsize(mp) / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
