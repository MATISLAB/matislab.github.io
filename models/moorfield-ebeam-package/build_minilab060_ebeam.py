#!/usr/bin/env python3
"""
MATIS Lab — First-Principles Moorfield MiniLab 060 E-Beam Evaporator (.glb) Builder
Scale: 1 scene unit = 300 mm (Cabinet: 1180 x 620 mm -> 3.94 x 2.06 units, base at y = 0, front = +Z)

Modeled directly from the IIT Madras MATIS Lab Moorfield MiniLab 060 reference photos & brochure:
  - Double-rack mobile cabinet on 4 swivel casters, matte-black rack doors, E-stop + key switch
  - 2x 19" rackmount power/control units (middle blue-LCD controller + lower louvered Ferrotec HV PSU)
  - 400 x 400 x 400 mm brushed 316SS box process chamber with hinged front door, dual stacked
    circular viewports, MOORFIELD / MINILAB 060 fascia silkscreen, 2 black cam-latch handles,
    left hinges, and dual blue water-cooling loops
  - Chamber interior: Telemark 4-pocket Cu e-beam crucible hearth, magnetic deflection poles,
    upper rotating substrate platen, and QCM sensor head
  - Tall top Z-shift/rotary manipulator tower + rear turbo pump & foreline hoses to floor backing pump
  - Right-side 6-way stainless load-lock chamber with gate valve, front viewport, top actuators,
    and angled support struts
  - Left-side long horizontal magnetic transfer arm, QCM monitor box, and articulated PC monitor +
    keyboard/mouse workstation

Usage:
    python3 build_minilab060_ebeam.py --out ./public/models/moorfield-ebeam.glb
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


def make_door_fascia_texture():
    """Brushed 316SS front chamber door silkscreen: MOORFIELD (top) & MINILAB 060 (bottom)."""
    W, H = 512, 512
    # Subtle horizontal brushed stainless grain
    rng = np.random.default_rng(42)
    base = np.full((H, W, 3), [176, 180, 184], dtype=np.float32)
    streaks = rng.normal(0, 4.5, (H, 1, 1))
    fine = rng.normal(0, 1.5, (H, W, 1))
    arr = np.clip(base + streaks + fine, 0, 255).astype(np.uint8)
    alpha = np.full((H, W, 1), 255, dtype=np.uint8)
    img = Image.fromarray(np.concatenate([arr, alpha], axis=2), mode="RGBA")
    d = ImageDraw.Draw(img)

    # Top MOORFIELD NANOTECHNOLOGY marking
    f_top = _font_reg(36)
    f_sub = _font_reg(12)
    d.text((132, 22), "MOORFIELD", fill=(56, 60, 66, 255), font=f_top)
    d.line([(132, 64), (176, 64)], fill=(84, 88, 94, 255), width=2)
    d.text((184, 57), "NANOTECHNOLOGY", fill=(72, 76, 82, 255), font=f_sub)
    d.line([(332, 64), (376, 64)], fill=(84, 88, 94, 255), width=2)

    # Bottom MINILAB 060 marking
    f_bot = _font_bold(26)
    d.text((146, 456), "MINILAB", fill=(54, 58, 64, 255), font=f_bot)
    d.text((284, 456), "060", fill=(32, 36, 42, 255), font=f_bot)
    return img


def make_rack_mid_psu_texture():
    """Middle 19" rackmount controller (silver-white faceplate, blue backlit LCD, buttons)."""
    W, H = 512, 144
    img = Image.new("RGBA", (W, H), (218, 220, 222, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([2, 2, W - 3, H - 3], outline=(140, 144, 150, 255), width=3)

    # Left/right rack ears
    d.rectangle([0, 0, 28, H], fill=(192, 196, 202, 255))
    d.rectangle([W - 28, 0, W, H], fill=(192, 196, 202, 255))
    for rx in (14, W - 14):
        for ry in (30, H - 30):
            d.ellipse([rx - 5, ry - 5, rx + 5, ry + 5], fill=(55, 58, 62, 255))

    # Central backlit blue LCD panel
    d.rectangle([148, 22, 364, 118], fill=(198, 204, 212, 255), outline=(92, 96, 104, 255), width=2)
    d.rectangle([162, 32, 350, 84], fill=(64, 116, 208, 255), outline=(34, 62, 118, 255), width=2)
    f_lcd = _font_bold(15)
    f_sm = _font_reg(11)
    d.text((174, 42), "HV: 8.00 kV   I: 42 mA", fill=(235, 245, 255, 255), font=f_lcd)
    d.text((174, 62), "POCKET: 2/4   READY", fill=(200, 232, 255, 255), font=f_sm)

    # Colored status buttons below LCD
    cols = [(72, 210, 92), (235, 190, 48), (225, 68, 62), (76, 132, 224), (160, 166, 174)]
    for k, col in enumerate(cols):
        bx = 178 + k * 34
        d.rectangle([bx, 94, bx + 20, 108], fill=col + (255,), outline=(60, 64, 70, 255))

    # Brand text left/right
    d.text((46, 98), "FERROTEC", fill=(68, 72, 80, 255), font=f_sm)
    d.text((386, 98), "E-BEAM HV", fill=(68, 72, 80, 255), font=f_sm)
    return img


def make_rack_bot_psu_texture():
    """Bottom 19" rackmount HV PSU / chiller unit (left green switch, center cooling grille)."""
    W, H = 512, 176
    img = Image.new("RGBA", (W, H), (214, 216, 218, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([2, 2, W - 3, H - 3], outline=(136, 140, 146, 255), width=3)

    # Left green power indicator + breaker switch
    d.rectangle([42, 74, 66, 104], fill=(42, 172, 76, 255), outline=(28, 74, 38, 255), width=2)
    d.rectangle([82, 66, 110, 112], fill=(48, 50, 56, 255), outline=(92, 96, 104, 255), width=2)

    # Central horizontal intake louver grille
    d.rectangle([146, 36, 344, 140], fill=(176, 180, 186, 255), outline=(112, 116, 122, 255), width=2)
    for y in range(44, 134, 9):
        d.rectangle([156, y, 334, y + 4], fill=(56, 60, 66, 255))

    # Right vertical bar indicators + handles
    d.rectangle([386, 46, 404, 130], fill=(42, 46, 52, 255))
    d.rectangle([422, 46, 440, 130], fill=(42, 46, 52, 255))
    f_sm = _font_reg(12)
    d.text((366, 144), "GENIUS / HV", fill=(72, 76, 84, 255), font=f_sm)
    return img


def make_qcm_monitor_texture():
    """Inficon-style QCM thickness monitor mounted left of chamber (green bar display + knob)."""
    W, H = 256, 128
    img = Image.new("RGBA", (W, H), (186, 190, 196, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([2, 2, W - 3, H - 3], outline=(90, 94, 100, 255), width=3)
    # Dark green OLED/VFD screen
    d.rectangle([24, 20, 182, 92], fill=(14, 24, 18, 255), outline=(66, 70, 76, 255), width=2)
    f_q = _font_bold(16)
    d.text((34, 30), "0.48 A/s", fill=(92, 242, 114, 255), font=f_q)
    d.text((34, 58), "42.6 nm", fill=(92, 242, 114, 255), font=f_q)
    # Right rotary encoder knob
    d.ellipse([200, 34, 238, 72], fill=(48, 52, 58, 255), outline=(120, 124, 130, 255), width=2)
    return img


def make_pc_monitor_texture():
    """Dark cleanroom deposition software UI on the articulated 24-inch widescreen monitor."""
    W, H = 512, 288
    img = Image.new("RGBA", (W, H), (16, 19, 24, 255))
    d = ImageDraw.Draw(img)
    # Subtle top bar
    d.rectangle([0, 0, W, 24], fill=(26, 31, 40, 255))
    f_sm = _font_reg(11)
    d.text((12, 6), "MINILAB 060  ·  E-BEAM DEPOSITION CONTROL  ·  P = 2.8e-7 mbar", fill=(154, 178, 224, 255), font=f_sm)
    # Left chamber schematic box + right rate trace
    d.rectangle([16, 38, 210, 256], fill=(22, 26, 34, 255), outline=(48, 56, 72, 255), width=2)
    d.rectangle([226, 38, 496, 168], fill=(20, 24, 32, 255), outline=(48, 56, 72, 255), width=2)
    d.rectangle([226, 180, 496, 256], fill=(22, 26, 34, 255), outline=(48, 56, 72, 255), width=2)
    # Deposition rate trace line
    pts = [(240 + k * 24, 140 - int(48 * (1 - math.exp(-k * 0.45)))) for k in range(11)]
    d.line(pts, fill=(92, 146, 255, 255), width=3)
    d.text((238, 46), "RATE: 0.50 A/s   THICKNESS: 50.0 nm", fill=(182, 206, 246, 255), font=f_sm)
    d.text((238, 194), "SOURCE: TELEMARK 4-POCKET  |  Ti / Au", fill=(162, 172, 192, 255), font=f_sm)
    d.text((238, 218), "LOAD-LOCK: VACUUM   SHUTTER: OPEN", fill=(98, 212, 134, 255), font=f_sm)
    return img


# =============================================================================
# 2. First-Principles Moorfield MiniLab 060 E-Beam Assembly
# =============================================================================

def build_minilab060_ebeam(out_path):
    b = GLBSceneBuilder("Moorfield_MiniLab_060_EBeam")

    # Embed PNG textures
    b.add_texture_pil("Tex_DoorFascia", make_door_fascia_texture())
    b.add_texture_pil("Tex_RackMid", make_rack_mid_psu_texture())
    b.add_texture_pil("Tex_RackBot", make_rack_bot_psu_texture())
    b.add_texture_pil("Tex_QCM", make_qcm_monitor_texture())
    b.add_texture_pil("Tex_PCMonitor", make_pc_monitor_texture())

    # Register auto-upgrade PBR materials
    b.add_material("MAT_Metal_SS316",    (0.74, 0.76, 0.79, 1.0), metallic=0.94, roughness=0.22)
    b.add_material("MAT_Metal_DoorTex",  (1.0, 1.0, 1.0, 1.0), metallic=0.82, roughness=0.28, base_texture="Tex_DoorFascia")
    b.add_material("MAT_Metal_Alum",     (0.66, 0.68, 0.72, 1.0), metallic=0.86, roughness=0.32)
    b.add_material("MAT_Metal_Frame",    (0.76, 0.78, 0.80, 1.0), metallic=0.55, roughness=0.38)
    b.add_material("MAT_Metal_DarkSteel",(0.18, 0.20, 0.23, 1.0), metallic=0.78, roughness=0.38)
    b.add_material("MAT_Metal_Copper",   (0.84, 0.45, 0.24, 1.0), metallic=0.95, roughness=0.22)
    b.add_material("MAT_Rack_Black",     (0.07, 0.08, 0.09, 1.0), metallic=0.14, roughness=0.46)
    b.add_material("MAT_Rubber_Black",   (0.05, 0.05, 0.06, 1.0), metallic=0.02, roughness=0.86)
    b.add_material("MAT_Glass_Viewport", (0.10, 0.14, 0.22, 0.48), metallic=0.10, roughness=0.06,
                   alpha_mode="BLEND", double_sided=True)
    b.add_material("MAT_EStop_Red",      (0.84, 0.12, 0.10, 1.0), metallic=0.06, roughness=0.32)
    b.add_material("MAT_EStop_Yellow",   (0.92, 0.74, 0.10, 1.0), metallic=0.06, roughness=0.38)
    b.add_material("MAT_Tube_Blue",      (0.10, 0.36, 0.84, 1.0), metallic=0.05, roughness=0.35)
    b.add_material("MAT_Tube_Red",       (0.82, 0.18, 0.12, 1.0), metallic=0.05, roughness=0.35)
    b.add_material("MAT_Emissive_RackMid",(1.0, 1.0, 1.0, 1.0), metallic=0.10, roughness=0.28,
                   emissive=(0.24, 0.28, 0.36), base_texture="Tex_RackMid", emissive_texture="Tex_RackMid")
    b.add_material("MAT_Emissive_RackBot",(1.0, 1.0, 1.0, 1.0), metallic=0.12, roughness=0.34,
                   emissive=(0.08, 0.10, 0.08), base_texture="Tex_RackBot", emissive_texture="Tex_RackBot")
    b.add_material("MAT_Emissive_QCM",   (1.0, 1.0, 1.0, 1.0), metallic=0.12, roughness=0.25,
                   emissive=(0.18, 0.32, 0.20), base_texture="Tex_QCM", emissive_texture="Tex_QCM")
    b.add_material("MAT_Emissive_PC",    (1.0, 1.0, 1.0, 1.0), metallic=0.08, roughness=0.16,
                   emissive=(0.28, 0.32, 0.42), base_texture="Tex_PCMonitor", emissive_texture="Tex_PCMonitor")

    # =========================================================================
    # A. Double-Rack Mobile Cabinet Base (1180 x 620 x 912 mm -> 3.94 x 2.06 x 3.04)
    # =========================================================================
    # Silver-grey outer aluminum extrusion frame + side/rear panels
    cab_frame = [
        # Main cabinet shell
        transform_mesh(chamfer_box(3.94, 2.70, 2.06, 0.03), translate=(0.0, 1.59, 0.0)),
    ]
    b.add_mesh("Cabinet_Frame_Body", merge_meshes(cab_frame), "MAT_Metal_Frame")

    # Brushed stainless steel worktop plate (y = 2.94..3.04)
    b.add_mesh("Cabinet_Worktop_SS",
               transform_mesh(chamfer_box(4.02, 0.10, 2.14, 0.02), translate=(0.0, 2.99, 0.0)),
               "MAT_Metal_SS316")

    # 4 heavy-duty swivel casters resting cleanly at y = 0.0
    caster_wheels = []
    caster_brackets = []
    for cx_w in (-1.74, 1.74):
        for cz_w in (-0.82, 0.82):
            caster_brackets.append(transform_mesh(chamfer_box(0.16, 0.12, 0.16, 0.015), translate=(cx_w, 0.18, cz_w)))
            caster_wheels.append(transform_mesh(cylinder(0.10, 0.10, 0.09, 20),
                                                translate=(cx_w, 0.10, cz_w), rotate_xyz=(0, 0, math.pi / 2)))
    b.add_mesh("Cabinet_Caster_Brackets", merge_meshes(caster_brackets), "MAT_Metal_SS316")
    b.add_mesh("Cabinet_Caster_Wheels", merge_meshes(caster_wheels), "MAT_Rubber_Black")

    # Front matte-black 19" rack bays (left bay + right full-height cabinet door)
    rack_black = [
        # Left rack bay backing & blanking panels
        transform_mesh(chamfer_box(1.76, 2.48, 0.06, 0.01), translate=(-0.96, 1.59, 1.03)),
        # Right cabinet door
        transform_mesh(chamfer_box(1.76, 2.48, 0.06, 0.01), translate=(+0.96, 1.59, 1.03)),
    ]
    b.add_mesh("Cabinet_Rack_Doors", merge_meshes(rack_black), "MAT_Rack_Black")

    # Middle & bottom 19" silver rackmount instruments on left bay (3D bezels + crisp UV faceplates)
    rack_bezels = [
        transform_mesh(chamfer_box(1.70, 0.48, 0.04, 0.01), translate=(-0.96, 1.48, 1.08)),
        transform_mesh(chamfer_box(1.70, 0.58, 0.04, 0.01), translate=(-0.96, 0.68, 1.08)),
    ]
    b.add_mesh("Rack_PSU_Bezels", merge_meshes(rack_bezels), "MAT_Metal_Alum")
    b.add_mesh("Rack_Mid_Controller",
               transform_mesh(textured_quad(1.66, 0.46), translate=(-0.96, 1.48, 1.104)),
               "MAT_Emissive_RackMid")
    b.add_mesh("Rack_Bot_HV_PSU",
               transform_mesh(textured_quad(1.66, 0.56), translate=(-0.96, 0.68, 1.104)),
               "MAT_Emissive_RackBot")

    # E-Stop mushroom button + yellow collar + key on upper-left of right door
    b.add_mesh("EStop_Collar",
               transform_mesh(cylinder(0.085, 0.085, 0.03, 20),
                              translate=(0.28, 2.60, 1.075), rotate_xyz=(math.pi / 2, 0, 0)),
               "MAT_EStop_Yellow")
    b.add_mesh("EStop_Button",
               transform_mesh(cylinder(0.062, 0.055, 0.06, 20),
                              translate=(0.28, 2.60, 1.105), rotate_xyz=(math.pi / 2, 0, 0)),
               "MAT_EStop_Red")

    # =========================================================================
    # B. 400 x 400 x 400 mm Box Process Chamber (x = +0.86, y = 3.04..4.42)
    # =========================================================================
    ch_x, ch_y, ch_z = 0.86, 3.73, 0.06
    ch_w, ch_h, ch_d = 1.36, 1.38, 1.36
    wall_t = 0.06

    # Build hollow 5-wall stainless box so interior crucible/platen are real geometry
    ch_walls = [
        # Floor & Roof
        transform_mesh(chamfer_box(ch_w, wall_t, ch_d, 0.015), translate=(ch_x, ch_y - ch_h * 0.5 + wall_t * 0.5, ch_z)),
        transform_mesh(chamfer_box(ch_w, wall_t, ch_d, 0.015), translate=(ch_x, ch_y + ch_h * 0.5 - wall_t * 0.5, ch_z)),
        # Rear, Left & Right walls
        transform_mesh(chamfer_box(ch_w, ch_h, wall_t, 0.015), translate=(ch_x, ch_y, ch_z - ch_d * 0.5 + wall_t * 0.5)),
        transform_mesh(chamfer_box(wall_t, ch_h, ch_d, 0.015), translate=(ch_x - ch_w * 0.5 + wall_t * 0.5, ch_y, ch_z)),
        transform_mesh(chamfer_box(wall_t, ch_h, ch_d, 0.015), translate=(ch_x + ch_w * 0.5 - wall_t * 0.5, ch_y, ch_z)),
        # Thick front hinged door slab (z = +0.74..+0.82)
        transform_mesh(chamfer_box(ch_w + 0.04, ch_h + 0.02, 0.08, 0.018), translate=(ch_x, ch_y, ch_z + ch_d * 0.5 + 0.04)),
        # 2 Left barrel hinges
        transform_mesh(chamfer_box(0.11, 0.16, 0.12, 0.015), translate=(ch_x - ch_w * 0.5 - 0.04, ch_y + 0.42, ch_z + ch_d * 0.5 + 0.03)),
        transform_mesh(chamfer_box(0.11, 0.16, 0.12, 0.015), translate=(ch_x - ch_w * 0.5 - 0.04, ch_y - 0.42, ch_z + ch_d * 0.5 + 0.03)),
    ]

    # Dual vertically stacked circular viewport collars on front door
    door_front_z = ch_z + ch_d * 0.5 + 0.08
    vp_upper_y = ch_y + 0.24
    vp_lower_y = ch_y - 0.16
    for vy in (vp_upper_y, vp_lower_y):
        ch_walls.append(transform_mesh(hollow_cylinder(0.22, 0.16, 0.07, 32),
                                       translate=(ch_x, vy, door_front_z + 0.03), rotate_xyz=(math.pi / 2, 0, 0)))
    b.add_mesh("Process_Chamber_SS", merge_meshes(ch_walls), "MAT_Metal_SS316")

    # Front door brushed-SS silkscreen ("MOORFIELD" top / "MINILAB 060" bottom)
    b.add_mesh("Chamber_Door_Decal",
               transform_mesh(textured_quad(ch_w - 0.02, ch_h - 0.02), translate=(ch_x, ch_y, door_front_z + 0.010)),
               "MAT_Metal_DoorTex")

    # Dual dark shuttered viewport glass discs
    vp_glass = [
        transform_mesh(cylinder(0.16, 0.16, 0.02, 28),
                       translate=(ch_x, vy, door_front_z + 0.045), rotate_xyz=(math.pi / 2, 0, 0))
        for vy in (vp_upper_y, vp_lower_y)
    ]
    b.add_mesh("Chamber_Viewport_Glass", merge_meshes(vp_glass), "MAT_Glass_Viewport")

    # Right-side black horizontal cam-latch door handles (top & bottom)
    door_handles = []
    for hy in (ch_y + 0.36, ch_y - 0.36):
        door_handles.append(transform_mesh(chamfer_box(0.46, 0.07, 0.07, 0.012),
                                           translate=(ch_x + ch_w * 0.5 - 0.06, hy, door_front_z + 0.045)))
        door_handles.append(transform_mesh(chamfer_box(0.12, 0.14, 0.12, 0.015),
                                           translate=(ch_x + ch_w * 0.5 + 0.08, hy, door_front_z - 0.02)))
    b.add_mesh("Chamber_Door_Latches", merge_meshes(door_handles), "MAT_Rack_Black")

    # =========================================================================
    # C. Chamber Interior (Telemark 4-Pocket Cu E-Beam Hearth + Substrate Stage)
    # =========================================================================
    hearth_cu = [
        transform_mesh(cylinder(0.28, 0.30, 0.16, 28), translate=(ch_x, ch_y - 0.50, ch_z)),
        # 4 crucible pockets arranged on turret pitch circle
        *[transform_mesh(hollow_cylinder(0.065, 0.042, 0.05, 16),
                         translate=(ch_x + 0.14 * math.cos(k * math.pi / 2), ch_y - 0.40, ch_z + 0.14 * math.sin(k * math.pi / 2)))
          for k in range(4)],
    ]
    b.add_mesh("Interior_EBeam_Hearth_Cu", merge_meshes(hearth_cu), "MAT_Metal_Copper")

    interior_ss = [
        # Magnetic deflection pole shoes flanking the crucible
        transform_mesh(chamfer_box(0.10, 0.22, 0.34, 0.015), translate=(ch_x - 0.34, ch_y - 0.44, ch_z)),
        transform_mesh(chamfer_box(0.10, 0.22, 0.34, 0.015), translate=(ch_x + 0.34, ch_y - 0.44, ch_z)),
        # Upper rotating substrate platen / dome
        transform_mesh(cylinder(0.34, 0.38, 0.07, 32), translate=(ch_x, ch_y + 0.44, ch_z)),
        transform_mesh(cylinder(0.05, 0.05, 0.22, 16), translate=(ch_x, ch_y + 0.56, ch_z)),
        # QCM quartz crystal rate sensor head on angled arm
        transform_mesh(cylinder(0.055, 0.055, 0.07, 18), translate=(ch_x - 0.40, ch_y + 0.18, ch_z), rotate_xyz=(0, 0, -0.55)),
    ]
    b.add_mesh("Interior_Stage_And_QCM", merge_meshes(interior_ss), "MAT_Metal_SS316")

    # =========================================================================
    # D. Top Z-Shift / Rotary Manipulator Tower & Rear Turbo Pump
    # =========================================================================
    ch_top_y = ch_y + ch_h * 0.5
    top_ss = [
        # Central CF flange collar
        transform_mesh(cylinder(0.24, 0.26, 0.10, 28), translate=(ch_x, ch_top_y + 0.05, ch_z)),
        # Tall vertical stainless bellows / linear guide column
        transform_mesh(cylinder(0.07, 0.07, 1.48, 20), translate=(ch_x - 0.08, ch_top_y + 0.80, ch_z)),
        # Secondary vacuum port / gauge on top-left
        transform_mesh(cylinder(0.10, 0.11, 0.14, 20), translate=(ch_x - 0.42, ch_top_y + 0.07, ch_z)),
        transform_mesh(cylinder(0.055, 0.055, 0.28, 16), translate=(ch_x - 0.42, ch_top_y + 0.26, ch_z)),
        # Upper mounting bracket + rotary head
        transform_mesh(chamfer_box(0.32, 0.08, 0.24, 0.015), translate=(ch_x - 0.02, ch_top_y + 1.54, ch_z)),
        # Rear ISO160 Turbomolecular Pump hanging off the back of the chamber
        transform_mesh(cylinder(0.30, 0.30, 0.54, 28),
                       translate=(ch_x, ch_y - 0.12, ch_z - ch_d * 0.5 - 0.28), rotate_xyz=(math.pi / 2, 0, 0)),
    ]
    b.add_mesh("Top_Manipulator_And_Turbo_SS", merge_meshes(top_ss), "MAT_Metal_SS316")

    top_dark = [
        # Tall black linear Z-shift rail extrusion next to stainless bellows
        transform_mesh(chamfer_box(0.14, 1.42, 0.14, 0.015), translate=(ch_x + 0.10, ch_top_y + 0.78, ch_z - 0.06)),
        # Top stepper motor cap
        transform_mesh(cylinder(0.08, 0.08, 0.24, 18), translate=(ch_x + 0.08, ch_top_y + 1.66, ch_z - 0.04)),
    ]
    b.add_mesh("Top_Manipulator_Rail", merge_meshes(top_dark), "MAT_Metal_DarkSteel")

    # =========================================================================
    # E. Right-Side 6-Way Stainless Load-Lock Chamber + Support Struts + Pump
    # =========================================================================
    ll_x, ll_y, ll_z = ch_x + ch_w * 0.5 + 0.88, ch_y + 0.04, ch_z
    ll_ss = [
        # Gate-valve neck + dual heavy bolted CF flanges between main chamber & load-lock
        transform_mesh(cylinder(0.24, 0.24, 0.54, 28),
                       translate=(ch_x + ch_w * 0.5 + 0.27, ll_y, ll_z), rotate_xyz=(0, 0, math.pi / 2)),
        transform_mesh(cylinder(0.34, 0.34, 0.09, 32),
                       translate=(ch_x + ch_w * 0.5 + 0.16, ll_y, ll_z), rotate_xyz=(0, 0, math.pi / 2)),
        transform_mesh(cylinder(0.34, 0.34, 0.09, 32),
                       translate=(ch_x + ch_w * 0.5 + 0.42, ll_y, ll_z), rotate_xyz=(0, 0, math.pi / 2)),
        # Main 6-way load-lock cross body (horizontal + vertical cylinders)
        transform_mesh(cylinder(0.28, 0.28, 0.84, 32), translate=(ll_x, ll_y, ll_z), rotate_xyz=(0, 0, math.pi / 2)),
        transform_mesh(cylinder(0.24, 0.24, 0.72, 28), translate=(ll_x, ll_y, ll_z)),
        # Front viewport stub on load-lock (+Z)
        transform_mesh(hollow_cylinder(0.24, 0.15, 0.24, 28),
                       translate=(ll_x, ll_y, ll_z + 0.26), rotate_xyz=(math.pi / 2, 0, 0)),
        # Heavy right-hand bolted end flange (+X)
        transform_mesh(cylinder(0.34, 0.34, 0.12, 32),
                       translate=(ll_x + 0.44, ll_y, ll_z), rotate_xyz=(0, 0, math.pi / 2)),
        # Top load-lock pneumatic valve & gauge stack
        transform_mesh(cylinder(0.08, 0.08, 0.62, 18), translate=(ll_x - 0.12, ll_y + 0.66, ll_z)),
        transform_mesh(cylinder(0.11, 0.11, 0.10, 20), translate=(ll_x - 0.12, ll_y + 0.96, ll_z)),
        transform_mesh(chamfer_box(0.34, 0.22, 0.24, 0.02), translate=(ll_x + 0.26, ll_y + 0.76, ll_z)),
        # Two angled tubular stainless support struts bracing load-lock down to cabinet floor frame
        transform_mesh(cylinder(0.036, 0.036, 3.24, 14),
                       translate=(ll_x - 0.26, 1.84, ll_z + 0.12), rotate_xyz=(0, 0, -0.22)),
        transform_mesh(cylinder(0.036, 0.036, 3.24, 14),
                       translate=(ll_x - 0.26, 1.84, ll_z - 0.12), rotate_xyz=(0, 0, -0.22)),
    ]
    # Perimeter bolts on load-lock right flange
    for k in range(8):
        ang = k * math.pi / 4.0
        ll_ss.append(transform_mesh(hex_bolt(0.022, 0.025, 0.030, 0.006),
                                    translate=(ll_x + 0.50, ll_y + 0.28 * math.cos(ang), ll_z + 0.28 * math.sin(ang)),
                                    rotate_xyz=(0, 0, -math.pi / 2)))
    b.add_mesh("LoadLock_Chamber_SS", merge_meshes(ll_ss), "MAT_Metal_SS316")

    b.add_mesh("LoadLock_Viewport_Glass",
               transform_mesh(cylinder(0.15, 0.15, 0.02, 24),
                              translate=(ll_x, ll_y, ll_z + 0.37), rotate_xyz=(math.pi / 2, 0, 0)),
               "MAT_Glass_Viewport")

    # Floor Rotary/Scroll Backing Pump sitting beside right leg of cabinet (y = 0.0..0.68)
    pump_x, pump_z = 2.42, -0.22
    pump_parts = [
        transform_mesh(chamfer_box(0.76, 0.10, 0.56, 0.015), translate=(pump_x, 0.05, pump_z)),
        transform_mesh(cylinder(0.24, 0.24, 0.58, 24), translate=(pump_x, 0.34, pump_z), rotate_xyz=(0, 0, math.pi / 2)),
        transform_mesh(chamfer_box(0.32, 0.36, 0.34, 0.02), translate=(pump_x - 0.28, 0.32, pump_z)),
    ]
    b.add_mesh("Backing_Pump_Alum", merge_meshes(pump_parts), "MAT_Metal_Alum")

    # Corrugated flexible stainless vacuum foreline hoses from load-lock/turbo to floor backing pump
    forelines = [
        spline_tube([
            (ll_x - 0.22, ll_y - 0.34, ll_z - 0.06),
            (ll_x + 0.28, 2.35, ll_z - 0.12),
            (ll_x + 0.56, 1.55, ll_z - 0.18),
            (pump_x + 0.10, 0.82, pump_z),
            (pump_x - 0.20, 0.50, pump_z),
        ], radius=0.052, radial_seg=10, samples_per_seg=8),
        spline_tube([
            (ch_x + 0.20, ch_y - 0.36, ch_z - ch_d * 0.5 - 0.38),
            (1.96, 2.15, -0.45),
            (2.38, 1.15, -0.34),
            (pump_x + 0.12, 0.54, pump_z - 0.04),
        ], radius=0.046, radial_seg=10, samples_per_seg=8),
    ]
    b.add_mesh("Vacuum_Foreline_Hoses", merge_meshes(forelines), "MAT_Metal_Alum")

    # =========================================================================
    # F. Left-Side Long Horizontal Magnetic Transfer Arm + QCM Monitor
    # =========================================================================
    arm_y = ch_y + 0.04
    arm_ss = [
        # Chamber left port flange
        transform_mesh(cylinder(0.14, 0.14, 0.12, 24),
                       translate=(ch_x - ch_w * 0.5 - 0.06, arm_y, ch_z + 0.14), rotate_xyz=(0, 0, math.pi / 2)),
        # Long horizontal stainless transfer tube extending out to x = -3.72
        transform_mesh(cylinder(0.058, 0.058, 3.84, 20),
                       translate=(-1.80, arm_y, ch_z + 0.14), rotate_xyz=(0, 0, math.pi / 2)),
        # Outer magnetic coupling handle sleeve at far left end
        transform_mesh(cylinder(0.092, 0.092, 0.32, 22),
                       translate=(-3.58, arm_y, ch_z + 0.14), rotate_xyz=(0, 0, math.pi / 2)),
    ]
    b.add_mesh("Magnetic_Transfer_Arm_SS", merge_meshes(arm_ss), "MAT_Metal_SS316")

    # Compact QCM deposition controller box mounted left of chamber
    qcm_x, qcm_y, qcm_z = -0.24, ch_y + 0.16, ch_z - 0.06
    b.add_mesh("QCM_Controller_Case",
               transform_mesh(chamfer_box(0.56, 0.32, 0.42, 0.015), translate=(qcm_x, qcm_y, qcm_z)),
               "MAT_Metal_Alum")
    b.add_mesh("QCM_Controller_Screen",
               transform_mesh(textured_quad(0.52, 0.27), translate=(qcm_x, qcm_y, qcm_z + 0.215)),
               "MAT_Emissive_QCM")

    # =========================================================================
    # G. Articulated PC Monitor & Keyboard Workstation (Left of Cabinet)
    # =========================================================================
    ws_dark = [
        # Vertical desk-clamp mounting pole
        transform_mesh(cylinder(0.042, 0.042, 1.38, 16), translate=(-1.52, 3.72, 0.22)),
        # Horizontal monitor swing arm
        transform_mesh(chamfer_box(0.92, 0.065, 0.065, 0.01), translate=(-1.10, 3.44, 0.16)),
        # 24" Widescreen monitor housing
        transform_mesh(chamfer_box(1.38, 0.80, 0.07, 0.015), translate=(-2.12, 4.10, -0.02)),
        # Articulated keyboard tray pole + tray + keyboard + mouse
        transform_mesh(cylinder(0.036, 0.036, 0.56, 14), translate=(-1.96, 3.04, 0.62)),
        transform_mesh(chamfer_box(1.42, 0.035, 0.48, 0.01),
                       translate=(-2.18, 3.28, 0.48), rotate_xyz=(0.08, 0, 0)),
        transform_mesh(chamfer_box(0.96, 0.032, 0.32, 0.008),
                       translate=(-2.34, 3.31, 0.48), rotate_xyz=(0.08, 0, 0)),
        transform_mesh(chamfer_box(0.14, 0.038, 0.20, 0.012),
                       translate=(-1.66, 3.31, 0.48), rotate_xyz=(0.08, 0, 0)),
    ]
    b.add_mesh("Workstation_Monitor_And_Tray", merge_meshes(ws_dark), "MAT_Rack_Black")

    b.add_mesh("Workstation_PC_Screen",
               transform_mesh(textured_quad(1.30, 0.72), translate=(-2.12, 4.10, 0.024)),
               "MAT_Emissive_PC")

    # =========================================================================
    # H. Door Blue Cooling Loops & Overhead Utility Cables
    # =========================================================================
    blue_loops = [
        spline_tube([
            (ch_x - 0.32, ch_y + 0.26, door_front_z + 0.02),
            (ch_x - 0.54, ch_y + 0.12, door_front_z + 0.09),
            (ch_x - 0.68, ch_y + 0.08, door_front_z - 0.04),
            (ch_x - 0.70, ch_y + 0.04, ch_z + 0.28),
        ], radius=0.022, radial_seg=8, samples_per_seg=8),
        spline_tube([
            (ch_x - 0.32, ch_y - 0.08, door_front_z + 0.02),
            (ch_x - 0.56, ch_y - 0.22, door_front_z + 0.10),
            (ch_x - 0.70, ch_y - 0.26, door_front_z - 0.04),
            (ch_x - 0.70, ch_y - 0.22, ch_z + 0.24),
        ], radius=0.022, radial_seg=8, samples_per_seg=8),
    ]
    b.add_mesh("Door_Blue_Water_Loops", merge_meshes(blue_loops), "MAT_Tube_Blue")

    overhead_red = spline_tube([
        (ch_x + 0.12, ch_top_y + 0.12, ch_z - 0.10),
        (ch_x + 0.78, ch_top_y + 0.46, ch_z - 0.08),
        (ll_x - 0.12, ll_y + 0.88, ll_z - 0.04),
    ], radius=0.018, radial_seg=8, samples_per_seg=8)
    b.add_mesh("Overhead_Red_Line", overhead_red, "MAT_Tube_Red")

    # =========================================================================
    # I. Empty Three.js Socket Anchors (Plug-and-Play FX & Camera Targets)
    # =========================================================================
    b.add_anchor("Anchor_EBeam_Origin",     (ch_x, ch_y - 0.38, ch_z))
    b.add_anchor("Anchor_Substrate_Stage",  (ch_x, ch_y + 0.42, ch_z))
    b.add_anchor("Anchor_Viewport_Upper",   (ch_x, vp_upper_y, door_front_z + 0.05))
    b.add_anchor("Anchor_Viewport_Lower",   (ch_x, vp_lower_y, door_front_z + 0.05))
    b.add_anchor("Anchor_LoadLock_Center",  (ll_x, ll_y, ll_z))
    b.add_anchor("Anchor_PC_Monitor",       (-2.12, 4.10, 0.04))

    return b.export_glb(out_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build Moorfield MiniLab 060 E-Beam Evaporator GLB.")
    parser.add_argument("--out", default="moorfield-ebeam.glb", help="Output .glb path")
    args = parser.parse_args()
    size_b, tris, nodes, anchors = build_minilab060_ebeam(args.out)
    print(f"Built {args.out}: {size_b/1024:.1f} KB | {tris:,} tris | {nodes} meshes | {anchors} anchors")
