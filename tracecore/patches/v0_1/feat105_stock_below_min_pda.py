"""FEAT-105 T6 (FR-M9-10.2): cảnh báo thiếu vật tư hiện cả ở chuông PDA; Rule đã có chỉ đổi khi cờ PDA đang tắt."""

import frappe


def execute():
	if not frappe.db.exists("Notification Rule", "STOCK_BELOW_MIN"):
		return
	if not frappe.db.get_value("Notification Rule", "STOCK_BELOW_MIN", "ch_pda"):
		frappe.db.set_value("Notification Rule", "STOCK_BELOW_MIN", "ch_pda", 1)
