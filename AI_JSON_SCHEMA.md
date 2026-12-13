# AI JSON SCHEMA — StudyMap Studio v1.0

## 1. Mục Đích

Chuẩn JSON v1.0 dùng chung cho:
1. Lưu snapshot phiên bản lịch sử (`mindmap_versions.snapshot_json`) trong Phase 1.
2. Kiểm tra và import kết quả Mindmap từ AI bên ngoài (không cần API) trong Phase 2.

## 2. Cấu Trúc Schema Chuẩn

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "StudyMapStudioMindmapDocument",
  "type": "object",
  "required": ["schema_version", "title", "root"],
  "properties": {
    "schema_version": {
      "type": "string",
      "const": "1.0"
    },
    "title": {
      "type": "string",
      "minLength": 1
    },
    "description": {
      "type": "string",
      "default": ""
    },
    "root": {
      "$ref": "#/$defs/MindmapNode"
    }
  },
  "$defs": {
    "SourceRef": {
      "type": "object",
      "required": ["title"],
      "properties": {
        "title": { "type": "string", "minLength": 1 },
        "page": { "type": ["string", "integer", "null"] },
        "chapter": { "type": ["string", "null"] },
        "excerpt": { "type": ["string", "null"] }
      }
    },
    "MindmapNode": {
      "type": "object",
      "required": ["id", "title", "children"],
      "properties": {
        "id": { "type": "string", "minLength": 1 },
        "title": { "type": "string", "minLength": 1 },
        "summary": { "type": "string", "default": "" },
        "detail": { "type": "string", "default": "" },
        "keywords": {
          "type": "array",
          "items": { "type": "string" },
          "default": []
        },
        "source_refs": {
          "type": "array",
          "items": {
            "oneOf": [
              { "type": "string" },
              { "$ref": "#/$defs/SourceRef" }
            ]
          },
          "default": []
        },
        "notes": { "type": "string", "default": "" },
        "color": { "type": ["string", "null"], "default": null },
        "icon": { "type": ["string", "null"], "default": null },
        "children": {
          "type": "array",
          "items": { "$ref": "#/$defs/MindmapNode" },
          "default": []
        }
      }
    }
  }
}
```

## 3. Quy Tắc Validate Bắt Buộc (`ai_prompt/schemas.py`)

- `schema_version` phải là `"1.0"`.
- Hỗ trợ đầy đủ Unicode tiếng Việt có dấu.
- Mọi node trong cùng một Mindmap phải có `id` **duy nhất** (phát hiện và báo lỗi rõ nếu trùng `id`).
- Mọi node phải có `title` khác rỗng (sau khi `.strip()`).
- `children` là mảng (`[]` đối với node lá); hệ thống tự động tính `child_count`, không yêu cầu AI tự điền số lượng con.
- Hỗ trợ cấu hình giới hạn `max_depth` và `max_nodes` khi validate import từ AI.

## 4. Ví Dụ Chuẩn

```json
{
  "schema_version": "1.0",
  "title": "Sinh lý hô hấp",
  "description": "Đề cương sinh lý hô hấp",
  "root": {
    "id": "root",
    "title": "Sinh lý hô hấp",
    "summary": "Các quá trình sinh lý của hệ hô hấp",
    "detail": "",
    "keywords": ["hô hấp", "thông khí"],
    "source_refs": [],
    "children": [
      {
        "id": "node_001",
        "title": "Thông khí phổi",
        "summary": "Quá trình đưa khí vào và ra khỏi phổi",
        "detail": "Giải thích cơ chế thông khí...",
        "keywords": ["hít vào", "thở ra"],
        "source_refs": [],
        "children": [
          {
            "id": "node_002",
            "title": "Cơ chế hít vào",
            "summary": "Hoạt động co cơ hô hấp",
            "detail": "",
            "keywords": [],
            "source_refs": [],
            "children": []
          }
        ]
      }
    ]
  }
}
```
