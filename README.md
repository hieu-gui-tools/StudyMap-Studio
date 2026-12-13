# StudyMap Studio

**Organize Knowledge. Visualize Learning. Master Every Topic.**

Ứng dụng Windows Desktop (PySide6 + Fluent Design) hoàn chỉnh (Phases 1–5, v1.0.0) hỗ trợ quản lý môn học, bộ đề cương ôn thi, **Sơ đồ tư duy mở rộng từng tầng theo chiều ngang (Progressive Horizontal Mindmap)**, Kho tài liệu & AI Prompt Generator, Export Studio (PNG/SVG/PDF/Word), và Trung tâm Học tập (Study Mode, FSRS Flashcards, Quiz Generator, Study Planner & Analytics).

## Khởi Chạy Nhanh (với `uv`)

```powershell
# Cài đặt môi trường & dependencies
uv sync --dev

# Tạo icon đa phân giải, run.vbs và shortcut Desktop
uv run python scripts/build_assets.py

# Chạy ứng dụng
uv run python main.py

# Hoặc chạy trực tiếp bằng launcher Windows không cửa sổ console
wscript.exe run.vbs
```

## Kiểm Thử & Kiểm Tra Chất Lượng Mã Nguồn

```powershell
# Lint với Ruff
uv run ruff check .

# Chạy toàn bộ unit, integration & GUI tests (headless)
$env:QT_QPA_PLATFORM="offscreen"
uv run pytest -v
```

## Phím Tắt Chính

- `Ctrl+K`: Tìm kiếm toàn cục (Môn học, Học phần, Chủ đề, Bộ đề cương, Câu hỏi, Mindmap, Node).
- `Tab`: Thêm ý con (Child Node) cho node đang chọn.
- `Enter`: Thêm ý cùng cấp (Sibling Node).
- `Delete`: Xóa node/nhánh đang chọn.
- `Space`: Mở rộng / thu gọn node đang chọn.
- `Ctrl+Z` / `Ctrl+Y`: Hoàn tác / Làm lại (Undo / Redo).
- `Ctrl+F`: Tìm node ngay trong Mindmap Canvas.
- `Ctrl+S`: Lưu ngay Mindmap hiện tại.
- `Ctrl+0`: Căn toàn bộ Mindmap vừa màn hình (Fit to Screen).

## Tài Liệu Kiến Trúc

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)
- [MINDMAP_ENGINE_SPEC.md](MINDMAP_ENGINE_SPEC.md)
- [AI_JSON_SCHEMA.md](AI_JSON_SCHEMA.md)
- [UI_DESIGN_GUIDE.md](UI_DESIGN_GUIDE.md)
- [ROADMAP.md](ROADMAP.md)
- [PROGRESS.md](PROGRESS.md)
- [android/README.md](android/README.md)

## Ứng Dụng Android Companion (`android/`)

Dự án con Android (Kotlin + Jetpack Compose + Material 3) cho phép xem **Progressive Horizontal Mindmap** theo từng tầng, quản lý danh sách bài học và import/export file `.json` chuẩn Schema v1.0 trực tiếp từ StudyMap Studio Desktop hoặc AI.

- Export từ Desktop: Mở **Export Studio** -> chọn định dạng **`JSON (.json)`** -> gửi file sang điện thoại.
- Tải APK tự động: Xem tab **Actions** hoặc mục **Releases (`android-latest`)** trên GitHub để tải `StudyMap-Studio-Android.apk` được build tự động bởi `.github/workflows/android-build.yml`.
