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
from frappe.utils import cint, cstr, flt, now_datetime

from tracecore.core import audit
from tracecore.core.errors import Block, BlockedError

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
	from tracecore.linen import collection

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
			is_infectious, weight_kg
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
	handler = {TAG: _confirm_tag}.get(session.purpose)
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


def _confirm_tag(session):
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


def cancel(name):
	"""Hủy phiên Nháp: không đổi món nào."""
	session = _lock(name)
	now = now_datetime()
	frappe.db.set_value(SESSION, session.name, {"status": CANCELLED, "ended_at": now}, update_modified=True)
	return {"session": session.name, "status": CANCELLED}
