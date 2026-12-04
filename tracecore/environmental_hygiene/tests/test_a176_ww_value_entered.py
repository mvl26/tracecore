"""A-176 (e): kết quả nước thải bằng 0 là kết quả hợp lệ (FR-M15-10, BRU-ENV-005).

Cột Float của Frappe không phân biệt ô trống với 0, nên `Wastewater Result.value_entered` ghi "ô Giá trị có số". Dòng
được chấm khi ``value_entered`` hoặc ``below_detection``; không có cả hai là Chưa nhập. Báo cáo, lịch "Thiếu thông số",
RPC và patch dữ liệu cũ dùng cùng luật.
"""

import json
import uuid

import frappe

from tracecore.environmental_hygiene import wastewater, wastewater_report
from tracecore.environmental_hygiene import wastewater_schedule as schedule
from tracecore.environmental_hygiene.tests import factories as ef
from tracecore.environmental_hygiene.tests.test_wastewater_monitoring import PASSING, MonitoringCase
from tracecore.tests.utils import bru, request_headers
from tracecore.v1 import wastewater as api


def _rows(doc):
	return {row.parameter: row for row in doc.results}


class TestZeroIsAResult(MonitoringCase):
	@bru("BRU-ENV-005")
	def test_zero_against_upper_limit_passes_and_round_is_complete(self):
		doc = ef.make_monitoring(self.point, {**PASSING, "COD": 0})
		cod = _rows(doc)["COD"]
		self.assertEqual((cod.value, cod.value_entered, cod.result), (0, 1, "Pass"))
		self.assertEqual(doc.overall_result, "Pass")

	@bru("BRU-ENV-005")
	def test_zero_against_lower_limit_fails(self):
		doc = ef.make_monitoring(self.point, {**PASSING, "pH": 0})
		self.assertEqual(_rows(doc)["pH"].result, "Fail")

	@bru("BRU-ENV-005")
	def test_empty_value_is_not_entered(self):
		doc = ef.make_monitoring(self.point, {"pH": 7, "COD": 40, "Salmonella": "KPH"}, submit=False)
		coli = _rows(doc)["Coliforms"]
		self.assertEqual((coli.value_entered, coli.result), (0, None))
		self.assertEqual(doc.overall_result, "Incomplete")

	def test_nonzero_value_without_flag_is_marked_entered(self):
		"""Desk / dữ liệu ghi thẳng không gửi cờ: số khác 0 vẫn là đã nhập."""
		doc = ef.make_monitoring(self.point, PASSING, submit=False)
		for row in doc.results:
			row.value_entered = 0
		doc.save(ignore_permissions=True)
		self.assertEqual(_rows(doc)["COD"].value_entered, 1)
		self.assertEqual(_rows(doc)["COD"].result, "Pass")

	def test_not_detected_clears_value_flag(self):
		doc = ef.make_monitoring(self.point, PASSING, submit=False)
		salmonella = _rows(doc)["Salmonella"]
		self.assertEqual((salmonella.value_entered, salmonella.result), (0, "Pass"))

	def test_measured_rule_on_raw_rows(self):
		self.assertTrue(wastewater.measured({"value": 0, "value_entered": 1}))
		self.assertTrue(wastewater.measured({"value": 0, "below_detection": 1}))
		self.assertFalse(wastewater.measured({"value": 0, "value_entered": 0}))
		self.assertTrue(wastewater.measured({"value": 12}))

	@bru("BRU-ENV-005")
	def test_zero_counts_in_schedule_and_latest_round(self):
		ef.make_monitoring(self.point, {**PASSING, "COD": 0, "Coliforms": 0}, sampled_on="2026-10-20")
		row = next(r for r in schedule.grid(2026, on="2026-11-12") if r["point"] == self.point)
		self.assertEqual(row["periods"][3]["status"], "done")
		latest = api._latest([{"point": self.point}])[0]
		self.assertEqual(latest["missing"], [])

	def test_reports_show_zero_value(self):
		from tracecore.environmental_hygiene.report.wastewater_monitoring_summary import (
			wastewater_monitoring_summary as script,
		)

		ef.make_monitoring(self.point, {**PASSING, "COD": 0}, sampled_on="2026-10-20")
		data = wastewater_report.summary("2026-01-01", "2026-12-31", self.point)
		cod = next(row for row in data["rows"] if row["parameter"] == "COD")
		self.assertEqual(cod["value_entered"], 1)
		self.assertEqual(script._value(cod), frappe.format(0, "Float"))
		exported = api._export_rows(data)
		self.assertIn(0, next(line for line in exported if "COD" in line))
		self.assertEqual(script._value({"below_detection": 0, "value": 0, "value_entered": 0}), "")


class TestRecordRoundZero(MonitoringCase):
	def record(self, results, submit=0):
		frappe.set_user(self.owner)
		with request_headers({"X-Idempotency-Key": str(uuid.uuid4())}):
			return api.record_round(
				point=self.point,
				sampled_on="2026-10-20",
				supplier=self.lab,
				report_no="2611/KQ-QTMT",
				attachment=ef.ATTACHMENT,
				results=json.dumps(results),
				submit=submit,
				client_ts="2026-11-12T09:00:00+07:00",
			)

	@bru("BRU-ENV-005")
	def test_typed_zero_is_entered_and_empty_is_not(self):
		out = self.record(
			[
				{"parameter": "pH", "value": 7.1},
				{"parameter": "COD", "value": 0},
				{"parameter": "Coliforms", "value": ""},
				{"parameter": "Salmonella", "below_detection": 1},
			]
		)
		self.assertTrue(out["ok"])
		rows = _rows(frappe.get_doc("Wastewater Monitoring", out["name"]))
		self.assertEqual((rows["COD"].value_entered, rows["COD"].result), (1, "Pass"))
		self.assertEqual((rows["Coliforms"].value_entered, rows["Coliforms"].result), (0, None))
		self.assertEqual(out["overall_result"], "Incomplete")

	def test_explicit_flag_from_form_wins(self):
		out = self.record(
			[
				{"parameter": "pH", "value": 7.1, "value_entered": 1},
				{"parameter": "COD", "value": 0, "value_entered": 1},
				{"parameter": "Coliforms", "value": 0, "value_entered": 0},
				{"parameter": "Salmonella", "below_detection": 1, "value_entered": 0},
			]
		)
		rows = _rows(frappe.get_doc("Wastewater Monitoring", out["name"]))
		self.assertEqual(rows["COD"].result, "Pass")
		self.assertEqual(rows["Coliforms"].result, None)

	def test_text_value_is_rejected_not_ignored(self):
		out = self.record([{"parameter": "COD", "value": "abc"}])
		self.assertFalse(out["ok"])
		self.assertEqual(out["error"]["code"], "WW_VALUE_INVALID")
		self.assertIn("COD", out["error"]["reason"])


class TestValueEnteredPatch(MonitoringCase):
	def test_old_rows_with_a_value_are_marked_entered_once(self):
		from tracecore.patches.v0_1 import a176_wastewater_value_entered as patch

		doc = ef.make_monitoring(self.point, {"pH": 7.1, "COD": 48, "Salmonella": "KPH"}, submit=False)
		frappe.db.sql("update `tabWastewater Result` set value_entered = 0 where parent = %s", doc.name)
		patch.execute()
		patch.execute()
		flags = {
			row.parameter: row.value_entered
			for row in frappe.get_all(
				"Wastewater Result", filters={"parent": doc.name}, fields=["parameter", "value_entered"]
			)
		}
		self.assertEqual(flags, {"pH": 1, "COD": 1, "Coliforms": 0, "Salmonella": 0})
