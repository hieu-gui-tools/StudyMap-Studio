# ROADMAP — StudyMap Studio

## Phase 1 — Core Product & Progressive Horizontal Mindmap Engine (MVP)
- Khởi tạo project bằng `uv`, pin Python 3.14, cấu trúc `src/` layout, SQLite + SQLAlchemy + Alembic.
- Fluent Main Window (Light/Dark Mode, Single-Instance, System Tray, 4-option Exit Dialog, Window Geometry Persistence, Icon đa phân giải + Shortcut Desktop).
- Dashboard với thống kê thực tế, truy cập nhanh và danh sách môn học.
- Quản lý cấu trúc học tập phân cấp: Workspace → Subject → Course/Topic → Outline Set → Questions (thêm từng câu, paste hàng loạt 20+ câu tự nhận diện số thứ tự, kéo thả sắp xếp, đánh số lại, lọc trạng thái).
- **Progressive Horizontal Tree Mindmap Engine**: Root trái -> nhánh phải, mở rộng/thu gọn theo tầng (Collapse All, L1–L4, All, Next Level, Branch), Auto Layout không chồng lấn & Manual Layout, Bezier & Orthogonal connectors, 8 themes, Inspector chỉnh sửa đầy đủ + `QUndoStack` Undo/Redo, Mini-Map, Search & Path Highlight, Autosave & Version Snapshots.
- Global Search `Ctrl+K` tiếng Việt có/không dấu, Backup/Restore & Integrity Check, Demo Data Seeder (`Sinh lý học` 20 câu).

## Phase 2 — AI Prompt & Document Import
- Text Import Workspace & Document Library (PDF, DOCX, PPTX, TXT, Markdown, XLSX).
- AI Prompt Generator (tùy biến style học, độ sâu, số nhánh, mật độ nội dung).
- AI JSON Result Importer (validate theo Schema v1.0, preview cây, diff, Replace hoặc Merge).

## Phase 3 — Export Studio
- Xuất PNG độ phân giải cao, SVG vector, PDF nhiều trang (chia trang theo nhánh chính), Word DOCX (ảnh + outline phân cấp chỉnh sửa được).
- Màn hình Export Preview với cấu hình khổ giấy, lề, scale, font, background.

## Phase 4 — Learning Center
- Progressive Study Mode (Hide & Reveal, Active Recall, One Branch / One Level at a Time).
- Flashcards + Spaced Repetition (FSRS).
- Quiz Generator (MCQ, Đúng/Sai, Điền khuyết, Tự luận ngắn).
- Study Progress Charts, Notes & Bookmarks Center, Study Planner.

## Phase 5 — Advanced Features
- Multi-Workspace switcher, Optional AI API Providers (OpenAI-compatible, Gemini, Claude, Ollama), Learning Analytics nâng cao, Mindmap Templates, Knowledge Comparison, Installer/Packaging.
