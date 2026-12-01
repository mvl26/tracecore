"""Cơ số min/max kho vô khuẩn theo loại bộ (M8, FEAT-105 T3, FR-M8-05, AC-105-2, A-167 P10).

``Par Level`` kiểu ``Sterile Stock`` đặt ngưỡng số gói **Trong kho vô khuẩn còn hạn** của một loại bộ. Job hằng giờ
so tồn với ngưỡng và báo Thiếu hụt / Dư thừa tới R02, R06 qua ``core.notification``. Chốt (a) ngày 01/12/2026: cảnh báo
cùng loại bộ đang mở thì không báo lặp; chỉ báo lại khi đã hết rồi tái phát. Trạng thái "đang mở" nằm ngay trên Par
Level (``stock_alert``) chứ không suy từ thông báo, vì người nhận đọc thông báo không được làm mở lại cảnh báo.
Module không import M2: đọc ``Pack`` theo tên DocType; tồn khoa và khoa nhận phiếu hỏi M2 qua hook.
"""

import frappe
from frappe import _
from frappe.utils import cint, now_datetime, today

from tracecore.core import extension, notification
from tracecore.par.config import KIND_STERILE, KIND_STOCK
from tracecore.par.stock import par_limit

SHORTAGE = "Shortage"
EXCESS = "Excess"
EVENTS = {SHORTAGE: "STERILE_STOCK_SHORTAGE", EXCESS: "STERILE_STOCK_EXCESS"}
IN_STOCK = "In Sterile Stock"
HOOK_ISSUED_PACKS = "tracecore_department_issued_packs"
HOOK_LAST_DEPARTMENT = "tracecore_last_issue_department"
WAITING_STATUSES = ("Reprocess", "Awaiting Receipt")  # bộ đang chờ xử lý / chờ tiếp nhận về CSSD
REASON_WAITING = "Waiting"
REASON_OVER_PAR = "Over Par"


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


def open_alerts() -> list:
	"""Cảnh báo Thiếu/Dư đang mở (``stock_alert`` khác trống) của Par Level ``Sterile Stock`` cho dashboard (T6, FR-M8-05).

	Trả ``[{par_level, set_type, state, qty, min_qty, max_qty, since}]``, cũ nhất trước. Chỉ đọc.
	"""
	rows = frappe.get_all(
		"Par Level",
		filters={
			"par_kind": KIND_STERILE,
			"target_doctype": "Instrument Set Type",
			"is_active": 1,
			"stock_alert": ["in", [SHORTAGE, EXCESS]],
		},
		fields=["name", "target", "stock_alert", "sterile_qty", "min_qty", "max_qty", "stock_alert_since"],
		order_by="stock_alert_since asc, name asc",
	)
	return [
		{
			"par_level": row.name,
			"set_type": row.target,
			"state": row.stock_alert,
			"qty": cint(row.sterile_qty),
			"min_qty": cint(row.min_qty),
			"max_qty": cint(row.max_qty),
			"since": row.stock_alert_since,
		}
		for row in rows
	]


def suggest(set_type: str, limit: int = 5) -> list:
	"""Gợi ý bộ **cùng loại** nên ưu tiên thu về / xử lý khi kho vô khuẩn thiếu (FR-M8-05.1, A-167 P10). Chỉ đọc.

	Thứ tự: (1) bộ đang chờ xử lý (``Reprocess``, ``Awaiting Receipt``), cũ nhất trước; (2) bộ của khoa có tồn khoa vượt
	ngưỡng cơ số (``Par Level`` Department Stock đang hiệu lực; khoa cấp cứu theo ``par_limit`` như T7), chỉ phần vượt,
	khoa vượt nhiều nhất trước. Tồn khoa theo C4 (gói ``Issued`` trong phiếu cấp phát đã ghi sổ) và khoa của bộ là
	khoa nhận phiếu gần nhất, lấy từ M2 qua hook (không import M2). Trả ``[{set_unit, department, status, reason}]``
	tối đa ``limit`` phần tử; không đổi trạng thái Set Unit (chỉ ``core.step_gate`` được đổi).
	"""
	limit = cint(limit)
	if not set_type or limit <= 0:
		return []
	waiting = frappe.get_all(
		"Set Unit",
		filters={"set_type": set_type, "status": ["in", WAITING_STATUSES]},
		fields=["name", "status"],
		order_by="modified asc, name asc",
		limit=limit,
	)
	last = _first_dict(HOOK_LAST_DEPARTMENT, [unit.name for unit in waiting])
	rows = [
		{
			"set_unit": unit.name,
			"department": last.get(unit.name),
			"status": unit.status,
			"reason": REASON_WAITING,
		}
		for unit in waiting
	]
	if len(rows) < limit:
		rows += _over_par(set_type, limit - len(rows))
	return rows


def _first_dict(hook, *args):
	for result in extension.run(hook, *args):
		if isinstance(result, dict):
			return result
	return {}


def _over_par(set_type, limit) -> list:
	pars = frappe.get_all(
		"Par Level",
		filters={
			"par_kind": KIND_STOCK,
			"target_doctype": "Instrument Set Type",
			"target": set_type,
			"is_active": 1,
		},
		fields=["department", "max_qty", "over_percent", "is_emergency_dept"],
	)
	allowed = {
		par.department: par_limit(par.max_qty, par.over_percent, par.is_emergency_dept)
		for par in pars
		if par.department
	}
	if not allowed:
		return []
	by_dept = {}
	for result in extension.run(HOOK_ISSUED_PACKS, set_type):
		for row in result if isinstance(result, list) else []:
			if row["department"] in allowed:
				by_dept.setdefault(row["department"], []).append(row)
	over = {dept: len(rows) - allowed[dept] for dept, rows in by_dept.items() if len(rows) > allowed[dept]}
	status = {
		row.name: row.status
		for row in frappe.get_all(
			"Set Unit",
			filters={"name": ["in", [r["set_unit"] for d in over for r in by_dept[d] if r["set_unit"]]]},
			fields=["name", "status"],
		)
	}
	result = []
	for dept in sorted(over, key=lambda d: (-over[d], d)):
		picked = [row for row in by_dept[dept] if row["set_unit"] in status][: over[dept]]
		result += [
			{
				"set_unit": row["set_unit"],
				"department": dept,
				"status": status[row["set_unit"]],
				"reason": REASON_OVER_PAR,
			}
			for row in picked
		]
	return result[:limit]


def _suggestion_message(set_type, shortfall) -> str | None:
	"""Nội dung gợi ý đính kèm cảnh báo Thiếu hụt; ``None`` khi không có bộ nào để gợi ý."""
	rows = suggest(set_type, limit=max(cint(shortfall), 1))
	if not rows:
		return None
	label = {REASON_WAITING: _("waiting to be processed"), REASON_OVER_PAR: _("over the department par")}
	lines = [f"{row['set_unit']} · {row['department'] or '-'} · {label[row['reason']]}" for row in rows]
	return _("Sets of the same type to bring back or process first:") + "\n" + "\n".join(lines)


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
		message = _suggestion_message(par.target, cint(par.min_qty) - qty) if new == SHORTAGE else None
		notification.emit(EVENTS[new], ref, _subject(new, par.target, qty, par), message=message)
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
