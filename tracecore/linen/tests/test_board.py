"""Việc đang chờ và đối chiếu theo tháng của khu Giặt là - Đồ vải (FEAT-114, A-171; FR-M9-46, FR-M9-46.2;
AC-114-4, AC-114-5; BRU-LIN-004)."""

import frappe
from frappe.utils import add_days, add_months, getdate, now_datetime, today

from tracecore.linen import board
from tracecore.tests.factories import (
	linen_line,
	make_department,
	make_linen_collection,
	make_linen_issue,
	make_linen_type,
)
from tracecore.tests.utils import IsolatedTestCase, bru

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]


def make_batch(status, **kwargs):
	"""Lô giặt ghi thẳng vào bảng: dịch vụ chỉ đọc, không cần máy và chương trình thật."""
	doc = frappe.get_doc(
		{
			"doctype": "Laundry Batch",
			"batch_type": "In-house",
			"status": status,
			"weight_kg": 12.5,
			"contaminated": 1,
			"started_at": now_datetime(),
			"docstatus": 0 if status == "Running" else 1,
			**kwargs,
		}
	)
	doc.name = "LB-TEST-" + frappe.generate_hash(length=8).upper()
	doc.db_insert()
	return doc.name


class BoardCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.ward = make_department("Test linen board ward")
		self.sheet = make_linen_type(
			std_weight_kg=0.5,
			quotas=[{"department": self.ward, "min_qty": 30, "max_qty": 100}],
		).name

	def collect(self, qty, contaminated=0, submit=True, **kwargs):
		return make_linen_collection(
			[linen_line(self.sheet, qty, qty / 2, contaminated=contaminated)],
			department=self.ward,
			submit=submit,
			**kwargs,
		)

	def issue(self, qty, kind="Return", **kwargs):
		return make_linen_issue(
			[linen_line(self.sheet, qty, qty / 2)], department=self.ward, kind=kind, submit=True, **kwargs
		)


class TestToday(BoardCase):
	def test_lists_todays_submitted_collections_with_department_and_contamination(self):
		dirty = self.collect(12, contaminated=1)
		clean = self.collect(8)
		draft = self.collect(5, submit=False)
		out = board.today()
		rows = {row["name"]: row for row in out["collect"]}
		self.assertIn(dirty.name, rows)
		self.assertIn(clean.name, rows)
		self.assertNotIn(draft.name, rows)
		self.assertEqual(rows[dirty.name]["department"], self.ward)
		self.assertEqual(rows[dirty.name]["department_name"], "Test linen board ward")
		self.assertEqual(rows[dirty.name]["total_qty"], 12)
		self.assertEqual(rows[dirty.name]["total_weight_kg"], 6)
		self.assertTrue(rows[dirty.name]["contaminated"])
		self.assertFalse(rows[clean.name]["contaminated"])
		self.assertTrue(rows[dirty.name]["collected_at"])

	def test_older_collections_are_not_waiting_today(self):
		old = self.collect(4, collected_at=add_days(now_datetime(), -2))
		self.assertNotIn(old.name, [row["name"] for row in board.today()["collect"]])

	def test_running_and_failed_batches_without_redo_are_waiting(self):
		running = make_batch("Running")
		failed = make_batch("Failed")
		redone = make_batch("Failed")
		make_batch("Running", redo_of=redone)
		passed = make_batch("Passed")
		out = board.today()["laundry"]
		self.assertIn(running, [row["name"] for row in out["running"]])
		failed_names = [row["name"] for row in out["failed"]]
		self.assertIn(failed, failed_names)
		self.assertNotIn(redone, failed_names)
		self.assertNotIn(passed, failed_names + [row["name"] for row in out["running"]])
		row = next(row for row in out["running"] if row["name"] == running)
		self.assertEqual(row["weight_kg"], 12.5)
		self.assertTrue(row["contaminated"])

	def test_departments_with_unreturned_linen_and_below_minimum(self):
		self.collect(40)
		self.issue(25)
		out = board.today()["issue"]
		row = next(row for row in out if row["department"] == self.ward)
		self.assertEqual(row["unreturned"], 15)
		# tồn khoa = trả - thu = -15 < tối thiểu 30
		self.assertTrue(row["below_min"])
		self.assertEqual(row["department_name"], "Test linen board ward")

	def test_department_with_everything_returned_is_not_waiting(self):
		self.collect(10)
		self.issue(10)
		self.issue(40, kind="New")
		self.assertNotIn(self.ward, [row["department"] for row in board.today()["issue"]])

	def test_counts_match_the_lists(self):
		self.collect(3)
		make_batch("Running")
		out = board.today()
		self.assertEqual(out["counts"]["collect"], len(out["collect"]))
		self.assertEqual(
			out["counts"]["laundry"], len(out["laundry"]["running"]) + len(out["laundry"]["failed"])
		)
		self.assertEqual(out["counts"]["issue"], len(out["issue"]))
		self.assertEqual(
			out["counts"]["reconcile"], len([row for row in board.reconcile()["rows"] if row["over"]])
		)


class TestReconcile(BoardCase):
	def test_groups_the_month_by_department(self):
		self.collect(100)
		self.issue(90)
		self.issue(4, kind="Dispose")
		month = today()[:7]
		out = board.reconcile(month)
		self.assertEqual(out["month"], month)
		self.assertEqual(out["from_date"], str(getdate(month + "-01")))
		row = next(row for row in out["rows"] if row["department"] == self.ward)
		self.assertEqual(
			(row["collected"], row["returned"], row["disposed"], row["variance"]), (100, 90, 4, 6)
		)
		self.assertEqual(row["variance_pct"], 6.0)
		self.assertEqual(row["department_name"], "Test linen board ward")

	@bru("BRU-LIN-004")
	def test_more_than_five_percent_is_over_exactly_five_is_not(self):
		other = make_department("Test linen board ward 2")
		self.collect(100)
		self.issue(94)  # 6 %
		make_linen_collection([linen_line(self.sheet, 100, 50)], department=other, submit=True)
		make_linen_issue([linen_line(self.sheet, 95, 47.5)], department=other, submit=True)  # đúng 5 %
		rows = {row["department"]: row for row in board.reconcile()["rows"]}
		self.assertTrue(rows[self.ward]["over"])
		self.assertFalse(rows[other]["over"])

	def test_month_without_data_is_empty_not_an_error(self):
		self.assertEqual(board.reconcile("2001-01")["rows"], [])

	def test_default_month_is_this_month_and_bad_month_is_rejected(self):
		self.assertEqual(board.reconcile()["month"], today()[:7])
		self.assertEqual(board.reconcile(add_months(today(), -1)[:7])["month"], add_months(today(), -1)[:7])
		for value in ("2026-13", "12/2026", "abc"):
			with self.assertRaises(frappe.ValidationError):
				board.reconcile(value)
