"""4 báo cáo quản trị CSSD: tồn kho thời gian thực, tần suất sử dụng, khấu hao và tuổi thọ, an toàn lưu kho.

FEAT-108, SCR-77, FR-M9-38..41, AC-108-1..6, Amendment A-169.
"""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_months, add_to_date, getdate, now_datetime, today

from tracecore.admin_reports import cssd_reports as cssd
from tracecore.admin_reports import sterilization_log as slog
from tracecore.admin_reports.tests.test_sterilization_log import make_released_load
from tracecore.tests import factories as f
from tracecore.tests.factories import make_user
from tracecore.tests.utils import IsolatedTestCase

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]
SETTINGS = "TraceCore Settings"


def department(name):
	return f.make_department(name)


def issue(pack, dept, days_ago=0):
	"""Gói cấp cho khoa `dept` cách đây `days_ago` ngày: Pack Issued + Issue Note ghi sổ."""
	doc = frappe.get_doc(
		{
			"doctype": "Issue Note",
			"department": dept,
			"issued_at": add_days(now_datetime(), -days_ago),
			"pack_count": 1,
			"recipient_name": "Điều dưỡng khoa",
			"packs": [{"pack": pack.name, "set_unit": pack.set_unit, "set_type": pack.set_type}],
		}
	)
	doc.flags.tc_issuing = True
	doc.flags.ignore_mandatory = True
	doc.insert(ignore_permissions=True)
	doc.submit()
	frappe.db.set_value("Pack", pack.name, {"status": "Issued", "department": dept}, update_modified=False)
	return doc


def usage(pack, dept, days_ago=0):
	doc = frappe.get_doc(
		{
			"doctype": "Usage Record",
			"pack": pack.name,
			"set_unit": pack.set_unit,
			"department": dept,
			"used_at": add_days(now_datetime(), -days_ago),
			"patient_code": "BN12345678",
			"surgery_code": "PT-01",
		}
	)
	doc.flags.tc_usage = True
	doc.flags.ignore_mandatory = True
	doc.insert(ignore_permissions=True)
	doc.submit()
	return doc


REPORT_KINDS = {
	"CSSD Real-time Stock": "cssd_stock",
	"Instrument Usage Frequency": "usage_frequency",
	"Instrument Life and Depreciation": "life_depreciation",
	"Sterile Storage Safety": "storage_safety",
}


class CssdCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user("Administrator")


class TestStock(CssdCase):
	"""FR-M9-38, AC-108-1."""

	def setUp(self):
		super().setUp()
		self.type = f.make_set_type("SKQ").name  # loại bộ riêng của test
		self.shelf_a = f.make_sterile_location("Kệ A108")
		self.shelf_b = f.make_sterile_location("Kệ B108")

	def rows(self, **filters):
		return [row for row in cssd.stock_rows({"set_type": self.type, **filters})]

	def test_sterile_store_by_shelf_with_total_against_par(self):
		near = f.make_stocked_pack(self.type, expiry_days=5, location=self.shelf_a)
		f.make_stocked_pack(self.type, expiry_days=20, location=self.shelf_a)
		f.make_stocked_pack(self.type, expiry_days=9, location=self.shelf_b)
		f.make_stocked_pack(
			self.type, expiry_days=-1, location=self.shelf_b
		)  # quá hạn: không tính tồn dùng được
		f.make_par_level("Instrument Set Type", self.type, par_kind="Sterile Stock", min_qty=4, max_qty=10)
		rows = self.rows()
		shelf_a = next(r for r in rows if r["place"] == self.shelf_a.name)
		self.assertEqual((shelf_a["qty"], shelf_a["place_kind"]), (2, "Sterile Store"))
		self.assertEqual(getdate(shelf_a["nearest_expiry"]), getdate(near.expiry))
		self.assertEqual(shelf_a["place_name"], "Kệ A108")
		total = next(r for r in rows if r["place_kind"] == "Sterile Store" and r.get("is_total"))
		self.assertEqual(total["qty"], 3)
		self.assertEqual((total["min_qty"], total["max_qty"], total["par_status"]), (4, 10, "Below Minimum"))

	def test_released_pack_waits_for_putaway_in_the_store(self):
		f.make_released_pack(set_type=self.type)
		rows = self.rows()
		row = next(r for r in rows if r["place_kind"] == "Sterile Store" and not r["place"])
		self.assertEqual(row["qty"], 1)
		self.assertEqual(row["place_name"], "Awaiting putaway")

	def test_department_rows_compare_with_department_par(self):
		dept = department("Khoa Ngoại 108")
		for _i in range(3):
			issue(f.make_stocked_pack(self.type, expiry_days=12), dept)
		f.make_par_level(
			"Instrument Set Type",
			self.type,
			par_kind="Department Stock",
			department=dept,
			min_qty=1,
			max_qty=2,
		)
		row = next(r for r in self.rows() if r["place_kind"] == "Department")
		self.assertEqual((row["place"], row["qty"], row["par_status"]), (dept, 3, "Above Maximum"))
		self.assertEqual(self.rows(place_kind="Department", department="Khoa khác 108"), [])

	def test_sets_in_processing_by_station_and_awaiting_receipt(self):
		unit = f.make_set_unit(self.type)
		frappe.db.set_value("Set Unit", unit.name, {"status": "Processing", "current_station": "TR-002"})
		other = f.make_set_unit(self.type)
		frappe.db.set_value("Set Unit", other.name, "status", "Awaiting Receipt")
		rows = self.rows()
		station = next(r for r in rows if r["place_kind"] == "Processing")
		self.assertEqual((station["place"], station["qty"]), ("TR-002", 1))
		waiting = next(r for r in rows if r["place_kind"] == "Awaiting Receipt")
		self.assertEqual(waiting["qty"], 1)
		self.assertEqual([r["place_kind"] for r in self.rows(place_kind="Processing")], ["Processing"])

	def test_script_report_labels_places(self):
		from tracecore.admin_reports.report.cssd_real_time_stock import cssd_real_time_stock as report

		f.make_stocked_pack(self.type, location=self.shelf_a)
		columns, rows = report.execute({"set_type": self.type})
		self.assertIn("par_status_label", [c["fieldname"] for c in columns])
		self.assertTrue(rows)
		self.assertTrue(all(r["place_kind_label"] for r in rows))


class TestUsage(CssdCase):
	"""FR-M9-39, AC-108-2."""

	def setUp(self):
		super().setUp()
		f.make_instrument("UF-KEO", value=1000, methods=f.BOM_INSTRUMENT_METHODS)
		self.busy = f.make_set_type("UFA", bom=[("UF-KEO", 1)]).name
		self.idle = f.make_set_type("UFB").name
		self.dept = department("Khoa Ngoại 108")
		self.filters = {"from_date": add_days(today(), -30), "to_date": today()}

	def cycle(self, unit, days_ago):
		pack = f.make_pack(unit, cycle_no=days_ago + 1)
		make_released_load(days_ago=days_ago, packs=[pack])
		return pack

	def rows(self, **filters):
		types = {self.busy, self.idle}
		return [r for r in cssd.usage_rows({**self.filters, **filters}) if r["set_type"] in types]

	def test_cycles_uses_returns_turnover_and_days_per_cycle(self):
		one, two = f.make_set_unit(self.busy), f.make_set_unit(self.busy)
		first = self.cycle(one, 20)
		self.cycle(one, 10)
		self.cycle(one, 2)
		self.cycle(two, 5)
		usage(self.cycle(two, 60), self.dept, days_ago=40)  # ngoài kỳ
		usage(first, self.dept, days_ago=19)
		frappe.db.set_value(
			"Pack", self.cycle(two, 3).name, {"status": "Void", "void_reason": "Returned Unused"}
		)
		f.make_set_unit(self.idle)
		row = next(r for r in self.rows() if r["set_type"] == self.busy)
		self.assertEqual((row["set_count"], row["cycles"], row["uses"], row["returned_unused"]), (2, 5, 1, 1))
		self.assertEqual(row["turnover"], 2.5)
		self.assertEqual(row["avg_cycle_days"], 6.7)  # bộ 1: 10 và 8 ngày; bộ 2: 2 ngày → 20 / 3

	def test_top_n_most_and_least_used(self):
		self.cycle(f.make_set_unit(self.busy), 3)
		f.make_set_unit(self.idle)
		most = self.rows(top_n=0, order="Most Used")
		self.assertEqual([r["set_type"] for r in most], [self.busy, self.idle])
		self.assertEqual([r["rank"] for r in most], sorted(r["rank"] for r in most))
		least = self.rows(top_n=0, order="Least Used")
		self.assertEqual([r["set_type"] for r in least], [self.idle, self.busy])
		self.assertLessEqual(len(cssd.usage_rows({**self.filters, "top_n": 1})), 1)

	def test_filter_by_instrument_and_set_type(self):
		f.make_set_unit(self.busy)
		f.make_set_unit(self.idle)
		self.assertEqual([r["set_type"] for r in self.rows(instrument="UF-KEO", top_n=0)], [self.busy])
		self.assertEqual([r["set_type"] for r in self.rows(set_type=self.idle, top_n=0)], [self.idle])

	def test_period_is_required(self):
		with self.assertRaises(frappe.ValidationError):
			cssd.usage_rows({"from_date": today(), "to_date": add_days(today(), -1)})


class TestLife(CssdCase):
	"""FR-M9-40, AC-108-3."""

	def setUp(self):
		super().setUp()
		f.make_instrument("LD-KEO", value=1000, methods=f.BOM_INSTRUMENT_METHODS)
		self.type = f.make_set_type("LDA", bom=[("LD-KEO", 1)]).name

	def unit(self, used, max_cycles=100, uses=3):
		unit = f.make_set_unit(self.type, max_cycles=max_cycles)
		for i in range(uses):
			make_released_load(days_ago=10 + i, packs=[f.make_pack(unit, cycle_no=i + 1)])
		frappe.db.set_value("Set Unit", unit.name, "cycles_used", used)
		return unit

	def row(self, unit, **filters):
		return next((r for r in cssd.life_rows(filters) if r["set_unit"] == unit.name), None)

	def test_age_remaining_rate_and_expected_end(self):
		unit = self.unit(used=94)
		frappe.db.set_value("Set Unit", unit.name, "creation", add_days(now_datetime(), -400))
		row = self.row(unit)
		self.assertEqual(getdate(row["commissioned_on"]), getdate(add_days(today(), -400)))
		self.assertEqual(row["age_days"], 400)
		self.assertEqual((row["cycles_used"], row["max_cycles"], row["remaining"]), (94, 100, 6))
		self.assertEqual(row["remaining_percent"], 6)
		self.assertEqual(row["cycles_per_month"], 1)
		self.assertEqual(getdate(row["expected_end"]), getdate(add_months(today(), 6)))

	def test_repairs_and_replacements_from_assembly(self):
		unit = self.unit(used=10, uses=0)
		f.make_cycle(unit, passed=("T1", "T2", "T3"))
		record = frappe.get_last_doc("Assembly Record", filters={"set_unit": unit.name})
		frappe.db.sql(
			"update `tabAssembly Line` set disposition = 'Repair', replaced_qty = 2 where parent = %s",
			record.name,
		)
		row = self.row(unit)
		self.assertEqual((row["repairs"], row["replacements"]), (len(record.lines), 2 * len(record.lines)))
		self.assertIsNone(row["expected_end"])  # không dùng 90 ngày: không dự báo

	def test_filter_by_remaining_percent_and_instrument_skips_loaners(self):
		low, high = self.unit(used=95, uses=0), self.unit(used=10, uses=0)
		names = {r["set_unit"] for r in cssd.life_rows({"max_remaining_percent": 20, "set_type": self.type})}
		self.assertIn(low.name, names)
		self.assertNotIn(high.name, names)
		self.assertIsNotNone(self.row(high, instrument="LD-KEO"))
		self.assertIsNone(self.row(high, instrument="KHONG-CO"))
		loaner = f.make_set_unit(self.type, is_loaner=1)
		self.assertIsNone(self.row(loaner))


class TestSafety(CssdCase):
	"""FR-M9-41, AC-108-4, AC-108-5."""

	def setUp(self):
		super().setUp()
		self.type = f.make_set_type("SSQ").name
		self.shelf = f.make_sterile_location("Kệ S108")
		self.dept = department("Khoa Ngoại 108")
		frappe.db.set_single_value(SETTINGS, {"storage_expiring_days": 7, "storage_max_days": 0})

	def rows(self, **filters):
		return {r["cycle_id"]: r for r in cssd.safety_rows({"set_type": self.type, **filters})}

	def test_store_packs_expiring_and_expired(self):
		soon = f.make_stocked_pack(self.type, expiry_days=3, location=self.shelf)
		late = f.make_stocked_pack(self.type, expiry_days=-2, location=self.shelf)
		fine = f.make_stocked_pack(self.type, expiry_days=30, location=self.shelf)
		rows = self.rows()
		self.assertNotIn(fine.name, rows)
		self.assertEqual((rows[soon.name]["problem_code"], rows[soon.name]["days_left"]), ("Expiring", 3))
		self.assertEqual(rows[soon.name]["location_name"], "Kệ S108")
		self.assertEqual(rows[late.name]["problem_code"], "Expired")
		self.assertTrue(rows[late.name]["action"])
		self.assertEqual(next(iter(rows)), late.name)  # quá hạn lên đầu

	def test_expired_pack_voided_overnight_still_waits_for_the_dirty_area(self):
		pack = f.make_stocked_pack(self.type, expiry_days=-1, location=self.shelf)
		frappe.db.set_value("Pack", pack.name, {"status": "Void", "void_reason": "Expired"})
		frappe.db.set_value("Set Unit", pack.set_unit, "status", "Awaiting Receipt")
		self.assertEqual(self.rows()[pack.name]["problem_code"], "Expired")

	def test_department_packs_expired_and_stored_too_long(self):
		frappe.db.set_single_value(SETTINGS, "storage_max_days", 10)
		old = f.make_stocked_pack(self.type, expiry_days=30)
		issue(old, self.dept, days_ago=15)
		gone = f.make_stocked_pack(self.type, expiry_days=-3)
		issue(gone, self.dept, days_ago=1)
		rows = self.rows(place="Department")
		self.assertEqual(
			(rows[old.name]["problem_code"], rows[old.name]["stored_days"]), ("Stored Too Long", 15)
		)
		self.assertEqual(rows[old.name]["department"], self.dept)
		self.assertEqual(rows[gone.name]["problem_code"], "Expired")
		self.assertTrue(all(r["place_kind"] == "Department" for r in rows.values()))

	def test_settings_threshold_and_filter_override(self):
		pack = f.make_stocked_pack(self.type, expiry_days=10, location=self.shelf)
		self.assertNotIn(pack.name, self.rows())
		frappe.db.set_single_value(SETTINGS, "storage_expiring_days", 12)
		self.assertIn(pack.name, self.rows())
		self.assertNotIn(pack.name, self.rows(expiring_days=5))
		self.assertEqual(cssd.thresholds({}), (12, 0))

	def test_store_dashboard_uses_the_setting(self):
		from tracecore.reprocessing import storage

		pack = f.make_stocked_pack(self.type, expiry_days=10, location=self.shelf)
		frappe.db.set_single_value(SETTINGS, "storage_expiring_days", 12)
		self.assertIn(pack.name, [e["cycle_id"] for e in storage.overview()["expiring"]])

	def test_problem_filter(self):
		soon = f.make_stocked_pack(self.type, expiry_days=3, location=self.shelf)
		late = f.make_stocked_pack(self.type, expiry_days=-2, location=self.shelf)
		rows = self.rows(problem="Expired")
		self.assertIn(late.name, rows)
		self.assertNotIn(soon.name, rows)


class TestExportAndAccess(CssdCase):
	"""AC-108-6: xuất PDF chung, quyền xem."""

	def test_kinds_registered_for_pdf(self):
		for report, kind in REPORT_KINDS.items():
			self.assertEqual(slog.KINDS[kind]["report"], report)
		self.assertFalse(slog.has_period("cssd_stock"))
		self.assertTrue(slog.has_period("usage_frequency"))

	def test_generic_print_has_columns_rows_and_signature(self):
		pack = f.make_stocked_pack(
			f.make_set_type("SPQ").name, expiry_days=2, location=f.make_sterile_location("Kệ P108")
		)
		html = slog.render_html("storage_safety", {"set_type": pack.set_type})
		self.assertIn(pack.name, html)
		self.assertIn("Kệ P108", html)
		self.assertIn(getdate(pack.expiry).strftime("%d/%m/%Y"), html)
		self.assertNotIn("PROVISIONAL", html)
		html = slog.render_html("usage_frequency", {"from_date": add_days(today(), -7), "to_date": today()})
		self.assertIn("tc-grid", html)

	def test_export_rpc_skips_period_check_for_snapshot_reports(self):
		from tracecore.v1 import report as rpc

		with patch("frappe.enqueue") as enqueue:
			self.assertTrue(rpc.export("cssd_stock", "{}")["ok"])
			self.assertEqual(enqueue.call_args.kwargs["kind"], "cssd_stock")

	def test_roles(self):
		for report, roles in {
			"CSSD Real-time Stock": {"TC R06"},
			"Sterile Storage Safety": {"TC R06"},
			"Instrument Usage Frequency": set(),
			"Instrument Life and Depreciation": set(),
		}.items():
			got = {r.role for r in frappe.get_doc("Report", report).roles}
			self.assertTrue({"TC R01", "TC R02", "TC R09", "TC R10", "System Manager"} | roles <= got, report)
			self.assertNotIn("TC R08", got)

	def test_r06_runs_stock_report_but_not_usage(self):
		from frappe.desk.query_report import run

		user = make_user("r06-cssd108@example.com", roles=["TC R06"])
		frappe.set_user(user)
		self.assertIn("result", run("CSSD Real-time Stock", filters={}))
		with self.assertRaises(frappe.PermissionError):
			run(
				"Instrument Usage Frequency",
				filters={"from_date": add_days(today(), -7), "to_date": today()},
			)
