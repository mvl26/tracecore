"""Danh mục Bệnh nhân và bác sĩ/PTV ở T8 (FEAT-104, A-167 P6, P7; FR-M9-36, FR-M9-37, FR-M9-37.1;
AC-104-1..4; NFR-PRIV-01)."""

import frappe

from tracecore.core import crypto
from tracecore.reprocessing import patients, usage
from tracecore.reprocessing.tests.test_usage import STATION, issue
from tracecore.tests.factories import make_department, make_employee, make_stocked_pack, make_user
from tracecore.tests.utils import IsolatedTestCase

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]
CODE = "BN104000001"


def set_store_name(value):
	frappe.db.set_single_value("TraceCore Settings", "store_patient_name", 1 if value else 0)


class PatientCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		set_store_name(False)
		self.addCleanup(set_store_name, False)
		self.dept = make_department("Khoa bệnh nhân 104")
		self.nurse = make_employee(first_name="Điều dưỡng 104", department=self.dept).name

	def confirm(self, pack=None, **kwargs):
		pack = pack or issue(make_stocked_pack(), self.dept)
		values = {"patient_code": CODE, "surgery_code": "CA-104", **kwargs}
		return usage.confirm(pack.name, STATION, self.nurse, **values)


class TestPatientRecord(PatientCase):
	def test_ensure_creates_once_per_code_and_masks_it(self):
		first = patients.ensure(CODE, self.dept)
		again = patients.ensure(" bn104000001 ", self.dept)  # cùng mã sau chuẩn hóa → cùng hồ sơ
		self.assertEqual(first, again)
		doc = frappe.get_doc("Patient", first)
		self.assertRegex(doc.name, r"^BN-\d{5}$")
		self.assertEqual(doc.patient_code_hash, crypto.patient_hash(CODE))
		self.assertEqual(doc.patient_code_masked, "***0001")
		self.assertNotIn(CODE, frappe.as_json(doc.as_dict()))

	def test_two_patients_cannot_share_a_code(self):
		patients.ensure(CODE, self.dept)
		doc = frappe.get_doc({"doctype": "Patient", "patient_code": CODE, "department": self.dept})
		with self.assertRaises(frappe.ValidationError):
			doc.insert(ignore_permissions=True)

	def test_name_is_dropped_while_the_setting_is_off(self):
		doc = frappe.get_doc(
			{"doctype": "Patient", "patient_code": "BN104000002", "patient_name": "Nguyễn Văn A"}
		).insert(ignore_permissions=True)
		self.assertFalse(doc.patient_name_masked)
		from frappe.utils.password import get_decrypted_password

		self.assertIsNone(get_decrypted_password("Patient", doc.name, "patient_name", raise_exception=False))

	def test_name_is_stored_encrypted_and_masked_when_the_setting_is_on(self):
		set_store_name(True)
		doc = frappe.get_doc(
			{"doctype": "Patient", "patient_code": "BN104000003", "patient_name": "Nguyễn Văn An"}
		).insert(ignore_permissions=True)
		self.assertEqual(doc.patient_name_masked, "N*** V** A*")
		self.assertNotIn("Nguyễn", frappe.as_json(frappe.get_doc("Patient", doc.name).as_dict()))

	def test_full_name_only_for_r01_r11_with_reason_and_audit(self):
		set_store_name(True)
		doc = frappe.get_doc(
			{"doctype": "Patient", "patient_code": "BN104000004", "patient_name": "Trần Thị B"}
		).insert(ignore_permissions=True)
		r02 = make_user("r02-patient-104@example.com", roles=["TC R02"])
		r01 = make_user("r01-patient-104@example.com", roles=["TC R01"])
		frappe.set_user(r02)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			patients.reveal_name(doc.name, "Đối chiếu")
		frappe.set_user(r01)
		self.assertEqual(patients.reveal_name(doc.name, "Đối chiếu hồ sơ"), "Trần Thị B")
		log = frappe.get_all(
			"Audit Log", filters={"ref_name": doc.name, "action": "View Patient Name"}, fields=["new_value"]
		)
		self.assertTrue(log)
		self.assertNotIn("Trần", log[0].new_value or "")

	def test_r10_deletes_an_unused_patient_but_not_one_with_usage(self):
		unused = patients.ensure("BN104000005", self.dept)
		self.confirm()
		used = frappe.db.get_value("Patient", {"patient_code_hash": crypto.patient_hash(CODE)}, "name")
		r10 = make_user("r10-patient-104@example.com", roles=["TC R10"])
		frappe.set_user(r10)
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.delete_doc("Patient", unused)
		self.assertFalse(frappe.db.exists("Patient", unused))
		with self.assertRaises(frappe.LinkExistsError):
			frappe.delete_doc("Patient", used)

	def test_r01_r02_delete_an_unused_patient_but_not_one_with_usage(self):
		# FR-M9-37: R01, R02, R10 tạo, sửa hoặc xóa Bệnh nhân; đã có lần sử dụng thì chỉ vô hiệu
		self.confirm()
		used = frappe.db.get_value("Patient", {"patient_code_hash": crypto.patient_hash(CODE)}, "name")
		users = {
			"TC R01": make_user("r01-del-104@example.com", roles=["TC R01"]),
			"TC R02": make_user("r02-del-104@example.com", roles=["TC R02"]),
		}
		self.addCleanup(frappe.set_user, "Administrator")
		for index, (role, user) in enumerate(users.items()):
			frappe.set_user("Administrator")
			unused = patients.ensure(f"BN10400002{index}", self.dept)
			frappe.set_user(user)
			frappe.delete_doc("Patient", unused)
			self.assertFalse(frappe.db.exists("Patient", unused), role)
			with self.assertRaises(frappe.LinkExistsError):
				frappe.delete_doc("Patient", used)

	def test_permissions_follow_the_matrix(self):
		perms = {p.role: p for p in frappe.get_meta("Patient").permissions if not p.permlevel}
		for role in ("TC R01", "TC R02", "TC R10"):
			self.assertTrue(perms[role].write, role)
			self.assertTrue(perms[role].delete, role)
		self.assertFalse(perms["TC R11"].delete)
		self.assertTrue(perms["TC R11"].read)
		self.assertFalse(perms["TC R11"].write)
		self.assertNotIn("TC R08", perms)


class TestStoreNameSetting(PatientCase):
	"""FR-M9-37.1: chỉ R01/R10 đổi cấu hình Lưu họ tên người bệnh, có Audit Log."""

	def test_r01_and_r10_switch_the_setting_with_audit(self):
		from tracecore.v1 import patient as rpc

		self.addCleanup(frappe.set_user, "Administrator")
		for role in ("TC R01", "TC R10"):
			frappe.set_user("Administrator")
			user = make_user(f"{role[-3:].lower()}-store-104@example.com", roles=[role])
			frappe.set_user(user)
			rpc.set_store_name(1)
			self.assertTrue(patients.store_names(), role)
			rpc.set_store_name(0)
			self.assertFalse(patients.store_names(), role)
		frappe.set_user("Administrator")
		self.assertTrue(
			frappe.get_all(
				"Audit Log", filters={"ref_doctype": "TraceCore Settings", "action": "Update"}, limit=1
			)
		)

	def test_other_roles_cannot_switch_the_setting(self):
		from tracecore.v1 import patient as rpc

		user = make_user("r02-store-104@example.com", roles=["TC R02"])
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			rpc.set_store_name(1)
		self.assertFalse(patients.store_names())


class TestUsageLinksPatient(PatientCase):
	def test_confirm_links_the_patient_and_reuses_it(self):
		first = self.confirm()
		second = self.confirm()
		a = frappe.db.get_value("Usage Record", first["usage"], "patient")
		b = frappe.db.get_value("Usage Record", second["usage"], "patient")
		self.assertTrue(a)
		self.assertEqual(a, b)
		self.assertEqual(frappe.db.get_value("Patient", a, "department"), self.dept)

	def test_emergency_code_entered_later_links_the_patient(self):
		out = self.confirm(patient_code="", emergency=1)
		self.assertFalse(frappe.db.get_value("Usage Record", out["usage"], "patient"))
		usage.set_patient_code(out["usage"], CODE, self.nurse)
		self.assertTrue(frappe.db.get_value("Usage Record", out["usage"], "patient"))

	def test_patch_creates_patients_for_old_usage_records(self):
		out = self.confirm()
		frappe.db.set_value("Usage Record", out["usage"], "patient", None)
		frappe.db.delete("Patient", {"patient_code_hash": crypto.patient_hash(CODE)})
		from tracecore.patches.v0_1 import a167_patients

		a167_patients.execute()
		linked = frappe.db.get_value("Usage Record", out["usage"], "patient")
		self.assertTrue(linked)
		self.assertEqual(
			frappe.db.get_value("Patient", linked, "patient_code_hash"), crypto.patient_hash(CODE)
		)


class TestSurgeonAtT8(PatientCase):
	def setUp(self):
		super().setUp()
		self.surgeon = make_employee(first_name="Bác sĩ PTV 104", department=self.dept)
		frappe.db.set_value(
			"Employee",
			self.surgeon.name,
			{"tc_is_practitioner": 1, "tc_academic_title": "ThS", "tc_practice_license_no": "CCHN-104"},
		)

	def test_employee_has_practitioner_fields(self):
		meta = frappe.get_meta("Employee")
		for field in ("tc_is_practitioner", "tc_academic_title", "tc_specialty", "tc_practice_license_no"):
			self.assertIsNotNone(meta.get_field(field), field)
		self.assertEqual(meta.get_field("tc_specialty").options, "Department")

	def test_t8_options_list_practitioners_with_their_card_code(self):
		rows = {row["name"]: row for row in usage.t8_options(self.nurse)["surgeons"]}
		self.assertIn(self.surgeon.name, rows)
		self.assertTrue(rows[self.surgeon.name]["card"])
		self.assertNotIn(self.nurse, rows)

	def test_confirm_records_the_surgeon_employee(self):
		out = self.confirm(surgeon_employee=self.surgeon.name)
		row = frappe.db.get_value("Usage Record", out["usage"], ["surgeon_employee", "surgeon"], as_dict=True)
		self.assertEqual(row.surgeon_employee, self.surgeon.name)
		self.assertEqual(row.surgeon, self.surgeon.employee_name)

	def test_non_practitioner_is_rejected(self):
		with self.assertRaises(Exception) as raised:
			self.confirm(surgeon_employee=self.nurse)
		self.assertEqual(getattr(raised.exception, "block", None).code, "SURGEON_INVALID")
