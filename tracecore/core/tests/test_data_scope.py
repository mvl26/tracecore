"""Phạm vi dữ liệu toàn viện (A-175): R01, R10, R11 không bị User Permission Employee (HRMS) hay Department (mạng lưới
viên) thu hẹp; thông báo chặn quyền nêu nguyên nhân thật, không có HTML thô."""

import importlib

import frappe

from tracecore.core import data_scope, permission_message
from tracecore.infection_program import network
from tracecore.infection_program.tests import ic_fixtures as fx
from tracecore.tests import factories
from tracecore.tests.utils import IsolatedTestCase

test_dependencies = ["Company"]


def _permissions(user, allow):
	return set(frappe.get_all("User Permission", filters={"user": user, "allow": allow}, pluck="for_value"))


class TestDataScope(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")

	def test_wide_scope_roles(self):
		self.assertEqual(data_scope.WIDE_SCOPE_ROLES, ("TC R01", "TC R10", "TC R11"))
		wide = factories.make_user("scope-wide-r11@example.com", ["TC R11"])
		narrow = factories.make_user("scope-narrow-r12@example.com", ["TC R12"])
		self.assertTrue(data_scope.is_wide_scope(wide))
		self.assertFalse(data_scope.is_wide_scope(narrow))
		self.assertFalse(data_scope.is_wide_scope(None))

	def test_regular_user_keeps_hrms_employee_permission(self):
		user = factories.make_user("scope-plain@example.com", ["TC R12"])
		employee = factories.make_employee(first_name="Scope Plain", user_id=user).name
		self.assertEqual(_permissions(user, "Employee"), {employee})

	def test_wide_user_linked_to_employee_gets_no_employee_permission(self):
		for role in data_scope.WIDE_SCOPE_ROLES:
			with self.subTest(role=role):
				user = factories.make_user(f"scope-{role[-3:].lower()}@example.com", [role])
				employee = factories.make_employee(first_name=f"Scope {role}", user_id=user)
				self.assertEqual(_permissions(user, "Employee"), set())
				self.assertEqual(employee.create_user_permission, 0)

	def test_granting_wide_role_releases_existing_permissions(self):
		user = factories.make_user("scope-promote@example.com", ["TC R12"])
		employee = factories.make_employee(first_name="Scope Promote", user_id=user).name
		self.assertEqual(_permissions(user, "Employee"), {employee})
		user_doc = frappe.get_doc("User", user)
		user_doc.add_roles("TC R01")
		self.assertEqual(_permissions(user, "Employee"), set())
		self.assertEqual(_permissions(user, "Company"), set())
		self.assertEqual(frappe.db.get_value("Employee", employee, "create_user_permission"), 0)

	def test_wide_user_sees_other_employees(self):
		other = factories.make_employee(first_name="Scope Other").name
		user = factories.make_user("scope-see@example.com", ["TC R12"])
		factories.make_employee(first_name="Scope Seer", user_id=user)
		frappe.get_doc("User", user).add_roles("TC R01")
		frappe.set_user(user)
		self.assertIn(other, frappe.get_list("Employee", pluck="name", limit_page_length=0))

	def test_patch_cleans_existing_data(self):
		department = fx.required_department("KSNK Scope Patch")
		user = factories.make_user("scope-patch@example.com", ["TC R12"])
		employee = factories.make_employee(first_name="Scope Patch", department=department, user_id=user).name
		fx.network_member(employee, department, "Nurse")
		self.assertIn("TC R12", frappe.get_roles(user))
		# dữ liệu cũ: role R01 được gán thẳng vào DB, hook không chạy
		frappe.get_doc(
			{
				"doctype": "Has Role",
				"parent": user,
				"parenttype": "User",
				"parentfield": "roles",
				"role": "TC R01",
			}
		).db_insert()
		frappe.clear_cache(user=user)
		self.assertEqual(_permissions(user, "Employee"), {employee})
		importlib.import_module("tracecore.patches.v0_1.a175_wide_scope_permissions").execute()
		self.assertEqual(_permissions(user, "Employee"), set())
		self.assertEqual(_permissions(user, "Department"), set())
		self.assertNotIn("TC R12", frappe.get_roles(user))
		self.assertTrue(frappe.db.exists("IC Network Member", {"employee": employee, "is_active": 1}))
		self.assertTrue(network.R12_ROLE)


class TestPermissionMessage(IsolatedTestCase):
	def test_reason_strips_html_and_keeps_breaks(self):
		frappe.clear_messages()
		frappe.msgprint(
			"Not allowed for record linked to Department 'X - MD' in field Department<br>User <strong>a@b</strong> has no access"
		)
		reason = permission_message.denial_reason()
		self.assertNotIn("<", reason)
		self.assertIn("Department. User a@b has no access", reason)
		frappe.clear_messages()

	def test_reason_falls_back_to_error_message_flag(self):
		frappe.clear_messages()
		frappe.flags.error_message = "You need the <b>create</b> permission"
		self.addCleanup(frappe.flags.pop, "error_message", None)
		self.assertEqual(permission_message.denial_reason(), "You need the create permission")

	def test_ksnk_form_block_carries_real_reason(self):
		from tracecore.v1 import ksnk_form

		frappe.clear_messages()
		frappe.msgprint(
			"Linked to Department 'X - MD' in field Department<br>User <strong>u</strong> has no access"
		)
		error = ksnk_form._not_permitted()["error"]
		self.assertIn("Department 'X - MD'", error["reason"])
		self.assertNotIn("<", error["reason"])
		self.assertNotIn("R10", error["action"])
		frappe.clear_messages()
		error = ksnk_form._not_permitted("IC Annual Plan", "create")["error"]
		self.assertIn("IC Annual Plan", error["reason"])
		self.assertIn("create", error["reason"])

	def test_reason_empty_when_nothing_logged(self):
		frappe.clear_messages()
		frappe.flags.pop("error_message", None)
		self.assertEqual(permission_message.denial_reason(), "")

	def test_missing_right_sentence(self):
		self.assertEqual(
			permission_message.missing_right("IC Annual Plan", "create"),
			"You do not have the right to create IC Annual Plan.",
		)
		self.assertIn("view", permission_message.missing_right("IC Annual Plan", None))
		self.assertEqual(permission_message.missing_right(None, "read"), "")
