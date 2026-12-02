"""FEAT-114 (A-171, AC-114-9): form riêng của ba bước khu Giặt là - Đồ vải trên Page tc-flow.

Logic thuần (quy đổi chiếc/kg, kiểm biểu mẫu, payload gửi đúng RPC trạm hiện có) chạy thật trong Node; phần còn lại
kiểm bố cục và cách nối vào Page.
"""

import re
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

SHELL = "public/js/tc_flow_shell.js"
LINEN = "public/js/tc_flow_linen.js"
SOURCE = Path(frappe.get_app_path("tracecore", "public", "js", "tc_flow_linen.js"))

TYPES = """
const types = [
	{ name: "Sheet", std_weight_kg: 0.5, min_qty: null, max_qty: null },
	{ name: "Gown", std_weight_kg: 0.3, min_qty: null, max_qty: null },
];
const L = TcFlowLinen;
"""


def run(testcase, body):
	return run_js(testcase, [SHELL, LINEN], [["TcFlow"], ["TcFlowLinen"]], TYPES + body)


class TestLinenNumbers(FrappeTestCase):
	def test_numbers_accept_comma_and_format_with_comma(self):
		out = run(
			self,
			"""emit({
				a: L.num("12,5"), b: L.num("3.25"), c: L.num(""), d: L.num("abc"), e: L.num("-2"),
				f: L.fmt(12.5), g: L.fmt(3), h: L.fmt(null), i: L.fmt(0.333333, 2),
			});""",
		)
		self.assertEqual(
			out,
			{
				"a": 12.5,
				"b": 3.25,
				"c": None,
				"d": None,
				"e": None,
				"f": "12,5",
				"g": "3",
				"h": "",
				"i": "0,33",
			},
		)

	def test_pieces_and_weight_convert_with_the_standard_weight(self):  # FR-M3-01.3
		out = run(
			self,
			"""emit({
				fromQty: L.convert(0.5, 10, null),
				fromKg: L.convert(0.5, null, 4.2),
				both: L.convert(0.5, 10, 6),
				none: L.convert(0.5, null, null),
			});""",
		)
		self.assertEqual(out["fromQty"], {"qty": 10, "kg": 5, "converted": "kg"})
		self.assertEqual(out["fromKg"], {"qty": 8, "kg": 4.2, "converted": "qty"})
		self.assertEqual(out["both"], {"qty": 10, "kg": 6, "converted": None})
		self.assertEqual(out["none"], {"qty": None, "kg": None, "converted": None})

	def test_more_than_fifteen_percent_needs_a_note(self):  # FR-M3-01.4
		out = run(
			self,
			"""emit([L.overTolerance(0.5, 10, 5.75), L.overTolerance(0.5, 10, 5.8), L.overTolerance(0.5, 10, null)]);""",
		)
		self.assertEqual(out, [False, True, False])


class TestCollectForm(FrappeTestCase):
	def test_missing_values_are_listed(self):
		out = run(
			self,
			"""
const form = L.blankCollect();
const empty = L.collectProblems(form, types);
form.department = "D1"; form.delivered_by = "Lan";
form.lines = [{ id: "1", type: "Sheet", qty: "10", kg: "7", source: "Manual", confirmed: false, inf: false, note: "" }];
const manual = L.collectProblems(form, types);
form.lines[0].confirmed = true;
const deviation = L.collectProblems(form, types);
form.lines[0].note = "đồ ướt";
const ok = L.collectProblems(form, types);
form.cart = true; form.total_kg = "";
const cart = L.collectProblems(form, types);
emit({ empty: empty.length, manual, deviation, ok, cart });
""",
		)
		self.assertEqual(out["empty"], 3)
		self.assertEqual(len(out["manual"]), 2)  # chưa xác nhận kg gõ tay + lệch quá 15 %
		self.assertEqual(len(out["deviation"]), 1)
		self.assertEqual(out["ok"], [])
		self.assertEqual(len(out["cart"]), 1)

	def test_payload_matches_the_collect_rpc(self):
		out = run(
			self,
			"""
const form = L.blankCollect();
form.department = "D1"; form.delivered_by = " Lan "; form.note = "xe 2";
form.lines = [
	{ id: "1", type: "Sheet", qty: "10", kg: "5,2", source: "Scale", confirmed: false, inf: true, note: "" },
	{ id: "2", type: "Gown", qty: "4", kg: "", source: "", confirmed: false, inf: false, note: "" },
	{ id: "3", type: "", qty: "", kg: "", source: "", confirmed: false, inf: false, note: "" },
];
const single = L.collectPayload(form, "TR-LIN");
form.cart = true; form.total_kg = "9,5";
emit({ single, cart: L.collectPayload(form, "TR-LIN") });
""",
		)
		self.assertEqual(
			out["single"],
			{
				"station": "TR-LIN",
				"department": "D1",
				"delivered_by": "Lan",
				"note": "xe 2",
				"lines": [
					{
						"linen_type": "Sheet",
						"qty": 10,
						"weight_kg": 5.2,
						"weight_source": "Scale",
						"contaminated": 1,
					},
					{"linen_type": "Gown", "qty": 4, "contaminated": 0},
				],
			},
		)
		self.assertEqual(out["cart"]["total_kg"], 9.5)
		self.assertNotIn("weight_kg", out["cart"]["lines"][0])

	def test_typed_or_scanned_type_name_adds_a_line(self):
		out = run(
			self,
			"""
const form = L.blankCollect();
const hit = L.addType(form, types, "  sheet ");
const miss = L.addType(form, types, "Towel");
emit({ hit, miss, lines: form.lines.map((l) => l.type) });
""",
		)
		self.assertEqual(out["hit"], "Sheet")
		self.assertIsNone(out["miss"])
		self.assertEqual(out["lines"], ["Sheet"])


class TestLaundryForm(FrappeTestCase):
	CTX = """
const ctx = {
	washers: [{ name: "MG-01", equipment_name: "Máy giặt 1", capacity_kg: 25 }],
	dryers: [{ name: "MS-01", equipment_name: "Máy sấy 1" }],
	programs: [{ name: "P-HOT", program_name: "Nhiễm 80", equipment: "MG-01", temperature: 80, max_load_kg: 20,
		norms: [{ item: "CL", qty_per_kg: 0.02, qty_per_load: 0 }, { item: "BG", qty_per_kg: 0, qty_per_load: 0.5 }] }],
	dry_programs: [{ name: "D-70", program_name: "Sấy 70", equipment: "MS-01", temperature: 70, duration_min: 40 }],
	running: [{ name: "LB-1", batch_type: "In-house", weight_kg: 12, norm_kwh: 10, norm_water_l: 200 }],
	deviation_percent: 10,
};
"""

	def test_chemicals_follow_the_program_norm(self):
		out = run(self, self.CTX + """emit(L.chemicalsFor(ctx.programs[0], 10));""")
		self.assertEqual(out, [{"item": "CL", "qty": "0,2"}, {"item": "BG", "qty": "0,5"}])

	def test_start_needs_machine_program_and_kg_or_vendor_and_price(self):
		out = run(
			self,
			self.CTX
			+ """
const form = L.blankStart();
const empty = L.startProblems(form);
form.equipment = "MG-01"; form.program = "P-HOT"; form.kg = "12,5";
form.chemicals = L.chemicalsFor(ctx.programs[0], 12.5);
const inHouse = L.startPayload(form, "TR-LIN");
form.batch_type = "Outsourced"; form.vendor = "Sạch Việt"; form.price = "12000"; form.redo_of = "LB-0";
const outsourced = L.startPayload(form, "TR-LIN");
form.price = "";
emit({ empty: empty.length, inHouse, outsourced, noPrice: L.startProblems(form).length });
""",
		)
		self.assertEqual(out["empty"], 3)
		self.assertEqual(
			out["inHouse"],
			{
				"station": "TR-LIN",
				"batch_type": "In-house",
				"loads": [{"kg": 12.5, "contaminated": 1}],
				"equipment": "MG-01",
				"program": "P-HOT",
				"chemicals": [{"item": "CL", "qty": 0.25}, {"item": "BG", "qty": 0.5}],
			},
		)
		self.assertEqual(out["outsourced"]["vendor"], "Sạch Việt")
		self.assertEqual(out["outsourced"]["price_per_kg"], 12000)
		self.assertEqual(out["outsourced"]["redo_of"], "LB-0")
		self.assertNotIn("equipment", out["outsourced"])
		self.assertEqual(out["noPrice"], 1)

	def test_deviation_over_the_threshold_needs_a_reason(self):  # FR-M3-09.1
		out = run(
			self,
			self.CTX
			+ """
const finish = L.blankFinish("LB-1");
finish.dryer = "MS-01"; finish.dry_temp = "70"; finish.dry_minutes = "40"; finish.clean_ok = "1"; finish.dry_ok = "1";
finish.actual_kwh = "10,5";
const small = L.finishProblems(finish, ctx);
finish.actual_kwh = "12";
const big = L.finishProblems(finish, ctx);
finish.deviation_reason = "máy cũ";
const reason = L.finishProblems(finish, ctx);
emit({ small, big, reason, payload: L.finishPayload(finish, "TR-LIN") });
""",
		)
		self.assertEqual(out["small"], [])
		self.assertEqual(len(out["big"]), 1)
		self.assertEqual(out["reason"], [])
		self.assertEqual(
			out["payload"],
			{
				"station": "TR-LIN",
				"batch": "LB-1",
				"clean_ok": 1,
				"dry_ok": 1,
				"dryer": "MS-01",
				"dry_temp_c": 70,
				"dry_minutes": 40,
				"actual_kwh": 12,
				"deviation_reason": "máy cũ",
			},
		)

	def test_finish_needs_drying_and_results(self):
		out = run(self, self.CTX + """emit(L.finishProblems(L.blankFinish("LB-1"), ctx).length);""")
		self.assertEqual(out, 5)  # máy sấy, nhiệt độ, thời gian, sạch, khô


class TestIssueForm(FrappeTestCase):
	def test_rows_warn_over_the_maximum_without_blocking(self):  # FR-M3-05.2
		out = run(
			self,
			"""
const balance = [
	{ linen_type: "Sheet", unreturned: 24, stock: 22, min_qty: 40, max_qty: 60 },
	{ linen_type: "Gown", unreturned: 31, stock: 48, min_qty: 50, max_qty: 80 },
];
const qty = { Sheet: "30", Gown: "40" };
emit(L.issueRows(balance, qty, types).map((r) => [r.type, r.over, r.kg]));
""",
		)
		self.assertEqual(out, [["Sheet", 0, "15"], ["Gown", 8, "12"]])

	def test_payload_matches_the_issue_rpc(self):
		out = run(
			self,
			"""
const form = L.blankIssue();
const empty = L.issueProblems(form);
form.department = "D1"; form.kind = "New"; form.qty = { Sheet: "10", Gown: "" }; form.card = "CARD-X";
const card = L.issuePayload(form, "TR-LIN", null);
form.method = "Touch";
emit({ empty: empty.length, card, touch: L.issuePayload(form, "TR-LIN", "data:image/png;base64,AA") });
""",
		)
		self.assertEqual(out["empty"], 3)  # khoa, dòng cấp, thẻ người nhận
		self.assertEqual(
			out["card"],
			{
				"station": "TR-LIN",
				"department": "D1",
				"kind": "New",
				"recipient_card": "CARD-X",
				"sign_method": "Card",
				"lines": [{"linen_type": "Sheet", "qty": 10}],
			},
		)
		self.assertEqual(out["touch"]["sign_method"], "Touch")
		self.assertEqual(out["touch"]["signature"], "data:image/png;base64,AA")


class TestRetryKeepsTheKey(FrappeTestCase):
	def test_same_payload_reuses_key_and_client_ts(self):
		out = run(
			self,
			"""
let n = 0;
const keys = new L.Attempts(() => `k${++n}`, () => `ts${n}`);
const a = keys.body("collect", { x: 1 });
const b = keys.body("collect", { x: 1 });
const c = keys.body("collect", { x: 2 });
keys.done("collect");
const d = keys.body("collect", { x: 2 });
emit([a, b, c, d]);
""",
		)
		self.assertEqual(out[0], out[1])
		self.assertNotEqual(out[1]["key"], out[2]["key"])
		self.assertNotEqual(out[2]["key"], out[3]["key"])
		self.assertEqual(out[0]["args"]["client_ts"], out[1]["args"]["client_ts"])


class TestLinenFormWiring(FrappeTestCase):
	def test_forms_write_through_the_station_session_rpcs_only(self):
		source = SOURCE.read_text(encoding="utf-8")
		for method in (
			"tracecore.v1.linen.catalog",
			"tracecore.v1.linen.balance",
			"tracecore.v1.linen.collect",
			"tracecore.v1.linen.issue",
			"tracecore.v1.laundry.context",
			"tracecore.v1.laundry.start",
			"tracecore.v1.laundry.complete",
		):
			self.assertIn(f'"{method}"', source)
		# phiên thẻ, token, X-TC-Station do lớp trạm của khung gửi; khung không tự đặt token hay set_value
		self.assertIn("host.rpc(", source)
		self.assertNotIn("token:", source)
		self.assertNotIn("set_value", source)
		self.assertNotIn("localStorage", source)
		# in biên nhận theo mẫu của trạm cũ
		self.assertIn("TC Linen Receipt", source)
		self.assertIn("TC Linen Issue Receipt", source)
		# không mã QR, không chữ Việt hay màu viết cứng trong mã
		self.assertNotIn("qr", source.lower().replace("query", ""))
		self.assertIsNone(re.search(r"#[0-9a-fA-F]{6}\b", source))
		for line in source.splitlines():
			if line.strip().startswith("//"):
				continue
			for text in re.findall(r'__\("([^"]+)"', line):
				self.assertRegex(
					text, r"^[\x00-\x7F\u2013\u2192\u00b7\u2026\u2264\u2265\u00d7\u2212\u00b0]*$", text
				)

	def test_page_loads_the_form_file(self):
		page_js = frappe.get_hooks("page_js")
		self.assertIn(LINEN, page_js["tc-flow"])
		self.assertNotIn(LINEN, page_js["station"])
