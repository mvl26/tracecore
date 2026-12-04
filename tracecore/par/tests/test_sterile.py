"""Cơ số min/max kho vô khuẩn theo loại bộ (FEAT-105 T3, FR-M8-05, AC-105-2, A-167 P10)."""

import frappe
from frappe.utils import add_days, today

from tracecore.par import sterile
from tracecore.tests.factories import (
	make_instrument,
	make_instrument_group,
	make_par_level,
	make_released_pack,
	make_set_type,
	make_user,
)
from tracecore.tests.utils import IsolatedTestCase

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]

SHORT, EXCESS = "STERILE_STOCK_SHORTAGE", "STERILE_STOCK_EXCESS"


class SterileCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.set_type = make_set_type("STK001").name
		self.r02 = make_user("sterile.r02@example.com", ["TC R02"])
		self.r06 = make_user("sterile.r06@example.com", ["TC R06"])
		self.r08 = make_user("sterile.r08@example.com", ["TC R08"])

	def par(self, min_qty=2, max_qty=4, **values):
		return make_par_level(
			"Instrument Set Type",
			self.set_type,
			par_kind="Sterile Stock",
			min_qty=min_qty,
			max_qty=max_qty,
			**values,
		)

	def stock(self, count, expiry_days=30, status="In Sterile Stock", **fields):
		return [
			make_released_pack(set_type=self.set_type, status=status, expiry_days=expiry_days, **fields)
			for _i in range(count)
		]

	def state(self):
		return sterile.run_hourly().get(self.set_type)

	def deliveries(self, event, user=None):
		filters = {"event_code": event, "channel": "In App"}
		if user:
			filters["recipient"] = user
		return frappe.get_all(
			"Notification Delivery", filters=filters, fields=["name", "status", "recipient"]
		)

	def unread(self, event, user=None):
		return [row for row in self.deliveries(event, user) if row.status == "Sent"]


class TestCount(SterileCase):
	def test_expired_and_other_status_packs_are_not_counted(self):
		self.stock(2)
		self.stock(1, expiry_days=-1)  # quá hạn hôm qua
		self.stock(1, status="Issued")
		self.stock(1, status="Quarantine")
		self.stock(1, status="Void", void_reason="Torn")
		self.assertEqual(sterile.count_in_stock([self.set_type]), {self.set_type: 2})

	def test_pack_expiring_today_is_still_counted(self):
		self.stock(1, expiry_days=0)
		self.assertEqual(sterile.count_in_stock([self.set_type])[self.set_type], 1)

	def test_evaluate_boundaries(self):
		par = frappe._dict(min_qty=2, max_qty=4)
		self.assertEqual(sterile.evaluate(par, 1), "Shortage")
		self.assertIsNone(sterile.evaluate(par, 2))
		self.assertIsNone(sterile.evaluate(par, 4))
		self.assertEqual(sterile.evaluate(par, 5), "Excess")


class TestHourlyAlert(SterileCase):
	def test_below_min_alerts_r02_and_r06(self):
		self.par()
		self.stock(1)
		self.assertEqual(self.state(), "Shortage")
		self.assertEqual(len(self.unread(SHORT, self.r02)), 1)
		self.assertEqual(len(self.unread(SHORT, self.r06)), 1)
		par = frappe.get_doc("Par Level", {"target": self.set_type, "par_kind": "Sterile Stock"})
		self.assertEqual((par.stock_alert, par.sterile_qty), ("Shortage", 1))
		self.assertTrue(par.stock_alert_since)

	def test_within_range_does_not_alert(self):
		self.par()
		self.stock(3)
		self.assertIsNone(self.state())
		self.assertFalse(self.deliveries(SHORT) + self.deliveries(EXCESS))

	def test_above_max_alerts_excess(self):
		self.par()
		self.stock(5)
		self.assertEqual(self.state(), "Excess")
		self.assertEqual(len(self.unread(EXCESS, self.r02)), 1)
		self.assertEqual(len(self.unread(EXCESS, self.r06)), 1)

	def test_running_twice_does_not_repeat_the_alert(self):
		self.par()
		self.stock(1)
		self.state()
		first = len(self.deliveries(SHORT, self.r02))
		self.assertEqual(self.state(), "Shortage")
		self.assertEqual(len(self.deliveries(SHORT, self.r02)), first)
		self.assertEqual(first, 1)

	def test_dedupe_holds_even_after_the_notification_was_read(self):
		self.par()
		self.stock(1)
		self.state()
		frappe.db.set_value(
			"Notification Delivery", self.deliveries(SHORT, self.r02)[0].name, "status", "Read"
		)
		self.state()
		self.assertEqual(len(self.deliveries(SHORT, self.r02)), 1)

	def test_recovered_then_relapsed_alerts_again(self):
		self.par()
		packs = self.stock(1)
		self.state()
		self.stock(2)  # đủ cơ số
		self.assertIsNone(self.state())
		self.assertFalse(self.unread(SHORT, self.r02))  # cảnh báo cũ đã đóng
		par = frappe.get_doc("Par Level", {"target": self.set_type, "par_kind": "Sterile Stock"})
		self.assertFalse(par.stock_alert)
		for pack in frappe.get_all("Pack", filters={"set_type": self.set_type}, pluck="name"):
			frappe.db.set_value("Pack", pack, "status", "Issued")
		self.assertEqual(packs[0].set_type, self.set_type)
		self.assertEqual(self.state(), "Shortage")
		self.assertEqual(len(self.deliveries(SHORT, self.r02)), 2)
		self.assertEqual(len(self.unread(SHORT, self.r02)), 1)

	def test_shortage_to_excess_closes_old_and_opens_new(self):
		self.par()
		self.stock(1)
		self.state()
		self.stock(5)
		self.assertEqual(self.state(), "Excess")
		self.assertFalse(self.unread(SHORT, self.r02))
		self.assertEqual(len(self.unread(EXCESS, self.r02)), 1)

	def test_deactivating_par_closes_open_alert(self):
		par = self.par()
		self.stock(1)
		self.state()
		frappe.db.set_value("Par Level", par.name, "is_active", 0)
		self.assertIsNone(self.state())
		self.assertFalse(self.unread(SHORT, self.r02))
		self.assertFalse(frappe.db.get_value("Par Level", par.name, "stock_alert"))

	def test_inactive_par_without_alert_is_ignored(self):
		self.par(is_active=0)
		self.assertNotIn(self.set_type, sterile.run_hourly())

	def test_status_reads_the_current_state(self):
		self.par()
		self.stock(1)
		self.state()
		self.assertEqual(sterile.status(self.set_type)["state"], "Shortage")

	def test_user_cannot_edit_alert_state_by_hand(self):
		par = self.par()
		par.stock_alert = "Excess"
		par.save()
		self.assertFalse(par.reload().stock_alert)


class TestValidate(SterileCase):
	def test_target_must_be_a_set_type(self):
		make_instrument("STK-INS1")
		group = make_instrument_group("STK-GRP1")
		for doctype, target in (("Instrument", "STK-INS1"), ("Instrument Group", group)):
			with self.assertRaises(frappe.ValidationError):
				make_par_level(doctype, target, par_kind="Sterile Stock", min_qty=1, max_qty=2)

	def test_min_above_max_is_blocked(self):
		with self.assertRaises(frappe.ValidationError):
			self.par(min_qty=5, max_qty=3)

	def test_zero_max_is_blocked(self):
		with self.assertRaises(frappe.ValidationError):
			self.par(min_qty=0, max_qty=0)

	def test_one_par_per_set_type(self):
		self.par()
		with self.assertRaises(frappe.ValidationError):
			self.par()

	def test_department_and_overshoot_are_cleared(self):
		par = self.par(over_percent=10, is_emergency_dept=1)
		self.assertEqual((par.department, par.over_percent, par.is_emergency_dept), (None, 0, 0))

	def test_changing_limits_needs_a_reason_and_is_recorded(self):
		par = self.par()
		par.max_qty = 6
		with self.assertRaises(frappe.ValidationError):
			par.save()
		par.reload()
		par.max_qty, par.reason = 6, "Tăng dự trữ mùa dịch"
		par.save()
		self.assertIn(("max_qty", "4", "6"), [(r.field_name, r.old_value, r.new_value) for r in par.history])

	def test_r02_can_write_and_r08_cannot(self):
		par = self.par()
		r08 = make_user("sterile.r08@example.com", ["TC R08"])  # tạo user khi còn là Administrator
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(self.r02)
		self.assertTrue(frappe.has_permission("Par Level", "write", doc=par))
		frappe.set_user(r08)
		self.assertFalse(frappe.has_permission("Par Level", "write", doc=par))


class TestOpenAlerts(SterileCase):  # T6: dashboard
	def test_lists_only_open_alerts_with_the_stock_figures(self):
		self.par()
		self.stock(1)
		self.state()
		(row,) = [r for r in sterile.open_alerts() if r["set_type"] == self.set_type]
		self.assertEqual((row["state"], row["qty"], row["min_qty"], row["max_qty"]), ("Shortage", 1, 2, 4))
		self.assertTrue(row["since"])
		self.stock(2)  # đủ cơ số
		self.state()
		self.assertFalse([r for r in sterile.open_alerts() if r["set_type"] == self.set_type])
