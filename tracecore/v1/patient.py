"""RPC tracecore.v1.patient.* — danh mục Bệnh nhân trên Desk (FEAT-104, A-167; FR-M9-37, FR-M9-37.1, NFR-PRIV-01).

`reveal` trả mã hoặc họ tên đầy đủ cho R01/R11 kèm lý do; mỗi lần xem ghi Audit Log (không chứa mã/tên).
`set_store_name` bật/tắt cấu hình Lưu họ tên người bệnh, chỉ R01/R10 (FR-M9-37.1), ghi Audit qua hook của Settings.
"""

import frappe
from frappe import _

from tracecore.core import patient_code
from tracecore.reprocessing import patients

FIELDS = ("patient_code", "patient_name")


@frappe.whitelist(methods=["POST"])
def reveal(name=None, field=None, reason=None):
	if field not in FIELDS:
		raise frappe.ValidationError(_("Unknown field."))
	frappe.has_permission("Patient", "read", doc=name, throw=True)
	if field == "patient_code":
		return {"ok": True, "value": patient_code.reveal("Patient", name, reason)}
	return {"ok": True, "value": patients.reveal_name(name, reason)}


@frappe.whitelist(methods=["POST"])
def set_store_name(enabled=None):
	return {"ok": True, "enabled": patients.set_store_names(enabled)}
