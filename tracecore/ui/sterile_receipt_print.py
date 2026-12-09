"""Dữ liệu cho Print Format ``TC Sterile Receipt`` (Phiếu nhập kho vô khuẩn / Phiếu nhập lại kho, FEAT-107).

Nằm ở module ``ui`` như ``issue_print``: phiếu in dùng token giao diện của ``instrument.count_sheet``.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint, formatdate, get_datetime

from tracecore.instrument.count_sheet import DATETIME_FORMAT, token_values
from tracecore.ui.issue_print import trace_qr

CONTEXT = "TC Sterile Receipt"


def _stamp(value):
	return get_datetime(value).strftime(DATETIME_FORMAT) if value else ""


def _checklist(value):
	try:
		return len(json.loads(value or "[]"))
	except ValueError:
		return 0


def tc_sterile_receipt_context(name: str) -> dict:
	"""Ngữ cảnh in một phiếu nhập kho: loại phiếu, người, giờ, mẻ nguồn, gói, kệ, hạn (phiếu nhập lại: khoa trả)."""
	doc = frappe.get_doc("Sterile Receipt", name)
	doc.check_permission("read")
	is_return = doc.receipt_type == "Return"
	return {
		"tc": token_values(),
		"name": doc.name,
		"title": _("Sterile stock return note", context=CONTEXT)
		if is_return
		else _("Sterile stock receipt", context=CONTEXT),
		"is_return": is_return,
		"draft": doc.docstatus == 0,
		"cancelled": doc.docstatus == 2,
		"cancel_reason": doc.cancel_reason,
		"station": doc.station,
		"received_by": doc.received_by_name or doc.received_by_user,
		"started_at": _stamp(doc.started_at),
		"submitted_at": _stamp(doc.submitted_at),
		"source_loads": doc.source_loads or ", ".join(sorted({row.load for row in doc.items if row.load})),
		"rows": [
			{
				"index": index,
				"cycle_id": row.pack,
				"set_id": row.set_unit,
				"set_name": row.set_name,
				"location": row.location,
				"location_name": row.location_name,
				"expiry": formatdate(row.expiry, "dd/mm/yyyy") if row.expiry else "",
				"load": row.load,
				"department": row.from_department_name or row.from_department,
				"hours": row.hours_at_department,
				"checks": _checklist(row.checklist),
			}
			for index, row in enumerate(doc.items, start=1)
		],
		"pack_count": cint(doc.pack_count) or len(doc.items),
		"trace_qr": trace_qr(doc.name),
		"printed_at": _stamp(frappe.utils.now_datetime()),
		"printed_by": frappe.db.get_value("User", frappe.session.user, "full_name") or frappe.session.user,
	}
