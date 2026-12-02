"""FEAT-115 (A-172, AC-115-9): form riêng của ba bước khu Chất thải y tế trên Page tc-flow.

Logic thuần (thêm dòng theo tên loại, kiểm biểu mẫu, payload gửi đúng RPC trạm chất thải, chênh lệch bàn giao) chạy
thật trong Node; phần còn lại kiểm cách nối vào Page.
"""

import re
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

SHELL = "public/js/tc_flow_shell.js"
LINEN = "public/js/tc_flow_linen.js"
WASTE = "public/js/tc_flow_waste.js"
SOURCE = Path(frappe.get_app_path("tracecore", "public", "js", "tc_flow_waste.js"))

TYPES = """
const types = [
	{ name: "Lây nhiễm sắc nhọn", waste_group: "Infectious", color_code: "Yellow", std_weight_kg: 1.5 },
	{ name: "Lây nhiễm không sắc nhọn", waste_group: "Infectious", color_code: "Yellow", std_weight_kg: 2 },
	{ name: "Thông thường", waste_group: "General", color_code: "Green", std_weight_kg: 3 },
];
const W = TcFlowWaste;
"""


def run(testcase, body):
	return run_js(
		testcase, [SHELL, LINEN, WASTE], [["TcFlow"], ["TcFlowLinen"], ["TcFlowWaste"]], TYPES + body
	)


class TestWasteCollect(FrappeTestCase):
	def test_type_name_or_unique_prefix_fills_the_first_empty_line(self):
		out = run(
			self,
			"""
const form = W.blankCollect();
const exact = W.addType(form, types, " thông thường ");
const prefix = W.addType(form, types, "lây nhiễm s");
const ambiguous = W.addType(form, types, "lây nhiễm");
const none = W.addType(form, types, "Pin");
emit({ exact, prefix, ambiguous, none, lines: form.lines.map((l) => l.type) });
""",
		)
		self.assertEqual(out["exact"], "Thông thường")
		self.assertEqual(out["prefix"], "Lây nhiễm sắc nhọn")
		self.assertIsNone(out["ambiguous"])
		self.assertIsNone(out["none"])
		# dòng trống đầu tiên được điền trước, sau đó mới thêm dòng
		self.assertEqual(out["lines"], ["Thông thường", "Lây nhiễm sắc nhọn"])

	def test_missing_values_are_listed(self):  # FR-M10-02
		out = run(
			self,
			"""
const form = W.blankCollect();
const empty = W.collectProblems(form, types);
form.lines = [{ id: "1", type: "Thông thường", qty: "2", kg: "5", source: "Manual", confirmed: false, mis: true, misNote: "" }];
const line = W.collectProblems(form, types);
form.lines[0].confirmed = true; form.lines[0].misNote = "có pin";
const ok = W.collectProblems(form, types);
form.cart = true;
const cart = W.collectProblems(form, types);
form.lines[0].qty = "1,5";
const badQty = W.collectProblems({ ...form, cart: false, total_kg: "" }, types);
emit({ empty, line: line.length, ok, cart: cart.length, badQty: badQty.length });
""",
		)
		self.assertEqual(len(out["empty"]), 1)
		self.assertEqual(out["line"], 2)  # chưa xác nhận kg gõ tay + phân loại sai chưa ghi chú
		self.assertEqual(out["ok"], [])
		self.assertEqual(out["cart"], 1)  # thiếu kg tổng của xe
		self.assertEqual(out["badQty"], 1)

	def test_payload_matches_the_collect_rpc(self):
		out = run(
			self,
			"""
const form = W.blankCollect();
form.card = "CARD-1"; form.note = " xe 1 ";
form.lines = [
	{ id: "1", type: "Thông thường", qty: "2", kg: "5,4", source: "Scale", confirmed: false, mis: false, misNote: "" },
	{ id: "2", type: "Lây nhiễm sắc nhọn", qty: "1", kg: "", source: "", confirmed: false, mis: true, misNote: " có pin " },
	{ id: "3", type: "", qty: "", kg: "", source: "", confirmed: false, mis: false, misNote: "" },
];
const single = W.collectPayload(form, "TR-009");
form.cart = true; form.total_kg = "12,5";
emit({ single, cart: W.collectPayload(form, "TR-009") });
""",
		)
		self.assertEqual(
			out["single"],
			{
				"station": "TR-009",
				"card": "CARD-1",
				"note": "xe 1",
				"lines": [
					{
						"waste_type": "Thông thường",
						"qty": 2,
						"weight_kg": 5.4,
						"weight_source": "Scale",
						"weight_confirmed": 0,
					},
					{
						"waste_type": "Lây nhiễm sắc nhọn",
						"qty": 1,
						"misclassified": 1,
						"misclass_note": "có pin",
					},
				],
			},
		)
		self.assertEqual(out["cart"]["total_kg"], 12.5)
		self.assertNotIn("weight_kg", out["cart"]["lines"][0])


class TestWasteStore(FrappeTestCase):
	def test_codes_route_by_prefix(self):
		out = run(
			self,
			"""emit(["ke-0004", " CT-00012 ", "TG-2026-00002", "X-1", ""].map((c) => W.route(c)));""",
		)
		self.assertEqual(
			out,
			[
				["location", "KE-0004"],
				["container", "CT-00012"],
				["collection", "TG-2026-00002"],
				[None, "X-1"],
				[None, ""],
			],
		)

	def test_time_left_reads_in_hours_and_minutes(self):
		out = run(self, """emit([W.timeLeft(125), W.timeLeft(-30), W.timeLeft(null)]);""")
		self.assertEqual(out, ["2 h 5 min", "Late by 0 h 30 min", "—"])


class TestWasteHandover(FrappeTestCase):
	DOC = """
const doc = {
	name: "BG-1", vendor: "V1", waste_types: ["Lây nhiễm sắc nhọn", "Thông thường"], containers: ["CT-1", "CT-2"],
	lines: [
		{ waste_type: "Lây nhiễm sắc nhọn", qty: 1, collected_kg: 10, handover_kg: null },
		{ waste_type: "Thông thường", qty: 1, collected_kg: 20, handover_kg: 20.5 },
	],
	fifo_skipped: [], over_limit: [], needs_document: true,
};
"""

	def test_difference_is_computed_on_screen(self):  # BRU-WST-004
		out = run(
			self,
			self.DOC
			+ """
const form = W.blankHandover();
W.prefill(form, doc);
const before = W.handoverRows(doc, form).map((r) => [r.type, r.kg, r.diff]);
form.weights["Lây nhiễm sắc nhọn"].kg = "10,8";
const rows = W.handoverRows(doc, form);
emit({ before, after: rows.map((r) => [r.diff, r.over]), approval: W.needsApproval(rows, doc) });
""",
		)
		# kg bàn giao đã lưu trên phiếu nháp được điền sẵn
		self.assertEqual(out["before"], [["Lây nhiễm sắc nhọn", "", None], ["Thông thường", "20,5", 2.5]])
		self.assertEqual(out["after"], [[8, True], [2.5, False]])
		self.assertTrue(out["approval"])

	def test_record_checks_everything_before_asking_r02(self):
		out = run(
			self,
			self.DOC
			+ """
const form = W.blankHandover();
W.prefill(form, doc);
form.weights["Lây nhiễm sắc nhọn"] = { kg: "10,8", source: "Manual", confirmed: false };
const rows = W.handoverRows(doc, form);
const all = W.signProblems(doc, form, rows, 0);
form.weights["Lây nhiễm sắc nhọn"].confirmed = true;
form.pending = true; form.vendor_signer = "Ông Bình"; form.variance_reason = "túi ướt";
form.r02_card = "R02"; form.r02_pin = "1234";
const ok = W.signProblems(doc, form, W.handoverRows(doc, form), 1);
form.pending = false;
const docMissing = W.signProblems(doc, form, W.handoverRows(doc, form), 1);
emit({ all: all.length, ok, docMissing: docMissing.length });
""",
		)
		# xác nhận kg, chứng từ, người ký, chữ ký, lý do chênh lệch, thẻ R02, PIN R02
		self.assertEqual(out["all"], 7)
		self.assertEqual(out["ok"], [])
		self.assertEqual(out["docMissing"], 1)

	def test_sign_payload_matches_the_rpc(self):
		out = run(
			self,
			self.DOC
			+ """
const form = W.blankHandover();
W.prefill(form, doc);
form.weights["Lây nhiễm sắc nhọn"] = { kg: "10", source: "Scale", confirmed: false };
form.pending = true; form.vehicle_plate = " 29C-123.45 "; form.vendor_signer = "Ông Bình";
emit(W.signPayload(doc, form, "TR-009", "data:image/png;base64,AA"));
""",
		)
		self.assertEqual(out["station"], "TR-009")
		self.assertEqual(out["handover_name"], "BG-1")
		self.assertEqual(out["document_pending"], 1)
		self.assertEqual(
			out["weights"],
			[
				{
					"waste_type": "Lây nhiễm sắc nhọn",
					"handover_kg": 10,
					"weight_source": "Scale",
					"weight_confirmed": 0,
				},
				{
					"waste_type": "Thông thường",
					"handover_kg": 20.5,
					"weight_source": "Manual",
					"weight_confirmed": 1,
				},
			],
		)
		self.assertEqual(out["values"]["vehicle_plate"], "29C-123.45")
		self.assertEqual(out["values"]["vendor_signer"], "Ông Bình")
		self.assertEqual(out["values"]["vendor_signature"], "data:image/png;base64,AA")
		for key in ("hazard_document_no", "transporter", "contract_no", "variance_reason", "fifo_reason"):
			self.assertIn(key, out["values"])


class TestWasteFormWiring(FrappeTestCase):
	def test_forms_write_through_the_station_session_rpcs(self):
		source = SOURCE.read_text(encoding="utf-8")
		for method in (
			"tracecore.v1.waste.catalog",
			"tracecore.v1.waste.giver",
			"tracecore.v1.waste.collect",
			"tracecore.v1.waste.acknowledge",
			"tracecore.v1.waste.label_pdf",
			"tracecore.v1.waste.stock",
			"tracecore.v1.waste.check_location",
			"tracecore.v1.waste.store",
			"tracecore.v1.waste.record_temperature",
			"tracecore.v1.waste.handover_vendors",
			"tracecore.v1.waste.handover_create",
			"tracecore.v1.waste.handover_add",
			"tracecore.v1.waste.handover_remove",
			"tracecore.v1.waste.handover_sign",
			"tracecore.v1.waste.handover_submit",
			"tracecore.v1.station.verify_approver",
		):
			self.assertIn(f'"{method}"', source)
		self.assertIn("host.rpc(", source)
		self.assertNotIn("set_value", source)
		self.assertNotIn("localStorage", source)
		for fmt in ("TC Waste Receipt", "TC Waste Handover"):
			self.assertIn(fmt, source)
		for line in source.splitlines():
			if line.strip().startswith("//"):
				continue
			for text in re.findall(r'__\("([^"]+)"', line):
				self.assertRegex(
					text, r"^[\x00-\x7F\u2013\u2192\u00b7\u2026\u2264\u2265\u00d7\u2212\u00b0]*$", text
				)

	def test_page_loads_the_form_file_after_the_linen_file(self):
		page_js = frappe.get_hooks("page_js")["tc-flow"]
		self.assertIn(WASTE, page_js)
		self.assertLess(page_js.index(LINEN), page_js.index(WASTE))

	def test_every_page_method_called_is_defined(self):
		"""Lần làm lại này từng cắt lẹm `wasteOnSide`: mọi `this.<tên>(` của TcFlowPage phải có hàm cùng tên."""
		page = Path(frappe.get_app_path("tracecore", "ui", "page", "tc_flow", "tc_flow.js")).read_text(
			encoding="utf-8"
		)
		defined = set(re.findall(r"^\t(?:async )?(\w+)\(", page, re.MULTILINE))
		called = set(re.findall(r"\bthis\.([a-z]\w*)\(", page))
		self.assertEqual(sorted(called - defined), [])
