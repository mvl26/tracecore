"""A-176 (b), (c), (d) trên giao diện khu Giám sát tuân thủ và trạm AUDIT: ô ngưỡng câu số trong trình sửa mẫu, khoảng
hợp lệ khi chấm phiếu, nút Hủy/Sửa dòng hóa chất, nút tạo hồ sơ ánh xạ trong khu (FR-M12-01, FR-M12-12, FR-M9-28)."""

import json

from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

FILES = ["public/js/tc_flow_shell.js", "public/js/tc_flow_ksnk.js", "public/js/tc_flow_ksnk_compliance.js"]
NAMES = [["TcFlow"], ["TcFlowKsnk"], ["TcKsnkReport", "TcKsnkCompliance"]]

AREA = r"""
const area = {
	esc,
	dot: (tone, text) => `<i data-tone="${tone}">${esc(text)}</i>`,
	msgHtml: (notice) => (notice ? `<div class="msg">${esc(notice.title)}|${esc(notice.reason || "")}</div>` : ""),
	errorHtml: () => "ERROR",
	loadingHtml: () => "LOADING",
	emptyHtml: (text) => `<p>${esc(text)}</p>`,
	field: (label, inner) => `<label><span>${esc(label)}</span>${inner}</label>`,
	input: (name, value, attrs) => `<input data-f="${name}" value="${esc(value || "")}" ${attrs || ""}>`,
	select: (name, rows, value) => `<select data-f="${name}">${rows.map(([k, l]) => `<option value="${k}"${String(k) === String(value || "") ? " selected" : ""}>${esc(l)}</option>`).join("")}</select>`,
	deskLink: (href, label) => `<button type="button" data-k="sf-link" data-href="${esc(href)}">${esc(label)}</button>`,
	day: (value) => value,
	page: { departments: [{ name: "ICU - MD", label: "ICU" }, { name: "Nhi - MD", label: "Nhi" }] },
	departments() { return this.page.departments; },
	refreshed: 0,
	refresh() { this.refreshed += 1; },
	reloadCounts() {},
	get: async () => ({ ok: true, data: {} }),
};
const sent = [];
area.send = async (_st, method, args) => { sent.push({ method, args }); return { ok: true, data: { name: "X-1", preview: {} } }; };
const panels = window.TcKsnkPanels;
"""


def run(testcase, body):
	return run_js(testcase, FILES, NAMES, AREA + body)


class TestTemplateNumberThresholds(FrappeTestCase):
	BODY = """const board_ = {
		options: { answer_types: ["Pass/Fail", "Choice", "Number", "Photo"], audit_types: [], scoring_methods: [], bundle_types: [] },
		templates: [],
		selected: { name: "MP-X-V1", template_code: "X", version_no: 1, docstatus: 0, status: "Draft", title: "X", can_edit: true, can_approve: true, items: [] },
	};
	const st = { state: "ready", board: board_, selected: "MP-X-V1", schedules: { schedules: [] } };
	st.edit = panels["mau-phieu"].editOf(board_.selected);
	st.edit.items = [
		{ item_code: "Q1", question: "Q", answer_type: "Pass/Fail", weight: 1, is_critical: 0 },
		{ item_code: "T1", question: "Temp", answer_type: "Number", weight: 1, is_critical: 0, min_value: 2, max_value: 8 },
	];
	"""

	def test_number_question_shows_min_and_max_boxes(self):
		out = run(self, self.BODY + 'emit(panels["mau-phieu"].html(area, st));')
		self.assertIn('data-f="it:1:min_value"', out)
		self.assertIn('data-f="it:1:max_value"', out)
		self.assertNotIn('data-f="it:0:min_value"', out)
		self.assertIn('value="2"', out)

	def test_save_sends_decimal_comma_as_number(self):
		out = run(
			self,
			self.BODY
			+ """panels["mau-phieu"].field(area, "it:1:max_value", { type: "text", value: "8,5" }, st);
			await panels["mau-phieu"].act(area, "tpl-save", { dataset: {} }, st);
			emit(JSON.parse(sent[0].args.values).items[1]);""",
		)
		self.assertEqual((out["min_value"], out["max_value"]), ("2", "8.5"))

	def test_zero_limit_is_kept_and_empty_means_no_limit(self):
		out = run(
			self,
			self.BODY
			+ """panels["mau-phieu"].field(area, "it:1:min_value", { type: "text", value: "" }, st);
			panels["mau-phieu"].field(area, "it:1:max_value", { type: "text", value: "0" }, st);
			await panels["mau-phieu"].act(area, "tpl-save", { dataset: {} }, st);
			emit({ item: JSON.parse(sent[0].args.values).items[1], html: panels["mau-phieu"].html(area, st) });""",
		)
		self.assertEqual((out["item"]["min_value"], out["item"]["max_value"]), ("", "0"))
		self.assertNotIn("cannot be set", out["html"])

	def test_unreadable_threshold_is_blocked_inline(self):
		out = run(
			self,
			self.BODY
			+ """panels["mau-phieu"].field(area, "it:1:min_value", { type: "text", value: "abc" }, st);
			await panels["mau-phieu"].act(area, "tpl-save", { dataset: {} }, st);
			emit({ sent: sent.length, html: panels["mau-phieu"].html(area, st) });""",
		)
		self.assertEqual(out["sent"], 0)
		self.assertIn("Temp", out["html"])

	def test_min_above_max_is_blocked_inline(self):
		out = run(
			self,
			self.BODY
			+ """panels["mau-phieu"].field(area, "it:1:min_value", { type: "text", value: "9" }, st);
			await panels["mau-phieu"].act(area, "tpl-save", { dataset: {} }, st);
			emit({ sent: sent.length, html: panels["mau-phieu"].html(area, st) });""",
		)
		self.assertEqual(out["sent"], 0)
		self.assertIn('class="msg"', out["html"])


class TestAuditNumberEntry(FrappeTestCase):
	BODY = """const template = { name: "MP-X-V1", title: "X", items: [
		{ item_code: "T1", question: "Temp", answer_type: "Number", min_value: 2, max_value: 8.5 },
		{ item_code: "Q1", question: "Q", answer_type: "Pass/Fail" },
	] };
	"""

	def test_range_text(self):
		out = run(
			self,
			"""emit([
				TcKsnkCompliance.rangeText({ min_value: 2, max_value: 8.5 }),
				TcKsnkCompliance.rangeText({ min_value: 2 }),
				TcKsnkCompliance.rangeText({ max_value: 8 }),
				TcKsnkCompliance.rangeText({}),
				TcKsnkCompliance.rangeText({ min_value: "0", max_value: "" }),
				TcKsnkCompliance.rangeText({ min_value: "", max_value: "0" }),
			]);""",
		)
		self.assertIn("2", out[0])
		self.assertIn("8,5", out[0])
		self.assertTrue(out[1] and out[2])
		self.assertEqual(out[3], "")
		self.assertIn("0", out[4])
		self.assertIn("0", out[5])

	def test_number_question_has_value_box_and_range(self):
		out = run(
			self,
			self.BODY
			+ """const st = { qi: 0, answers: {}, form: {} };
			emit(panels["ghi-phieu"].questionHtml(area, st, template, { departments: [] }));""",
		)
		self.assertIn('data-f="value:T1"', out)
		self.assertIn('inputmode="decimal"', out)
		self.assertIn("8,5", out)

	def test_values_join_the_answers_sent(self):
		out = run(
			self,
			self.BODY
			+ """const answers = JSON.stringify([{ item_code: "Q1", answer: "Pass", note: "" }]);
			emit(JSON.parse(TcKsnkCompliance.withValues(template, answers, { "value:T1": "7,5" })));""",
		)
		row = next(row for row in out if row["item_code"] == "T1")
		self.assertEqual(row["value"], "7,5")
		self.assertEqual(len(out), 2)


class TestStationAuditNumber(FrappeTestCase):
	def test_station_shows_range_and_sends_value(self):
		out = run_js(
			self,
			["public/js/station_audit.js"],
			[["TcAudit", "AuditForm"]],
			"""const template = { items: [
				{ item_code: "T1", question: "Temp", answer_type: "Number", min_value: 2, max_value: 8 },
				{ item_code: "Q1", question: "Q", answer_type: "Pass/Fail" },
			] };
			const form = Object.create(AuditForm.prototype);
			form.answers = { Q1: "Pass" }; form.notes = {}; form.values = { T1: "5" };
			emit({
				html: form.itemHtml(template.items[0]),
				rows: JSON.parse(TcAudit.payloadAnswers(template, form.answers, form.notes, form.values)),
			});""",
		)
		self.assertIn("data-aud-value", out["html"])
		self.assertIn("8", out["html"])
		row = next(row for row in out["rows"] if row["item_code"] == "T1")
		self.assertEqual(row["value"], "5")


CHEM = """const st = { state: "ready", view: "chemicals", year: 2026, quarter: 4, form: {}, data: {
	year: 2026, quarter: 4, can_write: true, can_cancel: true, can_import: true, can_create_profile: true, profiles: [],
	import_kind: "ic_chemical",
	items: [{ name: "VST", item_name: "VST nhanh", stock_uom: "Litre" }],
	summary: { departments: [], total: { litres: {} } },
	entries: [{ name: "HC-2026-00073", period: "2026-12", department: "Nhi - MD", department_name: "Nhi", item: "VST", item_name: "VST nhanh", qty: 13.7, uom: "Litre", source: "Manual Entry", source_ref: "SO-7", source_note: "Sổ khoa tháng 12" }],
	vendors: [], unaudited: [],
} };
"""


class TestChemicalRowActions(FrappeTestCase):
	def test_rows_show_source_details_and_actions(self):
		out = run(self, CHEM + 'emit(panels["hoa-chat"].html(area, st));')
		self.assertIn("HC-2026-00073", out)
		self.assertIn("SO-7", out)
		self.assertIn("Sổ khoa tháng 12", out)
		self.assertIn('data-k="c-ask"', out)
		self.assertIn('data-k="c-amend"', out)

	def test_no_actions_without_cancel_right(self):
		out = run(self, CHEM + 'st.data.can_cancel = false; emit(panels["hoa-chat"].html(area, st));')
		self.assertNotIn('data-k="c-ask"', out)
		self.assertNotIn('data-k="c-amend"', out)

	def test_cancel_needs_reason_then_calls_cancel_entry(self):
		out = run(
			self,
			CHEM
			+ """const el = { dataset: { name: "HC-2026-00073" } };
			await panels["hoa-chat"].act(area, "c-ask", el, st);
			const asked = panels["hoa-chat"].html(area, st);
			await panels["hoa-chat"].act(area, "c-yes", el, st);
			const blocked = { sent: sent.length, html: panels["hoa-chat"].html(area, st) };
			st.form.c_reason = "Nhập nhầm khoa";
			await panels["hoa-chat"].act(area, "c-yes", el, st);
			emit({ asked, blocked, sent });""",
		)
		self.assertIn('data-f="c_reason"', out["asked"])
		self.assertEqual(out["blocked"]["sent"], 0)
		self.assertIn('class="msg"', out["blocked"]["html"])
		self.assertEqual(out["sent"][0]["method"], "tracecore.v1.ic_chemical.cancel_entry")
		self.assertEqual(out["sent"][0]["args"]["name"], "HC-2026-00073")
		self.assertEqual(out["sent"][0]["args"]["reason"], "Nhập nhầm khoa")

	def test_amend_opens_prefilled_manual_form_and_saves_with_reason(self):
		out = run(
			self,
			CHEM
			+ """await panels["hoa-chat"].act(area, "c-amend", { dataset: { name: "HC-2026-00073" } }, st);
			const html = panels["hoa-chat"].html(area, st);
			const form = { ...st.form };
			st.preview = { period: "2026-12" };
			await panels["hoa-chat"].act(area, "m-save", { dataset: {} }, st);
			const blocked = sent.length;
			st.form.m_reason = "Sai số lượng";
			st.preview = { period: "2026-12" };
			await panels["hoa-chat"].act(area, "m-save", { dataset: {} }, st);
			emit({ html, form, blocked, sent });""",
		)
		self.assertEqual(out["form"]["m_qty"], "13,7")
		self.assertEqual(out["form"]["m_department"], "Nhi - MD")
		self.assertIn('data-f="m_reason"', out["html"])
		self.assertIn("HC-2026-00073", out["html"])
		self.assertEqual(out["blocked"], 0)
		call = out["sent"][0]
		self.assertEqual(call["method"], "tracecore.v1.ic_chemical.amend_entry")
		self.assertEqual((call["args"]["name"], call["args"]["reason"]), ("HC-2026-00073", "Sai số lượng"))
		self.assertEqual(json.loads(call["args"]["values"])["qty"], "13,7")


class TestImportWithoutProfile(FrappeTestCase):
	def test_create_profile_opens_in_the_area(self):
		out = run(self, CHEM + 'st.panel = "import"; emit(panels["hoa-chat"].html(area, st));')
		self.assertIn('data-k="sf-link"', out)
		self.assertIn("/app/import-mapping-profile/new?import_kind=ic_chemical", out)
		self.assertNotIn(' href="/app/', out)

	def test_profile_list_reloads_after_the_profile_form_is_saved(self):
		out = run_js(
			self,
			[*FILES, "public/js/tc_flow_ksnk_form.js"],
			[*NAMES, ["TcKsnkSheet"]],
			AREA
			+ CHEM
			+ """st.panel = "import";
			area.panel = () => panels["hoa-chat"];
			area.st = () => st;
			area.get = async () => ({ ok: true, data: { ...st.data, profiles: [{ name: "Mẫu Dược", file_format: "CSV" }] } });
			const sheet = new TcKsnkSheet(area);
			sheet.stack = [{ kind: "form" }];
			sheet.dirty = true; // form hồ sơ ánh xạ vừa lưu
			await sheet.back();
			emit({ panel: st.panel, html: panels["hoa-chat"].html(area, st) });""",
		)
		self.assertEqual(out["panel"], "import")
		self.assertIn("Mẫu Dược", out["html"])
		self.assertNotIn('data-k="sf-link"', out["html"])
