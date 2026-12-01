"""Đơn vị trong cây Khoa: Khoa → Buồng → Phòng (FEAT-103, A-167 P4; FR-M9-34).

``Department`` của HRMS là cây sẵn có; TraceCore thêm loại đơn vị (`tc_unit_type`) và mã QR `KP-####`
(`tc_unit_code`). Module ở ``core`` để M2 (T8 chọn phòng) và M9 (danh mục) cùng đọc mà không import chéo.
"""

import frappe

DEPARTMENT = "Hospital Department"  # không dùng "Department": trùng nhãn ERPNext dịch "Tên khoa"
WARD = "Ward"
ROOM_TYPES = ("Operating Room", "Procedure Room", "Patient Room", "Other")
UNIT_TYPES = (DEPARTMENT, WARD, *ROOM_TYPES)
CODE_PREFIX = "KP"


def department_or_filters():
	"""``or_filters`` chọn khoa (thay cho ``is_group = 0``): khoa có loại Khoa, hoặc nút lá chưa có loại (dữ liệu cũ)."""
	return [["tc_unit_type", "=", DEPARTMENT], ["tc_unit_type", "is", "not set"]]


def subtree(department):
	"""Tên `department` và mọi đơn vị con cháu của nó."""
	if not department:
		return []
	return [department, *frappe.db.get_descendants("Department", department)]


def rooms_of(department):
	"""Phòng (mổ, thủ thuật, bệnh, khác) đang dùng thuộc `department` hoặc buồng của nó, cho T8 chọn."""
	names = subtree(department)
	if not names:
		return []
	return frappe.get_all(
		"Department",
		filters={"name": ["in", names], "tc_unit_type": ["in", ROOM_TYPES], "disabled": 0},
		fields=["name", "department_name", "tc_unit_type as unit_type", "tc_unit_code as code"],
		order_by="department_name asc, name asc",
	)
