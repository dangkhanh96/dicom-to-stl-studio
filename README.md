# DICOM → STL Studio (CT to 3D Mesh, Cranioplasty & Spine 3D Editor)

Ứng dụng mini đọc chuỗi lát cắt ảnh **CT DICOM (`.dcm`, thư mục DICOM, hoặc file nén `.zip`)**, tự động tách từng `SeriesInstanceUID`, quy đổi **Hounsfield Unit (HU)**, dựng lưới 3D mượt bằng nội suy HU liên tục + Gaussian 3D + Taubin, hỗ trợ **tự động tìm trục đối xứng & khớp bằng gờ xương 360° (Rim-Lock)** để vá phần khuyết sọ, điêu khắc & cắt gọt trực tiếp cả trên **ảnh CT 2D lẫn mô hình 3D**, và xuất file **Binary `.STL`** tỷ lệ thực `1:1 mm` kín nước (watertight).

## Tính năng nổi bật (v9)

- **Màn hình chọn chế độ ngay từ đầu — Tách biệt hoàn toàn `CT Sọ` & `CT Cột sống`**:
  - **Chế độ `CT Sọ (Cranioplasty)`**: Chỉ hiển thị bộ công cụ chuyên sâu cho vá khuyết sọ đối xứng 360° (Rim-Lock), lớp hiển thị `Sọ + Vá / Chỉ Miếng vá / Sọ vá liền / Sọ gốc`, và 3 nút xuất `.STL` riêng biệt.
  - **Chế độ `CT Cột sống (Spine 3D)`**: Ẩn toàn bộ phần đối xứng/miếng vá để giao diện gọn nhẹ tuyệt đối và **tốc độ dựng 3D nhanh gấp 2–3×**; tự động lọc bàn chụp CT mà vẫn giữ nguyên tất cả các đốt sống tách rời qua đĩa đệm, mặc định góc cắt Sagittal + preset ngưỡng HU cột sống (`180 / 220 / 350 HU`), và xuất thẳng **`STL Cột sống 1:1 mm`**.
- **Chỉnh trục đối xứng trực tiếp cả 3 mặt phẳng (Axial · Coronal · Sagittal / 3 mặt MPR)** ngay trên khung ảnh CT:
  - Kéo trực tiếp đường đỏ & 2 chấm tròn xoay trên **Axial** (`Offset X`, `Yaw`), **Coronal** (`Offset X`, `Roll`, `Cắt đáy Z`), và **Sagittal** (`Cắt đáy Z`, nghiêng nền sọ trước–sau `Pitch`, giao tuyến mặt đối xứng, và nút 1-click **`Đặt lát Sagittal làm giữa`**).
  - Chế độ **`3 mặt` (MPR)** hiển thị đồng thời cả 3 mặt cắt, cuộn chuột độc lập từng ô, kéo chỉnh trực tiếp và tự động cập nhật 3D.
- **Đọc CT DICOM chuẩn y khoa**: Tự động tách nhiều `SeriesInstanceUID`, hướng lát cắt (`Axial/Coronal/Sagittal`), `PixelSpacing`, loại bỏ lát trùng tọa độ Z, căn chỉnh lệch XY (gantry tilt), và hỗ trợ khử sọc ngang chuyển động (`Median Z`).
- **Tái tạo 3D mượt từ HU liên tục**: Nội suy sub-voxel Continuous HU + lọc Gaussian 3D + làm mượt Taubin không co rút kích thước.
- **Vá khuyết sọ đối xứng khớp bằng gờ xương 360° (Cranioplasty)**:
  - Tự động tìm mặt phẳng đối xứng giữa sọ (Mid-sagittal Plane) bằng tối ưu Dice 3D.
  - **Rim-Lock 360° Harmonic Fitting**: Tự động bù độ lệch giải phẫu 2 bên để miếng vá bằng phẳng khít gờ xương, không bị hụt vào trong.
  - Xuất cùng lúc 3 file Binary STL riêng biệt: **Miếng vá riêng**, **Hộp sọ đã vá liền**, và **Hộp sọ gốc**.
- **Chỉnh sửa & điêu khắc trực tiếp cả 2D CT lẫn 3D (kín nước 100%)**:
  - **Trên mô hình 3D**: `Ép phẳng / Hạ lồi` (có lớp bảo vệ chống thủng), `Làm mượt cọ`, `Khoanh cắt (Lasso)`, `Cọ xóa 3D`, `Xóa mảng rời` (click 1 phát xóa xương sườn/chậu thừa hoặc mảnh rác), `Undo/Redo (Ctrl+Z / Ctrl+Y)`.
  - **Trên lát cắt CT 2D (Axial/Coronal/Sagittal)**: `Cọ xóa 2D`, `Khoanh xóa 2D`, `Tô thêm 2D` với 3 chế độ độ sâu (`Cầu 3D mượt`, `Chỉ lát hiện tại`, `Xuyên toàn bộ lát`), cập nhật trực tiếp lên 3D.

## Cấu trúc mã nguồn

- `static/index.html`: Giao diện web Studio hoàn chỉnh (chạy độc lập ngay trên trình duyệt, không cần cài đặt).
- `dicom_processor.py`: Lõi đọc DICOM Python + CLI (hỗ trợ cả DICOM nén bệnh viện JPEG Lossless / JPEG2000 / RLE qua `pydicom` + `pylibjpeg`).
- `cranioplasty.py`: Công cụ CLI tự động tìm trục đối xứng, khớp gờ xương 360° và xuất 3 file STL.
- `app.py`: Máy chủ web FastAPI cục bộ.
- `sample_generator.py`: Tạo bộ dữ liệu CT DICOM mẫu để kiểm thử.

## Cách chạy trên máy cá nhân

### Cách 1: Mở trực tiếp giao diện web (không cần cài Python)
Mở file `static/index.html` bằng Chrome / Edge / Safari và kéo thả thư mục file `.dcm` vào.

### Cách 2: Chạy bản Python đầy đủ (hỗ trợ cả DICOM nén JPEG / JPEG2000)
```bash
pip install -r requirements.txt

# Chạy giao diện web cục bộ tại http://localhost:8000
python3 app.py

# Hoặc chạy dòng lệnh (CLI) chuyển đổi DICOM -> STL
python3 dicom_processor.py /duong/dan/thu_muc_ct -o output_bone.stl --preset bone

# Hoặc chạy dòng lệnh tự động vá khuyết sọ & xuất riêng STL miếng vá
python3 cranioplasty.py /duong/dan/thu_muc_ct -o ket_qua_va_so --hu 300 --z-min 0.30
```
