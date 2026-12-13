# DATABASE SCHEMA — StudyMap Studio

## 1. Chiến Lược Cơ Sở Dữ Liệu

- **Engine**: SQLite 3 (lưu tại `%LOCALAPPDATA%\StudyMapStudio\database\studymap.db`).
- **ORM & Migration**: SQLAlchemy 2.0 + Alembic (`render_as_batch=True` cho SQLite).
- **Ràng buộc toàn vẹn**: Luôn bật `PRAGMA foreign_keys=ON` trên mọi kết nối; bật `PRAGMA journal_mode=WAL` cho database file-backed.
- **Cây Mindmap quan hệ chuẩn**: Node được lưu dưới dạng bảng phẳng `mindmap_nodes` với khóa ngoại tự tham chiếu `parent_id -> mindmap_nodes.id`. **Không lưu children dạng JSON lồng nhau trong bảng chính**; số lượng con (`child_count`) luôn được tính động từ DB.

## 2. Phân Cấp Dữ Liệu (ERD)

```text
workspaces
  ├── subjects
  │     ├── courses
  │     │     └── topics (course_id nullable -> cho phép Topic trực thuộc Subject)
  │     ├── topics (course_id IS NULL)
  │     └── outline_sets (course_id, topic_id nullable)
  │           └── questions
  │                 ├── question_tags <-> tags
  │                 └── mindmaps (question_id nullable; topic_id nullable)
  │                       ├── mindmap_nodes (self-ref parent_id)
  │                       ├── mindmap_versions (snapshot JSON v1.0)
  │                       ├── mindmap_view_states (expanded_node_ids, zoom, pan, layout_mode)
  │                       └── mindmap_sources (file/page/chapter citations)
  ├── notes / bookmarks / settings / audit_logs
  └── [Phase 2–4 tables: documents, document_pages, document_chunks,
       study_sessions, study_progress, review_schedules,
       flashcards, quiz_sets, quiz_questions, quiz_options, quiz_attempts, export_history]
```

## 3. Chi Tiết Các Bảng Phase 1 (`0001_phase1_core_schema`)

1. `workspaces`: `id (PK UUID)`, `name`, `description`, `is_default`, `created_at`, `updated_at`.
2. `subjects`: `id`, `workspace_id (FK)`, `name`, `code`, `description`, `icon`, `color`, `sort_order`, `is_archived`, `created_at`, `updated_at`.
3. `courses`: `id`, `subject_id (FK)`, `name`, `description`, `sort_order`, `created_at`, `updated_at`.
4. `topics`: `id`, `subject_id (FK)`, `course_id (FK nullable)`, `name`, `description`, `sort_order`, `created_at`, `updated_at`.
5. `outline_sets`: `id`, `subject_id (FK)`, `course_id (FK nullable)`, `topic_id (FK nullable)`, `title`, `description`, `sort_order`, `created_at`, `updated_at`.
6. `questions`: `id`, `outline_set_id (FK)`, `order_index`, `question_number`, `title`, `content`, `status` (`not_started|no_mindmap|draft|ready|studying|reviewed|mastered`), `notes`, `is_favorite`, `last_studied_at`, `created_at`, `updated_at`.
7. `tags` & `question_tags`: Quản lý nhãn phân loại câu hỏi.
8. `mindmaps`: `id`, `workspace_id (FK)`, `subject_id (FK nullable)`, `topic_id (FK nullable)`, `question_id (FK nullable)`, `title`, `description`, `status`, `theme_id`, `layout_mode` (`auto|manual`), `connector_style` (`bezier|orthogonal`), `root_node_id`, `created_at`, `updated_at`.
9. `mindmap_nodes`:
   - `id (PK)`, `mindmap_id (FK CASCADE)`, `parent_id (FK CASCADE nullable)`
   - `title`, `summary`, `detail`, `keywords_json`, `notes`
   - `sort_order`, `depth`, `node_type` (`root|branch|leaf`)
   - `color`, `icon`, `manual_x`, `manual_y`, `is_bookmarked`, `metadata_json`
   - `created_at`, `updated_at`
   - Indexes: `ix_mindmap_nodes_tree (mindmap_id, parent_id, sort_order)`, `ix_mindmap_nodes_depth (mindmap_id, depth)`, `ix_mindmap_nodes_title (title)`.
10. `mindmap_versions`: `id`, `mindmap_id (FK CASCADE)`, `version_number`, `label`, `snapshot_json` (tuân thủ `AI_JSON_SCHEMA.md` v1.0), `node_count`, `created_at`.
11. `mindmap_view_states`: `id`, `mindmap_id (FK CASCADE UNIQUE)`, `expanded_node_ids_json`, `selected_node_id`, `zoom_level`, `pan_x`, `pan_y`, `layout_mode`, `theme_id`, `connector_style`, `updated_at`.
12. `mindmap_sources`: `id`, `mindmap_id (FK CASCADE)`, `node_id (FK CASCADE nullable)`, `source_title`, `source_type`, `file_name`, `page_ref`, `chapter_ref`, `excerpt`, `created_at`.
13. `notes`: Ghi chú độc lập gắn vào subject/topic/question/mindmap/node.
14. `bookmarks`: Đánh dấu nhanh câu hỏi/mindmap/node quan trọng.
15. `settings`: Khóa cấu hình lưu ở cấp DB.
16. `audit_logs`: Nhật ký thao tác quan trọng (tạo, sửa, xóa, backup, restore, migrate).

## 4. Các Bảng Đã Triển Khai Cho Phase 2–5 (`0002`, `0003`, `0004`)

- **Phase 2 (`0002_phase2_documents`)**: `documents`, `document_pages`, `document_chunks` (lưu text trích xuất + metadata trang/chương).
- **Phase 3 & 5 (`0003_phase3_exports_and_templates`)**: `export_history`, `mindmap_templates` (lưu lịch sử xuất DOCX/PDF/PNG/SVG và mẫu Mindmap).
- **Phase 4 (`0004_phase4_learning_center`)**: `study_sessions`, `study_progress`, `review_schedules`, `flashcards`, `quiz_sets`, `quiz_questions`, `quiz_options`, `quiz_attempts`, `study_plans`.
