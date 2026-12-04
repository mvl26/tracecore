"""Lỗi server qua tracecore.codes.send: không hiện HTML thô, không nhắc máy in khi không phải thao tác in (A-175)."""

import json
import subprocess

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import node_or_skip

_PROGRAM = r"""
const vm = require("vm");
const fs = require("fs");
const ns = {};
const sandbox = {
	console,
	crypto: require("crypto").webcrypto,
	__: (t, a) => String(t).replace(/\{(\d+)\}/g, (_m, i) => (a && a[i] !== undefined ? a[i] : "")),
	frappe: {
		csrf_token: "x",
		provide: (path) => {
			let cur = sandbox;
			for (const part of path.split(".")) cur = cur[part] = cur[part] || {};
		},
		utils: { escape_html: (s) => s },
		ui: { form: { on: () => {} } },
		listview_settings: {},
	},
	fetch: async () => ({
		status: 403,
		ok: false,
		json: async () => ({
			_server_messages: JSON.stringify([
				JSON.stringify({ message: "Không có quyền<br>tạo <b>Kế hoạch</b> &amp; sửa" }),
				JSON.stringify({ message: "Liên hệ quản trị." }),
			]),
		}),
	}),
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), sandbox);
(async () => {
	const plain = await sandbox.tracecore.codes.send("tracecore.v1.ksnk_plan.save", null, {});
	const print = await sandbox.tracecore.codes.send("tracecore.v1.print.objects", null, {});
	process.stdout.write(JSON.stringify({ plain: plain.error, print: print.error }));
})();
"""


class TestTcCodesMessages(FrappeTestCase):
	def run_send(self):
		node = node_or_skip(self)
		path = frappe.get_app_path("tracecore", "public", "js", "tc_codes.js")
		done = subprocess.run([node, "-e", _PROGRAM, path], capture_output=True, text=True, check=False)
		self.assertEqual(done.returncode, 0, done.stderr)
		return json.loads(done.stdout)

	def test_server_message_html_is_shown_as_plain_text(self):
		reason = self.run_send()["plain"]["reason"]
		self.assertEqual(reason, "Không có quyền tạo Kế hoạch & sửa Liên hệ quản trị.")

	def test_printer_hint_only_for_print_requests(self):
		result = self.run_send()
		self.assertNotIn("printer", result["plain"]["action"])
		self.assertIn("printer", result["print"]["action"])
