"""FEAT-121 (A-173; FR-M9-48.4; AC-121-1): Page tc-ksnk chỉ còn để xem, thao tác làm ở khu KSNK trên trang home."""

import re
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js
from tracecore.ui import ksnk, ksnk_work

SHELL = "public/js/ksnk/ksnk_shell.js"
SOURCE = Path(frappe.get_app_path("tracecore", *SHELL.split("/")))


class TestKsnkViewOnly(FrappeTestCase):
	def test_every_old_screen_points_to_a_home_area(self):
		out = run_js(
			self,
			[SHELL],
			[["TcKsnk"]],
			"emit(TcKsnk.HOME);",
		)
		areas = {area["key"] for area in ksnk_work.AREAS}
		items = {item["slug"] for item in ksnk_work.ITEMS}
		for screen in ksnk.SCREENS:
			self.assertIn(screen["slug"], out, screen["slug"])
			area, item = out[screen["slug"]]
			self.assertIn(area, areas)
			self.assertTrue(item == "today" or item in items, item)

	def test_home_link_opens_the_area_and_item(self):
		out = run_js(
			self,
			[SHELL],
			[["TcKsnk"]],
			"""emit([TcKsnk.homeLink("tuan-thu"), TcKsnk.homeLink("chi-so"), TcKsnk.homeLink("nope")]);""",
		)
		self.assertEqual(out[0], "/app/tracecore/home?ksnk=compliance&item=tuan-thu")
		self.assertEqual(out[1], "/app/tracecore/home?ksnk=program")
		self.assertEqual(out[2], "/app/tracecore/home")

	def test_screens_render_read_only_under_a_view_only_banner(self):
		source = SOURCE.read_text(encoding="utf-8")
		self.assertIn("readOnly: true", source)
		self.assertNotIn("readOnly: !!state.nav.read_only", source)
		self.assertIn("tc-ksnk-viewonly", source)
		self.assertIn("TcKsnk.homeLink(", source)
		# lệnh ghi trên trang chỉ xem bị chặn có thông báo, không gửi lên máy chủ
		self.assertIn("TcKsnk.blockWrites(", source)
		css = (Path(frappe.get_app_path("tracecore", "ui", "page", "tc_ksnk")) / "tc_ksnk.css").read_text(
			encoding="utf-8"
		)
		part = css[css.index("FEAT-121") :]
		self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|(?<![\w-])\d+(?:\.\d+)?px\b", part))
		self.assertIn(".tc-ksnk-screen-body .btn-primary", part)
