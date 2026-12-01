"""Số chu trình còn lại khi quét bộ ở T1/T5/T7/T8 (FEAT-105 T5, FR-M9-10.2, AC-105-3, điểm chốt b1)."""

import re

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

CYCLES_JS = "public/js/station_cycles.js"
STATIONS = ("station_t1.js", "station_t5.js", "station_t7.js", "station_t8.js")


def _source(name):
	with open(frappe.get_app_path("tracecore", "public", "js", name), encoding="utf-8") as handle:
		return handle.read()


class TestCyclesRemainingHtml(FrappeTestCase):
	def _run(self, body):
		return run_js(self, [CYCLES_JS], [["tcCyclesRemainingHtml"]], body)

	def test_no_limit_shows_nothing(self):
		self.assertEqual(self._run("emit(tcCyclesRemainingHtml(null));"), "")

	def test_ok_shows_remaining_of_limit_with_text_badge(self):
		out = self._run(
			'emit(tcCyclesRemainingHtml({remaining: 250, max_cycles: 300, cycles_used: 50, state: "ok", source: "set"}));'
		)
		self.assertIn('class="tc-cycles-left"', out)
		self.assertIn("tc-badge-g", out)
		self.assertIn("Within par", out)  # trạng thái có chữ, không chỉ màu
		self.assertIn("250", out)
		self.assertIn("300", out)

	def test_warn_blocked_and_override_have_their_own_words(self):
		out = self._run(
			"""emit([
				tcCyclesRemainingHtml({remaining: 5, max_cycles: 300, cycles_used: 295, state: "warn", source: "set"}),
				tcCyclesRemainingHtml({remaining: 0, max_cycles: 300, cycles_used: 300, state: "blocked", source: "set"}),
				tcCyclesRemainingHtml({remaining: 7, max_cycles: 300, cycles_used: 303, state: "override", source: "set",
					override: {name: "PO-0001", extra_cycles: 10, cycles_consumed: 3}}),
			]);"""
		)
		self.assertIn("tc-badge-o", out[0])
		self.assertIn("Near par", out[0])
		self.assertIn("tc-badge-r", out[1])
		self.assertIn("Out of par", out[1])
		self.assertIn("Par override", out[2])
		self.assertIn("7", out[2])
		self.assertIn("PO-0001", out[2])

	def test_instrument_limit_names_the_instrument_and_escapes(self):
		out = self._run(
			"""emit(tcCyclesRemainingHtml({remaining: 20, max_cycles: 100, cycles_used: 80, state: "ok",
				source: "instrument", instrument: "DC-<01>"}));"""
		)
		self.assertIn("DC-&lt;01&gt;", out)
		self.assertNotIn("DC-<01>", out)


class TestStationsShowCyclesRemaining(FrappeTestCase):
	def test_helper_loads_before_the_station_screens(self):
		from tracecore import hooks

		files = hooks.page_js["station"]
		self.assertIn(CYCLES_JS, files)
		for name in STATIONS:
			self.assertLess(files.index(CYCLES_JS), files.index(f"public/js/{name}"), name)

	def test_t1_t5_t7_t8_render_the_scanned_set_cycles(self):
		for name in STATIONS:
			self.assertRegex(_source(name), r"tcCyclesRemainingHtml\(", name)

	def test_style_uses_tokens_and_base_font(self):
		css = open(
			frappe.get_app_path("tracecore", "ui", "page", "station", "station.css"), encoding="utf-8"
		).read()
		block = re.search(r"\.tc-cycles-left \{(.*?)\}", css, re.S)
		self.assertTrue(block, "thiếu .tc-cycles-left")
		self.assertIn("var(--tc-fs-base)", block.group(1))
		self.assertNotRegex(block.group(1), r"#[0-9a-fA-F]{3,6}|\d+px")
