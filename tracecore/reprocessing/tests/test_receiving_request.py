"""T1 quét phiếu yêu cầu tiệt trùng (FEAT-106, A-167 P8; FR-M2-26.5; AC-106-2)."""

import frappe
from frappe.utils import get_fullname, now_datetime

from tracecore.reprocessing import dirty_return, receiving
from tracecore.reprocessing.tests.receiving_case import STATION, ReceivingCase
from tracecore.tests.factories import make_department
from tracecore.tests.utils import bru

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]


class RequestReceivingCase(ReceivingCase):
	def setUp(self):
		super().setUp()
		self.first, self.second = self.new_set(), self.new_set()
		self.request = self.make_request([self.first, self.second], [{"description": "Khay inox", "qty": 3}])

	def make_request(self, units, untracked=(), department=None):
		"""Phiếu yêu cầu ghi sổ thẳng (bộ đặt trạng thái trong test, không qua cấp phát T7)."""
		doc = frappe.get_doc(
			{
				"doctype": "Dirty Return Request",
				"department": department or self.department,
				"requested_by": frappe.session.user,
				"requested_by_name": get_fullname(frappe.session.user),
				"requested_at": now_datetime(),
				"priority": "Normal",
				"status": "Waiting",
				"set_count": len(units),
				"items": [{"set_unit": unit, "return_condition": "Complete"} for unit in units],
				"untracked_items": list(untracked),
			}
		)
		doc.flags.tc_dirty_return = True
		doc.insert(ignore_permissions=True)
		doc.submit()
		return doc.name

	def confirm(self, receipt, unit):
		self.scan(receipt, unit)
		receiving.confirm_line(receipt, unit, STATION, self.receiver, confirm_all=True, finalize=True)

	def submit(self, receipt, **kwargs):
		return receiving.submit(receipt, STATION, self.receiver, self.now(), **kwargs)

	def request_doc(self):
		return frappe.get_doc("Dirty Return Request", self.request)


class TestScanRequest(RequestReceivingCase):
	def test_scanning_the_request_opens_a_prefilled_receipt(self):
		opened = self.open(self.request)
		self.assertTrue(opened["receipt"])
		self.assertEqual(opened["department"], self.department)
		self.assertEqual(opened["deliverer_name"], get_fullname(frappe.session.user))
		self.assertEqual(opened["needs_card"], 1)
		request = opened["request"]
		self.assertEqual(request["request"], self.request)
		self.assertEqual(
			{row["set_id"]: row["scanned"] for row in request["sets"]},
			{self.first: False, self.second: False},
		)
		self.assertEqual(request["untracked"][0]["description"], "Khay inox")
		self.assertEqual(request["untracked"][0]["qty"], 3)
		self.assertEqual(request["extra"], [])

	def test_request_links_to_a_receipt_opened_by_card(self):
		receipt = self.opened()
		view = receiving.link_request(receipt, self.request, STATION, self.receiver)
		self.assertEqual(view["request"]["request"], self.request)
		self.assertEqual(frappe.db.get_value("Dirty Receipt", receipt, "return_request"), self.request)

	def test_request_of_another_department_or_not_waiting_is_refused(self):
		receipt = self.opened()
		foreign = self.make_request([self.new_set()], department=make_department("Khoa khác F106 T1"))
		self.assertEqual(
			self.code_of(receiving.link_request, receipt, foreign, STATION, self.receiver),
			"REQUEST_OTHER_DEPARTMENT",
		)
		dirty_return.cancel(self.request, "gửi nhầm")
		self.assertEqual(self.code_of(self.open, self.request), "REQUEST_NOT_WAITING")
		self.assertEqual(self.code_of(self.open, "YC-2099-99999"), "REQUEST_NOT_FOUND")

	def test_view_marks_scanned_and_extra_sets(self):
		receipt = self.open(self.request)["receipt"]
		extra = self.new_set()
		self.scan(receipt, self.first)
		summary = self.scan(receipt, extra)["summary"]
		request = summary["request"]
		self.assertEqual(
			{row["set_id"]: row["scanned"] for row in request["sets"]},
			{self.first: True, self.second: False},
		)
		self.assertEqual(request["extra"], [extra])


class TestSubmitWithRequest(RequestReceivingCase):
	@bru("BRU-FLOW-003")
	def test_mismatch_needs_acknowledgement_then_request_is_received(self):
		receipt = self.open(self.request)["receipt"]
		extra = self.new_set()
		self.confirm(receipt, self.first)
		self.confirm(receipt, extra)
		self.assertEqual(self.code_of(self.submit, receipt), "REQUEST_MISMATCH")
		self.assertEqual(frappe.db.get_value("Dirty Receipt", receipt, "docstatus"), 0)
		line = self.request_doc().untracked_items[0].name
		self.submit(receipt, ack_mismatch=True, untracked={line: 2})
		doc = self.request_doc()
		self.assertEqual((doc.status, doc.dirty_receipt), ("Received", receipt))
		self.assertTrue(doc.received_at)
		self.assertEqual(
			{row.set_unit: row.t1_result for row in doc.items},
			{self.first: "Received", self.second: "Missing"},
		)
		self.assertEqual(doc.extra_sets, extra)
		self.assertEqual(doc.untracked_items[0].received_qty, 2)
		# bộ thiếu không còn giữ chỗ trong phiếu đang chờ: khoa gửi lại được
		self.assertNotIn(self.second, dirty_return.pending_sets(self.department))

	def test_matching_receipt_submits_without_acknowledgement(self):
		receipt = self.open(self.request)["receipt"]
		self.confirm(receipt, self.first)
		self.confirm(receipt, self.second)
		self.submit(receipt)
		doc = self.request_doc()
		self.assertEqual(doc.status, "Received")
		# số lượng không mã mặc định bằng số yêu cầu
		self.assertEqual(doc.untracked_items[0].received_qty, 3)

	def test_receipt_without_qr_marks_the_request_received_when_all_sets_are_back(self):
		receipt = self.opened()
		self.confirm(receipt, self.first)
		self.submit(receipt)
		self.assertEqual(self.request_doc().status, "Waiting")
		receipt = self.opened()
		self.confirm(receipt, self.second)
		self.submit(receipt)
		self.assertEqual(self.request_doc().status, "Received")
