"""Xóa tài khoản User (A-170): chỉ chặn khi tài khoản đã đăng nhập hoặc đã phát sinh dữ liệu.

Tài khoản tạo nhầm, chưa đăng nhập, chưa có dữ liệu → để Frappe xóa như bình thường (kể cả kiểm liên kết của Frappe).
"""

import frappe
from frappe.utils import now_datetime

from tracecore.core import audit
from tracecore.tests.factories import make_user
from tracecore.tests.utils import IsolatedTestCase

BLOCKED_TEXT = "already has data and cannot be deleted"


class TestUserDelete(IsolatedTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		self.user = make_user("user.delete.fresh@example.test", ("TC R04",))

	def assert_blocked(self):
		with self.assertRaises(frappe.LinkExistsError) as ctx:
			frappe.delete_doc("User", self.user)
		self.assertIn(BLOCKED_TEXT, str(ctx.exception))
		self.assertIn("Enabled", str(ctx.exception))  # hướng dẫn bỏ tick "Đã bật" thay vì xóa
		self.assertTrue(frappe.db.exists("User", self.user))

	def test_hook_no_longer_blocks_user_delete_unconditionally(self):
		from tracecore import hooks

		self.assertEqual(hooks.doc_events["User"]["on_trash"], "tracecore.core.account.on_user_trash")

	def test_fresh_user_without_login_or_data_is_deleted_and_audited(self):
		frappe.delete_doc("User", self.user)
		self.assertFalse(frappe.db.exists("User", self.user))
		self.assertTrue(
			frappe.db.exists("Audit Log", {"action": "Delete", "ref_doctype": "User", "ref_name": self.user})
		)

	def test_user_who_has_logged_in_is_blocked(self):
		frappe.db.set_value("User", self.user, "last_login", now_datetime(), update_modified=False)
		self.assert_blocked()

	def test_login_activity_without_last_login_is_blocked(self):
		frappe.get_doc(
			{
				"doctype": "Activity Log",
				"subject": "login",
				"operation": "Login",
				"status": "Success",
				"user": self.user,
				"full_name": self.user,
			}
		).insert(ignore_permissions=True)
		self.assert_blocked()

	def test_user_with_audit_trail_is_blocked(self):
		frappe.set_user(self.user)
		audit.log("Update", "User", self.user, new={"event": "test"})
		frappe.set_user("Administrator")
		self.assert_blocked()

	def test_user_who_created_a_record_is_blocked(self):
		doc = frappe.get_doc({"doctype": "Cost Category", "category_name": "User delete test"}).insert(
			ignore_permissions=True
		)
		frappe.db.set_value("Cost Category", doc.name, "owner", self.user, update_modified=False)
		self.assert_blocked()

	def test_audit_rows_written_about_the_user_by_others_do_not_count(self):
		# Tạo tài khoản ghi Audit "Account Created" do Administrator thực hiện → không phải dữ liệu của user
		self.assertTrue(frappe.db.exists("Audit Log", {"ref_doctype": "User", "ref_name": self.user}))
		frappe.delete_doc("User", self.user)
		self.assertFalse(frappe.db.exists("User", self.user))

	def test_frappe_rules_still_apply_to_standard_users(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("User", "Guest")
