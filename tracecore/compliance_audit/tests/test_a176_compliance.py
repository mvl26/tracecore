"""A-176 (c), (d): ngưỡng câu hỏi dạng số của mẫu phiếu (FR-M12-01, BRU-AUD-001/003) và sửa/hủy dòng hóa chất KSNK
đã ghi sổ trong khu (FR-M12-12)."""

import json
import uuid

import frappe
from frappe.utils import today

from tracecore.compliance_audit import board, chemicals, pda, scoring, templates
from tracecore.compliance_audit.doctype.audit_session.test_audit_session import AuditSessionCase
from tracecore.compliance_audit.tests import chemical_factories as cf
from tracecore.compliance_audit.tests.factories import template_values
from tracecore.core.errors import BlockedError
from tracecore.tests.factories import make_department, make_user
from tracecore.tests.utils import IsolatedTestCase, bru, request_headers
from tracecore.v1 import ic_chemical

TS = "2026-12-04T10:00:00+07:00"
PASS_ITEMS = (("PNC-01", "Hand hygiene", "Hand hygiene before gloving", 1, 0),)
TEMP_QUESTION = "Fridge temperature (degrees C)"


def _number_item(code="TEMP", min_value=None, max_value=None, weight=1, question=TEMP_QUESTION):
	return {
		"item_code": code,
		"section": "Storage",
		"question": question,
		"answer_type": "Number",
		"weight": weight,
		"min_value": min_value,
		"max_value": max_value,
	}


def _template(code, number_items, submit=True, **values):
	doc = frappe.get_doc(templates_values(code, number_items, **values)).insert(ignore_permissions=True)
	if submit:
		doc.submit()
	return doc


def templates_values(code, number_items, **values):
	data = template_values(code, items=PASS_ITEMS, **values)
	data["items"] = data["items"] + list(number_items)
	return data


def _key():
	return {"X-Idempotency-Key": str(uuid.uuid4())}


class TestNumberThresholdTemplate(IsolatedTestCase):
	def test_item_has_optional_min_and_max_for_number_questions(self):
		meta = frappe.get_meta(templates.ITEM_DOCTYPE)
		for field in ("min_value", "max_value"):
			df = meta.get_field(field)
			self.assertEqual(df.fieldtype, "Data")  # rỗng = không đặt ngưỡng, "0" là ngưỡng 0
			self.assertFalse(df.reqd)
			self.assertIn("Number", df.depends_on)

	def test_min_greater_than_max_is_blocked_naming_the_question(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			_template("T-A176-MINMAX", [_number_item(min_value=10, max_value=2)], submit=False)
		self.assertIn(TEMP_QUESTION, str(caught.exception))

	def test_choice_question_needs_choices(self):
		item = {**_number_item(), "answer_type": "Choice", "options": ""}
		with self.assertRaises(frappe.ValidationError):
			_template("T-A176-CHOICE", [item], submit=False)

	def test_thresholds_only_kept_on_number_questions(self):
		item = {**_number_item(min_value=1, max_value=5), "answer_type": "Photo"}
		doc = _template("T-A176-PHOTO", [item], submit=False)
		self.assertIsNone(doc.items[1].min_value)
		self.assertIsNone(doc.items[1].max_value)

	@bru("BRU-AUD-001")
	def test_approved_version_thresholds_are_locked(self):
		doc = _template("T-A176-LOCK", [_number_item(min_value=2, max_value=8)])
		doc.reload()
		doc.items[1].max_value = 12
		with self.assertRaises(frappe.ValidationError):
			doc.save()

	def test_board_and_station_context_carry_thresholds(self):
		doc = _template("T-A176-CTX", [_number_item(min_value=2, max_value=8)])
		detail = board._detail(doc.name)
		item = next(row for row in detail["items"] if row["item_code"] == "TEMP")
		self.assertEqual((item["min_value"], item["max_value"]), ("2", "8"))
		active = next(row for row in pda.active_templates(today()) if row.name == doc.name)
		item = next(row for row in active["items"] if row.item_code == "TEMP")
		self.assertEqual((item.min_value, item.max_value), ("2", "8"))

	def test_board_save_template_keeps_thresholds(self):
		values = templates_values("T-A176-SAVE", [_number_item(min_value="0", max_value="4,5")])
		values.pop("doctype")
		result = board.save_template(values)
		self.assertTrue(result.get("ok"), result)
		doc = frappe.get_doc(templates.DOCTYPE, result["name"])
		self.assertEqual((doc.items[1].min_value, doc.items[1].max_value), ("0", "4.5"))

	def test_limits_are_text_kept_as_standard_numbers(self):
		self.assertEqual(frappe.get_meta(templates.ITEM_DOCTYPE).get_field("min_value").fieldtype, "Data")
		doc = _template("T-A176-NORM", [_number_item(min_value="-2,5", max_value="")], submit=False)
		self.assertEqual((doc.items[1].min_value, doc.items[1].max_value), ("-2.5", None))

	def test_limit_that_is_not_a_number_is_blocked_naming_the_question(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			_template("T-A176-NAN", [_number_item(min_value="abc")], submit=False)
		self.assertIn(TEMP_QUESTION, str(caught.exception))


class TestNumberThresholdScoring(AuditSessionCase):
	def use(self, *number_items, scoring_method="Weighted Score"):
		self.template = _template(
			f"T-A176-{frappe.generate_hash(length=6).upper()}",
			number_items,
			scoring_method=scoring_method,
		)

	def session(self, value, answer="Pass", submit=False):
		rows = [{"item_code": "PNC-01", "answer": answer}]
		if value is not None:
			rows.append({"item_code": "TEMP", "value": value})
		doc = frappe.get_doc(
			{
				"doctype": "Audit Session",
				"audit_template": self.template.name,
				"department": self.dept_a,
				"observer": self.observer,
				"answers": rows,
			}
		).insert()
		if submit:
			doc.submit()
		return doc

	@bru("BRU-AUD-003")
	def test_value_outside_range_fails_the_question(self):
		self.use(_number_item(min_value=2, max_value=8))
		doc = self.session("12")
		row = next(row for row in doc.answers if row.item_code == "TEMP")
		self.assertEqual(row.answer, scoring.FAIL)
		self.assertEqual((doc.score_pct, doc.result), (50.0, "Pass"))

	@bru("BRU-AUD-003")
	def test_value_inside_range_passes_and_takes_decimal_comma(self):
		self.use(_number_item(min_value=2, max_value=8))
		doc = self.session("8,0")
		row = next(row for row in doc.answers if row.item_code == "TEMP")
		self.assertEqual(row.answer, scoring.PASS)
		self.assertEqual(doc.score_pct, 100.0)

	def test_one_sided_threshold(self):
		self.use(_number_item(min_value=None, max_value=8))
		self.assertEqual(self.session("-5").score_pct, 100.0)
		self.assertEqual(self.session("9").score_pct, 50.0)

	@bru("BRU-AUD-003")
	def test_max_zero_is_a_real_limit(self):
		self.use(_number_item(max_value="0"))
		self.assertEqual(self.session("0").score_pct, 100.0)
		self.assertEqual(self.session("1").score_pct, 50.0)
		self.assertEqual(self.session("-3").score_pct, 100.0)

	@bru("BRU-AUD-003")
	def test_min_zero_is_a_real_limit(self):
		self.use(_number_item(min_value="0"))
		self.assertEqual(self.session("0").score_pct, 100.0)
		self.assertEqual(self.session("-0,5").score_pct, 50.0)
		self.assertEqual(self.session("99").score_pct, 100.0)

	def test_all_or_none_fails_on_value_outside_range(self):
		self.use(_number_item(min_value=2, max_value=8), scoring_method="All or None")
		self.assertEqual(self.session("1").result, "Fail")
		self.assertEqual(self.session("5").result, "Pass")

	def test_number_without_threshold_scored_as_before(self):
		self.use(_number_item())
		doc = self.session("999")
		row = next(row for row in doc.answers if row.item_code == "TEMP")
		self.assertFalse(row.answer)
		self.assertEqual(doc.score_pct, 100.0)

	def test_unanswered_number_is_left_out(self):
		self.use(_number_item(min_value=2, max_value=8))
		self.assertEqual(self.session(None).score_pct, 100.0)

	def test_unreadable_value_is_blocked(self):
		self.use(_number_item(min_value=2, max_value=8))
		with self.assertRaises(BlockedError) as caught:
			self.session("abc")
		self.assertEqual(caught.exception.block.code, "AUDIT_NUMBER_INVALID")

	def test_failed_number_question_posts_without_note(self):
		self.use(_number_item(min_value=2, max_value=8))
		doc = self.session("12", submit=True)
		self.assertEqual(doc.docstatus, 1)

	def test_scoring_unit_ignores_number_rows_without_bounds(self):
		row = frappe._dict(item_code="N", answer="Fail", weight=9, is_critical=0, answer_type="Number")
		ok = frappe._dict(item_code="A", answer="Pass", weight=1, is_critical=0, answer_type="Pass/Fail")
		doc = frappe._dict(scoring_method="Weighted Score", answers=[ok, row])
		self.assertEqual(scoring.score(doc, frappe._dict())[0], 100.0)
		self.assertEqual(scoring.score(doc, frappe._dict(number_bounds={"N": (0, 1)}))[0], 10.0)


class ChemicalFixCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.department = make_department("KSNK Test A176 hóa chất")
		self.item = cf.make_chemical("TC-HC-A176", "Hand Rub")
		self.period = today()[:7]
		self.r09 = make_user("a176-chem-r09@example.com", ["TC R09"])
		self.r13 = make_user("a176-chem-r13@example.com", ["TC R13"])

	def values(self, **extra):
		return json.dumps(
			{
				"period": self.period,
				"department": self.department,
				"item": self.item,
				"qty": "6,5",
				"source_note": "Sổ khoa, sửa số",
				**extra,
			}
		)


class TestChemicalCancelAmendService(ChemicalFixCase):
	def test_cancel_entry_needs_reason_and_logs_it(self):
		doc = cf.record(self.item, self.department, 4)
		with self.assertRaises(frappe.ValidationError):
			chemicals.cancel_entry(doc.name, "  ")
		chemicals.cancel_entry(doc.name, "Nhập nhầm khoa")
		doc.reload()
		self.assertEqual((doc.docstatus, doc.cancel_reason), (2, "Nhập nhầm khoa"))
		self.assertTrue(
			frappe.db.exists(
				"Audit Log",
				{"ref_name": doc.name, "action": "Cancel", "reason": ["like", "%Nhập nhầm khoa%"]},
			)
		)

	def test_amend_entry_cancels_old_and_posts_amended_copy(self):
		doc = cf.record(self.item, self.department, 4, source_ref="SO-12")
		new = chemicals.amend_entry(doc.name, {**json.loads(self.values()), "qty": 6.5}, "Sai số lượng")
		doc.reload()
		self.assertEqual(doc.docstatus, 2)
		self.assertIn("Sai số lượng", doc.cancel_reason)
		self.assertEqual((new.docstatus, new.amended_from, new.qty), (1, doc.name, 6.5))
		self.assertEqual((new.source, new.source_ref), (chemicals.MANUAL, "SO-12"))
		self.assertEqual(new.confirmed_by, frappe.session.user)
		self.assertTrue(frappe.db.exists("Audit Log", {"ref_name": new.name, "action": "Submit"}))

	def test_cancelled_row_leaves_the_totals(self):
		dept = make_department("KSNK Test A176 tổng")
		keep = cf.record(self.item, dept, 3)
		drop = cf.record(self.item, dept, 5)
		chemicals.cancel_entry(drop.name, "Trùng")
		year, quarter = chemicals.quarter_of(self.period)
		row = next(d for d in chemicals.summary(year, quarter)["departments"] if d["department"] == dept)
		self.assertEqual(row["litres"]["Hand Rub"], 3)
		self.assertTrue(keep.name)

	def test_amend_cancelled_entry_is_refused(self):
		doc = cf.record(self.item, self.department, 4)
		chemicals.cancel_entry(doc.name, "x")
		with self.assertRaises(frappe.ValidationError):
			chemicals.amend_entry(doc.name, json.loads(self.values()), "y")


class TestChemicalCancelAmendApi(ChemicalFixCase):
	def test_overview_lists_posted_entries_with_source_details(self):
		doc = cf.record(self.item, self.department, 2, source_note="Sổ kho tháng 12", source_ref="PX-9")
		gone = cf.record(self.item, self.department, 1)
		chemicals.cancel_entry(gone.name, "x")
		frappe.set_user(self.r09)
		data = ic_chemical.overview()
		self.assertTrue(data["can_cancel"])
		names = [row["name"] for row in data["entries"]]
		self.assertIn(doc.name, names)
		self.assertNotIn(gone.name, names)
		row = next(row for row in data["entries"] if row["name"] == doc.name)
		self.assertEqual((row["source_ref"], row["source_note"]), ("PX-9", "Sổ kho tháng 12"))
		frappe.set_user(self.r13)
		self.assertFalse(ic_chemical.overview()["can_cancel"])

	def test_cancel_entry_rpc(self):
		doc = cf.record(self.item, self.department, 2)
		frappe.set_user(self.r09)
		with request_headers(_key()):
			missing = ic_chemical.cancel_entry(name=doc.name, reason="", client_ts=TS)
		self.assertFalse(missing["ok"])
		self.assertTrue(missing["error"]["reason"])
		with request_headers(_key()):
			done = ic_chemical.cancel_entry(name=doc.name, reason="Nhập nhầm", client_ts=TS)
		self.assertTrue(done["ok"], done)
		self.assertEqual(frappe.db.get_value(chemicals.DOCTYPE, doc.name, "docstatus"), 2)

	def test_amend_entry_rpc(self):
		doc = cf.record(self.item, self.department, 2)
		frappe.set_user(self.r09)
		with request_headers(_key()):
			missing = ic_chemical.amend_entry(
				name=doc.name, values=self.values(), reason="", confirm=1, client_ts=TS
			)
		self.assertFalse(missing["ok"])
		with request_headers(_key()):
			done = ic_chemical.amend_entry(
				name=doc.name, values=self.values(), reason="Sai số", confirm=1, client_ts=TS
			)
		self.assertTrue(done["ok"], done)
		new = frappe.get_doc(chemicals.DOCTYPE, done["name"])
		self.assertEqual((new.amended_from, new.qty, new.docstatus), (doc.name, 6.5, 1))

	def test_r13_cannot_cancel_or_amend(self):
		doc = cf.record(self.item, self.department, 2)
		frappe.set_user(self.r13)
		with request_headers(_key()), self.assertRaises(frappe.PermissionError):
			ic_chemical.cancel_entry(name=doc.name, reason="x", client_ts=TS)
		with request_headers(_key()), self.assertRaises(frappe.PermissionError):
			ic_chemical.amend_entry(name=doc.name, values=self.values(), reason="x", confirm=1, client_ts=TS)
