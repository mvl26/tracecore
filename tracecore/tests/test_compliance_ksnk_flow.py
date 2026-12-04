"""Khu Giám sát tuân thủ trên trang home: sửa lỗi sau đợt test tay 03/12/2026 (FR-M12-05, FR-M12-11, FR-M12-14,
FR-M9-48.5; BRU-AUD-002). Chạy mã màn thật trong Node với một `area` giả."""

from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

FILES = ["public/js/tc_flow_shell.js", "public/js/tc_flow_ksnk.js", "public/js/tc_flow_ksnk_compliance.js"]
NAMES = [["TcFlow"], ["TcFlowKsnk"], ["TcKsnkReport", "TcKsnkCompliance"]]

AREA = r"""
const area = {
	esc,
	dot: (tone, text) => `<i data-tone="${tone}">${esc(text)}</i>`,
	msgHtml: (notice) => (notice ? `<div class="msg">${esc(notice.title)}</div>` : ""),
	errorHtml: () => "ERROR",
	loadingHtml: () => "LOADING",
	emptyHtml: (text) => `<p>${esc(text)}</p>`,
	field: (label, inner) => `<label><span>${esc(label)}</span>${inner}</label>`,
	input: (name, value, attrs) => `<input data-f="${name}" value="${esc(value || "")}" ${attrs || ""}>`,
	select: (name, rows) => `<select data-f="${name}">${rows.map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("")}</select>`,
	day: (value) => value,
	page: { departments: [{ name: "ICU - MD", label: "ICU" }, { name: "Nhi - MD", label: "Nhi" }] },
	departments() { return this.page.departments; },
	refreshed: 0,
	refresh() { this.refreshed += 1; },
};
const panels = window.TcKsnkPanels;
const board = {
	cards: { posted: 4, passed: 2, scored: 2, pass_rate: 100 },
	rows: [
		{ template_code: "PPE", template_title: "PPE", department: "ICU - MD", sessions: 2, passed: 2, scored: 2, unit: "audit", pass_rate: 100, sample_note: "", rate_label: "100 % (n = 2)", avg_score: 90.9, critical_failed: 0 },
		{ template_code: "AON", template_title: "CLABSI", department: "ICU - MD", sessions: 1, passed: 1, scored: 1, unit: "audit", pass_rate: 100, sample_note: "", rate_label: "100 % (n = 1)", avg_score: null, critical_failed: 0 },
		{ template_code: "VST", template_title: "VST", department: "ICU - MD", sessions: 2, passed: 2, scored: 4, unit: "opportunity", pass_rate: 50, sample_note: "Insufficient sample", rate_label: "50 % (n = 4)", avg_score: 50, critical_failed: 0 },
	],
	hand_hygiene: { total: 4, moment: [{ key: "1", total: 4, actioned: 2, rate: 50 }] },
	recent: [{ name: "GS-1", department: "ICU - MD", template_title: "PPE", audit_date: "2026-12-02", result: "Fail", nc_status: "Opened", nc_name: "NC-2026-00010" }],
	pending: [{ name: "GS-2", department: "ICU - MD", failed_items: [{ question: "Q" }] }],
	can_decide: true,
};
"""


def run(testcase, body):
	return run_js(testcase, FILES, NAMES, AREA + body)


class TestComplianceReportPanel(FrappeTestCase):
	def test_department_rate_counts_audits_not_opportunities(self):  # BRU-AUD-002
		out = run(self, "emit(TcKsnkReport.byDepartment(board.rows));")
		self.assertEqual(len(out), 1)
		self.assertEqual((out[0]["passed"], out[0]["scored"]), (3, 3))
		self.assertFalse(out[0]["short"])

	def test_export_downloads_in_the_area(self):  # FR-M12-14
		out = run(
			self,
			"""const st = { state: "ready", period: "month", filters: { audit_type: "Hand Hygiene" }, board };
			emit({ html: panels["tuan-thu"].html(area, st), url: TcKsnkReport.exportUrl(st, new Date(2026, 11, 4)) });""",
		)
		self.assertNotIn("/app/", out["html"].replace('href="/app/incident-capa/', ""))
		self.assertIn("/api/method/tracecore.v1.audit.export_compliance?", out["html"])
		self.assertIn("download", out["html"])
		self.assertEqual(
			out["url"],
			"/api/method/tracecore.v1.audit.export_compliance?from_date=2026-12-01&to_date=2026-12-04&audit_type=Hand+Hygiene",
		)

	def test_nc_is_opened_in_the_area_and_average_of_all_or_none_is_a_dash(self):
		out = run(
			self,
			"""const st = { state: "ready", period: "month", filters: {}, board, more: true };
			emit(panels["tuan-thu"].html(area, st));""",
		)
		self.assertIn('href="/app/incident-capa/NC-2026-00010"', out)
		self.assertIn("—", out)
		self.assertIn("opportunities", out)

	def test_open_nc_asks_for_confirmation_and_reason_form_submits_on_enter(self):
		out = run(
			self,
			"""const st = { state: "ready", period: "month", filters: {}, board };
			const sent = [];
			area.send = async (_st, method) => { sent.push(method); return { ok: true, data: { incident: "NC-1" } }; };
			area.reloadCounts = () => {};
			await panels["tuan-thu"].act(area, "nc-open", { dataset: { name: "GS-2" } }, st);
			const asking = panels["tuan-thu"].html(area, st);
			st.dismiss = "GS-2"; st.confirmNc = null;
			const dismiss = panels["tuan-thu"].html(area, st);
			emit({ sent, asking, dismiss });""",
		)
		self.assertEqual(out["sent"], [])
		self.assertIn('data-k="nc-open-yes"', out["asking"])
		self.assertIn('<form data-k="nc-dismiss" data-name="GS-2"', out["dismiss"])


class TestTemplateEditor(FrappeTestCase):
	BODY = """const board_ = {
		can_create: true,
		options: { answer_types: ["Pass/Fail", "Choice", "Number", "Photo"], audit_types: [], scoring_methods: [], bundle_types: [] },
		templates: [],
		selected: { name: "MP-X-V1", template_code: "X", version_no: 1, docstatus: 0, status: "Draft", title: "X", can_edit: true, can_approve: true, items: [] },
	};
	const st = { state: "ready", board: board_, selected: "MP-X-V1", schedules: { schedules: [] } };
	st.edit = panels["mau-phieu"].editOf(board_.selected);
	st.edit.items = [{ item_code: "Q1", question: "Q", answer_type: "Choice", weight: 1, is_critical: 0, options: "" }];
	"""

	def test_choice_question_has_choices_box_and_labels(self):
		out = run(self, self.BODY + 'emit(panels["mau-phieu"].html(area, st));')
		self.assertIn('data-f="it:0:options"', out)
		self.assertIn('aria-label="Question code"', out)
		self.assertNotIn('placeholder="Code"', out)

	def test_leaving_with_changes_asks_first(self):
		out = run(
			self,
			self.BODY
			+ """panels["mau-phieu"].field(area, "it:0:question", { type: "text", value: "New" }, st);
			await panels["mau-phieu"].act(area, "tpl-list", { dataset: {} }, st);
			const kept = Boolean(st.edit);
			const html = panels["mau-phieu"].html(area, st);
			await panels["mau-phieu"].act(area, "tpl-discard", { dataset: {} }, st);
			emit({ kept, html, after: Boolean(st.edit) });""",
		)
		self.assertTrue(out["kept"])
		self.assertIn('data-k="tpl-discard"', out["html"])
		self.assertFalse(out["after"])

	def test_approve_asks_for_confirmation(self):
		out = run(
			self,
			self.BODY
			+ """const sent = [];
			area.send = async (_st, method) => { sent.push(method); return { ok: true, data: {} }; };
			await panels["mau-phieu"].act(area, "tpl-approve", { dataset: {} }, st);
			emit({ sent, html: panels["mau-phieu"].html(area, st) });""",
		)
		self.assertEqual(out["sent"], [])
		self.assertIn('data-k="tpl-approve-yes"', out["html"])

	def test_selected_department_chip_has_a_check_mark(self):
		out = run(
			self,
			self.BODY
			+ """st.edit = null; st.sched = { frequency: "Monthly", departments: ["ICU - MD"] };
			emit(panels["mau-phieu"].html(area, st));""",
		)
		self.assertIn("✓ ICU", out)
		self.assertNotIn("✓ Nhi", out)


class TestChemicalsPanel(FrappeTestCase):
	BODY = """const st = { state: "ready", view: "chemicals", year: 2026, quarter: 4, form: {}, data: {
		year: 2026, quarter: 4, can_write: true, can_import: true, can_create_profile: false, profiles: [],
		items: [{ name: "VST", item_name: "VST nhanh", stock_uom: "Litre" }], summary: { departments: [{ department: "Nhi - MD", department_name: "Nhi", litres: { "Hand Rub": 1 }, sources: ["Manual Entry"] }], total: { litres: {} } },
		vendors: [], unaudited: [],
	} };
	"""

	def test_export_downloads_in_the_area(self):
		out = run(self, self.BODY + 'emit(panels["hoa-chat"].html(area, st));')
		self.assertNotIn("/app/", out)
		self.assertIn(
			'href="/api/method/tracecore.v1.ic_chemical.export_consumption?year=2026&amp;quarter=4"', out
		)

	def test_quantity_takes_decimal_comma_and_enter_checks(self):
		out = run(self, self.BODY + 'st.panel = "manual"; emit(panels["hoa-chat"].html(area, st));')
		self.assertIn('inputmode="decimal"', out)
		self.assertNotIn('type="number"', out)
		self.assertIn('<form data-k="m-check"', out)

	def test_import_without_profile_explains_what_to_do(self):
		out = run(self, self.BODY + 'st.panel = "import"; emit(panels["hoa-chat"].html(area, st));')
		self.assertIn("mapping profile", out)
