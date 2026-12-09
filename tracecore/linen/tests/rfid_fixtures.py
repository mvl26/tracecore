"""Dữ liệu dùng chung cho test đồ vải RFID (A-177, FEAT-123..127): loại bật RFID, EPC giả lập, món đã gán thẻ."""

import frappe

from tracecore.linen import rfid
from tracecore.tests.factories import make_department, make_linen_type


def make_rfid_type(std_weight_kg=0.5, max_wash_cycles=100, **kwargs):
	"""Linen Type bật RFID (mặc định 0,5 kg/chiếc, tối đa 100 lần giặt); trả tên."""
	return make_linen_type(
		std_weight_kg=std_weight_kg, rfid_tracked=1, max_wash_cycles=max_wash_cycles, **kwargs
	).name


def epcs(count, length=24):
	"""`count` EPC hex chữ hoa chưa dùng (24 ký tự mặc định), tiền tố ngẫu nhiên để không trùng giữa các test."""
	prefix = frappe.generate_hash(length=8).upper()
	width = length - len(prefix)
	return [f"{prefix}{index:0{width}X}" for index in range(1, count + 1)]


def tag_items(linen_type, codes, owner_dept=None, station=None):
	"""Gán thẻ `codes` cho `linen_type` qua phiên Gán thẻ; trả danh sách tên Linen Item theo thứ tự `codes`."""
	session = rfid.open_session(rfid.TAG, station=station, linen_type=linen_type, owner_dept=owner_dept)
	rfid.add_reads(session.name, codes)
	rfid.confirm(session.name)
	names = dict(
		frappe.get_all("Linen Item", filters={"epc": ["in", codes]}, fields=["epc", "name"], as_list=True)
	)
	return [names[code] for code in codes]


def set_items(names, **values):
	"""Đặt trạng thái/trường của món cho bối cảnh test (bỏ qua dịch vụ)."""
	for name in names:
		frappe.db.set_value("Linen Item", name, values, update_modified=False)


def ward(name="Test RFID ward A"):
	return make_department(name)
