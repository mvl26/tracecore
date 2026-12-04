"""Dữ liệu khởi tạo khu KSNK của A-176 (a)(b), nạp một lần: patch ``a176_ksnk_seed`` và ``after_install``.

(a) danh mục bệnh truyền nhiễm nháp (``microbiology.disease_seed``);
(b) mỗi loại import của khu KSNK đã đăng ký qua hook ``tracecore_import_kinds`` một ``Import Mapping Profile`` tên
"Mẫu - <loại>" với tên cột nguồn chuẩn (FR-M9-28, FR-M14-01, FR-M12-12), đọc từ ``ksnk_import_profiles.json`` (dữ liệu:
tên hồ sơ, tên cột nguồn, mô tả). WHONET dùng tên cột xuất chuẩn (``SPEC_NUM``, ``SPEC_DATE``, ``ORGANISM``, ``WARD``,
``PATIENT_ID``…), mỗi cột kháng sinh dạng rộng ``<MÃ>_<phương pháp><hàm lượng>`` → đích ``ab:<MÃ>``. Hồ sơ chỉ là mẫu
khởi đầu chờ file thật của bệnh viện (OQ-V12-05): đã có thì không ghi đè, đã bị xóa (A-165) thì không tạo lại.
Ở gói ``setup`` (không thuộc module M1-M17) như ``setup/install.py``; chỉ biết mã loại import.
"""

import json
import os

import frappe

from tracecore.core import importer
from tracecore.microbiology.disease_seed import ensure_diseases, was_deleted

DOCTYPE = "Import Mapping Profile"
DATA = os.path.join(os.path.dirname(__file__), "ksnk_import_profiles.json")


def profiles():
	"""Mã loại import → spec hồ sơ mẫu (``profile_name``, định dạng file, ``description``, ``columns`` [nguồn, đích])."""
	with open(DATA, encoding="utf-8") as handle:
		return json.load(handle)


def profile_names():
	"""Loại import của khu KSNK đã đăng ký → tên hồ sơ mẫu."""
	registered = importer.kinds()
	return {key: spec["profile_name"] for key, spec in profiles().items() if key in registered}


def ensure_import_profiles():
	"""Tạo hồ sơ mẫu còn thiếu; trả tên đã tạo (đã có / đã xóa thì bỏ qua)."""
	if not frappe.db.table_exists(DOCTYPE):
		return []
	specs = profiles()
	created = []
	for key, name in profile_names().items():
		if frappe.db.exists(DOCTYPE, name) or was_deleted(DOCTYPE, name):
			continue
		spec = specs[key]
		doc = frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"profile_name": name,
				"import_kind": key,
				"description": spec["description"],
				"file_format": spec["file_format"],
				"encoding": spec.get("encoding") or "UTF-8",
				"delimiter": spec.get("delimiter") or ",",
				"date_format": spec["date_format"],
				"columns": [
					{"source_column": source, "target_field": target} for source, target in spec["columns"]
				],
			}
		)
		created.append(doc.insert(ignore_permissions=True).name)
	return created


def ensure_seed():
	"""Patch ``a176_ksnk_seed`` và ``after_install``."""
	ensure_diseases()
	ensure_import_profiles()
