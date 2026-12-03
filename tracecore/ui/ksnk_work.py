"""Khu KSNK trên trang home — Page `tc-flow` (FEAT-116, A-173; FR-M9-48, FR-M9-48.1; SCR-83).

Mỗi khu gom các mục làm việc của một nhóm KSNK. Mục lấy vai trò từ màn SCR tương ứng trong ``tracecore.ui.ksnk.SCREENS``
(``screen``) hoặc khai vai trò riêng (``roles``: mục ghi phiếu trên phiên thẻ trạm AUDIT). Quyền thật vẫn ở RPC và DocPerm;
registry chỉ quyết định hiện thẻ khu và mục. Số việc chờ dùng lại hook ``tracecore_ksnk_badges`` (theo slug màn), Việc
hôm nay dùng lại hook ``tracecore_ksnk_todos`` (qua ``admin_reports.ic_board.todos``), gán vào mục theo ``link`` của
việc (``/app/tc-ksnk/<slug>``) hoặc theo ``KEY_ITEMS``. FEAT-117..120 thêm mục của các khu còn lại.
"""

from urllib.parse import urlparse

import frappe
from frappe import _

from tracecore.admin_reports import ic_board
from tracecore.core import zones
from tracecore.ui import ksnk

# vai trò ghi phiếu giám sát trên trạm AUDIT — trùng tracecore.v1._common.AUDIT_ROLES (test giữ hai bên khớp)
AUDIT_ROLES = ("TC R01", "TC R08", "TC R11", "TC R12", "System Manager")
AUDIT_FUNCTION = "AUDIT"
SCREEN_PREFIX = "/app/tc-ksnk/"
SEVERITY_ORDER = ic_board.SEVERITY_ORDER

# (khóa trong ?ksnk=, nhãn, mô tả) — thứ tự thẻ trên trang chọn vai trò
AREAS = [
	{
		"key": "program",
		"label": "Hospital IC",
		"description": "Structure, council and network; annual plan and documents; training; self-assessment; dossier.",
	},
	{
		"key": "compliance",
		"label": "Compliance Monitoring",
		"description": "Audits and hand hygiene, templates and schedules, compliance report and NC decisions, IC chemicals.",
	},
	{
		"key": "hai",
		"label": "HAI Surveillance",
		"description": "HAI cases by case definition, patient-day census, SSI surveillance, point-prevalence survey.",
	},
	{
		"key": "micro",
		"label": "Microbiology and Isolation",
		"description": "Microbiology results and MDRO, isolation orders, outbreaks and notifications.",
	},
	{
		"key": "env",
		"label": "Environment and Occupational Safety",
		"description": "Occupational exposure, immunization, environmental hygiene, wastewater, food safety.",
	},
]

# mục làm việc theo khu, theo thứ tự tab (demo v2, A-173 bổ sung 02/12/2026): ``tab`` nhãn ngắn trên thanh tab, ``hint``
# một câu trên ô việc của màn Hôm nay; ``setup`` = việc ít làm, gom vào tab Thiết lập
ITEMS = [
	# FEAT-116: khu Giám sát tuân thủ
	{
		"slug": "ghi-phieu",
		"area": "compliance",
		"label": "Record an audit",
		"tab": "Audits",
		"hint": "Choose the department and the template, then answer one question at a time.",
		"roles": AUDIT_ROLES,
	},
	{
		"slug": "ve-sinh-tay",
		"area": "compliance",
		"label": "Hand hygiene by opportunity",
		"tab": "Hand hygiene",
		"hint": "Tap the moment, then what the person did.",
		"roles": AUDIT_ROLES,
	},
	{
		"slug": "tuan-thu",
		"area": "compliance",
		"label": "Compliance report and NC",
		"tab": "Results",
		"hint": "Pass rate by department, non-conformance decisions.",
		"screen": "tuan-thu",
		# dòng Việc hôm nay từ số việc chờ: ghi rõ việc gì, không chỉ "n việc đang chờ"
		"badge_title": "{0} audits waiting for a non-conformance decision",
	},
	{
		"slug": "mau-phieu",
		"area": "compliance",
		"label": "Templates and schedules",
		"hint": "Audit templates, versions and approval; audit schedules and coverage.",
		"screen": "mau-phieu",
		"setup": True,
	},
	{
		"slug": "hoa-chat",
		"area": "compliance",
		"label": "Chemicals and outsourcing",
		"hint": "IC chemicals by department and quarter; outsourced service vendors.",
		"screen": "hoa-chat",
		"setup": True,
		"badge_title": "{0} chemical items to choose a source for or vendor licenses expired",
	},
]

# việc của hook todos mở mục khác với link của nó: khóa việc → mục ưu tiên (mục đầu người dùng được dùng)
KEY_ITEMS = {
	# phiếu theo lịch còn thiếu: làm ở Ghi phiếu; không có vai trò ghi phiếu thì xem ở Báo cáo tuân thủ
	"audit_coverage_low": ("ghi-phieu", "tuan-thu"),
}


def item_of_link(link):
	"""Slug màn trong đường dẫn ``/app/tc-ksnk/<slug>[?…]``; đường dẫn khác thì ``None``."""
	path = urlparse(link or "").path
	if not path.startswith(SCREEN_PREFIX):
		return None
	return path[len(SCREEN_PREFIX) :].split("/")[0] or None


def _screen_roles():
	return {screen["slug"]: set(screen["roles"]) for screen in ksnk.SCREENS}


def _allowed(item, roles, screens):
	allowed = set(item.get("roles") or ()) or screens.get(item.get("screen"), set())
	return bool(roles & allowed)


def _todos(user, items):
	"""Việc hôm nay theo mục người dùng được dùng; hook lỗi thì bỏ, không làm hỏng khu."""
	try:
		rows = ic_board.todos(user)
	except Exception:
		frappe.log_error(title="TraceCore KSNK work todos failed")
		return []
	out = []
	for row in rows or []:
		wanted = KEY_ITEMS.get(row.get("key")) or (item_of_link(row.get("link")),)
		slug = next((slug for slug in wanted if slug in items), None)
		if slug:
			out.append({**row, "item": slug})
	return out


def audit_stations():
	"""Trạm AUDIT đang hoạt động để ghi phiếu trong khu (FR-M9-48.3). Danh sách trạm của trang chọn vai trò theo chức năng
	trạm của vai trò nên không có trạm AUDIT cho R01/R11; đăng nhập bằng thẻ vẫn kiểm năng lực như mọi trạm."""
	rows = frappe.get_all(
		"Zone Station",
		filters={"is_zone": 0, "is_active": 1},
		fields=["name", "zone_station_name", "station_no"],
		order_by="station_no asc, name asc",
	)
	return [
		{
			"name": row.name,
			"label": row.zone_station_name or row.name,
			"station_no": row.station_no,
			"functions": [AUDIT_FUNCTION],
		}
		for row in rows
		if zones.station_has_function(row.name, AUDIT_FUNCTION)
	]


def _badge_title(item, count):
	return _(item.get("badge_title") or "{0} items waiting").format(count)


def areas(user=None):
	"""Khu và mục theo vai trò: ``{areas: [{key, label, description, items, todos}], read_only, audit_stations}``."""
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	screens = _screen_roles()
	allowed = [item for item in ITEMS if _allowed(item, roles, screens)]
	if not allowed:
		return {"areas": [], "read_only": True, "audit_stations": []}
	writers = (set(ksnk.OFFICE_ROLES) - set(ksnk.READ_ONLY_ROLES)) | set(AUDIT_ROLES)
	badges = ksnk._badges(user)
	by_slug = {item["slug"]: item for item in allowed}
	todos = _todos(user, by_slug)
	result = []
	for area in AREAS:
		items = [
			{
				"slug": item["slug"],
				"label": _(item["label"]),
				"tab": _(item["tab"], context="KSNK tab") if item.get("tab") else _(item["label"]),
				"hint": _(item["hint"]) if item.get("hint") else "",
				"setup": bool(item.get("setup")),
				"badge": int(badges.get(item.get("screen"), 0) or 0),
				"station": bool(item.get("roles")),
			}
			for item in allowed
			if item["area"] == area["key"]
		]
		if not items:
			continue
		slugs = {item["slug"] for item in items}
		rows = [row for row in todos if row["item"] in slugs]
		covered = {row["item"] for row in rows}
		rows += [
			{
				"key": f"badge:{item['slug']}",
				"severity": "warn",
				"title": _badge_title(by_slug[item["slug"]], item["badge"]),
				"count": item["badge"],
				"detail": "",
				"link": "",
				"item": item["slug"],
			}
			for item in items
			if item["badge"] and item["slug"] not in covered
		]
		rows.sort(key=lambda row: SEVERITY_ORDER.get(row.get("severity"), len(SEVERITY_ORDER)))
		result.append(
			{
				"key": area["key"],
				"label": _(area["label"]),
				"description": _(area["description"]),
				"items": items,
				"todos": rows,
			}
		)
	return {
		"areas": result,
		"read_only": not (roles & writers),
		"audit_stations": audit_stations() if roles & set(AUDIT_ROLES) else [],
	}
