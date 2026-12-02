"""Tồn kho thời gian thực theo loại bộ x vị trí, so với cơ số (FEAT-108, FR-M9-38, A-169).

Dữ liệu ở `admin_reports.cssd_reports.stock_rows`; JS tự làm mới 60 giây.
"""

from frappe import _

from tracecore.admin_reports import cssd_reports

PLACES = {
	cssd_reports.STORE: "Sterile store",
	cssd_reports.PROCESSING: "Processing station",
	cssd_reports.AWAITING_RECEIPT: "Awaiting receipt",
	cssd_reports.DEPARTMENT: "Department",
}
PAR = {
	cssd_reports.OK: "Within par",
	cssd_reports.BELOW: "Below minimum",
	cssd_reports.ABOVE: "Above maximum",
}


def _columns():
	return [
		{"fieldname": "set_type_name", "label": _("Set Type"), "fieldtype": "Data", "width": 200},
		{"fieldname": "place_kind_label", "label": _("Location Type"), "fieldtype": "Data", "width": 150},
		{"fieldname": "place_name", "label": _("Location"), "fieldtype": "Data", "width": 180},
		{"fieldname": "qty", "label": _("Packs / Sets"), "fieldtype": "Int", "width": 100},
		{"fieldname": "nearest_expiry", "label": _("Earliest Expiry"), "fieldtype": "Date", "width": 110},
		{"fieldname": "min_qty", "label": _("Par Minimum"), "fieldtype": "Int", "width": 100},
		{"fieldname": "max_qty", "label": _("Par Maximum"), "fieldtype": "Int", "width": 100},
		{"fieldname": "par_status_label", "label": _("Against Par"), "fieldtype": "Data", "width": 130},
	]


def execute(filters=None):
	rows = cssd_reports.stock_rows(filters)
	for row in rows:
		row["place_kind_label"] = _(PLACES[row["place_kind"]])
		row["par_status_label"] = _(PAR[row["par_status"]]) if row.get("par_status") else ""
	return _columns(), rows
