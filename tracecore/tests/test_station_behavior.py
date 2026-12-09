"""Hành vi màn trạm chạy thật trong Node (ticket Helpdesk 01/11/2026)."""

import csv

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

T1 = "public/js/station_t1.js"
T4 = "public/js/station_t4.js"
T2 = "public/js/station_t2.js"
T5 = "public/js/station_t5.js"
ERR = "public/js/station_error.js"
FAKE_STATION = """
const makeStation = () => ({
	result: element(), input: element(), session: {roles: []}, sessionVersion: 1,
	listen() {}, isOffline: () => false, setState() {}, focus() {}, renderLoading() {}, offerNextStation() {},
	businessButtons: () => "",
});
"""


BURST = "public/js/tc_scan_burst.js"
BURST_CLOCK = """
let now = 0;
const timers = [];
const fired = [];
const burst = new TcScanBurst(() => fired.push(now), {
	now: () => now,
	schedule: (fn, ms) => { timers.push({fn, at: now + ms}); return timers.length; },
	cancel: (id) => { if (id) timers[id - 1].fn = null; },
});
// gõ từng ký tự của `text` cách nhau `gap` ms vào ô (giá trị tăng dần), rồi chạy mọi hẹn giờ đến hạn
const type = (text, gap, start = "") => {
	let value = start;
	for (const ch of text) { now += gap; value += ch; burst.input(value); }
	return value;
};
const wait = (ms) => {
	now += ms;
	timers.forEach((t) => { if (t.fn && t.at <= now) { const fn = t.fn; t.fn = null; fn(); } });
};
"""


class TestScanBurst(FrappeTestCase):
	"""A-126: ô quét tự gửi khi máy quét gõ xong mã (máy quét không gửi Enter)."""

	def run_burst(self, script):
		return run_js(self, [BURST], [["TcScanBurst"]], BURST_CLOCK + script)

	def test_scanner_speed_submits_once_after_the_pause(self):
		out = self.run_burst(
			"""
			type("9520000TST000001", 8);
			wait(60);
			const early = fired.length;
			wait(100);
			wait(500);
			emit({early, fired: fired.length});
			"""
		)
		self.assertEqual(out["early"], 0)  # chưa đủ 120 ms im lặng
		self.assertEqual(out["fired"], 1)

	def test_hand_typing_does_not_submit(self):
		out = self.run_burst('type("RC-2026", 180); wait(1000); emit({fired: fired.length});')
		self.assertEqual(out["fired"], 0)

	def test_block_input_and_short_codes(self):
		out = self.run_burst(
			"""
			now += 10; burst.input("CY-261105-0001"); wait(200);
			const block = fired.length;
			burst.reset();
			type("AB", 5); wait(200);
			emit({block, short: fired.length - block});
			"""
		)
		self.assertEqual(out["block"], 1)  # một lần nhập ≥ 4 ký tự (máy quét dạng bàn phím gửi cả khối)
		self.assertEqual(out["short"], 0)  # dưới 4 ký tự không tự gửi

	def test_deleting_cancels(self):
		out = self.run_burst(
			"""
			const value = type("TB-0001", 8);
			now += 20; burst.input(value.slice(0, -1));
			wait(500);
			emit({fired: fired.length});
			"""
		)
		self.assertEqual(out["fired"], 0)

	def test_station_binds_every_scan_box_and_loads_the_helper_first(self):
		from tracecore import hooks

		self.assertEqual(hooks.page_js["station"][0], BURST)
		path = frappe.get_app_path("tracecore", "ui", "page", "station", "station.js")
		with open(path, encoding="utf-8") as handle:
			source = handle.read()
		self.assertIn("new TcScanBurst(", source)
		self.assertIn('matches(".tc-scan-input")', source)
		self.assertIn("requestSubmit()", source)


KEY_CLOCK = """
let now = 0;
const timers = [];
const got = [];
const keys = new TcKeyBurst((text, start) => got.push({text, start}), {
	now: () => now,
	schedule: (fn, ms) => { timers.push({fn, at: now + ms}); return timers.length; },
	cancel: (id) => { if (id) timers[id - 1].fn = null; },
});
const press = (text, gap, target = "qty") => {
	const handled = [];
	for (const ch of text) { now += gap; handled.push(keys.key(ch, target)); }
	return handled;
};
const wait = (ms) => {
	now += ms;
	timers.forEach((t) => { if (t.fn && t.at <= now) { const fn = t.fn; t.fn = null; fn(); } });
};
"""


class TestQrAllButtons(FrappeTestCase):
	"""A-128: mọi nút có QR mã lệnh; quét mã lệnh ở ô nào cũng bấm được nút."""

	def test_button_codes_round_trip(self):
		out = run_js(
			self,
			[BURST],
			[["tcButtonCode", "tcParseButtonCode"]],
			"""
			emit({
				one: tcButtonCode("ci-pick", 1),
				two: tcButtonCode("ci-pick", 2),
				p1: tcParseButtonCode("CMD-BTN-CI-PICK"),
				p2: tcParseButtonCode(" cmd-btn-ci-pick.3\\r\\n"),
				bad: [tcParseButtonCode("CMD-DO-CONFIRM-SET"), tcParseButtonCode("CMD-BTN-"), tcParseButtonCode("CMD-BTN-X.0")],
			});
			""",
		)
		self.assertEqual(out["one"], "CMD-BTN-CI-PICK")
		self.assertEqual(out["two"], "CMD-BTN-CI-PICK.2")
		self.assertEqual(out["p1"], {"action": "ci-pick", "index": 1})
		self.assertEqual(out["p2"], {"action": "ci-pick", "index": 3})
		self.assertEqual(out["bad"], [None, None, None])

	def test_key_burst_returns_scanner_text_with_its_start_target(self):
		out = run_js(
			self,
			[BURST],
			[["TcKeyBurst"]],
			KEY_CLOCK
			+ """
			press("CMD-DO-SUBMIT-RECEIPT", 6);
			wait(130);
			press("12", 300);
			wait(500);
			press("TR-002", 6, "note");
			const enter = keys.key("Enter", "note");
			emit({got, enter});
			""",
		)
		self.assertEqual(
			out["got"],
			[{"text": "CMD-DO-SUBMIT-RECEIPT", "start": "qty"}, {"text": "TR-002", "start": "note"}],
		)
		self.assertTrue(out["enter"])  # Enter kết thúc luồng quét: báo đã xử lý để chặn mặc định

	def test_station_routes_commands_and_decorates_every_button(self):
		path = frappe.get_app_path("tracecore", "ui", "page", "station", "station.js")
		with open(path, encoding="utf-8") as handle:
			source = handle.read()
		self.assertIn("new TcKeyBurst(", source)
		self.assertIn("tcParseButtonCode(", source)
		self.assertIn("tracecore.v1.station.command_qr", source)
		skip = source[source.index("const TC_QR_SKIP") :][:400]
		# phần Chọn tay (nút và bảng chọn tay) không có QR: người dùng duyệt bản thử thấy thừa
		for skipped in ("tc-switch-station", "tc-screen", "photo", "manual-pick", ".tc-picker"):
			self.assertIn(skipped, skip)
		self.assertIn("button.closest(TC_QR_SKIP.containers)", source)

	def test_decorating_never_forces_layout_before_inserting(self):
		"""Quét xong trang tự nhảy lên (05/11/2026): màn vẽ lại chưa có QR, đo nút ép tính bố cục khi trang còn ngắn."""
		path = frappe.get_app_path("tracecore", "ui", "page", "station", "station.js")
		with open(path, encoding="utf-8") as handle:
			source = handle.read()
		buttons = source[source.index("\tqrButtons() {") :]
		buttons = buttons[: buttons.index("\n\t}\n")]
		self.assertNotIn("getClientRects", buttons)  # không đo bố cục khi chọn nút gắn QR
		self.assertIn('closest("[hidden]")', buttons)  # nút đang ẩn thì không gắn
		observer = source[source.index("this.commandObserver = new MutationObserver") :][:600]
		self.assertNotIn(
			"requestAnimationFrame", observer
		)  # gắn ngay trong microtask, trước khi trình duyệt tính bố cục
		press = source[source.index("\tasync pressButtonCode(code) {") :][:1200]
		self.assertIn("getClientRects", press)  # nút phải đang hiện lúc bấm theo mã


STATION_JS = "ui/page/station/station.js"
SCROLL_WINDOW = """
const frames = [];
window.scrollY = 800;
window.innerHeight = 768;
window.scrollTo = ({top}) => { window.scrollY = top; };
window.requestAnimationFrame = (fn) => frames.push(fn);
const flush = async () => { await Promise.resolve(); while (frames.length) frames.shift()(); };
const self = {};
"""


class TestCommandPressKeepsScroll(FrappeTestCase):
	"""Quét QR "Đạt" ở Test hằng ngày trang nhảy lên (06/11/2026): bấm bằng mã giữ nguyên chỗ, xong bước/lỗi mới đưa lên."""

	def run_station(self, script):
		return run_js(
			self, [BURST, STATION_JS], [["TC_SCAN_FAST_MS"], ["TraceCoreStation"]], SCROLL_WINDOW + script
		)

	def test_button_pressed_by_code_keeps_the_scroll_position(self):
		out = self.run_station(
			"""
			const button = {click() { window.scrollY = 0; }};  // màn vẽ lại kéo trang lên đầu
			TraceCoreStation.prototype.pressInPlace.call(self, button);
			await flush();
			emit(window.scrollY);
			"""
		)
		self.assertEqual(out, 800)

	def test_a_screen_that_reveals_its_notice_is_not_pulled_back(self):
		out = self.run_station(
			"""
			const button = {click() {
				window.scrollY = 120;  // màn tự đưa thông báo xong bước/lỗi lên
				TraceCoreStation.prototype.noteReveal.call(self);
			}};
			TraceCoreStation.prototype.pressInPlace.call(self, button);
			await flush();
			emit(window.scrollY);
			"""
		)
		self.assertEqual(out, 120)

	def test_only_a_new_blocking_error_is_revealed_and_finished_steps_stay_put(self):
		"""Quét xong trang nhảy lên đầu (13/11/2026): thông báo xong bước không kéo trang về đầu nữa, chỉ lỗi chặn mới."""
		out = self.run_station(
			"""
			let scrolled = 0;
			const node = {getBoundingClientRect: () => ({top: -600, bottom: -500}), scrollIntoView() { scrolled++; }};
			Object.assign(self, {
				result: {querySelector: () => node}, form: {offsetHeight: 80}, syncStickyHeight() {},
			});
			const reveal = (notice) => TraceCoreStation.prototype.revealNotice.call(self, notice);
			reveal({variant: "ok", title: "Photo attached"});
			reveal({variant: "ok", title: "Testing on machine TB-0010", reveal: true});
			reveal({variant: "warn", title: "Machine locked", reveal: true});
			const done = scrolled;
			const error = {variant: "error", title: "Consumables not confirmed"};
			reveal(error);
			reveal(error);  // vẽ lại cùng lỗi: không cuộn lại
			emit({done, error: scrolled - done, reveals: self.reveals});
			"""
		)
		self.assertEqual(out, {"done": 0, "error": 1, "reveals": 1})

	def test_redraw_puts_command_qr_back_before_anything_reads_the_layout(self):
		"""Vẽ lại màn xóa QR cạnh nút: trang ngắn đi; đo bố cục (focus, revealNotice) trước khi QR gắn lại thì bị kéo lên."""
		out = self.run_station(
			"""
			const calls = [];
			const make = (show) => ({
				result: {dataset: {}, set innerHTML(value) { calls.push("html"); }},
				form: {classList: {toggle() {}}},
				commandShowQr: show,
				decorateCommandButtons() { calls.push("qr"); },
			});
			TraceCoreStation.prototype.setState.call(make(true), "result", "<p></p>");
			const shown = calls.splice(0);
			TraceCoreStation.prototype.setState.call(make(false), "result", "<p></p>");
			emit({shown, hidden: calls});
			"""
		)
		self.assertEqual(out, {"shown": ["html", "qr"], "hidden": ["html"]})

	def test_scan_box_focus_never_scrolls_the_page(self):
		with open(frappe.get_app_path("tracecore", *STATION_JS.split("/")), encoding="utf-8") as handle:
			station = handle.read()
		# ô quét dính ở đầu màn: focus mặc định cuộn tới nó, kéo trang đang xem về đầu
		self.assertFalse("this.input.focus()" in station)
		self.assertFalse("this.cardInput.focus()" in station)

	def test_commands_press_in_place_and_daily_test_shows_finished_steps_in_the_form(self):
		with open(frappe.get_app_path("tracecore", *STATION_JS.split("/")), encoding="utf-8") as handle:
			station = handle.read()
		for method in ("\tasync pressButtonCode(code) {", "\tasync handleCommandScan(raw) {"):
			body = station[station.index(method) :]
			body = body[: body.index("\n\t}\n")]
			self.assertNotIn("button.click()", body, method)
			self.assertIn("this.pressInPlace(button)", body, method)
		out = run_js(
			self,
			[DAILY],
			[["DailyTestScreen"]],
			FAKE_STATION
			+ DT_LOT_MACHINE
			+ """
			globalThis.TcRunConsumables = {reset() {}, missing: () => false, payload: () => "[]"};
			globalThis.tcErrorTitle = (notice) => notice.title;
			globalThis.tcGuideButton = () => "";
			let html = "";
			screen.station.form = element();
			screen.station.setState = (state, value) => { html = value; };
			const draw = () => {
				DailyTestScreen.prototype.show.call(screen);
				const top = html.slice(html.indexOf('data-region="notice"'), html.indexOf("tc-t6-table"));
				const form = html.slice(html.indexOf('data-region="dt-form"'));
				return {top: top.includes("tc-alert"), form: form.includes("tc-alert")};
			};
			screen.load = () => {};
			screen.request = (method, args, onOk) => onOk({locked: 0});
			const seen = {};
			screen.onAction("dt-end", {dataset: {}});
			seen.end = {reveal: Boolean(screen.notice.reveal), ...draw()};
			const before = screen.notice;
			screen.onAction("dt-result", {dataset: {value: "Pass"}});
			seen.chipKeepsNotice = screen.notice === before;
			screen.recordTest();
			seen.record = {reveal: Boolean(screen.notice.reveal), ...draw()};
			screen.selected = "TB-0010"; screen.form.reason = "Ca gap"; screen.form.hours = "2";
			screen.unlock();
			seen.unlock = {reveal: Boolean(screen.notice.reveal), ...draw()};
			screen.blocked({title: "Test is not complete", reason: "r", action: "a"});
			seen.error = draw();
			emit(seen);
			""",
		)
		# xong bước: thông báo nằm trong form của máy, ngay chỗ KTV vừa bấm/quét; trang không bị kéo lên đầu
		inline = {"reveal": False, "top": False, "form": True}
		self.assertEqual(out["end"], inline)
		self.assertEqual(out["record"], inline)
		self.assertEqual(out["unlock"], inline)
		self.assertTrue(out["chipKeepsNotice"])
		self.assertEqual(out["error"], {"top": True, "form": False})  # lỗi chặn vẫn ở đầu màn
		with open(frappe.get_app_path("tracecore", *DAILY.split("/")), encoding="utf-8") as handle:
			daily = handle.read()
		show = daily[daily.index("\tshow() {") :]
		show = show[: show.index("\n\t}\n")]
		self.assertIn("this.station.revealNotice(this.notice)", show)
		form = daily[daily.index("\trevealForm() {") :][:600]
		self.assertIn("noteReveal", form)  # cuộn tới form khi chọn máy không bị giữ lại


class TestNextStationOfferKept(FrappeTestCase):
	"""Xong T4 không còn ô sang T5 (05/11/2026): quét QR nút (vd In nhãn) bị coi là "mã khác" nên xóa đề nghị."""

	def run_offer(self, raw):
		return run_js(
			self,
			[BURST, "ui/page/station/station.js"],
			[["TC_SCAN_FAST_MS"], ["TraceCoreStation"]],
			f"""
			const self = {{
				nextOffer: {{station: "TR-005", label: "T5 Sterilization"}},
				input: {{value: ""}},
				switched: null,
				setNextOffer(offer) {{ this.nextOffer = offer; }},
				switchStation(code) {{ this.switched = code; }},
			}};
			const handled = TraceCoreStation.prototype.handleNextStationScan.call(self, {raw!r});
			emit({{handled, kept: Boolean(self.nextOffer), switched: self.switched}});
			""",
		)

	def test_button_and_command_codes_keep_the_offer(self):
		for raw in ("99-0007", "CMD-BTN-T4-LABEL-PDF", "CMD-DO-PRINT-LABEL", "HOAN-THANH-NAP"):
			out = self.run_offer(raw)
			self.assertEqual((out["handled"], out["kept"]), (False, True), raw)

	def test_data_codes_drop_it_and_the_next_station_code_switches(self):
		out = self.run_offer("9520000DEMOT4S000006")
		self.assertEqual((out["handled"], out["kept"]), (False, False))
		out = self.run_offer("TR-005")
		self.assertEqual((out["handled"], out["switched"]), (True, "TR-005"))


class TestQrNumericAlias(FrappeTestCase):
	"""A-129: QR trên màn chứa mã toàn số `99-NNNN` (bộ gõ tiếng Việt không đổi được); báo khi chuỗi quét có dấu."""

	def test_alias_is_numeric_stable_and_reversible(self):
		out = run_js(
			self,
			[BURST],
			[["TcQrAlias"]],
			"""
			const alias = new TcQrAlias();
			const a = alias.alias("CMD-DO-SUBMIT-RECEIPT");
			const b = alias.alias("CMD-BTN-DISCARD");
			const again = alias.alias("CMD-DO-SUBMIT-RECEIPT");
			emit({a, b, again, back: alias.code(" 99-0002\\r\\n"), unknown: alias.code("99-0999"), notAlias: alias.code("TR-001"),
				isAlias: [TcQrAlias.isAlias("99-0001"), TcQrAlias.isAlias("CMD-DO-X"), TcQrAlias.isAlias("9520000123")]});
			""",
		)
		self.assertEqual((out["a"], out["b"], out["again"]), ("99-0001", "99-0002", "99-0001"))
		self.assertEqual(out["back"], "CMD-BTN-DISCARD")
		self.assertIsNone(out["unknown"])
		self.assertIsNone(out["notAlias"])
		self.assertEqual(out["isAlias"], [True, False, False])

	def test_vietnamese_marks_are_detected(self):
		out = run_js(
			self,
			[BURST],
			[["tcHasVietnameseMarks"]],
			"""
			emit([
				tcHasVietnameseMarks("CMD-DO-SUBMIT-RÊCIPT"),
				tcHasVietnameseMarks("9520000DEMÒ15E000001"),
				tcHasVietnameseMarks("đ"),
				tcHasVietnameseMarks("CMD-DO-SUBMIT-RECEIPT"),
				tcHasVietnameseMarks("CY-261105-0001"),
			]);
			""",
		)
		self.assertEqual(out, [True, True, True, False, False])

	def test_station_uses_alias_and_blocks_marked_scans(self):
		path = frappe.get_app_path("tracecore", "ui", "page", "station", "station.js")
		with open(path, encoding="utf-8") as handle:
			source = handle.read()
		self.assertIn("new TcQrAlias()", source)
		self.assertIn("TcQrAlias.isAlias(", source)
		self.assertIn("SCAN_IME_ON", source)
		self.assertIn("tcHasVietnameseMarks(", source)


class TestT4Queue(FrappeTestCase):
	def test_queue_is_reloaded_after_packing(self):
		out = run_js(
			self,
			[T4],
			[["T4Packing"]],
			FAKE_STATION
			+ """
			const t4 = new T4Packing(makeStation());
			let resets = 0;
			t4.queue = {reset() { resets += 1; }};
			t4.handlePrint = () => {};
			t4.onGenerated({print: null});
			emit({resets});
			""",
		)
		self.assertEqual(out["resets"], 1)


T4_CI = """
const t4 = new T4Packing(makeStation());
t4.alertHtml = (alert) => `<div class="tc-alert-${alert.variant}">${alert.title} ${alert.reason} ${alert.action}</div>`;
t4.ctx = {ci: {method: "Steam", classes: ["5", "6"], lots: [
	{batch: "LOT-A", item: "CI5", item_name: "Que CI 5", ci_class: "5", expiry_date: "2026-12-01"},
	{batch: "LOT-<B>", item: "CI6", item_name: "Que CI 6", ci_class: "6", expiry_date: "2027-01-01"},
]}};
const scanned = [];
t4.scanIndicator = (raw) => scanned.push(raw);
"""


class TestT4OfflineMainScanIndicator(FrappeTestCase):
	"""SCR-08: offline, mã lô chỉ thị quét vào ô chính khi đang mở bộ cần chỉ thị → kiểm như ô lô riêng."""

	def _run(self, code):
		return run_js(
			self,
			["public/js/tc_outbox.js", T4],
			[["tcScanId", "tcLocalDay"], ["T4Packing"]],
			FAKE_STATION
			+ """
			const t4 = new T4Packing(makeStation());
			t4.show = () => {};
			t4.reject = (error) => { t4.rejected = error.code; };
			t4.station.offlineData = {sets: [{set_id: "SET-1", context: {}}], ci_batches: [
				{batch: "LOT-A", method: "Steam", ci_class: "5", expiry: "2099-01-01"}]};
			"""
			+ code,
		)

	def test_lot_scanned_in_main_box_fills_indicator_when_set_open(self):
		out = self._run(
			"""t4.ctx = {set: {set_id: "SET-1", method: "Steam"}, ci: {required: true, classes: ["5", "6"]}};
			t4.offlineScan("LOT-A");
			emit({ci: t4.ci && t4.ci.batch, rejected: t4.rejected || null});"""
		)
		self.assertEqual(out, {"ci": "LOT-A", "rejected": None})

	def test_unknown_code_without_open_set_is_still_rejected(self):
		out = self._run("""t4.offlineScan("LOT-A"); emit({ci: t4.ci, rejected: t4.rejected});""")
		self.assertEqual(out, {"ci": None, "rejected": "OFFLINE_SET_UNKNOWN"})

	def test_set_needing_no_indicator_does_not_take_lots(self):
		out = self._run(
			"""t4.ctx = {set: {set_id: "SET-1", method: "Steam"}, ci: {required: false, classes: []}};
			t4.offlineScan("LOT-A");
			emit({ci: t4.ci, rejected: t4.rejected});"""
		)
		self.assertEqual(out, {"ci": None, "rejected": "OFFLINE_SET_UNKNOWN"})


class TestT4IndicatorLotPick(FrappeTestCase):
	"""A-120: chọn tay lô chỉ thị phù hợp với bộ ở T4."""

	def test_lots_are_buttons_and_a_tap_scans_that_lot(self):
		out = run_js(
			self,
			[T4],
			[["T4Packing"]],
			FAKE_STATION
			+ T4_CI
			+ """
			const html = t4.ciHtml();
			t4.onAction("ci-pick", {dataset: {batch: "LOT-A"}});
			emit({html, scanned});
			""",
		)
		self.assertEqual(out["html"].count('data-action="ci-pick"'), 2)
		self.assertIn('data-batch="LOT-A"', out["html"])
		self.assertIn("Que CI 5", out["html"])
		self.assertNotIn("LOT-<B>", out["html"])  # tên lô được escape
		self.assertIn('id="tc-ci-input"', out["html"])  # ô quét vẫn còn
		self.assertEqual(out["scanned"], ["LOT-A"])

	def test_no_usable_lot_warns_and_lots_hide_once_chosen(self):
		out = run_js(
			self,
			[T4],
			[["T4Packing"]],
			FAKE_STATION
			+ T4_CI
			+ """
			t4.ctx.ci.lots = [];
			const empty = t4.ciHtml();
			t4.ctx.ci.lots = [{batch: "LOT-A", item: "CI5", ci_class: "5", expiry_date: "2026-12-01"}];
			t4.ci = {batch: "LOT-A", ci_class: "5", expiry_date: "2026-12-01"};
			emit({empty, chosen: t4.ciHtml()});
			""",
		)
		self.assertIn("tc-alert-warn", out["empty"])
		self.assertIn("No usable indicator lot", out["empty"])
		self.assertNotIn("ci-pick", out["chosen"])

	def test_lot_of_the_set_default_indicator_is_marked_but_not_picked(self):
		"""A-122: lô của chỉ thị mặc định ghi "mặc định của bộ"; màn không tự chọn lô."""
		out = run_js(
			self,
			[T4],
			[["T4Packing"]],
			FAKE_STATION
			+ T4_CI
			+ """
			t4.ctx.ci.default_item = "CI6";
			t4.ctx.ci.lots[1].is_default = true;
			t4.ctx.ci.lots[0].is_default = false;
			const html = t4.ciHtml();
			emit({html, ci: t4.ci || null, scanned});
			""",
		)
		self.assertEqual(out["html"].count("default for this set"), 1)
		self.assertLess(out["html"].index("Que CI 6"), out["html"].index("default for this set"))
		self.assertIsNone(out["ci"])
		self.assertEqual(out["scanned"], [])


T4_PACK = """
const t4 = new T4Packing(makeStation());
const types = [
	{item: "PK-TUI", item_name: "Túi ép", shelf_life_days: 180, material: "Sealed Pouch", is_default: true,
		expected_expiry: "2027-05-04", pouch_size: "100 \u00d7 250"},
	{item: "PK-GIAY", item_name: "Giấy crepe", shelf_life_days: 30, material: "Paper Wrap", is_default: false,
		wrap_layers: "Double Layer"},
	{item: "PK-HOP", item_name: "Hộp hấp", shelf_life_days: 30, material: "Rigid Container", is_default: false,
		expected_expiry: "2026-12-05"},
	{item: "PK-LA", item_name: "Lá <nhôm>", shelf_life_days: 7, material: "", is_default: false},
	{item: "PK-VKD", item_name: "Vải không dệt", shelf_life_days: 30, material: "Wrap", is_default: false},
];
t4.ctx = {pack_types: types};
t4.refresh = () => {};
"""


class TestT4PackMaterialDropdown(FrappeTestCase):
	"""A-122: loại gói ở T4 là droplist nhóm theo vật liệu, chọn sẵn loại gói mặc định của bộ."""

	def test_dropdown_groups_by_material_and_selects_the_set_default(self):
		out = run_js(
			self,
			[T4],
			[["T4Packing"]],
			FAKE_STATION
			+ T4_PACK
			+ """
			t4.packType = t4.defaultPackType(types);
			emit({chosen: t4.packType, html: t4.packHtml()});
			""",
		)
		html = out["html"]
		self.assertEqual(out["chosen"], "PK-TUI")
		self.assertIn('<select id="tc-t4-pack"', html)
		self.assertNotIn('data-action="pack-type"', html)  # không còn hàng chip
		order = [
			html.index(f'label="{label}"')
			for label in ("Rigid Container", "Sealed Pouch", "Wrap", "Paper Wrap", "Unclassified")
		]
		self.assertEqual(order, sorted(order))
		# A-155: dòng túi ép ghi kích thước, dòng giấy bọc ghi số lớp
		self.assertIn("Túi ép · 100 \u00d7 250 mm · 180 days", html)
		self.assertIn("Giấy crepe · Double Layer · 30 days", html)
		self.assertIn('value="PK-TUI" selected', html)
		self.assertEqual(html.count(" selected"), 1)
		self.assertIn("default for this set", html)
		self.assertNotIn("Lá <nhôm>", html)  # tên được escape
		self.assertIn("2027-05-04".split("-")[0], html)  # hạn dùng dự kiến của loại đang chọn

	def test_choosing_another_pack_type_changes_it_and_unknown_is_ignored(self):
		out = run_js(
			self,
			[T4],
			[["T4Packing"]],
			FAKE_STATION
			+ T4_PACK
			+ """
			t4.packType = "PK-TUI";
			t4.onChange({matches: (sel) => sel === "#tc-t4-pack", value: "PK-VKD"});
			const changed = t4.packType;
			t4.onChange({matches: (sel) => sel === "#tc-t4-pack", value: "KHONG-CO"});
			emit({changed, after: t4.packType});
			""",
		)
		self.assertEqual(out["changed"], "PK-VKD")
		self.assertEqual(out["after"], "PK-VKD")

	def test_default_falls_back_to_first_row(self):
		out = run_js(
			self,
			[T4],
			[["T4Packing"]],
			FAKE_STATION
			+ T4_PACK
			+ """
			const none = types.map((row) => ({...row, is_default: false}));
			emit({first: t4.defaultPackType(none), empty: t4.defaultPackType([])});
			""",
		)
		self.assertEqual(out["first"], "PK-TUI")
		self.assertIsNone(out["empty"])


PICKER_SHELL = """
globalThis.esc = (value) => String(value == null ? "" : value).replace(/</g, "&lt;");
globalThis.clientTs = () => "2026-11-05T09:00:00+07:00";
globalThis.uuid4 = () => "u";
const calls = [];
let packOpen = true;
const shell = {
	activeTab: "storage", station: "TR-6", screen: {pickLocation: () => packOpen},
	isOffline: () => false, pickDepartment: () => null,
	rpc: async (method, args) => {
		calls.push([method, args]);
		return {items: [{id: "KE-0001", raw: "KE-0001", label: "KE-0001 - A-1-1-1"}], total: 1};
	},
};
const picker = new TcPicker(shell);
picker.render = () => {};
picker.isOpen = true;
"""


class TestPickerShelves(FrappeTestCase):
	"""A-120: màn Lưu kho đang mở gói thì panel Chọn tay có loại Kệ."""

	def test_open_pack_at_storage_lists_shelves_first(self):
		out = run_js(
			self,
			["public/js/station_picker.js"],
			[["TcPicker"]],
			PICKER_SHELL
			+ """
			picker.kind = picker.defaultKind();
			await picker.load(true);
			const tabs = picker.kindHtml();
			packOpen = false;
			emit({kind: calls[0][1] && picker.kind, calls, tabs, without: picker.defaultKind(), noTabs: picker.kindHtml()});
			""",
		)
		self.assertEqual(out["calls"][0][0], "tracecore.v1.lookup.locations")
		self.assertEqual(out["calls"][0][1]["screen"], "storage")
		self.assertIn('data-kind="location"', out["tabs"])
		self.assertIn('data-kind="set"', out["tabs"])
		self.assertIn("Shelves", out["tabs"])
		self.assertEqual(out["without"], "set")
		self.assertEqual(out["noTabs"], "")

	def test_shelf_list_sends_open_pack_and_marks_suggested_and_empty(self):
		"""A-123: gửi Cycle ID gói đang mở; kệ Đề xuất / Trống có nhãn chữ, không chỉ màu."""
		out = run_js(
			self,
			["public/js/station_picker.js"],
			[["TcPicker"]],
			PICKER_SHELL
			+ """
			shell.screen.openPack = () => "CY-1";
			picker.kind = picker.defaultKind();
			await picker.load(true);
			picker.reason = "Scanner broken";
			picker.items = [
				{id: "KE-1", raw: "KE-1", label: "A", hint: "suggested", same: 2},
				{id: "KE-2", raw: "KE-2", label: "B", hint: "empty"},
				{id: "KE-3", raw: "KE-3", label: "C", hint: null},
			];
			emit({args: calls[0][1], html: picker.listHtml()});
			""",
		)
		self.assertEqual(out["args"]["pack"], "CY-1")
		self.assertEqual(out["html"].count("tc-pick-hint"), 2)
		self.assertIn("Suggested", out["html"])
		self.assertIn("Empty", out["html"])


T1_ITEM = """
const t1 = new T1Receiving(makeStation());
const item = {set_id: "S1", set_name: "Bo", lines: [
	{instrument: "A", instrument_name: "Kep", qty: 2, actual_qty: 2, confirmed: 0, position: 1},
	{instrument: "B", instrument_name: "Keo", qty: 1, actual_qty: 1, confirmed: 0, position: 2},
]};
t1.receipt = {receipt: "PT-1", items: []};
t1.currentId = "S1";
t1.current = () => item;
t1.refresh = () => {};
t1.show = () => {};
"""


class TestT1CountTable(FrappeTestCase):
	def test_table_has_four_columns_and_prefilled_input_without_ticks(self):
		out = run_js(self, [T1], [["T1Receiving"]], FAKE_STATION + T1_ITEM + "emit(t1.linesHtml(item));")
		self.assertEqual(out.count("<th "), 4)
		self.assertNotIn("tc-check", out)
		self.assertRegex(out, r'class="tc-t1-actual"[^>]*value="2"')
		self.assertIn('data-line="1"', out)

	def test_confirm_sends_actual_quantity_per_line(self):
		out = run_js(
			self,
			[T1],
			[["T1Receiving"]],
			FAKE_STATION
			+ T1_ITEM
			+ """
			let sent = null;
			t1.request = (name, args) => { sent = args; };
			const box = element();
			box.id = "x";
			box.dataset.line = "0";
			box.value = "1";
			box.closest = () => null;
			box.matches = (selector) => selector === ".tc-t1-actual";
			t1.onInput({target: box});
			t1.notes.S1 = "Thieu";
			t1.confirmSet();
			emit(sent.lines);
			""",
		)
		self.assertEqual(out[0]["actual_qty"], 1)
		self.assertEqual(out[0]["confirmed"], 0)
		self.assertEqual(out[1]["actual_qty"], 1)

	def test_differing_quantity_offers_confirm_anyway(self):
		out = run_js(
			self,
			[ERR, T1],
			[[], ["T1Receiving"]],
			FAKE_STATION
			+ T1_ITEM
			+ """
			item.lines[0].actual_qty = 1;
			t1.confirmSet();
			emit(t1.noticeHtml());
			""",
		)
		self.assertIn('data-action="confirm-anyway"', out)

	def test_blank_quantity_blocks_inline(self):
		out = run_js(
			self,
			[T1],
			[["T1Receiving"]],
			FAKE_STATION
			+ T1_ITEM
			+ """
			let called = false;
			t1.request = () => { called = true; };
			item.lines[0].actual_qty = null;
			t1.confirmSet();
			emit({called, variant: t1.notice && t1.notice.variant});
			""",
		)
		self.assertEqual(out, {"called": False, "variant": "error"})


class TestT1ScanLabel(FrappeTestCase):
	def test_visible_label_follows_the_step(self):
		out = run_js(
			self,
			[T1],
			[["T1Receiving"]],
			FAKE_STATION
			+ """
			const station = makeStation();
			const label = element();
			station.input.labels = [label];
			const t1 = new T1Receiving(station);
			const first = [label.textContent, station.input.attrs["aria-label"], station.input.placeholder];
			t1.receipt = {receipt: "PT-1", items: []};
			t1.updatePlaceholder();
			emit({first, second: [label.textContent, station.input.attrs["aria-label"], station.input.placeholder]});
			""",
		)
		self.assertEqual(len(set(out["first"])), 1)
		self.assertEqual(len(set(out["second"])), 1)
		self.assertIn("employee card", out["first"][0])
		self.assertIn("Set ID", out["second"][0])


T6 = "public/js/station_t6.js"
T7 = "public/js/station_t7.js"
T8 = "public/js/station_t8.js"
PACK_TRACE = "reprocessing/report/pack_trace/pack_trace.js"
LAUNCHER = "ui/page/tracecore/tracecore.js"
STATION = "ui/page/station/station.js"
DAILY = "public/js/station_daily_test.js"
MACHINE = {"name": "TB-1", "equipment_name": "May", "required": ["bowie_dick"], "missing": [], "runs": {}}


DT_LOT_MACHINE = """
const machine = {
	name: "TB-0010", required: ["plasma_daily"], optional: [], missing: ["plasma_daily"],
	run_tests: ["plasma_daily"], runs: {plasma_daily: "Ended"}, run_lots: {plasma_daily: "L-FAR"},
	test_programs: {plasma_daily: {program: "P", program_name: "Test plasma", consumables: [
		{item: "LBL", item_name: "Nhan", role: "Label", lots: []},
		{item: "PK", item_name: "Goi thu", role: "Test Pack", lots: [
			{batch: "L-NEAR", expiry_date: "2026-11-15"}, {batch: "L-<FAR>", expiry_date: "2027-02-01"},
			{batch: "L-FAR", expiry_date: "2027-03-01"},
		]},
	]}},
};
const screen = Object.create(DailyTestScreen.prototype);
screen.station = makeStation();
screen.input = screen.station.input;
screen.reset();
screen.list = [machine];
screen.selected = "TB-0010";
screen.form.test_type = "plasma_daily";
screen.show = () => {};
const field = (name) => `<input data-dt-field="${name}">`;
"""


class TestDailyTestLotPick(FrappeTestCase):
	"""A-130: lô gói thử gợi ý theo chương trình thành nút, chọn sẵn lô của lần chạy, chọn tay, quét nhãn lô."""

	def run_dt(self, script):
		return run_js(self, [DAILY], [["DailyTestScreen"]], FAKE_STATION + DT_LOT_MACHINE + script)

	def test_result_form_lists_test_pack_lots_as_buttons_and_preselects_the_run_lot(self):
		out = self.run_dt("emit({html: screen.runHtml(machine, field), lot: screen.chosenLot(machine)});")
		html = out["html"]
		self.assertEqual(out["lot"], "L-FAR")  # lô đã dùng lúc Bắt đầu test
		self.assertEqual(html.count('data-action="dt-lot"'), 3)
		self.assertIn('data-batch="L-FAR" aria-pressed="true"', html)
		self.assertNotIn("L-<FAR>", html)  # số lô được escape
		self.assertIn("01/03/2027", html)  # hạn dùng dd/mm/yyyy
		self.assertNotIn('data-dt-field="lot_expiry"', html)  # hạn lấy theo lô, bỏ ô Hạn lô
		self.assertNotIn('data-dt-field="lot"', html)

	def test_tap_a_lot_or_scan_its_label_changes_the_lot(self):
		out = self.run_dt(
			"""
			screen.onAction("dt-lot", {dataset: {batch: "L-NEAR"}});
			const tapped = screen.chosenLot(machine);
			screen.scan("  L-SCANNED\\r\\n");
			const scanned = screen.chosenLot(machine);
			screen.scan("TB-0010");
			emit({tapped, scanned, selected: screen.selected, after: screen.chosenLot(machine)});
			"""
		)
		self.assertEqual(out["tapped"], "L-NEAR")
		self.assertEqual(out["scanned"], "L-SCANNED")
		self.assertEqual(out["selected"], "TB-0010")  # mã máy vẫn là chọn máy

	def test_without_a_test_pack_the_old_lot_fields_stay(self):
		out = self.run_dt(
			"""
			machine.test_programs = {};
			emit({html: screen.runHtml(machine, field), lot: screen.chosenLot(machine)});
			"""
		)
		self.assertIn('data-dt-field="lot"', out["html"])
		self.assertIn('data-dt-field="lot_expiry"', out["html"])
		self.assertNotIn('data-action="dt-lot"', out["html"])


class TestDailyTestNeedsTestType(FrappeTestCase):
	"""06/11/2026: ghi xong test của máy 2 loại test, chưa chọn Bowie-Dick hay rò rỉ mà vẫn hiện form kết quả."""

	def test_no_result_fields_until_a_test_is_chosen(self):
		out = run_js(
			self,
			[DAILY],
			[["DailyTestScreen"]],
			FAKE_STATION
			+ DT_LOT_MACHINE
			+ """
			const two = {name: "TB-0010", required: ["bowie_dick", "leak"], optional: [], missing: ["leak"],
				run_tests: [], runs: {}};
			screen.form.test_type = "";
			const none = screen.runHtml(two, field);
			screen.form.test_type = "leak";
			emit({none, chosen: screen.runHtml(two, field)});
			""",
		)
		for marker in (
			'data-action="dt-result"',
			'data-action="dt-record"',
			'data-dt-field="note"',
			"tc-dt-photo",
		):
			self.assertNotIn(marker, out["none"])
			self.assertIn(marker, out["chosen"])
		self.assertIn("Choose the test above", out["none"])


class TestDailyTestMissingItem(FrappeTestCase):
	"""06/11/2026: đang ghi test máy TB-0010, chỉ thiếu Đạt/Không đạt mà lỗi bảo "Chọn máy, loại kiểm tra và kết quả"."""

	def test_record_names_only_the_missing_item(self):
		out = run_js(
			self,
			[DAILY],
			[["DailyTestScreen"]],
			FAKE_STATION
			+ DT_LOT_MACHINE
			+ """
			const sent = [];
			screen.request = (method) => sent.push(method);
			const reason = () => (screen.recordTest(), screen.notice.reason);
			screen.form.result = "";
			const result = reason();
			screen.form.test_type = "";
			const test = reason();
			screen.selected = null;
			const noMachine = reason();
			emit({result, test, machine: noMachine, sent});
			""",
		)
		self.assertEqual(out["sent"], [])
		self.assertIn("TB-0010", out["result"])
		self.assertIn("Pass or Fail", out["result"])
		self.assertNotIn("machine", out["result"].lower().replace("machine tb-0010", ""))
		self.assertEqual(out["test"], "Choose the test above to record its result.")
		self.assertEqual(out["machine"], "Choose the machine from the list.")


class TestDailyTestList(FrappeTestCase):
	def html(self, row):
		import json

		return run_js(
			self,
			[DAILY],
			[["DailyTestScreen"]],
			FAKE_STATION
			+ f"""
			const screen = Object.create(DailyTestScreen.prototype);
			screen.list = [{json.dumps(row)}];
			screen.statusBadge = () => "";
			emit(screen.listHtml());
			""",
		)

	def test_result_is_a_coloured_badge_with_text_not_a_tag(self):
		passed = self.html(MACHINE)
		self.assertRegex(passed, r"tc-badge tc-badge-g[^>]*>[^<]*(<[^>]+>[^<]*</[^>]+> )?[^<]*Pass")
		self.assertNotIn('class="tc-tag"', passed)
		failed = self.html({**MACHINE, "missing": ["bowie_dick"]})
		self.assertRegex(failed, r"tc-badge tc-badge-r")

	def test_unlock_shows_person_reason_and_end(self):
		out = self.html(
			{
				**MACHINE,
				"unlocked": 1,
				"unlocked_by_name": "Giam Sat",
				"unlock_reason": "Ca khan",
				"unlock_until": "2026-11-01 15:30:00",
			}
		)
		self.assertIn("Giam Sat", out)
		self.assertIn("Ca khan", out)
		self.assertIn("01/11/2026 15:30", out)


class TestT6Overview(FrappeTestCase):
	def overview(self, pending):
		import json

		data = {
			"by_set_type": [],
			"by_location": [],
			"expiring": [],
			"return_list": [],
			"pending": pending,
		}
		return run_js(
			self,
			[T6],
			[["T6Storage"]],
			FAKE_STATION
			+ f"""
			const t6 = Object.create(T6Storage.prototype);
			t6.overview = {json.dumps(data)};
			emit(t6.overviewHtml());
			""",
		)

	def test_empty_location_table_says_so(self):
		out = self.overview({"items": [], "total": 0})
		self.assertIn("No pack in storage yet.", out)
		self.assertNotIn("<th", out)

	def test_pending_queue_is_listed(self):
		out = self.overview({"items": [{"id": "CY-1", "name": "Bo", "department_name": "Khoa"}], "total": 1})
		self.assertIn("Packs waiting for storage (1)", out)
		self.assertIn("CY-1", out)

	def test_prompt_does_not_say_cycle_id(self):
		out = self.overview({"items": [], "total": 0})
		self.assertNotIn("Cycle ID", out)


class TestT7Departments(FrappeTestCase):
	def test_shortage_is_listed_and_picks_the_department(self):
		out = run_js(
			self,
			[T7],
			[["T7Issue"]],
			FAKE_STATION
			+ """
			const t7 = Object.create(T7Issue.prototype);
			t7.departments = [
				{name: "K1", department_name: "Khoa 1", shortage: [{set_type: "A", set_name: "Bo A", suggest: 2, available: 1}]},
				{name: "K2", department_name: "Khoa 2", shortage: []},
			];
			t7.button = (action, label, kind, extra) => `<button data-action="${action}"${extra}>${label}</button>`;
			emit(t7.departmentsHtml());
			""",
		)
		self.assertIn("Par shortage by department", out)
		self.assertIn("Bo A", out)
		self.assertEqual(out.count('data-dept="K1"'), 1)
		self.assertEqual(out.count('data-dept="K2"'), 1)


class TestT8Idle(FrappeTestCase):
	def idle(self, overview):
		import json

		return run_js(
			self,
			[T8],
			[["T8Usage"]],
			FAKE_STATION
			+ f"""
			const t8 = Object.create(T8Usage.prototype);
			t8.waiting = [];
			t8.station = {{session: {{department_name: "Khoa Noi"}}}};
			t8.overview = {json.dumps(overview)};
			emit(t8.idleHtml());
			""",
		)

	def test_shows_department_packs_expiry_and_waiting_return(self):
		out = self.idle(
			{
				"at_department": [
					{
						"cycle_id": "CY-1",
						"set_name": "Bo A",
						"expiry": "2026-11-04",
						"days_left": 3,
						"expiring": True,
					},
				],
				"waiting_return": [
					{"cycle_id": "CY-2", "set_name": "Bo B", "used_at": "2026-11-01 08:00:00"}
				],
			}
		)
		self.assertIn("Khoa Noi", out)
		self.assertIn("Packs at the department (1)", out)
		self.assertIn("04/11/2026", out)
		self.assertIn("Expiring soon", out)
		self.assertIn("Used, waiting to return (1)", out)
		self.assertIn("CY-2", out)
		self.assertIn("Scan the code on the pack.", out)
		self.assertNotIn("Cycle ID", out)

	def test_empty_lists_say_so(self):
		out = self.idle({"at_department": [], "waiting_return": []})
		self.assertIn("No pack is at the department.", out)
		self.assertIn("No used pack is waiting to return.", out)


class TestPackTracePhoto(FrappeTestCase):
	def cell(self, value):
		import json

		return run_js(
			self,
			[PACK_TRACE],
			[["tcIndicatorPhotoCell"]],
			f"emit(tcIndicatorPhotoCell({json.dumps(value)}));",
		)

	def test_photo_opens_as_an_image_link(self):
		out = self.cell("/private/files/chi-thi.jpg")
		self.assertIn('href="/private/files/chi-thi.jpg"', out)
		self.assertIn("<img", out)

	def test_other_urls_and_blank_show_nothing_clickable(self):
		self.assertEqual(self.cell(None), "")
		self.assertNotIn("href", self.cell("javascript:alert(1)"))
		self.assertNotIn("href", self.cell("https://evil.example/x.jpg"))


class TestDocumentTitles(FrappeTestCase):
	def title(self, station):
		import json

		return run_js(
			self,
			[STATION],
			[["tcStationTitle"]],
			f"emit(tcStationTitle({json.dumps(station)}));",
		)

	def test_station_title_has_number_name_and_app(self):
		self.assertEqual(self.title({"label": "Tiếp nhận", "station_no": 1}), "T1 Tiếp nhận \u2013 TraceCore")

	def test_station_title_does_not_repeat_the_number(self):
		self.assertEqual(
			self.title({"label": "T4 Đóng gói", "station_no": 4}), "T4 Đóng gói \u2013 TraceCore"
		)

	def test_station_without_number(self):
		self.assertEqual(self.title({"label": "Giặt", "station_no": 0}), "Giặt \u2013 TraceCore")


class TestOverviewOpensDashboard(FrappeTestCase):
	def test_overview_routes_to_the_dashboard_without_figures_on_the_launcher(self):
		with open(
			frappe.get_app_path("tracecore", "ui", "page", "tracecore", "tracecore.js"), encoding="utf-8"
		) as handle:
			source = handle.read()
		self.assertIn('if (module.key === OVERVIEW) return frappe.set_route("tc-dashboard");', source)
		self.assertNotIn("dashboard.summary", source)
		self.assertNotIn("tcOverviewTiles", source)
		self.assertIn("module.key !== OVERVIEW", source)
		self.assertIn("module.key !== STATIONS.key;", source)


class TestT1Today(FrappeTestCase):
	def test_today_block_shows_only_names_with_code_as_tooltip(self):
		out = run_js(
			self,
			[T1],
			[["T1Receiving"]],
			FAKE_STATION
			+ """
			const t1 = new T1Receiving(makeStation());
			t1.today = {total_receipts: 1, total_sets: 1, receipts: [{
				receipt: "PT-1", received_at: "2026-11-01 08:00", department: "K", department_name: "Khoa",
				deliverer: "HR-EMP-00001", deliverer_name: "Nguoi Giao",
				receiver: "HR-EMP-00020", receiver_name: "Nhan Vien 20",
				set_count: 1, flagged_count: 0,
			}]};
			emit(t1.todayHtml());
			""",
		)
		self.assertIn("Nhan Vien 20", out)
		self.assertNotIn("HR-EMP-00020 ·", out)
		self.assertNotIn(">HR-EMP-00020", out)
		self.assertIn('title="HR-EMP-00020"', out)


T5_DONE = """
const station = makeStation();
const t5 = new T5Load(station);
t5.done = {load: "ME-261101-02", packs: ["CY-1"], pack_rows: [], rejected: [], qr_png_b64: "QQ==",
	machine: {name: "M1", equipment_name: "May 1"}, program_name: "P1", at: "2026-11-01T08:00:00+07:00",
	print: {print_job: "PJ-1", status: "Queued", printer: "PRN-001", zpl: "^XA^XZ", warning: null}};
const screen = t5;
"""
T2_DONE = """
const station = makeStation();
const t2 = new T2Wash(station);
t2.done = {batch: "LR-261101-07", sets: ["S1"], rejected: [], chemicals: [], qr_png_b64: "QQ==",
	machine: {name: "M1", equipment_name: "May 1"}, program_name: "P1", at: "2026-11-01T08:00:00+07:00",
	print: {print_job: "PJ-1", status: "Queued", printer: "PRN-001", zpl: "^XA^XZ", warning: null}};
const screen = t2;
"""
T4_DONE = """
const station = makeStation();
const t4 = new T4Packing(station);
t4.done = {pack: {cycle_id: "CY-261101-0001", set_id: "S1", set_name: "Bo", method: "Steam", expiry: "2027-01-01",
		packed_at: "2026-11-01 08:00:00", packer: "A", ci_batch: "L", bom_version: 1, pack_type: "T",
		shelf_life_days_applied: 30},
	hri: "H", datamatrix_png_b64: "QQ==",
	print: {print_job: "PJ-1", status: "Queued", printer: "PRN-001", zpl: "^XA^XZ", warning: null}};
const screen = t4;
"""
PDF_STUBS = """
station.station = "TR-X";
screen.show = () => {};
const reads = [];
let answer = {ok: true, pdf_b64: "JVBERg==", filename: "X.pdf", print_job: "PJ-1"};
station.rpcRead = async (method, args) => {
	reads.push([method, args]);
	if (answer instanceof Error) throw answer;
	return answer;
};
station.failureCause = (error, result) => (result && result.error ? result.error.reason : "net down");
const saved = [];
let printDialog = true;
window.tcPrintPdf = async (b64, name) => { saved.push([b64, name]); return {dialog: printDialog}; };
const agent = [];
window.fetch = async (url) => { agent.push(url); return {ok: true}; };
fetch = window.fetch;
const WAITING = {print_job: "PJ-1", status: "Waiting", printer: null, zpl: null,
	warning: {code: "NO_PRINTER_AT_STATION", title: "t", reason: "No printer r", action: "a"}};
"""
SCREENS = (
	(
		"t5",
		T5,
		"T5Load",
		T5_DONE,
		"tracecore.v1.load.label_pdf",
		{"load": "ME-261101-02", "station": "TR-X"},
	),
	(
		"t2",
		T2,
		"T2Wash",
		T2_DONE,
		"tracecore.v1.wash.label_pdf",
		{"batch": "LR-261101-07", "station": "TR-X"},
	),
	(
		"t4",
		T4,
		"T4Packing",
		T4_DONE,
		"tracecore.v1.pack.label_pdf",
		{"cycle_id": "CY-261101-0001", "station": "TR-X"},
	),
)


TICKS = "for (let tick = 0; tick < 20; tick += 1) await Promise.resolve();"


class TestLabelPrintsToPdf(FrappeTestCase):
	"""A-107, A-114: T2, T5, T4 không tự in; bấm In nhãn mới lấy PDF và mở hộp thoại In, không gọi Station Agent."""

	def run_screen(self, screen, body):
		name, path, cls, done = screen[:4]
		return run_js(self, [ERR, path], [[], [cls]], FAKE_STATION + done + PDF_STUBS + body)

	def click(self, screen):
		return f'screen.onAction("{screen[0]}-label-pdf", element()); {TICKS}'

	def test_label_is_not_saved_until_the_button_is_clicked(self):
		for screen in SCREENS:
			with self.subTest(screen=screen[0]):
				out = self.run_screen(
					screen,
					f"""
					await screen.handlePrint(screen.done.print);
					const before = {{reads: reads.length, saved: saved.length, note: screen.printNoteHtml()}};
					{self.click(screen)}
					emit({{before, reads, saved, agent, note: screen.printNoteHtml()}});
					""",
				)
				self.assertEqual((out["before"]["reads"], out["before"]["saved"]), (0, 0))
				self.assertIn(f'data-action="{screen[0]}-label-pdf"', out["before"]["note"])
				self.assertIn("tc-btn-primary", out["before"]["note"])
				self.assertIn("Print label", out["before"]["note"])
				[[method, args]] = out["reads"]
				self.assertEqual(method, screen[4])
				self.assertEqual({key: args[key] for key in screen[5]}, screen[5])
				self.assertEqual(out["saved"], [["JVBERg==", "X.pdf"]])
				self.assertEqual(out["agent"], [])
				self.assertIn("tc-alert-ok", out["note"])
				self.assertIn("Label sent to the print dialog: X.pdf", out["note"])
				self.assertIn("Reprint", out["note"])
				self.assertNotIn("Print label", out["note"])

	def test_dialog_that_does_not_open_warns_that_the_file_was_saved(self):
		# A-114: không mở được hộp thoại In thì tcPrintPdf đã lưu file; báo rõ để người dùng tự mở in
		for screen in SCREENS:
			with self.subTest(screen=screen[0]):
				out = self.run_screen(
					screen,
					f"""
					printDialog = false;
					await screen.handlePrint(screen.done.print);
					{self.click(screen)}
					emit({{note: screen.printNoteHtml()}});
					""",
				)
				self.assertIn("tc-alert-warn", out["note"])
				self.assertIn("saved as PDF file X.pdf", out["note"])
				self.assertIn("Reprint", out["note"])

	def test_plain_reprint_at_t2_and_t5_saves_again(self):
		for screen in SCREENS[:2]:
			with self.subTest(screen=screen[0]):
				out = self.run_screen(
					screen,
					f"""
					await screen.handlePrint(screen.done.print);
					{self.click(screen)}
					{self.click(screen)}
					emit({{saved, note: screen.printNoteHtml()}});
					""",
				)
				self.assertEqual(len(out["saved"]), 2)
				self.assertIn('-label-pdf"', out["note"])

	def test_t4_reprint_asks_the_reason_then_saves(self):
		out = self.run_screen(
			SCREENS[2],
			f"""
			await screen.handlePrint(screen.done.print);
			{self.click(SCREENS[2])}
			let dialog = null;
			const calls = [];
			screen.openDialog = (d) => {{ dialog = d; }};
			screen.request = (method, args, ok) => {{ calls.push([method, args.reason]); return ok({{print: {{status: "Queued", print_job: "PJ-9"}}}}); }};
			const note = screen.printNoteHtml();
			screen.onAction("reprint", element());
			const beforeReason = saved.length;
			dialog.onSubmit({{reason: "Nhãn rách"}});
			{TICKS}
			emit({{note, calls, beforeReason, saved}});
			""",
		)
		self.assertIn('data-action="reprint"', out["note"])
		self.assertEqual(out["beforeReason"], 1)
		self.assertEqual(out["calls"], [["tracecore.v1.pack.reprint_label", "Nhãn rách"]])
		self.assertEqual(len(out["saved"]), 2)

	def test_failure_warns_inline_keeps_the_code_and_the_button_stays(self):
		for screen in SCREENS:
			with self.subTest(screen=screen[0]):
				out = self.run_screen(
					screen,
					f"""
					answer = {{ok: false, error: {{code: "LABEL_PDF_FAILED", reason: "no tool"}}}};
					await screen.handlePrint(screen.done.print);
					{self.click(screen)}
					const failed = screen.printNoteHtml();
					const savedBefore = saved.length;
					answer = {{ok: true, pdf_b64: "JVBERg==", filename: "X.pdf", print_job: "PJ-1"}};
					{self.click(screen)}
					emit({{failed, savedBefore, saved, note: screen.printNoteHtml(), reads: reads.length}});
					""",
				)
				self.assertIn("tc-alert-warn", out["failed"])
				self.assertIn("no tool", out["failed"])
				self.assertIn(f'data-action="{screen[0]}-label-pdf"', out["failed"])
				self.assertIn("Print label", out["failed"])
				self.assertEqual(out["savedBefore"], 0)
				self.assertEqual(len(out["saved"]), 1)
				self.assertIn("tc-alert-ok", out["note"])
				self.assertEqual(out["reads"], 2)

	def test_network_error_is_a_warning_not_an_exception(self):
		for screen in SCREENS:
			out = self.run_screen(
				screen,
				f"""
				answer = new Error("boom");
				await screen.handlePrint(screen.done.print);
				{self.click(screen)}
				emit({{note: screen.printNoteHtml(), saved}});
				""",
			)
			self.assertIn("net down", out["note"])
			self.assertEqual(out["saved"], [])

	def test_ended_session_during_the_request_changes_nothing(self):
		for screen in SCREENS:
			out = self.run_screen(
				screen,
				f"""
				answer = Object.assign(new Error("ended"), {{sessionEnded: true}});
				await screen.handlePrint(screen.done.print);
				{self.click(screen)}
				emit({{saved}});
				""",
			)
			self.assertEqual(out["saved"], [])

	def test_old_waiting_label_means_no_request_no_file_and_the_warning(self):
		# dữ liệu trước A-114: job `Waiting` không có nút In; job mới luôn `Queued`
		for screen in SCREENS:
			out = self.run_screen(
				screen,
				"""
				screen.done.print = WAITING;
				await screen.handlePrint(WAITING);
				emit({reads, saved, agent, note: screen.printNoteHtml()});
				""",
			)
			self.assertEqual((out["reads"], out["saved"], out["agent"]), ([], [], []))
			self.assertIn("No printer r", out["note"])
			self.assertNotIn("label-pdf", out["note"])

	def test_cards_have_no_label_pdf_button_and_only_the_code(self):
		for screen in SCREENS[:2]:
			with self.subTest(screen=screen[0]):
				out = self.run_screen(screen, "screen.printNoteHtml = () => ''; emit(screen.doneHtml());")
				self.assertNotIn("Save label PDF", out)
				self.assertNotIn("tc-code-row", out)
				self.assertNotIn("label-pdf", out)
				self.assertIn('class="tc-cycle"', out)

	def test_button_helper_and_agent_code_are_gone(self):
		for path in (T2, T5, T4, "public/js/tc_outbox.js", ERR):
			with open(frappe.get_app_path("tracecore", *path.split("/")), encoding="utf-8") as handle:
				source = handle.read()
			for gone in ("tcCodeWithPdfHtml", "sendToAgent", "8765", "AGENT_URL"):
				self.assertNotIn(gone, source, msg=f"{path}: {gone}")

	def test_t4_roll_release_waits_for_the_button_then_makes_one_merged_pdf_call(self):
		out = self.run_screen(
			SCREENS[2],
			f"""
			answer = {{ok: true, pdf_b64: "JVBERg==", filename: "labels.pdf",
				print_jobs: ["PJ-1", "PJ-2"], skipped: []}};
			await t4.onRoll({{printer: "P", method: "Steam", label_type: "L",
				released_jobs: [{{print_job: "PJ-1", zpl: "z", printer: "P"}}, {{print_job: "PJ-2", zpl: "z", printer: "P"}}],
				failed_jobs: []}}, "CN-00001");
			const before = {{reads: reads.length, saved: saved.length, html: t4.noticeHtml()}};
			t4.onAction("t4-roll-pdf", element());
			{TICKS}
			emit({{before, reads, saved, agent, notice: t4.notice, note: t4.printNoteHtml()}});
			""",
		)
		self.assertEqual((out["before"]["reads"], out["before"]["saved"]), (0, 0))
		self.assertIn('data-action="t4-roll-pdf"', out["before"]["html"])
		self.assertIn("Print 2 waiting label(s)", out["before"]["html"])
		[[method, args]] = out["reads"]
		self.assertEqual(method, "tracecore.v1.pack.waiting_labels_pdf")
		self.assertEqual(args["print_jobs"], ["PJ-1", "PJ-2"])
		self.assertEqual(out["saved"], [["JVBERg==", "labels.pdf"]])
		self.assertEqual(out["agent"], [])
		self.assertEqual(out["notice"]["variant"], "info")
		self.assertIn("labels.pdf", out["notice"]["reason"])
		self.assertIn("tc-alert-ok", out["note"])

	def test_t4_roll_failure_warns_and_keeps_the_button(self):
		out = self.run_screen(
			SCREENS[2],
			f"""
			answer = {{ok: false, error: {{reason: "no tool"}}}};
			await t4.onRoll({{printer: "P", method: "Steam", label_type: "L",
				released_jobs: [{{print_job: "PJ-1", zpl: "z", printer: "P"}}], failed_jobs: []}}, "CN-00001");
			t4.onAction("t4-roll-pdf", element());
			{TICKS}
			const failed = t4.noticeHtml();
			answer = {{ok: true, pdf_b64: "JVBERg==", filename: "labels.pdf", print_jobs: ["PJ-1"], skipped: []}};
			t4.onAction("t4-roll-pdf", element());
			{TICKS}
			emit({{failed, reads: reads.length, saved, notice: t4.notice}});
			""",
		)
		self.assertIn("tc-alert-warn", out["failed"])
		self.assertIn("no tool", out["failed"])
		self.assertIn('data-action="t4-roll-pdf"', out["failed"])
		self.assertEqual(out["reads"], 2)
		self.assertEqual(len(out["saved"]), 1)
		self.assertEqual(out["notice"]["variant"], "info")

	def test_t5_step_two_load_card_has_the_button(self):
		out = run_js(
			self,
			[ERR, T5, "public/js/station_t5b.js"],
			[[], ["T5Load"], ["T5Release"]],
			FAKE_STATION
			+ T5_DONE
			+ PDF_STUBS
			+ """
			await screen.handlePrint(screen.done.print);
			const release = new T5Release(station, screen);
			release.ctx = null;
			emit(release.doneHtml());
			""",
		)
		self.assertIn('data-action="t5-label-pdf"', out)

	def test_strings_are_translated(self):
		path = frappe.get_app_path("tracecore", "translations", "vi.csv")
		with open(path, encoding="utf-8", newline="") as handle:
			translated = {row[0]: row[1] for row in csv.reader(handle) if row}
		for text in (
			"Label sent to the print dialog: {0}",
			"The print dialog did not open; the label was saved as PDF file {0}.",
			"Open the file and print it, or press Reprint.",
			"Creating the label PDF...",
			"Print label",
			"Reprint",
			"Print {0} waiting label(s)",
			"{0} waiting label(s) ready to print.",
			"Labels of offline packs are ready to print.",
			"Label PDF was not created; code {0} is kept.",
			"Created {0} waiting label(s) in one PDF file: {1}",
			"{0} waiting label(s) have no PDF yet.",
			"Label PDF could not be created",
			"Label is not ready to print",
		):
			self.assertTrue(translated.get(text), msg=text)
		self.assertNotIn("Save label PDF", translated)


OUTBOX_STUBS = """
const entries = [];
TcOutbox.list = async () => entries.slice();
TcOutbox.count = async () => entries.length;
TcOutbox.remove = async (key) => { entries.splice(entries.findIndex((e) => e.key === key), 1); };
TcOutbox.put = async () => {};
const posts = [];
const saved = [];
window.tcPrintPdf = async (b64, name) => { saved.push([b64, name]); return {dialog: true}; };
let pdfAnswer = {ok: true, pdf_b64: "JVBERg==", filename: "labels.pdf", print_jobs: ["PJ-1", "PJ-2"], skipped: []};
fetch = window.fetch = async (url, init) => {
	const body = JSON.parse(init.body);
	posts.push([url, body]);
	if (url.endsWith("waiting_labels_pdf")) return {status: 200, json: async () => ({message: pdfAnswer})};
	return {status: 200, json: async () => ({message: {ok: true, print: {status: "Queued", print_job: body.job, zpl: "z", printer: "P"}}})};
};
const entry = (job) => ({key: job, endpoint: "tracecore.v1.pack.generate_cycle_id", station: "TR-4",
	args: {job, token: "tok", client_ts: "x"}});
"""


class TestReplayedLabels(FrappeTestCase):
	"""A-101: gói T4 đóng offline, khi có mạng nhãn ra một file PDF cho cả lượt phát lại."""

	def run_outbox(self, body):
		return run_js(self, ["public/js/tc_outbox.js"], [["tcSync", "TcOutbox"]], OUTBOX_STUBS + body)

	def test_replay_saves_nothing_until_the_button_then_one_pdf(self):
		out = self.run_outbox(
			"""
			entries.push(entry("PJ-1"), entry("PJ-2"));
			await tcSync.replayAll();
			const before = {posts: posts.filter((post) => post[0].endsWith("waiting_labels_pdf")).length,
				saved: saved.length, waiting: tcSync.state.waiting_labels};
			await tcSync.printWaitingLabels();
			emit({before, posts, saved, state: tcSync.state});
			"""
		)
		self.assertEqual(out["before"], {"posts": 0, "saved": 0, "waiting": 2})
		pdf_calls = [post for post in out["posts"] if post[0].endswith("waiting_labels_pdf")]
		self.assertEqual(len(pdf_calls), 1)
		self.assertEqual(pdf_calls[0][1]["print_jobs"], ["PJ-1", "PJ-2"])
		self.assertEqual((pdf_calls[0][1]["station"], pdf_calls[0][1]["token"]), ("TR-4", "tok"))
		self.assertEqual(out["saved"], [["JVBERg==", "labels.pdf"]])
		self.assertEqual(out["state"]["label_file"], "labels.pdf")
		self.assertIs(out["state"]["label_dialog"], True)
		self.assertEqual(out["state"]["waiting_labels"], 0)
		self.assertFalse(any("8765" in post[0] for post in out["posts"]))

	def test_failure_keeps_the_labels_for_the_next_click(self):
		out = self.run_outbox(
			"""
			entries.push(entry("PJ-1"));
			pdfAnswer = {ok: false, error: {reason: "no tool"}};
			await tcSync.replayAll();
			await tcSync.printWaitingLabels();
			const failed = {error: tcSync.state.label_error, waiting: tcSync.state.waiting_labels};
			pdfAnswer = {ok: true, pdf_b64: "JVBERg==", filename: "labels.pdf", print_jobs: ["PJ-1"], skipped: []};
			await tcSync.printWaitingLabels();
			emit({failed, saved, waiting: tcSync.state.waiting_labels});
			"""
		)
		self.assertEqual(out["failed"], {"error": "no tool", "waiting": 1})
		self.assertEqual(len(out["saved"]), 1)
		self.assertEqual(out["waiting"], 0)


class TestScanShell(FrappeTestCase):
	def test_browser_scrolls_stop_below_the_sticky_scan_block(self):
		with open(
			frappe.get_app_path("tracecore", "ui", "page", "station", "station.css"), encoding="utf-8"
		) as handle:
			css = handle.read()
		self.assertRegex(css, r"html:has\(\.tc-work\)[^}]*scroll-padding-top: calc\(")

	def test_scan_label_follows_the_placeholder(self):
		out = run_js(
			self,
			[ERR],
			[[]],
			"""
			let fire = null;
			globalThis.MutationObserver = class {
				constructor(callback) { fire = callback; }
				observe(_node, options) { this.options = options; globalThis.seen = options; }
			};
			const label = element();
			const input = element();
			input.labels = [label];
			input.placeholder = "Scan Set ID...";
			window.tcBindScanLabel(input);
			const first = label.textContent;
			input.placeholder = "Scan the sterilizer QR code...";
			fire();
			emit({first, second: label.textContent, filter: globalThis.seen.attributeFilter});
			""",
		)
		self.assertEqual(out["first"], "Scan Set ID...")
		self.assertEqual(out["second"], "Scan the sterilizer QR code...")
		self.assertEqual(out["filter"], ["placeholder"])

	def test_shell_binds_the_scan_label(self):
		with open(
			frappe.get_app_path("tracecore", "ui", "page", "station", "station.js"), encoding="utf-8"
		) as handle:
			self.assertIn("window.tcBindScanLabel(this.input)", handle.read())


class TestT5ReleaseBlockByRole(FrappeTestCase):
	"""Khối giải phóng theo role phiên, khớp `releasing._approver`: chỉ R02, R01 mới có PIN và nút."""

	def html(self, roles, needs_review=False, missing=()):
		return run_js(
			self,
			[ERR, T5, "public/js/station_t5b.js"],
			[[], ["T5Load"], ["T5Release"]],
			FAKE_STATION
			+ f"""
			const station = makeStation();
			station.session = {{token: "tok", roles: {roles!r}}};
			const screen = new T5Release(station, {{}});
			screen.ctx = {{name: "ME-261101-09", needs_review: {str(needs_review).lower()}}};
			emit(screen.releaseHtml(screen.ctx, {list(missing)!r}));
			""",
		)

	def test_role_without_release_right_sees_the_message_and_no_controls(self):
		html = self.html([], missing=["cycle_result"])  # System Manager không có role TC, server cũng từ chối
		self.assertIn("A CSSD supervisor must release the load", html)
		self.assertIn("tc-alert-info", html)
		for hidden in ("tc-t5b-pin", "tc-t5b-reason", "t5b-release", "t5b-reject"):
			self.assertNotIn(hidden, html)
		self.assertNotRegex(html, r"R0\d")

	def test_in_range_technician_and_r02_release_without_pin(self):
		for role in ("TC R05", "TC R02"):
			with self.subTest(role=role):
				html = self.html([role])
				self.assertIn('data-action="t5b-release"', html)
				self.assertIn('tc-btn-primary" data-action="t5b-release"', html)
				for hidden in ("tc-t5b-pin", "tc-t5b-reason", "t5b-finish", "must release the load"):
					self.assertNotIn(hidden, html)

	def test_technician_cannot_reject_but_the_supervisor_can(self):
		self.assertNotIn("t5b-reject", self.html(["TC R05"]))
		self.assertIn("t5b-reject", self.html(["TC R02"]))

	def test_r01_alone_can_add_an_emergency_reason_with_pin(self):
		html = self.html(["TC R01"])
		for shown in ("tc-t5b-pin", "tc-t5b-reason", 'data-action="t5b-release"'):
			self.assertIn(shown, html)

	def test_finish_closes_the_load_and_says_it_waits_for_release(self):
		out = run_js(
			self,
			[ERR, T5, "public/js/station_t5b.js"],
			[[], ["T5Load"], ["T5Release"]],
			FAKE_STATION
			+ """
			const station = makeStation();
			station.session = {token: "tok", roles: ["TC R05"]};
			let step = null;
			let notice = null;
			const screen = new T5Release(station, {goStep(number, options) { step = number; notice = options.notice; }});
			screen.show = () => {};
			screen.ctx = {load: "ME-261101-09"};
			screen.scans = {equipment_raw: "TB-1", load_raw: "ME-261101-09"};
			const handled = screen.onAction("t5b-finish", {dataset: {}});
			emit({handled, ctx: screen.ctx, scans: screen.scans, step, notice});
			""",
		)
		self.assertTrue(out["handled"])
		self.assertIsNone(out["ctx"])
		self.assertEqual(out["scans"], {"equipment_raw": "", "load_raw": ""})
		self.assertEqual(out["step"], 1)  # A-103: KTV xong phần mình thì về bước Nạp máy
		self.assertEqual(out["notice"]["variant"], "ok")
		self.assertIn("ME-261101-09", out["notice"]["title"])

	def test_review_tick_only_for_those_who_can_release(self):
		self.assertNotIn("data-t5b-review", self.html(["TC R05"], needs_review=True))
		self.assertIn("data-t5b-review", self.html(["TC R02"], needs_review=True))

	def test_message_is_translated_without_role_codes(self):
		with open(frappe.get_app_path("tracecore", "translations", "vi.csv"), encoding="utf-8") as handle:
			rows = {row[0]: row[1] for row in csv.reader(handle) if len(row) >= 2}
		self.assertEqual(rows["A CSSD supervisor must release the load"], "Cần giám sát CSSD giải phóng mẻ")
		self.assertEqual(
			rows[
				"Log out, then the CSSD supervisor signs in with the card at this station and enters the PIN."
			],
			"Đăng xuất, giám sát CSSD đăng nhập thẻ tại trạm này rồi nhập PIN",
		)


T5_NOTICE_STATION = """
const station = makeStation();
station.session = {token: "tok", roles: ["TC R05"]};
station.form = element();
// như shell: lỗi nghiệp vụ có nút gọi giám sát, thông báo không phải lỗi thì không
station.businessButtons = (notice) =>
	notice.variant && notice.variant !== "error" ? "" : '<button data-action="call-r02">Call</button>';
const released = {
	code: "LOAD_ALREADY_RELEASED", http_status: 409, action: "",
	title: "Load ME-261101-06 has been released, packs moved to sterile storage",
	reason: "Released by An Nguyen at 01/11/2026 09:30.",
};
const closed = {
	code: "LOAD_NOT_OPEN", http_status: 409, title: "Load is closed", reason: "Already failed.",
	action: "Scan a running load.", error_code: "QT-001", error_name: "Wrong station order", has_guide: 1,
};
const LOADED = {name: "ME-261101-06"};
"""


class TestT5LoadAlreadyReleased(FrappeTestCase):
	"""Mẻ đã giải phóng ở T5: thông báo, không phải lỗi; mẻ đóng khác giữ lỗi QT-001 và các nút."""

	def run_screen(self, build):
		return run_js(
			self,
			[ERR, T5, "public/js/station_t5b.js"],
			[[], ["T5Load"], ["T5Release"]],
			FAKE_STATION + T5_NOTICE_STATION + build,
		)

	def release_screen(self, error):
		return self.run_screen(
			f"""
			const screen = new T5Release(station, {{}});
			screen.show = () => {{}};
			screen.ctx = LOADED;
			screen.scans = {{equipment_raw: "SK-1", load_raw: "ME-261101-06"}};
			screen.reject({error});
			emit({{html: screen.noticeHtml(), ctx: screen.ctx, scans: screen.scans, variant: screen.notice.variant}});
			"""
		)

	def data_screen(self, error):
		return self.run_screen(
			f"""
			const screen = new T5Load(station);
			screen.show = () => {{}};
			screen.data = LOADED;
			screen.reject({error}, "tracecore.v1.load.data_scan");
			emit({{html: screen.noticeHtml(), data: screen.data, state: screen.viewState(), variant: screen.notice.variant}});
			"""
		)

	def assert_is_notice(self, out):
		self.assertEqual(out["variant"], "info")
		self.assertIn("tc-alert-info", out["html"])
		self.assertIn('role="status"', out["html"])
		self.assertIn("ME-261101-06", out["html"])
		self.assertIn("Released by An Nguyen at 01/11/2026 09:30.", out["html"])
		self.assertNotIn("call-r02", out["html"])
		self.assertNotIn("data-tc-guide", out["html"])
		self.assertNotIn("tc-alert-error", out["html"])
		self.assertNotIn("tc-alert-action", out["html"])

	def assert_is_error(self, out):
		self.assertEqual(out["variant"], "error")
		self.assertIn("tc-alert-error", out["html"])
		self.assertIn("[QT-001]", out["html"])
		self.assertIn("call-r02", out["html"])
		self.assertIn("data-tc-guide", out["html"])

	def test_unload_tab_shows_a_notice_and_clears_the_scan(self):
		out = self.release_screen("released")
		self.assert_is_notice(out)
		self.assertIsNone(out["ctx"])
		self.assertEqual(out["scans"], {"equipment_raw": "", "load_raw": ""})

	def test_cycle_data_tab_shows_a_notice_and_leaves_data_entry(self):
		out = self.data_screen("released")
		self.assert_is_notice(out)
		self.assertIsNone(out["data"])
		self.assertEqual(out["state"], "result")

	def test_other_closed_load_stays_an_error_on_both_tabs(self):
		self.assert_is_error(self.release_screen("closed"))
		out = self.data_screen("closed")
		self.assert_is_error(out)
		self.assertEqual(out["state"], "error")


T3 = "public/js/station_t3.js"
SHELL = "ui/page/station/station.js"
T3_STATION = """
globalThis.TcStepQueue = class {
	constructor() { this.items = []; this.failed = null; }
	reset() {}
	load() {}
	html() { return '<section class="QUEUE"></section>'; }
};
const station = makeStation();
let rendered = "";
let revealed = [];
let scrolled = [];
station.setState = (state, html) => { rendered = html; };
station.form = element();
station.revealNotice = (notice) => revealed.push(notice);
station.scrollResultIntoView = (target, below) => scrolled.push([target, below]);
const t3 = new T3Assembly(station);
const line = (code, extra = {}) => ({
	instrument: code, instrument_name: "Kep " + code, bom_qty: 2, actual_qty: 2, counted: 1,
	line_status: "Enough", position: 1, ...extra,
});
const ASM = {
	assembly: "A-1", docstatus: 0, bom_version: 1, cycle_no: 1, gates: [{step: "T1", result: "Pass"}],
	set: {set_id: "S-1", set_name: "Bo mo", status: "Processing", method: "Steam"},
	lines: [line("I-1"), line("I-2", {counted: 0, line_status: ""})],
	tally: {enough: 1, total: 2, counted: 1}, uncounted: [], unexplained: [], pack_locked: true,
};
"""


class TestStationQueues(FrappeTestCase):
	"""Hàng chờ T3/T4 vẫn hiện khi chưa mở bộ, kể cả cạnh thông báo lỗi."""

	def test_t4_queue_shows_beside_an_error(self):
		out = run_js(
			self,
			[ERR, T4],
			[[], ["T4Packing"]],
			FAKE_STATION
			+ """
			const station = makeStation();
			let rendered = "";
			station.setState = (state, html) => { rendered = html; };
			station.revealNotice = () => {};
			station.form = element();
			const t4 = new T4Packing(station);
			let finished = null;
			let items = null;
			t4.queue = {
				get items() { return items; },
				failed: null,
				load(done) { finished = done; },
				html: () => (items ? "<section>LOADED</section>" : "<section>WAITING</section>"),
				reset() {},
			};
			t4.notice = {variant: "error", title: "Bad", reason: "r", action: "a"};
			t4.show();
			const first = rendered;
			items = [];
			finished();
			emit({first, after: rendered});
			""",
		)
		self.assertIn("WAITING", out["first"])
		self.assertIn("Bad", out["first"])
		self.assertIn("LOADED", out["after"])
		self.assertIn("Bad", out["after"])

	def test_t3_queue_shows_beside_an_error(self):
		out = run_js(
			self,
			[ERR, T3],
			[[], ["T3Assembly"]],
			FAKE_STATION
			+ T3_STATION
			+ """
			t3.notice = {variant: "error", title: "Bad", reason: "r", action: "a"};
			t3.show();
			emit(rendered);
			""",
		)
		self.assertIn("QUEUE", out)
		self.assertIn("Bad", out)


class TestT3Layout(FrappeTestCase):
	"""#1827: tên bộ và trạng thái dính dưới ô quét; quét xong thấy ngay các dòng."""

	def test_set_name_and_status_are_in_a_sticky_bar(self):
		out = run_js(
			self,
			[ERR, T3],
			[[], ["T3Assembly"]],
			FAKE_STATION + T3_STATION + "t3.asm = ASM; t3.show(); emit(rendered);",
		)
		bar = out[out.index("tc-t3-setbar") : out.index("</div>", out.index("tc-t3-setbar"))]
		self.assertIn("S-1", bar)
		self.assertIn("Bo mo", bar)
		self.assertIn("Processing", bar)
		self.assertLess(out.index("tc-t3-setbar"), out.index("tc-gates"))

	def test_opening_a_set_scrolls_to_the_lines_below_the_bar(self):
		out = run_js(
			self,
			[ERR, T3],
			[[], ["T3Assembly"]],
			FAKE_STATION
			+ T3_STATION
			+ """
			const bar = {offsetHeight: 60};
			const lines = {name: "lines"};
			station.result.querySelector = (selector) =>
				selector === ".tc-t3-setbar" ? bar : selector.includes(".tc-t3-lines") ? lines : null;
			t3.onOpen(ASM);
			emit(scrolled.map(([target, below]) => [target && target.name, below]));
			""",
		)
		self.assertEqual(out, [["lines", 60]])


T3_TYPE = """
const typed = (code, value) => ({target: {
	matches: (selector) => selector === ".tc-t3-actual", dataset: {instrument: code}, value,
}});
"""


class TestT3VarianceForm(FrappeTestCase):
	"""#1842: nút trên dòng đóng biểu mẫu cũ; lỗi lưu biểu mẫu hiện ngay tại biểu mẫu."""

	BEFORE = (
		FAKE_STATION
		+ T3_STATION
		+ """
		t3.asm = ASM;
		t3.request = () => {};
		t3.openVariance("I-1", 1);
		t3.form.note = "cu";
		"""
	)

	def run_t3(self, body):
		return run_js(self, [ERR, T3], [[], ["T3Assembly"]], self.BEFORE + body)

	def test_all_present_closes_the_open_form(self):
		self.assertIsNone(
			self.run_t3('t3.onAction("t3-full", {dataset: {instrument: "I-1"}}); emit({f: t3.form});')["f"]
		)

	def test_typing_the_bom_quantity_closes_the_open_form(self):
		out = self.run_t3(T3_TYPE + 't3.onChange(typed("I-1", "2")); emit({f: t3.form});')
		self.assertIsNone(out["f"])

	def test_typing_another_quantity_updates_the_form_quantity(self):
		out = self.run_t3(T3_TYPE + 't3.onChange(typed("I-1", "0")); emit(t3.form);')
		self.assertEqual(out["qty"], 0)

	def test_form_error_is_rendered_at_the_form(self):
		out = self.run_t3(
			"""
			t3.form.note = "";
			t3.form.choice = "Short";
			t3.saveVariance();
			emit({top: t3.noticeHtml(), html: rendered});
			"""
		)
		self.assertNotIn("tc-alert-error", out["top"])
		form = out["html"][out["html"].index("tc-t3-form") :]
		self.assertIn("tc-alert-error", form)
		self.assertLess(form.index("tc-alert-error"), form.index("t3-variance-save"))


class TestRevealNotice(FrappeTestCase):
	"""Thông báo chặn nằm ngoài khung nhìn thì cuộn tới, mỗi thông báo một lần."""

	FAKE_SHELL = """
	window.innerHeight = 768;
	let scrolls = 0;
	const node = {
		top: -790,
		getBoundingClientRect() { return {top: this.top, bottom: this.top + 100}; },
		scrollIntoView() { scrolls += 1; },
	};
	const shell = {
		result: {querySelector: () => node},
		form: {offsetHeight: 100},
		root: {style: {setProperty() {}}},
		syncStickyHeight: TraceCoreStation.prototype.syncStickyHeight,
	};
	const reveal = (notice) => TraceCoreStation.prototype.revealNotice.call(shell, notice);
	"""

	def run_shell(self, body):
		return run_js(self, [SHELL], [["TraceCoreStation"]], self.FAKE_SHELL + body)

	def test_scrolls_once_per_notice(self):
		out = self.run_shell(
			"""
			const notice = {variant: "error", title: "x"};
			reveal(notice);
			reveal(notice);
			emit({scrolls});
			"""
		)
		self.assertEqual(out["scrolls"], 1)

	def test_visible_notice_does_not_scroll(self):
		out = self.run_shell('node.top = 200; reveal({variant: "error"}); emit({scrolls});')
		self.assertEqual(out["scrolls"], 0)

	def test_notice_under_the_sticky_scan_box_scrolls(self):
		out = self.run_shell('node.top = 50; reveal({variant: "error"}); emit({scrolls});')
		self.assertEqual(out["scrolls"], 1)

	def test_confirm_prompt_scrolls_but_plain_info_does_not(self):
		out = self.run_shell(
			"""
			reveal({variant: "ok", title: "x"});
			const info = scrolls;
			reveal({variant: "warn", code: "CONFIRM_INCOMPLETE"});
			emit({info, confirm: scrolls});
			"""
		)
		self.assertEqual(out, {"info": 0, "confirm": 1})

	def test_t1_confirm_prompt_is_revealed(self):
		out = run_js(
			self,
			[ERR, T1],
			[[], ["T1Receiving"]],
			FAKE_STATION
			+ T1_ITEM
			+ """
			delete t1.show;
			let got = null;
			t1.station.revealNotice = (notice) => { got = notice; };
			t1.loaded = true;
			t1.receiptHtml = () => "";
			t1.todayHtml = () => "";
			t1.watchImages = () => {};
			t1.station.form = element();
			item.lines[0].actual_qty = 1;
			t1.confirmSet();
			emit({code: got && got.code});
			""",
		)
		self.assertEqual(out["code"], "CONFIRM_INCOMPLETE")


class TestT1DifferingQuantityWording(FrappeTestCase):
	"""Lệch số lượng không phải "chưa xác nhận"; gắn cờ do lệch không gọi là "ghi chú bất thường"."""

	def confirm(self, setup):
		return run_js(
			self,
			[ERR, T1],
			[[], ["T1Receiving"]],
			FAKE_STATION
			+ T1_ITEM
			+ f"""
			t1.request = (name, args, done) => done({{item: {{set_id: "S1", needs_review: 1}}}});
			t1.upsertSummary = () => {{}};
			t1.waiting = [];
			item.lines[0].actual_qty = 1;
			{setup}
			t1.confirmSet(true);
			emit(t1.notice);
			""",
		)

	def test_prompt_title_says_the_quantity_differs(self):
		out = run_js(
			self,
			[ERR, T1],
			[[], ["T1Receiving"]],
			FAKE_STATION + T1_ITEM + "item.lines[0].actual_qty = 1; t1.confirmSet(); emit(t1.notice);",
		)
		self.assertEqual(out["title"], "Quantity differs from the set list")

	def test_flagged_by_mismatch_without_note(self):
		self.assertEqual(self.confirm("")["reason"], "The set quantity differs; assembly will check it.")

	def test_flagged_with_a_note_keeps_abnormal_note_wording(self):
		self.assertIn("abnormal note", self.confirm('t1.notes.S1 = "Thieu keo";')["reason"])

	def test_summary_counts_sets_needing_review(self):
		out = run_js(
			self,
			[ERR, T1],
			[[], ["T1Receiving"]],
			FAKE_STATION
			+ T1_ITEM
			+ """
			t1.receipt.items = [{set_id: "S1", set_name: "Bo", needs_review: 1, confirmed: 1}];
			emit(t1.listHtml());
			""",
		)
		self.assertIn("1 sets received · 1 need review", out)
		self.assertNotIn("abnormal note", out)
		self.assertIn("Needs review", out)


class TestPrintWarningTitle(FrappeTestCase):
	"""Trạm chưa có máy in thì nói đúng thế; nhãn không dựng được thì nói mã vẫn giữ, không nhắc phần mềm trạm (A-101)."""

	CASES = (("T5Load", T5, "ME-1", "load"), ("T2Wash", T2, "LR-1", "batch"))

	def note(self, cls, path, key, code):
		return run_js(
			self,
			[ERR, path],
			[[], [cls]],
			FAKE_STATION
			+ f"""
			const screen = new {cls}(makeStation());
			screen.done = {{{key}: "X", print: {{print_job: "PJ-1", printer: null,
				warning: {{code: "{code}", reason: "r", action: "a"}}}}}};
			screen.printNote = {{kind: "waiting"}};
			emit(screen.printNoteHtml());
			""",
		)

	def test_no_printer_title(self):
		for cls, path, _code, key in self.CASES:
			with self.subTest(cls=cls):
				out = self.note(cls, path, key, "NO_PRINTER_AT_STATION")
				self.assertIn("No printer at this station, the label is waiting", out)
				self.assertNotIn("Station Agent", out)

	def test_render_failure_wording(self):
		for cls, path, _code, key in self.CASES:
			with self.subTest(cls=cls):
				out = self.note(cls, path, key, "LABEL_RENDER_FAILED")
				self.assertIn("kept, the label was not printed", out)
				self.assertNotIn("Station Agent", out)


class TestDecimalDisplay(FrappeTestCase):
	"""CLAUDE.md: dấu phẩy thập phân, cả số điền sẵn trong ô và nhãn dải giá trị."""

	SCHEMA = """
	frappe = {boot: {time_zone: {system: "Asia/Ho_Chi_Minh"}}};
	const context = {
		batch: "LR-1", sets: [], equipment: {name: "M1"}, prefill: {},
		parameter_schema: [{parameter_name: "Nhiet do", unit: "C", required: 1, min_value: 90.5, max_value: 95.5, default_value: 92.5}],
	};
	"""

	def test_helper(self):
		out = run_js(
			self,
			[ERR],
			[[]],
			"""
			emit([92.5, "92.5", "-1.25", 92, "92,5", "abc.def", null, "1.2.3"].map((value) => window.tcDecimal(value)));
			""",
		)
		self.assertEqual(out, ["92,5", "92,5", "-1,25", "92", "92,5", "abc.def", "", "1.2.3"])

	def test_t5_form_shows_commas(self):
		out = run_js(
			self,
			[ERR, T5],
			[[], ["T5Load"]],
			FAKE_STATION
			+ self.SCHEMA
			+ """
			const t5 = new T5Load(makeStation());
			t5.data = {context};
			context.equipment = {name: "M1"};
			t5.form = {values: {"Nhiet do": window.tcDecimal(92.5)}, started: "", ended: "", alerts: "no", alertsText: "", reason: "", card: ""};
			emit(t5.formHtml());
			""",
		)
		self.assertIn('value="92,5"', out)
		self.assertIn("90,5", out)
		self.assertIn("95,5", out)
		self.assertNotIn("92.5", out)

	def test_t2_form_shows_commas(self):
		out = run_js(
			self,
			[ERR, T2],
			[[], ["T2Wash"]],
			FAKE_STATION
			+ self.SCHEMA
			+ """
			const t2 = new T2Wash(makeStation());
			t2.unload = {context};
			t2.form = {values: {"Nhiet do": window.tcDecimal(92.5)}, started: "", ended: "", alerts: "no", alertsText: "", reason: "", card: "", chemicalName: ""};
			emit(t2.manualFormHtml(context));
			""",
		)
		self.assertIn('value="92,5"', out)
		self.assertIn("90,5", out)
		self.assertNotIn("92.5", out)

	def test_prefill_values_become_commas(self):
		for cls, path, screen_name, args in (
			("T5Load", T5, "t5", "t5.data = {};"),
			("T2Wash", T2, "t2", "t2.unload = {};"),
		):
			with self.subTest(cls=cls):
				out = run_js(
					self,
					[ERR, path],
					[[], [cls]],
					FAKE_STATION
					+ f"""
					frappe = {{boot: {{time_zone: {{system: "Asia/Ho_Chi_Minh"}}}}}};
					const {screen_name} = new {cls}(makeStation());
					{args}
					{screen_name}.show = () => {{}};
					{screen_name}.request = (method, rpc, done) => done({{
						load: {{packs: [], sets: [], equipment: {{name: "M"}}, prefill: {{values: {{A: 92.5}}}}, params: [{{parameter_name: "B", value: 1.5}}]}},
						batch: {{sets: [], equipment: {{name: "M"}}, prefill: {{values: {{A: 92.5}}}}, machine_data: {{parameters: [{{parameter_name: "B", value: 1.5}}]}}}},
					}});
					{screen_name}.fetchContext();
					emit({screen_name}.form.values);
					""",
				)
				self.assertEqual(out, {"A": "92,5", "B": "1,5"})


class TestT2SetNames(FrappeTestCase):
	"""#1836: Bộ trong lô hiện tên bộ kèm mã, mã giữ font mã định danh."""

	EXPECTED = 'Bo mo (<span class="tc-mono">S1</span>)'

	def t2(self, body):
		return run_js(self, [ERR, T2], [[], ["T2Wash"]], FAKE_STATION + T2_DONE + body)

	def test_done_card(self):
		out = self.t2('t2.done.set_rows = [{set_id: "S1", set_name: "Bo mo"}]; emit(t2.doneHtml());')
		self.assertIn(self.EXPECTED, out)

	def test_lookup_card(self):
		out = self.t2(
			"""
			emit(t2.lookupHtml({batch: "LR-1", status: "Running", equipment: {name: "M"}, program: {},
				chemicals: [], sets: [{set_id: "S1", set_name: "Bo mo"}]}));
			"""
		)
		self.assertIn(self.EXPECTED, out)

	def test_running_card(self):
		out = self.t2(
			"""
			t2.statusBadge = () => "";
			emit(t2.batchCardHtml({batch: "LR-1", sets: ["S1"], set_rows: [{set_id: "S1", set_name: "Bo mo"}]}));
			"""
		)
		self.assertIn(self.EXPECTED, out)

	def test_code_only_when_name_unknown(self):
		out = self.t2("emit(t2.doneHtml());")
		self.assertIn('<span class="tc-mono">S1</span>', out)


class TestDailyTestNoTestLabel(FrappeTestCase):
	def test_not_applicable_uses_the_normal_font(self):
		source = frappe.read_file(frappe.get_app_path("tracecore", "public/js/station_daily_test.js"))
		start = source.index("const noTest")
		self.assertNotIn("tc-tag", source[start : source.index("return `<tr>", start)])


class TestT5ConfirmLine(FrappeTestCase):
	def test_shows_the_employee_name_not_the_code(self):
		out = run_js(
			self,
			[ERR, T5],
			[[], ["T5Load"]],
			FAKE_STATION
			+ """
			const station = makeStation();
			station.session = {employee: "NV-00009", employee_name: "An Nguyen", roles: []};
			const t5 = new T5Load(station);
			t5.data = {context: {equipment: {name: "M1"}, parameter_schema: []}};
			t5.form = {values: {}, started: "", ended: "", alerts: "no", alertsText: "", reason: "", card: ""};
			emit(t5.formHtml());
			""",
		)
		self.assertIn("I, An Nguyen, confirm", out)
		self.assertNotIn("NV-00009", out)


T5B = "public/js/station_t5b.js"
T6 = "public/js/station_t6.js"
T7 = "public/js/station_t7.js"
T3 = "public/js/station_t3.js"
SHELL = "ui/page/station/station.js"


class TestT5RejectBlock(FrappeTestCase):
	"""A-102: khối Loại mẻ chỉ cho R02, R01; KTV ghi Không đạt thấy cần giám sát CSSD xử lý."""

	CTX = """
	const station = makeStation();
	station.session = {roles: ROLES};
	const screen = new T5Release(station);
	const ctx = {load: "ME-1", cycle_result: RESULT, indicator_state: {}, needs_review: 0};
	emit(screen.releaseHtml(ctx, []));
	"""

	def html(self, roles, result="Fail"):
		body = self.CTX.replace("ROLES", repr(list(roles))).replace("RESULT", repr(result))
		return run_js(self, [ERR, T5, T5B], [[], ["T5Load"], ["T5Release"]], FAKE_STATION + body)

	def test_supervisors_see_the_reject_block(self):
		for role in ("TC R02", "TC R01"):
			self.assertIn('data-action="t5b-reject"', self.html([role]))

	def test_technician_sees_who_must_handle_a_failed_load(self):
		out = self.html(["TC R05"])
		self.assertNotIn("t5b-reject", out)
		self.assertIn("A CSSD supervisor must handle this load", out)

	def test_technician_with_a_passed_load_has_no_such_message(self):
		out = self.html(["TC R05"], "Pass")
		self.assertNotIn("t5b-reject", out)
		self.assertNotIn("A CSSD supervisor must handle this load", out)


class TestT5UnloadLists(FrappeTestCase):
	"""A-102: tab Dỡ mẻ tách Mẻ chờ dỡ và Mẻ chờ giải phóng."""

	BODY = """
	const row = (id, unloaded) => ({id, equipment: "M", equipment_name: "May", program: "P", started_at: null,
		status: "Cycle Complete", count: 1, requires_bi: 0, unloaded});
	const screen = new T5Release(makeStation(), {queues: {unload: ROWS, bi: []}});
	emit(screen.waitingHtml());
	"""

	def html(self, rows):
		return run_js(
			self,
			[ERR, T5, T5B],
			[[], ["T5Load"], ["T5Release"]],
			FAKE_STATION + self.BODY.replace("ROWS", rows),
		)

	def test_two_lists_and_the_status_label(self):
		out = self.html('[row("ME-A", false), row("ME-B", true)]')
		self.assertIn("Loads waiting to unload (1)", out)
		self.assertIn("Loads waiting for release (1)", out)
		self.assertIn("Waiting for release", out)
		self.assertNotIn("Unloaded", out)
		self.assertLess(out.index("ME-A"), out.index("Loads waiting for release"))
		self.assertLess(out.index("Loads waiting for release"), out.index("ME-B"))

	def test_each_cell_has_its_label_for_the_narrow_layout(self):
		out = self.html('[row("ME-A", false)]')
		self.assertIn('class="tc-t6-table tc-t5b-waiting"', out)
		self.assertIn('data-label="Sterilizer"', out)

	def test_only_waiting_for_release_has_no_empty_unload_list_twice(self):
		out = self.html('[row("ME-B", true)]')
		self.assertNotIn("No load is waiting.", out)  # không hiện danh sách chờ dỡ rỗng cạnh danh sách có mẻ
		self.assertIn("Loads waiting for release (1)", out)

	def test_css_keeps_words_whole_and_stacks_on_narrow_screens(self):
		with open(
			frappe.get_app_path("tracecore", "ui", "page", "station", "station.css"), encoding="utf-8"
		) as handle:
			css = handle.read()
		self.assertIn(".tc-t5b-waiting td::before", css)
		self.assertRegex(css, r"\.tc-t5b-waiting[^{]*\{[^}]*overflow-wrap: normal")


class TestT5AlertsOption(FrappeTestCase):
	def test_t5_uses_the_same_no_as_t2_not_the_none_string(self):
		with open(frappe.get_app_path("tracecore", *T5.split("/")), encoding="utf-8") as handle:
			source = handle.read()
		self.assertNotIn('__("None")', source)
		self.assertRegex(source, r'value="no"[^\n]*__\("No"\)')


class TestT6BlockedScan(FrappeTestCase):
	def test_block_drops_the_open_pack_so_no_shelf_prompt_shows(self):
		out = run_js(
			self,
			[T6],
			[["T6Storage"]],
			FAKE_STATION
			+ """
			const t6 = new T6Storage(makeStation());
			t6.show = () => {};
			t6.pack = {cycle_id: "CY-OLD", status: "Released"};
			t6.reject({code: "PACK_NOT_RELEASED", title: "t", reason: "r", action: "a"});
			emit({pack: t6.pack, notice: t6.notice.code});
			""",
		)
		self.assertIsNone(out["pack"])
		self.assertEqual(out["notice"], "PACK_NOT_RELEASED")


class TestT7DepartmentWarning(FrappeTestCase):
	BODY = """
	const t7 = new T7Issue(makeStation());
	t7.station.station = "TR-7";
	t7.show = () => {};
	t7.issue = {issue_note: "IN-1", packs: []};
	const calls = [];
	t7.request = (name, args) => calls.push([name, args]);
	t7.reject({code: "PACK_DEPT_MISMATCH", title: "t", reason: "r", action: "a"}, {args: {raw: "CY-1", note: "ghi chu"}});
	"""

	def run_t7(self, body):
		return run_js(self, [T7], [["T7Issue"]], FAKE_STATION + self.BODY + body)

	def test_dialog_asks_for_a_reason_and_resends_with_it(self):
		out = self.run_t7(
			"""
			const dialog = t7.dialogsHtml();
			const variant = t7.notice.variant;
			t7.field = () => "Khoa muon";
			t7.onAction("dept-mismatch-submit", element());
			emit({dialog, calls, variant});
			"""
		)
		self.assertIn("tc-t7-dept-reason", out["dialog"])
		self.assertEqual(out["variant"], "warn")
		self.assertEqual(out["calls"][0][0], "add_pack")
		args = out["calls"][0][1]
		self.assertEqual(
			(args["raw"], args["department_reason"], args["note"]), ("CY-1", "Khoa muon", "ghi chu")
		)

	def test_empty_reason_sends_nothing(self):
		out = self.run_t7(
			"""
			t7.field = () => "";
			t7.markInvalid = () => {};
			t7.onAction("dept-mismatch-submit", element());
			emit({calls});
			"""
		)
		self.assertEqual(out["calls"], [])


class TestT3ConfirmAll(FrappeTestCase):
	BODY = """
	window.TcStepQueue = class { reset() {} };
	const t3 = new T3Assembly(makeStation());
	t3.show = () => {};
	t3.asm = {assembly: "AS-1", bom_version: 1, docstatus: 0, lines: [], tray_images: [], tally: {}};
	"""

	def test_button_and_request(self):
		out = run_js(
			self,
			[T3],
			[["T3Assembly"]],
			FAKE_STATION
			+ self.BODY
			+ """
			const html = t3.linesHtml();
			const calls = [];
			t3.request = (name, args) => calls.push(args);
			t3.onAction("t3-all", element());
			emit({html, calls});
			""",
		)
		self.assertIn('data-action="t3-all"', out["html"])
		self.assertIn("Confirm all components", out["html"])
		self.assertEqual(out["calls"], [{"assembly": "AS-1", "all_ok": 1}])

	def test_no_button_on_a_recorded_assembly(self):
		out = run_js(
			self,
			[T3],
			[["T3Assembly"]],
			FAKE_STATION + self.BODY + "t3.asm.docstatus = 1; emit(t3.linesHtml());",
		)
		self.assertNotIn("t3-all", out)


T4_BOM = """
const t4 = new T4Packing(makeStation());
t4.ctx = {
	bom_version: 3, tray_image: null, shortage: [{instrument: "DC-2"}],
	bom: [
		{instrument: "DC-1", instrument_name: "Kep <1>", qty: 2, position: 5, thumbnail: "/a.png"},
		{instrument: "DC-2", instrument_name: "Keo", qty: 1, position: 6},
		{instrument: "DC-3", instrument_name: "Panh", qty: 4, position: 7},
	],
};
t4.checked = new Set([2]);
t4.imagesReady = true;
"""


class TestT4BomTable(FrappeTestCase):
	"""A-121: thành phần bộ ở T4 là bảng, hành vi tick giữ nguyên."""

	def test_bom_is_a_five_column_table_with_one_row_per_line(self):
		out = run_js(self, [T4], [["T4Packing"]], FAKE_STATION + T4_BOM + "emit(t4.bomHtml());")
		self.assertEqual(out.count("<table"), 1)
		self.assertEqual(out.count("<th "), 5)
		self.assertEqual(out.count('scope="col"'), 5)
		self.assertEqual(out.count("<tbody>"), 1)
		body = out[out.index("<tbody>") :]
		self.assertEqual(body.count("<tr"), 3)
		self.assertNotRegex(out, r'class="tc-ins[ "]')
		for index in range(3):
			self.assertIn(f'data-line="{index}"', body)
		self.assertIn("Kep &lt;1&gt;", body)  # tên dụng cụ được escape
		self.assertIn("DC-1", body)
		self.assertIn("Confirmed 1/2 lines", out)
		self.assertIn('data-action="confirm-all"', out)

	def test_short_line_is_locked_and_labelled_and_ticked_line_is_done(self):
		out = run_js(self, [T4], [["T4Packing"]], FAKE_STATION + T4_BOM + "emit(t4.bomHtml());")
		rows = out[out.index("<tbody>") :].split("<tr")[1:]
		self.assertIn("is-short", rows[1])
		self.assertIn("disabled", rows[1])
		self.assertIn("Missing", rows[1])
		self.assertIn("is-done", rows[2])
		self.assertIn("checked", rows[2])
		self.assertIn("Placed correctly", rows[2])
		self.assertNotIn("is-done", rows[0])
		self.assertIn("Not confirmed", rows[0])

	def test_ticking_updates_the_row_and_confirm_all_skips_short_lines(self):
		out = run_js(
			self,
			[T4],
			[["T4Packing"]],
			FAKE_STATION
			+ T4_BOM
			+ """
			const toggles = [];
			const state = {textContent: ""};
			const row = {classList: {toggle: (cls, on) => toggles.push([cls, on])}, querySelector: () => state};
			const box = {checked: true, dataset: {line: "0"}, closest: (sel) => (sel === "tr" ? row : null)};
			t4.refresh = () => {};
			t4.toggleLine(box);
			emit({toggles, state: state.textContent, checked: [...t4.checked].sort()});
			""",
		)
		self.assertEqual(out["toggles"], [["is-done", True]])
		self.assertEqual(out["state"], "Placed correctly")
		self.assertEqual(out["checked"], [0, 2])


class TestT3BomTable(FrappeTestCase):
	"""A-121: BOM ở T3 là bảng, các nút thao tác trên dòng giữ nguyên."""

	def run_t3(self, body):
		return run_js(self, [ERR, T3], [[], ["T3Assembly"]], FAKE_STATION + T3_STATION + body)

	def test_lines_are_a_five_column_table_with_the_row_controls(self):
		out = self.run_t3('t3.asm = ASM; ASM.lines[1].instrument_name = "Keo <2>"; emit(t3.linesHtml());')
		self.assertEqual(out.count("<table"), 1)
		self.assertEqual(out.count("<th "), 5)
		self.assertEqual(out.count('scope="col"'), 5)
		body = out[out.index("<tbody>") :]
		self.assertEqual(body.count("<tr"), 2)
		self.assertNotRegex(out, r'class="tc-ins[ "]')
		self.assertIn("Keo &lt;2&gt;", body)
		for action in ("t3-full", "t3-variance", "t3-damage"):
			self.assertEqual(body.count(f'data-action="{action}"'), 2, action)
		# ô nhập số lượng thực tế thay cặp nút -/+ (như T1); dòng chưa đếm để trống
		for gone in ("t3-dec", "t3-inc", "tc-t3-count"):
			self.assertNotIn(gone, out)
		self.assertRegex(body, r'class="tc-t3-actual"[^>]*data-instrument="I-1"[^>]*value="2"')
		self.assertRegex(body, r'class="tc-t3-actual"[^>]*data-instrument="I-2"[^>]*value=""')
		self.assertIn('data-instrument="I-2"', body)
		self.assertIn('data-action="t3-all"', out)
		self.assertIn('data-region="tally"', out)

	def test_typing_the_bom_quantity_records_enough_and_another_opens_the_form(self):
		out = self.run_t3(
			T3_TYPE
			+ """
			t3.asm = ASM;
			const sent = [];
			t3.request = (name, args) => sent.push(args);
			t3.onChange(typed("I-2", "2"));
			const afterBom = {sent: sent.slice(), form: t3.form};
			t3.onChange(typed("I-2", "1"));
			const afterOther = {sent: sent.slice(), form: t3.form};
			t3.form = null;
			t3.onChange(typed("I-2", ""));
			t3.onChange(typed("I-2", "-3"));
			emit({afterBom, afterOther, ignored: {sent: sent.length, form: t3.form}});
			"""
		)
		self.assertEqual(out["afterBom"]["sent"], [{"assembly": "A-1", "instrument": "I-2", "actual_qty": 2}])
		self.assertIsNone(out["afterBom"]["form"])
		self.assertEqual(len(out["afterOther"]["sent"]), 1)  # không ghi dòng khi khác BOM
		self.assertEqual(out["afterOther"]["form"]["kind"], "variance")
		self.assertEqual(out["afterOther"]["form"]["qty"], 1)
		self.assertEqual(out["ignored"], {"sent": 1, "form": None})

	def test_input_shows_the_open_form_quantity_for_that_line(self):
		out = self.run_t3(
			't3.asm = ASM; t3.request = () => {}; t3.openVariance("I-1", 1); emit(t3.linesHtml());'
		)
		self.assertRegex(out, r'data-instrument="I-1"[^>]*value="1"')

	def test_row_state_has_text_and_a_class_per_status(self):
		out = self.run_t3(
			"""
			ASM.lines[1] = line("I-2", {line_status: "Short", missing_qty: 1, actual_qty: 1});
			ASM.lines.push(line("I-3", {line_status: "Over", actual_qty: 3}));
			t3.asm = ASM;
			emit(t3.linesHtml());
			"""
		)
		rows = out[out.index("<tbody>") :].split("<tr")[1:]
		self.assertIn("is-done", rows[0])
		self.assertIn("is-short", rows[1])
		self.assertIn("(-1)", rows[1])
		self.assertIn("is-over", rows[2])
		self.assertIn("(+1)", rows[2])
		self.assertIn("&#10003;", rows[0])  # ký hiệu, không chỉ màu


class TestOpenStationByUrl(FrappeTestCase):
	"""A-102, #1822: mở trạm khác bằng URL đi đúng đường của nút chuyển trạm khi phiên thẻ còn."""

	FAKE = """
	const store = {};
	sessionStorage = window.sessionStorage = {
		getItem: (key) => (key in store ? store[key] : null),
		setItem: (key, value) => { store[key] = value; },
		removeItem: (key) => { delete store[key]; },
	};
	store["tc-station-active"] = JSON.stringify({station: "TR-3", token: "old"});
	const calls = [];
	let answer = {ok: true, session: {token: "new"}};
	const shell = {
		station: "TR-4",
		rpc: async (method, args) => { calls.push([method, args]); return answer; },
		storedToken(value) { if (value) store["tc-station-session:TR-4"] = value; return store["tc-station-session:TR-4"]; },
		restoreSession: async (token) => calls.push(["restore", token]),
		renderLogin: (error) => calls.push(["login", error ? error.code : null]),
		activeSession: TraceCoreStation.prototype.activeSession,
		rememberActive: TraceCoreStation.prototype.rememberActive,
	};
	const adopt = () => TraceCoreStation.prototype.adoptSession.call(shell);
	"""

	def run_shell(self, body):
		return run_js(self, [SHELL], [["TraceCoreStation"]], self.FAKE + body)

	def test_valid_same_zone_session_uses_switch_station_then_restores(self):
		out = self.run_shell("const done = await adopt(); emit({done, calls});")
		self.assertTrue(out["done"])
		self.assertEqual(out["calls"][0][0], "tracecore.v1.station.switch_station")
		self.assertEqual((out["calls"][0][1]["token"], out["calls"][0][1]["station"]), ("old", "TR-4"))
		self.assertEqual(out["calls"][1], ["restore", "new"])

	def test_no_session_elsewhere_means_card_screen(self):
		out = self.run_shell(
			'delete store["tc-station-active"]; const done = await adopt(); emit({done, calls});'
		)
		self.assertFalse(out["done"])
		self.assertEqual(out["calls"], [])

	def test_other_zone_goes_to_rescan_with_the_reason_and_forgets_the_token(self):
		out = self.run_shell(
			"""
			answer = {ok: false, error: {code: "STATION_ZONE_RESCAN", reason: "r", action: "a"}};
			const done = await adopt();
			emit({done, calls, active: store["tc-station-active"] || null});
			"""
		)
		self.assertTrue(out["done"])
		self.assertEqual(out["calls"][-1], ["login", "STATION_ZONE_RESCAN"])
		self.assertIsNone(out["active"])

	def test_missing_competency_shows_the_block_and_keeps_the_old_session(self):
		out = self.run_shell(
			"""
			answer = {ok: false, error: {code: "COMPETENCY_REQUIRED", reason: "r", action: "a"}};
			await adopt();
			emit({calls, active: store["tc-station-active"] || null});
			"""
		)
		self.assertEqual(out["calls"][-1], ["login", "COMPETENCY_REQUIRED"])
		self.assertTrue(out["active"])

	def test_expired_session_is_plain_card_screen(self):
		out = self.run_shell(
			"""
			answer = {ok: false, error: {code: "SESSION_EXPIRED", reason: "r", action: "a"}};
			const done = await adopt();
			emit({done, active: store["tc-station-active"] || null});
			"""
		)
		self.assertFalse(out["done"])
		self.assertIsNone(out["active"])


# --- T5 theo bước (#1846, A-103) ---------------------------------------------------------------------------------
T5_FLOW = """
globalThis.performance = {now: () => 0};
globalThis.sessionStorage = {getItem: () => null, setItem() {}, removeItem() {}};
globalThis.tcPackLabelHtml = (row) => String(row.cycle_id || "");
globalThis.tcPackLabel = (row) => String(row.cycle_id || "");
globalThis.tcIsSetOrPackCode = (raw) => /^CY-/.test(raw);
globalThis.tcPrintLabelPdf = async () => ({ok: true, filename: "x.pdf"});
globalThis.tcPdfRetryButton = () => "";
window.tcGateLabels = {};
window.tcDecimal = (value) => String(value);
globalThis.frappe = {boot: {time_zone: {system: "Asia/Ho_Chi_Minh"}}, csrf_token: "x", utils: {escape_html: esc}};
const LOAD = "ME-261101-01";
const MACHINE = "TB-0014";
const flush = async () => { for (let i = 0; i < 60; i += 1) await null; };
const row = (id, equipment, status, unloaded = false, requires_bi = 0) => ({
	id, raw: id, equipment, equipment_name: "May " + equipment, program: "P", program_name: "Chuong trinh",
	started_at: "2026-11-01 08:00:00", status, count: 2, requires_bi, unloaded});
const context = (over = {}) => ({
	load: LOAD, status: "Running", equipment: {name: MACHINE, equipment_name: "May"}, program: {program_name: "P"},
	packs: [{cycle_id: "CY-1", set_id: "S1"}], data_complete: 0, needs_review: 0, requires_bi: 0, cycle_result: null,
	indicator_state: {}, daily_indicators: {}, indicator_rows: [], missing: ["cycle_result"], ...over});
function flow({roles = ["TC R02"], functions = ["STERI_LOAD", "STERI_UNLOAD"], unload = [], bi = [], ctx = context(),
		replies = {}} = {}) {
	const station = makeStation();
	station.station = "TR-005";
	station.stationInfo = {functions};
	station.session = {token: "tok", roles};
	station.form = element();
	station.banner = element();
	station.root = element();
	station.revealNotice = () => {};
	station.setOffline = (offline) => station.screen.setOffline(offline);
	station.states = [];
	station.setState = (state, html) => { station.state = state; station.html = html; station.states.push(state); };
	station.queues = {unload, bi};
	station.ctx = ctx;
	station.calls = [];
	station.rpcRead = async () => ({ok: true, running: []});
	station.rpc = async (method, args) => {
		station.calls.push({method, args});
		if (replies[method]) return replies[method](args);
		if (method === "tracecore.v1.lookup.batches") {
			if (station.queueError) throw Object.assign(new Error("x"), {status: 500});
			return {ok: true, items: station.queues[args.purpose] || []};
		}
		if (method === "tracecore.v1.release.context") return {ok: true, load: station.ctx};
		if (method === "tracecore.v1.load.complete") return {
			load: LOAD, packs: ["CY-1"], pack_rows: [{cycle_id: "CY-1"}], rejected: [], qr_png_b64: "QQ==",
			print: {status: "Waiting", print_job: "PJ-1", warning: {code: "NO_PRINTER_AT_STATION"}}};
		if (method === "tracecore.v1.load.data_context") return {ok: true, load: {...station.ctx,
			parameter_schema: [], prefill: {}, params: [], machine_alerts: null, equipment: {name: MACHINE}}};
		if (method === "tracecore.v1.load.manual_data") {
			station.ctx = {...station.ctx, status: "Cycle Complete", data_complete: 1};
			return {ok: true, status: "Cycle Complete", needs_review: 0};
		}
		if (method === "tracecore.v1.release.cycle_result") {
			station.ctx = {...station.ctx, cycle_result: "Pass", missing: []};
			return {ok: true};
		}
		if (method === "tracecore.v1.station.verify_pin") return {ok: true, proof: "PROOF"};
		if (method === "tracecore.v1.release.release") return {ok: true, load: LOAD,
			status: station.ctx.requires_bi ? "Quarantine" : "Released", sets: ["S1"]};
		if (method === "tracecore.v1.release.bi_result") return {ok: true, load: LOAD, status: "Released"};
		if (method === "tracecore.v1.release.reject") return {ok: true, load: LOAD, status: "Failed"};
		return {ok: true};
	};
	const t5 = new T5Load(station);
	station.screen = t5;
	return {station, t5, screens: () => station.screen};
}
const loaded = (t5) => {
	t5.load = {machine: {name: MACHINE, equipment_name: "May"}, programs: [{program_code: "P", program_name: "P"}],
		program: "P", priority: false, packs: [{cycle_id: "CY-1", set_id: "S1"}]};
};
const stepOf = (html) => {
	const m = /aria-current="step"[^>]*data-step="(\\d)"|data-step="(\\d)"[^>]*aria-current="step"/.exec(html);
	return m ? Number(m[1] || m[2]) : null;
};
const count = (html, text) => html.split(text).length - 1;
"""


def t5_run(testcase, body):
	return run_js(
		testcase,
		# thứ tự như hook page_js: chương trình theo loại bộ (A-110) và vật tư (A-111) nạp trước T5
		[ERR, "public/js/station_program_match.js", "public/js/station_consumables.js", T5, T5B],
		[[], [], [], ["T5Load", "t5DefaultStep"], ["T5Release"]],
		FAKE_STATION + T5_FLOW + body,
	)


class TestT5DefaultStep(FrappeTestCase):
	"""Bước mặc định suy từ dữ liệu mẻ, không lưu theo tab."""

	def test_station_that_can_load_always_opens_on_step_one(self):
		out = t5_run(
			self,
			"""
			emit(t5DefaultStep({unload: [row("B", "M1", "Cycle Complete")], bi: [row("C", "M1", "Quarantine")]}));
			""",
		)
		self.assertEqual(out, 1)

	def test_step_comes_from_the_data(self):
		out = t5_run(
			self,
			"""
			const running = [row("A", "M1", "Running")];
			const waiting = [row("B", "M1", "Cycle Complete")];
			const release = [row("C", "M1", "Cycle Complete", true)];
			const quarantine = [row("D", "M1", "Quarantine")];
			emit({
				nothing: t5DefaultStep({unload: [], bi: []}),
				draft: t5DefaultStep({draft: true, unload: waiting, bi: quarantine}),
				running: t5DefaultStep({unload: running, bi: [], canLoad: false}),
				waiting: t5DefaultStep({unload: waiting, bi: quarantine, canLoad: false}),
				release: t5DefaultStep({unload: release, bi: [], canLoad: false}),
				quarantine: t5DefaultStep({unload: [], bi: quarantine, canLoad: false}),
				bi_before_running: t5DefaultStep({unload: running, bi: quarantine, canLoad: false}),
			});
			""",
		)
		self.assertEqual(
			out,
			{
				"nothing": 1,
				"draft": 1,
				"running": 2,
				"waiting": 2,
				"release": 2,
				"quarantine": 3,
				"bi_before_running": 3,
			},
		)

	def test_opening_the_screen_stays_on_load_step_until_a_step_is_chosen(self):
		out = t5_run(
			self,
			"""
			const {station, t5} = flow({bi: [row("ME-261101-07", "M1", "Quarantine", true, 1)]});
			t5.show();
			await flush();
			const first = {step: stepOf(station.html), screen: station.screen === t5 ? "load" : "release"};
			station.screen.onAction("t5-step", {dataset: {step: "3"}});
			await flush();
			emit({first, step: stepOf(station.html), moved: station.screen !== t5});
			""",
		)
		self.assertEqual(out["first"], {"step": 1, "screen": "load"})  # A-108
		self.assertEqual(out["step"], 3)
		self.assertTrue(out["moved"])


class TestT5StepFlow(FrappeTestCase):
	"""Chạy trọn một mẻ không chọn tab: nạp → dỡ → BI (tiêu chí nghiệm thu #1846)."""

	def test_three_step_chips_replace_the_tabs_and_daily_test_stays_a_link(self):
		out = t5_run(
			self,
			"""
			const {station, t5} = flow();
			t5.stepSettled = true;
			t5.show();
			await flush();
			const one = station.html;
			t5.goStep(2);
			await flush();
			const two = station.html;
			station.screen.onAction("t5-step", {dataset: {step: "3"}});
			await flush();
			emit({one, two, three: station.html});
			""",
		)
		for number, html in enumerate((out["one"], out["two"], out["three"]), 1):
			with self.subTest(step=number):
				self.assertEqual(html.count('data-action="t5-step"'), 3)
				self.assertIn(f'data-step="{number}"', html)
				self.assertEqual(html.count('aria-current="step"'), 1)
				self.assertIn('data-action="t5-daily-test"', html)
				self.assertNotIn('data-action="t5-mode"', html)
				self.assertNotIn('data-action="t5b-mode"', html)
				self.assertNotIn('data-action="t5-release"', html)
				self.assertEqual(html.count("tc-t5-instruction"), 1)
		self.assertIn("Load sterilizer", out["one"])
		self.assertIn("Unload and release", out["one"])
		self.assertIn("Read BI", out["one"])
		# bước đã qua có dấu, không chỉ bằng màu
		self.assertIn("&#10003;", out["two"])
		self.assertIn("is-done", out["three"])

	def test_load_complete_hides_the_block_and_opens_that_load_without_a_scan(self):
		out = t5_run(
			self,
			"""
			const {station, t5} = flow();
			t5.stepSettled = true;
			loaded(t5);
			t5.show();
			const placeholder1 = station.input.placeholder;
			t5.onAction("t5-complete", {dataset: {}});
			await flush();
			const open = station.calls.find((call) => call.method === "tracecore.v1.release.context");
			emit({html: station.html, step: stepOf(station.html), isRelease: station.screen !== t5, args: open && open.args,
				load: t5.load, placeholder1, placeholder2: station.input.placeholder});
			""",
		)
		self.assertTrue(out["isRelease"])
		self.assertEqual(out["step"], 2)
		self.assertIsNone(out["load"])
		self.assertNotIn("t5-complete", out["html"])
		self.assertNotIn("tc-t2-machine", out["html"])
		self.assertNotIn("tc-t2-sets", out["html"])
		self.assertEqual(out["args"]["load"], "ME-261101-01")
		self.assertEqual(out["args"]["equipment_raw"], "TB-0014")
		self.assertEqual(out["args"]["load_raw"], "ME-261101-01")
		# không quét thì ghi vết Manual Entry, không giả là đã quét
		self.assertEqual(out["args"]["entry_mode"], "Manual")
		self.assertTrue(out["args"]["manual_reason"])
		# thẻ mã mẻ, nhãn và cảnh báo in vẫn thấy sau khi chuyển bước (A-99, A-101)
		self.assertIn("tc-t2-done", out["html"])
		self.assertIn("tc-label-qr", out["html"])
		self.assertIn("No printer at this station", out["html"])
		self.assertNotEqual(out["placeholder1"], out["placeholder2"])

	def test_station_without_unload_stays_on_step_one_with_the_result(self):
		out = t5_run(
			self,
			"""
			const {station, t5} = flow({functions: ["STERI_LOAD"]});
			t5.stepSettled = true;
			loaded(t5);
			t5.onAction("t5-complete", {dataset: {}});
			await flush();
			emit({same: station.screen === t5, html: station.html,
				opened: station.calls.some((call) => call.method === "tracecore.v1.release.context")});
			""",
		)
		self.assertTrue(out["same"])
		self.assertFalse(out["opened"])
		self.assertIn("tc-t2-done", out["html"])

	def test_whole_load_with_bi_runs_without_choosing_a_tab(self):
		out = t5_run(
			self,
			"""
			const {station, t5} = flow({ctx: context({requires_bi: 1})});
			t5.stepSettled = true;
			loaded(t5);
			t5.onAction("t5-complete", {dataset: {}});
			await flush();
			const steps = [stepOf(station.html)];
			const noData = station.html;
			// dữ liệu chu trình nằm trong bước 2, không phải quét lại
			station.screen.onAction("t5b-open-data", {dataset: {}});
			await flush();
			steps.push(stepOf(station.html));
			const form = station.html;
			t5.form.confirmed = true;
			t5.form.card = "THE";
			t5.onAction("t5-save-data", {dataset: {}});
			await flush();
			steps.push(stepOf(station.html));
			const release = station.screen;
			const afterData = station.html;
			release.form.result = "Pass";
			release.form.confirmed = true;
			release.onAction("t5b-record-result", {dataset: {}});
			await flush();
			const ready = station.html;
			release.form.pin = "123456";
			release.onAction("t5b-release", {dataset: {}});
			await flush();
			steps.push(stepOf(station.html));
			const bi = station.html;
			const scansAtBi = release.biLoad;
			release.onAction("t5b-bi-result", {dataset: {value: "Pass"}});
			release.onAction("t5b-bi-record", {dataset: {}});
			await flush();
			steps.push(stepOf(station.html));
			const sent = station.calls.find((call) => call.method === "tracecore.v1.release.bi_result");
			emit({steps, noData, form, afterData, ready, bi, scansAtBi, sent: sent.args, end: station.html,
				endOnLoad: station.screen === t5, scanned: station.calls.filter((c) => c.method === "tracecore.v1.load.data_scan").length});
			""",
		)
		self.assertEqual(out["steps"], [2, 2, 2, 3, 1])
		self.assertEqual(out["scanned"], 0)
		self.assertIn('data-action="t5b-open-data"', out["noData"])
		self.assertIn("tc-t2-form", out["form"])
		self.assertIn("Manual cycle data saved and confirmed", out["afterData"])
		self.assertIn("ME-261101-01", out["bi"])
		self.assertEqual(out["scansAtBi"], "ME-261101-01")
		self.assertEqual(out["sent"]["load"], "ME-261101-01")
		self.assertEqual(out["sent"]["result"], "Pass")
		self.assertEqual(out["sent"]["entry_mode"], "Manual")
		self.assertTrue(out["endOnLoad"])
		self.assertIn("released", out["end"])

	def test_release_without_bi_goes_back_to_loading(self):
		out = t5_run(
			self,
			"""
			const {station, t5} = flow({ctx: context({data_complete: 1, cycle_result: "Pass", missing: []})});
			t5.stepSettled = true;
			t5.goStep(2, {load: LOAD, equipment: MACHINE});
			await flush();
			const release = station.screen;
			release.form.pin = "123456";
			release.onAction("t5b-release", {dataset: {}});
			await flush();
			const sent = station.calls.find((call) => call.method === "tracecore.v1.release.release");
			emit({step: stepOf(station.html), html: station.html, onLoad: station.screen === t5, proof: sent.args.pin_proof || null});
			""",
		)
		self.assertEqual(out["step"], 1)
		self.assertTrue(out["onLoad"])
		self.assertIsNone(out["proof"])  # A-106: trong dải không cần PIN
		self.assertIn("released", out["html"])

	def test_technician_waits_at_step_two_then_finish_returns_to_step_one(self):
		# A-106: chỉ còn với mẻ Cần xem xét do sự cố máy
		out = t5_run(
			self,
			"""
			const {station, t5} = flow({roles: ["TC R05"],
				ctx: context({data_complete: 1, cycle_result: "Pass", missing: [], status: "Cycle Complete",
					needs_review: 1, release_rule: "supervisor"})});
			t5.stepSettled = true;
			t5.goStep(2, {load: LOAD, equipment: MACHINE});
			await flush();
			const waiting = station.html;
			const step = stepOf(waiting);
			station.screen.onAction("t5b-finish", {dataset: {}});
			await flush();
			emit({waiting, step, end: stepOf(station.html), html: station.html, onLoad: station.screen === t5});
			""",
		)
		self.assertEqual(out["step"], 2)
		self.assertIn('data-action="t5b-finish"', out["waiting"])
		self.assertNotIn("tc-t5b-pin", out["waiting"])
		self.assertNotIn("t5b-reject", out["waiting"])
		self.assertEqual(out["end"], 1)
		self.assertTrue(out["onLoad"])
		self.assertIn("is waiting for the CSSD supervisor", out["html"])

	def test_reject_goes_back_to_loading(self):
		out = t5_run(
			self,
			"""
			const {station, t5} = flow({ctx: context({data_complete: 1, cycle_result: "Fail", missing: ["cycle_result"]})});
			t5.stepSettled = true;
			t5.goStep(2, {load: LOAD, equipment: MACHINE});
			await flush();
			const before = station.html;
			station.screen.onAction("t5b-reject", {dataset: {}});
			await flush();
			emit({before, step: stepOf(station.html), html: station.html});
			""",
		)
		self.assertIn('data-action="t5b-reject"', out["before"])
		self.assertEqual(out["step"], 1)
		self.assertIn("tc-alert-warn", out["html"])

	def test_one_primary_action_per_stage(self):
		out = t5_run(
			self,
			"""
			const stages = {
				data: context(),
				result: context({data_complete: 1}),
				indicator: context({data_complete: 1, cycle_result: "Pass", indicator_state: {chemical_class_5: "Missing"},
					missing: ["chemical_class_5"]}),
				release: context({data_complete: 1, cycle_result: "Pass", indicator_state: {chemical_class_5: "Pass"}, missing: []}),
				incubate: context({data_complete: 1, cycle_result: "Pass", requires_bi: 1, missing: [],
					indicator_state: {biological: "Missing"}}),
				incubating: context({data_complete: 1, cycle_result: "Pass", requires_bi: 1, missing: [],
					indicator_state: {biological: "Pending"}}),
			};
			const out = {};
			for (const [name, ctx] of Object.entries(stages)) {
				const {station, t5} = flow({ctx});
				t5.stepSettled = true;
				t5.goStep(2, {load: LOAD, equipment: MACHINE});
				await flush();
				out[name] = station.html;
			}
			emit(out);
			""",
		)
		expected = {
			"data": "t5b-open-data",
			"result": "t5b-record-result",
			"indicator": "t5b-record-ind",
			"release": "t5b-release",
			"incubate": "t5b-record-ind",  # mẻ có BI chưa ủ: vào cách ly sẽ không đọc được (BI_NOT_PENDING)
			"incubating": "t5b-release",
		}
		for stage, action in expected.items():
			with self.subTest(stage=stage):
				html = out[stage]
				self.assertEqual(html.count("tc-btn-primary"), 1, html)
				self.assertRegex(html, rf'tc-btn-primary"[^>]*data-action="{action}"')
		# chưa có dữ liệu chu trình thì chưa hiện kết quả, chỉ thị, giải phóng; R02 vẫn loại được mẻ
		self.assertNotIn("t5b-record-result", out["data"])
		self.assertNotIn("tc-t5b-pin", out["data"])
		self.assertIn("t5b-reject", out["data"])
		self.assertIn("t5b-refresh", out["data"])
		# mẻ đã có dữ liệu vẫn sửa được dữ liệu chu trình (thay tab Dữ liệu chu trình)
		self.assertIn("t5b-open-data", out["result"])

	def test_technician_must_start_the_incubation_before_finish(self):
		out = t5_run(
			self,
			"""
			const {station, t5} = flow({roles: ["TC R05"], ctx: context({data_complete: 1, cycle_result: "Pass",
				requires_bi: 1, missing: [], indicator_state: {biological: "Missing"}})});
			t5.stepSettled = true;
			t5.goStep(2, {load: LOAD, equipment: MACHINE});
			await flush();
			emit(station.html);
			""",
		)
		self.assertNotIn("t5b-finish", out)
		self.assertEqual(out.count("tc-btn-primary"), 1)
		self.assertRegex(out, r'tc-btn-primary"[^>]*data-action="t5b-record-ind"')

	def test_another_load_can_be_picked_from_the_lists_and_back_keeps_the_load(self):
		out = t5_run(
			self,
			"""
			const unload = [row("ME-261101-01", "TB-0014", "Running"), row("ME-261101-02", "TB-0015", "Cycle Complete"),
				row("ME-261101-03", "TB-0016", "Cycle Complete", true)];
			const {station, t5} = flow({unload, bi: [row("ME-261101-04", "TB-0017", "Quarantine", true, 1)]});
			t5.stepSettled = true;
			await t5.loadQueues(true);
			t5.goStep(2);
			await flush();
			const lists = station.html;
			const release = station.screen;
			release.onAction("t5b-pick", {dataset: {load: "ME-261101-02", equipment: "TB-0015"}});
			await flush();
			const picked = station.calls.filter((c) => c.method === "tracecore.v1.release.context").pop().args;
			const opened = station.html;
			release.onAction("t5-step", {dataset: {step: "1"}});
			await flush();
			const counts = station.html;
			t5.onAction("t5-step", {dataset: {step: "2"}});
			await flush();
			const again = release.scans.load_raw;
			release.onAction("t5b-reset", {dataset: {}});
			emit({lists, picked, opened, counts, again, list: station.html});
			""",
		)
		self.assertIn("Loads waiting to unload (2)", out["lists"])
		self.assertIn("Loads waiting for release (1)", out["lists"])
		self.assertEqual(out["lists"].count('data-action="t5b-pick"'), 3)
		self.assertEqual(out["picked"]["load"], "ME-261101-02")
		self.assertEqual(out["picked"]["equipment_raw"], "TB-0015")
		self.assertEqual(out["picked"]["entry_mode"], "Manual")
		self.assertTrue(out["picked"]["manual_reason"])
		self.assertIn('data-action="t5b-reset"', out["opened"])
		# đếm theo trạng thái ngay trên thanh bước, thấy được khi đang ở bước khác
		self.assertIn("(3)", out["counts"])
		self.assertIn("(1)", out["counts"])
		self.assertEqual(out["again"], "ME-261101-02")
		self.assertIn("Loads waiting to unload (2)", out["list"])

	def test_scanning_uses_the_known_lists_and_a_free_machine_starts_loading(self):
		out = t5_run(
			self,
			"""
			const unload = [row("ME-261101-01", "TB-0014", "Running")];
			const {station, t5} = flow({unload, replies: {
				"tracecore.v1.load.create": () => ({equipment: {name: "TB-0099", equipment_name: "May"}, programs: []}),
			}});
			t5.stepSettled = true;
			await t5.loadQueues(true);
			t5.goStep(2);
			await flush();
			const release = station.screen;
			await release.scan("ME-261101-01");
			await flush();
			const byLoad = station.calls.filter((c) => c.method === "tracecore.v1.release.context").pop().args;
			const pickKnown = release.pickCodes({id: "ME-261101-01", equipment: "TB-0014"});
			release.onAction("t5b-reset", {dataset: {}});
			await release.scan("TB-0014");
			await flush();
			const byMachine = station.calls.filter((c) => c.method === "tracecore.v1.release.context").pop().args;
			release.onAction("t5b-reset", {dataset: {}});
			await release.scan("TB-0099");
			await flush();
			emit({byLoad, byMachine, pickKnown, onLoad: station.screen === t5, machine: t5.load && t5.load.machine.name,
				step: stepOf(station.html)});
			""",
		)
		self.assertEqual(out["byLoad"]["equipment_raw"], "TB-0014")
		self.assertEqual(out["byLoad"]["load_raw"], "ME-261101-01")
		self.assertNotIn("entry_mode", out["byLoad"])  # có quét mã mẻ thật
		self.assertEqual(out["byMachine"]["load_raw"], "ME-261101-01")
		self.assertEqual(out["pickKnown"], ["ME-261101-01"])
		self.assertTrue(out["onLoad"])
		self.assertEqual(out["machine"], "TB-0099")
		self.assertEqual(out["step"], 1)

	def test_machine_busy_is_still_shown_on_step_one(self):
		out = t5_run(
			self,
			"""
			const {station, t5} = flow({replies: {"tracecore.v1.load.create": () => ({ok: false, error: {
				code: "EQUIPMENT_BUSY", title: "May ban", reason: "R", action: "A"}})}});
			t5.stepSettled = true;
			await t5.scan("TB-0014");
			await flush();
			emit({html: station.html, step: stepOf(station.html), load: t5.load, state: station.state});
			""",
		)
		self.assertEqual(out["step"], 1)
		self.assertIsNone(out["load"])
		self.assertEqual(out["state"], "error")
		self.assertIn("May ban", out["html"])

	def test_daily_test_returns_to_the_step_it_was_opened_from(self):
		out = t5_run(
			self,
			"""
			const {station, t5} = flow();
			t5.stepSettled = true;
			t5.goStep(3);
			await flush();
			const release = station.screen;
			const daily = {back: t5, reset() {}, show() {}};
			t5.dailyTestScreen = daily;
			T5Load.prototype.openDailyTest = function () { station.screen = daily; };
			release.onAction("t5-daily-test", {dataset: {}});
			emit({opened: station.screen === daily, backIsRelease: daily.back === release});
			""",
		)
		self.assertTrue(out["opened"])
		self.assertTrue(out["backIsRelease"])

	def test_all_four_states(self):
		out = t5_run(
			self,
			"""
			const out = {};
			const one = flow();
			one.t5.stepSettled = true;
			one.t5.goStep(2);
			out.loading = {state: one.station.state, html: one.station.html};
			await flush();
			out.empty = {state: one.station.state, html: one.station.html};
			const two = flow();
			two.t5.stepSettled = true;
			two.station.queueError = true;
			two.t5.goStep(3);
			await flush();
			out.error = {state: two.station.state, html: two.station.html};
			two.station.queueError = false;
			two.station.screen.onAction("retry", {dataset: {}});
			await flush();
			out.retried = {state: two.station.state};
			const three = flow();
			three.t5.stepSettled = true;
			three.t5.goStep(2);
			await flush();
			three.station.screen.setOffline(true);
			out.offline = {state: three.station.state, html: three.station.html};
			emit(out);
			""",
		)
		self.assertEqual(out["loading"]["state"], "loading")
		self.assertIn("tc-loading", out["loading"]["html"])
		self.assertEqual(out["empty"]["state"], "empty")
		self.assertIn("No load is waiting.", out["empty"]["html"])
		self.assertEqual(out["error"]["state"], "error")
		self.assertIn('data-action="retry"', out["error"]["html"])
		self.assertEqual(out["retried"]["state"], "empty")
		self.assertEqual(out["offline"]["state"], "offline")
		self.assertIn("Station offline", out["offline"]["html"])
		for state in ("loading", "empty", "error", "offline"):
			self.assertIn('data-action="t5-step"', out[state]["html"])  # thanh bước luôn thấy


class TestT5ReadBiMessages(FrappeTestCase):
	"""T5-11: không báo đỏ trước khi thao tác, một dòng hướng dẫn."""

	OPEN = """
	const {station, t5} = flow({bi: [row(LOAD, MACHINE, "Quarantine", true, 1)]});
	t5.stepSettled = true;
	await t5.loadQueues(true);
	t5.goStep(3);
	await flush();
	const release = station.screen;
	"""

	def test_no_red_alert_and_one_instruction_before_any_action(self):
		out = t5_run(
			self,
			self.OPEN
			+ """
			const list = {html: station.html, state: station.state};
			release.onAction("t5b-pick", {dataset: {load: LOAD, equipment: MACHINE}});
			await flush();
			emit({list, chosen: {html: station.html, state: station.state}, form: station.form.classList.contains("is-error")});
			""",
		)
		for name in ("list", "chosen"):
			with self.subTest(view=name):
				html = out[name]["html"]
				self.assertNotIn("tc-alert-error", html)
				self.assertNotEqual(out[name]["state"], "error")
				self.assertEqual(html.count("tc-t5-instruction"), 1)
				self.assertEqual(html.count("Scan the QR code on the load label"), 1 if name == "list" else 0)
		chosen = out["chosen"]["html"]
		self.assertNotIn("is not chosen", chosen)
		self.assertIn("Negative (Pass)", chosen)
		self.assertEqual(chosen.count("tc-btn-primary"), 1)
		self.assertRegex(chosen, r'tc-btn-primary"[^>]*data-action="t5b-bi-record"')

	def test_error_only_after_pressing_record_and_gone_after_choosing(self):
		out = t5_run(
			self,
			self.OPEN
			+ """
			release.onAction("t5b-pick", {dataset: {load: LOAD, equipment: MACHINE}});
			await flush();
			release.onAction("t5b-bi-record", {dataset: {}});
			await flush();
			const pressed = {html: station.html, state: station.state,
				sent: station.calls.some((c) => c.method === "tracecore.v1.release.bi_result")};
			release.onAction("t5b-bi-result", {dataset: {value: "Fail"}});
			emit({pressed, chosen: station.html, state: station.state});
			""",
		)
		self.assertFalse(out["pressed"]["sent"])
		self.assertEqual(out["pressed"]["state"], "error")
		self.assertEqual(out["pressed"]["html"].count("tc-alert-error"), 1)
		self.assertIn("Biological indicator result is not chosen", out["pressed"]["html"])
		self.assertNotIn("tc-alert-error", out["chosen"])
		self.assertNotEqual(out["state"], "error")

	def test_another_load_clears_the_chosen_result(self):
		out = t5_run(
			self,
			self.OPEN
			+ """
			release.onAction("t5b-pick", {dataset: {load: LOAD, equipment: MACHINE}});
			await flush();
			release.onAction("t5b-bi-result", {dataset: {value: "Pass"}});
			release.onAction("t5b-reset", {dataset: {}});
			emit({biLoad: release.biLoad, biResult: release.biResult, html: station.html});
			""",
		)
		self.assertEqual(out["biLoad"], "")
		self.assertEqual(out["biResult"], "")
		self.assertIn('data-action="t5b-pick"', out["html"])


class TestT5StepTranslations(FrappeTestCase):
	def test_strings_of_both_t5_scripts_have_a_vietnamese_translation(self):
		import re

		with open(
			frappe.get_app_path("tracecore", "translations", "vi.csv"), encoding="utf-8", newline=""
		) as handle:
			known = {row[0] for row in csv.reader(handle) if row}
		for path in (T5, T5B):
			with open(frappe.get_app_path("tracecore", *path.split("/")), encoding="utf-8") as handle:
				sources = re.findall(r'__\(\s*"((?:[^"\\]|\\.)*)"', handle.read())
			self.assertEqual([text for text in sources if text not in known], [], path)


# Mọi màn trạm tự tải dữ liệu khi mở: (file, tên lớp). LinenIssue kế thừa LinenCollect nên nạp sau.
LOAD_SCREENS = [
	("public/js/station_t4.js", "T4Packing"),
	("public/js/station_t2.js", "T2Wash"),
	("public/js/station_t1.js", "T1Receiving"),
	("public/js/station_t3.js", "T3Assembly"),
	("public/js/station_t5.js", "T5Load"),
	("public/js/station_t5b.js", "T5Release"),
	("public/js/station_daily_test.js", "DailyTestScreen"),
	("public/js/station_t6.js", "T6Storage"),
	("public/js/station_t7.js", "T7Issue"),
	("public/js/station_t8.js", "T8Usage"),
	("public/js/tc_weigh_line.js", None),
	("public/js/station_linen.js", "LinenCollect"),
	("public/js/station_laundry.js", "LaundryBatch"),
	("public/js/station_linen_issue.js", "LinenIssue"),
	("public/js/station_waste.js", "WasteCollect"),
	("public/js/station_waste_store.js", "WasteStore"),
	("public/js/station_waste_handover.js", "WasteHandoverScreen"),
]
# Máy chủ trả lỗi cố định; đo số lần gọi của từng RPC và màn cuối cùng sau khi mọi promise đã xong
FAILING_STATION = """
// station.js dùng frappe.utils.escape_html (stub trong harness): đọc được chữ trên màn
globalThis.esc = (value) => String(value === null || value === undefined ? "" : value);
const settle = async () => { for (let i = 0; i < 400; i++) await null; };
const failingStation = (failure) => {
	const calls = {};
	const states = [];
	const base = {
		result: element(), input: element(), form: element(), banner: element(), root: element(),
		session: {roles: ["TC R02"], token: "t"}, sessionVersion: 1, station: "TR-007",
		listen() {}, isOffline: () => false, focus() {}, setOffline() {}, offerNextStation() {},
		setState(state, html) { states.push({state, html}); },
		renderLoading() { states.push({state: "loading", html: ""}); },
		businessButtons: () => "",
		failureCause: () => "Cause: refused by the server",
		calls, states,
		rpc(method) {
			calls[method] = (calls[method] || 0) + 1;
			// vòng lặp thật không bao giờ dừng: ngắt để test báo fail thay vì treo Node
			if (calls[method] > 20) return new Promise(() => {});
			return failure.body ? Promise.resolve(failure.body) : Promise.reject(failure.error);
		},
	};
	base.rpcRead = base.rpc;
	return new Proxy(base, { get: (t, key) => (key in t ? t[key] : stub()) });
};
const openScreen = async (Screen, failure) => {
	const station = failingStation(failure);
	const screen = new Screen(station);
	screen.show();
	await settle();
	const last = station.states[station.states.length - 1] || {};
	return {calls: station.calls, state: last.state, html: last.html || ""};
};
"""
FAILURES = {
	"403": "{error: {status: 403}}",
	"500": "{error: {status: 500}}",
	"refused": """{body: {ok: false, error: {code: "X", title: "Refused", reason: "Refused by rule", action: "Ask"}}}""",
}


class TestLoadFailureDoesNotLoop(FrappeTestCase):
	"""Lỗi tải khi mở màn: đúng một lần gọi mỗi RPC, không tự tải lại từ show() (T7 từng gọi >1500 lần trong 7 giây)."""

	def open_all(self, failure):
		files = ["ui/page/station/station.js", ERR, *[path for path, _name in LOAD_SCREENS]]
		names = [[], [], *[[name] if name else [] for _path, name in LOAD_SCREENS]]
		classes = ", ".join(f"{name}: {name}" for _path, name in LOAD_SCREENS if name)
		return run_js(
			self,
			files,
			names,
			FAILING_STATION
			+ f"""
			const screens = {{{classes}}};
			const out = {{}};
			for (const [name, Screen] of Object.entries(screens)) out[name] = await openScreen(Screen, {failure});
			emit(out);
			""",
		)

	def test_each_screen_calls_each_rpc_once_after_a_failed_load(self):
		for label, failure in FAILURES.items():
			out = self.open_all(failure)
			self.assertEqual({name for _path, name in LOAD_SCREENS if name}, set(out))
			for name, seen in out.items():
				for method, count in seen["calls"].items():
					# T5 đọc hai danh sách mẻ bằng một RPC (dỡ mẻ, BI)
					limit = 2 if method == "tracecore.v1.lookup.batches" else 1
					with self.subTest(failure=label, screen=name, method=method):
						self.assertLessEqual(count, limit)

	def test_t7_shows_the_cause_and_a_retry_button_inline(self):
		for label, reason in (("403", "cannot issue packs"), ("500", "could not process")):
			seen = self.open_all(FAILURES[label])["T7Issue"]
			with self.subTest(failure=label):
				self.assertEqual(seen["state"], "error")
				self.assertIn(reason, seen["html"])
				self.assertIn('data-action="retry"', seen["html"])

	def test_t7_retry_loads_once_more_and_recovers(self):
		out = run_js(
			self,
			[ERR, "public/js/station_t7.js"],
			[[], ["T7Issue"]],
			FAILING_STATION
			+ """
			const failure = {error: {status: 403}};
			const station = failingStation(failure);
			const t7 = new T7Issue(station);
			t7.show();
			await settle();
			const first = station.calls["tracecore.v1.issue.departments"];
			failure.error = null;
			failure.body = {ok: true, departments: [{name: "K1", department_name: "Khoa 1", shortage: []}]};
			t7.retry();
			await settle();
			const last = station.states[station.states.length - 1];
			emit({first, second: station.calls["tracecore.v1.issue.departments"], state: last.state, html: last.html});
			""",
		)
		self.assertEqual(out["first"], 1)
		self.assertEqual(out["second"], 2)
		self.assertEqual(out["state"], "result")
		self.assertIn('data-dept="K1"', out["html"])

	def test_t7_failed_list_never_claims_there_are_no_departments(self):
		seen = self.open_all(FAILURES["500"])["T7Issue"]
		self.assertNotIn("No department is available", seen["html"])

	def test_t2_failed_overview_says_why_and_offers_reload(self):
		seen = self.open_all(FAILURES["403"])["T2Wash"]
		self.assertIn("Cause: refused by the server", seen["html"])
		self.assertIn('data-action="t2-overview-retry"', seen["html"])


class TestT5OutOfRangeScreen(FrappeTestCase):
	"""A-106: màn T5 theo quy tắc máy chủ trả về; T2 giữ nguyên."""

	def render(self, roles, **ctx):
		return run_js(
			self,
			[ERR, T5, "public/js/station_t5b.js"],
			[[], ["T5Load"], ["T5Release"]],
			FAKE_STATION
			+ f"""
			const station = makeStation();
			station.session = {{token: "tok", roles: {roles!r}}};
			const screen = new T5Release(station, {{}});
			screen.ctx = Object.assign({{load: "ME-1", data_complete: 1, cycle_result: "Pass", missing: [],
				indicator_state: {{}}, params: [{{parameter_name: "Temperature", value: 150, outside_range: 1}}],
				out_of_range_names: ["Temperature"], release_rule: "head"}}, {ctx!r});
			emit(screen.releaseHtml(screen.ctx, []));
			""",
		)

	def test_r02_and_technician_see_why_and_cannot_release(self):
		for role in ("TC R02", "TC R05"):
			with self.subTest(role=role):
				html = self.render([role])
				self.assertIn("Head of KSNK approval is needed", html)
				self.assertIn("Temperature", html)
				self.assertNotIn("t5b-release", html)
				self.assertNotIn("tc-t5b-pin", html)

	def test_r01_gets_pin_reason_and_button(self):
		html = self.render(["TC R01"])
		for shown in ("tc-t5b-pin", "tc-t5b-out-reason", 'data-action="t5b-release"'):
			self.assertIn(shown, html)

	def test_form_messages_differ_between_t5_and_t2(self):
		read = lambda path: open(frappe.get_app_path("tracecore", path), encoding="utf-8").read()  # noqa: E731
		self.assertIn("a Pass needs head of KSNK approval", read(T5))
		self.assertNotIn("a Pass is not allowed", read(T5))
		self.assertIn("a Pass is not allowed", read(T2))

	def test_vi_message_names_the_head(self):
		path = frappe.get_app_path("tracecore", "translations", "vi.csv")
		rows = {row[0]: row[1] for row in csv.reader(open(path, encoding="utf-8")) if len(row) > 1}
		self.assertEqual(
			rows["Head of KSNK approval is needed because the cycle data is outside the range: {0}"],
			"Cần trưởng khoa duyệt vì dữ liệu chu trình ngoài dải: {0}",
		)


PHOTO = "public/js/station_photo.js"
PHOTO_STATION = """
const calls = [];
let reply = () => ({ok: true, file_url: "/private/files/SS-1-abc.jpg"});
const station = {
	station: "TR-005", sessionVersion: 1,
	async rpc(method, args, key) { calls.push({method, args, key}); return reply(); },
};
TcStationPhoto.shrink = async () => "QUJD";
const file = {name: "chart.jpg"};
const fail = (props) => () => { throw Object.assign(new Error("x"), props); };
"""


class TestStationPhoto(FrappeTestCase):
	"""A-159 (ticket 13/11/2026): ảnh màn trạm tải qua phiên thẻ; 401/403 báo phiên hết, không báo kiểm tra kết nối."""

	def run_photo(self, body, files=(PHOTO,), names=(["TcStationPhoto"],)):
		return run_js(self, list(files), list(names), PHOTO_STATION + body)

	def test_upload_calls_the_card_session_rpc_with_an_idempotency_key(self):
		out = self.run_photo("emit({result: await TcStationPhoto.upload(station, file), calls});")
		self.assertEqual(out["result"], {"file_url": "/private/files/SS-1-abc.jpg"})
		(call,) = out["calls"]
		self.assertEqual(call["method"], "tracecore.v1.station.upload_photo")
		self.assertEqual(call["args"]["station"], "TR-005")
		self.assertEqual(call["args"]["content"], "QUJD")
		self.assertEqual(call["args"]["file_name"], "chart.jpg")
		self.assertTrue(call["args"]["client_ts"])
		self.assertTrue(call["key"])

	def test_403_says_the_login_session_has_ended_not_the_connection(self):
		for status in (401, 403):
			with self.subTest(status=status):
				out = self.run_photo(
					f"reply = fail({{status: {status}}}); emit(await TcStationPhoto.upload(station, file));"
				)
				notice = out["notice"]
				self.assertEqual(notice["variant"], "error")
				self.assertEqual(notice["title"], "Login session has ended")
				self.assertIn("chart.jpg", notice["reason"])
				self.assertIn("Scan your employee card again", notice["action"])
				self.assertNotIn("connection", notice["action"])

	def test_network_failure_still_says_check_the_connection(self):
		out = self.run_photo(
			"reply = fail({offline: true}); emit(await TcStationPhoto.upload(station, file));"
		)
		self.assertEqual(out["notice"]["title"], "Photo could not be attached")
		self.assertIn("No connection to the server", out["notice"]["reason"])
		self.assertEqual(out["notice"]["action"], "Check the connection and choose the photo again.")

	def test_server_error_names_the_status(self):
		out = self.run_photo("reply = fail({status: 500}); emit(await TcStationPhoto.upload(station, file));")
		self.assertIn("Server error (500)", out["notice"]["reason"])
		self.assertNotIn("connection", out["notice"]["action"])

	def test_ended_session_and_business_rejection(self):
		out = self.run_photo(
			"""
			reply = fail({sessionEnded: true});
			const ended = await TcStationPhoto.upload(station, file);
			reply = () => ({ok: false, error: {code: "PHOTO_INVALID", title: "Photo is not valid", reason: "r", action: "a"}});
			const rejected = await TcStationPhoto.upload(station, file);
			TcStationPhoto.shrink = async () => { throw new Error("unreadable"); };
			const unreadable = await TcStationPhoto.upload(station, file);
			emit({ended, rejected, unreadable});
			"""
		)
		self.assertEqual(out["ended"], {"ended": True})  # shell đã hiện màn quét thẻ kèm lý do
		self.assertEqual(out["rejected"]["notice"]["code"], "PHOTO_INVALID")
		self.assertEqual(out["rejected"]["notice"]["variant"], "error")
		self.assertEqual(out["unreadable"]["notice"]["title"], "Photo is not valid")

	def test_daily_test_screen_shows_the_session_message_and_keeps_the_photo_on_success(self):
		out = self.run_photo(
			"""
			const screen = Object.create(DailyTestScreen.prototype);
			Object.assign(screen, {station, form: {}, show() {}});
			const input = {files: [file]};
			reply = fail({status: 403});
			await screen.uploadPhoto(input);
			const refused = {notice: screen.notice, uploading: screen.form.uploading, photo: screen.form.photo || null};
			reply = () => ({ok: true, file_url: "/private/files/SS-1-abc.jpg"});
			await screen.uploadPhoto(input);
			emit({refused, photo: screen.form.photo, notice: screen.notice});
			""",
			files=(PHOTO, DAILY),
			names=(["TcStationPhoto"], ["DailyTestScreen"]),
		)
		self.assertEqual(out["refused"]["notice"]["title"], "Login session has ended")
		self.assertFalse(out["refused"]["uploading"])
		self.assertIsNone(out["refused"]["photo"])
		self.assertEqual(out["photo"], "/private/files/SS-1-abc.jpg")
		self.assertEqual(out["notice"]["variant"], "ok")

	def test_station_screens_no_longer_use_the_desk_upload(self):
		from tracecore import hooks

		scripts = hooks.page_js["station"]
		helper = scripts.index(PHOTO)
		for path in (T2, T3, T5, DAILY):
			with self.subTest(path=path):
				self.assertLess(helper, scripts.index(path))
				with open(frappe.get_app_path("tracecore", *path.split("/")), encoding="utf-8") as handle:
					source = handle.read()
				self.assertNotIn("upload_file", source)
				self.assertIn("TcStationPhoto.upload(this.station, file)", source)
		shell = frappe.get_app_path("tracecore", "ui", "page", "station", "station.js")
		with open(shell, encoding="utf-8") as handle:
			self.assertIn('method === "tracecore.v1.station.upload_photo"', handle.read())

	def test_photo_strings_are_translated(self):
		path = frappe.get_app_path("tracecore", "translations", "vi.csv")
		with open(path, encoding="utf-8") as handle:
			rows = {row[0]: row[1] for row in csv.reader(handle) if len(row) > 1}
		for text in (
			"Login session has ended",
			"The server did not accept the photo {0} for this login.",
			"Scan your employee card again, then choose the photo again.",
			"No connection to the server: the file {0} was not uploaded.",
			"Server error ({0}): the file {1} was not uploaded.",
			"Choose the photo again. If it fails again, call R10.",
			"Photo is not valid",
			"The photo could not be read.",
			"Take the photo again (JPEG, PNG or WebP, up to 5 MB).",
		):
			self.assertTrue(rows.get(text), msg=text)


T8_JS_PATH = "public/js/station_t8.js"


class TestT8RoomAndProcedure(FrappeTestCase):
	"""FEAT-103 (A-167 a1, c1): T8 chọn phòng của khoa và loại hình phẫu thuật, không bắt buộc."""

	def _run(self, body):
		return run_js(
			self,
			[T8_JS_PATH],
			[["T8Usage", "t8StandardCheckText", "t8SurgeonFor"]],
			"const t8 = Object.create(T8Usage.prototype);\nt8.draft = {};\n" + body,
		)

	def test_room_is_a_select_when_the_department_has_rooms_else_free_text(self):
		out = self._run(
			"""t8.options = {rooms: [{name: "P1", department_name: "Phòng mổ 1"}], procedures: []};
			t8.draft = {room_unit: "P1"};
			const withRooms = t8.roomHtml();
			t8.options = {rooms: [], procedures: []};
			emit({withRooms, without: t8.roomHtml(), proc: t8.procedureHtml()});"""
		)
		self.assertIn('<select id="tc-t8-room_unit">', out["withRooms"])
		self.assertIn('value="P1" selected', out["withRooms"])
		self.assertIn('id="tc-t8-room"', out["without"])
		self.assertEqual(out["proc"], "")

	def test_standard_check_text_lists_missing_sets_or_says_complete(self):
		out = self._run(
			"""emit([
				t8StandardCheckText(null),
				t8StandardCheckText({procedure_name: "Mổ lấy thai", missing: []}),
				t8StandardCheckText({procedure_name: "Mổ lấy thai", missing: [{set_name: "Bộ mổ đẻ", missing: 1}]}),
			]);"""
		)
		self.assertIsNone(out[0])
		self.assertIn("Mổ lấy thai", out[1])
		self.assertIn("Bộ mổ đẻ " + chr(0xD7) + "1", out[2])  # dấu nhân dựng bằng chr (RUF001)

	def test_surgeon_card_scan_matches_a_practitioner(self):
		out = self._run(
			"""const list = [{name: "NV-00010", employee_name: "Bs A", card: "THE-BSA"}];
			emit([t8SurgeonFor(list, "the-bsa"), t8SurgeonFor(list, "NV-00010"), t8SurgeonFor(list, "CY-261201-0001")]);"""
		)
		self.assertEqual(out[0]["name"], "NV-00010")
		self.assertEqual(out[1]["name"], "NV-00010")
		self.assertIsNone(out[2])

	def test_surgeon_is_a_select_when_practitioners_exist(self):
		out = self._run(
			"""t8.options = {surgeons: [{name: "NV-00010", employee_name: "Bs A", title: "ThS"}]};
			const withList = t8.surgeonHtml();
			t8.options = {surgeons: []};
			emit({withList, without: t8.surgeonHtml()});"""
		)
		self.assertIn('<select id="tc-t8-surgeon_employee">', out["withList"])
		self.assertIn("ThS Bs A", out["withList"])
		self.assertIn('id="tc-t8-surgeon"', out["without"])
