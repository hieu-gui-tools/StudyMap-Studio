# PROGRESS — StudyMap Studio

## Trạng Thái Hiện Tại: Hoàn Thành Toàn Bộ 5 Phases (v1.0.0)

### Môi Trường & Phiên Bản Đã Xác Minh
- **Python:** `3.14.7` (pin qua `.python-version` và `pyproject.toml`)
- **Package Manager:** `uv 0.12.10` (`uv.lock` đã đồng bộ)
- **GUI & Theme:** `PySide6 6.12.1` + `PySide6-Fluent-Widgets 1.11.3`
- **Database & Schema:** `SQLAlchemy 2.1.10` + `Alembic 1.20.1` (`0001`–`0004`, 32 bảng) + `Pydantic 2.14.4`
- **Documents & Export:** `PyMuPDF 2.2`, `python-docx 1.2.0`, `python-pptx 1.0.2`, `openpyxl 3.1.5`, `reportlab 5.1.3`, `Pillow 13.0.0`, `httpx 0.29.0`

### Đã Hoàn Thành Đầy Đủ Theo Từng Phase
- [x] **Phase 1 — Core Product & Progressive Horizontal Mindmap Engine:**
  - Cấu trúc phân cấp Workspace -> Môn học -> Học phần -> Chủ đề -> Bộ đề cương -> Câu hỏi (thêm lẻ, paste hàng loạt 20+ câu, kéo thả sắp xếp, đánh số lại, lọc trạng thái).
  - Horizontal Tree Mindmap Engine (Left-to-Right, Layout không chồng lấn 126+ node, mở rộng từng tầng Collapse All / L1–L4 / All / Next Level / Branch, Auto/Manual Layout, Bezier & Orthogonal, `QUndoStack` Undo/Redo, Mini-Map, Tìm node `Ctrl+F`, 8 themes, Lịch sử phiên bản).
  - Fluent MainWindow 4-layer Light/Dark Mode, Single-Instance, System Tray, `[X]` mặc định thoát hẳn + hộp thoại thoát đủ 4 cơ chế, lưu/khôi phục vị trí cửa sổ căn giữa màn hình, icon đa phân giải (6 kích thước), `run.vbs` và Shortcut Desktop.
- [x] **Phase 2 — AI Prompt & Document Import:**
  - Document Library offline: nhập PDF/DOCX/PPTX/XLSX/TXT/MD đơn lẻ hoặc cả thư mục, xem trang PDF trực quan & văn bản trích xuất, tìm kiếm trong tài liệu, đánh dấu trang, gắn trích dẫn vào Mindmap, import câu hỏi đề cương từ file.
  - AI Prompt Generator (6 phong cách học, độ sâu, số nhánh, mật độ) + JSON Schema v1.0 Validator/Repair + Preview cây + Diff + Import (New / Replace có snapshot tự động / Merge).
- [x] **Phase 3 — Export Studio & Theme Studio:**
  - Theme Studio (6 kiểu card node, 7 kiểu nền, chọn font tiếng Việt, độ bo góc, độ dày đường nối, Reset mặc định).
  - Export Studio + Live Preview + Export History: xuất PNG độ phân giải cao, SVG vector, PDF nhiều trang (tự chia trang theo nhánh chính), Word `.docx` cho Mindmap và toàn bộ Bộ đề cương (kèm ảnh + dàn ý phân cấp chỉnh sửa được).
- [x] **Phase 4 — Learning Center:**
  - Study Center (Progressive, Hide & Reveal, Active Recall, One Branch, One Level, Focus Mode, bộ đếm thời gian phiên học, tự đánh giá 4 mức, tab Ghi chú & Đánh dấu).
  - Flashcards + thuật toán **FSRS** (tự động tạo từ Mindmap, đánh dấu khó, lật thẻ, ước lượng khoảng ôn tiếp theo).
  - Quiz Generator (MCQ, Đúng/Sai, Điền khuyết, Trả lời ngắn, Ghép cặp, Tự luận + tự động chấm điểm & lưu lịch sử thi).
  - Study Planner & Learning Analytics (mục tiêu ngày, lịch ôn tập, biểu đồ `QPainter` Ngày/Tuần/Tháng, danh sách Ôn tập hôm nay).
- [x] **Phase 5 — Advanced Features:**
  - Multi-Workspace (tạo, đổi tên, chuyển đổi, xóa, xuất/nhập gói `.zip`).
  - Mindmap Templates (6 mẫu học thuật tích hợp + lưu mẫu cá nhân).
  - Knowledge Comparison (so sánh 2 Mindmap, tỷ lệ tương đồng, điểm chung/khác).
  - Optional AI API Providers (`OpenAI-compatible`, `Gemini`, `Claude`, `Ollama` qua `httpx`).
  - Packaging script [`scripts/build_exe.py`](scripts/build_exe.py).

### Kết Quả Kiểm Chứng Tổng Hợp
- `uv run ruff check .`: Pass (0 lỗi).
- `QT_QPA_PLATFORM=offscreen uv run pytest -v`: **21/21 tests pass** (không warning).
- Kiểm chứng Windows thực (HWND thật): `StudyMapMainWindow` đủ 11 giao diện chạy ổn định, 0px trôi lệch vị trí cửa sổ.
- Kiểm chứng `wscript.exe run.vbs` (2 lần liên tiếp): Tiến trình `pythonw.exe` hiển thị cửa sổ (`MainWindowHandle != 0`, `Title = 'StudyMap Studio'`) và duy nhất 1 instance GUI hoạt động.
