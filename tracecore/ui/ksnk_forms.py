"""DocType có form riêng trong khu KSNK trên trang home (FEAT-122, A-174; FR-M9-48.5).

Mỗi chỗ trước đây mở form / danh sách Desk (``/app/<slug>``) của năm khu nay mở form riêng ngay trong khu. Chỉ DocType
khai ở đây mới được RPC form chung ``tracecore.v1.ksnk_form.*`` đọc và ghi; quyền vẫn là DocPerm thật của Frappe.
``write: False`` là form chỉ xem trong khu (phiếu giám sát ghi qua trạm AUDIT, thông báo của hệ thống).
"""

import frappe

FORMS = {
	# KSNK toàn viện (M11)
	"IC Program Settings": {"write": True},
	"IC Committee": {"write": True},
	"IC Committee Meeting": {"write": True},
	"IC Annual Plan": {"write": True},
	"IC Structure Profile": {"write": True},
	"IC Network Member": {"write": True},
	"IC Procedure Document": {"write": True},
	"IC Improvement Project": {"write": True},
	"Trainee Induction": {"write": True},
	"Training Event": {"write": True},
	# Giám sát tuân thủ (M12): phiếu ghi bằng phiên thẻ trạm AUDIT (FR-M9-48.3), ở đây chỉ xem
	"Audit Session": {"write": False},
	"Audit Template": {"write": True},
	# Giám sát NKBV (M13)
	"HAI Case": {"write": True},
	"HAI Case Definition": {"write": True},
	"Surgical Surveillance": {"write": True},
	"Ward Daily Census": {"write": True},
	"Device Episode": {"write": True},
	# Vi sinh - Cách ly - Ổ dịch (M14)
	"Microbiology Isolate": {"write": True},
	"MDRO Rule": {"write": True},
	"Cluster Alert Rule": {"write": True},
	"Isolation Order": {"write": True},
	"Isolation Room": {"write": True},
	"Outbreak Investigation": {"write": True},
	"Incident CAPA": {"write": True},
	"Import Mapping Profile": {"write": True},
	"Notification Log": {"write": False, "slug": "notifications"},
	# Môi trường - Nghề nghiệp - ATTP (M15-M17)
	"Environmental Sample": {"write": True},
	"Environmental Limit": {"write": True},
	"Environment Zone": {"write": True},
	"Environment Risk Level": {"write": True},
	"Sampling Plan": {"write": True},
	"Wastewater Permit": {"write": True},
	"Wastewater Monitoring": {"write": True},
	"Occupational Exposure": {"write": True},
	"Staff Immunization": {"write": True},
	"Foodborne Event": {"write": True},
	"Food Handler Health Check": {"write": True},
	"IC Education Session": {"write": True},
}


def slug_of(doctype):
	"""Đoạn địa chỉ Desk của DocType (``HAI Case`` → ``hai-case``)."""
	spec = FORMS.get(doctype) or {}
	return spec.get("slug") or frappe.scrub(doctype).replace("_", "-")


def doctype_of(value):
	"""DocType đã khai theo tên hoặc đoạn địa chỉ Desk; không khai thì None."""
	value = (value or "").strip()
	if not value:
		return None
	if value in FORMS:
		return value
	return next((doctype for doctype in FORMS if slug_of(doctype) == value), None)


def writable(doctype):
	return bool((FORMS.get(doctype) or {}).get("write"))
