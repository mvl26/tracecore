"""Đồ vải gắn thẻ RFID UHF, quản lý từng chiếc (A-177; FR-M3-11..20; BRU-LIN-008..013; architecture §5.3 DT-LINENITEM,
DT-RFIDSCAN, DT-LINENEVENT).

- Mỗi lần quét bao / xe / tủ là một `RFID Scan Session` (Draft → Confirmed / Cancelled). Thẻ đọc được cộng vào bảng
  `RFID Scan Tag` (một dòng mỗi EPC, đọc lại chỉ tăng `read_count`, FR-M3-12.1) và được phân loại ngay (FR-M3-12).
- Chỉ xác nhận phiên mới đổi trạng thái món (`Linen Item`) và ghi nhật ký (`Linen Item Event`, chỉ thêm). Ghi hàng loạt
  bằng SQL / `bulk_insert` để đạt NFR-RF-01, NFR-RF-03; mọi thao tác trong một giao dịch (NFR-RF-06).
- Không import module khác ngoài `core` và M3 (`linen.collection`, `linen.issue`).
"""

import re

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, cstr, flt, get_datetime, now_datetime

from tracecore.core import audit, notification, photo
from tracecore.core.errors import Block, BlockedError
from tracecore.linen import collection, reconcile
from tracecore.linen import issue as issuing

SESSION = "RFID Scan Session"
TAG_DOCTYPE = "RFID Scan Tag"
ITEM = "Linen Item"
EVENT = "Linen Item Event"
SETTINGS = "Linen RFID Settings"
REALTIME_EVENT = "tc_rfid_scan"

MAX_READS = 1000  # API-M3-05: tối đa 1.000 EPC mỗi lần gọi
ITEM_PREFIX, ITEM_DIGITS = "LI-", 8  # naming `LI-.########` (A-177)
EPC_PATTERN = re.compile(r"^(?:[0-9A-F]{24}|[0-9A-F]{32})$")

# Mục đích phiên (A-177 D2 thêm Nhập kho sạch)
TAG, COLLECT, STOCK_IN, ISSUE, INVENTORY = "Tag", "Collect", "Stock In", "Issue", "Inventory"
PURPOSES = (TAG, COLLECT, STOCK_IN, ISSUE, INVENTORY)
DEPARTMENT_PURPOSES = (COLLECT, ISSUE, INVENTORY)
DRAFT, CONFIRMED, CANCELLED = "Draft", "Confirmed", "Cancelled"

# Trạng thái món
CLEAN, AT_DEPT, COLLECTED, MISSING, RETIRED = (
	"Clean Stock",
	"At Department",
	"Collected",
	"Suspected Missing",
	"Retired",
)

# Kết quả phân loại thẻ (FR-M3-12)
VALID, NEW, EXISTING, UNKNOWN, RETIRED_TAG, WRONG_DEPT, OTHER_SESSION = (
	"Valid",
	"New",
	"Existing",
	"Unknown",
	"Retired",
	"Wrong Department",
	"Other Session",
)
INCLUDED = (VALID, WRONG_DEPT)  # vào phiếu (món sai khoa vào kèm cảnh báo, A-177 D6)
WARNING_RESULTS = (UNKNOWN, RETIRED_TAG, WRONG_DEPT, OTHER_SESSION)

DEFAULTS = {
	"missing_days_at_dept": 14,
	"missing_days_after_collect": 7,
	"wash_warn_pct": 90,
	"weight_tolerance_pct": 15,
	"heartbeat_timeout_min": 5,
}


def _blocked(code, title, reason, action):
	return BlockedError(Block(code, title, reason, action))


def setting(field):
	"""Ngưỡng trong `Linen RFID Settings`; chưa lưu (0 / trống) thì lấy mặc định của BA."""
	return cint(frappe.db.get_single_value(SETTINGS, field)) or DEFAULTS[field]


# --- EPC ------------------------------------------------------------------------------------------------------


def normalize_epc(raw):
	"""EPC chuẩn hóa: bỏ khoảng trắng, chữ hoa, chỉ hex, dài 24 hoặc 32; sai → `RFID_EPC_INVALID` (422)."""
	value = re.sub(r"\s+", "", raw).upper() if isinstance(raw, str) else ""
	if not EPC_PATTERN.match(value):
		shown = cstr(raw)[:40] if raw is not None else "-"
		raise _blocked(
			"RFID_EPC_INVALID",
			_("Tag code is not valid"),
			_("{0} is not an EPC of 24 or 32 hexadecimal characters.").format(shown or "-"),
			_("Read the tag again or check the reader settings."),
		)
	return value


def _reads(reads):
	"""``{epc: {"count", "rssi", "tid"}}`` từ danh sách chuỗi EPC hoặc object ``{epc, tid, rssi, count}``; EPC trùng gộp."""
	merged = {}
	for read in reads or ():
		if isinstance(read, dict):
			epc, tid, rssi, count = read.get("epc"), read.get("tid"), read.get("rssi"), read.get("count")
		else:
			epc, tid, rssi, count = read, None, None, None
		epc = normalize_epc(epc)
		entry = merged.setdefault(epc, {"count": 0, "rssi": None, "tid": None})
		entry["count"] += max(cint(count), 1)
		if rssi not in (None, ""):
			rssi = cint(rssi)
			entry["rssi"] = rssi if entry["rssi"] is None else max(entry["rssi"], rssi)
		if tid and not entry["tid"]:
			entry["tid"] = cstr(tid).strip().upper()[:64]
	return merged


# --- Phiên quét -----------------------------------------------------------------------------------------------


def _check_department(department):
	collection.check_department(department)


def _check_tag_type(linen_type):
	row = (
		frappe.db.get_value("Linen Type", linen_type, ["is_active", "rfid_tracked"], as_dict=True)
		if isinstance(linen_type, str) and linen_type
		else None
	)
	if not row or not row.is_active or not row.rfid_tracked:
		raise _blocked(
			"RFID_TYPE_NOT_TRACKED",
			_("Linen type is not tracked by RFID"),
			_("Linen type {0} does not exist, is not in use, or does not have RFID turned on.").format(
				linen_type or "-"
			),
			_("Choose a linen type with RFID, or ask R10 to turn RFID on for this type."),
		)


def _new_ref(prefix):
	return "{}-{}-{}".format(
		prefix or "RS", now_datetime().strftime("%Y%m%d%H%M%S"), frappe.generate_hash(length=6).upper()
	)


def open_session(
	purpose,
	station=None,
	operator=None,
	department=None,
	linen_type=None,
	owner_dept=None,
	is_infectious=0,
	read_point=None,
	session_ref=None,
	note=None,
):
	"""Mở phiên Nháp (hoặc trả phiên Nháp đang có cùng `session_ref`). Gán thẻ cần loại bật RFID; Thu gom, Cấp phát,
	Kiểm kê cần khoa (`RFID_DEPARTMENT_REQUIRED`)."""
	if purpose not in PURPOSES:
		frappe.throw(_("Purpose {0} is not valid.").format(purpose or "-"))
	if session_ref:
		existing = frappe.db.get_value(
			SESSION, {"session_ref": session_ref}, ["name", "status"], as_dict=True
		)
		if existing:
			if existing.status != DRAFT:
				raise _closed(existing.name, existing.status)
			return frappe.get_doc(SESSION, existing.name)
	if purpose == TAG:
		_check_tag_type(linen_type)
		if owner_dept:
			_check_department(owner_dept)
	elif purpose in DEPARTMENT_PURPOSES:
		if not department:
			raise _blocked(
				"RFID_DEPARTMENT_REQUIRED",
				_("Department is required"),
				_("A {0} scan needs the department.").format(_(purpose)),
				_("Choose the department before scanning."),
			)
		_check_department(department)
	now = now_datetime()
	doc = frappe.get_doc(
		{
			"doctype": SESSION,
			"purpose": purpose,
			"status": DRAFT,
			"session_ref": session_ref or _new_ref(read_point or station),
			"department": department if purpose in DEPARTMENT_PURPOSES else None,
			"station": station,
			"read_point": read_point,
			"operator": operator,
			"started_at": now,
			"linen_type": linen_type if purpose == TAG else None,
			"owner_dept": owner_dept if purpose == TAG else None,
			"is_infectious": cint(is_infectious) if purpose == COLLECT else 0,
			"note": note,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def _closed(name, status):
	return _blocked(
		"RFID_SESSION_CLOSED",
		_("Scan session is closed"),
		_("Scan session {0} is already {1}.").format(name, _(status)),
		_("Start a new scan session."),
	)


def _lock(name):
	"""Khóa dòng phiên (`FOR UPDATE`) để các lần gửi/xác nhận cùng phiên chạy lần lượt; phiên phải còn Nháp."""
	rows = (
		frappe.db.sql(
			"""SELECT name, status, purpose, department, linen_type, owner_dept, read_point, station, started_at,
			is_infectious, weight_kg, operator
			FROM `tabRFID Scan Session` WHERE name = %s FOR UPDATE""",
			name,
			as_dict=True,
		)
		if isinstance(name, str) and name
		else None
	)
	if not rows:
		raise _blocked(
			"RFID_SESSION_NOT_FOUND",
			_("Scan session not found"),
			_("Scan session {0} does not exist.").format(name or "-"),
			_("Start a new scan session."),
		)
	session = rows[0]
	if session.status != DRAFT:
		raise _closed(session.name, session.status)
	return session


def _min_rssi(read_point):
	if not read_point:
		return None
	value = frappe.db.get_value("RFID Read Point", read_point, "min_rssi")
	return None if value in (None, "", 0) else cint(value)


def add_reads(name, reads, read_point=None):
	"""Cộng các lần đọc vào phiên Nháp `name` (FR-M3-12): EPC sai định dạng → cả lần gửi bị từ chối; thẻ dưới `min_rssi`
	của điểm đọc bị lọc (FR-M3-12.3); EPC đã có trong phiên chỉ tăng `read_count`; EPC mới được phân loại. Trả `summary`."""
	session = _lock(name)
	merged = _reads(reads)
	minimum = _min_rssi(read_point or session.read_point)
	filtered = 0
	if minimum is not None:
		for epc in [
			epc for epc, entry in merged.items() if entry["rssi"] is not None and entry["rssi"] < minimum
		]:
			filtered += merged.pop(epc)["count"]
	now = now_datetime()
	if merged:
		known = {
			row.epc: row.name
			for row in frappe.db.sql(
				"SELECT name, epc FROM `tabRFID Scan Tag` WHERE parent = %(parent)s AND epc IN %(epcs)s",
				{"parent": session.name, "epcs": tuple(merged)},
				as_dict=True,
			)
		}
		_bump(known, merged)
		fresh = [epc for epc in merged if epc not in known]
		if fresh:
			_insert_tags(session, fresh, merged, now)
	frappe.db.sql(
		"""UPDATE `tabRFID Scan Session` SET last_read_at = %(now)s, modified = %(now)s,
		filtered_count = filtered_count + %(filtered)s WHERE name = %(name)s""",
		{"now": now, "filtered": filtered, "name": session.name},
	)
	result = summary(session.name)
	frappe.publish_realtime(REALTIME_EVENT, _realtime_payload(result), after_commit=True)
	return result


def _bump(known, merged):
	"""Đọc lại EPC đã có: một câu UPDATE theo CASE cho cả lần gửi."""
	if not known:
		return
	cases, values = [], {"names": tuple(known.values())}
	for index, (epc, row_name) in enumerate(known.items()):
		values[f"n{index}"], values[f"c{index}"] = row_name, merged[epc]["count"]
		values[f"r{index}"] = merged[epc]["rssi"]
		cases.append(index)
	count_case = " ".join(f"WHEN %(n{i})s THEN %(c{i})s" for i in cases)
	rssi_case = " ".join(f"WHEN %(n{i})s THEN %(r{i})s" for i in cases)
	frappe.db.sql(
		f"""UPDATE `tabRFID Scan Tag` SET read_count = read_count + (CASE name {count_case} ELSE 0 END),
		rssi_max = CASE WHEN (CASE name {rssi_case} ELSE NULL END) IS NULL THEN rssi_max
			WHEN rssi_max = 0 THEN (CASE name {rssi_case} ELSE NULL END)
			ELSE GREATEST(rssi_max, (CASE name {rssi_case} ELSE NULL END)) END
		WHERE name IN %(names)s""",  # nosec B608 - chỉ ghép placeholder cố định, giá trị qua tham số
		values,
	)


def _insert_tags(session, fresh, merged, now):
	classes = classify(session, fresh)
	start = cint(
		frappe.db.sql("SELECT COALESCE(MAX(idx), 0) FROM `tabRFID Scan Tag` WHERE parent = %s", session.name)[
			0
		][0]
	)
	user = frappe.session.user
	rows = []
	for offset, epc in enumerate(fresh, 1):
		result, item, linen_type = classes[epc]
		rows.append(
			(
				frappe.generate_hash(length=10),
				now,
				now,
				user,
				user,
				0,
				start + offset,
				session.name,
				SESSION,
				"tags",
				epc,
				merged[epc]["tid"],
				item,
				linen_type,
				result,
				merged[epc]["count"],
				merged[epc]["rssi"]
				or 0,  # cột Int không NULL: 0 = thiết bị không báo RSSI (RSSI thật luôn âm)
				now,
			)
		)
	frappe.db.bulk_insert(
		TAG_DOCTYPE,
		fields=[
			"name",
			"creation",
			"modified",
			"owner",
			"modified_by",
			"docstatus",
			"idx",
			"parent",
			"parenttype",
			"parentfield",
			"epc",
			"tid",
			"linen_item",
			"linen_type",
			"result",
			"read_count",
			"rssi_max",
			"first_read_at",
		],
		values=rows,
	)


def _items_by_epc(epcs):
	if not epcs:
		return {}
	return {
		row.epc: row
		for row in frappe.db.sql(
			"""SELECT name, epc, linen_type, status, owner_dept, last_dept, missing_from, wash_count, last_session,
			last_confirmed_at
			FROM `tabLinen Item` WHERE epc IN %(epcs)s""",
			{"epcs": tuple(epcs)},
			as_dict=True,
		)
	}


def voided_epcs(epcs):
	"""EPC đã bị vô hiệu khi thay thẻ (BRU-LIN-008): không bao giờ dùng lại."""
	if not epcs:
		return set()
	return set(
		frappe.db.sql_list(
			"SELECT old_epc FROM `tabLinen Item Event` WHERE old_epc IN %(epcs)s", {"epcs": tuple(epcs)}
		)
	)


def _in_other_drafts(session_name, epcs):
	"""EPC đang nằm trong phiên Nháp khác ở nhóm được tính (BRU-LIN-013)."""
	if not epcs:
		return set()
	return set(
		frappe.db.sql_list(
			"""SELECT t.epc FROM `tabRFID Scan Tag` t JOIN `tabRFID Scan Session` s ON s.name = t.parent
			WHERE s.status = 'Draft' AND s.name != %(session)s AND t.epc IN %(epcs)s AND t.result IN %(counted)s""",
			{"session": session_name, "epcs": tuple(epcs), "counted": (VALID, WRONG_DEPT, NEW)},
		)
	)


def classify(session, epcs):
	"""``{epc: (kết quả, linen_item, linen_type)}`` theo mục đích phiên (FR-M3-12, A-177 D6)."""
	items = _items_by_epc(epcs)
	voided = voided_epcs(epcs)
	others = _in_other_drafts(session.name, epcs)
	result = {}
	for epc in epcs:
		item = items.get(epc)
		if session.purpose == TAG:
			if item or epc in voided:
				result[epc] = (EXISTING, item.name if item else None, item.linen_type if item else None)
			elif epc in others:
				result[epc] = (OTHER_SESSION, None, session.linen_type)
			else:
				result[epc] = (NEW, None, session.linen_type)
			continue
		if not item:
			result[epc] = (RETIRED_TAG if epc in voided else UNKNOWN, None, None)
		elif item.status == RETIRED:
			result[epc] = (RETIRED_TAG, item.name, item.linen_type)
		elif epc in others:
			result[epc] = (OTHER_SESSION, item.name, item.linen_type)
		elif _wrong_department(session, item):
			result[epc] = (WRONG_DEPT, item.name, item.linen_type)
		else:
			result[epc] = (VALID, item.name, item.linen_type)
	return result


def _wrong_department(session, item):
	if session.purpose in (COLLECT, ISSUE):
		return bool(item.owner_dept and session.department and item.owner_dept != session.department)
	if session.purpose == INVENTORY:  # Khớp = món Tại khoa (hoặc thất lạc) của chính khoa này
		return not (item.status in (AT_DEPT, MISSING) and item.last_dept == session.department)
	return False


# --- Tóm tắt --------------------------------------------------------------------------------------------------


def _counted(purpose):
	return (NEW,) if purpose == TAG else INCLUDED


def summary(name):
	"""Tổng số thẻ, số thẻ theo kết quả, số chiếc theo loại (chỉ thẻ được tính) của phiên (FR-M3-12)."""
	session = frappe.db.get_value(
		SESSION, name, ["name", "status", "purpose", "department", "filtered_count"], as_dict=True
	)
	rows = frappe.db.sql(
		"""SELECT result, linen_type, COUNT(*) AS qty FROM `tabRFID Scan Tag` WHERE parent = %s
		GROUP BY result, linen_type""",
		name,
		as_dict=True,
	)
	results, types = {}, {}
	counted = _counted(session.purpose)
	for row in rows:
		results[row.result] = results.get(row.result, 0) + row.qty
		if row.result in counted and row.linen_type:
			types[row.linen_type] = types.get(row.linen_type, 0) + row.qty
	weights = (
		dict(
			frappe.get_all(
				"Linen Type",
				filters={"name": ["in", list(types)]},
				fields=["name", "std_weight_kg"],
				as_list=True,
			)
		)
		if types
		else {}
	)
	return {
		"session": session.name,
		"status": session.status,
		"purpose": session.purpose,
		"department": session.department,
		"total": sum(results.values()),
		"counted": sum(types.values()),
		"results": results,
		"filtered": cint(session.filtered_count),
		"types": [
			{
				"linen_type": linen_type,
				"qty": qty,
				"std_weight_kg": flt(weights.get(linen_type)),
				"weight_kg": round(qty * flt(weights.get(linen_type)), 3),
			}
			for linen_type, qty in sorted(types.items())
		],
	}


def _realtime_payload(result):
	return {
		"session": result["session"],
		"total": result["total"],
		"counted": result["counted"],
		"results": result["results"],
	}


def tags(name, results=None, limit=500):
	"""Dòng thẻ của phiên (cho khung cảnh báo / kiểm kê), lọc theo `results`."""
	filters = {"parent": name, "parenttype": SESSION}
	if results:
		filters["result"] = ["in", list(results)]
	return frappe.get_all(
		TAG_DOCTYPE,
		filters=filters,
		fields=["epc", "linen_item", "linen_type", "result", "read_count"],
		order_by="idx asc",
		limit=limit,
	)


def state(name):
	"""Tóm tắt + thông tin phiên + thẻ cần chú ý (thẻ lạ, đã hủy, sai khoa, trùng phiên khác)."""
	doc = frappe.db.get_value(
		SESSION,
		name,
		[
			"name",
			"session_ref",
			"purpose",
			"status",
			"department",
			"linen_type",
			"owner_dept",
			"is_infectious",
			"weight_kg",
			"ref_doctype",
			"ref_name",
			"started_at",
			"last_read_at",
		],
		as_dict=True,
	)
	if not doc:
		raise _blocked(
			"RFID_SESSION_NOT_FOUND",
			_("Scan session not found"),
			_("Scan session {0} does not exist.").format(name or "-"),
			_("Start a new scan session."),
		)
	return {
		**summary(name),
		"session_ref": doc.session_ref,
		"linen_type": doc.linen_type,
		"owner_dept": doc.owner_dept,
		"is_infectious": doc.is_infectious,
		"ref_doctype": doc.ref_doctype,
		"ref_name": doc.ref_name,
		"started_at": str(doc.started_at) if doc.started_at else None,
		"warnings": tags(name, WARNING_RESULTS, limit=200),
		**({"inventory": inventory_groups(name)} if doc.purpose == INVENTORY else {}),
	}


# --- Ghi hàng loạt ---------------------------------------------------------------------------------------------


def reserve_item_names(count):
	"""Cấp `count` tên `LI-########` liên tiếp bằng một lần khóa dòng `tabSeries` (thay vì `count` lần)."""
	if count <= 0:
		return []
	row = frappe.db.sql("SELECT current FROM `tabSeries` WHERE name = %s FOR UPDATE", ITEM_PREFIX)
	if row:
		start = cint(row[0][0])
		frappe.db.sql("UPDATE `tabSeries` SET current = %s WHERE name = %s", (start + count, ITEM_PREFIX))
	else:
		start = 0
		frappe.db.sql("INSERT INTO `tabSeries` (name, current) VALUES (%s, %s)", (ITEM_PREFIX, count))
	return [f"{ITEM_PREFIX}{start + index:0{ITEM_DIGITS}d}" for index in range(1, count + 1)]


def write_events(events, now=None):
	"""Ghi hàng loạt `Linen Item Event`; mỗi phần tử là dict (linen_item, epc, event_type, …)."""
	if not events:
		return
	now = now or now_datetime()
	user = frappe.session.user
	fields = [
		"linen_item",
		"epc",
		"old_epc",
		"event_type",
		"event_at",
		"department",
		"scan_session",
		"ref_doctype",
		"ref_name",
		"user",
		"note",
	]
	frappe.db.bulk_insert(
		EVENT,
		fields=["name", "creation", "modified", "owner", "modified_by", "docstatus", *fields],
		values=[
			(
				frappe.generate_hash(length=10),
				now,
				now,
				user,
				user,
				0,
				*(event.get(field) if field != "event_at" else event.get(field) or now for field in fields),
			)
			for event in events
		],
	)


def _close(session_name, now, ref_doctype=None, ref_name=None, weight_kg=None, note=None):
	values = {"status": CONFIRMED, "ended_at": now, "modified": now}
	if ref_doctype:
		values.update(ref_doctype=ref_doctype, ref_name=ref_name)
	if weight_kg is not None:
		values["weight_kg"] = weight_kg
	if note:
		values["note"] = note
	frappe.db.set_value(SESSION, session_name, values, update_modified=False)


# --- Xác nhận / hủy -------------------------------------------------------------------------------------------


def confirm(name, **options):
	"""Xác nhận phiên Nháp theo mục đích; mọi ghi trong một savepoint: lỗi giữa chừng thì không có gì đổi (NFR-RF-06)."""
	session = _lock(name)
	handler = {
		TAG: _confirm_tag,
		COLLECT: _confirm_collect,
		STOCK_IN: _confirm_stock_in,
		ISSUE: _confirm_issue,
		INVENTORY: _confirm_inventory,
	}.get(session.purpose)
	if not handler:
		frappe.throw(_("Confirming a {0} scan is not available yet.").format(_(session.purpose)))
	savepoint = "tc_rfid_confirm"
	frappe.db.savepoint(savepoint)
	try:
		return handler(session, **options)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise


def _empty(session_name):
	return _blocked(
		"RFID_EMPTY",
		_("Nothing to confirm"),
		_("Scan session {0} has no tag that can be used.").format(session_name),
		_("Scan the linen again, or cancel the session."),
	)


def _confirm_tag(session, **_unused):
	"""Gán thẻ (FR-M3-11): mỗi EPC mới thành một `Linen Item` Kho sạch, số lần giặt 0, kèm sự kiện Gán thẻ."""
	rows = frappe.db.sql(
		"SELECT name, epc, tid, result FROM `tabRFID Scan Tag` WHERE parent = %s ORDER BY idx",
		session.name,
		as_dict=True,
	)
	if not rows:
		raise _empty(session.name)
	candidates = [row for row in rows if row.result == NEW]
	taken = set(_items_by_epc([row.epc for row in candidates])) | voided_epcs([row.epc for row in candidates])
	fresh = [row for row in candidates if row.epc not in taken]
	if taken:  # thẻ được gán ở phiên khác sau khi đọc: chuyển sang Đã tồn tại
		frappe.db.sql(
			"UPDATE `tabRFID Scan Tag` SET result = %(existing)s WHERE parent = %(parent)s AND epc IN %(epcs)s",
			{"existing": EXISTING, "parent": session.name, "epcs": tuple(taken)},
		)
	now = now_datetime()
	names = reserve_item_names(len(fresh))
	user = frappe.session.user
	if fresh:
		frappe.db.bulk_insert(
			ITEM,
			fields=[
				"name",
				"creation",
				"modified",
				"owner",
				"modified_by",
				"docstatus",
				"epc",
				"tid",
				"linen_type",
				"owner_dept",
				"status",
				"wash_count",
				"missed_read",
				"last_seen_at",
				"last_seen_point",
				"last_session",
				"last_confirmed_at",
			],
			values=[
				(
					item,
					now,
					now,
					user,
					user,
					0,
					row.epc,
					row.tid,
					session.linen_type,
					session.owner_dept,
					CLEAN,
					0,
					0,
					now,
					session.read_point,
					session.name,
					now,
				)
				for item, row in zip(names, fresh, strict=True)
			],
		)
		for item, row in zip(names, fresh, strict=True):
			frappe.db.sql("UPDATE `tabRFID Scan Tag` SET linen_item = %s WHERE name = %s", (item, row.name))
		write_events(
			[
				{
					"linen_item": item,
					"epc": row.epc,
					"event_type": TAG,
					"department": session.owner_dept,
					"scan_session": session.name,
				}
				for item, row in zip(names, fresh, strict=True)
			],
			now,
		)
	_close(session.name, now)
	audit.log(
		"Update",
		SESSION,
		session.name,
		new={"status": CONFIRMED, "purpose": TAG, "created": len(fresh)},
		station=session.station,
	)
	return {
		"session": session.name,
		"created": len(fresh),
		"existing": len(rows) - len(fresh),
		"items": names,
	}


# --- Thu gom / Nhập kho sạch / Cấp phát (FEAT-125; FR-M3-13, FR-M3-14; BRU-LIN-009, 010, 013) ---------------------

RFID_SOURCE, MANUAL_SOURCE = "RFID", "Manual"


def _kept_rows(session):
	"""Dòng thẻ được tính (Hợp lệ, Sai khoa) kèm món đã khóa (`FOR UPDATE`, D15). Món đã hủy sau lúc đọc → Đã hủy; món
	được phiên khác xác nhận sau khi phiên này bắt đầu → Trùng phiên khác; cả hai không vào phiếu (BRU-LIN-013)."""
	rows = frappe.db.sql(
		"""SELECT name, epc, linen_item, linen_type, result FROM `tabRFID Scan Tag`
		WHERE parent = %(parent)s AND result IN %(included)s AND linen_item IS NOT NULL ORDER BY idx""",
		{"parent": session.name, "included": INCLUDED},
		as_dict=True,
	)
	if not rows:
		return []
	items = {
		row.name: row
		for row in frappe.db.sql(
			"""SELECT name, epc, linen_type, status, owner_dept, last_dept, missing_from, wash_count, missed_read,
			first_use_date, last_session, last_confirmed_at
			FROM `tabLinen Item` WHERE name IN %(names)s ORDER BY name FOR UPDATE""",
			{"names": tuple(row.linen_item for row in rows)},
			as_dict=True,
		)
	}
	started = get_datetime(session.started_at)
	kept, moved = [], {}
	for row in rows:
		item = items.get(row.linen_item)
		if not item:
			moved.setdefault(UNKNOWN, []).append(row.name)
		elif item.status == RETIRED:
			moved.setdefault(RETIRED_TAG, []).append(row.name)
		elif (
			item.last_session
			and item.last_session != session.name
			and item.last_confirmed_at
			and get_datetime(item.last_confirmed_at) >= started
		):
			moved.setdefault(OTHER_SESSION, []).append(row.name)
		else:
			kept.append((row, item))
	for result, names in moved.items():
		frappe.db.sql(
			"UPDATE `tabRFID Scan Tag` SET result = %(result)s WHERE name IN %(names)s",
			{"result": result, "names": tuple(names)},
		)
	return kept


def _by_type(kept):
	groups = {}
	for _row, item in kept:
		groups.setdefault(item.linen_type, []).append(item)
	return dict(sorted(groups.items()))


def _std_weights(types):
	if not types:
		return {}
	return {
		row.name: flt(row.std_weight_kg)
		for row in frappe.get_all(
			"Linen Type", filters={"name": ["in", list(types)]}, fields=["name", "std_weight_kg"]
		)
	}


def _manual_rows(lines, note):
	"""Dòng nhập tay đi kèm phiên (A-177 D7): kiểm và quy đổi như màn thu gom; `entry_source = Manual`."""
	if not lines:
		return []
	rows = collection.prepare_rows(lines, note)
	for row in rows:
		row["entry_source"] = MANUAL_SOURCE
	return rows


def _weigh(groups, weights, weight_kg, manual, note):
	"""Kg cho các dòng RFID (A-177 D4): có cân thì kg còn lại sau dòng nhập tay chia theo chuẩn nhân số chiếc; lệch với
	Σ chuẩn nhân số thẻ quá `weight_tolerance_pct` → `RFID_TAGS_MISSED` (cần ghi chú). Không cân thì kg quy đổi."""
	expected = [
		round(weights[linen_type] * len(items), collection.WEIGHT_DIGITS)
		for linen_type, items in groups.items()
	]
	if not weight_kg:
		return expected, collection.SOURCE_CONVERTED, None
	remaining = round(
		flt(weight_kg) - sum(flt(row.get("weight_kg")) for row in manual), collection.WEIGHT_DIGITS
	)
	total = sum(expected)
	tolerance = flt(setting("weight_tolerance_pct"))
	gap = abs(remaining - total) / total if total else 0
	if (remaining <= 0 or round(gap * 100, 6) > tolerance) and not cstr(note).strip():
		raise _blocked(
			"RFID_TAGS_MISSED",
			_("Some tags may have been missed"),
			_(
				"The weighed linen for the tagged pieces is {0} kg but the {1} tags read weigh {2} kg by standard ({3} % apart, more than {4} %)."
			).format(
				flt(remaining, 3),
				sum(len(items) for items in groups.values()),
				flt(total, 3),
				flt(gap * 100, 1),
				flt(tolerance, 1),
			),
			_("Read the bag again, or enter a note to confirm anyway."),
		)
	if remaining <= 0:
		return expected, collection.SOURCE_CONVERTED, cstr(note).strip()
	allocated = collection.allocate_total(
		remaining, [(weights[linen_type], len(items)) for linen_type, items in groups.items()]
	)
	return allocated, "Scale", cstr(note).strip() if round(gap * 100, 6) > tolerance else None


def _wash_changes(items):
	"""BRU-LIN-010 (A-177 D2): rời Đã thu gom sang Kho sạch hoặc Tại khoa thì +1; món đang Tại khoa (hoặc thất lạc từ
	Tại khoa) mà nhập kho sạch / cấp phát thì coi như sót đọc lúc thu gom: +1 và bật `missed_read`; Kho sạch thì không."""
	plus, missed = [], []
	for item in items:
		state = item.missing_from if item.status == MISSING else item.status
		if state == COLLECTED:
			plus.append(item.name)
		elif state == AT_DEPT:
			plus.append(item.name)
			missed.append(item.name)
	return plus, missed


def _move(items, status, session, now, department=None, plus=(), missed=(), first_use=False):
	"""Cập nhật hàng loạt các món sang `status` (một câu SQL, NFR-RF-03)."""
	if not items:
		return
	frappe.db.sql(
		f"""UPDATE `tabLinen Item` SET status = %(status)s, missing_from = NULL, last_seen_at = %(now)s,
		last_seen_point = %(point)s, last_session = %(session)s, last_confirmed_at = %(now)s, modified = %(now)s,
		modified_by = %(user)s,
		last_dept = COALESCE(%(department)s, last_dept),
		wash_count = wash_count + IF(name IN %(plus)s, 1, 0),
		missed_read = IF(name IN %(missed)s, 1, missed_read)
		{", first_use_date = COALESCE(first_use_date, %(today)s)" if first_use else ""}
		WHERE name IN %(names)s""",  # nosec B608 - phần ghép là hằng số, giá trị qua tham số
		{
			"status": status,
			"now": now,
			"point": session.read_point,
			"session": session.name,
			"user": frappe.session.user,
			"department": department,
			"plus": tuple(plus) or ("",),
			"missed": tuple(missed) or ("",),
			"today": now.date(),
			"names": tuple(item.name for item in items),
		},
	)


def _events(items, event_type, session, now, department=None, ref_doctype=None, ref_name=None):
	"""Sự kiện theo mục đích, kèm Tìm thấy cho món đang nghi thất lạc (FR-M3-15.1)."""
	events = []
	for item in items:
		base = {
			"linen_item": item.name,
			"epc": item.epc,
			"department": department,
			"scan_session": session.name,
			"ref_doctype": ref_doctype,
			"ref_name": ref_name,
		}
		if item.status == MISSING:
			events.append({**base, "event_type": "Found"})
		events.append({**base, "event_type": event_type})
	write_events(events, now)


def _excluded(session_name):
	"""Số thẻ không vào phiếu theo nhóm (thẻ lạ, đã hủy, trùng phiên khác) và số món sai khoa đã vào phiếu."""
	rows = frappe.db.sql(
		"SELECT result, COUNT(*) FROM `tabRFID Scan Tag` WHERE parent = %s GROUP BY result", session_name
	)
	return {result: count for result, count in rows if result in WARNING_RESULTS}


def _employee(session, employee):
	return employee or session.operator


def _confirm_collect(
	session, employee=None, delivered_by=None, weight_kg=None, note=None, lines=None, **_unused
):
	"""Thu gom (FR-M3-13): Linen Collection chế độ RFID ghi sổ, mỗi loại một dòng số chiếc = số thẻ tính được; món sang
	Đã thu gom, sự kiện Thu gom. Món sai khoa vào phiếu kèm cảnh báo (D6); thẻ lạ, đã hủy không vào."""
	delivered_by = cstr(delivered_by).strip()
	if not delivered_by:
		raise _blocked(
			"DELIVERER_NAME_REQUIRED",
			_("Deliverer name is required"),
			_("The collection needs the name of the person who hands the linen over."),
			_("Type the name of the person who hands the linen over."),
		)
	kept = _kept_rows(session)
	manual = _manual_rows(lines, note)
	if not kept and not manual:
		raise _empty(session.name)
	groups = _by_type(kept)
	weights = _std_weights(groups)
	kg, source, variance_note = (
		_weigh(groups, weights, weight_kg, manual, note) if groups else ([], None, None)
	)
	rows = [
		{
			"linen_type": linen_type,
			"qty": len(items),
			"weight_kg": weight,
			"contaminated": cint(session.is_infectious),
			"weight_source": source,
			"variance_note": variance_note,
			"entry_source": RFID_SOURCE,
		}
		for (linen_type, items), weight in zip(groups.items(), kg, strict=True)
	]
	for row in manual:
		row["contaminated"] = cint(session.is_infectious)
	doc = frappe.get_doc(
		{
			"doctype": "Linen Collection",
			"department": session.department,
			"delivered_by": delivered_by,
			"received_by": _employee(session, employee),
			"station": session.station,
			"note": note,
			"entry_mode": RFID_SOURCE,
			"scan_session": session.name,
			"lines": rows + manual,
		}
	)
	doc.flags.tc_rfid = True
	doc.insert()
	doc.submit()
	now = now_datetime()
	items = [item for _row, item in kept]
	_move(items, COLLECTED, session, now, department=session.department)
	_events(items, COLLECT, session, now, session.department, doc.doctype, doc.name)
	_close(session.name, now, doc.doctype, doc.name, flt(weight_kg) or None, note)
	audit.log(
		"Update",
		SESSION,
		session.name,
		new={"status": CONFIRMED, "purpose": COLLECT, "collection": doc.name, "items": len(items)},
		station=session.station,
	)
	return {
		"session": session.name,
		"collection": collection.view(doc),
		"items": len(items),
		"wrong_department": sum(1 for row, _item in kept if row.result == WRONG_DEPT),
		"excluded": _excluded(session.name),
	}


def _confirm_stock_in(session, note=None, **_unused):
	"""Nhập kho sạch (FR-M3-13.4, D2): món về Kho sạch, số lần giặt theo BRU-LIN-010; không tạo phiếu."""
	kept = _kept_rows(session)
	if not kept:
		raise _empty(session.name)
	items = [item for _row, item in kept]
	plus, missed = _wash_changes(items)
	now = now_datetime()
	_move(items, CLEAN, session, now, plus=plus, missed=missed)
	_events(items, STOCK_IN, session, now)
	_close(session.name, now, note=note)
	audit.log(
		"Update",
		SESSION,
		session.name,
		new={"status": CONFIRMED, "purpose": STOCK_IN, "items": len(items), "washed": len(plus)},
		station=session.station,
	)
	return {
		"session": session.name,
		"items": len(items),
		"washed": len(plus),
		"missed_read": len(missed),
		"excluded": _excluded(session.name),
	}


def _near_end(items, plus):
	"""Món đạt `wash_warn_pct` % số lần giặt tối đa của loại sau lần giặt này (FR-M3-14.2)."""
	limits = {
		row.name: cint(row.max_wash_cycles)
		for row in frappe.get_all(
			"Linen Type",
			filters={"name": ["in", list({item.linen_type for item in items})]},
			fields=["name", "max_wash_cycles"],
		)
	}
	pct = flt(setting("wash_warn_pct"))
	plus = set(plus)
	near = []
	for item in items:
		limit = limits.get(item.linen_type)
		washes = cint(item.wash_count) + (1 if item.name in plus else 0)
		if limit and washes >= limit * pct / 100:
			near.append(
				{"linen_item": item.name, "epc": item.epc, "linen_type": item.linen_type, "washes": washes}
			)
	return near


def _confirm_issue(
	session,
	employee=None,
	kind=None,
	recipient_card=None,
	sign_method=None,
	signature=None,
	note=None,
	lines=None,
	**_unused,
):
	"""Cấp phát (FR-M3-14): Linen Issue chế độ RFID ghi sổ sau khi người nhận ký; món sang Tại khoa, số lần giặt theo
	BRU-LIN-010, món sắp hết tuổi thọ đếm vào `near_eol_qty`; vượt định mức chỉ cảnh báo (FR-M3-05.2)."""
	kind = kind or reconcile.RETURN
	if kind not in (reconcile.RETURN, reconcile.NEW):
		raise _blocked(
			"LINEN_ISSUE_KIND_INVALID",
			_("Kind is not valid"),
			_("Kind {0} cannot be recorded at the station.").format(kind if isinstance(kind, str) else "-"),
			_("Choose Return or New."),
		)
	kept = _kept_rows(session)
	manual = _manual_rows(lines, note)
	for row in manual:
		row.pop("contaminated", None)
	if not kept and not manual:
		raise _empty(session.name)
	recipient = issuing._recipient(recipient_card)
	signature = issuing._signature(sign_method, signature)
	items = [item for _row, item in kept]
	plus, missed = _wash_changes(items)
	near = _near_end(items, plus)
	near_by_type = {}
	for row in near:
		near_by_type[row["linen_type"]] = near_by_type.get(row["linen_type"], 0) + 1
	groups = _by_type(kept)
	weights = _std_weights(groups)
	rows = [
		{
			"linen_type": linen_type,
			"qty": len(group),
			"weight_kg": round(weights[linen_type] * len(group), collection.WEIGHT_DIGITS),
			"weight_source": collection.SOURCE_CONVERTED,
			"entry_source": RFID_SOURCE,
			"near_eol_qty": near_by_type.get(linen_type, 0),
		}
		for linen_type, group in groups.items()
	]
	doc = frappe.get_doc(
		{
			"doctype": "Linen Issue",
			"kind": kind,
			"department": session.department,
			"issued_by": _employee(session, employee),
			"station": session.station,
			"recipient": recipient,
			"sign_method": sign_method,
			"signature": signature,
			"signed_at": now_datetime(),
			"note": note,
			"entry_mode": RFID_SOURCE,
			"scan_session": session.name,
			"lines": rows + manual,
		}
	)
	doc.flags.tc_rfid = True
	doc.insert()
	doc.submit()
	now = now_datetime()
	_move(items, AT_DEPT, session, now, session.department, plus, missed, first_use=True)
	_events(items, ISSUE, session, now, session.department, doc.doctype, doc.name)
	_close(session.name, now, doc.doctype, doc.name, note=note)
	audit.log(
		"Update",
		SESSION,
		session.name,
		new={
			"status": CONFIRMED,
			"purpose": ISSUE,
			"issue": doc.name,
			"items": len(items),
			"washed": len(plus),
		},
		station=session.station,
	)
	return {
		"session": session.name,
		"issue": issuing.view(doc),
		"items": len(items),
		"washed": len(plus),
		"missed_read": len(missed),
		"near_end_of_life": near,
		"wrong_department": sum(1 for row, _item in kept if row.result == WRONG_DEPT),
		"excluded": _excluded(session.name),
	}


def block_cancel(doc):
	"""Không Hủy phiếu Thu gom / Cấp phát có dòng RFID (FR-M3-14.3, A-177 D10): trạng thái từng món đã đổi theo phiếu."""
	if any(row.get("entry_source") == RFID_SOURCE for row in doc.lines):
		raise _blocked(
			"LINEN_RFID_CANCEL_BLOCKED",
			_("This document cannot be cancelled"),
			_("{0} has lines read by RFID; the pieces already moved with it.").format(doc.name),
			_("Record a correcting document instead, or ask R02 to check the pieces with an RFID inventory."),
		)


def cancel(name):
	"""Hủy phiên Nháp: không đổi món nào."""
	session = _lock(name)
	now = now_datetime()
	frappe.db.set_value(SESSION, session.name, {"status": CANCELLED, "ended_at": now}, update_modified=True)
	return {"session": session.name, "status": CANCELLED}


# --- Thất lạc (FEAT-126; FR-M3-15, .1, .2; BRU-LIN-011) -----------------------------------------------------------

MISSING_EVENT = "LINEN_RFID_MISSING"


def _stale(status, days, now):
	return frappe.db.sql(
		"""SELECT name, epc, linen_type, last_dept FROM `tabLinen Item`
		WHERE status = %(status)s AND (last_seen_at IS NULL OR last_seen_at < %(limit)s)
		ORDER BY last_dept, linen_type, name""",
		{"status": status, "limit": add_to_date(now, days=-cint(days))},
		as_dict=True,
	)


def run_missing(now=None):
	"""Job 00:00 (BRU-LIN-011): món Tại khoa không được đọc quá `missing_days_at_dept` ngày, món Đã thu gom quá
	`missing_days_after_collect` ngày → Nghi thất lạc (`missing_from` giữ trạng thái cũ), sự kiện Thất lạc; R02 nhận
	một thông báo gộp mỗi khoa. Món Kho sạch không bị xét. Trả ``{khoa: số món}``."""
	now = get_datetime(now) if now else now_datetime()
	found = [(item, AT_DEPT) for item in _stale(AT_DEPT, setting("missing_days_at_dept"), now)] + [
		(item, COLLECTED) for item in _stale(COLLECTED, setting("missing_days_after_collect"), now)
	]
	if not found:
		return {}
	for previous in (AT_DEPT, COLLECTED):
		names = [item.name for item, state in found if state == previous]
		if names:
			frappe.db.sql(
				"""UPDATE `tabLinen Item` SET status = %(missing)s, missing_from = %(previous)s, modified = %(now)s
				WHERE name IN %(names)s""",
				{"missing": MISSING, "previous": previous, "now": now, "names": tuple(names)},
			)
	write_events(
		[
			{
				"linen_item": item.name,
				"epc": item.epc,
				"event_type": "Missing",
				"department": item.last_dept,
				"event_at": now,
				"note": _("Not read for too long while {0}.").format(_(state)),
			}
			for item, state in found
		],
		now,
	)
	by_department = {}
	for item, _state in found:
		types = by_department.setdefault(item.last_dept or "", {})
		types[item.linen_type] = types.get(item.linen_type, 0) + 1
	for department, types in sorted(by_department.items()):
		count = sum(types.values())
		notification.emit(
			MISSING_EVENT,
			subject=_("{0} linen pieces suspected missing: {1}").format(
				count, department or _("No department")
			),
			message="\n".join(
				_("{0}: {1} pieces").format(linen_type, qty) for linen_type, qty in sorted(types.items())
			),
			link="/app/query-report/Linen RFID Loss" + (f"?department={department}" if department else ""),
		)
	return {department: sum(types.values()) for department, types in by_department.items()}


# --- Hao hụt theo khoa (FEAT-126; FR-M3-19; BRU-LIN-012; report Linen RFID Loss, SCR-89) -------------------------


def loss_rows(from_date=None, to_date=None, department=None):
	"""Theo khoa (khoa lần cuối thấy món, chưa từng ra khoa thì khoa sở hữu): số món đang dùng, đang nghi thất lạc, tỷ lệ,
	thất lạc và loại bỏ trong kỳ, vòng giặt bình quân, sắp hết tuổi thọ. Không có dữ liệu thì danh sách rỗng."""
	pct = flt(setting("wash_warn_pct"))
	values = {"pct": pct, "retired": RETIRED, "missing": MISSING}
	where = "i.status != %(retired)s"
	if department:
		where += " AND COALESCE(i.last_dept, i.owner_dept) = %(department)s"
		values["department"] = department
	stock = frappe.db.sql(
		f"""SELECT COALESCE(i.last_dept, i.owner_dept, '') AS department, COUNT(*) AS items,
		SUM(i.status = %(missing)s) AS missing, AVG(i.wash_count) AS avg_washes,
		SUM(t.max_wash_cycles > 0 AND i.wash_count >= t.max_wash_cycles * %(pct)s / 100) AS near_eol
		FROM `tabLinen Item` i JOIN `tabLinen Type` t ON t.name = i.linen_type
		WHERE {where} GROUP BY COALESCE(i.last_dept, i.owner_dept, '')""",  # nosec B608 - điều kiện là hằng số
		values,
		as_dict=True,
	)
	event_values = {"types": ("Missing", "Retire")}
	event_where = "event_type IN %(types)s"
	if from_date:
		event_where += " AND DATE(event_at) >= %(from_date)s"
		event_values["from_date"] = get_datetime(from_date).date()
	if to_date:
		event_where += " AND DATE(event_at) <= %(to_date)s"
		event_values["to_date"] = get_datetime(to_date).date()
	if department:
		event_where += " AND department = %(department)s"
		event_values["department"] = department
	events = {}
	for dept, event_type, count in frappe.db.sql(
		f"""SELECT COALESCE(department, ''), event_type, COUNT(*) FROM `tabLinen Item Event`
		WHERE {event_where} GROUP BY COALESCE(department, ''), event_type""",  # nosec B608
		event_values,
	):
		events[(dept, event_type)] = cint(count)
	rows = {}
	for row in stock:
		items, missing = cint(row["items"]), cint(row["missing"])
		rows[row["department"]] = {
			"department": row["department"],
			"items": items,
			"missing": missing,
			"loss_pct": round(100 * missing / items, 1) if items else 0,
			"avg_washes": round(flt(row["avg_washes"]), 1),
			"near_eol": cint(row["near_eol"]),
		}
	for dept, _event_type in events:
		rows.setdefault(
			dept,
			{"department": dept, "items": 0, "missing": 0, "loss_pct": 0, "avg_washes": 0, "near_eol": 0},
		)
	for dept, row in rows.items():
		row["missing_in_period"] = events.get((dept, "Missing"), 0)
		row["retired_in_period"] = events.get((dept, "Retire"), 0)
	return [rows[key] for key in sorted(rows)]


# --- Kiểm kê tủ khoa (FEAT-127; FR-M3-16; A-177 D6, D8) ------------------------------------------------------------

INVENTORY_LIMIT = 500


def inventory_groups(name):
	"""Ba nhóm của phiên Kiểm kê: Khớp (món Tại khoa / nghi thất lạc của khoa, đọc được), Thiếu (món Tại khoa của khoa,
	không đọc được), Thừa hoặc Sai khoa (đọc được nhưng đang ghi ở khoa khác hoặc ở kho). Chỉ đọc, không đổi món nào."""
	session = frappe.db.get_value(SESSION, name, ["name", "department"], as_dict=True)
	read = frappe.db.sql(
		"""SELECT t.linen_item, t.epc, t.result, i.linen_type, i.status, i.last_dept, i.owner_dept, i.last_seen_at
		FROM `tabRFID Scan Tag` t JOIN `tabLinen Item` i ON i.name = t.linen_item
		WHERE t.parent = %(parent)s AND t.result IN %(included)s ORDER BY t.idx""",
		{"parent": name, "included": INCLUDED},
		as_dict=True,
	)
	missing = _not_read(session)
	match = [row for row in read if row.result == VALID]
	wrong = [row for row in read if row.result == WRONG_DEPT]
	return {
		"counts": {"match": len(match), "missing": len(missing), "wrong": len(wrong)},
		"match": match[:INVENTORY_LIMIT],
		"missing": missing[:INVENTORY_LIMIT],
		"wrong": wrong[:INVENTORY_LIMIT],
	}


def _not_read(session, names=None, lock=False):
	"""Món Tại khoa của khoa phiên mà phiên chưa đọc được (nhóm Thiếu); `names` lọc theo lựa chọn, `lock` khóa dòng."""
	values = {"status": AT_DEPT, "department": session.department, "parent": session.name}
	extra = ""
	if names is not None:
		if not names:
			return []
		extra = " AND i.name IN %(names)s"
		values["names"] = tuple(names)
	return frappe.db.sql(
		f"""SELECT i.name, i.name AS linen_item, i.epc, i.linen_type, i.status, i.last_dept, i.owner_dept,
		i.last_seen_at
		FROM `tabLinen Item` i
		WHERE i.status = %(status)s AND i.last_dept = %(department)s{extra}
		AND NOT EXISTS (SELECT 1 FROM `tabRFID Scan Tag` t WHERE t.parent = %(parent)s AND t.linen_item = i.name)
		ORDER BY i.linen_type, i.name{" FOR UPDATE" if lock else ""}""",  # nosec B608 - phần ghép là hằng số
		values,
		as_dict=True,
	)


def _names(value):
	return list(dict.fromkeys(name for name in (value or ()) if isinstance(name, str) and name))


def _confirm_inventory(session, mark_missing=None, move_here=None, note=None, **_unused):
	"""Kiểm kê (FR-M3-16): món đọc được cập nhật lúc nhìn thấy và ghi sự kiện Kiểm kê; món nghi thất lạc đọc lại thì
	Tìm thấy (BRU-LIN-011). Chỉ đổi trạng thái món người dùng chọn: `mark_missing` (trong nhóm Thiếu → Nghi thất lạc),
	`move_here` (trong nhóm Sai khoa → Tại khoa của khoa này). Lựa chọn ngoài nhóm bị bỏ qua; không đổi số lần giặt."""
	kept = _kept_rows(session)
	wrong = {item.name: item for row, item in kept if row.result == WRONG_DEPT}
	moving = [wrong[name] for name in _names(move_here) if name in wrong]
	missing = _not_read(session, _names(mark_missing), lock=True)
	if not kept and not missing:
		raise _empty(session.name)
	now = now_datetime()
	read = [item for _row, item in kept]
	found = [item for row, item in kept if row.result == VALID and item.status == MISSING]
	changed = {item.name for item in found + moving}
	_move(found + moving, AT_DEPT, session, now, department=session.department)
	seen = [item.name for item in read if item.name not in changed]
	if seen:
		frappe.db.sql(
			"""UPDATE `tabLinen Item` SET last_seen_at = %(now)s, last_seen_point = %(point)s
			WHERE name IN %(names)s""",
			{"now": now, "point": session.read_point, "names": tuple(seen)},
		)
	if missing:
		frappe.db.sql(
			"""UPDATE `tabLinen Item` SET status = %(missing)s, missing_from = %(previous)s, modified = %(now)s,
			modified_by = %(user)s WHERE name IN %(names)s""",
			{
				"missing": MISSING,
				"previous": AT_DEPT,
				"now": now,
				"user": frappe.session.user,
				"names": tuple(item.name for item in missing),
			},
		)
	_events(read, INVENTORY, session, now, session.department)
	write_events(
		[
			{
				"linen_item": item.name,
				"epc": item.epc,
				"event_type": "Missing",
				"department": session.department,
				"scan_session": session.name,
				"note": _("Not found in the department inventory."),
			}
			for item in missing
		],
		now,
	)
	_close(session.name, now, note=note)
	result = {
		"session": session.name,
		"matched": sum(1 for row, _item in kept if row.result == VALID),
		"found": len(found),
		"wrong_department": len(wrong),
		"moved_here": len(moving),
		"marked_missing": len(missing),
		"missing_left": len(_not_read(session)),
		"excluded": _excluded(session.name),
	}
	audit.log("Update", SESSION, session.name, new={"status": CONFIRMED, **result}, station=session.station)
	return result


# --- Tra cứu món, thay thẻ, ghi hủy (FEAT-127; FR-M3-11.2, FR-M3-18, FR-M3-20; BRU-LIN-008; SCR-85) -------------

ITEM_FIELDS = [
	"name",
	"epc",
	"tid",
	"linen_type",
	"owner_dept",
	"status",
	"missing_from",
	"wash_count",
	"missed_read",
	"first_use_date",
	"last_seen_at",
	"last_seen_point",
	"last_dept",
	"retired_at",
	"retired_reason",
	"retired_photo",
	"retire_issue",
]


def _not_found(code):
	return _blocked(
		"RFID_ITEM_NOT_FOUND",
		_("Linen piece not found"),
		_("No linen piece has the tag or code {0}.").format(cstr(code)[:40] or "-"),
		_("Read the tag again, or type the piece code (LI-...)."),
	)


def find_item(code):
	"""Tên `Linen Item` theo mã món, EPC hiện tại hoặc EPC cũ đã thay (FR-M3-18); không có → `RFID_ITEM_NOT_FOUND`."""
	code = re.sub(r"\s+", "", cstr(code))
	if code and frappe.db.exists(ITEM, code):
		return code
	epc = code.upper()
	name = (
		frappe.db.get_value(ITEM, {"epc": epc}, "name")
		or frappe.db.get_value(EVENT, {"old_epc": epc, "event_type": "Re-tag"}, "linen_item")
		if epc
		else None
	)
	if not name:
		raise _not_found(code)
	return name


def trace(code):
	"""Thông tin món và nhật ký sự kiện, mới nhất trước (API-M3-08, FR-M3-18); chỉ đọc."""
	name = find_item(code)
	item = frappe.db.get_value(ITEM, name, ITEM_FIELDS, as_dict=True)
	item["max_wash_cycles"] = cint(frappe.db.get_value("Linen Type", item.linen_type, "max_wash_cycles"))
	events = frappe.get_all(
		EVENT,
		filters={"linen_item": name},
		fields=[
			"event_type",
			"event_at",
			"epc",
			"old_epc",
			"department",
			"scan_session",
			"ref_doctype",
			"ref_name",
			"user",
			"note",
		],
		order_by="event_at desc, creation desc",
		limit=500,
	)
	return {"item": item, "events": events}


def list_items(department=None, status=None, linen_type=None, limit=200):
	"""Danh sách món theo khoa đang ở, trạng thái, loại (màn tra cứu); mới thấy gần nhất trước."""
	filters = {}
	if department:
		filters["last_dept"] = department
	if status:
		filters["status"] = status
	if linen_type:
		filters["linen_type"] = linen_type
	return frappe.get_all(
		ITEM,
		filters=filters,
		fields=[
			"name",
			"epc",
			"linen_type",
			"status",
			"last_dept",
			"owner_dept",
			"wash_count",
			"last_seen_at",
		],
		order_by="last_seen_at desc, name desc",
		limit=min(max(cint(limit), 1), 500),
	)


def _lock_item(name):
	"""Khóa món (`FOR UPDATE`) để thay thẻ / ghi hủy; món đã hủy không đổi được nữa (`RFID_ITEM_RETIRED`)."""
	rows = (
		frappe.db.sql(
			"""SELECT name, epc, linen_type, status, owner_dept, last_dept
			FROM `tabLinen Item` WHERE name = %s FOR UPDATE""",
			name,
			as_dict=True,
		)
		if isinstance(name, str) and name
		else None
	)
	if not rows:
		raise _not_found(name)
	item = rows[0]
	if item.status == RETIRED:
		raise _blocked(
			"RFID_ITEM_RETIRED",
			_("Linen piece is retired"),
			_("{0} was retired; its tag cannot be used again.").format(item.name),
			_("Tag a new piece instead."),
		)
	return item


def retag(name, new_epc, note=None, station=None):
	"""Thay thẻ (FR-M3-11.2): món nhận EPC mới chưa dùng; EPC cũ ghi vào `old_epc` của sự kiện Thay thẻ nên không bao
	giờ dùng lại (BRU-LIN-008); món giữ nguyên lịch sử."""
	item = _lock_item(name)
	epc = normalize_epc(new_epc)
	if epc == item.epc or _items_by_epc([epc]) or voided_epcs([epc]):
		raise _blocked(
			"RFID_EPC_IN_USE",
			_("Tag is already used"),
			_("Tag {0} belongs, or once belonged, to a linen piece.").format(epc),
			_("Use a new tag that has never been sewn on."),
		)
	now = now_datetime()
	frappe.db.sql(
		"""UPDATE `tabLinen Item` SET epc = %(epc)s, tid = NULL, modified = %(now)s, modified_by = %(user)s
		WHERE name = %(name)s""",
		{"epc": epc, "now": now, "user": frappe.session.user, "name": item.name},
	)
	write_events(
		[
			{
				"linen_item": item.name,
				"epc": epc,
				"old_epc": item.epc,
				"event_type": "Re-tag",
				"department": item.last_dept,
				"note": cstr(note).strip() or None,
			}
		],
		now,
	)
	audit.log("Update", ITEM, item.name, old={"epc": item.epc}, new={"epc": epc}, station=station)
	return {"linen_item": item.name, "epc": epc, "old_epc": item.epc}


def _photo(content_base64):
	try:
		return photo.check_image(content_base64)
	except photo.PhotoError as error:
		raise _blocked(
			"PHOTO_INVALID",
			_("Photo is not valid"),
			str(error),
			_("Take the photo again (JPEG, PNG or WebP, up to 5 MB)."),
		) from None


def retire(name, reason, photo_base64, department=None, employee=None, station=None):
	"""Ghi hủy một món (FR-M3-20, A-177 D5): lý do và ảnh bắt buộc; ghi sổ một `Linen Issue` Hủy 1 chiếc (khoa: tham số,
	khoa đang ở hoặc khoa sở hữu), món sang Đã hủy, sự kiện Hủy. Món đã hủy đọc lại báo Đã hủy (FR-M3-14.1)."""
	item = _lock_item(name)
	reason = cstr(reason).strip()
	if not reason:
		frappe.throw(_("Enter the reason for disposing of the linen."))
	data, suffix = _photo(photo_base64)
	department = department or item.last_dept or item.owner_dept
	if not department:
		raise _blocked(
			"RFID_DEPARTMENT_REQUIRED",
			_("Department is required"),
			_("{0} is not at a department and has no owner department.").format(item.name),
			_("Choose the department the disposal is counted against."),
		)
	_check_department(department)
	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{item.name}-{frappe.generate_hash(length=8)}.{suffix}",
			"attached_to_doctype": ITEM,
			"attached_to_name": item.name,
			"content": data,
			"is_private": 1,
		}
	)
	file_doc.save(ignore_permissions=True)
	weight = _std_weights([item.linen_type]).get(item.linen_type, 0)
	doc = frappe.get_doc(
		{
			"doctype": "Linen Issue",
			"kind": reconcile.DISPOSE,
			"department": department,
			"issued_by": employee,
			"station": station,
			"reason": reason,
			"evidence": file_doc.file_url,
			"entry_mode": RFID_SOURCE,
			"lines": [
				{
					"linen_type": item.linen_type,
					"qty": 1,
					"weight_kg": round(weight, collection.WEIGHT_DIGITS),
					"weight_source": collection.SOURCE_CONVERTED,
					"entry_source": RFID_SOURCE,
				}
			],
		}
	)
	doc.flags.tc_rfid = True
	doc.insert()
	doc.submit()
	now = now_datetime()
	frappe.db.sql(
		"""UPDATE `tabLinen Item` SET status = %(retired)s, missing_from = NULL, retired_at = %(now)s,
		retired_reason = %(reason)s, retired_photo = %(photo)s, retire_issue = %(issue)s, modified = %(now)s,
		modified_by = %(user)s WHERE name = %(name)s""",
		{
			"retired": RETIRED,
			"now": now,
			"reason": reason,
			"photo": file_doc.file_url,
			"issue": doc.name,
			"user": frappe.session.user,
			"name": item.name,
		},
	)
	write_events(
		[
			{
				"linen_item": item.name,
				"epc": item.epc,
				"event_type": "Retire",
				"department": department,
				"ref_doctype": doc.doctype,
				"ref_name": doc.name,
				"note": reason,
			}
		],
		now,
	)
	audit.log(
		"Update",
		ITEM,
		item.name,
		old={"status": item.status},
		new={"status": RETIRED, "retire_issue": doc.name},
		station=station,
	)
	return {"linen_item": item.name, "status": RETIRED, "issue": doc.name}
