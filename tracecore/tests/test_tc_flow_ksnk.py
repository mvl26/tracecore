"""FEAT-116 (A-173; FR-M9-48..48.3; AC-116-2..10): khu KSNK trên trang home (Page tc-flow).

Logic thuần (địa chỉ, chọn khu/mục, chấm phiếu theo luật server, kiểm phiếu trước khi gửi, tỷ lệ vệ sinh tay) chạy thật
trong Node; phần còn lại kiểm bố cục, cách nối vào Page, CSS chỉ token và bản dịch.
"""

import csv
import re
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from tracecore.tests.js_harness import run_js

SHELL = "public/js/tc_flow_shell.js"
KSNK = "public/js/tc_flow_ksnk.js"
COMPLIANCE = "public/js/tc_flow_ksnk_compliance.js"
# FEAT-117..120: màn của 4 khu còn lại
AREA_FILES = [
	COMPLIANCE,
	"public/js/tc_flow_ksnk_program.js",
	"public/js/tc_flow_ksnk_hai.js",
	"public/js/tc_flow_ksnk_micro.js",
	"public/js/tc_flow_ksnk_env.js",
]
APP = Path(frappe.get_app_path("tracecore"))
PAGE = APP / "ui" / "page" / "tc_flow"

TEMPLATE = """
const K = TcFlowKsnk;
const weighted = {
	name: "MP-PPE-2", scoring_method: "Weighted Score", pass_threshold: 85, audit_type: "Standard Precautions",
	items: [
		{ item_code: "PH1", answer_type: "Pass/Fail", weight: 2, is_critical: 1 },
		{ item_code: "PH2", answer_type: "Pass/Fail", weight: 1, is_critical: 0 },
		{ item_code: "PH3", answer_type: "Pass/Fail", weight: 1, is_critical: 0 },
		{ item_code: "TXT", answer_type: "Text", weight: 0, is_critical: 0 },
	],
};
const allOrNone = { ...weighted, scoring_method: "All or None" };
"""


def run(testcase, body):
	return run_js(testcase, [SHELL, KSNK], [["TcFlow"], ["TcFlowKsnk"]], TEMPLATE + body)


class TestKsnkAddress(FrappeTestCase):
	def test_param_and_path_round_trip(self):  # AC-116-2
		out = run(
			self,
			"""emit({
				none: K.param("?station=T1"),
				area: K.param("?ksnk=compliance"),
				item: K.param("?ksnk=compliance&item=tuan-thu"),
				today: K.path("compliance", "today"),
				path: K.path("compliance", "ghi-phieu"),
			});""",
		)
		self.assertIsNone(out["none"])
		self.assertEqual(out["area"], {"area": "compliance", "item": "today"})
		self.assertEqual(out["item"], {"area": "compliance", "item": "tuan-thu"})
		self.assertEqual(out["today"], "/app/tracecore/home?ksnk=compliance")
		self.assertEqual(out["path"], "/app/tracecore/home?ksnk=compliance&item=ghi-phieu")

	def test_resolve_falls_back_to_first_area_and_today(self):
		out = run(
			self,
			"""const data = { areas: [
				{ key: "compliance", items: [{ slug: "ghi-phieu" }, { slug: "tuan-thu" }] },
				{ key: "hai", items: [{ slug: "ca-nkbv" }] },
			] };
			emit({
				known: K.resolve(data, "hai", "ca-nkbv"),
				unknownItem: K.resolve(data, "hai", "tuan-thu"),
				unknownArea: K.resolve(data, "nope", "ghi-phieu"),
				empty: K.resolve({ areas: [] }, "compliance", "x"),
				setup: K.resolve({ areas: [{ key: "compliance", items: [{ slug: "mau-phieu", setup: true }] }] }, "compliance", "setup"),
				noSetup: K.resolve(data, "compliance", "setup"),
			});""",
		)
		self.assertEqual(out["setup"], {"area": "compliance", "item": "setup"})
		self.assertEqual(out["noSetup"], {"area": "compliance", "item": "today"})
		self.assertEqual(out["known"], {"area": "hai", "item": "ca-nkbv"})
		# đợt sửa 04/12/2026: mục lạ vẫn về Hôm nay nhưng ghi `lost` để màn Hôm nay báo "khu này không có mục …"
		# (trước đây đổi màn không báo gì)
		self.assertEqual(out["unknownItem"], {"area": "hai", "item": "today", "lost": "tuan-thu"})
		self.assertEqual(out["unknownArea"], {"area": "compliance", "item": "ghi-phieu"})
		self.assertEqual(out["empty"], {"area": None, "item": "today"})

	def test_severity_tone_always_has_words(self):  # AC-116-3, AC-116-10
		out = run(
			self,
			"""emit(["error", "warn", "info", "x"].map((s) => [K.tone(s), K.severityLabel(s)]));""",
		)
		self.assertEqual([tone for tone, _label in out], ["fail", "warn", "info", "info"])
		self.assertTrue(all(label for _tone, label in out))

	def test_numbers_use_decimal_comma(self):
		out = run(
			self,
			"""emit([K.number(82.25), K.number(80), K.number(null), K.percent(7.5), K.percent(null)]);""",
		)
		self.assertEqual(out, ["82,3", "80", "", "7,5 %", "—"])


class TestKsnkAuditScoring(FrappeTestCase):
	def test_weighted_score_with_threshold_and_na(self):  # AC-116-5, như compliance_audit/scoring.py
		out = run(
			self,
			"""emit({
				pass: K.provisional(weighted, { PH1: "Pass", PH2: "Pass", PH3: "N/A" }),
				low: K.provisional(weighted, { PH1: "Pass", PH2: "Fail", PH3: "Fail" }),
				critical: K.provisional(weighted, { PH1: "Fail", PH2: "Pass", PH3: "Pass" }),
				none: K.provisional(weighted, {}),
			});""",
		)
		self.assertEqual(out["pass"], {"score": 100, "result": "Pass", "critical": False})
		self.assertEqual(out["low"], {"score": 50, "result": "Fail", "critical": False})
		self.assertEqual(out["critical"], {"score": 50, "result": "Fail", "critical": True})
		self.assertEqual(out["none"], {"score": None, "result": None, "critical": False})

	def test_all_or_none(self):
		out = run(
			self,
			"""emit([
				K.provisional(allOrNone, { PH1: "Pass", PH2: "Pass", PH3: "N/A" }),
				K.provisional(allOrNone, { PH1: "Pass", PH2: "Fail" }),
			]);""",
		)
		self.assertEqual(out[0]["result"], "Pass")
		self.assertEqual(out[1]["result"], "Fail")
		self.assertIsNone(out[0]["score"])

	def test_problems_come_in_the_station_order(
		self,
	):  # AC-116-5 (BRU-AUD-004, FR-M12-07, FR-M15-02, FR-M17-01)
		out = run(
			self,
			"""const ctx = { observer: "EMP-1", zones: [{ name: "Z1", department: "D1" }] };
			const bundle = { ...weighted, audit_type: "Prevention Bundle", bundle_type: "VAP" };
			const zone = { ...weighted, audit_type: "Environmental Hygiene" };
			const food = { ...weighted, audit_type: "Food Safety" };
			const all = { PH1: "Pass", PH2: "Pass", PH3: "Pass" };
			const code = (p) => (p ? p.code : null);
			emit({
				nothing: code(K.auditProblem(ctx, null, "D1", {}, {}, {})),
				self: code(K.auditProblem(ctx, weighted, "D1", { subject_employee: "EMP-1" }, all, {})),
				episode: code(K.auditProblem(ctx, bundle, "D1", {}, all, {})),
				zone: code(K.auditProblem(ctx, zone, "D1", {}, all, {})),
				zoneOtherDept: code(K.auditProblem(ctx, zone, "D2", {}, all, {})),
				food: code(K.auditProblem(ctx, food, "D1", {}, all, {})),
				kitchen: code(K.auditProblem(ctx, food, "D1", { supplier: "", supplier_chosen: true }, all, {})),
				missing: code(K.auditProblem(ctx, weighted, "D1", {}, { PH1: "Pass" }, {})),
				note: code(K.auditProblem(ctx, weighted, "D1", {}, { ...all, PH2: "Fail" }, {})),
				noted: code(K.auditProblem(ctx, weighted, "D1", {}, { ...all, PH2: "Fail" }, { PH2: "không đeo" })),
			});""",
		)
		self.assertEqual(
			out,
			{
				"nothing": "AUDIT_CONTEXT_MISSING",
				"self": "AUDIT_SELF_OBSERVATION",
				"episode": "AUDIT_EPISODE_REQUIRED",
				"zone": "ENV_ZONE_REQUIRED",
				"zoneOtherDept": None,
				"food": "FOOD_AUDIT_UNIT_REQUIRED",
				"kitchen": None,
				"missing": "AUDIT_ANSWER_MISSING",
				"note": "AUDIT_FAIL_NOTE_REQUIRED",
				"noted": None,
			},
		)

	def test_payload_matches_the_station_rpc(self):  # AC-116-5: submit_session
		out = run(
			self,
			"""emit(K.auditPayload("TR-AUD", weighted, "D1",
				{ mode: "Unannounced", subject_role: "Nurse", location: "B3", started_at: "2026-12-02T08:00:00+07:00" },
				{ PH1: "Pass", PH2: "Fail" }, { PH2: "không đeo", TXT: "ghi" }));""",
		)
		self.assertEqual(out["station"], "TR-AUD")
		self.assertEqual(out["audit_template"], "MP-PPE-2")
		self.assertEqual(out["mode"], "Unannounced")
		self.assertEqual(out["subject_role"], "Nurse")
		answers = frappe.parse_json(out["answers"])
		self.assertEqual(
			answers,
			[
				{"item_code": "PH1", "answer": "Pass", "note": ""},
				{"item_code": "PH2", "answer": "Fail", "note": "không đeo"},
				{"item_code": "TXT", "answer": "", "note": "ghi"},
			],
		)
		for key in ("device_episode", "environment_zone", "next_due", "supplier", "subject_employee"):
			self.assertEqual(out[key], "")

	def test_hand_hygiene_rate(self):  # AC-116-6, BRU-AUD-002
		out = run(
			self,
			"""emit([
				K.hygiene([]),
				K.hygiene([{ action: "Hand Rub" }, { action: "Hand Wash" }, { action: "Missed" }]),
			]);""",
		)
		self.assertEqual(out[0], {"total": 0, "actioned": 0, "rate": None})
		self.assertEqual(out[1], {"total": 3, "actioned": 2, "rate": 66.7})

	def test_quarter_periods(self):  # AC-116-9
		out = run(self, """emit([K.quarterPeriods(2026, 4), K.monthLabel("2026-12")]);""")
		self.assertEqual(out, [["2026-10", "2026-11", "2026-12"], "12/2026"])


class TestKsnkPageAssets(FrappeTestCase):
	def test_area_scripts_load_after_the_shell(self):
		scripts = frappe.get_hooks("page_js")["tc-flow"]
		self.assertIn("public/js/tc_flow_ksnk.js", scripts)
		self.assertLess(
			scripts.index("public/js/tc_flow_shell.js"), scripts.index("public/js/tc_flow_ksnk.js")
		)
		self.assertLess(
			scripts.index("public/js/tc_flow_ksnk.js"), scripts.index("public/js/tc_flow_ksnk_compliance.js")
		)

	def test_compliance_panels_are_registered(self):  # AC-116-5..9
		source = (APP / COMPLIANCE).read_text(encoding="utf-8")
		for slug in ("ghi-phieu", "ve-sinh-tay", "mau-phieu", "tuan-thu", "hoa-chat"):
			self.assertIn(f'window.TcKsnkPanels["{slug}"]', source)

	def test_every_work_item_has_a_panel(self):  # AC-117..120-1
		from tracecore.ui import ksnk_work

		scripts = frappe.get_hooks("page_js")["tc-flow"]
		source = ""
		for path in AREA_FILES:
			self.assertIn(path, scripts)
			self.assertGreater(scripts.index(path), scripts.index(KSNK))
			source += (APP / path).read_text(encoding="utf-8")
		for item in ksnk_work.ITEMS:
			self.assertIn(f'window.TcKsnkPanels["{item["slug"]}"]', source, item["slug"])

	def test_panels_call_only_existing_rpcs(self):  # AC-116-5..9: không RPC ghi mới
		source = (APP / KSNK).read_text(encoding="utf-8") + "".join(
			(APP / path).read_text(encoding="utf-8") for path in AREA_FILES
		)
		for method in set(re.findall(r'"(tracecore\.v1\.[a-z_]+\.[a-z_]+)"', source)):
			module, name = method.rsplit(".", 1)
			fn = frappe.get_attr(method)
			self.assertIn(fn, frappe.whitelisted, method)
			self.assertTrue(name)

	def test_page_has_the_ksnk_pane_and_cards(self):  # AC-116-1, AC-116-2
		html = (PAGE / "tc_flow.html").read_text(encoding="utf-8")
		self.assertIn('class="tcf-ksnk-roles" hidden', html)
		self.assertIn("tcf-ksnk-cards", html)
		self.assertIn('class="tcf-pane tcf-ksnk"', html)
		self.assertIn("tcf-ksnk-body", html)
		page = (PAGE / "tc_flow.js").read_text(encoding="utf-8")
		self.assertIn("tracecore.v1.ksnk.areas", page)
		self.assertIn("enterKsnk(", page)
		self.assertIn("TcFlowKsnk.param(", page)
		self.assertIn("new TcKsnkArea(", page)

	def test_every_area_method_called_is_defined(self):
		source = (APP / KSNK).read_text(encoding="utf-8")
		body = source[source.index("class TcKsnkArea") :]
		called = set(re.findall(r"\bthis\.([a-z]\w*)\(", body))
		defined = set(re.findall(r"^\t(?:async )?([a-z]\w*)\(", body, re.M))
		self.assertEqual(called - defined, set())
		page = (PAGE / "tc_flow.js").read_text(encoding="utf-8")
		for name in set(re.findall(r"\bthis\.ksnkWork\.([a-z]\w*)\(", page)):
			self.assertIn(name, defined)

	def test_css_uses_tokens_only(self):  # AC-116-10
		css = (PAGE / "tc_flow.css").read_text(encoding="utf-8")
		part = css[css.index("khu KSNK trên trang home (FEAT-116") :]
		rules = "\n".join(line for line in part.splitlines() if "@media" not in line)
		self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|(?<![\w-])\d+(?:\.\d+)?px\b", rules))
		self.assertNotIn("gradient", rules)
		self.assertNotIn(":hover", rules)
		self.assertIn("prefers-reduced-motion", part)

	def test_every_string_has_a_vietnamese_translation(self):  # AC-116-10
		known = set()
		with open(APP / "translations" / "vi.csv", encoding="utf-8") as handle:
			for row in csv.reader(handle):
				if len(row) >= 2 and row[1]:
					known.add((row[0], row[2] if len(row) > 2 else ""))
		plain = {source for source, context in known}
		missing = []
		for path in (KSNK, *AREA_FILES):
			source = (APP / path).read_text(encoding="utf-8")
			for match in re.finditer(
				r'__\(\s*"((?:[^"\\]|\\.)*)"(?:\s*,\s*(?:null|\[[^\]]*\]))?(?:\s*,\s*"([^"]*)")?', source
			):
				text = match.group(1).replace('\\"', '"')
				context = match.group(2) or ""
				if (text, context) not in known and not (not context and text in plain):
					missing.append(text)
		for path in ("tracecore/ui/ksnk_work.py",):
			source = (APP.parent / path).read_text(encoding="utf-8")
			for text in re.findall(r'"(?:label|description|hint)": "([^"]+)"', source) + re.findall(
				r'_\("([^"]+)"\)', source
			):
				if text not in plain:
					missing.append(text)
		self.assertEqual(sorted(set(missing)), [])


class TestKsnkReport(FrappeTestCase):  # AC-116-8 (demo v2): số lớn, thanh theo khoa
	def run_report(self, body):
		return run_js(
			self,
			[SHELL, KSNK, COMPLIANCE],
			[["TcFlow"], ["TcFlowKsnk"], ["TcKsnkReport"]],
			"const R = TcKsnkReport;" + chr(10) + body,
		)

	def test_quick_periods(self):
		out = self.run_report(
			"""const now = new Date(2026, 11, 2);
			emit([R.period("month", now), R.period("last", now), R.period("quarter", now)]);"""
		)
		self.assertEqual(
			out,
			[
				{"from_date": "2026-12-01", "to_date": "2026-12-02"},
				{"from_date": "2026-11-01", "to_date": "2026-11-30"},
				{"from_date": "2026-10-01", "to_date": "2026-12-02"},
			],
		)

	def test_pass_rate_by_department_merges_templates(self):
		out = self.run_report(
			"""emit(R.byDepartment([
				{ department: "ICU", passed: 3, scored: 4, sample_note: "" },
				{ department: "ICU", passed: 1, scored: 4, sample_note: "Insufficient sample" },
				{ department: "Nhi", passed: 5, scored: 5, sample_note: "" },
				{ department: "Sản", passed: 0, scored: 0, sample_note: "Not calculated" },
			]));"""
		)
		self.assertEqual([row["department"] for row in out], ["Nhi", "ICU", "Sản"])
		self.assertEqual(out[1]["rate"], 50)
		self.assertTrue(out[1]["short"])
		self.assertFalse(out[0]["short"])
		self.assertIsNone(out[2]["rate"])

	def test_hand_hygiene_rate_over_moments(self):
		out = self.run_report(
			"""emit([R.hygieneRate([{ total: 10, actioned: 8 }, { total: 6, actioned: 3 }]), R.hygieneRate([])]);"""
		)
		self.assertEqual(out, [{"total": 16, "rate": 68.8}, {"total": 0, "rate": None}])
