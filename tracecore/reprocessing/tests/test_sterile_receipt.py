"""Phiếu nhập kho vô khuẩn, nhập lại kho có checklist, Phiếu xuất kho vô khuẩn (FEAT-107; FR-M2-28, FR-M2-28.1, FR-M2-29..29.3)."""

import csv
from pathlib import Path

import frappe
from frappe.utils import add_days, add_to_date, now_datetime, today

from tracecore.core import step_gate
from tracecore.core.errors import BlockedError
from tracecore.reprocessing import issuing, storage
from tracecore.tests.factories import (
	make_department,
	make_employee,
	make_released_pack,
	make_set_type,
	make_sterile_location,
	make_stocked_pack,
	make_user,
)
from tracecore.tests.utils import IsolatedTestCase

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]

STATION = "TR-006"
T7 = "TR-007"
ALL_TICKS = list(storage.RESTOCK_CHECKLIST)


def blocked(testcase, code, fn, *args, **kwargs):
	with testcase.assertRaises(BlockedError) as caught:
		fn(*args, **kwargs)
	testcase.assertEqual(caught.exception.block.code, code)
	return caught.exception.block


def pack_status(pack):
	return frappe.db.get_value("Pack", pack.name, "status")


def unit(pack):
	return frappe.db.get_value("Set Unit", pack.set_unit, ["status", "active_cycle_id"], as_dict=True)


def set_restock(enabled=1, hours=24):
	frappe.db.set_single_value("TraceCore Settings", {"allow_restock": enabled, "restock_max_hours": hours})


class TestSterileReceipt(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.shelf = make_sterile_location("Kệ NK")
		self.other_shelf = make_sterile_location("Kệ NK 2")

	def test_putaways_of_one_station_and_user_go_into_one_draft_receipt(self):
		first, second = make_released_pack(), make_released_pack()
		a = storage.putaway(first.name, self.shelf.name, STATION)
		b = storage.putaway(second.name, self.shelf.name, STATION)
		self.assertTrue(a["receipt"])
		self.assertEqual(a["receipt"], b["receipt"])
		doc = frappe.get_doc("Sterile Receipt", a["receipt"])
		self.assertTrue(doc.name.startswith("NK-"))
		self.assertEqual((doc.docstatus, doc.receipt_type, doc.station), (0, "Putaway", STATION))
		self.assertEqual([row.pack for row in doc.items], [first.name, second.name])
		row = doc.items[0]
		self.assertEqual((row.location, str(row.expiry)), (self.shelf.name, str(first.expiry)))
		self.assertEqual(row.putaway, a["putaway"])
		self.assertEqual(frappe.db.get_value("Sterile Putaway", a["putaway"], "sterile_receipt"), doc.name)
		self.assertEqual(b["receipt_count"], 2)

	def test_move_between_shelves_is_not_added_to_the_receipt(self):
		pack = make_released_pack()
		first = storage.putaway(pack.name, self.shelf.name, STATION)
		moved = storage.putaway(pack.name, self.other_shelf.name, STATION)
		self.assertIsNone(moved.get("receipt"))
		self.assertEqual(len(frappe.get_doc("Sterile Receipt", first["receipt"]).items), 1)

	def test_other_station_or_user_gets_its_own_receipt(self):
		a = storage.putaway(make_released_pack().name, self.shelf.name, STATION)
		user = make_user("kho2@example.com", roles=["TC R06"])
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")
		b = storage.putaway(make_released_pack().name, self.shelf.name, STATION)
		self.assertNotEqual(a["receipt"], b["receipt"])

	def test_submit_books_the_receipt_and_next_scan_opens_a_new_one(self):
		pack = make_released_pack()
		first = storage.putaway(pack.name, self.shelf.name, STATION)
		result = storage.submit_receipt(first["receipt"], STATION)
		doc = frappe.get_doc("Sterile Receipt", first["receipt"])
		self.assertEqual(doc.docstatus, 1)
		self.assertEqual(doc.pack_count, 1)
		self.assertTrue(doc.submitted_at)
		self.assertIn("TC+Sterile+Receipt", result["print_url"])
		again = storage.putaway(make_released_pack().name, self.shelf.name, STATION)
		self.assertNotEqual(again["receipt"], first["receipt"])

	def test_submit_rejects_booked_receipt(self):
		first = storage.putaway(make_released_pack().name, self.shelf.name, STATION)
		storage.submit_receipt(first["receipt"], STATION)
		blocked(self, "RECEIPT_NOT_DRAFT", storage.submit_receipt, first["receipt"], STATION)

	def test_receipts_lists_open_drafts_of_station_and_user(self):
		first = storage.putaway(make_released_pack().name, self.shelf.name, STATION)
		rows = storage.receipts(STATION)
		self.assertEqual([row["name"] for row in rows], [first["receipt"]])
		self.assertEqual(rows[0]["pack_count"], 1)
		self.assertEqual(rows[0]["receipt_type"], "Putaway")

	def test_receipt_cannot_be_created_outside_the_storage_service(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{"doctype": "Sterile Receipt", "receipt_type": "Putaway", "station": STATION}
			).insert()

	def test_cancel_needs_a_reason_and_keeps_packs_in_stock(self):
		pack = make_released_pack()
		first = storage.putaway(pack.name, self.shelf.name, STATION)
		storage.submit_receipt(first["receipt"], STATION)
		doc = frappe.get_doc("Sterile Receipt", first["receipt"])
		with self.assertRaises(frappe.ValidationError):
			doc.cancel()
		doc.reload()
		doc.cancel_reason = "In nhầm phiếu"
		doc.save()
		doc.cancel()
		self.assertEqual(frappe.db.get_value("Sterile Receipt", doc.name, "docstatus"), 2)
		self.assertEqual(pack_status(pack), "In Sterile Stock")
		self.assertEqual(frappe.db.get_value("Sterile Putaway", first["putaway"], "docstatus"), 1)

	def test_cancel_is_for_r01_r02_only(self):
		first = storage.putaway(make_released_pack().name, self.shelf.name, STATION)
		storage.submit_receipt(first["receipt"], STATION)
		user = make_user("kho3@example.com", roles=["TC R06"])
		doc = frappe.get_doc("Sterile Receipt", first["receipt"])
		doc.cancel_reason = "Sai"
		doc.save()
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")
		doc.flags.ignore_permissions = True  # chỉ kiểm quy tắc vai trò của dịch vụ, không kiểm DocPerm
		with self.assertRaises(frappe.PermissionError):
			doc.cancel()

	def test_print_format_shows_receipt_and_packs(self):
		pack = make_released_pack()
		first = storage.putaway(pack.name, self.shelf.name, STATION)
		storage.submit_receipt(first["receipt"], STATION)
		html = frappe.get_print("Sterile Receipt", first["receipt"], "TC Sterile Receipt")
		self.assertIn(first["receipt"], html)
		self.assertIn(pack.name, html)
		self.assertIn(self.shelf.name, html)


class RestockCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.shelf = make_sterile_location("Kệ nhập lại")
		self.dept = make_department("Khoa Ngoại nhập lại")
		self.set_type = make_set_type("RST").name
		self.recipient = make_employee(first_name="Điều dưỡng nhập lại", department=self.dept)
		self.addCleanup(set_restock, 0, 24)

	def issued(self, expiry_days=30):
		pack = make_stocked_pack(self.set_type, location=self.shelf)
		note = issuing.create(self.dept, T7)["issue_note"]
		issuing.add_pack(note, pack.name, T7)
		issuing.sign(note, self.recipient.tc_card_id, T7)
		issuing.submit(note, T7)
		frappe.db.set_value(
			"Pack", pack.name, "expiry", add_days(today(), expiry_days), update_modified=False
		)
		self.note = note
		return frappe.get_doc("Pack", pack.name)


class TestRestockDisabled(RestockCase):
	def test_restock_is_off_by_default(self):
		self.assertFalse(storage.restock_enabled())

	def test_scanning_returned_pack_when_off_is_blocked_without_change(self):
		set_restock(0)
		pack = self.issued()
		blocked(self, "RESTOCK_DISABLED", storage.scan_pack, pack.name)
		blocked(
			self, "RESTOCK_DISABLED", storage.putaway, pack.name, self.shelf.name, STATION, None, ALL_TICKS
		)
		blocked(self, "RESTOCK_DISABLED", storage.restock_reject, pack.name, [], STATION)
		self.assertEqual(pack_status(pack), "Issued")
		self.assertEqual(unit(pack).status, "At Department")


class TestRestockEnabled(RestockCase):
	def setUp(self):
		super().setUp()
		set_restock(1, 24)

	def test_scan_returns_checklist_with_hours_at_department(self):
		pack = self.issued()
		card = storage.scan_pack(pack.name)
		restock = card["restock"]
		self.assertEqual([item["key"] for item in restock["checklist"]], ALL_TICKS)
		self.assertEqual(restock["department"], self.dept)
		self.assertTrue(restock["hours_ok"])
		self.assertEqual(restock["max_hours"], 24)
		self.assertFalse(restock["expired"])

	def test_full_checklist_returns_pack_to_stock_and_keeps_cycle_id(self):
		pack = self.issued()
		self.assertEqual(issuing.department_stock(self.dept).get(self.set_type), 1)
		result = storage.putaway(pack.name, self.shelf.name, STATION, None, ALL_TICKS)
		self.assertEqual(result["action"], "Return")
		self.assertEqual(pack_status(pack), "In Sterile Stock")
		self.assertEqual(frappe.db.get_value("Pack", pack.name, "location"), self.shelf.name)
		self.assertEqual((unit(pack).status, unit(pack).active_cycle_id), ("Sterile", pack.name))
		self.assertEqual(frappe.db.get_value("Code Registry", pack.name, "status"), "Active")
		self.assertFalse(issuing.department_stock(self.dept).get(self.set_type))
		self.assertEqual(frappe.db.get_value("Sterile Putaway", result["putaway"], "action"), "Return")
		doc = frappe.get_doc("Sterile Receipt", result["receipt"])
		self.assertEqual(doc.receipt_type, "Return")
		self.assertEqual(doc.items[0].from_department, self.dept)
		self.assertIn("package_intact", doc.items[0].checklist)

	def test_missing_checklist_item_is_blocked(self):
		pack = self.issued()
		blocked(
			self,
			"RESTOCK_CHECKLIST_FAILED",
			storage.putaway,
			pack.name,
			self.shelf.name,
			STATION,
			None,
			ALL_TICKS[:2],
		)
		self.assertEqual(pack_status(pack), "Issued")

	def test_pack_too_long_at_department_is_blocked(self):
		pack = self.issued()
		frappe.db.set_value(
			"Issue Note",
			self.note,
			"issued_at",
			add_to_date(now_datetime(), hours=-30),
			update_modified=False,
		)
		self.assertFalse(storage.scan_pack(pack.name)["restock"]["hours_ok"])
		blocked(
			self,
			"RESTOCK_CHECKLIST_FAILED",
			storage.putaway,
			pack.name,
			self.shelf.name,
			STATION,
			None,
			ALL_TICKS,
		)

	def test_expired_pack_is_blocked(self):
		pack = self.issued(expiry_days=-1)
		self.assertTrue(storage.scan_pack(pack.name)["restock"]["expired"])
		blocked(
			self,
			"RESTOCK_CHECKLIST_FAILED",
			storage.putaway,
			pack.name,
			self.shelf.name,
			STATION,
			None,
			ALL_TICKS,
		)

	def test_reject_voids_cycle_id_and_sends_set_to_receipt(self):
		pack = self.issued()
		result = storage.restock_reject(pack.name, ["package_intact"], STATION)
		self.assertEqual(result["status"], "Void")
		row = frappe.db.get_value("Pack", pack.name, ["status", "void_reason"], as_dict=True)
		self.assertEqual((row.status, row.void_reason), ("Void", "Returned Unused"))
		self.assertEqual(frappe.db.get_value("Code Registry", pack.name, "status"), "Disabled")
		self.assertEqual((unit(pack).status, unit(pack).active_cycle_id), ("Awaiting Receipt", None))

	def test_used_pack_is_blocked_with_reason(self):
		pack = self.issued()
		frappe.db.set_value("Pack", pack.name, "status", "Used", update_modified=False)
		blocked(self, "RESTOCK_PACK_USED", storage.scan_pack, pack.name)
		blocked(self, "RESTOCK_PACK_USED", storage.restock_reject, pack.name, [], STATION)

	def test_recalled_pack_is_blocked_with_reason(self):
		pack = self.issued()
		frappe.db.set_value("Pack", pack.name, "status", "Recalled", update_modified=False)
		blocked(self, "RESTOCK_PACK_RECALLED", storage.scan_pack, pack.name)
		blocked(
			self,
			"RESTOCK_PACK_RECALLED",
			storage.putaway,
			pack.name,
			self.shelf.name,
			STATION,
			None,
			ALL_TICKS,
		)


class TestRestockSettings(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(set_restock, 0, 24)

	def test_r01_or_r10_may_switch_restock_and_change_is_audited(self):
		for role in ("TC R01", "TC R10"):
			with self.subTest(role=role):
				user = make_user(f"restock-{role[-3:].lower()}@example.com", roles=[role])
				frappe.set_user(user)
				try:
					self.assertEqual(
						storage.set_restock(1, 12), {"allow_restock": True, "restock_max_hours": 12}
					)
				finally:
					frappe.set_user("Administrator")
				set_restock(0, 24)
		self.assertTrue(frappe.db.exists("Audit Log", {"ref_doctype": "TraceCore Settings", "user": user}))

	def test_other_roles_cannot_switch_restock(self):
		user = make_user("restock-r06@example.com", roles=["TC R06"])
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			storage.set_restock(1, 24)

	def test_max_hours_must_be_positive(self):
		with self.assertRaises(frappe.ValidationError):
			storage.set_restock(1, 0)


class TestStepGateRestock(RestockCase):
	def test_restock_and_return_unused_need_set_at_department(self):
		pack = make_released_pack()
		with self.assertRaises(frappe.ValidationError):
			step_gate.restock(pack.set_unit)
		with self.assertRaises(frappe.ValidationError):
			step_gate.return_unused(pack.set_unit)


class TestIssueNoteLabel(IsolatedTestCase):
	def test_issue_note_is_shown_as_sterile_stock_issue_note(self):
		path = Path(frappe.get_app_path("tracecore", "translations", "vi.csv"))
		with path.open(encoding="utf-8") as handle:
			rows = {(row[0], row[2] if len(row) > 2 else ""): row[1] for row in csv.reader(handle) if row}
		self.assertEqual(rows[("Issue Note", "")], "Phiếu xuất kho vô khuẩn")
		self.assertEqual(rows[("Issue note", "TC Issue Note")], "Phiếu xuất kho vô khuẩn")
		self.assertEqual(rows[("Issue note", "")], "Phiếu xuất kho vô khuẩn")
