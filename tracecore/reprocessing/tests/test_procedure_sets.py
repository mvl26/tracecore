"""Loại hình phẫu thuật kèm bộ tiêu chuẩn, chuyên khoa của loại bộ, T8 chọn phòng (FEAT-103, A-167 P5;
FR-M9-35, FR-M1-03.11, FR-M9-34; AC-103-3, AC-103-4, AC-103-5)."""

import frappe
from frappe.utils import add_to_date, now_datetime

from tracecore.admin_reports.tests.test_care_units import make_unit
from tracecore.reprocessing import issue_request, usage
from tracecore.reprocessing.tests.test_usage import STATION, issue
from tracecore.tests.factories import make_department, make_employee, make_stocked_pack
from tracecore.tests.utils import IsolatedTestCase

test_ignore = ["Item", "Batch", "Department", "User", "Employee"]


def make_procedure(code, sets):
	if frappe.db.exists("Surgical Procedure Group", code):
		frappe.delete_doc("Surgical Procedure Group", code, force=True, ignore_permissions=True)
	doc = frappe.get_doc(
		{
			"doctype": "Surgical Procedure Group",
			"group_code": code,
			"group_name": f"Loại hình {code}",
			"followup_days": 30,
			"standard_sets": [{"set_type": set_type, "qty": qty} for set_type, qty in sets],
		}
	)
	doc.flags.ignore_mandatory = True
	return doc.insert(ignore_permissions=True)


class ProcedureCase(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.dept = make_department("Khoa phẫu thuật FEAT-103")
		self.nurse = make_employee(first_name="Điều dưỡng 103", department=self.dept).name
		self.pack = issue(make_stocked_pack(), self.dept)
		self.set_type = self.pack.set_type
		self.procedure = make_procedure("PT103", [(self.set_type, 2)])


class TestStandardSets(ProcedureCase):
	def test_child_table_is_permlevel_one_and_r02_may_edit_only_it(self):
		meta = frappe.get_meta("Surgical Procedure Group")
		self.assertEqual(meta.get_field("standard_sets").permlevel, 1)
		perms = {(p.role, p.permlevel): p for p in meta.permissions}
		self.assertTrue(perms[("TC R02", 1)].write)
		self.assertTrue(perms[("TC R02", 0)].read)
		self.assertFalse(perms[("TC R02", 0)].write)

	def test_issue_request_offers_procedures_with_their_standard_sets(self):
		rows = {row["procedure"]: row for row in issue_request.procedures()}
		self.assertEqual(
			rows["PT103"]["sets"],
			[{"set_type": self.set_type, "set_name": rows["PT103"]["sets"][0]["set_name"], "qty": 2}],
		)

	def test_create_for_procedure_sends_one_request_per_standard_set(self):
		needed = str(add_to_date(now_datetime(), hours=3).replace(microsecond=0))
		out = issue_request.create_for_procedure(self.dept, "PT103", needed)
		self.assertNotIn("requests", out)  # khóa "requests" là danh sách đề nghị hôm nay của issue_overview
		self.assertEqual(len(out["request_names"]), 1)
		doc = frappe.get_doc("Set Issue Request", out["request_names"][0])
		self.assertEqual((doc.set_type, doc.qty, doc.docstatus), (self.set_type, 2, 1))

	def test_create_for_procedure_without_standard_sets_is_rejected(self):
		make_procedure("PT103E", [])
		needed = str(add_to_date(now_datetime(), hours=3).replace(microsecond=0))
		with self.assertRaises(issue_request.RequestRejected) as raised:
			issue_request.create_for_procedure(self.dept, "PT103E", needed)
		self.assertEqual(raised.exception.code, "NO_STANDARD_SETS")


class TestSpecialty(ProcedureCase):
	def test_set_type_has_specialty_link_to_department_and_filters_by_it(self):
		field = frappe.get_meta("Instrument Set Type").get_field("specialty")
		self.assertEqual((field.fieldtype, field.options), ("Link", "Department"))
		self.assertTrue(field.in_standard_filter)
		frappe.db.set_value("Instrument Set Type", self.set_type, "specialty", self.dept)
		found = frappe.get_all("Instrument Set Type", filters={"specialty": self.dept}, pluck="name")
		self.assertIn(self.set_type, found)


class TestT8RoomAndProcedure(ProcedureCase):
	def confirm(self, pack=None, **kwargs):
		values = {"patient_code": "BN10300001", "surgery_code": "CA-103", **kwargs}
		return usage.confirm((pack or self.pack).name, STATION, self.nurse, **values)

	def test_room_of_the_department_and_procedure_are_recorded(self):
		room = make_unit("Phòng mổ T8 103", self.dept, "Operating Room")
		out = self.confirm(room_unit=room.name, procedure_group="PT103")
		record = frappe.get_doc("Usage Record", out["usage"])
		self.assertEqual((record.room_unit, record.procedure_group), (room.name, "PT103"))

	def test_room_and_procedure_are_optional(self):
		out = self.confirm()
		record = frappe.get_doc("Usage Record", out["usage"])
		self.assertFalse(record.room_unit or record.procedure_group)
		self.assertIsNone(out["standard_check"])

	def test_room_of_another_department_is_rejected(self):
		other = make_unit("Phòng khoa khác 103", make_department("Khoa khác 103"), "Operating Room")
		with self.assertRaises(Exception) as raised:
			self.confirm(room_unit=other.name)
		self.assertEqual(getattr(raised.exception, "block", None).code, "ROOM_INVALID")
		self.assertEqual(frappe.db.get_value("Pack", self.pack.name, "status"), "Issued")

	def test_standard_check_lists_sets_still_missing_in_the_surgery(self):
		out = self.confirm(procedure_group="PT103")
		check = out["standard_check"]
		self.assertEqual(check["procedure"], "PT103")
		missing = {row["set_type"]: row for row in check["missing"]}
		self.assertEqual(missing[self.set_type]["missing"], 1)  # cần 2, đã quét 1 trong ca CA-103
		second = issue(make_stocked_pack(set_type=self.set_type), self.dept)
		out = self.confirm(second, procedure_group="PT103")
		self.assertEqual(out["standard_check"]["missing"], [])

	def test_rooms_for_t8_come_from_the_scanner_department(self):
		room = make_unit("Phòng thủ thuật T8 103", self.dept, "Procedure Room")
		options = usage.t8_options(self.nurse)
		self.assertIn(room.name, {row["name"] for row in options["rooms"]})
		self.assertIn("PT103", {row["procedure"] for row in options["procedures"]})
