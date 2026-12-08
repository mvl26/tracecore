"""Phiên quét Thu gom / Nhập kho sạch / Cấp phát (FEAT-125, A-177; FR-M3-13, .1 đến .4, FR-M3-14, .1 đến .3;
BRU-LIN-009, BRU-LIN-010, BRU-LIN-013; AC-125-1..6, AC-125-8; TC-RF-04..09, TC-RF-14..16; NFR-RF-03, NFR-RF-06)."""

import time
from unittest.mock import patch

import frappe
from frappe.utils import add_to_date, now_datetime

from tracecore.core.errors import BlockedError
from tracecore.linen import rfid
from tracecore.linen.tests.rfid_fixtures import epcs, make_rfid_type, set_items, tag_items, ward
from tracecore.tests.factories import LINEN_STATION, make_employee, make_linen_station, make_linen_type
from tracecore.tests.utils import IsolatedTestCase, bru

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]

CARD = "RFID-RECIPIENT-01"


class RfidFlowCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		make_linen_station()
		self.ward = ward("Test RFID flow ward A")
		self.other_ward = ward("Test RFID flow ward B")
		self.sheet = make_rfid_type(std_weight_kg=0.5)
		self.gown = make_rfid_type(std_weight_kg=1.0)
		self.towel = make_rfid_type(std_weight_kg=0.2)
		self.employee = make_employee(department=self.ward)
		frappe.db.delete("Employee", {"tc_card_id": CARD})
		make_employee(card=CARD, department=self.ward, first_name="RFID Recipient")

	def assertBlocked(self, code, fn, *args, **kwargs):
		with self.assertRaises(BlockedError) as caught:
			fn(*args, **kwargs)
		self.assertEqual(caught.exception.block.code, code)

	def items(self, linen_type, count, owner_dept=None, **values):
		codes = epcs(count)
		names = tag_items(linen_type, codes, owner_dept=owner_dept)
		if values:
			set_items(names, **values)
		return codes, names

	def session(self, purpose, codes, department=None, **kwargs):
		doc = rfid.open_session(
			purpose,
			station=LINEN_STATION,
			operator=self.employee.name,
			department=department or (self.ward if purpose in rfid.DEPARTMENT_PURPOSES else None),
			**kwargs,
		)
		if codes:
			rfid.add_reads(doc.name, codes)
		return doc.name

	def item(self, name):
		return frappe.db.get_value(
			rfid.ITEM,
			name,
			["status", "wash_count", "missed_read", "last_dept", "last_session", "first_use_date"],
			as_dict=True,
		)

	def issue(self, session, **kwargs):
		kwargs.setdefault("recipient_card", CARD)
		kwargs.setdefault("sign_method", "Card")
		return rfid.confirm(session, employee=self.employee.name, **kwargs)


class TestCollect(RfidFlowCase):
	@bru("BRU-LIN-009")
	def test_collect_120_tags_of_3_types_with_scale(self):  # TC-RF-04, AC-125-1
		sheets, sheet_items = self.items(self.sheet, 60, owner_dept=self.ward, status=rfid.AT_DEPT)
		gowns, _gown_items = self.items(self.gown, 40, status=rfid.AT_DEPT)
		towels, _towel_items = self.items(self.towel, 20, status=rfid.AT_DEPT)
		session = self.session(rfid.COLLECT, sheets + gowns + towels, is_infectious=1)
		expected = 60 * 0.5 + 40 * 1.0 + 20 * 0.2
		result = rfid.confirm(
			session, employee=self.employee.name, delivered_by="Hộ lý", weight_kg=expected * 1.05
		)
		view = result["collection"]
		doc = frappe.get_doc("Linen Collection", view["collection"])
		self.assertEqual((doc.docstatus, doc.entry_mode, doc.scan_session), (1, "RFID", session))
		self.assertEqual(
			sorted((row.linen_type, row.qty, row.entry_source, row.contaminated) for row in doc.lines),
			sorted(
				[
					(self.sheet, 60, "RFID", 1),
					(self.gown, 40, "RFID", 1),
					(self.towel, 20, "RFID", 1),
				]
			),
		)
		self.assertAlmostEqual(doc.total_weight_kg, round(expected * 1.05, 3), places=3)
		self.assertEqual({row.weight_source for row in doc.lines}, {"Scale"})
		state = self.item(sheet_items[0])
		self.assertEqual((state.status, state.wash_count, state.last_dept), (rfid.COLLECTED, 0, self.ward))
		self.assertEqual(frappe.db.count(rfid.EVENT, {"scan_session": session, "event_type": "Collect"}), 120)
		session_doc = frappe.db.get_value(rfid.SESSION, session, ["status", "ref_name"], as_dict=True)
		self.assertEqual((session_doc.status, session_doc.ref_name), (rfid.CONFIRMED, doc.name))

	@bru("BRU-LIN-009")
	def test_unknown_and_retired_tags_stay_out_wrong_department_goes_in(self):  # TC-RF-05
		own, _own_items = self.items(self.sheet, 5, owner_dept=self.ward)
		foreign, foreign_items = self.items(self.sheet, 2, owner_dept=self.other_ward)
		retired, retired_items = self.items(self.sheet, 1)
		set_items(retired_items, status=rfid.RETIRED)
		unknown = epcs(3)
		session = self.session(rfid.COLLECT, own + foreign + retired + unknown)
		summary = rfid.summary(session)
		self.assertEqual(
			summary["results"],
			{rfid.VALID: 5, rfid.WRONG_DEPT: 2, rfid.RETIRED_TAG: 1, rfid.UNKNOWN: 3},
		)
		result = rfid.confirm(session, delivered_by="Hộ lý")
		self.assertEqual((result["items"], result["wrong_department"]), (7, 2))
		self.assertEqual(result["excluded"][rfid.UNKNOWN], 3)
		self.assertEqual(result["collection"]["total_qty"], 7)
		self.assertEqual(self.item(foreign_items[0]).status, rfid.COLLECTED)
		self.assertEqual(self.item(retired_items[0]).status, rfid.RETIRED)

	def test_scale_far_from_the_tags_needs_a_note(self):  # TC-RF-06, AC-125-2
		codes, _names = self.items(self.sheet, 10)
		session = self.session(rfid.COLLECT, codes)
		self.assertBlocked("RFID_TAGS_MISSED", rfid.confirm, session, delivered_by="Hộ lý", weight_kg=6.5)
		self.assertEqual(frappe.db.get_value(rfid.SESSION, session, "status"), rfid.DRAFT)
		result = rfid.confirm(session, delivered_by="Hộ lý", weight_kg=6.5, note="Bao ướt")
		line = frappe.get_doc("Linen Collection", result["collection"]["collection"]).lines[0]
		self.assertEqual((line.qty, line.weight_kg, line.variance_note), (10, 6.5, "Bao ướt"))

	def test_without_scale_weight_is_converted(self):  # AC-125-2
		codes, _names = self.items(self.gown, 4)
		result = rfid.confirm(self.session(rfid.COLLECT, codes), delivered_by="Hộ lý")
		line = frappe.get_doc("Linen Collection", result["collection"]["collection"]).lines[0]
		self.assertEqual((line.qty, line.weight_kg, line.weight_source), (4, 4.0, "Converted"))

	def test_manual_lines_share_the_bag_weight(self):  # A-177 D4, D7, AC-125-6
		plain = make_linen_type(std_weight_kg=1.0).name
		codes, _names = self.items(self.sheet, 10)
		session = self.session(rfid.COLLECT, codes)
		result = rfid.confirm(
			session,
			delivered_by="Hộ lý",
			weight_kg=8,
			lines=[{"linen_type": plain, "qty": 3, "weight_kg": 3}],
		)
		doc = frappe.get_doc("Linen Collection", result["collection"]["collection"])
		rows = {row.entry_source: row for row in doc.lines}
		self.assertEqual((rows["RFID"].qty, rows["RFID"].weight_kg), (10, 5.0))
		self.assertEqual((rows["Manual"].qty, rows["Manual"].weight_kg), (3, 3.0))

	def test_deliverer_is_required(self):
		codes, _names = self.items(self.sheet, 1)
		self.assertBlocked("DELIVERER_NAME_REQUIRED", rfid.confirm, self.session(rfid.COLLECT, codes))

	def test_suspected_missing_item_is_found_when_collected(self):  # FR-M3-15.1
		codes, names = self.items(self.sheet, 1, status=rfid.MISSING, missing_from=rfid.AT_DEPT)
		session = self.session(rfid.COLLECT, codes)
		rfid.confirm(session, delivered_by="Hộ lý")
		events = frappe.get_all(
			rfid.EVENT, filters={"linen_item": names[0], "scan_session": session}, pluck="event_type"
		)
		self.assertEqual(sorted(events), ["Collect", "Found"])
		self.assertEqual(self.item(names[0]).status, rfid.COLLECTED)


class TestIssueAndStockIn(RfidFlowCase):
	@bru("BRU-LIN-010")
	def test_issue_moves_collected_items_and_counts_a_wash(self):  # TC-RF-07, AC-125-3
		codes, names = self.items(self.sheet, 6, status=rfid.COLLECTED, wash_count=3)
		result = self.issue(self.session(rfid.ISSUE, codes))
		doc = frappe.get_doc("Linen Issue", result["issue"]["issue"])
		self.assertEqual(
			(doc.docstatus, doc.kind, doc.entry_mode, doc.recipient_name),
			(1, "Return", "RFID", "RFID Recipient"),
		)
		self.assertEqual(
			[(row.linen_type, row.qty, row.entry_source) for row in doc.lines], [(self.sheet, 6, "RFID")]
		)
		state = self.item(names[0])
		self.assertEqual(
			(state.status, state.wash_count, state.missed_read, state.last_dept),
			(rfid.AT_DEPT, 4, 0, self.ward),
		)
		self.assertTrue(state.first_use_date)
		self.assertEqual(result["washed"], 6)

	@bru("BRU-LIN-010")
	def test_item_still_at_department_counts_and_flags_missed_read(self):  # TC-RF-08
		codes, names = self.items(self.sheet, 1, status=rfid.AT_DEPT, last_dept=self.ward, wash_count=5)
		self.issue(self.session(rfid.ISSUE, codes))
		state = self.item(names[0])
		self.assertEqual((state.wash_count, state.missed_read), (6, 1))

	@bru("BRU-LIN-010")
	def test_clean_stock_issue_does_not_count_a_wash(self):
		codes, names = self.items(self.sheet, 2)
		self.issue(self.session(rfid.ISSUE, codes))
		self.assertEqual(self.item(names[0]).wash_count, 0)

	def test_near_end_of_life_is_counted(self):  # TC-RF-09, FR-M3-14.2
		short = make_rfid_type(std_weight_kg=0.5, max_wash_cycles=10)
		old, _old_items = self.items(short, 1, status=rfid.COLLECTED, wash_count=8)
		young, _young_items = self.items(short, 2, status=rfid.COLLECTED, wash_count=2)
		result = self.issue(self.session(rfid.ISSUE, old + young))
		self.assertEqual([row["washes"] for row in result["near_end_of_life"]], [9])
		doc = frappe.get_doc("Linen Issue", result["issue"]["issue"])
		self.assertEqual(doc.lines[0].near_eol_qty, 1)

	def test_issue_needs_a_valid_recipient_and_changes_nothing_otherwise(self):  # TC-RF-15
		codes, names = self.items(self.sheet, 2, status=rfid.COLLECTED)
		session = self.session(rfid.ISSUE, codes)
		self.assertBlocked("LINEN_RECIPIENT_INVALID", self.issue, session, recipient_card="NOPE")
		self.assertEqual(self.item(names[0]).status, rfid.COLLECTED)
		self.assertEqual(frappe.db.count("Linen Issue", {"scan_session": session}), 0)
		self.assertEqual(frappe.db.get_value(rfid.SESSION, session, "status"), rfid.DRAFT)

	@bru("BRU-LIN-010")
	def test_stock_in_returns_items_to_clean_stock(self):  # AC-125-4
		collected, collected_items = self.items(self.sheet, 3, status=rfid.COLLECTED, wash_count=1)
		at_dept, at_dept_items = self.items(self.sheet, 1, status=rfid.AT_DEPT)
		session = self.session(rfid.STOCK_IN, collected + at_dept)
		result = rfid.confirm(session)
		self.assertEqual((result["items"], result["washed"], result["missed_read"]), (4, 4, 1))
		self.assertEqual(self.item(collected_items[0]).status, rfid.CLEAN)
		self.assertEqual(self.item(collected_items[0]).wash_count, 2)
		self.assertEqual(self.item(at_dept_items[0]).missed_read, 1)
		self.assertFalse(frappe.db.get_value(rfid.SESSION, session, "ref_name"))


class TestConcurrencyAndIntegrity(RfidFlowCase):
	@bru("BRU-LIN-013")
	def test_two_drafts_sharing_tags(self):  # TC-RF-14, AC-125-5
		shared, shared_items = self.items(self.sheet, 10)
		extra, _extra_items = self.items(self.sheet, 5)
		first = self.session(rfid.COLLECT, shared)
		second = self.session(rfid.COLLECT, shared + extra)
		self.assertEqual(rfid.summary(second)["results"], {rfid.OTHER_SESSION: 10, rfid.VALID: 5})
		rfid.confirm(first, delivered_by="Hộ lý")
		result = rfid.confirm(second, delivered_by="Hộ lý")
		self.assertEqual(result["collection"]["total_qty"], 5)
		self.assertEqual(frappe.db.get_value(rfid.ITEM, shared_items[0], "last_session"), first)

	@bru("BRU-LIN-013")
	def test_item_confirmed_elsewhere_after_start_is_left_out(self):  # D15, NFR-RF-07
		codes, names = self.items(self.sheet, 4)
		session = self.session(rfid.COLLECT, codes)
		set_items(
			names[:3], last_session="RS-OTHER", last_confirmed_at=add_to_date(now_datetime(), seconds=1)
		)
		result = rfid.confirm(session, delivered_by="Hộ lý")
		self.assertEqual(result["items"], 1)
		self.assertEqual(result["excluded"][rfid.OTHER_SESSION], 3)

	def test_failure_while_confirming_rolls_everything_back(self):  # TC-RF-15, NFR-RF-06
		codes, names = self.items(self.sheet, 3, status=rfid.AT_DEPT)
		session = self.session(rfid.COLLECT, codes)
		with patch.object(rfid, "write_events", side_effect=RuntimeError("disk full")):
			with self.assertRaises(RuntimeError):
				rfid.confirm(session, delivered_by="Hộ lý")
		self.assertEqual(frappe.db.count("Linen Collection", {"scan_session": session}), 0)
		self.assertEqual(self.item(names[0]).status, rfid.AT_DEPT)
		self.assertEqual(frappe.db.get_value(rfid.SESSION, session, "status"), rfid.DRAFT)

	def test_rfid_documents_cannot_be_cancelled_or_forged(self):  # TC-RF-16, AC-125-6, FR-M3-14.3
		codes, _names = self.items(self.sheet, 2)
		result = rfid.confirm(self.session(rfid.COLLECT, codes), delivered_by="Hộ lý")
		doc = frappe.get_doc("Linen Collection", result["collection"]["collection"])
		with self.assertRaises(BlockedError) as caught:
			doc.cancel()
		self.assertEqual(caught.exception.block.code, "LINEN_RFID_CANCEL_BLOCKED")
		forged = frappe.get_doc(
			{
				"doctype": "Linen Collection",
				"department": self.ward,
				"delivered_by": "Hộ lý",
				"lines": [{"linen_type": self.sheet, "qty": 5, "entry_source": "RFID"}],
			}
		)
		with self.assertRaises(frappe.ValidationError):
			forged.insert()

	def test_confirming_300_tags_within_three_seconds(self):  # AC-125-8, NFR-RF-03
		codes, _names = self.items(self.sheet, 300, status=rfid.COLLECTED)
		session = self.session(rfid.ISSUE, codes)
		started = time.perf_counter()
		result = self.issue(session)
		elapsed = time.perf_counter() - started
		self.assertEqual(result["items"], 300)
		self.assertLess(elapsed, 3.0, f"confirm 300 tags took {elapsed:.2f} s")
