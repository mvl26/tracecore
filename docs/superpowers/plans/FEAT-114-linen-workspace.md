# FEAT-114 Khu Giặt là – Đồ vải trong giao diện người dùng — Kế hoạch

> Amendment A-171 (02/12/2026). FR-M9-46, FR-M9-46.1, FR-M9-46.2; SCR-81; AC-114-1..8; BRU-LIN-004.
> Mẫu duyệt: `docs/design-refs/A-171/demo-do-vai.html` (người dùng chốt trong chat ngày 02/12/2026).

**Mục tiêu:** R07 vào khu Giặt là – Đồ vải từ trang chọn vai trò của `/app/tracecore/home`, làm ba bước Thu gom → Lô giặt → Cấp phát trên màn trạm đồ vải hiện có, xem việc đang chờ và đối chiếu thu – trả – hủy.

**Kiến trúc:**
- Dịch vụ chỉ đọc mới `tracecore/linen/board.py` (M3), dùng lại `linen.reconcile`.
- RPC chỉ đọc `tracecore/v1/linen_board.py`.
- Khung `tc-flow` thêm chế độ `linen`; thân bước vẫn là `LinenStation` của Page station, nạp qua `TcFlow.kit` như mọi trạm.
- Không DocType mới, không sửa RPC ghi, không import chéo module.

## Task 1 — Dịch vụ `linen.board` (AC-114-4, AC-114-5, BRU-LIN-004)

- Test trước: `tracecore/linen/tests/test_board.py`.
  - `today()`:
    - Phiếu thu gom đã ghi sổ hôm nay: có khoa, giờ, số chiếc, kg, cờ nhiễm. Phiếu nháp hoặc của hôm qua không có.
    - Lô `Running` có mặt.
    - Lô `Failed` đã có lô giặt lại thì không còn trong danh sách.
    - Khoa còn chưa trả có mặt, kèm cờ dưới tối thiểu.
    - Có `counts` cho từng bước.
  - `reconcile(month)`:
    - Gộp số liệu theo khoa.
    - % chênh lệch đúng 5 % thì chưa vượt, lớn hơn 5 % thì `over = True` (test có marker `@bru("BRU-LIN-004")`).
    - Tháng không có dữ liệu trả danh sách rỗng.
- Code sau khi test fail.

## Task 2 — RPC `tracecore.v1.linen_board.today` / `reconcile` (AC-114-6)

- Test trước: `tracecore/v1/tests/test_linen_board_api.py`.
  - R07, R02, R01 và System Manager gọi được.
  - R08 bị `PermissionError`.
  - Tham số tháng sai thì báo lỗi.
- GET, phiên Desk, `require_any_role`.

## Task 3 — `TcFlow` thuần: trạm LINEN, bước, địa chỉ (AC-114-1, AC-114-2)

- Test trước trong `tracecore/tests/test_tc_flow_page.py` (js_harness):
  - `TcFlow.linenStations` chỉ lấy trạm có chức năng `LINEN`.
  - `TcFlow.mode` trả `"linen"` với trạm `LINEN`.
  - `TcFlow.LINEN_STEPS` có đúng ba bước `collect` / `laundry` / `issue` kèm bên giao, bên nhận, chứng từ.
  - `ktvStations` vẫn không lấy trạm `LINEN`.

## Task 4 — Khung `tc-flow`: thẻ vai trò, rail, stepper, thẻ giao nhận, Đang chờ, Đối chiếu (AC-114-1..5, AC-114-8)

- Template: thêm thẻ vai trò `tcf-role-linen` (ẩn khi không có trạm), khối `tcf-linen-frame` (thẻ giao nhận và Đang chờ) và pane `tcf-linen-rec`.
- JS:
  - Chế độ `linen` trong `mode()` và `render()`.
  - Rail gồm ba bước và Theo dõi, kèm số việc đang chờ.
  - Bấm bước gọi `host.screen.onAction("linen-mode", …)`.
  - Nạp `linen_board.today` khi vào khu và sau mỗi lần đổi bước.
  - Đối chiếu chọn tháng và có nút mở report.
- CSS: chỉ dùng token `--tc-*`; trạng thái dạng chấm nhỏ kèm chữ; ẩn `.tc-linen-tabs` trong khung; chuyển động 120/200 ms, tắt khi giảm chuyển động.
- Test trong `test_tc_flow_page.py`:
  - Template có thẻ và pane mới, chuỗi đi qua `_()`.
  - Page vẫn không chép mã trạm.

## Task 5 — Bản dịch, pre-commit, bench

- Thêm `vi.csv` cho các chuỗi mới.
- Chạy `pre-commit run --all-files`.
- Chạy test các module: linen, v1, tests.
- Chạy `bench build --app tracecore` và xem trên bench dev.
