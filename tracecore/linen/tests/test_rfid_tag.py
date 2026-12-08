"""Đồ vải RFID — nền và phiên Gán thẻ (FEAT-123, A-177; FR-M3-01.1, FR-M3-11, .1, FR-M3-12, .1; BRU-LIN-008;
AC-123-1..4; TC-RF-01, TC-RF-02, TC-RF-03)."""

import frappe

from tracecore.core.errors import BlockedError
from tracecore.linen import rfid
from tracecore.linen.tests.rfid_fixtures import epcs, make_rfid_type, tag_items, ward
from tracecore.tests.factories import make_linen_type
from tracecore.tests.utils import IsolatedTestCase, assert_permission_matrix, bru

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]


class TestRfidTagging(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.sheet = make_rfid_type(std_weight_kg=0.6)

	def assertBlocked(self, code, fn, *args, **kwargs):
		with self.assertRaises(BlockedError) as caught:
			fn(*args, **kwargs)
		self.assertEqual(caught.exception.block.code, code)

	@bru("BRU-LIN-008")
	def test_tag_session_creates_clean_items_with_events(self):  # TC-RF-01, AC-123-1
		department = ward()
		codes = epcs(50)
		session = rfid.open_session(rfid.TAG, linen_type=self.sheet, owner_dept=department)
		summary = rfid.add_reads(session.name, codes)
		self.assertEqual(summary["total"], 50)
		self.assertEqual(summary["results"], {rfid.NEW: 50})
		self.assertEqual([(row["linen_type"], row["qty"]) for row in summary["types"]], [(self.sheet, 50)])

		result = rfid.confirm(session.name)
		self.assertEqual((result["created"], result["existing"]), (50, 0))
		items = frappe.get_all(
			"Linen Item",
			filters={"epc": ["in", codes]},
			fields=["name", "status", "wash_count", "linen_type", "owner_dept", "last_session"],
		)
		self.assertEqual(len(items), 50)
		self.assertEqual(
			{(row.status, row.wash_count, row.linen_type, row.owner_dept, row.last_session) for row in items},
			{(rfid.CLEAN, 0, self.sheet, department, session.name)},
		)
		self.assertRegex(items[0].name, r"^LI-\d{8}$")
		self.assertEqual(
			frappe.db.count(
				"Linen Item Event", {"linen_item": ["in", [row.name for row in items]], "event_type": "Tag"}
			),
			50,
		)
		self.assertEqual(frappe.db.get_value("RFID Scan Session", session.name, "status"), rfid.CONFIRMED)

	@bru("BRU-LIN-008")
	def test_known_tags_go_to_the_existing_group(self):  # TC-RF-02, FR-M3-11.1, AC-123-2
		old = epcs(5)
		tag_items(self.sheet, old)
		fresh = epcs(3)
		session = rfid.open_session(rfid.TAG, linen_type=self.sheet)
		summary = rfid.add_reads(session.name, old + fresh)
		self.assertEqual(summary["results"], {rfid.EXISTING: 5, rfid.NEW: 3})
		result = rfid.confirm(session.name)
		self.assertEqual((result["created"], result["existing"]), (3, 5))
		self.assertEqual(frappe.db.count("Linen Item", {"epc": ["in", old + fresh]}), 8)

	@bru("BRU-LIN-008")
	def test_voided_or_retired_tag_is_never_reused(self):  # BRU-LIN-008: EPC đã vô hiệu không dùng lại
		retired, voided = epcs(1)[0], epcs(1)[0]
		item = tag_items(self.sheet, [retired])[0]
		frappe.db.set_value("Linen Item", item, "status", rfid.RETIRED)
		frappe.get_doc(
			{
				"doctype": "Linen Item Event",
				"linen_item": item,
				"epc": retired,
				"old_epc": voided,
				"event_type": "Re-tag",
				"event_at": frappe.utils.now_datetime(),
			}
		).insert(ignore_permissions=True)
		session = rfid.open_session(rfid.TAG, linen_type=self.sheet)
		summary = rfid.add_reads(session.name, [retired, voided])
		self.assertEqual(summary["results"], {rfid.EXISTING: 2})
		self.assertEqual(rfid.confirm(session.name)["created"], 0)

	def test_tagging_needs_a_type_with_rfid(self):  # AC-123-3
		plain = make_linen_type(std_weight_kg=0.5).name
		self.assertBlocked("RFID_TYPE_NOT_TRACKED", rfid.open_session, rfid.TAG, linen_type=plain)
		self.assertBlocked("RFID_TYPE_NOT_TRACKED", rfid.open_session, rfid.TAG, linen_type=None)

	def test_epc_is_normalised_and_bad_epc_rejected(self):  # API-M3 quy ước EPC
		self.assertEqual(rfid.normalize_epc(" e280 1191 a503 0064 c8a1 f0b2 "), "E2801191A5030064C8A1F0B2")
		self.assertEqual(len(rfid.normalize_epc("a" * 32)), 32)
		for bad in ("XYZ", "E2801191A5030064C8A1F0B", "G" * 24, "", None, 123):
			self.assertBlocked("RFID_EPC_INVALID", rfid.normalize_epc, bad)
		session = rfid.open_session(rfid.TAG, linen_type=self.sheet)
		self.assertBlocked("RFID_EPC_INVALID", rfid.add_reads, session.name, [epcs(1)[0], "nope"])
		self.assertEqual(rfid.summary(session.name)["total"], 0)  # cả lần gửi bị từ chối

	def test_same_tag_read_again_only_counts_reads(self):  # TC-RF-03, FR-M3-12.1
		code = epcs(1)[0]
		session = rfid.open_session(rfid.TAG, linen_type=self.sheet)
		rfid.add_reads(session.name, [{"epc": code, "count": 6, "rssi": -60}])
		summary = rfid.add_reads(session.name, [{"epc": code.lower(), "count": 2, "rssi": -52}, code])
		self.assertEqual(summary["total"], 1)
		row = frappe.db.get_value(
			"RFID Scan Tag", {"parent": session.name}, ["read_count", "rssi_max"], as_dict=True
		)
		self.assertEqual((row.read_count, row.rssi_max), (9, -52))

	def test_closed_or_unknown_session_rejects_reads(self):
		session = rfid.open_session(rfid.TAG, linen_type=self.sheet)
		rfid.add_reads(session.name, epcs(2))
		rfid.confirm(session.name)
		self.assertBlocked("RFID_SESSION_CLOSED", rfid.add_reads, session.name, epcs(1))
		self.assertBlocked("RFID_SESSION_CLOSED", rfid.confirm, session.name)
		self.assertBlocked("RFID_SESSION_NOT_FOUND", rfid.add_reads, "RS-NOPE", epcs(1))

	def test_cancelled_session_changes_nothing(self):
		codes = epcs(4)
		session = rfid.open_session(rfid.TAG, linen_type=self.sheet)
		rfid.add_reads(session.name, codes)
		rfid.cancel(session.name)
		self.assertEqual(frappe.db.get_value("RFID Scan Session", session.name, "status"), rfid.CANCELLED)
		self.assertEqual(frappe.db.count("Linen Item", {"epc": ["in", codes]}), 0)
		self.assertBlocked("RFID_SESSION_CLOSED", rfid.cancel, session.name)

	def test_empty_tag_session_cannot_be_confirmed(self):
		session = rfid.open_session(rfid.TAG, linen_type=self.sheet)
		self.assertBlocked("RFID_EMPTY", rfid.confirm, session.name)

	def test_session_reference_is_unique_and_reused_while_draft(self):
		first = rfid.open_session(rfid.TAG, linen_type=self.sheet, session_ref="RP-01-20261208-0001")
		again = rfid.open_session(rfid.TAG, linen_type=self.sheet, session_ref="RP-01-20261208-0001")
		self.assertEqual(first.name, again.name)
		self.assertRegex(first.name, r"^RS-\d{4}-\d{5}$")

	def test_item_events_are_append_only(self):  # AC-123-4, NFR-RF-06
		item = tag_items(self.sheet, epcs(1))[0]
		event = frappe.get_doc("Linen Item Event", {"linen_item": item})
		event.note = "sửa"
		with self.assertRaises(frappe.PermissionError):
			event.save(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("Linen Item Event", event.name, ignore_permissions=True)

	def test_items_and_sessions_cannot_be_deleted(self):  # AC-123-4
		item = tag_items(self.sheet, epcs(1))[0]
		session = frappe.db.get_value("Linen Item", item, "last_session")
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("Linen Item", item)
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("RFID Scan Session", session)

	def test_linen_type_has_rfid_fields(self):  # FR-M3-01.1 sửa
		doc = frappe.get_doc("Linen Type", self.sheet)
		self.assertEqual((doc.rfid_tracked, doc.max_wash_cycles), (1, 100))
		for doctype in ("Linen Collection", "Linen Issue"):
			self.assertTrue(frappe.get_meta(doctype).has_field("entry_mode"), doctype)
			self.assertTrue(frappe.get_meta(doctype).has_field("scan_session"), doctype)
		self.assertTrue(frappe.get_meta("Linen Collection Line").has_field("entry_source"))
		self.assertTrue(frappe.get_meta("Linen Issue Line").has_field("near_eol_qty"))

	def test_permissions_follow_the_matrix(self):
		for doctype in (
			"Linen Item",
			"Linen Item Event",
			"RFID Scan Session",
			"RFID Read Point",
			"Linen RFID Settings",
		):
			assert_permission_matrix(self, doctype)
