"""Gợi ý bộ cùng loại khi kho vô khuẩn thiếu (FEAT-105 T4, FR-M8-05.1, AC-105-2, A-167 P10)."""

import frappe

from tracecore.par import sterile
from tracecore.reprocessing import issuing
from tracecore.tests.factories import (
	make_department,
	make_employee,
	make_par_level,
	make_released_pack,
	make_set_type,
	make_set_unit,
	make_sterile_location,
	make_stocked_pack,
	make_user,
)
from tracecore.tests.utils import IsolatedTestCase

STATION = "TR-007"
SIGNATURE = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]


class SuggestCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.set_type = make_set_type("SUG001").name
		self.other_type = make_set_type("SUG002").name
		self.dept = make_department("Khoa gợi ý A")
		self.dept2 = make_department("Khoa gợi ý B")
		self.shelf = make_sterile_location("Kệ gợi ý")
		make_user("suggest.r02@example.com", ["TC R02"])

	def issue(self, department, count=1, set_type=None, owner=None):
		"""Cấp `count` gói cho `department` bằng phiếu cấp phát T7 đã ghi sổ (tồn khoa C4); trả các Pack."""
		recipient = make_employee(first_name="Người nhận " + department, department=department)
		note = issuing.create(department, STATION)["issue_note"]
		packs = [make_stocked_pack(set_type or self.set_type, location=self.shelf) for _i in range(count)]
		for pack in packs:
			if owner is not None:  # khoa sở hữu Set Unit (gán lúc cấp Set ID), khác khoa đang giữ
				frappe.db.set_value("Set Unit", pack.set_unit, "department", owner)
			issuing.add_pack(note, pack.name, STATION)
		issuing.sign(note, recipient.tc_card_id, STATION)
		issuing.submit(note, STATION)
		return packs

	def waiting(self, status="Reprocess", department=None, set_type=None):
		"""Bộ đã cấp cho khoa, nay đang chờ xử lý (dữ liệu dựng cho test)."""
		pack = self.issue(department or self.dept, 1, set_type)[0]
		frappe.db.set_value("Pack", pack.name, "status", "Used")
		frappe.db.set_value("Set Unit", pack.set_unit, "status", status)
		return pack.set_unit

	def stock_par(self, department, min_qty=1, max_qty=2, set_type=None, **values):
		return make_par_level(
			"Instrument Set Type",
			set_type or self.set_type,
			par_kind="Department Stock",
			department=department,
			min_qty=min_qty,
			max_qty=max_qty,
			**values,
		)

	def sterile_par(self, min_qty=3, max_qty=6):
		return make_par_level(
			"Instrument Set Type",
			self.set_type,
			par_kind="Sterile Stock",
			min_qty=min_qty,
			max_qty=max_qty,
		)

	def unit(self, status, department=None, set_type=None):
		unit = make_set_unit(set_type or self.set_type, department=department)
		frappe.db.set_value("Set Unit", unit.name, "status", status)  # dữ liệu dựng cho test
		return unit.name

	def names(self, rows):
		return [row["set_unit"] for row in rows]


class TestSuggest(SuggestCase):
	def test_no_department_over_par_and_nothing_waiting_gives_empty(self):
		self.stock_par(self.dept)
		self.issue(self.dept, 1)
		self.assertEqual(sterile.suggest(self.set_type, limit=5), [])

	def test_department_over_par_suggests_only_the_excess(self):
		packs = self.issue(self.dept, 4)
		self.stock_par(self.dept, max_qty=2)
		rows = sterile.suggest(self.set_type, limit=5)
		self.assertEqual(len(rows), 2)
		self.assertTrue(set(self.names(rows)) <= {pack.set_unit for pack in packs})
		self.assertEqual({row["reason"] for row in rows}, {"Over Par"})
		self.assertEqual({row["department"] for row in rows}, {self.dept})

	def test_stock_is_the_department_that_received_the_note_not_the_owner(self):
		self.issue(self.dept, 3, owner=self.dept2)  # sở hữu B nhưng đang ở A
		self.stock_par(self.dept, max_qty=1)
		self.stock_par(self.dept2, max_qty=1)
		rows = sterile.suggest(self.set_type, limit=10)
		self.assertEqual({row["department"] for row in rows}, {self.dept})
		self.assertEqual(len(rows), 2)

	def test_unit_without_owner_department_is_still_suggested(self):
		packs = self.issue(self.dept, 3, owner=None)
		for pack in packs:
			frappe.db.set_value("Set Unit", pack.set_unit, "department", None)
		self.stock_par(self.dept, max_qty=1)
		self.assertEqual(len(sterile.suggest(self.set_type, limit=10)), 2)

	def test_department_without_par_is_not_over_par(self):
		self.issue(self.dept, 4)
		self.assertEqual(sterile.suggest(self.set_type, limit=5), [])

	def test_emergency_department_within_allowed_overshoot_is_not_suggested(self):
		self.issue(self.dept, 7)  # cấp trước khi có cơ số: submit chặn khi vượt limit và không có proof R02
		par = self.stock_par(self.dept, max_qty=5, over_percent=20, is_emergency_dept=1)  # limit = 6
		self.assertEqual(len(sterile.suggest(self.set_type, limit=10)), 1)  # 7 > 6
		frappe.db.set_value("Par Level", par.name, "max_qty", 6)  # limit = floor(6 * 120 / 100) = 7
		self.assertEqual(sterile.suggest(self.set_type, limit=10), [])

	def test_waiting_units_come_before_over_par_ones(self):
		self.issue(self.dept, 2)
		reprocess = self.waiting("Reprocess")
		awaiting = self.waiting("Awaiting Receipt")
		self.stock_par(self.dept, max_qty=1)  # đặt cơ số sau khi đã cấp hết gói
		rows = sterile.suggest(self.set_type, limit=10)
		self.assertEqual(self.names(rows)[:2], [reprocess, awaiting])
		self.assertEqual([row["reason"] for row in rows][:2], ["Waiting", "Waiting"])
		self.assertEqual(rows[2]["reason"], "Over Par")

	def test_waiting_unit_reports_the_last_receiving_department(self):
		unit = self.waiting("Awaiting Receipt", department=self.dept2)
		self.assertEqual(sterile.suggest(self.set_type, limit=5)[0]["department"], self.dept2)
		self.assertEqual(sterile.suggest(self.set_type, limit=5)[0]["set_unit"], unit)

	def test_limit_cuts_the_list_keeping_priority(self):
		self.issue(self.dept, 3)
		waiting = self.waiting("Reprocess")
		self.stock_par(self.dept, max_qty=1)
		self.assertEqual(self.names(sterile.suggest(self.set_type, limit=1)), [waiting])

	def test_other_set_type_is_never_suggested(self):
		self.issue(self.dept, 3, set_type=self.other_type)
		self.waiting("Reprocess", set_type=self.other_type)
		self.stock_par(self.dept, max_qty=1)
		self.stock_par(self.dept, max_qty=1, set_type=self.other_type)
		self.assertEqual(sterile.suggest(self.set_type, limit=10), [])

	def test_units_that_cannot_be_pulled_back_are_ignored(self):
		for status in ("Sterile", "Processing", "New", "In Circulation", "End of Life", "Disposed"):
			self.unit(status, self.dept)
		self.assertEqual(sterile.suggest(self.set_type, limit=10), [])

	def test_inactive_department_par_is_ignored(self):
		self.issue(self.dept, 3)
		par = self.stock_par(self.dept, max_qty=1)
		frappe.db.set_value("Par Level", par.name, "is_active", 0)
		self.assertEqual(sterile.suggest(self.set_type, limit=10), [])

	def test_each_department_is_judged_by_its_own_par(self):
		self.issue(self.dept, 2)
		self.issue(self.dept2, 2)
		self.stock_par(self.dept, max_qty=1)
		self.stock_par(self.dept2, max_qty=5)
		rows = sterile.suggest(self.set_type, limit=10)
		self.assertEqual([row["department"] for row in rows], [self.dept])

	def test_zero_limit_or_empty_type_gives_empty(self):
		self.waiting("Reprocess")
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
		waiting = self.waiting("Reprocess")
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
		self.waiting("Reprocess")
		self.assertEqual(sterile.run_hourly()[self.set_type], "Excess")
		rows = frappe.get_all(
			"Notification Delivery",
			filters={"event_code": "STERILE_STOCK_EXCESS", "channel": "In App"},
			fields=["message"],
		)
		self.assertTrue(rows)
		self.assertFalse(any(row.message for row in rows))

	def test_suggestion_is_read_only(self):
		unit = self.waiting("Reprocess")
		before = frappe.db.get_value("Set Unit", unit, ["status", "modified"], as_dict=True)
		sterile.suggest(self.set_type, limit=5)
		self.assertEqual(frappe.db.get_value("Set Unit", unit, ["status", "modified"], as_dict=True), before)
