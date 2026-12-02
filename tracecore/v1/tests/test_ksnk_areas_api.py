"""RPC tracecore.v1.ksnk.areas — khu KSNK trên trang home (FEAT-116, A-173; FR-M9-48; AC-116-4)."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.ui import ksnk_work
from tracecore.v1 import ksnk as api


class TestKsnkAreasApi(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")

	def test_areas_wraps_the_registry_for_the_caller(self):
		data = {"areas": [], "read_only": True}
		with patch.object(ksnk_work, "areas", return_value=data) as service:
			out = api.areas()
		service.assert_called_once_with()
		self.assertEqual(out, {"ok": True, **data})

	def test_areas_is_a_get_only_desk_rpc(self):
		self.assertIn(api.areas, frappe.whitelisted)
		self.assertNotIn(api.areas, frappe.guest_methods)
		self.assertEqual(frappe.allowed_http_methods_for_whitelisted_func.get(api.areas), ["GET"])
