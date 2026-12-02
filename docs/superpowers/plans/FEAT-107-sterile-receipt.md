# FEAT-107 — Phiếu nhập kho vô khuẩn, Phiếu xuất kho vô khuẩn, Nhập lại kho, T6 trên PDA

Nguồn: implementation-plan §3 "Đợt A-167" (FEAT-107, AC-107-1..5); SRS FR-M2-28, FR-M2-28.1, FR-M2-29..29.3,
EI-UI-003; SCR-76; architecture A-167 P9 và "Chốt FEAT-107" (người dùng duyệt 11 điểm "theo đề xuất" ngày 02/12/2026).

Nhánh `feat/FEAT-107-sterile-receipt`, bench phụ `~/tracecore-f006` (site `test_f006`).

## Thiết kế đã chốt

1. Lần cất kệ đầu (Putaway hoặc Return) mở `Sterile Receipt` Nháp theo trạm + người + loại; lần sau gắn vào phiếu
   đó; T6 có nút "Ghi sổ và in phiếu". Move không vào phiếu.
2. Bảng con `Sterile Receipt Item`; `Sterile Putaway.sterile_receipt` trỏ ngược.
3. Hủy phiếu chỉ hủy chứng từ (`cancel_reason`, R01/R02/System Manager, Audit Log); gói vẫn ở kho.
4. Nhập lại kho Tắt: gói `Issued` quét ở T6 → `RESTOCK_DISABLED`, không đổi trạng thái.
5. Bật + checklist không đạt / quá hạn: "Từ chối nhập lại" → Pack Void `Returned Unused`, Cycle ID vô hiệu, bộ
   `At Department` → `Awaiting Receipt` (`step_gate.return_unused`).
6. Mục "ở khoa ≤ X giờ" tự tính từ giờ ghi sổ phiếu xuất kho; `restock_max_hours` mặc định 24.
7. Đạt: quét kệ → `Sterile Putaway.action = Return`, `step_gate.restock` (At Department → Sterile), Pack
   `In Sterile Stock`, giữ Cycle ID; tồn khoa tự giảm vì tồn khoa đếm gói `Issued`.
8. Gói quá hạn khi trả về: như checklist không đạt.
9. `TraceCore Settings.allow_restock` (mặc định 0), `restock_max_hours`; R10 sửa trên form, R01 qua nút trên danh
   sách Phiếu nhập kho (`tracecore.v1.putaway.set_restock`); Audit Log qua doc_events của Settings.
10. T6 PDA: `data-surface="PDA"` khi màn ≤ 480 px; offline chỉ hiện trạng thái offline (không hàng đợi).
11. "Phiếu xuất kho vô khuẩn": đổi bản dịch vi của chuỗi `Issue Note` / Print Format `TC Issue Note`.

## Task (TDD: test trước, thấy fail, rồi code)

| # | Việc | FR / AC |
| --- | --- | --- |
| 1 | DocType `Sterile Receipt` (submittable, `NK-.YYYY.-.#####`) + con `Sterile Receipt Item`; `Sterile Putaway.action` thêm `Return`, thêm `sterile_receipt`; quyền JSON (R06 tạo/ghi sổ, R02 đọc/ghi sổ/hủy, R01 đọc/hủy, System Manager); doc_events Audit Log | FR-M2-28, AC-107-1 |
| 2 | `storage.putaway` gắn gói vào phiếu Nháp; `storage.receipts`, `submit_receipt`, `print_url`; Print Format `TC Sterile Receipt` (jinja `tc_sterile_receipt_context`) | FR-M2-28, AC-107-1 |
| 3 | Hủy phiếu: `before_cancel` cần lý do và vai trò | FR-M2-28 |
| 4 | Settings `allow_restock`, `restock_max_hours`; `storage.set_restock` (R01/R10) | FR-M2-29.1 |
| 5 | `step_gate.restock`, `step_gate.return_unused` | FR-M2-29, FR-M2-29.2 |
| 6 | Quét gói `Issued`: Tắt → `RESTOCK_DISABLED`; Bật → thẻ gói kèm checklist; `Used`/`Recalled`/lệnh thu hồi mở → `RESTOCK_PACK_USED` / `RESTOCK_PACK_RECALLED` | FR-M2-29.3, AC-107-3, AC-107-4 |
| 7 | `putaway(..., checklist)` cho gói `Issued`: đủ 3 mục + giờ + hạn → Return; thiếu → `RESTOCK_CHECKLIST_FAILED`; `restock_reject` | FR-M2-29, FR-M2-29.2, AC-107-4 |
| 8 | RPC `tracecore.v1.putaway.scan` (thêm `checklist`), `restock_reject`, `receipt_submit`, `set_restock`; overview trả phiếu Nháp | AC-107-1, AC-107-4 |
| 9 | JS T6: checklist, nút Từ chối, thanh phiếu Nháp + ghi sổ/in, surface PDA; CSS PDA | AC-107-5 |
| 10 | vi.csv: chuỗi mới + đổi "Phiếu cấp phát" → "Phiếu xuất kho vô khuẩn" cho chuỗi Issue Note | FR-M2-28.1, AC-107-2 |
| 11 | Điều hướng Desk: thêm `Sterile Receipt` cạnh `Sterile Putaway` | FR-M2-28 |

Test: `tracecore.reprocessing.tests.test_sterile_receipt`, `test_storage`, `tracecore.v1.tests.test_putaway_api`,
`tracecore.tests.test_name_columns`, `tracecore.tests.test_no_internal_codes`, test quyền liên quan.
