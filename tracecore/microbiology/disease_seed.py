"""Danh mục bệnh truyền nhiễm khởi tạo (A-176 a; FR-M14-10.1, NFR-MAINT-04).

Nạp **một lần** (patch ``a176_ksnk_seed`` và ``after_install``), chỉ khi ``Communicable Disease`` còn trống và chưa
từng có bệnh bị xóa (A-165: R10 đã xóa thì không chèn lại). Danh sách ở ``communicable_diseases.json`` (dữ liệu, tên
bệnh tiếng Việt không qua ``_()``) theo Điều 3 khoản 1 Luật Phòng, chống bệnh truyền nhiễm 2007; COVID-19 nhóm B theo
Quyết định 3896/QĐ-BYT năm 2023. Mọi dòng ``disabled=1``: bản nháp để R01 rà, sửa và bật cho bệnh phải khai báo tại viện.

Mã bệnh: ``<nhóm>-<TÊN NGẮN TIẾNG ANH>``, chữ hoa không dấu, không khoảng trắng (vd ``A-CHOLERA``).
Không đưa vào: "bệnh mới phát sinh chưa rõ tác nhân" (nhóm A, không phải một bệnh cụ thể) và các bệnh do văn bản sau
Luật bổ sung hoặc không chắc nhóm (MERS-CoV, cúm A-H7N9, đậu mùa khỉ, sốt do Rickettsia, sốt xuất huyết do Hanta).
"""

import json
import os

import frappe

DOCTYPE = "Communicable Disease"
DATA = os.path.join(os.path.dirname(__file__), "communicable_diseases.json")


def rows():
	"""Bệnh khởi tạo: ``disease_code``, ``disease_name``, ``disease_group``, ``legal_ref``."""
	with open(DATA, encoding="utf-8") as handle:
		return json.load(handle)


def was_deleted(doctype, name=None):
	"""Đã từng có bản ghi bị xóa (A-165: Deleted Document của Frappe hoặc Audit Log ``Delete``)."""
	deleted = {"deleted_doctype": doctype}
	audit = {"ref_doctype": doctype, "action": "Delete"}
	if name:
		deleted["deleted_name"] = name
		audit["ref_name"] = name
	return bool(frappe.db.exists("Deleted Document", deleted) or frappe.db.exists("Audit Log", audit))


def ensure_diseases():
	"""Nạp danh mục nháp khi bảng còn trống; trả mã đã tạo (không tạo gì thì ``[]``)."""
	if not frappe.db.table_exists(DOCTYPE) or frappe.db.count(DOCTYPE) or was_deleted(DOCTYPE):
		return []
	created = []
	for row in rows():
		doc = frappe.get_doc({"doctype": DOCTYPE, **row, "disabled": 1})
		created.append(doc.insert(ignore_permissions=True).name)
	return created
