# ARCHITECTURE — StudyMap Studio

> **Tagline:** Organize Knowledge. Visualize Learning. Master Every Topic.

## 1. Tổng Quan Kiến Trúc

StudyMap Studio là ứng dụng Desktop Windows (64-bit) xây dựng theo mô hình **Layered Modular Architecture**, tách biệt hoàn toàn giao diện người dùng (UI) khỏi nghiệp vụ, cơ sở dữ liệu và bộ xử lý đồ họa Mindmap.

```text
+-------------------------------------------------------------------+
|                        UI Layer (PySide6 + Fluent)                |
|  MainWindow (FluentWindow) | Pages | Panels | Dialogs | Themes    |
+-------------------------------------------------------------------+
          |                              |
          v                              v
+-------------------------+   +-------------------------------------+
|   Application Services  |   | Progressive Horizontal Mindmap Engine |
| Subject/Outline/Mindmap |   | Controller | HorizontalTreeLayout   |
| Search / Workspace /    |   | QUndoStack | QGraphicsScene / View  |
| DemoSeed Services       |   +-------------------------------------+
+-------------------------+                     |
          |                                     |
          v                                     v
+-------------------------------------------------------------------+
|                     Repositories & Pydantic Schemas               |
|  WorkspaceRepo | SubjectRepo | OutlineRepo | MindmapRepo | Search |
+-------------------------------------------------------------------+
          |
          v
+-------------------------------------------------------------------+
|             Database & Core Infrastructure Layer                  |
| SQLAlchemy 2.0 ORM | Alembic | SQLite (WAL + FK) | ConfigManager  |
| TaskCoordinator (RLock) | EventBus | SingleInstance (QLocalServer)|
+-------------------------------------------------------------------+
```

## 2. Lựa Chọn Công Nghệ & Môi Trường Python

- **Python 3.14 (`>=3.14,<3.15`)**: Được chọn và pin qua `.python-version` + `pyproject.toml`. Đã kiểm tra tương thích wheel trên Windows 64-bit (`cp314` / `abi3` / `py3-none-any`) cho toàn bộ thư viện lõi (`PySide6 6.12.1`, `PySide6-Fluent-Widgets 1.11.3`, `SQLAlchemy 2.1.x`, `alembic`, `pydantic`, `Pillow`) và nhóm optional cho các giai đoạn sau (`PyMuPDF`, `python-docx`, `python-pptx`, `reportlab`, `openpyxl`).
- **Package Manager (`uv`)**: Quản lý `.venv`, `pyproject.toml` và `uv.lock` đồng nhất, không dùng `pip` thủ công.
- **GUI Framework**: `PySide6` + `PySide6-Fluent-Widgets` (tắt Mica phụ thuộc OS để bảo đảm Light/Dark Mode đồng bộ 4 tầng trên Windows 10/11). Tuyệt đối không dùng đồng thời PyQt và PySide.
- **Mindmap Engine**: Native `QGraphicsView` + `QGraphicsScene` + `QGraphicsObject` tùy biến để đạt hiệu năng cao, phản hồi mượt mà khi pan/zoom và hoạt động 100% offline.

## 3. Cấu Trúc Thư Mục Mã Nguồn

```text
study-map-studio/
├── pyproject.toml
├── uv.lock
├── alembic.ini
├── main.py
├── run.vbs
├── assets/
│   ├── app_icon.ico
│   └── app_icon.png
├── scripts/
│   └── build_assets.py
├── src/study_map_studio/
│   ├── app.py                  # Bootstrap ứng dụng, AppUserModelID, SingleInstance, early theme
│   ├── core/                   # Config nguyên tử, Paths, Coordinator, EventBus, Exceptions, Logging
│   ├── database/               # SQLAlchemy Base, DatabaseManager, Alembic migrations
│   ├── models/                 # ORM models (Workspace -> Subject -> Course -> Topic -> Outline -> Question -> Mindmap -> Nodes)
│   ├── repositories/           # Data access layer thuần SQLAlchemy
│   ├── services/               # Nghiệp vụ Workspace, Subject, Outline, Mindmap, Search, DemoSeed
│   ├── mindmap/                # Trái tim sản phẩm: Layout Engine, Controller, Commands, Node/Edge Items, Canvas, Themes
│   ├── ai_prompt/              # Pydantic JSON Schema v1.0 (Phase 1 validation/versioning + Phase 2 Prompt/Import)
│   ├── ui/
│   │   ├── themes/             # 4-layer Light/Dark Mode Palette, Dialog QSS, Page QSS
│   │   ├── widgets/            # AdaptivePushButton, PageHeader, EmptyState
│   │   ├── panels/             # Left Mindmap Navigation & Right Node Inspector
│   │   ├── dialogs/            # Subject/Course/Topic/Outline/Question/BulkPaste/Mindmap/History/GlobalSearch
│   │   ├── pages/              # Dashboard, Subjects, Outlines, MindmapWorkspace, MindmapLibrary, Settings
│   │   └── windows/            # MainWindow (FluentWindow, Tray, 4-option Exit Dialog, Geometry Persistence)
│   └── utils/                  # Chuẩn hóa tiếng Việt không dấu, Bulk Question Parser
└── tests/
    ├── unit/
    ├── integration/
    └── gui/
```

## 4. Đa Luồng, Đồng Bộ & Tính Toàn Vẹn

- **UI Thread vs Worker Thread**: Mọi tác vụ nặng I/O (sao lưu/khôi phục SQLite lớn, import tài liệu ở Phase 2, export ở Phase 3) sử dụng `TaskCoordinator` (`threading.RLock`) + `BackgroundWorker(QRunnable)` trên `QThreadPool`, giao tiếp với UI qua `Signal` có throttle `>= 200ms` và hỗ trợ hủy qua `threading.Event`.
- **Single-Instance**: `QLocalServer` + `QLocalSocket` đảm bảo chỉ chạy một cửa sổ ứng dụng tại một thời điểm; lần mở thứ hai sẽ gửi lệnh `ACTIVATE` đánh thức cửa sổ hiện có và tự thoát.
- **Lưu trữ dữ liệu người dùng (`%LOCALAPPDATA%\StudyMapStudio\`)**:
  - `database/studymap.db` (SQLite bật `PRAGMA foreign_keys=ON` và `PRAGMA journal_mode=WAL`)
  - `documents/`, `exports/`, `backups/`, `cache/`, `logs/`, `settings/config.json` (ghi nguyên tử qua file tạm + `os.replace` dưới `RLock`).
- **Tách biệt theo Phase**:
  - **Phase 1 (Hiện tại)**: Core Product, Hierarchical Study Structure, Question & Outline Workspace, Progressive Horizontal Mindmap Engine, Versioning, Global Search, Backup/Restore, Light/Dark Fluent UI.
  - **Phase 2–5**: AI Prompt & Document Import (`documents/`, `ai_prompt/`), Export Studio (`export/`), Study Center (`learning/`), Multi-Workspace & Optional AI API.
