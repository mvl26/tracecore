"""RFID Read Point: điểm đọc RFID của đồ vải (A-177, FR-M3-17; architecture §5.3 DT-RFIDPOINT).

Tạo điểm đọc sinh user API riêng (role `TC RFID Reader`) và hiện khóa một lần; "Cấp lại khóa" ở form gọi
`tracecore.v1.linen_rfid.reissue_key`.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class RFIDReadPoint(Document):
	def validate(self):
		if cint(self.min_rssi) > 0:
			frappe.throw(_("Minimum RSSI is in dBm and must be 0 (no filter) or negative, e.g. -70."))

	def after_insert(self):
		from tracecore.linen import rfid_device

		keys = rfid_device.provision(self)
		frappe.msgprint(
			_(
				"API user {0} was created for this read point. API key: {1}; API secret: {2}. "
				"Copy them into the reader now: the secret is shown only once."
			).format(self.api_user, keys["api_key"], keys["api_secret"]),
			title=_("Read point API key"),
			indicator="orange",
		)
