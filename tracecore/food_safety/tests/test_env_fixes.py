"""Sửa lỗi khu Môi trường - nghề nghiệp (test 03/12/2026, báo cáo env E1): "Các buổi trong quý" chỉ liệt kê buổi của quý
đang xem, có cả chủ đề lẫn tiêu đề."""

from frappe.utils import add_months, getdate

from tracecore.food_safety import dashboard, education
from tracecore.food_safety.tests import factories as ff
from tracecore.tests.utils import IsolatedTestCase


class TestSessionsOfQuarter(IsolatedTestCase):
	def test_sessions_list_only_current_quarter(self):
		day = getdate("2026-12-04")
		year, quarter = education.quarter_of(day)
		start, _end = education.quarter_bounds(year, quarter)
		inside = ff.make_session(session_date=start, title="Trong quý")
		before = ff.make_session(session_date=add_months(start, -2), title="Quý trước")
		names = [row.name for row in dashboard.build(day=day)["sessions"]]
		self.assertIn(inside.name, names)
		self.assertNotIn(before.name, names)
		row = next(row for row in dashboard.build(day=day)["sessions"] if row.name == inside.name)
		self.assertEqual((row.topic, row.title), ("Hand Hygiene", "Trong quý"))
