"""Danh mục Bệnh nhân của T8 (FEAT-104, A-167 P7; FR-M9-37, FR-M9-37.1; NFR-PRIV-01).

Mã bệnh nhân là trường Password, kèm `patient_code_hash` (HMAC `core.crypto.patient_hash`, cùng hash với
`Usage Record`) để tìm lại bệnh nhân mà không giải mã, và `patient_code_masked` (``***`` + 4 ký tự cuối). Họ tên chỉ
lưu khi `TraceCore Settings.store_patient_name` bật (mặc định Tắt, Q1): lưu Password, bản che `patient_name_masked`;
xem đầy đủ chỉ R01/R11 có lý do, Audit ``View Patient Name`` không chứa tên.
"""

import frappe
from frappe import _
from frappe.utils import cint
from frappe.utils.password import get_decrypted_password

from tracecore.core import audit, crypto, patient_code

DOCTYPE = "Patient"
NAME_FIELD = "patient_name"
MAX_STARS = 3


def store_names() -> bool:
	return bool(cint(frappe.db.get_single_value("TraceCore Settings", "store_patient_name")))


# FR-M9-37.1: chỉ R01/R10 đổi cấu hình Lưu họ tên người bệnh (R10 còn sửa được trên form TraceCore Settings)
STORE_NAME_ROLES = ("TC R01", "TC R10")


def set_store_names(enabled) -> bool:
	if frappe.session.user != "Administrator" and not set(STORE_NAME_ROLES) & set(frappe.get_roles()):
		raise frappe.PermissionError(_("Only R01 or R10 may change whether patient names are stored."))
	settings = frappe.get_single("TraceCore Settings")
	settings.store_patient_name = 1 if cint(enabled) else 0
	settings.save(ignore_permissions=True)  # hook on_update của Settings ghi Audit Log
	return bool(settings.store_patient_name)


def mask_name(name) -> str:
	"""Mỗi từ giữ chữ đầu, phần còn lại thay bằng tối đa 3 dấu sao: ``Nguyễn Văn An`` → ``N*** V** A*``."""
	words = str(name or "").split()
	return " ".join(word[0] + "*" * min(len(word) - 1, MAX_STARS) for word in words)


def validate(doc) -> None:
	patient_code.apply(doc)
	if doc.is_new() and not doc.patient_code_hash:
		frappe.throw(_("Patient code is required."))
	if doc.patient_code_hash:
		other = frappe.db.get_value(
			DOCTYPE, {"patient_code_hash": doc.patient_code_hash, "name": ["!=", doc.name or ""]}, "name"
		)
		if other:
			frappe.throw(_("Patient code already belongs to {0}.").format(other))
	value = doc.get(NAME_FIELD)
	if value and not patient_code.is_placeholder(value):
		if store_names():
			text = " ".join(str(value).split())
			doc.set(NAME_FIELD, text)
			doc.patient_name_masked = mask_name(text)
		else:  # Q1: bệnh viện chưa bật lưu họ tên → không lưu
			doc.set(NAME_FIELD, None)
			doc.patient_name_masked = None


def ensure(code, department=None):
	"""Tên Bệnh nhân của mã (tìm theo hash, chưa có thì tạo); mã trống → None."""
	digest = crypto.patient_hash(code)
	if not digest:
		return None
	name = frappe.db.get_value(DOCTYPE, {"patient_code_hash": digest}, "name")
	if name:
		return name
	doc = frappe.get_doc({"doctype": DOCTYPE, "patient_code": code, "department": department})
	doc.insert(ignore_permissions=True)
	return doc.name


def reveal_name(name, reason) -> str | None:
	"""Họ tên đầy đủ cho R01/R11; lý do bắt buộc; Audit ``View Patient Name`` (chỉ lý do, không có tên)."""
	if not set(frappe.get_roles()) & set(patient_code.REVEAL_ROLES):
		raise frappe.PermissionError(_("Only infection control staff can view the full patient name."))
	text = patient_code._reason(reason)
	if not frappe.db.exists(DOCTYPE, name):
		raise frappe.DoesNotExistError(_("Patient {0} does not exist.").format(name))
	value = get_decrypted_password(DOCTYPE, name, NAME_FIELD, raise_exception=False)
	audit.log("View Patient Name", DOCTYPE, name, new={"reason": text})
	return value
