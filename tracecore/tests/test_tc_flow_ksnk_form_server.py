"""Sửa lỗi form chung khu KSNK (đợt test 03/12/2026): nhãn dịch theo DocType và ngữ cảnh KSNK, ẩn trường hệ thống,
cờ không âm, lý do lỗi đọc được, danh sách khoa cho ô chọn Khoa.
"""

from unittest.mock import patch

import frappe

from tracecore.tests import factories
from tracecore.tests.utils import IsolatedTestCase
from tracecore.ui import ksnk as ksnk_ui
from tracecore.v1 import ksnk as ksnk_api
from tracecore.v1 import ksnk_form


def _df(**values):
	base = {
		"fieldname": "x",
		"label": "",
		"fieldtype": "Data",
		"options": "",
		"permlevel": 0,
		"hidden": 0,
		"reqd": 0,
		"read_only": 0,
		"default": "",
		"description": "",
		"depends_on": "",
		"mandatory_depends_on": "",
		"read_only_depends_on": "",
		"allow_on_submit": 0,
		"in_list_view": 0,
		"non_negative": 0,
		"fetch_from": "",
	}
	base.update(values)
	return frappe._dict(base)


TABLE = {
	"Pass:KSNK": "Đạt",
	"Pass:Audit Session": "Đạt (phiếu)",
	"Pass": "Vượt qua",
	"Total Budget (VND):IC Annual Plan": "Tổng ngân sách (VND)",
	"Total Budget (VND)": "Total Budget (VND)",
	"Exposure:Occupational Exposure": "Sự việc phơi nhiễm",
}


class TestKsnkFormLabels(IsolatedTestCase):
	def test_label_uses_doctype_then_ksnk_then_plain_translation(self):
		with patch.object(ksnk_form, "get_all_translations", return_value=TABLE):
			self.assertEqual(ksnk_form._t("Pass", "Environmental Sample"), "Đạt")
			self.assertEqual(ksnk_form._t("Pass", "Audit Session"), "Đạt (phiếu)")
			self.assertEqual(ksnk_form._t("Total Budget (VND)", "IC Annual Plan"), "Tổng ngân sách (VND)")
			self.assertEqual(ksnk_form._t("Exposure", "Occupational Exposure"), "Sự việc phơi nhiễm")
			self.assertEqual(ksnk_form._t("", "IC Annual Plan"), "")

	def test_field_labels_sections_and_options_are_translated_with_context(self):
		with patch.object(ksnk_form, "get_all_translations", return_value=TABLE):
			row = ksnk_form._field(
				_df(fieldname="result", label="Pass", fieldtype="Select", options="\nPass\nFail"),
				[0],
				[0],
				"Environmental Sample",
			)
		self.assertEqual(row["label"], "Đạt")
		self.assertEqual(row["options"], ["Pass", "Fail"])
		self.assertEqual(row["option_labels"]["Pass"], "Đạt")

	def test_real_meta_translates_annual_plan_labels(self):
		frappe.local.lang = "vi"
		self.addCleanup(setattr, frappe.local, "lang", "en")
		fields = ksnk_form._fields(frappe.get_meta("IC Annual Plan"))
		labels = {row["fieldname"]: row["label"] for row in fields}
		budget = next(name for name, label in labels.items() if "budget" in name)
		self.assertNotIn("Budget", labels[budget])

	def test_amended_from_is_hidden(self):
		for doctype in ("IC Annual Plan", "HAI Case", "Environmental Sample"):
			names = [row["fieldname"] for row in ksnk_form._fields(frappe.get_meta(doctype))]
			self.assertNotIn("amended_from", names, doctype)

	def test_non_negative_and_fetch_from_reach_the_form(self):
		row = ksnk_form._field(
			_df(fieldname="qty", label="Qty", fieldtype="Float", non_negative=1, fetch_from="item.uom"),
			[0],
			[0],
			"IC Annual Plan",
		)
		self.assertTrue(row["non_negative"])
		self.assertEqual(row["fetch_from"], "item.uom")


class TestKsnkFormReason(IsolatedTestCase):
	def test_reason_reads_message_dicts_and_keeps_line_breaks(self):
		frappe.clear_messages()
		frappe.msgprint("Error: Value missing for IC Committee Meeting: Employee")
		frappe.msgprint("Không được phép trường Người chủ trì<br>Người dùng <strong>a@b</strong> thiếu quyền")
		text = ksnk_form._reason(frappe.MandatoryError("[IC Committee Meeting, X]: employee"))
		frappe.clear_messages()
		self.assertIn("Employee", text)
		self.assertNotIn("trìNgười", text)  # <br> không làm dính chữ
		self.assertIn("Người dùng a@b", text)
		self.assertNotIn("<", text)
		self.assertNotIn("[IC Committee Meeting", text)  # không lộ tên trường thô khi đã có nhãn

	def test_not_permitted_message_has_no_role_code(self):
		block = ksnk_form._not_permitted()
		self.assertNotIn("R10", block["error"]["action"])


class TestKsnkFormLinkTitles(IsolatedTestCase):
	def test_department_link_shows_department_name(self):
		department = factories.make_department("KSNK Title Ward")
		doc = frappe.new_doc("Device Episode")
		doc.department = department
		titles = ksnk_form._link_titles(doc, frappe.get_meta("Device Episode"))
		self.assertEqual(titles.get("department"), "KSNK Title Ward")

	def test_meta_carries_area_form_options(self):
		info = ksnk_form.meta("hai-case")
		self.assertEqual(info["form"]["submit_when"], "eval:doc.status!='Suspected'")
		self.assertIn("case_definition_code", info["form"]["choices"])


class TestKsnkDepartments(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.r01 = factories.make_user("ksnk-dept-r01@example.com", ["TC R01"])
		self.r03 = factories.make_user("ksnk-dept-r03@example.com", ["TC R03"])

	def _group_ward(self):
		leaf = factories.make_department("KSNK Dept Leaf Ward")
		company = frappe.db.get_value("Department", leaf, "company")
		group = frappe.get_doc(
			{
				"doctype": "Department",
				"department_name": "KSNK Dept Group ICU",
				"company": company,
				"tc_is_ward": 1,
				"tc_clinical": 1,
				"is_group": 1,
			}
		)
		group.flags.ignore_mandatory = not company
		group.insert(ignore_permissions=True)
		# bộ phận hành chính bị đánh dấu nhầm tc_is_ward (như "Accounts - M" trên dev) nhưng không lâm sàng
		office = frappe.get_doc(
			{
				"doctype": "Department",
				"department_name": "KSNK Dept Office",
				"company": company,
				"tc_is_ward": 1,
			}
		)
		office.flags.ignore_mandatory = not company
		office.insert(ignore_permissions=True)
		return leaf, group.name, office.name

	def test_clinical_list_keeps_group_ward_and_drops_non_clinical(self):
		leaf, group, office = self._group_ward()
		names = [row["name"] for row in ksnk_ui.clinical_departments()]
		self.assertIn(group, names)
		self.assertNotIn(office, names)
		self.assertNotIn(leaf, names)  # khoa chỉ có tc_is_ward, chưa đánh dấu lâm sàng

	def test_ward_with_rooms_is_listed_and_office_is_not(self):
		leaf, group, office = self._group_ward()
		names = [row["name"] for row in ksnk_ui._departments()]
		self.assertIn(leaf, names)
		self.assertIn(group, names)  # khoa có buồng/phòng con (is_group) vẫn là khoa

	def test_area_rpc_lists_departments_with_labels(self):
		leaf, group, office = self._group_ward()
		frappe.set_user(self.r01)
		result = ksnk_api.departments()
		self.assertTrue(result["ok"])
		rows = {row["name"]: row["label"] for row in result["departments"]}
		self.assertIn(group, rows)
		self.assertEqual(rows[group], "KSNK Dept Group ICU")
		self.assertNotIn(office, rows)

	def test_area_rpc_is_empty_without_infection_control_role(self):
		self._group_ward()
		frappe.set_user(self.r03)
		self.assertEqual(ksnk_api.departments()["departments"], [])
