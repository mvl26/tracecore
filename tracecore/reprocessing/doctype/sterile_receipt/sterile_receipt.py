"""Sterile Receipt: Phiếu nhập kho vô khuẩn / Phiếu nhập lại kho (FEAT-107, UC-11; architecture A-167 P9).

Chỉ dịch vụ kho vô khuẩn (`reprocessing.storage`) tạo phiếu và thêm gói (cờ ``tc_storage``); R06/R02 ghi sổ (T6 hoặc
Desk), ghi sổ điền số gói, mẻ nguồn, giờ ghi sổ. Hủy chỉ hủy chứng từ: cần ``cancel_reason`` và vai trò R01/R02;
gói vẫn ở kho, `Sterile Putaway` vẫn không hủy.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

CANCEL_ROLES = ("TC R01", "TC R02", "System Manager")


class SterileReceipt(Document):
	def validate(self):
		if self.flags.tc_storage:
			return
		if self.is_new():
			frappe.throw(_("A Sterile Receipt can only be created by the sterile storage service."))
		if self.docstatus == 0:
			stored = frappe.get_all(
				"Sterile Receipt Item", filters={"parent": self.name}, pluck="pack", order_by="idx asc"
			)
			if stored != [row.pack for row in self.items]:
				frappe.throw(
					_("Packs on a Sterile Receipt are added by scanning at the sterile storage station.")
				)

	def before_submit(self):
		if not self.items:
			frappe.throw(_("The receipt has no packs."))
		self.pack_count = len(self.items)
		self.source_loads = ", ".join(sorted({row.load for row in self.items if row.load}))
		self.submitted_at = now_datetime()

	def before_cancel(self):
		if frappe.session.user != "Administrator" and not set(CANCEL_ROLES) & set(frappe.get_roles()):
			raise frappe.PermissionError(_("Only R01 or R02 may cancel a sterile stock receipt."))
		if not (self.cancel_reason or "").strip():
			frappe.throw(_("Enter the cancel reason before cancelling the receipt."))
		# hủy phiếu không hủy Sterile Putaway (chứng từ bất biến trỏ ngược phiếu): bỏ qua link ngược khi hủy
		self.ignore_linked_doctypes = ("Sterile Putaway",)
