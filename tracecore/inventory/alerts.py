"""Cảnh báo tồn dưới tối thiểu, lô sắp hết hạn, vật tư thiếu cấu hình và đề nghị mua một chạm (FEAT-043; FR-M6-06, .1-.3;
UC-26 bước 6, E3; architecture A-52 C7-C12).

Tồn tối thiểu theo kho là bảng `reorder_levels` của Item (FEAT-041); vật tư xét là Item nhóm CSSD (`tc_item_group_cssd`) đang
dùng. Vật tư chưa có mức tối thiểu không bị cảnh báo tồn mà vào danh sách "thiếu cấu hình". Job `run_daily` phát hai sự kiện
thông báo (email cho R09); `overview` là nguồn của Script Report `Stock Alerts` thay dashboard đến khi có FEAT-006.
"""

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, flt, getdate, now_datetime, today

from tracecore.core import notification
from tracecore.core.errors import Block, BlockedError
from tracecore.inventory import consume

EXPIRY_DAYS = 30  # FR-M6-06.1
BELOW_EVENT = "STOCK_BELOW_MIN"
ABOVE_EVENT = "STOCK_ABOVE_MAX"  # FEAT-105 (FR-M6-10)
EXPIRING_EVENT = "BATCH_EXPIRING"
REQUEST = "Material Request"


def _items():
	"""Item CSSD đang dùng và quản lý tồn: ``{tên: {"name", "item_name", "stock_uom"}}``."""
	rows = frappe.get_all(
		"Item",
		filters={"disabled": 0, "is_stock_item": 1, "tc_item_group_cssd": ["is", "set"]},
		fields=["name", "item_name", "stock_uom", "has_batch_no"],
		order_by="name asc",
	)
	return {row.name: row for row in rows}


def _levels():
	return frappe.get_all(
		"Item Reorder",
		filters={"parenttype": "Item", "warehouse_reorder_level": [">", 0]},
		fields=["name", "parent", "warehouse", "warehouse_reorder_level", "warehouse_reorder_qty"],
		order_by="parent asc, idx asc",
	)


def below_minimum():
	"""Cặp (vật tư, kho) có tồn thực tế dưới mức tối thiểu của kho: item, kho, tồn, tối thiểu, phần thiếu, số lượng nên mua."""
	items = _items()
	rows = []
	for level in _levels():
		if level.parent not in items:
			continue
		qty = flt(
			frappe.db.get_value(
				"Bin", {"item_code": level.parent, "warehouse": level.warehouse}, "actual_qty"
			)
		)
		minimum = flt(level.warehouse_reorder_level)
		if qty >= minimum:
			continue
		shortfall = flt(minimum - qty)
		rows.append(
			{
				"level": level.name,
				"item": level.parent,
				"item_name": items[level.parent].item_name,
				"warehouse": level.warehouse,
				"qty": qty,
				"minimum": minimum,
				"shortfall": shortfall,
				"reorder_qty": flt(level.warehouse_reorder_qty) or shortfall,
				"uom": items[level.parent].stock_uom,
			}
		)
	return rows


def _max_levels():
	"""Tồn tối đa đã đặt theo kho (``Item Reorder.tc_max_qty`` > 0); 0 hoặc trống = chưa đặt (FEAT-105, A-167 P10)."""
	return frappe.get_all(
		"Item Reorder",
		filters={"parenttype": "Item", "tc_max_qty": [">", 0]},
		fields=["name", "parent", "warehouse", "tc_max_qty"],
		order_by="parent asc, idx asc",
	)


def _bin_qty(pairs):
	"""Tồn thực tế ``{(vật tư, kho): số lượng}`` của các cặp, một truy vấn Bin cho mọi vật tư."""
	if not pairs:
		return {}
	rows = frappe.get_all(
		"Bin",
		filters={"item_code": ["in", sorted({item for item, _wh in pairs})]},
		fields=["item_code", "warehouse", "actual_qty"],
	)
	return {(row.item_code, row.warehouse): flt(row.actual_qty) for row in rows}


def above_maximum():
	"""Cặp (vật tư, kho) có tồn thực tế lớn hơn tồn tối đa của kho (bằng tối đa thì không cảnh báo): item, kho, tồn, tối đa, phần dư (FR-M6-10)."""
	items = _items()
	levels = [level for level in _max_levels() if level.parent in items]
	stock = _bin_qty([(level.parent, level.warehouse) for level in levels])
	rows = []
	for level in levels:
		qty = stock.get((level.parent, level.warehouse), 0.0)
		maximum = flt(level.tc_max_qty)
		if qty <= maximum:
			continue
		rows.append(
			{
				"level": level.name,
				"item": level.parent,
				"item_name": items[level.parent].item_name,
				"warehouse": level.warehouse,
				"qty": qty,
				"maximum": maximum,
				"excess": flt(qty - maximum),
				"uom": items[level.parent].stock_uom,
			}
		)
	return rows


def projected_over_max(additions):
	"""Cặp (vật tư, kho) sẽ vượt tồn tối đa sau khi nhập thêm.

	``additions``: ``{(vật tư, kho): số lượng theo đơn vị tồn}``. Trả danh sách ``{item, warehouse, qty_now, qty_after, maximum,
	excess}`` cho cặp có ``tồn hiện tại + nhập > tối đa`` (đúng bằng tối đa thì không). Chỉ đọc, dùng chung cho phiếu nhập
	Desk và nhập Excel; chỉ cảnh báo, không chặn (FR-M6-10, điểm chốt c1).
	"""
	pairs = [pair for pair, qty in (additions or {}).items() if flt(qty) > 0]
	if not pairs:
		return []
	wanted = set(pairs)
	levels = [level for level in _max_levels() if (level.parent, level.warehouse) in wanted]
	stock = _bin_qty([(level.parent, level.warehouse) for level in levels])
	rows = []
	for level in levels:
		pair = (level.parent, level.warehouse)
		now = stock.get(pair, 0.0)
		after = flt(now + flt(additions[pair]))
		maximum = flt(level.tc_max_qty)
		if after <= maximum:
			continue
		rows.append(
			{
				"item": level.parent,
				"warehouse": level.warehouse,
				"qty_now": now,
				"qty_after": after,
				"maximum": maximum,
				"excess": flt(after - maximum),
			}
		)
	return rows


def expiring_batches(days=EXPIRY_DAYS):
	"""Lô còn tồn có hạn trong `days` ngày tới hoặc đã quá hạn (``days_left`` âm), theo hạn tăng dần."""
	limit = getdate(add_days(today(), days))
	rows = {}
	for name, item in _items().items():
		if not item.has_batch_no:
			continue
		for lot in consume._stock_by_lot(name):
			if not lot.expiry or getdate(lot.expiry) > limit:
				continue
			row = rows.setdefault(
				lot.batch,
				{
					"item": name,
					"item_name": item.item_name,
					"batch": lot.batch,
					"expiry_date": getdate(lot.expiry),
					"days_left": date_diff(lot.expiry, today()),
					"qty": 0,
					"warehouse": lot.warehouse,
				},
			)
			row["qty"] += lot.qty
	return sorted(rows.values(), key=lambda row: (row["expiry_date"], row["batch"]))


def unconfigured_items():
	"""Item CSSD chưa có mức tồn tối thiểu ở kho nào (FR-M6-06.3): không cảnh báo tồn, chỉ liệt kê để cấu hình."""
	configured = {level.parent for level in _levels()}
	return [
		{"item": name, "item_name": item.item_name}
		for name, item in _items().items()
		if name not in configured
	]


def overview():
	return {
		"below_minimum": below_minimum(),
		"above_maximum": above_maximum(),
		"expiring": expiring_batches(),
		"unconfigured": unconfigured_items(),
	}


# --- job hằng ngày --------------------------------------------------------------------------------------------


def _send(event, doctype, name, subject):
	"""Báo R09 qua `core.notification`; lỗi gửi chỉ ghi Error Log, không dừng job. Trả True nếu gửi lỗi."""
	try:
		notification.emit(event, frappe._dict(doctype=doctype, name=name), subject)
	except Exception:
		frappe.log_error(title=f"FEAT-043 notify {event} {name}")
		return True
	return False


BELOW, ABOVE = "Below", "Above"
STATE_EVENTS = {BELOW: BELOW_EVENT, ABOVE: ABOVE_EVENT}


def _stock_subject(state, row):
	if state == BELOW:
		return _("{0} is below the minimum stock of warehouse {1}: {2} of {3}").format(
			row["item"], row["warehouse"], row["qty"], row["minimum"]
		)
	return _("{0} is above the maximum stock of warehouse {1}: {2} of {3}").format(
		row["item"], row["warehouse"], row["qty"], row["maximum"]
	)


def _sync_stock_alerts():
	"""Đưa trạng thái cảnh báo tồn (``Item Reorder.tc_stock_alert``) về đúng thực tế và báo **một lần** khi đổi trạng thái
	(FEAT-105 T6, AC-105-2: không gửi trùng; cùng luật điểm chốt (a) của kho vô khuẩn). Hết lệch hoặc đổi loại thì đóng
	thông báo cũ của vật tư, nhưng chỉ khi không còn kho nào của vật tư đó ở trạng thái cũ. Gửi lỗi thì không ghi trạng thái
	để lần chạy sau thử lại. Trả ``(đã báo Below, đã báo Above, số lỗi gửi)``.

	Đóng/mở dựa trên **thông báo đang mở** của vật tư chứ không chỉ dòng mức tồn: người dùng xóa rồi thêm lại dòng mức tồn
	(tên dòng đổi, mất trạng thái cũ) thì vẫn không báo trùng khi còn lệch, và vẫn đóng thông báo khi hết lệch."""
	wanted = {}
	for row in below_minimum():
		wanted.setdefault(row["level"], (BELOW, row))
	for row in above_maximum():
		wanted.setdefault(row["level"], (ABOVE, row))
	current = frappe.get_all(
		"Item Reorder",
		filters={"parenttype": "Item", "tc_stock_alert": ["in", [BELOW, ABOVE]]},
		fields=["name", "parent", "tc_stock_alert"],
	)
	for level in current:
		new = wanted.get(level.name, (None,))[0]
		if new != level.tc_stock_alert:
			frappe.db.set_value(
				"Item Reorder",
				level.name,
				{"tc_stock_alert": "", "tc_stock_alert_since": None},
				update_modified=False,
			)
	open_items = {state: _open_alert_items(event) for state, event in STATE_EVENTS.items()}
	sent = {BELOW: 0, ABOVE: 0}
	failed = 0
	state_now = {level.name: level.tc_stock_alert for level in current}
	for name, (state, row) in wanted.items():
		if state_now.get(name) == state:
			continue
		if row["item"] not in open_items[state]:  # vật tư đã có thông báo đang mở cùng loại thì không gửi lại
			if _send(STATE_EVENTS[state], "Item", row["item"], _stock_subject(state, row)):
				failed += 1
				continue
			open_items[state].add(row["item"])
			sent[state] += 1
		frappe.db.set_value(
			"Item Reorder",
			name,
			{"tc_stock_alert": state, "tc_stock_alert_since": now_datetime()},
			update_modified=False,
		)
	for state, items in open_items.items():
		for item in items:
			if not frappe.db.exists(
				"Item Reorder", {"parent": item, "parenttype": "Item", "tc_stock_alert": state}
			):
				notification.resolve(STATE_EVENTS[state], "Item", item)
	return sent[BELOW], sent[ABOVE], failed


def _open_alert_items(event):
	"""Vật tư đang có thông báo ``event`` chưa đọc trên chuông (của bất kỳ người nhận nào)."""
	return set(
		frappe.get_all(
			"Notification Delivery",
			filters={
				"event_code": event,
				"ref_doctype": "Item",
				"channel": notification.IN_APP,
				"status": "Sent",
			},
			pluck="ref_name",
			distinct=True,
		)
	)


def run_daily():
	"""Cron 06:00: báo vật tư dưới tồn tối thiểu hoặc vượt tồn tối đa khi mới lệch (không báo lặp mỗi ngày; FR-M6-06, FR-M6-10,
	AC-105-2) và từng lô sắp hết hạn còn tồn (FR-M6-06.1). ``below_minimum``/``above_maximum`` của kết quả là số cảnh báo
	mới phát trong lần chạy này."""
	below, above, failed = _sync_stock_alerts()
	summary = {
		"below_minimum": below,
		"above_maximum": above,
		"expiring": 0,
		"unconfigured": len(unconfigured_items()),
		"failed": failed,
	}
	for row in expiring_batches():
		summary["expiring"] += 1
		summary["failed"] += _send(
			EXPIRING_EVENT,
			"Batch",
			row["batch"],
			_("Batch {0} of {1} expires on {2} ({3} in stock)").format(
				row["batch"], row["item"], row["expiry_date"], row["qty"]
			),
		)
	return summary


# --- đề nghị mua một chạm (FR-M6-06.2) ------------------------------------------------------------------------


def _blocked(code, title, reason, action):
	return BlockedError(Block(code, title, reason, action))


def _open_request(item, warehouse):
	"""Đề nghị mua Purchase đang còn hiệu lực cho cặp (vật tư, kho): bản Nháp, hoặc đã ghi sổ nhưng chưa đặt/nhận đủ (không
	tạo thêm khi hàng đang về, tránh đặt trùng)."""
	names = frappe.get_all(
		"Material Request Item",
		filters={"item_code": item, "warehouse": warehouse, "docstatus": ["<", 2], "parenttype": REQUEST},
		pluck="parent",
		order_by="creation asc",
	)
	for name in dict.fromkeys(names):
		row = frappe.db.get_value(
			REQUEST,
			name,
			["material_request_type", "docstatus", "status", "per_ordered", "per_received"],
			as_dict=True,
		)
		if row.material_request_type != "Purchase":
			continue
		if row.docstatus == 0 or (
			row.status not in ("Stopped", "Cancelled", "Received", "Ordered")
			and flt(row.per_ordered) < 100
			and flt(row.per_received) < 100
		):
			return frappe.get_doc(REQUEST, name)
	return None


def create_purchase_request(item, warehouse):
	"""Tạo `Material Request` Mua Nháp một dòng cho cặp (vật tư, kho) đang dưới tồn tối thiểu; đã có Nháp mở thì trả lại nó."""
	valid = (
		isinstance(item, str)
		and isinstance(warehouse, str)
		and frappe.db.exists("Item", item)
		and frappe.db.exists("Warehouse", warehouse)
	)
	if not valid:
		raise _blocked(
			"PURCHASE_ITEM_INVALID",
			_("Item or warehouse is not valid"),
			_("Item {0} or warehouse {1} does not exist.").format(item or "-", warehouse or "-"),
			_("Choose the alert row again."),
		)
	row = next((r for r in below_minimum() if r["item"] == item and r["warehouse"] == warehouse), None)
	if not row:
		raise _blocked(
			"PURCHASE_NOT_NEEDED",
			_("Stock is not below the minimum"),
			_("{0} is not below its minimum stock in warehouse {1}.").format(item, warehouse),
			_("Set a minimum stock on the item, or restock from the stock alert list."),
		)
	existing = _open_request(item, warehouse)
	if existing:
		return existing
	due = add_days(today(), 7)
	doc = frappe.get_doc(
		{
			"doctype": REQUEST,
			"material_request_type": "Purchase",
			"company": frappe.db.get_value("Warehouse", warehouse, "company"),
			"transaction_date": today(),
			"schedule_date": due,
			"items": [
				{
					"item_code": item,
					"qty": row["reorder_qty"],
					"uom": row["uom"],
					"warehouse": warehouse,
					"schedule_date": due,
				}
			],
		}
	)
	return doc.insert()
