"""A-175: dọn User Permission đang thu hẹp phạm vi của user toàn viện (R01, R10, R11).

- User Permission ``Employee``/``Company`` do HRMS tự tạo cho nhân viên của chính user; tắt ``create_user_permission``.
- Role R12 và User Permission khoa do mạng lưới viên tạo (dòng IC Network Member vẫn giữ).
Quyền khoa gán tay (không thuộc mạng lưới của user) giữ nguyên.
"""

import frappe

from tracecore.core import data_scope
from tracecore.infection_program import network


def execute():
	users = frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "role": ["in", list(data_scope.WIDE_SCOPE_ROLES)]},
		pluck="parent",
		distinct=True,
	)
	for user in sorted(set(users) - data_scope.SKIP_USERS):
		if not frappe.db.exists("User", user):
			continue
		data_scope.release_user(user)
		network.sync_user(user)
		frappe.clear_cache(user=user)
