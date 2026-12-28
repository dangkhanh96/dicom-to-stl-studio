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
- **Tự động căn chỉnh đối xứng 3D ngay khi nạp file CT (`Auto 3D Symmetry Alignment`)**:
  - Ngay khi kéo thả file `.dcm` / thư mục / `.zip` ở chế độ `CT Sọ`, hệ thống tự động tìm mặt phẳng đối xứng giữa sọ trong không gian 3D (`Offset X`, `Yaw`, `Roll`), tự nhận diện bên bị khuyết và khớp bằng gờ xương 360° (`Rim-Lock`) để tạo miếng vá ngay lập tức mà không cần chỉnh trục thủ công.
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

- `static/index.html`: Giao diện web Studio v10 **100% Offline** (nhúng sẵn toàn bộ CSS/JS, không cần internet, hỗ trợ `.dcm`, thư mục DICOM, `.zip`, RLE & JPEG Lossless 16-bit).
- `desktop_app.py`: Vỏ phần mềm Desktop Windows (dùng `pywebview` Edge WebView2 + hộp thoại **Save As...** chuẩn Windows).
- `build_windows_exe.bat`: Tập lệnh 1-click tự đóng gói `DICOM_STL_Studio.exe` trên Windows.
- `scripts/build_offline_html.py`: Công cụ biên dịch CSS offline nội tuyến không phụ thuộc CDN.
- `dicom_processor.py`: Lõi đọc DICOM Python + CLI (hỗ trợ cả JPEG2000 qua `pydicom` + `pylibjpeg`).
- `cranioplasty.py`: Công cụ CLI tự động tìm trục đối xứng, khớp gờ xương 360° và xuất 3 file STL.
- `app.py`: Máy chủ web FastAPI cục bộ.

## Cách chạy Offline trên PC Windows như phần mềm

### Cách 1: Tải sẵn phần mềm `DICOM_STL_Studio.exe` (Khuyên dùng — Tự động cập nhật, không cần tải lại)
1. Vào mục [**Releases**](https://github.com/dangkhanh96/dicom-to-stl-studio/releases/latest) của kho GitHub này và tải **`DICOM_STL_Studio.exe`** **1 lần duy nhất**.
2. Click đúp mở chạy offline hoàn toàn như phần mềm y khoa độc lập (nếu lần đầu Windows Defender SmartScreen hiện cảnh báo, bấm *More info → Run anyway*).
3. **Tự động cập nhật tức thì (~300 KB, < 1 giây)**: Mỗi khi có bản mới và máy có mạng, phần mềm tự tải ngầm gói cập nhật nhỏ xác thực SHA-256 rồi lưu sẵn trên máy (bấm **Áp dụng ngay** để dùng luôn không cần tải lại file `.exe` hay gặp lại SmartScreen). Khi rút mạng vẫn chạy bình thường 100% Offline.

### Cách 2: Chạy bằng 1 file `DICOM_STL_Studio_Offline.html` (~275 KB, không cần mạng)
Tải file `DICOM_STL_Studio_Offline.html` (hoặc `static/index.html`) mở bằng Edge/Chrome khi tắt mạng, có thể chọn *Tạo lối tắt → Mở dưới dạng cửa sổ* để ghim ra Desktop.

### Cách 3: Tự đóng gói `.exe` trên máy Windows hoặc chạy bản Python CLI
```bat
:: Tự đóng gói file dist\DICOM_STL_Studio.exe trên Windows
build_windows_exe.bat
```
```bash
# Hoặc chạy máy chủ cục bộ / CLI Python (hỗ trợ thêm JPEG2000)
pip install -r requirements.txt
python3 app.py
python3 dicom_processor.py /duong/dan/thu_muc_ct -o output_bone.stl --preset bone
python3 cranioplasty.py /duong/dan/thu_muc_ct -o ket_qua_va_so --hu 300 --z-min 0.30
```
