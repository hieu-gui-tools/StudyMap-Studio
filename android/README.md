# StudyMap Studio — Android Companion

Ứng dụng Android đồng hành cùng **StudyMap Studio Desktop**, dùng để quản lý bài học, import đề cương/mindmap từ file `.json` (Schema v1.0) và ôn tập trực tiếp với **Progressive Horizontal Tree Mindmap** (từ trái sang phải).

## Tính năng chính

- **Progressive Horizontal Tree Mindmap:**
  - Giao diện cây ngang trái → phải (`Root` bên trái, mở rộng nhánh dần sang phải).
  - Bấm vào node để mở rộng / thu gọn từng nhánh, hoặc dùng thanh công cụ theo cấp (`Thu gọn hết`, `Cấp 1`, `Cấp 2`, `Cấp 3`, `Mở rộng +1`, `Mở hết`).
  - Hỗ trợ kéo thả di chuyển, pinch-to-zoom, nút thu phóng, căn giữa Root, vừa màn hình (`Fit`).
  - Tìm kiếm node trong sơ đồ (hỗ trợ tiếng Việt không dấu) và tự động mở nhánh + highlight đường dẫn tổ tiên.
  - Chế độ học **Hide & Reveal** (che tóm tắt/chi tiết để tự nhớ trước khi lật đáp án).
  - **Node Inspector** xem chi tiết, từ khóa, nguồn trích dẫn và chỉnh sửa ghi chú cá nhân trực tiếp trên máy.
  - 5 bộ theme Mindmap (`Ocean Blue`, `Medical Teal`, `Academic Paper`, `Forest Green`, `Dark Graphite`) + Light/Dark Mode.
- **Quản lý bài học & Import JSON:**
  - Danh sách bài học theo môn học, trạng thái học (`Chưa học`, `Đang học`, `Đã ôn`, `Thành thạo`), đếm số node.
  - Import file `.json` từ bộ nhớ máy / Google Drive / Zalo, mở trực tiếp file `.json` từ ứng dụng ngoài, hoặc dán JSON AI trực tiếp từ clipboard.
  - Tự sửa các lỗi JSON nhỏ (dấu code fence ````json`, ID trùng hoặc trống, `source_refs` dạng chuỗi hoặc object).
  - Chia sẻ / xuất ngược bài học kèm ghi chú cá nhân dưới dạng `.json` chuẩn Schema v1.0.

## Cách build APK tự động qua GitHub Actions

Mỗi lần push lên nhánh `main` (hoặc chạy tay từ tab **Actions**), workflow `.github/workflows/android-build.yml` sẽ:
1. Chạy unit test (`gradle -p android testDebugUnitTest`).
2. Biên dịch APK (`gradle -p android assembleDebug`).
3. Upload artifact **`StudyMap-Studio-Android-APK`** và cập nhật file `StudyMap-Studio-Android.apk` trong Release tag **`android-latest`**.
