# MINDMAP ENGINE SPEC — Progressive Horizontal Tree Mindmap

## 1. Triết Lý & Hướng Phát Triển

StudyMap Studio đặt **Progressive Horizontal Tree Mindmap (Left-to-Right)** làm giao diện trung tâm mặc định:
- **Root Node** (`depth = 0`) nằm ở bên trái.
- Các node con (`depth = 1, 2, 3...`) mở rộng tuần tự sang bên phải.
- Nhánh chỉ hiển thị khi parent đang ở trạng thái **Expanded** (`parent_id in expanded_ids`).
- Hỗ trợ lưu và khôi phục `expanded_ids` qua `mindmap_view_states` để người học tiếp tục đúng tầng đang mở khi mở lại ứng dụng.

## 2. Thuật Toán Horizontal Tree Layout Engine (`tree_layout.py`)

Thuật toán 2-pha **không phụ thuộc GUI** (dùng được trong cả unit test headless lẫn `QGraphicsScene`):

1. **Lọc cây hiển thị (Visibility Pass)**:
   - Bắt đầu từ `root_id` (luôn hiển thị).
   - Node con của node `u` chỉ được đưa vào layout nếu `u in expanded_ids`.
   - Mọi node thu gọn không chiếm không gian layout nhưng vẫn giữ badge tổng số con thực tế (`child_count(u)` từ DB/model).
2. **Tính kích thước động từng Node (Measure Pass)**:
   - Chiều rộng linh hoạt theo cấp và độ dài nội dung (giới hạn `min_w..max_w` cho card gọn, dễ đọc).
   - Node đang **thu gọn và có con** chỉ hiển thị Tiêu đề + Badge số ý con + Nút `[+]` để giữ bố cục sạch.
   - Node đang **mở rộng hoặc là node lá** hiển thị thêm Short Summary (tối đa 3–4 dòng bọc từ).
3. **Tính tọa độ X theo từng cột độ sâu (Column X Pass)**:
   - `col_width[d] = max(size(u).width for u in visible where depth(u) == d)`
   - `col_x[0] = 0.0`
   - `col_x[d] = col_x[d - 1] + col_width[d - 1] + level_gap`
4. **Tính chiều cao cây con từ dưới lên (Bottom-Up Subtree Height)**:
   - Nếu node không có con hiển thị: `subtree_h = node_h`.
   - Nếu có con hiển thị `[c1, ..., ck]`:
     `children_total_h = sum(subtree_h(ci)) + sum(gap(depth))`
     (trong đó nhánh cấp 1 dùng `branch_gap` rộng hơn `sibling_gap` ở tầng sâu để phân tách ý lớn rõ ràng).
     `subtree_h = max(node_h, children_total_h)`.
5. **Đặt tọa độ Y từ trên xuống (Top-Down Placement)**:
   - Căn giữa mỗi node cha theo tâm dọc của cụm các node con trực tiếp, đảm bảo **0% chồng lấn bounding box** ở mọi độ sâu và mọi kích thước node khác nhau.
   - Chuẩn hóa hệ tọa độ để tâm dọc của Root nằm tại `y = 0.0`.
6. **Hỗ trợ Manual Layout**:
   - Khi `layout_mode == "manual"`, node có `manual_x, manual_y` sẽ dùng vị trí tùy chỉnh của người dùng; node mới thêm chưa có tọa độ tay sẽ dùng vị trí Auto Layout dự phòng.
   - Lệnh `Auto Layout / Re-layout` đặt lại toàn bộ về bố cục tự động không chồng lấn (có thể Undo/Redo).

## 3. Điều Khiển Mở Rộng Từng Tầng

- `Collapse All`: chỉ giữ Root Node (`expanded_ids = set()`).
- `Expand Level k` (`k = 1, 2, 3, 4`): mở tất cả node có `depth < k` và có con, hiển thị toàn bộ node có `depth <= k`.
- `Expand All`: mở toàn bộ node có con trong Mindmap.
- `Expand Next Level`: tìm độ sâu tối đa hiện đang hiển thị `max_d`, mở thêm các node đang hiển thị ở tầng `max_d` có con để lộ tầng `max_d + 1`.
- `Expand Selected Branch` / `Collapse Selected Branch`: mở toàn bộ hoặc thu gọn nhánh con của node đang chọn.

## 4. Đường Kết Nối & Màu Nhánh

- **Bezier Curve**: đường cong cubic mượt từ mép phải (sau nút `+`/`-`) của parent tới mép trái giữa của child.
- **Orthogonal Connector**: đường gấp khúc vuông góc có bo góc nhẹ, không đi xuyên qua card.
- **Màu nhánh**: Mỗi nhánh cấp 1 nhận một màu riêng từ bảng màu của Mindmap Theme (hoặc màu tùy chỉnh của node); node con cấp sâu kế thừa sắc độ dịu hơn của nhánh gốc.
- **Path Highlight**: Khi chọn một node, đường nối từ Root tới node đang chọn được tô đậm giúp nhận diện ngay mạch tư duy.

## 5. Tương Tác Canvas, Undo/Redo & Phím Tắt

- **Zoom & Pan**: Cuộn chuột zoom quanh con trỏ (`0.20x` – `2.50x`), kéo nền trống hoặc giữ `Space`/chuột giữa để Pan, `Fit to Screen`, `Center Root`, `Reset 100%`, **Mini-Map** góc dưới phải, chế độ Fullscreen mở rộng canvas.
- **Tìm kiếm trên Canvas (`Ctrl+F`)**: Tìm kiếm tiếng Việt có dấu/không dấu, tự động mở rộng nhánh cha để lộ node ẩn, đánh dấu vòng sáng và căn giữa màn hình vào kết quả.
- **QUndoStack Commands**: Thêm ý con (`Tab`), thêm ý cùng cấp (`Enter`), sửa nội dung/style, xóa nhánh (có xác nhận khi có con, `Del`), nhân bản, sao chép/dán nhánh (`Ctrl+C`/`Ctrl+V`), đổi thứ tự con, kéo vị trí tay, đặt lại Auto Layout.
- **8 Mindmap Themes tích hợp**: `Ocean Blue`, `Professional Navy`, `Medical Teal`, `Academic Paper`, `Forest Green`, `Minimal White`, `Dark Graphite`, `Warm Pastel`.
