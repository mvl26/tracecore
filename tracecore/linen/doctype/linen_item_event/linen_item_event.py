"""Linen Item Event: nhật ký từng chiếc đồ vải RFID, chỉ thêm (A-177, FR-M3-18, NFR-RF-06).

Dịch vụ `linen.rfid` ghi hàng loạt bằng `bulk_insert`; qua Document thì chỉ cho thêm, không sửa, không xóa.
"""

import frappe
from frappe import _
from frappe.model.document import Document


class LinenItemEvent(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw(_("Linen item events cannot be changed."), frappe.PermissionError)

	def on_trash(self):
		frappe.throw(_("Linen item events cannot be deleted."), frappe.PermissionError)
