"""Việc đang chờ của khu Chất thải y tế trên Page tc-flow (FEAT-115, A-172; FR-M9-47, FR-M9-47.2; AC-115-4, AC-115-5;
BRU-WST-002)."""

import frappe
from frappe.utils import add_days, add_to_date, now_datetime

from tracecore.tests.utils import bru
from tracecore.waste import board, collection, storage
from tracecore.waste.tests.test_handover import CARD, HandoverCase


class BoardCase(HandoverCase):
	def record(self, qty=1, weight=1, waste=None, **line):
		return collection.record(
			self.station,
			self.employee,
			CARD,
			[
				{
					"waste_type": waste or self.waste,
					"qty": qty,
					"weight_kg": weight,
					"weight_source": "Scale",
					**line,
				}
			],
		)

	def containers(self, doc):
		return frappe.get_all(
			"Waste Container", filters={"collection": doc.name}, pluck="name", order_by="name"
		)

	def age(self, container, hours):
		"""Lùi giờ thu gom và hạn lưu `hours` giờ, giữ nguyên thời lượng lưu."""
		row = frappe.db.get_value("Waste Container", container, ["collected_at", "storage_due"], as_dict=True)
		frappe.db.set_value(
			"Waste Container",
			container,
			{
				"collected_at": add_to_date(row.collected_at, hours=-hours),
				"storage_due": add_to_date(row.storage_due, hours=-hours),
			},
		)


class TestCollect(BoardCase):
	def test_lists_todays_collections_with_department_bags_weight_and_receipt(self):
		doc = self.record(qty=3, weight=4.5)
		old = self.record()
		frappe.db.set_value("Waste Collection", old.name, "collected_at", add_days(now_datetime(), -1))
		rows = {row["name"]: row for row in board.today()["collect"]}
		self.assertIn(doc.name, rows)
		self.assertNotIn(old.name, rows)
		row = rows[doc.name]
		self.assertEqual(row["department"], self.department)
		self.assertTrue(row["department_name"])
		self.assertEqual(row["total_containers"], 3)
		self.assertEqual(row["total_weight_kg"], 4.5)
		self.assertTrue(row["collected_at"])
		self.assertFalse(row["acknowledged"])
		collection.acknowledge(doc.name, CARD)
		rows = {row["name"]: row for row in board.today()["collect"]}
		self.assertTrue(rows[doc.name]["acknowledged"])

	def test_held_weight_is_shown(self):
		doc = self.record(misclassified=1, misclass_note="Kim trong túi mềm")
		row = next(row for row in board.today()["collect"] if row["name"] == doc.name)
		self.assertEqual(row["held_kg"], 1)


class TestStore(BoardCase):
	@bru("BRU-WST-002")
	def test_waiting_bags_and_bags_close_to_or_past_the_limit_overdue_first(self):
		waiting = self.containers(self.record())[0]
		fresh, soon, late = self.containers(self.record(qty=3, weight=3))
		for name in (fresh, soon, late):
			storage.store(name, self.location)
		self.age(soon, 40)  # 40/48 giờ ≥ 80 %
		self.age(late, 50)  # quá 48 giờ
		rows = board.today()["store"]
		states = {row["name"]: row["state"] for row in rows}
		self.assertEqual(states.get(waiting), "waiting")
		self.assertEqual(states.get(soon), "due_soon")
		self.assertEqual(states.get(late), "overdue")
		self.assertNotIn(fresh, states)
		self.assertEqual(rows[0]["name"], late)
		row = next(row for row in rows if row["name"] == late)
		self.assertEqual(row["waste_type"], self.waste)
		self.assertTrue(row["storage_due"])


class TestHandover(BoardCase):
	def test_stock_by_type_with_overdue_count(self):
		bags = self.bags(qty=2, weight=4)
		self.bags(qty=1, weight=5, waste=self.general)
		self.age(bags[0], 50)
		rows = {row["waste_type"]: row for row in board.today()["handover"]}
		self.assertEqual(rows[self.waste]["bags"], 2)
		self.assertEqual(rows[self.waste]["weight_kg"], 4)
		self.assertEqual(rows[self.waste]["overdue"], 1)
		self.assertEqual(rows[self.general]["bags"], 1)
		self.assertEqual(rows[self.general]["overdue"], 0)


class TestFollowUp(BoardCase):
	def test_held_bags_with_note(self):
		doc = self.record(misclassified=1, misclass_note="Kim trong túi mềm")
		name = self.containers(doc)[0]
		rows = {row["name"]: row for row in board.today()["held"]}
		self.assertIn(name, rows)
		self.assertEqual(rows[name]["misclass_note"], "Kim trong túi mềm")
		self.assertEqual(rows[name]["department"], self.department)
		self.assertEqual(rows[name]["weight_kg"], 1)
		collection.release_held(name, "Đã phân loại lại", "Administrator")
		self.assertNotIn(name, {row["name"] for row in board.today()["held"]})

	def test_posted_handovers_waiting_for_the_hazardous_document(self):
		pending = self.post(*self.bags(), document_pending=1, hazard_document_no="", hazard_document_scan="")
		done = self.post(*self.bags())
		frappe.db.set_value("Waste Handover", pending.name, "handover_at", add_days(now_datetime(), -3))
		rows = {row["name"]: row for row in board.today()["documents"]}
		self.assertIn(pending.name, rows)
		self.assertNotIn(done.name, rows)
		self.assertEqual(rows[pending.name]["vendor"], self.vendor)
		self.assertTrue(rows[pending.name]["vendor_name"])
		self.assertEqual(rows[pending.name]["days"], 3)


class TestCounts(BoardCase):
	def test_counts_per_rail_item(self):
		self.record(misclassified=1, misclass_note="Sai màu")
		self.bags(qty=2)
		out = board.today()
		self.assertEqual(out["counts"]["collect"], len(out["collect"]))
		self.assertEqual(out["counts"]["store"], len(out["store"]))
		self.assertEqual(out["counts"]["handover"], sum(row["bags"] for row in out["handover"]))
		self.assertEqual(out["counts"]["held"], len(out["held"]))
		self.assertEqual(out["counts"]["documents"], len(out["documents"]))
		self.assertGreaterEqual(out["counts"]["handover"], 2)
		self.assertGreaterEqual(out["counts"]["held"], 1)


del HandoverCase  # chỉ là lớp nền, không chạy lại test của nó ở đây
