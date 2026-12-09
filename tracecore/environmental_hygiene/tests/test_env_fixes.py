"""Sửa lỗi khu Môi trường - nghề nghiệp (test 03/12/2026, báo cáo env C2, D2): kết quả âm bị chặn ở server."""

import frappe

from tracecore.core.errors import BlockedError
from tracecore.environmental_hygiene import zones
from tracecore.environmental_hygiene.tests import factories as ef
from tracecore.environmental_hygiene.tests.test_wastewater_monitoring import PASSING, MonitoringCase
from tracecore.tests.utils import IsolatedTestCase


class TestNegativeSampleValue(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		ward = ef.make_department("XN Khoa Âm")
		frappe.db.delete(zones.DOCTYPE, {"department": ward})
		self.zone = ef.make_zone(ward, area="Phòng mổ Âm").name
		ef.make_limit("T-PM-AM", value=10)

	def test_negative_result_value_is_blocked(self):
		"""C2: -5 CFU/m3 không lưu được, kể cả bản nháp."""
		with self.assertRaises(BlockedError) as raised:
			ef.make_sample(self.zone, -5, code="T-PM-AM", submit=False)
		self.assertEqual(raised.exception.block.code, "ENV_VALUE_NEGATIVE")

	def test_zero_result_value_is_accepted(self):
		sample = ef.make_sample(self.zone, 0, code="T-PM-AM", submit=False)
		self.assertEqual(sample.result, "Pass")


class TestNegativeWastewaterValue(MonitoringCase):
	def test_negative_parameter_value_is_blocked(self):
		"""D2: TSS/COD âm không được chấm Đạt."""
		with self.assertRaises(BlockedError) as raised:
			ef.make_monitoring(self.point, {**PASSING, "COD": -5})
		self.assertEqual(raised.exception.block.code, "WW_VALUE_NEGATIVE")
		self.assertIn("COD", raised.exception.block.reason)
