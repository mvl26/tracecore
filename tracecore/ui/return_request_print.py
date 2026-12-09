"""Dữ liệu cho Print Format ``TC Dirty Return Request`` (phiếu yêu cầu tiệt trùng, FEAT-106, A-167 P8, FR-M2-26.4).

Ở module ``ui`` (lớp trình bày) như ``issue_print``: cần token giao diện của ``instrument.count_sheet`` mà M2 không được
import. QR chứa số phiếu trần (``YC-YYYY-#####``, ADR-004) để KTV quét tại T1 bằng máy quét mã vạch.
"""

import base64

import frappe
from frappe import _
from frappe.utils import get_datetime

from tracecore.core import qr
from tracecore.instrument.count_sheet import DATETIME_FORMAT, token_values

DOCTYPE = "Dirty Return Request"


def _stamp(value):
	return get_datetime(value).strftime(DATETIME_FORMAT) if value else ""


def request_qr(name: str) -> str:
	"""Ảnh QR (data URI PNG, sinh tại server bằng ``core.qr``) chứa số phiếu trần."""
	png = qr.qr_png(name, module_px=6, margin_px=16)
	return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def tc_return_request_context(name: str) -> dict:
	"""Ngữ cảnh in một phiếu. Cổng khoa (R08 không đọc Desk) kiểm phạm vi khoa rồi bật
	``frappe.flags.ignore_print_permissions``; in từ Desk thì cần quyền đọc phiếu."""
	doc = frappe.get_doc(DOCTYPE, name)
	if not frappe.flags.ignore_print_permissions:
		doc.check_permission("read")
	return {
		"tc": token_values(),
		"name": doc.name,
		"department_name": doc.department_name or doc.department,
		"requested_at": _stamp(doc.requested_at),
		"requested_by": doc.requested_by_name or doc.requested_by,
		"priority": _(doc.priority or "Normal", context=DOCTYPE),
		"urgent": doc.priority == "Urgent",
		"needed_by": _stamp(doc.needed_by),
		"cancelled": doc.docstatus == 2,
		"cancel_reason": doc.cancel_reason,
		"sets": [
			{
				"set_id": row.set_unit,
				"set_name": row.set_name or row.set_type,
				"condition": _(row.return_condition, context="Dirty Return"),
			}
			for row in doc.items
		],
		"untracked": [
			{"description": row.description, "qty": row.qty, "note": row.note} for row in doc.untracked_items
		],
		"qr": request_qr(doc.name),
	}
