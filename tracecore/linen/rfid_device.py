"""Điểm đọc RFID và API thiết bị (A-177 D12, D13; FR-M3-12.2, FR-M3-12.3, FR-M3-17; NFR-RF-01, NFR-RF-05; FEAT-124).

- Mỗi `RFID Read Point` có một user API riêng ``rfid-<mã>@tracecore.local`` chỉ mang role `TC RFID Reader`: user đó
  chỉ gọi được `tracecore.v1.linen_rfid.ingest` và `.heartbeat` (mọi RPC khác cần phiên thẻ trạm hoặc vai trò TC).
- Khóa API chỉ trả một lần (khi tạo điểm đọc và khi "Cấp lại khóa"); cấp lại đổi `api_secret` nên khóa cũ hết hiệu lực
  ngay. Khóa sai: Frappe trả 401. Điểm đọc Ngừng hoặc khóa của điểm đọc khác: 403 (`frappe.PermissionError`).
- `last_heartbeat` ghi DB không đổi `modified`; Mất kết nối khi cũ hơn `heartbeat_timeout_min` (D13).
"""

import re

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime, now_datetime

from tracecore.core import audit
from tracecore.linen import rfid

POINT = "RFID Read Point"
READER_ROLE = "TC RFID Reader"
USER_DOMAIN = "tracecore.local"
ACTIVE, INACTIVE = "Active", "Inactive"
SIMULATOR_FLAG = "tc_rfid_simulator"  # site_config: bật giả lập đầu đọc ngoài developer_mode


def user_email(point_code):
	"""User API của điểm đọc: ``rfid-<mã chữ thường, ký tự khác chữ/số thành '-'>@tracecore.local``."""
	slug = re.sub(r"[^a-z0-9]+", "-", str(point_code or "").lower()).strip("-") or "point"
	return f"rfid-{slug}@{USER_DOMAIN}"


def _new_keys(user):
	"""Sinh `api_secret` mới (và `api_key` nếu chưa có) cho `user`; trả cặp khóa. Không dùng `generate_keys` của Frappe
	vì hàm đó chỉ cho System Manager, còn ở đây quyền là R10 (người quản lý điểm đọc)."""
	doc = frappe.get_doc("User", user)
	if not doc.api_key:
		doc.api_key = frappe.generate_hash(length=15)
	secret = frappe.generate_hash(length=15)
	doc.api_secret = secret
	doc.save(ignore_permissions=True)
	return {"api_key": doc.api_key, "api_secret": secret}


def provision(point):
	"""Tạo user API cho điểm đọc vừa tạo (chỉ role `TC RFID Reader`), ghi `api_user`, trả khóa một lần."""
	email = user_email(point.point_code)
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": _("RFID reader {0}").format(point.point_code),
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
	user = frappe.get_doc("User", email)
	if [row.role for row in user.roles] != [READER_ROLE]:
		# chỉ một role đầu đọc (NFR-RF-05); R10 không có quyền ghi User trên Desk nên lưu bỏ qua quyền
		user.set("roles", [])
		user.append("roles", {"role": READER_ROLE})
		user.save(ignore_permissions=True)
	frappe.db.set_value(POINT, point.name, "api_user", email, update_modified=False)
	point.api_user = email
	return _new_keys(email)


def require_manager():
	"""Cấp lại khóa / giả lập: chỉ R10 (người quản lý điểm đọc theo ma trận quyền DT-RFIDPOINT)."""
	if "TC R10" not in frappe.get_roles():
		raise frappe.PermissionError(_("Only R10 can manage RFID read points."))


def reissue_key(point_code):
	"""Cấp lại khóa API của điểm đọc: khóa cũ hết hiệu lực ngay (NFR-RF-05); trả khóa mới một lần."""
	require_manager()
	point = frappe.get_doc(POINT, point_code)
	if not point.api_user or not frappe.db.exists("User", point.api_user):
		keys = provision(point)
	else:
		keys = _new_keys(point.api_user)
	audit.log("Update", POINT, point.name, reason="RFID_KEY_REISSUED")
	return {"point": point.name, "user": point.api_user, **keys}


def caller_point(point_code):
	"""Điểm đọc mà user đang gọi được phép dùng: phải có role đầu đọc, đúng user API của điểm đọc, điểm đọc Hoạt động.

	Sai một trong các điều kiện → `frappe.PermissionError` (403), chưa ghi gì (FR-M3-12.2).
	"""
	if READER_ROLE not in frappe.get_roles():
		raise frappe.PermissionError(_("This method requires the role {0}.").format(READER_ROLE))
	point = (
		frappe.db.get_value(
			POINT,
			point_code,
			["name", "status", "api_user", "station", "default_purpose", "min_rssi"],
			as_dict=True,
		)
		if isinstance(point_code, str) and point_code
		else None
	)
	if not point or point.api_user != frappe.session.user:
		raise frappe.PermissionError(
			_("This API key does not belong to read point {0}.").format(point_code or "-")
		)
	if point.status != ACTIVE:
		raise frappe.PermissionError(_("Read point {0} is inactive.").format(point.name))
	return point


def ingest(point, session_ref, reads, purpose=None, department=None, linen_type=None, owner_dept=None):
	"""Nhận một lô thẻ của điểm đọc (API-M3-05): `session_ref` chưa có thì mở phiên Nháp ở trạm của điểm đọc với
	mục đích `purpose` (mặc định của điểm đọc); đã có thì cộng thêm (FR-M3-12.1). Phiên của điểm đọc khác → 403."""
	existing = frappe.db.get_value(
		rfid.SESSION, {"session_ref": session_ref}, ["name", "read_point"], as_dict=True
	)
	if existing:
		if existing.read_point != point.name:
			raise frappe.PermissionError(
				_("Scan session {0} belongs to another read point.").format(session_ref)
			)
		name = existing.name
	else:
		session = rfid.open_session(
			purpose or point.default_purpose or rfid.COLLECT,
			station=point.station,
			department=department,
			linen_type=linen_type,
			owner_dept=owner_dept,
			read_point=point.name,
			session_ref=session_ref,
		)
		name = session.name
	result = rfid.add_reads(name, reads, read_point=point.name)
	frappe.db.set_value(POINT, point.name, "last_heartbeat", now_datetime(), update_modified=False)
	return result


def heartbeat(point, fw_version=None):
	"""Điểm đọc báo sống (API-M3-07): ghi `last_heartbeat` (và `fw_version` nếu gửi), không đổi `modified` (D13)."""
	now = now_datetime()
	values = {"last_heartbeat": now}
	if fw_version:
		values["fw_version"] = str(fw_version)[:140]
	frappe.db.set_value(POINT, point.name, values, update_modified=False)
	return {"point": point.name, "last_heartbeat": str(now)}


def is_connected(last_heartbeat, now=None):
	"""Còn kết nối nếu `last_heartbeat` không cũ hơn `heartbeat_timeout_min` phút (FR-M3-17)."""
	if not last_heartbeat:
		return False
	timeout = cint(rfid.setting("heartbeat_timeout_min")) or rfid.DEFAULTS["heartbeat_timeout_min"]
	return get_datetime(last_heartbeat) >= add_to_date(now or now_datetime(), minutes=-timeout)


def connections():
	"""Trạng thái kết nối của mọi điểm đọc cho danh sách / màn trạm."""
	timeout = cint(rfid.setting("heartbeat_timeout_min")) or rfid.DEFAULTS["heartbeat_timeout_min"]
	now = now_datetime()
	return {
		"timeout_min": timeout,
		"points": [
			{**row, "connected": is_connected(row.last_heartbeat, now)}
			for row in frappe.get_all(
				POINT,
				fields=["name", "point_name", "device_type", "status", "station", "last_heartbeat"],
				order_by="name asc",
			)
		],
	}


def simulator_enabled():
	return bool(frappe.conf.get("developer_mode") or frappe.conf.get(SIMULATOR_FLAG))


def extend_bootinfo(bootinfo):
	"""`frappe.boot.tc_rfid_simulator`: form điểm đọc hiện nút Giả lập khi bật (developer_mode hoặc site_config)."""
	bootinfo.tc_rfid_simulator = simulator_enabled()


def simulate(point_code, count=10, purpose=None, department=None, linen_type=None, use_items=0):
	"""Giả lập đầu đọc (chỉ developer_mode hoặc `tc_rfid_simulator`, R10): gửi `count` EPC như điểm đọc thật.

	`use_items` = 1 thì đọc EPC của món đã gán thẻ (lọc theo `linen_type` nếu có), ngược lại sinh EPC mới."""
	if not simulator_enabled():
		raise frappe.PermissionError(_("The RFID reader simulator is turned off on this site."))
	require_manager()
	point = frappe.db.get_value(
		POINT, point_code, ["name", "status", "station", "default_purpose", "min_rssi"], as_dict=True
	)
	if not point:
		frappe.throw(_("Read point {0} does not exist.").format(point_code or "-"))
	count = max(1, min(cint(count) or 10, rfid.MAX_READS))
	if cint(use_items):
		filters = {"status": ["!=", rfid.RETIRED]}
		if linen_type:
			filters["linen_type"] = linen_type
		codes = frappe.get_all(rfid.ITEM, filters=filters, pluck="epc", limit=count, order_by="modified desc")
	else:
		prefix = frappe.generate_hash(length=8).upper()
		codes = [f"{prefix}{index:016X}" for index in range(1, count + 1)]
	session_ref = f"SIM-{point.name}-{frappe.generate_hash(length=8).upper()}"
	return ingest(point, session_ref, codes, purpose, department, linen_type)
