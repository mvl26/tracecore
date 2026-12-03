"""RPC tracecore.v1.waste_board.* — khu Chất thải y tế trên Page tc-flow (FEAT-115, A-172; FR-M9-47, FR-M9-47.2).

Phiên Desk, chỉ đọc (GET): việc đang chờ của ba bước Thu gom / Nhập kho / Bàn giao và hai mục Theo dõi (túi bị giữ,
phiếu chờ chứng từ CTNH). Thao tác ghi vẫn qua RPC trạm chất thải (`waste.*`) có phiên thẻ và `@idempotent`.
"""

import frappe

from tracecore.v1._common import WASTE_ROLES, require_any_role
from tracecore.waste import board

READ_ROLES = (*WASTE_ROLES, "TC R01")  # R07, R02, System Manager + Trưởng khoa KSNK xem (AC-115-6)


@frappe.whitelist(methods=["GET"])
def today():
	"""Việc đang chờ: ``{ok, collect, store, handover, held, documents, counts}``."""
	require_any_role(*READ_ROLES)
	return {"ok": True, **board.today()}
