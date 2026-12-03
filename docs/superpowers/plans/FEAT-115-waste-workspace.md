# FEAT-115 Khu Chất thải y tế trong giao diện người dùng — Kế hoạch

> Amendment A-172 (02/12/2026). FR-M9-47, FR-M9-47.1, FR-M9-47.2; SCR-82; AC-115-1..8; BRU-WST-001, BRU-WST-002.
> Mẫu duyệt: `docs/design-refs/A-172/demo-chat-thai.html` (người dùng chốt trong chat ngày 02/12/2026: giao diện chất thải tách ra trang chọn vai trò, không làm trong trạm nữa; luồng giữ nguyên).

**Mục tiêu:** R07 vào khu Chất thải y tế từ trang chọn vai trò của `/app/tracecore/home`, làm ba bước Thu gom tại khoa (kèm biên nhận) → Nhập kho lưu giữ tạm → Bàn giao đơn vị xử lý trên màn trạm chất thải hiện có, xem việc đang chờ, túi bị giữ và phiếu chờ chứng từ CTNH.

**Kiến trúc (theo khuôn FEAT-114):**
- Dịch vụ chỉ đọc mới `tracecore/waste/board.py` (M10), dùng lại `waste.storage` cho ngưỡng hạn lưu.
- RPC chỉ đọc `tracecore/v1/waste_board.py` (`today`).
- Khung `tc-flow` thêm chế độ `waste` cho trạm chức năng `WASTE`; thân bước vẫn là `WasteStation` của Page station, đổi màn bằng hành động `waste-mode` có sẵn (collect / store / handover).
- Không DocType mới, không sửa RPC ghi, không import chéo module.

## Task 1 — Dịch vụ `waste.board` (AC-115-4, AC-115-5, BRU-WST-002)

- Test trước: `tracecore/waste/tests/test_board.py`.
  - `today()["collect"]`: phiếu thu gom đã ghi sổ hôm nay có khoa, giờ, số túi, kg, cờ chưa biên nhận; phiếu hôm qua không có.
  - `today()["store"]`: túi Đã thu gom chưa nhập kho có mặt; túi Đang lưu giữ quá hạn đứng trước túi sắp quá hạn; túi còn xa hạn không có (`@bru("BRU-WST-002")`).
  - `today()["handover"]`: tồn theo loại (số túi, kg, số túi quá hạn).
  - `today()["held"]`: túi Bị giữ có mã, loại, khoa, ghi chú, kg.
  - `today()["documents"]`: phiếu bàn giao đã ghi sổ còn `document_pending`, có số ngày chờ; phiếu đã đủ chứng từ không có.
  - `counts` cho từng mục.
- Code sau khi test fail.

## Task 2 — RPC `tracecore.v1.waste_board.today` (AC-115-6)

- Test trước: `tracecore/v1/tests/test_waste_board_api.py`: R07, R02, R01, System Manager gọi được; R08 bị `PermissionError`.
- GET, phiên Desk, `require_any_role`.

## Task 3 — `TcFlow` thuần: trạm WASTE, bước (AC-115-1, AC-115-2)

- Test trước trong `tracecore/tests/test_tc_flow_page.py` (js_harness):
  - `TcFlow.wasteStations` chỉ lấy trạm có chức năng `WASTE`; `TcFlow.mode` trả `"waste"`.
  - `ktvStations` không lấy trạm `WASTE`.
  - `TcFlow.WASTE_STEPS` có đúng ba bước `collect` / `store` / `handover` kèm bên giao, bên nhận, chứng từ; `WASTE_SIDE` có `held`, `documents`.

## Task 4 — Khung `tc-flow`: thẻ vai trò, rail, stepper, thẻ giao nhận, Đang chờ, Theo dõi (AC-115-1..5, AC-115-8)

- Template: thẻ `tcf-role-waste` (ẩn khi không có trạm WASTE), khung `tcf-waste-wait`, pane `tcf-waste-side`.
- JS: chế độ `waste` trong `mode()`/`render()`; rail ba bước + Theo dõi kèm số việc; bấm bước gọi `screen.onAction("waste-mode", …)`; nạp `waste_board.today` khi vào khu và sau mỗi lần đổi bước; Theo dõi có nút mở danh sách Desk.
- CSS: chỉ token `--tc-*`; ẩn `.tc-linen-tabs` của trạm chất thải trong khung (đã có); trạng thái chấm nhỏ kèm chữ.
- Test: template có thẻ và pane mới, chuỗi qua `_()`.

## Task 5 — Bản dịch, pre-commit, bench

- `vi.csv` cho chuỗi mới; `pre-commit run --all-files`; test module waste, v1, tests; `bench build --app tracecore`.
