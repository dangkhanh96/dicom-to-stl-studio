#!/usr/bin/env python3
"""
DICOM-to-STL Core Engine & CLI
Reads CT DICOM series (folder, list of .dcm files, multi-frame DICOM, or .zip),
converts to Hounsfield Units (HU), extracts a 3D isosurface via Marching Cubes,
optionally filters the largest connected component & applies Taubin mesh smoothing,
and exports a 1:1 millimeter-scale Binary STL file.
"""

from __future__ import annotations

import argparse
import io
import math
import os
import struct
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

import numpy as np
import pydicom
from pydicom.errors import InvalidDicomError
from scipy import ndimage
from skimage import measure


HU_PRESETS: dict[str, dict[str, object]] = {
    "bone": {"label": "Xương (Bone)", "hu_min": 300.0, "hu_max": None, "sigma": 0.6},
    "dense_bone": {"label": "Xương đặc / Răng (Dense Bone / Teeth)", "hu_min": 1000.0, "hu_max": None, "sigma": 0.4},
    "soft_tissue": {"label": "Mô mềm (Soft Tissue)", "hu_min": 40.0, "hu_max": 300.0, "sigma": 1.0},
    "skin": {"label": "Bề mặt da (Skin / Body Surface)", "hu_min": -200.0, "hu_max": None, "sigma": 1.0},
    "lung": {"label": "Phổi (Lung Parenchyma)", "hu_min": -850.0, "hu_max": -400.0, "sigma": 0.8},
    "vessel": {"label": "Mạch máu cản quang (Contrast Vessel)", "hu_min": 150.0, "hu_max": 600.0, "sigma": 0.6},
}


@dataclass
class CTVolume:
    """3D CT volume in Hounsfield Units with physical millimeter spacing."""
    data_hu: np.ndarray  # shape: (Z, Y, X), dtype float32
    spacing_mm: tuple[float, float, float]  # (dz, dy, dx) in mm
    metadata: dict[str, object] = field(default_factory=dict)

    @property
    def shape(self) -> tuple[int, int, int]:
        return tuple(int(s) for s in self.data_hu.shape)


@dataclass
class MeshResult:
    """3D triangle mesh in physical millimeter coordinates."""
    vertices: np.ndarray  # (N, 3) float32 in (x, y, z) mm
    faces: np.ndarray     # (M, 3) int32
    normals: np.ndarray   # (M, 3) float32 face normals
    bounds_mm: tuple[float, float, float]  # (width_x, depth_y, height_z)
    surface_area_mm2: float
    volume_cm3: float


def _safe_float(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _extract_slice_position(ds: pydicom.Dataset, fallback_idx: int) -> float:
    ipp = getattr(ds, "ImagePositionPatient", None)
    if ipp is not None and len(ipp) >= 3:
        iop = getattr(ds, "ImageOrientationPatient", None)
        if iop is not None and len(iop) >= 6:
            row_cos = np.array([_safe_float(iop[0], 1.0), _safe_float(iop[1], 0.0), _safe_float(iop[2], 0.0)])
            col_cos = np.array([_safe_float(iop[3], 0.0), _safe_float(iop[4], 1.0), _safe_float(iop[5], 0.0)])
            normal = np.cross(row_cos, col_cos)
            norm_len = float(np.linalg.norm(normal))
            if norm_len > 1e-6:
                normal /= norm_len
                pos = np.array([_safe_float(ipp[0], 0.0), _safe_float(ipp[1], 0.0), _safe_float(ipp[2], 0.0)])
                return float(np.dot(pos, normal))
        return _safe_float(ipp[2], float(fallback_idx))
    sl = getattr(ds, "SliceLocation", None)
    if sl is not None:
        return _safe_float(sl, float(fallback_idx))
    inst = getattr(ds, "InstanceNumber", None)
    if inst is not None:
        return _safe_float(inst, float(fallback_idx))
    return float(fallback_idx)


def _iter_candidate_files(paths: Iterable[Path]) -> list[Path]:
    collected: list[Path] = []
    for p in paths:
        if p.is_dir():
            for root, _, files in os.walk(p):
                for fname in sorted(files):
                    if fname.startswith(".") or "__MACOSX" in root:
                        continue
                    collected.append(Path(root) / fname)
        elif p.is_file():
            collected.append(p)
    return collected


def load_dicom_series(source: Path | str | list[Path]) -> CTVolume:
    """
    Load a CT DICOM series from:
      - a directory containing DICOM slice files (with or without .dcm extension),
      - a .zip archive containing DICOM files,
      - a single multi-frame DICOM file, or
      - a list of DICOM file paths.
    """
    tmp_dir: Optional[tempfile.TemporaryDirectory] = None
    try:
        if isinstance(source, (str, Path)):
            src_path = Path(source)
            if src_path.is_file() and zipfile.is_zipfile(src_path):
                tmp_dir = tempfile.TemporaryDirectory(prefix="dicom_zip_")
                with zipfile.ZipFile(src_path, "r") as zf:
                    # Safe extraction preventing zip-slip
                    extract_root = Path(tmp_dir.name).resolve()
                    for member in zf.infolist():
                        if member.is_dir():
                            continue
                        target = (extract_root / member.filename).resolve()
                        if not str(target).startswith(str(extract_root)):
                            continue
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(member) as src_f, open(target, "wb") as dst_f:
                            dst_f.write(src_f.read())
                candidate_files = _iter_candidate_files([extract_root])
            else:
                candidate_files = _iter_candidate_files([src_path])
        else:
            candidate_files = _iter_candidate_files([Path(p) for p in source])

        if not candidate_files:
            raise ValueError("Không tìm thấy tệp tin nào trong nguồn dữ liệu đầu vào.")

        datasets: list[tuple[pydicom.Dataset, str]] = []
        for fpath in candidate_files:
            try:
                ds = pydicom.dcmread(str(fpath), force=True)
                if "PixelData" not in ds:
                    continue
                # Verify Rows & Columns exist
                if not hasattr(ds, "Rows") or not hasattr(ds, "Columns"):
                    continue
                datasets.append((ds, fpath.name))
            except (InvalidDicomError, Exception):
                continue

        if not datasets:
            raise ValueError(
                "Không tìm thấy dữ liệu ảnh DICOM hợp lệ (có PixelData). "
                "Vui lòng kiểm tra lại thư mục hoặc file nén .zip."
            )

        # Case 1: Single multi-frame 3D DICOM
        if len(datasets) == 1:
            ds0 = datasets[0][0]
            arr = ds0.pixel_array
            if arr.ndim == 3 and arr.shape[0] >= 2:
                slope = _safe_float(getattr(ds0, "RescaleSlope", 1.0), 1.0)
                intercept = _safe_float(getattr(ds0, "RescaleIntercept", 0.0), 0.0)
                volume_hu = arr.astype(np.float32) * slope + intercept
                ps = getattr(ds0, "PixelSpacing", [1.0, 1.0])
                dy = _safe_float(ps[0], 1.0) if len(ps) >= 1 else 1.0
                dx = _safe_float(ps[1], 1.0) if len(ps) >= 2 else dy
                dz = _safe_float(
                    getattr(ds0, "SpacingBetweenSlices", getattr(ds0, "SliceThickness", 1.0)),
                    1.0,
                )
                return _build_ct_volume(volume_hu, (dz, dy, dx), ds0, len(volume_hu))
            else:
                raise ValueError(
                    "Chỉ tìm thấy 1 lát cắt CT 2D duy nhất. Để tái tạo mô hình 3D STL, "
                    "cần một chuỗi nhiều lát cắt CT DICOM (ít nhất 2 lát cắt, thường từ 20–500 lát)."
                )

        # Case 2: Multi-slice 2D DICOM series — strictly group by (SeriesUID, orientation, Rows, Cols, PixelSpacing)
        def _orient_key(ds: pydicom.Dataset) -> str:
            iop = getattr(ds, "ImageOrientationPatient", None)
            if iop is not None and len(iop) >= 6:
                return "_".join(str(round(_safe_float(v, 0.0) * 10)) for v in iop[:6])
            return "default"

        def _spacing_key(ds: pydicom.Dataset) -> str:
            ps = getattr(ds, "PixelSpacing", None)
            if ps is not None and len(ps) >= 2:
                return f"{_safe_float(ps[0], 1.0):.3f}x{_safe_float(ps[1], 1.0):.3f}"
            return "1.000x1.000"

        groups: dict[tuple[str, str, int, int, str], list[tuple[pydicom.Dataset, str]]] = {}
        for ds, name in datasets:
            uid = str(getattr(ds, "SeriesInstanceUID", "default"))
            key = (uid, _orient_key(ds), int(ds.Rows), int(ds.Columns), _spacing_key(ds))
            groups.setdefault(key, []).append((ds, name))

        # Pick the series with the most slices (skips 1-slice scout/localizer images)
        best_key = max(groups.keys(), key=lambda k: len(groups[k]))
        series = groups[best_key]

        # Sort slices spatially along slice normal
        indexed = [
            (_extract_slice_position(ds, i), int(getattr(ds, "InstanceNumber", i)), name, ds)
            for i, (ds, name) in enumerate(series)
        ]
        indexed.sort(key=lambda item: (item[0], item[1], item[2]))

        # Deduplicate overlapping/identical Z slices (prevents interleaved-slice scratches)
        deduped = [indexed[0]]
        for item in indexed[1:]:
            if abs(item[0] - deduped[-1][0]) < 0.015:
                continue
            deduped.append(item)

        positions = [item[0] for item in deduped]
        sorted_datasets = [item[3] for item in deduped]

        slices_hu: list[np.ndarray] = []
        for ds in sorted_datasets:
            px = ds.pixel_array
            if px.ndim == 3:
                # If RGB/color secondary capture sneaked in, take luminance
                px = px[..., 0]
            slope = _safe_float(getattr(ds, "RescaleSlope", 1.0), 1.0)
            intercept = _safe_float(getattr(ds, "RescaleIntercept", 0.0), 0.0)
            slices_hu.append(px.astype(np.float32) * slope + intercept)

        volume_hu = np.stack(slices_hu, axis=0)  # (Z, Y, X)

        ref_ds = sorted_datasets[0]
        ps = getattr(ref_ds, "PixelSpacing", None)
        if ps is not None and len(ps) >= 2:
            dy = abs(_safe_float(ps[0], 1.0))
            dx = abs(_safe_float(ps[1], 1.0))
        else:
            dy, dx = 1.0, 1.0

        # Estimate Z spacing accurately from consecutive slice positions
        diffs = [abs(positions[i + 1] - positions[i]) for i in range(len(positions) - 1)]
        valid_diffs = [d for d in diffs if d > 1e-4]
        if valid_diffs:
            dz = float(np.median(valid_diffs))
        else:
            dz = abs(
                _safe_float(
                    getattr(ref_ds, "SpacingBetweenSlices", getattr(ref_ds, "SliceThickness", 1.0)),
                    1.0,
                )
            )
            if dz <= 1e-4:
                dz = 1.0

        return _build_ct_volume(volume_hu, (dz, dy, dx), ref_ds, len(sorted_datasets))
    finally:
        if tmp_dir is not None:
            tmp_dir.cleanup()


def _build_ct_volume(
    volume_hu: np.ndarray,
    spacing_mm: tuple[float, float, float],
    ref_ds: pydicom.Dataset,
    slice_count: int,
) -> CTVolume:
    meta = {
        "patient_name": str(getattr(ref_ds, "PatientName", "Ẩn danh / Anonymous")),
        "study_description": str(getattr(ref_ds, "StudyDescription", "CT Scan")),
        "series_description": str(getattr(ref_ds, "SeriesDescription", "Axial CT")),
        "modality": str(getattr(ref_ds, "Modality", "CT")),
        "kvp": str(getattr(ref_ds, "KVP", "N/A")),
        "slice_count": int(slice_count),
        "shape_zyx": [int(s) for s in volume_hu.shape],
        "spacing_mm_zyx": [round(float(s), 4) for s in spacing_mm],
        "physical_size_mm": [
            round(float(volume_hu.shape[2] * spacing_mm[2]), 1),
            round(float(volume_hu.shape[1] * spacing_mm[1]), 1),
            round(float(volume_hu.shape[0] * spacing_mm[0]), 1),
        ],
        "hu_min": round(float(np.min(volume_hu)), 1),
        "hu_max": round(float(np.max(volume_hu)), 1),
    }
    return CTVolume(data_hu=volume_hu, spacing_mm=spacing_mm, metadata=meta)


def taubin_smooth(
    vertices: np.ndarray,
    faces: np.ndarray,
    iterations: int = 3,
    lam: float = 0.5,
    mu: float = -0.53,
) -> np.ndarray:
    """
    Shrinkage-free Taubin mesh smoothing using vectorized NumPy operations.
    Alternates positive Laplacian smoothing (lam) and negative inflation (mu).
    """
    if iterations <= 0 or len(vertices) == 0 or len(faces) == 0:
        return vertices

    verts = vertices.astype(np.float64, copy=True)
    n_verts = len(verts)

    # Build undirected edge list (both directions)
    e01 = faces[:, [0, 1]]
    e12 = faces[:, [1, 2]]
    e20 = faces[:, [2, 0]]
    edges = np.vstack([e01, e12, e20, e01[:, ::-1], e12[:, ::-1], e20[:, ::-1]])
    src = edges[:, 0]
    dst = edges[:, 1]

    counts = np.bincount(src, minlength=n_verts).astype(np.float64)
    counts[counts == 0] = 1.0

    for _ in range(iterations):
        for factor in (lam, mu):
            neighbor_sum = np.zeros_like(verts)
            np.add.at(neighbor_sum, src, verts[dst])
            avg = neighbor_sum / counts[:, None]
            verts += factor * (avg - verts)

    return verts.astype(np.float32)


def reconstruct_mesh(
    volume: CTVolume,
    hu_threshold: float = 300.0,
    hu_max: Optional[float] = None,
    gaussian_sigma: float = 0.8,
    keep_largest_component: bool = True,
    step_size: int = 1,
    smooth_iterations: int = 5,
    z_median: bool = False,
) -> MeshResult:
    """
    Convert a 3D CT volume (in HU) to a smooth 3D triangle mesh in millimeter coordinates.
    Preserves continuous HU sub-voxel interpolation along the surface boundary even when
    filtering to the largest connected component, preventing binary stair-stepping.
    """
    vol = volume.data_hu
    if z_median and vol.shape[0] >= 3:
        vol = ndimage.median_filter(vol, size=(3, 1, 1))

    dz, dy, dx = volume.spacing_mm
    step = max(1, int(step_size))
    hu_span = 400.0

    if hu_max is not None and hu_max > hu_threshold:
        mask = (vol >= hu_threshold) & (vol <= hu_max)
        mid = 0.5 * (hu_threshold + hu_max)
        half = 0.5 * (hu_max - hu_threshold)
        scalar_field = np.clip(half - np.abs(vol - mid), -hu_span, hu_span).astype(np.float32)
    else:
        mask = vol >= hu_threshold
        scalar_field = np.clip(vol - hu_threshold, -hu_span, hu_span).astype(np.float32)

    if not np.any(mask):
        raise ValueError(
            f"Không có voxel nào nằm trong ngưỡng HU đã chọn (≥ {hu_threshold:.0f} HU). "
            f"Dải HU của bộ dữ liệu này là [{float(vol.min()):.0f}, {float(vol.max()):.0f}] HU."
        )

    # Keep only the largest 3D connected component while preserving continuous HU boundary
    if keep_largest_component:
        labeled, num_features = ndimage.label(mask)
        if num_features > 1:
            sizes = np.bincount(labeled.ravel())
            sizes[0] = 0
            largest_label = int(np.argmax(sizes))
            kept = labeled == largest_label
            near_kept = ndimage.binary_dilation(kept, iterations=1)
            scalar_field = np.where(
                kept,
                scalar_field,
                np.where(near_kept, np.minimum(scalar_field, -10.0), -hu_span),
            )

    if gaussian_sigma > 0:
        scalar_field = ndimage.gaussian_filter(scalar_field, sigma=gaussian_sigma)

    # Pad by 1 voxel of negative outside value so meshes touching volume boundaries stay watertight
    padded = np.pad(scalar_field, pad_width=1, mode="constant", constant_values=-hu_span)
    level = 0.0

    verts_zyx, faces, _, _ = measure.marching_cubes(
        padded,
        level=level,
        spacing=(dz, dy, dx),
        step_size=step,
        allow_degenerate=False,
    )

    # Convert (z, y, x) -> standard 3D CAD (x, y, z) and subtract padding offset
    verts_xyz = np.empty_like(verts_zyx, dtype=np.float32)
    verts_xyz[:, 0] = verts_zyx[:, 2] - dx
    verts_xyz[:, 1] = verts_zyx[:, 1] - dy
    verts_xyz[:, 2] = verts_zyx[:, 0] - dz

    # Fix triangle winding after axis swap (z,y,x -> x,y,z has determinant -1)
    faces = faces[:, [0, 2, 1]].astype(np.int32)

    if smooth_iterations > 0:
        verts_xyz = taubin_smooth(verts_xyz, faces, iterations=int(smooth_iterations))

    # Compute face normals, surface area, and signed volume
    v0 = verts_xyz[faces[:, 0]]
    v1 = verts_xyz[faces[:, 1]]
    v2 = verts_xyz[faces[:, 2]]
    cross = np.cross(v1 - v0, v2 - v0)
    lengths = np.linalg.norm(cross, axis=1)
    surface_area_mm2 = float(0.5 * np.sum(lengths))

    safe_lengths = np.where(lengths > 1e-12, lengths, 1.0)
    normals = (cross / safe_lengths[:, None]).astype(np.float32)

    # Signed volume via divergence theorem: sum(v0 . (v1 x v2)) / 6
    signed_vol_mm3 = float(np.abs(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0))
    volume_cm3 = signed_vol_mm3 / 1000.0

    mins = verts_xyz.min(axis=0)
    maxs = verts_xyz.max(axis=0)
    bounds_mm = (
        round(float(maxs[0] - mins[0]), 2),
        round(float(maxs[1] - mins[1]), 2),
        round(float(maxs[2] - mins[2]), 2),
    )

    return MeshResult(
        vertices=verts_xyz,
        faces=faces,
        normals=normals,
        bounds_mm=bounds_mm,
        surface_area_mm2=round(surface_area_mm2, 2),
        volume_cm3=round(volume_cm3, 2),
    )


def mesh_to_binary_stl_bytes(mesh: MeshResult, header_text: str = "Generated by Antigravity DICOM-to-STL") -> bytes:
    """Serialize MeshResult to standard IEEE 754 Little-Endian Binary STL bytes."""
    n_tris = len(mesh.faces)
    header = header_text.encode("ascii", errors="ignore")[:80].ljust(80, b"\x00")

    stl_dtype = np.dtype(
        [
            ("normal", "<f4", (3,)),
            ("v0", "<f4", (3,)),
            ("v1", "<f4", (3,)),
            ("v2", "<f4", (3,)),
            ("attr", "<u2"),
        ]
    )
    records = np.empty(n_tris, dtype=stl_dtype)
    records["normal"] = mesh.normals
    records["v0"] = mesh.vertices[mesh.faces[:, 0]]
    records["v1"] = mesh.vertices[mesh.faces[:, 1]]
    records["v2"] = mesh.vertices[mesh.faces[:, 2]]
    records["attr"] = 0

    buf = io.BytesIO()
    buf.write(header)
    buf.write(struct.pack("<I", n_tris))
    buf.write(records.tobytes())
    return buf.getvalue()


def write_binary_stl(mesh: MeshResult, output_path: Path | str) -> int:
    """Write MeshResult to a Binary STL file and return size in bytes."""
    data = mesh_to_binary_stl_bytes(mesh)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return len(data)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Chuyển đổi chuỗi ảnh CT DICOM (.dcm / thư mục / .zip) sang mô hình 3D STL."
    )
    parser.add_argument("input", help="Đường dẫn thư mục DICOM, file .zip, hoặc file DICOM đa khung hình")
    parser.add_argument("-o", "--output", default="output.stl", help="Đường dẫn file .stl đầu ra")
    parser.add_argument(
        "--preset",
        choices=list(HU_PRESETS.keys()),
        help="Chọn nhanh ngưỡng HU (bone, dense_bone, soft_tissue, skin, lung, vessel)",
    )
    parser.add_argument("--hu", type=float, default=None, help="Ngưỡng tối thiểu Hounsfield Unit (mặc định: 300)")
    parser.add_argument("--hu-max", type=float, default=None, help="Ngưỡng tối đa HU (tùy chọn)")
    parser.add_argument("--sigma", type=float, default=0.6, help="Làm mượt ảnh Gaussian 3D (mặc định: 0.6)")
    parser.add_argument("--smooth", type=int, default=3, help="Số bước làm mượt lưới Taubin (mặc định: 3)")
    parser.add_argument("--step", type=int, default=1, help="Bước nhảy Marching Cubes (1 = chi tiết nhất, 2 = nhẹ hơn)")
    parser.add_argument(
        "--keep-all",
        action="store_true",
        help="Giữ tất cả các khối rời (mặc định chỉ giữ khối liên thông lớn nhất để loại bỏ bàn chụp CT)",
    )
    args = parser.parse_args()

    hu_min = 300.0
    hu_max = args.hu_max
    sigma = args.sigma
    if args.preset:
        p = HU_PRESETS[args.preset]
        hu_min = float(p["hu_min"])
        if hu_max is None:
            hu_max = p["hu_max"]  # type: ignore[assignment]
        sigma = float(p["sigma"])
    if args.hu is not None:
        hu_min = args.hu

    print(f"[1/3] Đang đọc dữ liệu DICOM từ: {args.input}")
    volume = load_dicom_series(args.input)
    print(
        f"      ✓ Đã tải {volume.metadata['slice_count']} lát cắt | "
        f"Kích thước: {volume.shape} (Z,Y,X) | "
        f"Spacing: {volume.spacing_mm} mm | "
        f"HU: [{volume.metadata['hu_min']}, {volume.metadata['hu_max']}]"
    )

    print(
        f"[2/3] Đang tái tạo lưới 3D (HU ≥ {hu_min}"
        + (f", HU ≤ {hu_max}" if hu_max is not None else "")
        + f", sigma={sigma}, smooth={args.smooth}, largest_only={not args.keep_all})..."
    )
    mesh = reconstruct_mesh(
        volume,
        hu_threshold=hu_min,
        hu_max=hu_max,
        gaussian_sigma=sigma,
        keep_largest_component=not args.keep_all,
        step_size=args.step,
        smooth_iterations=args.smooth,
    )
    print(
        f"      ✓ Lưới 3D: {len(mesh.vertices):,} đỉnh, {len(mesh.faces):,} tam giác | "
        f"Kích thước: {mesh.bounds_mm[0]} × {mesh.bounds_mm[1]} × {mesh.bounds_mm[2]} mm | "
        f"Thể tích: {mesh.volume_cm3:.2f} cm³"
    )

    size_bytes = write_binary_stl(mesh, args.output)
    print(f"[3/3] ✓ Đã xuất file Binary STL: {args.output} ({size_bytes / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
