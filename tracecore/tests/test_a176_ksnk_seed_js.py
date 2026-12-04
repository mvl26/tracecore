"""A-176 (a)(b) giao diện: bệnh nháp có nhãn chữ và bật bằng form riêng; màn nhập file chưa có hồ sơ có nút tạo hồ sơ."""

from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

SHELL = "public/js/tc_flow_shell.js"
KSNK = "public/js/tc_flow_ksnk.js"
FORM = "public/js/tc_flow_ksnk_form.js"
MICRO = "public/js/tc_flow_ksnk_micro.js"
HAI = "public/js/tc_flow_ksnk_hai.js"

SHEET = """
globalThis.frappe = {
	utils: { escape_html: (v) => esc(v) },
	datetime: { str_to_user: (v) => v, get_today: () => "2026-12-04", now_datetime: () => "2026-12-04 08:00:00" },
	session: { user: "u@x", user_fullname: "U" },
	csrf_token: "t",
};
const body = element();
const pane = { querySelector: (sel) => (sel === ".tcf-ksnk-body" ? body : null), addEventListener() {},
	contains: () => true };
const page = { ksnk: "micro", departments: [], get: async () => ({ ok: true }), render() {}, setAddress() {},
	showLanding() {}, loadingHtml: () => "", connectionReason: () => "" };
const area = new TcKsnkArea(page, pane);
area.data = { areas: [{ key: "micro", label: "M", items: [] }], read_only: false };
area.area = "micro";
area.state = "ready";
const sheet = area.sheet;
const meta = { doctype: "Communicable Disease", label: "Bệnh truyền nhiễm", is_submittable: 0, issingle: 0,
	perms: { create: 1, write: 1 }, form: { draft_flag: "disabled" },
	fields: [
		{ fieldname: "disease_name", label: "Tên bệnh", fieldtype: "Data" },
		{ fieldname: "disabled", label: "Ngừng dùng", fieldtype: "Check" },
	] };
"""


class TestA176DiseaseDraftLabels(FrappeTestCase):
	def run_sheet(self, body):
		return run_js(
			self,
			[SHELL, KSNK, FORM],
			[["TcFlow"], ["TcFlowKsnk", "TcKsnkArea"], ["TcKsnkFormKit", "TcKsnkSheet"]],
			SHEET + body,
		)

	def test_list_labels_draft_and_enabled_rows_in_words(self):
		html = self.run_sheet(
			"""
			emit(sheet.listHtml({ kind: "list", meta, perms: meta.perms, columns: [], rows: [
				{ name: "A-CHOLERA", title: "Tả", disabled: 1, docstatus: 0 },
				{ name: "B-MEASLES", title: "Sởi", disabled: 0, docstatus: 0 },
			] }));
			"""
		)
		self.assertIn("Draft, not enabled", html)
		self.assertIn("In use", html)
		self.assertEqual(html.count("Draft, not enabled"), 1)

	def test_list_without_flag_has_no_draft_column(self):
		html = self.run_sheet(
			"""
			emit(sheet.listHtml({ kind: "list", meta: { ...meta, form: {} }, perms: meta.perms, columns: [],
				rows: [{ name: "A-CHOLERA", title: "Tả", disabled: 1, docstatus: 0 }] }));
			"""
		)
		self.assertNotIn("Draft, not enabled", html)

	def test_form_of_draft_tells_how_to_enable(self):
		html = self.run_sheet(
			"""
			const entry = { kind: "form", slug: "communicable-disease", meta, perms: meta.perms, name: "A-CHOLERA",
				title: "Tả", doc: { disease_name: "Tả", disabled: 1 }, docstatus: 0, state: "ready" };
			const on = sheet.formHtml(entry);
			entry.doc = { disease_name: "Tả", disabled: 0 };
			emit({ on, off: sheet.formHtml(entry) });
			"""
		)
		self.assertIn("Draft, not enabled", html["on"])
		self.assertIn("untick Ngừng dùng and save", html["on"])
		self.assertNotIn("Draft, not enabled", html["off"])


MICRO_AREA = """
const A = TcKsnkArea.prototype;
const area = {
	esc, day: (v) => (v ? String(v) : ""), dot: A.dot, field: A.field, select: A.select, input: A.input, seg: A.seg,
	msgHtml: A.msgHtml, emptyHtml: A.emptyHtml, loadingHtml: () => "", refresh() {},
	deskLink: (href, label) => `<a class="tcf-btn" href="${esc(href)}">${esc(label)}</a>`,
	page: { departments: [] },
};
const P = window.TcKsnkPanels;
"""


class TestA176NotifiableDrafts(FrappeTestCase):
	def test_empty_list_with_drafts_points_to_enable_them(self):
		out = run_js(
			self,
			[SHELL, KSNK, MICRO],
			[["TcFlow"], ["TcFlowKsnk", "TcKsnkArea"], ["TcKsnkMicro"]],
			MICRO_AREA
			+ """
			const panel = Object.values(P).find((p) => p.reportNewHtml);
			const base = { diseases: [], departments: [], disease_form: "/app/communicable-disease" };
			emit({
				drafts: panel.reportNewHtml(area, { data: { ...base, draft_diseases: 48 }, form: {} }),
				none: panel.reportNewHtml(area, { data: { ...base, draft_diseases: 0 }, form: {} }),
			});
			""",
		)
		self.assertIn("48", out["drafts"])
		self.assertIn("not enabled yet", out["drafts"])
		self.assertIn("/app/communicable-disease?disabled=1", out["drafts"])
		self.assertNotIn("The communicable disease list is empty.", out["drafts"])
		self.assertIn("The communicable disease list is empty.", out["none"])


HAI_AREA = """
globalThis.frappe = { datetime: { get_today: () => "2026-12-04" }, utils: { escape_html: esc }, csrf_token: "t" };
const area = Object.create(TcKsnkArea.prototype);
area.esc = esc;
area.page = { departments: [], loadingHtml: () => "", connectionReason: () => "" };
area.sheet = { handles: () => true };
area.readOnly = () => false;
area.refresh = () => {};
area.desk = async () => ({ ok: true, data: { profiles: [] } });
"""


class TestA176ImportWithoutProfile(FrappeTestCase):
	def test_hai_import_without_profile_offers_in_area_create(self):
		out = run_js(
			self,
			[SHELL, KSNK, HAI],
			[["TcFlow"], ["TcFlowKsnk", "TcKsnkArea"], ["TcKsnkHai", "TcKsnkHaiImport"]],
			HAI_AREA
			+ """
			const st = { form: {} };
			const before = TcKsnkHaiImport.html(area, st, "surgical_list");
			await TcKsnkHaiImport.profiles(area, st, "surgical_list");
			const none = TcKsnkHaiImport.html(area, st, "surgical_list");
			st.profiles = [{ name: "Mẫu - Danh sách phẫu thuật", file_format: "Excel" }];
			emit({ before, none, some: TcKsnkHaiImport.html(area, st, "surgical_list") });
			""",
		)
		href = "/app/import-mapping-profile/new?import_kind=surgical_list"
		self.assertNotIn(href, out["before"])  # chưa tải danh sách hồ sơ: chưa kết luận "không có"
		self.assertIn(href, out["none"])
		self.assertIn('data-k="sf-link"', out["none"])  # mở form riêng trong khu, không sang Desk
		self.assertIn("No column mapping profile", out["none"])
		self.assertNotIn(href, out["some"])
