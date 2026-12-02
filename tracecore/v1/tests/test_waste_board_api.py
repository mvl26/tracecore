"""RPC tracecore.v1.waste_board.* — khu Chất thải y tế trên Page tc-flow (FEAT-115, A-172; FR-M9-47; AC-115-6)."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.v1 import waste_board
from tracecore.waste import board

READERS = ("TC R07", "TC R02", "TC R01", "System Manager")


class TestWasteBoardApi(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")

	def test_today_wraps_the_board_service(self):
		data = {"collect": [], "store": [], "handover": [], "held": [], "documents": [], "counts": {}}
		with patch.object(board, "today", return_value=data) as service:
			out = waste_board.today()
		service.assert_called_once_with()
		self.assertEqual(out, {"ok": True, **data})

	def test_waste_staff_supervisors_and_head_can_read(self):
		frappe.session.user = "waste@example.com"
		for role in READERS:
			with patch.object(frappe, "get_roles", return_value=[role]):
				self.assertTrue(waste_board.today()["ok"])

	def test_department_staff_and_others_are_refused(self):
		frappe.session.user = "ward@example.com"
		for roles in (["TC R08"], ["TC R05"], []):
			with patch.object(frappe, "get_roles", return_value=roles):
				with self.assertRaises(frappe.PermissionError):
					waste_board.today()

	def test_rpc_is_read_only_get(self):
		self.assertIn(waste_board.today, frappe.whitelisted)
		self.assertEqual(frappe.allowed_http_methods_for_whitelisted_func[waste_board.today], ["GET"])
