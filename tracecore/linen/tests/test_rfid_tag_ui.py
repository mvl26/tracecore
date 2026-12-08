"""Màn Gán thẻ RFID SCR-86 trên tc-flow (FEAT-123, A-177; FR-M3-11, FR-M3-12): hành vi chạy trong Node."""

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

FILES = ["public/js/tc_flow_shell.js", "public/js/tc_flow_linen_rfid.js"]
NAMES = [["TcFlow"], ["TcLinenRfid"]]

WORK = """
globalThis.frappe = { utils: { escape_html: (value) => esc(value) } };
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
		self.assertEqual(out["msg"]["title"], "No tag session open")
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
			const scan = work.sent;
			work.reply = { result: { created: 5, existing: 2 } };
			rfid.confirm();
			emit({ html, rows, scan, confirm: work.sent, msg: work.msg, session: rfid.session });"""
		)
		self.assertIn("Confirm tagging (5)", out["html"])
		self.assertIn("Khoa A", out["html"])
		self.assertIn("E2801191A5030064C8A1F0B9", out["html"])
		self.assertEqual(
			[(row["title"], row["text"]) for row in out["rows"]], [("New", "5"), ("Existing", "2")]
		)
		self.assertEqual(out["scan"]["args"]["reads"], ["E2801191A5030064C8A1F0B2"])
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
