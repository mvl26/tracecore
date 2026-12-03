"""Khu KSNK trên trang home (FEAT-116, A-173; FR-M9-48, FR-M9-48.1; AC-116-1, AC-116-3, AC-116-4)."""

from unittest.mock import patch

import frappe

from tracecore.admin_reports import ic_board
from tracecore.tests import factories
from tracecore.tests.utils import IsolatedTestCase
from tracecore.ui import ksnk, ksnk_work


def _items(result, area):
	found = next((row for row in result["areas"] if row["key"] == area), None)
	return [item["slug"] for item in found["items"]] if found else []


class TestKsnkWorkRegistry(IsolatedTestCase):
	def test_items_belong_to_known_areas_and_screens(self):
		areas = {area["key"] for area in ksnk_work.AREAS}
		screens = {screen["slug"] for screen in ksnk.SCREENS}
		slugs = set()
		for item in ksnk_work.ITEMS:
			self.assertIn(item["area"], areas)
			self.assertNotIn(item["slug"], slugs)
			slugs.add(item["slug"])
			# mục lấy vai trò từ màn SCR tương ứng, hoặc khai vai trò riêng (mục trạm AUDIT)
			self.assertTrue(item.get("screen") in screens or item.get("roles"), item["slug"])

	def test_compliance_area_has_the_five_items_in_order(self):
		slugs = [item["slug"] for item in ksnk_work.ITEMS if item["area"] == "compliance"]
		self.assertEqual(slugs, ["ghi-phieu", "ve-sinh-tay", "tuan-thu", "mau-phieu", "hoa-chat"])

	def test_rare_items_go_to_the_setup_tab_and_every_item_has_a_hint(self):  # demo v2
		setup = [item["slug"] for item in ksnk_work.ITEMS if item.get("setup")]
		self.assertEqual(setup, ["mau-phieu", "hoa-chat", "tu-danh-gia", "ho-so", "mau-so"])
		for item in ksnk_work.ITEMS:
			self.assertTrue(item.get("hint"), item["slug"])
			self.assertTrue(item.get("setup") or item.get("tab"), item["slug"])

	def test_audit_roles_match_the_station_rpc(self):
		from tracecore.v1._common import AUDIT_ROLES

		self.assertEqual(set(ksnk_work.AUDIT_ROLES), set(AUDIT_ROLES))

	def test_area_of_link_reads_the_screen_slug(self):
		self.assertEqual(ksnk_work.item_of_link("/app/tc-ksnk/tuan-thu"), "tuan-thu")
		self.assertEqual(ksnk_work.item_of_link("/app/tc-ksnk/hoa-chat?period=2026-12"), "hoa-chat")
		self.assertIsNone(ksnk_work.item_of_link("/app/ward-daily-census"))
		self.assertIsNone(ksnk_work.item_of_link(""))


class TestKsnkWorkAreas(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.users = {
			code: factories.make_user(f"ksnk-work-{code.lower()}@example.com", [f"TC {code}"])
			for code in ("R01", "R02", "R03", "R08", "R09", "R11", "R13")
		}
		# Việc hôm nay đọc hook của mọi module: test chỉ kiểm cách gộp nên cho hook trả rỗng
		self.no_todos = patch.object(ic_board, "todos", return_value=[])
		self.no_badges = patch.object(ksnk, "_badges", return_value={})
		self.no_todos.start()
		self.no_badges.start()
		self.addCleanup(self.no_todos.stop)
		self.addCleanup(self.no_badges.stop)

	def test_head_of_ic_sees_every_compliance_item(self):
		result = ksnk_work.areas(self.users["R01"])
		self.assertEqual(
			_items(result, "compliance"), ["ghi-phieu", "ve-sinh-tay", "tuan-thu", "mau-phieu", "hoa-chat"]
		)
		area = next(row for row in result["areas"] if row["key"] == "compliance")
		self.assertTrue(area["label"])
		self.assertTrue(area["description"])
		first = area["items"][0]
		self.assertTrue(first["tab"] and first["hint"])
		self.assertEqual([item["slug"] for item in area["items"] if item["setup"]], ["mau-phieu", "hoa-chat"])
		self.assertFalse(result["read_only"])

	def test_department_staff_only_record_audits(self):
		# R08 có vai trò ghi phiếu (AUDIT_ROLES) nhưng không có màn văn phòng KSNK
		result = ksnk_work.areas(self.users["R08"])
		self.assertEqual(_items(result, "compliance"), ["ghi-phieu", "ve-sinh-tay"])

	def test_accounting_sees_only_chemicals(self):
		result = ksnk_work.areas(self.users["R09"])
		self.assertEqual([row["key"] for row in result["areas"]], ["compliance"])
		self.assertEqual(_items(result, "compliance"), ["hoa-chat"])

	def test_board_member_is_read_only_without_recording(self):
		result = ksnk_work.areas(self.users["R13"])
		self.assertEqual(_items(result, "compliance"), ["tuan-thu", "mau-phieu", "hoa-chat"])
		self.assertTrue(result["read_only"])

	def test_head_of_ic_has_all_five_areas_in_order(self):  # FEAT-117..120
		result = ksnk_work.areas(self.users["R01"])
		self.assertEqual(
			[row["key"] for row in result["areas"]], ["program", "compliance", "hai", "micro", "env"]
		)
		self.assertEqual(_items(result, "program"), ["co-cau", "ke-hoach", "dao-tao", "tu-danh-gia", "ho-so"])
		self.assertEqual(_items(result, "hai"), ["ca-nkbv", "nkvm", "bao-cao-nkbv", "mau-so"])
		self.assertEqual(_items(result, "micro"), ["vi-sinh", "cach-ly", "o-dich"])
		self.assertEqual(_items(result, "env"), ["phoi-nhiem", "moi-truong", "nuoc-thai", "attp"])

	def test_board_member_gets_report_screens_but_not_case_work(self):  # vai trò theo màn SCR
		result = ksnk_work.areas(self.users["R13"])
		self.assertEqual(_items(result, "program"), ["co-cau", "ke-hoach", "dao-tao", "tu-danh-gia"])
		self.assertEqual(_items(result, "hai"), ["bao-cao-nkbv"])

	def test_cssd_supervisor_sees_environment_and_wastewater(self):
		result = ksnk_work.areas(self.users["R02"])
		self.assertEqual(_items(result, "env"), ["moi-truong", "nuoc-thai"])

	def test_cssd_staff_has_no_area(self):
		self.assertEqual(
			ksnk_work.areas(self.users["R03"]), {"areas": [], "read_only": True, "audit_stations": []}
		)

	def test_audit_stations_listed_for_recording_roles_only(self):  # FR-M9-48.3
		from tracecore.core import zones

		station = (
			frappe.get_doc(
				{
					"doctype": "Zone Station",
					"zone_station_name": "KSNK work audit test",
					"parent_zone": "ZONE-DEPT",
					"is_active": 1,
					"functions": [{"station_function": "AUDIT"}],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		r01 = ksnk_work.areas(self.users["R01"])["audit_stations"]
		self.assertIn(station, [row["name"] for row in r01])
		for row in r01:
			self.assertTrue(zones.station_has_function(row["name"], "AUDIT"))
			self.assertEqual(row["functions"], ["AUDIT"])
			self.assertTrue(row["label"])
		self.assertEqual(ksnk_work.areas(self.users["R13"])["audit_stations"], [])

	def test_badges_count_on_the_item_and_become_a_todo_row(self):
		self.no_badges.stop()
		with patch.object(ksnk, "_badges", return_value={"tuan-thu": 2, "co-cau": 5}):
			result = ksnk_work.areas(self.users["R11"])
		self.no_badges.start()
		area = next(row for row in result["areas"] if row["key"] == "compliance")
		report = next(item for item in area["items"] if item["slug"] == "tuan-thu")
		self.assertEqual(report["badge"], 2)
		# dòng việc ghi rõ việc gì của mục, không chỉ "n việc đang chờ"
		self.assertIn("2", area["todos"][0]["title"])
		self.assertNotEqual(area["todos"][0]["title"], "2 items waiting")
		self.assertEqual(
			[(row["item"], row["count"], row["severity"]) for row in area["todos"]], [("tuan-thu", 2, "warn")]
		)

	def test_todos_go_to_the_area_of_their_link_and_heavy_first(self):
		rows = [
			{
				"key": "x1",
				"severity": "info",
				"title": "info",
				"count": 1,
				"detail": "",
				"link": "/app/tc-ksnk/hoa-chat",
			},
			{
				"key": "audit_coverage_low",
				"severity": "warn",
				"title": "warn",
				"count": 4,
				"detail": "",
				"link": "/app/tc-ksnk/tuan-thu",
			},
			{
				"key": "x3",
				"severity": "error",
				"title": "err",
				"count": 1,
				"detail": "",
				"link": "/app/tc-ksnk/tuan-thu",
			},
			{
				"key": "x4",
				"severity": "warn",
				"title": "other area",
				"count": 1,
				"detail": "",
				"link": "/app/tc-ksnk/co-cau",
			},
			{"key": "x5", "severity": "warn", "title": "no link", "count": 1, "detail": "", "link": ""},
		]
		self.no_todos.stop()
		with patch.object(ic_board, "todos", return_value=rows):
			result = ksnk_work.areas(self.users["R11"])
		self.no_todos.start()
		area = next(row for row in result["areas"] if row["key"] == "compliance")
		# phiếu theo lịch còn thiếu mở mục Ghi phiếu (nơi làm việc), không phải báo cáo
		self.assertEqual(
			[(row["title"], row["item"]) for row in area["todos"]],
			[("err", "tuan-thu"), ("warn", "ghi-phieu"), ("info", "hoa-chat")],
		)

	def test_coverage_todo_falls_back_to_the_report_without_recording_role(self):
		row = {
			"key": "audit_coverage_low",
			"severity": "warn",
			"title": "t",
			"count": 4,
			"detail": "",
			"link": "/app/tc-ksnk/tuan-thu",
		}
		self.no_todos.stop()
		with patch.object(ic_board, "todos", return_value=[row]):
			result = ksnk_work.areas(self.users["R13"])
		self.no_todos.start()
		area = next(row for row in result["areas"] if row["key"] == "compliance")
		self.assertEqual([todo["item"] for todo in area["todos"]], ["tuan-thu"])

	def test_failing_todo_service_does_not_break_the_areas(self):
		self.no_todos.stop()
		with patch.object(ic_board, "todos", side_effect=RuntimeError("boom")):
			result = ksnk_work.areas(self.users["R11"])
		self.no_todos.start()
		self.assertIn("compliance", [row["key"] for row in result["areas"]])
