"""Cơ số min/max kho vô khuẩn theo loại bộ (M8, FEAT-105 T3, FR-M8-05, AC-105-2, A-167 P10).

``Par Level`` kiểu ``Sterile Stock`` đặt ngưỡng số gói **Trong kho vô khuẩn còn hạn** của một loại bộ. Job hằng giờ
so tồn với ngưỡng và báo Thiếu hụt / Dư thừa tới R02, R06 qua ``core.notification``. Chốt (a) ngày 01/12/2026: cảnh báo
cùng loại bộ đang mở thì không báo lặp; chỉ báo lại khi đã hết rồi tái phát. Trạng thái "đang mở" nằm ngay trên Par
Level (``stock_alert``) chứ không suy từ thông báo, vì người nhận đọc thông báo không được làm mở lại cảnh báo.
Module không import M2: đọc ``Pack`` theo tên DocType.
"""

import frappe
from frappe import _
from frappe.utils import cint, now_datetime, today

from tracecore.core import notification
from tracecore.par.config import KIND_STERILE

SHORTAGE = "Shortage"
EXCESS = "Excess"
EVENTS = {SHORTAGE: "STERILE_STOCK_SHORTAGE", EXCESS: "STERILE_STOCK_EXCESS"}
IN_STOCK = "In Sterile Stock"


def count_in_stock(set_types=None) -> dict:
	"""``{loại bộ: số gói}`` đang Trong kho vô khuẩn và còn hạn (``expiry`` ≥ hôm nay; A-10 D5: quá hạn = hạn < hôm nay)."""
	filters = {"status": IN_STOCK, "expiry": [">=", today()]}
	if set_types is not None:
		set_types = list(set_types)
		if not set_types:
			return {}
		filters["set_type"] = ["in", set_types]
	rows = frappe.get_all(
		"Pack", filters=filters, fields=["set_type", "count(name) as qty"], group_by="set_type"
	)
	return {row.set_type: cint(row.qty) for row in rows}


def evaluate(par, qty: int) -> str | None:
	"""``Shortage`` khi dưới tối thiểu, ``Excess`` khi trên tối đa, ngược lại ``None``."""
	if qty < cint(par.min_qty):
		return SHORTAGE
	if qty > cint(par.max_qty):
		return EXCESS
	return None


def status(set_type: str | None = None) -> dict:
	"""Trạng thái cảnh báo hiện tại: ``{loại bộ: {state, qty, min, max, since}}`` (T4 gợi ý, T6 dashboard dùng lại)."""
	filters = {"par_kind": KIND_STERILE, "target_doctype": "Instrument Set Type", "is_active": 1}
	if set_type:
		filters["target"] = set_type
	rows = frappe.get_all(
		"Par Level",
		filters=filters,
		fields=["target", "stock_alert", "sterile_qty", "min_qty", "max_qty", "stock_alert_since"],
	)
	result = {
		row.target: {
			"state": row.stock_alert or None,
			"qty": cint(row.sterile_qty),
			"min": cint(row.min_qty),
			"max": cint(row.max_qty),
			"since": row.stock_alert_since,
		}
		for row in rows
	}
	return result.get(set_type) or {} if set_type else result


def _subject(state, set_type, qty, par) -> str:
	if state == SHORTAGE:
		return _("Sterile stock of {0}: {1} packs, minimum {2}").format(set_type, qty, par.min_qty)
	return _("Sterile stock of {0}: {1} packs, maximum {2}").format(set_type, qty, par.max_qty)


def _apply(par, qty) -> str | None:
	"""Đưa một Par Level về trạng thái mới; trả trạng thái sau cùng."""
	active = cint(par.is_active)
	new = evaluate(par, qty) if active else None
	old = par.stock_alert or None
	ref = frappe._dict(doctype="Par Level", name=par.name)
	if old and old != new:  # hết cảnh báo hoặc đổi loại: đóng cảnh báo cũ
		notification.resolve(EVENTS[old], "Par Level", par.name)
	values = {"sterile_qty": qty, "stock_checked_at": now_datetime()}
	if new != old:
		values["stock_alert"] = new
		values["stock_alert_since"] = now_datetime() if new else None
	frappe.db.set_value("Par Level", par.name, values, update_modified=False)
	if new and new != old:
		notification.emit(EVENTS[new], ref, _subject(new, par.target, qty, par))
	return new


def run_hourly() -> dict:
	"""Cron mỗi giờ: so tồn kho vô khuẩn với mọi Par Level Sterile Stock; trả ``{loại bộ: trạng thái}``."""
	pars = frappe.get_all(
		"Par Level",
		filters={"par_kind": KIND_STERILE, "target_doctype": "Instrument Set Type"},
		fields=["name", "target", "min_qty", "max_qty", "is_active", "stock_alert"],
	)
	pars = [par for par in pars if cint(par.is_active) or par.stock_alert]
	counts = count_in_stock({par.target for par in pars})
	result = {}
	for par in pars:
		frappe.db.savepoint("sterile_stock")
		try:
			result[par.target] = _apply(par, counts.get(par.target, 0))
		except Exception:
			frappe.db.rollback(save_point="sterile_stock")
			frappe.log_error(title=f"FEAT-105 T3 sterile stock {par.name}")
	return result
