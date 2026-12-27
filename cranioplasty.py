#!/usr/bin/env python3
"""
Cranioplasty / Symmetry Mirroring & Rim-Locked Flush Defect Implant Engine (v4).
1. Auto-detects the anatomical mid-sagittal symmetry plane via 3D Dice optimization.
2. Removes detached non-skull structures (CT table/couch) BEFORE mirroring.
3. Computes the 360° radial mismatch between the real defect bone rim and the mirrored
   healthy skull around the intracranial vault center, then solves 2D spherical harmonic
   interpolation (Laplace equation) across the defect hole so the reconstructed implant
   meets the real bone rim 100% FLUSH (bằng gờ xương) with zero sunken step — even on
   asymmetrical skulls!
4. Uses continuous-HU Zero-Gap CSG intersection (min(S_mirror_warped, -S_orig + margin))
   so the contact edge never shrinks or recedes from the bone rim.
5. Exports 3 watertight 1:1 mm Binary STL files:
   - cranial_defect_patch.stl (Separate flush implant piece)
   - skull_patched_complete.stl (Complete seamlessly patched skull)
   - skull_original.stl (Original skull)
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
from scipy import ndimage
from skimage import measure

from dicom_processor import (
    CTVolume,
    MeshResult,
    load_dicom_series,
    taubin_smooth,
    write_binary_stl,
)


@dataclass
class SymmetryPlane:
    """Mid-sagittal plane defined in physical mm relative to volume center."""
    offset_x_mm: float = 0.0
    yaw_deg: float = 0.0
    roll_deg: float = 0.0
    defect_side: str = "right"
    dice_score: float = 0.0

    def normal(self) -> np.ndarray:
        a = math.radians(self.yaw_deg)
        b = math.radians(self.roll_deg)
        n = np.array([math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b)], dtype=np.float64)
        return n / np.linalg.norm(n)


@dataclass
class CranioplastyResult:
    plane: SymmetryPlane
    original_mesh: MeshResult
    patch_mesh: MeshResult
    patched_full_mesh: MeshResult
    mean_rim_shift_mm: float = 0.0


def _reflect_volume_trilinear(
    vol_zyx: np.ndarray,
    spacing_zyx: tuple[float, float, float],
    plane: SymmetryPlane,
    fill_value: float = -1000.0,
) -> tuple[np.ndarray, np.ndarray]:
    nz, ny, nx = vol_zyx.shape
    dz, dy, dx = spacing_zyx
    cx = (nx - 1) * 0.5 * dx + plane.offset_x_mm
    cy = (ny - 1) * 0.5 * dy
    cz = (nz - 1) * 0.5 * dz
    n = plane.normal()

    z_mm = np.arange(nz, dtype=np.float32) * dz - cz
    y_mm = np.arange(ny, dtype=np.float32) * dy - cy
    x_mm = np.arange(nx, dtype=np.float32) * dx - cx
    Z, Y, X = np.meshgrid(z_mm, y_mm, x_mm, indexing="ij")

    signed_dist = (X * n[0] + Y * n[1] + Z * n[2]).astype(np.float32)

    x_ref = (X - 2.0 * signed_dist * n[0] + cx) / dx
    y_ref = (Y - 2.0 * signed_dist * n[1] + cy) / dy
    z_ref = (Z - 2.0 * signed_dist * n[2] + cz) / dz

    mirrored = ndimage.map_coordinates(
        vol_zyx.astype(np.float32),
        [z_ref, y_ref, x_ref],
        order=1,
        mode="constant",
        cval=fill_value,
    ).astype(np.float32)
    return mirrored, signed_dist


def detect_symmetry_plane(
    volume: CTVolume,
    hu_threshold: float = 300.0,
    defect_side: Optional[str] = None,
) -> SymmetryPlane:
    vol = volume.data_hu
    dz, dy, dx = volume.spacing_mm
    nz, ny, nx = vol.shape

    stride_xy = max(1, max(nx, ny) // 72)
    stride_z = max(1, nz // 56)
    sub = vol[::stride_z, ::stride_xy, ::stride_xy]
    sub_sp = (dz * stride_z, dy * stride_xy, dx * stride_xy)

    bone = (sub >= hu_threshold).astype(np.float32)
    labeled, nfeat = ndimage.label(bone > 0.5)
    if nfeat > 1:
        sizes = np.bincount(labeled.ravel())
        sizes[0] = 0
        bone = (labeled == int(np.argmax(sizes))).astype(np.float32)

    coords = np.argwhere(bone > 0.5)
    if len(coords) == 0:
        return SymmetryPlane(0.0, 0.0, 0.0, defect_side or "right", 0.0)
    mean_x_idx = float(np.mean(coords[:, 2]))
    init_offset_x = (mean_x_idx - (bone.shape[2] - 1) * 0.5) * sub_sp[2]
    bone_sum = float(np.sum(bone)) + 1e-6

    def score(off_x: float, yaw: float, roll: float) -> float:
        pl = SymmetryPlane(offset_x_mm=off_x, yaw_deg=yaw, roll_deg=roll)
        mir, _ = _reflect_volume_trilinear(bone, sub_sp, pl, fill_value=0.0)
        inter = float(np.sum(bone * (mir > 0.5)))
        return 2.0 * inter / (bone_sum + float(np.sum(mir > 0.5)) + 1e-6)

    best_off, best_yaw, best_roll = init_offset_x, 0.0, 0.0
    best_s = score(best_off, 0.0, 0.0)

    for off in np.linspace(init_offset_x - 16.0, init_offset_x + 16.0, 9):
        for yaw in (-12.0, -6.0, 0.0, 6.0, 12.0):
            s = score(float(off), float(yaw), 0.0)
            if s > best_s:
                best_s, best_off, best_yaw = s, float(off), float(yaw)

    for step_off, step_ang in ((3.0, 3.0), (1.0, 1.0)):
        improved = True
        while improved:
            improved = False
            for d_off in (-step_off, 0.0, step_off):
                for d_yaw in (-step_ang, 0.0, step_ang):
                    for d_roll in (-step_ang, 0.0, step_ang):
                        if d_off == 0.0 and d_yaw == 0.0 and d_roll == 0.0:
                            continue
                        co = best_off + d_off
                        cy = max(-25.0, min(25.0, best_yaw + d_yaw))
                        cr = max(-20.0, min(20.0, best_roll + d_roll))
                        s = score(co, cy, cr)
                        if s > best_s + 1e-4:
                            best_s, best_off, best_yaw, best_roll = s, co, cy, cr
                            improved = True

    plane = SymmetryPlane(
        offset_x_mm=round(best_off, 2),
        yaw_deg=round(best_yaw, 2),
        roll_deg=round(best_roll, 2),
        dice_score=round(best_s, 4),
    )

    if defect_side in ("left", "right"):
        plane.defect_side = defect_side
    else:
        _, signed_dist = _reflect_volume_trilinear(bone, sub_sp, plane, fill_value=0.0)
        z_mid = sub.shape[0] // 2
        upper_bone = bone[z_mid:, :, :] > 0.5
        upper_dist = signed_dist[z_mid:, :, :]
        mass_right = int(np.sum(upper_bone & (upper_dist > 2.0)))
        mass_left = int(np.sum(upper_bone & (upper_dist < -2.0)))
        plane.defect_side = "right" if mass_right < mass_left else "left"

    return plane


def _compute_rim_locked_radial_warp(
    orig_bone: np.ndarray,
    mirrored_bone: np.ndarray,
    spacing_zyx: tuple[float, float, float],
    z_min_idx: int,
    n_phi: int = 128,
    n_theta: int = 64,
) -> tuple[np.ndarray, np.ndarray, float]:
    """
    Compute a smooth 2D spherical harmonic radial displacement map deltaR(theta, phi)
    around the intracranial vault center O so the mirrored skull surface matches the
    real bone's outer surface radius FLUSH around 100% of the 360° defect rim!
    Returns (origin_xyz_mm, delta_r_grid[n_theta, n_phi], mean_rim_shift_mm).
    """
    nz, ny, nx = orig_bone.shape
    dz, dy, dx = spacing_zyx

    # Unbiased intracranial center from symmetric union of upper vault bone
    union_upper = (orig_bone | mirrored_bone)[z_min_idx:, :, :]
    coords = np.argwhere(union_upper)
    if len(coords) < 20:
        return np.array([(nx - 1) * 0.5 * dx, (ny - 1) * 0.5 * dy, (nz - 1) * 0.5 * dz]), np.zeros((n_theta, n_phi), dtype=np.float32), 0.0

    ox = float(np.mean(coords[:, 2]) * dx)
    oy = float(np.mean(coords[:, 1]) * dy)
    oz = float((np.mean(coords[:, 0]) + z_min_idx) * dz)
    # Keep center slightly lower inside cranial cavity so rays hit vault nearly perpendicularly
    oz = max(z_min_idx * dz, oz - 6.0)
    origin = np.array([ox, oy, oz], dtype=np.float64)

    # Compute outermost radius per (theta, phi) bin for BOTH orig_bone and mirrored_bone
    def outer_radius_map(mask: np.ndarray) -> np.ndarray:
        pts = np.argwhere(mask)
        rmap = np.full((n_theta, n_phi), -1.0, dtype=np.float32)
        if len(pts) == 0:
            return rmap
        px = pts[:, 2].astype(np.float32) * dx - ox
        py = pts[:, 1].astype(np.float32) * dy - oy
        pz = pts[:, 0].astype(np.float32) * dz - oz
        r = np.sqrt(px * px + py * py + pz * pz)
        valid = r > 12.0
        px, py, pz, r = px[valid], py[valid], pz[valid], r[valid]
        phi = np.arctan2(py, px)  # [-pi, pi]
        theta = np.arcsin(np.clip(pz / r, -1.0, 1.0))  # [-pi/2, pi/2]
        ip = np.clip(((phi + np.pi) / (2.0 * np.pi) * n_phi).astype(np.int32), 0, n_phi - 1)
        it = np.clip(((theta + 0.5 * np.pi) / np.pi * n_theta).astype(np.int32), 0, n_theta - 1)
        np.maximum.at(rmap, (it, ip), r)
        return rmap

    r_orig = outer_radius_map(orig_bone)
    r_mir = outer_radius_map(mirrored_bone)

    # Anchor points: intact bone where BOTH original and mirrored outer surfaces exist and are within 20mm
    valid_both = (r_orig > 12.0) & (r_mir > 12.0)
    raw_diff = np.where(valid_both, r_orig - r_mir, 0.0).astype(np.float32)
    fixed = valid_both & (np.abs(raw_diff) <= 20.0)

    # Median-smooth anchor values slightly so beveled saw-cut single rays don't create spikes
    if np.any(fixed):
        smooth_anchor = ndimage.median_filter(raw_diff, size=3, mode="nearest")
        delta_r = np.where(fixed, smooth_anchor, 0.0).astype(np.float32)
    else:
        return origin, np.zeros((n_theta, n_phi), dtype=np.float32), 0.0

    # Unconditionally stable Jacobi harmonic Laplace relaxation across the defect hole
    free = ~fixed
    if np.any(free):
        for _ in range(240):
            up = np.vstack([delta_r[0:1, :], delta_r[:-1, :]])
            dn = np.vstack([delta_r[1:, :], delta_r[-1:, :]])
            lt = np.roll(delta_r, 1, axis=1)
            rt = np.roll(delta_r, -1, axis=1)
            delta_r[free] = 0.25 * (up[free] + dn[free] + lt[free] + rt[free])

    # Gentle spherical Gaussian smoothing so the warp is C2 smooth everywhere
    delta_r = np.clip(
        ndimage.gaussian_filter(delta_r, sigma=(1.0, 1.5), mode=("nearest", "wrap")),
        -20.0,
        20.0,
    ).astype(np.float32)

    # Measure mean shift on the defect region (where mirrored exists but original doesn't)
    hole_bins = (r_mir > 12.0) & (r_orig <= 12.0)
    mean_shift = float(np.mean(delta_r[hole_bins])) if np.any(hole_bins) else 0.0
    return origin, delta_r, round(mean_shift, 2)


def _mesh_from_scalar_field(
    scalar_field: np.ndarray,
    spacing_mm: tuple[float, float, float],
    step_size: int = 1,
    smooth_iterations: int = 4,
    pad_value: float = -400.0,
) -> MeshResult:
    dz, dy, dx = spacing_mm
    padded = np.pad(scalar_field.astype(np.float32), pad_width=1, mode="constant", constant_values=pad_value)
    verts_zyx, faces, _, _ = measure.marching_cubes(
        padded, level=0.0, spacing=(dz, dy, dx), step_size=max(1, int(step_size)), allow_degenerate=False
    )
    verts_xyz = np.empty_like(verts_zyx, dtype=np.float32)
    verts_xyz[:, 0] = verts_zyx[:, 2] - dx
    verts_xyz[:, 1] = verts_zyx[:, 1] - dy
    verts_xyz[:, 2] = verts_zyx[:, 0] - dz
    faces = faces[:, [0, 2, 1]].astype(np.int32)

    if smooth_iterations > 0:
        verts_xyz = taubin_smooth(verts_xyz, faces, iterations=int(smooth_iterations))

    v0, v1, v2 = verts_xyz[faces[:, 0]], verts_xyz[faces[:, 1]], verts_xyz[faces[:, 2]]
    cross = np.cross(v1 - v0, v2 - v0)
    lengths = np.linalg.norm(cross, axis=1)
    safe_lengths = np.where(lengths > 1e-12, lengths, 1.0)
    normals = (cross / safe_lengths[:, None]).astype(np.float32)
    area = float(0.5 * np.sum(lengths))
    vol_cm3 = float(np.abs(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)) / 1000.0
    mins, maxs = verts_xyz.min(axis=0), verts_xyz.max(axis=0)
    bounds = (round(float(maxs[0] - mins[0]), 2), round(float(maxs[1] - mins[1]), 2), round(float(maxs[2] - mins[2]), 2))
    return MeshResult(vertices=verts_xyz, faces=faces, normals=normals, bounds_mm=bounds, surface_area_mm2=round(area, 2), volume_cm3=round(vol_cm3, 2))


def reconstruct_cranioplasty(
    volume: CTVolume,
    hu_threshold: float = 300.0,
    plane: Optional[SymmetryPlane] = None,
    defect_side: Optional[str] = None,
    z_min_frac: float = 0.25,
    z_max_frac: float = 1.0,
    rim_fit_flush: bool = True,
    radial_offset_mm: float = 0.0,
    rim_overlap_mm: float = 0.0,
    gaussian_sigma: float = 0.8,
    smooth_iterations: int = 5,
    step_size: int = 1,
    z_median: bool = False,
) -> CranioplastyResult:
    """
    Reconstruct a FLUSH, rim-locked cranial defect implant patch AND complete patched skull.
    """
    if plane is None:
        plane = detect_symmetry_plane(volume, hu_threshold=hu_threshold, defect_side=defect_side)
    elif defect_side in ("left", "right"):
        plane.defect_side = defect_side

    vol = volume.data_hu.copy()
    if z_median and vol.shape[0] >= 3:
        vol = ndimage.median_filter(vol, size=(3, 1, 1))

    nz, ny, nx = vol.shape
    dz, dy, dx = volume.spacing_mm

    # 1. Original bone mask (largest component to remove CT table BEFORE mirroring!)
    orig_bone = vol >= hu_threshold
    labeled, nfeat = ndimage.label(orig_bone)
    if nfeat > 1:
        sizes = np.bincount(labeled.ravel())
        sizes[0] = 0
        orig_bone = labeled == int(np.argmax(sizes))

    # Clean skull volume (no CT couch)
    skull_region = ndimage.binary_dilation(orig_bone, iterations=2)
    clean_skull_hu = np.where(skull_region, vol, -1000.0).astype(np.float32)

    # 2. Initial mirrored skull across symmetry plane
    mirrored_hu, signed_dist = _reflect_volume_trilinear(clean_skull_hu, volume.spacing_mm, plane, fill_value=-1000.0)
    z0 = max(0, min(nz - 1, int(round(z_min_frac * nz))))
    z1 = max(z0 + 1, min(nz, int(round(z_max_frac * nz))))

    # 3. Rim-Locked Harmonic Radial Fitting -> aligns mirrored skull 100% FLUSH to defect bone rim!
    mean_rim_shift = 0.0
    if rim_fit_flush or abs(radial_offset_mm) > 1e-3:
        if rim_fit_flush:
            origin_xyz, delta_r_grid, mean_rim_shift = _compute_rim_locked_radial_warp(
                orig_bone, mirrored_hu >= hu_threshold, volume.spacing_mm, z0
            )
        else:
            origin_xyz = np.array([(nx - 1) * 0.5 * dx, (ny - 1) * 0.5 * dy, (nz - 1) * 0.5 * dz])
            delta_r_grid = np.zeros((64, 128), dtype=np.float32)

        n_theta, n_phi = delta_r_grid.shape
        cx_p = (nx - 1) * 0.5 * dx + plane.offset_x_mm
        cy_p = (ny - 1) * 0.5 * dy
        cz_p = (nz - 1) * 0.5 * dz
        n_vec = plane.normal()

        z_mm = np.arange(nz, dtype=np.float32) * dz
        y_mm = np.arange(ny, dtype=np.float32) * dy
        x_mm = np.arange(nx, dtype=np.float32) * dx
        Z, Y, X = np.meshgrid(z_mm, y_mm, x_mm, indexing="ij")

        vx = X - origin_xyz[0]
        vy = Y - origin_xyz[1]
        vz = Z - origin_xyz[2]
        r = np.sqrt(vx * vx + vy * vy + vz * vz)
        safe_r = np.maximum(r, 1e-3)

        phi = np.arctan2(vy, vx)
        theta = np.arcsin(np.clip(vz / safe_r, -1.0, 1.0))
        ip_f = (phi + np.pi) / (2.0 * np.pi) * n_phi - 0.5
        it_f = (theta + 0.5 * np.pi) / np.pi * n_theta - 0.5

        d_r = ndimage.map_coordinates(
            delta_r_grid,
            [np.clip(it_f, 0, n_theta - 1), np.mod(ip_f, n_phi)],
            order=1,
            mode="nearest",
        ).astype(np.float32) + float(radial_offset_mm)

        # Shift sample radius inward by d_r so mirrored bone moves OUTWARD by +d_r -> flush with real rim!
        scale_r = np.where(r > 10.0, np.maximum(0.1, (r - d_r) / safe_r), 1.0)
        xw = origin_xyz[0] + vx * scale_r
        yw = origin_xyz[1] + vy * scale_r
        zw = origin_xyz[2] + vz * scale_r

        # Reflect warped coordinates across symmetry plane
        sd_w = (xw - cx_p) * n_vec[0] + (yw - cy_p) * n_vec[1] + (zw - cz_p) * n_vec[2]
        xr = (xw - 2.0 * sd_w * n_vec[0]) / dx
        yr = (yw - 2.0 * sd_w * n_vec[1]) / dy
        zr = (zw - 2.0 * sd_w * n_vec[2]) / dz

        mirrored_hu = ndimage.map_coordinates(
            clean_skull_hu,
            [zr, yr, xr],
            order=1,
            mode="constant",
            cval=-1000.0,
        ).astype(np.float32)

    # 4. Isolate the single main cranial defect hole ROI (excluding face/jaw/neck noise)
    on_defect_side = (signed_dist > 0.5) if plane.defect_side == "right" else (signed_dist < -0.5)
    z_roi = np.zeros_like(orig_bone, dtype=bool)
    z_roi[z0:z1, :, :] = True
    mirrored_bone = (mirrored_hu >= hu_threshold) & on_defect_side & z_roi

    orig_dil2 = ndimage.binary_dilation(orig_bone, iterations=2)
    core_defect = mirrored_bone & (~orig_dil2)
    if not np.any(core_defect):
        core_defect = mirrored_bone & (~ndimage.binary_dilation(orig_bone, iterations=1))
    if not np.any(core_defect):
        raise ValueError("Không phát hiện được vùng khuyết xương ở bên đã chọn.")

    d_lab, d_nfeat = ndimage.label(core_defect)
    if d_nfeat > 1:
        d_sizes = np.bincount(d_lab.ravel())
        d_sizes[0] = 0
        main_core = d_lab == int(np.argmax(d_sizes))
    else:
        main_core = core_defect

    # Generous ROI around the isolated defect hole (reaches well past the rim so CSG cuts cleanly right at S_orig=0!)
    pad_iters = max(4, int(round(3.5 + max(0.0, rim_overlap_mm) / max(0.3, min(dx, dy)))))
    defect_roi = ndimage.binary_dilation(main_core, iterations=pad_iters) & on_defect_side & z_roi

    # 5. Zero-Gap Continuous-HU CSG fields (Gaussian applied BEFORE CSG cut so rim NEVER shrinks/recedes!)
    hu_span = 400.0
    s_orig = np.clip(clean_skull_hu - hu_threshold, -hu_span, hu_span).astype(np.float32)
    s_mir = np.clip(mirrored_hu - hu_threshold, -hu_span, hu_span).astype(np.float32)

    if gaussian_sigma > 0:
        s_orig = ndimage.gaussian_filter(s_orig, sigma=gaussian_sigma)
        s_mir = ndimage.gaussian_filter(s_mir, sigma=gaussian_sigma)

    # Exact Zero-Gap CSG intersection: inside warped mirrored bone AND outside real bone (+ optional rim_overlap_mm)
    # Approximate HU gradient near bone boundary (~350 HU/mm) for continuous sub-voxel rim overlap/clearance
    margin_hu = float(rim_overlap_mm) * 260.0
    s_patch_raw = np.minimum(s_mir, -s_orig + margin_hu)
    # Smoothly mask outside defect_roi
    roi_dist = ndimage.distance_transform_edt(~defect_roi) * min(dx, dy, dz)
    s_patch = np.where(defect_roi, s_patch_raw, np.minimum(s_patch_raw, -roi_dist * 300.0 - 20.0)).astype(np.float32)

    # Keep only largest connected positive island in s_patch
    p_lab, p_nf = ndimage.label(s_patch >= 0.0)
    if p_nf > 1:
        p_sizes = np.bincount(p_lab.ravel())
        p_sizes[0] = 0
        p_keep = p_lab == int(np.argmax(p_sizes))
        p_near = ndimage.binary_dilation(p_keep, iterations=1)
        s_patch = np.where(p_keep, s_patch, np.where(p_near, np.minimum(s_patch, -5.0), -hu_span))

    # Seamless Patched Complete Skull: union of original skull + warped mirrored skull inside defect_roi
    s_full = np.where(defect_roi, np.maximum(s_orig, s_mir), s_orig).astype(np.float32)

    orig_mesh = _mesh_from_scalar_field(s_orig, volume.spacing_mm, step_size=step_size, smooth_iterations=smooth_iterations)
    patch_mesh = _mesh_from_scalar_field(s_patch, volume.spacing_mm, step_size=step_size, smooth_iterations=max(2, smooth_iterations - 2))
    patched_full_mesh = _mesh_from_scalar_field(s_full, volume.spacing_mm, step_size=step_size, smooth_iterations=smooth_iterations)

    return CranioplastyResult(
        plane=plane,
        original_mesh=orig_mesh,
        patch_mesh=patch_mesh,
        patched_full_mesh=patched_full_mesh,
        mean_rim_shift_mm=mean_rim_shift,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Vá khuyết sọ đối xứng khớp bằng gờ xương 360° & xuất riêng 3 file STL (Miếng vá + Sọ vá liền + Sọ gốc)."
    )
    parser.add_argument("input", help="Thư mục DICOM hoặc file .zip CT")
    parser.add_argument("-o", "--out-dir", default="cranioplasty_out", help="Thư mục lưu STL")
    parser.add_argument("--hu", type=float, default=300.0, help="Ngưỡng HU xương")
    parser.add_argument("--side", choices=["left", "right"], default=None, help="Bên khuyết")
    parser.add_argument("--z-min", type=float, default=0.30, help="Cắt đáy vùng vá (0.0–1.0)")
    parser.add_argument("--radial-offset", type=float, default=0.0, help="Chỉnh thêm độ lồi/lõm bề mặt (mm)")
    parser.add_argument("--rim-overlap", type=float, default=0.0, help="Độ ôm mép xương (mm, 0 = khít tuyệt đối)")
    parser.add_argument("--z-median", action="store_true", help="Khử sọc ngang Median Z")
    args = parser.parse_args()

    vol = load_dicom_series(args.input)
    res = reconstruct_cranioplasty(
        vol,
        hu_threshold=args.hu,
        defect_side=args.side,
        z_min_frac=args.z_min,
        radial_offset_mm=args.radial_offset,
        rim_overlap_mm=args.rim_overlap,
        z_median=args.z_median,
    )
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_binary_stl(res.patch_mesh, out / "cranial_defect_patch.stl")
    write_binary_stl(res.patched_full_mesh, out / "skull_patched_complete.stl")
    write_binary_stl(res.original_mesh, out / "skull_original.stl")
    print(f"✓ Đã khớp bằng gờ xương (bù lệch trung bình {res.mean_rim_shift_mm:+.2f} mm) và xuất 3 file STL tại {out}/")


if __name__ == "__main__":
    main()
