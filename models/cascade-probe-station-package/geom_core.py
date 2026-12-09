#!/usr/bin/env python3
"""
MATIS Lab — Shared First-Principles CAD-to-glTF 2.0 Core (geom_core.py)
Dependencies: numpy, pillow (PIL)

Features:
  - Spec-compliant glTF 2.0 (.glb) binary exporter with embedded PNG textures
  - Full POSITION, NORMAL, TEXCOORD_0 support
  - Empty Transform Anchor nodes (Anchor_*) for Three.js physics/FX sockets
  - Auto-upgrade material prefixes (MAT_Metal_*, MAT_Glass_*, MAT_Emissive_*, MAT_Chassis_*)
  - Mechanical primitives: chamfer_box, sloped_console, cylinder, hollow_cylinder,
    hex_bolt, semicircle_plate, spline_tube (Catmull-Rom 3D hoses/cables), textured_quad
"""

import io
import json
import math
import os
import struct
import numpy as np


# =============================================================================
# 1. Mesh Helpers & Transforms (mesh tuple = (v, n, uv, idx))
# =============================================================================

def _flat_normals_with_uv(verts, tris, uvs=None):
    v = verts[tris]  # (F, 3, 3)
    e1 = v[:, 1] - v[:, 0]
    e2 = v[:, 2] - v[:, 0]
    n = np.cross(e1, e2)
    lens = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.divide(n, np.maximum(lens, 1e-12))
    out_v = v.reshape(-1, 3).astype(np.float32)
    out_n = np.repeat(n, 3, axis=0).astype(np.float32)
    if uvs is not None:
        out_uv = uvs[tris].reshape(-1, 2).astype(np.float32)
    else:
        out_uv = np.zeros((len(out_v), 2), dtype=np.float32)
    out_i = np.arange(len(out_v), dtype=np.uint32)
    return out_v, out_n, out_uv, out_i


def transform_mesh(mesh, translate=(0, 0, 0), rotate_xyz=(0, 0, 0), scale=(1, 1, 1)):
    v, n, uv, i = mesh
    v = v.copy().astype(np.float32)
    n = n.copy().astype(np.float32)
    sx, sy, sz = scale
    v[:, 0] *= sx
    v[:, 1] *= sy
    v[:, 2] *= sz

    rx, ry, rz = rotate_xyz
    R = np.eye(3, dtype=np.float32)
    if rx != 0:
        c, s = math.cos(rx), math.sin(rx)
        R = np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=np.float32) @ R
    if ry != 0:
        c, s = math.cos(ry), math.sin(ry)
        R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float32) @ R
    if rz != 0:
        c, s = math.cos(rz), math.sin(rz)
        R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=np.float32) @ R

    v = v @ R.T
    n = n @ R.T
    lens = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.divide(n, np.maximum(lens, 1e-12)).astype(np.float32)

    tx, ty, tz = translate
    v[:, 0] += tx
    v[:, 1] += ty
    v[:, 2] += tz
    return v, n, uv.copy().astype(np.float32), i.copy()


def merge_meshes(parts):
    vs, ns, uvs, is_ = [], [], [], []
    offset = 0
    for v, n, uv, idx in parts:
        vs.append(v)
        ns.append(n)
        uvs.append(uv)
        is_.append(idx + offset)
        offset += len(v)
    return (
        np.vstack(vs).astype(np.float32),
        np.vstack(ns).astype(np.float32),
        np.vstack(uvs).astype(np.float32),
        np.concatenate(is_).astype(np.uint32),
    )


# =============================================================================
# 2. Mechanical CAD Primitives
# =============================================================================

def plain_box(w, h, d):
    hx, hy, hz = w * 0.5, h * 0.5, d * 0.5
    verts = np.array([
        [-hx, -hy,  hz], [ hx, -hy,  hz], [ hx,  hy,  hz], [-hx,  hy,  hz],
        [-hx, -hy, -hz], [ hx, -hy, -hz], [ hx,  hy, -hz], [-hx,  hy, -hz],
    ], dtype=np.float32)
    tris = np.array([
        [0, 1, 2], [0, 2, 3],
        [5, 4, 7], [5, 7, 6],
        [1, 5, 6], [1, 6, 2],
        [4, 0, 3], [4, 3, 7],
        [3, 2, 6], [3, 6, 7],
        [4, 5, 1], [4, 1, 0],
    ], dtype=np.uint32)
    return _flat_normals_with_uv(verts, tris)


def chamfer_box(w, h, d, bevel=0.03):
    b = min(bevel, w * 0.25, h * 0.25, d * 0.25)
    hx, hy, hz = w * 0.5, h * 0.5, d * 0.5
    if b <= 1e-5:
        return plain_box(w, h, d)

    def ring(rx, rz, y, cb):
        ix, iz = rx - cb, rz - cb
        return np.array([
            [ ix, y,  rz], [ rx, y,  iz], [ rx, y, -iz], [ ix, y, -rz],
            [-ix, y, -rz], [-rx, y, -iz], [-rx, y,  iz], [-ix, y,  rz],
        ], dtype=np.float32)

    rings = [
        ring(hx - b, hz - b, -hy, b * 0.5),
        ring(hx,     hz,     -hy + b, b),
        ring(hx,     hz,      hy - b, b),
        ring(hx - b, hz - b,  hy, b * 0.5),
    ]
    verts = np.vstack(rings)
    c_bot = len(verts)
    c_top = len(verts) + 1
    verts = np.vstack([verts, [[0, -hy, 0], [0, hy, 0]]]).astype(np.float32)

    tris = []
    N = 8
    for k in range(3):
        b0, b1 = k * N, (k + 1) * N
        for j in range(N):
            jn = (j + 1) % N
            tris.append([b0 + j, b0 + jn, b1 + jn])
            tris.append([b0 + j, b1 + jn, b1 + j])
    for j in range(N):
        jn = (j + 1) % N
        tris.append([c_bot, jn, j])
        tris.append([c_top, 3 * N + j, 3 * N + jn])
    return _flat_normals_with_uv(verts, np.array(tris, dtype=np.uint32))


def sloped_console(w, h, d, top_d):
    """Trapezoidal hood: flat back (-Z), sloped front (+Z)."""
    hx, hy, hz = w * 0.5, h * 0.5, d * 0.5
    fz_top = -hz + top_d
    verts = np.array([
        [-hx, -hy,  hz],    [ hx, -hy,  hz],    [ hx,  hy,  fz_top], [-hx,  hy,  fz_top],
        [-hx, -hy, -hz],    [ hx, -hy, -hz],    [ hx,  hy, -hz],     [-hx,  hy, -hz],
    ], dtype=np.float32)
    tris = np.array([
        [0, 1, 2], [0, 2, 3],
        [5, 4, 7], [5, 7, 6],
        [1, 5, 6], [1, 6, 2],
        [4, 0, 3], [4, 3, 7],
        [3, 2, 6], [3, 6, 7],
        [4, 5, 1], [4, 1, 0],
    ], dtype=np.uint32)
    return _flat_normals_with_uv(verts, tris)


def cylinder(radius_top, radius_bot, height, segments=32, smooth=True, cap=True):
    hy = height * 0.5
    angles = np.linspace(0, 2 * math.pi, segments, endpoint=False)
    ca, sa = np.cos(angles), np.sin(angles)

    parts_v, parts_n, parts_uv, parts_i = [], [], [], []
    offset = 0

    if smooth:
        slope = (radius_bot - radius_top) / max(height, 1e-6)
        v_s, n_s, uv_s, i_s = [], [], [], []
        for k in range(segments):
            nx, nz = ca[k], sa[k]
            nl = math.sqrt(nx * nx + slope * slope + nz * nz)
            u = k / segments
            v_s.append([radius_bot * nx, -hy, radius_bot * nz])
            n_s.append([nx / nl, slope / nl, nz / nl])
            uv_s.append([u, 0.0])
            v_s.append([radius_top * nx,  hy, radius_top * nz])
            n_s.append([nx / nl, slope / nl, nz / nl])
            uv_s.append([u, 1.0])
        for k in range(segments):
            kn = (k + 1) % segments
            b0, t0 = 2 * k, 2 * k + 1
            b1, t1 = 2 * kn, 2 * kn + 1
            i_s.extend([b0, b1, t1, b0, t1, t0])
        parts_v.append(np.array(v_s, dtype=np.float32))
        parts_n.append(np.array(n_s, dtype=np.float32))
        parts_uv.append(np.array(uv_s, dtype=np.float32))
        parts_i.append(np.array(i_s, dtype=np.uint32) + offset)
        offset += len(v_s)
    else:
        verts = []
        for k in range(segments):
            verts.append([radius_bot * ca[k], -hy, radius_bot * sa[k]])
            verts.append([radius_top * ca[k],  hy, radius_top * sa[k]])
        tris = []
        for k in range(segments):
            kn = (k + 1) % segments
            b0, t0 = 2 * k, 2 * k + 1
            b1, t1 = 2 * kn, 2 * kn + 1
            tris.extend([[b0, b1, t1], [b0, t1, t0]])
        vs, ns, uvs, idxs = _flat_normals_with_uv(np.array(verts, dtype=np.float32), np.array(tris, dtype=np.uint32))
        parts_v.append(vs); parts_n.append(ns); parts_uv.append(uvs); parts_i.append(idxs + offset)
        offset += len(vs)

    if cap:
        v_top = [[0, hy, 0]] + [[radius_top * ca[k], hy, radius_top * sa[k]] for k in range(segments)]
        n_top = [[0, 1, 0]] * (segments + 1)
        uv_top = [[0.5, 0.5]] + [[0.5 + 0.5 * ca[k], 0.5 + 0.5 * sa[k]] for k in range(segments)]
        i_top = []
        for k in range(segments):
            kn = (k + 1) % segments
            i_top.extend([0, 1 + kn, 1 + k])
        parts_v.append(np.array(v_top, dtype=np.float32))
        parts_n.append(np.array(n_top, dtype=np.float32))
        parts_uv.append(np.array(uv_top, dtype=np.float32))
        parts_i.append(np.array(i_top, dtype=np.uint32) + offset)
        offset += len(v_top)

        v_bot = [[0, -hy, 0]] + [[radius_bot * ca[k], -hy, radius_bot * sa[k]] for k in range(segments)]
        n_bot = [[0, -1, 0]] * (segments + 1)
        uv_bot = [[0.5, 0.5]] + [[0.5 + 0.5 * ca[k], 0.5 + 0.5 * sa[k]] for k in range(segments)]
        i_bot = []
        for k in range(segments):
            kn = (k + 1) % segments
            i_bot.extend([0, 1 + k, 1 + kn])
        parts_v.append(np.array(v_bot, dtype=np.float32))
        parts_n.append(np.array(n_bot, dtype=np.float32))
        parts_uv.append(np.array(uv_bot, dtype=np.float32))
        parts_i.append(np.array(i_bot, dtype=np.uint32) + offset)

    return (
        np.vstack(parts_v).astype(np.float32),
        np.vstack(parts_n).astype(np.float32),
        np.vstack(parts_uv).astype(np.float32),
        np.concatenate(parts_i).astype(np.uint32),
    )


def hollow_cylinder(r_outer, r_inner, height, segments=32):
    hy = height * 0.5
    angles = np.linspace(0, 2 * math.pi, segments, endpoint=False)
    ca, sa = np.cos(angles), np.sin(angles)
    verts, tris = [], []
    for k in range(segments):
        verts.append([r_outer * ca[k], -hy, r_outer * sa[k]])
        verts.append([r_outer * ca[k],  hy, r_outer * sa[k]])
        verts.append([r_inner * ca[k],  hy, r_inner * sa[k]])
        verts.append([r_inner * ca[k], -hy, r_inner * sa[k]])
    for k in range(segments):
        kn = (k + 1) % segments
        a, b = 4 * k, 4 * kn
        tris.extend([[a + 0, b + 0, b + 1], [a + 0, b + 1, a + 1]])
        tris.extend([[a + 1, b + 1, b + 2], [a + 1, b + 2, a + 2]])
        tris.extend([[a + 2, b + 2, b + 3], [a + 2, b + 3, a + 3]])
        tris.extend([[a + 3, b + 3, b + 0], [a + 3, b + 0, a + 0]])
    return _flat_normals_with_uv(np.array(verts, dtype=np.float32), np.array(tris, dtype=np.uint32))


def hex_bolt(head_r=0.03, head_h=0.025, washer_r=0.042, washer_h=0.01):
    head = transform_mesh(cylinder(head_r, head_r, head_h, segments=6, smooth=False), translate=(0, washer_h + head_h * 0.5, 0))
    washer = transform_mesh(cylinder(washer_r, washer_r, washer_h, segments=16, smooth=True), translate=(0, washer_h * 0.5, 0))
    return merge_meshes([washer, head])


def semicircle_plate(radius, thickness, segments=20):
    """D-shaped semi-circular shutter blade in XZ plane, flat edge along X."""
    hy = thickness * 0.5
    angles = np.linspace(0, math.pi, segments + 1)
    verts = [[0.0, -hy, 0.0], [0.0, hy, 0.0]]
    for a in angles:
        verts.append([radius * math.cos(a), -hy, radius * math.sin(a)])
        verts.append([radius * math.cos(a),  hy, radius * math.sin(a)])
    tris = []
    for k in range(segments):
        b0, t0 = 2 + 2 * k, 3 + 2 * k
        b1, t1 = 2 + 2 * (k + 1), 3 + 2 * (k + 1)
        tris.append([0, b0, b1])       # bottom
        tris.append([1, t1, t0])       # top
        tris.append([b0, t0, t1])      # curved edge
        tris.append([b0, t1, b1])
    # Flat closing face along diameter
    b_start, t_start = 2, 3
    b_end, t_end = 2 + 2 * segments, 3 + 2 * segments
    tris.append([b_end, t_end, t_start])
    tris.append([b_end, t_start, b_start])
    return _flat_normals_with_uv(np.array(verts, dtype=np.float32), np.array(tris, dtype=np.uint32))


def textured_quad(w, h, flip_x=False):
    """Flat quad facing +Z centered at origin with clean 0..1 UVs (top-left = 0,0)."""
    hx, hy = w * 0.5, h * 0.5
    v = np.array([
        [-hx, -hy, 0.0],
        [ hx, -hy, 0.0],
        [ hx,  hy, 0.0],
        [-hx,  hy, 0.0],
    ], dtype=np.float32)
    n = np.array([[0.0, 0.0, 1.0]] * 4, dtype=np.float32)
    u0, u1 = (1.0, 0.0) if flip_x else (0.0, 1.0)
    uv = np.array([[u0, 1.0], [u1, 1.0], [u1, 0.0], [u0, 0.0]], dtype=np.float32)
    idx = np.array([0, 1, 2, 0, 2, 3], dtype=np.uint32)
    return v, n, uv, idx


def _catmull_rom(pts, samples_per_seg=10):
    pts = np.asarray(pts, dtype=np.float32)
    if len(pts) < 2:
        return pts
    ext = np.vstack([pts[0:1], pts, pts[-1:]])
    out = []
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        for s in range(samples_per_seg):
            t = s / samples_per_seg
            t2, t3 = t * t, t * t * t
            pt = 0.5 * (
                (2 * p1)
                + (-p0 + p2) * t
                + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                + (-p0 + 3 * p1 - 3 * p2 + p3) * t3
            )
            out.append(pt)
    out.append(pts[-1])
    return np.array(out, dtype=np.float32)


def spline_tube(control_points, radius=0.02, radial_seg=10, samples_per_seg=10):
    """Smooth 3D swept tube along Catmull-Rom spline (ideal for pneumatic hoses & cables)."""
    spine = _catmull_rom(control_points, samples_per_seg=samples_per_seg)
    M = len(spine)
    # Parallel transport frame to prevent twisting
    tangents = np.zeros_like(spine)
    tangents[0] = spine[1] - spine[0]
    tangents[-1] = spine[-1] - spine[-2]
    for i in range(1, M - 1):
        tangents[i] = spine[i + 1] - spine[i - 1]
    tangents /= np.maximum(np.linalg.norm(tangents, axis=1, keepdims=True), 1e-8)

    up = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    if abs(np.dot(tangents[0], up)) > 0.9:
        up = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    normal = np.cross(tangents[0], up)
    normal /= np.linalg.norm(normal)

    angles = np.linspace(0, 2 * math.pi, radial_seg, endpoint=False)
    ca, sa = np.cos(angles), np.sin(angles)

    verts, norms, uvs, tris = [], [], [], []
    for i in range(M):
        t = tangents[i]
        if i > 0:
            # Project previous normal perpendicular to current tangent
            normal = normal - np.dot(normal, t) * t
            nl = np.linalg.norm(normal)
            normal = normal / nl if nl > 1e-6 else np.cross(t, np.array([0, 1, 0], dtype=np.float32))
        binorm = np.cross(t, normal)
        v_coord = i / max(M - 1, 1)
        for j in range(radial_seg):
            d = ca[j] * normal + sa[j] * binorm
            verts.append(spine[i] + radius * d)
            norms.append(d)
            uvs.append([j / radial_seg, v_coord])

    for i in range(M - 1):
        r0, r1 = i * radial_seg, (i + 1) * radial_seg
        for j in range(radial_seg):
            jn = (j + 1) % radial_seg
            tris.extend([r0 + j, r0 + jn, r1 + jn, r0 + j, r1 + jn, r1 + j])

    return (
        np.array(verts, dtype=np.float32),
        np.array(norms, dtype=np.float32),
        np.array(uvs, dtype=np.float32),
        np.array(tris, dtype=np.uint32),
    )


# =============================================================================
# 3. Spec-Compliant glTF 2.0 (.glb) Scene Builder (with Textures & Anchors)
# =============================================================================

class GLBSceneBuilder:
    def __init__(self, scene_name="MATIS_Asset"):
        self.scene_name = scene_name
        self.materials = []
        self.mat_map = {}
        self.textures = []       # list of PIL.Image PNG bytes
        self.tex_map = {}
        self.nodes = []
        self.anchors = []        # list of (name, (x,y,z))

    def add_texture_pil(self, name, pil_image):
        if name in self.tex_map:
            return self.tex_map[name]
        buf = io.BytesIO()
        pil_image.save(buf, format="PNG", optimize=True)
        idx = len(self.textures)
        self.textures.append((name, buf.getvalue()))
        self.tex_map[name] = idx
        return idx

    def add_material(self, name, base_color=(0.8, 0.8, 0.8, 1.0), metallic=0.0,
                     roughness=0.5, emissive=(0.0, 0.0, 0.0), alpha_mode="OPAQUE",
                     double_sided=False, base_texture=None, emissive_texture=None):
        if name in self.mat_map:
            return self.mat_map[name]
        pbr = {
            "baseColorFactor": [float(c) for c in base_color],
            "metallicFactor": float(metallic),
            "roughnessFactor": float(roughness),
        }
        if base_texture is not None:
            pbr["baseColorTexture"] = {"index": self.tex_map[base_texture]}
        mat = {
            "name": name,
            "pbrMetallicRoughness": pbr,
            "doubleSided": bool(double_sided),
        }
        if any(e > 0 for e in emissive) or emissive_texture is not None:
            mat["emissiveFactor"] = [float(e) for e in (emissive if any(e > 0 for e in emissive) else (1.0, 1.0, 1.0))]
        if emissive_texture is not None:
            mat["emissiveTexture"] = {"index": self.tex_map[emissive_texture]}
        if alpha_mode != "OPAQUE":
            mat["alphaMode"] = alpha_mode
        idx = len(self.materials)
        self.materials.append(mat)
        self.mat_map[name] = idx
        return idx

    def add_mesh(self, name, mesh_tuple, material_name):
        v, n, uv, i = mesh_tuple
        self.nodes.append({
            "name": name,
            "v": np.ascontiguousarray(v, dtype=np.float32),
            "n": np.ascontiguousarray(n, dtype=np.float32),
            "uv": np.ascontiguousarray(uv, dtype=np.float32),
            "i": np.ascontiguousarray(i, dtype=np.uint32),
            "mat": self.mat_map[material_name],
        })

    def add_anchor(self, name, position=(0.0, 0.0, 0.0)):
        """Adds an empty glTF transform node for Three.js socket binding."""
        self.anchors.append((name, [float(p) for p in position]))

    def export_glb(self, filepath):
        bin_chunks = bytearray()
        buffer_views = []
        accessors = []
        meshes = []
        gltf_nodes = []
        gltf_images = []
        gltf_textures = []

        def append_buffer(data_bytes, target=None):
            pad = (4 - (len(bin_chunks) % 4)) % 4
            if pad:
                bin_chunks.extend(b"\x00" * pad)
            offset = len(bin_chunks)
            bin_chunks.extend(data_bytes)
            bv = {"buffer": 0, "byteOffset": offset, "byteLength": len(data_bytes)}
            if target is not None:
                bv["target"] = target
            bv_idx = len(buffer_views)
            buffer_views.append(bv)
            return bv_idx

        # 1. Embed PNG textures
        for tex_name, png_bytes in self.textures:
            bv_img = append_buffer(png_bytes, target=None)
            img_idx = len(gltf_images)
            gltf_images.append({"name": tex_name, "mimeType": "image/png", "bufferView": bv_img})
            gltf_textures.append({"source": img_idx, "sampler": 0})

        # 2. Embed Meshes
        for node in self.nodes:
            v, n, uv, i = node["v"], node["n"], node["uv"], node["i"]

            bv_v = append_buffer(v.tobytes(), 34962)
            acc_v = len(accessors)
            accessors.append({
                "bufferView": bv_v, "componentType": 5126, "count": len(v), "type": "VEC3",
                "min": [float(x) for x in v.min(axis=0)], "max": [float(x) for x in v.max(axis=0)],
            })

            bv_n = append_buffer(n.tobytes(), 34962)
            acc_n = len(accessors)
            accessors.append({"bufferView": bv_n, "componentType": 5126, "count": len(n), "type": "VEC3"})

            bv_uv = append_buffer(uv.tobytes(), 34962)
            acc_uv = len(accessors)
            accessors.append({"bufferView": bv_uv, "componentType": 5126, "count": len(uv), "type": "VEC2"})

            bv_i = append_buffer(i.tobytes(), 34963)
            acc_i = len(accessors)
            accessors.append({
                "bufferView": bv_i, "componentType": 5125, "count": len(i), "type": "SCALAR",
                "min": [int(i.min())], "max": [int(i.max())],
            })

            mesh_idx = len(meshes)
            meshes.append({
                "name": node["name"],
                "primitives": [{
                    "attributes": {"POSITION": acc_v, "NORMAL": acc_n, "TEXCOORD_0": acc_uv},
                    "indices": acc_i,
                    "material": node["mat"],
                }],
            })
            gltf_nodes.append({"name": node["name"], "mesh": mesh_idx})

        # 3. Empty Anchor Nodes
        for aname, apos in self.anchors:
            gltf_nodes.append({"name": aname, "translation": apos})

        pad = (4 - (len(bin_chunks) % 4)) % 4
        if pad:
            bin_chunks.extend(b"\x00" * pad)

        gltf = {
            "asset": {"version": "2.0", "generator": "MATIS Lab First-Principles CAD Engine"},
            "scene": 0,
            "scenes": [{"name": self.scene_name, "nodes": list(range(len(gltf_nodes)))}],
            "nodes": gltf_nodes,
            "meshes": meshes,
            "materials": self.materials,
            "accessors": accessors,
            "bufferViews": buffer_views,
            "buffers": [{"byteLength": len(bin_chunks)}],
        }
        if gltf_images:
            gltf["images"] = gltf_images
            gltf["textures"] = gltf_textures
            gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]

        json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
        jpad = (4 - (len(json_bytes) % 4)) % 4
        if jpad:
            json_bytes += b" " * jpad

        total_length = 12 + 8 + len(json_bytes) + 8 + len(bin_chunks)
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        with open(filepath, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, total_length))
            f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
            f.write(json_bytes)
            f.write(struct.pack("<II", len(bin_chunks), 0x004E4942))
            f.write(bin_chunks)

        tris = sum(len(n["i"]) // 3 for n in self.nodes)
        return os.path.getsize(filepath), tris, len(self.nodes), len(self.anchors)
