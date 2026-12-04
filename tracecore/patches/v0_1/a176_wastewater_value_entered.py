"""A-176 (e): `Wastewater Result.value_entered` cho dòng cũ (FR-M15-10, BRU-ENV-005).

Trước A-176 giá trị 0 nghĩa là chưa nhập, nên dòng cũ có `value` khác 0 là đã nhập; dòng 0 giữ chưa nhập (KPH đã có
`below_detection`). Một lệnh SQL, chạy lại không đổi gì.
"""

import frappe


def execute():
	frappe.reload_doc("environmental_hygiene", "doctype", "wastewater_result")
	frappe.db.sql(
		"""update `tabWastewater Result`
		set value_entered = 1
		where ifnull(value, 0) != 0 and ifnull(value_entered, 0) = 0"""
	)
