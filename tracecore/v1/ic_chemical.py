"""RPC tracecore.v1.ic_chemical.* — màn SCR-54 Hóa chất KSNK & đơn vị thuê ngoài (FEAT-066; FR-M12-12, FR-M12-13; UC-46;
A-142).

- ``overview`` (GET, chỉ đọc): tổng hợp quý theo loại x khoa (bộ Chờ xác nhận tách riêng), đơn vị thuê ngoài + giấy
  phép + phiếu giám sát gần nhất, đơn vị chưa giám sát trong quý, hồ sơ ánh xạ để import, Item hóa chất để nhập tay.
- ``manual_preview`` (POST, không ghi) / ``manual_entry`` (POST, ``@idempotent``): nhập tay có ghi nguồn, bước xác
  nhận; Audit Log ``Manual Entry`` (UC-46 bước 3).
- ``choose_source`` (POST, ``@idempotent``): R09/R01 chọn nguồn giữ khi trùng (FR-M12-12.1).
- ``cancel_entry`` / ``amend_entry`` (POST, ``@idempotent``, A-176 d): hủy dòng đã ghi sổ (bắt buộc lý do) / sửa = hủy
  + bản sửa có ``amended_from``; cùng quyền ghi với chọn nguồn; Audit Log Cancel/Create/Submit có lý do.

Import file dùng ``tracecore.v1.imports.check/run`` với loại ``ic_chemical``. Lỗi nghiệp vụ trả body
``{ok: false, error: {title, reason, action}}`` để màn hiện ``alert-error`` inline.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, today

from tracecore.compliance_audit import chemical_import, chemicals, vendors
from tracecore.core import audit, importer
from tracecore.core.client_time import parse_client_ts
from tracecore.core.idempotency import idempotent
from tracecore.ui import ksnk
from tracecore.v1._common import require_any_role

REPORT = "IC Chemical Consumption by Department"
WRITE_ROLES = ("TC R01", "TC R09", "System Manager")
VALUE_FIELDS = ("period", "department", "item", "qty", "source_note")


def _require_screen():
	screen = next(item for item in ksnk.SCREENS if item["slug"] == chemicals.SCREEN_SLUG)
	if not set(frappe.get_roles()) & set(screen["roles"]):
		frappe.throw(_("You are not allowed to open the chemicals screen."), frappe.PermissionError)


def _can_write() -> bool:
	return bool(set(frappe.get_roles()) & set(WRITE_ROLES)) and bool(
		frappe.has_permission(chemicals.DOCTYPE, "create")
	)


def _can_cancel() -> bool:
	return _can_write() and bool(frappe.has_permission(chemicals.DOCTYPE, "cancel"))


ENTRY_LIMIT = 300


def _entries(year, quarter):
	"""Dòng đã ghi sổ của quý (mới trước): nguồn kèm chứng từ (``source_ref``) và ghi chú nguồn (``source_note``)."""
	rows = frappe.get_all(
		chemicals.DOCTYPE,
		filters={"docstatus": 1, "period": ["in", chemicals.quarter_periods(year, quarter)]},
		fields=[
			"name",
			"period",
			"department",
			"department_name",
			"item",
			"item_name",
			"qty",
			"uom",
			"qty_litre",
			"source",
			"source_ref",
			"source_note",
			"duplicate_status",
			"amended_from",
		],
		order_by="period desc, creation desc",
		limit_page_length=ENTRY_LIMIT,
	)
	names = dict(
		frappe.get_all(
			"Department",
			filters={"name": ["in", list({row.department for row in rows}) or [""]]},
			fields=["name", "department_name"],
			as_list=True,
		)
	)
	for row in rows:
		row.department_name = row.department_name or names.get(row.department) or row.department
	return rows


def _block(title, reasons, action):
	return {"ok": False, "error": {"title": title, "reason": " ".join(reasons), "action": action}}


def _quarter(year, quarter):
	now = getdate(today())
	return cint(year) or now.year, cint(quarter) or (now.month - 1) // 3 + 1


@frappe.whitelist(methods=["GET"])
def overview(year=None, quarter=None):
	"""Dữ liệu màn SCR-54 (chỉ đọc)."""
	_require_screen()
	year, quarter = _quarter(year, quarter)
	can_write = _can_write()
	can_import = chemical_import.can_import()
	result = {
		"ok": True,
		"year": year,
		"quarter": quarter,
		"can_write": can_write,
		"can_import": can_import,
		"import_kind": chemical_import.KEY,
		# chưa có hồ sơ ánh xạ thì màn hướng dẫn; người có quyền tạo (R10/R11) mở form riêng ngay trong khu
		"can_create_profile": bool(frappe.has_permission(importer.PROFILE_DOCTYPE, "create")),
		"profiles": [],
		"items": [],
		"summary": chemicals.summary(year, quarter),
		"vendors": vendors.overview(),
		"unaudited": vendors.unaudited(year, quarter),
		"report": f"/app/query-report/{REPORT}",
		# A-176 (d): dòng đã ghi sổ của quý; nút Hủy / Sửa khi có quyền hủy
		"can_cancel": _can_cancel(),
		"entries": _entries(year, quarter),
	}
	if can_import:
		# R09 không đọc DocType Import Mapping Profile (R10/R11 soạn hồ sơ); tên hồ sơ không nhạy cảm
		result["profiles"] = frappe.get_all(
			importer.PROFILE_DOCTYPE,
			filters={"import_kind": chemical_import.KEY},
			fields=["name", "file_format"],
			order_by="name asc",
		)
	if can_write:
		result["items"] = frappe.get_all(
			"Item",
			filters={"tc_ic_chemical_type": ["is", "set"], "disabled": 0},
			fields=["name", "item_name", "stock_uom", "tc_ic_chemical_type"],
			order_by="item_name asc",
		)
	return result


def _qty(value):
	"""Số lượng nhập tay theo quy ước Việt Nam: "8,5" = 8.5, "1.234,5" = 1234.5 (``flt`` bỏ dấu phẩy nên "8,5" thành 85).
	Không đọc được thì 0 để ``chemicals.problems`` báo "Số lượng phải lớn hơn 0"."""
	if not isinstance(value, str):
		return flt(value)
	text = value.strip().replace(" ", "")
	if "," in text:
		text = text.replace(".", "").replace(",", ".")
	try:
		return float(text) if text else 0.0
	except ValueError:
		return 0.0


def _manual_values(values):
	require_any_role(*WRITE_ROLES)
	if not frappe.has_permission(chemicals.DOCTYPE, "create"):
		raise frappe.PermissionError(_("You are not allowed to record chemical consumption."))
	if isinstance(values, str):
		values = json.loads(values or "{}")
	values = {field: (values or {}).get(field) for field in VALUE_FIELDS}
	values["qty"] = _qty(values["qty"])
	values["source"] = chemicals.MANUAL
	return values


def _other_sources(values):
	return sorted(
		set(
			frappe.get_all(
				chemicals.DOCTYPE,
				filters={
					"period": values["period"],
					"department": values["department"],
					"item": values["item"],
					"docstatus": 1,
					"source": ["!=", chemicals.MANUAL],
				},
				pluck="source",
			)
		)
	)


@frappe.whitelist(methods=["POST"])
def manual_preview(values=None):
	"""Kiểm một dòng nhập tay, không ghi: ``{ok: true, preview}`` để người nhập xác nhận."""
	_require_screen()
	values = _manual_values(values)
	reasons = chemicals.problems(values)
	if reasons:
		return _block(_("Entry not valid"), reasons, _("Correct the entry and check it again."))
	litres = chemicals.to_litre(values["item"], values["qty"])
	return {
		"ok": True,
		"preview": {
			"period": values["period"],
			"department_name": frappe.db.get_value("Department", values["department"], "department_name"),
			"item_name": frappe.db.get_value("Item", values["item"], "item_name"),
			"chemical_type": chemicals.chemical_type(values["item"]),
			"qty": values["qty"],
			"uom": frappe.db.get_value("Item", values["item"], "stock_uom"),
			"litres": litres,
			"source_note": values["source_note"],
			"other_sources": _other_sources(values),
		},
	}


@frappe.whitelist(methods=["POST"])
@idempotent
def manual_entry(values=None, confirm=0, client_ts=None):
	"""Ghi sổ một dòng nhập tay đã xác nhận: ``{ok: true, name, duplicate_status}``."""
	_require_screen()
	timestamp = parse_client_ts(client_ts)
	values = _manual_values(values)
	if not cint(confirm):
		return _block(
			_("Confirmation needed"),
			[_("A manually entered quantity is saved only after the person entering it confirms it.")],
			_("Check the summary and choose Confirm and save."),
		)
	reasons = chemicals.problems(values)
	if reasons:
		return _block(_("Entry not saved"), reasons, _("Correct the entry and check it again."))
	values.pop("source")
	doc = chemicals.record(values, chemicals.MANUAL)
	audit.log(
		"Manual Entry",
		chemicals.DOCTYPE,
		doc.name,
		new={"item": doc.item, "department": doc.department, "qty": doc.qty, "source_note": doc.source_note},
		reason="confirmed manual chemical consumption",
		client_ts=timestamp,
	)
	return {
		"ok": True,
		"name": doc.name,
		"docstatus": cint(frappe.db.get_value(chemicals.DOCTYPE, doc.name, "docstatus")),
		"can_write": bool(frappe.has_permission(chemicals.DOCTYPE, "write")),
		"can_create": bool(frappe.has_permission(chemicals.DOCTYPE, "create")),
		"duplicate_status": frappe.db.get_value(chemicals.DOCTYPE, doc.name, "duplicate_status"),
	}


@frappe.whitelist(methods=["POST"])
@idempotent
def choose_source(period=None, department=None, item=None, source=None, reason=None, client_ts=None):
	"""Chọn nguồn giữ cho bộ (tháng, khoa, item) đang Chờ xác nhận: ``{ok: true, cancelled: [tên]}``."""
	_require_screen()
	parse_client_ts(client_ts)
	require_any_role(*WRITE_ROLES)
	if not frappe.has_permission(chemicals.DOCTYPE, "cancel"):
		raise frappe.PermissionError(_("You are not allowed to cancel chemical consumption."))
	try:
		cancelled = chemicals.choose_source(period, department, item, source, reason)
	except frappe.ValidationError as error:
		frappe.clear_last_message()
		return _block(
			_("Source not chosen"), [frappe.utils.strip_html(str(error))], _("Check the entry and try again.")
		)
	return {"ok": True, "cancelled": cancelled}


def _require_cancel():
	require_any_role(*WRITE_ROLES)
	if not frappe.has_permission(chemicals.DOCTYPE, "cancel"):
		raise frappe.PermissionError(_("You are not allowed to cancel chemical consumption."))


def _refused(title, error):
	frappe.clear_last_message()
	return _block(title, [frappe.utils.strip_html(str(error))], _("Check the entry and try again."))


@frappe.whitelist(methods=["POST"])
@idempotent
def cancel_entry(name=None, reason=None, client_ts=None):
	"""Hủy một dòng hóa chất đã ghi sổ (A-176 d): ``{ok: true, name}``; thiếu lý do → ``{ok: false, error}``."""
	_require_screen()
	parse_client_ts(client_ts)
	_require_cancel()
	if not (reason or "").strip():
		return _block(
			_("Row not cancelled"),
			[_("No reason was given for cancelling this row.")],
			_("Type why the row is cancelled, then cancel again."),
		)
	try:
		doc = chemicals.cancel_entry(name, reason)
	except frappe.DoesNotExistError:
		raise
	except frappe.ValidationError as error:
		return _refused(_("Row not cancelled"), error)
	return {"ok": True, "name": doc.name}


@frappe.whitelist(methods=["POST"])
@idempotent
def amend_entry(name=None, values=None, reason=None, confirm=0, client_ts=None):
	"""Sửa một dòng đã ghi sổ (A-176 d): hủy dòng cũ + ghi sổ bản sửa có ``amended_from``; ``{ok: true, name}``."""
	_require_screen()
	parse_client_ts(client_ts)
	_require_cancel()
	values = _manual_values(values)
	if not (reason or "").strip():
		return _block(
			_("Row not edited"),
			[_("No reason was given for editing this row.")],
			_("Type why the row is edited, then save again."),
		)
	if not cint(confirm):
		return _block(
			_("Confirmation needed"),
			[_("A manually entered quantity is saved only after the person entering it confirms it.")],
			_("Check the summary and choose Confirm and save."),
		)
	reasons = chemicals.problems(values)
	if reasons:
		return _block(_("Row not edited"), reasons, _("Correct the entry and check it again."))
	try:
		doc = chemicals.amend_entry(name, values, reason)
	except frappe.DoesNotExistError:
		raise
	except frappe.ValidationError as error:
		return _refused(_("Row not edited"), error)
	return {
		"ok": True,
		"name": doc.name,
		"amended_from": doc.amended_from,
		"duplicate_status": frappe.db.get_value(chemicals.DOCTYPE, doc.name, "duplicate_status"),
	}


@frappe.whitelist(methods=["GET"])
def export_consumption(year=None, quarter=None):
	"""Tải Excel báo cáo hóa chất KSNK của quý ngay trong khu (không mở trang báo cáo Desk)."""
	from tracecore.compliance_audit import xlsx_export
	from tracecore.compliance_audit.report.ic_chemical_consumption_by_department import (
		ic_chemical_consumption_by_department as report,
	)

	_require_screen()
	xlsx_export.require_report(REPORT)
	year, quarter = _quarter(year, quarter)
	columns, data, _message = report.execute({"year": year, "quarter": quarter})
	name, content = xlsx_export.build(columns, data, REPORT, f"ic-chemicals-{year}-q{quarter}")
	xlsx_export.respond(name, content)
