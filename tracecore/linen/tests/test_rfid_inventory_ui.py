"""Kiểm kê tủ khoa (SCR-87), Tra cứu món (SCR-85) và Hao hụt (SCR-89) trên tc-flow (FEAT-127, A-177; FR-M3-16,
FR-M3-18, FR-M3-11.2, FR-M3-20, FR-M3-19): hành vi chạy trong Node."""

from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

# ô ngày dd/mm/yyyy dùng chung của trang tc-flow (TcKsnkFormKit, nạp cùng bundle trang)
FILES = ["public/js/tc_flow_shell.js", "public/js/tc_flow_ksnk_form.js", "public/js/tc_flow_linen_rfid.js"]
NAMES = [["TcFlow"], ["TcKsnkFormKit"], ["TcLinenRfid"]]

WORK = """
globalThis.frappe = { utils: { escape_html: (value) => esc(value) } };
globalThis.format_number = (value) => String(value);
const work = {
	step: "rfid-inventory",
	station: "TR-LIN",
	busy: false,
	msg: null,
	rendered: 0,
	ready: true,
	page: { mode: () => "linen" },
	host: { isOffline: () => false, failureCause: () => "cause" },
	select: (form, field, options, current, placeholder) =>
		`<select data-form="${form}" data-field="${field}">${options.map((o) => o[0]).join("|")}</select>`,
	seg: (form, field, options, current) => `<seg data-field="${field}" data-current="${current}"></seg>`,
	input: (form, field, value, label) => `<input data-field="${field}" value="${value}" aria-label="${label}">`,
	problems(items) { this.msg = { tone: "error", items }; },
	render() { this.rendered += 1; },
	reads: [],
	answer: {},
	async read(method, args) { this.reads.push({ method, args }); return this.answer; },
	send(op, method, args, done) { this.sent = { op, method, args }; done(this.reply); },
};
const rfid = new TcLinenRfid(work);
rfid.types = [{ name: "Ga RFID" }];
rfid.departments = [{ name: "KHOA-A", department_name: "Khoa A" }, { name: "KHOA-B", department_name: "Khoa B" }];
const row = (name, extra = {}) => ({ linen_item: name, epc: "E" + name, linen_type: "Ga RFID", ...extra });
"""

INVENTORY = """
work.reply = { session: {
	session: "RS-2026-00009", status: "Draft", purpose: "Inventory", department: "KHOA-A", total: 9,
	results: { Valid: 7, "Wrong Department": 2 }, warnings: [{ epc: "EBAD", result: "Unknown" }],
	inventory: {
		counts: { match: 7, missing: 3, wrong: 2 },
		match: [row("LI-01")],
		missing: [row("LI-08", { last_seen_at: "2026-12-01 09:30:00" }), row("LI-09"), row("LI-10")],
		wrong: [row("LI-20", { status: "At Department", last_dept: "KHOA-B" }), row("LI-21", { status: "Clean Stock" })],
	},
} };
rfid.form.department = "KHOA-A";
rfid.open();
"""


class TestRfidInventoryScreen(FrappeTestCase):
	def run_ui(self, body):
		return run_js(self, FILES, NAMES, WORK + body)

	def test_new_entries_sit_in_the_linen_area(self):
		out = self.run_ui(
			"""emit({
				inventory: TcFlow.linenStep("rfid-inventory").label,
				trace: TcFlow.linenStep("rfid-trace").label,
				loss: TcFlow.linenStep("rfid-loss").label,
				side: TcFlow.LINEN_RFID_SIDE.map((s) => s.key),
				owns: TcLinenRfid.owns("rfid-trace"),
			});"""
		)
		self.assertEqual(out["inventory"], "Department cupboard inventory (RFID)")
		self.assertEqual(out["side"], ["rfid-trace", "rfid-loss"])  # nhóm Theo dõi, không phải phiên quét
		self.assertEqual(out["loss"], "RFID linen loss")
		self.assertTrue(out["owns"])

	def test_inventory_needs_a_department_and_shows_three_groups(self):  # AC-127-1, TC-RF-11
		out = self.run_ui(
			"""work.reply = { session: { session: "RS-X", status: "Draft", inventory: {} } };
			rfid.open();
			const missing = work.msg.reason;
			"""
			+ INVENTORY
			+ """emit({ missing, args: work.sent.args, html: rfid.html() });"""
		)
		self.assertEqual(out["missing"], "The department is missing.")
		self.assertEqual(out["args"], {"station": "TR-LIN", "purpose": "Inventory", "department": "KHOA-A"})
		html = out["html"]
		self.assertIn("Missing: recorded at this department, not read (3)", html)
		self.assertIn("Extra or wrong department: read here, recorded elsewhere (2)", html)
		self.assertIn("01/12/2026 09:30", html)  # lần thấy cuối dd/mm/yyyy
		self.assertIn("Khoa B", html)  # món sai khoa: đang ghi ở khoa B
		self.assertIn("Clean Stock", html)
		self.assertIn("EBAD", html)  # thẻ lạ vẫn hiện để người dùng biết
		self.assertIn("Confirm inventory (0 changes chosen)", html)
		self.assertNotIn('data-tlw="rfid-confirm" disabled', html)  # có món khớp: xác nhận được

	def test_only_chosen_pieces_are_sent(self):  # AC-127-1, FR-M3-16
		out = self.run_ui(
			INVENTORY
			+ """rfid.onClick("rfid-pick", { group: "missing", id: "LI-09" });
			rfid.onClick("rfid-pick", { group: "missing", id: "LI-08" });
			rfid.onClick("rfid-pick", { group: "move", id: "LI-20" });
			rfid.onClick("rfid-pick", { group: "missing", id: "LI-08" });
			const html = rfid.html();
			rfid.onClick("rfid-pick-all", { group: "move" });
			const all = rfid.picked("move");
			rfid.onClick("rfid-pick-all", { group: "move" });
			const none = rfid.picked("move");
			rfid.onClick("rfid-pick", { group: "move", id: "LI-21" });
			work.reply = { result: { matched: 7, moved_here: 1, marked_missing: 1, missing_left: 2, wrong_department: 2 } };
			rfid.confirm();
			emit({ html, all, none, args: work.sent.args, msg: work.msg, session: rfid.session });"""
		)
		self.assertIn("✓ Chosen", out["html"])
		self.assertIn('aria-pressed="true"', out["html"])  # trạng thái chọn có chữ, không chỉ màu
		self.assertIn("Confirm inventory (2 changes chosen)", out["html"])
		self.assertEqual((out["all"], out["none"]), (["LI-20", "LI-21"], []))
		self.assertEqual(out["args"]["mark_missing"], ["LI-09"])
		self.assertEqual(out["args"]["move_here"], ["LI-21"])
		self.assertEqual(out["msg"]["title"], "Inventory recorded")
		self.assertEqual(out["msg"]["tone"], "warn")
		self.assertIn("2 pieces were not read", out["msg"]["action"])
		self.assertIsNone(out["session"])

	def test_trace_shows_piece_and_history(self):  # AC-127-2, FR-M3-18
		out = self.run_ui(
			"""work.step = "rfid-trace";
			const empty = rfid.html();
			work.answer = { ok: true, item: {
				name: "LI-00000001", epc: "E2801191A5030064C8A1F0B2", linen_type: "Ga RFID", status: "At Department",
				last_dept: "KHOA-A", owner_dept: "", wash_count: 45, max_wash_cycles: 50, missed_read: 1,
				last_seen_at: "2026-12-08 07:05:10",
			}, events: [
				{ event_type: "Re-tag", event_at: "2026-12-08 07:05:10", old_epc: "EOLD", department: "KHOA-A" },
				{ event_type: "Tag", event_at: "2026-12-01 08:00:00" },
			] };
			await rfid.scan(" e280 1191 ");
			emit({ empty, read: work.reads[0], html: rfid.html(), rows: rfid.waitRows(), title: rfid.waitTitle() });"""
		)
		self.assertIn("Read the tag of a linen piece", out["empty"])
		self.assertEqual(out["read"]["method"], "tracecore.v1.linen_rfid.trace")
		self.assertEqual(out["read"]["args"], {"code": "e2801191"})
		html = out["html"]
		for text in (
			"LI-00000001",
			"45 of 50",
			"Khoa A",
			"Old tag EOLD",
			"08/12/2026 07:05",
			"Replace tag",
			"Retire piece",
		):
			self.assertIn(text, html)
		self.assertIn("Shared linen (no department)", html)
		self.assertEqual([row["title"] for row in out["rows"]], ["Re-tag", "Tag"])
		self.assertEqual(out["title"], "Latest events of this piece")

	def test_trace_not_found_is_an_inline_error(self):
		out = self.run_ui(
			"""work.step = "rfid-trace";
			work.answer = { ok: false, error: { code: "RFID_ITEM_NOT_FOUND", title: "Linen piece not found",
				reason: "No linen piece has the tag or code X.", action: "Read the tag again." } };
			await rfid.scan("X");
			emit({ msg: work.msg, html: rfid.html() });"""
		)
		self.assertEqual(out["msg"]["tone"], "error")
		self.assertEqual(out["msg"]["reason"], "No linen piece has the tag or code X.")
		self.assertIn("Read the tag of a linen piece", out["html"])

	def test_replace_tag_sends_the_next_scanned_tag(self):  # AC-127-2, FR-M3-11.2
		out = self.run_ui(
			"""work.step = "rfid-trace";
			work.answer = { ok: true, item: { name: "LI-1", epc: "EOLD", status: "Clean Stock" }, events: [] };
			await rfid.scan("EOLD");
			rfid.onClick("rfid-lookup-mode", { value: "retag" });
			const placeholder = rfid.placeholder();
			work.reply = { result: { epc: "ENEW", old_epc: "EOLD" } };
			work.answer = { ok: true, item: { name: "LI-1", epc: "ENEW", status: "Clean Stock" }, events: [] };
			rfid.scan("ENEW");
			for (let tick = 0; tick < 10; tick++) await null;
			emit({ placeholder, sent: work.sent, mode: rfid.lookup.mode, msg: work.msg });"""
		)
		self.assertEqual(out["placeholder"], "Read the new tag for LI-1…")
		self.assertEqual(out["sent"]["method"], "tracecore.v1.linen_rfid.retag")
		self.assertEqual(out["sent"]["args"], {"station": "TR-LIN", "item": "LI-1", "epc": "ENEW"})
		self.assertEqual(out["mode"], "")
		self.assertEqual(out["msg"]["title"], "Tag replaced on LI-1")

	def test_retire_needs_reason_photo_and_department(self):  # AC-127-3, FR-M3-20
		out = self.run_ui(
			"""work.step = "rfid-trace";
			work.answer = { ok: true, item: { name: "LI-1", epc: "E1", status: "Clean Stock", last_dept: "", owner_dept: "" }, events: [] };
			await rfid.scan("E1");
			rfid.onClick("rfid-lookup-mode", { value: "retire" });
			const form = rfid.html();
			rfid.onClick("rfid-retire");
			const problems = work.msg.items;
			rfid.onInput("reason", "Rách");
			rfid.onInput("department", "KHOA-B");
			rfid.lookup.photo = "QUJD";
			work.reply = { result: { issue: "LI-ISS-0001" } };
			rfid.onClick("rfid-retire");
			emit({ form, problems, sent: work.sent });"""
		)
		self.assertIn('type="file" accept="image/*" capture="environment"', out["form"])
		self.assertIn("No photo yet", out["form"])
		self.assertIn('data-field="department"', out["form"])  # món không ở khoa nào: chọn khoa tính hủy
		self.assertEqual(len(out["problems"]), 3)
		self.assertEqual(out["sent"]["method"], "tracecore.v1.linen_rfid.retire")
		self.assertEqual(
			out["sent"]["args"],
			{"station": "TR-LIN", "item": "LI-1", "reason": "Rách", "photo": "QUJD", "department": "KHOA-B"},
		)

	def test_retired_piece_has_no_actions(self):  # TC-RF-15
		out = self.run_ui(
			"""work.step = "rfid-trace";
			work.answer = { ok: true, item: { name: "LI-1", epc: "E1", status: "Retired",
				retired_at: "2026-12-08 10:00:00", retired_reason: "Rách" }, events: [] };
			await rfid.scan("E1");
			emit(rfid.html());"""
		)
		self.assertIn("A retired piece cannot be changed", out)
		self.assertNotIn("Replace tag", out)
		self.assertIn("08/12/2026 10:00 · Rách", out)

	def test_loss_view_loads_rows_for_the_period(self):  # SCR-89, FR-M3-19
		out = self.run_ui(
			"""work.step = "rfid-loss";
			work.answer = { ok: true, rows: [
				{ department: "KHOA-A", items: 9, missing: 3, loss_pct: 33.3, avg_washes: 4.6, near_eol: 1,
				  missing_in_period: 1, retired_in_period: 0 },
				{ department: "", items: 2, missing: 0, loss_pct: 0, avg_washes: 0, near_eol: 0,
				  missing_in_period: 0, retired_in_period: 0 },
			] };
			const loading = rfid.html();
			rfid.onInput("from_date", "2026-12-01");
			await rfid.loadLoss();
			emit({ loading, read: work.reads[0], html: rfid.html(), rows: rfid.waitRows() });"""
		)
		self.assertIn("Loading…", out["loading"])
		self.assertEqual(out["read"]["method"], "tracecore.v1.linen_rfid.loss")
		self.assertEqual(out["read"]["args"]["from_date"], "2026-12-01")
		self.assertIn("Khoa A", out["html"])
		self.assertIn("No department", out["html"])
		self.assertIn("33.3", out["html"])
		self.assertEqual([row["text"] for row in out["rows"]], ["3"])  # chỉ khoa có món thất lạc

	def test_loss_dates_are_typed_as_dd_mm_yyyy(self):  # SCR-89, quy ước ngày dd/mm/yyyy
		out = self.run_ui(
			"""work.step = "rfid-loss";
			rfid.loss = [];
			const first = rfid.html();
			const box = (value) => ({ value, setAttribute(key, text) { this[key] = text; } });
			const from = box("01122026");
			rfid.onInput("from_date", from.value, from, false);
			const bad = box("31/02/2026");
			rfid.onInput("to_date", bad.value, bad, true);
			await rfid.loadLoss();
			const blocked = { reads: work.reads.length, msg: work.msg, html: rfid.html() };
			const good = box("08/12/2026");
			rfid.onInput("to_date", good.value, good, true);
			work.answer = { ok: true, rows: [] };
			await rfid.loadLoss();
			emit({ first, masked: from.value, invalid: bad["aria-invalid"], blocked, read: work.reads[0], msg: work.msg });"""
		)
		self.assertIsNone(out["msg"])  # sửa ngày rồi tải lại: bỏ khối lỗi cũ
		self.assertNotIn('type="date"', out["first"])
		self.assertRegex(out["first"], r'data-field="from_date"[^>]*value="\d{2}/\d{2}/\d{4}"')
		self.assertIn("dd/mm/yyyy", out["first"])
		self.assertEqual(out["masked"], "01/12/2026")
		self.assertEqual(out["invalid"], "true")
		self.assertEqual(out["blocked"]["reads"], 0)  # ngày sai: không gọi server
		self.assertEqual(out["blocked"]["msg"]["items"], ["Type the date To as dd/mm/yyyy."])
		self.assertIn('value="31/02/2026"', out["blocked"]["html"])  # giữ chữ đã gõ để sửa
		self.assertEqual(out["read"]["args"], {"from_date": "2026-12-01", "to_date": "2026-12-08"})
