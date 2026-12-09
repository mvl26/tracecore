"""Xuất Excel ngay trong khu Giám sát tuân thủ (FR-M12-14: báo cáo tuân thủ; FR-M12-12: hóa chất quý).

Màn trong khu tải file bằng RPC GET trả nhị phân, không mở trang báo cáo Desk. Số liệu lấy từ chính Script Report
(``execute``) nên giống hệt báo cáo; quyền theo vai trò của Report (``Report.is_permitted``).
"""

import frappe
from frappe import _
from frappe.utils import now_datetime

EXCEL_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def require_report(report):
	if not frappe.get_doc("Report", report).is_permitted():
		raise frappe.PermissionError(_("You are not allowed to export {0}.").format(_(report)))


def _cell(value):
	if value is None:
		return ""
	if isinstance(value, int | float | str):
		return value
	return str(value)


def build(columns, data, title, stem):
	"""``(tên file, bytes)`` của bảng: dòng đầu là nhãn cột, mỗi dòng một bản ghi của báo cáo."""
	from frappe.utils.xlsxutils import make_xlsx

	header = [column["label"] for column in columns]
	rows = [[_cell((row or {}).get(column["fieldname"])) for column in columns] for row in data]
	content = make_xlsx([header, *rows], (_(title) or "Data")[:31]).getvalue()
	return f"{stem}-{now_datetime().strftime('%Y%m%d-%H%M')}.xlsx", content


def respond(name, content):
	frappe.local.response["type"] = "binary"
	frappe.local.response["filename"] = name
	frappe.local.response["filecontent"] = content
