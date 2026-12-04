"""Dirty Return Request: yêu cầu lấy đồ bẩn khoa gửi KSNK từ cổng khoa (FEAT-100, A-160, FR-M2-26).

Chỉ dịch vụ `reprocessing.dirty_return` tạo và ghi sổ, bằng cờ ``doc.flags.tc_dirty_return``. Chứng từ là thông báo: không
đổi trạng thái Set Unit hay Pack (BRU-FLOW-003). Không xóa; hủy chỉ qua `dirty_return.cancel` (FEAT-106, A-167 P8:
"Phiếu yêu cầu tiệt trùng", trạng thái Waiting / Received / Completed / Cancelled lưu trên chứng từ).
"""

import frappe
from frappe import _
from frappe.model.document import Document


class DirtyReturnRequest(Document):
	def validate(self):
		if not self.flags.get("tc_dirty_return"):
			frappe.throw(_("A pickup request can only be created from the department portal."))

	def before_submit(self):
		if not self.flags.get("tc_dirty_return"):
			frappe.throw(_("A pickup request can only be created from the department portal."))

	def before_cancel(self):
		# FEAT-106 (A-167 P8, FR-M2-26.8): chỉ `dirty_return.cancel` hủy (còn Waiting, người lập / R02, có lý do)
		if not self.flags.get("tc_dirty_return"):
			frappe.throw(
				_("A sterilization request can only be cancelled from the department portal, with a reason.")
			)

	def on_trash(self):
		frappe.throw(_("A pickup request cannot be deleted."))
