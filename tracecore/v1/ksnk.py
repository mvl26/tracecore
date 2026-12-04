"""RPC chỉ đọc tracecore.v1.ksnk.* — menu màn quản lý KSNK toàn viện (FEAT-056; A-131 b) và khu KSNK trên trang home
(FEAT-116, A-173)."""

import frappe

from tracecore.ui import ksnk, ksnk_work


@frappe.whitelist(methods=["GET"])
def nav():
	"""Mục menu theo vai trò người gọi và số việc chờ (hook ``tracecore_ksnk_badges``) trong một lần gọi."""
	return ksnk.nav()


@frappe.whitelist(methods=["GET"])
def areas():
	"""Khu KSNK trên trang home theo vai trò người gọi: mục, số việc chờ, Việc hôm nay (FR-M9-48, FR-M9-48.1)."""
	return {"ok": True, **ksnk_work.areas()}


@frappe.whitelist(methods=["GET"])
def departments():
	"""Khoa cho ô chọn Khoa trong khu KSNK: khoa lâm sàng (kể cả khoa có buồng/phòng con), không theo phạm vi cổng khoa
	của R08. Tài khoản không có vai trò KSNK nhận danh sách rỗng."""
	roles = set(frappe.get_roles())
	if not roles & (set(ksnk.PAGE_ROLES) | set(ksnk_work.AUDIT_ROLES)):
		return {"ok": True, "departments": []}
	return {
		"ok": True,
		"departments": [
			{"name": row.name, "label": row.department_name or row.name}
			for row in ksnk.clinical_departments()
		],
	}
