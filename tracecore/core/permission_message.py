"""Lý do bị chặn quyền dạng chữ thường (A-175).

Frappe ghi lý do từ chối (User Permission theo khoa, nhân viên…) vào ``message_log`` hoặc ``frappe.flags.error_message``
dưới dạng HTML (``<br>``, ``<strong>``). Màn trong khu cần câu chữ thường, nối các dòng bằng dấu chấm.
"""

import re

import frappe
from frappe import _
from frappe.utils import strip_html

_BREAK = re.compile(r"\s*<br\s*/?>\s*", re.IGNORECASE)
_SPACE = re.compile(r"\s+")


def to_text(message):
	"""HTML của thông báo Frappe → một câu chữ thường; ``<br>`` thành ``. ``."""
	if not message:
		return ""
	parts = [_SPACE.sub(" ", strip_html(part)).strip() for part in _BREAK.split(str(message))]
	parts = [part for part in parts if part]
	for index, part in enumerate(parts[:-1]):
		if part[-1] not in ".!?:":
			parts[index] = part + "."
	return " ".join(parts)


def _logged():
	for row in reversed(frappe.local.message_log or []):
		if isinstance(row, str):
			row = frappe.parse_json(row)
		text = to_text((row or {}).get("message") if isinstance(row, dict) else "")
		if text:
			return text
	return ""


def missing_right(doctype, ptype="read"):
	"""Câu "không có quyền <thao tác> <DocType>" khi Frappe không ghi lý do (kiểm quyền mức DocType); rỗng nếu thiếu
	DocType."""
	if not doctype:
		return ""
	sentences = {
		"read": _("You do not have the right to view {0}."),
		"write": _("You do not have the right to edit {0}."),
		"create": _("You do not have the right to create {0}."),
		"submit": _("You do not have the right to submit {0}."),
		"cancel": _("You do not have the right to cancel {0}."),
		"amend": _("You do not have the right to amend {0}."),
		"delete": _("You do not have the right to delete {0}."),
	}
	return sentences.get(ptype or "read", sentences["write"]).format(_(doctype))


def denial_reason():
	"""Lý do bị chặn gần nhất (message_log, rồi ``frappe.flags.error_message``); rỗng nếu không có."""
	return _logged() or to_text(frappe.flags.get("error_message"))
