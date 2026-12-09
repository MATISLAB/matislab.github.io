#!/usr/bin/env python3
"""
MATIS Lab — First-Principles Moorfield nanoPVD-S10A (.glb) Builder
Scale: 1 scene unit = 200 mm (Footprint: 800 x 500 mm -> 4.00 x 2.50 units, base at y = 0, front = +Z)

Reference specifications:
  - Footprint: 800 (W) x 500 (D) x 550 (H) mm
  - Chamber: 225 mm ID (~250 mm OD) x 259 mm H brushed 304 stainless steel
  - 3x 2" confocal magnetron cathodes (inside), 4" substrate platen + dual semi-circular shutters (lid underside)
  - 7" Omron touchscreen HMI + Glassman HV PSU rack module
  - Rear throttle/gate valve, vacuum gauge, perforated fan grille, MFC ports, and spline-routed tubing/cables

Usage:
    python3 build_nanopvd.py --out ./public/models/moorfield-nanopvd-sputter.glb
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
    semicircle_plate,
    sloped_console,
    spline_tube,
    textured_quad,
    transform_mesh,
)


# =============================================================================
# 1. Procedural High-Resolution Instrument Textures (Embedded PNGs)
# =============================================================================

def _load_font(size):
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _load_font_regular(size):
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def make_front_decal_texture():
    """Front lower fascia silkscreen: nanoPVD (left) + MOORFIELD NANOTECHNOLOGY (right)."""
    W, H = 1024, 224
    img = Image.new("RGBA", (W, H), (221, 220, 213, 255))
    d = ImageDraw.Draw(img)

    # Subtle top/bottom panel seam lines
    d.line([(0, 2), (W, 2)], fill=(195, 194, 187, 255), width=2)
    d.line([(0, H - 3), (W, H - 3)], fill=(185, 184, 177, 255), width=2)

    # Left logo: 4 tapered horizontal bars above "nano" + bold "PVD"
    x0 = 44
    for k, bar_h in enumerate([4, 3, 2, 2]):
        y = 66 + k * 9
        d.rectangle([x0, y, x0 + 132, y + bar_h], fill=(32, 34, 38, 255))
    f_nano = _load_font(56)
    f_pvd = _load_font_regular(72)
    d.text((x0 - 2, 102), "nano", fill=(22, 24, 28, 255), font=f_nano)
    d.text((x0 + 138, 86), "PVD", fill=(22, 24, 28, 255), font=f_pvd)

    # Right logo: MOORFIELD / — NANOTECHNOLOGY —
    f_moor = _load_font_regular(34)
    f_sub = _load_font_regular(14)
    rx = 748
    d.text((rx, 114), "MOORFIELD", fill=(88, 90, 96, 255), font=f_moor)
    d.line([(rx, 162), (rx + 36, 162)], fill=(120, 122, 128, 255), width=2)
    d.text((rx + 42, 154), "NANOTECHNOLOGY", fill=(108, 110, 116, 255), font=f_sub)
    d.line([(rx + 188, 162), (rx + 220, 162)], fill=(120, 122, 128, 255), width=2)

    # Small recessed Allen screw heads on fascia
    for sx, sy in [(22, 42), (22, 196), (470, 196), (998, 196)]:
        d.ellipse([sx - 6, sy - 6, sx + 6, sy + 6], fill=(118, 120, 124, 255), outline=(80, 82, 86, 255))
        d.ellipse([sx - 2, sy - 2, sx + 2, sy + 2], fill=(60, 62, 66, 255))

    return img


def make_hmi_texture():
    """Omron 7-inch touchscreen HMI with 3x3 blue recipe/control tiles."""
    W, H = 512, 320
    img = Image.new("RGBA", (W, H), (22, 24, 28, 255))
    d = ImageDraw.Draw(img)

    # Outer bezel green power LED
    d.rectangle([24, 14, 34, 18], fill=(95, 225, 115, 255))
    f_tiny = _load_font_regular(11)
    d.text((W - 72, H - 20), "OMRON", fill=(150, 156, 166, 255), font=f_tiny)

    # Inner LCD active area
    lx0, ly0, lx1, ly1 = 30, 28, W - 30, H - 30
    d.rectangle([lx0, ly0, lx1, ly1], fill=(224, 232, 244, 255))
    # Header bar
    d.rectangle([lx0, ly0, lx1, ly0 + 22], fill=(185, 200, 225, 255))
    d.text((lx0 + 8, ly0 + 5), "nanoPVD-S10A  |  AUTO VACUUM  |  BASE: 4.2e-7 mbar", fill=(32, 46, 78, 255), font=f_tiny)

    # 3x3 grid of blue HMI buttons
    labels = [
        ["PUMP DOWN", "VENT", "RECIPES"],
        ["DC SPUTTER", "RF SPUTTER", "SHUTTER"],
        ["ROTATION", "MFC GAS", "SETTINGS"],
    ]
    gw = (lx1 - lx0 - 32) // 3
    gh = 44
    for r in range(3):
        for c in range(3):
            bx0 = lx0 + 10 + c * (gw + 6)
            by0 = ly0 + 34 + r * (gh + 8)
            fill = (68, 118, 212, 255) if (r, c) != (1, 0) else (48, 96, 196, 255)
            d.rectangle([bx0, by0, bx0 + gw, by0 + gh], fill=fill, outline=(42, 76, 148, 255), width=2)
            d.text((bx0 + 10, by0 + 16), labels[r][c], fill=(242, 246, 255, 255), font=f_tiny)

    # Bottom status strip
    d.rectangle([lx0 + 10, ly1 - 44, lx1 - 10, ly1 - 10], fill=(208, 218, 234, 255), outline=(160, 174, 198, 255))
    d.text((lx0 + 18, ly1 - 33), "Ar: 15.0 sccm   |   P: 3.0e-3 mbar   |   INTERLOCK: OK", fill=(36, 48, 72, 255), font=f_tiny)
    return img


def make_psu_texture():
    """Glassman High-Voltage DC PSU rack faceplate with glowing green 7-segment Sd / POL."""
    W, H = 512, 128
    img = Image.new("RGBA", (W, H), (22, 24, 27, 255))
    d = ImageDraw.Draw(img)

    # Left & right vertical louver vents
    for x in range(44, 96, 7):
        d.rectangle([x, 18, x + 3, H - 18], fill=(10, 11, 13, 255))
    for x in range(W - 76, W - 18, 7):
        d.rectangle([x, 18, x + 3, H - 18], fill=(10, 11, 13, 255))

    # Left mains rocker switch
    d.rectangle([14, 34, 36, 92], fill=(38, 40, 44, 255), outline=(66, 68, 74, 255), width=2)

    # Light-grey anodized inner instrument faceplate
    d.rectangle([104, 16, W - 86, H - 16], fill=(202, 206, 212, 255), outline=(90, 94, 102, 255), width=2)

    # Two dark 7-segment LED windows ("Sd" and "POL")
    f_led = _load_font(34)
    d.rectangle([156, 26, 244, 70], fill=(16, 22, 18, 255), outline=(60, 66, 72, 255), width=2)
    d.text((178, 30), "Sd", fill=(118, 245, 92, 255), font=f_led)

    d.rectangle([264, 26, 368, 70], fill=(16, 22, 18, 255), outline=(60, 66, 72, 255), width=2)
    d.text((280, 30), "POL", fill=(118, 245, 92, 255), font=f_led)

    # Left & right rotary knobs + tiny status LEDs
    for kx in (130, 396):
        d.ellipse([kx - 16, 48, kx + 16, 80], fill=(34, 36, 40, 255), outline=(120, 124, 130, 255), width=2)
        d.ellipse([kx - 5, 59, kx + 5, 69], fill=(185, 190, 196, 255))
    for lx, col in [(296, (235, 145, 40, 255)), (322, (80, 220, 95, 255)), (348, (80, 86, 94, 255))]:
        d.ellipse([lx - 6, 84, lx + 6, 96], fill=col)

    f_small = _load_font_regular(12)
    d.text((168, 82), "GLASSMAN HV", fill=(42, 58, 92, 255), font=f_small)
    return img


def make_rear_vent_texture():
    """Rear perforated ventilation grid on the left electronics bay (matching image_2989a3.jpg)."""
    W, H = 512, 512
    img = Image.new("RGBA", (W, H), (221, 220, 213, 255))
    d = ImageDraw.Draw(img)
    # Staggered circular perf holes
    for row in range(14):
        y = 32 + row * 34
        x_off = 16 if (row % 2) else 0
        for col in range(14):
            x = 28 + col * 34 + x_off
            if x < W - 24:
                d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=(38, 40, 44, 255))
    # Dark circular fan cutout in lower-left (behind 3D chrome wire grille)
    d.ellipse([48, 256, 268, 476], fill=(24, 26, 30, 255), outline=(140, 142, 146, 255), width=4)
    return img


# =============================================================================
# 2. First-Principles Moorfield nanoPVD-S10A Assembly
# =============================================================================

def build_nanopvd(out_path):
    b = GLBSceneBuilder("Moorfield_nanoPVD_S10A")

    # Register embedded PNG textures
    b.add_texture_pil("Tex_FrontDecal", make_front_decal_texture())
    b.add_texture_pil("Tex_HMI", make_hmi_texture())
    b.add_texture_pil("Tex_PSU", make_psu_texture())
    b.add_texture_pil("Tex_RearVent", make_rear_vent_texture())

    # Register auto-upgrade PBR materials
    b.add_material("MAT_Chassis_White",  (0.867, 0.863, 0.835, 1.0), metallic=0.06, roughness=0.40)
    b.add_material("MAT_Chassis_Decal",  (1.0, 1.0, 1.0, 1.0), metallic=0.06, roughness=0.40, base_texture="Tex_FrontDecal")
    b.add_material("MAT_Chassis_RearVent",(1.0, 1.0, 1.0, 1.0), metallic=0.06, roughness=0.44, base_texture="Tex_RearVent")
    b.add_material("MAT_Metal_SS304",    (0.76, 0.78, 0.81, 1.0), metallic=0.94, roughness=0.22)
    b.add_material("MAT_Metal_Alum",     (0.68, 0.70, 0.73, 1.0), metallic=0.88, roughness=0.30)
    b.add_material("MAT_Metal_DarkSteel",(0.22, 0.24, 0.27, 1.0), metallic=0.82, roughness=0.36)
    b.add_material("MAT_Metal_Brass",    (0.82, 0.68, 0.34, 1.0), metallic=0.90, roughness=0.28)
    b.add_material("MAT_Metal_Copper",   (0.82, 0.44, 0.24, 1.0), metallic=0.94, roughness=0.22)
    b.add_material("MAT_Rubber_Black",   (0.06, 0.06, 0.07, 1.0), metallic=0.02, roughness=0.85)
    b.add_material("MAT_Bezel_Black",    (0.08, 0.09, 0.11, 1.0), metallic=0.14, roughness=0.35)
    b.add_material("MAT_Emissive_HMI",   (1.0, 1.0, 1.0, 1.0), metallic=0.08, roughness=0.14,
                   emissive=(0.45, 0.45, 0.45), base_texture="Tex_HMI", emissive_texture="Tex_HMI")
    b.add_material("MAT_Emissive_PSU",   (1.0, 1.0, 1.0, 1.0), metallic=0.12, roughness=0.25,
                   emissive=(0.35, 0.35, 0.35), base_texture="Tex_PSU", emissive_texture="Tex_PSU")
    b.add_material("MAT_Glass_Viewport", (0.36, 0.24, 0.16, 0.46), metallic=0.08, roughness=0.06,
                   alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_Tube_Red",       (0.80, 0.12, 0.12, 1.0), metallic=0.05, roughness=0.36)
    b.add_material("MAT_Tube_Blue",      (0.10, 0.36, 0.84, 1.0), metallic=0.05, roughness=0.36)
    b.add_material("MAT_Tube_White",     (0.86, 0.87, 0.89, 1.0), metallic=0.05, roughness=0.45)
    b.add_material("MAT_Plug_Orange",    (0.92, 0.38, 0.08, 1.0), metallic=0.05, roughness=0.45)

    # =========================================================================
    # A. Main L-Shaped Powder-Coated Chassis (800 x 500 mm -> 4.00 x 2.50)
    # =========================================================================
    base_lower = transform_mesh(chamfer_box(4.00, 0.72, 2.48, 0.03), translate=(0.0, 0.44, 0.0))
    right_mid  = transform_mesh(chamfer_box(1.98, 0.68, 2.44, 0.03), translate=(1.01, 1.12, 0.0))
    right_hood = transform_mesh(sloped_console(1.96, 0.92, 2.40, 1.92), translate=(1.01, 1.91, -0.02))
    b.add_mesh("Chassis_Enclosure", merge_meshes([base_lower, right_mid, right_hood]), "MAT_Chassis_White")

    # 4 Rubber Feet resting cleanly at y = 0.0
    feet = [
        transform_mesh(cylinder(0.095, 0.105, 0.09, 18), translate=(fx, 0.045, fz))
        for fx in (-1.78, 1.78) for fz in (-1.02, 1.02)
    ]
    b.add_mesh("Rubber_Feet", merge_meshes(feet), "MAT_Rubber_Black")

    # Front lower silkscreen decal ("nanoPVD" + "MOORFIELD NANOTECHNOLOGY")
    b.add_mesh("Front_Fascia_Decal",
               transform_mesh(textured_quad(3.92, 0.66), translate=(0.0, 0.44, 1.246)),
               "MAT_Chassis_Decal")

    # =========================================================================
    # B. Right Console: Omron 7" Touchscreen HMI & Glassman HV PSU
    # =========================================================================
    # Exact sloped face plane: bottom (y=1.45, z=1.18) -> top (y=2.37, z=0.70), midpoint (y=1.91, z=0.94)
    slope_ang = -math.atan2(2.40 - 1.92, 0.92)
    ny = -math.sin(slope_ang)   # outward normal Y (>0)
    nz =  math.cos(slope_ang)   # outward normal Z (>0)
    bezel_d = 0.05
    hmi_y = 1.91 + (bezel_d * 0.5) * ny
    hmi_z = 0.94 + (bezel_d * 0.5) * nz
    b.add_mesh("HMI_Bezel",
               transform_mesh(chamfer_box(1.06, 0.68, bezel_d, 0.014),
                              translate=(1.01, hmi_y, hmi_z), rotate_xyz=(slope_ang, 0, 0)),
               "MAT_Bezel_Black")
    b.add_mesh("HMI_Touchscreen",
               transform_mesh(textured_quad(0.98, 0.60),
                              translate=(1.01, 1.91 + (bezel_d + 0.004) * ny, 0.94 + (bezel_d + 0.004) * nz),
                              rotate_xyz=(slope_ang, 0, 0)),
               "MAT_Emissive_HMI")

    # Glassman HV PSU Rack Module
    b.add_mesh("PSU_Bezel",
               transform_mesh(chamfer_box(1.18, 0.28, 0.05, 0.012), translate=(1.12, 1.18, 1.225)),
               "MAT_Bezel_Black")
    b.add_mesh("PSU_Faceplate",
               transform_mesh(textured_quad(1.14, 0.25), translate=(1.12, 1.18, 1.254)),
               "MAT_Emissive_PSU")

    # =========================================================================
    # C. Cylindrical Brushed-SS Vacuum Chamber (Φ250 mm OD x 259 mm H)
    # =========================================================================
    cx, cz = -1.04, 0.04
    chamber_r = 0.63
    chamber_h = 1.28
    base_y = 0.80

    chamber_ss = [
        # Stepped vacuum baseplate collar
        transform_mesh(cylinder(0.75, 0.77, 0.14, 48), translate=(cx, base_y + 0.07, cz)),
        transform_mesh(cylinder(0.69, 0.70, 0.06, 48), translate=(cx, base_y + 0.17, cz)),
        # Main hollow chamber wall (open interior so viewport looks inside!)
        transform_mesh(hollow_cylinder(chamber_r, chamber_r - 0.035, chamber_h, 48),
                       translate=(cx, base_y + 0.20 + chamber_h * 0.5, cz)),
        # Chamber floor plate
        transform_mesh(cylinder(chamber_r - 0.03, chamber_r - 0.03, 0.04, 40),
                       translate=(cx, base_y + 0.22, cz)),
        # Top hinged chamber lid + stepped lip
        transform_mesh(cylinder(0.68, 0.68, 0.08, 48), translate=(cx, base_y + 0.20 + chamber_h + 0.04, cz)),
        transform_mesh(cylinder(0.64, 0.64, 0.04, 48), translate=(cx, base_y + 0.20 + chamber_h + 0.10, cz)),
        # Rear lid hinge block
        transform_mesh(chamfer_box(0.24, 0.22, 0.20, 0.02),
                       translate=(cx, base_y + 0.20 + chamber_h, cz - 0.68)),
    ]

    # 8 perimeter base clamp blocks + hex bolts
    for k in range(8):
        ang = k * math.pi / 4.0 + 0.20
        lx = cx + 0.71 * math.cos(ang)
        lz = cz + 0.71 * math.sin(ang)
        chamber_ss.append(transform_mesh(chamfer_box(0.13, 0.15, 0.13, 0.015),
                                         translate=(lx, base_y + 0.18, lz), rotate_xyz=(0, -ang, 0)))
        chamber_ss.append(transform_mesh(hex_bolt(0.026, 0.022, 0.036, 0.008),
                                         translate=(lx, base_y + 0.255, lz)))

    # Front circular viewport flange + 6 perimeter hex bolts
    vp_y = base_y + 0.20 + chamber_h * 0.44
    vp_z = cz + chamber_r + 0.02
    chamber_ss.append(transform_mesh(hollow_cylinder(0.21, 0.13, 0.11, 32),
                                     translate=(cx, vp_y, vp_z), rotate_xyz=(math.pi / 2, 0, 0)))
    for k in range(6):
        ang = k * math.pi / 3.0 + math.pi / 6.0
        bx = cx + 0.172 * math.cos(ang)
        by = vp_y + 0.172 * math.sin(ang)
        chamber_ss.append(transform_mesh(hex_bolt(0.018, 0.020, 0.024, 0.006),
                                         translate=(bx, by, vp_z + 0.055), rotate_xyz=(math.pi / 2, 0, 0)))

    b.add_mesh("Vacuum_Chamber_SS", merge_meshes(chamber_ss), "MAT_Metal_SS304")

    # Viewport recessed tinted glass
    b.add_mesh("Viewport_Glass",
               transform_mesh(cylinder(0.13, 0.13, 0.025, 28),
                              translate=(cx, vp_y, vp_z + 0.02), rotate_xyz=(math.pi / 2, 0, 0)),
               "MAT_Glass_Viewport")

    # =========================================================================
    # D. Chamber Interior (3 Confocal 2" Magnetrons + Lid Platen & Dual Shutters)
    # =========================================================================
    cathode_bodies = []
    cathode_targets = []
    for k in range(3):
        ang = k * 2.0 * math.pi / 3.0 + math.pi / 6.0
        mx = cx + 0.24 * math.cos(ang)
        mz = cz + 0.24 * math.sin(ang)
        # Angled sputter-up magnetron body
        tilt_x = -0.22 * math.sin(ang)
        tilt_z =  0.22 * math.cos(ang)
        cathode_bodies.append(transform_mesh(cylinder(0.14, 0.15, 0.26, 24),
                                             translate=(mx, base_y + 0.36, mz),
                                             rotate_xyz=(tilt_x, 0, tilt_z)))
        # 2-inch copper target disc sitting on top of magnetron
        cathode_targets.append(transform_mesh(cylinder(0.115, 0.115, 0.025, 24),
                                              translate=(mx, base_y + 0.50, mz),
                                              rotate_xyz=(tilt_x, 0, tilt_z)))
    b.add_mesh("Interior_Magnetron_Guns", merge_meshes(cathode_bodies), "MAT_Metal_Alum")
    b.add_mesh("Interior_Cu_Targets", merge_meshes(cathode_targets), "MAT_Metal_Copper")

    # Lid underside: 4" central rotating substrate platen + 2 semi-circular shutters (image_2989e4.jpg)
    lid_under_y = base_y + 0.20 + chamber_h - 0.03
    lid_internals = [
        # Central 4" (100 mm -> r = 0.25) circular substrate platen
        transform_mesh(cylinder(0.25, 0.25, 0.03, 36), translate=(cx, lid_under_y - 0.07, cz)),
        # Central drive shaft
        transform_mesh(cylinder(0.035, 0.035, 0.09, 16), translate=(cx, lid_under_y - 0.02, cz)),
        # Left & right semi-circular shutter blades + swing arms
        transform_mesh(semicircle_plate(0.23, 0.015, 20),
                       translate=(cx - 0.10, lid_under_y - 0.14, cz + 0.04), rotate_xyz=(0, 0.45, 0)),
        transform_mesh(semicircle_plate(0.23, 0.015, 20),
                       translate=(cx + 0.10, lid_under_y - 0.14, cz - 0.04), rotate_xyz=(0, math.pi + 0.45, 0)),
        # Shutter swing shafts connecting to the two flanking feedthroughs
        transform_mesh(cylinder(0.025, 0.025, 0.14, 14), translate=(cx - 0.36, lid_under_y - 0.07, cz)),
        transform_mesh(cylinder(0.025, 0.025, 0.14, 14), translate=(cx + 0.36, lid_under_y - 0.07, cz)),
    ]
    b.add_mesh("Lid_Platen_And_Shutters", merge_meshes(lid_internals), "MAT_Metal_SS304")

    # =========================================================================
    # E. Top Feedthrough Assemblies (Close-up matched to image_2989c2.jpg)
    # =========================================================================
    lid_top_y = base_y + 0.20 + chamber_h + 0.12
    ft_ss = []
    ft_alum = []
    ft_dark = []
    ft_white = []

    # 1. Central Substrate Rotation / Z-Shift Column
    ft_ss.append(transform_mesh(cylinder(0.16, 0.17, 0.12, 28), translate=(cx, lid_top_y + 0.06, cz)))
    ft_ss.append(transform_mesh(cylinder(0.085, 0.085, 0.22, 24), translate=(cx, lid_top_y + 0.22, cz)))
    # 3 vertical standoff posts + hex nuts
    for k in range(3):
        ang = k * 2.0 * math.pi / 3.0 + math.pi / 6.0
        px = cx + 0.125 * math.cos(ang)
        pz = cz + 0.125 * math.sin(ang)
        ft_alum.append(transform_mesh(cylinder(0.018, 0.018, 0.56, 12), translate=(px, lid_top_y + 0.40, pz)))
        ft_ss.append(transform_mesh(hex_bolt(0.018, 0.016, 0.024, 0.005), translate=(px, lid_top_y + 0.70, pz)))
    # Central shaft + flexible jaw coupling
    ft_ss.append(transform_mesh(cylinder(0.025, 0.025, 0.38, 16), translate=(cx, lid_top_y + 0.48, cz)))
    ft_alum.append(transform_mesh(cylinder(0.055, 0.055, 0.12, 20), translate=(cx, lid_top_y + 0.54, cz)))
    ft_dark.append(transform_mesh(cylinder(0.056, 0.056, 0.025, 20), translate=(cx, lid_top_y + 0.54, cz)))
    # Upper circular motor mounting plate
    ft_alum.append(transform_mesh(cylinder(0.165, 0.165, 0.032, 28), translate=(cx, lid_top_y + 0.68, cz)))
    # Motor collar (black) + silver motor barrel + black domed cap
    ft_dark.append(transform_mesh(cylinder(0.075, 0.080, 0.12, 24), translate=(cx, lid_top_y + 0.76, cz)))
    ft_ss.append(transform_mesh(cylinder(0.062, 0.062, 0.18, 24), translate=(cx, lid_top_y + 0.91, cz)))
    ft_dark.append(transform_mesh(cylinder(0.056, 0.064, 0.14, 24), translate=(cx, lid_top_y + 1.07, cz)))

    # 2. Two Flanking Pneumatic Shutter Actuators (dx = ±0.38)
    for sign in (-1, 1):
        tx = cx + sign * 0.38
        # Hex vacuum rotary feedthrough base
        ft_ss.append(transform_mesh(cylinder(0.09, 0.095, 0.07, 6, smooth=False), translate=(tx, lid_top_y + 0.035, cz)))
        ft_ss.append(transform_mesh(cylinder(0.055, 0.055, 0.08, 20), translate=(tx, lid_top_y + 0.10, cz)))
        # Vertical L-shaped mounting bracket (rear side)
        ft_alum.append(transform_mesh(chamfer_box(0.14, 0.44, 0.025, 0.006),
                                      translate=(tx, lid_top_y + 0.24, cz - 0.09)))
        # Horizontal actuator shelf
        ft_alum.append(transform_mesh(chamfer_box(0.18, 0.035, 0.18, 0.008),
                                      translate=(tx, lid_top_y + 0.46, cz)))
        # Vertical coupler shaft
        ft_ss.append(transform_mesh(cylinder(0.024, 0.024, 0.34, 14), translate=(tx, lid_top_y + 0.28, cz)))
        # Cylindrical pneumatic rotary actuator body on top
        ft_alum.append(transform_mesh(cylinder(0.088, 0.088, 0.18, 24), translate=(tx, lid_top_y + 0.57, cz)))
        ft_dark.append(transform_mesh(cylinder(0.075, 0.078, 0.06, 22), translate=(tx, lid_top_y + 0.69, cz)))
        # White pneumatic push-fit elbow fitting on rear/side
        ft_white.append(transform_mesh(chamfer_box(0.06, 0.05, 0.08, 0.008),
                                       translate=(tx - sign * 0.09, lid_top_y + 0.54, cz - 0.06)))

    b.add_mesh("Top_Feedthroughs_SS", merge_meshes(ft_ss), "MAT_Metal_SS304")
    b.add_mesh("Top_Feedthroughs_Alum", merge_meshes(ft_alum), "MAT_Metal_Alum")
    b.add_mesh("Top_Actuator_Caps", merge_meshes(ft_dark), "MAT_Bezel_Black")
    b.add_mesh("Pneumatic_Fittings", merge_meshes(ft_white), "MAT_Tube_White")

    # =========================================================================
    # F. Rear Panel & Vacuum Pumping Assembly (Matched to image_2989a3.jpg)
    # =========================================================================
    rear_z = -1.246

    # 1. Rear Left Perforated Vent & 3D Chrome Wire Fan Guard (behind right-hand console -> x > 0 in world!)
    b.add_mesh("Rear_Perf_Vent_Panel",
               transform_mesh(textured_quad(1.15, 1.32, flip_x=True),
                              translate=(1.40, 0.78, rear_z - 0.006), rotate_xyz=(0, math.pi, 0)),
               "MAT_Chassis_RearVent")

    # 3D concentric chrome wire fan guard at (x = 1.62, y = 0.44, z = -1.26)
    fan_x, fan_y = 1.62, 0.44
    fan_rings = []
    for r in (0.07, 0.13, 0.19, 0.25, 0.30):
        fan_rings.append(transform_mesh(hollow_cylinder(r + 0.007, r - 0.007, 0.015, 28),
                                        translate=(fan_x, fan_y, rear_z - 0.015), rotate_xyz=(math.pi / 2, 0, 0)))
    # 4 cross wires
    for ang in (0, math.pi / 2):
        fan_rings.append(transform_mesh(cylinder(0.008, 0.008, 0.62, 8),
                                        translate=(fan_x, fan_y, rear_z - 0.018), rotate_xyz=(0, 0, ang)))
    b.add_mesh("Rear_Fan_Grille", merge_meshes(fan_rings), "MAT_Metal_SS304")

    # 2. Rear Power Strip (IEC C14 inlet, rocker switch, pump IEC outlet, recessed upper connector)
    pwr_dark = [
        transform_mesh(chamfer_box(0.22, 0.32, 0.04, 0.01), translate=(0.36, 0.56, rear_z - 0.015)),
        transform_mesh(chamfer_box(0.24, 0.16, 0.04, 0.01), translate=(0.36, 0.24, rear_z - 0.015)),
        # Recessed upper connector housing
        transform_mesh(chamfer_box(0.62, 0.18, 0.05, 0.01), translate=(0.48, 1.44, rear_z - 0.01)),
    ]
    # 3 black circular MFC caps on far right rear edge (world x = -1.86)
    for my in (0.24, 0.42, 0.60):
        pwr_dark.append(transform_mesh(cylinder(0.065, 0.065, 0.04, 18),
                                       translate=(-1.84, my, rear_z - 0.015), rotate_xyz=(math.pi / 2, 0, 0)))
    b.add_mesh("Rear_Power_And_MFC_Caps", merge_meshes(pwr_dark), "MAT_Bezel_Black")

    # Orange utility connector plug
    b.add_mesh("Rear_Orange_Connector",
               transform_mesh(chamfer_box(0.07, 0.09, 0.08, 0.01), translate=(0.68, 1.44, rear_z - 0.04)),
               "MAT_Plug_Orange")

    # Rear brass/steel bulkhead fittings (gas in, water in/out, service)
    bulkheads = []
    for bx, by in [(-0.70, 0.62), (-0.70, 0.44), (-0.70, 0.26), (-0.98, 0.62), (-0.98, 0.44), (-1.24, 0.58)]:
        bulkheads.append(transform_mesh(cylinder(0.036, 0.036, 0.06, 12),
                                        translate=(bx, by, rear_z - 0.025), rotate_xyz=(math.pi / 2, 0, 0)))
    b.add_mesh("Rear_Bulkhead_Fittings", merge_meshes(bulkheads), "MAT_Metal_Brass")

    # 3. Rear Vacuum Pumping Port: Throttle/Gate Valve + Active Vacuum Gauge on back of chamber
    valve_x, valve_y, valve_z = cx - 0.14, base_y + 0.48, cz - chamber_r - 0.26
    vac_hw = [
        # Pumping neck from chamber wall to throttle valve
        transform_mesh(cylinder(0.22, 0.22, 0.28, 28),
                       translate=(valve_x, valve_y, cz - chamber_r - 0.10), rotate_xyz=(math.pi / 2, 0, 0)),
        # Large circular throttle/gate valve body
        transform_mesh(cylinder(0.28, 0.28, 0.14, 32),
                       translate=(valve_x, valve_y, valve_z), rotate_xyz=(math.pi / 2, 0, 0)),
        # Top motor/gearbox block on throttle valve
        transform_mesh(chamfer_box(0.28, 0.18, 0.22, 0.02),
                       translate=(valve_x, valve_y + 0.30, valve_z + 0.04)),
        # Side KF25 flange stub
        transform_mesh(cylinder(0.08, 0.08, 0.18, 20),
                       translate=(valve_x - 0.34, valve_y + 0.04, valve_z), rotate_xyz=(0, 0, math.pi / 2)),
        # Edwards-style active vacuum gauge mounted to the right (+x) of the valve
        transform_mesh(cylinder(0.14, 0.14, 0.12, 24),
                       translate=(cx + 0.32, valve_y + 0.02, cz - chamber_r - 0.14), rotate_xyz=(math.pi / 2, 0, 0)),
    ]
    b.add_mesh("Rear_Vacuum_Throttle_Valve", merge_meshes(vac_hw), "MAT_Metal_Alum")

    # =========================================================================
    # G. 3D Spline-Routed Pneumatic Hoses, Water Loops & Power Cables
    # =========================================================================
    # 1. Red pneumatic lines from flanking shutter actuators looping around chamber to rear manifold
    red_tubes = [
        spline_tube([
            (cx - 0.30, lid_top_y + 0.54, cz - 0.10),
            (cx - 0.56, lid_top_y + 0.42, cz - 0.38),
            (cx - 0.78, lid_top_y - 0.10, cz - 0.56),
            (cx - 0.72, base_y + 0.56, cz - 0.88),
            (-1.05, 0.52, rear_z - 0.04),
        ], radius=0.016, radial_seg=8, samples_per_seg=8),
        spline_tube([
            (cx + 0.30, lid_top_y + 0.54, cz - 0.10),
            (cx + 0.05, lid_top_y + 0.38, cz - 0.32),
            (cx - 0.42, lid_top_y + 0.32, cz - 0.44),
            (cx - 0.74, lid_top_y - 0.24, cz - 0.60),
            (-0.98, 0.44, rear_z - 0.04),
        ], radius=0.016, radial_seg=8, samples_per_seg=8),
    ]
    b.add_mesh("Pneumatic_Red_Tubing", merge_meshes(red_tubes), "MAT_Tube_Red")

    # 2. Bright blue cooling/air tubing loops on the rear (matching image_2989a3.jpg)
    blue_tubes = [
        spline_tube([
            (-0.70, 0.60, rear_z - 0.05),
            (-0.72, 1.38, rear_z + 0.08),
            (-0.88, 1.62, rear_z + 0.18),
            (-0.96, 1.15, rear_z + 0.04),
            (-0.92, 0.48, rear_z - 0.05),
        ], radius=0.022, radial_seg=8, samples_per_seg=8),
        spline_tube([
            (-0.70, 0.44, rear_z - 0.05),
            (-0.56, 0.88, rear_z - 0.08),
            (-0.74, 1.26, rear_z + 0.05),
            (-0.82, 0.72, rear_z - 0.04),
        ], radius=0.020, radial_seg=8, samples_per_seg=8),
    ]
    b.add_mesh("Rear_Blue_Water_Loops", merge_meshes(blue_tubes), "MAT_Tube_Blue")

    # 3. White braided cable loop on rear bulkhead
    white_cable = spline_tube([
        (-0.78, 1.10, rear_z + 0.02),
        (-0.84, 0.52, rear_z - 0.14),
        (-0.74, 0.18, rear_z - 0.16),
        (-0.62, 0.34, rear_z - 0.12),
        (-0.66, 0.76, rear_z - 0.04),
    ], radius=0.019, radial_seg=8, samples_per_seg=8)
    b.add_mesh("Rear_White_Cable", white_cable, "MAT_Tube_White")

    # 4. Black power & throttle-valve umbilical cables
    black_cables = [
        # Upper console connector -> sweeping arch -> vacuum throttle valve
        spline_tube([
            (0.42, 1.44, rear_z - 0.05),
            (0.54, 0.96, rear_z - 0.18),
            (0.10, 0.74, rear_z - 0.14),
            (-0.52, 0.98, rear_z - 0.06),
            (valve_x, valve_y - 0.10, valve_z - 0.08),
        ], radius=0.020, radial_seg=8, samples_per_seg=8),
        # Central motor cable down to rear
        spline_tube([
            (cx + 0.06, lid_top_y + 0.96, cz - 0.02),
            (cx + 0.22, lid_top_y + 0.54, cz - 0.24),
            (cx + 0.36, lid_top_y - 0.20, cz - 0.58),
            (-0.20, 0.72, rear_z + 0.02),
        ], radius=0.014, radial_seg=8, samples_per_seg=8),
    ]
    b.add_mesh("Rear_Black_Umbilicals", merge_meshes(black_cables), "MAT_Rubber_Black")

    # =========================================================================
    # H. Empty Three.js Socket Anchors (Plug-and-Play FX & Camera Targets)
    # =========================================================================
    b.add_anchor("Anchor_Plasma_Core",      (cx, base_y + 0.20 + chamber_h * 0.45, cz))
    b.add_anchor("Anchor_Substrate_Platen", (cx, lid_under_y - 0.07, cz))
    b.add_anchor("Anchor_Viewport_Center",  (cx, vp_y, vp_z + 0.03))
    b.add_anchor("Anchor_Lid_Hinge",        (cx, base_y + 0.20 + chamber_h, cz - 0.68))
    b.add_anchor("Anchor_HMI_Center",       (1.01, hmi_y, hmi_z + 0.04))

    return b.export_glb(out_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build Moorfield nanoPVD-S10A first-principles GLB.")
    parser.add_argument("--out", default="moorfield-nanopvd-sputter.glb", help="Output .glb path")
    args = parser.parse_args()
    size_b, tris, nodes, anchors = build_nanopvd(args.out)
    print(f"Built {args.out}: {size_b/1024:.1f} KB | {tris:,} tris | {nodes} meshes | {anchors} anchors")
