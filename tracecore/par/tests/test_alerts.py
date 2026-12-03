"""Cảnh báo khấu hao lên chuông PDA của R02 (FEAT-105 T6, FR-M9-10.2, FR-M8-03, AC-105-3, A-167 P10)."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, today

from tracecore.core import notification
from tracecore.par import alerts, check, override
from tracecore.par.tests.test_check import make_par_scene
from tracecore.par.tests.test_override import PIN, exceeded_set, make_approver
from tracecore.tests.factories import make_user
from tracecore.tests.utils import IsolatedTestCase

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]
EVENT = "SET_PAR_NEAR_LIMIT"


class AlertCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		notification.ensure_default_rules()
		self.r02 = make_user("par.alert.r02@example.com", ["TC R02"])
		self.r08 = make_user("par.alert.r08@example.com", ["TC R08"])
		self.r04 = make_user("par.alert.r04@example.com", ["TC R04"])

	def release(self, unit):
		alerts.on_set_released({"set_unit": unit, "set_type": "X", "cycle_id": "C1"})

	def deliveries(self, user=None):
		filters = {"event_code": EVENT, "channel": "In App"}
		if user:
			filters["recipient"] = user
		return frappe.get_all(
			"Notification Delivery", filters=filters, fields=["name", "recipient", "ref_name"]
		)


class TestParNearLimit(AlertCase):
	def test_event_goes_to_r02_pda_without_email_by_default(self):
		rule = frappe.get_doc("Notification Rule", EVENT)
		self.assertEqual((rule.ch_in_app, rule.ch_pda, rule.ch_email), (1, 1, 0))
		self.assertEqual([row.role for row in rule.recipients], ["TC R02"])

	def test_warn_state_alerts_r02_once_with_remaining_cycles(self):  # AC-105-3
		unit, _codes = make_par_scene(used=290, max_cycles=300)
		self.release(unit)
		(row,) = self.deliveries(self.r02)
		self.assertEqual(row.ref_name, unit)
		subject = frappe.db.get_value("Notification Delivery", row.name, "subject")
		self.assertIn("10", subject)

	def test_second_release_does_not_alert_again(self):
		unit, _codes = make_par_scene(used=290, max_cycles=300)
		self.release(unit)
		frappe.db.set_value("Set Unit", unit, "cycles_used", 291)
		self.release(unit)
		self.assertEqual(len(self.deliveries(self.r02)), 1)

	def test_blocked_state_also_alerts(self):
		unit, _codes = make_par_scene(used=300, max_cycles=300)
		self.release(unit)
		self.assertEqual(len(self.deliveries(self.r02)), 1)

	def test_instrument_close_to_its_cap_alerts_with_the_instrument_in_the_message(self):
		unit, codes = make_par_scene(used=48, max_cycles=300, caps={"A": 50})
		self.release(unit)
		(row,) = self.deliveries(self.r02)
		message = frappe.db.get_value("Notification Delivery", row.name, "message")
		self.assertIn(codes["A"], message)

	def approve_override(self, unit, extra=2):
		name = override.request(unit, "Thiếu bộ").name
		frappe.set_user(make_approver("par-alert-r01@test.local"))
		try:
			return override.approve(name, extra, add_days(today(), 7), "Đồng ý", PIN)
		finally:
			frappe.set_user("Administrator")

	def test_alerts_again_after_an_approved_override_is_used_up(self):  # truy vấn Par Override thật
		unit, _codes = exceeded_set(used=300, max_cycles=300)
		self.release(unit)
		self.approve_override(unit)
		self.release(unit)  # đang ở trạng thái override: không báo
		self.assertEqual(len(self.deliveries(self.r02)), 1)
		frappe.db.set_value("Par Override", {"set_unit": unit}, "cycles_consumed", 2)  # ghi đè đã dùng hết
		self.assertEqual(check.evaluate(unit)["state"], "blocked")
		self.release(unit)
		self.assertEqual(len(self.deliveries(self.r02)), 2)
		self.release(unit)  # lần nữa trong cùng đợt: không báo lặp
		self.assertEqual(len(self.deliveries(self.r02)), 2)

	def test_requested_or_rejected_override_does_not_reopen_the_alert(self):
		unit, _codes = exceeded_set(used=300, max_cycles=300)
		self.release(unit)
		name = override.request(unit, "Thiếu bộ").name  # Requested (Nháp)
		self.assertIsNone(alerts._last_override_at(unit))
		self.release(unit)
		frappe.set_user(make_approver("par-alert-r01@test.local"))
		try:
			override.reject(name, "Bộ đã mòn", PIN)
		finally:
			frappe.set_user("Administrator")
		self.assertIsNone(alerts._last_override_at(unit))
		self.release(unit)
		self.assertEqual(len(self.deliveries(self.r02)), 1)

	def test_last_override_at_is_the_latest_approved_decision(self):
		unit, _codes = exceeded_set(used=300, max_cycles=300)
		doc = self.approve_override(unit)
		self.assertEqual(alerts._last_override_at(unit), doc.decided_at)

	def test_ok_state_does_not_alert(self):
		unit, _codes = make_par_scene(used=10, max_cycles=300)
		self.release(unit)
		self.assertFalse(self.deliveries())

	def test_undefined_limit_does_not_alert(self):
		unit, _codes = make_par_scene(used=10, max_cycles=0)
		self.release(unit)
		self.assertFalse(self.deliveries())

	def test_other_roles_do_not_see_the_alert(self):
		unit, _codes = make_par_scene(used=290, max_cycles=300)
		self.release(unit)
		for user in (self.r08, self.r04):
			self.assertFalse(self.deliveries(user))
			frappe.set_user(user)
			self.assertFalse(frappe.get_list("Notification Delivery", filters={"event_code": EVENT}))
			frappe.set_user("Administrator")

	def test_r02_sees_it_in_the_station_inbox(self):  # chuông PDA
		unit, _codes = make_par_scene(used=290, max_cycles=300)
		self.release(unit)
		frappe.set_user(self.r02)
		rows = notification.inbox(only_unread=1)["rows"]
		self.assertIn(EVENT, [row["event_code"] for row in rows])

	def test_notification_failure_never_breaks_the_release(self):
		unit, _codes = make_par_scene(used=290, max_cycles=300)
		with patch("tracecore.par.alerts.notification.emit", side_effect=RuntimeError("boom")):
			self.release(unit)  # không ném lỗi
		self.assertFalse(self.deliveries())

	def test_hook_is_registered_after_release(self):
		self.assertIn("tracecore.par.alerts.on_set_released", frappe.get_hooks("tracecore_after_release"))
