"""RPC tracecore.v1.linen_board.* — khu Giặt là - Đồ vải trên Page tc-flow (FEAT-114, A-171; FR-M9-46; AC-114-6)."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.linen import board
from tracecore.v1 import linen_board

READERS = ("TC R07", "TC R02", "TC R01", "System Manager")


class TestLinenBoardApi(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")

	def test_today_wraps_the_board_service(self):
		data = {"collect": [], "laundry": {"running": [], "failed": []}, "issue": [], "counts": {}}
		with patch.object(board, "today", return_value=data) as service:
			out = linen_board.today()
		service.assert_called_once_with()
		self.assertEqual(out, {"ok": True, **data})

	def test_reconcile_passes_the_month(self):
		data = {"month": "2026-11", "from_date": "2026-11-01", "to_date": "2026-11-30", "rows": []}
		with patch.object(board, "reconcile", return_value=data) as service:
			out = linen_board.reconcile("2026-11")
		service.assert_called_once_with("2026-11")
		self.assertEqual(out, {"ok": True, **data})

	def test_linen_staff_supervisors_and_head_can_read(self):
		frappe.session.user = "linen@example.com"
		for role in READERS:
			with patch.object(frappe, "get_roles", return_value=[role]):
				self.assertTrue(linen_board.today()["ok"])
				self.assertTrue(linen_board.reconcile()["ok"])

	def test_department_staff_and_others_are_refused(self):
		frappe.session.user = "ward@example.com"
		for roles in (["TC R08"], ["TC R05"], []):
			with patch.object(frappe, "get_roles", return_value=roles):
				with self.assertRaises(frappe.PermissionError):
					linen_board.today()
				with self.assertRaises(frappe.PermissionError):
					linen_board.reconcile()

	def test_rpcs_are_read_only_get(self):
		for fn in (linen_board.today, linen_board.reconcile):
			self.assertIn(fn, frappe.whitelisted)
			self.assertEqual(frappe.allowed_http_methods_for_whitelisted_func[fn], ["GET"])
