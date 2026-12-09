"""Thất lạc, đối chiếu và hao hụt đồ vải RFID (FEAT-126, A-177; FR-M3-15, .1, .2, FR-M3-19; BRU-LIN-011, BRU-LIN-012;
AC-126-1..3; TC-RF-10)."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_to_date, now_datetime, today

from tracecore.linen import reconcile, rfid
from tracecore.linen.report.linen_rfid_loss import linen_rfid_loss
from tracecore.linen.tests.rfid_fixtures import epcs, make_rfid_type, set_items, tag_items, ward
from tracecore.tests.factories import LINEN_STATION, make_linen_station, make_linen_type
from tracecore.tests.utils import IsolatedTestCase, bru

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]


class RfidLossCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		make_linen_station()
		self.ward = ward("Test RFID loss ward A")
		self.other = ward("Test RFID loss ward B")
		self.sheet = make_rfid_type(std_weight_kg=0.5, max_wash_cycles=10)

	def items(self, count, days_ago=0, **values):
		names = tag_items(self.sheet, epcs(count))
		values.setdefault("last_seen_at", add_to_date(now_datetime(), days=-days_ago))
		set_items(names, **values)
		return names

	def status(self, name):
		return frappe.db.get_value(rfid.ITEM, name, ["status", "missing_from"], as_dict=True)


class TestMissingJob(RfidLossCase):
	@bru("BRU-LIN-011")
	def test_items_not_read_for_too_long_become_suspected_missing(self):  # TC-RF-10, AC-126-1
		stale_a = self.items(2, 15, status=rfid.AT_DEPT, last_dept=self.ward)
		stale_b = self.items(1, 15, status=rfid.AT_DEPT, last_dept=self.other)
		fresh = self.items(1, 10, status=rfid.AT_DEPT, last_dept=self.ward)
		collected = self.items(1, 8, status=rfid.COLLECTED, last_dept=self.ward)
		clean = self.items(1, 60, status=rfid.CLEAN)
		with patch.object(rfid.notification, "emit") as emit:
			result = rfid.run_missing()
		self.assertEqual(result[self.ward], 3)
		self.assertEqual(result[self.other], 1)
		self.assertEqual(self.status(stale_a[0]), {"status": rfid.MISSING, "missing_from": rfid.AT_DEPT})
		self.assertEqual(self.status(collected[0]), {"status": rfid.MISSING, "missing_from": rfid.COLLECTED})
		self.assertEqual(self.status(fresh[0]).status, rfid.AT_DEPT)
		self.assertEqual(self.status(clean[0]).status, rfid.CLEAN)
		self.assertEqual(self.status(stale_b[0]).status, rfid.MISSING)
		self.assertEqual(
			frappe.db.count(
				rfid.EVENT, {"linen_item": stale_a[0], "event_type": "Missing", "department": self.ward}
			),
			1,
		)
		subjects = [call.kwargs["subject"] for call in emit.call_args_list]
		self.assertEqual(
			len([subject for subject in subjects if self.ward in subject]), 1
		)  # một thông báo gộp mỗi khoa
		self.assertEqual({call.args[0] for call in emit.call_args_list}, {"LINEN_RFID_MISSING"})
		with patch.object(rfid.notification, "emit") as again:
			self.assertEqual(rfid.run_missing(), {})  # món đã thất lạc không bị đánh dấu lại
		again.assert_not_called()

	@bru("BRU-LIN-011")
	def test_found_when_read_again(self):  # FR-M3-15.1, TC-RF-10
		names = self.items(1, 20, status=rfid.AT_DEPT, last_dept=self.ward)
		with patch.object(rfid.notification, "emit"):
			rfid.run_missing()
		code = frappe.db.get_value(rfid.ITEM, names[0], "epc")
		session = rfid.open_session(rfid.COLLECT, station=LINEN_STATION, department=self.ward)
		self.assertEqual(rfid.add_reads(session.name, [code])["results"], {rfid.VALID: 1})
		rfid.confirm(session.name, delivered_by="Hộ lý")
		self.assertEqual(self.status(names[0]), {"status": rfid.COLLECTED, "missing_from": None})
		self.assertEqual(frappe.db.count(rfid.EVENT, {"linen_item": names[0], "event_type": "Found"}), 1)

	def test_thresholds_come_from_settings(self):
		frappe.db.set_single_value("Linen RFID Settings", "missing_days_at_dept", 30)
		names = self.items(1, 20, status=rfid.AT_DEPT, last_dept=self.ward)
		with patch.object(rfid.notification, "emit"):
			rfid.run_missing()
		self.assertEqual(self.status(names[0]).status, rfid.AT_DEPT)


class TestReconcileWithRfid(RfidLossCase):
	@bru("BRU-LIN-012")
	def test_reconcile_counts_rfid_apart_and_checks_5_percent_on_manual_lines(self):  # AC-126-2
		codes = epcs(20)
		tag_items(self.sheet, codes)
		session = rfid.open_session(rfid.COLLECT, station=LINEN_STATION, department=self.ward)
		rfid.add_reads(session.name, codes)
		rfid.confirm(session.name, delivered_by="Hộ lý")  # 20 chiếc RFID thu, chưa trả
		plain = make_linen_type(std_weight_kg=0.5).name
		frappe.get_doc(
			{
				"doctype": "Linen Collection",
				"department": self.ward,
				"delivered_by": "Hộ lý",
				"lines": [{"linen_type": plain, "qty": 10, "weight_kg": 5}],
			}
		).insert().submit()
		missing = tag_items(self.sheet, epcs(2))
		set_items(missing, status=rfid.MISSING, last_dept=self.ward, missing_from=rfid.AT_DEPT)
		rows = {row["linen_type"]: row for row in reconcile.rows(self.ward, None, today(), today())}
		self.assertEqual(
			(rows[self.sheet]["collected"], rows[self.sheet]["rfid_collected"], rows[self.sheet]["variance"]),
			(20, 20, 0),
		)
		self.assertEqual(rows[self.sheet]["rfid_missing"], 2)
		self.assertEqual((rows[plain]["variance"], rows[plain]["variance_pct"]), (10, 100.0))
		entry = reconcile.flows(self.ward, self.sheet)[(self.ward, self.sheet)]
		self.assertFalse(reconcile.over_variance(entry))  # 20 chiếc RFID chưa trả không làm lệch 5 %
		balance = {row["linen_type"]: row for row in reconcile.balance(self.ward)}
		self.assertEqual(
			(
				balance[self.sheet]["rfid_collected"],
				balance[self.sheet]["rfid_issued"],
				balance[self.sheet]["rfid_missing"],
			),
			(20, 0, 2),
		)

	def test_reconciliation_report_has_rfid_columns(self):
		from tracecore.linen.report.linen_reconciliation import linen_reconciliation

		columns, data, *_rest = linen_reconciliation.execute({"from_date": today(), "to_date": today()})
		fields = [column["fieldname"] for column in columns]
		self.assertTrue({"rfid_collected", "rfid_issued", "rfid_missing"} <= set(fields))
		self.assertIn("rfid_missing", data[-1])


class TestLossReport(RfidLossCase):
	@bru("BRU-LIN-012")
	def test_loss_by_department(self):  # AC-126-3, FR-M3-19
		in_use = self.items(8, 1, status=rfid.AT_DEPT, last_dept=self.ward, wash_count=4)
		set_items(in_use[:2], status=rfid.MISSING, missing_from=rfid.AT_DEPT)
		set_items(in_use[2:3], wash_count=9)  # 90 % của 10 lần giặt
		with patch.object(rfid.notification, "emit"):
			rfid.run_missing()
		stale = self.items(1, 20, status=rfid.AT_DEPT, last_dept=self.ward, wash_count=4)
		with patch.object(rfid.notification, "emit"):
			rfid.run_missing()
		columns, data, _message, _chart, summary = linen_rfid_loss.execute(
			{"department": self.ward, "from_date": today(), "to_date": today()}
		)
		row = next(row for row in data if row["department"] == self.ward)
		self.assertEqual((row["items"], row["missing"], row["missing_in_period"]), (9, 3, 1))
		self.assertEqual(row["loss_pct"], round(100 * 3 / 9, 1))
		self.assertEqual(row["near_eol"], 1)
		self.assertEqual(row["avg_washes"], round((4 * 8 + 9) / 9, 1))
		self.assertEqual(data[-1]["items"], 9)
		self.assertEqual((len(columns), len(stale)), (8, 1))
		self.assertEqual(summary[1]["value"], 3)

	def test_empty_period_gives_zero_total(self):  # AC-126-3
		frappe.db.delete(rfid.EVENT)
		frappe.db.delete(rfid.ITEM)
		_columns, data, *_rest = linen_rfid_loss.execute(
			{"from_date": add_days(today(), -40), "to_date": add_days(today(), -30)}
		)
		self.assertEqual(len(data), 1)
		self.assertEqual((data[0]["items"], data[0]["missing"], data[0]["loss_pct"]), (0, 0, 0))

	def test_report_roles(self):
		roles = set(frappe.get_all("Has Role", filters={"parent": "Linen RFID Loss"}, pluck="role"))
		self.assertEqual(roles, {"TC R01", "TC R02", "TC R07", "TC R09", "System Manager"})
