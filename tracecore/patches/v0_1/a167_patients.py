"""FEAT-104 (A-167 P7, b1): hồ sơ Bệnh nhân cho mã bệnh nhân đã có trong phiếu sử dụng T8 cũ, nối phiếu vào hồ sơ.

Mã chỉ giải mã trong bộ nhớ để tạo hồ sơ (cùng hash với phiếu); không ghi ra log.
"""

import frappe
from frappe.utils.password import get_decrypted_password

from tracecore.reprocessing import patients


def execute():
	if not frappe.db.table_exists("Patient") or not frappe.db.has_column("Usage Record", "patient"):
		return
	for row in frappe.get_all(
		"Usage Record",
		filters={"docstatus": 1, "patient": ["is", "not set"], "patient_code_hash": ["is", "set"]},
		fields=["name", "department"],
		order_by="creation asc",
	):
		code = get_decrypted_password("Usage Record", row.name, "patient_code", raise_exception=False)
		if not code:
			continue
		name = patients.ensure(code, row.department)
		frappe.db.set_value("Usage Record", row.name, "patient", name, update_modified=False)
