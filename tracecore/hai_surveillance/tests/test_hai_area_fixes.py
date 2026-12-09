"""Lỗi khu Giám sát NKBV từ đợt test người dùng 03/12/2026 (~/ksnk_reports/hai.md): khóa kỳ chưa kết thúc, số ngày thiết bị
của đợt đang đặt, thông báo ghi sổ ca Nghi ngờ, xuất từ tháng > đến tháng, nhãn việc Hôm nay, kỳ hiển thị mm/yyyy."""

import frappe
from frappe.utils import add_days, getdate, today

from tracecore.core import exporter
from tracecore.core.errors import BlockedError
from tracecore.hai_surveillance import cases, exports, periods
from tracecore.hai_surveillance.tests import factories as f
from tracecore.hai_surveillance.tests import hai_fixtures as h
from tracecore.tests.utils import IsolatedTestCase


class TestHaiAreaFixes(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.ward = f.make_ward("KSNK Area Fix ICU")

	def block(self, fn, *args, **kwargs):
		with self.assertRaises(BlockedError) as caught:
			fn(*args, **kwargs)
		return caught.exception.block

	def test_current_month_cannot_be_locked(self):  # hai.md 13: khóa kỳ tháng chưa kết thúc
		month = periods.month_of(today())
		frappe.db.delete("IC Reporting Period", {"month": month})
		block = self.block(periods.lock, month)
		self.assertEqual(block.code, "HAI_PERIOD_INVALID")
		self.assertIn(getdate(today()).strftime("%m/%Y"), block.reason)
		self.assertNotIn("KY-", block.reason)
		self.assertFalse(periods.is_locked(month))

	def test_locked_message_shows_month_as_mm_yyyy(self):  # hai.md 9: kỳ dạng 2026-11
		block = periods.locked_error("2026-09").block
		self.assertIn("09/2026", block.reason)
		self.assertNotIn("KY-2026-09", block.reason)

	def test_open_episode_reports_running_device_days(self):  # hai.md 9: đợt đang mở "Số ngày thiết bị: 0"
		h.clear_definitions("TVAP")
		h.make_definition("TVAP", effective_from="2026-01-01")
		inserted = add_days(today(), -4)
		episode = h.make_episode(self.ward, inserted_on=inserted)
		case = h.make_case(
			self.ward,
			onset=today(),
			admitted=f"{add_days(today(), -6)} 08:00:00",
			device_episode=episode.name,
		)
		detail = cases.detail(case.name)
		self.assertEqual(detail["episode"]["device_days"], 5)

	def test_submitting_a_suspected_case_explains_the_decision_step(self):  # hai.md 4
		h.clear_definitions("TVAP")
		h.make_definition("TVAP", effective_from="2026-01-01")
		case = h.make_case(self.ward, onset=today(), admitted=f"{add_days(today(), -6)} 08:00:00")
		block = self.block(case.submit)
		self.assertEqual(block.code, "HAI_CASE_DECISION_REQUIRED")
		self.assertNotIn(case.name, block.reason)
		self.assertIn("draft", block.reason)

	def test_export_rejects_from_month_after_to_month(self):  # hai.md 13
		block = self.block(
			exporter.build, exports.SSI_CASES, {"period_from": "2026-11", "period_to": "2026-10"}
		)
		self.assertEqual(block.code, "HAI_PERIOD_INVALID")
		self.assertIn("11/2026", block.reason)

	def test_today_rows_say_what_is_waiting(self):  # hai.md 9: "n việc đang chờ" không nói việc gì
		from tracecore.ui import ksnk_work

		items = {item["slug"]: item for item in ksnk_work.ITEMS}
		for slug in ("ca-nkbv", "nkvm"):
			self.assertIn("{0}", items[slug].get("badge_title", ""), slug)
		self.assertIn("overdue", items["nkvm"]["badge_title"])
