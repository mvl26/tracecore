"""QR mã lệnh không gắn cạnh nút bước đang mở và bước đã xong (T5: Nạp → Dỡ mẻ → Đọc BI)."""

from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

STATION_JS = "ui/page/station/station.js"
T5_JS = "public/js/station_t5.js"


class TestStepButtonsHaveNoQr(FrappeTestCase):
	def test_t5_marks_current_and_done_steps(self):
		out = run_js(self, [T5_JS], [["t5StepsHtml"]], "emit(t5StepsHtml(2));")
		steps = {n: chunk for n, chunk in ((s[0], s) for s in out.split('data-step="')[1:])}
		self.assertIn("data-no-qr", steps["1"])  # bước Nạp đã xong
		self.assertIn('aria-current="step"', steps["2"])  # bước Dỡ mẻ đang mở
		self.assertNotIn("data-no-qr", steps["3"])  # bước Đọc BI còn quét để sang
		self.assertNotIn("aria-current", steps["3"])

	def test_qr_buttons_skip_current_and_no_qr_buttons(self):
		out = run_js(
			self,
			[STATION_JS],
			[["TraceCoreStation"]],
			"""
			const button = (action, attrs) => ({
				dataset: { action },
				closest: () => null,
				hasAttribute: (name) => name in attrs,
			});
			const buttons = [
				button("t5-step", { "data-no-qr": "" }),
				button("t5-step", { "aria-current": "step" }),
				button("t5-step", {}),
				button("t5-daily-test", {}),
			];
			const self = { root: { querySelectorAll: () => buttons } };
			const kept = TraceCoreStation.prototype.qrButtons.call(self);
			emit(kept.map((b) => buttons.indexOf(b)));
			""",
		)
		self.assertEqual(out, [2, 3])
