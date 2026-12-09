"""FEAT-106 (A-167 P8): phiếu yêu cầu lấy đồ bẩn cũ có trạng thái lưu, Notification Rule quá hạn phiếu Gấp.

Phiếu cũ (A-160) chưa có `status`: T1 đã nhận đủ mọi bộ → Received (rồi Completed khi đã trả hết), còn lại Waiting.
Rule chỉ chèn khi thiếu; Rule R10 đã sửa giữ nguyên (NFR-MAINT-04).
"""

import frappe

from tracecore.core import notification
from tracecore.reprocessing import dirty_return


def execute():
	frappe.db.sql(
		"""update `tabDirty Return Request` set status = 'Waiting', priority = 'Normal'
		where ifnull(status, '') = '' and docstatus = 1"""
	)
	for department in frappe.get_all(
		"Dirty Return Request",
		filters={"docstatus": 1, "status": "Waiting"},
		pluck="department",
		distinct=True,
	):
		for name in dirty_return.refresh_received(department):
			dirty_return.progress(name)
	notification.ensure_default_rules()
