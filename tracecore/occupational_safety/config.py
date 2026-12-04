"""Cấu hình chuyên môn M16 có phiên bản: mẫu theo dõi sau phơi nhiễm, yêu cầu tiêm chủng (FEAT-071; FR-M16-04,
FR-M16-07; BRU-OCC-004; NFR-MAINT-04; A-137 Q3).

Mẫu theo dõi: mỗi loại phơi nhiễm nhiều phiên bản `{loại}-V{n}`, Draft → Approved → Superseded; mỗi loại tối đa một
bản Approved; bản đã duyệt không sửa được (sửa = tạo phiên bản mới). Nội dung do R01 nhập — fixtures chỉ chèn bản Nháp
rỗng khi chưa có, không ghi đè bản bệnh viện đã sửa.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, now_datetime

from tracecore.core import audit
from tracecore.core.errors import Block, BlockedError

TEMPLATE = "Exposure Follow-up Template"
REQUIREMENT = "Immunization Requirement"
EXPOSURE_TYPES = (
	"Needlestick or Sharps",
	"Mucous Membrane Splash",
	"Non-intact Skin",
	"Respiratory",
	"Other",
)
APPROVER_ROLES = ("TC R01", "System Manager")
# Vaccine mẫu (Nháp, chưa có số mũi): R01 bổ sung số mũi, khoảng cách và nhóm nguy cơ rồi duyệt
DEFAULT_VACCINES = ("Hepatitis B", "Influenza")
FROZEN_FIELDS = ("exposure_type",)


def _require_approver():
	user = frappe.session.user
	if user != "Administrator" and not set(frappe.get_roles(user)) & set(APPROVER_ROLES):
		raise frappe.PermissionError(_("Only the head of infection control can approve this."))


# --- mẫu theo dõi --------------------------------------------------------------------------------------------------


def before_insert_template(doc):
	latest = frappe.db.get_value(TEMPLATE, {"exposure_type": doc.exposure_type}, "max(version_no)")
	doc.version_no = cint(latest) + 1
	doc.status = "Draft"
	doc.approved_by = doc.approved_on = None


def validate_template(doc):
	for row in doc.steps:
		row.step = (row.step or "").strip()
	if doc.is_new() or doc.flags.get("tc_status_change"):
		return
	before = doc.get_doc_before_save()
	if before and before.status != "Draft" and _steps(before) != _steps(doc):
		frappe.throw(
			_("An approved follow-up template cannot be changed. Create a new version instead."),
			frappe.ValidationError,
		)


def _steps(doc):
	return [(row.step, cint(row.days_after)) for row in doc.steps]


def approve_template(name):
	"""R01 duyệt một phiên bản: cần ≥ 1 bước; bản Approved cũ cùng loại → Superseded."""
	_require_approver()
	doc = frappe.get_doc(TEMPLATE, name)
	if doc.status != "Draft":
		frappe.throw(_("Only a draft version can be approved."), frappe.ValidationError)
	if not doc.steps:
		frappe.throw(_("Add at least one follow-up step before approving."), frappe.ValidationError)
	for old in frappe.get_all(
		TEMPLATE, filters={"exposure_type": doc.exposure_type, "status": "Approved"}, pluck="name"
	):
		_set_status(frappe.get_doc(TEMPLATE, old), "Superseded")
	doc.approved_by = frappe.session.user
	doc.approved_on = now_datetime()
	_set_status(doc, "Approved")
	from tracecore.occupational_safety import exposure

	exposure.schedule_waiting(doc.exposure_type)
	return doc


def _invalid(reason):
	return BlockedError(
		Block(
			"EXPOSURE_TEMPLATE_INVALID",
			_("Follow-up steps not saved"),
			reason,
			_("Correct the steps, then save again."),
		)
	)


def save_template_steps(name, steps):
	"""R01 sửa các bước của bản Nháp (màn khu Phơi nhiễm): mỗi bước có tên, số ngày sau phơi nhiễm ≥ 0."""
	_require_approver()
	doc = frappe.get_doc(TEMPLATE, name)
	if doc.status != "Draft":
		raise _invalid(
			_("Version {0} is {1}; only a draft version can be changed.").format(name, _(doc.status))
		)
	rows = []
	for index, row in enumerate(steps or [], start=1):
		step = cstr(row.get("step")).strip()
		days = row.get("days_after")
		if not step:
			raise _invalid(_("Step {0} has no name.").format(index))
		if days in (None, "") or cint(days) != flt(days) or cint(days) < 0:
			raise _invalid(_("Step {0}: days after exposure must be a whole number from 0.").format(index))
		rows.append({"step": step[:140], "days_after": cint(days)})
	doc.set("steps", rows)
	doc.save(ignore_permissions=True)
	return doc


def new_template_version(exposure_type):
	"""Bản Nháp kế tiếp của một loại phơi nhiễm, chép các bước của bản đang duyệt; đã có Nháp thì dùng lại."""
	_require_approver()
	if exposure_type not in EXPOSURE_TYPES:
		raise _invalid(_("Unknown exposure type {0}.").format(exposure_type))
	draft = frappe.db.get_value(TEMPLATE, {"exposure_type": exposure_type, "status": "Draft"}, "name")
	if draft:
		return frappe.get_doc(TEMPLATE, draft)
	current = active_template(exposure_type)
	doc = frappe.get_doc(
		{
			"doctype": TEMPLATE,
			"exposure_type": exposure_type,
			"steps": [
				{"step": row.step, "days_after": row.days_after} for row in (current.steps if current else [])
			],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def _template_row(name):
	if not name:
		return None
	doc = frappe.get_doc(TEMPLATE, name)
	return {
		"name": doc.name,
		"version_no": doc.version_no,
		"status": doc.status,
		"approved_on": str(doc.approved_on) if doc.approved_on else None,
		"steps": [{"step": row.step, "days_after": cint(row.days_after)} for row in doc.steps],
	}


def templates_overview():
	"""Mỗi loại phơi nhiễm: bản đang duyệt, bản Nháp (nếu có) và số hồ sơ đang chờ mẫu để sinh lịch."""
	types = []
	for exposure_type in EXPOSURE_TYPES:
		waiting = frappe.get_all(
			"Occupational Exposure",
			filters={"exposure_type": exposure_type, "status": "Following Up"},
			pluck="name",
		)
		waiting = [
			name
			for name in waiting
			if not frappe.db.exists(
				"Exposure Follow-up", {"parent": name, "parenttype": "Occupational Exposure"}
			)
		]
		types.append(
			{
				"exposure_type": exposure_type,
				"approved": _template_row(
					frappe.db.get_value(
						TEMPLATE, {"exposure_type": exposure_type, "status": "Approved"}, "name"
					)
				),
				"draft": _template_row(
					frappe.db.get_value(TEMPLATE, {"exposure_type": exposure_type, "status": "Draft"}, "name")
				),
				"waiting": len(waiting),
			}
		)
	user = frappe.session.user
	return {
		"types": types,
		"can_approve": user == "Administrator" or bool(set(frappe.get_roles(user)) & set(APPROVER_ROLES)),
	}


def _set_status(doc, status):
	old = doc.status
	doc.status = status
	doc.flags.tc_status_change = True
	doc.save(ignore_permissions=True)
	audit.log("Update", doc.doctype, doc.name, old={"status": old}, new={"status": status}, reason=_(status))


def active_template(exposure_type):
	name = frappe.db.get_value(TEMPLATE, {"exposure_type": exposure_type, "status": "Approved"}, "name")
	return frappe.get_doc(TEMPLATE, name) if name else None


# --- yêu cầu tiêm chủng --------------------------------------------------------------------------------------------


REQUIREMENT_RULES = ("doses_required", "dose_interval_days", "booster_interval_days")


def before_insert_requirement(doc):
	# tên = vaccine (autoname field:vaccine chạy trước validate): cắt khoảng trắng trước khi đặt tên
	doc.vaccine = (doc.vaccine or "").strip()


def _scope(doc):
	return (
		sorted(row.department for row in doc.departments),
		sorted(row.designation for row in doc.designations),
		[cint(doc.get(field)) for field in REQUIREMENT_RULES],
	)


def validate_requirement(doc):
	doc.vaccine = (doc.vaccine or "").strip()
	if doc.status == "Approved" and cint(doc.doses_required) < 1:
		frappe.throw(_("An approved vaccine requirement needs at least one dose."), frappe.ValidationError)
	before = None if doc.is_new() or doc.flags.get("tc_status_change") else doc.get_doc_before_save()
	if before and before.status == "Approved" and _scope(before) != _scope(doc):
		# đổi số mũi, khoảng cách hay nhóm nguy cơ của bản đã duyệt → về Nháp, R01 duyệt lại (BRU-OCC-004)
		doc.status = "Draft"
		doc.approved_by = doc.approved_on = None


def approve_requirement(name):
	_require_approver()
	doc = frappe.get_doc(REQUIREMENT, name)
	if cint(doc.doses_required) < 1:
		frappe.throw(_("Enter the number of doses before approving."), frappe.ValidationError)
	old = doc.status
	doc.status = "Approved"
	doc.approved_by = frappe.session.user
	doc.approved_on = now_datetime()
	doc.flags.tc_status_change = True
	doc.save(ignore_permissions=True)
	audit.log(
		"Update", REQUIREMENT, doc.name, old={"status": old}, new={"status": "Approved"}, reason=_("Approved")
	)
	_recompute_next_due(doc)
	return doc


def _recompute_next_due(requirement):
	"""Quy tắc mũi vừa duyệt áp lại cho hạn mũi kế tiếp đã tính (mức nhắc về 0 khi hạn đổi)."""
	from tracecore.occupational_safety import immunization

	for row in frappe.get_all(
		"Staff Immunization",
		filters={"vaccine": requirement.name},
		fields=["name", "dose_no", "given_on", "next_due"],
	):
		due = immunization.next_due(requirement, row.dose_no, row.given_on)
		if str(due or "") != str(row.next_due or ""):
			frappe.db.set_value(
				"Staff Immunization", row.name, {"next_due": due, "reminded_level": 0}, update_modified=False
			)


def approved_requirements():
	return [
		frappe.get_doc(REQUIREMENT, name)
		for name in frappe.get_all(REQUIREMENT, {"status": "Approved"}, pluck="name")
	]


# --- fixtures Nháp (after_migrate) ---------------------------------------------------------------------------------


def ensure_default_config():
	"""Chèn mẫu theo dõi Nháp rỗng cho loại chưa có mẫu nào và vaccine mẫu chưa có; không ghi đè (NFR-MAINT-04)."""
	for exposure_type in EXPOSURE_TYPES:
		if frappe.db.exists(TEMPLATE, {"exposure_type": exposure_type}):
			continue
		frappe.get_doc({"doctype": TEMPLATE, "exposure_type": exposure_type}).insert(ignore_permissions=True)
	# vaccine mẫu chỉ chèn khi danh mục còn trống (lần cài đầu): R01 đã xóa/đổi tên thì không chèn lại
	if frappe.db.count(REQUIREMENT):
		return
	for vaccine in DEFAULT_VACCINES:
		frappe.get_doc({"doctype": REQUIREMENT, "vaccine": _(vaccine, "vi")}).insert(ignore_permissions=True)
