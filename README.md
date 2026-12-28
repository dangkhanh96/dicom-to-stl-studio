# DICOM → STL Studio (CT to 3D Mesh, Cranioplasty & Spine 3D Editor)

Ứng dụng mini đọc chuỗi lát cắt ảnh **CT DICOM (`.dcm`, thư mục DICOM, hoặc file nén `.zip`)**, tự động tách từng `SeriesInstanceUID`, quy đổi **Hounsfield Unit (HU)**, dựng lưới 3D mượt bằng nội suy HU liên tục + Gaussian 3D + Taubin, hỗ trợ **tự động tìm trục đối xứng & khớp bằng gờ xương 360° (Rim-Lock)** để vá phần khuyết sọ, điêu khắc & cắt gọt trực tiếp cả trên **ảnh CT 2D lẫn mô hình 3D**, và xuất file **Binary `.STL`** tỷ lệ thực `1:1 mm` kín nước (watertight).

## Tính năng nổi bật (v10 — Full Clinical & CAD Suite)

- **Màn hình chọn chế độ ngay từ đầu — Tách biệt hoàn toàn `CT Sọ` & `CT Cột sống`**:
  - **Chế độ `CT Sọ (Cranioplasty)`**: Bộ công cụ hoàn chỉnh cho vá khuyết sọ đối xứng 360° (Rim-Lock), hoàn thiện CAD in 3D, bản đồ đo độ khít viền xương, và xuất 3 file `.STL` riêng biệt.
  - **Chế độ `CT Cột sống (Spine 3D)`**: Ẩn toàn bộ phần đối xứng/miếng vá để giao diện gọn nhẹ tuyệt đối và **tốc độ dựng 3D nhanh gấp 2–3×**; tự động lọc bàn chụp CT mà vẫn giữ nguyên các đốt sống tách rời qua đĩa đệm, mặc định góc cắt Sagittal + preset ngưỡng HU cột sống (`180 / 220 / 350 HU`), và hỗ trợ tách màu từng đốt sống.
- **Mở trực tiếp file nén `.zip` & Giải mã DICOM nén bệnh viện (100% Pure JS ngay trên trình duyệt)**:
  - Kéo thả trực tiếp gói **`.zip`** xuất từ PACS / CD bệnh viện mà không cần giải nén thủ công (hỗ trợ Stored & Deflate).
  - Tích hợp sẵn bộ giải mã **RLE Lossless**, **JPEG Lossless 16-bit (ITU-T T.81 SOF3 Process 14 SV1)**, và **JPEG Baseline/Extended** ngay trên trình duyệt.
- **Hoàn thiện CAD miếng vá sọ chuẩn in 3D PEEK / Titanium**:
  - **Lấp kín hốc xoang (`Fill internal cavities`)**: Làm đặc khoang rỗng bên trong thành xương để tránh túi rỗng khi in 3D.
  - **Độ dày vỏ đồng đều (`3.0–7.0 mm`) & Vát mép viền (`Bevel`)**: Kiểm soát chính xác bề dày miếng vá và vát nhẹ mép tiếp giáp gờ xương.
  - **Đục lưới lỗ thoát dịch (`Perfusion Holes`)**: Tự động khoan lưới lỗ thoát dịch đều theo bề mặt cong của miếng vá (tùy chỉnh đường kính & bước lỗ, tự chừa biên an toàn `≥ 6.5 mm` quanh viền xương).
  - **Thêm 4 tai bắt nẹp vít (`Fixation Tabs`)**: Tự động dựng 4 tai cố định phân bố đều quanh vành miếng vá kèm lỗ dẫn hướng vít `1.8 mm`.
- **Bản đồ màu kiểm tra độ khít viền xương (`Rim Fit Deviation Heatmap`)**:
  - Tính sai số khoảng cách 3D chính xác (3D Euclidean Distance Transform) dọc toàn bộ vành tiếp giáp giữa miếng vá và gờ xương sọ.
  - Tô màu trực quan ngay trên 3D (**Xanh lá `< 0.5 mm`**, **Vàng `0.5–1.5 mm`**, **Đỏ `> 1.5 mm`**), hiển thị trực tiếp sai số trung bình (`±mm`) và tỷ lệ `% viền khít`, tự cập nhật theo thời gian thực khi điêu khắc.
- **Chỉnh trục đối xứng 3 mặt MPR & Căn bằng 3 mốc giải phẫu**:
  - Kéo trực tiếp đường đỏ & tay xoay trên **Axial**, **Coronal**, **Sagittal**, hoặc lưới **`3 mặt` (MPR)** đồng thời.
  - **Căn 3 mốc giải phẫu (`Căn 3 mốc`)**: Chấm trực tiếp 3 điểm **Nasion** (sống mũi) – **Inion** (ụ chẩm) – **Vertex/Basion** (đỉnh/nền sọ) trên ảnh CT để tính chính xác mặt phẳng đối xứng giữa sọ trong không gian 3D.
- **Tự động tách từng đốt sống & Xuất `.STL` từng đốt riêng (Chế độ CT Cột sống)**:
  - Tự động tách cột sống thành từng đốt sống riêng biệt (tô màu phân biệt trên 3D), tách riêng mảnh xương sườn/mảnh phụ (`< 5 cm³`).
  - Cho phép bật/tắt hiển thị, xóa nhanh từng mảng, hoặc bấm tải file **`.STL` riêng cho từng đốt sống**.
- **Thước đo 2D (`mm`) & Đo góc vẹo cột sống (`Cobb Angle °`)**:
  - Chế độ **`Đo mm/Góc`** ngay trên khung CT 2D (dùng được cho cả CT Sọ lẫn CT Cột sống): đo khoảng cách chính xác theo `PixelSpacing` (`mm`) hoặc đo góc Cobb giữa 2 đường bờ đốt sống (`°`) kèm xem trước trực tiếp theo con trỏ chuột.
- **Lưu & Mở lại dự án (`.ctproj.json`)**:
  - Xuất file phiên làm việc `.ctproj.json` lưu toàn bộ chế độ, ngưỡng HU, trục đối xứng 3D, cấu hình CAD miếng vá, mốc giải phẫu, các phép đo, và toàn bộ dấu vết điêu khắc 2D/3D (dạng delta nén thưa) để mở lại làm tiếp bất cứ lúc nào.
- **Điêu khắc & chỉnh sửa trực tiếp cả 2D CT lẫn 3D (kín nước 100%)**:
  - **Trên mô hình 3D**: `Ép phẳng / Hạ lồi` (có lớp bảo vệ chống thủng), `Làm mượt cọ`, `Khoanh cắt (Lasso)`, `Cọ xóa 3D`, `Xóa mảng rời`, `Undo/Redo (Ctrl+Z / Ctrl+Y)`.
  - **Trên lát cắt CT 2D**: `Cọ xóa 2D`, `Khoanh xóa 2D`, `Tô thêm 2D` với 3 chế độ độ sâu (`Cầu 3D mượt`, `Chỉ lát hiện tại`, `Xuyên toàn bộ lát`).

## Cấu trúc mã nguồn

- `static/index.html`: Giao diện web Studio v10 hoàn chỉnh (chạy độc lập ngay trên trình duyệt, hỗ trợ `.dcm`, thư mục DICOM, `.zip`, RLE & JPEG Lossless 16-bit).
- `dicom_processor.py`: Lõi đọc DICOM Python + CLI (hỗ trợ cả JPEG2000 qua `pydicom` + `pylibjpeg`).
- `cranioplasty.py`: Công cụ CLI tự động tìm trục đối xứng, khớp gờ xương 360° và xuất 3 file STL.
- `app.py`: Máy chủ web FastAPI cục bộ.
- `sample_generator.py`: Tạo bộ dữ liệu CT DICOM mẫu để kiểm thử.

## Cách chạy trên máy cá nhân

### Cách 1: Mở trực tiếp giao diện web (không cần cài Python)
Mở file `static/index.html` bằng Chrome / Edge / Safari và kéo thả thư mục file `.dcm` hoặc gói `.zip` vào.

### Cách 2: Chạy bản Python đầy đủ (hỗ trợ thêm JPEG2000 & xử lý CLI hàng loạt)
```bash
pip install -r requirements.txt

# Chạy giao diện web cục bộ tại http://localhost:8000
python3 app.py

# Hoặc chạy dòng lệnh (CLI) chuyển đổi DICOM -> STL
python3 dicom_processor.py /duong/dan/thu_muc_ct -o output_bone.stl --preset bone

# Hoặc chạy dòng lệnh tự động vá khuyết sọ & xuất riêng STL miếng vá
python3 cranioplasty.py /duong/dan/thu_muc_ct -o ket_qua_va_so --hu 300 --z-min 0.30
```
