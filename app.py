#!/usr/bin/env python3
"""
FastAPI Web Application for DICOM-to-STL conversion.
Supports uploading multi-slice .dcm files or .zip archives (including JPEG Lossless /
JPEG2000 compressed clinical CT DICOMs via pydicom + pylibjpeg), 2D HU slice preview,
3D Marching Cubes mesh generation, and 1:1 mm Binary STL export.
"""

from __future__ import annotations

import base64
import io
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import List, Optional

import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel

from dicom_processor import (
    CTVolume,
    HU_PRESETS,
    MeshResult,
    load_dicom_series,
    mesh_to_binary_stl_bytes,
    reconstruct_mesh,
)
from sample_generator import write_sample_dicom_series

APP_DIR = Path(__file__).parent
SAMPLE_DIR = APP_DIR / "sample_data" / "ct_cranium_dicom"
SAMPLE_ZIP = APP_DIR / "sample_data" / "ct_cranium_sample.zip"

app = FastAPI(title="DICOM-to-STL CT Studio", version="1.0.0")

# In-memory session store (small mini-app; keeps latest 4 loaded CT volumes)
SESSIONS: dict[str, CTVolume] = {}
LAST_MESHES: dict[str, MeshResult] = {}
MAX_SESSIONS = 4


def _store_session(volume: CTVolume) -> str:
    while len(SESSIONS) >= MAX_SESSIONS:
        oldest_key = next(iter(SESSIONS))
        SESSIONS.pop(oldest_key, None)
        LAST_MESHES.pop(oldest_key, None)
    sid = uuid.uuid4().hex[:12]
    SESSIONS[sid] = volume
    return sid


class ReconstructRequest(BaseModel):
    hu_threshold: float = 300.0
    hu_max: Optional[float] = None
    gaussian_sigma: float = 0.6
    keep_largest_component: bool = True
    step_size: int = 1
    smooth_iterations: int = 3


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html_file = APP_DIR / "static" / "index.html"
    if not html_file.exists():
        return HTMLResponse("<h1>DICOM-to-STL API is running. See /docs.</h1>")
    return HTMLResponse(html_file.read_text(encoding="utf-8"))


@app.get("/api/presets")
def get_presets() -> dict:
    return {"presets": HU_PRESETS}


@app.post("/api/load-sample")
def load_sample() -> dict:
    if not SAMPLE_DIR.exists() or not any(SAMPLE_DIR.glob("*.dcm")):
        write_sample_dicom_series(SAMPLE_DIR, zip_path=SAMPLE_ZIP)
    volume = load_dicom_series(SAMPLE_DIR)
    sid = _store_session(volume)
    return {"session_id": sid, "metadata": volume.metadata}


@app.post("/api/upload")
async def upload_dicom(files: List[UploadFile] = File(...)) -> dict:
    if not files:
        raise HTTPException(status_code=400, detail="Chưa có tệp nào được tải lên.")
    tmp_dir = Path(tempfile.mkdtemp(prefix="dicom_upload_"))
    try:
        saved: list[Path] = []
        for idx, up in enumerate(files):
            safe_name = Path(up.filename or f"file_{idx}.dcm").name
            dst = tmp_dir / f"{idx:05d}_{safe_name}"
            with open(dst, "wb") as f:
                while chunk := await up.read(1024 * 1024):
                    f.write(chunk)
            saved.append(dst)

        if len(saved) == 1 and saved[0].suffix.lower() == ".zip":
            volume = load_dicom_series(saved[0])
        else:
            volume = load_dicom_series(saved)

        sid = _store_session(volume)
        return {"session_id": sid, "metadata": volume.metadata}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi đọc DICOM: {exc}") from exc
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@app.get("/api/slice/{session_id}")
def get_slice(
    session_id: str,
    axis: str = Query("axial", pattern="^(axial|coronal|sagittal)$"),
    index: int = Query(0, ge=0),
    wl: float = Query(400.0),
    ww: float = Query(1800.0, gt=1.0),
) -> dict:
    vol = SESSIONS.get(session_id)
    if vol is None:
        raise HTTPException(status_code=404, detail="Phiên làm việc không tồn tại hoặc đã hết hạn.")

    nz, ny, nx = vol.shape
    if axis == "axial":
        idx = min(max(index, 0), nz - 1)
        sl = vol.data_hu[idx, :, :]
        max_idx = nz - 1
    elif axis == "coronal":
        idx = min(max(index, 0), ny - 1)
        sl = vol.data_hu[::-1, idx, :]
        max_idx = ny - 1
    else:
        idx = min(max(index, 0), nx - 1)
        sl = vol.data_hu[::-1, :, idx]
        max_idx = nx - 1

    low = wl - ww / 2.0
    norm = np.clip((sl - low) / ww, 0.0, 1.0)
    u8 = (norm * 255.0).astype(np.uint8)
    b64 = base64.b64encode(u8.tobytes()).decode("ascii")
    return {
        "axis": axis,
        "index": idx,
        "max_index": max_idx,
        "height": int(u8.shape[0]),
        "width": int(u8.shape[1]),
        "pixels_u8_b64": b64,
    }


@app.post("/api/reconstruct/{session_id}")
def reconstruct(session_id: str, req: ReconstructRequest) -> dict:
    vol = SESSIONS.get(session_id)
    if vol is None:
        raise HTTPException(status_code=404, detail="Phiên làm việc không tồn tại.")
    try:
        mesh = reconstruct_mesh(
            vol,
            hu_threshold=req.hu_threshold,
            hu_max=req.hu_max,
            gaussian_sigma=req.gaussian_sigma,
            keep_largest_component=req.keep_largest_component,
            step_size=req.step_size,
            smooth_iterations=req.smooth_iterations,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    LAST_MESHES[session_id] = mesh

    # Send compact preview mesh (base64 float32 vertices + uint32 faces, capped for smooth web rendering)
    verts_b64 = base64.b64encode(mesh.vertices.astype("<f4").tobytes()).decode("ascii")
    faces_b64 = base64.b64encode(mesh.faces.astype("<u4").tobytes()).decode("ascii")
    return {
        "vertex_count": int(len(mesh.vertices)),
        "triangle_count": int(len(mesh.faces)),
        "bounds_mm": list(mesh.bounds_mm),
        "surface_area_mm2": mesh.surface_area_mm2,
        "volume_cm3": mesh.volume_cm3,
        "estimated_stl_bytes": 84 + len(mesh.faces) * 50,
        "vertices_f32_b64": verts_b64,
        "faces_u32_b64": faces_b64,
    }


@app.get("/api/export-stl/{session_id}")
def export_stl(session_id: str, filename: str = Query("ct_model.stl")) -> Response:
    mesh = LAST_MESHES.get(session_id)
    if mesh is None:
        raise HTTPException(status_code=404, detail="Chưa có mô hình 3D nào được tái tạo trong phiên này.")
    stl_bytes = mesh_to_binary_stl_bytes(mesh)
    safe_fn = "".join(c for c in filename if c.isalnum() or c in ("-", "_", ".")).strip(".") or "ct_model.stl"
    if not safe_fn.lower().endswith(".stl"):
        safe_fn += ".stl"
    return Response(
        content=stl_bytes,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{safe_fn}"'},
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=False)
