"""Buồng/Phòng trong cây Khoa (FEAT-103, A-167 P4; FR-M9-34, FR-M9-34.1; AC-103-1, AC-103-2)."""

import frappe

from tracecore.admin_reports import care_units
from tracecore.core import gs1
from tracecore.core import print as core_print
from tracecore.reprocessing.tests.test_usage import issue
from tracecore.tests.factories import make_department, make_stocked_pack
from tracecore.tests.utils import IsolatedTestCase

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]


def make_unit(name, parent, unit_type):
	doc = frappe.get_doc(
		{
			"doctype": "Department",
			"department_name": name,
			"parent_department": parent,
			"company": frappe.db.get_value("Department", parent, "company"),
			"tc_unit_type": unit_type,
		}
	)
	doc.flags.ignore_mandatory = True
	return doc.insert(ignore_permissions=True)


class TestCareUnits(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.dept = make_department("Khoa ngoại KP")

	def test_department_with_parent_gets_type_and_unit_code(self):
		doc = frappe.get_doc("Department", self.dept)
		doc.save(ignore_permissions=True)
		doc.reload()
		self.assertEqual(
			doc.tc_unit_type, "Hospital Department"
		)  # giá trị riêng, không trùng nhãn "Department"
		self.assertRegex(doc.tc_unit_code, r"^KP-\d{4}$")
		self.assertEqual(gs1.parse_scan(doc.tc_unit_code)["type"], "unit")
		self.assertEqual(
			frappe.db.get_value("Code Registry", doc.tc_unit_code, ["ref_doctype", "ref_name"]),
			("Department", self.dept),
		)

	def test_ward_and_rooms_under_a_department_get_their_own_codes(self):
		ward = make_unit("Buồng hậu phẫu KP", self.dept, "Ward")
		room = make_unit("Phòng mổ 1 KP", ward.name, "Operating Room")
		direct = make_unit("Phòng thủ thuật KP", self.dept, "Procedure Room")
		codes = {
			frappe.db.get_value("Department", n, "tc_unit_code") for n in (ward.name, room.name, direct.name)
		}
		self.assertEqual(len(codes), 3)
		self.assertTrue(all(code and code.startswith("KP-") for code in codes))
		rooms = {row["name"] for row in care_units.rooms_of(self.dept)}
		self.assertEqual(rooms, {room.name, direct.name})
		self.assertTrue(frappe.db.get_value("Department", self.dept, "is_group"))  # có con → nhóm (NestedSet)
		self.assertTrue(frappe.db.get_value("Department", ward.name, "is_group"))
		self.assertFalse(frappe.db.get_value("Department", room.name, "is_group"))
		from tracecore.admin_reports import indicator

		counted = set(indicator._departments())
		self.assertIn(self.dept, counted)  # khoa thành nhóm vẫn được tính chỉ số
		self.assertFalse(counted & {ward.name, room.name, direct.name})

	def test_ward_must_sit_under_a_department_and_rooms_hold_nothing(self):
		room = make_unit("Phòng bệnh 2 KP", self.dept, "Patient Room")
		with self.assertRaises(frappe.ValidationError):
			make_unit("Buồng sai chỗ KP", room.name, "Ward")
		with self.assertRaises(frappe.ValidationError):
			make_unit("Phòng trong phòng KP", room.name, "Operating Room")

	def test_disable_is_blocked_while_child_units_are_active(self):
		ward = make_unit("Buồng 3 KP", self.dept, "Ward")
		room = make_unit("Phòng 3 KP", ward.name, "Patient Room")
		doc = frappe.get_doc("Department", ward.name)
		doc.disabled = 1
		with self.assertRaises(frappe.ValidationError) as raised:
			doc.save(ignore_permissions=True)
		self.assertIn(room.department_name, str(raised.exception))
		frappe.db.set_value("Department", room.name, "disabled", 1)
		doc.reload()
		doc.disabled = 1
		doc.save(ignore_permissions=True)  # hết đơn vị con hoạt động → vô hiệu được

	def test_disable_is_blocked_while_packs_are_at_the_department(self):
		dept = make_department("Khoa giữ gói KP")
		pack = issue(make_stocked_pack(), dept)
		doc = frappe.get_doc("Department", dept)
		doc.disabled = 1
		with self.assertRaises(frappe.ValidationError) as raised:
			doc.save(ignore_permissions=True)
		self.assertIn(pack.name, str(raised.exception))

	def test_unit_code_prints_as_a_care_unit_qr_label(self):
		ward = make_unit("Buồng in nhãn KP", self.dept, "Ward")
		code = frappe.db.get_value("Department", ward.name, "tc_unit_code")
		self.assertIn("Care Unit", core_print.OBJECT_LABELS)
		self.assertIsNone(core_print.object_code_problem("Care Unit", code))

	def test_patch_types_existing_departments_and_skips_the_root(self):
		frappe.db.set_value("Department", self.dept, {"tc_unit_type": None, "tc_unit_code": None})
		from tracecore.patches.v0_1 import a167_care_units

		a167_care_units.execute()
		row = frappe.db.get_value("Department", self.dept, ["tc_unit_type", "tc_unit_code"], as_dict=True)
		self.assertEqual(row.tc_unit_type, "Hospital Department")
		self.assertRegex(row.tc_unit_code, r"^KP-\d{4}$")
		root = frappe.db.get_value("Department", {"parent_department": ["is", "not set"]}, "name")
		if root:
			self.assertFalse(frappe.db.get_value("Department", root, "tc_unit_type"))


class TestCareUnitScope(IsolatedTestCase):
	"""Chỉ khoa dùng TraceCore (tc_is_ward) là đơn vị; bộ phận hành chính của ERPNext không có loại, không có mã KP."""

	def make_plain(self, name):
		company = frappe.db.get_value("Department", {"parent_department": ["is", "set"]}, "company")
		doc = frappe.get_doc({"doctype": "Department", "department_name": name, "company": company})
		doc.flags.ignore_mandatory = True
		return doc.insert(ignore_permissions=True)

	def test_department_not_used_by_tracecore_gets_no_type_and_no_code(self):
		doc = self.make_plain("Phòng kế toán KP")
		self.assertFalse(doc.tc_unit_type)
		self.assertFalse(frappe.db.get_value("Department", doc.name, "tc_unit_code"))

	def test_unit_type_option_is_not_the_bare_word_department(self):
		options = frappe.get_meta("Department").get_field("tc_unit_type").options.split("\n")
		self.assertIn("Hospital Department", options)
		self.assertNotIn("Department", options)

	def test_scope_patch_untypes_admin_departments_and_disables_their_codes(self):
		from tracecore.core import code_registry
		from tracecore.patches.v0_1 import a167_care_units_scope

		plain = self.make_plain("Phòng hành chính KP")
		ward_dept = make_department("Khoa dùng TC KP")
		code = code_registry.next_code("KP", "Department", plain.name)
		frappe.db.set_value("Department", plain.name, {"tc_unit_type": "Department", "tc_unit_code": code})
		frappe.db.set_value("Department", ward_dept, "tc_unit_type", "Department")
		a167_care_units_scope.execute()
		self.assertEqual(
			frappe.db.get_value("Department", plain.name, ["tc_unit_type", "tc_unit_code"]), (None, None)
		)
		self.assertEqual(frappe.db.get_value("Code Registry", code, "status"), "Disabled")
		self.assertEqual(frappe.db.get_value("Department", ward_dept, "tc_unit_type"), "Hospital Department")
