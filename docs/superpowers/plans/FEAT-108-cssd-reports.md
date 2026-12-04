# FEAT-108 — 4 báo cáo quản trị CSSD (SCR-77) — kế hoạch

**Đầu vào:** implementation-plan §3 (đợt 2 A-167, AC-108-1..6), SRS FR-M9-38..41, Amendment A-169 (người dùng chốt Q1–Q8 "theo đề xuất" ngày 02/12/2026).
**Nhánh:** `feat/FEAT-108-cssd-reports` (bench `~/tracecore-f031`, site test `test_f031`).

## Thiết kế

- Dịch vụ chỉ đọc `tracecore/admin_reports/cssd_reports.py` (M9, truy vấn theo tên DocType, không import M1/M2/M8):
  `stock_rows`, `usage_rows`, `life_rows`, `safety_rows`, `thresholds`.
- 4 Script Report (module Admin Reports): `CSSD Real-time Stock`, `Instrument Usage Frequency`,
  `Instrument Life and Depreciation`, `Sterile Storage Safety`. Excel bằng nút sẵn có của Report.
- PDF: thêm 4 loại vào `sterilization_log.KINDS` (cờ `generic`, `period`), `render_html` dựng bảng chung từ
  `execute()` của report; `v1.report.export` chỉ kiểm kỳ khi loại có kỳ. JS dùng `tracecore.report_export.setup(…, {lockable: false})`.
- `TraceCore Settings.storage_expiring_days` (mặc định 7), `storage_max_days`; `reprocessing.storage.overview` đọc ngưỡng này.
- Workspace: thẻ "Báo cáo quản trị CSSD" (chỉ nối thêm).
- Quyền: R01, R02, R09, R10, System Manager; R06 thêm cho tồn kho và an toàn lưu kho.

## Task

| # | Việc | FR / AC |
| --- | --- | --- |
| 1 | Test + code `stock_rows` (kệ, tổng kho có cơ số Sterile Stock, trạm, chờ tiếp nhận, khoa có cơ số Department Stock), report + JS làm mới 60 s | FR-M9-38, AC-108-1 |
| 2 | Test + code `usage_rows` (chu trình, sử dụng, trả không dùng, vòng quay, ngày/vòng, Top N) | FR-M9-39, AC-108-2 |
| 3 | Test + code `life_rows` (ngày cấp, tuổi, còn lại, %, tốc độ, ngày hết, sửa chữa, thay thế, lọc % và dụng cụ) | FR-M9-40, AC-108-3 |
| 4 | Test + code `safety_rows` + `thresholds` + settings + dashboard kho | FR-M9-41, AC-108-4, AC-108-5 |
| 5 | Test + code xuất PDF 4 loại, quyền report | AC-108-6 |
| 6 | Workspace, vi.csv, pre-commit, test module | — |

## Ngoài phạm vi

- Gói nhập lại kho (`Sterile Putaway.action = Return`, FEAT-107) chưa cộng vào "trả không dùng" (Q6).
- Dòng theo dụng cụ lẻ chờ FEAT-109 (Q7).
