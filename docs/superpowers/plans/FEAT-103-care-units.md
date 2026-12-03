# FEAT-103 — Buồng/Phòng trong cây Khoa, loại hình phẫu thuật, chuyên khoa của loại bộ [A-167]

Đầu vào: implementation-plan "Đợt A-167", AC-103-1..5; SRS FR-M9-34, FR-M9-34.1, FR-M9-35, FR-M1-03.11; A-167 P4, P5.
Người dùng chốt thêm ngày 30/11/2026: (a1) chọn phòng ở T8 không bắt buộc; (b1) R02 chỉ sửa bảng Bộ tiêu chuẩn,
phần chuyên môn KSNK của nhóm phẫu thuật giữ quyền cũ; (c1) T8 có ô loại hình phẫu thuật không bắt buộc, hiện đối
chiếu bộ tiêu chuẩn với các bộ đã quét trong cùng ca mổ.

## Thiết kế

- `Department` (HRMS, cây sẵn có) thêm Custom Field `tc_unit_type` (Department / Ward / Operating Room / Procedure
  Room / Patient Room / Other) và `tc_unit_code` (mã `KP-####`, chỉ đọc, duy nhất). Không đổi `is_group` của khoa:
  chỉ số KSNK đang lọc `is_group = 0` (indicator, periods).
- `tracecore.admin_reports.care_units`: `validate` (mặc định loại Khoa cho khoa có cha; Buồng phải nằm dưới Khoa;
  Phòng dưới Khoa hoặc Buồng; vô hiệu khi còn đơn vị con hoạt động hoặc còn gói Đã cấp tại đơn vị → chặn, liệt kê),
  `on_update` cấp mã qua `core.code_registry.next_code("KP")`, `rooms_of(department)` cho T8.
- `core.gs1` nhận `KP-####` là loại `unit`; `core.print.OBJECT_LABELS` thêm `Care Unit` (nhãn QR như kệ).
- Patch: khoa có cha mà chưa có loại → Khoa + cấp mã; gốc cây bỏ qua; mẫu nhãn `Care Unit`.
- Form Khoa (`public/js/department.js`): ô khoa cha cho chọn Khoa/Buồng, nút "Thêm buồng/phòng", nút In nhãn QR.
- `Instrument Set Type.specialty` (Link Department, lọc khoa lâm sàng), lọc danh sách theo chuyên khoa.
- `Surgical Procedure Group.standard_sets` (bảng con mới `Surgical Procedure Standard Set`: loại bộ, số lượng),
  permlevel 1: TC R02, TC R01, System Manager ghi; R02 đọc phần còn lại.
- Đề nghị cấp (M2 `issue_request`): `procedures()` trả loại hình kèm bộ tiêu chuẩn; `create_for_procedure` tạo một
  đề nghị cho mỗi bộ tiêu chuẩn.
- T8 (`usage.confirm`): `room_unit` (phòng thuộc khoa của người quét, không bắt buộc), `procedure_group` (không bắt
  buộc); trả `standard_check` (bộ tiêu chuẩn còn thiếu trong ca mổ). `Usage Record` thêm hai Link; ô `room` cũ giữ.

## Task (TDD)

1. Test `admin_reports/tests/test_care_units.py` (FR-M9-34, .1; AC-103-1, -2) → code care_units, gs1, print, fixture.
2. Test `reprocessing/tests/test_procedure_sets.py` (FR-M9-35, FR-M1-03.11; AC-103-3..5) → issue_request, usage,
   DocType con, quyền permlevel 1, trường specialty.
3. Giao diện: department.js, instrument_set_type.js (lọc chuyên khoa), station_t8.js (chọn phòng, loại hình, đối chiếu),
   tc_flow đề nghị cấp theo loại hình. Bản dịch vi.csv.
4. Patch + `bench migrate` site test; chạy module test liên quan, pre-commit.
