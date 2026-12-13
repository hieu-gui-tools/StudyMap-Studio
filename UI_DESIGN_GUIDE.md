# UI DESIGN GUIDE — StudyMap Studio (Fluent Design)

## 1. Triết Lý Giao Diện

- **Academic Fluent Workspace**: Tối giản nhiễu thị giác, độ tương phản cao, chữ tiếng Việt (`Segoe UI`) rõ ràng để đọc và ôn tập lâu dài.
- **Light Mode & Dark Mode đồng bộ 4 tầng**:
  1. Qt `styleHints().setColorScheme(...)` + `QApplication.setPalette(...)` (bao gồm `QPalette.ColorRole.Accent`).
  2. Dialog/Menu scoped QSS trên `QApplication`.
  3. `qfluentwidgets.setTheme(..., save=False)` + tắt Mica (`setMicaEffectEnabled(False)`) + `setCustomBackgroundColor("#EDF2F7", "#14181F")`.
  4. Page QSS riêng cho từng trang đã bật `WA_StyledBackground = True` (tuyệt đối không ghi đè `stackedWidget.setStyleSheet`).

## 2. Bảng Màu Chuẩn

| Token | Light Mode | Dark Mode | Mục đích |
|---|---|---|---|
| Canvas App Background | `#EDF2F7` | `#14181F` | Nền trang chính |
| Card / Panel Surface | `#FFFFFF` | `#1E242E` | Thẻ thông tin, Inspector |
| Subtle Surface / Alt Row | `#F8FAFC` | `#242B37` | Hàng xen kẽ, vùng phụ |
| Border / Divider | `#D8E1EC` | `#2F3947` | Viền card, splitter |
| Primary Text | `#1A2433` | `#E6EDF5` | Chữ chính |
| Secondary Text | `#526074` | `#9AA8BC` | Mô tả phụ |
| Primary Accent | `#0B6E8C` | `#38BDF8` | Nút chính, trạng thái chọn, radio/check |
| Success | `#15803D` | `#4ADE80` | Đã thuộc / Hoàn tất |
| Warning | `#B45309` | `#FBBF24` | Cần ôn lại |
| Danger | `#B91C1C` | `#F87171` | Xóa / Thoát hẳn |

## 3. Quy Chuẩn Thành Phần UI Windows

- **Nút bấm (`AdaptivePushButton`)**: Không dùng chữ chạy (marquee). Tự động ngắt dòng tĩnh (`TextWordWrap`), hỗ trợ `\n` 2 tầng, tự co font gọn khi hẹp, bảo tồn trọn vẹn bevel & trạng thái hover/pressed/disabled từ QSS.
- **Control Indicators (`QRadioButton` / `QCheckBox`)**: Style rõ vòng/hộp 18×18px giữ nguyên kích thước khi chọn để không giật layout và chống tàng hình trên Windows 11 `windows11` QStyle.
- **Nút `[X]` & Hộp Thoại Thoát Hẳn**:
  - Nút `[X]` mặc định thoát hoàn toàn ứng dụng (`minimize_to_tray_on_close = False`).
  - Nút `🛑 Thoát hẳn` mở hộp thoại đủ 4 lựa chọn: **Hủy thao tác**, **🛑 Thoát hẳn**, **🔄 Khởi động lại**, **⤓ Ẩn xuống Tray**.
- **Vị Trí Cửa Sổ & Geometry**:
  - Lần đầu mở luôn căn chính giữa `availableGeometry()` và kẹp vừa màn hình DPI.
  - Tự động lưu tọa độ/kích thước/maximized trước mọi luồng thoát/ẩn và kiểm tra màn hình hợp lệ khi mở lại.
