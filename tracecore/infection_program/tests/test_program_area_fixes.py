"""Sửa lỗi khu KSNK toàn viện (test thủ công 03/12/2026, ``ksnk_reports/program.md``).

- Lỗi 9: R01 duyệt bộ tiêu chí cơ cấu Nháp ngay trong khu (AC-094-01, FR-M11-01.8; UC-40 A5) qua RPC
  ``tracecore.v1.ksnk_structure.approve_profile``; ghi Audit Log.
- Lỗi 3: nút "Lập bản sửa đổi" chỉ hiện khi người gọi được sửa đổi đúng bản kế hoạch đó (quyền theo bản ghi).
- Lỗi nhẹ: nhóm biện pháp của dự án cải tiến có nhãn đã dịch.
"""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, today

from tracecore.infection_program import improvement, structure_seed
from tracecore.infection_program.tests import ic_fixtures as fx
from tracecore.tests import factories
from tracecore.tests.utils import IsolatedTestCase, bru
from tracecore.v1 import ksnk_plan, ksnk_structure

PROFILE = "IC Structure Profile"


def _draft():
	doc = structure_seed.default_profile()
	doc.update({"profile_name": "Test", "effective_from": add_days(today(), -1)})
	return frappe.get_doc(doc).insert(ignore_permissions=True)


class TestStructureProfileApproval(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.db.sql(
			"update `tabIC Structure Profile` set status = 'Superseded' where status != 'Superseded'"
		)

	def test_status_offers_the_draft_to_r01(self):
		draft = _draft()
		frappe.set_user(factories.make_user("ksnk-prog-r01@example.com", ["TC R01"]))
		data = ksnk_structure.status()
		self.assertEqual(data["draft_profile"], draft.name)
		self.assertTrue(data["can_approve_profile"])

	def test_status_does_not_offer_approval_to_r13(self):
		_draft()
		frappe.set_user(factories.make_user("ksnk-prog-r13@example.com", ["TC R13"]))
		self.assertFalse(ksnk_structure.status()["can_approve_profile"])

	@bru("BRU-ICP-001")
	def test_r01_approves_in_the_area_and_audit_log_is_written(self):
		draft = _draft()
		frappe.set_user(factories.make_user("ksnk-prog-r01@example.com", ["TC R01"]))
		out = ksnk_structure.approve_profile(draft.name)
		frappe.set_user("Administrator")
		self.assertTrue(out["ok"])
		self.assertEqual(frappe.db.get_value(PROFILE, draft.name, "status"), "Approved")
		self.assertIsNone(out["status"]["profile_notice"])
		self.assertEqual(out["status"]["profile"]["name"], draft.name)
		self.assertTrue(
			frappe.db.exists(
				"Audit Log", {"ref_doctype": PROFILE, "ref_name": draft.name, "reason": "Approved"}
			)
		)

	def test_approving_twice_returns_an_inline_error(self):
		draft = _draft()
		frappe.set_user(factories.make_user("ksnk-prog-r01@example.com", ["TC R01"]))
		ksnk_structure.approve_profile(draft.name)
		out = ksnk_structure.approve_profile(draft.name)
		self.assertFalse(out["ok"])
		self.assertTrue(out["error"]["reason"])

	def test_r13_cannot_approve(self):
		draft = _draft()
		frappe.set_user(factories.make_user("ksnk-prog-r13@example.com", ["TC R13"]))
		with self.assertRaises(frappe.PermissionError):
			ksnk_structure.approve_profile(draft.name)


class TestPlanAmendButton(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.year = 2091
		fx.clear_plans(self.year)
		doc = fx.plan(
			self.year,
			activities=[
				{"activity": "A", "responsible": fx.employee("Prog Lead"), "due_date": f"{self.year}-06-30"}
			],
		)
		fx.approve(doc, fx.user("R13"))
		self.plan = doc.name

	def test_can_amend_checks_the_plan_itself(self):
		frappe.set_user(fx.user("R01"))
		real = frappe.has_permission

		def by_record(doctype, ptype="read", doc=None, *args, **kwargs):
			if doctype == ksnk_plan.PLAN and ptype in ("amend", "write") and doc is not None:
				return False  # User Permission chặn đúng bản ghi này
			return real(doctype, ptype, doc, *args, **kwargs)

		with patch.object(ksnk_plan.frappe, "has_permission", side_effect=by_record):
			data = ksnk_plan.status(self.year)
		self.assertEqual(data["plan"]["name"], self.plan)
		self.assertFalse(data["can_amend"])
		self.assertFalse(data["can_write_plan"])

	def test_can_amend_for_r01_with_access(self):
		frappe.set_user(fx.user("R01"))
		self.assertTrue(ksnk_plan.status(self.year)["can_amend"])

	def test_open_conclusion_uses_the_form_status_label(self):  # lỗi nhẹ: màn "Đang làm", form "Mở"
		lead = fx.employee("Prog Lead")
		fx.meeting(
			[("Far item", lead, add_days(today(), 60)), ("Late item", lead, add_days(today(), -1))],
			meeting_date=today(),
			submit=True,
		)
		frappe.set_user(fx.user("R01"))
		rows = ksnk_plan.status(self.year)["meeting"]["resolutions"]
		labels = {row["content"]: row["status_label"] for row in rows}
		self.assertEqual(labels["Far item"], frappe._("Open"))
		self.assertEqual(labels["Late item"], frappe._("Overdue", context="IC Plan"))


class TestImprovementLabels(IsolatedTestCase):
	def test_measure_group_has_a_translated_label(self):
		frappe.get_doc(
			{
				"doctype": improvement.DOCTYPE,
				"title": "Prog fix project",
				"project_type": "Quality Improvement",
				"measure_group": "Hand Hygiene",
				"status": "Do (D)",
				"start_date": "2090-02-01",
			}
		).insert(ignore_permissions=True)
		frappe.local.lang = "vi"
		self.addCleanup(setattr, frappe.local, "lang", "en")
		row = next(row for row in improvement.rows(2090)["projects"] if row.title == "Prog fix project")
		self.assertEqual(row["measure_group_label"], "Vệ sinh tay")
