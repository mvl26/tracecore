import json
from pathlib import Path

from frappe.tests.utils import FrappeTestCase

from tracecore.core.audit import MASTER_DOCTYPES, master_delete_roles
from tracecore.setup.permissions import (
	ROLE_CODES,
	build_custom_docperms,
	load_permission_matrix,
	permission_flags,
)

MATRIX_PATH = Path(__file__).parents[1] / "fixtures" / "permission_matrix.csv"


class TestPermissionMatrix(FrappeTestCase):
	def test_matrix_covers_ten_roles_and_baseline_doctypes_plus_amendments(self):
		rows = load_permission_matrix(MATRIX_PATH)
		self.assertEqual(tuple(rows.roles), ROLE_CODES)
		# 40 DocType của BA #13 + Cost Category và Cost Settings (FEAT-044, A-47 C3, C6) + Environment Log (FEAT-008, A-55 Q4) + Archive Export (FEAT-012, A-58 D2) + 3 DocType chất thải (FEAT-047, A-60) + Waste Storage Location (FEAT-048, A-61) + Waste Treatment Vendor, Waste Handover (FEAT-049, A-62) + Waste Quota (FEAT-050, A-63)
		# + 4 DocType nền v1.12 (FEAT-056, A-113): IC Program Settings, IC Indicator, IC Indicator Value, Import Mapping Profile
		# + IC Committee, IC Network Member (FEAT-057)
		# + IC Annual Plan, IC Procedure Document, IC Committee Meeting (FEAT-058, A-133)
		# + Audit Template, Audit Schedule, Audit Session (FEAT-060, A-113/A-134)
		# + Organism, Microbiology Isolate, MDRO Rule, Import Batch (FEAT-067, A-136)
		# + Trainee Induction (FEAT-059, A-135)
		# + Occupational Exposure, Exposure Follow-up Template, Immunization Requirement, Staff Immunization (FEAT-071)
		# + Ward Daily Census, Device Episode (FEAT-062, A-141 g)
		# + IC Chemical Consumption (FEAT-066, A-142)
		# + IC Structure Profile (FEAT-094, A-138 h)
		# + Surgical Procedure Group, Surgical Surveillance, Report Export Profile (FEAT-064, A-147 m)
		# + Environment Risk Level, Environment Zone, Environmental Limit, Sampling Plan, Environmental Sample (FEAT-070)
		# + IC Improvement Project (FEAT-072, A-149)
		# + Food Handler Health Check, Foodborne Event, IC Education Session (FEAT-073, A-151)
		# + Wastewater Point, Wastewater Permit, Wastewater Monitoring (FEAT-095, A-153)
		# + Dirty Return Request (FEAT-100, A-160), Set Issue Request (FEAT-101, A-161)
		# + Patient (FEAT-104, A-167)
		# + Linen Item, Linen Item Event, RFID Scan Session, RFID Read Point, Linen RFID Settings (FEAT-123, A-177)
		self.assertEqual(len(rows), 114)
		self.assertEqual(len({row.code for row in rows}), 114)
		for row in rows:
			self.assertTrue(row.doctype)
			for role in ROLE_CODES:
				self.assertLessEqual(set(row.permissions[role]), set("RWSA"))

	def test_permission_symbols_map_to_frappe_flags_without_delete(self):
		self.assertEqual(permission_flags(""), {})
		self.assertEqual(permission_flags("R"), {"read": 1, "report": 1, "print": 1, "export": 1})
		self.assertEqual(
			permission_flags("RWSA"),
			{
				"read": 1,
				"report": 1,
				"print": 1,
				"export": 1,
				"write": 1,
				"create": 1,
				"submit": 1,
				"cancel": 1,
				"amend": 1,
			},
		)
		self.assertNotIn("delete", permission_flags("RWSA"))

	def test_feature_amendments_override_ba_baseline(self):
		rows = {row.code: row for row in load_permission_matrix(MATRIX_PATH)}
		zone = rows["DT-ZONE"]
		self.assertEqual(zone.permissions["R10"], "RW")
		self.assertEqual(zone.permissions["R01"], "R")
		self.assertEqual(zone.permissions["R02"], "R")
		self.assertEqual(zone.permissions["R09"], "R")

		for code in ("DT-EQUIP", "DT-PROGRAM"):
			row = rows[code]
			self.assertEqual(row.permissions["R10"], "RW")
			for role in ("R01", "R02", "R03", "R04", "R05", "R06", "R09"):
				self.assertEqual(row.permissions[role], "R")

	def test_audit_is_immutable_and_not_visible_to_r09(self):
		audit = {row.code: row for row in load_permission_matrix(MATRIX_PATH)}["DT-AUDIT"]
		self.assertEqual(audit.permissions["R01"], "R")
		self.assertEqual(audit.permissions["R02"], "R")
		self.assertEqual(audit.permissions["R09"], "")
		self.assertEqual(audit.permissions["R10"], "R")

	def test_set_unit_has_no_create_flag_for_any_role(self):
		"""A-13 G4: Set Unit chỉ tạo qua Cấp Set ID; ma trận W cho ghi nhưng không cho tạo trên Desk."""
		records = [r for r in build_custom_docperms({"Set Unit"}) if r["parent"] == "Set Unit"]
		self.assertTrue(any(r.get("write") for r in records))
		self.assertFalse(any(r.get("create") for r in records))

	def test_recall_order_has_no_create_flag_for_any_role(self):
		"""FEAT-029 R2: lệnh thu hồi chỉ lập qua dịch vụ (nút trên mẻ, hook), không nhập tay trên Desk."""
		records = [r for r in build_custom_docperms({"Recall Order"}) if r["parent"] == "Recall Order"]
		self.assertTrue(any(r.get("read") for r in records))
		self.assertFalse(any(r.get("create") for r in records))

	def test_r10_alone_may_delete_employee(self):
		# A-164 (FR-M9-16 cho M4): chỉ R10 có cờ delete trên Employee; on_trash còn kiểm chưa có giao dịch
		records = [r for r in build_custom_docperms({"Employee"}) if r["parent"] == "Employee"]
		self.assertEqual({r["role"] for r in records if r.get("delete")}, {"TC R10"})

	def test_custom_docperm_fixture_matches_generator(self):
		fixture_path = MATRIX_PATH.with_name("custom_docperm.json")
		fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
		existing = {record["parent"] for record in fixture}
		self.assertEqual(fixture, build_custom_docperms(existing))
		self.assertTrue(all(record.get("name") for record in fixture))
		self.assertEqual(len({record["name"] for record in fixture}), len(fixture))
		# FEAT-004 A-37 d (FR-M9-16): chỉ R10 có delete, chỉ trên danh mục (on_trash còn kiểm chưa có giao dịch);
		# ngoại lệ A-167 FR-M9-37: R01, R02 xóa Bệnh nhân
		deleters = {(record["parent"], record["role"]) for record in fixture if record.get("delete")}
		self.assertTrue(deleters)
		self.assertTrue(
			all(
				parent in MASTER_DOCTYPES and role in master_delete_roles(parent) for parent, role in deleters
			),
			deleters,
		)
		self.assertIn(("Patient", "TC R01"), deleters)
		self.assertIn(("Patient", "TC R02"), deleters)
		self.assertNotIn(("Instrument", "TC R01"), deleters)

	def test_privileged_roles_require_two_factor_auth(self):
		roles_path = MATRIX_PATH.with_name("role.json")
		roles = {row["role_name"]: row for row in json.loads(roles_path.read_text(encoding="utf-8"))}
		for code in ROLE_CODES:
			# A-113 a: thêm R11 (Giám sát viên KSNK) và R13 (Hội đồng KSNK & BGĐ)
			expected = 1 if code in {"R01", "R02", "R09", "R10", "R11", "R13"} else 0
			self.assertEqual(roles[f"TC {code}"]["two_factor_auth"], expected)
