"""Sửa lỗi khu Môi trường - nghề nghiệp trên trang home (test 03-04/12/2026, báo cáo env): chạy thật màn trong Node.

Nước thải: KPH không tick sẵn, số âm / chữ báo lỗi tại chỗ (0 hợp lệ, A-176), "Đạt"/"Không đạt" theo context KSNK, cột Giới hạn không
dính cột Giá trị, lịch điểm x kỳ xuống dòng, ô ngày dd/mm/yyyy. Phơi nhiễm: duyệt mẫu theo dõi trong khu, tiêm chủng
không "Đủ mũi" khi chưa có yêu cầu duyệt. Hỏi lý do: bấm Xác nhận khi trống báo ngay trong thẻ. Không lộ mã vai trò.
"""

import re
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

SHELL = "public/js/tc_flow_shell.js"
KSNK = "public/js/tc_flow_ksnk.js"
ENV = "public/js/tc_flow_ksnk_env.js"
ENV_SOURCE = Path(frappe.get_app_path("tracecore", "public", "js", "tc_flow_ksnk_env.js"))

SETUP = r"""
globalThis.__ = (text, args, context) =>
	(context ? `[${context}]` : "") +
	String(text).replace(/\{(\d+)\}/g, (_m, i) => (args && args[i] !== undefined ? args[i] : ""));
globalThis.frappe = {
	datetime: {
		get_today: () => "2026-12-04",
		add_days: (day, n) => {
			const d = new Date(`${day}T00:00:00Z`);
			d.setUTCDate(d.getUTCDate() + n);
			return d.toISOString().slice(0, 10);
		},
		str_to_user: (v) => String(v).split("-").reverse().join("/"),
	},
	utils: { escape_html: esc },
	session: { user_fullname: "R01" },
	csrf_token: "x",
};
const E = TcKsnkEnv;
const P = window.TcKsnkPanels;
function makeArea(replies) {
	const area = Object.create(TcKsnkArea.prototype);
	area.sheet = null;
	area.body = element();
	area.refresh = () => {};
	area.reloadCounts = () => {};
	area.calls = [];
	area.desk = async (method, args, write) => {
		area.calls.push({ method, args, write });
		const reply = (replies || {})[method];
		return typeof reply === "function" ? reply(args) : reply || { ok: true, data: {} };
	};
	area.send = async (st, method, args) => {
		area.calls.push({ method, args, send: true });
		return { ok: true, data: { name: "X" } };
	};
	return area;
}
const params = {
	permit: "GPMT-T-V1", standard: "QCVN 28", period_label: "Q4/2026",
	results: [
		{ parameter: "TSS", unit: "mg/L", limit_text: "≤ 100", max_value: 100, min_value: 0, detect_only: 0 },
		{ parameter: "Salmonella", unit: "", limit_text: "Not detected", max_value: 0, min_value: 0, detect_only: 1 },
		{ parameter: "pH", unit: "", limit_text: "6 - 9", max_value: 9, min_value: 6, detect_only: 0 },
	],
};
async function wizard(area) {
	const st = { state: "ready", data: { today: "2026-12-04", points: [{ point: "NT-02" }], labs: [] }, form: {} };
	const ww = P["nuoc-thai"];
	ww.startRecord(st, "NT-02");
	await ww.loadParameters(area, st);
	return { st, ww };
}
"""


def run(testcase, body):
	return run_js(
		testcase,
		[SHELL, KSNK, ENV],
		[["TcFlow"], ["TcFlowKsnk", "TcKsnkArea"], ["TcKsnkEnv"]],
		SETUP + body,
	)


class TestWastewaterWizard(FrappeTestCase):
	def test_not_detected_is_not_ticked_when_form_opens(self):
		"""1b: Salmonella vừa mở form là "Chưa nhập", không tick sẵn KPH, không chấm Đạt."""
		out = run(
			self,
			"""const area = makeArea({ "tracecore.v1.wastewater.parameters": { ok: true, data: params } });
			const { st, ww } = await wizard(area);
			const html = ww.recValuesHtml(area, st);
			emit({ step: st.rec.step, kph: Boolean(st.form["k:1"]), verdict: ww.verdict(st, 1),
				counts: ww.counts(st), checked: /data-f="k:1" checked/.test(html) });""",
		)
		self.assertEqual(out["step"], 2)
		self.assertFalse(out["kph"])
		self.assertEqual(out["verdict"], "none")
		self.assertFalse(out["checked"])
		self.assertEqual(out["counts"], {"pass": 0, "fail": 0, "missing": 3, "bad": 0})

	def test_ticking_not_detected_passes_detect_only_and_upper_limit(self):
		out = run(
			self,
			"""const ww = P["nuoc-thai"];
			emit([ww.judge(params.results[1], "", true), ww.judge(params.results[0], "", true),
				ww.judge(params.results[2], "", true), ww.judge(params.results[1], "", false)]);""",
		)
		self.assertEqual(out, ["pass", "pass", "fail", "none"])

	def test_negative_and_text_are_reported_inline_and_block_next_step(self):
		"""1a, D2, D3: -5 không chấm Đạt; "abc" không bị bỏ qua; 0 là kết quả hợp lệ (A-176)."""
		out = run(
			self,
			"""const area = makeArea({ "tracecore.v1.wastewater.parameters": { ok: true, data: params } });
			const { st, ww } = await wizard(area);
			const verdicts = ["-5", "abc", "0", "12,5", "150"].map((raw) => ww.judge(params.results[0], raw, false));
			st.form["v:0"] = "-5";
			const html = ww.recValuesHtml(area, st);
			await ww.act(area, "rec-step", { dataset: { step: "3" } }, st);
			const blocked = { step: st.rec.step, notice: st.notice && st.notice.title };
			st.form["v:0"] = "12,5";
			await ww.act(area, "rec-step", { dataset: { step: "3" } }, st);
			emit({ verdicts, html, blocked, step: st.rec.step });""",
		)
		self.assertEqual(out["verdicts"], ["negative", "invalid", "pass", "pass", "fail"])
		self.assertIn("Value cannot be negative", out["html"])
		self.assertEqual(out["blocked"]["step"], 2)
		self.assertTrue(out["blocked"]["notice"])
		self.assertEqual(out["step"], 3)

	def test_result_words_use_ksnk_context(self):
		"""1c: "Đạt"/"Không đạt" lấy chuỗi context KSNK, không dùng "Pass" chung (dịch "Vượt qua")."""
		out = run(
			self,
			"""const ww = P["nuoc-thai"];
			const area = makeArea();
			emit({ pass: ww.verdictHtml(area, "pass"), fail: ww.verdictHtml(area, "fail"),
				dot: E.resultDot(area, "Pass"), overall: ww.overallLabel("Fail") });""",
		)
		self.assertIn("[KSNK]Pass", out["pass"])
		self.assertIn("[KSNK]Fail", out["fail"])
		self.assertIn("[KSNK]Pass", out["dot"])
		self.assertEqual(out["overall"], "[KSNK]Fail")

	def test_limit_header_is_not_right_aligned_against_value(self):
		"""1d: đầu cột "Giới hạn" không canh phải sát "Giá trị"."""
		out = run(
			self,
			"""const area = makeArea({ "tracecore.v1.wastewater.parameters": { ok: true, data: params } });
			const { st, ww } = await wizard(area);
			emit(ww.recValuesHtml(area, st));""",
		)
		self.assertNotRegex(out, r'<th class="tck-num">Limit</th>')
		self.assertIn("<th>Limit</th>", out)

	def test_schedule_cells_wrap_instead_of_overlapping(self):
		"""1e: hàng NT-02 của lịch quan trắc ở 800 px: ô kỳ nằm trong khối xuống dòng (tck-chips)."""
		out = run(
			self,
			"""const ww = P["nuoc-thai"];
			const area = makeArea();
			const row = { point: "NT-02", point_name: "Đầu ra", periods: [1, 2, 3, 4].map((q) => ({ status: "over", label: `Quý ${q}/2026` })) };
			emit(ww.gridHtml(area, { schedule: [row] }));""",
		)
		self.assertNotIn("tck-grid", out)
		self.assertIn('class="tck-chips"', out)

	def test_sampling_date_is_typed_day_first(self):
		"""1f: ô ngày lấy mẫu dd/mm/yyyy, không dùng <input type=date> theo locale trình duyệt."""
		out = run(
			self,
			"""const ww = P["nuoc-thai"];
			const area = makeArea();
			const st = { state: "ready", data: { today: "2026-12-04", points: [] }, form: {} };
			ww.startRecord(st, "");
			emit({ html: ww.recPointHtml(area, st), iso: E.isoDay("04/12/2026"), bad: E.isoDay("31/02/2026"),
				us: E.isoDay("12/31/2026"), user: E.userDay("2026-12-04"), stamp: E.isoStamp("03/12/2026 08:30"),
				badStamp: E.isoStamp("03/12/2026 8:30 AM"), userStamp: E.userStamp("2026-12-03 08:30:00") });""",
		)
		self.assertNotIn('type="date"', out["html"])
		self.assertIn("04/12/2026", out["html"])
		self.assertIn('placeholder="dd/mm/yyyy"', out["html"])
		self.assertEqual(out["iso"], "2026-12-04")
		self.assertIsNone(out["bad"])
		self.assertIsNone(out["us"])
		self.assertEqual(out["user"], "04/12/2026")
		self.assertEqual(out["stamp"], "2026-12-03 08:30:00")
		self.assertIsNone(out["badStamp"])
		self.assertEqual(out["userStamp"], "03/12/2026 08:30")

	def test_next_without_point_or_with_bad_date_explains(self):
		"""D5: bấm Tiếp khi chưa chọn điểm / ngày sai thì báo lỗi, không im lặng."""
		out = run(
			self,
			"""const area = makeArea({ "tracecore.v1.wastewater.parameters": { ok: true, data: params } });
			const ww = P["nuoc-thai"];
			const st = { state: "ready", data: { today: "2026-12-04", points: [{ point: "NT-02" }] }, form: {} };
			ww.startRecord(st, "");
			const html = ww.recPointHtml(area, st);
			await ww.act(area, "rec-params", { dataset: {} }, st);
			const noPoint = st.notice && st.notice.title;
			st.rec.point = "NT-02";
			st.form.rec_date = "12/31/2026";
			await ww.act(area, "rec-params", { dataset: {} }, st);
			emit({ disabled: /data-k="rec-params"[^>]*disabled/.test(html), noPoint, badDate: st.notice && st.notice.title,
				calls: area.calls.length });""",
		)
		self.assertFalse(out["disabled"])
		self.assertTrue(out["noPoint"])
		self.assertTrue(out["badDate"])
		self.assertEqual(out["calls"], 0)

	def test_saved_rows_send_not_detected(self):
		"""D1: tick KPH trong wizard được gửi lên (below_detection = 1)."""
		out = run(
			self,
			"""const area = makeArea({ "tracecore.v1.wastewater.parameters": { ok: true, data: params } });
			const { st, ww } = await wizard(area);
			Object.assign(st.form, { "v:0": "12,5", "k:1": true, "v:2": "7" });
			st.rec.step = 3;
			await ww.save(area, st, false);
			const call = area.calls.find((c) => c.method === "tracecore.v1.wastewater.record_round");
			emit(JSON.parse(call.args.results));""",
		)
		self.assertEqual(
			out,
			[
				{"parameter": "TSS", "below_detection": 0, "value": 12.5, "value_entered": 1},
				{"parameter": "Salmonella", "below_detection": 1, "value": 0, "value_entered": 0},
				{"parameter": "pH", "below_detection": 0, "value": 7, "value_entered": 1},
			],
		)


class TestExposureScreens(FrappeTestCase):
	def test_unapproved_requirement_is_not_shown_as_all_doses(self):
		"""3: TCH-2026-00073 mũi 1, chưa có yêu cầu duyệt → không hiện "Đủ mũi"."""
		out = run(
			self,
			"""const p = P["phoi-nhiem"];
			const area = makeArea();
			emit({ none: p.immDot(area, { state: "No Requirement" }), done: p.immDot(area, { state: "Complete" }) });""",
		)
		self.assertNotIn("All doses", out["none"])
		self.assertIn("No approved requirement", out["none"])

	def test_template_screen_edits_draft_and_approves(self):
		"""2: duyệt mẫu theo dõi bằng form riêng trong khu (R01)."""
		out = run(
			self,
			"""const tpl = { types: [{ exposure_type: "Needlestick or Sharps", waiting: 2,
				approved: null, draft: { name: "Needlestick or Sharps-V1", version_no: 1, status: "Draft", steps: [] } }],
				can_approve: true };
			const area = makeArea({
				"tracecore.v1.exposure.followup_templates": { ok: true, data: tpl },
				"tracecore.v1.exposure.save_template": { ok: true, data: { ok: true, name: "Needlestick or Sharps-V1" } },
				"tracecore.v1.exposure.approve_template": { ok: true, data: { ok: true, status: "Approved" } },
			});
			const p = P["phoi-nhiem"];
			const st = { state: "ready", data: { is_manager: true, kpis: {}, records: [], perms: {} }, form: {} };
			await p.act(area, "tpl", { dataset: {} }, st);
			await p.act(area, "tpl-edit", { dataset: { type: "Needlestick or Sharps" } }, st);
			await p.act(area, "tpl-add", { dataset: {} }, st);
			st.form["ts:0"] = "Xét nghiệm ban đầu";
			st.form["td:0"] = "0";
			await p.act(area, "tpl-add", { dataset: {} }, st);
			st.form["ts:1"] = "Sau 6 tuần";
			st.form["td:1"] = "42";
			const html = p.html(area, st);
			await p.act(area, "tpl-save", { dataset: { name: "Needlestick or Sharps-V1" } }, st);
			const save = area.calls.find((c) => c.method === "tracecore.v1.exposure.save_template");
			await p.act(area, "tpl-approve", { dataset: { name: "Needlestick or Sharps-V1" } }, st);
			emit({ html, steps: JSON.parse(save.args.steps), write: save.write,
				approved: area.calls.some((c) => c.method === "tracecore.v1.exposure.approve_template" && c.write) });""",
		)
		self.assertIn('data-f="ts:1"', out["html"])
		self.assertIn("waiting", out["html"])
		self.assertEqual(
			out["steps"],
			[{"step": "Xét nghiệm ban đầu", "days_after": 0}, {"step": "Sau 6 tuần", "days_after": 42}],
		)
		self.assertTrue(out["write"])
		self.assertTrue(out["approved"])

	def test_template_step_with_bad_days_is_reported_before_saving(self):
		out = run(
			self,
			"""const area = makeArea({ "tracecore.v1.exposure.followup_templates": { ok: true, data: { types: [], can_approve: true } } });
			const p = P["phoi-nhiem"];
			const st = { state: "ready", data: { is_manager: true }, form: { "ts:0": "A", "td:0": "-3" }, tplRows: 1 };
			await p.act(area, "tpl-save", { dataset: { name: "X-V1" } }, st);
			emit({ notice: st.notice && st.notice.title, saved: area.calls.some((c) => c.method.endsWith("save_template")) });""",
		)
		self.assertTrue(out["notice"])
		self.assertFalse(out["saved"])

	def test_detail_has_no_desk_link_and_no_template_message_points_to_screen(self):
		"""B3, B6: không còn "Mở trên Desk"; thiếu mẫu thì có nút mở màn duyệt mẫu cho R01."""
		out = run(
			self,
			"""const p = P["phoi-nhiem"];
			const area = makeArea();
			const st = { state: "ready", view: "detail", dstate: "ready", form: {},
				data: { is_manager: true, can_approve: true },
				detail: { name: "PN-1", status: "Following Up", first_aid_done: 1, prophylaxis: "Given", followups: [], has_template: false } };
			emit(p.html(area, st));""",
		)
		self.assertNotIn("/app/occupational-exposure/PN-1", out)
		self.assertIn('data-k="tpl"', out)

	def test_handling_times_are_day_first_24h(self):
		"""B11: giờ sơ cứu / dự phòng nhập dd/mm/yyyy HH:MM, gửi server dạng ISO."""
		out = run(
			self,
			"""const area = makeArea({ "tracecore.v1.exposure.record_handling": { ok: true, data: { ok: true } } });
			const p = P["phoi-nhiem"];
			const st = { state: "ready", data: { is_manager: true }, form: {}, view: "detail", dstate: "ready" };
			p.setDetail(st, { name: "PN-1", status: "New", first_aid_at: "2026-12-03 08:30:00" });
			const html = p.handlingHtml(area, st);
			Object.assign(st.form, { h_fa: true, h_pep: "Given", h_pep_at: "03/12/2026 10:05" });
			await p.act(area, "handling", { dataset: {} }, st);
			const call = area.calls.find((c) => c.method === "tracecore.v1.exposure.record_handling");
			emit({ html, args: call.args });""",
		)
		self.assertNotIn("datetime-local", out["html"])
		self.assertIn("03/12/2026 08:30", out["html"])
		self.assertEqual(out["args"]["first_aid_at"], "2026-12-03 08:30:00")
		self.assertEqual(out["args"]["prophylaxis_started_at"], "2026-12-03 10:05:00")


class TestLegacyWastewaterScreen(FrappeTestCase):
	def test_scr67_dialog_does_not_pretick_not_detected_and_flags_bad_values(self):
		"""Màn SCR-67 cũ (/app/tc-ksnk/nuoc-thai): cùng sửa 1a, 1b."""
		out = run_js(
			self,
			["public/js/ksnk/scr_67_nuoc_thai.js"],
			[["TcKsnkScr67"]],
			"""const j = TcKsnkScr67.judge;
			emit({ rows: TcKsnkScr67.paramRowsHtml([{ parameter: "Salmonella", limit_text: "KPH", detect_only: 1 }], esc),
				verdicts: [j({ max_value: 100 }, "-5", false), j({ max_value: 100 }, "abc", false)] });""",
		)
		self.assertNotIn("checked", out["rows"])
		self.assertNotIn("disabled", out["rows"])
		self.assertIn("Not entered", out["rows"])
		self.assertEqual(out["verdicts"], ["negative", "invalid"])


class TestReasonAndCodes(FrappeTestCase):
	def test_confirm_with_empty_reason_shows_message_inside_card(self):
		"""B8: bấm Xác nhận khi ô lý do trống → báo ngay trong thẻ."""
		out = run(
			self,
			"""const area = makeArea();
			const m = P["moi-truong"];
			const st = { state: "ready", ask: "nc:XN-1", form: {}, data: { can_decide: true, pending_nc: [{ name: "XN-1" }] } };
			await m.act(area, "nc-dismiss", { dataset: { name: "XN-1" } }, st);
			emit(m.pendingHtml(area, st, st.data));""",
		)
		card = out[out.index("tck-decide") :]
		self.assertIn("Reason required", card)

	def test_withdraw_card_does_not_say_already_withdrawn(self):
		"""E5: hộp xác nhận thu hồi không ghi sẵn "Đã thu hồi"."""
		out = run(
			self,
			"""const area = makeArea();
			const a = P["attp"];
			const st = { state: "ready", ask: "wd:TL-1", form: {}, data: { can_publish: true,
				materials: [{ name: "TL-1", title: "Tờ rơi", status: "Effective", version_no: 2 }] } };
			emit(a.materialsHtml(area, st, st.data));""",
		)
		self.assertNotIn("Withdrawn — the QR code shows", out)

	def test_no_role_codes_or_open_questions_in_visible_strings(self):
		"""5: không lộ R01/R11/R10/OQ-… trong chuỗi hiển thị của khu."""
		source = ENV_SOURCE.read_text(encoding="utf-8")
		strings = re.findall(r'__\(\s*"((?:[^"\\]|\\.)*)"', source)
		leaked = [text for text in strings if re.search(r"\bR\d{2}\b|OQ-", text)]
		self.assertEqual(leaked, [])
