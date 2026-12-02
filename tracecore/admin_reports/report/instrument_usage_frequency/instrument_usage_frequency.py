"""Tần suất sử dụng / xử lý theo loại bộ trong kỳ, xếp hạng Top N (FEAT-108, FR-M9-39, A-169)."""

from frappe import _

from tracecore.admin_reports import cssd_reports


def _columns():
	return [
		{"fieldname": "rank", "label": _("Rank"), "fieldtype": "Int", "width": 70},
		{"fieldname": "set_type_name", "label": _("Set Type"), "fieldtype": "Data", "width": 200},
		{"fieldname": "set_count", "label": _("Sets"), "fieldtype": "Int", "width": 80},
		{"fieldname": "cycles", "label": _("Sterilization Cycles"), "fieldtype": "Int", "width": 120},
		{"fieldname": "uses", "label": _("Patient Uses"), "fieldtype": "Int", "width": 110},
		{"fieldname": "returned_unused", "label": _("Returned Unused"), "fieldtype": "Int", "width": 120},
		{
			"fieldname": "turnover",
			"label": _("Turnover (Cycles per Set)"),
			"fieldtype": "Float",
			"width": 150,
		},
		{
			"fieldname": "avg_cycle_days",
			"label": _("Average Days per Cycle"),
			"fieldtype": "Float",
			"width": 150,
		},
	]


def execute(filters=None):
	return _columns(), cssd_reports.usage_rows(filters)
