"""RPC tracecore.v1.linen_rfid.* (FEAT-123, A-177): phiên quét Gán thẻ ở trạm đồ vải, mã HTTP, replay idempotent,
phiên của trạm khác không thao tác được."""

import json
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import frappe

from tracecore.linen import rfid
from tracecore.linen.tests.rfid_fixtures import epcs, make_rfid_type
from tracecore.tests.factories import LINEN_STATION, make_department, make_linen_station, make_linen_type
from tracecore.tests.utils import IsolatedTestCase, bru, request_headers
from tracecore.v1 import linen_rfid as api
from tracecore.v1._common import BadRequestError
from tracecore.v1.tests.station_fixtures import make_station_session

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]

TIME_ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
TOKENS = {}


def now_ts():
	return datetime.now(TIME_ZONE).isoformat(timespec="seconds")


def call(fn, key=None, **kwargs):
	frappe.local.response.pop("http_status_code", None)
	kwargs.setdefault("client_ts", now_ts())
	kwargs.setdefault("station", LINEN_STATION)
	kwargs.setdefault("token", TOKENS.get((frappe.session.user, kwargs["station"])))
	with request_headers({"X-Idempotency-Key": key or str(uuid.uuid4()), "X-TC-Station": kwargs["station"]}):
		return fn(**kwargs)


def http_status():
	return frappe.local.response.get("http_status_code")


class TestLinenRfidApi(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		TOKENS.clear()
		self.addCleanup(TOKENS.clear)
		self.addCleanup(frappe.local.response.pop, "http_status_code", None)
		make_linen_station()
		TOKENS[("Administrator", LINEN_STATION)] = make_station_session(
			"Administrator", station=LINEN_STATION
		)["token"]
		self.department = make_department("Test RFID api ward")
		self.sheet = make_rfid_type(std_weight_kg=0.6)

	def open_tag(self, **kwargs):
		kwargs.setdefault("purpose", rfid.TAG)
		kwargs.setdefault("linen_type", self.sheet)
		result = call(api.open, **kwargs)
		self.assertIs(result["ok"], True, msg=result)
		return result["session"]["session"]

	def assert_rejection(self, result, code, status):
		self.assertIs(result["ok"], False, msg=result)
		self.assertEqual(result["error"]["code"], code)
		self.assertEqual(http_status(), status)
		for key in ("title", "reason", "action"):
			self.assertTrue(result["error"][key], msg=key)

	def test_catalog_lists_only_rfid_types(self):  # SCR-86
		plain = make_linen_type(std_weight_kg=0.5).name
		result = call(api.catalog)
		names = [row["name"] for row in result["types"]]
		self.assertIn(self.sheet, names)
		self.assertNotIn(plain, names)
		self.assertIn("departments", result)

	@bru("BRU-LIN-008")
	def test_tag_flow_over_rpc(self):  # TC-RF-01, AC-123-1
		session = self.open_tag(owner_dept=self.department)
		codes = epcs(20)
		scanned = call(api.scan, session=session, reads=codes[:15])
		self.assertEqual(scanned["summary"]["total"], 15)
		scanned = call(api.scan, session=session, reads=codes[10:])  # 5 thẻ đọc lại
		self.assertEqual(scanned["summary"]["results"], {rfid.NEW: 20})
		state = call(api.state, session=session)["session"]
		self.assertEqual((state["status"], state["purpose"], state["total"]), (rfid.DRAFT, rfid.TAG, 20))
		result = call(api.confirm, session=session)
		self.assertIs(result["ok"], True, msg=result)
		self.assertEqual(result["result"]["created"], 20)
		operator = frappe.db.get_value(rfid.SESSION, session, "operator")
		self.assertEqual(frappe.db.get_value("Employee", operator, "user_id"), "Administrator")
		self.assertEqual(
			frappe.db.count(
				rfid.ITEM, {"epc": ["in", codes], "owner_dept": self.department, "status": rfid.CLEAN}
			),
			20,
		)

	def test_confirm_replay_returns_the_same_result(self):  # @idempotent
		session = self.open_tag()
		call(api.scan, session=session, reads=epcs(3))
		key, client_ts = str(uuid.uuid4()), now_ts()
		first = call(api.confirm, key=key, session=session, client_ts=client_ts)
		again = call(api.confirm, key=key, session=session, client_ts=client_ts)
		self.assertEqual(first, again)
		self.assertEqual(first["result"]["created"], 3)

	def test_business_rejections_have_status_codes(self):
		plain = make_linen_type(std_weight_kg=0.5).name
		self.assert_rejection(
			call(api.open, purpose=rfid.TAG, linen_type=plain), "RFID_TYPE_NOT_TRACKED", 422
		)
		self.assert_rejection(call(api.open, purpose=rfid.COLLECT), "RFID_DEPARTMENT_REQUIRED", 422)
		session = self.open_tag()
		self.assert_rejection(call(api.scan, session=session, reads=["nope"]), "RFID_EPC_INVALID", 422)
		self.assert_rejection(call(api.confirm, session=session), "RFID_EMPTY", 422)
		self.assertIs(call(api.cancel, session=session)["ok"], True)
		self.assert_rejection(call(api.scan, session=session, reads=epcs(1)), "RFID_SESSION_CLOSED", 409)
		self.assert_rejection(call(api.state, session="RS-NOPE"), "RFID_SESSION_NOT_FOUND", 404)

	def test_session_of_another_station_is_not_reachable(self):
		other = rfid.open_session(rfid.TAG, station=LINEN_STATION, linen_type=self.sheet)
		frappe.db.set_value(rfid.SESSION, other.name, "station", "TR-OTHER")  # phiên mở ở trạm khác
		self.assert_rejection(
			call(api.scan, session=other.name, reads=epcs(1)), "RFID_SESSION_NOT_FOUND", 404
		)
		self.assert_rejection(call(api.confirm, session=other.name), "RFID_SESSION_NOT_FOUND", 404)
		self.assertEqual(frappe.db.count("RFID Scan Tag", {"parent": other.name}), 0)

	def test_bad_request_shapes(self):
		session = self.open_tag()
		with self.assertRaises(BadRequestError):
			call(api.scan, session=session, reads="not json")
		with self.assertRaises(BadRequestError):
			call(api.scan, session=session, reads=[1, 2])
		with self.assertRaises(BadRequestError):
			call(api.scan, session=session, reads=epcs(rfid.MAX_READS + 1))
		with self.assertRaises(BadRequestError):
			call(api.open, purpose="Teleport")

	@bru("BRU-LIN-008")
	def test_trace_retag_retire_over_rpc(self):  # FEAT-127, AC-127-2, AC-127-3, SCR-85
		from tracecore.linen.tests.rfid_fixtures import set_items, tag_items
		from tracecore.linen.tests.test_rfid_inventory import png

		names = tag_items(self.sheet, epcs(1), owner_dept=self.department)
		old = frappe.db.get_value(rfid.ITEM, names[0], "epc")
		traced = call(api.trace, code=old)
		self.assertEqual((traced["item"]["name"], len(traced["events"])), (names[0], 1))
		self.assert_rejection(call(api.trace, code="LI-NOPE"), "RFID_ITEM_NOT_FOUND", 404)
		new = epcs(1)[0]
		retagged = call(api.retag, item=names[0], epc=new, note="Thẻ bong")
		self.assertEqual(retagged["result"]["old_epc"], old)
		self.assert_rejection(call(api.retag, item=names[0], epc=old), "RFID_EPC_IN_USE", 409)
		listed = call(api.items, department=self.department, status=rfid.AT_DEPT)
		self.assertEqual(listed["items"], [])
		set_items(names, status=rfid.AT_DEPT, last_dept=self.department)
		self.assertEqual([row["name"] for row in call(api.items, department=self.department)["items"]], names)
		with self.assertRaises(BadRequestError):
			call(api.retire, item=names[0], reason=" ", photo=png())
		self.assert_rejection(call(api.retire, item=names[0], reason="Rách", photo="x"), "PHOTO_INVALID", 422)
		retired = call(api.retire, item=names[0], reason="Rách", photo=png())
		self.assertIs(retired["ok"], True, msg=retired)
		self.assertEqual(frappe.db.get_value("Linen Issue", retired["result"]["issue"], "kind"), "Dispose")
		self.assert_rejection(
			call(api.retire, item=names[0], reason="Rách", photo=png()), "RFID_ITEM_RETIRED", 409
		)

	@bru("BRU-LIN-011")
	def test_inventory_over_rpc(self):  # FEAT-127, AC-127-1
		from tracecore.linen.tests.rfid_fixtures import set_items, tag_items

		names = tag_items(self.sheet, epcs(3))
		set_items(names, status=rfid.AT_DEPT, last_dept=self.department)
		opened = call(api.open, purpose=rfid.INVENTORY, department=self.department)
		session = opened["session"]["session"]
		self.assertEqual(opened["session"]["inventory"]["counts"], {"match": 0, "missing": 3, "wrong": 0})
		call(api.scan, session=session, reads=[frappe.db.get_value(rfid.ITEM, names[0], "epc")])
		with self.assertRaises(BadRequestError):
			call(api.confirm, session=session, mark_missing="not json")
		result = call(api.confirm, session=session, mark_missing=json.dumps(names[1:2]))
		self.assertEqual((result["result"]["matched"], result["result"]["marked_missing"]), (1, 1))
		self.assertEqual(frappe.db.get_value(rfid.ITEM, names[1], "status"), rfid.MISSING)
