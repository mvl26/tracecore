"""Khấu hao và tuổi thọ từng bộ dụng cụ (FEAT-108, FR-M9-40, A-169)."""

from frappe import _

from tracecore.admin_reports import cssd_reports


def _columns():
	return [
		{
			"fieldname": "set_unit",
			"label": _("Set ID"),
			"fieldtype": "Link",
			"options": "Set Unit",
			"width": 170,
		},
		{"fieldname": "set_type_name", "label": _("Set Type"), "fieldtype": "Data", "width": 180},
		{
			"fieldname": "department",
			"label": _("Department"),
			"fieldtype": "Link",
			"options": "Department",
			"width": 150,
		},
		{"fieldname": "commissioned_on", "label": _("In Use Since"), "fieldtype": "Date", "width": 110},
		{"fieldname": "age_days", "label": _("Age (Days)"), "fieldtype": "Int", "width": 90},
		{"fieldname": "cycles_used", "label": _("Cycles Used"), "fieldtype": "Int", "width": 90},
		{"fieldname": "max_cycles", "label": _("Maximum Cycles"), "fieldtype": "Int", "width": 90},
		{"fieldname": "remaining", "label": _("Cycles Remaining"), "fieldtype": "Int", "width": 90},
		{"fieldname": "remaining_percent", "label": _("Remaining (%)"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "cycles_per_month", "label": _("Cycles per Month"), "fieldtype": "Float", "width": 90},
		{"fieldname": "expected_end", "label": _("Expected End of Life"), "fieldtype": "Date", "width": 120},
		{"fieldname": "repairs", "label": _("Repairs"), "fieldtype": "Int", "width": 80},
		{"fieldname": "replacements", "label": _("Instruments Replaced"), "fieldtype": "Int", "width": 100},
	]


def execute(filters=None):
	return _columns(), cssd_reports.life_rows(filters)
