#!/usr/bin/env python3
"""
MATIS Lab — First-Principles Cascade Microtech MicroChamber 4-Probe Station (.glb) Builder
Scale: 1 scene unit = 200 mm (Footprint: ~840 x 720 mm -> 4.20 x 3.60 units, base at y = 0, front = +Z)

Modeled directly from the Cascade Microtech Summit / MicroChamber reference photo & Fig. 3 CAD:
  - Heavy matte-black vibration-isolated lower chassis with Cascade front badge & left A-300M keypad
  - Open front MicroChamber EMI enclosure with hinged drop-down access door
  - Precision roll-out stage rails + cylindrical vacuum Wafer Chuck + UV-mapped Silicon Wafer
    (iridescent die-reticle grid with highlighted central crossbar landing die for Act III -> IV zoom!)
  - Thick brushed stainless platen with central circular probing aperture + removable ribbed
    octagonal MicroChamber TopHat EMI shield resting on the right side of the platen
  - 4 articulated XYZ micropositioners with silver micrometer drums, probe holders, and
    tapered tungsten/gold probe tips converging on the wafer center
  - Dual angled rear triax/BNC bulkhead panels with 3D spline-routed coax cables to the positioners
  - Rear XY microscope gantry bridge with micrometer drives, tall Cascade microscope column,
    angled binocular eyepieces, and vertical chrome objective lens centered over the chuck

Usage:
    python3 build_probe_station.py --out ./public/models/probe-station-4p.glb
"""

import argparse
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from geom_core import (
    GLBSceneBuilder,
    chamfer_box,
    cylinder,
    hex_bolt,
    hollow_cylinder,
    merge_meshes,
    plain_box,
    spline_tube,
    textured_quad,
    transform_mesh,
)


# =============================================================================
# 1. Procedural Instrument Textures (Embedded PNGs)
# =============================================================================

def _font_bold(size):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _font_reg(size):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def make_wafer_reticle_texture():
    """200mm Silicon wafer surface with crisp photolithography die grid & highlighted center crossbar die."""
    S = 512
    img = Image.new("RGBA", (S, S), (32, 46, 76, 255))
    d = ImageDraw.Draw(img)

    # Subtle radial silicon sheen gradient
    yy, xx = np.mgrid[0:S, 0:S]
    cx, cy = S * 0.5, S * 0.5
    r = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (S * 0.5)
    arr = np.array(img, dtype=np.float32)
    sheen = 1.0 + 0.25 * np.cos(r * 3.8) * np.exp(-r * 0.6)
    arr[:, :, 0] = np.clip(arr[:, :, 0] * sheen + 12 * np.sin((xx + yy) * 0.015), 0, 255)
    arr[:, :, 1] = np.clip(arr[:, :, 1] * sheen + 16 * np.sin((xx - yy) * 0.012), 0, 255)
    arr[:, :, 2] = np.clip(arr[:, :, 2] * sheen + 28 * np.cos((xx + yy) * 0.010), 0, 255)
    img = Image.fromarray(arr.astype(np.uint8), mode="RGBA")
    d = ImageDraw.Draw(img)

    # Stepped die reticle grid inside circular wafer boundary
    step = 32
    for gx in range(step, S - step, step):
        for gy in range(step, S - step, step):
            dx = (gx + step * 0.5) - cx
            dy = (gy + step * 0.5) - cy
            if math.hypot(dx, dy) < S * 0.45:
                is_center = (abs(dx) < step * 0.6 and abs(dy) < step * 0.6)
                fill = (68, 108, 210, 255) if is_center else (44, 62, 102, 255)
                outline = (135, 175, 255, 255) if is_center else (88, 114, 162, 255)
                d.rectangle([gx + 2, gy + 2, gx + step - 2, gy + step - 2], fill=fill, outline=outline, width=1)
                # Micro crossbar pad detail inside each die
                if is_center:
                    for k in range(4):
                        off = 6 + k * 5
                        d.line([(gx + 6, gy + off), (gx + step - 6, gy + off)], fill=(235, 200, 95, 255), width=1)
                        d.line([(gx + off, gy + 6), (gx + off, gy + step - 6)], fill=(190, 215, 255, 255), width=1)
                else:
                    d.rectangle([gx + 7, gy + 7, gx + step - 7, gy + step - 7], outline=(64, 86, 134, 255), width=1)

    # Outer silicon bevel ring
    d.ellipse([6, 6, S - 6, S - 6], outline=(140, 168, 215, 255), width=4)
    return img


def make_cascade_badge_texture():
    """Cascade Microtech emblem badge (white plate with black triangle-wave logo)."""
    W, H = 256, 256
    img = Image.new("RGBA", (W, H), (232, 232, 228, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([6, 6, W - 7, H - 7], outline=(40, 42, 46, 255), width=4)
    # Stylized Cascade triangle motif
    d.polygon([(128, 32), (212, 148), (44, 148)], fill=(22, 24, 28, 255))
    for y in (84, 108, 130):
        d.line([(60, y), (196, y)], fill=(232, 232, 228, 255), width=5)
    f_b = _font_bold(32)
    f_s = _font_reg(15)
    d.text((40, 164), "CASCADE", fill=(20, 22, 26, 255), font=f_b)
    d.text((54, 204), "MICROTECH", fill=(68, 70, 76, 255), font=f_s)
    return img


def make_keypad_texture():
    """Left-side A-300M stage controller keypad (dark sloped box with LED readout & buttons)."""
    W, H = 256, 256
    img = Image.new("RGBA", (W, H), (24, 26, 30, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([6, 6, W - 7, H - 7], outline=(62, 66, 74, 255), width=3)
    # Top red/green 7-segment display window ("9 15")
    d.rectangle([28, 28, W - 28, 92], fill=(12, 18, 14, 255), outline=(72, 78, 86, 255), width=2)
    f_led = _font_bold(40)
    d.text((54, 38), "9  15", fill=(112, 245, 132, 255), font=f_led)
    # 2 rows of tactile buttons
    for r in range(2):
        for c in range(5):
            bx = 26 + c * 42
            by = 118 + r * 44
            d.rectangle([bx, by, bx + 30, by + 26], fill=(64, 68, 76, 255), outline=(120, 126, 136, 255), width=2)
    f_s = _font_bold(20)
    d.text((64, 214), "A-300M", fill=(185, 190, 198, 255), font=f_s)
    return img


# =============================================================================
# 2. First-Principles Cascade MicroChamber 4-Probe Station Assembly
# =============================================================================

def build_probe_station(out_path):
    b = GLBSceneBuilder("Cascade_MicroChamber_ProbeStation")

    # Register embedded PNG textures
    b.add_texture_pil("Tex_WaferGrid", make_wafer_reticle_texture())
    b.add_texture_pil("Tex_CascadeBadge", make_cascade_badge_texture())
    b.add_texture_pil("Tex_Keypad", make_keypad_texture())

    # Register auto-upgrade PBR materials
    b.add_material("MAT_Anodized_Black", (0.08, 0.085, 0.095, 1.0), metallic=0.38, roughness=0.42)
    b.add_material("MAT_Metal_Platen",   (0.76, 0.78, 0.80, 1.0),  metallic=0.92, roughness=0.22)
    b.add_material("MAT_Metal_Chrome",   (0.86, 0.88, 0.91, 1.0),  metallic=0.98, roughness=0.10)
    b.add_material("MAT_Metal_Alum",     (0.64, 0.67, 0.71, 1.0),  metallic=0.88, roughness=0.28)
    b.add_material("MAT_Metal_DarkSteel",(0.20, 0.22, 0.25, 1.0),  metallic=0.80, roughness=0.35)
    b.add_material("MAT_Metal_Gold",     (0.92, 0.74, 0.26, 1.0),  metallic=0.96, roughness=0.16)
    b.add_material("MAT_Rubber_Black",   (0.05, 0.05, 0.06, 1.0),  metallic=0.02, roughness=0.86)
    b.add_material("MAT_Coax_Grey",      (0.32, 0.34, 0.38, 1.0),  metallic=0.12, roughness=0.50)
    b.add_material("MAT_Wafer_SiGrid",   (1.0, 1.0, 1.0, 1.0),     metallic=0.86, roughness=0.12, base_texture="Tex_WaferGrid")
    b.add_material("MAT_Badge_Cascade",  (1.0, 1.0, 1.0, 1.0),     metallic=0.10, roughness=0.32, base_texture="Tex_CascadeBadge")
    b.add_material("MAT_Emissive_Keypad",(1.0, 1.0, 1.0, 1.0),     metallic=0.12, roughness=0.35,
                   emissive=(0.18, 0.34, 0.22), base_texture="Tex_Keypad", emissive_texture="Tex_Keypad")

    # Coordinate frame:
    #   Base sits at y = 0.0
    #   Wafer Chuck center sits at (x = 0.0, z = +0.10) directly under central platen aperture & objective lens
    cx, cz = 0.0, 0.10
    platen_y = 1.62

    # =========================================================================
    # A. Heavy Anodized-Black Vibration-Isolated Base & Open MicroChamber Bay
    # =========================================================================
    base_black = [
        # Bottom structural base plinth (y = 0.08..0.38)
        transform_mesh(chamfer_box(3.96, 0.30, 3.24, 0.03), translate=(0.0, 0.23, 0.0)),
        # Left enclosure pillar (x = -1.98..-1.16)
        transform_mesh(chamfer_box(0.82, 1.18, 3.16, 0.025), translate=(-1.57, 0.97, 0.0)),
        # Right enclosure pillar (x = +1.16..+1.98)
        transform_mesh(chamfer_box(0.82, 1.18, 3.16, 0.025), translate=(+1.57, 0.97, 0.0)),
        # Rear MicroChamber back wall (z = -1.58..-1.24)
        transform_mesh(chamfer_box(2.40, 1.18, 0.34, 0.02), translate=(0.0, 0.97, -1.41)),
        # Dark interior MicroChamber floor plate
        transform_mesh(chamfer_box(2.36, 0.08, 2.74, 0.01), translate=(0.0, 0.42, 0.06)),
        # Rear gantry side risers rising above platen
        transform_mesh(chamfer_box(0.28, 1.04, 0.46, 0.02), translate=(-1.82, 2.16, -1.28)),
        transform_mesh(chamfer_box(0.28, 1.04, 0.46, 0.02), translate=(+1.82, 2.16, -1.28)),
        # Upper horizontal gantry cross-beam spanning left to right
        transform_mesh(chamfer_box(3.92, 0.30, 0.42, 0.02), translate=(0.0, 2.54, -1.28)),
    ]
    b.add_mesh("Chassis_MicroChamber_Black", merge_meshes(base_black), "MAT_Anodized_Black")

    # 4 heavy vibration-isolation leveling feet resting at y = 0.0
    feet = [
        transform_mesh(cylinder(0.14, 0.16, 0.09, 20), translate=(fx, 0.045, fz))
        for fx in (-1.72, 1.72) for fz in (-1.36, 1.36)
    ]
    b.add_mesh("Isolation_Feet", merge_meshes(feet), "MAT_Rubber_Black")

    # Front lower Cascade Microtech badge
    b.add_mesh("Front_Base_Badge",
               transform_mesh(textured_quad(0.36, 0.24), translate=(0.0, 0.23, 1.628)),
               "MAT_Badge_Cascade")

    # Hinged Drop-Down MicroChamber Front Access Door (folded open horizontally toward +Z)
    door_metal = [
        transform_mesh(chamfer_box(2.26, 0.06, 0.96, 0.015), translate=(0.0, 0.44, 1.98)),
        # Inner EMI gasket frame lip around bay opening
        transform_mesh(chamfer_box(2.36, 0.06, 0.10, 0.01), translate=(0.0, 1.50, 1.50)),
        transform_mesh(chamfer_box(0.08, 1.10, 0.10, 0.01), translate=(-1.16, 0.97, 1.50)),
        transform_mesh(chamfer_box(0.08, 1.10, 0.10, 0.01), translate=(+1.16, 0.97, 1.50)),
        # Door stop latches
        transform_mesh(chamfer_box(0.14, 0.07, 0.10, 0.01), translate=(-0.92, 0.50, 2.34)),
        transform_mesh(chamfer_box(0.14, 0.07, 0.10, 0.01), translate=(+0.92, 0.50, 2.34)),
    ]
    b.add_mesh("MicroChamber_Access_Door", merge_meshes(door_metal), "MAT_Metal_Alum")

    # =========================================================================
    # B. Precision Roll-Out Stage & Cylindrical Wafer Chuck (Transition Pivot!)
    #    Wafer sits at (cx=0.0, y=1.34, cz=0.10) — clearly visible both through
    #    the open front MicroChamber door AND down through the central platen hole!
    # =========================================================================
    chuck_stage_ss = [
        # Precision linear roll-out rails on left & right of MicroChamber floor
        transform_mesh(chamfer_box(0.12, 0.10, 2.50, 0.01), translate=(-0.78, 0.52, 0.22)),
        transform_mesh(chamfer_box(0.12, 0.10, 2.50, 0.01), translate=(+0.78, 0.52, 0.22)),
        # XY stage carriage deck
        transform_mesh(chamfer_box(1.64, 0.18, 1.58, 0.02), translate=(cx, 0.68, cz)),
        # Z-lift / theta precision rotary pedestal
        transform_mesh(cylinder(0.68, 0.72, 0.34, 44), translate=(cx, 0.94, cz)),
        # Main 200mm coaxial-shielded metallic wafer chuck body (stepped cylindrical drum)
        transform_mesh(cylinder(0.62, 0.64, 0.20, 48), translate=(cx, 1.21, cz)),
        # Concentric raised vacuum ring lip on chuck rim
        transform_mesh(hollow_cylinder(0.62, 0.56, 0.03, 48), translate=(cx, 1.32, cz)),
        # Front roll-out stage handle bracket (visible in photo & Fig. 3)
        transform_mesh(chamfer_box(0.46, 0.32, 0.26, 0.02), translate=(cx - 0.14, 0.86, cz + 0.88)),
        transform_mesh(cylinder(0.026, 0.026, 0.56, 12),
                       translate=(cx + 0.28, 0.86, cz + 0.86), rotate_xyz=(0, 0, math.pi / 2)),
    ]
    b.add_mesh("RollOut_Wafer_Chuck_SS", merge_meshes(chuck_stage_ss), "MAT_Metal_Platen")

    # 200mm Silicon Wafer resting flush on top of the Chuck (y = 1.335..1.355)
    # This is the exact landing surface for the Act III -> Act IV crossbar zoom-out!
    wafer_y = 1.355
    b.add_mesh("Wafer_200mm_Base",
               transform_mesh(cylinder(0.55, 0.55, 0.025, 48), translate=(cx, wafer_y - 0.012, cz)),
               "MAT_Metal_DarkSteel")
    b.add_mesh("Wafer_200mm_DieGrid",
               transform_mesh(cylinder(0.54, 0.54, 0.008, 48), translate=(cx, wafer_y + 0.004, cz)),
               "MAT_Wafer_SiGrid")

    # =========================================================================
    # C. Thick Brushed-SS Probing Platen with Central Circular Aperture
    #    Constructed from 4 surrounding perimeter plates + beveled aperture ring
    #    so the center hole (r = 0.66) is genuinely OPEN down to the wafer!
    # =========================================================================
    ap_r = 0.66
    platen_t = 0.12
    # Approximate rectangular platen (4.12 x 3.24) with open central square cutout (1.32 x 1.32)
    # plus a crisp circular beveled collar ring filling the corners cleanly
    platen_parts = [
        # Left slab (x = -2.06 .. -0.66)
        transform_mesh(chamfer_box(1.40, platen_t, 3.24, 0.015), translate=(-1.36, platen_y, 0.04)),
        # Right slab (x = +0.66 .. +2.06)
        transform_mesh(chamfer_box(1.40, platen_t, 3.24, 0.015), translate=(+1.36, platen_y, 0.04)),
        # Front bridge slab (z = +0.76 .. +1.66)
        transform_mesh(chamfer_box(1.36, platen_t, 0.90, 0.015), translate=(0.0, platen_y, 1.21)),
        # Rear bridge slab (z = -1.58 .. -0.56)
        transform_mesh(chamfer_box(1.36, platen_t, 1.02, 0.015), translate=(0.0, platen_y, -1.07)),
        # Circular beveled aperture ring framing the open probing window
        transform_mesh(hollow_cylinder(0.84, ap_r, platen_t + 0.02, 48), translate=(cx, platen_y, cz)),
    ]
    b.add_mesh("Platen_Deck_SS", merge_meshes(platen_parts), "MAT_Metal_Platen")

    # Removable Ribbed Octagonal MicroChamber TopHat EMI Shield resting on right side of platen
    # (exact match to right side of platen in image_345845.jpg!)
    th_x, th_z = 1.44, 0.68
    tophat_parts = [
        transform_mesh(cylinder(0.46, 0.48, 0.34, 8, smooth=False), translate=(th_x, platen_y + 0.23, th_z)),
        transform_mesh(cylinder(0.42, 0.44, 0.05, 32), translate=(th_x, platen_y + 0.42, th_z)),
        transform_mesh(hollow_cylinder(0.18, 0.12, 0.10, 24), translate=(th_x, platen_y + 0.48, th_z)),
    ]
    for k in range(8):
        ang = k * math.pi / 4.0
        tophat_parts.append(transform_mesh(chamfer_box(0.05, 0.32, 0.08, 0.008),
                                           translate=(th_x + 0.46 * math.cos(ang), platen_y + 0.23, th_z + 0.46 * math.sin(ang)),
                                           rotate_xyz=(0, -ang, 0)))
    b.add_mesh("MicroChamber_TopHat_Shield", merge_meshes(tophat_parts), "MAT_Metal_Alum")

    # =========================================================================
    # D. 4 Precision XYZ Micropositioners + Micrometers + Tungsten Probe Needles
    # =========================================================================
    pos_black = []
    pos_chrome = []
    pos_needles = []
    pos_cable_starts = []

    # 4 positions arranged around the aperture (NW, SW, NE, SE — leaving right-front clear for TopHat)
    positioner_specs = [
        (-1.12,  0.54,  math.radians(24)),   # Front-Left
        (-1.18, -0.32,  math.radians(-22)),  # Rear-Left
        ( 1.08, -0.34,  math.radians(202)),  # Rear-Right
        ( 1.02,  0.14,  math.radians(172)),  # Mid-Right
    ]
    for px, pz, yaw in positioner_specs:
        # Magnetic base + XYZ translation body (black anodized)
        pos_black.append(transform_mesh(chamfer_box(0.42, 0.34, 0.34, 0.02),
                                        translate=(px, platen_y + 0.23, pz), rotate_xyz=(0, yaw, 0)))
        # Silver micrometer thimble drums (X & Z axes)
        dx_out, dz_out = -math.cos(yaw), math.sin(yaw)
        pos_chrome.append(transform_mesh(cylinder(0.075, 0.075, 0.22, 20),
                                         translate=(px + dx_out * 0.26, platen_y + 0.26, pz + dz_out * 0.26),
                                         rotate_xyz=(0, yaw, math.pi / 2)))
        pos_chrome.append(transform_mesh(cylinder(0.06, 0.06, 0.20, 18),
                                         translate=(px, platen_y + 0.48, pz)))
        # Probe holder block pointing inward toward wafer center (cx, cz)
        vec_x, vec_z = cx - px, cz - pz
        dist = math.hypot(vec_x, vec_z)
        ux, uz = vec_x / dist, vec_z / dist
        arm_yaw = math.atan2(-uz, ux)
        pos_chrome.append(transform_mesh(chamfer_box(0.32, 0.10, 0.14, 0.012),
                                         translate=(px + ux * 0.30, platen_y + 0.22, pz + uz * 0.30),
                                         rotate_xyz=(0, arm_yaw, 0)))
        # Tapered tungsten/gold probe arm + needle descending cleanly to wafer_y + 0.02
        tip_x, tip_z = cx - ux * 0.06, cz - uz * 0.06
        mid_x, mid_z = (px + ux * 0.36 + tip_x) * 0.5, (pz + uz * 0.36 + tip_z) * 0.5
        mid_y = (platen_y + 0.20 + wafer_y + 0.03) * 0.5
        needle_len = math.hypot(dist - 0.42, (platen_y + 0.20) - (wafer_y + 0.03))
        pitch = math.atan2((platen_y + 0.20) - (wafer_y + 0.03), dist - 0.42)
        pos_needles.append(transform_mesh(cylinder(0.008, 0.022, needle_len, 10),
                                          translate=(mid_x, mid_y, mid_z),
                                          rotate_xyz=(0, arm_yaw, math.pi / 2 + pitch)))
        # Save cable attachment point on top of probe holder
        pos_cable_starts.append((px + ux * 0.22, platen_y + 0.30, pz + uz * 0.22))

    b.add_mesh("Micropositioner_Bodies", merge_meshes(pos_black), "MAT_Anodized_Black")
    b.add_mesh("Micropositioner_Micrometers", merge_meshes(pos_chrome), "MAT_Metal_Chrome")
    b.add_mesh("Tungsten_Probe_Needles", merge_meshes(pos_needles), "MAT_Metal_Gold")

    # =========================================================================
    # E. Rear Triax/BNC Bulkhead Panels & 3D Spline-Routed Coax Cables
    # =========================================================================
    bulkhead_black = [
        transform_mesh(chamfer_box(1.12, 0.44, 0.22, 0.02), translate=(-1.34, 2.86, -1.24), rotate_xyz=(-0.18, 0, 0)),
        transform_mesh(chamfer_box(1.04, 0.44, 0.22, 0.02), translate=(+1.34, 2.86, -1.24), rotate_xyz=(-0.18, 0, 0)),
    ]
    b.add_mesh("Rear_Triax_Bulkheads", merge_meshes(bulkhead_black), "MAT_Anodized_Black")

    jacks_chrome = []
    coax_targets = [(-1.62, 2.86, -1.12), (-1.40, 2.86, -1.12), (1.36, 2.86, -1.12), (1.58, 2.86, -1.12)]
    for jx, jy, jz in coax_targets:
        jacks_chrome.append(transform_mesh(cylinder(0.045, 0.045, 0.09, 14),
                                           translate=(jx, jy, jz), rotate_xyz=(math.pi / 2, 0, 0)))
        jacks_chrome.append(transform_mesh(cylinder(0.045, 0.045, 0.09, 14),
                                           translate=(jx, jy - 0.14, jz), rotate_xyz=(math.pi / 2, 0, 0)))
    b.add_mesh("Triax_BNC_Jacks", merge_meshes(jacks_chrome), "MAT_Metal_Chrome")

    # Sweeping spline coax cables from rear bulkheads to the 4 micropositioners
    coax_cables = []
    for (sx, sy, sz), (tx, ty, tz) in zip(pos_cable_starts, coax_targets):
        coax_cables.append(spline_tube([
            (sx, sy, sz),
            (sx * 0.95, sy + 0.34, (sz + tz) * 0.45),
            ((sx + tx) * 0.52, ty - 0.42, (sz + tz) * 0.65),
            (tx, ty - 0.04, tz + 0.14),
            (tx, ty, tz),
        ], radius=0.018, radial_seg=8, samples_per_seg=8))
    b.add_mesh("Triax_Coax_Cables", merge_meshes(coax_cables), "MAT_Coax_Grey")

    # =========================================================================
    # F. Overhead Microscope Gantry, Tall Cascade Column, Binoculars & Objective
    # =========================================================================
    scope_black = [
        # Rear XY carriage block riding on the gantry beam
        transform_mesh(chamfer_box(0.84, 0.72, 0.96, 0.025), translate=(cx, 2.88, -0.92)),
        # Tall vertical Cascade microscope tower directly above wafer center (cx, cz)
        transform_mesh(chamfer_box(0.56, 1.72, 0.64, 0.025), translate=(cx, 3.12, cz - 0.18)),
        # Forward binocular head housing
        transform_mesh(chamfer_box(0.46, 0.36, 0.46, 0.02), translate=(cx + 0.12, 2.94, cz + 0.24)),
        # Dual angled stereo binocular eyepiece tubes
        transform_mesh(cylinder(0.075, 0.085, 0.46, 20),
                       translate=(cx + 0.12, 3.14, cz + 0.50), rotate_xyz=(0.82, -0.22, 0)),
        transform_mesh(cylinder(0.075, 0.085, 0.46, 20),
                       translate=(cx + 0.34, 3.14, cz + 0.44), rotate_xyz=(0.82, -0.22, 0)),
    ]
    b.add_mesh("Microscope_Tower_Black", merge_meshes(scope_black), "MAT_Anodized_Black")

    # Upper Cascade badge on top front of microscope column
    b.add_mesh("Microscope_Top_Badge",
               transform_mesh(textured_quad(0.32, 0.26), translate=(cx, 3.68, cz + 0.148)),
               "MAT_Badge_Cascade")

    # Chrome turret nosepiece + vertical objective lens + focus knobs + gantry X/Y micrometers
    scope_chrome = [
        # Objective turret collar + main chrome objective barrel pointing straight at wafer center
        transform_mesh(cylinder(0.18, 0.16, 0.14, 24), translate=(cx, 2.22, cz)),
        transform_mesh(cylinder(0.085, 0.068, 0.34, 24), translate=(cx, 1.98, cz)),
        # Side focus knob on microscope tower
        transform_mesh(cylinder(0.09, 0.09, 0.12, 20), translate=(cx - 0.32, 2.74, cz - 0.12), rotate_xyz=(0, 0, math.pi / 2)),
        # Gantry right-side precision X/Y micrometer drives (from Fig. 3)
        transform_mesh(cylinder(0.08, 0.08, 0.34, 20), translate=(1.22, 2.62, -0.92), rotate_xyz=(math.pi / 2, 0, 0)),
        transform_mesh(cylinder(0.07, 0.07, 0.30, 20), translate=(1.58, 2.54, -1.28), rotate_xyz=(0, 0, math.pi / 2)),
    ]
    b.add_mesh("Microscope_Objective_And_Drives", merge_meshes(scope_chrome), "MAT_Metal_Chrome")

    # =========================================================================
    # G. Left-Side Desk Controller Keypad (A-300M sitting beside left base)
    # =========================================================================
    kp_x, kp_z = -2.36, 1.44
    b.add_mesh("Keypad_A300M_Body",
               transform_mesh(chamfer_box(0.54, 0.22, 0.62, 0.02),
                              translate=(kp_x, 0.14, kp_z), rotate_xyz=(0.24, 0.18, 0)),
               "MAT_Anodized_Black")
    b.add_mesh("Keypad_A300M_Face",
               transform_mesh(textured_quad(0.48, 0.54),
                              translate=(kp_x + 0.01, 0.258, kp_z + 0.02), rotate_xyz=(-math.pi / 2 + 0.24, 0.18, 0)),
               "MAT_Emissive_Keypad")

    # =========================================================================
    # H. Empty Three.js Socket Anchors (Act III Crossbar -> Act IV Transition!)
    # =========================================================================
    # Exact center of the highlighted central die on the 200mm wafer surface:
    b.add_anchor("Anchor_Crossbar_Landing", (cx, wafer_y + 0.008, cz))
    b.add_anchor("Anchor_Wafer_Center",     (cx, wafer_y, cz))
    b.add_anchor("Anchor_Aperture_Center",  (cx, platen_y + 0.06, cz))
    b.add_anchor("Anchor_Objective_Tip",    (cx, 1.81, cz))
    b.add_anchor("Anchor_Chuck_Stage",      (cx, 0.94, cz))

    return b.export_glb(out_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build Cascade MicroChamber 4-Probe Station GLB.")
    parser.add_argument("--out", default="probe-station-4p.glb", help="Output .glb path")
    args = parser.parse_args()
    size_b, tris, nodes, anchors = build_probe_station(args.out)
    print(f"Built {args.out}: {size_b/1024:.1f} KB | {tris:,} tris | {nodes} meshes | {anchors} anchors")
