"""Form riêng trong khu KSNK (FEAT-122, A-174; FR-M9-48.5; AC-122-1..AC-122-5): RPC form chung tracecore.v1.ksnk_form.*."""

import re
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import frappe

from tracecore.tests import factories
from tracecore.tests.utils import IsolatedTestCase, request_headers
from tracecore.ui import ksnk_forms
from tracecore.v1 import ksnk_form

AREA_FILES = [f"tc_flow_ksnk_{name}.js" for name in ("compliance", "program", "hai", "micro", "env")]
# đường dẫn Desk không phải form/danh sách DocType: trang home của chính khu, trang trạm (STN/PDA)
NOT_DOCTYPE = {"query-report", "tracecore", "station"}


def now_ts():
	return datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(timespec="seconds")


def save(**kwargs):
	kwargs.setdefault("client_ts", now_ts())
	with request_headers({"X-Idempotency-Key": str(uuid.uuid4())}):
		return ksnk_form.save(**kwargs)


class TestKsnkFormRegistry(IsolatedTestCase):
	def test_every_desk_link_of_the_areas_has_an_in_area_form(self):  # AC-122-1
		js = Path(frappe.get_app_path("tracecore", "public", "js"))
		slugs = set()
		for name in AREA_FILES:
			source = (js / name).read_text(encoding="utf-8")
			slugs |= set(re.findall(r"/app/([a-z0-9-]+)", source))
		missing = sorted(slug for slug in slugs - NOT_DOCTYPE if not ksnk_forms.doctype_of(slug))
		self.assertEqual(missing, [])

	def test_slug_maps_to_a_registered_doctype(self):
		self.assertEqual(ksnk_forms.doctype_of("hai-case"), "HAI Case")
		self.assertEqual(ksnk_forms.doctype_of("HAI Case"), "HAI Case")
		self.assertEqual(ksnk_forms.doctype_of("notifications"), "Notification Log")
		self.assertIsNone(ksnk_forms.doctype_of("user"))
		self.assertIsNone(ksnk_forms.doctype_of(""))
		for doctype in ksnk_forms.FORMS:
			self.assertTrue(frappe.db.exists("DocType", doctype), doctype)

	def test_areas_do_not_open_desk_in_a_new_tab(self):  # AC-122-1: không form/danh sách Desk ở tab mới
		js = Path(frappe.get_app_path("tracecore", "public", "js"))
		for name in AREA_FILES:
			source = (js / name).read_text(encoding="utf-8")
			self.assertIsNone(re.search(r"window\.open\(\s*[`\"]/app/", source), name)
			self.assertNotIn("frappe.set_route", source, name)
			self.assertIsNone(re.search(r"location\.(href|assign)[^;]*/app/", source), name)


class TestKsnkFormApi(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.r01 = factories.make_user("ksnk-form-r01@example.com", ["TC R01"])
		self.r13 = factories.make_user("ksnk-form-r13@example.com", ["TC R13"])
		self.r03 = factories.make_user("ksnk-form-r03@example.com", ["TC R03"])

	def test_meta_lists_input_fields_with_sections_and_rights(self):  # AC-122-2
		frappe.set_user(self.r01)
		result = ksnk_form.meta("environment-risk-level")
		self.assertTrue(result["ok"])
		self.assertEqual(result["doctype"], "Environment Risk Level")
		self.assertTrue(result["label"])
		names = [field["fieldname"] for field in result["fields"]]
		self.assertIn("risk_name", names)
		self.assertNotIn("column_break", " ".join(names))
		risk = next(field for field in result["fields"] if field["fieldname"] == "risk_name")
		self.assertTrue(risk["reqd"])
		self.assertEqual(risk["fieldtype"], "Data")
		self.assertEqual(set(result["perms"]), {"read", "create", "write", "submit", "cancel"})
		self.assertEqual(
			result["perms"]["create"], bool(frappe.has_permission("Environment Risk Level", "create"))
		)

	def test_meta_carries_child_tables_and_select_options(self):
		frappe.set_user(self.r01)
		result = ksnk_form.meta("ic-committee")
		members = next(field for field in result["fields"] if field["fieldname"] == "members")
		self.assertEqual(members["fieldtype"], "Table")
		self.assertTrue(members["child"]["fields"])
		self.assertTrue(result["is_submittable"])
		device = ksnk_form.meta("device-episode")
		kind = next(field for field in device["fields"] if field["fieldname"] == "device_type")
		self.assertIn("Ventilator", kind["options"])
		code = next(field for field in device["fields"] if field["fieldname"] == "patient_code")
		self.assertEqual(code["fieldtype"], "Password")

	def test_unregistered_doctype_is_refused(self):
		frappe.set_user(self.r01)
		result = ksnk_form.meta("user")
		self.assertFalse(result["ok"])
		self.assertEqual(result["error"]["code"], "KSNK_FORM_UNKNOWN")

	def test_user_without_read_is_refused(self):
		frappe.set_user(self.r03)
		self.assertFalse(frappe.has_permission("HAI Case", "read"))
		result = ksnk_form.meta("hai-case")
		self.assertFalse(result["ok"])
		self.assertEqual(result["error"]["code"], "KSNK_FORM_NOT_PERMITTED")

	def test_save_creates_then_updates_and_get_reads_back(self):  # AC-122-3
		frappe.set_user(self.r01)
		if not frappe.has_permission("Environment Risk Level", "create"):
			frappe.set_user("Administrator")
		created = save(
			doctype="environment-risk-level",
			doc=frappe.as_json({"risk_name": "KSNK form risk", "min_audits_per_month": 2}),
		)
		self.assertTrue(created["ok"], created)
		name = created["name"]
		got = ksnk_form.get("environment-risk-level", name)
		self.assertTrue(got["ok"])
		self.assertEqual(got["doc"]["min_audits_per_month"], 2)
		updated = save(
			doctype="environment-risk-level",
			name=name,
			doc=frappe.as_json({"min_audits_per_month": 4}),
		)
		self.assertTrue(updated["ok"], updated)
		self.assertEqual(frappe.db.get_value("Environment Risk Level", name, "min_audits_per_month"), 4)

	def test_validation_error_comes_back_as_a_block(self):
		frappe.set_user("Administrator")
		result = save(doctype="environment-risk-level", doc=frappe.as_json({"min_audits_per_month": 1}))
		self.assertFalse(result["ok"])
		self.assertEqual(result["error"]["code"], "KSNK_FORM_INVALID")
		self.assertTrue(result["error"]["reason"])
		self.assertTrue(result["error"]["action"])

	def test_read_only_user_cannot_save(self):
		frappe.set_user(self.r13)
		result = save(doctype="environment-risk-level", doc=frappe.as_json({"risk_name": "x"}))
		self.assertFalse(result["ok"])
		self.assertEqual(result["error"]["code"], "KSNK_FORM_NOT_PERMITTED")

	def test_read_only_form_in_the_registry_cannot_be_saved(self):
		frappe.set_user("Administrator")
		self.assertFalse(ksnk_forms.writable("Notification Log"))
		result = save(doctype="notifications", doc=frappe.as_json({"subject": "x"}))
		self.assertFalse(result["ok"])
		self.assertEqual(result["error"]["code"], "KSNK_FORM_NOT_PERMITTED")

	def test_patient_code_is_never_sent_back_and_kept_when_blank(self):  # AC-122-4, NFR-PRIV-01
		frappe.set_user("Administrator")
		department = factories.make_department() if hasattr(factories, "make_department") else None
		department = department or frappe.get_all("Department", pluck="name", limit=1)[0]
		created = save(
			doctype="device-episode",
			doc=frappe.as_json(
				{
					"department": department,
					"device_type": "Ventilator",
					"patient_code": "BN-KSNK-FORM-01",
					"inserted_on": frappe.utils.nowdate(),
				}
			),
		)
		self.assertTrue(created["ok"], created)
		got = ksnk_form.get("device-episode", created["name"])
		self.assertNotIn("BN-KSNK-FORM-01", frappe.as_json(got))
		self.assertEqual(got["doc"]["patient_code"], "")
		self.assertIn("patient_code", got["passwords_set"])
		again = save(doctype="device-episode", name=created["name"], doc=frappe.as_json({"patient_code": ""}))
		self.assertTrue(again["ok"], again)
		doc = frappe.get_doc("Device Episode", created["name"])
		self.assertEqual(doc.get_password("patient_code"), "BN-KSNK-FORM-01")

	def test_list_returns_rows_the_user_may_read(self):  # AC-122-5
		frappe.set_user("Administrator")
		save(doctype="environment-risk-level", doc=frappe.as_json({"risk_name": "KSNK list risk"}))
		result = ksnk_form.list_rows("environment-risk-level", txt="KSNK list")
		self.assertTrue(result["ok"])
		self.assertIn("KSNK list risk", [row["name"] for row in result["rows"]])
		self.assertTrue(result["columns"])
		row = next(row for row in result["rows"] if row["name"] == "KSNK list risk")
		self.assertIn("title", row)

	def test_submit_then_cancel_a_submittable_form(self):
		frappe.set_user("Administrator")
		doc = {
			"limit_code": "KSNK-FORM-LIM",
			"title": "KSNK form limit",
			"sample_type": "Surface",
			"method": "ATP",
			"parameter": "RLU",
			"limit_value": 250,
			"unit": "RLU",
			"legal_ref": "QD 3916",
			"effective_from": frappe.utils.nowdate(),
		}
		result = save(doctype="environmental-limit", doc=frappe.as_json(doc), action="submit")
		self.assertTrue(result["ok"], result)
		self.assertEqual(frappe.db.get_value("Environmental Limit", result["name"], "docstatus"), 1)
		got = ksnk_form.get("environmental-limit", result["name"])
		self.assertEqual(got["docstatus"], 1)
		cancelled = save(doctype="environmental-limit", name=result["name"], doc="{}", action="cancel")
		self.assertTrue(cancelled["ok"], cancelled)
		self.assertEqual(frappe.db.get_value("Environmental Limit", result["name"], "docstatus"), 2)
