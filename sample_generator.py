#!/usr/bin/env python3
"""
Generates a realistic synthetic multi-slice CT DICOM series (3D Cranium / Jaw / Spine phantom)
with proper DICOM metadata, Hounsfield Units (RescaleIntercept=-1024, RescaleSlope=1),
PixelSpacing, SliceThickness, and ImagePositionPatient for testing and demos.
"""

from __future__ import annotations

import datetime
import zipfile
from pathlib import Path

import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileDataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid


def generate_ct_phantom_volume(nz: int = 72, ny: int = 128, nx: int = 128) -> tuple[np.ndarray, tuple[float, float, float]]:
    """
    Generate a realistic 3D head/cranium + mandible + cervical spine CT phantom in Hounsfield Units:
      - Air: -1000 HU
      - Soft tissue / skin envelope: +40 HU
      - Brain / sinus / air cavities: +30 HU / -950 HU
      - Cortical bone (skull vault, orbits, jaw, vertebrae): +850 to +1100 HU
      - Teeth arch: +1650 HU
      - Simulated CT scanner table below the head (to test largest-component filtering!)
    """
    dz, dy, dx = 1.6, 1.2, 1.2  # mm per voxel
    z = (np.arange(nz) - nz * 0.48) * dz
    y = (np.arange(ny) - ny * 0.5) * dy
    x = (np.arange(nx) - nx * 0.5) * dx
    Z, Y, X = np.meshgrid(z, y, x, indexing="ij")

    rng = np.random.default_rng(42)
    hu = np.full((nz, ny, nx), -1000.0, dtype=np.float32)

    # Outer soft-tissue head & neck envelope
    head_soft = ((X / 44.0) ** 2 + ((Y + 2.0) / 50.0) ** 2 + ((Z - 14.0) / 48.0) ** 2) <= 1.0
    neck_soft = ((X / 24.0) ** 2 + ((Y - 6.0) / 24.0) ** 2) <= 1.0
    neck_soft &= (Z < 0.0) & (Z > -46.0)
    hu[head_soft | neck_soft] = 45.0

    # Cranium (hollow cortical bone shell)
    cranium_outer = ((X / 37.0) ** 2 + ((Y + 3.0) / 43.0) ** 2 + ((Z - 18.0) / 39.0) ** 2) <= 1.0
    cranium_inner = ((X / 31.5) ** 2 + ((Y + 3.0) / 37.5) ** 2 + ((Z - 18.0) / 33.5) ** 2) <= 1.0
    cranium = cranium_outer & (~cranium_inner) & (Z >= -8.0)
    hu[cranium_inner & (Z >= -6.0)] = 35.0  # Brain parenchyma
    hu[cranium] = 950.0

    # Facial maxilla / cheek bridge
    face_block = (
        ((X / 28.0) ** 2 + ((Y + 28.0) / 17.0) ** 2 + ((Z - 2.0) / 18.0) ** 2) <= 1.0
    ) & (Y < -10.0)
    hu[face_block] = np.maximum(hu[face_block], 820.0)

    # Eye sockets (orbits) carved out
    left_orbit = (((X + 14.0) / 9.5) ** 2 + ((Y + 36.0) / 14.0) ** 2 + ((Z - 12.0) / 8.0) ** 2) <= 1.0
    right_orbit = (((X - 14.0) / 9.5) ** 2 + ((Y + 36.0) / 14.0) ** 2 + ((Z - 12.0) / 8.0) ** 2) <= 1.0
    nasal = (((X / 6.0) ** 2 + ((Y + 38.0) / 16.0) ** 2 + ((Z - 2.0) / 8.5) ** 2) <= 1.0) & (Y < -20.0)
    hu[left_orbit | right_orbit] = 20.0
    hu[nasal] = -900.0

    # Mandible (U-shaped lower jawbone)
    jaw_angle = np.arctan2(Y + 12.0, X)
    jaw_r = np.sqrt(X ** 2 + (Y + 14.0) ** 2)
    jaw_arch = (
        (np.abs(jaw_r - 24.0) <= 4.0)
        & (Y <= -6.0)
        & (Z >= -24.0)
        & (Z <= -11.0)
    )
    # Ramus connecting jaw to skull base
    left_ramus = (np.abs(X + 24.0) <= 3.5) & (Y >= -14.0) & (Y <= -4.0) & (Z >= -20.0) & (Z <= 2.0)
    right_ramus = (np.abs(X - 24.0) <= 3.5) & (Y >= -14.0) & (Y <= -4.0) & (Z >= -20.0) & (Z <= 2.0)
    hu[jaw_arch | left_ramus | right_ramus] = 1020.0

    # Upper & lower dental arch (high HU enamel)
    teeth = (
        (np.abs(jaw_r - 21.5) <= 2.4)
        & (Y <= -16.0)
        & (Z >= -13.5)
        & (Z <= -5.5)
        & ((np.sin(jaw_angle * 16.0) > -0.25))
    )
    hu[teeth] = 1650.0

    # Cervical spine (C1-C4 vertebrae stack with spinal canal)
    for k, z_center in enumerate((-14.0, -24.0, -34.0, -43.0)):
        v_body = (
            (((X / 11.0) ** 2 + ((Y - 4.0) / 10.0) ** 2) <= 1.0)
            & (np.abs(Z - z_center) <= 3.6)
        )
        v_ring = (
            (np.abs(np.sqrt(X ** 2 + (Y - 13.0) ** 2) - 8.5) <= 2.5)
            & (np.abs(Z - z_center) <= 2.8)
        )
        v_spinous = (np.abs(X) <= 2.4) & (Y >= 19.0) & (Y <= 29.0) & (np.abs(Z - z_center) <= 2.2)
        hu[v_body | v_ring | v_spinous] = 880.0

    # Simulated CT scanner couch/table at bottom (high enough HU to be a real test for couch removal!)
    couch = (Y >= 56.0) & (Y <= 61.0) & (np.abs(X) <= 52.0)
    hu[couch] = 520.0

    # Subtle CT quantum noise
    hu += rng.normal(0.0, 12.0, size=hu.shape).astype(np.float32)
    hu = np.clip(hu, -1024.0, 3071.0)

    return hu, (dz, dy, dx)


def write_sample_dicom_series(output_dir: Path | str, zip_path: Path | str | None = None) -> tuple[Path, int]:
    """Write synthetic CT phantom volume as a valid DICOM series (and optional .zip)."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    hu_vol, (dz, dy, dx) = generate_ct_phantom_volume()
    nz, ny, nx = hu_vol.shape

    study_uid = generate_uid()
    series_uid = generate_uid()
    frame_uid = generate_uid()
    now = datetime.datetime.now()
    date_str = now.strftime("%Y%m%d")
    time_str = now.strftime("%H%M%S")

    written_files: list[Path] = []
    for i in range(nz):
        sop_uid = generate_uid()
        file_meta = FileMetaDataset()
        file_meta.MediaStorageSOPClassUID = pydicom.uid.CTImageStorage
        file_meta.MediaStorageSOPInstanceUID = sop_uid
        file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
        file_meta.ImplementationClassUID = generate_uid()

        fpath = out_dir / f"CT_{i + 1:04d}.dcm"
        ds = FileDataset(str(fpath), {}, file_meta=file_meta, preamble=b"\x00" * 128)
        ds.is_little_endian = True
        ds.is_implicit_VR = False

        ds.PatientName = "CT_PHANTOM^CRANIUM"
        ds.PatientID = "SAMPLE-CT-001"
        ds.PatientSex = "O"
        ds.StudyDate = date_str
        ds.StudyTime = time_str
        ds.StudyDescription = "Head & Neck CT Phantom (Sample)"
        ds.SeriesDescription = "Bone/Soft Tissue Axial 1.6mm"
        ds.Modality = "CT"
        ds.Manufacturer = "Antigravity Synthetic CT"
        ds.KVP = "120"

        ds.StudyInstanceUID = study_uid
        ds.SeriesInstanceUID = series_uid
        ds.SOPClassUID = pydicom.uid.CTImageStorage
        ds.SOPInstanceUID = sop_uid
        ds.FrameOfReferenceUID = frame_uid

        ds.InstanceNumber = i + 1
        ds.ImagePositionPatient = [f"{-nx * dx / 2:.3f}", f"{-ny * dy / 2:.3f}", f"{i * dz:.3f}"]
        ds.ImageOrientationPatient = ["1", "0", "0", "0", "1", "0"]
        ds.SliceLocation = f"{i * dz:.3f}"
        ds.SliceThickness = f"{dz:.3f}"
        ds.SpacingBetweenSlices = f"{dz:.3f}"
        ds.PixelSpacing = [f"{dy:.3f}", f"{dx:.3f}"]

        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = "MONOCHROME2"
        ds.Rows = ny
        ds.Columns = nx
        ds.BitsAllocated = 16
        ds.BitsStored = 16
        ds.HighBit = 15
        ds.PixelRepresentation = 0  # unsigned 16-bit

        # Stored = HU - Intercept (with Intercept = -1024, Slope = 1)
        ds.RescaleIntercept = -1024.0
        ds.RescaleSlope = 1.0
        ds.WindowCenter = 400
        ds.WindowWidth = 1800

        stored = np.clip(np.rint(hu_vol[i] + 1024.0), 0, 65535).astype(np.uint16)
        ds.PixelData = stored.tobytes()

        ds.save_as(str(fpath), write_like_original=False)
        written_files.append(fpath)

    if zip_path is not None:
        zp = Path(zip_path)
        zp.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for f in written_files:
                zf.write(f, arcname=f.name)

    return out_dir, nz


if __name__ == "__main__":
    base = Path(__file__).parent / "sample_data"
    series_dir, count = write_sample_dicom_series(
        base / "ct_cranium_dicom",
        zip_path=base / "ct_cranium_sample.zip",
    )
    print(f"✓ Đã tạo {count} file DICOM mẫu tại: {series_dir}")
    print(f"✓ Đã đóng gói file nén mẫu: {base / 'ct_cranium_sample.zip'}")
