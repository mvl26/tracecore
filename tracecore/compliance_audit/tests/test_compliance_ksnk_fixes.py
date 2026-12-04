"""Sửa lỗi khu Giám sát tuân thủ sau đợt test tay 03/12/2026 (FR-M12-05, FR-M12-11, FR-M12-14; BRU-AUD-002).

- tỷ lệ đạt theo phiếu không trộn cơ hội vệ sinh tay (đơn vị đo khác nhau);
- điểm trung bình không có nghĩa với mẫu "Tất cả hoặc không" → trống, không 0;
- số phiếu chờ quyết định NC trên "Hôm nay" bằng danh sách ở Báo cáo (cùng phạm vi quyền);
- lỗi quyền của thao tác ghi luôn có lý do; thông báo đúng khi chưa chọn mẫu / chưa nhập mã mẫu;
- câu kiểu Lựa chọn phải có các lựa chọn; xuất Excel ngay trong khu; số lượng hóa chất nhận dấu phẩy thập phân.
"""

import io
import json

import frappe
from frappe.utils import today

from tracecore.compliance_audit import board, compliance, nc
from tracecore.compliance_audit.tests import chemical_factories as cf
from tracecore.compliance_audit.tests.factories import (
	R01,
	R11,
	R13,
	answers,
	make_dept_user,
	make_observer,
	make_template,
	make_vst_template,
	opportunity,
	template_values,
)
from tracecore.tests import factories
from tracecore.tests.utils import IsolatedTestCase, bru
from tracecore.v1 import audit as audit_api
from tracecore.v1 import ic_chemical

ALL_PASS = dict.fromkeys(("PNC-01", "PNC-02", "PNC-03", "PNC-04", "PNC-05"), "Pass")
test_ignore = ["Item", "Batch", "Supplier", "Incident CAPA", "Department", "User", "Employee"]


def period():
	return {"from_date": today()[:8] + "01", "to_date": today()}


class ComplianceFixCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.dept = factories.make_department("Compliance Fix Ward A")
		self.dept_b = factories.make_department("Compliance Fix Ward B")
		self.observer = make_observer(first_name="Compliance Fix Observer")

	def post(self, template, department=None, rows=None, opportunities=None):
		doc = frappe.get_doc(
			{
				"doctype": "Audit Session",
				"audit_template": template,
				"department": department or self.dept,
				"observer": self.observer,
				"answers": answers(**(rows or {})) if rows is not None else [],
				"opportunities": opportunities or [],
			}
		)
		for row in doc.answers:
			row.note = "x" if row.answer == "Fail" else None
		doc.insert()
		doc.submit()
		return doc


class TestPassRateDoesNotMixOpportunities(ComplianceFixCase):
	@bru("BRU-AUD-002")
	def test_hospital_pass_rate_counts_audits_only(self):
		ppe = make_template("T-CFX-PPE")
		vst = make_vst_template("T-CFX-VST")
		self.post(ppe.name, rows=ALL_PASS)
		self.post(ppe.name, rows={**ALL_PASS, "PNC-01": "Fail"})
		for _ in range(2):
			self.post(
				vst.name,
				opportunities=[opportunity(), opportunity(action="Missed")],
			)
		data = board.compliance_board(period())
		cards = data["cards"]
		self.assertEqual(cards["posted"], 4)
		self.assertEqual((cards["passed"], cards["scored"]), (1, 2))
		self.assertEqual(cards["pass_rate"], 50.0)
		units = {row["template_code"]: row["unit"] for row in data["rows"]}
		self.assertEqual(units["T-CFX-PPE"], "audit")
		self.assertEqual(units["T-CFX-VST"], "opportunity")
		self.assertEqual(data["hand_hygiene"]["total"], 4)

	def test_average_score_is_empty_for_all_or_none_templates(self):
		bundle = make_template("T-CFX-AON", scoring="All or None")
		self.post(bundle.name, rows=ALL_PASS)
		self.post(bundle.name, rows={**ALL_PASS, "PNC-03": "Fail"})
		row = compliance.aggregate({**period(), "template_code": "T-CFX-AON"})[0]
		self.assertEqual((row.passed, row.scored), (1, 2))
		self.assertIsNone(row.avg_score)

	def test_report_has_counting_unit_column(self):
		from tracecore.compliance_audit.report.compliance_by_department import compliance_by_department

		self.post(make_template("T-CFX-REP").name, rows=ALL_PASS)
		columns, data = compliance_by_department.execute({**period(), "template_code": "T-CFX-REP"})
		self.assertIn("unit_label", [column["fieldname"] for column in columns])
		self.assertTrue(data[0]["unit_label"])


class TestNcCountMatchesList(ComplianceFixCase):
	def test_badge_counts_only_audits_the_user_can_see(self):
		tpl = make_template("T-CFX-NC")
		self.post(tpl.name, department=self.dept, rows={**ALL_PASS, "PNC-01": "Fail"})
		self.post(tpl.name, department=self.dept_b, rows={**ALL_PASS, "PNC-01": "Fail"})
		user = make_dept_user("cfx-nc-r11@example.com", R11, self.dept)
		frappe.set_user(user)
		mine = [row for row in nc.pending() if row["template_code"] == "T-CFX-NC"]
		self.assertEqual(len(mine), 1)
		self.assertEqual(nc.badges(user)[nc.BADGE_SLUG], len(nc.pending()))


class TestInlineErrors(ComplianceFixCase):
	def test_permission_error_has_a_reason(self):
		tpl = make_template("T-CFX-PERM")
		frappe.set_user(factories.make_user("cfx-r13@example.com", [R13]))
		res = board.save_schedule(
			{
				"audit_template": tpl.name,
				"frequency": "Monthly",
				"target_count": 1,
				"departments": [{"department": self.dept}],
			}
		)
		self.assertIs(res["ok"], False)
		self.assertTrue(res["error"]["reason"].strip())

	def test_r01_creates_and_edits_schedule(self):
		tpl = make_template("T-CFX-R01")
		frappe.set_user(factories.make_user("cfx-r01@example.com", [R01]))
		values = {
			"audit_template": tpl.name,
			"frequency": "Weekly",
			"target_count": 4,
			"assignee": self.observer,
			"departments": [{"department": self.dept}, {"department": self.dept_b}],
		}
		res = board.save_schedule(values)
		self.assertTrue(res["ok"], res)
		self.assertTrue(board.save_schedule({**values, "name": res["name"], "target_count": 5})["ok"])

	def test_schedule_without_template_says_so(self):
		res = board.save_schedule(
			{"frequency": "Monthly", "target_count": 1, "departments": [{"department": self.dept}]}
		)
		self.assertIs(res["ok"], False)
		self.assertIn("No audit template chosen", res["error"]["reason"])

	def test_template_without_code_says_so(self):
		values = template_values("")
		values.pop("doctype")
		res = board.save_template(values)
		self.assertIs(res["ok"], False)
		self.assertIn("Template code is required", res["error"]["reason"])

	def test_choice_question_needs_choices(self):
		values = template_values("T-CFX-CHO")
		values.pop("doctype")
		values["items"].append(
			{"item_code": "CHO-1", "question": "Which?", "answer_type": "Choice", "weight": 0}
		)
		res = board.save_template(values)
		self.assertIs(res["ok"], False)
		self.assertIn("choices", res["error"]["reason"])
		values["items"][-1]["options"] = "A\nB"
		self.assertTrue(board.save_template(values)["ok"])
		make_vst_template("T-CFX-VSTC")  # mẫu vệ sinh tay: mục thời điểm kiểu Lựa chọn không cần lựa chọn


class TestExportInArea(ComplianceFixCase):
	def tearDown(self):
		for key in ("type", "filename", "filecontent"):
			frappe.local.response.pop(key, None)
		super().tearDown()

	def read(self):
		from openpyxl import load_workbook

		self.assertEqual(frappe.local.response["type"], "binary")
		self.assertTrue(frappe.local.response["filename"].endswith(".xlsx"))
		sheet = load_workbook(io.BytesIO(frappe.local.response["filecontent"])).active
		return [[cell.value for cell in row] for row in sheet.iter_rows()]

	def test_compliance_export_is_an_xlsx_file(self):
		self.post(make_template("T-CFX-XLS").name, rows=ALL_PASS)
		frappe.set_user(factories.make_user("cfx-xls-r01@example.com", [R01]))
		audit_api.export_compliance(template_code="T-CFX-XLS", **period())
		rows = self.read()
		self.assertEqual(len(rows), 2)
		self.assertIn(self.dept, rows[1])

	def test_chemical_export_is_an_xlsx_file(self):
		item = cf.make_chemical("TC-HC-CFX", "Hand Rub")
		cf.record(item, self.dept, 3)
		frappe.set_user(factories.make_user("cfx-chem-r01@example.com", [R01]))
		ic_chemical.export_consumption()
		rows = self.read()
		self.assertGreaterEqual(len(rows), 2)

	def test_export_refused_without_report_role(self):
		frappe.set_user(factories.make_user("cfx-xls-none@example.com", ["TC R05"]))
		with self.assertRaises(frappe.PermissionError):
			audit_api.export_compliance(**period())


class TestChemicalDecimalComma(ComplianceFixCase):
	def test_quantity_accepts_vietnamese_decimal_comma(self):
		item = cf.make_chemical("TC-HC-CFX2", "Hand Rub")
		frappe.set_user(factories.make_user("cfx-chem-r09@example.com", ["TC R09"]))
		values = {"period": today()[:7], "department": self.dept, "item": item, "source_note": "Sổ khoa"}
		for raw, expected in (("8,5", 8.5), ("1.234,5", 1234.5), ("8.5", 8.5), (" 12 ", 12)):
			res = ic_chemical.manual_preview(json.dumps({**values, "qty": raw}))
			self.assertTrue(res["ok"], res)
			self.assertEqual(res["preview"]["qty"], expected, raw)
		bad = ic_chemical.manual_preview(json.dumps({**values, "qty": "8,5,1"}))
		self.assertIs(bad["ok"], False)


class TestImportProfileHint(ComplianceFixCase):
	def test_overview_says_who_can_create_a_mapping_profile(self):
		r11 = factories.make_user("cfx-imp-r11@example.com", [R11])
		r09 = factories.make_user("cfx-imp-r09@example.com", ["TC R09"])
		frappe.set_user(r11)
		self.assertTrue(ic_chemical.overview()["can_create_profile"])
		frappe.set_user(r09)
		self.assertFalse(ic_chemical.overview()["can_create_profile"])
