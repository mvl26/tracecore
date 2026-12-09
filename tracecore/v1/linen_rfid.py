"""RPC tracecore.v1.linen_rfid.* — phiên quét RFID đồ vải ở trạm đồ vải (A-177; FR-M3-11, FR-M3-12, FR-M3-12.1;
SCR-86, SCR-87; FEAT-123).

Theo khuôn `v1.linen`: phiên thẻ nhân viên (`station_session`) → `@idempotent` cho RPC ghi → kiểm định dạng (400) →
`run_at_step("LINEN", …)`. Từ chối nghiệp vụ (`BlockedError`) thành ``{"ok": false, "error": {...}}``. Người thao tác là
Employee của phiên thẻ. Một phiên quét mở ở trạm nào chỉ thao tác được ở trạm đó. Thiết bị đọc gửi thẻ qua `ingest`
(FEAT-124); ở chế độ bàn phím (A-177 D9) trạm gửi EPC qua `scan`.
"""

import json

import frappe
from frappe import _

from tracecore.core.client_time import parse_client_ts
from tracecore.core.errors import Block, BlockedError
from tracecore.core.idempotency import idempotent
from tracecore.linen import collection, rfid, rfid_device
from tracecore.v1._common import (
	LINEN_ROLES,
	BadRequestError,
	current_station_session,
	reject_block,
	require_any_role,
	run_at_step,
	station_session,
)

FUNCTION = "LINEN"


def _text(value, name):
	if value is not None and not isinstance(value, str):
		raise BadRequestError(_("{0} must be a string.").format(name))
	return value or None


def _reads(value):
	"""`reads` là list (hoặc chuỗi JSON của list) chuỗi EPC hoặc object ``{epc, tid, rssi, count}``; tối đa 1.000."""
	if isinstance(value, str):
		try:
			value = json.loads(value)
		except ValueError:
			raise BadRequestError(_("reads must be a list.")) from None
	if not isinstance(value, list) or not all(isinstance(row, str | dict) for row in value):
		raise BadRequestError(_("reads must be a list."))
	if len(value) > rfid.MAX_READS:
		raise BadRequestError(_("At most {0} reads per call.").format(rfid.MAX_READS))
	return value


def _operator():
	session = current_station_session()
	return session.employee if session else None


def _own(session_name, station):
	"""Phiên `session_name` phải mở ở `station`; phiên của trạm khác coi như không có (không lộ dữ liệu trạm khác)."""
	owner = (
		frappe.db.get_value(rfid.SESSION, session_name, "station") if isinstance(session_name, str) else None
	)
	if not owner or owner != station:
		raise BlockedError(
			Block(
				"RFID_SESSION_NOT_FOUND",
				_("Scan session not found"),
				_("Scan session {0} does not exist at this station.").format(session_name or "-"),
				_("Start a new scan session."),
			)
		)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*LINEN_ROLES)
def catalog(station, client_ts=None, token=None):
	"""Loại đồ vải bật RFID và các khoa (khoa sở hữu khi gán thẻ); chỉ đọc."""
	require_any_role(*LINEN_ROLES)
	timestamp = parse_client_ts(client_ts)
	return run_at_step(
		FUNCTION,
		station,
		timestamp,
		lambda: {
			"ok": True,
			"types": [row for row in collection.catalog() if row.get("rfid_tracked")],
			"departments": collection.departments(),
		},
	)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*LINEN_ROLES)
@idempotent
def open(  # tên RPC theo architecture A-177 (tracecore.v1.linen_rfid.open)
	station,
	purpose=None,
	department=None,
	linen_type=None,
	owner_dept=None,
	is_infectious=0,
	note=None,
	client_ts=None,
	token=None,
):
	"""Mở phiên quét Nháp cho `purpose` (Gán thẻ: `linen_type` bật RFID, `owner_dept` tùy chọn). Trả trạng thái phiên."""
	require_any_role(*LINEN_ROLES)
	purpose = _text(purpose, "purpose")
	if purpose not in rfid.PURPOSES:
		raise BadRequestError(_("purpose must be one of {0}.").format(", ".join(rfid.PURPOSES)))
	department = _text(department, "department")
	linen_type = _text(linen_type, "linen_type")
	owner_dept = _text(owner_dept, "owner_dept")
	note = _text(note, "note")
	timestamp = parse_client_ts(client_ts)

	def call():
		doc = rfid.open_session(
			purpose,
			station=station,
			operator=_operator(),
			department=department,
			linen_type=linen_type,
			owner_dept=owner_dept,
			is_infectious=is_infectious,
			note=note,
		)
		return {"ok": True, "session": rfid.state(doc.name)}

	return run_at_step(FUNCTION, station, timestamp, call)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*LINEN_ROLES)
@idempotent
def scan(station, session=None, reads=None, client_ts=None, token=None):
	"""Cộng EPC đọc bằng bàn phím/đầu đọc USB vào phiên Nháp (FR-M3-12); EPC lặp chỉ tăng số lần đọc. Trả tổng hợp."""
	require_any_role(*LINEN_ROLES)
	session = _text(session, "session")
	reads = _reads(reads)
	timestamp = parse_client_ts(client_ts)

	def call():
		_own(session, station)
		return {"ok": True, "summary": rfid.add_reads(session, reads)}

	return run_at_step(FUNCTION, station, timestamp, call)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*LINEN_ROLES)
def state(station, session=None, client_ts=None, token=None):
	"""Trạng thái phiên (tổng theo loại, theo nhóm kết quả, thẻ cần chú ý); trạm gọi lại mỗi 2 giây (A-177 D14)."""
	require_any_role(*LINEN_ROLES)
	session = _text(session, "session")
	timestamp = parse_client_ts(client_ts)

	def call():
		_own(session, station)
		return {"ok": True, "session": rfid.state(session)}

	return run_at_step(FUNCTION, station, timestamp, call)


def _weight(value):
	"""Cân cả bao (kg): số dương hoặc trống."""
	if value in (None, ""):
		return None
	try:
		weight = float(value)
	except (TypeError, ValueError):
		raise BadRequestError(_("weight_kg must be a number.")) from None
	if isinstance(value, bool) or not weight > 0 or weight == float("inf"):
		raise BadRequestError(_("weight_kg must be greater than 0."))
	return weight


def _lines(value):
	"""Dòng nhập tay đi kèm phiên (A-177 D7): list (hoặc chuỗi JSON) các object như `tracecore.v1.linen.collect`."""
	if value in (None, ""):
		return None
	if isinstance(value, str):
		try:
			value = json.loads(value)
		except ValueError:
			raise BadRequestError(_("lines must be a list of objects.")) from None
	if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
		raise BadRequestError(_("lines must be a list of objects."))
	return value


def _names(value, name):
	"""Danh sách tên món (list hoặc chuỗi JSON của list chuỗi); trống → None."""
	if value in (None, ""):
		return None
	if isinstance(value, str):
		try:
			value = json.loads(value)
		except ValueError:
			raise BadRequestError(_("{0} must be a list of linen piece codes.").format(name)) from None
	if not isinstance(value, list) or not all(isinstance(row, str) for row in value):
		raise BadRequestError(_("{0} must be a list of linen piece codes.").format(name))
	if len(value) > rfid.MAX_READS:
		raise BadRequestError(_("At most {0} reads per call.").format(rfid.MAX_READS))
	return value


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*LINEN_ROLES)
@idempotent
def confirm(
	station,
	session=None,
	delivered_by=None,
	weight_kg=None,
	note=None,
	lines=None,
	kind=None,
	recipient_card=None,
	sign_method=None,
	signature=None,
	mark_missing=None,
	move_here=None,
	client_ts=None,
	token=None,
):
	"""Xác nhận phiên Nháp (R07) theo mục đích (API-M3-06):

	- Gán thẻ: tạo `Linen Item` cho EPC mới.
	- Thu gom: `delivered_by`, `weight_kg` (cân cả bao, tùy chọn), `note` (bắt buộc khi lệch cân), `lines` nhập tay.
	- Nhập kho sạch: không tham số.
	- Cấp phát: `kind` (Return/New), `recipient_card`, `sign_method` (Card/Touch), `signature`, `lines` nhập tay.
	- Kiểm kê: `mark_missing` (món nhóm Thiếu chuyển Nghi thất lạc), `move_here` (món nhóm Sai khoa về khoa này).
	"""
	require_any_role(*LINEN_ROLES)
	session = _text(session, "session")
	options = {
		"employee": _operator(),
		"delivered_by": _text(delivered_by, "delivered_by"),
		"weight_kg": _weight(weight_kg),
		"note": _text(note, "note"),
		"lines": _lines(lines),
		"kind": _text(kind, "kind"),
		"recipient_card": _text(recipient_card, "recipient_card"),
		"sign_method": _text(sign_method, "sign_method"),
		"signature": _text(signature, "signature"),
		"mark_missing": _names(mark_missing, "mark_missing"),
		"move_here": _names(move_here, "move_here"),
	}
	timestamp = parse_client_ts(client_ts)

	def call():
		_own(session, station)
		return {"ok": True, "result": rfid.confirm(session, **options)}

	return run_at_step(FUNCTION, station, timestamp, call)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*LINEN_ROLES)
@idempotent
def cancel(station, session=None, client_ts=None, token=None):
	"""Hủy phiên Nháp; không món nào đổi."""
	require_any_role(*LINEN_ROLES)
	session = _text(session, "session")
	timestamp = parse_client_ts(client_ts)

	def call():
		_own(session, station)
		return {"ok": True, "result": rfid.cancel(session)}

	return run_at_step(FUNCTION, station, timestamp, call)


# --- API thiết bị (FEAT-124; A-177 D12): user API của điểm đọc, không phiên thẻ, không @idempotent -----------------


@frappe.whitelist(methods=["POST"])
def ingest(
	point=None,
	session_ref=None,
	reads=None,
	purpose=None,
	department=None,
	linen_type=None,
	owner_dept=None,
	client_ts=None,
):
	"""API-M3-05: điểm đọc `point` gửi tối đa 1.000 lượt đọc vào phiên `session_ref` (chưa có thì mở với `purpose`,
	mặc định của điểm đọc). Gửi lại cùng `session_ref` + EPC chỉ tăng `read_count` (FR-M3-12.1).

	Khóa sai 401 (Frappe); không phải user của `point` hoặc điểm đọc Ngừng 403; EPC sai 422; > 1.000 lượt đọc 400.
	Trả ``{"ok": true, "summary": {...}}``.
	"""
	device = rfid_device.caller_point(_text(point, "point"))
	session_ref = _text(session_ref, "session_ref")
	if not session_ref:
		raise BadRequestError(_("session_ref is required."))
	reads = _reads(reads)
	purpose = _text(purpose, "purpose")
	if purpose and purpose not in rfid.PURPOSES:
		raise BadRequestError(_("purpose must be one of {0}.").format(", ".join(rfid.PURPOSES)))
	department = _text(department, "department")
	linen_type = _text(linen_type, "linen_type")
	owner_dept = _text(owner_dept, "owner_dept")
	if client_ts:
		parse_client_ts(client_ts)
	try:
		summary = rfid_device.ingest(device, session_ref, reads, purpose, department, linen_type, owner_dept)
	except BlockedError as error:
		return reject_block(error.block, rfid.SESSION, session_ref, station=device.station)
	return {"ok": True, "summary": summary}


@frappe.whitelist(methods=["POST"])
def heartbeat(point=None, fw_version=None, client_ts=None):
	"""API-M3-07: điểm đọc báo sống; ghi `last_heartbeat`, `fw_version`. Trả ``{"ok": true, ...}``."""
	device = rfid_device.caller_point(_text(point, "point"))
	return {"ok": True, **rfid_device.heartbeat(device, _text(fw_version, "fw_version"))}


# --- Desk R10 (SCR-88) ---------------------------------------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def reissue_key(point=None):
	"""Cấp lại khóa API của điểm đọc (R10): khóa cũ hết hiệu lực ngay; khóa mới chỉ trả một lần."""
	point = _text(point, "point")
	if not point or not frappe.db.exists(rfid_device.POINT, point):
		raise BadRequestError(_("Read point {0} does not exist.").format(point or "-"))
	return {"ok": True, **rfid_device.reissue_key(point)}


@frappe.whitelist(methods=["GET", "POST"])
def points():
	"""Trạng thái kết nối của các điểm đọc (Hoạt động / Mất kết nối theo `heartbeat_timeout_min`); chỉ đọc."""
	if not frappe.has_permission(rfid_device.POINT, "read"):
		raise frappe.PermissionError(_("Not permitted to read RFID read points."))
	return {"ok": True, **rfid_device.connections()}


@frappe.whitelist(methods=["POST"])
def simulate(point=None, count=10, purpose=None, department=None, linen_type=None, use_items=0):
	"""Giả lập đầu đọc (developer_mode hoặc site_config `tc_rfid_simulator`, R10): gửi lượt đọc như điểm đọc thật."""
	point = _text(point, "point")
	purpose = _text(purpose, "purpose")
	if purpose and purpose not in rfid.PURPOSES:
		raise BadRequestError(_("purpose must be one of {0}.").format(", ".join(rfid.PURPOSES)))
	try:
		summary = rfid_device.simulate(
			point, count, purpose, _text(department, "department"), _text(linen_type, "linen_type"), use_items
		)
	except BlockedError as error:
		return reject_block(error.block, rfid_device.POINT, point)
	return {"ok": True, "summary": summary}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*LINEN_ROLES)
def loss(station, from_date=None, to_date=None, department=None, client_ts=None, token=None):
	"""Hao hụt đồ vải RFID theo khoa trong kỳ (SCR-89, FR-M3-19); chỉ đọc. Bản đầy đủ là report `Linen RFID Loss`."""
	require_any_role(*LINEN_ROLES)
	from_date = _text(from_date, "from_date")
	to_date = _text(to_date, "to_date")
	department = _text(department, "department")
	timestamp = parse_client_ts(client_ts)
	return run_at_step(
		FUNCTION,
		station,
		timestamp,
		lambda: {"ok": True, "rows": rfid.loss_rows(from_date, to_date, department)},
	)


# --- Tra cứu món, thay thẻ, ghi hủy (FEAT-127; SCR-85; API-M3-08) -------------------------------------------------


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*LINEN_ROLES)
def trace(station, code=None, client_ts=None, token=None):
	"""API-M3-08: tra một món theo EPC, EPC cũ hoặc mã món; thông tin món và nhật ký sự kiện (FR-M3-18). Chỉ đọc."""
	require_any_role(*LINEN_ROLES)
	code = _text(code, "code")
	timestamp = parse_client_ts(client_ts)
	return run_at_step(FUNCTION, station, timestamp, lambda: {"ok": True, **rfid.trace(code)})


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*LINEN_ROLES)
def items(station, department=None, status=None, linen_type=None, client_ts=None, token=None):
	"""Danh sách món theo khoa đang ở, trạng thái, loại (tối đa 200); chỉ đọc."""
	require_any_role(*LINEN_ROLES)
	department = _text(department, "department")
	status = _text(status, "status")
	linen_type = _text(linen_type, "linen_type")
	timestamp = parse_client_ts(client_ts)
	return run_at_step(
		FUNCTION,
		station,
		timestamp,
		lambda: {"ok": True, "items": rfid.list_items(department, status, linen_type)},
	)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*LINEN_ROLES)
@idempotent
def retag(station, item=None, epc=None, note=None, client_ts=None, token=None):
	"""Thay thẻ một món (FR-M3-11.2): EPC mới chưa dùng; EPC cũ bị vô hiệu, món giữ lịch sử."""
	require_any_role(*LINEN_ROLES)
	item = _text(item, "item")
	epc = _text(epc, "epc")
	note = _text(note, "note")
	timestamp = parse_client_ts(client_ts)
	return run_at_step(
		FUNCTION,
		station,
		timestamp,
		lambda: {"ok": True, "result": rfid.retag(item, epc, note, station=station)},
	)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*LINEN_ROLES)
@idempotent
def retire(station, item=None, reason=None, photo=None, department=None, client_ts=None, token=None):
	"""Ghi hủy một món (FR-M3-20): `reason`, `photo` (base64 JPEG/PNG/WebP ≤ 5 MB) bắt buộc; `department` khi món không
	ở khoa nào. Ghi sổ Linen Issue Hủy 1 chiếc."""
	require_any_role(*LINEN_ROLES)
	item = _text(item, "item")
	reason = _text(reason, "reason")
	photo = _text(photo, "photo")
	department = _text(department, "department")
	if not (reason or "").strip():
		raise BadRequestError(_("reason is required."))
	timestamp = parse_client_ts(client_ts)
	return run_at_step(
		FUNCTION,
		station,
		timestamp,
		lambda: {
			"ok": True,
			"result": rfid.retire(
				item, reason, photo, department=department, employee=_operator(), station=station
			),
		},
	)
