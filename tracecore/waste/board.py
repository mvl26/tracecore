"""Việc đang chờ của khu Chất thải y tế trên Page tc-flow (FEAT-115, A-172; FR-M9-47, FR-M9-47.2; AC-115-4,
AC-115-5; BRU-WST-002).

Chỉ đọc. Hạn lưu và ngưỡng "sắp quá hạn" dùng lại `waste.storage` (cùng quy tắc với scheduler và màn kho); chỉ phiếu
đã ghi sổ được tính. Thao tác ghi vẫn qua RPC trạm chất thải (`tracecore.v1.waste.*`).
"""

import frappe
from frappe.utils import cint, date_diff, flt, get_datetime, getdate, now_datetime
from frappe.utils import today as current_date

from tracecore.waste import storage
from tracecore.waste.collection import COLLECTED, HELD
from tracecore.waste.storage import STORED

LIMIT = 30  # số dòng tối đa của mỗi danh sách chờ
CONTAINER = "Waste Container"
WAITING, DUE_SOON, OVERDUE = "waiting", "due_soon", "overdue"


def _labels(departments):
	names = [name for name in departments if name]
	if not names:
		return {}
	return dict(
		frappe.get_all(
			"Department",
			filters={"name": ["in", names]},
			fields=["name", "department_name"],
			as_list=True,
		)
	)


def _text(value):
	return str(value) if value else None


def collected_today(on=None):
	"""Phiếu thu gom đã ghi sổ trong ngày `on` (mặc định hôm nay), mới nhất trước, kèm cờ đã biên nhận với khoa."""
	day = getdate(on or current_date())
	rows = frappe.get_all(
		"Waste Collection",
		filters={"docstatus": 1, "collected_at": ["between", [f"{day} 00:00:00", f"{day} 23:59:59"]]},
		fields=[
			"name",
			"department",
			"department_name",
			"collected_at",
			"total_containers",
			"total_weight_kg",
			"held_kg",
			"acknowledged_by",
		],
		order_by="collected_at desc",
		limit=LIMIT,
	)
	return [
		{
			"name": row.name,
			"department": row.department,
			"department_name": row.department_name or row.department,
			"collected_at": _text(row.collected_at),
			"total_containers": cint(row.total_containers),
			"total_weight_kg": flt(row.total_weight_kg, 3),
			"held_kg": flt(row.held_kg, 3),
			"acknowledged": bool(row.acknowledged_by),
		}
		for row in rows
	]


def _bag(row, state, labels):
	return {
		"name": row.name,
		"waste_type": row.waste_type,
		"department": row.department,
		"department_name": labels.get(row.department) or row.department,
		"weight_kg": flt(row.weight_kg, 3),
		"collected_at": _text(row.collected_at),
		"storage_due": _text(row.storage_due),
		"storage_location": row.storage_location,
		"state": state,
	}


def storage_queue(now=None):
	"""Túi chờ nhập kho và túi đang lưu sắp quá hạn / quá hạn (FR-M10-03.3, .4): quá hạn trước, rồi sắp quá hạn, rồi
	túi chờ nhập kho; túi còn xa hạn không có."""
	now = get_datetime(now or now_datetime())
	percent = storage.thresholds()["warn_percent"]
	fields = [
		"name",
		"waste_type",
		"department",
		"weight_kg",
		"collected_at",
		"storage_due",
		"storage_location",
	]
	waiting = frappe.get_all(
		CONTAINER, filters={"status": COLLECTED}, fields=fields, order_by="collected_at asc"
	)
	stored = frappe.get_all(CONTAINER, filters={"status": STORED}, fields=fields, order_by="storage_due asc")
	labels = _labels({row.department for row in waiting + stored})
	late, soon = [], []
	for row in stored:
		if not row.storage_due or not row.collected_at:
			continue
		due = get_datetime(row.storage_due)
		if now >= due:
			late.append(_bag(row, OVERDUE, labels))
		elif now >= storage._warn_at(row.collected_at, due, percent):
			soon.append(_bag(row, DUE_SOON, labels))
	return (late + soon + [_bag(row, WAITING, labels) for row in waiting])[:LIMIT]


def stock(now=None):
	"""Tồn kho theo loại chất thải: số túi, kg, số túi quá hạn; loại có túi quá hạn đứng trước (UC-36 bước 2)."""
	now = get_datetime(now or now_datetime())
	by_type = {}
	for row in frappe.get_all(
		CONTAINER, filters={"status": STORED}, fields=["waste_type", "weight_kg", "storage_due"]
	):
		entry = by_type.setdefault(row.waste_type, {"bags": 0, "weight_kg": 0.0, "overdue": 0})
		entry["bags"] += 1
		entry["weight_kg"] += flt(row.weight_kg)
		if row.storage_due and now >= get_datetime(row.storage_due):
			entry["overdue"] += 1
	colors = dict(
		frappe.get_all(
			"Waste Type",
			filters={"name": ["in", list(by_type) or [""]]},
			fields=["name", "color_code"],
			as_list=True,
		)
	)
	rows = [
		{
			"waste_type": name,
			"color_code": colors.get(name),
			"bags": entry["bags"],
			"weight_kg": round(entry["weight_kg"], 3),
			"overdue": entry["overdue"],
		}
		for name, entry in by_type.items()
	]
	rows.sort(key=lambda row: (-row["overdue"], row["waste_type"]))
	return rows


def held():
	"""Túi bị giữ vì phân loại sai, chờ R02 mở trên Desk (FR-M10-02.4)."""
	rows = frappe.get_all(
		CONTAINER,
		filters={"status": HELD},
		fields=[
			"name",
			"waste_type",
			"department",
			"weight_kg",
			"collected_at",
			"collection",
			"misclass_note",
		],
		order_by="collected_at asc",
		limit=LIMIT,
	)
	labels = _labels({row.department for row in rows})
	return [
		{
			"name": row.name,
			"waste_type": row.waste_type,
			"department": row.department,
			"department_name": labels.get(row.department) or row.department,
			"weight_kg": flt(row.weight_kg, 3),
			"collected_at": _text(row.collected_at),
			"collection": row.collection,
			"misclass_note": row.misclass_note,
		}
		for row in rows
	]


def documents(on=None):
	"""Phiếu bàn giao đã ghi sổ còn chờ chứng từ CTNH, chờ lâu nhất trước (UC-36 A4, FR-M10-04.3)."""
	day = getdate(on or current_date())
	rows = frappe.get_all(
		"Waste Handover",
		filters={"docstatus": 1, "document_pending": 1},
		fields=["name", "vendor", "handover_at", "total_containers", "total_handover_kg"],
		order_by="handover_at asc",
		limit=LIMIT,
	)
	names = dict(
		frappe.get_all(
			"Waste Treatment Vendor",
			filters={"name": ["in", [row.vendor for row in rows] or [""]]},
			fields=["name", "vendor_name"],
			as_list=True,
		)
	)
	return [
		{
			"name": row.name,
			"vendor": row.vendor,
			"vendor_name": names.get(row.vendor) or row.vendor,
			"handover_at": _text(row.handover_at),
			"total_containers": cint(row.total_containers),
			"total_handover_kg": flt(row.total_handover_kg, 3),
			"days": date_diff(day, getdate(row.handover_at)) if row.handover_at else 0,
		}
		for row in rows
	]


def today():
	"""Việc đang chờ của ba bước, hai mục Theo dõi và số việc của từng mục rail (AC-115-4, AC-115-5)."""
	collect = collected_today()
	store = storage_queue()
	handover = stock()
	held_rows = held()
	pending = documents()
	return {
		"collect": collect,
		"store": store,
		"handover": handover,
		"held": held_rows,
		"documents": pending,
		"counts": {
			"collect": len(collect),
			"store": len(store),
			"handover": sum(row["bags"] for row in handover),
			"held": len(held_rows),
			"documents": len(pending),
		},
	}
