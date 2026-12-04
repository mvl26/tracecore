"""Sửa lỗi khu Vi sinh - Cách ly trên trang home (báo cáo test R01 ngày 03/12/2026, micro.md L2-L13).

- L4: khoa lâm sàng có khoa con (is_group) vẫn chọn được trong lệnh cách ly, khai báo, ổ dịch.
- L3/L10: danh mục bệnh truyền nhiễm mở được trong khu; lệnh cách ly, chủng phân lập chỉ xem trong khu (ghi qua màn).
- L2: màn nhập file nhận danh sách cột của loại import để hướng dẫn tạo hồ sơ ánh xạ.
- L6/L13: tên kháng sinh lấy từ danh mục quy tắc đa kháng khi file chỉ có mã WHONET.
- L7: nhãn cảnh báo cụm ca NKBV dịch theo ngôn ngữ người xem.
- L12: hạn hành động kiểm soát không trước ngày bắt đầu ổ dịch; ca khởi phát trước ngày bắt đầu được nhắc.
- L13: gợi ý người phụ trách hành động kiểm soát.
"""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, today

from tracecore.core.errors import BlockedError
from tracecore.microbiology import clusters, isolation, outbreaks, resistance
from tracecore.microbiology.tests import factories as mf
from tracecore.microbiology.tests import outbreak_fixtures as of
from tracecore.tests.factories import make_user
from tracecore.tests.utils import IsolatedTestCase
from tracecore.ui import ksnk_forms
from tracecore.v1 import micro
from tracecore.v1 import outbreak as outbreak_rpc

VAP = "Ventilator-associated Pneumonia"


class MicroZoneCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")


class TestClinicalGroupDepartment(MicroZoneCase):
	def test_clinical_department_with_sub_units_is_listed(self):  # L4
		icu = of.make_clinical("MZ Hồi sức tích cực")
		frappe.db.set_value("Department", icu, "is_group", 1)
		names = [row.name for row in isolation.clinical_departments()]
		self.assertIn(icu, names)
		self.assertIn(icu, [row["name"] for row in outbreak_rpc._departments()])

	def test_non_clinical_department_still_hidden(self):
		office = of.make_clinical("MZ Phòng hành chính", clinical=0)
		self.assertNotIn(office, [row.name for row in isolation.clinical_departments()])


class TestZoneForms(MicroZoneCase):
	def test_communicable_disease_list_opens_in_area(self):  # L3
		self.assertEqual(ksnk_forms.doctype_of("communicable-disease"), "Communicable Disease")
		self.assertTrue(ksnk_forms.writable("Communicable Disease"))

	def test_service_recorded_doctypes_are_view_only(self):  # L10
		# lệnh cách ly lập/kết thúc qua màn Cách ly, chủng ghi qua nhập file/nhập tay: form khu chỉ xem, không nút Lưu
		self.assertEqual(ksnk_forms.doctype_of("isolation-order"), "Isolation Order")
		self.assertFalse(ksnk_forms.writable("Isolation Order"))
		self.assertFalse(ksnk_forms.writable("Microbiology Isolate"))


class TestImportGuide(MicroZoneCase):
	def test_overview_lists_import_columns_for_importer(self):  # L2
		r11 = make_user("mz-r11@example.com", ["TC R11"])
		frappe.set_user(r11)
		data = micro.overview()
		self.assertTrue(data["can_import"])
		fields = {row["field"]: row for row in data["import_columns"]}
		for field in ("lab_sample_id", "organism", "patient_code", "department", "collected_on"):
			self.assertTrue(fields[field]["required"], field)
		self.assertFalse(fields["antibiotic"]["required"])
		self.assertTrue(data["import_guide"])
		self.assertIn("import_kind=microbiology", data["profile_form"])

	def test_reader_gets_no_import_columns(self):
		r01 = make_user("mz-r01@example.com", ["TC R01"])
		frappe.set_user(r01)
		data = micro.overview()
		self.assertFalse(data["can_import"])
		self.assertEqual(data["import_columns"], [])


class TestAntibioticNames(MicroZoneCase):
	def test_name_from_rule_catalog_when_file_has_code_only(self):  # L6, L13
		mf.make_organism("kpn")
		rule = mf.make_rule(code="T-MZ-CRE", submit=False)
		rule.criteria[0].antibiotic_name = "Meropenem"
		rule.save()
		mf.new_isolate(results=(("MEM", "R"), ("AMK", "S")), lab="MZ-001", collected_on="2026-08-10")
		rows = {row["antibiotic"]: row for row in resistance.compute(2026, 3, organism="kpn")}
		self.assertEqual(rows["MEM"]["antibiotic_name"], "Meropenem")
		# mã không có trong danh mục nào: để trống, màn hiện mã
		self.assertFalse(rows["AMK"]["antibiotic_name"])


class TestClusterLabel(MicroZoneCase):
	def test_hai_label_translated_for_viewer(self):  # L7
		frappe.db.delete(clusters.ALERT_DOCTYPE)
		frappe.db.delete(clusters.RULE_DOCTYPE)
		icu = of.make_clinical("MZ Hồi sức cụm")
		frappe.db.delete("HAI Case", {"department": icu})
		of.make_rule(infection_site=VAP, window_days=14, min_cases=3)
		for onset, code in (
			("2026-10-22", "BN-MZ-0001"),
			("2026-10-24", "BN-MZ-0002"),
			("2026-10-30", "BN-MZ-0003"),
		):
			of.make_case(icu, onset, code)
		with patch("tracecore.core.notification.emit"):
			clusters.run_daily("2026-11-03")
		lang = frappe.local.lang
		self.addCleanup(setattr, frappe.local, "lang", lang)
		frappe.local.lang = "vi"
		label = clusters.open_alerts()[0]["key_label"]
		self.assertEqual(label, frappe._(VAP))
		self.assertNotEqual(label, VAP)


class TestOutbreakDates(MicroZoneCase):
	def setUp(self):
		super().setUp()
		self.icu = of.make_clinical("MZ OD Hồi sức")
		self.r01 = make_user("mz-od-r01@example.com", ["TC R01"])
		self.r11 = make_user("mz-od-r11@example.com", ["TC R11"])
		frappe.set_user(self.r01)
		self.doc = outbreaks.open_outbreak(
			{
				"title": "Cụm thử",
				"organism_or_disease": "CRE",
				"department": self.icu,
				"start_date": add_days(today(), -2),
			}
		)

	def test_action_due_before_start_is_blocked(self):  # L12
		with self.assertRaises(BlockedError) as caught:
			outbreaks.add_action(self.doc.name, "Cách ly", self.r11, add_days(today(), -10))
		self.assertEqual(caught.exception.block.code, "OUTBREAK_DATE_INVALID")

	def test_early_onset_cases_are_counted(self):  # L12
		outbreaks.add_case(
			self.doc.name, "Manual", patient_code="BN-MZ-9001", onset_date=add_days(today(), -20)
		)
		outbreaks.add_case(self.doc.name, "Manual", patient_code="BN-MZ-9002", onset_date=today())
		self.assertEqual(outbreaks.detail(self.doc.name)["early_cases"], 1)

	def test_overview_suggests_responsible_staff(self):  # L13
		data = outbreak_rpc.overview()
		self.assertIn(self.r11, [row["name"] for row in data["staff"]])
