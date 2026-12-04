# FEAT-106 — Phiếu yêu cầu tiệt trùng (mở rộng yêu cầu lấy đồ bẩn) [A-167 P8]

Đầu vào: implementation-plan "Đợt A-167", AC-106-1..3; SRS FR-M2-26.4..26.8 (và FR-M2-26, .1..3 của A-160);
A-167 P8; SCR-69 (mở rộng). Người dùng chốt 01/12/2026 "theo đề xuất" 9 điểm:

1. Dòng không mã: bảng con `Dirty Return Request Untracked Item` (mô tả, số lượng ≥ 1, ghi chú, `received_qty` do T1
   ghi); không Link `Item`. Phiếu cần ≥ 1 bộ **hoặc** ≥ 1 dòng không mã (nới FR-M2-26.2, ghi vào A-167).
2. `priority` Thường/Gấp, `needed_by`: Gấp bắt buộc `needed_by` ở tương lai; Thường tùy chọn, không báo quá hạn.
3. In phiếu: Print Format Jinja "TC Dirty Return Request" (QR mã phiếu trần, `core.qr`); cổng khoa gọi
   `tracecore.v1.flow.return_request_pdf` (phạm vi khoa) → PDF qua hộp thoại In (A-114). `parse_scan` nhận
   `YC-\d{4}-\d{5}` = `return_request`.
4. T1: chưa mở phiếu mà quét YC → mở phiếu tiếp nhận (khoa của YC, người giao = người lập, như không thẻ); đã mở phiếu
   thì quét YC gắn vào phiếu (khác khoa → chặn). Hiện danh sách bộ theo YC (chờ quét / đã quét) và dòng không mã điền
   sẵn số lượng; KTV vẫn quét từng Set ID + xác nhận BOM.
5. Thiếu/thừa không chặn: ghi sổ khi lệch → `REQUEST_MISMATCH` cho tới khi KTV xác nhận; YC lưu `dirty_receipt`, kết
   quả từng bộ (`t1_result` Received/Missing), `extra_sets`; YC → Đã tiếp nhận kể cả thiếu; bộ thiếu gửi lại được.
   Phiếu không quét QR: tự Đã tiếp nhận khi T1 đã nhận đủ mọi bộ.
6. `status` lưu: Waiting → Received → Completed, hoặc Cancelled. Từng bộ suy ra: Chờ lấy / Thiếu / Đang xử lý / Sẵn
   sàng (Sterile) / Đã trả (Issue Note ghi sổ cho chính khoa sau giờ gửi) / Đóng (Disposed, End of Life). x/y = đã trả
   (+ đóng) / đã nhận. Hoàn thành khi mọi bộ đã nhận đều trả hoặc đóng. SCR-69: bảng "Phiếu yêu cầu đang mở".
7. Job 15 phút: Gấp quá `needed_by`, chưa Hoàn thành/Hủy → sự kiện `STERILIZE_REQUEST_OVERDUE` (R02, một lần/phiếu).
   Danh sách chờ T2: bộ của phiếu Gấp đang mở xếp đầu, badge Gấp / Quá hạn.
8. Hủy: người lập hoặc R02; chỉ khi Waiting; lý do bắt buộc; docstatus 2 + `cancel_reason/by/at` + Audit Log; bộ trở
   lại "có thể trả".
9. Bản dịch vi "Dirty Return Request" → "Phiếu yêu cầu tiệt trùng"; tab "Gửi trả đồ bẩn" giữ tên.

## Thiết kế

- `Dirty Return Request`: thêm `status`, `priority`, `needed_by`, `untracked_items`, `dirty_receipt`, `received_at`,
  `extra_sets`, `completed_at`, `overdue_notified_at`, `cancel_reason`, `cancelled_by`, `cancelled_at`; `items` bỏ
  `reqd`. `Dirty Return Request Item.t1_result`. `Dirty Receipt.return_request`.
- `reprocessing.dirty_return`: `create(..., priority, needed_by, untracked)`, `cancel`, `for_receipt`, `reconcile`,
  `mark_received`, `on_receipt_submitted`, `progress`, `open_requests`, `urgent_sets`, `run_overdue`.
- `reprocessing.receiving`: `open_receipt` nhận YC, `link_request`, `view` thêm `request`, `submit(..., untracked,
  ack_mismatch)`. `washing.waiting_sets` gắn `urgent`/`needed_by`/`overdue`, xếp Gấp trước.
- RPC: `v1.receive.link_request`, `v1.receive.submit` thêm tham số; `v1.flow.return_overview` thêm `open_requests`,
  `request_return` thêm tham số, `cancel_return`, `return_request_pdf`.
- UI: `tc_flow.js` (form Gấp/cần trả/dòng không mã, bảng phiếu đang mở, In, Hủy), `station_t1.js` (quét YC, danh
  sách đối chiếu, số lượng không mã, xác nhận lệch), `station_t2.js` (badge Gấp).
- Patch `a167_sterilize_request`: trạng thái cho phiếu cũ, Notification Rule mới.

## Task (TDD)

1. `reprocessing/tests/test_sterilize_request.py` (FR-M2-26.4..26.8; AC-106-1..3) → DocType, dịch vụ, job, T2.
2. `reprocessing/tests/test_receiving_request.py` (FR-M2-26.5; AC-106-2) → T1 quét YC, đối chiếu, ghi sổ.
3. `v1/tests/test_flow_api.py`, `core/tests/test_gs1.py` → RPC, `parse_scan`.
4. Print Format, giao diện, bản dịch; migrate, test module liên quan, pre-commit; thử trên trình duyệt.
