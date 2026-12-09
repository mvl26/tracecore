"""Việc đang chờ và đối chiếu theo tháng cho khu Giặt là - Đồ vải trên Page tc-flow (FEAT-114, A-171; FR-M9-46,
FR-M9-46.2; AC-114-4, AC-114-5; BRU-LIN-004).

Chỉ đọc. Số liệu thu - trả - hủy, tồn khoa và định mức dùng lại `linen.reconcile` (cùng quy tắc với màn cấp phát và
báo cáo Linen Reconciliation); chỉ phiếu đã ghi sổ được tính.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint, flt, get_last_day, getdate
from frappe.utils import today as current_date

from tracecore.linen import laundry
from tracecore.linen import reconcile as flows

LIMIT = 20  # số dòng tối đa của mỗi danh sách chờ
MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def _labels(departments):
	if not departments:
		return {}
	return dict(
		frappe.get_all(
			"Department",
			filters={"name": ["in", list(departments)]},
			fields=["name", "department_name"],
			as_list=True,
		)
	)


def collected_today(on=None):
	"""Phiếu thu gom đã ghi sổ trong ngày `on` (mặc định hôm nay), mới nhất trước, kèm cờ có đồ nhiễm."""
	day = getdate(on or current_date())
	rows = frappe.get_all(
		"Linen Collection",
		filters={"docstatus": 1, "collected_at": ["between", [f"{day} 00:00:00", f"{day} 23:59:59"]]},
		fields=["name", "department", "department_name", "collected_at", "total_qty", "total_weight_kg"],
		order_by="collected_at desc",
		limit=LIMIT,
	)
	dirty = set(
		frappe.get_all(
			"Linen Collection Line",
			filters={"parent": ["in", [row.name for row in rows] or [""]], "contaminated": 1},
			pluck="parent",
		)
	)
	return [
		{
			"name": row.name,
			"department": row.department,
			"department_name": row.department_name or row.department,
			"collected_at": str(row.collected_at),
			"total_qty": cint(row.total_qty),
			"total_weight_kg": flt(row.total_weight_kg, 3),
			"contaminated": row.name in dirty,
		}
		for row in rows
	]


def batches():
	"""Lô Đang chạy và lô Không đạt chưa có lô giặt lại (UC-17 A1)."""
	fields = [
		"name",
		"batch_type",
		"status",
		"weight_kg",
		"contaminated",
		"equipment",
		"vendor",
		"started_at",
	]

	def view(row):
		return {
			**row,
			"weight_kg": flt(row.weight_kg, 3),
			"contaminated": bool(row.contaminated),
			"started_at": str(row.started_at) if row.started_at else None,
		}

	running = frappe.get_all(
		laundry.DOCTYPE,
		filters={"status": laundry.RUNNING, "docstatus": ["<", 2]},
		fields=fields,
		order_by="started_at asc",
		limit=LIMIT,
	)
	failed = frappe.get_all(
		laundry.DOCTYPE,
		filters={"status": laundry.FAILED, "docstatus": 1},
		fields=fields,
		order_by="started_at desc",
	)
	redone = set(
		frappe.get_all(
			laundry.DOCTYPE,
			filters={"redo_of": ["in", [row.name for row in failed] or [""]], "docstatus": ["<", 2]},
			pluck="redo_of",
		)
	)
	return {
		"running": [view(row) for row in running],
		"failed": [view(row) for row in failed if row.name not in redone][:LIMIT],
	}


def outstanding():
	"""Khoa còn đồ vải chưa trả (thu - trả - hủy > 0) hoặc có loại tồn khoa dưới tối thiểu; dưới tối thiểu trước."""
	limits = flows.quotas()
	by_department = {}
	for (department, linen_type), entry in flows.flows().items():
		row = by_department.setdefault(department, {"unreturned": 0, "below_min": False})
		row["unreturned"] += entry["collected"] - entry["returned"] - entry["disposed"]
		minimum = (limits.get((department, linen_type)) or (None, None))[0]
		if minimum and flows.stock_of(entry) < minimum:
			row["below_min"] = True
	waiting = {name: row for name, row in by_department.items() if row["unreturned"] > 0 or row["below_min"]}
	labels = _labels(waiting)
	rows = [
		{"department": name, "department_name": labels.get(name) or name, **row}
		for name, row in waiting.items()
	]
	rows.sort(key=lambda row: (not row["below_min"], -row["unreturned"], row["department_name"]))
	return rows[:LIMIT]


def _month(month):
	value = (month or current_date()[:7]).strip()
	if not MONTH.match(value):
		frappe.throw(_("Month must be in the form YYYY-MM."), frappe.ValidationError)
	first = getdate(value + "-01")
	return value, first, get_last_day(first)


def reconcile(month=None):
	"""Đối chiếu thu - trả - hủy của tháng `month` ("YYYY-MM", mặc định tháng này) gộp theo khoa (FR-M9-46.2)."""
	value, first, last = _month(month)
	totals = {}
	for row in flows.rows(None, None, first, last):
		entry = totals.setdefault(row["department"], flows._empty())
		for key in entry:
			entry[key] += row[key]
	labels = _labels(totals)
	rows = []
	for department, entry in totals.items():
		if not (entry["collected"] or entry["returned"] or entry["disposed"]):
			continue
		rows.append(
			{
				"department": department,
				"department_name": labels.get(department) or department,
				"collected": entry["collected"],
				"returned": entry["returned"],
				"disposed": entry["disposed"],
				"variance": entry["collected"] - entry["returned"] - entry["disposed"],
				"variance_pct": round(flows.variance_ratio(entry) * 100, 1),
				"over": flows.over_variance(entry),
			}
		)
	rows.sort(key=lambda row: (not row["over"], row["department_name"]))
	return {"month": value, "from_date": str(first), "to_date": str(last), "rows": rows}


def today():
	"""Việc đang chờ của ba bước và số việc của từng mục rail (AC-114-4)."""
	collect = collected_today()
	laundry_rows = batches()
	issue = outstanding()
	over = [row for row in reconcile()["rows"] if row["over"]]
	return {
		"collect": collect,
		"laundry": laundry_rows,
		"issue": issue,
		"counts": {
			"collect": len(collect),
			"laundry": len(laundry_rows["running"]) + len(laundry_rows["failed"]),
			"issue": len(issue),
			"reconcile": len(over),
		},
	}
