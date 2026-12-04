import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.core import errors
from tracecore.core.errors import Block, BlockedError


class TestErrors(FrappeTestCase):
	def test_block_http_status_from_code(self):
		self.assertEqual(Block("SET_NOT_FOUND", "t", "r", "a").http_status, 404)
		self.assertEqual(Block("CI_LOT_INVALID", "t", "r", "a").http_status, 422)
		self.assertEqual(Block("GATE_PREV_NOT_PASSED", "t", "r", "a").http_status, 409)
		# mã không có trong bảng: xung đột trạng thái nghiệp vụ
		self.assertEqual(Block("X", "t", "r", "a").http_status, 409)
		error = BlockedError(Block("PACK_NOT_FOUND", "t", "r", "a"))
		self.assertEqual(error.http_status_code, 404)

	def test_http_status_table_matches_decision_d3(self):
		expected = {
			401: ("SESSION_INVALID", "SESSION_EXPIRED", "SESSION_IDLE"),
			403: (
				"SESSION_STATION_MISMATCH",
				"CARD_INVALID",
				"COMPETENCY_REQUIRED",
				"CERTIFICATE_REQUIRED",
				"PIN_INVALID",
				"PIN_PROOF_INVALID",
				"CARD_MISMATCH",
				"APPROVER_NOT_ALLOWED",
				"PERMISSION_DENIED",
				"OWN_PIN_RESET",
				"COMPETENCY_NOT_ALLOWED",
			),
			429: ("PIN_LOCKED", "LOGIN_THROTTLED"),
			422: (
				"PIN_FORMAT_INVALID",
				"STATION_WRONG_STEP",
				"SCAN_INVALID",
				"BOM_INCOMPLETE",
				"CI_LOT_INVALID",
				"CI_LOT_EXPIRED",
				"PACK_TYPE_INVALID",
				"PATIENT_CODE_REQUIRED",
				"PATIENT_CODE_UNREADABLE",
				"DEPARTMENT_REASON_REQUIRED",
				"PATIENT_CODE_DEADLINE",
				"TEST_INVALID",
				"TEST_LOT_EXPIRED",
				"NEXT_STATION_NOT_FOUND",
				"UNLOCK_INVALID",
				"INDICATOR_INVALID",
				"REASON_REQUIRED",
				"MAINT_ACTION_REQUIRED",
				"MAINT_OIL_LOT_REQUIRED",
				"ROLL_NOT_LABEL",
				"LABEL_RENDER_FAILED",
				"PROGRAM_MODEL_MISMATCH",
				"PROGRAM_COPY_INVALID",
				"COUNT_OUT_OF_RANGE",
				"COUNTER_INIT_INVALID",
				"ETCHING_INVALID",
				"IMPORT_ROWS_INVALID",
				"IMPORT_FILE_INVALID",
				"COMPETENCY_INVALID",
				"TEMP_TOO_LONG",
				"CERTIFICATE_TYPE_INVALID",
				"STATION_INVALID",
				"EMPLOYEE_INVALID",
				"ISSUE_ITEM_INVALID",
				"ISSUE_QTY_INVALID",
				"LOT_INVALID",
				"LOT_EXPIRED",
				"BOM_EMPTY",
				"BOM_LINE_INVALID",
				"BOM_TOO_LARGE",
				"BOM_EFFECTIVE_DATE_INVALID",
				"SHELF_LIFE_INVALID",
				"SET_TYPE_BOM_INVALID",
				"DEPARTMENT_INVALID",
				"MAX_CYCLES_INVALID",
				"PRINTER_NOT_NETWORK",
				"EQUIPMENT_NOT_WASHER",
				"PROGRAM_INVALID",
				"CHEMICAL_LOT_INVALID",
				"CHEMICAL_LOT_EXPIRED",
				"BATCH_EMPTY",
				"DATA_INCOMPLETE",
				"RESULT_INVALID",
				# A-77: chỉ thị rửa
				"INDICATOR_REQUIRED",
				"INDICATOR_LOT_MISSING",
				"INDICATOR_LOT_INVALID",
				"INDICATOR_EXPIRED",
				"INDICATOR_PHOTO_MISSING",
				# FEAT-026 A-17: cấp phát T7
				"RECIPIENT_INVALID",
				"SIGNATURE_INVALID",
				"EQUIPMENT_NOT_STERILIZER",
				"PACK_INCOMPATIBLE",
				"LOAD_EMPTY",
				"EXTRA_CYCLES_INVALID",
				"VALID_UNTIL_INVALID",
				"LINES_NOT_COUNTED",
				"LINE_VARIANCE_REQUIRED",
				"PROGRAM_TEST_ONLY",  # A-83
				"PROGRAM_NOT_FOR_SET",  # A-110
				"PROGRAM_OVERRIDE_REASON_REQUIRED",  # A-110
				"CONSUMABLES_NOT_CONFIRMED",  # A-111
				"CONSUMABLE_INVALID",  # A-111
				"CONSUMABLE_LOT_INVALID",  # A-112
				"CYCLE_DATA_OUT_OF_RANGE",  # A-89
				"ISSUE_COMPANY_AMBIGUOUS",
				"QTY_INVALID",
				"BRANCH_INVALID",
				"PHOTO_INVALID",
				# FEAT-019 A-31: tiếp nhận T1
				"DELIVERER_NO_DEPARTMENT",
				"DELIVERER_NAME_REQUIRED",
				"RECEIPT_EMPTY",
				"CONFIRM_INCOMPLETE",
				"PHOTO_INVALID",
				"LINEN_EMPTY",
				"LINEN_TYPE_INVALID",
				"LINEN_QTY_INVALID",
				"LINEN_TOTAL_INVALID",
				"LINEN_VARIANCE_NOTE_REQUIRED",
				"LAUNDRY_WEIGHT_INVALID",
				"LAUNDRY_MIXED",
				"LAUNDRY_EQUIPMENT_INVALID",
				"LAUNDRY_OVER_CAPACITY",
				"LAUNDRY_PROGRAM_INVALID",
				"LAUNDRY_TEMP_TOO_LOW",
				"LAUNDRY_CHEMICAL_INVALID",
				"LAUNDRY_VENDOR_REQUIRED",
				"LAUNDRY_REDO_INVALID",
				"LAUNDRY_RESULT_REQUIRED",
				"LAUNDRY_DRY_INVALID",
				"LAUNDRY_OVER_PROGRAM_LOAD",
				"LAUNDRY_ACTUAL_INVALID",
				"LAUNDRY_DEVIATION_REASON_REQUIRED",
				"LAUNDRY_USE_COMPLETE",
				"LINEN_ISSUE_KIND_INVALID",
				"LINEN_RECIPIENT_INVALID",
				"LINEN_SIGNATURE_INVALID",
				"PURCHASE_ITEM_INVALID",
			),
			404: (
				"SET_NOT_FOUND",
				"ERROR_CODE_NOT_FOUND",
				"PACK_NOT_FOUND",
				"ROLL_NOT_FOUND",
				"EQUIPMENT_NOT_FOUND",
				"CODE_NOT_FOUND",
				"INSTRUMENT_NOT_FOUND",
				"SET_TYPE_NOT_FOUND",
				"BOM_VERSION_NOT_FOUND",
				"WASH_BATCH_NOT_FOUND",
				"LOCATION_NOT_FOUND",
				"ISSUE_NOT_FOUND",
				"DEPARTMENT_NOT_FOUND",
				"LOAD_NOT_FOUND",
				"OVERRIDE_NOT_FOUND",
				"USAGE_NOT_FOUND",
				"ASSEMBLY_NOT_FOUND",
				"RECEIPT_NOT_FOUND",
				"DELIVERER_NOT_FOUND",
				"LAUNDRY_NOT_FOUND",
				"MACHINE_CYCLE_UNMATCHED",
			),
			423: ("EQUIPMENT_NOT_READY",),
			409: (
				"EQUIPMENT_TESTING",
				"DAILY_TEST_RUN_OPEN",
				"DAILY_TEST_RUN_NOT_ENDED",
				"STATUS_INVALID_FOR_STATION",
				"ACTIVE_CYCLE_EXISTS",
				"GATE_PREV_NOT_PASSED",
				"SET_TYPE_GTIN_MISSING",
				"SET_NOT_FOR_STERILIZATION",
				"GTIN_BACKFILL_STALE",
				"GTIN_NOT_LOCKED",
				"GTIN_RANGE_EXHAUSTED",
				"GS1_PREFIX_NOT_DECLARED",
				"PAR_EXCEEDED",
				"MAINT_OVERDUE",
				"REPRINT_WINDOW_EXPIRED",
				"PACK_NOT_VOIDABLE",
				"PACK_NOT_RELEASED",
				"PACK_EXPIRED",
				"PACK_NOT_IN_STOCK",
				"PACK_ALREADY_ON_LOCATION",
				"LOCATION_INACTIVE",
				"ROLL_PRINTER_AMBIGUOUS",
				"STATION_INACTIVE",
				"EQUIPMENT_NOT_RETIRABLE",
				"EQUIPMENT_RETIRED",
				"PROGRAM_CODE_EXISTS",
				"CODE_DISABLED",
				"INSTRUMENT_RETIRED",
				"INSTRUMENT_IN_BOM",
				"FEATURE_DISABLED",
				"GIAI_ALREADY_ASSIGNED",
				"GIAI_NOT_ASSIGNED",
				"GS1_PREFIX_NOT_CONFIGURED",
				"COMPANY_NOT_CONFIGURED",
				"BOM_VERSION_CONFLICT",
				"SET_TYPE_CODE_EXISTS",
				"SET_SERIES_EXHAUSTED",
				"SET_DISPOSED",
				"TAG_PRINT_PENDING",
				"TAG_MISMATCH",
				"STEP_ALREADY_PASSED",
				"SET_IN_OTHER_BATCH",
				"BATCH_NOT_RUNNING",
				"EQUIPMENT_MISMATCH",
				"R02_CONFIRM_REQUIRED",
				"HEAD_APPROVAL_REQUIRED",
				# FEAT-026 A-17: cấp phát T7
				"PACK_IN_OTHER_ISSUE",
				"PACK_NOT_ISSUED",
				"PACK_USED",
				"PACK_RECALLED",
				"PACK_VOID",
				"SET_END_OF_LIFE",
				"PATIENT_CODE_ALREADY_SET",
				"FEFO_NOTE_REQUIRED",
				"RECIPIENT_DEPT_MISMATCH",
				"ISSUE_NOT_DRAFT",
				"ISSUE_EMPTY",
				"ISSUE_NOT_SIGNED",
				"PAR_APPROVAL_REQUIRED",
				# FEAT-107
				"RECEIPT_NOT_DRAFT",
				"RESTOCK_DISABLED",
				"RESTOCK_PACK_USED",
				"RESTOCK_PACK_RECALLED",
				"RESTOCK_CHECKLIST_FAILED",
				"PACK_IN_OTHER_LOAD",
				"PACK_NOT_LOADABLE",
				"LOAD_CAPACITY_EXCEEDED",
				"LOAD_NOT_OPEN",
				"LOAD_ALREADY_RELEASED",
				"DAILY_TEST_REQUIRED",
				"EQUIPMENT_INSPECTION_EXPIRED",
				"EQUIPMENT_CALIBRATION_EXPIRED",
				"UNLOCK_NOT_ALLOWED",
				"EQUIPMENT_BUSY",
				"LOAD_NOT_RELEASABLE",
				"BI_NOT_PENDING",
				"SET_END_OF_LIFE",
				"PAR_NOT_EXCEEDED",
				"OVERRIDE_PENDING",
				"OVERRIDE_NOT_PENDING",
				"SHORTAGE_UNCONFIRMED",
				"NO_SHORTAGE",
				"ASSEMBLY_CLOSED",
				"RECEIPT_CLOSED",
				"ITEM_NOT_CONFIRMED",
				"FORCE_NOT_ALLOWED",
				"COMPETENCY_EXISTS",
				"COMPETENCY_NOT_ACTIVE",
				"STOCK_INSUFFICIENT",
				"LAUNDRY_NOT_RUNNING",
				"PURCHASE_NOT_NEEDED",
				"CODE_RANGE_INVALID",
				"CODE_RANGE_EXHAUSTED",
				# FEAT-046 A-53 i
				"RATE_VERSION_NOT_APPROVED",
				# A-100: Lưu PDF nhãn cần máy in hoạt động ở trạm
				"NO_PRINTER_AT_STATION",
				"NO_PRINTER_FOR_METHOD",
				"LABEL_NOT_QUEUED",
				"LABEL_PDF_FAILED",
				"PACK_DEPT_MISMATCH",
				"RUN_CANCEL_BLOCKED",  # A-112
			),
		}
		table = {code: status for status, codes in expected.items() for code in codes}
		# FEAT-046 A-53 i: tính lại giá thành
		table.update({"NOTE_REQUIRED": 422, "COST_SOURCE_NOT_FOUND": 404})
		# FEAT-008 A-55 D4
		table["ENV_READING_INVALID"] = 422
		# FEAT-013 A-56 D7: phản hồi/báo lỗi từ trạm
		table.update({"FEEDBACK_INVALID": 422, "SCREENSHOT_INVALID": 422, "FEEDBACK_RATE_LIMIT": 429})
		# FEAT-047 A-60: thu gom chất thải
		table.update(
			{
				"WASTE_EMPTY": 422,
				"WASTE_TYPE_INVALID": 422,
				"WASTE_QTY_INVALID": 422,
				"WASTE_TOTAL_INVALID": 422,
				"WASTE_WEIGHT_UNCONFIRMED": 422,
				"WASTE_NOTE_REQUIRED": 422,
				"WASTE_GIVER_INVALID": 403,
				"WASTE_NOT_HELD": 409,
			}
		)
		# FEAT-060 A-134: engine phiếu giám sát
		table.update(
			{
				"AUDIT_TEMPLATE_NOT_APPROVED": 409,
				"AUDIT_SELF_OBSERVATION": 422,
				"AUDIT_ANSWER_MISSING": 422,
				"AUDIT_FAIL_NOTE_REQUIRED": 422,
				"AUDIT_ITEM_UNKNOWN": 422,
				"AUDIT_NC_NOT_SUGGESTED": 409,
				"AUDIT_NOT_ALLOWED": 403,
			}
		)
		# FEAT-071 A-137: phơi nhiễm nghề nghiệp
		table.update(
			{
				"EXPOSURE_TIME_INVALID": 422,
				"EXPOSURE_NO_EMPLOYEE": 422,
				"EXPOSURE_HANDLING_INCOMPLETE": 422,
				"EXPOSURE_STEP_INVALID": 422,
				"EXPOSURE_NOT_ALLOWED": 403,
				"EXPOSURE_STATUS_INVALID": 409,
			}
		)
		# FEAT-061: vệ sinh tay theo cơ hội
		table.update(
			{"AUDIT_OPPORTUNITY_INVALID": 422, "AUDIT_NO_OPPORTUNITY": 422, "AUDIT_SESSION_POSTED": 409}
		)
		# FEAT-062 (A-141): mẫu số ngày, đợt thiết bị, gói dự phòng
		table.update(
			{
				"CENSUS_DUPLICATE": 409,
				"CENSUS_COUNT_INVALID": 422,
				"CENSUS_DATE_INVALID": 422,
				"CENSUS_PERIOD_LOCKED": 409,
				"DEVICE_EPISODE_DATE_INVALID": 422,
				"DEVICE_EPISODE_OPEN": 409,
				"DEVICE_EPISODE_CLOSED": 409,
				"DEVICE_EPISODE_TYPE_INVALID": 422,
				"HAI_NOT_ALLOWED": 403,
				"AUDIT_EPISODE_REQUIRED": 422,
				"AUDIT_EPISODE_INVALID": 422,
			}
		)
		# FEAT-063 (A-144): ca NKBV, kỳ báo cáo
		table.update(
			{
				"HAI_CASE_DEFINITION_MISSING": 422,
				"HAI_CASE_DATE_INVALID": 422,
				"HAI_CASE_EPISODE_INVALID": 422,
				"HAI_CASE_ISOLATE_INVALID": 422,
				"HAI_CASE_NOT_ALLOWED": 403,
				"HAI_CASE_DECISION_REQUIRED": 422,
				"HAI_CASE_REASON_REQUIRED": 422,
				"HAI_CASE_EXCEPTION_REQUIRED": 422,
				"HAI_PERIOD_LOCKED": 409,
				"HAI_PERIOD_INVALID": 422,
			}
		)
		# FEAT-064 (A-147)
		table.update(
			{
				"SSI_VALUE_INVALID": 422,
				"SSI_DATE_INVALID": 422,
				"SSI_GROUP_NOT_MONITORED": 422,
				"SSI_WINDOW_OPEN": 409,
				"HAI_CASE_SURGERY_INVALID": 422,
				"EXPORT_COLUMN_FORBIDDEN": 422,
			}
		)
		self.assertEqual(errors.HTTP_STATUS, table)

	def test_http_status_instrument_not_found(self):
		# FEAT-014 A-06 I12: v1.instrument.get_image với mã dụng cụ không có
		self.assertEqual(errors.HTTP_STATUS["INSTRUMENT_NOT_FOUND"], 404)
		self.assertEqual(Block("INSTRUMENT_NOT_FOUND", "t", "r", "a").http_status, 404)

	def test_http_status_feat015_codes(self):
		# FEAT-015 A-09 (S4, S5, S7, S11, S13): mã mới của loại bộ / phiên bản BOM, cùng bảng ADR-003
		for code, status in {
			"SET_TYPE_NOT_FOUND": 404,
			"BOM_VERSION_NOT_FOUND": 404,
			"BOM_EMPTY": 422,
			"BOM_LINE_INVALID": 422,
			"BOM_TOO_LARGE": 422,
			"BOM_EFFECTIVE_DATE_INVALID": 422,
			"SHELF_LIFE_INVALID": 422,
			"BOM_VERSION_CONFLICT": 409,
			"SET_TYPE_CODE_EXISTS": 409,
		}.items():
			self.assertEqual(Block(code, "t", "r", "a").http_status, status, msg=code)

	def test_http_status_new_codes(self):
		# FEAT-016 G16 (A-09): cấp Set ID hàng loạt; SET_SERIES_EXHAUSTED: hết dải 999 999 giữa lô (review Task 1)
		for code, status in {
			"SET_TYPE_BOM_INVALID": 422,
			"DEPARTMENT_INVALID": 422,
			"MAX_CYCLES_INVALID": 422,
			"SET_SERIES_EXHAUSTED": 409,
			# Task 4/5: in thẻ/nhãn khay, quét kiểm tra; thẻ Set ID chỉ in qua đường server (ruling Task 4)
			"SET_DISPOSED": 409,
			"TAG_PRINT_PENDING": 409,
			"TAG_MISMATCH": 409,
			"PRINTER_NOT_NETWORK": 422,
			"GS1_PREFIX_NOT_CONFIGURED": 409,
		}.items():
			self.assertEqual(errors.HTTP_STATUS.get(code), status, msg=code)
			self.assertEqual(BlockedError(Block(code, "t", "r", "a")).http_status_code, status, msg=code)

	def test_http_status_wash_codes(self):
		# FEAT-021 A-12: lô rửa T2; máy Khóa/Sửa chữa trả 423 theo BA API-M2-02/03
		self.assertEqual(Block("EQUIPMENT_NOT_READY", "t", "r", "a").http_status, 423)
		self.assertEqual(Block("WASH_BATCH_NOT_FOUND", "t", "r", "a").http_status, 404)
		self.assertEqual(Block("BATCH_EMPTY", "t", "r", "a").http_status, 422)
		self.assertEqual(Block("SET_IN_OTHER_BATCH", "t", "r", "a").http_status, 409)
		self.assertEqual(BlockedError(Block("EQUIPMENT_NOT_READY", "t", "r", "a")).http_status_code, 423)

	def test_http_status_load_codes(self):
		# FEAT-022 A-16 Q14: nạp mẻ tiệt khuẩn T5
		expected = {
			"EQUIPMENT_NOT_STERILIZER": 422,
			"PACK_INCOMPATIBLE": 422,
			"LOAD_EMPTY": 422,
			"LOAD_NOT_FOUND": 404,
			"PACK_IN_OTHER_LOAD": 409,
			"PACK_NOT_LOADABLE": 409,
			"LOAD_CAPACITY_EXCEEDED": 409,
			"LOAD_NOT_OPEN": 409,
			"LOAD_ALREADY_RELEASED": 409,
			"CARD_MISMATCH": 403,
		}
		for code, status in expected.items():
			self.assertEqual(Block(code, "t", "r", "a").http_status, status, msg=code)

	def test_http_status_feedback_codes(self):
		# FEAT-013 A-56 D7: phản hồi/báo lỗi từ trạm
		expected = {"FEEDBACK_INVALID": 422, "SCREENSHOT_INVALID": 422, "FEEDBACK_RATE_LIMIT": 429}
		for code, status in expected.items():
			self.assertEqual(Block(code, "t", "r", "a").http_status, status, msg=code)

	def test_block_as_dict(self):
		self.assertEqual(
			Block("X", "t", "r", "a").as_dict(),
			{"code": "X", "title": "t", "reason": "r", "action": "a", "http_status": 409},
		)

	def test_block_as_dict_keeps_optional_keys_when_set(self):
		block = Block("BOM_INCOMPLETE", "t", "r", "a", items=[{"instrument": "KC-1"}], redo_step="T3")
		# A-71 thêm khóa danh mục; khóa cũ giữ nguyên
		self.assertLessEqual(
			{
				"code": "BOM_INCOMPLETE",
				"title": "t",
				"reason": "r",
				"action": "a",
				"http_status": 422,
				"items": [{"instrument": "KC-1"}],
				"redo_step": "T3",
			}.items(),
			block.as_dict().items(),
		)
		# danh sách rỗng vẫn là giá trị (khác None)
		self.assertEqual(Block("X", "t", "r", "a", items=[]).as_dict()["items"], [])

	def test_blocked_error_carries_block(self):
		block = Block("SET_NOT_FOUND", "Set not found", "Set X does not exist.", "Rescan the tag.")
		error = BlockedError(block)
		self.assertIsInstance(error, frappe.ValidationError)
		self.assertIs(error.block, block)
		# traceback lạc vẫn đọc được: str(error) là lý do
		self.assertEqual(str(error), "Set X does not exist.")
		with self.assertRaises(BlockedError) as caught:
			raise error
		self.assertEqual(caught.exception.http_status_code, 404)
