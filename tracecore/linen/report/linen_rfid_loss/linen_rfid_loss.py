"""Linen RFID Loss: hao hụt đồ vải RFID theo khoa (FEAT-126, A-177; FR-M3-19; BRU-LIN-012; SCR-89).

Xuất Excel dùng nút Export có sẵn của Script Report. Kỳ không có dữ liệu thì chỉ có dòng tổng bằng 0.
"""

import frappe
from frappe import _
from frappe.utils import getdate, today

from tracecore.linen import rfid

NUMBERS = ("items", "missing", "missing_in_period", "retired_in_period", "near_eol")


def _columns():
	def number(fieldname, label, fieldtype="Int", width=120):
		return {"fieldname": fieldname, "label": label, "fieldtype": fieldtype, "width": width}

	return [
		{
			"fieldname": "department",
			"label": _("Department"),
			"fieldtype": "Link",
			"options": "Department",
			"width": 180,
		},
		number("items", _("Pieces in Use")),
		number("missing", _("Suspected Missing")),
		number("loss_pct", _("Loss (%)"), "Float"),
		number("missing_in_period", _("Missing in Period")),
		number("retired_in_period", _("Retired in Period")),
		number("avg_washes", _("Average Washes"), "Float"),
		number("near_eol", _("Near End of Life")),
	]


def _total(rows):
	total = {"department": _("Total")}
	for key in NUMBERS:
		total[key] = sum(row[key] for row in rows)
	total["loss_pct"] = round(100 * total["missing"] / total["items"], 1) if total["items"] else 0
	weighted = sum(row["avg_washes"] * row["items"] for row in rows)
	total["avg_washes"] = round(weighted / total["items"], 1) if total["items"] else 0
	return total


def execute(filters=None):
	filters = frappe._dict(filters or {})
	from_date = getdate(filters.get("from_date") or today())
	to_date = getdate(filters.get("to_date") or today())
	rows = rfid.loss_rows(from_date, to_date, filters.get("department"))
	total = _total(rows)
	summary = [
		{"label": _("Pieces in Use"), "value": total["items"], "datatype": "Int", "indicator": "blue"},
		{"label": _("Suspected Missing"), "value": total["missing"], "datatype": "Int", "indicator": "red"},
		{"label": _("Loss (%)"), "value": total["loss_pct"], "datatype": "Float", "indicator": "orange"},
		{
			"label": _("Near End of Life"),
			"value": total["near_eol"],
			"datatype": "Int",
			"indicator": "orange",
		},
	]
	return _columns(), [*rows, total], None, None, summary
