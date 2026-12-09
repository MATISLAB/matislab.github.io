#!/usr/bin/env python3
"""
MATIS Lab — First-Principles Act II Semiconductor Device Stacks (.glb) Builder
Dependencies: numpy, pillow (PIL), geom_core.py

Generates all 4 Act II hero compact-model devices matched to MATIS Lab reference slides:
  1. hfox-rram.glb           — Filamentary Non-Volatile RRAM (TiN / HfO2-x / Pt)
  2. fefet-hzo.glb           — Ferroelectric FET (G / HZO FE / IL / p-Si with S & D)
  3. aos-fet.glb             — Back-Gated Amorphous Oxide Semiconductor (AOS) Transistor
  4. siox-volatile-rram.glb  — Filamentary Volatile RRAM / Diffusive Memristor (Ag / SiO2-x / Pt)

Shared Plug-and-Play Contract:
  - Resting base sits cleanly at y = 0.0, centered at (x = 0, z = 0), primary face = +Z
  - Normalized width (~3.4 - 3.8 scene units) to sit cleanly on the shared Act II wafer chuck
  - Auto-upgrade PBR material prefixes: MAT_Metal_*, MAT_Glass_*, MAT_Substrate_*, MAT_Channel_*
  - Empty Anchor_* nodes for Three.js live physics (filaments, dipoles, carriers, Ag+ ions)

Usage:
    python3 build_act2_devices.py --out ./public/models
"""

import argparse
import math
import os
import numpy as np
from PIL import Image, ImageDraw

from geom_core import (
    GLBSceneBuilder,
    chamfer_box,
    cylinder,
    hollow_cylinder,
    merge_meshes,
    plain_box,
    textured_quad,
    transform_mesh,
)


# =============================================================================
# 1. Procedural Texture for the Exposed AOS Atomic Channel Lattice
# =============================================================================

def make_aos_lattice_texture():
    """High-res transparent atomic metal-oxide network (cobalt cations + amber oxygen nodes + bonds)."""
    W, H = 512, 512
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Generate clean slightly disordered amorphous-oxide hexagonal-like network
    rng = np.random.default_rng(17)
    cols, rows = 14, 14
    dx = W / cols
    dy = H / rows
    pts = []
    types = []  # 0 = metal cation (cobalt blue), 1 = oxygen anion (gold-amber)
    for r in range(rows + 1):
        row_pts = []
        for c in range(cols + 1):
            ox = (c + (0.5 if r % 2 else 0.0)) * dx + rng.uniform(-3.2, 3.2)
            oy = r * dy + rng.uniform(-3.2, 3.2)
            row_pts.append((ox, oy))
        pts.append(row_pts)

    # Draw glowing metallic/cyan covalent bonds between nearest neighbors
    for r in range(rows):
        for c in range(cols):
            p0 = pts[r][c]
            neighbors = [pts[r][c + 1], pts[r + 1][c]]
            if r % 2 == 0 and c > 0:
                neighbors.append(pts[r + 1][c - 1])
            elif r % 2 == 1 and c + 1 <= cols:
                neighbors.append(pts[r + 1][c + 1])
            for pn in neighbors:
                d.line([p0, pn], fill=(125, 195, 245, 215), width=3)

    # Draw alternating cobalt-blue & gold-amber atomic nodes with specular highlight
    for r in range(rows + 1):
        for c in range(cols + 1):
            x, y = pts[r][c]
            is_oxygen = ((r + c) % 2 == 0)
            rad = 7 if is_oxygen else 9
            if is_oxygen:
                fill = (242, 188, 48, 255)
                outline = (168, 112, 18, 255)
                hi = (255, 242, 185, 255)
            else:
                fill = (42, 108, 232, 255)
                outline = (18, 52, 142, 255)
                hi = (168, 210, 255, 255)
            d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=fill, outline=outline, width=2)
            d.ellipse([x - rad * 0.45, y - rad * 0.55, x + rad * 0.15, y - rad * 0.05], fill=hi)

    return img


def make_octa_atom(radius=0.042):
    """Low-poly 8-face diamond/octahedron atom (only 8 tris) for crisp 3D metallic highlights."""
    verts = np.array([
        [0,  radius, 0],
        [ radius, 0, 0],
        [0, 0,  radius],
        [-radius, 0, 0],
        [0, 0, -radius],
        [0, -radius, 0],
    ], dtype=np.float32)
    tris = np.array([
        [0, 2, 1], [0, 3, 2], [0, 4, 3], [0, 1, 4],
        [5, 1, 2], [5, 2, 3], [5, 3, 4], [5, 4, 1],
    ], dtype=np.uint32)
    from geom_core import _flat_normals_with_uv
    return _flat_normals_with_uv(verts, tris)


# =============================================================================
# 2. Shared Device Material Palette (Matched to Reference Slides)
# =============================================================================

def register_device_materials(b: GLBSceneBuilder):
    b.add_material("MAT_Substrate_Si",       (0.13, 0.15, 0.19, 1.0), metallic=0.62, roughness=0.26)
    b.add_material("MAT_Substrate_pSi",      (0.74, 0.75, 0.77, 1.0), metallic=0.30, roughness=0.42)
    b.add_material("MAT_Substrate_Purple",   (0.36, 0.16, 0.44, 1.0), metallic=0.32, roughness=0.34)
    b.add_material("MAT_Metal_NavyBE",       (0.10, 0.14, 0.30, 1.0), metallic=0.86, roughness=0.22)
    b.add_material("MAT_Metal_BurgundyTE",   (0.54, 0.11, 0.14, 1.0), metallic=0.84, roughness=0.24)
    b.add_material("MAT_Metal_DopedSD",      (0.16, 0.22, 0.34, 1.0), metallic=0.65, roughness=0.32)
    b.add_material("MAT_Metal_GateNavy",     (0.08, 0.14, 0.26, 1.0), metallic=0.88, roughness=0.20)
    b.add_material("MAT_Metal_Gold",         (0.94, 0.72, 0.18, 1.0), metallic=0.96, roughness=0.16)
    b.add_material("MAT_Metal_Silver",       (0.84, 0.86, 0.89, 1.0), metallic=0.95, roughness=0.16)
    b.add_material("MAT_Metal_CobaltAtom",   (0.18, 0.44, 0.92, 1.0), metallic=0.85, roughness=0.18)
    b.add_material("MAT_Glass_OxideBlue",    (0.42, 0.76, 0.96, 0.28), metallic=0.04, roughness=0.08, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_SwitchCavity", (0.64, 0.88, 0.26, 0.26), metallic=0.04, roughness=0.08, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_IL_Mint",      (0.34, 0.90, 0.76, 0.48), metallic=0.05, roughness=0.10, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_FE_HZO",       (0.76, 0.78, 0.84, 0.34), metallic=0.08, roughness=0.12, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_HighK",        (0.24, 0.68, 0.96, 0.42), metallic=0.05, roughness=0.08, alpha_mode="BLEND", double_sided=True)


# =============================================================================
# 3. Device 1: Filamentary Non-Volatile RRAM (HfO2-x)
# =============================================================================


def make_cube_edge_frame(w, h, d, bar_t=0.024):
    """12-strut precision frame outlining a glass switching cube without obstructing the interior."""
    hx, hy, hz = w * 0.5, h * 0.5, d * 0.5
    parts = []
    # 4 vertical corner posts
    for sx in (-1, 1):
        for sz in (-1, 1):
            parts.append(transform_mesh(plain_box(bar_t, h, bar_t), translate=(sx * hx, 0.0, sz * hz)))
    # 4 horizontal bars along X
    for sy in (-1, 1):
        for sz in (-1, 1):
            parts.append(transform_mesh(plain_box(w + bar_t, bar_t, bar_t), translate=(0.0, sy * hy, sz * hz)))
    # 4 horizontal bars along Z
    for sy in (-1, 1):
        for sx in (-1, 1):
            parts.append(transform_mesh(plain_box(bar_t, bar_t, d + bar_t), translate=(sx * hx, sy * hy, 0.0)))
    return merge_meshes(parts)


def build_hfox_rram(out_path):
    """
    3-Layer Stacked MIM Cube (Metal - Oxide - Metal):
      1. Bottom rectangular slab: BE (Pt / Navy)          y = 0.00 .. 0.34
      2. Middle rectangular block: Translucent HfO2-x     y = 0.34 .. 1.46
      3. Top rectangular slab: TE (TiN / Burgundy)        y = 1.46 .. 1.80
    Flush 2.20 x 1.80 x 2.20 rectangular cube silhouette so the interior filament is
    unobstructed and N x M units drop straight into crossbar wordline/bitline rails.
    """
    b = GLBSceneBuilder("HfOx_3Layer_MIM_Cube")
    register_device_materials(b)
    b.add_material("MAT_Glass_CubeClear", (0.42, 0.72, 1.00, 0.16), metallic=0.05, roughness=0.06,
                   alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Metal_CubeFrame", (0.58, 0.68, 0.86, 1.0), metallic=0.90, roughness=0.22)

    w, d = 2.20, 2.20
    elec_h = 0.34
    ox_h = 1.12

    # 1. Bottom Electrode rectangular slab (y = 0.00 .. 0.34)
    b.add_mesh("BE_BottomElectrode",
               transform_mesh(chamfer_box(w, elec_h, d, 0.032), translate=(0.0, elec_h * 0.5, 0.0)),
               "MAT_Metal_NavyBE")

    # 2. Middle Translucent HfO2-x rectangular block (y = 0.34 .. 1.46)
    cy = elec_h + ox_h * 0.5
    b.add_mesh("Oxide_Cube_HfOx",
               transform_mesh(plain_box(w - 0.04, ox_h, d - 0.04), translate=(0.0, cy, 0.0)),
               "MAT_Glass_CubeClear")

    # Fine metallic edge cage outlining the translucent middle rectangle
    b.add_mesh("Oxide_Cube_Frame",
               transform_mesh(make_cube_edge_frame(w - 0.03, ox_h, d - 0.03, 0.024),
                              translate=(0.0, cy, 0.0)),
               "MAT_Metal_CubeFrame")

    # 3. Top Electrode rectangular slab (y = 1.46 .. 1.80)
    te_y = elec_h + ox_h + elec_h * 0.5
    b.add_mesh("TE_TopElectrode",
               transform_mesh(chamfer_box(w, elec_h, d, 0.032), translate=(0.0, te_y, 0.0)),
               "MAT_Metal_BurgundyTE")

    # Embedded Three.js Physics & Crossbar Anchors
    b.add_anchor("Anchor_BE_Interface",    (0.0, elec_h, 0.0))
    b.add_anchor("Anchor_Cavity_Center",   (0.0, cy, 0.0))
    b.add_anchor("Anchor_TE_Interface",    (0.0, elec_h + ox_h, 0.0))
    b.add_anchor("Anchor_Crossbar_Origin", (0.0, cy, 0.0))
    b.add_anchor("Anchor_Camera_Focus",    (0.0, cy, 0.0))

    return b.export_glb(out_path)


# =============================================================================
# 4. Device 2: Ferroelectric FET (FeFET: G / FE / IL / p-Si with S & D)
# =============================================================================

def build_fefet_hzo(out_path):
    b = GLBSceneBuilder("FeFET_HZO_Stack")
    register_device_materials(b)

    # 1. Light-grey p-Si substrate (y = 0.0..0.64) — built with clean central channel body
    #    and lower base so doped S/D regions sit flush on left & right shoulders
    psi_lower = transform_mesh(chamfer_box(3.60, 0.34, 2.50, 0.04), translate=(0.0, 0.17, 0.0))
    psi_chan  = transform_mesh(chamfer_box(1.48, 0.32, 2.48, 0.03), translate=(0.0, 0.48, 0.0))
    b.add_mesh("Substrate_pSi", merge_meshes([psi_lower, psi_chan]), "MAT_Substrate_pSi")

    # 2. Recessed n+ doped Source & Drain regions (dark slate-blue, y = 0.34..0.66)
    sd_doped = [
        transform_mesh(chamfer_box(1.06, 0.32, 2.46, 0.03), translate=(-1.27, 0.49, 0.0)),
        transform_mesh(chamfer_box(1.06, 0.32, 2.46, 0.03), translate=(+1.27, 0.49, 0.0)),
    ]
    b.add_mesh("Source_Drain_Doped", merge_meshes(sd_doped), "MAT_Metal_DopedSD")

    # 3. Thin brushed-metal S & D top contact plates (y = 0.65..0.73)
    sd_pads = [
        transform_mesh(chamfer_box(0.84, 0.08, 2.16, 0.02), translate=(-1.30, 0.695, 0.0)),
        transform_mesh(chamfer_box(0.84, 0.08, 2.16, 0.02), translate=(+1.30, 0.695, 0.0)),
    ]
    b.add_mesh("Source_Drain_Contacts", merge_meshes(sd_pads), "MAT_Metal_Silver")

    # 4. Luminous mint-cyan Interfacial Layer (IL, y = 0.64..0.78)
    b.add_mesh("Interfacial_Layer_IL",
               transform_mesh(chamfer_box(1.48, 0.14, 2.46, 0.02), translate=(0.0, 0.71, 0.0)),
               "MAT_Glass_IL_Mint")

    # 5. Translucent HZO Ferroelectric Layer (FE cavity for flipping dipoles, y = 0.78..1.54)
    b.add_mesh("Ferroelectric_HZO",
               transform_mesh(chamfer_box(1.44, 0.76, 2.42, 0.03), translate=(0.0, 1.16, 0.0)),
               "MAT_Glass_FE_HZO")

    # 6. Thick dark-navy metallic Top Gate Cap (G, y = 1.54..1.88)
    b.add_mesh("Gate_Cap_TiN",
               transform_mesh(chamfer_box(1.48, 0.34, 2.46, 0.04), translate=(0.0, 1.71, 0.0)),
               "MAT_Metal_GateNavy")

    # Three.js Physics Socket Anchors (25 flipping green/red dipole cones sit inside FE cavity)
    b.add_anchor("Anchor_FE_Cavity_Center", (0.0, 1.16, 0.0))
    b.add_anchor("Anchor_Channel_Center",   (0.0, 0.56, 0.0))
    b.add_anchor("Anchor_Gate_Top",         (0.0, 1.88, 0.0))
    b.add_anchor("Anchor_Camera_Focus",     (0.0, 1.05, 0.0))

    return b.export_glb(out_path)


# =============================================================================
# 5. Device 3: Back-Gated AOS Transistor (Amorphous Oxide Semiconductor)
# =============================================================================

def build_aos_fet(out_path):
    b = GLBSceneBuilder("AOS_BackGated_Transistor")
    register_device_materials(b)
    b.add_texture_pil("Tex_AOSLattice", make_aos_lattice_texture())
    b.add_material("MAT_Channel_AOS_Sheet", (1.0, 1.0, 1.0, 1.0), metallic=0.25, roughness=0.22,
                   alpha_mode="BLEND", double_sided=True, base_texture="Tex_AOSLattice")

    # 1. Deep purple substrate (y = 0.0..0.44) with recessed center slot for flush golden back-gate
    sub_bot   = transform_mesh(chamfer_box(3.80, 0.24, 2.40, 0.04), translate=(0.0, 0.12, 0.0))
    sub_left  = transform_mesh(chamfer_box(1.20, 0.22, 2.40, 0.03), translate=(-1.30, 0.33, 0.0))
    sub_right = transform_mesh(chamfer_box(1.20, 0.22, 2.40, 0.03), translate=(+1.30, 0.33, 0.0))
    b.add_mesh("Substrate_Si_Purple", merge_meshes([sub_bot, sub_left, sub_right]), "MAT_Substrate_Purple")

    # 2. Flush-embedded Patterned Golden Back-Gate (visible right at front edge, y = 0.24..0.44)
    b.add_mesh("BackGate_Patterned_Au",
               transform_mesh(chamfer_box(1.38, 0.20, 2.42, 0.025), translate=(0.0, 0.34, 0.0)),
               "MAT_Metal_Gold")

    # 3. Translucent Cyan-Blue High-k Gate Dielectric (y = 0.44..0.66)
    b.add_mesh("Gate_Dielectric_HighK",
               transform_mesh(chamfer_box(3.76, 0.22, 2.36, 0.035), translate=(0.0, 0.55, 0.0)),
               "MAT_Glass_HighK")

    # 4. Brushed-silver adhesion pads under Source & Drain (y = 0.66..0.75)
    adh_pads = [
        transform_mesh(chamfer_box(0.98, 0.09, 2.16, 0.02), translate=(-1.32, 0.705, 0.0)),
        transform_mesh(chamfer_box(0.98, 0.09, 2.16, 0.02), translate=(+1.32, 0.705, 0.0)),
    ]
    b.add_mesh("Adhesion_Pads_Ti", merge_meshes(adh_pads), "MAT_Metal_Silver")

    # 5. Chunky chamfered Gold Source & Drain contact blocks (y = 0.75..1.11)
    sd_au = [
        transform_mesh(chamfer_box(0.84, 0.36, 1.98, 0.045), translate=(-1.34, 0.93, 0.0)),
        transform_mesh(chamfer_box(0.84, 0.36, 1.98, 0.045), translate=(+1.34, 0.93, 0.0)),
    ]
    b.add_mesh("Source_Drain_Au", merge_meshes(sd_au), "MAT_Metal_Gold")

    # 6. Exposed AOS Atomic Channel Lattice (dual alpha-mapped sheets + 3D metallic accent atoms)
    sheet_bot = transform_mesh(textured_quad(1.86, 1.88), translate=(0.0, 0.695, 0.0), rotate_xyz=(-math.pi / 2, 0, 0))
    sheet_top = transform_mesh(textured_quad(1.86, 1.88), translate=(0.0, 0.765, 0.0), rotate_xyz=(-math.pi / 2, 0, 0))
    b.add_mesh("AOS_Channel_Lattice_Sheets", merge_meshes([sheet_bot, sheet_top]), "MAT_Channel_AOS_Sheet")

    # Lightweight 3D octahedron atoms across the exposed channel for crisp RoomEnvironment glints
    rng = np.random.default_rng(7)
    atom_unit_o = make_octa_atom(0.036)
    atom_unit_m = make_octa_atom(0.046)
    gold_atoms, blue_atoms = [], []
    for ix in range(8):
        for iz in range(7):
            ax = -0.78 + ix * (1.56 / 7.0) + rng.uniform(-0.03, 0.03)
            az = -0.78 + iz * (1.56 / 6.0) + rng.uniform(-0.03, 0.03)
            ay = 0.74 + rng.uniform(-0.025, 0.035)
            if (ix + iz) % 2 == 0:
                gold_atoms.append(transform_mesh(atom_unit_o, translate=(ax, ay, az)))
            else:
                blue_atoms.append(transform_mesh(atom_unit_m, translate=(ax, ay, az)))
    b.add_mesh("AOS_Atoms_Oxygen_Au", merge_meshes(gold_atoms), "MAT_Metal_Gold")
    b.add_mesh("AOS_Atoms_Cation_Blue", merge_meshes(blue_atoms), "MAT_Metal_CobaltAtom")

    # Three.js Physics Socket Anchors (drifting electrons flow from Source -> Drain across channel)
    b.add_anchor("Anchor_Channel_Center",  (0.0, 0.76, 0.0))
    b.add_anchor("Anchor_Source_Edge",     (-0.88, 0.76, 0.0))
    b.add_anchor("Anchor_Drain_Edge",      (+0.88, 0.76, 0.0))
    b.add_anchor("Anchor_BackGate_Center", (0.0, 0.34, 0.0))
    b.add_anchor("Anchor_Camera_Focus",    (0.0, 0.68, 0.0))

    return b.export_glb(out_path)


# =============================================================================
# 6. Device 4: Filamentary Volatile RRAM / Diffusive Memristor (SiO2-x)
# =============================================================================

def build_siox_volatile_rram(out_path):
    """
    3-Layer Stacked Volatile / Diffusive MIM Cube (Ag / SiO2-x / Pt):
      1. Bottom rectangular slab: Inert Pt BE             y = 0.00 .. 0.34
      2. Middle rectangular block: Translucent SiO2-x     y = 0.34 .. 1.46
      3. Top rectangular slab: Active Ag TE               y = 1.46 .. 1.80
    Identical 2.20 x 1.80 x 2.20 dimensions to hfox-rram.glb for seamless crossbar tiling.
    """
    b = GLBSceneBuilder("SiOx_3Layer_MIM_Cube")
    register_device_materials(b)
    b.add_material("MAT_Glass_DiffusiveCube", (0.52, 0.88, 0.72, 0.16), metallic=0.05, roughness=0.06,
                   alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Metal_CubeFrameAg",   (0.76, 0.84, 0.86, 1.0), metallic=0.92, roughness=0.20)

    w, d = 2.20, 2.20
    elec_h = 0.34
    ox_h = 1.12

    # 1. Bottom Inert Pt rectangular slab (y = 0.00 .. 0.34)
    b.add_mesh("BE_Inert_Pt",
               transform_mesh(chamfer_box(w, elec_h, d, 0.032), translate=(0.0, elec_h * 0.5, 0.0)),
               "MAT_Metal_NavyBE")

    # 2. Middle Translucent SiO2-x rectangular block (y = 0.34 .. 1.46)
    cy = elec_h + ox_h * 0.5
    b.add_mesh("Oxide_Cube_SiOx",
               transform_mesh(plain_box(w - 0.04, ox_h, d - 0.04), translate=(0.0, cy, 0.0)),
               "MAT_Glass_DiffusiveCube")

    # Fine metallic edge cage outlining the middle dielectric block
    b.add_mesh("Oxide_Cube_Frame",
               transform_mesh(make_cube_edge_frame(w - 0.03, ox_h, d - 0.03, 0.024),
                              translate=(0.0, cy, 0.0)),
               "MAT_Metal_CubeFrameAg")

    # 3. Top Active Silver (Ag) rectangular slab (y = 1.46 .. 1.80)
    te_y = elec_h + ox_h + elec_h * 0.5
    b.add_mesh("TE_Active_Ag",
               transform_mesh(chamfer_box(w, elec_h, d, 0.032), translate=(0.0, te_y, 0.0)),
               "MAT_Metal_Silver")

    # Embedded Three.js Physics & Crossbar Anchors
    b.add_anchor("Anchor_BE_Interface",    (0.0, elec_h, 0.0))
    b.add_anchor("Anchor_Cavity_Center",   (0.0, cy, 0.0))
    b.add_anchor("Anchor_TE_Interface",    (0.0, elec_h + ox_h, 0.0))
    b.add_anchor("Anchor_Crossbar_Origin", (0.0, cy, 0.0))
    b.add_anchor("Anchor_Camera_Focus",    (0.0, cy, 0.0))

    return b.export_glb(out_path)


# =============================================================================
# 7. CLI Entry Point
# =============================================================================

BUILDERS = {
    "hfox-rram.glb": build_hfox_rram,
    "fefet-hzo.glb": build_fefet_hzo,
    "aos-fet.glb": build_aos_fet,
    "siox-volatile-rram.glb": build_siox_volatile_rram,
}


def main():
    parser = argparse.ArgumentParser(description="Build MATIS Lab Act II first-principles device .glb assets.")
    parser.add_argument("--out", default="./act2_glbs", help="Output directory for .glb files")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    print(f"Building {len(BUILDERS)} Act II first-principles device .glb files into {args.out}/\n")
    for fname, fn in BUILDERS.items():
        path = os.path.join(args.out, fname)
        size_b, tris, nodes, anchors = fn(path)
        print(f"  OK  {fname:26s}  {size_b/1024:6.1f} KB  |  {tris:4d} tris  |  {nodes} meshes  |  {anchors} anchors")


if __name__ == "__main__":
    main()
