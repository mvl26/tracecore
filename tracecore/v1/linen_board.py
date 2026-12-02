"""RPC tracecore.v1.linen_board.* — khu Giặt là - Đồ vải trên Page tc-flow (FEAT-114, A-171; FR-M9-46, FR-M9-46.2).

Phiên Desk, chỉ đọc (GET): việc đang chờ của ba bước Thu gom / Lô giặt / Cấp phát và đối chiếu thu - trả - hủy theo
tháng. Thao tác ghi vẫn qua RPC trạm đồ vải (`linen.*`, `laundry.*`) có phiên thẻ và `@idempotent`.
"""

import frappe

from tracecore.linen import board
from tracecore.v1._common import LINEN_ROLES, require_any_role

READ_ROLES = (*LINEN_ROLES, "TC R01")  # R07, R02, System Manager + Trưởng khoa KSNK xem (AC-114-6)


@frappe.whitelist(methods=["GET"])
def today():
	"""Việc đang chờ: ``{ok, collect, laundry: {running, failed}, issue, counts}``."""
	require_any_role(*READ_ROLES)
	return {"ok": True, **board.today()}


@frappe.whitelist(methods=["GET"])
def reconcile(month=None):
	"""Đối chiếu tháng ("YYYY-MM", mặc định tháng này) theo khoa: ``{ok, month, from_date, to_date, rows}``."""
	require_any_role(*READ_ROLES)
	return {"ok": True, **board.reconcile(month)}
