"""RPC tracecore.v1.flow.* — cổng khoa trên Page tc-flow (FEAT-099, A-158, FR-M9-31; FEAT-100, A-160, FR-M2-26).

Phiên Desk. RPC ghi: `request_return` (phiếu yêu cầu tiệt trùng, FEAT-106 A-167 P8), `cancel_return`, đề nghị cấp
(`@idempotent`); còn lại chỉ đọc. Khoa lấy từ danh mục khoa nhận cấp phát; gói tại khoa dùng lại
``reprocessing.usage.department_overview`` (cùng dữ liệu màn T8). Giới hạn khoa như truy xuất gói:
R01/R02 xem mọi khoa, R08 chỉ khoa của mình. Không trả mã người bệnh.
"""

import frappe
from frappe import _
from frappe.utils import cint, today

from tracecore.core import label_pdf
from tracecore.core.client_time import parse_client_ts
from tracecore.core.idempotency import idempotent
from tracecore.linen import received as linen_received_service
from tracecore.reprocessing import department_recall, dirty_return, issue_request, issuing
from tracecore.reprocessing import usage as usage_service

SEE_ALL_ROLES = {"TC R01", "TC R02", "System Manager"}
WARD_ROLE = "TC R08"
WARD_FILTERS = {"is_group": 0, "disabled": 0, "tc_is_ward": 1}
PRINT_FORMAT = "TC Dirty Return Request"


def _own_department(user):
	return frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "department")


def _scope():
	"""None = mọi khoa; tên khoa = chỉ khoa đó (R08); không được xem → PermissionError."""
	user = frappe.session.user
	roles = set(frappe.get_roles())
	if user == "Administrator" or roles & SEE_ALL_ROLES:
		return None
	if WARD_ROLE in roles:
		return _own_department(user) or "-"
	frappe.throw(
		_("Only R01, R02 or department staff can open the department portal."), frappe.PermissionError
	)


@frappe.whitelist(methods=["GET"])
def departments():
	"""Khoa mà người gọi được mở cổng khoa: ``{"ok", "departments": [{"name", "label"}]}``."""
	scope = _scope()
	filters = dict(WARD_FILTERS)
	if scope is not None:
		filters["name"] = scope
	rows = frappe.get_all(
		"Department",
		filters=filters,
		fields=["name", "department_name"],
		order_by="department_name asc, name asc",
	)
	return {
		"ok": True,
		"departments": [{"name": row.name, "label": row.department_name or row.name} for row in rows],
	}


REPROCESSING_STATUSES = ("Processing", "Reprocess")


def _held_packs(overview):
	"""Gói đang tại khoa của `department_overview`, thêm Set ID và loại bộ của từng gói."""
	rows = overview["at_department"]
	if not rows:
		return []
	packs = {
		row.name: row
		for row in frappe.get_all(
			"Pack",
			filters={"name": ["in", [row["cycle_id"] for row in rows]]},
			fields=["name", "set_unit", "set_type"],
		)
	}
	for row in rows:
		pack = packs.get(row["cycle_id"])
		row["set_id"] = pack.set_unit if pack else None
		row["set_type"] = pack.set_type if pack else None
	return rows


def _par_range(department):
	"""Cơ số tồn khoa cộng theo mọi loại bộ đang đặt cơ số: ``{"min", "max"}``; chưa đặt → None."""
	rows = frappe.get_all(
		"Par Level",
		filters={
			"par_kind": "Department Stock",
			"target_doctype": "Instrument Set Type",
			"department": department,
			"is_active": 1,
		},
		fields=["min_qty", "max_qty"],
	)
	if not rows:
		return None
	return {"min": sum(cint(row.min_qty) for row in rows), "max": sum(cint(row.max_qty) for row in rows)}


def _ward(department):
	"""Tên khoa nhận cấp phát mà người gọi được mở; không có → DoesNotExistError, khoa khác → PermissionError."""
	scope = _scope()
	name = (
		frappe.db.get_value("Department", {**WARD_FILTERS, "name": department}, "name")
		if isinstance(department, str) and department
		else None
	)
	if not name:
		frappe.throw(_("Department {0} does not exist.").format(department or "-"), frappe.DoesNotExistError)
	if scope is not None and scope != name:
		frappe.throw(_("You can only see the packs of your own department."), frappe.PermissionError)
	return name


@frappe.whitelist(methods=["GET"])
def return_overview(department=None):
	"""Gửi trả đồ bẩn (FEAT-100, FR-M2-26): bộ có thể trả và yêu cầu khoa đã gửi hôm nay."""
	name = _ward(department)
	return {
		"ok": True,
		"department": name,
		"conditions": list(dirty_return.CONDITIONS),
		"candidates": dirty_return.candidates(name),
		"requests": dirty_return.requests_on(name, today()),
		"sent_sets": dirty_return.sets_on(name, today()),
		# FEAT-106 (A-167 P8): phiếu còn mở (mọi ngày) kèm mức ưu tiên, cần trả, tiến độ x/y
		"priorities": list(dirty_return.PRIORITIES),
		"open_requests": dirty_return.open_requests(name),
	}


@frappe.whitelist(methods=["POST"])
@idempotent
def request_return(
	department=None, items=None, priority=None, needed_by=None, untracked=None, client_ts=None
):
	"""Khoa gửi yêu cầu lấy đồ bẩn cho các bộ đã chọn; không đổi trạng thái bộ (BRU-FLOW-003).

	Từ chối nghiệp vụ trả ``{"ok": false, "error": {code, title, reason, action}}`` (mã HTTP 200) để trang hiện
	alert inline; thành công trả tên yêu cầu và danh sách mới như `return_overview`.
	"""
	name = _ward(department)
	try:
		created = dirty_return.create(
			name,
			items,
			parse_client_ts(client_ts),
			priority=priority,
			needed_by=needed_by or None,  # giờ hệ thống "YYYY-MM-DD HH:MM:SS" như đề nghị cấp
			untracked=untracked,
		)
	except dirty_return.ReturnRejected as error:
		return {"ok": False, "error": error.as_dict()}
	return {**return_overview(name), **created}


def _request_department(request):
	department = frappe.db.get_value("Dirty Return Request", request, "department") if request else None
	if not department:
		frappe.throw(_("Request {0} does not exist.").format(request or "-"), frappe.DoesNotExistError)
	return department


@frappe.whitelist(methods=["POST"])
@idempotent
def cancel_return(request=None, reason=None, client_ts=None):
	"""Hủy phiếu yêu cầu tiệt trùng còn chờ lấy (FR-M2-26.8): người lập hoặc R02, lý do bắt buộc; từ chối nghiệp vụ trả
	``{"ok": false, "error"}`` để trang hiện alert inline; thành công trả danh sách mới như `return_overview`."""
	name = _ward(_request_department(request))
	parse_client_ts(client_ts)
	try:
		dirty_return.cancel(request, reason)
	except dirty_return.ReturnRejected as error:
		return {"ok": False, "error": error.as_dict()}
	return {**return_overview(name), "cancelled": request}


def _render_request_pdf(request):
	"""PDF phiếu (Print Format "TC Dirty Return Request"); quyền đã kiểm theo khoa ở nơi gọi (R08 không đọc Desk)."""
	frappe.flags.ignore_print_permissions = True
	try:
		return frappe.get_print("Dirty Return Request", request, print_format=PRINT_FORMAT, as_pdf=True)
	finally:
		frappe.flags.ignore_print_permissions = False


@frappe.whitelist(methods=["GET"])
def return_request_pdf(request=None):
	"""In phiếu yêu cầu tiệt trùng kèm QR mã phiếu (FR-M2-26.4, A-114: PDF mở hộp thoại In của trình duyệt)."""
	_ward(_request_department(request))
	return {"ok": True, **label_pdf.encode(_render_request_pdf(request), f"{request}.pdf")}


@frappe.whitelist(methods=["GET"])
def recall_overview(department=None):
	"""Xác nhận thu hồi (FEAT-101, FR-M9-32): lệnh thu hồi đang mở và các gói của khoa; mã bệnh nhân chỉ dạng che.

	Xác nhận từng gói dùng RPC hiện có `tracecore.v1.recall.confirm_pack` (quy tắc vai trò của FR-M2-20 không đổi).
	"""
	name = _ward(department)
	return {
		"ok": True,
		"department": name,
		"orders": department_recall.open_orders(name),
		"pending": department_recall.pending_count(name),
	}


@frappe.whitelist(methods=["GET"])
def issue_overview(department=None):
	"""Đề nghị cấp bộ dụng cụ (FEAT-101, FR-M2-27): loại bộ kèm cơ số, tồn khoa và đề nghị khoa đã gửi hôm nay."""
	name = _ward(department)
	return {
		"ok": True,
		"department": name,
		"max_qty": issue_request.MAX_QTY,
		"options": issue_request.options(name),
		"procedures": issue_request.procedures(),
		"requests": issue_request.requests_on(name, today()),
	}


@frappe.whitelist(methods=["POST"])
@idempotent
def request_issue(department=None, set_type=None, qty=None, needed_by=None, client_ts=None):
	"""Khoa gửi đề nghị cấp; không giữ chỗ gói, không đổi trạng thái (FR-M2-27.1).

	Từ chối nghiệp vụ trả ``{"ok": false, "error": {code, title, reason, action}}`` (mã HTTP 200) để trang hiện alert
	inline; thành công trả tên đề nghị và danh sách mới như `issue_overview`.
	"""
	name = _ward(department)
	try:
		created = issue_request.create(name, set_type, qty, needed_by, parse_client_ts(client_ts))
	except issue_request.RequestRejected as error:
		return {"ok": False, "error": error.as_dict()}
	return {**issue_overview(name), **created}


@frappe.whitelist(methods=["POST"])
@idempotent
def request_issue_procedure(department=None, procedure=None, needed_by=None, client_ts=None):
	"""Đề nghị cấp theo loại hình phẫu thuật (FEAT-103, FR-M9-35): một đề nghị cho mỗi bộ tiêu chuẩn."""
	name = _ward(department)
	try:
		created = issue_request.create_for_procedure(name, procedure, needed_by, parse_client_ts(client_ts))
	except issue_request.RequestRejected as error:
		return {"ok": False, "error": error.as_dict()}
	return {**issue_overview(name), **created}


@frappe.whitelist(methods=["GET"])
def linen_received(department=None, month=None):
	"""Đồ vải đã nhận (FEAT-101, FR-M9-32): thu gom, trả về, chênh lệch theo ngày và loại của tháng, định mức."""
	name = _ward(department)
	return {"ok": True, "department": name, **linen_received_service.overview(name, month)}


@frappe.whitelist(methods=["GET"])
def department_stock(department=None):
	"""Bộ tại khoa và cơ số: 4 số liệu, gói đang tại khoa (kèm Set ID, loại bộ), gói đã dùng chờ trả.

	``counts.held`` đếm như tồn khoa của cấp phát (gói `Issued` của khoa); ``counts.waiting_return`` là số bộ
	khoa đã gửi yêu cầu lấy đồ bẩn mà T1 chưa tiếp nhận (`dirty_return.pending_sets`, FEAT-100).
	"""
	name = _ward(department)
	overview = usage_service.department_overview(name)
	return {
		"ok": True,
		"department": overview["department"],
		"department_name": overview["department_name"],
		"at_department": _held_packs(overview),
		"waiting_return": overview["waiting_return"],
		"par": _par_range(name),
		"counts": {
			"held": sum(issuing.department_stock(name).values()),
			"reprocessing": frappe.db.count(
				"Set Unit", {"department": name, "status": ["in", REPROCESSING_STATUSES]}
			),
			"recall_pending": department_recall.pending_count(name),
			"waiting_return": len(dirty_return.pending_sets(name)),
		},
	}
