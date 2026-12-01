"""FEAT-103 sửa sau thử nghiệm: chỉ khoa dùng TraceCore là đơn vị; giá trị loại Khoa đổi thành `Hospital Department`.

Bản đầu của `a167_care_units` gán loại `Department` và cấp mã KP cho mọi bộ phận có cha (cả bộ phận hành chính của
ERPNext như Accounts, Sales). Patch này: khoa dùng TraceCore (`tc_is_ward`) hoặc có buồng/phòng con → `Hospital
Department`; bộ phận còn lại → xóa loại và mã, mã KP đã cấp bị vô hiệu trong Code Registry (không cấp lại).
Giá trị `Department` trùng nhãn "Department" mà ERPNext dịch là "Tên khoa", nên đổi sang giá trị riêng.
"""

import frappe

from tracecore.core import code_registry
from tracecore.core.care_units import DEPARTMENT, ROOM_TYPES, WARD

LEGACY = "Department"


def execute():
	if not frappe.db.has_column("Department", "tc_unit_type"):
		return
	from tracecore.patches.v0_1.a167_care_units import _ensure_fields

	_ensure_fields()  # cập nhật danh sách lựa chọn của Custom Field trước khi ghi giá trị mới
	parents = set(
		frappe.get_all(
			"Department", filters={"tc_unit_type": ["in", (WARD, *ROOM_TYPES)]}, pluck="parent_department"
		)
	)
	for row in frappe.get_all(
		"Department",
		filters={"tc_unit_type": LEGACY},
		fields=["name", "tc_is_ward", "tc_unit_code"],
	):
		if frappe.utils.cint(row.tc_is_ward) or row.name in parents:
			frappe.db.set_value("Department", row.name, "tc_unit_type", DEPARTMENT, update_modified=False)
			continue
		if row.tc_unit_code and frappe.db.exists("Code Registry", row.tc_unit_code):
			code_registry.disable(row.tc_unit_code, "A-167: department not used by TraceCore")
		frappe.db.set_value(
			"Department", row.name, {"tc_unit_type": None, "tc_unit_code": None}, update_modified=False
		)
