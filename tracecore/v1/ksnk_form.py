"""RPC tracecore.v1.ksnk_form.* — form riêng trong khu KSNK trên trang home (FEAT-122, A-174; FR-M9-48.5).

Thay cho form / danh sách Desk: màn trong khu đọc cấu trúc DocType (``meta``), đọc chứng từ (``get``), danh sách
(``list_rows``) và ghi (``save``: lưu, ghi sổ, hủy). Chỉ DocType khai trong ``tracecore.ui.ksnk_forms``; quyền là
DocPerm thật (kể cả permlevel), quy tắc nghiệp vụ là validate của chính DocType. Mã người bệnh (trường Password) không
bao giờ gửi về trình duyệt; để trống khi lưu thì giữ giá trị cũ (NFR-PRIV-01).
"""

import frappe
from frappe import _
from frappe.model import no_value_fields
from frappe.translate import get_all_translations
from frappe.utils import cint

from tracecore.core import permission_message
from tracecore.core.idempotency import idempotent
from tracecore.ui import ksnk_forms

LAYOUT = {"Section Break", "Tab Break"}
SKIP = {"Column Break", "HTML", "Button", "Fold", "Heading", "Image"}
TABLES = {"Table", "Table MultiSelect"}
SAVEPOINT = "tc_ksnk_form"
LIST_LIMIT = 50
ACTIONS = ("save", "submit", "cancel")
# trường hệ thống không hiện trên form của khu (bản sửa đổi do Frappe ghi khi Amend)
SYSTEM_FIELDS = {"amended_from"}


def _block(code, title, reason, action):
	return {"ok": False, "error": {"code": code, "title": title, "reason": reason, "action": action}}


def _not_permitted(doctype=None, ptype=None):
	"""A-175: nêu lý do thật (Frappe ghi trong message_log, đã bỏ HTML), không nhắc mã vai trò."""
	reason = permission_message.denial_reason() or permission_message.missing_right(doctype, ptype)
	return _block(
		"KSNK_FORM_NOT_PERMITTED",
		_("Not permitted"),
		reason or _("Your roles do not allow this action on this form."),
		_("Ask the system administrator for access, or ask a colleague who has the right."),
	)


def _resolve(value, ptype="read"):
	doctype = ksnk_forms.doctype_of(value)
	if not doctype:
		return None, _block(
			"KSNK_FORM_UNKNOWN",
			_("Form not available"),
			_("This form cannot be opened in the infection control area."),
			_("Go back and use the work item screen."),
		)
	if not frappe.has_permission(doctype, ptype):
		return None, _not_permitted(doctype, ptype)
	return doctype, None


def _options(df):
	if df.fieldtype == "Select":
		return [row for row in (df.options or "").split("\n") if row != ""]
	return df.options or ""


def _t(text, doctype=None):
	"""Nhãn / lựa chọn của DocType: bản dịch ngữ cảnh DocType (như form Desk dịch ``__(label, null, doctype)``), rồi
	ngữ cảnh ``KSNK`` (sửa nghĩa sai của bản dịch chung trong khu), cuối cùng bản dịch chung."""
	if not text:
		return ""
	key = str(text).strip()
	table = get_all_translations(frappe.local.lang or "en")
	return (doctype and table.get(f"{key}:{doctype}")) or table.get(f"{key}:KSNK") or _(text)


def _field(df, read_levels, write_levels, doctype=None):
	if (
		df.fieldtype in SKIP
		or df.hidden
		or df.fieldname in SYSTEM_FIELDS
		or cint(df.permlevel) not in read_levels
	):
		return None
	options = _options(df)
	row = {
		"fieldname": df.fieldname,
		"label": _t(df.label, doctype),
		"fieldtype": df.fieldtype,
		"options": options,
		"reqd": bool(df.reqd),
		"read_only": bool(df.read_only) or cint(df.permlevel) not in write_levels,
		"default": df.default or "",
		"description": _t(df.description, doctype),
		"depends_on": df.depends_on or "",
		"mandatory_depends_on": df.mandatory_depends_on or "",
		"read_only_depends_on": df.read_only_depends_on or "",
		"allow_on_submit": bool(df.allow_on_submit),
		"in_list_view": bool(df.in_list_view),
		"non_negative": bool(df.get("non_negative")),
		"fetch_from": df.get("fetch_from") or "",
	}
	if df.fieldtype == "Select":
		row["option_labels"] = {option: _t(option, doctype) for option in options}
	if df.fieldtype in TABLES:
		child = frappe.get_meta(df.options)
		levels = child.get_permlevel_access("read") or [0]
		writes = child.get_permlevel_access("write") or [0]
		row["child"] = {
			"doctype": df.options,
			"fields": [
				item
				for item in (_field(sub, levels, writes, df.options) for sub in child.fields)
				if item and item["fieldtype"] not in LAYOUT
			],
		}
	return row


def _fields(meta):
	read_levels = meta.get_permlevel_access("read") or [0]
	write_levels = meta.get_permlevel_access("write") or [0]
	rows = [_field(df, read_levels, write_levels, meta.name) for df in meta.fields]
	return [row for row in rows if row]


def _list_fields(meta):
	keep = [
		df
		for df in meta.fields
		if df.in_list_view
		and df.fieldtype not in no_value_fields
		and df.fieldtype not in ("Password", "Text Editor")
	]
	return [
		{
			"fieldname": df.fieldname,
			"label": _t(df.label, meta.name),
			"fieldtype": df.fieldtype,
			"option_labels": {option: _t(option, meta.name) for option in _options(df)}
			if df.fieldtype == "Select"
			else {},
		}
		for df in keep[:4]
		if df.fieldname != meta.title_field  # tiêu đề đã hiện dưới mã ở cột Mã
	]


def _rights(doctype, doc=None):
	writable = ksnk_forms.writable(doctype)
	rights = {"read": bool(frappe.has_permission(doctype, "read", doc=doc))}
	for ptype in ("create", "write", "submit", "cancel"):
		if ptype == "create" and doc is not None:
			rights[ptype] = writable and bool(frappe.has_permission(doctype, "create"))
			continue
		rights[ptype] = writable and bool(frappe.has_permission(doctype, ptype, doc=doc))
	return rights


@frappe.whitelist(methods=["GET"])
def meta(doctype):
	"""Cấu trúc form: trường nhập theo thứ tự (Section Break = tiêu đề nhóm), bảng con, quyền của người gọi."""
	name, block = _resolve(doctype)
	if block:
		return block
	info = frappe.get_meta(name)
	return {
		"ok": True,
		"doctype": name,
		"slug": ksnk_forms.slug_of(name),
		"label": _(name),
		"is_submittable": bool(info.is_submittable),
		"issingle": bool(info.issingle),
		"title_field": info.title_field or "",
		"fields": _fields(info),
		"list_fields": _list_fields(info),
		"perms": _rights(name),
		"form": ksnk_forms.options(name),
	}


def _link_titles(doc, info):
	"""Tiêu đề của giá trị ô Link (đích có title_field, vd việc theo dõi mã băm → tiêu đề việc, phòng cách ly PCL-0006 →
	mã phòng, khoa → tên khoa): {path: tiêu đề}. Chỉ đọc khi người gọi có quyền đọc đích; không có thì form hiện mã."""
	out = {}

	def add(path, df, value):
		if df.fieldtype != "Link" or not value or not df.options:
			return
		target = frappe.get_meta(df.options)
		# Department (HRMS) không khai title_field: tên khoa "Cấp cứu" thay "Cấp cứu - MD"
		title = "department_name" if df.options == "Department" else target.title_field
		if not title or title == "name" or not target.get_field(title):
			return
		# tên khoa không nhạy cảm (như danh sách khoa của khu); đích khác cần quyền đọc
		if df.options != "Department" and not frappe.has_permission(df.options, "read"):
			return
		text = frappe.db.get_value(df.options, value, title)
		if text and text != value:
			out[path] = str(text)

	for df in info.fields:
		if df.fieldtype in TABLES:
			child = frappe.get_meta(df.options)
			for index, row in enumerate(doc.get(df.fieldname) or []):
				for sub in child.fields:
					add(f"{df.fieldname}.{index}.{sub.fieldname}", sub, row.get(sub.fieldname))
		else:
			add(df.fieldname, df, doc.get(df.fieldname))
	return out


def _clean(doc, info):
	"""Dict của chứng từ: bỏ giá trị trường Password (cả bảng con), ghi lại trường nào đã có giá trị."""
	data = doc.as_dict(convert_dates_to_str=True, no_nulls=False)
	passwords = []
	for df in info.fields:
		if df.fieldtype == "Password":
			if data.get(df.fieldname):
				passwords.append(df.fieldname)
			data[df.fieldname] = ""
		elif df.fieldtype in TABLES:
			child = frappe.get_meta(df.options)
			hidden = [sub.fieldname for sub in child.fields if sub.fieldtype == "Password"]
			for row in data.get(df.fieldname) or []:
				for fieldname in hidden:
					row[fieldname] = ""
	return data, passwords


@frappe.whitelist(methods=["GET"])
def get(doctype, name=None):
	"""Một chứng từ để sửa trong khu: giá trị (không có mã người bệnh), trạng thái, quyền trên chính chứng từ."""
	dt, block = _resolve(doctype)
	if block:
		return block
	info = frappe.get_meta(dt)
	if info.issingle:
		name = dt
	if not name or (not info.issingle and not frappe.db.exists(dt, name)):
		return _block(
			"KSNK_FORM_NOT_FOUND",
			_("Record not found"),
			_("{0} {1} does not exist or was removed.").format(_(dt), name or ""),
			_("Go back to the list and choose another record."),
		)
	doc = frappe.get_doc(dt, name)
	if not doc.has_permission("read"):
		return _not_permitted(dt, "read")
	doc.apply_fieldlevel_read_permissions()
	data, passwords = _clean(doc, info)
	return {
		"ok": True,
		"doctype": dt,
		"name": doc.name,
		"title": doc.get_title() or doc.name,
		"docstatus": doc.docstatus,
		"doc": data,
		"passwords_set": passwords,
		"perms": _rights(dt, doc),
		"link_titles": _link_titles(doc, info),
	}


def _child_rows(df, rows):
	child = frappe.get_meta(df.options)
	allowed = {sub.fieldname for sub in child.fields if sub.fieldtype not in no_value_fields} | {"name"}
	clean = []
	for row in rows or []:
		if isinstance(row, dict):
			clean.append({key: value for key, value in row.items() if key in allowed})
	return clean


def _apply(doc, info, values):
	write_levels = info.get_permlevel_access("write") or [0]
	for key, value in (values or {}).items():
		df = info.get_field(key)
		if not df or cint(df.permlevel) not in write_levels:
			continue
		if df.fieldtype in TABLES:
			doc.set(key, _child_rows(df, value))
			continue
		if df.fieldtype in no_value_fields or (df.read_only and df.fieldtype != "Password"):
			continue
		if df.fieldtype == "Password" and not value:
			continue  # để trống = giữ mã cũ (không bao giờ gửi về trình duyệt)
		doc.set(key, value)


def _reason(error):
	"""Mọi thông báo Frappe ghi trong lúc lưu (message_log là dict, không phải chuỗi), chữ thường, theo thứ tự; không
	có thì lời của lỗi. Thiếu trường bắt buộc: Frappe ghi từng nhãn vào message_log, lời lỗi chỉ có tên trường."""
	messages = []
	for row in frappe.local.message_log or []:
		if isinstance(row, str):
			row = frappe.parse_json(row)
		text = permission_message.to_text(row.get("message") if isinstance(row, dict) else "")
		if text and text not in messages:
			messages.append(text)
	text = " ".join(messages) or permission_message.to_text(str(error) or "")
	return text or _("The data was not accepted.")


@frappe.whitelist(methods=["POST"])
@idempotent
def save(doctype, doc=None, name=None, action="save", client_ts=None):
	"""Lưu form của khu: ``action`` = save (tạo / sửa), submit (lưu rồi ghi sổ), cancel (hủy chứng từ đã ghi sổ)."""
	dt, block = _resolve(doctype)
	if block:
		return block
	if action not in ACTIONS or not ksnk_forms.writable(dt):
		return _not_permitted(dt, "write")
	info = frappe.get_meta(dt)
	values = frappe.parse_json(doc) if doc else {}
	frappe.db.savepoint(SAVEPOINT)
	frappe.clear_messages()
	try:
		if info.issingle:
			record = frappe.get_doc(dt)
		elif name:
			record = frappe.get_doc(dt, name)
		else:
			record = frappe.new_doc(dt)
		if action == "cancel":
			if not record.has_permission("cancel"):
				return _not_permitted(dt, "cancel")
			record.cancel()
		else:
			new = record.is_new() and not info.issingle
			ptype = "create" if new else "write"
			if not frappe.has_permission(dt, ptype, doc=None if new else record):
				return _not_permitted(dt, ptype)
			_apply(record, info, values)
			if new:
				record.insert()
			else:
				record.save()
			if action == "submit":
				if not record.has_permission("submit"):
					frappe.db.rollback(save_point=SAVEPOINT)
					return _not_permitted(dt, "submit")
				record.submit()
	except frappe.PermissionError:
		block = _not_permitted(dt, action if action != "save" else "write")
		frappe.db.rollback(save_point=SAVEPOINT)
		frappe.clear_messages()
		return block
	except frappe.ValidationError as error:
		reason = _reason(error)
		frappe.db.rollback(save_point=SAVEPOINT)
		frappe.clear_messages()
		return _block(
			"KSNK_FORM_INVALID",
			_("Not saved"),
			reason,
			_("Correct the form, then save again."),
		)
	frappe.clear_messages()
	return {"ok": True, "doctype": dt, "name": record.name, "docstatus": record.docstatus}


@frappe.whitelist(methods=["GET"])
def list_rows(doctype, txt="", start=0, filters=None):
	"""Danh sách trong khu: 50 dòng mới sửa trước, tìm theo mã hoặc tiêu đề; cột theo ``in_list_view``."""
	dt, block = _resolve(doctype)
	if block:
		return block
	info = frappe.get_meta(dt)
	columns = _list_fields(info)
	title = info.title_field if info.title_field and info.get_field(info.title_field) else None
	fields = ["name", "docstatus", "modified"] + [row["fieldname"] for row in columns]
	if title and title not in fields:
		fields.append(title)
	flag = ksnk_forms.options(dt).get("draft_flag")  # A-176 a: cột "Nháp, chưa bật"
	if flag and info.get_field(flag) and flag not in fields:
		fields.append(flag)
	where = {}
	for key, value in (frappe.parse_json(filters) if filters else {}).items():
		if info.get_field(key) and info.get_field(key).fieldtype != "Password":
			where[key] = value
	or_filters = None
	if txt:
		or_filters = {"name": ["like", f"%{txt}%"]}
		if title:
			or_filters[title] = ["like", f"%{txt}%"]
	rows = frappe.get_list(
		dt,
		fields=fields,
		filters=where,
		or_filters=or_filters,
		order_by="modified desc",
		limit_start=cint(start),
		limit_page_length=LIST_LIMIT,
	)
	for row in rows:
		row["title"] = (row.get(title) if title else None) or row["name"]
	return {
		"ok": True,
		"doctype": dt,
		"label": _(dt),
		"columns": columns,
		"rows": rows,
		"more": len(rows) == LIST_LIMIT,
		"perms": _rights(dt),
	}
