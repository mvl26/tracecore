"""Phiếu yêu cầu tiệt trùng = yêu cầu lấy đồ bẩn khoa gửi KSNK (FEAT-100 A-160 FR-M2-26; FEAT-106 A-167 P8
FR-M2-26.4..26.8; cổng khoa của Page tc-flow).

Phiếu chỉ là thông báo cho KSNK: KHÔNG đổi trạng thái Set Unit hay Pack và không gọi ``core.step_gate``; bộ chỉ đổi
trạng thái khi KTV quét tiếp nhận tại T1 (BRU-FLOW-003), bộ chưa dùng về T1 vẫn tính Trả không sử dụng (FR-M2-01.3).

Trạng thái phiếu (`status`) lưu trên chứng từ: Waiting → Received (T1 quét mã phiếu, hoặc T1 đã nhận đủ mọi bộ) →
Completed (mọi bộ đã nhận đều cấp phát lại cho khoa hoặc đã đóng), hoặc Cancelled (người lập / R02 hủy khi còn
Waiting, có lý do). Tiến độ từng bộ suy ra lúc đọc từ phiếu tiếp nhận T1, trạng thái Set Unit và phiếu cấp phát T7.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, get_fullname, getdate, now_datetime

from tracecore.core import notification
from tracecore.reprocessing import usage as usage_service

CONDITIONS = ("Complete", "Missing instruments", "Damaged", "Sharps inside")
PRIORITIES = ("Normal", "Urgent")
WAITING, PARTLY, RECEIVED = "Waiting", "Partly received", "Received"
COMPLETED, CANCELLED = "Completed", "Cancelled"
OPEN_STATUSES = (WAITING, RECEIVED)
MISSING = "Missing"
REVIEWER_ROLE = "TC R02"  # hủy hộ khoa (FR-M2-26.8)
OVERDUE_EVENT = "STERILIZE_REQUEST_OVERDUE"
CLOSED_SET_STATUSES = ("Disposed", "End of Life")
MAX_UNTRACKED_QTY = 9999
DOCTYPE = "Dirty Return Request"

# bộ của dòng yêu cầu đã được T1 tiếp nhận sau thời điểm gửi
_RECEIVED_SQL = """exists (
	select 1 from `tabDirty Receipt Item` item
	join `tabDirty Receipt` receipt on receipt.name = item.parent and item.parenttype = 'Dirty Receipt'
	where item.set_unit = line.set_unit and ifnull(receipt.abandoned, 0) = 0
		and item.creation >= request.requested_at)"""

# bộ đã được cấp phát lại (T7, phiếu ghi sổ) cho chính khoa sau thời điểm gửi
_RETURNED_SQL = """exists (
	select 1 from `tabIssue Note Pack` issued
	join `tabIssue Note` note on note.name = issued.parent and issued.parenttype = 'Issue Note'
	where issued.set_unit = line.set_unit and note.docstatus = 1 and note.department = request.department
		and note.issued_at > request.requested_at)"""


class ReturnRejected(Exception):
	"""Từ chối nghiệp vụ: kết quả (title) → lý do (reason) → hành động (action)."""

	def __init__(self, code, reason, action, title=None):
		super().__init__(code)
		self.code = code
		self.title = title or _("The pickup request was not sent")
		self.reason = reason
		self.action = action

	def as_dict(self):
		return {"code": self.code, "title": self.title, "reason": self.reason, "action": self.action}


def pending_sets(department):
	"""Set ID của khoa đang nằm trong phiếu Waiting mà T1 chưa tiếp nhận."""
	rows = frappe.db.sql(
		f"""select distinct line.set_unit from `tabDirty Return Request Item` line
		join `tabDirty Return Request` request
			on request.name = line.parent and line.parenttype = 'Dirty Return Request'
		where request.docstatus = 1 and request.status = %s and request.department = %s
			and not {_RECEIVED_SQL}""",  # nosec B608
		(WAITING, department),
	)
	return {row[0] for row in rows}


def _sets_at(department):
	"""Bộ của khoa có thể trả: gói đang tại khoa (chưa dùng) rồi gói đã dùng mà bộ chưa về T1; mỗi bộ một dòng."""
	overview = usage_service.department_overview(department)
	sources = [(row, False) for row in overview["at_department"]]
	sources += [(row, True) for row in overview["waiting_return"]]
	if not sources:
		return []
	packs = {
		row.name: row
		for row in frappe.get_all(
			"Pack",
			filters={"name": ["in", [row["cycle_id"] for row, _used in sources]]},
			fields=["name", "set_unit", "set_type"],
		)
	}
	rows, seen = [], set()
	for source, used in sources:
		pack = packs.get(source["cycle_id"])
		if not pack or not pack.set_unit or pack.set_unit in seen:
			continue
		seen.add(pack.set_unit)
		rows.append(
			{
				"set_id": pack.set_unit,
				"set_type": pack.set_type,
				"set_name": source.get("set_name") or pack.set_type,
				"cycle_id": pack.name,
				"used": used,
			}
		)
	return rows


def candidates(department):
	"""Bộ có thể trả của khoa, trừ bộ đã nằm trong yêu cầu đang chờ KSNK lấy (FR-M2-26.2)."""
	waiting = pending_sets(department)
	return [row for row in _sets_at(department) if row["set_id"] not in waiting]


# --- Lập phiếu (FR-M2-26, FR-M2-26.4) ----------------------------------------------------------------------


def _json_list(value):
	if isinstance(value, str):
		try:
			value = frappe.parse_json(value) if value.strip() else []
		except Exception:
			value = None
	return [line for line in value if isinstance(line, dict)] if isinstance(value, list) else []


def _no_lines():
	return ReturnRejected(
		"NO_SETS",
		_("No set or untracked item was chosen."),
		_("Tick at least one set or add an untracked item, then send the request again."),
	)


def _untracked_lines(untracked):
	rows = []
	for line in _json_list(untracked):
		description = str(line.get("description") or "").strip()
		qty = cint(line.get("qty"))
		if not description or qty < 1 or qty > MAX_UNTRACKED_QTY:
			raise ReturnRejected(
				"UNTRACKED_INVALID",
				_("Each untracked item needs a description and a quantity from 1 to {0}.").format(
					MAX_UNTRACKED_QTY
				),
				_("Fix the untracked item lines, then send the request again."),
			)
		rows.append({"description": description[:140], "qty": qty, "note": str(line.get("note") or "")[:140]})
	return rows


def _priority(priority, needed_by):
	priority = priority or PRIORITIES[0]
	if priority not in PRIORITIES:
		raise ReturnRejected(
			"PRIORITY_INVALID",
			_("Priority {0} is not valid.").format(priority),
			_("Choose Normal or Urgent, then send the request again."),
		)
	needed = get_datetime(needed_by) if needed_by else None
	if priority == "Urgent" and not needed:
		raise ReturnRejected(
			"NEEDED_BY_REQUIRED",
			_("An urgent request needs the time the sets are needed back."),
			_("Enter the needed-by time, then send the request again."),
		)
	if needed and needed <= now_datetime():
		raise ReturnRejected(
			"NEEDED_BY_PAST",
			_("The needed-by time {0} is already past.").format(needed.strftime("%d/%m/%Y %H:%M")),
			_("Enter a later time, then send the request again."),
		)
	return priority, needed


def create(department, items, client_ts=None, priority=None, needed_by=None, untracked=None):
	"""Ghi sổ một phiếu cho các bộ ``[{"set_id", "condition"}]`` và dòng không mã ``[{"description", "qty",
	"note"?}]``; cần ≥ 1 bộ hoặc ≥ 1 dòng không mã. Trả ``{"request", "set_count"}``."""
	lines = _json_list(items)
	extra = _untracked_lines(untracked)
	if not lines and not extra:
		raise _no_lines()
	priority, needed = _priority(priority, needed_by)
	available = {row["set_id"]: row for row in candidates(department)} if lines else {}
	chosen = []
	for line in lines:
		set_id = str(line.get("set_id") or "")
		condition = line.get("condition") or CONDITIONS[0]
		if condition not in CONDITIONS:
			raise ReturnRejected(
				"CONDITION_INVALID",
				_("The condition on return of set {0} is not valid.").format(set_id),
				_("Choose the condition again, then send the request again."),
			)
		if set_id in {row["set_unit"] for row in chosen}:
			raise ReturnRejected(
				"SET_REPEATED",
				_("Set {0} is in the request twice.").format(set_id),
				_("Refresh the list, then send the request again."),
			)
		row = available.get(set_id)
		if not row:
			raise ReturnRejected(
				"SET_NOT_RETURNABLE",
				_("Set {0} is not at this department or is already in a request waiting for pickup.").format(
					set_id
				),
				_("Refresh the list and choose again."),
			)
		chosen.append(
			{
				"set_unit": set_id,
				"set_type": row["set_type"],
				"set_name": row["set_name"],
				"pack": row["cycle_id"],
				"used": 1 if row["used"] else 0,
				"return_condition": condition,
			}
		)
	user = frappe.session.user
	doc = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"department": department,
			"department_name": frappe.db.get_value("Department", department, "department_name"),
			"requested_by": user,
			"requested_by_name": get_fullname(user),
			"requested_at": now_datetime(),
			"client_ts": client_ts,
			"status": WAITING,
			"priority": priority,
			"needed_by": needed,
			"set_count": len(chosen),
			"items": chosen,
			"untracked_items": extra,
		}
	)
	doc.flags.tc_dirty_return = True
	doc.insert(ignore_permissions=True)
	doc.submit()
	return {"request": doc.name, "set_count": len(chosen)}


# --- Hủy (FR-M2-26.8) ----------------------------------------------------------------------------------------


def _may_cancel(doc, user=None):
	user = user or frappe.session.user
	return user in (doc.requested_by, "Administrator") or REVIEWER_ROLE in frappe.get_roles(user)


def cancel(request, reason, client_ts=None):
	"""Hủy phiếu còn Waiting: người lập hoặc R02, lý do bắt buộc; giữ chứng từ (docstatus 2) và ghi Audit Log."""
	title = _("The request was not cancelled")
	if not request or not frappe.db.exists(DOCTYPE, request):
		raise ReturnRejected(
			"REQUEST_NOT_FOUND",
			_("Request {0} does not exist.").format(request or "-"),
			_("Refresh the list."),
			title,
		)
	doc = frappe.get_doc(DOCTYPE, request)
	if doc.docstatus != 1 or doc.status != WAITING:
		raise ReturnRejected(
			"REQUEST_NOT_WAITING",
			_("Request {0} is {1}; only a request waiting for pickup can be cancelled.").format(
				doc.name, _(doc.status, context=DOCTYPE)
			),
			_("Refresh the list."),
			title,
		)
	if not _may_cancel(doc):
		raise ReturnRejected(
			"CANCEL_NOT_ALLOWED",
			_("Only the person who made request {0} or R02 can cancel it.").format(doc.name),
			_("Ask {0} or R02 to cancel the request.").format(doc.requested_by_name or doc.requested_by),
			title,
		)
	reason = (reason or "").strip()
	if not reason:
		raise ReturnRejected(
			"REASON_REQUIRED", _("The reason for cancelling is required."), _("Type the reason."), title
		)
	doc.update(
		{
			"status": CANCELLED,
			"cancel_reason": reason[:500],
			"cancelled_by": frappe.session.user,
			"cancelled_at": now_datetime(),
		}
	)
	doc.flags.tc_dirty_return = True
	doc.flags.ignore_permissions = True
	doc.flags.tc_audit_reason = reason[:500]
	doc.cancel()
	return {"request": doc.name, "status": CANCELLED}


# --- T1 quét mã phiếu, đối chiếu (FR-M2-26.5) ----------------------------------------------------------------


def for_receipt(request, department=None):
	"""Phiếu Waiting để gắn vào phiếu tiếp nhận T1; sai → ReturnRejected (REQUEST_NOT_FOUND / _NOT_WAITING /
	_OTHER_DEPARTMENT)."""
	title = _("Sterilization request cannot be received")
	if not request or not frappe.db.exists(DOCTYPE, request):
		raise ReturnRejected(
			"REQUEST_NOT_FOUND",
			_("Request {0} does not exist in TraceCore.").format(request or "-"),
			_("Check the request slip, or receive the sets without it."),
			title,
		)
	doc = frappe.get_doc(DOCTYPE, request)
	if doc.docstatus != 1 or doc.status != WAITING:
		raise ReturnRejected(
			"REQUEST_NOT_WAITING",
			_("Request {0} is {1}, not waiting for pickup.").format(doc.name, _(doc.status, context=DOCTYPE)),
			_("Receive the sets without the request slip, or ask the department for the right slip."),
			title,
		)
	if department and doc.department != department:
		raise ReturnRejected(
			"REQUEST_OTHER_DEPARTMENT",
			_("Request {0} belongs to {1}, not to the department of this receipt.").format(
				doc.name, doc.department_name or doc.department
			),
			_("Open a new receipt for that department, then scan the request slip."),
			title,
		)
	return doc


def receipt_view(request, scanned):
	"""Danh sách đối chiếu cho kiosk T1: bộ của phiếu (đã quét chưa), bộ quét thừa, dòng không mã."""
	doc = frappe.get_doc(DOCTYPE, request)
	scanned = list(scanned)
	expected = [row.set_unit for row in doc.items]
	return {
		"request": doc.name,
		"priority": doc.priority,
		"needed_by": doc.needed_by,
		"requested_by_name": doc.requested_by_name,
		"sets": [
			{
				"set_id": row.set_unit,
				"set_name": row.set_name or row.set_type,
				"condition": row.return_condition,
				"scanned": row.set_unit in scanned,
			}
			for row in doc.items
		],
		"untracked": [
			{"line": row.name, "description": row.description, "qty": cint(row.qty), "note": row.note}
			for row in doc.untracked_items
		],
		"extra": [set_id for set_id in scanned if set_id not in expected],
		"missing": [set_id for set_id in expected if set_id not in scanned],
	}


def mark_received(request, receipt, scanned, untracked=None):
	"""Ghi kết quả đối chiếu khi phiếu tiếp nhận T1 ghi sổ: từng bộ Received/Missing, bộ thừa, số lượng không mã
	thực nhận (mặc định bằng số yêu cầu); phiếu → Received kể cả khi thiếu."""
	doc = frappe.get_doc(DOCTYPE, request)
	scanned = set(scanned)
	received = untracked or {}
	for row in doc.items:
		result = RECEIVED if row.set_unit in scanned else MISSING
		frappe.db.set_value(row.doctype, row.name, "t1_result", result, update_modified=False)
	for row in doc.untracked_items:
		qty = received.get(row.name)
		qty = cint(row.qty) if qty in (None, "") else max(0, min(cint(qty), MAX_UNTRACKED_QTY))
		frappe.db.set_value(row.doctype, row.name, "received_qty", qty, update_modified=False)
	expected = {row.set_unit for row in doc.items}
	frappe.db.set_value(
		DOCTYPE,
		doc.name,
		{
			"status": RECEIVED,
			"dirty_receipt": receipt,
			"received_at": now_datetime(),
			"extra_sets": ", ".join(sorted(scanned - expected)) or None,
		},
	)


def refresh_received(department):
	"""Phiếu Waiting không quét mã tại T1: T1 đã nhận đủ mọi bộ sau thời điểm gửi → Received (FR-M2-26.3)."""
	names = frappe.db.sql_list(
		f"""select request.name from `tabDirty Return Request` request
		where request.docstatus = 1 and request.status = %s and request.department = %s and request.set_count > 0
			and not exists (
				select 1 from `tabDirty Return Request Item` line
				where line.parent = request.name and line.parenttype = 'Dirty Return Request' and not {_RECEIVED_SQL})""",  # nosec B608
		(WAITING, department),
	)
	for name in names:
		mark_received(
			name, None, frappe.get_all("Dirty Return Request Item", {"parent": name}, pluck="set_unit")
		)
	return names


# --- Tiến độ, hoàn thành (FR-M2-26.6) -------------------------------------------------------------------------


def _stage(row):
	if row.t1_result == MISSING:
		return MISSING
	if not (row.t1_result == RECEIVED or cint(row.received)):
		return WAITING
	if cint(row.returned):
		return "Returned"
	if row.unit_status in CLOSED_SET_STATUSES:
		return "Closed"
	if row.unit_status == "Sterile":
		return "Ready"
	return "Processing"


def progress(request):
	"""Tiến độ phiếu: từng bộ (Waiting / Missing / Processing / Ready / Returned / Closed), x/y = đã trả hoặc đóng /
	bộ không thiếu. Phiếu Received có x = y → lưu Completed."""
	rows = frappe.db.sql(
		f"""select line.set_unit, line.set_name, line.set_type, line.return_condition, line.t1_result,
			unit.status as unit_status,
			case when {_RECEIVED_SQL} then 1 else 0 end as received,
			case when {_RETURNED_SQL} then 1 else 0 end as returned
		from `tabDirty Return Request Item` line
		join `tabDirty Return Request` request on request.name = line.parent
		left join `tabSet Unit` unit on unit.name = line.set_unit
		where line.parent = %s and line.parenttype = 'Dirty Return Request'
		order by line.idx asc""",  # nosec B608
		(request,),
		as_dict=True,
	)
	sets = [
		{
			"set_id": row.set_unit,
			"set_name": row.set_name or row.set_type,
			"condition": row.return_condition,
			"stage": _stage(row),
		}
		for row in rows
	]
	counted = [row for row in sets if row["stage"] != MISSING]
	done = sum(1 for row in counted if row["stage"] in ("Returned", "Closed"))
	status = frappe.db.get_value(DOCTYPE, request, "status")
	if status == RECEIVED and done == len(counted):
		frappe.db.set_value(DOCTYPE, request, {"status": COMPLETED, "completed_at": now_datetime()})
		status = COMPLETED
	return {"request": request, "status": status, "done": done, "total": len(counted), "sets": sets}


def _overdue(row, now=None):
	return bool(
		row.priority == "Urgent"
		and row.needed_by
		and row.status in OPEN_STATUSES
		and get_datetime(row.needed_by) < (now or now_datetime())
	)


def open_requests(department):
	"""Phiếu của khoa còn mở (Waiting / Received, mọi ngày) và phiếu Hoàn thành / Hủy hôm nay; mới gửi trước."""
	start = getdate()
	rows = frappe.db.sql(
		"""select request.name as request, request.requested_at, request.requested_by,
			request.requested_by_name, request.priority, request.needed_by, request.status, request.set_count,
			request.cancel_reason, request.received_at,
			(select count(*) from `tabDirty Return Request Untracked Item` extra
				where extra.parent = request.name and extra.parenttype = 'Dirty Return Request') as untracked_count
		from `tabDirty Return Request` request
		where request.department = %(department)s and request.docstatus in (1, 2)
			and (request.status in %(open)s
				or (request.status = %(completed)s and request.completed_at >= %(start)s)
				or (request.status = %(cancelled)s and request.cancelled_at >= %(start)s))
		order by request.requested_at desc, request.name desc""",
		{
			"department": department,
			"open": OPEN_STATUSES,
			"completed": COMPLETED,
			"cancelled": CANCELLED,
			"start": start,
		},
		as_dict=True,
	)
	now = now_datetime()
	reviewer = REVIEWER_ROLE in frappe.get_roles()
	for row in rows:
		if row.status != CANCELLED:
			state = progress(row.request)
			row.update({"status": state["status"], "done": state["done"], "total": state["total"]})
			row["sets"] = state["sets"]
		else:
			row.update({"done": 0, "total": cint(row.set_count), "sets": []})
		row["set_count"] = cint(row.set_count)
		row["untracked_count"] = cint(row.untracked_count)
		row["overdue"] = _overdue(row, now)
		row["can_cancel"] = row.status == WAITING and (
			reviewer or frappe.session.user in (row.requested_by, "Administrator")
		)
	return rows


# --- Gấp quá hạn, hàng đợi trạm (FR-M2-26.7) ---------------------------------------------------------------


def run_overdue():
	"""Job 15 phút: phiếu Gấp chưa Hoàn thành quá `needed_by` → báo R02 một lần mỗi phiếu."""
	names = frappe.get_all(
		DOCTYPE,
		filters={
			"docstatus": 1,
			"priority": "Urgent",
			"status": ["in", OPEN_STATUSES],
			"needed_by": ["<", now_datetime()],
			"overdue_notified_at": ["is", "not set"],
		},
		pluck="name",
	)
	count = 0
	for name in names:
		if progress(name)["status"] == COMPLETED:
			continue
		doc = frappe.get_doc(DOCTYPE, name)
		subject = _("Urgent sterilization request {0} of {1} is past its needed-by time {2}").format(
			doc.name,
			doc.department_name or doc.department,
			get_datetime(doc.needed_by).strftime("%d/%m/%Y %H:%M"),
		)
		notification.emit(OVERDUE_EVENT, doc, subject)
		frappe.db.set_value(DOCTYPE, name, "overdue_notified_at", now_datetime(), update_modified=False)
		count += 1
	return count


def urgent_sets():
	"""Bộ thuộc phiếu Gấp còn mở (trừ bộ thiếu): ``{set_id: {"request", "needed_by", "overdue"}}``, hạn sớm nhất."""
	rows = frappe.db.sql(
		"""select line.set_unit, request.name, request.needed_by
		from `tabDirty Return Request Item` line
		join `tabDirty Return Request` request
			on request.name = line.parent and line.parenttype = 'Dirty Return Request'
		where request.docstatus = 1 and request.priority = 'Urgent' and request.status in %s
			and ifnull(line.t1_result, '') != %s
		order by request.needed_by asc""",
		(OPEN_STATUSES, MISSING),
		as_dict=True,
	)
	now, out = now_datetime(), {}
	for row in rows:
		if row.set_unit in out:
			continue
		out[row.set_unit] = {
			"request": row.name,
			"needed_by": row.needed_by,
			"overdue": bool(row.needed_by and get_datetime(row.needed_by) < now),
		}
	return out


# --- Danh sách theo ngày (FEAT-100, giữ cho tương thích) -------------------------------------------------------


def requests_on(department, day):
	"""Yêu cầu khoa đã gửi trong ngày ``day``, mới nhất trước, kèm số bộ T1 đã tiếp nhận và trạng thái."""
	start = getdate(day)
	rows = frappe.db.sql(
		f"""select request.name as request, request.requested_at, request.requested_by_name,
			count(*) as set_count, sum(case when {_RECEIVED_SQL} then 1 else 0 end) as received_count
		from `tabDirty Return Request` request
		join `tabDirty Return Request Item` line
			on line.parent = request.name and line.parenttype = 'Dirty Return Request'
		where request.docstatus = 1 and request.department = %s
			and request.requested_at >= %s and request.requested_at < %s
		group by request.name, request.requested_at, request.requested_by_name
		order by request.requested_at desc, request.name desc""",  # nosec B608
		(department, start, add_days(start, 1)),
		as_dict=True,
	)
	for row in rows:
		row["set_count"] = int(row["set_count"] or 0)
		row["received_count"] = int(row["received_count"] or 0)
		if row["received_count"] >= row["set_count"]:
			row["status"] = RECEIVED
		else:
			row["status"] = PARTLY if row["received_count"] else WAITING
	return rows


def sets_on(department, day):
	"""Từng bộ khoa đã gửi trong ngày ``day`` (mỗi bộ một dòng, mới gửi trước) kèm tình trạng và đã về T1 chưa."""
	start = getdate(day)
	rows = frappe.db.sql(
		f"""select line.set_unit as set_id, line.set_type, line.set_name, line.return_condition as `condition`,
			request.name as request, request.requested_at, request.requested_by_name,
			case when {_RECEIVED_SQL} then 1 else 0 end as received
		from `tabDirty Return Request` request
		join `tabDirty Return Request Item` line
			on line.parent = request.name and line.parenttype = 'Dirty Return Request'
		where request.docstatus = 1 and request.department = %s
			and request.requested_at >= %s and request.requested_at < %s
		order by request.requested_at desc, request.name desc, line.idx asc""",  # nosec B608
		(department, start, add_days(start, 1)),
		as_dict=True,
	)
	for row in rows:
		row["received"] = bool(row["received"])
	return rows
