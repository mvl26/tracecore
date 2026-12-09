"""Khu Giám sát NKBV trên trang home (tc_flow_ksnk_hai.js): lỗi từ đợt test người dùng 03/12/2026 (~/ksnk_reports/hai.md).

Màn chạy thật trong Node với một khu giả (các hàm dựng HTML lấy từ TcKsnkArea): không link sang Desk hay tab mới, bước
đã quyết định có dấu ✓, số đến hạn / quá hạn tách riêng, Enter trong ô lý do, kiểm tra trước khi gửi.
"""

from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

FILES = ["public/js/tc_flow_shell.js", "public/js/tc_flow_ksnk.js", "public/js/tc_flow_ksnk_hai.js"]
NAMES = [["TcFlow"], ["TcFlowKsnk", "TcKsnkArea"], ["TcKsnkHai", "TcKsnkHaiImport"]]

SETUP = r"""
globalThis.frappe = {
	datetime: {
		get_today: () => "2026-12-04",
		now_datetime: () => "2026-12-04 09:00:00",
		str_to_user: (d) => String(d).split("-").reverse().join("/"),
	},
	utils: { escape_html: esc },
	session: { user: "r01@test", user_fullname: "R01" },
	csrf_token: "t",
};
const opened = [];
globalThis.window.open = (url) => opened.push(url);
const fetched = [];
globalThis.fetch = async (url) => {
	fetched.push(url);
	return {
		ok: true,
		status: 200,
		headers: { get: (key) => (key.toLowerCase() === "content-disposition" ? 'attachment; filename="a.xlsx"' : "application/octet-stream") },
		blob: async () => ({}),
		json: async () => ({}),
	};
};
globalThis.URL = { createObjectURL: () => "blob:x", revokeObjectURL: () => {} };
globalThis.document = {
	createElement: () => ({ click() { fetched.push("clicked"); }, remove() {}, style: {} }),
	body: { appendChild() {} },
};
const P = window.TcKsnkPanels;
function makeArea(responses = {}) {
	const area = Object.create(TcKsnkArea.prototype);
	area.esc = esc;
	area.page = {
		departments: [{ name: "HSTC", label: "Hồi sức tích cực" }],
		loadingHtml: () => "<p>loading</p>",
		connectionReason: () => "offline",
	};
	area.sheet = null;
	area.store = {};
	area.calls = [];
	area.desks = [];
	area.readOnly = () => false;
	area.refresh = () => {};
	area.reloadCounts = () => {};
	area.openDesk = (href) => { area.desks.push(href); return true; };
	area.desk = async (method, args, write) => {
		area.calls.push([method, args, write]);
		const r = responses[method];
		if (typeof r === "function") return r(args);
		return r || { ok: true, data: {} };
	};
	return area;
}
const caseDetail = (extra = {}) => ({
	name: "CA-2026-00046", def_code: "VAP", patient_code_masked: "***-001", department: "HSTC",
	department_name: "Hồi sức tích cực", status: "Suspected", docstatus: 0, case_definition: "VAP-v1",
	admission_at: "2026-11-20 08:00:00", onset_date: "2026-11-25", time_check: "Met", reporting_period: "2026-11",
	isolates: [], thresholds: {}, ...extra,
});
const caseData = (extra = {}) => ({
	current_period: "2026-12", current_locked: 0, cases: [], can_create: true, can_decide: true, can_lock: true,
	can_reveal: true,
	periods: [
		{ month: "2026-12", locked: 0, missing_wards: 8 },
		{ month: "2026-11", locked: 0, missing_wards: 0 },
		{ month: "2026-10", locked: 1, locked_by_name: "A", locked_on: "2026-11-02 08:00:00" },
	],
	...extra,
});
"""


def run(testcase, body):
	return run_js(testcase, FILES, NAMES, SETUP + body)


class TestHaiAreaNoDeskLinks(FrappeTestCase):
	def test_no_desk_href_or_new_tab(self):  # hai.md 12
		out = run(
			self,
			"""const area = makeArea();
			const cases = P["ca-nkbv"];
			const list = cases.listHtml(area, { data: caseData(), form: {} });
			const st = { data: caseData(), detail: caseDetail(), step: 1, form: {}, selected: "CA-2026-00046", detailState: "ready" };
			const info = cases.caseHtml(area, st);
			const nkvm = P["nkvm"];
			const surgery = nkvm.surgeryHtml(area, {
				data: { can_write: true, definitions: [] }, form: {},
				detail: { name: "PT-2026-00364", followups: [], hai_case: "CA-2026-00047", case_status: { status: "Suspected" } },
			});
			const census = P["mau-so"].html(area, { form: {} });
			const alerts = P["bao-cao-nkbv"].alertsHtml(area, { alerts: { configured: false, can_review: true }, form: {} });
			const all = list + info + surgery + census + alerts;
			const btn = { dataset: { href: "/app/hai-case/new" } };
			await cases.act(area, "hai-open", btn, { form: {} });
			emit({
				desk: (all.match(/[^-]href="\\/app\\//g) || []).length,
				blank: all.includes("_blank"),
				arrow: all.includes("↗"),
				newCase: list.includes('data-k="hai-open" data-href="/app/hai-case/new"'),
				portal: census.includes('href="/ksnk-khoa/mau-so"'),
				opened: area.desks,
			});""",
		)
		self.assertEqual(out["desk"], 0)
		self.assertFalse(out["blank"])
		self.assertFalse(out["arrow"])
		self.assertTrue(out["newCase"])
		self.assertTrue(out["portal"])
		self.assertEqual(out["opened"], ["/app/hai-case/new"])

	def test_downloads_stay_on_the_page(self):  # hai.md 12: Tải xuống gọi window.open
		out = run(
			self,
			"""const area = makeArea();
			const st = { form: { e_from: "2026-10", e_to: "2026-11" }, kinds: [{ key: "ssi_cases", profiles: [] }], period: "2026-11" };
			await P["bao-cao-nkbv"].act(area, "download", {}, st);
			const st2 = { form: {} };
			await TcKsnkHaiImport.act(area, "i-template", {}, st2, "ward_census");
			emit({ opened, fetched, notice: st.notice || null });""",
		)
		self.assertEqual(out["opened"], [])
		self.assertTrue(out["fetched"][0].startswith("/api/method/tracecore.v1.exports.download?"))
		self.assertIn("clicked", out["fetched"])
		self.assertTrue(any("imports.template" in url for url in out["fetched"]))


class TestHaiCaseScreen(FrappeTestCase):
	def test_decided_step_shows_check_and_no_desk_hint(self):  # hai.md 5, 8
		out = run(
			self,
			"""const area = makeArea();
			const cases = P["ca-nkbv"];
			const st = { data: caseData(), step: 3, form: {}, selected: "CA-2026-00046", detailState: "ready",
				detail: caseDetail({ status: "Excluded", docstatus: 1, exclusion_reason: "x" }) };
			const decided = cases.caseHtml(area, st);
			st.detail = caseDetail();
			const open = cases.caseHtml(area, st);
			emit({ decided, open });""",
		)
		self.assertNotIn("<i>3</i>", out["decided"])
		self.assertIn("<i>3</i>", out["open"])
		self.assertNotIn("Desk", out["open"])

	def test_reason_fields_submit_on_enter(self):  # hai.md 7
		out = run(
			self,
			"""const area = makeArea();
			const cases = P["ca-nkbv"];
			const base = { data: caseData(), step: 3, form: {}, selected: "CA-2026-00046", detailState: "ready" };
			const exclude = cases.caseHtml(area, { ...base, deciding: "exclude", detail: caseDetail() });
			const exception = cases.caseHtml(area, { ...base, detail: caseDetail({ time_check: "Not met" }) });
			const reveal = cases.caseHtml(area, { ...base, step: 1, revealAsk: true, detail: caseDetail() });
			const unlock = cases.periodsHtml(area, { data: caseData(), form: {}, unlockAsk: "2026-10" });
			emit({ exclude, exception, reveal, unlock });""",
		)
		self.assertIn('<form class="tck-decide" data-k="exclude"', out["exclude"])
		self.assertIn('data-k="confirm"', out["exception"])
		self.assertRegex(out["exception"], r'<form[^>]*data-k="confirm"')
		self.assertIn('<form class="tck-decide" data-k="reveal"', out["reveal"])
		self.assertIn('<form class="tck-decide" data-k="unlock" data-month="2026-10"', out["unlock"])

	def test_required_notice_clears_when_typing(self):  # hai.md 7: báo lỗi cũ còn sau khi nhập
		out = run(
			self,
			"""const area = makeArea();
			area.item = "ca-nkbv";
			const st = area.st("ca-nkbv");
			st.form = {};
			st.notice = TcKsnkHai.required("Reason required", "r", "a");
			TcKsnkHai.typed(area, { target: { dataset: { f: "exclude_reason" }, value: "x" } });
			const cleared = st.notice;
			st.notice = { tone: "pass", title: "Saved" };
			TcKsnkHai.typed(area, { target: { dataset: { f: "exclude_reason" }, value: "xy" } });
			emit({ cleared, kept: st.notice });""",
		)
		self.assertIsNone(out["cleared"])
		self.assertEqual(out["kept"]["title"], "Saved")

	def test_no_internal_role_codes_on_screen(self):  # ghi chú nội bộ lộ ra giao diện
		out = run(
			self,
			"""const area = makeArea();
			const cases = P["ca-nkbv"];
			const st = { data: caseData({ can_decide: false }), step: 3, form: {}, selected: "x", detailState: "ready", detail: caseDetail() };
			const html = cases.caseHtml(area, st) + cases.caseHtml(area, { ...st, data: caseData(), step: 1, revealAsk: true })
				+ cases.periodsHtml(area, { data: caseData(), form: {} })
				+ cases.periodsHtml(area, { data: caseData({ can_lock: false }), form: {} })
				+ P["nkvm"].caseHtml(area, { data: { definitions: [] }, form: {}, detail: { name: "PT-1" } });
			emit(html);""",
		)
		self.assertNotRegex(out, r"\bR(0\d|1[0-3])\b")

	def test_period_line_follows_filter_and_empty_filter_offers_reset(self):  # hai.md 9, 14
		out = run(
			self,
			"""const area = makeArea();
			const cases = P["ca-nkbv"];
			const all = cases.listHtml(area, { data: caseData(), form: {} });
			const filtered = cases.listHtml(area, { data: caseData(), form: {}, period: "2026-11" });
			const st = { data: caseData(), form: {}, period: "2026-11", department: "HSTC", status: "Confirmed" };
			await cases.act(area, "clear-filters", {}, st);
			emit({ all, filtered, after: { period: st.period, department: st.department, status: st.status } });""",
		)
		self.assertIn("All periods", out["all"])
		self.assertIn("11/2026", out["filtered"])
		self.assertNotIn("Period 12/2026", out["filtered"])
		self.assertIn('data-k="clear-filters"', out["filtered"])
		self.assertEqual(out["after"], {"period": "", "department": "", "status": ""})

	def test_month_not_over_cannot_be_locked_from_the_screen(self):  # hai.md 13
		out = run(
			self,
			"""const area = makeArea();
			emit(P["ca-nkbv"].periodsHtml(area, { data: caseData(), form: {} }));""",
		)
		self.assertNotIn('data-k="lock-ask" data-month="2026-12"', out)
		self.assertIn('data-k="lock-ask" data-month="2026-11"', out)


class TestHaiSsiScreen(FrappeTestCase):
	def test_due_today_and_overdue_are_counted_apart(self):  # hai.md 9
		out = run(
			self,
			"""const area = makeArea();
			const due = [
				{ name: "PT-1", row: "a", due_date: "2026-12-04" },
				{ name: "PT-2", row: "b", due_date: "2026-11-20" },
				{ name: "PT-3", row: "c", due_date: "2026-11-01" },
			];
			emit(P["nkvm"].mainHtml(area, { data: { kpis: { due_today: 3 }, due, recent: [] }, form: {} }));""",
		)
		self.assertIn("<b>1</b><span>follow-ups due today", out)
		self.assertIn("<b>2</b><span>overdue follow-ups", out)

	def test_error_on_a_surgery_keeps_a_way_back(self):  # hai.md 2: màn 403 không có nút quay lại
		out = run(
			self,
			"""const area = makeArea();
			emit(P["nkvm"].html(area, { state: "error", view: "surgery", data: {}, error: { title: "Not permitted", reason: "r" } }));""",
		)
		self.assertIn('data-k="back"', out)

	def test_surgery_form_marks_asa_required_and_masks_patient_code(self):  # hai.md 11
		out = run(
			self,
			"""const area = makeArea();
			const nkvm = P["nkvm"];
			const st = { data: { groups: [] }, form: { s_patient_code: "BN1", s_department: "HSTC", s_procedure_group: "G",
				s_surgery_date: "2026-12-01" } };
			const html = nkvm.formHtml(area, st);
			await nkvm.save(area, st);
			emit({ html, notice: st.notice, calls: area.calls.length });""",
		)
		self.assertIn("ASA score (required)", out["html"])
		self.assertRegex(out["html"], r'data-f="s_patient_code"[^>]*type="password"')
		self.assertIn("ASA", out["notice"]["reason"])
		self.assertEqual(out["calls"], 0)

	def test_early_follow_up_is_warned(self):  # hai.md 13: ghi lần cuối hạn 25/12 ngay hôm nay
		out = run(
			self,
			"""const area = makeArea();
			const d = { name: "PT-1", followups: [{ name: "r1", due_date: "2026-12-25", is_final: 1, method: "Phone" }] };
			emit(P["nkvm"].recordHtml(area, { data: { can_write: true }, detail: d, row: "r1", form: { f_done_on: "2026-12-04" } }));""",
		)
		self.assertIn("not due until 25/12/2026", out)


class TestHaiReportScreen(FrappeTestCase):
	def test_report_shows_before_ssi_and_survey_arrive(self):  # hai.md 14: "Đang tải..." > 3,5 s
		out = run(
			self,
			"""const never = () => new Promise(() => {});
			const area = makeArea({
				"tracecore.v1.hai_case.report": { ok: true, data: { period: "2026-11", months: [], hospital: {}, departments: [], trend: [] } },
				"tracecore.v1.ssi.summary": never,
				"tracecore.v1.hai_prevalence.overview": never,
			});
			const st = {};
			await P["bao-cao-nkbv"].load(area, st);
			emit({ state: st.state, html: P["bao-cao-nkbv"].html(area, st) });""",
		)
		self.assertEqual(out["state"], "ready")
		self.assertIn("HAI report: month 11/2026", out["html"])

	def test_export_from_after_to_is_blocked(self):  # hai.md 13
		out = run(
			self,
			"""const area = makeArea();
			const st = { form: { e_from: "2026-11", e_to: "2026-10" }, kinds: [{ key: "ssi_cases", profiles: [] }] };
			await P["bao-cao-nkbv"].act(area, "download", {}, st);
			emit({ fetched, notice: st.notice });""",
		)
		self.assertEqual(out["fetched"], [])
		self.assertIn("11/2026", out["notice"]["reason"])

	def test_future_survey_day_is_refused(self):  # hai.md 13
		out = run(
			self,
			"""const area = makeArea();
			const st = { form: {}, ppsDay: "2026-12-01" };
			const html = P["bao-cao-nkbv"].ppsHtml(area, { ...st, pps: { date: "2026-12-01", dates: [], can_record: true, template: "T" } });
			P["bao-cao-nkbv"].field(area, "pps_new", { value: "2026-12-20" }, st);
			emit({ html, day: st.ppsDay, notice: st.notice, calls: area.calls.length });""",
		)
		self.assertIn('max="2026-12-04"', out["html"])
		self.assertEqual(out["day"], "2026-12-01")
		self.assertIn("20/12/2026", out["notice"]["reason"])
		self.assertEqual(out["calls"], 0)
