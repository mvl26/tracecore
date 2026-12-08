"""Từ chối nghiệp vụ của trạm/PDA: `Block` và bảng mã HTTP (FEAT-018 D3, implementation-plan §5.5).

Một nơi duy nhất quyết định mã HTTP theo loại lỗi; body RPC là ``{"ok": false, "error": block.as_dict()}``.
Thứ tự nội dung theo design.md §6: kết quả (title) → lý do (reason) → hành động (action).
"""

from dataclasses import dataclass

import frappe

from tracecore.core import error_codes

# 422: đúng cú pháp nhưng dữ liệu sai; 404: không tìm thấy; 409: xung đột trạng thái nghiệp vụ.
# 400 (sai định dạng) và 403 (thiếu quyền) không phải Block: do IdempotencyKeyError, ClientTimestampError,
# thiếu tham số và frappe.PermissionError đảm nhiệm.
HTTP_STATUS: dict[str, int] = {
	**dict.fromkeys(("SESSION_INVALID", "SESSION_EXPIRED", "SESSION_IDLE"), 401),
	**dict.fromkeys(
		(
			"CARD_INVALID",
			"COMPETENCY_REQUIRED",
			"CERTIFICATE_REQUIRED",  # FEAT-052 A-71: NS-001
			"PIN_INVALID",
			"PIN_PROOF_INVALID",
			"SESSION_STATION_MISMATCH",
			"CARD_MISMATCH",
			"APPROVER_NOT_ALLOWED",  # FEAT-032: chỉ R01 / R02 được ủy quyền duyệt ghi đè cơ số
			"COMPETENCY_NOT_ALLOWED",  # FEAT-037: chỉ R02 / R10 gán và thu hồi năng lực trạm
			"PERMISSION_DENIED",  # FEAT-009 A-40: PermissionError khi phát lại offline thành Block để ghi Sync Conflict
			"OWN_PIN_RESET",  # FR-M9-09.1: R02 không tự đặt PIN trạm cho mình trên Desk
		),
		403,
	),
	**dict.fromkeys(("PIN_LOCKED", "LOGIN_THROTTLED"), 429),
	**dict.fromkeys(
		(
			"STATION_WRONG_STEP",
			"NEXT_STATION_NOT_FOUND",  # FEAT-080 A-117: chưa có trạm cho bước kế
			"SCAN_INVALID",
			"BOM_INCOMPLETE",
			"CI_LOT_INVALID",
			"CI_LOT_EXPIRED",
			"PACK_TYPE_INVALID",
			# FEAT-027 A-19: quét sử dụng T8
			"PATIENT_CODE_REQUIRED",
			"PATIENT_CODE_UNREADABLE",  # FEAT-009 A-40 D2: mã BN mã hóa từ PDA không giải được
			"DEPARTMENT_REASON_REQUIRED",
			"PATIENT_CODE_DEADLINE",
			# FEAT-040 A-21: test hằng ngày và khóa máy
			"TEST_INVALID",
			"TEST_LOT_EXPIRED",
			"UNLOCK_INVALID",
			# FEAT-023 A-20: dỡ mẻ, chỉ thị, giải phóng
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
			"PIN_FORMAT_INVALID",
			# FEAT-037: gán năng lực trạm
			"COMPETENCY_INVALID",
			"TEMP_TOO_LONG",
			"CERTIFICATE_TYPE_INVALID",
			"STATION_INVALID",
			"EMPLOYEE_INVALID",
			# FEAT-042: xuất kho thủ công (vật tư, số lượng, lý do, lô)
			"ISSUE_ITEM_INVALID",
			"ISSUE_QTY_INVALID",
			"LOT_INVALID",
			"LOT_EXPIRED",
			# FEAT-015 A-09 (S4, S5, S7): loại bộ / phiên bản BOM / hạn lưu loại gói
			"BOM_EMPTY",
			"BOM_LINE_INVALID",
			"BOM_TOO_LARGE",
			"BOM_EFFECTIVE_DATE_INVALID",
			"SHELF_LIFE_INVALID",
			# FEAT-016 A-09 (G5, G6, G16): điều kiện cấp Set ID hàng loạt
			"SET_TYPE_BOM_INVALID",
			"DEPARTMENT_INVALID",
			"MAX_CYCLES_INVALID",
			# FEAT-016 ruling Task 4/5: thẻ/nhãn khay Set ID chỉ in qua đường server (máy in phải có địa chỉ mạng)
			"PRINTER_NOT_NETWORK",
			# FEAT-021 A-12: lô rửa T2
			"EQUIPMENT_NOT_WASHER",
			"PROGRAM_INVALID",
			"PROGRAM_TEST_ONLY",  # A-83: chương trình test không nhận gói
			# A-110: chương trình ngoài danh sách của loại bộ (mức Chặn / Ghi đè có lý do)
			"PROGRAM_NOT_FOR_SET",
			"PROGRAM_OVERRIDE_REASON_REQUIRED",
			# A-111: vật tư của chương trình xác nhận tại trạm
			"CONSUMABLES_NOT_CONFIRMED",
			"CONSUMABLE_INVALID",
			# A-112: lô vật tư chọn/quét trên dòng hết hạn, của vật tư khác, đã tắt hoặc không có
			"CONSUMABLE_LOT_INVALID",
			"CHEMICAL_LOT_INVALID",
			"CHEMICAL_LOT_EXPIRED",
			"BATCH_EMPTY",
			"DATA_INCOMPLETE",
			"CYCLE_DATA_OUT_OF_RANGE",  # A-89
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
			# FEAT-022 A-16: nạp mẻ tiệt khuẩn T5
			"EQUIPMENT_NOT_STERILIZER",
			"PACK_INCOMPATIBLE",
			"LOAD_EMPTY",
			# FEAT-020 A-35: kiểm đếm lắp ráp T3
			"LINES_NOT_COUNTED",
			"LINE_VARIANCE_REQUIRED",  # A-79
			"QTY_INVALID",
			"BRANCH_INVALID",
			"PHOTO_INVALID",
			# A-78: xuất thủ công không xác định được bệnh viện
			"ISSUE_COMPANY_AMBIGUOUS",
			# FEAT-032 A-18: ghi đè cơ số
			"EXTRA_CYCLES_INVALID",
			"VALID_UNTIL_INVALID",
			# FEAT-019 A-31: tiếp nhận T1
			"DELIVERER_NO_DEPARTMENT",
			"DELIVERER_NAME_REQUIRED",
			"RECEIPT_EMPTY",
			"CONFIRM_INCOMPLETE",
			"PHOTO_INVALID",
			# FEAT-033 A-49: thu gom đồ vải (UC-16)
			"LINEN_EMPTY",
			"LINEN_TYPE_INVALID",
			"LINEN_QTY_INVALID",
			"LINEN_TOTAL_INVALID",
			"LINEN_VARIANCE_NOTE_REQUIRED",
			# FEAT-034 A-50: lô giặt (UC-17)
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
			# #1847 A-104: định mức và thực tế của lô giặt
			"LAUNDRY_OVER_PROGRAM_LOAD",
			"LAUNDRY_ACTUAL_INVALID",
			"LAUNDRY_DEVIATION_REASON_REQUIRED",
			"LAUNDRY_USE_COMPLETE",
			# FEAT-035 A-51: cấp phát đồ vải (UC-18)
			"LINEN_ISSUE_KIND_INVALID",
			"LINEN_RECIPIENT_INVALID",
			"LINEN_SIGNATURE_INVALID",
			"PURCHASE_ITEM_INVALID",
		),
		422,
	),
	**dict.fromkeys(
		(
			"SET_NOT_FOUND",
			"ERROR_CODE_NOT_FOUND",  # FEAT-052 A-71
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
			# FEAT-024 A-39: chu trình máy chưa khớp lô/mẻ nào; agent giữ lại và gửi lại sau
			"MACHINE_CYCLE_UNMATCHED",
		),
		404,
	),
	# 423: máy rửa không Sẵn sàng (Khóa/Sửa chữa/Ngừng sử dụng), theo BA API-M2-02/03 (FEAT-021 A-12, Q21).
	"EQUIPMENT_NOT_READY": 423,
	**dict.fromkeys(
		(
			"STATUS_INVALID_FOR_STATION",
			"ACTIVE_CYCLE_EXISTS",
			"GATE_PREV_NOT_PASSED",
			"SET_TYPE_GTIN_MISSING",
			"SET_NOT_FOR_STERILIZATION",  # A-156: loại bộ quy trình Khử khuẩn ở T4
			"GTIN_BACKFILL_STALE",  # A-76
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
			# FEAT-016: series Set ID của loại bộ đã hết dải 999 999 (G2) — không cấp mã 7 số
			"SET_SERIES_EXHAUSTED",
			# FEAT-016 G10, G12: bộ đã thanh lý, lệnh in cùng loại đang chờ, thẻ quét không khớp bộ
			"SET_DISPOSED",
			"TAG_PRINT_PENDING",
			"TAG_MISMATCH",
			"STEP_ALREADY_PASSED",
			"SET_IN_OTHER_BATCH",
			"BATCH_NOT_RUNNING",
			"EQUIPMENT_MISMATCH",
			"R02_CONFIRM_REQUIRED",
			"HEAD_APPROVAL_REQUIRED",  # A-106
			# FEAT-026 A-17: cấp phát T7
			"PACK_IN_OTHER_ISSUE",
			# FEAT-027 A-19: Cycle ID không dùng được ở T8 (FR-M2-18)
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
			# FEAT-107: phiếu nhập kho vô khuẩn, nhập lại kho có checklist
			"RECEIPT_NOT_DRAFT",
			"RESTOCK_DISABLED",
			"RESTOCK_PACK_USED",
			"RESTOCK_PACK_RECALLED",
			"RESTOCK_CHECKLIST_FAILED",
			# FEAT-022 A-16
			"PACK_IN_OTHER_LOAD",
			"PACK_NOT_LOADABLE",
			"LOAD_CAPACITY_EXCEEDED",
			"LOAD_NOT_OPEN",
			"LOAD_ALREADY_RELEASED",
			"DAILY_TEST_REQUIRED",
			"EQUIPMENT_INSPECTION_EXPIRED",
			# FEAT-039 A-43 M5: quá hạn hiệu chuẩn chặn tạo mẻ/lô, R02 mở khóa tạm được
			"EQUIPMENT_CALIBRATION_EXPIRED",
			"UNLOCK_NOT_ALLOWED",
			# A-22: máy tiệt khuẩn còn mẻ chưa xong chu trình
			"EQUIPMENT_BUSY",
			# A-84: lần chạy test hằng ngày
			"EQUIPMENT_TESTING",
			"DAILY_TEST_RUN_OPEN",
			"DAILY_TEST_RUN_NOT_ENDED",
			# FEAT-023 A-20: giải phóng mẻ và BI
			"LOAD_NOT_RELEASABLE",
			"BI_NOT_PENDING",
			# FEAT-032 A-18: vượt cơ số và ghi đè
			"SET_END_OF_LIFE",
			"PAR_NOT_EXCEEDED",
			"OVERRIDE_PENDING",
			"OVERRIDE_NOT_PENDING",
			# FEAT-020 A-35: thiếu chưa R02 xác nhận, bản nháp đã đóng
			"SHORTAGE_UNCONFIRMED",
			"NO_SHORTAGE",
			"ASSEMBLY_CLOSED",
			# FEAT-019 A-31: phiếu đã đóng, bộ chưa xác nhận lúc ghi sổ, cưỡng bức không áp dụng cho trạng thái này
			"RECEIPT_CLOSED",
			"ITEM_NOT_CONFIRMED",
			"FORCE_NOT_ALLOWED",
			# FEAT-037: năng lực đã có / đã thu hồi
			"COMPETENCY_EXISTS",
			"COMPETENCY_NOT_ACTIVE",
			# FEAT-042: tồn không đủ để xuất thủ công
			"STOCK_INSUFFICIENT",
			# FEAT-034: lô giặt đã hoàn tất, không hoàn tất lại
			"LAUNDRY_NOT_RUNNING",
			"PURCHASE_NOT_NEEDED",
			# FEAT-009 A-40: mã offline ngoài dải của trạm/ngày hoặc đã dùng; hết số trong series dải của ngày
			"CODE_RANGE_INVALID",
			"CODE_RANGE_EXHAUSTED",
			# FEAT-046 A-53 i: tính lại giá thành chỉ với phiên bản giá đã duyệt
			"RATE_VERSION_NOT_APPROVED",
			# A-100, A-101: nhãn ra PDF cần máy in hoạt động ở trạm, job sẵn sàng và công cụ sinh PDF
			"NO_PRINTER_AT_STATION",
			"NO_PRINTER_FOR_METHOD",
			"LABEL_NOT_QUEUED",
			"LABEL_PDF_FAILED",
			# A-102: gói của khoa khác khoa nhận cần xác nhận kèm lý do
			"PACK_DEPT_MISMATCH",
			# A-112 D10, D11: lô rửa / mẻ đã có bộ, gói đi tiếp, đã Không đạt, đã hủy, hoặc còn phiếu xuất Nháp
			"RUN_CANCEL_BLOCKED",
		),
		409,
	),
	# FEAT-046 A-53 i: tính lại giá thành cần ghi chú và mẻ/lô có thật
	"NOTE_REQUIRED": 422,
	# FEAT-008 A-55 D4: số đo môi trường sai (khu chưa theo dõi dùng mặc định 409)
	"ENV_READING_INVALID": 422,
	"COST_SOURCE_NOT_FOUND": 404,
	# FEAT-013 A-56 D7: phản hồi/báo lỗi từ trạm
	"FEEDBACK_INVALID": 422,
	"SCREENSHOT_INVALID": 422,
	"FEEDBACK_RATE_LIMIT": 429,
	# FEAT-047 A-60: thu gom chất thải
	"WASTE_EMPTY": 422,
	"WASTE_TYPE_INVALID": 422,
	"WASTE_QTY_INVALID": 422,
	"WASTE_TOTAL_INVALID": 422,
	"WASTE_WEIGHT_UNCONFIRMED": 422,
	"WASTE_NOTE_REQUIRED": 422,
	"WASTE_GIVER_INVALID": 403,
	"WASTE_NOT_HELD": 409,
	# FEAT-060 (ADR-015): phiếu giám sát — mẫu chưa duyệt/hết hiệu lực, tự đánh giá mình, mục chưa chấm, NC
	"AUDIT_TEMPLATE_NOT_APPROVED": 409,
	"AUDIT_SELF_OBSERVATION": 422,
	"AUDIT_ANSWER_MISSING": 422,
	"AUDIT_FAIL_NOTE_REQUIRED": 422,
	"AUDIT_ITEM_UNKNOWN": 422,
	"AUDIT_NC_NOT_SUGGESTED": 409,
	"AUDIT_NOT_ALLOWED": 403,
	# FEAT-071 A-137: báo phơi nhiễm, xử trí, mốc theo dõi
	"EXPOSURE_TIME_INVALID": 422,
	"EXPOSURE_NO_EMPLOYEE": 422,
	"EXPOSURE_HANDLING_INCOMPLETE": 422,
	"EXPOSURE_STEP_INVALID": 422,
	"EXPOSURE_NOT_ALLOWED": 403,
	"EXPOSURE_STATUS_INVALID": 409,
	# FEAT-061: vệ sinh tay theo cơ hội — cơ hội sai mẫu/thời điểm, phiếu chưa có cơ hội, ghi vào phiếu đã ghi sổ
	"AUDIT_OPPORTUNITY_INVALID": 422,
	"AUDIT_NO_OPPORTUNITY": 422,
	"AUDIT_SESSION_POSTED": 409,
	# A-177: đồ vải RFID — phiên quét, thẻ, món
	"RFID_EPC_INVALID": 422,
	"RFID_TYPE_NOT_TRACKED": 422,
	"RFID_EMPTY": 422,
	"RFID_TAGS_MISSED": 422,
	"RFID_DEPARTMENT_REQUIRED": 422,
	"RFID_SESSION_NOT_FOUND": 404,
	"RFID_ITEM_NOT_FOUND": 404,
	"RFID_SESSION_CLOSED": 409,
	"RFID_EPC_IN_USE": 409,
	"RFID_ITEM_RETIRED": 409,
	"LINEN_RFID_CANCEL_BLOCKED": 409,
	# FEAT-062 (A-141): mẫu số ngày, đợt thiết bị, phiếu gói dự phòng gắn đợt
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
	# FEAT-063 (A-144): ca NKBV, kỳ báo cáo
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
	# FEAT-064 (A-147): giám sát NKVM, xuất báo cáo theo hồ sơ ánh xạ cột
	"SSI_VALUE_INVALID": 422,
	"SSI_DATE_INVALID": 422,
	"SSI_GROUP_NOT_MONITORED": 422,
	"SSI_WINDOW_OPEN": 409,
	"HAI_CASE_SURGERY_INVALID": 422,
	"EXPORT_COLUMN_FORBIDDEN": 422,
}
DEFAULT_HTTP_STATUS = 409
# Tên danh mục của các mã này quá chung ("Sai thứ tự trạm"): màn trạm hiện tiêu đề cụ thể của từ chối, vẫn kèm mã nhỏ
TITLE_OVER_CATALOG_NAME = frozenset({"QT-001"})


@dataclass
class Block:
	"""Một từ chối nghiệp vụ: mã máy đọc được + ba câu cho người dùng (đã qua ``_()`` khi dựng)."""

	code: str
	title: str
	reason: str
	action: str
	items: list | None = None
	redo_step: str | None = None
	# FEAT-052 A-71: mã danh mục khi không suy được từ `code`, và đối tượng liên quan (mã máy, lô, gói...)
	error_code: str | None = None
	object_type: str | None = None
	object_name: str | None = None
	object_label: str | None = None

	@property
	def http_status(self) -> int:
		return HTTP_STATUS.get(self.code, DEFAULT_HTTP_STATUS)

	def as_dict(self) -> dict:
		data = {
			"code": self.code,
			"title": self.title,
			"reason": self.reason,
			"action": self.action,
			"http_status": self.http_status,
			"items": self.items,
			"redo_step": self.redo_step,
		}
		catalog = error_codes.catalog_of(self.code, self.error_code)
		if catalog:
			data.update(
				catalog, object_name=self.object_name, object_label=self.object_label or self.object_name
			)
			if catalog["error_code"] in TITLE_OVER_CATALOG_NAME:
				data["error_name"] = self.title
		return {key: value for key, value in data.items() if value is not None}


class BlockedError(frappe.ValidationError):
	"""Ngoại lệ mang `Block` để tầng RPC đổi thành body lỗi + mã HTTP; `str(error)` là lý do."""

	def __init__(self, block: Block):
		super().__init__(block.reason)
		self.block = block
		self.http_status_code = block.http_status
