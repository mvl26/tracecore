"""Màn Gán thẻ RFID SCR-86 trên tc-flow (FEAT-123, A-177; FR-M3-11, FR-M3-12): hành vi chạy trong Node."""

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

FILES = ["public/js/tc_flow_shell.js", "public/js/tc_flow_linen_rfid.js"]
NAMES = [["TcFlow"], ["TcLinenRfid"]]

WORK = """
globalThis.frappe = { utils: { escape_html: (value) => esc(value) } };
globalThis.format_number = (value) => String(value);
const work = {
	step: "rfid-tag",
	station: "TR-LIN",
	busy: false,
	msg: null,
	rendered: 0,
	ready: true,
	page: { mode: () => "linen" },
	host: { isOffline: () => false },
	select: (form, field, options, current, placeholder) =>
		`<select data-form="${form}" data-field="${field}">${options.map((o) => o[0]).join("|")}</select>`,
	seg: (form, field, options, current) => `<seg data-field="${field}" data-current="${current}"></seg>`,
	input: (form, field, value, label) => `<input data-field="${field}" value="${value}" aria-label="${label}">`,
	problems(items) { this.msg = { tone: "error", items }; },
	render() { this.rendered += 1; },
	read: async () => ({}),
	send(op, method, args, done) { this.sent = { op, method, args }; done(this.reply); },
};
const rfid = new TcLinenRfid(work);
rfid.types = [{ name: "Ga RFID" }];
rfid.departments = [{ name: "KHOA-A", department_name: "Khoa A" }];
"""


class TestRfidTagScreen(FrappeTestCase):
	def run_ui(self, body):
		return run_js(self, FILES, NAMES, WORK + body)

	def test_rfid_entry_sits_in_the_linen_area(self):
		out = run_js(
			self,
			FILES,
			NAMES,
			"""emit({
				label: TcFlow.linenStep("rfid-tag").label,
				owns: [TcLinenRfid.owns("rfid-tag"), TcLinenRfid.owns("collect")],
				stepper: TcFlow.LINEN_STEPS.map((s) => s.key),
			});""",
		)
		self.assertEqual(out["label"], "Tag linen (RFID)")
		self.assertEqual(out["owns"], [True, False])
		self.assertNotIn("rfid-tag", out["stepper"])  # mục RFID không chen vào stepper ba bước
		hooks = frappe.get_hooks("page_js").get("tc-flow") or []
		self.assertIn("public/js/tc_flow_linen_rfid.js", hooks)

	def test_reads_are_split_from_the_scan_box(self):
		out = self.run_ui(
			"""emit([
				TcLinenRfid.splitReads("E2801191A5030064C8A1F0B2"),
				TcLinenRfid.splitReads("e280 1191 a503 0064 c8a1 f0b2"),
				TcLinenRfid.splitReads("E2801191A5030064C8A1F0B2, E2801191A5030064C8A1F0B3\\nE2801191A5030064C8A1F0B4"),
				TcLinenRfid.splitReads("   "),
			]);"""
		)
		self.assertEqual(out[0], ["E2801191A5030064C8A1F0B2"])
		self.assertEqual(out[1], ["e2801191a5030064c8a1f0b2"])
		self.assertEqual(len(out[2]), 3)
		self.assertEqual(out[3], [])

	def test_start_needs_a_linen_type_then_opens_a_tag_session(self):  # AC-123-3
		out = self.run_ui(
			"""rfid.open();
			const missing = work.msg && work.msg.reason;
			work.sent = null;
			rfid.form.linen_type = "Ga RFID";
			rfid.form.owner_dept = "KHOA-A";
			work.reply = { session: { session: "RS-2026-00001", status: "Draft", total: 0, results: {} } };
			rfid.open();
			emit({ missing, sent: work.sent, session: rfid.session.session, html: rfid.html() });"""
		)
		self.assertEqual(out["missing"], "The linen type is missing.")
		self.assertEqual(out["sent"]["method"], "tracecore.v1.linen_rfid.open")
		self.assertEqual(
			out["sent"]["args"],
			{"station": "TR-LIN", "purpose": "Tag", "linen_type": "Ga RFID", "owner_dept": "KHOA-A"},
		)
		self.assertEqual(out["session"], "RS-2026-00001")
		self.assertIn('data-tlw="rfid-confirm"', out["html"])

	def test_scan_without_session_is_refused_inline(self):
		out = self.run_ui(
			'rfid.scan("E2801191A5030064C8A1F0B2"); emit({ msg: work.msg, sent: work.sent || null });'
		)
		self.assertEqual(out["msg"]["tone"], "error")
		self.assertEqual(out["msg"]["title"], "No scan session open")
		self.assertIsNone(out["sent"])

	def test_session_view_counts_and_confirm(self):  # TC-RF-01, TC-RF-02
		out = self.run_ui(
			"""rfid.session = {
				session: "RS-2026-00002", status: "Draft", linen_type: "Ga RFID", owner_dept: "KHOA-A",
				total: 7, results: { New: 5, Existing: 2 },
				warnings: [{ epc: "E2801191A5030064C8A1F0B9", result: "Other Session", linen_type: null }],
			};
			const html = rfid.html();
			const rows = rfid.waitRows();
			work.reply = { summary: { total: 8 } };
			rfid.scan("E2801191A5030064C8A1F0B2");
			rfid.scan("E2801191A5030064C8A1F0B3");
			const before = work.sent || null;
			rfid.flush(); // hết 300 ms: hai EPC đi chung một lần gửi
			const scan = work.sent;
			work.reply = { result: { created: 5, existing: 2 } };
			rfid.confirm();
			emit({ html, rows, before, scan, confirm: work.sent, msg: work.msg, session: rfid.session });"""
		)
		self.assertIn("Confirm tagging (5)", out["html"])
		self.assertIn("Khoa A", out["html"])
		self.assertIn("E2801191A5030064C8A1F0B9", out["html"])
		self.assertEqual(
			[(row["title"], row["text"]) for row in out["rows"]], [("New", "5"), ("Existing", "2")]
		)
		self.assertIsNone(out["before"])
		self.assertEqual(
			out["scan"]["args"]["reads"], ["E2801191A5030064C8A1F0B2", "E2801191A5030064C8A1F0B3"]
		)
		self.assertEqual(out["confirm"]["args"], {"station": "TR-LIN", "session": "RS-2026-00002"})
		self.assertEqual(out["msg"]["title"], "5 pieces tagged")
		self.assertIsNone(out["session"])

	def test_confirm_is_disabled_without_new_tags(self):
		out = self.run_ui(
			"""rfid.session = { session: "RS-1", status: "Draft", total: 2, results: { Existing: 2 } };
			emit(rfid.html());"""
		)
		self.assertRegex(out, r'data-tlw="rfid-confirm" disabled')

	def test_no_rfid_type_shows_empty_state(self):
		out = self.run_ui("rfid.types = []; emit(rfid.html());")
		self.assertIn("No linen type uses RFID yet", out)


class TestRfidScanSessionScreen(FrappeTestCase):  # SCR-87, FEAT-125, AC-125-7
	def run_ui(self, step, body):
		return run_js(self, FILES, NAMES, WORK + f'work.step = "{step}";\n' + body)

	def test_collect_needs_a_department_then_opens_with_the_contaminated_flag(self):
		out = self.run_ui(
			"rfid-collect",
			"""rfid.open();
			const missing = work.msg.reason;
			rfid.form.department = "KHOA-A";
			rfid.onInput("is_infectious", "1");
			work.reply = { session: { session: "RS-9", status: "Draft", purpose: "Collect", total: 0, results: {} } };
			rfid.open();
			emit({ missing, sent: work.sent.args, purpose: rfid.purpose, html: rfid.html() });""",
		)
		self.assertEqual(out["missing"], "The department is missing.")
		self.assertEqual(
			out["sent"],
			{"station": "TR-LIN", "purpose": "Collect", "department": "KHOA-A", "is_infectious": 1},
		)
		self.assertEqual(out["purpose"], "Collect")
		self.assertIn('data-field="delivered_by"', out["html"])
		self.assertIn('data-field="weight_kg"', out["html"])

	def test_collect_confirm_sends_deliverer_weight_and_note(self):
		out = self.run_ui(
			"rfid-collect",
			"""rfid.session = {
				session: "RS-10", status: "Draft", department: "KHOA-A", total: 12, counted: 10,
				results: { Valid: 10, Unknown: 2 },
				types: [{ linen_type: "Ga RFID", qty: 10, weight_kg: 5 }],
				warnings: [],
			};
			rfid.confirm();
			const problems = work.msg.items;
			Object.assign(rfid.form, { delivered_by: " Hộ lý ", weight_kg: "5,4", note: "" });
			work.reply = { result: { items: 10, excluded: { Unknown: 2 }, collection: { collection: "LNC-2026-00001" } } };
			const html = rfid.html();
			rfid.confirm();
			emit({ problems, html, sent: work.sent.args, msg: work.msg, open: rfid.session });""",
		)
		self.assertEqual(out["problems"], ["Type the name of the person who hands the linen over."])
		self.assertIn("Confirm (10 pieces)", out["html"])
		self.assertIn("Khoa A", out["html"])
		self.assertEqual(
			out["sent"], {"station": "TR-LIN", "session": "RS-10", "delivered_by": "Hộ lý", "weight_kg": 5.4}
		)
		self.assertEqual(out["msg"]["tone"], "warn")
		self.assertIn("LNC-2026-00001", out["msg"]["title"])
		self.assertIsNone(out["open"])

	def test_collect_confirm_does_not_count_wrong_department_as_left_out(self):
		# server trả `excluded` theo nhóm cảnh báo, gồm cả "Wrong Department" (đã vào phiếu)
		out = self.run_ui(
			"rfid-collect",
			"""rfid.session = {
				session: "RS-12", status: "Draft", department: "KHOA-A", total: 12, counted: 10,
				results: { Valid: 9, "Wrong Department": 1, Unknown: 1, Retired: 1 },
				types: [{ linen_type: "Ga RFID", qty: 10, weight_kg: 6 }],
				warnings: [],
			};
			Object.assign(rfid.form, { delivered_by: "ĐD Lan" });
			work.reply = { result: { items: 10, wrong_department: 1,
				excluded: { Unknown: 1, Retired: 1, "Wrong Department": 1 },
				collection: { collection: "LNC-2026-00002" } } };
			rfid.confirm();
			emit(work.msg);""",
		)
		text = " ".join(str(out.get(key) or "") for key in ("reason", "action"))
		self.assertIn("1 pieces belong to another department and were included.", text)
		self.assertIn("2 tags were left out", text)

	def test_issue_confirm_uses_the_recipient_card(self):
		out = self.run_ui(
			"rfid-issue",
			"""rfid.session = { session: "RS-11", status: "Draft", department: "KHOA-A", total: 3, counted: 3,
				results: { Valid: 3 }, types: [], warnings: [] };
			rfid.confirm();
			const problems = work.msg.items;
			rfid.form.recipient_card = "CARD-1";
			work.reply = { result: { items: 3, near_end_of_life: [{ epc: "X" }], issue: { issue: "LNI-1" } } };
			rfid.confirm();
			emit({ problems, sent: work.sent.args, msg: work.msg });""",
		)
		self.assertEqual(out["problems"], ["The recipient scans the employee card to sign."])
		self.assertEqual(
			out["sent"],
			{
				"station": "TR-LIN",
				"session": "RS-11",
				"kind": "Return",
				"recipient_card": "CARD-1",
				"sign_method": "Card",
			},
		)
		self.assertIn("near the end of their wash life", out["msg"]["reason"])

	def test_each_purpose_keeps_its_own_session(self):
		out = self.run_ui(
			"rfid-stockin",
			"""rfid.sessions = { Collect: { session: "RS-1", status: "Draft" } };
			const stock = rfid.session;
			work.step = "rfid-collect";
			emit({ stock, collect: rfid.session.session, steps: TcFlow.LINEN_RFID.map((s) => s.key) });""",
		)
		self.assertIsNone(out["stock"])
		self.assertEqual(out["collect"], "RS-1")
		self.assertEqual(
			out["steps"], ["rfid-tag", "rfid-collect", "rfid-stockin", "rfid-issue", "rfid-inventory"]
		)
