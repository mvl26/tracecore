"""RPC tracecore.v1.putaway.* — màn T6 kho vô khuẩn (SCR-11, FEAT-025): quét, tồn, FEFO.

Lớp mỏng trên `tracecore.reprocessing.storage`: kiểm quyền → kiểm định dạng tham số → gọi dịch vụ. Từ chối nghiệp vụ
(`BlockedError`) thành ``{"ok": false, "error": {...}}`` kèm mã HTTP và Audit Log `Reject` (xem `_common.run_at_step`).
Hai RPC ghi (`scan`, `pack.mark_damaged`) dùng ``@idempotent``; `overview`, `fefo` chỉ đọc. Mọi RPC đều qua
``@station_session`` (phiên trạm thẻ nhân viên FEAT-003, token trong body POST) như RPC T4: không có phiên sống của
đúng trạm thì bị chặn trước mọi thao tác ghi, kể cả với Administrator.
"""

import frappe
from frappe import _

from tracecore.core import gs1
from tracecore.core.client_time import parse_client_ts
from tracecore.core.errors import Block, BlockedError
from tracecore.core.idempotency import idempotent
from tracecore.reprocessing import storage
from tracecore.v1._common import STORAGE_ROLES, require_any_role, run_at_step, station_session

FUNCTION = storage.FUNCTION
READ_ROLES = STORAGE_ROLES


def _route(scanned, raw, station, open_pack, client_ts, checklist=None):
	"""Ô quét duy nhất của màn T6: Cycle ID mở thẻ gói; mã kệ `KE-` sau khi đã mở gói thì nhập kho/chuyển vị trí."""
	kind = scanned["type"]
	if kind == "pack":
		return {"ok": True, "kind": "pack", "pack": storage.scan_pack(raw)}
	if kind == "location" and open_pack:
		return {
			"ok": True,
			"kind": "stored",
			"stored": storage.putaway(open_pack, raw, station, client_ts, checklist),
		}
	if kind == "location":
		reason = _("Shelf {0} was scanned before any pack.").format(scanned["id"])
		action = _("Scan the Cycle ID on the pack label first, then the shelf.")
	else:
		reason = _("Code {0} is not a pack label or a shelf code.").format(scanned["raw"] or "-")
		action = _("Scan the DataMatrix or Cycle ID on the pack, then the KE- code on the shelf.")
	raise BlockedError(Block("SCAN_INVALID", _("Invalid code"), reason, action))


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*STORAGE_ROLES)
@idempotent
def scan(
	raw,
	station,
	open_pack=None,
	entry_mode="Scan",
	manual_reason=None,
	client_ts=None,
	token=None,
	checklist=None,
):
	"""Xử lý một lần quét ở màn T6 (cần phiên trạm đúng trạm, A-08). Trả ``{"ok": true, "kind": ..., <kind>: ...}``:

	- ``pack`` (Cycle ID hoặc DataMatrix nhãn): thẻ gói kèm năm cổng của bộ;
	- ``stored`` (mã kệ ``KE-####`` khi `open_pack` là gói đang mở): gói vào kho hoặc đổi kệ; gói khoa trả cần
	  `checklist` (JSON các mục đã tick) để nhập lại kho (FEAT-107).

	Từ chối nghiệp vụ: xem `_common.run_at_step` (404 kệ/gói không có, 409 gói chưa giải phóng/quá hạn/thiếu cổng,
	422 mã không dùng được).
	"""
	require_any_role(*STORAGE_ROLES)
	timestamp = parse_client_ts(client_ts)
	scanned = gs1.parse_scan(raw)
	ref = {"pack": "Pack", "location": "Sterile Location"}.get(scanned["type"])
	return run_at_step(
		FUNCTION,
		station,
		timestamp,
		lambda: _route(scanned, raw, station, open_pack, timestamp, checklist),
		ref,
		scanned["id"] if ref else None,
		scanned["raw"],
		entry_mode,
		manual_reason,
	)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*READ_ROLES)
def overview(station=None, client_ts=None, token=None):
	"""Dashboard kho (FR-M2-13.2): tồn theo loại bộ và vị trí, gói hết hạn trong 7 ngày, danh sách gói về khu bẩn.

	Chỉ đọc nhưng vẫn cần phiên trạm (token trong body POST, không đưa vào URL) vì kiosk không có đăng nhập Frappe.
	"""
	require_any_role(*READ_ROLES)
	return {
		"ok": True,
		**storage.overview(),
		"return_list": storage.return_list(),
		"receipts": storage.receipts(station) if station else [],
		"restock": storage.restock_settings(),
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*READ_ROLES)
def fefo(set_type, station=None, cycle_id=None, client_ts=None, token=None):
	"""Gợi ý FEFO cho loại bộ (FR-M2-13.3) và cảnh báo nếu `cycle_id` được chọn có hạn xa hơn gói còn lại (.4).

	Cần phiên trạm của `station` (trạm nào cũng được, ví dụ T7 của FEAT-026), chỉ đọc.
	"""
	require_any_role(*READ_ROLES)
	return {
		"ok": True,
		"suggested": storage.fefo_suggest(set_type),
		"warning": storage.fefo_check(cycle_id) if cycle_id else None,
	}


# --- FEAT-107: phiếu nhập kho vô khuẩn, nhập lại kho ----------------------------------------------------


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*STORAGE_ROLES)
@idempotent
def receipt_submit(receipt, station, client_ts=None, token=None):
	"""Ghi sổ phiếu nhập kho Nháp của trạm và trả ``print_url`` để in (AC-107-1)."""
	require_any_role(*STORAGE_ROLES)
	timestamp = parse_client_ts(client_ts)
	return run_at_step(
		FUNCTION,
		station,
		timestamp,
		lambda: {"ok": True, **storage.submit_receipt(receipt, station, timestamp)},
		storage.RECEIPT,
		receipt,
	)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@station_session(*STORAGE_ROLES)
@idempotent
def restock_reject(cycle_id, station, failed=None, client_ts=None, token=None):
	"""Từ chối nhập lại gói khoa trả: hủy Cycle ID, bộ về Chờ tiếp nhận; `failed` là JSON các mục không đạt."""
	require_any_role(*STORAGE_ROLES)
	timestamp = parse_client_ts(client_ts)
	return run_at_step(
		FUNCTION,
		station,
		timestamp,
		lambda: {"ok": True, **storage.restock_reject(cycle_id, failed, station, timestamp)},
		"Pack",
		cycle_id,
	)


@frappe.whitelist(methods=["GET", "POST"])
def restock_settings():
	"""Cấu hình Nhập lại kho hiện hành cho hộp thoại trên danh sách Phiếu nhập kho (R01, R10)."""
	require_any_role(*storage.RESTOCK_ROLES)
	return storage.restock_settings()


@frappe.whitelist(methods=["POST"])
def set_restock(enabled, max_hours=None):
	"""Bật/tắt Nhập lại kho và số giờ tối đa ở khoa; chỉ R01, R10 (kiểm ở dịch vụ), Audit Log qua Settings."""
	return storage.set_restock(enabled, max_hours)
