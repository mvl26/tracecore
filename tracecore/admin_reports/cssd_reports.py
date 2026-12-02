"""4 báo cáo quản trị CSSD (FEAT-108, SCR-77, FR-M9-38..41; Amendment A-169).

Chỉ đọc, truy vấn DocType theo tên (M9 không import M1/M2/M8):

- `stock_rows`: tồn kho thời gian thực theo loại bộ x vị trí (kệ kho vô khuẩn + dòng tổng so cơ số Sterile Stock, trạm
  đang xử lý, chờ tiếp nhận, khoa so cơ số Department Stock), hạn sớm nhất.
- `usage_rows`: tần suất sử dụng/xử lý theo loại bộ trong kỳ, xếp hạng Top N.
- `life_rows`: khấu hao và tuổi thọ từng bộ (ngày cấp Set ID, chu trình còn lại, tốc độ, ngày dự kiến hết, sửa chữa).
- `safety_rows`: gói quá hạn / sắp hết hạn / lưu quá số ngày, ở kho vô khuẩn và tại khoa, kèm hành động cần làm.

Ngưỡng của FR-M9-41 ở `TraceCore Settings.storage_expiring_days` / `storage_max_days`, bộ lọc báo cáo ghi đè tạm thời.
"""

import math
from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, flt, get_datetime, getdate, today

from tracecore.admin_reports import sterilization_log as slog

SETTINGS = "TraceCore Settings"
DEFAULT_EXPIRING_DAYS = 7
IN_STOCK, RELEASED, ISSUED, VOID = "In Sterile Stock", "Released", "Issued", "Void"
PROCESSING_STATUSES = ("Processing", "Reprocess")
AWAITING_RECEIPT = "Awaiting Receipt"
STORE, PROCESSING, DEPARTMENT = "Sterile Store", "Processing", "Department"
OK, BELOW, ABOVE = "OK", "Below Minimum", "Above Maximum"
EXPIRED, EXPIRING, TOO_LONG = "Expired", "Expiring", "Stored Too Long"
MOST, LEAST = "Most Used", "Least Used"
DEFAULT_TOP_N = 10
SECONDS_PER_DAY = 86400


def _set_type_names(names):
	names = [name for name in set(names) if name]
	if not names:
		return {}
	return dict(
		frappe.get_all(
			"Instrument Set Type",
			filters={"name": ["in", names]},
			fields=["name", "set_type_name"],
			as_list=True,
		)
	)


def _par_status(qty, par):
	if not par:
		return None
	if qty < cint(par.min_qty):
		return BELOW
	if cint(par.max_qty) and qty > cint(par.max_qty):
		return ABOVE
	return OK


def _pars(kind, set_type=None):
	"""``{(loại bộ, khoa hoặc None): Par Level}`` đang hiệu lực của `kind` (chỉ loại `set_type` nếu có)."""
	values = {"par_kind": kind, "target_doctype": "Instrument Set Type", "is_active": 1}
	if set_type:
		values["target"] = set_type
	rows = frappe.get_all("Par Level", filters=values, fields=["target", "department", "min_qty", "max_qty"])
	return {(row.target, row.department or None): row for row in rows}


# --- FR-M9-38: tồn kho thời gian thực ---------------------------------------------------------------------------


def stock_rows(filters=None):
	"""Số gói/bộ theo loại bộ x vị trí; dòng ``is_total`` của kho so với cơ số kho vô khuẩn."""
	filters = frappe._dict(filters or {})
	kind = filters.get("place_kind")
	rows = []
	if kind in (None, "", STORE):
		rows += _store_stock(filters)
	if kind in (None, "", PROCESSING, AWAITING_RECEIPT):
		rows += _processing_stock(filters, kind)
	if kind in (None, "", DEPARTMENT):
		rows += _department_stock(filters)
	names = _set_type_names(row["set_type"] for row in rows)
	for row in rows:
		row["set_type_name"] = names.get(row["set_type"], row["set_type"])
	order = {STORE: 0, PROCESSING: 1, AWAITING_RECEIPT: 2, DEPARTMENT: 3}
	return sorted(
		rows,
		key=lambda r: (
			r["set_type_name"] or "",
			order[r["place_kind"]],
			r.get("is_total", 0),
			r["place_name"] or "",
		),
	)


def _pack_filters(filters, statuses):
	values = {"docstatus": 1, "status": ["in", statuses]}
	if filters.get("set_type"):
		values["set_type"] = filters.set_type
	return values


def _store_stock(filters):
	usable = getdate(today())
	packs = frappe.get_all(
		"Pack",
		filters=_pack_filters(filters, [IN_STOCK, RELEASED]),
		fields=["set_type", "status", "location", "expiry"],
	)
	shelves = dict(frappe.get_all("Sterile Location", fields=["name", "location_name"], as_list=True))
	groups, totals = {}, {}
	for pack in packs:
		if pack.expiry and getdate(pack.expiry) < usable:
			continue  # quá hạn: không còn dùng được, xem Báo cáo an toàn lưu kho
		place = pack.location if pack.status == IN_STOCK else None
		key = (pack.set_type, place)
		entry = groups.setdefault(
			key,
			{
				"set_type": pack.set_type,
				"place_kind": STORE,
				"place": place,
				"place_name": shelves.get(place, place) if place else _("Awaiting putaway"),
				"qty": 0,
				"nearest_expiry": None,
			},
		)
		_add(entry, pack.expiry)
		if pack.status == IN_STOCK:
			_add(totals.setdefault(pack.set_type, {"qty": 0, "nearest_expiry": None}), pack.expiry)
	pars = _pars("Sterile Stock", filters.get("set_type"))
	for set_type, department in pars:
		if not department:
			totals.setdefault(set_type, {"qty": 0, "nearest_expiry": None})  # có cơ số mà hết hàng: vẫn báo
	rows = list(groups.values())
	for set_type, total in totals.items():
		par = pars.get((set_type, None))
		rows.append(
			{
				"set_type": set_type,
				"place_kind": STORE,
				"place": None,
				"place_name": _("Whole sterile store"),
				"is_total": 1,
				**total,
				**_par_values(total["qty"], par),
			}
		)
	return rows


def _add(entry, expiry):
	entry["qty"] += 1
	if expiry and (not entry["nearest_expiry"] or getdate(expiry) < getdate(entry["nearest_expiry"])):
		entry["nearest_expiry"] = getdate(expiry)


def _par_values(qty, par):
	return {
		"min_qty": cint(par.min_qty) if par else None,
		"max_qty": cint(par.max_qty) if par else None,
		"par_status": _par_status(qty, par),
	}


def _processing_stock(filters, kind):
	statuses = []
	if kind in (None, "", PROCESSING):
		statuses += PROCESSING_STATUSES
	if kind in (None, "", AWAITING_RECEIPT):
		statuses.append(AWAITING_RECEIPT)
	values = {"status": ["in", statuses], "is_loaner": 0}
	if filters.get("set_type"):
		values["set_type"] = filters.set_type
	units = frappe.get_all("Set Unit", filters=values, fields=["set_type", "status", "current_station"])
	stations = dict(frappe.get_all("Zone Station", fields=["name", "zone_station_name"], as_list=True))
	groups = {}
	for unit in units:
		waiting = unit.status == AWAITING_RECEIPT
		place = None if waiting else unit.current_station
		key = (unit.set_type, waiting, place)
		entry = groups.setdefault(
			key,
			{
				"set_type": unit.set_type,
				"place_kind": AWAITING_RECEIPT if waiting else PROCESSING,
				"place": place,
				"place_name": _("Awaiting receipt at T1")
				if waiting
				else (stations.get(place) or place or _("No station")),
				"qty": 0,
				"nearest_expiry": None,
			},
		)
		entry["qty"] += 1
	return list(groups.values())


def _department_stock(filters):
	values = _pack_filters(filters, [ISSUED])
	if filters.get("department"):
		values["department"] = filters.department
	packs = frappe.get_all("Pack", filters=values, fields=["set_type", "department", "expiry"])
	names = _department_names(pack.department for pack in packs)
	groups = {}
	for pack in packs:
		entry = groups.setdefault(
			(pack.set_type, pack.department),
			{
				"set_type": pack.set_type,
				"place_kind": DEPARTMENT,
				"place": pack.department,
				"place_name": names.get(pack.department, pack.department) or _("No department"),
				"qty": 0,
				"nearest_expiry": None,
			},
		)
		_add(entry, pack.expiry)
	pars = _pars("Department Stock", filters.get("set_type"))
	for (set_type, department), entry in groups.items():
		entry.update(_par_values(entry["qty"], pars.get((set_type, department))))
	return list(groups.values())


def _department_names(names):
	names = [name for name in set(names) if name]
	if not names:
		return {}
	return dict(
		frappe.get_all(
			"Department", filters={"name": ["in", names]}, fields=["name", "department_name"], as_list=True
		)
	)


# --- FR-M9-39: tần suất sử dụng / xử lý ------------------------------------------------------------------------


def _types_with_instrument(instrument):
	return set(
		frappe.get_all("Set BOM Item", filters={"instrument": instrument}, pluck="set_type", distinct=True)
	)


def usage_rows(filters=None):
	"""Theo loại bộ trong kỳ: số bộ, chu trình, sử dụng cho bệnh nhân, trả không dùng, vòng quay, xếp hạng Top N."""
	filters = frappe._dict(filters or {})
	start, end = slog.period(filters)
	unit_filters = {"is_loaner": 0, "status": ["not in", slog.INACTIVE_SET_STATUSES]}
	if filters.get("set_type"):
		unit_filters["set_type"] = filters.set_type
	if filters.get("department"):
		unit_filters["department"] = filters.department
	units = frappe.get_all("Set Unit", filters=unit_filters, fields=["name", "set_type"])
	if filters.get("instrument"):
		allowed = _types_with_instrument(filters.instrument)
		units = [unit for unit in units if unit.set_type in allowed]
	set_counts = defaultdict(int)
	for unit in units:
		set_counts[unit.set_type] += 1
	types = set(set_counts)
	unit_names = [unit.name for unit in units]
	cycles, gaps = _cycles(unit_names, start, end)
	uses = _count_by_type(
		"""select s.set_type, count(*) from `tabUsage Record` u
		join `tabSet Unit` s on s.name = u.set_unit
		where u.docstatus = 1 and u.used_at between %(start)s and %(end)s {department}
		group by s.set_type""",
		filters,
		start,
		end,
	)
	returned = _count_by_type(
		"""select s.set_type, count(*) from `tabPack` u
		join `tabSet Unit` s on s.name = u.set_unit
		where u.docstatus = 1 and u.status = 'Void' and u.void_reason = 'Returned Unused'
			and u.modified between %(start)s and %(end)s {department}
		group by s.set_type""",
		filters,
		start,
		end,
	)
	names = _set_type_names(types)
	rows = []
	for set_type in types:
		count = set_counts[set_type]
		type_gaps = gaps.get(set_type) or []
		rows.append(
			{
				"set_type": set_type,
				"set_type_name": names.get(set_type, set_type),
				"set_count": count,
				"cycles": cycles.get(set_type, 0),
				"uses": cint(uses.get(set_type)),
				"returned_unused": cint(returned.get(set_type)),
				"turnover": round(cycles.get(set_type, 0) / count, 2) if count else 0,
				"avg_cycle_days": round(sum(type_gaps) / len(type_gaps), 1) if type_gaps else None,
			}
		)
	sign = 1 if filters.get("order") == LEAST else -1
	rows.sort(key=lambda r: (sign * r["cycles"], sign * r["uses"], r["set_type_name"] or ""))
	for rank, row in enumerate(rows, 1):
		row["rank"] = rank
	top_n = DEFAULT_TOP_N if filters.get("top_n") in (None, "") else cint(filters.top_n)
	return rows[:top_n] if top_n > 0 else rows


def _count_by_type(sql, filters, start, end):
	department = "and u.department = %(department)s" if filters.get("department") else ""
	params = {
		"start": f"{start} 00:00:00",
		"end": f"{end} 23:59:59.999999",
		"department": filters.get("department"),
	}
	return dict(frappe.db.sql(sql.format(department=department), params))


def _cycles(unit_names, start, end):
	"""``({loại bộ: số chu trình}, {loại bộ: [số ngày giữa hai lần tiệt khuẩn liên tiếp]})`` trong kỳ."""
	if not unit_names:
		return {}, {}
	rows = frappe.db.sql(
		"""select lp.set_unit, s.set_type, coalesce(l.released_at, l.ended_at, l.started_at) as at
		from `tabLoad Pack` lp
		join `tabSterilization Load` l on l.name = lp.parent
		join `tabSet Unit` s on s.name = lp.set_unit
		where lp.parenttype = %(load)s and l.status = %(released)s and lp.set_unit in %(units)s
			and coalesce(l.released_at, l.ended_at, l.started_at) between %(start)s and %(end)s
		order by lp.set_unit, at""",
		{
			"load": slog.LOAD,
			"released": slog.RELEASED,
			"units": tuple(unit_names),
			"start": f"{start} 00:00:00",
			"end": f"{end} 23:59:59.999999",
		},
		as_dict=True,
	)
	counts, gaps, last = defaultdict(int), defaultdict(list), {}
	for row in rows:
		counts[row.set_type] += 1
		at = get_datetime(row.at)
		if row.set_unit in last:
			gaps[row.set_type].append((at - last[row.set_unit]).total_seconds() / SECONDS_PER_DAY)
		last[row.set_unit] = at
	return dict(counts), dict(gaps)


# --- FR-M9-40: khấu hao và tuổi thọ ------------------------------------------------------------------------------


def life_rows(filters=None, on=None):
	"""Từng bộ: ngày đưa vào dùng, tuổi, chu trình đã dùng / cơ số / còn lại / %, tốc độ, ngày hết, sửa chữa."""
	filters = frappe._dict(filters or {})
	day = getdate(on or today())
	conditions = {"is_loaner": 0, "status": ["not in", slog.INACTIVE_SET_STATUSES]}
	for field in ("department", "set_type"):
		if filters.get(field):
			conditions[field] = filters[field]
	units = frappe.get_all(
		"Set Unit",
		filters=conditions,
		fields=[
			"name",
			"set_id",
			"set_type",
			"department",
			"status",
			"cycles_used",
			"max_cycles",
			"creation",
		],
	)
	if filters.get("instrument"):
		allowed = _types_with_instrument(filters.instrument)
		units = [unit for unit in units if unit.set_type in allowed]
	limit = filters.get("max_remaining_percent")
	limit = None if limit in (None, "") else flt(limit)
	uses = slog._uses_since(add_days(day, -slog.RATE_DAYS))
	repairs = _repairs([unit.name for unit in units])
	names = _set_type_names(unit.set_type for unit in units)
	rows = []
	for unit in units:
		max_cycles = cint(unit.max_cycles)
		remaining = max(max_cycles - cint(unit.cycles_used), 0) if max_cycles else None
		percent = round(remaining * 100 / max_cycles, 1) if max_cycles else None
		if limit is not None and (percent is None or percent > limit):
			continue
		rate = cint(uses.get(unit.name)) / slog.RATE_MONTHS
		if remaining is None:
			expected = None
		elif remaining == 0 or unit.status == slog.END_OF_LIFE:
			expected = day
		elif rate:
			expected = getdate(add_months(day, math.ceil(remaining / rate)))
		else:
			expected = None
		fixed = repairs.get(unit.name) or (0, 0)
		rows.append(
			{
				"set_unit": unit.name,
				"set_id": unit.set_id,
				"set_type": unit.set_type,
				"set_type_name": names.get(unit.set_type, unit.set_type),
				"department": unit.department,
				"status": unit.status,
				"commissioned_on": getdate(unit.creation),
				"age_days": (day - getdate(unit.creation)).days,
				"cycles_used": cint(unit.cycles_used),
				"max_cycles": max_cycles or None,
				"remaining": remaining,
				"remaining_percent": percent,
				"cycles_per_month": round(rate, 2),
				"expected_end": expected,
				"repairs": cint(fixed[0]),
				"replacements": cint(fixed[1]),
			}
		)
	return sorted(
		rows,
		key=lambda r: (
			r["remaining_percent"] is None,
			r["remaining_percent"] or 0,
			r["set_id"] or r["set_unit"],
		),
	)


def _repairs(unit_names):
	"""``{bộ: (số dòng lắp ráp gửi sửa, tổng số dụng cụ thay thế)}`` từ Assembly Record đã ghi sổ."""
	if not unit_names:
		return {}
	rows = frappe.db.sql(
		"""select r.set_unit, sum(l.disposition = 'Repair'), sum(coalesce(l.replaced_qty, 0))
		from `tabAssembly Line` l
		join `tabAssembly Record` r on r.name = l.parent
		where l.parenttype = 'Assembly Record' and r.docstatus = 1 and r.set_unit in %(units)s
		group by r.set_unit""",
		{"units": tuple(unit_names)},
	)
	return {row[0]: (row[1], row[2]) for row in rows}


# --- FR-M9-41: an toàn lưu kho -----------------------------------------------------------------------------------


def stored_setting(field):
	"""Giá trị đã lưu của `TraceCore Settings.<field>` hoặc None (``get_single_value`` trả 0 cho Int chưa lưu)."""
	rows = frappe.db.sql(
		"select value from `tabSingles` where doctype = %s and field = %s", (SETTINGS, field)
	)
	return rows[0][0] if rows and rows[0][0] not in (None, "") else None


def thresholds(filters=None):
	"""``(ngưỡng sắp hết hạn, số ngày lưu tối đa)``; bộ lọc ghi đè cấu hình, 0 ngày lưu = không kiểm."""
	filters = frappe._dict(filters or {})
	expiring = filters.get("expiring_days")
	if expiring in (None, ""):
		expiring = stored_setting("storage_expiring_days")
		expiring = DEFAULT_EXPIRING_DAYS if expiring is None else expiring
	max_days = filters.get("max_storage_days")
	if max_days in (None, ""):
		max_days = stored_setting("storage_max_days")
	return cint(expiring), cint(max_days)


ACTIONS = {
	(EXPIRED, STORE): "Take the pack to the dirty area for reprocessing",
	(EXPIRED, DEPARTMENT): "Return the pack to CSSD for reprocessing",
	(EXPIRING, STORE): "Issue this pack first (FEFO)",
	(EXPIRING, DEPARTMENT): "Use this pack first or return it to CSSD",
	(TOO_LONG, STORE): "Check the wrapping before issuing",
	(TOO_LONG, DEPARTMENT): "Check the wrapping before use",
}
PROBLEMS = {EXPIRED: "Expired", EXPIRING: "Expiring soon", TOO_LONG: "Stored too long"}


def safety_rows(filters=None, on=None):
	"""Gói quá hạn / sắp hết hạn / lưu quá ngày ở kho và tại khoa; quá hạn lên đầu, rồi theo số ngày còn lại."""
	filters = frappe._dict(filters or {})
	day = getdate(on or today())
	expiring_days, max_days = thresholds(filters)
	place = filters.get("place")
	packs = []
	if place in (None, "", STORE):
		packs += _store_packs(filters)
	if place in (None, "", DEPARTMENT):
		packs += _department_packs(filters)
	shelves = dict(frappe.get_all("Sterile Location", fields=["name", "location_name"], as_list=True))
	departments = _department_names(pack.department for pack in packs)
	names = _set_type_names(pack.set_type for pack in packs)
	rows = []
	for pack in packs:
		days_left = (getdate(pack.expiry) - day).days if pack.expiry else None
		stored_days = (day - getdate(pack.stored_since)).days if pack.stored_since else None
		problems = []
		if pack.void_expired or (days_left is not None and days_left < 0):
			problems.append(EXPIRED)
		elif days_left is not None and days_left <= expiring_days:
			problems.append(EXPIRING)
		if max_days and stored_days is not None and stored_days > max_days:
			problems.append(TOO_LONG)
		if not problems or (filters.get("problem") and filters.problem not in problems):
			continue
		code = problems[0]
		rows.append(
			{
				"cycle_id": pack.name,
				"set_unit": pack.set_unit,
				"set_type": pack.set_type,
				"set_type_name": names.get(pack.set_type, pack.set_type),
				"place_kind": pack.place_kind,
				"location": pack.location,
				"location_name": shelves.get(pack.location, pack.location) if pack.location else None,
				"department": pack.department,
				"department_name": departments.get(pack.department, pack.department),
				"expiry": getdate(pack.expiry) if pack.expiry else None,
				"days_left": days_left,
				"stored_since": pack.stored_since,
				"stored_days": stored_days,
				"problem_code": code,
				"problem": "; ".join(_(PROBLEMS[item]) for item in problems),
				"action": _(ACTIONS[(code, pack.place_kind)]),
			}
		)
	rank = {EXPIRED: 0, EXPIRING: 1, TOO_LONG: 2}
	return sorted(
		rows,
		key=lambda r: (
			rank[r["problem_code"]],
			r["days_left"] if r["days_left"] is not None else 0,
			r["cycle_id"],
		),
	)


def _type_condition(filters, params):
	if filters.get("set_type"):
		params["set_type"] = filters.set_type
		return "and p.set_type = %(set_type)s"
	return ""


def _store_packs(filters):
	"""Gói còn trong kho (Released / In Sterile Stock) và gói đã hủy vì quá hạn mà bộ còn chờ về khu bẩn."""
	params = {"stock": (IN_STOCK, RELEASED), "awaiting": AWAITING_RECEIPT}
	condition = _type_condition(filters, params)
	return frappe.db.sql(
		f"""select p.name, p.set_unit, p.set_type, p.location, p.department, p.expiry,
			p.status = 'Void' as void_expired, 'Sterile Store' as place_kind,
			coalesce(
				(select max(sp.putaway_at) from `tabSterile Putaway` sp where sp.pack = p.name),
				p.packed_at
			) as stored_since
		from `tabPack` p
		left join `tabSet Unit` s on s.name = p.set_unit
		where p.docstatus = 1 {condition}
			and (
				p.status in %(stock)s
				or (p.status = 'Void' and p.void_reason = 'Expired' and s.status = %(awaiting)s
					and s.current_cycle_no = p.cycle_no)
			)""",  # nosec B608 - `condition` ghép từ hằng, giá trị qua tham số
		params,
		as_dict=True,
	)


def _department_packs(filters):
	params = {"issued": ISSUED}
	condition = _type_condition(filters, params)
	if filters.get("department"):
		params["department"] = filters.department
		condition += " and p.department = %(department)s"
	return frappe.db.sql(
		f"""select p.name, p.set_unit, p.set_type, null as location, p.department, p.expiry,
			0 as void_expired, 'Department' as place_kind,
			(select max(n.issued_at) from `tabIssue Note Pack` np
				join `tabIssue Note` n on n.name = np.parent
				where np.pack = p.name and np.parenttype = 'Issue Note' and n.docstatus = 1) as stored_since
		from `tabPack` p
		where p.docstatus = 1 and p.status = %(issued)s {condition}""",  # nosec B608 - như trên
		params,
		as_dict=True,
	)
