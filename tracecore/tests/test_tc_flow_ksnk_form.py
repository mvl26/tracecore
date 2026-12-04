"""FEAT-122 (A-174; FR-M9-48.5; AC-122-1, AC-122-2, AC-122-6): form / danh sách / báo cáo riêng trong khu KSNK.

Phần thuần (đọc địa chỉ Desk, điều kiện hiện trường, ngày giờ, trường bắt buộc) chạy thật trong Node; phần còn lại kiểm
cách nối vào khung, bề rộng khu, CSS chỉ token và bản dịch.
"""

import csv
import re
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

FORM = "public/js/tc_flow_ksnk_form.js"
KSNK = "public/js/tc_flow_ksnk.js"
APP = Path(frappe.get_app_path("tracecore"))
PAGE = APP / "ui" / "page" / "tc_flow"


def run(testcase, body):
	return run_js(testcase, [FORM], [["TcKsnkFormKit"]], "const F = TcKsnkFormKit;\n" + body)


class TestKsnkFormKit(FrappeTestCase):
	def test_desk_addresses_open_in_the_area(self):  # AC-122-1
		out = run(
			self,
			"""emit([
				F.parse("/app/hai-case/new?department=Khoa%20ICU"),
				F.parse("/app/hai-case/HAI-2026-00001"),
				F.parse("/app/ic-network-member"),
				F.parse("/app/ic-network-member/view/report"),
				F.parse("/app/query-report/IC Training by Department?year=2026"),
				F.parse("/app/tracecore/home?ksnk=micro&item=o-dich&alert=CA-1"),
				F.parse("/app/station"),
				F.parse("/api/method/x.download?kind=a"),
				F.parse("https://example.com/app/hai-case"),
				F.parse("/files/a.pdf"),
			]);""",
		)
		self.assertEqual(
			out[0], {"kind": "form", "slug": "hai-case", "name": None, "values": {"department": "Khoa ICU"}}
		)
		self.assertEqual(out[1], {"kind": "form", "slug": "hai-case", "name": "HAI-2026-00001", "values": {}})
		self.assertEqual(out[2], {"kind": "list", "slug": "ic-network-member", "filters": {}})
		self.assertEqual(out[3]["kind"], "list")
		self.assertEqual(
			out[4], {"kind": "report", "report": "IC Training by Department", "filters": {"year": "2026"}}
		)
		self.assertEqual(
			out[5], {"kind": "home", "href": "/app/tracecore/home?ksnk=micro&item=o-dich&alert=CA-1"}
		)
		self.assertEqual(out[6:], [None, None, None, None])

	def test_depends_on_and_required_fields(self):  # AC-122-2
		out = run(
			self,
			"""const fields = [
				{ fieldname: "a", label: "A", fieldtype: "Data", reqd: true },
				{ fieldname: "kind", label: "Kind", fieldtype: "Select", reqd: false },
				{ fieldname: "b", label: "B", fieldtype: "Data", reqd: true, depends_on: "eval:doc.kind=='X'" },
				{ fieldname: "c", label: "C", fieldtype: "Data", mandatory_depends_on: "kind" },
				{ fieldname: "d", label: "D", fieldtype: "Check", reqd: true },
				{ fieldname: "e", label: "E", fieldtype: "Data", reqd: true, read_only: true },
			];
			emit({
				none: F.missing(fields, { kind: "" }),
				x: F.missing(fields, { a: "1", kind: "X" }),
				broken: F.visible("eval:doc.(", {}),
				name: [F.visible("kind", { kind: "Y" }), F.visible("kind", { kind: "" })],
				empty: F.visible("", {}),
			});""",
		)
		self.assertEqual(out["none"], ["A"])
		self.assertEqual(out["x"], ["B", "C"])
		self.assertTrue(out["broken"])
		self.assertEqual(out["name"], [True, False])
		self.assertTrue(out["empty"])

	def test_date_time_and_number_values(self):
		out = run(
			self,
			"""emit([
				F.toInput("Datetime", "2026-12-03 10:20:00"),
				F.fromInput("Datetime", "2026-12-03T10:20"),
				F.toInput("Date", "2026-12-03"),
				F.fromInput("Int", "7"),
				F.fromInput("Float", "2,5"),
				F.fromInput("Data", ""),
				F.initial({ fieldtype: "Date", default: "Today" }, "2026-12-03", "2026-12-03 08:00:00", "u"),
				F.initial({ fieldtype: "Check", default: "1" }, "", "", ""),
				F.initial({ fieldtype: "Table", default: "" }, "", "", ""),
			]);""",
		)
		# ô ngày giờ là ô chữ dd/mm/yyyy hh:mm (24 h), không phải datetime-local của trình duyệt (đợt sửa 04/12/2026)
		self.assertEqual(
			out, ["03/12/2026 10:20", "2026-12-03 10:20:00", "03/12/2026", 7, 2.5, "", "2026-12-03", 1, []]
		)

	def test_sections_group_fields_and_report_columns(self):
		out = run(
			self,
			"""emit({
				groups: F.sections([
					{ fieldname: "a", fieldtype: "Data" },
					{ fieldname: "s1", fieldtype: "Section Break", label: "Second" },
					{ fieldname: "b", fieldtype: "Data" },
					{ fieldname: "s2", fieldtype: "Section Break", label: "Empty" },
				]).map((g) => [g.label, g.fields.map((f) => f.fieldname)]),
				cols: F.columns([
					"Department:Link/Department:120",
					{ label: "Status code", fieldname: "status_code", hidden: 1 },
					{ label: "Rate", fieldname: "rate", fieldtype: "Percent" },
				]),
			});""",
		)
		self.assertEqual(out["groups"], [["", ["a"]], ["Second", ["b"]]])
		self.assertEqual(
			out["cols"][0], {"label": "Department", "fieldname": 0, "fieldtype": "Link", "index": 0}
		)
		# cột ẩn của báo cáo (mã trạng thái) không vẽ; cột sau vẫn đọc đúng vị trí trong dòng dạng mảng
		self.assertEqual([col["fieldname"] for col in out["cols"]], [0, "rate"])
		self.assertEqual(out["cols"][1]["index"], 2)


class TestKsnkFormWiring(FrappeTestCase):
	def test_engine_loads_after_the_frame_and_intercepts_desk_links(self):  # AC-122-1
		from tracecore import hooks

		files = hooks.page_js["tc-flow"]
		self.assertEqual(files.index(FORM), files.index(KSNK) + 1)
		frame = (APP / KSNK).read_text(encoding="utf-8")
		self.assertIn('this.openDesk(link.getAttribute("href"))', frame)
		self.assertIn("this.sheet.html()", frame)
		self.assertIn('startsWith("sf-")', frame)

	def test_area_body_spans_the_full_frame(self):  # AC-122-6
		css = (PAGE / "tc_flow.css").read_text(encoding="utf-8")
		body = re.search(r"\.tcf-ksnk-body \{([^}]*)\}", css).group(1)
		self.assertNotIn("max-width", body)
		self.assertNotIn("margin: 0 auto", body)

	def test_css_uses_tokens_only(self):
		css = (PAGE / "tc_flow.css").read_text(encoding="utf-8")
		part = css[css.index("FEAT-122, A-174; FR-M9-48.5") :]
		self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|(?<![\w-])\d+(?:\.\d+)?px\b", part))
		self.assertNotIn("gradient", part)
		self.assertNotIn(":hover", part)

	def test_patient_code_never_prefilled(self):  # AC-122-4
		source = (APP / FORM).read_text(encoding="utf-8")
		self.assertIn('type="password" autocomplete="off" data-sf="${name}" value=""', source)

	def test_every_string_has_a_vietnamese_translation(self):
		known = set()
		with open(APP / "translations" / "vi.csv", encoding="utf-8") as handle:
			for row in csv.reader(handle):
				if len(row) >= 2 and row[1]:
					known.add((row[0], row[2] if len(row) > 2 else ""))
		plain = {source for source, context in known}
		missing = []
		source = (APP / FORM).read_text(encoding="utf-8")
		for match in re.finditer(
			r'__\(\s*"((?:[^"\\]|\\.)*)"(?:\s*,\s*(?:null|\[[^\]]*\]))?(?:\s*,\s*"([^"]*)")?', source
		):
			text = match.group(1).replace('\\"', '"')
			context = match.group(2) or ""
			if (text, context) not in known and not (not context and text in plain):
				missing.append(text)
		py = (APP / "v1" / "ksnk_form.py").read_text(encoding="utf-8")
		missing += [text for text in re.findall(r'_\(\s*"([^"]+)"', py) if text not in plain]
		self.assertEqual(sorted(set(missing)), [])
