"""Danh mục Buồng/Phòng trong cây Khoa (FEAT-103, A-167 P4; FR-M9-34, FR-M9-34.1; SCR-74).

doc_events của ``Department`` (HRMS): ``validate`` đặt loại mặc định, kiểm vị trí trong cây và chặn vô hiệu khi còn
đơn vị con hoạt động hoặc còn gói đã cấp tại đơn vị; ``on_update`` cấp mã ``KP-####`` qua ``core.code_registry``.
Khoa/buồng có đơn vị con thành nhóm (``is_group``); chỉ số KSNK lọc theo loại đơn vị (``core.care_units.unit_filters``).
"""

import frappe
from frappe import _
from frappe.utils import cint

from tracecore.core import code_registry
from tracecore.core.care_units import CODE_PREFIX, DEPARTMENT, ROOM_TYPES, UNIT_TYPES, WARD, rooms_of, subtree

__all__ = ["on_update", "rooms_of", "validate"]

MAX_LISTED = 10
# loại đơn vị → loại cha được phép (None = cha không phải đơn vị TraceCore, vd gốc "All Departments")
ALLOWED_PARENTS = {
	DEPARTMENT: (None, DEPARTMENT),
	WARD: (DEPARTMENT,),
	**{room: (DEPARTMENT, WARD) for room in ROOM_TYPES},
}


def _parent_type(doc):
	if not doc.parent_department:
		return None
	return frappe.db.get_value("Department", doc.parent_department, "tc_unit_type") or None


def _label(unit_type):
	return _(unit_type, context="Care Unit") if unit_type else _("a department without a unit type")


def validate(doc, method=None):
	parent_type = _parent_type(doc)
	if not doc.tc_unit_type and doc.parent_department:
		if parent_type:
			frappe.throw(_("Choose the unit type (ward or room) of {0}.").format(doc.department_name))
		if cint(
			doc.get("tc_is_ward")
		):  # chỉ khoa dùng TraceCore; bộ phận hành chính ERPNext không có loại, không mã
			doc.tc_unit_type = DEPARTMENT
	if doc.tc_unit_type:
		if doc.tc_unit_type not in UNIT_TYPES:
			frappe.throw(_("Unit type {0} is not valid.").format(doc.tc_unit_type))
		if parent_type not in ALLOWED_PARENTS[doc.tc_unit_type]:
			frappe.throw(
				_("{0} cannot be placed under {1} ({2}).").format(
					_label(doc.tc_unit_type), doc.parent_department, _label(parent_type)
				)
			)
	_check_disable(doc)


def _issued_packs(names):
	"""Gói đang `Issued` theo phiếu cấp phát đã ghi sổ của các đơn vị `names`."""
	child = frappe.get_meta("Issue Note").get_field("packs").options
	return frappe.db.sql(
		f"""
		select distinct item.pack from `tab{child}` item
		join `tabIssue Note` note on note.name = item.parent
		join `tabPack` pack on pack.name = item.pack
		where note.docstatus = 1 and note.department in %(names)s and pack.status = 'Issued'
		order by item.pack limit {MAX_LISTED + 1}
		""",  # nosec B608 — tên bảng con lấy từ meta, không từ người dùng
		{"names": tuple(names)},
		pluck=True,
	)


def _check_disable(doc):
	"""FR-M9-34.1: vô hiệu khoa/buồng còn đơn vị con hoạt động hoặc còn gói tại khoa → chặn, liệt kê."""
	if not cint(doc.disabled) or doc.is_new():
		return
	before = doc.get_doc_before_save()
	if before is not None and cint(before.disabled):
		return
	children = frappe.get_all(
		"Department",
		filters={"parent_department": doc.name, "disabled": 0},
		pluck="department_name",
		limit=MAX_LISTED + 1,
	)
	packs = _issued_packs(subtree(doc.name))
	if not children and not packs:
		return
	parts = []
	if children:
		parts.append(_("active units: {0}").format(", ".join(children[:MAX_LISTED])))
	if packs:
		parts.append(_("packs at the department: {0}").format(", ".join(packs[:MAX_LISTED])))
	frappe.throw(
		_(
			"{0} cannot be disabled while it still has {1}. Disable the units or return the packs first."
		).format(doc.department_name, "; ".join(parts))
	)


def on_update(doc, method=None):
	"""Cấp mã ``KP-####`` cho đơn vị có loại mà chưa có mã (mã không cấp lại); đơn vị cha thành nhóm vì Frappe
	không cho lưu một nút lá đang có con (NestedSet)."""
	if doc.parent_department and doc.tc_unit_type in (WARD, *ROOM_TYPES):
		if not cint(frappe.db.get_value("Department", doc.parent_department, "is_group")):
			frappe.db.set_value("Department", doc.parent_department, "is_group", 1, update_modified=False)
	if doc.tc_unit_type and not doc.tc_unit_code:
		code = code_registry.next_code(CODE_PREFIX, "Department", doc.name)
		doc.db_set("tc_unit_code", code, update_modified=False)
