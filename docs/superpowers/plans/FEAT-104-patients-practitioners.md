# FEAT-104 — Bác sĩ/PTV, danh mục Bệnh nhân, T8 chọn bác sĩ và nối bệnh nhân [A-167]

Đầu vào: implementation-plan "Đợt A-167", AC-104-1..4; SRS FR-M9-36, FR-M9-37, FR-M9-37.1; A-167 P6, P7; NFR-PRIV-01.
Người dùng chốt 01/12/2026: (a1) T8 chọn PTV từ danh sách hoặc quét thẻ nhân viên của bác sĩ khi đang mở gói; ô gõ
tay cũ giữ khi chưa có PTV; (b1) tạo hồ sơ Bệnh nhân cho mã đã có trong phiếu T8 cũ và nối phiếu; (c1) R01, R02, R10,
R11 xem danh sách; R01, R02, R10 sửa/xóa; R08 chỉ tạo qua T8.

## Thiết kế

- `Employee` Custom Field: `tc_is_practitioner`, `tc_academic_title`, `tc_specialty` (Link Department),
  `tc_practice_license_no`.
- DocType `Patient` (module Reprocessing, `BN-.#####`): `patient_code` (Password) + `patient_code_masked` +
  `patient_code_hash` (duy nhất, `core.crypto.patient_hash`, cùng hash với `Usage Record`), `birth_year`, `sex`,
  `department`, `admitted_on`, `patient_name` (Password) + `patient_name_masked`, `disabled`. Họ tên chỉ lưu khi
  `TraceCore Settings.store_patient_name` bật (mặc định Tắt); tắt thì server bỏ giá trị. Xem đầy đủ mã/họ tên:
  R01/R11, lý do bắt buộc, Audit `View Patient Code` / `View Patient Name`. Danh mục xóa được của R10 (FR-M9-16),
  đã có phiếu sử dụng → chặn.
- `reprocessing.patients`: `ensure(code, department)` (tìm theo hash, không có thì tạo), `reveal_name`.
- `Usage Record`: `patient` (Link Patient), `surgeon_employee` (Link Employee). `usage.confirm` nhận
  `surgeon_employee` (phải là PTV đang làm, sai → `SURGEON_INVALID`), nối `patient`; `set_patient_code` (ca cấp cứu)
  cũng nối. `t8_options` thêm `surgeons` (kèm mã thẻ để T8 nhận khi quét).
- Patch `a167_patients`: hồ sơ Bệnh nhân cho mã trong phiếu T8 cũ, nối phiếu.
- Quyền: ma trận `DT-PATIENT` (R01/R02/R10 RW, R11 R), `MASTER_DOCTYPES` thêm `Patient`.

## Task (TDD)

1. `reprocessing/tests/test_patients.py` (FR-M9-37, .1; AC-104-2..4) → DocType, dịch vụ, quyền, patch.
2. `reprocessing/tests/test_practitioners.py` (FR-M9-36; AC-104-1) → Custom Field, T8 PTV, `t8_options`.
3. Giao diện: `public/js/patient.js` (ẩn/hiện họ tên theo cấu hình, nút xem mã/họ tên), T8 chọn/quét PTV. Bản dịch.
4. Migrate, test module liên quan, pre-commit; thử trên trình duyệt.
