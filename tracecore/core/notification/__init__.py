"""Trung tâm thông báo đa kênh (FEAT-010, FR-M9-10, FR-M9-10.1, UC-38, ADR-014).

``emit(event_code, doc, subject, …)`` là cửa duy nhất để báo một sự kiện nghiệp vụ. Người nhận = người gắn với sự
kiện do nơi gọi truyền (``users``) + người nhận bổ sung R10 cấu hình ở `Notification Rule` (vai trò, người dùng,
khoa của chứng từ). Mỗi người nhận có một dòng `Notification Delivery` trên mỗi kênh:

- In App: dòng hộp thư (Sent → Read), kèm một dòng chuông Desk (`Notification Log` của Frappe) và realtime;
- Email: `frappe.sendmail` (Email Queue); SMS: adapter `sms.send` (tắt sẵn). Lỗi thì giữ in-app, `retry_failed` thử lại
  tối đa 3 lần rồi báo R10;
- thông báo khẩn chưa đọc quá ``escalate_after_min`` (mặc định 15) phút → `escalate_unread` gửi email/SMS cho R01.
"""

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime, now_datetime

from tracecore.core import audit, zones
from tracecore.core.notification import sms

IN_APP, EMAIL, SMS = "In App", "Email", "SMS"
MAX_ATTEMPTS = 3
DEFAULT_ESCALATE_MIN = 15
MISSING_RULE_EVENT = "NOTIFICATION_RULE_MISSING"
DELIVERY_FAILED_EVENT = "NOTIFICATION_DELIVERY_FAILED"
FALLBACK_ROLE = "TC R02"
ADMIN_ROLE = "TC R10"
ESCALATION_ROLE = "TC R01"
INBOX_LIMIT = 200

# Loại sự kiện có sẵn: mã → (mô tả, mức khẩn, kênh email, kênh PDA, vai trò mặc định). Vai trò mặc định chỉ dùng cho
# sự kiện hệ thống không có người gắn kèm; còn lại người nhận theo nghiệp vụ do nơi gọi truyền.
EVENTS = {
	"RECALL_ORDER": ("Recall order", "Urgent", 1, 1, ()),
	"INCIDENT": ("Incident or non-conformance", "Normal", 0, 0, ()),
	"INCIDENT_OVERDUE": ("Overdue CAPA action", "Normal", 0, 0, ()),
	"SET_DISPOSAL_REQUESTED": ("Set disposal requested", "Normal", 0, 0, ()),
	"SET_DISPOSAL_DECIDED": ("Set disposal decided", "Normal", 0, 0, ()),
	"LOANER_OVERDUE": ("Loaner set overdue", "Normal", 0, 0, ()),
	"GTIN_RANGE_LOW": ("GS1 item references running low", "Normal", 0, 0, (ADMIN_ROLE,)),  # A-76
	"PAR_OVERRIDE_REQUESTED": ("Par override requested", "Normal", 0, 0, ()),
	"PAR_OVERRIDE_REPORT": ("Monthly par override report", "Normal", 0, 0, ()),
	"EQUIPMENT_LOCKED": ("Equipment locked for expired inspection or calibration", "Normal", 0, 0, ()),
	"MAINTENANCE_DUE": ("Equipment maintenance due", "Normal", 0, 0, ()),
	# FEAT-036: R02 nhận thêm theo Rule; nhân viên liên quan do nơi gọi truyền
	"CERTIFICATE_EXPIRING": ("Certificate expiring", "Normal", 0, 0, (FALLBACK_ROLE,)),
	"CERTIFICATE_EXPIRED": ("Certificate expired", "Normal", 0, 0, (FALLBACK_ROLE,)),
	"HEALTH_RECORD_EXPIRING": ("Health check or vaccination expiring", "Normal", 0, 0, (FALLBACK_ROLE,)),
	# FEAT-037: năng lực trạm bị tạm dừng vì chứng chỉ bắt buộc hết hạn
	"COMPETENCY_SUSPENDED": ("Station competency suspended", "Normal", 0, 0, (FALLBACK_ROLE,)),
	# FEAT-042: tiêu hao tự động thiếu tồn / không có định mức / lỗi; người nhận mặc định là kế toán vật tư (R09)
	"CONSUMPTION_SHORT": ("Consumption exceeds stock", "Normal", 0, 0, ("TC R09",)),
	"CONSUMPTION_NO_NORM": ("Consumption norm missing", "Normal", 0, 0, ("TC R09",)),
	"CONSUMPTION_FAILED": ("Automatic consumption failed", "Urgent", 0, 0, ("TC R09",)),
	# FEAT-035: đồ vải chênh lệch thu - trả - hủy trong tháng > 5 % hoặc tồn khoa dưới tối thiểu
	"LINEN_VARIANCE": ("Linen reconciliation variance", "Normal", 0, 0, (FALLBACK_ROLE,)),
	# FEAT-126 (A-177, FR-M3-15): đồ vải RFID nghi thất lạc, một thông báo gộp mỗi khoa mỗi ngày
	"LINEN_RFID_MISSING": ("Linen suspected missing (RFID)", "Normal", 0, 0, (FALLBACK_ROLE,)),
	# FEAT-043: tồn dưới tối thiểu và lô sắp hết hạn; email cho kế toán vật tư (R09)
	"STOCK_BELOW_MIN": ("Stock below minimum", "Normal", 1, 1, ("TC R09",)),  # T6: cả PDA (FR-M9-10.2)
	# FEAT-105 (FR-M6-10): tồn vượt tồn tối đa của kho; email + cờ PDA cho R09
	"STOCK_ABOVE_MAX": ("Stock above maximum", "Normal", 1, 1, ("TC R09",)),
	# FEAT-105 T3 (FR-M8-05): kho vô khuẩn thiếu/dư so với cơ số min/max của loại bộ; R02, R06, email + PDA
	"STERILE_STOCK_SHORTAGE": ("Sterile stock below minimum", "Normal", 1, 1, (FALLBACK_ROLE, "TC R06")),
	"STERILE_STOCK_EXCESS": ("Sterile stock above maximum", "Normal", 1, 1, (FALLBACK_ROLE, "TC R06")),
	# FEAT-105 T6 (FR-M8-03, AC-105-3): bộ sắp hết cơ số chu trình; chuông PDA của R02, email do R10 bật ở Rule
	"SET_PAR_NEAR_LIMIT": ("Set close to its cycle limit", "Normal", 0, 1, (FALLBACK_ROLE,)),
	"BATCH_EXPIRING": ("Batch expiring soon", "Normal", 1, 0, ("TC R09",)),
	# FEAT-046: Cost Sheet thiếu đơn giá (FR-M7-05.2), kế toán vật tư (R09) bổ sung bảng giá
	"COST_SHEET_UNPRICED": ("Cost sheet unpriced", "Normal", 0, 0, ("TC R09",)),
	# FEAT-008: chỉ số môi trường khu vượt ngưỡng (FR-M9-04.1), khu thiếu số liệu trước mốc giờ nhắc (FR-M9-04.2)
	"ENV_OUT_OF_RANGE": ("Environment reading out of range", "Normal", 0, 0, (FALLBACK_ROLE,)),
	"ENV_LOG_MISSING": ("Environment reading missing", "Normal", 0, 0, (FALLBACK_ROLE,)),
	# FEAT-048: túi/thùng chất thải sắp quá hạn và quá hạn lưu, kho lạnh vượt nhiệt độ (FR-M10-03.2-.4)
	"WASTE_STORAGE_DUE": ("Waste bags close to the storage limit", "Normal", 0, 0, ("TC R07", FALLBACK_ROLE)),
	"WASTE_STORAGE_OVERDUE": ("Waste bags past the storage limit", "Urgent", 0, 0, ("TC R07", FALLBACK_ROLE)),
	"WASTE_COLD_BREACH": ("Waste cold room above the limit", "Urgent", 0, 0, ("TC R07", FALLBACK_ROLE)),
	# FEAT-049: phiếu bàn giao ghi sổ, chứng từ CTNH chờ quá hạn, giấy phép/hợp đồng đơn vị xử lý sắp hết (FR-M10-04, FR-M10-05.2)
	"WASTE_HANDOVER_POSTED": ("Waste handover posted", "Normal", 0, 0, (FALLBACK_ROLE, "TC R09")),
	"WASTE_DOCUMENT_PENDING": (
		"Hazardous waste document still pending",
		"Normal",
		0,
		0,
		("TC R07", "TC R09"),
	),
	"WASTE_VENDOR_EXPIRING": (
		"Waste vendor license or contract expiring",
		"Normal",
		1,
		0,
		(FALLBACK_ROLE, "TC R09"),
	),
	# FEAT-050: khoa phát sinh bất thường (FR-M10-08.1) và phân loại sai lặp lại (FR-M10-06.2)
	"WASTE_ANOMALY": ("Unusual waste from a department", "Normal", 0, 0, (FALLBACK_ROLE,)),
	"WASTE_MISCLASS_REPEAT": ("Repeated waste misclassification", "Normal", 0, 0, ("TC R01",)),
	# FEAT-013 A-56 D8: phản hồi / báo lỗi phần mềm gửi từ trạm, R10 xử lý
	"SOFTWARE_FEEDBACK": ("Software feedback from a station", "Normal", 0, 0, (ADMIN_ROLE,)),
	# A-75: R10 sửa dải mã offline làm hai dải giao nhau
	"CODE_RANGE_OVERLAP": ("Offline code ranges overlap", "Normal", 0, 0, (ADMIN_ROLE, FALLBACK_ROLE)),
	# FEAT-057 (A-132 d, FR-M11-03.2): khoa bắt buộc mất mạng lưới viên cuối cùng của một nhóm, báo Trưởng khoa KSNK
	"IC_NETWORK_GAP": ("Infection control network gap", "Normal", 0, 0, ("TC R01",)),
	# FEAT-058 (A-133, FR-M11-05, FR-M11-07, FR-M11-08): người chủ trì do nơi gọi truyền + Trưởng khoa KSNK
	"IC_PLAN_ACTIVITY_DUE": ("Annual plan activity due soon", "Normal", 0, 0, ("TC R01",)),
	"IC_PLAN_ACTIVITY_OVERDUE": ("Annual plan activity overdue", "Normal", 0, 0, ("TC R01",)),
	"IC_RESOLUTION_DUE": ("Committee conclusion due soon", "Normal", 0, 0, ("TC R01",)),
	"IC_RESOLUTION_OVERDUE": ("Committee conclusion overdue", "Normal", 0, 0, ("TC R01",)),
	"IC_DOCUMENT_REVIEW_DUE": ("Internal document review due", "Normal", 0, 0, ("TC R01",)),
	# FEAT-060 (FR-M12-03, 08, 09): giao việc giám sát, nhắc độ bao phủ (R02), phản hồi khoa (người nhận do nơi gọi
	# truyền: R08/R12 của khoa), mục trọng yếu không đạt → đề nghị R01/R11 mở NC
	"AUDIT_DUE": ("Audits due for the period", "Normal", 0, 1, ()),
	"AUDIT_COVERAGE_LOW": ("Audit coverage below target", "Normal", 0, 1, (FALLBACK_ROLE,)),
	"AUDIT_FEEDBACK": ("Audit result feedback to the department", "Normal", 0, 1, ()),
	"AUDIT_CRITICAL_FAIL": ("Critical audit item failed", "Normal", 0, 0, ("TC R01", "TC R11")),
	# FEAT-067 (A-136 Q4, FR-M14-04): chủng đa kháng mới — R11 theo Rule; mạng lưới viên, R08 của khoa và vai trò của
	# quy tắc do nơi gọi truyền; chưa đọc quá 15 phút thì leo thang R01
	"MDRO_DETECTED": ("New multidrug-resistant isolate", "Urgent", 1, 1, ("TC R11",)),
	# FEAT-068 (A-146 Q6): khoa mở / kết thúc lệnh cách ly → R11 theo Rule
	"ISOLATION_ORDER_OPENED": ("Isolation order opened", "Normal", 0, 1, ("TC R11",)),
	"ISOLATION_ORDER_CLOSED": ("Isolation order closed", "Normal", 0, 1, ("TC R11",)),
	# FEAT-059 (A-135 d): nhắc nhân viên chưa học KSNK cơ bản; người nhận do nơi gọi truyền (user của nhân viên)
	"IC_TRAINING_REMINDER": ("Infection control training reminder", "Normal", 0, 0, ()),
	# FEAT-071 (A-137 e): phơi nhiễm nghề nghiệp báo ngay R01, R11 (FR-M16-01, 01.1); mốc theo dõi (nhân viên do nơi gọi
	# truyền); mẫu theo dõi chưa duyệt; tiêm chủng đến hạn (nhân viên + R02, như FR-M4-01.4); thuốc dự phòng (FR-M16-08)
	"EXPOSURE_REPORTED": ("Occupational exposure reported", "Urgent", 1, 1, ("TC R01", "TC R11")),
	"EXPOSURE_FOLLOWUP_DUE": ("Exposure follow-up step due", "Normal", 0, 1, ("TC R11",)),
	"EXPOSURE_TEMPLATE_MISSING": ("Exposure follow-up template missing", "Normal", 0, 0, ("TC R01",)),
	"IMMUNIZATION_DUE": ("Staff vaccination due", "Normal", 0, 0, (FALLBACK_ROLE,)),
	"PEP_STOCK_ALERT": ("Post-exposure prophylaxis stock alert", "Normal", 1, 0, ("TC R01",)),
	# FEAT-062 (A-141 d, FR-M13-03, FR-M12-07): mẫu số thiếu → R11 (+ R12 của khoa do nơi gọi truyền);
	# gói dự phòng chưa chấm → R08, R12 của khoa (nơi gọi truyền)
	"CENSUS_MISSING": ("Daily census missing", "Normal", 0, 1, ("TC R11",)),
	"BUNDLE_CHECK_DUE": ("Prevention bundle check due", "Normal", 0, 1, ()),
	# FEAT-066 (A-142, FR-M12-13): giấy phép đơn vị thuê ngoài 60/30/7 ngày, đã hết hạn (chỉ cảnh báo, BRU-AUD-006),
	# đơn vị chưa được giám sát trong quý
	"IC_VENDOR_LICENSE_EXPIRING": (
		"Outsourced vendor license expiring",
		"Normal",
		1,
		0,
		("TC R01", FALLBACK_ROLE),
	),
	"IC_VENDOR_LICENSE_EXPIRED": (
		"Outsourced vendor license expired",
		"Normal",
		1,
		0,
		("TC R01", FALLBACK_ROLE),
	),
	"IC_VENDOR_UNAUDITED": (
		"Outsourced vendors not audited this quarter",
		"Normal",
		0,
		0,
		("TC R01", FALLBACK_ROLE),
	),
	# FEAT-065 (FR-M9-25, A-145 D6): báo cáo Hội đồng KSNK một trang hằng tháng → R01, R13 (email + trong ứng dụng)
	"IC_COUNCIL_REPORT": ("Infection control committee report ready", "Normal", 1, 0, ("TC R01", "TC R13")),
	# FEAT-064 (A-147 c, l): lần theo dõi NKVM sau ra viện đến hạn → R11; nhóm phẫu thuật chưa có T của NNIS → R01
	"SSI_FOLLOWUP_DUE": ("Surgical site infection follow-up due", "Normal", 0, 1, ("TC R11",)),
	"SSI_GROUP_T_MISSING": ("Surgical procedure group without NNIS cut-off", "Normal", 0, 0, ("TC R01",)),
	# FEAT-070 (A-148 f): mẫu môi trường Không đạt → R01, R11 (+ bên chịu trách nhiệm do nơi gọi truyền) (FR-M15-04); kế
	# hoạch lấy mẫu đến kỳ (người phụ trách do nơi gọi truyền), quá hạn 7 ngày → R01 (FR-M15-05, .1); hạ tầng trước hạn 7 ngày
	"ENV_SAMPLE_FAILED": ("Environmental sample failed", "Urgent", 1, 1, ("TC R01", "TC R11")),
	"ENV_SAMPLING_DUE": ("Environmental sampling due", "Normal", 0, 1, ()),
	"ENV_SAMPLE_OVERDUE": ("Environmental sample overdue", "Normal", 0, 0, ("TC R01",)),
	"ENV_INFRA_DUE": ("Infrastructure inspection due", "Normal", 0, 0, ("TC R01", "TC R11")),
	# FEAT-095 (A-153): đợt quan trắc nước thải vượt chuẩn → R01, R11 (+ người phụ trách điểm do nơi gọi truyền)
	# (FR-M15-11); kỳ quan trắc còn 15 ngày → R01, R11 + người phụ trách; quá hạn → R01 (FR-M15-09.1)
	"WW_MONITORING_FAILED": ("Wastewater monitoring exceeded limits", "Urgent", 1, 1, ("TC R01", "TC R11")),
	"WW_MONITORING_DUE": ("Wastewater monitoring due", "Normal", 0, 1, ("TC R01", "TC R11")),
	"WW_MONITORING_OVERDUE": ("Wastewater monitoring overdue", "Normal", 0, 0, ("TC R01",)),
	# FEAT-069 (A-150 Q2, Q6): cụm ca vượt ngưỡng → R01, R11 (khẩn); khai báo bệnh truyền nhiễm sắp/quá hạn (R11 + R08 của
	# khoa do nơi gọi truyền); nhóm bệnh chưa cấu hình giờ khai báo → R01, R10
	"CLUSTER_ALERT": ("Infection cluster alert", "Urgent", 1, 1, ("TC R01", "TC R11")),
	"NOTIFIABLE_DUE": ("Notifiable disease report due", "Normal", 0, 1, ("TC R11",)),
	"NOTIFIABLE_CONFIG_MISSING": (
		"Notifiable disease deadline not configured",
		"Normal",
		0,
		0,
		("TC R01", "TC R10"),
	),
	# FEAT-073 (A-151): sự cố nghi ngộ độc thực phẩm → báo ngay R01, R11 (FR-M17-04); chưa đặt ngưỡng số người → R01
	# (UC-56 E2); hạn khám sức khỏe người chế biến còn 30 ngày / quá hạn → R11 (FR-M17-02)
	"FOODBORNE_EVENT_REPORTED": ("Suspected food poisoning", "Urgent", 1, 1, ("TC R01", "TC R11")),
	# FEAT-106 (A-167 P8, FR-M2-26.7): phiếu yêu cầu tiệt trùng Gấp quá thời điểm cần trả → R02, một lần mỗi phiếu
	"STERILIZE_REQUEST_OVERDUE": ("Urgent sterilization request overdue", "Normal", 1, 1, ("TC R02",)),
	"FOODBORNE_THRESHOLD_MISSING": ("Food poisoning outbreak threshold not set", "Normal", 0, 0, ("TC R01",)),
	"FOOD_HANDLER_CHECK_DUE": ("Food handler health check due", "Normal", 0, 1, ("TC R11",)),
	"FOOD_HANDLER_CHECK_OVERDUE": ("Food handler health check overdue", "Normal", 0, 1, ("TC R11",)),
	MISSING_RULE_EVENT: ("Notification rule missing", "Normal", 0, 0, (ADMIN_ROLE,)),
	DELIVERY_FAILED_EVENT: ("Notification delivery failed", "Normal", 0, 0, (ADMIN_ROLE,)),
}
SYSTEM_EVENTS = (MISSING_RULE_EVENT, DELIVERY_FAILED_EVENT)


# --- cấu hình ----------------------------------------------------------------------------------------------------


def ensure_default_rules():
	"""Tạo Notification Rule còn thiếu cho mọi loại sự kiện có sẵn; không ghi đè chỉnh sửa của R10."""
	for code, (description, urgency, email, pda, roles) in EVENTS.items():
		if frappe.db.exists("Notification Rule", code):
			continue
		frappe.get_doc(
			{
				"doctype": "Notification Rule",
				"event_code": code,
				"description": description,
				"enabled": 1,
				"urgency": urgency,
				"escalate_after_min": DEFAULT_ESCALATE_MIN,
				"ch_in_app": 1,
				"ch_pda": pda,
				"ch_email": email,
				"ch_sms": 0,
				"recipients": [{"recipient_type": "Role", "role": role} for role in roles],
			}
		).insert(ignore_permissions=True)


def _rule(event_code):
	return frappe.db.get_value(
		"Notification Rule",
		event_code,
		["name", "enabled", "urgency", "ch_in_app", "ch_pda", "ch_email", "ch_sms", "escalate_after_min"],
		as_dict=True,
	)


def _active_users(users):
	users = [user for user in dict.fromkeys(users or ()) if user and user not in frappe.STANDARD_USERS]
	if not users:
		return []
	return frappe.get_all("User", filters={"name": ["in", users], "enabled": 1}, pluck="name")


def _users_with_role(role):
	holders = frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent")
	return _active_users(holders)


def _department_users(department):
	if not department:
		return []
	return _active_users(
		frappe.get_all("Employee", filters={"department": department, "status": "Active"}, pluck="user_id")
	)


def _rule_recipients(rule_name, doc):
	users = []
	for row in frappe.get_all(
		"Notification Rule Recipient",
		filters={"parent": rule_name, "parenttype": "Notification Rule"},
		fields=["recipient_type", "role", "user"],
		order_by="idx asc",
	):
		if row.recipient_type == "Role" and row.role:
			users += _users_with_role(row.role)
		elif row.recipient_type == "User" and row.user:
			users.append(row.user)
		elif row.recipient_type == "Department of document" and doc is not None:
			users += _department_users(doc.get("department"))
	return users


USE_FUNCTION = "USE"
DEPARTMENT_ROLE = "TC R08"


def _link(doc, link):
	if link:
		return link
	if doc is not None and doc.get("doctype") and doc.get("name"):
		return "/app/" + frappe.scrub(doc.doctype).replace("_", "-") + "/" + str(doc.name)
	return None


# --- phát thông báo ----------------------------------------------------------------------------------------------


def emit(event_code, doc=None, subject=None, message=None, users=(), link=None):
	"""Báo một sự kiện nghiệp vụ; trả danh sách người nhận. Chưa có Rule thì gửi cho người gắn với sự kiện (hoặc R02) và
	cảnh báo R10 thiếu cấu hình (UC-38 E2); Rule tắt thì không gửi gì."""
	rule = _rule(event_code)
	if rule and not rule.enabled:
		return []
	recipients = list(users or ())
	if rule:
		recipients += _rule_recipients(rule.name, doc)
	recipients = _active_users(recipients)
	if not rule:
		if event_code in SYSTEM_EVENTS:
			recipients = recipients or _users_with_role(ADMIN_ROLE)
		else:
			recipients = recipients or _users_with_role(FALLBACK_ROLE)
			_warn_missing_rule(event_code)
	if not recipients:
		return []
	urgency = rule.urgency if rule else "Normal"
	channels = (
		{IN_APP: cint(rule.ch_in_app or rule.ch_pda), EMAIL: cint(rule.ch_email), SMS: cint(rule.ch_sms)}
		if rule
		else {IN_APP: 1, EMAIL: 0, SMS: 0}
	)
	values = {
		"event_code": event_code,
		"urgency": urgency,
		"subject": subject or event_code,
		"message": message,
		"ref_doctype": doc.get("doctype") if doc is not None else None,
		"ref_name": doc.get("name") if doc is not None else None,
		"link": _link(doc, link),
	}
	pda = cint(rule.ch_pda) if rule else 0
	for user in recipients:
		if channels[IN_APP]:
			_deliver_in_app(user, values, pda)
		if channels[EMAIL]:
			_deliver_external(user, EMAIL, values)
		if channels[SMS]:
			_deliver_external(user, SMS, values)
	return recipients


def _warn_missing_rule(event_code):
	marker = _("Notification rule missing for event {0}.").format(event_code)
	today = now_datetime().strftime("%Y-%m-%d")
	if frappe.db.exists(
		"Notification Delivery",
		{"event_code": MISSING_RULE_EVENT, "message": marker, "creation": [">=", today]},
	):
		return
	emit(
		MISSING_RULE_EVENT,
		subject=_("Notification rule missing: {0}").format(event_code),
		message=marker,
		link="/app/notification-rule/new",
	)


def _new_delivery(user, channel, values, **extra):
	return frappe.get_doc(
		{
			"doctype": "Notification Delivery",
			"recipient": user,
			"channel": channel,
			"sent_at": now_datetime(),
			**values,
			**extra,
		}
	).insert(ignore_permissions=True)


def _deliver_in_app(user, values, pda):
	bell = frappe.get_doc(
		{
			"doctype": "Notification Log",
			"for_user": user,
			"from_user": frappe.session.user,
			"type": "Alert",
			"subject": values["subject"],
			"email_content": values["message"],
			"document_type": values["ref_doctype"],
			"document_name": values["ref_name"],
			"link": values["link"],
		}
	).insert(ignore_permissions=True)
	delivery = _new_delivery(user, IN_APP, values, status="Sent", show_on_pda=pda, bell_log=bell.name)
	frappe.publish_realtime(
		"tc_notification",
		{"name": delivery.name, "subject": values["subject"], "urgency": values["urgency"]},
		user=user,
		after_commit=True,
	)
	return delivery


def _deliver_external(user, channel, values):
	if channel == SMS and not sms.is_enabled():
		return None
	delivery = _new_delivery(user, channel, values, status="Failed", attempts=0)
	_attempt(delivery)
	return delivery


def _attempt(delivery):
	"""Một lần gửi email/SMS cho dòng `delivery`; ghi kết quả và số lần thử."""
	attempts = cint(delivery.attempts) + 1
	try:
		if delivery.channel == EMAIL:
			email = frappe.db.get_value("User", delivery.recipient, "email")
			if not email:
				raise ValueError(_("The user has no email address."))
			frappe.sendmail(
				recipients=[email],
				subject=delivery.subject,
				message=delivery.message or delivery.subject,
				reference_doctype=delivery.ref_doctype,
				reference_name=delivery.ref_name,
			)
		else:
			phone = _phone(delivery.recipient)
			if not phone:
				delivery.db_set(
					{
						"status": "Failed",
						"attempts": MAX_ATTEMPTS,
						"last_error": _("The user has no mobile number."),
					}
				)
				return False
			sms.send(phone, (delivery.subject or "")[:300])
	except Exception as error:
		frappe.log_error(title=_("Notification delivery failed"), message=frappe.get_traceback())
		delivery.db_set({"status": "Failed", "attempts": attempts, "last_error": str(error)[:140]})
		return False
	delivery.db_set({"status": "Sent", "attempts": attempts, "last_error": None, "sent_at": now_datetime()})
	return True


def _phone(user):
	number = frappe.db.get_value("User", user, "mobile_no")
	return number or frappe.db.get_value("Employee", {"user_id": user}, "cell_number")


# --- thử lại và leo thang (scheduler) ------------------------------------------------------------------------------


def retry_failed():
	"""Scheduler 5 phút: gửi lại email/SMS lỗi, tối đa 3 lần; hết lần thì báo R10 (FR-M9-10.1)."""
	rows = frappe.get_all(
		"Notification Delivery",
		filters={"channel": ["in", [EMAIL, SMS]], "status": "Failed", "attempts": ["<", MAX_ATTEMPTS]},
		pluck="name",
		order_by="sent_at asc",
		limit_page_length=100,
	)
	for name in rows:
		delivery = frappe.get_doc("Notification Delivery", name)
		if (
			not _attempt(delivery)
			and cint(frappe.db.get_value("Notification Delivery", name, "attempts")) >= MAX_ATTEMPTS
		):
			emit(
				DELIVERY_FAILED_EVENT,
				subject=_("Could not send {0} to {1}: {2}").format(
					_(delivery.channel), delivery.recipient, delivery.subject
				),
				message=frappe.db.get_value("Notification Delivery", name, "last_error"),
				link=f"/app/notification-delivery/{name}",
			)


def escalate_unread():
	"""Scheduler 5 phút: thông báo khẩn chưa đọc quá hạn → nhắc người nhận và gửi email/SMS cho R01 (UC-38 E3)."""
	pending = frappe.get_all(
		"Notification Delivery",
		filters={"channel": IN_APP, "status": "Sent", "urgency": "Urgent", "escalated": 0},
		fields=[
			"name",
			"recipient",
			"event_code",
			"subject",
			"message",
			"ref_doctype",
			"ref_name",
			"link",
			"sent_at",
		],
	)
	minutes = {}
	r01_users = None
	for row in pending:
		if row.event_code not in minutes:
			minutes[row.event_code] = (
				cint(frappe.db.get_value("Notification Rule", row.event_code, "escalate_after_min"))
				or DEFAULT_ESCALATE_MIN
			)
		if get_datetime(row.sent_at) > add_to_date(now_datetime(), minutes=-minutes[row.event_code]):
			continue
		frappe.db.set_value("Notification Delivery", row.name, "escalated", 1, update_modified=False)
		frappe.publish_realtime(
			"tc_notification",
			{"name": row.name, "subject": row.subject, "urgency": "Urgent", "reminder": 1},
			user=row.recipient,
			after_commit=True,
		)
		if r01_users is None:
			r01_users = _users_with_role(ESCALATION_ROLE)
		values = {
			"event_code": row.event_code,
			"urgency": "Urgent",
			"subject": _("Unread urgent notification: {0}").format(row.subject),
			"message": row.message,
			"ref_doctype": row.ref_doctype,
			"ref_name": row.ref_name,
			"link": row.link,
		}
		for user in r01_users:
			_deliver_external(user, EMAIL, values)
			_deliver_external(user, SMS, values)


# --- hộp thư của người dùng (SCR-42) -------------------------------------------------------------------------------


def _own_filters(surface=None):
	filters = {"recipient": frappe.session.user, "channel": IN_APP}
	if surface == "pda":
		filters["show_on_pda"] = 1
	return filters


def unread_count(surface=None):
	return frappe.db.count("Notification Delivery", {**_own_filters(surface), "status": "Sent"})


def inbox(only_unread=0, event_code=None, surface=None, start=0, limit=50):
	"""Thông báo của người dùng hiện tại, mới nhất trước. Trả ``{"rows", "unread", "has_more"}``."""
	filters = _own_filters(surface)
	if cint(only_unread):
		filters["status"] = "Sent"
	if event_code:
		filters["event_code"] = event_code
	limit = max(1, min(cint(limit) or 50, INBOX_LIMIT))
	rows = frappe.get_all(
		"Notification Delivery",
		filters=filters,
		fields=[
			"name",
			"recipient",
			"event_code",
			"urgency",
			"subject",
			"message",
			"ref_doctype",
			"ref_name",
			"link",
			"status",
			"sent_at",
			"read_at",
			"escalated",
		],
		order_by="sent_at desc, name desc",
		start=cint(start),
		limit_page_length=limit + 1,
	)
	has_more = len(rows) > limit
	rows = rows[:limit]
	labels = dict(
		frappe.get_all(
			"Notification Rule",
			filters={"name": ["in", list({row.event_code for row in rows})]} if rows else {"name": ""},
			fields=["name", "description"],
			as_list=True,
		)
	)
	for row in rows:
		row["event_label"] = labels.get(row.event_code) or row.event_code
	return {"rows": rows, "unread": unread_count(surface), "has_more": has_more}


def _zones_of_station(station):
	return {frappe.db.get_value("Zone Station", station, "parent_zone")} - {None, ""}


def _zones_of_ref(ref_doctype, ref_name):
	"""Khu của chứng từ: theo trường ``station``, hoặc cửa vào/ra của máy; không xác định được thì rỗng."""
	if not ref_doctype or not ref_name or not frappe.db.exists("DocType", ref_doctype):
		return set()
	meta = frappe.get_meta(ref_doctype)
	if ref_doctype == "Equipment":
		equipment = ref_name
	elif meta.has_field("station"):
		station = frappe.db.get_value(ref_doctype, ref_name, "station")
		return _zones_of_station(station) if station else set()
	elif meta.has_field("equipment"):
		equipment = frappe.db.get_value(ref_doctype, ref_name, "equipment")
	else:
		return set()
	row = (
		frappe.db.get_value("Equipment", equipment, ["zone_in", "zone_out"], as_dict=True)
		if equipment
		else None
	)
	return {row.zone_in, row.zone_out} - {None, ""} if row else set()


def _rule_roles(event_code):
	"""Role người nhận của Notification Rule; rule có người nhận đích danh thì coi như không giới hạn theo role."""
	rows = frappe.get_all(
		"Notification Rule Recipient",
		filters={"parent": event_code, "parenttype": "Notification Rule"},
		fields=["recipient_type", "role"],
	)
	if any(row.recipient_type != "Role" for row in rows):
		return []
	return [row.role for row in rows if row.role]


def _only_for_cssd(event_code, station):
	"""A-96, #1838 T8-02: ở trạm khoa (chức năng USE) bỏ thông báo chỉ gửi cho role khác R08."""
	if not event_code or USE_FUNCTION not in zones.station_functions(station):
		return False
	roles = _rule_roles(event_code)
	return bool(roles) and DEPARTMENT_ROLE not in roles


def relevant_to_station(row, station):
	"""Banner khẩn của trạm (A-91, #1831 S-06): chỉ bỏ thông báo chắc chắn thuộc khu khác, không rõ khu thì vẫn hiện."""
	if _only_for_cssd(row.get("event_code"), station):
		return False
	ref_zones = _zones_of_ref(row.get("ref_doctype"), row.get("ref_name"))
	own = _zones_of_station(station)
	return not ref_zones or not own or bool(ref_zones & own)


def handled_by(event_code):
	"""Ai cần xử lý thông báo: tên role hoặc người nhận theo Notification Rule; trống thì là người đang nhận."""
	labels = []
	for row in frappe.get_all(
		"Notification Rule Recipient",
		filters={"parent": event_code, "parenttype": "Notification Rule"},
		fields=["recipient_type", "role", "user_name"],
		order_by="idx asc",
	):
		label = _(row.role) if row.recipient_type == "Role" and row.role else row.user_name
		if label and label not in labels:
			labels.append(label)
	return labels


def mark_read(names):
	"""Đánh dấu Đã đọc các thông báo của chính người dùng (kèm chuông Desk và Audit Log). Trả số dòng đã đổi."""
	changed = 0
	for name in dict.fromkeys(names or ()):
		row = frappe.db.get_value(
			"Notification Delivery",
			{"name": name, **_own_filters(), "status": "Sent"},
			["name", "bell_log"],
			as_dict=True,
		)
		if not row:
			continue
		_set_read(row)
		audit.log("Update", "Notification Delivery", row.name, new={"event": "Notification Read"})
		changed += 1
	return changed


def resolve(event_code, ref_doctype, ref_name):
	"""Sự kiện đã xử lý xong: mọi thông báo chưa đọc của chứng từ này, của mọi người nhận, chuyển Đã đọc. Trả số dòng đã đổi."""
	rows = frappe.get_all(
		"Notification Delivery",
		filters={
			"event_code": event_code,
			"ref_doctype": ref_doctype,
			"ref_name": ref_name,
			"channel": IN_APP,
			"status": "Sent",
		},
		fields=["name", "bell_log"],
	)
	for row in rows:
		_set_read(row)
		audit.log("Update", "Notification Delivery", row.name, new={"event": "Notification Resolved"})
	return len(rows)


def _set_read(row):
	frappe.db.set_value(
		"Notification Delivery",
		row.name,
		{"status": "Read", "read_at": now_datetime()},
		update_modified=False,
	)
	if row.bell_log and frappe.db.exists("Notification Log", row.bell_log):
		frappe.db.set_value("Notification Log", row.bell_log, "read", 1, update_modified=False)


def mark_all_read(event_code=None):
	filters = {**_own_filters(), "status": "Sent"}
	if event_code:
		filters["event_code"] = event_code
	return mark_read(frappe.get_all("Notification Delivery", filters=filters, pluck="name"))


# --- quyền ---------------------------------------------------------------------------------------------------------


def _sees_everything(user):
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & {ADMIN_ROLE, "System Manager"})


def delivery_query_conditions(user=None):
	user = user or frappe.session.user
	if _sees_everything(user):
		return ""
	return f"`tabNotification Delivery`.`recipient` = {frappe.db.escape(user)}"


def delivery_has_permission(doc, user=None, permission_type=None):
	user = user or frappe.session.user
	return _sees_everything(user) or doc.recipient == user
