"""A-176 (a)(b): danh mục bệnh truyền nhiễm nháp và hồ sơ ánh xạ cột mẫu nạp một lần (FR-M14-10.1, FR-M9-28)."""

import csv
import io
import re
from io import BytesIO

import frappe
from frappe.tests.utils import FrappeTestCase
from openpyxl import Workbook

from tracecore.core import importer
from tracecore.microbiology import disease_seed, notifiable
from tracecore.setup import ksnk_seed

DISEASE = "Communicable Disease"
PROFILE = "Import Mapping Profile"
KSNK_KINDS = ("microbiology", "ward_census", "surgical_list", "ic_chemical")


def _clear_diseases():
	frappe.db.delete(DISEASE)
	frappe.db.delete("Deleted Document", {"deleted_doctype": DISEASE})
	frappe.db.delete("Audit Log", {"ref_doctype": DISEASE, "action": "Delete"})


def _clear_profiles():
	names = list(ksnk_seed.profile_names().values())
	frappe.db.delete("Import Mapping Profile Column", {"parent": ["in", names]})
	frappe.db.delete(PROFILE, {"name": ["in", names]})
	frappe.db.delete("Deleted Document", {"deleted_doctype": PROFILE, "deleted_name": ["in", names]})
	frappe.db.delete("Audit Log", {"ref_doctype": PROFILE, "action": "Delete", "ref_name": ["in", names]})


class TestA176DiseaseSeed(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		_clear_diseases()

	def test_seeds_groups_a_b_c_as_drafts_with_legal_ref(self):
		created = disease_seed.ensure_diseases()
		rows = frappe.get_all(
			DISEASE, fields=["name", "disease_name", "disease_group", "legal_ref", "disabled"]
		)
		self.assertEqual(len(rows), len(created))
		self.assertEqual({row.disease_group for row in rows}, {"A", "B", "C"})
		self.assertTrue(all(row.disabled == 1 for row in rows))
		self.assertTrue(all(row.legal_ref for row in rows))
		self.assertTrue(all(re.fullmatch(r"[ABC]-[A-Z0-9]+(-[A-Z0-9]+)*", row.name) for row in rows))
		self.assertTrue(all(row.name[0] == row.disease_group for row in rows))
		by_code = {row.name: row for row in rows}
		self.assertEqual(by_code["A-CHOLERA"].disease_group, "A")
		self.assertEqual(by_code["B-COVID19"].disease_group, "B")
		self.assertIn("3896/QĐ-BYT", by_code["B-COVID19"].legal_ref)
		self.assertIn("03/2007/QH12", by_code["A-CHOLERA"].legal_ref)
		self.assertGreaterEqual(len([row for row in rows if row.disease_group == "B"]), 25)

	def test_only_when_table_is_empty_and_never_twice(self):
		disease_seed.ensure_diseases()
		frappe.db.set_value(DISEASE, "A-CHOLERA", {"disabled": 0, "disease_name": "Tả (sửa tại viện)"})
		self.assertEqual(disease_seed.ensure_diseases(), [])
		self.assertEqual(frappe.db.get_value(DISEASE, "A-CHOLERA", "disease_name"), "Tả (sửa tại viện)")
		self.assertEqual(frappe.db.get_value(DISEASE, "A-CHOLERA", "disabled"), 0)

	def test_hospital_list_not_touched(self):
		frappe.get_doc(
			{
				"doctype": DISEASE,
				"disease_code": "X1",
				"disease_name": "Bệnh viện tự nhập",
				"disease_group": "B",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(disease_seed.ensure_diseases(), [])
		self.assertEqual(frappe.db.count(DISEASE), 1)

	def test_deleted_list_does_not_come_back(self):  # A-165: R10 đã xóa thì không chèn lại
		disease_seed.ensure_diseases()
		for name in frappe.get_all(DISEASE, pluck="name"):
			frappe.delete_doc(DISEASE, name, ignore_permissions=True, force=True)
		self.assertEqual(frappe.db.count(DISEASE), 0)
		self.assertEqual(disease_seed.ensure_diseases(), [])
		self.assertEqual(frappe.db.count(DISEASE), 0)

	def test_drafts_not_offered_but_counted(self):
		disease_seed.ensure_diseases()
		self.assertEqual(notifiable.diseases(), [])
		self.assertEqual(notifiable.draft_count(), frappe.db.count(DISEASE))
		frappe.db.set_value(DISEASE, "A-CHOLERA", "disabled", 0)
		self.assertEqual([row["name"] for row in notifiable.diseases()], ["A-CHOLERA"])
		self.assertEqual(notifiable.draft_count(), frappe.db.count(DISEASE) - 1)


class TestA176ProfileSeed(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		_clear_profiles()

	def test_one_sample_profile_per_registered_ksnk_kind(self):
		created = ksnk_seed.ensure_import_profiles()
		registered = importer.kinds()
		names = ksnk_seed.profile_names()
		self.assertEqual(set(names), {key for key in KSNK_KINDS if key in registered})
		self.assertEqual(sorted(created), sorted(names.values()))
		for key, name in names.items():
			self.assertTrue(name.startswith("Mẫu - "), name)
			doc = frappe.get_doc(PROFILE, name)
			self.assertEqual(doc.import_kind, key)
			self.assertIn("mẫu khởi đầu", doc.description)
			self.assertTrue(doc.columns)

	def test_whonet_profile_uses_standard_export_columns(self):
		ksnk_seed.ensure_import_profiles()
		doc = frappe.get_doc(PROFILE, ksnk_seed.profile_names()["microbiology"])
		mapping = {row.source_column: row.target_field for row in doc.columns}
		self.assertEqual(mapping["SPEC_NUM"], "lab_sample_id")
		self.assertEqual(mapping["SPEC_DATE"], "collected_on")
		self.assertEqual(mapping["ORGANISM"], "organism")
		self.assertEqual(mapping["PATIENT_ID"], "patient_code")
		self.assertEqual(mapping["WARD"], "department")
		self.assertEqual(mapping["MEM_ND10"], "ab:MEM")
		self.assertEqual(doc.file_format, "CSV")

	def test_not_overwritten_and_deleted_not_recreated(self):
		ksnk_seed.ensure_import_profiles()
		names = ksnk_seed.profile_names()
		frappe.db.set_value(PROFILE, names["microbiology"], "description", "Bản của bệnh viện")
		frappe.delete_doc(PROFILE, names["ward_census"], ignore_permissions=True, force=True)
		self.assertEqual(ksnk_seed.ensure_import_profiles(), [])
		self.assertEqual(
			frappe.db.get_value(PROFILE, names["microbiology"], "description"), "Bản của bệnh viện"
		)
		self.assertFalse(frappe.db.exists(PROFILE, names["ward_census"]))

	def test_sample_file_reads_without_mapping_errors(self):
		ksnk_seed.ensure_import_profiles()
		for key, name in ksnk_seed.profile_names().items():
			with self.subTest(kind=key):
				kind = importer.get_kind(key)
				profile = importer.load_profile(name, key)
				doc = frappe.get_doc(PROFILE, name)
				headers = [row.source_column for row in doc.columns]
				values = [_sample(kind, row.target_field) for row in doc.columns]
				content = _file(profile, headers, values)
				warnings = []
				rows, issues = importer.parse(kind, content, profile, warnings)
				self.assertEqual(issues, [])
				self.assertEqual(len(rows), 1)
				self.assertEqual(importer._required_issues(kind, rows[0], head=True), [])
				fields = {row.target_field for row in doc.columns if not row.target_field.startswith("ab:")}
				self.assertEqual(fields - set(rows[0].values), set())
				if key == "microbiology":
					self.assertIn("ab:MEM", rows[0].values["_extra"])

	def test_patch_and_install_call_the_seed(self):
		from tracecore.patches.v0_1 import a176_ksnk_seed
		from tracecore.setup import install

		_clear_diseases()
		a176_ksnk_seed.execute()
		self.assertTrue(frappe.db.exists(PROFILE, ksnk_seed.profile_names()["microbiology"]))
		self.assertTrue(frappe.db.count(DISEASE))
		self.assertIs(install.ensure_ksnk_seed, ksnk_seed.ensure_seed)


def _file(profile, headers, values):
	if profile.is_csv:
		buffer = io.StringIO()
		writer = csv.writer(buffer, delimiter=profile.delimiter)
		writer.writerow(headers)
		writer.writerow(values)
		return buffer.getvalue().encode("utf-8")
	book = Workbook()
	sheet = book.active
	sheet.append(headers)
	sheet.append(values)
	out = BytesIO()
	book.save(out)
	return out.getvalue()


def _sample(kind, target):
	"""Giá trị hợp lệ theo kiểu cột của loại import (ô kháng sinh dạng rộng WHONET: ``S``)."""
	if target.startswith("ab:"):
		return "S"
	column = next(column for column in kind.columns if column.field == target)
	if column.kind == "date":
		return "01/11/2026"
	if column.kind in ("int", "float"):
		return "2"
	if column.kind == "check":
		return "1"
	if column.kind == "select":
		return column.options[0]
	return "X1"


class TestA176DiseaseListInArea(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		_clear_diseases()
		disease_seed.ensure_diseases()

	def test_list_carries_draft_flag(self):
		from tracecore.v1 import ksnk_form

		self.assertEqual(ksnk_form.meta(DISEASE)["form"].get("draft_flag"), "disabled")
		rows = ksnk_form.list_rows(DISEASE)["rows"]
		self.assertTrue(rows)
		self.assertTrue(all(row.get("disabled") == 1 for row in rows))

	def test_outbreak_screen_counts_draft_diseases(self):
		from tracecore.v1 import outbreak

		self.assertEqual(outbreak._choices()["draft_diseases"], frappe.db.count(DISEASE))
