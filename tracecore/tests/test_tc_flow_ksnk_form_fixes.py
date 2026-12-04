"""Sửa lỗi form chung khu KSNK (đợt test 03/12/2026), chạy thật trong Node.

Ô ngày giờ dd/mm/yyyy 24 h, số dấu phẩy thập phân và không âm, thông báo lỗi tự cập nhật, hỏi trước khi bỏ thay đổi
chưa lưu, nút mở form không có href Desk, lỗi server có HTML hiện chữ thường, nhãn lựa chọn đã dịch, danh sách khoa.
"""

from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

SHELL = "public/js/tc_flow_shell.js"
KSNK = "public/js/tc_flow_ksnk.js"
FORM = "public/js/tc_flow_ksnk_form.js"
FILES = [SHELL, KSNK, FORM]
NAMES = [["TcFlow"], ["TcFlowKsnk", "TcKsnkArea"], ["TcKsnkFormKit", "TcKsnkSheet"]]

SETUP = """
const F = TcKsnkFormKit;
const asked = [];
const sent = [];
globalThis.frappe = {
	utils: { escape_html: (v) => esc(v) },
	datetime: {
		str_to_user: (v) => v,
		get_today: () => "2026-12-04",
		now_datetime: () => "2026-12-04 08:00:00",
	},
	session: { user: "u@x", user_fullname: "U" },
	confirm: (message, yes) => asked.push({ message, yes }),
	csrf_token: "t",
};
const body = element();
const notice = element();
body.querySelector = (sel) => (sel === "[data-sf-notice]" ? notice : null);
const pane = {
	querySelector: (sel) => (sel === ".tcf-ksnk-body" ? body : null),
	addEventListener() {},
	contains: () => true,
};
const page = {
	ksnk: "program",
	departments: [{ name: "Nhi - MD", label: "Nhi" }],
	get: async () => ({ ok: true, departments: [{ name: "Hồi sức tích cực - MD", label: "Hồi sức tích cực" }] }),
	render() {},
	setAddress() {},
	showLanding() {},
	loadingHtml: () => "",
	connectionReason: () => "",
};
const area = new TcKsnkArea(page, pane);
area.data = { areas: [{ key: "program", label: "P", items: [] }], read_only: false };
area.area = "program";
area.state = "ready";
area.send = async (st, method, args) => {
	sent.push(args);
	return { ok: true, data: { name: "D-1" } };
};
const sheet = area.sheet;
const FIELDS = [
	{ fieldname: "d", label: "Ngày", fieldtype: "Date" },
	{ fieldname: "t", label: "Lúc", fieldtype: "Datetime" },
	{ fieldname: "q", label: "Số lượng", fieldtype: "Float", reqd: true, non_negative: true },
	{ fieldname: "n", label: "Số mũi", fieldtype: "Int" },
	{ fieldname: "r", label: "Kết quả", fieldtype: "Select", options: ["Pass", "Fail"],
		option_labels: { Pass: "Đạt", Fail: "Không đạt" } },
	{ fieldname: "kind", label: "Loại", fieldtype: "Data" },
	{ fieldname: "why", label: "Lý do", fieldtype: "Data", mandatory_depends_on: "eval:doc.kind=='X'" },
	{ fieldname: "code", label: "Mã BN", fieldtype: "Password" },
];
async function open(fields, values) {
	const meta = { doctype: "Demo", label: "Demo", is_submittable: 0, issingle: 0,
		perms: { create: 1, write: 1 }, fields: fields || FIELDS };
	const entry = { kind: "form", slug: "demo", meta, name: null, values: values || {}, state: "loading" };
	sheet.stack.push(entry);
	await sheet.loadForm(entry);
	return entry;
}
const input = (sf, value) => ({
	dataset: { sf }, value, type: "text", attrs: {},
	setAttribute(key, val) { this.attrs[key] = val; },
});
"""


def run(testcase, body):
	return run_js(testcase, FILES, NAMES, SETUP + body)


class TestKsnkDateAndNumberKit(FrappeTestCase):
	def test_dates_are_typed_and_shown_as_dd_mm_yyyy_24h(self):
		out = run(
			self,
			"""emit([
				F.toUser("Date", "2026-12-03"),
				F.toUser("Datetime", "2026-12-03 14:05:00"),
				F.toUser("Time", "08:05:00"),
				F.fromUser("Date", "3/12/2026"),
				F.fromUser("Date", "31/02/2026"),
				F.fromUser("Datetime", "03/12/2026 14:05"),
				F.fromUser("Datetime", "03/12/2026"),
				F.fromUser("Time", "0805"),
				F.fromUser("Time", "24:00"),
				F.fromUser("Date", ""),
				F.mask("Date", "03122026"),
				F.mask("Datetime", "031220261405"),
				F.mask("Date", "03/1"),
				F.mask("Time", "0805"),
			]);""",
		)
		self.assertEqual(
			out,
			[
				"03/12/2026",
				"03/12/2026 14:05",
				"08:05",
				"2026-12-03",
				None,
				"2026-12-03 14:05:00",
				None,
				"08:05:00",
				None,
				"",
				"03/12/2026",
				"03/12/2026 14:05",
				"03/1",
				"08:05",
			],
		)

	def test_numbers_take_decimal_comma_and_reject_bad_text(self):
		out = run(
			self,
			"""emit([
				F.parseNumber("8,5"), F.parseNumber("8.5"), F.parseNumber("1.234,5"),
				F.parseNumber("abc"), F.parseNumber("1,2,3"), F.parseNumber(""),
				F.numberText(8.5), F.numberText(0.05), F.numberText(12),
				F.fromInput("Int", "8,5"), F.fromInput("Float", "8,5"), F.fromInput("Int", "7"),
				F.problem({ non_negative: true }, "-5", -5), F.problem({}, "-5", -5),
				F.problem({}, "abc", null), F.problem({}, "", ""),
			]);""",
		)
		self.assertEqual(
			out,
			[
				8.5,
				8.5,
				1234.5,
				None,
				None,
				"",
				"8,5",
				"0,05",
				"12",
				None,
				8.5,
				7,
				"negative",
				None,
				"invalid",
				None,
			],
		)

	def test_child_table_required_fields_are_listed_before_saving(self):
		out = run(
			self,
			"""const fields = [
				{ fieldname: "date", label: "Ngày họp", fieldtype: "Date", reqd: true },
				{ fieldname: "rows", label: "Kết luận", fieldtype: "Table", child: { fields: [
					{ fieldname: "content", label: "Nội dung", fieldtype: "Small Text", reqd: true },
					{ fieldname: "due", label: "Hạn", fieldtype: "Date", reqd: true },
				] } },
			];
			emit(F.missing(fields, { date: "", rows: [{ content: "", due: "2026-12-05" }] }));""",
		)
		self.assertEqual(out, ["Ngày họp", "Kết luận, row 1: Nội dung"])


class TestKsnkSheetFields(FrappeTestCase):
	def test_date_and_number_fields_are_text_boxes_in_vietnamese_format(self):
		out = run(
			self,
			"""const entry = await open(FIELDS, { d: "2026-12-03", t: "2026-12-03 14:05:00", q: 8.5 });
			emit(sheet.html());""",
		)
		self.assertIn('value="03/12/2026"', out)
		self.assertIn('value="03/12/2026 14:05"', out)
		self.assertIn('value="8,5"', out)
		self.assertIn('inputmode="decimal"', out)
		self.assertNotIn('type="date"', out)
		self.assertNotIn('type="datetime-local"', out)
		self.assertNotIn('type="number"', out)
		self.assertIn("Đạt", out)  # nhãn lựa chọn server đã dịch (Pass → Đạt, không phải "Vượt qua")

	def test_eight_comma_five_is_saved_as_eight_point_five(self):
		out = run(
			self,
			"""const entry = await open();
			const box = input("q", "8,5");
			sheet.field(box, false);
			sheet.field(box, true);
			await sheet.save(entry, "save");
			const payload = JSON.parse(sent[0].doc);
			entry.doc.q = payload.q; // server trả lại đúng giá trị đã gửi
			emit({ doc: payload.q, shown: F.toInput("Float", payload.q), list: sheet.display(entry, FIELDS[2], 8.5, "") });""",
		)
		self.assertEqual(out, {"doc": 8.5, "shown": "8,5", "list": "8,5"})

	def test_negative_and_invalid_values_block_saving(self):
		out = run(
			self,
			"""const entry = await open();
			const qty = input("q", "-5");
			sheet.field(qty, true);
			const day = input("d", "31/02/2026");
			sheet.field(day, true);
			await sheet.save(entry, "save");
			emit({ sent: sent.length, notice: entry.notice, invalid: [qty.attrs["aria-invalid"], day.attrs["aria-invalid"]],
				html: sheet.html() });""",
		)
		self.assertEqual(out["sent"], 0)
		self.assertEqual(out["notice"]["title"], "Some values are not valid")
		self.assertIn("Số lượng: must not be negative", out["notice"]["reason"])
		self.assertIn("Ngày: not a valid date or time (dd/mm/yyyy)", out["notice"]["reason"])
		self.assertEqual(out["invalid"], ["true", "true"])
		self.assertIn('value="31/02/2026"', out["html"])  # chữ gõ sai giữ nguyên để sửa

	def test_old_error_clears_once_the_field_is_filled(self):
		out = run(
			self,
			"""const entry = await open();
			await sheet.save(entry, "save");
			const before = entry.notice && entry.notice.title;
			notice.innerHTML = "old";
			sheet.field(input("q", "3"), false);
			emit({ before, after: entry.notice, box: notice.innerHTML });""",
		)
		self.assertEqual(out["before"], "Required fields are empty")
		self.assertIsNone(out["after"])
		self.assertEqual(out["box"], "")

	def test_error_is_recomputed_not_dropped_while_something_is_still_missing(self):
		out = run(
			self,
			"""const entry = await open();
			sheet.field(input("kind", "X"), true);
			await sheet.save(entry, "save");
			sheet.field(input("q", "3"), false);
			emit(entry.notice);""",
		)
		self.assertEqual(out["reason"], "Lý do")

	def test_required_star_follows_mandatory_depends_on(self):
		out = run(
			self,
			"""const entry = await open();
			const before = sheet.label(FIELDS[6], entry.doc);
			entry.doc.kind = "X";
			emit([before, sheet.label(FIELDS[6], entry.doc)]);""",
		)
		self.assertNotIn("tck-req", out[0])
		self.assertIn("tck-req", out[1])

	def test_typed_patient_code_is_kept_but_never_written_back(self):
		out = run(
			self,
			"""const entry = await open();
			sheet.field(input("code", "BN-001"), true);
			entry.notice = { title: "Not saved", reason: "x" }; // lưu lỗi rồi vẽ lại
			const typed = sheet.html();
			entry.typed = {}; entry.doc.code = ""; entry.passwords = ["code"]; // mã đã lưu trên server
			emit({ typed, saved: sheet.html(), doc: "BN-001" });""",
		)
		self.assertIn('type="password" autocomplete="off" data-sf="code" value="BN-001"', out["typed"])
		self.assertNotIn("BN-001", out["saved"])
		self.assertIn("Saved; leave empty to keep it", out["saved"])

	def test_no_save_button_when_every_field_is_read_only(self):
		out = run(
			self,
			"""await open([{ fieldname: "a", label: "A", fieldtype: "Data", read_only: true }], { a: "x" });
			emit(sheet.html());""",
		)
		self.assertNotIn('type="submit"', out)

	def test_submitted_document_has_no_save_button(self):
		out = run(
			self,
			"""const entry = await open([{ fieldname: "a", label: "A", fieldtype: "Data", allow_on_submit: true }],
				{ a: "x" });
			entry.name = "D-1"; entry.docstatus = 1; entry.meta.is_submittable = 1;
			emit(sheet.html());""",
		)
		self.assertNotIn('type="submit"', out)
		self.assertNotIn('data-sf="a"', out)

	def test_suspected_case_has_no_save_and_submit(self):
		out = run(
			self,
			"""const entry = await open([{ fieldname: "status", label: "S", fieldtype: "Data" }], { status: "Suspected" });
			entry.meta.is_submittable = 1;
			entry.perms = { create: 1, submit: 1 };
			entry.meta.form = { submit_when: "eval:doc.status!='Suspected'" };
			const suspected = sheet.html();
			entry.doc.status = "Confirmed";
			emit([suspected, sheet.html()]);""",
		)
		self.assertNotIn('data-do="submit"', out[0])
		self.assertIn('data-do="submit"', out[1])

	def test_period_link_title_and_open_device_days_are_readable(self):
		out = run(
			self,
			"""const fields = [
				{ fieldname: "reporting_period", label: "Kỳ", fieldtype: "Data", read_only: true },
				{ fieldname: "task", label: "Việc", fieldtype: "Link", options: "ToDo", read_only: true },
				{ fieldname: "inserted_on", label: "Đặt", fieldtype: "Date", read_only: true },
				{ fieldname: "removed_on", label: "Rút", fieldtype: "Date", read_only: true },
				{ fieldname: "device_days", label: "Số ngày", fieldtype: "Int", read_only: true },
			];
			const entry = await open(fields, {});
			Object.assign(entry.doc, { reporting_period: "2026-11", task: "cs5bfmvhr1", inserted_on: "2026-11-22",
				device_days: 0 });
			entry.linkTitles = { task: "Gọi lại người bệnh" };
			entry.meta.form = { open_days: { device_days: ["inserted_on", "removed_on"] } };
			emit(sheet.html());""",
		)
		self.assertIn("11/2026", out)
		self.assertIn("Gọi lại người bệnh", out)
		self.assertNotIn("cs5bfmvhr1", out)
		self.assertIn("12 (to today)", out)

	def test_definition_code_is_a_choice_and_device_episode_is_filtered_by_patient(self):
		out = run(
			self,
			"""const calls = [];
			area.desk = async (method, args) => {
				calls.push([method, args]);
				return { ok: true, data: { ok: true, definitions: [{ def_code: "VAP", title: "Viêm phổi thở máy" }] } };
			};
			const meta = { doctype: "HAI Case", label: "Ca", perms: { create: 1 }, form: {
				choices: { case_definition_code: "tracecore.v1.hai_case.definition_codes" },
				link_filters: { device_episode: { patient_code_hash: "patient_code_hash", department: "department" } } },
				fields: [
					{ fieldname: "case_definition_code", label: "Mã", fieldtype: "Data" },
					{ fieldname: "department", label: "Khoa", fieldtype: "Link", options: "Department" },
					{ fieldname: "device_episode", label: "Đợt", fieldtype: "Link", options: "Device Episode" },
				] };
			const entry = { kind: "form", slug: "hai-case", meta, name: null, values: {}, state: "loading" };
			sheet.stack.push(entry);
			await sheet.loadDoctype(entry);
			entry.doc.department = "ICU";
			entry.doc.patient_code_hash = "h1";
			emit({ html: sheet.html(), filters: sheet.linkFilters(entry, "device_episode"), first: calls[0][0] });""",
		)
		self.assertEqual(out["first"], "tracecore.v1.hai_case.definition_codes")
		self.assertIn('<select class="tcf-select" data-sf="case_definition_code"', out["html"])
		self.assertIn("VAP — Viêm phổi thở máy", out["html"])
		self.assertEqual(out["filters"], {"patient_code_hash": "h1", "department": "ICU"})

	def test_address_parameter_fills_a_number_field(self):
		out = run(
			self,
			"""const entry = await open([{ fieldname: "year", label: "Năm", fieldtype: "Int" }], { year: "2027" });
			emit(entry.doc.year);""",
		)
		self.assertEqual(out, 2027)


class TestKsnkLeaveWithUnsavedChanges(FrappeTestCase):
	def test_back_on_an_unchanged_form_leaves_without_asking(self):
		out = run(
			self,
			"""await open();
			sheet.act("sf-back", element());
			emit({ asked: asked.length, stack: sheet.stack.length });""",
		)
		self.assertEqual(out, {"asked": 0, "stack": 0})

	def test_back_on_a_changed_form_asks_first(self):
		out = run(
			self,
			"""await open();
			sheet.field(input("q", "4"), true);
			sheet.act("sf-back", element());
			const waiting = sheet.stack.length;
			asked[0].yes();
			emit({ asked: asked.length, waiting, after: sheet.stack.length });""",
		)
		self.assertEqual(out, {"asked": 1, "waiting": 1, "after": 0})

	def test_switching_tab_or_going_home_also_asks(self):
		out = run(
			self,
			"""await open();
			sheet.field(input("q", "4"), true);
			area.dispatch("item", { dataset: { item: "ke-hoach" } });
			area.dispatch("home", { dataset: {} });
			emit({ asked: asked.length, stack: sheet.stack.length });""",
		)
		self.assertEqual(out, {"asked": 2, "stack": 1})

	def test_saved_form_is_clean_again(self):
		out = run(
			self,
			"""const entry = await open();
			sheet.field(input("q", "4"), true);
			const dirty = sheet.isDirty(entry);
			entry.name = "D-1";
			sheet.area.desk = async () => ({ ok: true, data: { doc: { q: 4 }, name: "D-1", docstatus: 0,
				perms: { write: 1 } } });
			await sheet.loadForm(entry);
			emit([dirty, sheet.isDirty(entry)]);""",
		)
		self.assertEqual(out, [True, False])


class TestKsnkFrame(FrappeTestCase):
	def test_enter_in_a_form_field_is_stopped_at_the_key(self):
		out = run(
			self,
			"""const press = (tag, type, k) => {
				let stopped = false;
				area.onKey({ key: "Enter", target: { tagName: tag, type, closest: () => ({ dataset: { k } }) },
					preventDefault() { stopped = true; } });
				return stopped;
			};
			emit([press("INPUT", "password", "sf-save"), press("INPUT", "text", "sf-save"),
				press("TEXTAREA", "", "sf-save"), press("INPUT", "text", "sf-search")]);""",
		)
		self.assertEqual(out, [True, True, False, False])

	def test_today_badge_counts_tasks_not_groups(self):
		out = run(self, """emit(TcFlowKsnk.todoCount({ todos: [{ count: 4 }, { count: 58 }, {}] }));""")
		self.assertEqual(out, 63)

	def test_unknown_item_is_reported_and_alias_opens_setup(self):
		out = run(
			self,
			"""const data = { areas: [{ key: "program", items: [{ slug: "co-cau", setup: true }] }] };
			emit([TcFlowKsnk.resolve(data, "program", "thiet-lap"), TcFlowKsnk.resolve(data, "program", "zzz"),
				TcFlowKsnk.resolve(data, "program", "today")]);""",
		)
		self.assertEqual(out[0], {"area": "program", "item": "setup"})
		self.assertEqual(out[1], {"area": "program", "item": "today", "lost": "zzz"})
		self.assertEqual(out[2], {"area": "program", "item": "today"})

	def test_panel_with_its_own_back_link_gets_no_setup_link(self):
		out = run(
			self,
			"""area.data.areas[0].items = [{ slug: "co-cau", setup: true, label: "Cơ cấu" }];
			area.item = "co-cau";
			window.TcKsnkPanels["co-cau"] = { html: () => "<p>panel</p>", hasBack: (st) => Boolean(st.detail) };
			area.refresh();
			const plain = body.innerHTML;
			area.st().detail = true;
			area.refresh();
			emit([plain.includes('data-item="setup"'), body.innerHTML.includes('data-item="setup"')]);""",
		)
		self.assertEqual(out, [True, False])

	def test_desk_link_is_a_button_without_desk_href(self):
		out = run(
			self,
			"""const opened = [];
			area.openDesk = (href) => opened.push(href);
			const html = area.deskLink("/app/hai-case/new?department=Nhi", "Tạo ca");
			area.dispatch("sf-link", { dataset: { href: "/app/hai-case/new?department=Nhi" } });
			emit({ html, opened });""",
		)
		self.assertIn('data-k="sf-link"', out["html"])
		self.assertNotIn("href=", out["html"].replace("data-href=", ""))
		self.assertEqual(out["opened"], ["/app/hai-case/new?department=Nhi"])

	def test_server_html_in_errors_is_shown_as_plain_text(self):
		out = run(
			self,
			"""emit([
				area.msgHtml({ title: "Không được phép", reason:
					"liên kết với Khoa 'Phòng mổ - MD' trong trường Khoa<br>Người dùng <strong>a@b</strong> không có quyền" }),
				area.errorHtml({ title: "X", reason: "dòng 1<br/>dòng 2", action: "Thử lại" }),
			]);""",
		)
		self.assertIn("trong trường Khoa. Người dùng a@b không có quyền", out[0])
		self.assertNotIn("&lt;", out[0])
		self.assertNotIn("<strong>", out[0])
		self.assertIn("dòng 1. dòng 2", out[1])

	def test_area_departments_come_from_the_area_list(self):
		out = run(
			self,
			"""const before = area.departments().map((row) => row.name);
			await area.loadDepartments();
			emit({ before, after: area.departments().map((row) => row.name) });""",
		)
		self.assertEqual(out["before"], ["Nhi - MD"])
		self.assertEqual(out["after"], ["Hồi sức tích cực - MD"])

	def test_shared_date_input_of_work_item_screens(self):
		out = run(
			self,
			"""const html = area.dateInput("start", "2026-12-03 07:30:00", "Datetime");
			const box = { dataset: { f: "start", date: "Datetime" }, value: "031220260730", type: "text", attrs: {},
				setAttribute(k, v) { this.attrs[k] = v; } };
			area.onField({ target: box }, false);
			const typed = [box.value, area.st().form.start];
			box.value = "32/12/2026 07:30";
			area.onField({ target: box }, true);
			emit({ html, typed, bad: area.badDates(area.st()), kept: area.st().form.start });""",
		)
		self.assertIn('value="03/12/2026 07:30"', out["html"])
		self.assertIn('type="text"', out["html"])
		self.assertEqual(out["typed"], ["03/12/2026 07:30", "2026-12-03 07:30:00"])
		self.assertEqual(out["bad"], ["start"])
		self.assertEqual(out["kept"], "32/12/2026 07:30")

	def test_empty_search_says_nothing_matches(self):
		out = run(
			self,
			"""sheet.stack.push({ kind: "list", meta: { label: "Demo", fields: [] }, rows: [], columns: [], q: "zzz",
				perms: {}, state: "ready" });
			emit(sheet.html());""",
		)
		self.assertIn('No record matches "zzz".'.replace('"', "&quot;"), out)

	def test_blocked_save_focuses_the_first_bad_field(self):
		out = run(
			self,
			"""await open();
			const focused = [];
			const make = (sf, attrs, required, value) => ({ dataset: { sf }, required, value,
				getAttribute: (k) => attrs[k], focus() { focused.push(sf); } });
			body.querySelectorAll = () => [make("d", {}, false, ""), make("q", {}, true, ""), make("n", {}, false, "")];
			await sheet.save(sheet.top(), "save");
			emit(focused);""",
		)
		self.assertEqual(out, ["q"])

	def test_today_shows_every_main_item_tile(self):
		out = run(
			self,
			"""const items = ["a", "b", "c", "d"].map((slug) => ({ slug, label: slug, hint: "" }));
			emit((area.todayHtml({ items, todos: [] }).match(/class="tck-act"/g) || []).length);""",
		)
		self.assertEqual(out, 4)
