"""Sửa lỗi khu Môi trường - nghề nghiệp (test 03/12/2026, báo cáo env B2, B3, B4): trạng thái hồ sơ sau xử trí, duyệt mẫu
theo dõi trong khu (R01, Nháp có phiên bản — NFR-MAINT-04), tiêm chủng không báo "Đủ mũi" khi chưa có yêu cầu đã duyệt."""

import json

import frappe
from frappe.utils import add_days, getdate, today

from tracecore.core.errors import BlockedError
from tracecore.occupational_safety import config, dashboard, exposure
from tracecore.occupational_safety.tests import os_fixtures as fx
from tracecore.tests import factories
from tracecore.tests.utils import IsolatedTestCase, bru
from tracecore.v1 import exposure as rpc


def _report(test, **values):
	data = {"employee": test.employee, "exposure_type": fx.SHARPS, "occurred_at": fx.hours_ago(1)}
	data.update(values)
	return exposure.create_report(data, channel="PDA")


class EnvCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.department = factories.make_department("PN Env Khoa")
		self.employee = fx.employee("PN Env Staff", self.department)
		self.r01 = factories.make_user("os-env-r01@example.com", roles=["TC R01"])
		self.r11 = factories.make_user("os-env-r11@example.com", roles=["TC R11"])
		fx.thresholds()
		fx.clear_templates()


class TestStatusAfterHandling(EnvCase):
	def test_handled_record_without_template_leaves_new(self):
		"""B2: đã ghi sơ cứu + dự phòng thì không còn "Mới — chờ xử trí" dù chưa có mẫu theo dõi."""
		doc = exposure.record_handling(_report(self).name, first_aid_done=1, prophylaxis="Not Indicated")
		self.assertEqual(doc.status, "Following Up")
		self.assertFalse(doc.followups)
		self.assertEqual(exposure.badges(self.r01), {exposure.SCREEN_SLUG: 0})

	@bru("BRU-OCC-004")
	def test_approving_template_schedules_records_waiting_for_it(self):
		"""B3: R01 duyệt mẫu sau khi đã xử trí → hồ sơ đang theo dõi nhận lịch theo dõi ngay."""
		name = exposure.record_handling(_report(self).name, first_aid_done=1, prophylaxis="Refused").name
		draft = fx.template(steps=(("Day 0 check", 0), ("6 weeks", 42)), approve=False)
		frappe.set_user(self.r01)
		config.approve_template(draft.name)
		frappe.set_user("Administrator")
		doc = frappe.get_doc(exposure.DOCTYPE, name)
		self.assertEqual([row.step for row in doc.followups], ["Day 0 check", "6 weeks"])
		self.assertEqual(doc.followup_template, draft.name)
		base = getdate(doc.occurred_at)
		self.assertEqual(getdate(doc.followups[1].due_date), add_days(base, 42))

	def test_unhandled_new_record_is_not_scheduled_by_approval(self):
		name = _report(self).name
		fx.template()
		doc = frappe.get_doc(exposure.DOCTYPE, name)
		self.assertEqual((doc.status, len(doc.followups)), ("New", 0))


class TestTemplateScreen(EnvCase):
	def test_templates_lists_every_exposure_type_with_versions_and_steps(self):
		fx.template(steps=(("A", 0),))
		draft = fx.template(steps=(("A", 0), ("B", 30)), approve=False)
		frappe.set_user(self.r01)
		data = rpc.followup_templates()
		self.assertTrue(data["can_approve"])
		by_type = {row["exposure_type"]: row for row in data["types"]}
		self.assertEqual(set(by_type), set(config.EXPOSURE_TYPES))
		sharps = by_type[fx.SHARPS]
		self.assertEqual(sharps["approved"]["steps"], [{"step": "A", "days_after": 0}])
		self.assertEqual(sharps["draft"]["name"], draft.name)
		self.assertEqual(len(sharps["draft"]["steps"]), 2)

	@bru("BRU-OCC-004")
	def test_r01_saves_draft_steps_then_approves(self):
		frappe.set_user(self.r01)
		out = rpc.new_template_version(fx.SPLASH)
		self.assertTrue(out["ok"])
		steps = [{"step": "  Lấy máu ban đầu ", "days_after": 0}, {"step": "Sau 6 tuần", "days_after": 42}]
		saved = rpc.save_template(out["name"], json.dumps(steps))
		self.assertTrue(saved["ok"], saved)
		self.assertEqual(
			[(r.step, r.days_after) for r in frappe.get_doc(config.TEMPLATE, out["name"]).steps],
			[("Lấy máu ban đầu", 0), ("Sau 6 tuần", 42)],
		)
		approved = rpc.approve_template(out["name"])
		self.assertTrue(approved["ok"], approved)
		self.assertEqual(frappe.db.get_value(config.TEMPLATE, out["name"], "status"), "Approved")

	def test_new_version_copies_approved_steps_and_reuses_open_draft(self):
		approved = fx.template(steps=(("A", 0), ("B", 7)))
		frappe.set_user(self.r01)
		first = rpc.new_template_version(fx.SHARPS)
		second = rpc.new_template_version(fx.SHARPS)
		self.assertEqual(first["name"], second["name"])
		draft = frappe.get_doc(config.TEMPLATE, first["name"])
		self.assertEqual(draft.status, "Draft")
		self.assertEqual(draft.version_no, approved.version_no + 1)
		self.assertEqual([(r.step, r.days_after) for r in draft.steps], [("A", 0), ("B", 7)])

	def test_save_rejects_blank_step_or_negative_days(self):
		frappe.set_user(self.r01)
		name = rpc.new_template_version(fx.SHARPS)["name"]
		blank = rpc.save_template(name, json.dumps([{"step": " ", "days_after": 0}]))
		self.assertFalse(blank["ok"])
		negative = rpc.save_template(name, json.dumps([{"step": "A", "days_after": -1}]))
		self.assertFalse(negative["ok"])
		self.assertIn("reason", negative["error"])

	def test_approved_version_cannot_be_saved(self):
		approved = fx.template()
		frappe.set_user(self.r01)
		out = rpc.save_template(approved.name, json.dumps([{"step": "X", "days_after": 1}]))
		self.assertFalse(out["ok"])

	def test_only_r01_changes_templates(self):
		frappe.set_user(self.r11)
		self.assertFalse(rpc.followup_templates()["can_approve"])
		with self.assertRaises(frappe.PermissionError):
			rpc.new_template_version(fx.SHARPS)


class TestImmunizationState(EnvCase):
	def _dose(self, vaccine, dose_no=1):
		return frappe.get_doc(
			{
				"doctype": "Staff Immunization",
				"employee": self.employee,
				"vaccine": vaccine,
				"dose_no": dose_no,
				"given_on": today(),
			}
		).insert(ignore_permissions=True)

	def _state(self, vaccine):
		rows = [row for row in dashboard.immunizations(limit=500) if row["vaccine"] == vaccine]
		return rows[0]["state"]

	def test_dose_one_of_unapproved_requirement_is_not_complete(self):
		"""B4: mũi 1 khi yêu cầu chưa duyệt (chưa có số mũi) không được báo "Đủ mũi"."""
		fx.requirement("Env HBV", doses=0, approve=False)
		self._dose("Env HBV")
		self.assertEqual(self._state("Env HBV"), "No Requirement")

	def test_draft_requirement_with_doses_is_not_used(self):
		fx.requirement("Env HBV2", doses=1, approve=False)
		self._dose("Env HBV2")
		self.assertEqual(self._state("Env HBV2"), "No Requirement")

	def test_dose_one_of_three_is_scheduled_not_complete(self):
		fx.requirement("Env HBV3", doses=3, interval=0)
		self._dose("Env HBV3")
		self.assertEqual(self._state("Env HBV3"), "Scheduled")

	def test_all_doses_is_complete(self):
		fx.requirement("Env HBV4", doses=1, interval=0)
		self._dose("Env HBV4")
		self.assertEqual(self._state("Env HBV4"), "Complete")

	def test_requirements_listed_for_approval(self):
		fx.requirement("Env HBV5", doses=3, approve=False)
		frappe.set_user(self.r01)
		data = dashboard.build()
		rows = {row["name"]: row for row in data["requirements"]}
		self.assertEqual(rows["Env HBV5"]["status"], "Draft")
		self.assertEqual(rows["Env HBV5"]["doses_required"], 3)
		self.assertTrue(data["can_approve"])


class TestReport(EnvCase):
	def test_blocked_save_body_has_no_msgprint(self):
		frappe.set_user(self.r01)
		name = rpc.new_template_version(fx.SHARPS)["name"]
		frappe.clear_messages()
		rpc.save_template(name, json.dumps([{"step": "", "days_after": 0}]))
		self.assertFalse(frappe.local.message_log)
		with self.assertRaises(BlockedError):
			config.save_template_steps(name, [{"step": "", "days_after": 0}])
