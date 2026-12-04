"""Màn khu Vi sinh - Cách ly trên trang home: sửa lỗi test R01 ngày 03/12/2026 (micro.md L2-L13), chạy thật trong Node."""

import re

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

SHELL = "public/js/tc_flow_shell.js"
KSNK = "public/js/tc_flow_ksnk.js"
MICRO = "public/js/tc_flow_ksnk_micro.js"

AREA = """
const A = TcKsnkArea.prototype;
const area = {
	esc, day: (v) => (v ? String(v) : ""), dot: A.dot, field: A.field, select: A.select, input: A.input, seg: A.seg,
	msgHtml: A.msgHtml, emptyHtml: A.emptyHtml, loadingHtml: () => "", refresh() {},
	deskLink: (href, label) => `<a class="tcf-btn" href="${esc(href)}">${esc(label)}</a>`,
	page: { departments: [] },
};
const P = window.TcKsnkPanels;
const count = (text, part) => text.split(part).length - 1;
"""


def run(testcase, body):
	return run_js(
		testcase,
		[SHELL, KSNK, MICRO],
		[["TcFlow"], ["TcFlowKsnk", "TcKsnkArea"], ["TcKsnkMicro"]],
		AREA + body,
	)


MICRO_DATA = """
const data = (extra = {}) => ({
	year: 2026, quarter: 4, can_read_isolates: true, can_import: false, can_manual: false, recent: [],
	organisms: [{ organism: "kpn", organism_name: "Klebsiella pneumoniae", first_isolates: 3 }],
	antibiogram: { organism: "kpn", organism_name: "Klebsiella pneumoniae", first_isolates: 3, threshold: 30,
		rows: [
			{ antibiotic: "AMK", antibiotic_name: null, tested: 3, s_pct: 100, i_pct: 0, r_pct: 0, small_sample: true },
			{ antibiotic: "MEM", antibiotic_name: "Meropenem", tested: 3, s_pct: 0, i_pct: 0, r_pct: 100,
				small_sample: true },
		] },
	rules: { approved: 3, draft: 1, can_create: false },
	report: "/app/query-report/Antimicrobial Resistance by Quarter",
	profiles: [], import_columns: [], import_guide: [],
	profile_form: "/app/import-mapping-profile/new?import_kind=microbiology",
	profile_list: "/app/import-mapping-profile?import_kind=microbiology",
	template: "/api/method/tracecore.v1.imports.template?kind=microbiology",
	...extra,
});
"""


class TestMicrobiologyScreen(FrappeTestCase):
	def test_antibiogram_table_shows_code_once_and_fills_width(self):  # L6
		out = run(
			self,
			MICRO_DATA
			+ """
			const html = P["vi-sinh"].antibiogramHtml(area, { data: data(), more: true });
			const table = html.slice(html.indexOf("<table"));
			emit({ table, amk: count(table, "AMK"), mem: count(table, "MEM") });
			""",
		)
		self.assertIn('class="tcf-table tlw-table"', out["table"])
		self.assertEqual(out["amk"], 1)  # không có tên: chỉ mã, không "AMK AMK"
		self.assertEqual(out["mem"], 1)
		self.assertIn("Meropenem", out["table"])

	def test_reader_sees_who_records_results(self):  # L2: R01 đọc, nhập do nhân viên KSNK
		out = run(
			self,
			MICRO_DATA
			+ """
			emit(P["vi-sinh"].html(area, { state: "ready", data: data() }));
			""",
		)
		self.assertIn("Microbiology results are entered by infection control staff", out)
		self.assertNotIn('data-view="file"', out)

	def test_importer_sees_both_entry_tiles(self):  # L2
		out = run(
			self,
			MICRO_DATA
			+ """
			emit(P["vi-sinh"].html(area, { state: "ready", data: data({ can_import: true, can_manual: true }) }));
			""",
		)
		self.assertIn('data-view="file"', out)
		self.assertIn('data-view="manual"', out)

	def test_no_profile_guides_and_links_to_area_form(self):  # L2
		out = run(
			self,
			MICRO_DATA
			+ """
			const columns = [
				{ field: "lab_sample_id", label: "Lab Sample ID", required: true, help: "" },
				{ field: "antibiotic", label: "Antibiotic Code", required: false, help: "" },
			];
			emit(P["vi-sinh"].importHtml(area, { data: data({ can_import: true, import_columns: columns,
				import_guide: ["Patient names are not stored."] }) }));
			""",
		)
		self.assertIn('href="/app/import-mapping-profile/new?import_kind=microbiology"', out)
		self.assertIn("lab_sample_id", out)
		self.assertIn("Lab Sample ID", out)
		self.assertIn("Patient names are not stored.", out)
		self.assertIn("tracecore.v1.imports.template?kind=microbiology", out)
		self.assertNotIn('/app/import-mapping-profile/new"', out)


OB_DATA = """
const ob = (extra = {}) => ({
	can_work: true, can_own: true, departments: [{ name: "ICU", label: "Hồi sức tích cực" }], diseases: [],
	disease_form: "/app/communicable-disease", staff: [{ name: "r11@x.vn", full_name: "Nguyễn Văn A" }],
	...extra,
});
"""


class TestOutbreakScreen(FrappeTestCase):
	def test_empty_disease_list_guides_to_area_form(self):  # L3
		out = run(
			self,
			OB_DATA + 'emit(P["o-dich"].reportNewHtml(area, { data: ob(), form: {} }));',
		)
		self.assertIn("The communicable disease list is empty", out)
		self.assertIn('href="/app/communicable-disease/new"', out)
		self.assertIn('href="/app/communicable-disease"', out)

	def test_responsible_person_suggestions(self):  # L13
		out = run(
			self,
			OB_DATA
			+ """
			const d = { name: "OD-1", title: "Cụm CRE", start_date: "2026-12-01" };
			emit(P["o-dich"].subHtml(area, { data: ob(), sub: "add-action", form: {} }, d));
			""",
		)
		self.assertIn('list="tck-ob-staff"', out)
		self.assertIn('<option value="r11@x.vn">Nguyễn Văn A</option>', out)

	def test_early_cases_warning(self):  # L12
		out = run(
			self,
			OB_DATA
			+ """
			emit({
				two: P["o-dich"].earlyHtml(area, { early_cases: 2, start_date: "2026-12-01" }),
				none: P["o-dich"].earlyHtml(area, { early_cases: 0, start_date: "2026-12-01" }),
			});
			""",
		)
		self.assertIn("2 case(s) began before the outbreak start date 2026-12-01", out["two"])
		self.assertEqual(out["none"], "")


class TestIsolationScreen(FrappeTestCase):
	def test_step_one_offers_recent_multidrug_resistant_isolates(self):  # L5
		out = run(
			self,
			"""
			const P2 = P["cach-ly"];
			const st = {
				view: "new", step: 1, form: {},
				data: { can_write: true, can_read_orders: true, orders: [], departments: [{ name: "ICU", label: "HSTC" }] },
				micro: { can_read_isolates: true, recent: [
					{ name: "VS-1", lab_sample_id: "L-1", is_mdro: 1, mdro_flags: "CRE", organism_name: "K. pneumoniae",
						department_name: "HSTC", patient_code_masked: "***101" },
					{ name: "VS-2", lab_sample_id: "L-2", is_mdro: 0, organism_name: "E. coli" },
				] },
			};
			const html = P2.newHtml(area, st);
			let loaded = 0;
			P2.load = async () => { loaded += 1; };
			await P2.act(area, "pick-isolate", { dataset: { name: "VS-1" } }, st);
			emit({ html, isolate: st.isolate, loaded });
			""",
		)
		self.assertIn('data-k="pick-isolate" data-name="VS-1"', out["html"])
		self.assertNotIn('data-name="VS-2"', out["html"])
		self.assertEqual(out["isolate"], "VS-1")
		self.assertEqual(out["loaded"], 1)

	def test_valid_step_clears_old_error(self):  # L13: khung lỗi cũ còn sau khi đã sửa
		out = run(
			self,
			"""
			const st = { step: 1, form: { n_department: "ICU", n_patient: "BN-1" }, data: {},
				notice: { title: "Patient code required" } };
			P["cach-ly"].nextStep(area, st, 2);
			emit({ step: st.step, notice: st.notice });
			""",
		)
		self.assertEqual(out, {"step": 2, "notice": None})

	def test_order_rows_have_accessible_names(self):  # L13
		out = run(
			self,
			"""
			emit(P["cach-ly"].orderRow(area, { name: "CL-1", patient_code_masked: "***101",
				precaution_type: "Contact", department_name: "HSTC", days: 3 }));
			""",
		)
		self.assertRegex(out, r'aria-label="[^"]*\*\*\*101[^"]*"')


class TestNoInternalCodes(FrappeTestCase):
	def test_user_strings_have_no_internal_codes(self):  # L11
		source = (
			open(frappe.get_app_path("tracecore", *MICRO.split("/")), encoding="utf-8").read()
			+ "\n"
			+ "\n".join(
				open(frappe.get_app_path("tracecore", "public", "js", "ksnk", name), encoding="utf-8").read()
				for name in ("scr_59_vi_sinh.js", "scr_60_cach_ly.js", "scr_61_o_dich.js")
			)
		)
		strings = re.findall(r'__\(\s*"((?:[^"\\]|\\.)*)"', source)
		leaked = [text for text in strings if re.search(r"OQ-V\d|\bR(0\d|1[0-3])\b", text)]
		self.assertEqual(leaked, [])
