"""Khu KSNK toàn viện trên trang home: sửa lỗi test thủ công 03/12/2026 (``ksnk_reports/program.md``).

Vẽ màn thật của ``tc_flow_ksnk_program.js`` trong Node với một ``area`` giả (cùng hàm vẽ của ``TcKsnkArea``).
"""

import re

from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

FILES = ["public/js/tc_flow_shell.js", "public/js/tc_flow_ksnk.js", "public/js/tc_flow_ksnk_program.js"]
NAMES = [["TcFlow"], ["TcFlowKsnk"], ["TcKsnkProgram"]]

AREA = r"""
const esc = (v) => String(v === null || v === undefined ? "" : v).replace(/[&<>"]/g, (c) => ({
	"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const area = {
	page: { departments: [{ name: "Nhi - MD", label: "Nhi" }] },
	departments() { return this.page.departments; },
	sheet: null,
	esc,
	day: (v) => (v ? String(v).slice(0, 10).split("-").reverse().join("/") : ""),
	dot: (tone, text) => `<span class="tcf-dot" data-tone="${tone}">${esc(text)}</span>`,
	field: (label, inner) => `<label><span>${esc(label)}</span>${inner}</label>`,
	seg: (name, options) => options.map(([k, l]) => `<button data-value="${esc(k)}">${esc(l)}</button>`).join(""),
	select: (name, options, value, empty) => `<select data-f="${name}">${empty === undefined ? "" :
		`<option value="">${esc(empty)}</option>`}${options.map(([k, l]) =>
		`<option value="${esc(k)}">${esc(l)}</option>`).join("")}</select>`,
	input: (name, value, attrs) => `<input data-f="${name}" value="${esc(value)}" ${attrs || ""}>`,
	msgHtml: (n) => (n ? `<div class="tlw-msg">${esc(n.title)} ${esc(n.reason || "")}</div>` : ""),
	emptyHtml: (t) => `<p class="tlw-empty">${esc(t)}</p>`,
	loadingHtml: () => "loading",
	errorHtml: () => "error",
	deskLink: (href, label, primary) => `<a class="tcf-btn" href="${esc(href)}">${esc(label)}</a>`,
	readOnly: () => false,
};
const P = window.TcKsnkPanels;
"""


def run(testcase, body):
	return run_js(testcase, FILES, NAMES, AREA + body)


CODES = re.compile(r"\bR(0[1-9]|1[0-3])\b|\bOQ-")


class TestStructureScreen(FrappeTestCase):
	STRUCT = """const data = {
		components: [{ key: "committee", label: "Hội đồng", status: "ok", status_label: "Đủ" }],
		departments: [{ department: "D1", department_name: "Nhi", status: "ok", status_label: "Đủ", doctors: 1, nurses: 1 }],
		settings: { bed_count: 420, facility_level: "Basic Level" },
		profile: null,
		profile_notice: "Chưa duyệt bộ tiêu chí cơ cấu",
		draft_profile: "BTC-2026-01",
		can_approve_profile: true,
		can_open_profile: true,
		can_create_member: true,
	};"""

	def test_draft_criteria_can_be_approved_in_the_area(self):  # lỗi 9 (AC-094-01)
		out = run(
			self,
			self.STRUCT
			+ """const st = { state: "ready", data };
			const main = P["co-cau"].html(area, st);
			const r13 = P["co-cau"].html(area, { state: "ready", data: { ...data, can_approve_profile: false } });
			emit({ main, r13 });""",
		)
		self.assertIn('data-k="approve-profile"', out["main"])
		self.assertIn("BTC-2026-01", out["main"])
		self.assertNotIn('data-k="approve-profile"', out["r13"])

	def test_approve_calls_the_rpc_and_shows_the_new_status(self):
		out = run(
			self,
			self.STRUCT
			+ """const calls = [];
			area.desk = async (method, args, write) => {
				calls.push([method, args, write]);
				return { ok: true, data: { ok: true, status: { ...data, profile_notice: null, draft_profile: null,
					profile: { name: "BTC-2026-01", version_no: 1 } } } };
			};
			area.refresh = () => {};
			area.reloadCounts = () => {};
			const st = { state: "ready", data };
			await P["co-cau"].act(area, "approve-profile", { dataset: {} }, st);
			emit({ calls, notice: st.notice, html: P["co-cau"].html(area, st) });""",
		)
		self.assertEqual(
			out["calls"], [["tracecore.v1.ksnk_structure.approve_profile", {"name": "BTC-2026-01"}, True]]
		)
		self.assertEqual(out["notice"]["tone"], "pass")
		self.assertNotIn('data-k="approve-profile"', out["html"])

	def test_no_internal_codes_and_no_fake_excel_button(self):  # lỗi nhẹ: mã nội bộ; lỗi 8
		out = run(
			self,
			self.STRUCT
			+ """const main = P["co-cau"].html(area, { state: "ready", data });
			const network = P["co-cau"].html(area, { state: "ready", data, view: "network" });
			emit({ main, network });""",
		)
		self.assertIsNone(CODES.search(out["main"]), out["main"])
		self.assertIsNone(CODES.search(out["network"]))
		self.assertNotIn("Excel", out["network"])


class TestPlanScreen(FrappeTestCase):
	def test_create_plan_prefills_the_year_and_says_it_once(self):  # lỗi đã biết + lỗi nhẹ
		out = run(
			self,
			"""const st = { state: "ready", data: { year: 2027, plan: null, can_create_plan: true } };
			emit(P["ke-hoach"].html(area, st));""",
		)
		self.assertIn('href="/app/ic-annual-plan/new?year=2027"', out)
		self.assertEqual(out.count("No plan for this year yet.") + out.count("No annual plan for"), 1)

	PLAN = """const plan = {
		name: "KH-2026-01", docstatus: 1, activities: [], activities_total: 0, activities_completed: 0,
		indicators: [
			{ indicator: "CHE-01", indicator_name: "Dung dịch VST nhanh (lít / 1.000 ngày nằm viện)",
			  kind: "Rate per 1000", direction: "Higher is better", target: 20, latest: 19.2,
			  latest_period: "2026-10", latest_status: "Not met" },
			{ indicator: "TRN-01", indicator_name: "Nhân viên được đào tạo KSNK cơ bản", kind: "Percentage",
			  direction: "Higher is better", target: 80, latest: 76, latest_period: "2026-10", latest_status: "Not met" },
		],
	};"""

	def test_rate_per_1000_has_no_per_mille_sign_and_a_filled_bar(self):  # lỗi nhẹ ‰ và thanh trống
		out = run(
			self,
			self.PLAN
			+ """const st = { state: "ready", data: { year: 2026, plan, can_amend: true } };
			emit(P["ke-hoach"].html(area, st));""",
		)
		self.assertNotIn("‰", out)
		bars = re.findall(r'style="width:([\d.]+)%"', out)
		self.assertEqual(len(bars), 2)
		self.assertGreater(float(bars[0]), 0)

	def test_indicator_says_which_month_it_comes_from(self):  # lỗi 11: 76 % (tháng 10) khác 74 % hôm nay
		out = run(
			self,
			self.PLAN
			+ """const st = { state: "ready", data: { year: 2026, plan } };
			emit(P["ke-hoach"].html(area, st));""",
		)
		self.assertIn("10/2026", out)

	def test_amend_label_has_no_english(self):
		out = run(
			self,
			self.PLAN
			+ """const st = { state: "ready", data: { year: 2026, plan, can_amend: true } };
			emit(P["ke-hoach"].html(area, st));""",
		)
		self.assertIn('data-k="amend"', out)
		self.assertNotIn("(Amend)", out)
		self.assertIsNone(CODES.search(out))


class TestTrainingScreen(FrappeTestCase):
	def test_department_filter_lists_the_chart_departments_above_the_chart(self):  # lỗi 11, lỗi nhẹ
		out = run(
			self,
			"""const data = { year: 2026, target: 80, basic: { total: {}, departments: [
				{ department: "ICU - MD", department_name: "Hồi sức tích cực", rate: 50, untrained: [] },
				{ department: "Nhi - MD", department_name: "Nhi", rate: 90, untrained: [] },
			] }, core: { total: {}, people: [] }, trainees: {} };
			emit(P["dao-tao"].html(area, { state: "ready", data }));""",
		)
		self.assertIn('<option value="ICU - MD">Hồi sức tích cực</option>', out)
		self.assertEqual(out.count('<option value="Nhi - MD">'), 1)
		self.assertLess(out.index('data-f="department"'), out.index("tck-bars"))

	def test_improvement_shows_the_translated_measure_group(self):
		out = run(
			self,
			"""const st = { state: "ready", view: "improvement", data: { year: 2026 }, improvement: {
				improvement: { projects: [{ name: "CI-1", title: "T", measure_group: "Hand Hygiene",
				measure_group_label: "Vệ sinh tay", status: "In Progress" }] }, self_assessment: {} } };
			emit(P["dao-tao"].html(area, st));""",
		)
		self.assertIn("Vệ sinh tay", out)
		self.assertNotIn("Hand Hygiene", out)


class TestSetupScreens(FrappeTestCase):
	def test_self_assessment_hides_codes_and_has_its_own_back(self):
		out = run(
			self,
			"""const data = { year: 2027, name: "TDG-2027", docstatus: 0, can_manage: 1, rows: [
				{ criterion: "QD38-CHEM", criterion_text: "Hóa chất", source: "Auto",
				  source_hint: "IC Chemical Consumption", status: "Needs confirmation" }] };
			const panel = P["tu-danh-gia"];
			emit({ main: panel.html(area, { state: "ready", data }),
				back: panel.hasBack({ selected: "QD38-CHEM" }), list: panel.hasBack({}) });""",
		)
		self.assertIsNone(CODES.search(out["main"]), out["main"])
		self.assertTrue(out["back"])
		self.assertFalse(out["list"])

	def test_dossier_months_are_shown_as_mm_yyyy(self):  # lỗi nhẹ: "2026-01..2026-12"
		out = run(
			self,
			"""const st = { state: "ready", sections: [], chosen: [], form: {}, dossiers: [
				{ name: "XH-2026-00003", months: "2026-01..2026-12", status: "Queued" }] };
			emit(P["ho-so"].html(area, st));""",
		)
		self.assertIn("01/2026 – 12/2026", out)  # noqa: RUF001
		self.assertNotIn("2026-01..2026-12", out)
