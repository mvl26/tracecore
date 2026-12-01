"""Gợi ý bộ cùng loại khi kho vô khuẩn thiếu (FEAT-105 T4, FR-M8-05.1, AC-105-2, A-167 P10)."""

import frappe

from tracecore.par import sterile
from tracecore.tests.factories import (
	make_department,
	make_par_level,
	make_released_pack,
	make_set_type,
	make_set_unit,
	make_user,
)
from tracecore.tests.utils import IsolatedTestCase

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]


class SuggestCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.set_type = make_set_type("SUG001").name
		self.other_type = make_set_type("SUG002").name
		self.dept = make_department("Khoa gợi ý A")
		self.dept2 = make_department("Khoa gợi ý B")
		make_user("suggest.r02@example.com", ["TC R02"])

	def unit(self, status, department=None, set_type=None):
		unit = make_set_unit(set_type or self.set_type, department=department)
		frappe.db.set_value("Set Unit", unit.name, "status", status)  # dữ liệu dựng cho test
		return unit.name

	def stock_par(self, department, min_qty=1, max_qty=2, set_type=None):
		return make_par_level(
			"Instrument Set Type",
			set_type or self.set_type,
			par_kind="Department Stock",
			department=department,
			min_qty=min_qty,
			max_qty=max_qty,
		)

	def sterile_par(self, min_qty=3, max_qty=6):
		return make_par_level(
			"Instrument Set Type",
			self.set_type,
			par_kind="Sterile Stock",
			min_qty=min_qty,
			max_qty=max_qty,
		)

	def names(self, rows):
		return [row["set_unit"] for row in rows]


class TestSuggest(SuggestCase):
	def test_no_department_over_par_and_nothing_waiting_gives_empty(self):
		self.stock_par(self.dept)
		self.unit("At Department", self.dept)
		self.assertEqual(sterile.suggest(self.set_type, limit=5), [])

	def test_department_over_par_suggests_only_the_excess(self):
		self.stock_par(self.dept, max_qty=2)
		units = [self.unit("At Department", self.dept) for _i in range(4)]
		rows = sterile.suggest(self.set_type, limit=5)
		self.assertEqual(len(rows), 2)
		self.assertTrue(set(self.names(rows)) <= set(units))
		self.assertEqual({row["reason"] for row in rows}, {"Over Par"})
		self.assertEqual({row["department"] for row in rows}, {self.dept})

	def test_department_without_par_is_not_over_par(self):
		for _i in range(4):
			self.unit("At Department", self.dept)
		self.assertEqual(sterile.suggest(self.set_type, limit=5), [])

	def test_waiting_units_come_before_over_par_ones(self):
		self.stock_par(self.dept, max_qty=1)
		over = [self.unit("At Department", self.dept) for _i in range(2)]
		reprocess = self.unit("Reprocess", self.dept)
		awaiting = self.unit("Awaiting Receipt", self.dept)
		rows = sterile.suggest(self.set_type, limit=10)
		self.assertEqual(self.names(rows)[:2], [reprocess, awaiting])
		self.assertEqual([row["reason"] for row in rows], ["Waiting", "Waiting", "Over Par"])
		self.assertIn(self.names(rows)[2], over)

	def test_limit_cuts_the_list_keeping_priority(self):
		self.stock_par(self.dept, max_qty=1)
		for _i in range(3):
			self.unit("At Department", self.dept)
		waiting = self.unit("Reprocess", self.dept)
		self.assertEqual(self.names(sterile.suggest(self.set_type, limit=1)), [waiting])

	def test_other_set_type_is_never_suggested(self):
		self.stock_par(self.dept, max_qty=1)
		self.stock_par(self.dept, max_qty=1, set_type=self.other_type)
		for _i in range(3):
			self.unit("At Department", self.dept, self.other_type)
		self.unit("Reprocess", self.dept, self.other_type)
		self.assertEqual(sterile.suggest(self.set_type, limit=10), [])

	def test_units_that_cannot_be_pulled_back_are_ignored(self):
		for status in ("Sterile", "Processing", "New", "In Circulation", "End of Life", "Disposed"):
			self.unit(status, self.dept)
		self.assertEqual(sterile.suggest(self.set_type, limit=10), [])

	def test_inactive_department_par_is_ignored(self):
		par = self.stock_par(self.dept, max_qty=1)
		for _i in range(3):
			self.unit("At Department", self.dept)
		frappe.db.set_value("Par Level", par.name, "is_active", 0)
		self.assertEqual(sterile.suggest(self.set_type, limit=10), [])

	def test_each_department_is_judged_by_its_own_par(self):
		self.stock_par(self.dept, max_qty=1)
		self.stock_par(self.dept2, max_qty=5)
		for _i in range(2):
			self.unit("At Department", self.dept)
			self.unit("At Department", self.dept2)
		rows = sterile.suggest(self.set_type, limit=10)
		self.assertEqual([row["department"] for row in rows], [self.dept])

	def test_zero_limit_or_empty_type_gives_empty(self):
		self.unit("Reprocess", self.dept)
		self.assertEqual(sterile.suggest(self.set_type, limit=0), [])
		self.assertEqual(sterile.suggest("", limit=5), [])


class TestShortageAlertCarriesSuggestion(SuggestCase):
	def delivery(self):
		return frappe.get_all(
			"Notification Delivery",
			filters={"event_code": "STERILE_STOCK_SHORTAGE", "channel": "In App"},
			fields=["message"],
		)

	def test_shortage_message_lists_suggested_units(self):
		self.sterile_par(min_qty=3, max_qty=6)
		make_released_pack(set_type=self.set_type, status="In Sterile Stock")
		waiting = self.unit("Reprocess", self.dept)
		sterile.run_hourly()
		messages = [row.message or "" for row in self.delivery()]
		self.assertTrue(messages)
		self.assertTrue(all(waiting in message for message in messages))

	def test_shortage_without_candidates_still_alerts(self):
		self.sterile_par(min_qty=3, max_qty=6)
		self.assertEqual(sterile.run_hourly()[self.set_type], "Shortage")
		self.assertTrue(self.delivery())

	def test_excess_alert_has_no_suggestion(self):
		self.sterile_par(min_qty=1, max_qty=1)
		for _i in range(2):
			make_released_pack(set_type=self.set_type, status="In Sterile Stock")
		self.unit("Reprocess", self.dept)
		self.assertEqual(sterile.run_hourly()[self.set_type], "Excess")
		rows = frappe.get_all(
			"Notification Delivery",
			filters={"event_code": "STERILE_STOCK_EXCESS", "channel": "In App"},
			fields=["message"],
		)
		self.assertTrue(rows)
		self.assertFalse(any(row.message for row in rows))

	def test_suggestion_is_read_only(self):
		unit = self.unit("Reprocess", self.dept)
		before = frappe.db.get_value("Set Unit", unit, ["status", "modified"], as_dict=True)
		sterile.suggest(self.set_type, limit=5)
		self.assertEqual(frappe.db.get_value("Set Unit", unit, ["status", "modified"], as_dict=True), before)
