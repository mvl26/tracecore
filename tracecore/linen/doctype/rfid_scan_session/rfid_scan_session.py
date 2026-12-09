"""RFID Scan Session: một lần quét bao / xe / tủ đồ vải (A-177, FR-M3-12; architecture §5.3 DT-RFIDSCAN).

Chỉ dịch vụ `tracecore.linen.rfid` ghi (thêm thẻ bằng SQL, xác nhận, hủy); không xóa (hook `on_trash`).
"""

from frappe.model.document import Document


class RFIDScanSession(Document):
	pass
