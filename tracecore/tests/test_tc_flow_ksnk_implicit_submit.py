"""Form trong khu KSNK chỉ lưu khi bấm nút Lưu thật.

Nhấn Enter trong ô nhập (hoặc máy quét gửi Enter) làm trình duyệt tự gửi form khi chưa điền gì, nên báo "Còn ô bắt
buộc chưa điền" ngay khi vừa mở form.
"""

from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

SHELL = "public/js/tc_flow_shell.js"
KSNK = "public/js/tc_flow_ksnk.js"

BODY = """
const calls = [];
const area = { dispatch: (k) => calls.push(k) };
const form = (k) => ({ dataset: { k } });
const submit = (k, submitter) => {
	let prevented = false;
	TcKsnkArea.prototype.onSubmit.call(area, {
		target: { closest: () => form(k) },
		submitter,
		preventDefault: () => { prevented = true; },
	});
	return prevented;
};
const out = {
	implicitSave: submit("sf-save", null),
	clickSave: submit("sf-save", { type: "submit" }),
	implicitSearch: submit("sf-search", null),
};
emit({ out, calls });
"""


class TestKsnkImplicitSubmit(FrappeTestCase):
	def test_enter_in_a_field_does_not_save_but_the_save_button_does(self):
		got = run_js(self, [SHELL, KSNK], [["TcFlow"], ["TcKsnkArea"]], BODY)
		# Enter trong ô: chặn gửi mặc định của trình duyệt nhưng không lưu
		self.assertTrue(got["out"]["implicitSave"])
		self.assertEqual(got["calls"].count("sf-save"), 1)  # chỉ lần bấm nút Lưu
		# ô tìm kiếm danh sách vẫn tìm khi nhấn Enter
		self.assertIn("sf-search", got["calls"])
