#!/usr/bin/env python3
"""
MATIS Lab — First-Principles 8x8 Square Bare-Die Crossbar Array (.glb)
Dependencies: numpy, geom_core.py

Exact VLSI / Cleanroom Photolithography Mask Geometry:
  - Square Si / SiO2 bare die (6.40 x 6.40, resting at y = 0, centered at origin)
  - Compact 8x8 orthogonal memristive crossbar core (64 discrete junctions)
  - 8 EQUALLY SPACED rectangular probe pads along each of the 4 edges (32 pads total, uniform pitch = 0.50)
  - Every rectangular pad connects to its wire via a crisp triangular taper (pad width -> wire width)
  - Exact 45-degree octilinear fan-out routing (straight -> exact 45° diagonal -> straight -> triangle -> pad)
    with zero trace/pad collisions and parallel diagonal spacing
  - Corner photolithography alignment crosses (+) in all 4 corners
  - Embedded Three.js Anchor_* sockets for Act III SNN spikes & Act IV probe-station landing

Usage:
    python3 build_crossbar_8x8.py --out ./public/models/crossbar-8x8.glb
"""

import argparse
import math
import os
import numpy as np

from geom_core import (
    GLBSceneBuilder,
    _flat_normals_with_uv,
    chamfer_box,
    cylinder,
    merge_meshes,
    plain_box,
    transform_mesh,
)


def trace_segment_3d(p0, p1, w0, w1, y_bot, y_top):
    """3D extruded prism from 2D point p0=(x0,z0) (width w0) to p1=(x1,z1) (width w1)."""
    x0, z0 = p0
    x1, z1 = p1
    dx, dz = x1 - x0, z1 - z0
    L = math.hypot(dx, dz)
    if L < 1e-6:
        return plain_box(w0, y_top - y_bot, w0)
    px, pz = -dz / L, dx / L
    hw0, hw1 = w0 * 0.5, w1 * 0.5

    verts = np.array([
        [x0 - px * hw0, y_bot, z0 - pz * hw0],
        [x0 + px * hw0, y_bot, z0 + pz * hw0],
        [x1 + px * hw1, y_bot, z1 + pz * hw1],
        [x1 - px * hw1, y_bot, z1 - pz * hw1],
        [x0 - px * hw0, y_top, z0 - pz * hw0],
        [x0 + px * hw0, y_top, z0 + pz * hw0],
        [x1 + px * hw1, y_top, z1 + pz * hw1],
        [x1 - px * hw1, y_top, z1 - pz * hw1],
    ], dtype=np.float32)

    tris = np.array([
        [4, 6, 5], [4, 7, 6],
        [0, 1, 2], [0, 2, 3],
        [0, 4, 5], [0, 5, 1],
        [1, 5, 6], [1, 6, 2],
        [2, 6, 7], [2, 7, 3],
        [3, 7, 4], [3, 4, 0],
    ], dtype=np.uint32)
    return _flat_normals_with_uv(verts, tris)


def bend_joint(x, z, w, y_bot, y_top):
    """Tiny octagonal fill at 45-degree bend knees so outer corners have zero V-notch."""
    h = y_top - y_bot
    return transform_mesh(cylinder(w * 0.52, w * 0.52, h, segments=8, smooth=False),
                          translate=(x, (y_bot + y_top) * 0.5, z))


def build_crossbar_8x8(out_path):
    b = GLBSceneBuilder("MATIS_8x8_Square_Crossbar_45deg")

    # Auto-upgrade PBR materials
    b.add_material("MAT_Substrate_Si",   (0.14, 0.17, 0.24, 1.0), metallic=0.72, roughness=0.20)
    b.add_material("MAT_Glass_SiO2",     (0.24, 0.36, 0.56, 0.44), metallic=0.06, roughness=0.12, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Glass_ActiveOx", (0.34, 0.74, 0.96, 0.26), metallic=0.05, roughness=0.08, alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Metal_BE_Pt",    (0.76, 0.80, 0.86, 1.0), metallic=0.95, roughness=0.18)
    b.add_material("MAT_Metal_TE_Au",    (0.95, 0.74, 0.22, 1.0), metallic=0.96, roughness=0.16)
    b.add_material("MAT_Metal_Junction", (0.42, 0.64, 1.00, 0.84), metallic=0.28, roughness=0.15, alpha_mode="BLEND", double_sided=True)

    # =========================================================================
    # A. Exact Square Bare Silicon Die + SiO2 Isolation (6.40 x 6.40, y = 0)
    # =========================================================================
    die_s = 6.40
    sub_h = 0.24
    sio2_h = 0.032
    die_top_y = sub_h + sio2_h  # 0.272

    b.add_mesh("Substrate_Si_Die",
               transform_mesh(chamfer_box(die_s, sub_h, die_s, 0.035), translate=(0.0, sub_h * 0.5, 0.0)),
               "MAT_Substrate_Si")
    b.add_mesh("Thermal_Oxide_SiO2",
               transform_mesh(plain_box(die_s - 0.04, sio2_h, die_s - 0.04), translate=(0.0, sub_h + sio2_h * 0.5, 0.0)),
               "MAT_Glass_SiO2")

    # =========================================================================
    # B. Symmetric 8x8 Crossbar + Equally Spaced Pads + Exact 45° Fan-Out
    #    - 8 lines at tight pitch 0.24 -> coords = [-0.84, -0.60, -0.36, -0.12, +0.12, +0.36, +0.60, +0.84]
    #    - 8 pads at STRICTLY EQUAL pitch 0.50 -> pad_pos = [-1.75, -1.25, -0.75, -0.25, +0.25, +0.75, +1.25, +1.75]
    #    - Middle 2 lines (indices 3, 4) sit closest to center (tiny 0.13 offset) while
    #      outer lines (indices 0,1,2 and 5,6,7) fan out at EXACT 45-degree angles!
    #    - Every rectangular pad (0.48 x 0.28) meets its wire via a clean 0.28-long triangular taper.
    # =========================================================================
    N = 8
    line_pitch = 0.24
    pad_pitch  = 0.50
    line_w     = 0.044
    core_half  = 1.00  # active square oxide blanket spans [-1.00 .. +1.00]

    be_y0, be_y1 = die_top_y, die_top_y + 0.030       # 0.272 .. 0.302
    ox_y0, ox_y1 = be_y1, be_y1 + 0.052               # 0.302 .. 0.354
    te_y0, te_y1 = ox_y1, ox_y1 + 0.030               # 0.354 .. 0.384
    pad_h = 0.034

    coords  = [(i - (N - 1) * 0.5) * line_pitch for i in range(N)]
    pad_pos = [(i - (N - 1) * 0.5) * pad_pitch  for i in range(N)]

    pad_len = 0.48    # radial length of rectangular pad
    pad_w   = 0.28    # transverse width of rectangular pad (uniform 0.22 gap between all 8 pads!)
    taper_l = 0.28    # length of the triangular taper from pad inner edge to wire
    pad_center_r = 2.68                           # straight line of all 8 pads along each edge
    pad_inner_r  = pad_center_r - pad_len * 0.5   # 2.44
    taper_tip_r  = pad_inner_r - taper_l          # 2.16
    r_bend       = 1.14                           # exact radial coordinate where all 45° bends start

    be_parts = []
    te_parts = []

    # 1. Horizontal Bottom Electrodes (8 rows along X -> equally spaced pads on Left -X & Right +X)
    for r in range(N):
        z_line = coords[r]
        z_pad  = pad_pos[r]
        delta  = abs(z_pad - z_line)
        r_end  = r_bend + delta  # exact 45-degree diagonal: |dx| == |dz| == delta

        # Straight active bar across the 8x8 matrix out to ±r_bend
        be_parts.append(transform_mesh(plain_box(r_bend * 2.0, be_y1 - be_y0, line_w),
                                       translate=(0.0, (be_y0 + be_y1) * 0.5, z_line)))

        for sign in (-1.0, +1.0):
            # Exact 45-degree diagonal segment from (sign*r_bend, z_line) -> (sign*r_end, z_pad)
            be_parts.append(bend_joint(sign * r_bend, z_line, line_w, be_y0, be_y1))
            be_parts.append(trace_segment_3d(
                (sign * r_bend, z_line),
                (sign * r_end, z_pad),
                line_w, line_w, be_y0, be_y1
            ))
            be_parts.append(bend_joint(sign * r_end, z_pad, line_w, be_y0, be_y1))

            # Straight run from end of 45° diagonal to the triangle taper tip
            be_parts.append(trace_segment_3d(
                (sign * r_end, z_pad),
                (sign * taper_tip_r, z_pad),
                line_w, line_w, be_y0, be_y1
            ))
            # Triangular taper from wire width -> full rectangular pad width
            be_parts.append(trace_segment_3d(
                (sign * taper_tip_r, z_pad),
                (sign * pad_inner_r, z_pad),
                line_w, pad_w, be_y0, die_top_y + pad_h
            ))
            # Equally spaced rectangular probe pad at x = ±pad_center_r
            be_parts.append(transform_mesh(chamfer_box(pad_len, pad_h, pad_w, 0.008),
                                           translate=(sign * pad_center_r, die_top_y + pad_h * 0.5, z_pad)))

    b.add_mesh("Bottom_Electrodes_And_Pads_Pt", merge_meshes(be_parts), "MAT_Metal_BE_Pt")

    # 2. Active Translucent Switching Oxide Blanket + 64 Discrete Crosspoint Junctions
    b.add_mesh("Active_Switching_Oxide_Film",
               transform_mesh(plain_box(core_half * 2.0, ox_y1 - ox_y0, core_half * 2.0),
                              translate=(0.0, (ox_y0 + ox_y1) * 0.5, 0.0)),
               "MAT_Glass_ActiveOx")

    junctions = []
    for x_c in coords:
        for z_r in coords:
            junctions.append(transform_mesh(plain_box(line_w * 1.14, (ox_y1 - ox_y0) + 0.004, line_w * 1.14),
                                            translate=(x_c, (ox_y0 + ox_y1) * 0.5, z_r)))
    b.add_mesh("Crosspoint_64_Junctions", merge_meshes(junctions), "MAT_Metal_Junction")

    # 3. Vertical Top Electrodes (8 columns along Z -> equally spaced pads on Top -Z & Bottom +Z)
    for c in range(N):
        x_line = coords[c]
        x_pad  = pad_pos[c]
        delta  = abs(x_pad - x_line)
        r_end  = r_bend + delta  # exact 45-degree diagonal: |dx| == |dz| == delta

        # Straight active vertical bar over the oxide film
        te_parts.append(transform_mesh(plain_box(line_w, te_y1 - te_y0, core_half * 2.0 + 0.08),
                                       translate=(x_line, (te_y0 + te_y1) * 0.5, 0.0)))

        for sign in (-1.0, +1.0):
            # Step-down shoulder off oxide blanket onto SiO2 die surface
            step_z = sign * (core_half + 0.04)
            te_parts.append(transform_mesh(plain_box(line_w, te_y1 - die_top_y, 0.05),
                                           translate=(x_line, (te_y1 + die_top_y) * 0.5, step_z)))
            # Short straight stub from oxide step to bend knee
            te_parts.append(trace_segment_3d(
                (x_line, step_z),
                (x_line, sign * r_bend),
                line_w, line_w, die_top_y, die_top_y + 0.030
            ))
            # Exact 45-degree diagonal segment
            te_parts.append(bend_joint(x_line, sign * r_bend, line_w, die_top_y, die_top_y + 0.030))
            te_parts.append(trace_segment_3d(
                (x_line, sign * r_bend),
                (x_pad, sign * r_end),
                line_w, line_w, die_top_y, die_top_y + 0.030
            ))
            te_parts.append(bend_joint(x_pad, sign * r_end, line_w, die_top_y, die_top_y + 0.030))

            # Straight run to triangle taper tip
            te_parts.append(trace_segment_3d(
                (x_pad, sign * r_end),
                (x_pad, sign * taper_tip_r),
                line_w, line_w, die_top_y, die_top_y + 0.030
            ))
            # Triangular taper from wire width -> full rectangular pad width
            te_parts.append(trace_segment_3d(
                (x_pad, sign * taper_tip_r),
                (x_pad, sign * pad_inner_r),
                line_w, pad_w, die_top_y, die_top_y + pad_h
            ))
            # Equally spaced rectangular probe pad at z = ±pad_center_r
            te_parts.append(transform_mesh(chamfer_box(pad_w, pad_h, pad_len, 0.008),
                                           translate=(x_pad, die_top_y + pad_h * 0.5, sign * pad_center_r)))

    # 4. Gold photolithography alignment crosses (+) in all 4 empty corners
    for sx in (-2.68, +2.68):
        for sz in (-2.68, +2.68):
            te_parts.append(transform_mesh(plain_box(0.24, 0.024, 0.044), translate=(sx, die_top_y + 0.012, sz)))
            te_parts.append(transform_mesh(plain_box(0.044, 0.024, 0.24), translate=(sx, die_top_y + 0.012, sz)))

    b.add_mesh("Top_Electrodes_And_Pads_Au", merge_meshes(te_parts), "MAT_Metal_TE_Au")

    # =========================================================================
    # C. Embedded Three.js Socket Anchors (Act III SNN & Act IV Wafer Landing)
    # =========================================================================
    ox_mid_y = (ox_y0 + ox_y1) * 0.5
    b.add_anchor("Anchor_Array_Center",    (0.0, ox_mid_y, 0.0))
    b.add_anchor("Anchor_Crossbar_Origin", (0.0, ox_mid_y, 0.0))
    b.add_anchor("Anchor_Cell_0_0",        (coords[0], ox_mid_y, coords[0]))
    b.add_anchor("Anchor_Cell_7_7",        (coords[-1], ox_mid_y, coords[-1]))
    b.add_anchor("Anchor_Camera_Focus",    (0.0, ox_mid_y + 0.06, 0.0))

    return b.export_glb(out_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build 8x8 Square Bare-Die Crossbar Array (45-deg fan-out, equal pad spacing).")
    parser.add_argument("--out", default="crossbar-8x8.glb", help="Output .glb path")
    args = parser.parse_args()
    size_b, tris, nodes, anchors = build_crossbar_8x8(args.out)
    print(f"Built {args.out}: {size_b/1024:.1f} KB | {tris:,} tris | {nodes} meshes | {anchors} anchors")
