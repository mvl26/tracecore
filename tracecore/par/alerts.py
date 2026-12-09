"""Cảnh báo khấu hao: bộ sắp hết cơ số chu trình hiện ở chuông PDA của R02 (M8, FEAT-105 T6, FR-M9-10.2, FR-M8-03,
AC-105-3, A-167 P10).

Hook ``tracecore_after_release`` chạy sau khi ``core.step_gate.count_cycle`` đã +1 chu trình. Bộ vào vùng cảnh báo
(``par.check.evaluate`` trả ``warn`` hoặc ``blocked``, kể cả khi chỉ một dụng cụ trong bộ chạm ngưỡng) thì báo một lần
qua ``core.notification``. Không báo lặp: đã có thông báo của bộ này sau lần Par Override được duyệt gần nhất (hoặc đã có
thông báo nếu bộ chưa từng được ghi đè); sau khi ghi đè mở thêm chu trình thì chạm ngưỡng lại sẽ báo lại. Lỗi gửi chỉ ghi
Error Log, không làm hỏng giải phóng mẻ.
"""

import frappe
from frappe import _

from tracecore.core import notification
from tracecore.par import check

EVENT = "SET_PAR_NEAR_LIMIT"
STATES = ("warn", "blocked")


def _last_override_at(set_unit):
	"""Thời điểm duyệt Par Override gần nhất của bộ (Approved/Expired), hoặc None."""
	rows = frappe.get_all(
		"Par Override",
		filters={"set_unit": set_unit, "docstatus": 1, "status": ["in", ["Approved", "Expired"]]},
		pluck="decided_at",
		order_by="decided_at desc",
		limit=1,
	)
	return rows[0] if rows and rows[0] else None


def _already_alerted(set_unit) -> bool:
	filters = {
		"event_code": EVENT,
		"ref_doctype": "Set Unit",
		"ref_name": set_unit,
		"channel": notification.IN_APP,
	}
	since = _last_override_at(set_unit)
	if since:
		filters["creation"] = [">=", since]
	return bool(frappe.db.exists("Notification Delivery", filters))


def _message(result) -> str:
	lines = [_("Warning threshold: {0} cycles left.").format(result["warn_at"])]
	for row in result["instruments"]:
		lines.append(
			_("Instrument {0}: {1} cycles left").format(
				row["instrument_name"] or row["instrument"], row["remaining"]
			)
		)
	return "\n".join(lines)


def on_set_released(ctx: dict) -> None:
	"""Hook ``tracecore_after_release`` (ctx ``{set_unit, set_type, cycle_id, …}``): báo R02 khi bộ vào vùng cảnh báo."""
	set_unit = ctx.get("set_unit")
	if not set_unit:
		return
	try:
		result = check.evaluate(set_unit)
		if result["state"] not in STATES or _already_alerted(set_unit):
			return
		set_id = frappe.db.get_value("Set Unit", set_unit, "set_id") or set_unit
		remaining = result["remaining"]
		subject = _("Set {0} ({1}) has {2} cycles left").format(
			set_id, ctx.get("set_type") or "-", "-" if remaining is None else remaining
		)
		notification.emit(
			EVENT, frappe._dict(doctype="Set Unit", name=set_unit), subject, message=_message(result)
		)
	except Exception:
		frappe.log_error(title=f"FEAT-105 T6 par alert {set_unit}")
