"""Phạm vi dữ liệu toàn viện (A-175; FR-M11-01.4, FR-M12-08.2; SRS §2.3 R01, R10, R11).

R01 (Trưởng khoa KSNK), R10 (Quản trị hệ thống) và R11 (Giám sát viên KSNK, giám sát mọi khoa) làm việc trên toàn viện,
nên không được để User Permission thu hẹp dữ liệu:

- HRMS/ERPNext tự tạo User Permission ``Employee = <nhân viên của chính user>`` (kèm ``Company``) khi Employee có
  ``create_user_permission`` bật. Với user toàn viện: tắt cờ đó ở validate của Employee (để chính HRMS gỡ quyền khi cờ
  đổi), và khi User được gán vai trò toàn viện thì tắt cờ + gỡ các quyền đó ngay.
- User Permission ``Department`` do mạng lưới viên tạo được ``infection_program.network`` xử lý (không gán R12).

Không sửa code HRMS/frappe; chỉ dùng cờ chuẩn ``create_user_permission`` của Employee.
"""

import frappe
from frappe.permissions import remove_user_permission
from frappe.utils import cint

WIDE_SCOPE_ROLES = ("TC R01", "TC R10", "TC R11")
SKIP_USERS = frozenset({"Administrator", "Guest"})


def is_wide_scope(user):
	"""User có một trong các vai trò toàn viện (đọc thẳng Has Role, không qua cache vai trò)."""
	if not user or user in SKIP_USERS:
		return False
	return bool(
		frappe.db.exists(
			"Has Role", {"parent": user, "parenttype": "User", "role": ["in", list(WIDE_SCOPE_ROLES)]}
		)
	)


def release_user(user):
	"""Tắt ``create_user_permission`` trên Employee của user toàn viện và gỡ User Permission Employee/Company do HRMS
	tạo. Trả danh sách Employee đã gỡ quyền."""
	if not is_wide_scope(user):
		return []
	released = []
	for row in frappe.get_all(
		"Employee", filters={"user_id": user}, fields=["name", "company", "create_user_permission"]
	):
		if cint(row.create_user_permission):
			frappe.db.set_value("Employee", row.name, "create_user_permission", 0, update_modified=False)
		if frappe.db.exists("User Permission", {"user": user, "allow": "Employee", "for_value": row.name}):
			remove_user_permission("Employee", row.name, user, ignore_permissions=True)
			if row.company and frappe.db.exists(
				"User Permission", {"user": user, "allow": "Company", "for_value": row.company}
			):
				remove_user_permission("Company", row.company, user, ignore_permissions=True)
			released.append(row.name)
	if released:
		frappe.clear_cache(user=user)
	return released


def employee_validate(doc, method=None):
	"""``validate`` của Employee: user toàn viện thì không để HRMS tạo (hoặc giữ) User Permission Employee."""
	if doc.user_id and cint(doc.create_user_permission) and is_wide_scope(doc.user_id):
		doc.create_user_permission = 0


def on_user_change(doc, method=None):
	"""``on_change`` của User: vừa có vai trò toàn viện thì dọn User Permission Employee/Company do HRMS tạo."""
	release_user(doc.name)
