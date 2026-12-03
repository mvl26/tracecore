"""FEAT-103 (A-167 P4): khoa đã có trên site nhận loại Khoa và mã KP-####; thêm mẫu nhãn QR `Care Unit`.

Khoa dùng TraceCore (`tc_is_ward`) có cha mà chưa có loại → Khoa; gốc cây (không có cha) bỏ qua. Không đổi `is_group`.
Patch chạy trước khi `bench migrate` nạp fixtures, nên tự tạo hai Custom Field của Department từ file fixtures.
"""

import json
import os

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from tracecore.core import code_registry
from tracecore.core.care_units import CODE_PREFIX, DEPARTMENT

FIELDS = ("tc_unit_type", "tc_unit_code")


def _ensure_fields():
	path = os.path.join(frappe.get_app_path("tracecore"), "fixtures", "custom_field.json")
	with open(path, encoding="utf-8") as handle:
		rows = [row for row in json.load(handle) if row["dt"] == "Department" and row["fieldname"] in FIELDS]
	fields = [{k: v for k, v in row.items() if k not in ("doctype", "dt", "name")} for row in rows]
	create_custom_fields({"Department": fields}, update=True)


def execute():
	_ensure_fields()
	for row in frappe.get_all(
		"Department",
		filters={"parent_department": ["is", "set"], "tc_is_ward": 1},  # chỉ khoa dùng TraceCore
		fields=["name", "tc_unit_type", "tc_unit_code"],
		order_by="lft asc",
	):
		values = {}
		if not row.tc_unit_type:
			values["tc_unit_type"] = DEPARTMENT
		if not row.tc_unit_code:
			values["tc_unit_code"] = code_registry.next_code(CODE_PREFIX, "Department", row.name)
		if values:
			frappe.db.set_value("Department", row.name, values, update_modified=False)
	from tracecore.setup.label_templates import ensure_object_templates

	ensure_object_templates()
