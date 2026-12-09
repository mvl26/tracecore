"""A-176 (e): màn nước thải coi 0 là kết quả hợp lệ (FR-M15-10, BRU-ENV-005) - chạy thật trong Node.

Wizard khu Môi trường, màn SCR-67 cũ và form Desk gửi ``value_entered`` = 1 khi ô Giá trị có số (kể cả 0), 0 khi để
trống; bảng kết quả hiện 0 thay vì "Thiếu"; không còn gợi ý "0 = chưa nhập".
"""

from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js
from tracecore.tests.test_env_ksnk_fixes import run
from tracecore.tests.utils import bru


class TestWizardZero(FrappeTestCase):
	@bru("BRU-ENV-005")
	def test_zero_is_judged_and_not_a_bad_value(self):
		out = run(
			self,
			"""const area = makeArea({ "tracecore.v1.wastewater.parameters": { ok: true, data: params } });
			const { st, ww } = await wizard(area);
			Object.assign(st.form, { "v:0": "0", "k:1": true, "v:2": "0" });
			emit({ verdicts: [ww.verdict(st, 0), ww.verdict(st, 2)], bad: ww.badValues(st), counts: ww.counts(st),
				html: ww.recValuesHtml(area, st) });""",
		)
		self.assertEqual(out["verdicts"], ["pass", "fail"])
		self.assertIsNone(out["bad"])
		self.assertEqual(out["counts"], {"pass": 2, "fail": 1, "missing": 0, "bad": 0})
		self.assertNotIn("Not detected instead", out["html"])

	@bru("BRU-ENV-005")
	def test_save_sends_value_entered(self):
		out = run(
			self,
			"""const area = makeArea({ "tracecore.v1.wastewater.parameters": { ok: true, data: params } });
			const { st, ww } = await wizard(area);
			Object.assign(st.form, { "v:0": "0", "k:1": true, "v:2": "" });
			st.rec.step = 3;
			await ww.save(area, st, false);
			const call = area.calls.find((c) => c.method === "tracecore.v1.wastewater.record_round");
			emit(JSON.parse(call.args.results));""",
		)
		self.assertEqual(
			out,
			[
				{"parameter": "TSS", "below_detection": 0, "value": 0, "value_entered": 1},
				{"parameter": "Salmonella", "below_detection": 1, "value": 0, "value_entered": 0},
				{"parameter": "pH", "below_detection": 0, "value": 0, "value_entered": 0},
			],
		)

	def test_latest_table_shows_zero_not_missing(self):
		out = run(
			self,
			"""const ww = P["nuoc-thai"];
			const area = makeArea();
			emit([ww.valueCell(area, { value: 0, value_entered: 1, result: "Pass" }, false),
				ww.valueCell(area, { value: 0, value_entered: 0 }, false)]);""",
		)
		self.assertEqual(out[0], "0")
		self.assertIn("Missing", out[1])


class TestScr67Zero(FrappeTestCase):
	def _run(self, body):
		return run_js(self, ["public/js/ksnk/scr_67_nuoc_thai.js"], [["TcKsnkScr67"]], body)

	@bru("BRU-ENV-005")
	def test_zero_is_judged_like_the_server(self):
		out = self._run(
			"""const j = TcKsnkScr67.judge;
			emit([j({ max_value: 100 }, "0", false), j({ min_value: 6, max_value: 9 }, "0", false),
				j({ max_value: 100 }, "", false), TcKsnkScr67.entry("0", false), TcKsnkScr67.entry("", false),
				TcKsnkScr67.entry("12,5", false), TcKsnkScr67.entry("", true), TcKsnkScr67.entry("abc", false)]);"""
		)
		self.assertEqual(out[:3], ["pass", "fail", "none"])
		self.assertEqual(
			out[3:],
			[
				{"below_detection": 0, "value": 0, "value_entered": 1},
				{"below_detection": 0, "value": 0, "value_entered": 0},
				{"below_detection": 0, "value": 12.5, "value_entered": 1},
				{"below_detection": 1, "value": 0, "value_entered": 0},
				# chữ gửi nguyên văn để server chặn WW_VALUE_INVALID, không thành Chưa nhập
				{"below_detection": 0, "value": "abc", "value_entered": 1},
			],
		)

	def test_result_cell_shows_zero(self):
		out = self._run(
			"""emit([TcKsnkScr67.resultCell({ value: 0, value_entered: 1, result: "Pass" }, false, esc),
				TcKsnkScr67.resultCell({ value: 0, value_entered: 0 }, false, esc)]);"""
		)
		self.assertIn(">0<", out[0])
		self.assertIn("Missing", out[1])


class TestDeskForm(FrappeTestCase):
	def test_value_entered_field_is_hidden_check(self):
		meta = frappe.get_meta("Wastewater Result")
		field = meta.get_field("value_entered")
		self.assertEqual((field.fieldtype, field.hidden), ("Check", 1))
		self.assertNotIn("0 =", meta.get_field("value").description or "")

	def test_desk_grid_sets_value_entered_from_value(self):
		"""Form Desk (mở bản nháp): ô Giá trị đổi → cờ theo ô có số hay trống (Float trống của Desk là null)."""
		source = Path(
			frappe.get_app_path(
				"tracecore",
				"environmental_hygiene",
				"doctype",
				"wastewater_monitoring",
				"wastewater_monitoring.js",
			)
		).read_text()
		self.assertIn('frappe.ui.form.on("Wastewater Result"', source)
		self.assertIn("value_entered", source)
		self.assertIn("row.value_entered || row.value || row.below_detection", source)
