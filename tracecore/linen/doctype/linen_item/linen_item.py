"""Linen Item: một chiếc đồ vải gắn thẻ RFID (A-177, FR-M3-11; architecture §5.3 DT-LINENITEM).

Chỉ dịch vụ `tracecore.linen.rfid` tạo và đổi trạng thái (mọi trường chỉ đọc trên Desk); không xóa (hook `on_trash`).
"""

from frappe.model.document import Document


class LinenItem(Document):
	pass
