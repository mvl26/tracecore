"""An toàn lưu kho: gói quá hạn, sắp hết hạn, lưu quá số ngày (FEAT-108, FR-M9-41, A-169)."""

from frappe import _

from tracecore.admin_reports import cssd_reports

PLACES = {cssd_reports.STORE: "Sterile store", cssd_reports.DEPARTMENT: "Department"}


def _columns():
	return [
		{
			"fieldname": "cycle_id",
			"label": _("Cycle ID"),
			"fieldtype": "Link",
			"options": "Pack",
			"width": 190,
		},
		{"fieldname": "set_type_name", "label": _("Set Type"), "fieldtype": "Data", "width": 170},
		{"fieldname": "place_kind_label", "label": _("Location Type"), "fieldtype": "Data", "width": 120},
		{"fieldname": "location_name", "label": _("Shelf"), "fieldtype": "Data", "width": 120},
		{"fieldname": "department_name", "label": _("Holding Department"), "fieldtype": "Data", "width": 150},
		{"fieldname": "expiry", "label": _("Expiry"), "fieldtype": "Date", "width": 100},
		{"fieldname": "days_left", "label": _("Days Left"), "fieldtype": "Int", "width": 80},
		{"fieldname": "stored_days", "label": _("Days Stored"), "fieldtype": "Int", "width": 90},
		{"fieldname": "problem", "label": _("Problem"), "fieldtype": "Data", "width": 160},
		{"fieldname": "action", "label": _("Action Needed"), "fieldtype": "Data", "width": 260},
	]


def execute(filters=None):
	rows = cssd_reports.safety_rows(filters)
	for row in rows:
		row["place_kind_label"] = _(PLACES[row["place_kind"]])
	return _columns(), rows
