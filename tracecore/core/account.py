"""Account policy, credential changes and reversible Employee offboarding (FEAT-003)."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, date_diff, escape_html, get_url, getdate, now_datetime, today
from frappe.utils.password import check_password, get_decrypted_password, update_password

from tracecore.core import audit, station_auth
from tracecore.core.errors import BlockedError

PASSWORD_MIN_LENGTH = 10
PASSWORD_EXPIRY_DAYS = 90
WEB_ROLES = frozenset(("TC R01", "TC R02", "TC R09", "TC R10"))


def _has_role(role, user=None):
	# frappe.get_roles("Administrator") synthesizes every role. Business authority
	# must instead be explicitly assigned, including for the framework superuser.
	return bool(
		frappe.db.exists(
			"Has Role", {"parent": user or frappe.session.user, "parenttype": "User", "role": role}
		)
	)


def require_r10(install_creation=False):
	# Cài đặt, và `bench run-tests`: Frappe/ERPNext tạo test record User và chạy setup wizard bằng Administrator trước
	# khi có R10 nào. Cờ in_test chỉ bật trong test runner nên production không bị nới (chỉ tạo mới, không đặt lại/tắt).
	if (
		install_creation
		and (frappe.flags.in_install or frappe.flags.in_test)
		and frappe.session.user == "Administrator"
	):
		return
	if not _has_role("TC R10"):
		frappe.throw(_("Only R10 can create or disable accounts."), frappe.PermissionError)


def validate_password(password):
	if not isinstance(password, str) or len(password) < PASSWORD_MIN_LENGTH:
		frappe.throw(_("Password must contain at least 10 characters."))


def password_is_expired(user):
	if user in frappe.STANDARD_USERS:
		return False
	row = frappe.db.get_value("User", user, ["last_password_reset_date", "creation"], as_dict=True)
	return (
		not row
		or date_diff(today(), row.last_password_reset_date or getdate(row.creation)) >= PASSWORD_EXPIRY_DAYS
	)


def on_login(login_manager):
	if password_is_expired(login_manager.user):
		frappe.throw(
			_("Password expired. Change your password before signing in."), frappe.AuthenticationError
		)


def validate_user(doc, method=None):
	before = doc.get_doc_before_save()
	if doc.is_new():
		require_r10(install_creation=True)
		# A-163 a: không gửi email link đặt mật khẩu của Frappe (gửi thư riêng không chứa mật khẩu/khóa đặt lại);
		# mật khẩu R10 đặt khi tạo là mật khẩu tạm, phải đổi ở lần đăng nhập đầu
		doc.flags.no_welcome_mail = True
		doc.flags.tc_temporary_password = bool(doc.get("new_password"))
	elif before and cint(doc.enabled) != cint(before.enabled):
		require_r10()
	if before and str(doc.last_password_reset_date) != str(before.last_password_reset_date):
		frappe.throw(
			_("Use account credential actions to change or reset a password."), frappe.PermissionError
		)
	if doc.get("new_password"):
		validate_password(doc.new_password)
		if not doc.is_new():
			frappe.throw(
				_("Use account credential actions to change or reset a password."), frappe.PermissionError
			)


def _setup_new_account(doc):
	"""A-163 a: chạy sau khi Frappe lưu mật khẩu của User mới (on_update trong lúc insert)."""
	if doc.flags.tc_account_ready or doc.name in frappe.STANDARD_USERS:
		return
	doc.flags.tc_account_ready = True
	if doc.flags.tc_temporary_password:
		# như R10 đặt lại (FR-M9-09.1): Frappe chuyển người dùng sang trang đổi mật khẩu khi đăng nhập
		frappe.db.set_value("User", doc.name, "last_password_reset_date", "1900-01-01")
	if cint(doc.send_welcome_email) and doc.email:
		send_account_email(doc.email)


def send_account_email(email):
	"""Thư báo tài khoản: tên đăng nhập + link trang đăng nhập; không chứa mật khẩu hay khóa đặt lại (FR-M9-09.1)."""
	login_url = get_url("/login")
	lines = (
		_("Your TraceCore account has been created."),
		_("Username: {0}").format(escape_html(email)),
		_(
			"The system administrator will give you a temporary password in person. It is never sent by email."
		),
		_("At your first sign-in you must set a new password."),
		_("If your role uses two-factor authentication, a verification code will be sent to this email."),
		_("Sign in at: {0}").format(f'<a href="{escape_html(login_url)}">{escape_html(login_url)}</a>'),
	)
	try:
		frappe.sendmail(
			recipients=[email],
			subject=_("Your TraceCore account"),
			message="".join(f"<p>{line}</p>" for line in lines),
		)
	except frappe.OutgoingEmailError:
		# chưa có Email Account gửi đi (site mới, CI): tài khoản vẫn tạo xong, báo R10 tự thông báo cho người dùng
		frappe.clear_last_message()
		frappe.msgprint(
			_(
				"The account was created but the notification email was not sent: no outgoing email account is set up."
			),
			indicator="orange",
		)


def user_updated(doc, method=None):
	if method == "on_update" and doc.flags.in_insert:
		_setup_new_account(doc)
	before = doc.get_doc_before_save()
	if before and before.enabled and not doc.enabled:
		for employee in frappe.get_all("Employee", filters={"user_id": doc.name}, pluck="name"):
			frappe.db.set_value("Employee", employee, "tc_card_enabled", 0)
			station_auth.close_employee_sessions(employee)
		audit.log("Update", "User", doc.name, new={"event": "Account Disabled"})
	elif method == "after_insert":
		audit.log("Create", "User", doc.name, new={"event": "Account Created"})


# A-170: nguồn cho biết tài khoản đã "phát sinh dữ liệu": nhật ký do chính user thực hiện (Audit Log `user`, Activity
# Log `user` gồm cả đăng nhập) và bản ghi user tạo (Version, Comment, mọi DocType của TraceCore theo `owner`).
# Audit Log người khác ghi VỀ tài khoản (vd "Account Created") không tính; Audit Log nằm trong ignore_links_on_delete.
USER_ACTIVITY_SOURCES = (
	("Activity Log", "user"),
	("Audit Log", "user"),
	("Version", "owner"),
	("Comment", "owner"),
)


def _user_has_data(user):
	for doctype, field in USER_ACTIVITY_SOURCES:
		if frappe.db.exists(doctype, {field: user}):
			return True
	modules = frappe.get_all("Module Def", filters={"app_name": "tracecore"}, pluck="name")
	for doctype in frappe.get_all(
		"DocType",
		filters={"module": ("in", modules), "istable": 0, "issingle": 0, "is_virtual": 0},
		pluck="name",
	):
		if frappe.db.exists(doctype, {"owner": user}):
			return True
	return False


def on_user_trash(doc, method=None):
	"""Handler on_trash của User (A-170): chặn khi tài khoản đã đăng nhập hoặc đã có dữ liệu; còn lại để Frappe xử lý.

	Frappe vẫn tự chặn tài khoản chuẩn (Administrator, Guest) và tài khoản còn liên kết (vd Employee.user_id)."""
	if doc.name in ("Administrator", "Guest"):
		return
	if doc.get("last_login") or _user_has_data(doc.name):
		frappe.throw(
			_(
				"Account {0} already has data and cannot be deleted. Untick 'Enabled' to disable the account instead."
			).format(doc.name),
			frappe.LinkExistsError,
			title=_("Cannot delete account"),
		)
	if not doc.flags.tc_delete_logged:  # on_trash có thể chạy hai lần
		doc.flags.tc_delete_logged = True
		audit.log("Delete", "User", doc.name, old={"event": "Account Deleted", "email": doc.email})


def validate_employee(doc, method=None):
	before = doc.get_doc_before_save()
	if before:
		station_auth.lock_employee(doc.name)
		if (doc.user_id or "") != (before.user_id or ""):
			require_r10()
	if before and (
		cint(doc.tc_pin_reset_required) != cint(before.tc_pin_reset_required)
		or doc.tc_pin_hash != before.tc_pin_hash
	):
		frappe.throw(_("Use account credential actions to change or reset a PIN."), frappe.PermissionError)
	doc.tc_card_id = station_auth.normalize_card_id(doc.tc_card_id)
	if doc.tc_card_id and frappe.db.exists(
		"Employee", {"tc_card_id": doc.tc_card_id, "name": ["!=", doc.name or ""]}
	):
		frappe.throw(_("Station card ID must be unique."))
	if doc.status == "Left":
		if doc.user_id or (before and before.user_id):
			require_r10()
		doc.tc_card_enabled = 0
	elif before and before.user_id and not doc.user_id:
		doc.tc_card_enabled = 0


def employee_updated(doc, method=None):
	before = doc.get_doc_before_save()
	link_changed = before and (doc.user_id or "") != (before.user_id or "")
	if doc.status == "Left" or not doc.tc_card_enabled or link_changed:
		station_auth.close_employee_sessions(doc.name)
	if doc.status == "Left":
		for user_id in {doc.user_id, before.user_id if before else None} - {None, ""}:
			user = frappe.get_doc("User", user_id)
			if user.enabled:
				user.enabled = 0
				user.save(ignore_permissions=True)
	if before and (doc.status != before.status or doc.tc_card_enabled != before.tc_card_enabled):
		audit.log(
			"Update",
			"Employee",
			doc.name,
			new={
				"event": "Employee Access Changed",
				"status": doc.status,
				"card_enabled": cint(doc.tc_card_enabled),
			},
		)


def _record_password(user, password, reset=False):
	validate_password(password)
	update_password(user, password, logout_all_sessions=True)
	frappe.db.set_value(
		"User",
		user,
		{"last_password_reset_date": "1900-01-01" if reset else today(), "reset_password_key": ""},
	)
	for employee in frappe.get_all("Employee", filters={"user_id": user}, pluck="name"):
		station_auth.close_employee_sessions(employee)
	audit.log("Update", "User", user, new={"event": "Password Reset" if reset else "Password Changed"})


@frappe.whitelist(methods=["POST"])
def change_password(old_password, new_password):
	if frappe.session.user in frappe.STANDARD_USERS:
		frappe.throw(_("Sign in with an employee account."), frappe.PermissionError)
	check_password(frappe.session.user, old_password)
	_record_password(frappe.session.user, new_password)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def update_web_password(new_password, logout_all_sessions=0, key=None, old_password=None):
	"""Change credentials without creating a session; normal login still requires OTP."""
	from frappe.core.doctype.user.user import _get_user_for_update_password

	validate_password(new_password)
	if key:
		resolved = _get_user_for_update_password(key, None)
	elif old_password and frappe.session.user not in frappe.STANDARD_USERS:
		resolved = frappe._dict(user=check_password(frappe.session.user, old_password))
	else:
		resolved = frappe._dict()
	if resolved.get("message"):
		frappe.local.response.http_status_code = 410
		return resolved.message
	if (
		not resolved.get("user")
		or resolved.user in frappe.STANDARD_USERS
		or not frappe.db.get_value("User", resolved.user, "enabled")
	):
		frappe.throw(_("Current password or a valid recovery key is required."), frappe.AuthenticationError)
	_record_password(resolved.user, new_password)
	return "/login"


@frappe.whitelist(allow_guest=True, methods=["POST"])
def reject_email_reset(user=None):
	frappe.throw(_("Ask R10 or a PIN-verified R02 to reset your account."), frappe.PermissionError)


def require_pin_changed(employee):
	# Use the current locked row, not a transaction snapshot from before revocation.
	row = station_auth.lock_employee(employee)
	if row and row.tc_pin_reset_required:
		raise station_auth._block(
			"PIN_CHANGE_REQUIRED",
			"PIN change required",
			"A supervisor reset this PIN.",
			"Change your PIN before continuing.",
		)


def change_station_pin(employee, old_pin, new_pin, station=None, client_ts=None):
	"""Nhân viên tự đổi PIN trạm (FR-M9-09): xác thực lại PIN cũ (tính vào khóa 3 lần sai), PIN mới 6 số và khác PIN cũ,
	rồi tắt cờ PIN tạm (FR-M9-09.1). Lỗi nghiệp vụ ném `BlockedError`; Audit không chứa PIN."""
	station_auth.verify_pin(employee, old_pin, client_ts=client_ts)
	if old_pin == new_pin:
		raise station_auth._block(
			"PIN_REUSED",
			"New PIN must be different",
			"The new PIN is the same as the current PIN.",
			"Choose a different PIN.",
		)
	station_auth.set_pin(employee, new_pin)
	frappe.db.set_value("Employee", employee, "tc_pin_reset_required", 0)
	audit.log(
		"Update", "Employee", employee, new={"event": "PIN Changed"}, station=station, client_ts=client_ts
	)


def change_pin(token, old_pin, new_pin):
	# Return rejections instead of raising: an exception would roll back the PIN Reject audit.
	# Kiosk gọi qua RPC `tracecore.v1.account.change_pin`.
	try:
		with station_auth.as_session_user(token) as session:
			change_station_pin(session.employee, old_pin, new_pin, station=session.station)
	except BlockedError as error:
		if getattr(frappe.local, "request", None):
			frappe.local.response["http_status_code"] = error.block.http_status
		return {"ok": False, "error": error.block.as_dict()}
	return {"ok": True}


def _authorize_reset(proof, token=None):
	if _has_role("TC R10"):
		return
	if not _has_role("TC R02") or not isinstance(proof, str) or not proof:
		frappe.throw(_("A supervisor station PIN proof is required."), frappe.PermissionError)
	try:
		session = station_auth.consume_pin_proof(token, proof)
		if session.user == frappe.session.user:
			return
	except BlockedError:
		pass
	frappe.throw(_("A supervisor station PIN proof is required."), frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def reset_password(user, new_password, proof=None, token=None):
	validate_password(new_password)
	_authorize_reset(proof, token)
	if user in frappe.STANDARD_USERS or not frappe.db.exists("User", user):
		frappe.throw(_("Choose an employee account."))
	_record_password(user, new_password, reset=True)


@frappe.whitelist(methods=["POST"])
def reset_pin(employee, new_pin, proof=None, token=None):
	_authorize_reset(proof, token)
	_apply_pin_reset(employee, new_pin)


def reset_pin_on_desk(employee, new_pin, supervisor_pin=None):
	"""Đặt PIN trạm từ form Employee (FR-M9-09.1): R10 đặt thẳng; R02 nhập PIN trạm của chính mình thay cho bằng chứng
	phiên trạm và không tự đặt PIN cho mình. Lỗi nghiệp vụ ném `BlockedError`."""
	r10 = _has_role("TC R10")
	if not r10 and not _has_role("TC R02"):
		frappe.throw(_("Only R10 or R02 can set a station PIN."), frappe.PermissionError)
	if not r10:
		own = frappe.db.get_value("Employee", {"user_id": frappe.session.user, "status": "Active"}, "name")
		if own and own == employee:
			raise station_auth._block(
				"OWN_PIN_RESET",
				"Cannot set your own PIN here",
				"R02 cannot set a station PIN for their own employee record.",
				"Change your PIN at a station, or ask R10 to reset it.",
			)
		if not own:
			raise station_auth._block(
				"PIN_INVALID",
				"PIN is incorrect",
				"No employee record with a PIN belongs to this account.",
				"Ask R10 to link your employee record and set your PIN.",
			)
		station_auth.verify_pin(own, supervisor_pin or "")
	_apply_pin_reset(employee, new_pin)


def employee_onload(doc, method=None):
	# PIN chỉ nằm mã hóa trong bảng __Auth (cột tc_pin_hash luôn trống): form Employee cần biết đã có PIN hay chưa
	doc.set_onload(
		"tc_has_pin",
		bool(
			not doc.is_new()
			and get_decrypted_password("Employee", doc.name, "tc_pin_hash", raise_exception=False)
		),
	)


def _apply_pin_reset(employee, new_pin):
	# PIN do người khác đặt chỉ là PIN tạm: nhân viên phải đổi ở lần quẹt thẻ kế tiếp
	if not frappe.db.exists("Employee", employee):
		frappe.throw(_("Employee {0} does not exist.").format(employee), frappe.DoesNotExistError)
	station_auth.set_pin(employee, new_pin)
	frappe.db.set_value("Employee", employee, "tc_pin_reset_required", 1)
	audit.log("Update", "Employee", employee, new={"event": "PIN Reset"})
