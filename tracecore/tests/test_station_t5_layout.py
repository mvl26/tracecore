"""Bố cục dòng gói ở T5: không đè chữ khi có khối số chu trình (FEAT-105) và khi màn hẹp."""

import re

import frappe
from frappe.tests.utils import FrappeTestCase


def _css():
	path = frappe.get_app_path("tracecore", "ui", "page", "station", "station.css")
	with open(path, encoding="utf-8") as handle:
		return handle.read()


def _js():
	with open(frappe.get_app_path("tracecore", "public", "js", "station_t5.js"), encoding="utf-8") as handle:
		return handle.read()


def _block(css, selector):
	match = re.search(re.escape(selector) + r"\s*\{(.*?)\}", css, re.S)
	return match.group(1) if match else ""


class TestT5PackLayout(FrappeTestCase):
	def test_every_child_of_a_pack_row_has_its_own_class(self):
		# phần tử không có lớp sẽ rơi vào ô lưới kế tiếp → đẩy lệch các ô khác
		js = _js()
		for cls in ("tc-t5-pack-id", "tc-t5-pack-info", "tc-t5-pack-remove"):
			self.assertIn(cls, js, cls)

	def test_children_are_placed_explicitly_and_gates_take_a_full_row(self):
		css = _css()
		self.assertIn("grid-column", _block(css, ".tc-t5-pack .tc-cycles-left"))
		self.assertIn("1 / -1", _block(css, ".tc-t5-pack .tc-gates"))
		remove = _block(css, ".tc-t5-pack-remove")
		self.assertIn("grid-column", remove)
		self.assertIn("grid-row", remove)

	def test_long_codes_and_badges_wrap_instead_of_spilling(self):
		css = _css()
		for selector in (".tc-t5-pack-id", ".tc-t5-pack-info"):
			block = _block(css, selector)
			self.assertIn("overflow-wrap: anywhere", block, selector)
			self.assertIn("min-width: 0", block, selector)
		self.assertIn("white-space: normal", _block(css, ".tc-t5-pack .tc-badge"))

	def test_narrow_screen_switches_to_two_columns(self):
		css = _css()
		match = re.search(r"@media \(max-width: 1100px\)\s*\{(.*?)\n\}", css, re.S)
		self.assertTrue(match, "thiếu breakpoint màn hẹp cho dòng gói T5")
		self.assertIn(".tc-t5-pack", match.group(1))
