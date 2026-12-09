"""Kiểm kê tủ khoa, tra cứu món, thay thẻ, ghi hủy đồ vải RFID (FEAT-127, A-177; FR-M3-11.2, FR-M3-16, FR-M3-18,
FR-M3-20; BRU-LIN-008, BRU-LIN-011; AC-127-1..3; TC-RF-02, TC-RF-11, TC-RF-15)."""

import base64
import io

import frappe
from PIL import Image

from tracecore.core.errors import BlockedError
from tracecore.linen import rfid
from tracecore.linen.tests.rfid_fixtures import epcs, make_rfid_type, set_items, tag_items, ward
from tracecore.tests.factories import LINEN_STATION, make_linen_station
from tracecore.tests.utils import IsolatedTestCase, bru

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]


def png():
	buffer = io.BytesIO()
	Image.new("RGB", (4, 4), (200, 30, 30)).save(buffer, format="PNG")
	return base64.b64encode(buffer.getvalue()).decode()


class RfidInventoryCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		make_linen_station()
		self.ward = ward("Test RFID inventory ward A")
		self.other = ward("Test RFID inventory ward B")
		self.sheet = make_rfid_type(std_weight_kg=0.5)

	def at_ward(self, count, department):
		names = tag_items(self.sheet, epcs(count))
		set_items(names, status=rfid.AT_DEPT, last_dept=department)
		return names

	def code(self, name):
		return frappe.db.get_value(rfid.ITEM, name, "epc")

	def item(self, name):
		return frappe.db.get_value(
			rfid.ITEM, name, ["status", "last_dept", "missing_from", "last_seen_at", "epc"], as_dict=True
		)

	def blocked(self, code, fn, *args, **kwargs):
		with self.assertRaises(BlockedError) as caught:
			fn(*args, **kwargs)
		self.assertEqual(caught.exception.block.code, code)


class TestInventory(RfidInventoryCase):
	def scan_cupboard(self):
		"""Tủ khoa A có 10 món; đọc được 7 món của A và 2 món của khoa B."""
		ours = self.at_ward(10, self.ward)
		theirs = self.at_ward(2, self.other)
		session = rfid.open_session(rfid.INVENTORY, station=LINEN_STATION, department=self.ward)
		rfid.add_reads(session.name, [self.code(name) for name in ours[:7] + theirs])
		return session.name, ours, theirs

	@bru("BRU-LIN-011")
	def test_groups_before_confirm_change_nothing(self):  # AC-127-1, TC-RF-11
		session, ours, theirs = self.scan_cupboard()
		groups = rfid.state(session)["inventory"]
		self.assertEqual(
			(len(groups["match"]), len(groups["missing"]), len(groups["wrong"])),
			(7, 3, 2),
		)
		self.assertEqual({row["linen_item"] for row in groups["missing"]}, set(ours[7:]))
		self.assertEqual({row["linen_item"] for row in groups["wrong"]}, set(theirs))
		self.assertEqual({row["last_dept"] for row in groups["wrong"]}, {self.other})
		self.assertEqual(self.item(ours[9]).status, rfid.AT_DEPT)
		self.assertEqual(self.item(theirs[0]).last_dept, self.other)

	@bru("BRU-LIN-011")
	def test_confirm_changes_only_the_chosen_items(self):  # AC-127-1, FR-M3-16
		session, ours, theirs = self.scan_cupboard()
		result = rfid.confirm(session, mark_missing=ours[7:9], move_here=theirs[:1])
		self.assertEqual(
			(result["matched"], result["marked_missing"], result["moved_here"], result["missing_left"]),
			(7, 2, 1, 1),
		)
		self.assertEqual(
			(self.item(ours[7]).status, self.item(ours[7]).missing_from), (rfid.MISSING, rfid.AT_DEPT)
		)
		self.assertEqual(self.item(ours[9]).status, rfid.AT_DEPT)  # không chọn thì giữ nguyên
		self.assertEqual(
			(self.item(theirs[0]).status, self.item(theirs[0]).last_dept), (rfid.AT_DEPT, self.ward)
		)
		self.assertEqual(self.item(theirs[1]).last_dept, self.other)
		self.assertTrue(self.item(theirs[1]).last_seen_at)  # món đọc được: cập nhật lúc nhìn thấy
		self.assertEqual(frappe.db.count(rfid.EVENT, {"scan_session": session, "event_type": "Inventory"}), 9)
		self.assertEqual(frappe.db.count(rfid.EVENT, {"linen_item": ours[7], "event_type": "Missing"}), 1)
		self.assertEqual(frappe.db.get_value(rfid.SESSION, session, "status"), rfid.CONFIRMED)

	@bru("BRU-LIN-011")
	def test_missing_item_read_in_inventory_is_found(self):  # FR-M3-15.1
		names = self.at_ward(1, self.ward)
		set_items(names, status=rfid.MISSING, missing_from=rfid.AT_DEPT)
		session = rfid.open_session(rfid.INVENTORY, station=LINEN_STATION, department=self.ward)
		rfid.add_reads(session.name, [self.code(names[0])])
		self.assertEqual(len(rfid.state(session.name)["inventory"]["match"]), 1)
		rfid.confirm(session.name)
		self.assertEqual((self.item(names[0]).status, self.item(names[0]).missing_from), (rfid.AT_DEPT, None))
		self.assertEqual(frappe.db.count(rfid.EVENT, {"linen_item": names[0], "event_type": "Found"}), 1)

	def test_choices_outside_the_groups_are_ignored(self):
		session, ours, _theirs = self.scan_cupboard()
		result = rfid.confirm(session, mark_missing=[ours[0]], move_here=[ours[1]])
		self.assertEqual((result["marked_missing"], result["moved_here"]), (0, 0))
		self.assertEqual(self.item(ours[0]).status, rfid.AT_DEPT)

	def test_empty_cupboard_needs_a_choice(self):
		self.at_ward(2, self.ward)
		session = rfid.open_session(rfid.INVENTORY, station=LINEN_STATION, department=self.ward)
		self.blocked("RFID_EMPTY", rfid.confirm, session.name)


class TestTrace(RfidInventoryCase):
	def test_trace_by_epc_or_item_shows_history(self):  # AC-127-2, FR-M3-18
		names = tag_items(self.sheet, epcs(1), owner_dept=self.ward)
		code = self.code(names[0])
		session = rfid.open_session(rfid.ISSUE, station=LINEN_STATION, department=self.ward)
		rfid.add_reads(session.name, [code.lower()])
		by_epc = rfid.trace(code)
		self.assertEqual(by_epc["item"]["name"], names[0])
		self.assertEqual(
			(by_epc["item"]["linen_type"], by_epc["item"]["owner_dept"], by_epc["item"]["status"]),
			(self.sheet, self.ward, rfid.CLEAN),
		)
		self.assertEqual([event["event_type"] for event in by_epc["events"]], [rfid.TAG])
		self.assertEqual(rfid.trace(names[0])["item"]["epc"], code)
		self.blocked("RFID_ITEM_NOT_FOUND", rfid.trace, epcs(1)[0])
		self.blocked("RFID_ITEM_NOT_FOUND", rfid.trace, "")

	def test_items_list_filters(self):
		ours = self.at_ward(3, self.ward)
		self.at_ward(2, self.other)
		rows = rfid.list_items(department=self.ward, status=rfid.AT_DEPT)
		self.assertEqual({row["name"] for row in rows}, set(ours))


class TestRetag(RfidInventoryCase):
	@bru("BRU-LIN-008")
	def test_retag_keeps_history_and_voids_the_old_epc(self):  # AC-127-2, TC-RF-02, FR-M3-11.2
		names = tag_items(self.sheet, epcs(1))
		old = self.code(names[0])
		new = epcs(1)[0]
		result = rfid.retag(names[0], new, note="Thẻ bong")
		self.assertEqual((result["epc"], result["old_epc"]), (new, old))
		self.assertEqual(self.item(names[0]).epc, new)
		trace = rfid.trace(old)  # tra theo EPC cũ vẫn ra món
		self.assertEqual(trace["item"]["name"], names[0])
		self.assertEqual([event["event_type"] for event in trace["events"]], ["Re-tag", rfid.TAG])
		self.assertEqual(trace["events"][0]["old_epc"], old)
		session = rfid.open_session(rfid.TAG, station=LINEN_STATION, linen_type=self.sheet)
		self.assertEqual(
			rfid.add_reads(session.name, [old])["results"], {rfid.EXISTING: 1}
		)  # EPC cũ không dùng lại
		self.blocked("RFID_EPC_IN_USE", rfid.retag, names[0], old)
		other = tag_items(self.sheet, epcs(1))
		self.blocked("RFID_EPC_IN_USE", rfid.retag, names[0], self.code(other[0]))
		self.blocked("RFID_EPC_INVALID", rfid.retag, names[0], "XYZ")
		self.blocked("RFID_ITEM_NOT_FOUND", rfid.retag, "LI-NOPE", epcs(1)[0])


class TestRetire(RfidInventoryCase):
	@bru("BRU-LIN-008")
	def test_retire_records_a_dispose_issue(self):  # AC-127-3, TC-RF-15, FR-M3-20
		names = self.at_ward(1, self.ward)
		result = rfid.retire(names[0], "Rách không vá được", png(), station=LINEN_STATION)
		issue = frappe.get_doc("Linen Issue", result["issue"])
		self.assertEqual(
			(issue.kind, issue.docstatus, issue.department, issue.entry_mode, issue.reason),
			("Dispose", 1, self.ward, "RFID", "Rách không vá được"),
		)
		self.assertEqual(
			[(row.linen_type, row.qty, row.entry_source) for row in issue.lines], [(self.sheet, 1, "RFID")]
		)
		self.assertTrue(issue.evidence)
		item = frappe.db.get_value(
			rfid.ITEM,
			names[0],
			["status", "retired_reason", "retired_photo", "retired_at", "retire_issue"],
			as_dict=True,
		)
		self.assertEqual((item.status, item.retire_issue), (rfid.RETIRED, issue.name))
		self.assertTrue(item.retired_photo and item.retired_at)
		self.assertEqual(
			frappe.db.count(
				rfid.EVENT, {"linen_item": names[0], "event_type": "Retire", "ref_name": issue.name}
			),
			1,
		)
		session = rfid.open_session(rfid.COLLECT, station=LINEN_STATION, department=self.ward)
		self.assertEqual(
			rfid.add_reads(session.name, [self.code(names[0])])["results"], {rfid.RETIRED_TAG: 1}
		)
		self.blocked("RFID_ITEM_RETIRED", rfid.retire, names[0], "Lần nữa", png())
		self.blocked("RFID_ITEM_RETIRED", rfid.retag, names[0], epcs(1)[0])

	def test_retire_needs_reason_photo_and_department(self):
		names = tag_items(self.sheet, epcs(1))  # Kho sạch, không có khoa
		with self.assertRaises(frappe.ValidationError):
			rfid.retire(names[0], " ", png())
		self.blocked("PHOTO_INVALID", rfid.retire, names[0], "Rách", "not-base64")
		self.blocked("RFID_DEPARTMENT_REQUIRED", rfid.retire, names[0], "Rách", png())
		result = rfid.retire(names[0], "Rách", png(), department=self.other)
		self.assertEqual(frappe.db.get_value("Linen Issue", result["issue"], "department"), self.other)
		self.assertEqual(frappe.db.count("Linen Issue", {"reason": "Rách", "docstatus": 1}), 1)
