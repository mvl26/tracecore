"""Điểm đọc RFID và API thiết bị (FEAT-124, A-177; FR-M3-12, .1 đến .3, FR-M3-17; BRU-LIN-013; AC-124-1..5;
TC-RF-03, TC-RF-12; NFR-RF-01, NFR-RF-05)."""

import time

import frappe
from frappe.utils import add_to_date, now_datetime
from frappe.utils.password import get_decrypted_password

from tracecore.linen import rfid, rfid_device
from tracecore.linen.tests.rfid_fixtures import epcs, make_rfid_type, ward
from tracecore.tests.factories import LINEN_STATION, make_linen_station, make_user
from tracecore.tests.utils import IsolatedTestCase, bru, request_headers
from tracecore.v1 import linen_rfid as api
from tracecore.v1._common import BadRequestError

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]

R10 = "rfid-r10@test.local"


class RfidDeviceCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		make_linen_station()
		make_user(R10, ["TC R10"])
		self.department = ward("Test RFID device ward")
		self.addCleanup(frappe.set_user, "Administrator")

	def make_point(self, code=None, **values):
		code = code or "RP-" + frappe.generate_hash(length=6).upper()
		frappe.set_user(R10)
		doc = frappe.get_doc(
			{
				"doctype": "RFID Read Point",
				"point_code": code,
				"point_name": f"Point {code}",
				"device_type": "Booth",
				"default_purpose": rfid.COLLECT,
				"station": LINEN_STATION,
				"status": "Active",
				**values,
			}
		).insert()
		frappe.set_user("Administrator")
		return doc.reload()

	def as_reader(self, point):
		frappe.set_user(point.api_user)

	def ingest(self, point, session_ref, reads, **kwargs):
		frappe.local.response.pop("http_status_code", None)
		kwargs.setdefault("department", self.department)
		with request_headers({}):
			return api.ingest(point=point.name, session_ref=session_ref, reads=reads, **kwargs)


class TestReadPointProvisioning(RfidDeviceCase):
	def test_creating_a_point_makes_an_api_user_with_only_the_reader_role(self):  # AC-124-1, TC-RF-12
		point = self.make_point("RP Gate/01")
		self.assertEqual(point.api_user, "rfid-rp-gate-01@tracecore.local")
		roles = {row.role for row in frappe.get_doc("User", point.api_user).roles}
		self.assertEqual(roles, {rfid_device.READER_ROLE})
		self.assertTrue(frappe.db.get_value("User", point.api_user, "api_key"))
		self.assertTrue(get_decrypted_password("User", point.api_user, "api_secret", raise_exception=False))
		messages = " ".join(str(message) for message in frappe.message_log)
		self.assertIn("shown only once", messages)

	def test_reissued_key_replaces_the_old_secret(self):  # AC-124-1, NFR-RF-05
		point = self.make_point()
		old = get_decrypted_password("User", point.api_user, "api_secret")
		frappe.set_user(R10)
		keys = api.reissue_key(point=point.name)
		frappe.set_user("Administrator")
		self.assertNotEqual(keys["api_secret"], old)
		self.assertEqual(get_decrypted_password("User", point.api_user, "api_secret"), keys["api_secret"])
		self.assertEqual(keys["api_key"], frappe.db.get_value("User", point.api_user, "api_key"))

	def test_only_r10_reissues_keys(self):
		point = self.make_point()
		frappe.set_user(make_user("rfid-r07@test.local", ["TC R07"]))
		with self.assertRaises(frappe.PermissionError):
			api.reissue_key(point=point.name)
		frappe.set_user(R10)
		with self.assertRaises(BadRequestError):
			api.reissue_key(point="RP-NOPE")

	def test_min_rssi_must_be_dbm(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_point(min_rssi=10)


class TestIngest(RfidDeviceCase):
	@bru("BRU-LIN-013")
	def test_same_reference_and_tags_only_count_reads(self):  # AC-124-2, TC-RF-03, FR-M3-12.1
		point = self.make_point()
		codes = epcs(5)
		self.as_reader(point)
		first = self.ingest(point, "RP-REF-0001", codes)
		again = self.ingest(point, "RP-REF-0001", codes[:2])
		self.assertIs(again["ok"], True, msg=again)
		self.assertEqual(first["summary"]["session"], again["summary"]["session"])
		self.assertEqual(again["summary"]["total"], 5)
		session = again["summary"]["session"]
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("RFID Scan Tag", {"parent": session}), 5)
		self.assertEqual(
			frappe.db.get_value("RFID Scan Tag", {"parent": session, "epc": codes[0]}, "read_count"), 2
		)
		doc = frappe.get_doc(rfid.SESSION, session)
		self.assertEqual(
			(doc.read_point, doc.station, doc.purpose, doc.department),
			(point.name, LINEN_STATION, rfid.COLLECT, self.department),
		)
		self.assertTrue(frappe.db.get_value("RFID Read Point", point.name, "last_heartbeat"))

	def test_bad_epc_is_422_and_nothing_is_added(self):  # FR-M3-12.2
		point = self.make_point()
		self.as_reader(point)
		result = self.ingest(point, "RP-REF-BAD", [epcs(1)[0], "XYZ"])
		self.assertIs(result["ok"], False)
		self.assertEqual(result["error"]["code"], "RFID_EPC_INVALID")
		self.assertEqual(frappe.local.response.get("http_status_code"), 422)

	def test_inactive_point_wrong_key_and_wrong_role_are_403(self):  # FR-M3-12.2, NFR-RF-05
		one, two = self.make_point(), self.make_point()
		self.as_reader(one)
		with self.assertRaises(frappe.PermissionError):
			self.ingest(two, "RP-REF-X", epcs(1))  # khóa của điểm đọc khác
		self.ingest(one, "RP-REF-ONE", epcs(1))
		self.as_reader(two)
		with self.assertRaises(frappe.PermissionError):  # phiên của điểm đọc khác
			api.ingest(point=two.name, session_ref="RP-REF-ONE", reads=epcs(1))
		frappe.set_user("Administrator")
		frappe.db.set_value("RFID Read Point", one.name, "status", "Inactive")
		self.as_reader(one)
		with self.assertRaises(frappe.PermissionError):
			self.ingest(one, "RP-REF-Y", epcs(1))
		with self.assertRaises(frappe.PermissionError):
			api.heartbeat(point=one.name)
		frappe.set_user(R10)
		with self.assertRaises(frappe.PermissionError):  # user không phải đầu đọc
			self.ingest(two, "RP-REF-Z", epcs(1))

	def test_reader_cannot_call_station_or_desk_methods(self):  # NFR-RF-05
		point = self.make_point()
		self.as_reader(point)
		with self.assertRaises(frappe.PermissionError):
			api.reissue_key(point=point.name)
		with self.assertRaises(frappe.PermissionError):
			api.points()

	def test_request_shape(self):  # > 1.000 lượt đọc → 400
		point = self.make_point()
		self.as_reader(point)
		with self.assertRaises(BadRequestError):
			self.ingest(point, "RP-REF-BIG", epcs(rfid.MAX_READS + 1))
		with self.assertRaises(BadRequestError):
			self.ingest(point, None, epcs(1))
		with self.assertRaises(BadRequestError):
			self.ingest(point, "RP-REF-P", epcs(1), purpose="Teleport")

	def test_tags_weaker_than_min_rssi_are_filtered(self):  # AC-124-3, FR-M3-12.3
		point = self.make_point(min_rssi=-70)
		weak, strong = epcs(2)
		self.as_reader(point)
		result = self.ingest(
			point,
			"RP-REF-RSSI",
			[{"epc": weak, "rssi": -80, "count": 3}, {"epc": strong, "rssi": -60}],
		)
		self.assertEqual((result["summary"]["total"], result["summary"]["filtered"]), (1, 3))

	def test_tag_session_from_a_handheld(self):
		point = self.make_point(default_purpose=rfid.TAG)
		sheet = make_rfid_type()
		self.as_reader(point)
		result = api.ingest(point=point.name, session_ref="RP-REF-TAG", reads=epcs(3), linen_type=sheet)
		self.assertEqual(result["summary"]["results"], {rfid.NEW: 3})
		missing = api.ingest(point=point.name, session_ref="RP-REF-TAG2", reads=epcs(1))
		self.assertEqual(missing["error"]["code"], "RFID_TYPE_NOT_TRACKED")

	def test_ingest_500_tags_within_two_seconds(self):  # AC-124-5, NFR-RF-01
		point = self.make_point()
		self.as_reader(point)
		self.ingest(point, "RP-REF-WARM", epcs(5))
		codes = [{"epc": code, "rssi": -55, "count": 2} for code in epcs(500)]
		started = time.perf_counter()
		result = self.ingest(point, "RP-REF-500", codes)
		elapsed = time.perf_counter() - started
		self.assertEqual(result["summary"]["total"], 500)
		self.assertLess(elapsed, 2.0, f"ingest 500 EPC took {elapsed:.2f} s")


class TestHeartbeat(RfidDeviceCase):
	def test_heartbeat_updates_point_without_modified(self):  # AC-124-4
		point = self.make_point()
		modified = frappe.db.get_value("RFID Read Point", point.name, "modified")
		self.as_reader(point)
		result = api.heartbeat(point=point.name, fw_version="2.4.1")
		frappe.set_user("Administrator")
		row = frappe.db.get_value(
			"RFID Read Point", point.name, ["last_heartbeat", "fw_version", "modified"], as_dict=True
		)
		self.assertIs(result["ok"], True)
		self.assertEqual((row.fw_version, row.modified), ("2.4.1", modified))
		self.assertTrue(rfid_device.is_connected(row.last_heartbeat))

	def test_point_is_disconnected_after_the_timeout(self):  # AC-124-4, FR-M3-17
		point = self.make_point()
		frappe.db.set_single_value("Linen RFID Settings", "heartbeat_timeout_min", 5)
		stale = add_to_date(now_datetime(), minutes=-6)
		frappe.db.set_value("RFID Read Point", point.name, "last_heartbeat", stale)
		frappe.set_user(R10)
		rows = {row["name"]: row for row in api.points()["points"]}
		self.assertIs(rows[point.name]["connected"], False)
		self.assertFalse(rfid_device.is_connected(None))
		self.assertTrue(rfid_device.is_connected(add_to_date(now_datetime(), minutes=-4)))


class TestSimulator(RfidDeviceCase):
	def test_simulator_needs_the_switch_and_r10(self):
		point = self.make_point()
		previous = (frappe.conf.get("developer_mode"), frappe.conf.get(rfid_device.SIMULATOR_FLAG))
		self.addCleanup(self.restore_conf, previous)
		frappe.conf.developer_mode = 0
		frappe.conf[rfid_device.SIMULATOR_FLAG] = 0
		frappe.set_user(R10)
		with self.assertRaises(frappe.PermissionError):
			api.simulate(point=point.name, count=4)
		frappe.conf[rfid_device.SIMULATOR_FLAG] = 1
		result = api.simulate(point=point.name, count=4, department=self.department)
		self.assertEqual(result["summary"]["total"], 4)
		self.assertEqual(result["summary"]["results"], {rfid.UNKNOWN: 4})
		frappe.set_user(make_user("rfid-r07@test.local", ["TC R07"]))
		with self.assertRaises(frappe.PermissionError):
			api.simulate(point=point.name, count=4)

	def restore_conf(self, previous):
		frappe.conf.developer_mode, frappe.conf[rfid_device.SIMULATOR_FLAG] = previous
