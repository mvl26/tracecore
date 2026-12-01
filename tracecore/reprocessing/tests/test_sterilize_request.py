"""Phiếu yêu cầu tiệt trùng (FEAT-106, A-167 P8; FR-M2-26.4, .6, .7, .8; AC-106-1, AC-106-3)."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_to_date, now_datetime

from tracecore.reprocessing import dirty_return, washing
from tracecore.reprocessing.tests.test_dirty_return import DirtyReturnCase, receive_at_t1
from tracecore.tests.factories import make_department, make_user
from tracecore.tests.utils import bru

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]


def later(hours=2):
	return add_to_date(now_datetime(), hours=hours)


class RequestCase(DirtyReturnCase):
	def urgent(self, *packs, untracked=None, hours=2):
		return dirty_return.create(
			self.dept,
			[self.line(pack) for pack in packs],
			priority="Urgent",
			needed_by=later(hours),
			untracked=untracked,
		)["request"]

	def doc(self, name):
		return frappe.get_doc("Dirty Return Request", name)

	def issue_back(self, set_unit, department=None):
		"""Phiếu cấp phát T7 ghi sổ trả bộ về khoa (sau thời điểm gửi yêu cầu)."""
		note = frappe.get_doc(
			{
				"doctype": "Issue Note",
				"department": department or self.dept,
				"station": "TR-007",
				"issued_by_user": frappe.session.user,
				"issued_at": later(1),
				"packs": [{"pack": self.used.name, "set_unit": set_unit}],
			}
		)
		note.flags.tc_issuing = True
		note.insert(ignore_permissions=True)
		note.submit()


class TestCreateSterilizeRequest(RequestCase):
	@bru("BRU-FLOW-003")
	def test_urgent_request_keeps_untracked_items_and_needed_by(self):
		needed = later(3)
		before = frappe.db.get_value("Set Unit", self.used.set_unit, "status")
		out = dirty_return.create(
			self.dept,
			[self.line(self.used)],
			priority="Urgent",
			needed_by=needed,
			untracked=[{"description": "Kéo cong không mã", "qty": 2, "note": "gói chung"}],
		)
		doc = self.doc(out["request"])
		self.assertEqual((doc.priority, doc.status, doc.set_count), ("Urgent", "Waiting", 1))
		self.assertEqual(str(doc.needed_by)[:16], str(needed)[:16])
		row = doc.untracked_items[0]
		self.assertEqual((row.description, row.qty, row.note), ("Kéo cong không mã", 2, "gói chung"))
		self.assertEqual(frappe.db.get_value("Set Unit", self.used.set_unit, "status"), before)

	def test_request_with_only_untracked_items_is_allowed(self):
		out = dirty_return.create(
			self.dept, [], untracked=frappe.as_json([{"description": "Khay inox", "qty": 1}])
		)
		doc = self.doc(out["request"])
		self.assertEqual((doc.set_count, len(doc.untracked_items), doc.priority), (0, 1, "Normal"))

	def test_rejects_bad_priority_needed_by_and_untracked_lines(self):
		cases = [
			({"priority": "Urgent"}, "NEEDED_BY_REQUIRED"),
			({"priority": "Urgent", "needed_by": add_to_date(now_datetime(), hours=-1)}, "NEEDED_BY_PAST"),
			({"priority": "Soon"}, "PRIORITY_INVALID"),
			({"untracked": [{"description": "Khay", "qty": 0}]}, "UNTRACKED_INVALID"),
			({"untracked": [{"description": " ", "qty": 1}]}, "UNTRACKED_INVALID"),
		]
		for kwargs, code in cases:
			with self.subTest(code=code):
				self.assertEqual(self.rejected(self.dept, [self.line(self.used)], **kwargs).code, code)
		self.assertEqual(self.rejected(self.dept, [], untracked=[]).code, "NO_SETS")
		self.assertEqual(frappe.db.count("Dirty Return Request", {"department": self.dept}), 0)


class TestCancel(RequestCase):
	@bru("BRU-FLOW-003")
	def test_creator_cancels_a_waiting_request_with_a_reason(self):
		name = self.urgent(self.used)
		dirty_return.cancel(name, "Khoa gửi nhầm bộ")
		doc = self.doc(name)
		self.assertEqual((doc.docstatus, doc.status), (2, "Cancelled"))
		self.assertEqual((doc.cancel_reason, doc.cancelled_by), ("Khoa gửi nhầm bộ", frappe.session.user))
		self.assertTrue(doc.cancelled_at)
		self.assertTrue(
			frappe.db.exists(
				"Audit Log",
				{"action": "Cancel", "ref_doctype": "Dirty Return Request", "ref_name": name},
			)
		)
		# bộ trở lại danh sách có thể trả
		self.assertIn(self.used.set_unit, {row["set_id"] for row in dirty_return.candidates(self.dept)})

	def test_cancel_needs_reason_owner_or_r02_and_a_waiting_request(self):
		name = self.urgent(self.used)
		with self.assertRaises(dirty_return.ReturnRejected) as raised:
			dirty_return.cancel(name, "  ")
		self.assertEqual(raised.exception.code, "REASON_REQUIRED")
		stranger = make_user("tc-f106-stranger@example.com", roles=["TC R08"])
		frappe.set_user(stranger)
		try:
			with self.assertRaises(dirty_return.ReturnRejected) as raised:
				dirty_return.cancel(name, "không phải người lập")
			self.assertEqual(raised.exception.code, "CANCEL_NOT_ALLOWED")
		finally:
			frappe.set_user("Administrator")
		lead = make_user("tc-f106-lead@example.com", roles=["TC R02"])
		frappe.set_user(lead)
		try:
			dirty_return.cancel(name, "R02 hủy hộ khoa")
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(self.doc(name).status, "Cancelled")
		received = self.urgent(self.unused)
		frappe.db.set_value("Dirty Return Request", received, "status", "Received")
		with self.assertRaises(dirty_return.ReturnRejected) as raised:
			dirty_return.cancel(received, "đã tiếp nhận")
		self.assertEqual(raised.exception.code, "REQUEST_NOT_WAITING")


class TestProgress(RequestCase):
	def test_progress_follows_each_set_until_returned_then_completes(self):
		name = self.urgent(self.used, self.unused)
		dirty_return.mark_received(name, None, [self.used.set_unit, "SET-EXTRA"], {})
		doc = self.doc(name)
		self.assertEqual(doc.status, "Received")
		self.assertEqual(doc.extra_sets, "SET-EXTRA")
		result = {row.set_unit: row.t1_result for row in doc.items}
		self.assertEqual(result, {self.used.set_unit: "Received", self.unused.set_unit: "Missing"})
		frappe.db.set_value("Set Unit", self.used.set_unit, "status", "Processing")
		progress = dirty_return.progress(name)
		stages = {row["set_id"]: row["stage"] for row in progress["sets"]}
		self.assertEqual(stages, {self.used.set_unit: "Processing", self.unused.set_unit: "Missing"})
		self.assertEqual((progress["done"], progress["total"]), (0, 1))
		frappe.db.set_value("Set Unit", self.used.set_unit, "status", "Sterile")
		self.assertEqual(dirty_return.progress(name)["sets"][0]["stage"], "Ready")
		self.issue_back(self.used.set_unit)
		frappe.db.set_value("Set Unit", self.used.set_unit, "status", "At Department")
		progress = dirty_return.progress(name)
		self.assertEqual((progress["done"], progress["total"], progress["status"]), (1, 1, "Completed"))
		self.assertEqual(self.doc(name).status, "Completed")
		self.assertTrue(self.doc(name).completed_at)

	def test_set_issued_to_another_department_is_not_returned(self):
		name = self.urgent(self.used)
		dirty_return.mark_received(name, None, [self.used.set_unit], {})
		self.issue_back(self.used.set_unit, make_department("Khoa khác F106"))
		self.assertEqual(dirty_return.progress(name)["status"], "Received")

	def test_disposed_set_counts_as_closed(self):
		name = self.urgent(self.used)
		dirty_return.mark_received(name, None, [self.used.set_unit], {})
		frappe.db.set_value("Set Unit", self.used.set_unit, "status", "Disposed")
		progress = dirty_return.progress(name)
		self.assertEqual((progress["sets"][0]["stage"], progress["status"]), ("Closed", "Completed"))

	def test_request_received_without_qr_once_every_set_is_back(self):
		name = dirty_return.create(self.dept, [self.line(self.used), self.line(self.unused)])["request"]
		receive_at_t1(self.used.set_unit)
		dirty_return.refresh_received(self.dept)
		self.assertEqual(self.doc(name).status, "Waiting")
		receive_at_t1(self.unused.set_unit)
		dirty_return.refresh_received(self.dept)
		self.assertEqual(self.doc(name).status, "Received")

	def test_open_requests_list_progress_and_hide_old_closed_ones(self):
		waiting = self.urgent(self.used, untracked=[{"description": "Khay", "qty": 3}])
		cancelled = dirty_return.create(self.dept, [self.line(self.unused)])["request"]
		dirty_return.cancel(cancelled, "gửi nhầm")
		rows = {row["request"]: row for row in dirty_return.open_requests(self.dept)}
		self.assertEqual(rows[waiting]["status"], "Waiting")
		self.assertEqual(rows[waiting]["priority"], "Urgent")
		self.assertEqual((rows[waiting]["set_count"], rows[waiting]["untracked_count"]), (1, 1))
		self.assertTrue(rows[waiting]["can_cancel"])
		self.assertFalse(rows[waiting]["overdue"])
		self.assertEqual(rows[cancelled]["status"], "Cancelled")
		self.assertFalse(rows[cancelled]["can_cancel"])
		frappe.db.set_value("Dirty Return Request", cancelled, "cancelled_at", add_days(now_datetime(), -2))
		self.assertNotIn(cancelled, {row["request"] for row in dirty_return.open_requests(self.dept)})


class TestOverdue(RequestCase):
	@bru("BRU-FLOW-003")
	def test_overdue_urgent_request_alerts_r02_once(self):
		name = self.urgent(self.used)
		normal = dirty_return.create(self.dept, [self.line(self.unused)], needed_by=later(1))["request"]
		for request in (name, normal):
			frappe.db.set_value(
				"Dirty Return Request", request, "needed_by", add_to_date(now_datetime(), hours=-1)
			)
		with patch("tracecore.core.notification.emit") as emit:
			dirty_return.run_overdue()
			dirty_return.run_overdue()
		self.assertEqual(emit.call_count, 1)
		self.assertEqual(emit.call_args.args[0], "STERILIZE_REQUEST_OVERDUE")
		self.assertTrue(self.doc(name).overdue_notified_at)
		rows = {row["request"]: row for row in dirty_return.open_requests(self.dept)}
		self.assertTrue(rows[name]["overdue"])
		self.assertFalse(rows[normal]["overdue"])  # phiếu Thường không báo quá hạn

	def test_completed_or_cancelled_request_is_not_alerted(self):
		name = self.urgent(self.used)
		dirty_return.cancel(name, "gửi nhầm")
		frappe.db.set_value("Dirty Return Request", name, "needed_by", add_to_date(now_datetime(), hours=-1))
		with patch("tracecore.core.notification.emit") as emit:
			dirty_return.run_overdue()
		emit.assert_not_called()


class TestUrgentQueue(RequestCase):
	def test_urgent_sets_of_open_requests(self):
		name = self.urgent(self.used, self.unused)
		urgent = dirty_return.urgent_sets()
		self.assertEqual(urgent[self.used.set_unit]["request"], name)
		self.assertFalse(urgent[self.used.set_unit]["overdue"])
		dirty_return.mark_received(name, None, [self.used.set_unit], {})
		urgent = dirty_return.urgent_sets()
		self.assertIn(self.used.set_unit, urgent)
		self.assertNotIn(self.unused.set_unit, urgent)  # bộ thiếu không còn trong hàng đợi

	def test_t2_waiting_list_puts_urgent_sets_first(self):
		rows = [{"set_id": "A"}, {"set_id": "B"}, {"set_id": "C"}]
		urgent = {
			"C": {"request": "YC-1", "needed_by": later(1), "overdue": False},
			"B": {"request": "YC-2", "needed_by": later(-1), "overdue": True},
		}
		with patch.object(dirty_return, "urgent_sets", return_value=urgent):
			out = washing.prioritize_urgent(rows)
		self.assertEqual([row["set_id"] for row in out], ["B", "C", "A"])
		self.assertTrue(out[0]["urgent"] and out[0]["overdue"])
		self.assertFalse(out[2]["urgent"])
