/* global TcFlowKsnk */
// Form riêng trong khu KSNK (FEAT-122, A-174; FR-M9-48.5): mọi chỗ trước đây mở form / danh sách / báo cáo Desk
// (`/app/<doctype>/new`, `/app/<doctype>/<mã>`, `/app/<doctype>`, `/app/query-report/<tên>`) nay mở màn riêng ngay
// trong khu, cùng khuôn v2 (màn phẳng, nút lớn, lỗi chặn inline). Form đọc cấu trúc DocType qua
// tracecore.v1.ksnk_form.meta và ghi qua tracecore.v1.ksnk_form.save (@idempotent); quyền là DocPerm thật. Mã người
// bệnh (trường Password) không bao giờ hiện lại; để trống khi lưu thì giữ mã cũ (NFR-PRIV-01).

const TC_KSNK_FORM = {
	meta: "tracecore.v1.ksnk_form.meta",
	get: "tracecore.v1.ksnk_form.get",
	list: "tracecore.v1.ksnk_form.list_rows",
	save: "tracecore.v1.ksnk_form.save",
	search: "frappe.desk.search.search_link",
	report: "frappe.desk.query_report.run",
	script: "frappe.desk.query_report.get_script",
	exportReport: "/api/method/frappe.desk.query_report.export_query",
	upload: "/api/method/upload_file",
};
const TC_KSNK_FORM_LAYOUT = ["Section Break", "Tab Break"];
const TC_KSNK_FORM_TABLES = ["Table", "Table MultiSelect"];
const TC_KSNK_FORM_TEXT = [
	"Small Text",
	"Text",
	"Long Text",
	"Text Editor",
	"Code",
	"Markdown Editor",
];
const TC_KSNK_FORM_NUMBER = ["Int", "Float", "Currency", "Percent"];
const TC_KSNK_REPORT_ROWS = 300;

// Phần thuần (test Node): đọc địa chỉ Desk, điều kiện hiện trường, đổi giá trị ngày giờ
const TcKsnkFormKit = {
	// địa chỉ Desk → việc mở trong khu; null = không phải form / danh sách / báo cáo Desk (tải file, trang trạm)
	parse(href) {
		const text = String(href || "").split("#")[0];
		if (!text.startsWith("/app/")) return null; // địa chỉ ngoài (http://, //, /api, /files) không phải màn Desk
		const cut = text.indexOf("?");
		const path = cut < 0 ? text : text.slice(0, cut);
		const search = cut < 0 ? "" : text.slice(cut);
		let parts;
		try {
			parts = path
				.slice(5)
				.split("/")
				.filter(Boolean)
				.map((part) => decodeURIComponent(part));
		} catch (error) {
			return null;
		}
		const query = {};
		new URLSearchParams(search).forEach((value, key) => {
			query[key] = value;
		});
		if (!parts.length || parts[0] === "station") return null;
		if (parts[0] === "tracecore") return { kind: "home", href: path + search };
		if (parts[0] === "query-report")
			return parts[1] ? { kind: "report", report: parts[1], filters: query } : null;
		const slug = parts[0];
		if (parts.length === 1 || parts[1] === "view")
			return { kind: "list", slug, filters: query };
		if (parts[1] === "new" || /^new-/.test(parts[1]))
			return { kind: "form", slug, name: null, values: query };
		return { kind: "form", slug, name: parts.slice(1).join("/"), values: {} };
	},

	empty(value) {
		return (
			value === undefined ||
			value === null ||
			value === "" ||
			(Array.isArray(value) && !value.length)
		);
	},

	// depends_on của DocType: "eval:<biểu thức>" hoặc tên trường; biểu thức lỗi thì coi như hiện
	visible(expr, doc, parent) {
		if (!expr) return true;
		const text = String(expr).trim();
		if (text.startsWith("eval:")) {
			try {
				// biểu thức lấy từ DocType JSON của app (không phải dữ liệu người dùng), như form Desk
				// eslint-disable-next-line no-new-func
				return Boolean(
					new Function("doc", "parent", `return (${text.slice(5)});`)(
						doc || {},
						parent || doc || {}
					)
				);
			} catch (error) {
				return true;
			}
		}
		return !TcKsnkFormKit.empty((doc || {})[text]) && (doc || {})[text] !== 0;
	},

	// "2026-12-03 10:20:00" ↔ "2026-12-03T10:20" (ô datetime-local)
	toInput(fieldtype, value) {
		if (TcKsnkFormKit.empty(value)) return "";
		const text = String(value);
		if (fieldtype === "Datetime") return text.replace(" ", "T").slice(0, 16);
		if (fieldtype === "Date") return text.slice(0, 10);
		if (fieldtype === "Time") return text.slice(0, 5);
		return text;
	},

	fromInput(fieldtype, value) {
		if (value === "" || value === undefined || value === null) return "";
		if (fieldtype === "Datetime") {
			const text = String(value).replace("T", " ");
			return text.length === 16 ? `${text}:00` : text;
		}
		if (fieldtype === "Time") return String(value).length === 5 ? `${value}:00` : value;
		if (fieldtype === "Int") return Number.parseInt(value, 10);
		if (["Float", "Currency", "Percent"].includes(fieldtype))
			return Number(String(value).replace(",", "."));
		return value;
	},

	// giá trị mặc định của trường khi tạo mới
	initial(field, today, now, user) {
		const raw = field.default;
		if (TC_KSNK_FORM_TABLES.includes(field.fieldtype)) return [];
		if (raw === "" || raw === undefined || raw === null)
			return field.fieldtype === "Check" ? 0 : "";
		const lower = String(raw).toLowerCase();
		if (lower === "today") return today;
		if (lower === "now") return field.fieldtype === "Datetime" ? now : today;
		if (raw === "__user") return user;
		if (field.fieldtype === "Check") return Number(raw) ? 1 : 0;
		if (TC_KSNK_FORM_NUMBER.includes(field.fieldtype)) return Number(raw);
		return raw;
	},

	// trường bắt buộc còn trống (đang hiện); trả nhãn để báo lỗi chặn
	missing(fields, doc) {
		const out = [];
		(fields || []).forEach((field) => {
			if (TC_KSNK_FORM_LAYOUT.includes(field.fieldtype) || field.read_only) return;
			if (!TcKsnkFormKit.visible(field.depends_on, doc)) return;
			const required =
				field.reqd ||
				(field.mandatory_depends_on &&
					TcKsnkFormKit.visible(field.mandatory_depends_on, doc));
			if (!required || field.fieldtype === "Check" || field.fieldtype === "Password") return;
			if (TcKsnkFormKit.empty(doc[field.fieldname]))
				out.push(field.label || field.fieldname);
		});
		return out;
	},

	// nhóm trường theo Section Break: [{label, fields}]
	sections(fields) {
		const groups = [{ label: "", fields: [] }];
		(fields || []).forEach((field) => {
			if (TC_KSNK_FORM_LAYOUT.includes(field.fieldtype))
				groups.push({
					label: field.label || "",
					fields: [],
					depends_on: field.depends_on,
				});
			else groups[groups.length - 1].fields.push(field);
		});
		return groups.filter((group) => group.fields.length);
	},

	// cột của query report: chuỗi "Nhãn:Loại/Tùy chọn:rộng" hoặc dict
	columns(columns) {
		return (columns || []).map((column, index) => {
			if (typeof column === "string") {
				const [label, type] = column.split(":");
				return { label, fieldname: index, fieldtype: (type || "Data").split("/")[0] };
			}
			return {
				label: column.label || column.fieldname,
				fieldname: column.fieldname === undefined ? index : column.fieldname,
				fieldtype: column.fieldtype || "Data",
			};
		});
	},
};

class TcKsnkSheet {
	constructor(area) {
		this.area = area;
		this.stack = [];
		this.dirty = false;
		this.seq = 0;
		this.timer = null;
	}

	active() {
		return this.stack.length > 0;
	}

	top() {
		return this.stack[this.stack.length - 1] || null;
	}

	clear() {
		this.stack = [];
		this.dirty = false;
	}

	handles(href) {
		return Boolean(TcKsnkFormKit.parse(href));
	}

	// mở địa chỉ Desk trong khu; false = không phải việc của khu (để trình duyệt xử lý)
	open(href) {
		const target = TcKsnkFormKit.parse(href);
		if (!target) return false;
		if (target.kind === "home") {
			window.history.pushState(null, "", target.href);
			this.clear();
			const place = TcFlowKsnk.param(window.location.search);
			if (place) this.area.enter(place.area, place.item);
			else this.area.page.showLanding();
			return true;
		}
		this.push(target);
		return true;
	}

	push(entry) {
		this.stack.push({ ...entry, state: "loading", notice: null });
		this.area.animate = true;
		this.area.refresh();
		if (window.scrollTo) window.scrollTo(0, 0);
		this.load(this.top());
	}

	async load(entry) {
		entry.state = "loading";
		try {
			if (entry.kind === "report") await this.loadReport(entry);
			else await this.loadDoctype(entry);
		} catch (error) {
			entry.state = "error";
			entry.error = {
				title: __("Could not load the data"),
				reason: this.area.page.connectionReason(error),
				action: __("Check the connection and try again."),
			};
		}
		if (this.stack.includes(entry)) this.area.refresh();
	}

	fail(entry, outcome) {
		entry.state = "error";
		entry.error = outcome.error || {};
		return false;
	}

	async loadDoctype(entry) {
		if (!entry.meta) {
			const meta = await this.area.desk(TC_KSNK_FORM.meta, { doctype: entry.slug });
			if (!meta.ok) return this.fail(entry, meta);
			entry.meta = meta.data;
		}
		if (entry.meta.issingle && entry.kind === "list") {
			entry.kind = "form";
			entry.name = entry.meta.doctype;
			entry.values = {};
		}
		if (entry.kind === "list") return this.loadList(entry);
		return this.loadForm(entry);
	}

	async loadForm(entry) {
		if (entry.name) {
			const got = await this.area.desk(TC_KSNK_FORM.get, {
				doctype: entry.meta.doctype,
				name: entry.name,
			});
			if (!got.ok) return this.fail(entry, got);
			entry.doc = got.data.doc;
			entry.name = got.data.name;
			entry.title = got.data.title;
			entry.docstatus = got.data.docstatus;
			entry.perms = got.data.perms;
			entry.passwords = got.data.passwords_set || [];
		} else {
			const today = frappe.datetime.get_today();
			const now = frappe.datetime.now_datetime();
			const doc = {};
			entry.meta.fields.forEach((field) => {
				if (TC_KSNK_FORM_LAYOUT.includes(field.fieldtype)) return;
				doc[field.fieldname] = TcKsnkFormKit.initial(
					field,
					today,
					now,
					frappe.session.user
				);
				const given = (entry.values || {})[field.fieldname];
				if (given !== undefined && given !== "") doc[field.fieldname] = given;
			});
			entry.doc = doc;
			entry.docstatus = 0;
			entry.perms = entry.meta.perms;
			entry.passwords = [];
		}
		entry.typed = {};
		entry.state = "ready";
		return true;
	}

	async loadList(entry) {
		const result = await this.area.desk(TC_KSNK_FORM.list, {
			doctype: entry.meta.doctype,
			txt: entry.q || "",
			start: 0,
			filters: TcKsnkFormKit.empty(entry.filters) ? undefined : entry.filters,
		});
		if (!result.ok) return this.fail(entry, result);
		entry.rows = result.data.rows || [];
		entry.columns = result.data.columns || [];
		entry.more = result.data.more;
		entry.perms = result.data.perms || {};
		entry.state = "ready";
		return true;
	}

	async loadReport(entry) {
		if (!entry.config) {
			entry.config = { filters: [] };
			const script = await this.area.desk(TC_KSNK_FORM.script, {
				report_name: entry.report,
			});
			if (script.ok && script.data && script.data.script) {
				try {
					frappe.query_reports = frappe.query_reports || {};
					frappe.dom.eval(script.data.script);
					entry.config = frappe.query_reports[entry.report] || entry.config;
				} catch (error) {
					entry.config = { filters: [] };
				}
			}
			entry.values = {};
			(entry.config.filters || []).forEach((filter) => {
				let value = filter.default;
				if (typeof value === "function") value = "";
				if (entry.filters && entry.filters[filter.fieldname] !== undefined)
					value = entry.filters[filter.fieldname];
				if (value !== undefined && value !== null && value !== "")
					entry.values[filter.fieldname] = value;
			});
			Object.entries(entry.filters || {}).forEach(([key, value]) => {
				if (entry.values[key] === undefined) entry.values[key] = value;
			});
		}
		const required = (entry.config.filters || []).filter(
			(filter) => filter.reqd && TcKsnkFormKit.empty(entry.values[filter.fieldname])
		);
		if (required.length) {
			entry.result = null;
			entry.state = "ready";
			entry.notice = {
				tone: "warn",
				title: __("Choose the filters"),
				reason: __("Required: {0}", [
					required.map((filter) => __(filter.label || filter.fieldname)).join(", "),
				]),
			};
			return true;
		}
		const result = await this.area.desk(TC_KSNK_FORM.report, {
			report_name: entry.report,
			filters: entry.values,
		});
		if (!result.ok) return this.fail(entry, result);
		entry.result = result.data || {};
		entry.state = "ready";
		return true;
	}

	// ---- vẽ ----
	html() {
		const entry = this.top();
		const area = this.area;
		const back = `<button type="button" class="tck-link" data-k="sf-back">‹ ${area.esc(
			__("Back")
		)}</button>`;
		if (entry.state === "loading") return back + area.loadingHtml();
		if (entry.state === "error") return back + area.errorHtml(entry.error, "sf-retry");
		if (entry.kind === "list") return back + this.listHtml(entry);
		if (entry.kind === "report") return back + this.reportHtml(entry);
		return back + this.formHtml(entry);
	}

	statusDot(entry) {
		if (!entry.meta || !entry.meta.is_submittable || !entry.name) return "";
		if (entry.docstatus === 1)
			return this.area.dot("pass", __("Submitted", null, "Document status"));
		if (entry.docstatus === 2)
			return this.area.dot("fail", __("Cancelled", null, "Document status"));
		return this.area.dot("neutral", __("Draft", null, "Document status"));
	}

	canEdit(entry) {
		if (this.area.readOnly() || entry.docstatus === 2) return false;
		const perms = entry.perms || {};
		return entry.name ? Boolean(perms.write) : Boolean(perms.create);
	}

	editable(entry, field, doc) {
		if (entry.isFilter) return true; // bộ lọc báo cáo: ai xem được báo cáo cũng đổi được lọc
		if (!this.canEdit(entry) || field.read_only) return false;
		if (entry.docstatus === 1 && !field.allow_on_submit) return false;
		if (field.read_only_depends_on && TcKsnkFormKit.visible(field.read_only_depends_on, doc))
			return false;
		return true;
	}

	formHtml(entry) {
		const area = this.area;
		const meta = entry.meta;
		const doc = entry.doc || {};
		const heading = entry.name
			? meta.issingle
				? meta.label
				: `${meta.label}: ${entry.title || entry.name}`
			: __("New {0}", [meta.label], "KSNK");
		const sections = TcKsnkFormKit.sections(meta.fields)
			.filter((group) => TcKsnkFormKit.visible(group.depends_on, doc))
			.map((group) => {
				const inner = group.fields
					.filter((field) => TcKsnkFormKit.visible(field.depends_on, doc))
					.map((field) => this.fieldHtml(entry, field, doc, field.fieldname))
					.join("");
				if (!inner) return "";
				return `<section class="tck-sf-sec">${
					group.label ? `<h3 class="tck-h">${area.esc(group.label)}</h3>` : ""
				}<div class="tck-sf-grid">${inner}</div></section>`;
			})
			.join("");
		return `<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(heading)}</h2>${
			entry.name && !meta.issingle
				? `<p class="tck-lead tcf-mono">${area.esc(entry.name)}</p>`
				: ""
		}</div><div class="tck-chips">${this.statusDot(entry)}</div></div>
			${area.msgHtml(entry.notice)}
			<form class="tck-sf" data-k="sf-save" autocomplete="off" novalidate>${sections}
			${this.confirmHtml(entry)}${this.actionsHtml(entry)}</form>`;
	}

	actionsHtml(entry) {
		const area = this.area;
		const perms = entry.perms || {};
		const busy = entry.busy ? " disabled" : "";
		const parts = [];
		if (this.canEdit(entry) && entry.docstatus !== 1)
			parts.push(
				`<button type="submit" class="tcf-btn"${busy}>${area.esc(
					entry.busy ? __("Saving...", null, "KSNK") : __("Save")
				)}</button>`
			);
		if (
			this.canEdit(entry) &&
			entry.docstatus === 1 &&
			entry.meta.fields.some((f) => f.allow_on_submit)
		)
			parts.push(
				`<button type="submit" class="tcf-btn"${busy}>${area.esc(__("Save"))}</button>`
			);
		if (entry.meta.is_submittable && entry.docstatus === 0 && perms.submit && !area.readOnly())
			parts.push(
				`<button type="button" class="tcf-btn tcf-btn-secondary" data-k="sf-ask" data-do="submit"${busy}>${area.esc(
					__("Save and submit")
				)}</button>`
			);
		if (entry.meta.is_submittable && entry.docstatus === 1 && perms.cancel && !area.readOnly())
			parts.push(
				`<button type="button" class="tcf-btn tcf-btn-secondary" data-k="sf-ask" data-do="cancel"${busy}>${area.esc(
					__("Cancel document")
				)}</button>`
			);
		if (!parts.length)
			return `<p class="tlw-hint">${area.esc(
				entry.docstatus === 2
					? __("This document is cancelled; it can only be viewed.")
					: __("You can view this form; your roles do not allow changes.")
			)}</p>`;
		return `<div class="tlw-actions">${parts.join("")}</div>`;
	}

	confirmHtml(entry) {
		if (!entry.confirm) return "";
		const area = this.area;
		const submit = entry.confirm === "submit";
		return `<div class="tlw-msg" data-tone="warn" role="alert"><p class="tlw-msg-title">${area.esc(
			submit ? __("Submit this document?") : __("Cancel this document?")
		)}</p><p>${area.esc(
			submit
				? __("After it is submitted it cannot be edited; it can only be cancelled.")
				: __("A cancelled document stays in the records and cannot be used again.")
		)}</p><div class="tlw-actions"><button type="button" class="tcf-btn" data-k="sf-do" data-do="${area.esc(
			entry.confirm
		)}">${area.esc(
			submit ? __("Submit", null, "Document status") : __("Cancel document")
		)}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="sf-ask" data-do="">${area.esc(
			__("No, go back")
		)}</button></div></div>`;
	}

	label(field) {
		return `${this.area.esc(field.label || field.fieldname)}${
			field.reqd
				? ` <b class="tck-req" aria-label="${this.area.esc(__("required"))}">*</b>`
				: ""
		}`;
	}

	wrap(field, inner, wide) {
		const hint = field.description
			? `<small class="tlw-hint">${this.area.esc(field.description)}</small>`
			: "";
		return `<label class="tlw-field${wide ? " tck-wide" : ""}"><span>${this.label(
			field
		)}</span>${inner}${hint}</label>`;
	}

	display(entry, field, value, path) {
		const area = this.area;
		if (field.fieldtype === "Password")
			return (entry.passwords || []).includes(path) ? __("Saved (hidden)") : "—";
		if (TcKsnkFormKit.empty(value)) return "—";
		if (field.fieldtype === "Check") return Number(value) ? __("Yes", null, "KSNK") : __("No");
		if (field.fieldtype === "Date") return area.day(value);
		if (field.fieldtype === "Datetime")
			return frappe.datetime.str_to_user
				? frappe.datetime.str_to_user(String(value))
				: value;
		if (field.fieldtype === "Select") return __(String(value));
		if (TC_KSNK_FORM_NUMBER.includes(field.fieldtype)) return TcFlowKsnk.number(value);
		if (field.fieldtype === "Text Editor")
			return frappe.utils.html2text ? frappe.utils.html2text(value) : value;
		return String(value);
	}

	fieldHtml(entry, field, doc, path, parent) {
		const area = this.area;
		const value = doc[field.fieldname];
		const type = field.fieldtype;
		const wide = TC_KSNK_FORM_TEXT.includes(type) || TC_KSNK_FORM_TABLES.includes(type);
		if (TC_KSNK_FORM_TABLES.includes(type)) return this.tableHtml(entry, field, doc);
		if (["Attach", "Attach Image"].includes(type))
			return this.attachHtml(entry, field, doc, path, parent);
		if (!this.editable(entry, field, parent || doc)) {
			return `<div class="tlw-field${wide ? " tck-wide" : ""}"><span>${this.label(
				field
			)}</span><p class="tck-sf-val">${area.esc(
				this.display(entry, field, value, path)
			)}</p></div>`;
		}
		const name = area.esc(path);
		const req = field.reqd ? " required" : "";
		if (type === "Check")
			return `<label class="tck-sf-check${
				wide ? " tck-wide" : ""
			}"><input type="checkbox" data-sf="${name}"${
				Number(value) ? " checked" : ""
			}><span>${this.label(field)}</span></label>`;
		if (type === "Select") {
			const options = (field.options || []).map((option) => [option, __(option)]);
			const blank = options.some(([key]) => key === "") ? "" : `<option value=""></option>`;
			return this.wrap(
				field,
				`<select class="tcf-select" data-sf="${name}"${req}>${blank}${options
					.map(
						([key, text]) =>
							`<option value="${area.esc(key)}"${
								String(key) === String(value || "") ? " selected" : ""
							}>${area.esc(text)}</option>`
					)
					.join("")}</select>`
			);
		}
		if (TC_KSNK_FORM_TEXT.includes(type))
			return this.wrap(
				field,
				`<textarea class="tcf-input tck-sf-text" data-sf="${name}" rows="3"${req}>${area.esc(
					type === "Text Editor" && frappe.utils.html2text
						? frappe.utils.html2text(value || "")
						: value || ""
				)}</textarea>`,
				true
			);
		if (type === "Password") {
			const saved = (entry.passwords || []).includes(path);
			return this.wrap(
				field,
				`<input class="tcf-input" type="password" autocomplete="off" data-sf="${name}" value="" placeholder="${area.esc(
					saved ? __("Saved; leave empty to keep it") : ""
				)}">`
			);
		}
		if (type === "Link" || type === "Dynamic Link") {
			const target = type === "Link" ? field.options : (parent || doc)[field.options] || "";
			const list = `tck-sf-dl-${(this.seq += 1)}`;
			return this.wrap(
				field,
				`<input class="tcf-input" data-sf="${name}" data-link="${area.esc(
					target
				)}" list="${list}" value="${area.esc(
					value || ""
				)}"${req}><datalist id="${list}"></datalist>`
			);
		}
		const kinds = {
			Date: 'type="date"',
			Datetime: 'type="datetime-local"',
			Time: 'type="time"',
			Int: 'type="number" inputmode="numeric" step="1"',
			Float: 'type="number" inputmode="decimal" step="any"',
			Currency: 'type="number" inputmode="numeric" step="1"',
			Percent: 'type="number" inputmode="decimal" step="any"',
		};
		return this.wrap(
			field,
			`<input class="tcf-input${
				["Data", "Autocomplete"].includes(type) && /code|_no$|^name/.test(field.fieldname)
					? " tcf-mono"
					: ""
			}" ${kinds[type] || 'type="text"'} data-sf="${name}" value="${area.esc(
				TcKsnkFormKit.toInput(type, value)
			)}"${req}>`
		);
	}

	attachHtml(entry, field, doc, path, parent) {
		const area = this.area;
		const value = doc[field.fieldname];
		const current = value
			? `<a class="tck-link" href="${area.esc(value)}" download>${area.esc(
					String(value).split("/").pop()
			  )}</a>`
			: `<span class="tlw-hint">${area.esc(__("No file"))}</span>`;
		const input = this.editable(entry, field, parent || doc)
			? `<input class="tcf-input" type="file" data-sf-file="${area.esc(path)}">${
					value
						? `<button type="button" class="tck-link" data-k="sf-unfile" data-path="${area.esc(
								path
						  )}">${area.esc(__("Remove file"))}</button>`
						: ""
			  }`
			: "";
		return `<div class="tlw-field"><span>${this.label(
			field
		)}</span><p class="tck-sf-val">${current}</p>${input}</div>`;
	}

	tableHtml(entry, field, doc) {
		const area = this.area;
		const rows = doc[field.fieldname] || [];
		const editable = this.editable(entry, field, doc);
		const fields = ((field.child && field.child.fields) || []).filter(
			(sub) => !TC_KSNK_FORM_TABLES.includes(sub.fieldtype)
		);
		const body = rows
			.map((row, index) => {
				const inner = fields
					.filter((sub) => TcKsnkFormKit.visible(sub.depends_on, row, doc))
					.map((sub) =>
						this.fieldHtml(
							entry,
							editable ? sub : { ...sub, read_only: true },
							row,
							`${field.fieldname}.${index}.${sub.fieldname}`,
							row
						)
					)
					.join("");
				return `<div class="tck-sf-row"><div class="tck-sf-rowhead"><b>${area.esc(
					__("Row {0}", [index + 1])
				)}</b>${
					editable
						? `<button type="button" class="tck-link" data-k="sf-row-del" data-table="${area.esc(
								field.fieldname
						  )}" data-idx="${index}">${area.esc(__("Remove row"))}</button>`
						: ""
				}</div><div class="tck-sf-grid">${inner}</div></div>`;
			})
			.join("");
		return `<div class="tck-sf-table tck-wide"><span class="tck-sf-tlabel">${this.label(
			field
		)}</span>${body || `<p class="tlw-empty">${area.esc(__("No rows yet."))}</p>`}${
			editable
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="sf-row-add" data-table="${area.esc(
						field.fieldname
				  )}">+ ${area.esc(__("Add row"))}</button>`
				: ""
		}</div>`;
	}

	listHtml(entry) {
		const area = this.area;
		const meta = entry.meta;
		const create =
			entry.perms && entry.perms.create && !area.readOnly()
				? `<button type="button" class="tcf-btn" data-k="sf-new">+ ${area.esc(
						__("New {0}", [meta.label], "KSNK")
				  )}</button>`
				: "";
		const columns = entry.columns || [];
		const head = `<tr><th>${area.esc(__("Code", null, "Document status"))}</th>${columns
			.map((column) => `<th>${area.esc(column.label)}</th>`)
			.join("")}${
			meta.is_submittable ? `<th>${area.esc(__("Status"))}</th>` : ""
		}<th></th></tr>`;
		const status = (row) => {
			if (row.docstatus === 1)
				return area.dot("pass", __("Submitted", null, "Document status"));
			if (row.docstatus === 2)
				return area.dot("fail", __("Cancelled", null, "Document status"));
			return area.dot("neutral", __("Draft", null, "Document status"));
		};
		const rows = (entry.rows || [])
			.map(
				(row) => `<tr><td><b class="tcf-mono">${area.esc(row.name)}</b>${
					row.title && row.title !== row.name
						? `<br><small>${area.esc(row.title)}</small>`
						: ""
				}</td>${columns
					.map(
						(column) =>
							`<td>${area.esc(
								this.display(entry, column, row[column.fieldname], "")
							)}</td>`
					)
					.join("")}${meta.is_submittable ? `<td>${status(row)}</td>` : ""}
					<td><button type="button" class="tcf-btn tcf-btn-secondary" data-k="sf-open" data-name="${area.esc(
						row.name
					)}">${area.esc(__("Open"))}</button></td></tr>`
			)
			.join("");
		return `<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			meta.label
		)}</h2></div><div class="tck-chips">${create}</div></div>
			${area.msgHtml(entry.notice)}
			<form class="tlw-row" data-k="sf-search"><input class="tcf-input" data-sf-q="1" value="${area.esc(
				entry.q || ""
			)}" placeholder="${area.esc(__("Search by code or title"))}" aria-label="${area.esc(
			__("Search", null, "KSNK")
		)}"><button type="submit" class="tcf-btn tcf-btn-secondary">${area.esc(
			__("Search", null, "KSNK")
		)}</button></form>
			${
				rows
					? `<div class="tck-sf-scroll"><table class="tlw-table">${head}${rows}</table></div>${
							entry.more
								? `<p class="tlw-hint">${area.esc(
										__(
											"Showing the 50 most recent; search to find older ones."
										)
								  )}</p>`
								: ""
					  }`
					: area.emptyHtml(__("No records yet."))
			}`;
	}

	reportHtml(entry) {
		const area = this.area;
		const filters = (entry.config.filters || [])
			.filter((filter) => !filter.hidden && filter.fieldtype !== "Break")
			.map((filter) => {
				const field = {
					fieldname: filter.fieldname,
					label: __(filter.label || filter.fieldname),
					fieldtype: [
						"Link",
						"Select",
						"Date",
						"Check",
						"Int",
						"Float",
						"Data",
					].includes(filter.fieldtype)
						? filter.fieldtype
						: "Data",
					options:
						filter.fieldtype === "Select"
							? Array.isArray(filter.options)
								? filter.options.map((option) =>
										typeof option === "object" ? option.value : option
								  )
								: String(filter.options || "").split("\n")
							: filter.options || "",
					reqd: Boolean(filter.reqd),
				};
				return this.fieldHtml(
					{ isFilter: true, name: "report", docstatus: 0, passwords: [] },
					field,
					entry.values,
					`__report.${filter.fieldname}`
				);
			})
			.join("");
		const result = entry.result || {};
		const columns = TcKsnkFormKit.columns(result.columns).filter((column) => column.label);
		const data = (result.result || []).filter((row) => row && typeof row === "object");
		const rows = data
			.slice(0, TC_KSNK_REPORT_ROWS)
			.map(
				(row) =>
					`<tr>${columns
						.map((column) => {
							const value = Array.isArray(row)
								? row[columns.indexOf(column)]
								: row[column.fieldname];
							return `<td>${area.esc(this.display({}, column, value, ""))}</td>`;
						})
						.join("")}</tr>`
			)
			.join("");
		return `<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			__(entry.report)
		)}</h2></div><div class="tck-chips"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="sf-excel">${area.esc(
			__("Download Excel")
		)}</button></div></div>
			${
				filters
					? `<form class="tck-sf" data-k="sf-run"><div class="tck-sf-grid">${filters}</div><div class="tlw-actions"><button type="submit" class="tcf-btn">${area.esc(
							__("View report")
					  )}</button></div></form>`
					: ""
			}
			${area.msgHtml(entry.notice)}
			${
				entry.result
					? rows
						? `<div class="tck-sf-scroll"><table class="tlw-table"><tr>${columns
								.map((column) => `<th>${area.esc(column.label)}</th>`)
								.join("")}</tr>${rows}</table></div>${
								data.length > TC_KSNK_REPORT_ROWS
									? `<p class="tlw-hint">${area.esc(
											__(
												"Showing {0} of {1} rows; download Excel for all.",
												[TC_KSNK_REPORT_ROWS, data.length]
											)
									  )}</p>`
									: ""
						  }`
						: area.emptyHtml(__("No data for these filters."))
					: ""
			}`;
	}

	// ---- sự kiện ----
	target(entry, path) {
		const parts = String(path).split(".");
		if (parts[0] === "__report") return { doc: entry.values, key: parts[1] };
		if (parts.length === 3) {
			const rows = entry.doc[parts[0]] || [];
			return { doc: rows[Number(parts[1])] || {}, key: parts[2], table: parts[0] };
		}
		return { doc: entry.doc, key: parts[0] };
	}

	fieldOf(entry, path) {
		const parts = String(path).split(".");
		if (parts[0] === "__report") {
			const filter = (entry.config.filters || []).find((row) => row.fieldname === parts[1]);
			return filter ? { fieldtype: filter.fieldtype, fieldname: filter.fieldname } : null;
		}
		const top = (entry.meta.fields || []).find((field) => field.fieldname === parts[0]);
		if (parts.length === 3 && top && top.child)
			return top.child.fields.find((field) => field.fieldname === parts[2]) || null;
		return top || null;
	}

	field(el, committed) {
		const entry = this.top();
		if (!entry) return;
		if (el.dataset.sfQ) {
			entry.q = el.value;
			return;
		}
		const path = el.dataset.sf;
		const field = this.fieldOf(entry, path);
		if (!field) return;
		const { doc, key } = this.target(entry, path);
		if (el.type === "checkbox") doc[key] = el.checked ? 1 : 0;
		else doc[key] = TcKsnkFormKit.fromInput(field.fieldtype, el.value);
		if (field.fieldtype === "Password") entry.typed[path] = Boolean(el.value);
		if (el.dataset.link !== undefined && !committed) this.suggest(el);
		// đổi giá trị mà trường khác phụ thuộc → vẽ lại (hiện/ẩn trường)
		if (committed && entry.kind === "form" && this.drives(entry, key)) this.area.refresh();
	}

	drives(entry, key) {
		const test = (field) =>
			[field.depends_on, field.mandatory_depends_on, field.read_only_depends_on].some(
				(expr) => expr && String(expr).includes(key)
			) ||
			(field.fieldtype === "Dynamic Link" && field.options === key);
		return (entry.meta.fields || []).some(
			(field) => test(field) || ((field.child && field.child.fields) || []).some(test)
		);
	}

	// gợi ý ô Link: tìm theo chữ đã gõ, đổ vào datalist (không vẽ lại để giữ con trỏ)
	suggest(el) {
		clearTimeout(this.timer);
		const doctype = el.dataset.link;
		if (!doctype) return;
		this.timer = setTimeout(async () => {
			const result = await this.area.desk(TC_KSNK_FORM.search, {
				doctype,
				txt: el.value || "",
				page_length: 10,
			});
			const list = el.list;
			if (!result.ok || !list) return;
			const rows = Array.isArray(result.data) ? result.data : result.data.results || [];
			list.innerHTML = rows
				.map(
					(row) =>
						`<option value="${this.area.esc(row.value)}">${this.area.esc(
							row.label || row.description || ""
						)}</option>`
				)
				.join("");
		}, 250);
	}

	async upload(el) {
		const entry = this.top();
		const file = el.files && el.files[0];
		if (!entry || !file) return;
		const data = new FormData();
		data.append("file", file, file.name);
		data.append("is_private", "1");
		entry.notice = { tone: "info", title: __("Uploading {0}...", [file.name]) };
		this.area.refresh();
		let url = "";
		try {
			const response = await fetch(TC_KSNK_FORM.upload, {
				method: "POST",
				headers: { Accept: "application/json", "X-Frappe-CSRF-Token": frappe.csrf_token },
				body: data,
				credentials: "same-origin",
			});
			const body = await response.json().catch(() => ({}));
			url = response.ok && body.message ? body.message.file_url : "";
		} catch (error) {
			url = "";
		}
		if (!url) {
			entry.notice = {
				title: __("File not uploaded"),
				reason: __("The server did not accept the file."),
				action: __("Check the file size and type, then choose it again."),
			};
			return this.area.refresh();
		}
		const { doc, key } = this.target(entry, el.dataset.sfFile);
		doc[key] = url;
		entry.notice = null;
		this.area.refresh();
	}

	payload(entry) {
		const out = {};
		(entry.meta.fields || []).forEach((field) => {
			if (TC_KSNK_FORM_LAYOUT.includes(field.fieldtype)) return;
			const value = entry.doc[field.fieldname];
			if (field.fieldtype === "Password") {
				if (value) out[field.fieldname] = value;
				return;
			}
			if (TC_KSNK_FORM_TABLES.includes(field.fieldtype)) {
				out[field.fieldname] = (value || []).map((row) => {
					const clean = {};
					((field.child && field.child.fields) || []).forEach((sub) => {
						if (sub.fieldtype === "Password" && !row[sub.fieldname]) return;
						clean[sub.fieldname] =
							row[sub.fieldname] === undefined ? "" : row[sub.fieldname];
					});
					if (row.name && !String(row.name).startsWith("new-")) clean.name = row.name;
					return clean;
				});
				return;
			}
			if (field.read_only) return;
			out[field.fieldname] = value === undefined ? "" : value;
		});
		return out;
	}

	async save(entry, action) {
		const area = this.area;
		if (entry.busy) return;
		if (action !== "cancel") {
			const missing = TcKsnkFormKit.missing(entry.meta.fields, entry.doc);
			if (missing.length) {
				entry.notice = {
					title: __("Required fields are empty"),
					reason: missing.join(", "),
					action: __("Fill in the fields marked *, then save again."),
				};
				return area.refresh();
			}
		}
		entry.busy = true;
		entry.confirm = null;
		entry.notice = null;
		area.refresh();
		const outcome = await area.send(entry, TC_KSNK_FORM.save, {
			doctype: entry.meta.doctype,
			name: entry.name || "",
			doc: JSON.stringify(action === "cancel" ? {} : this.payload(entry)),
			action,
		});
		entry.busy = false;
		if (!outcome.ok) {
			entry.notice = outcome.error || {};
			return area.refresh();
		}
		this.dirty = true;
		entry.name = outcome.data.name;
		await this.loadForm(entry);
		const titles = {
			save: __("Saved {0}", [entry.name]),
			submit: __("Submitted {0}", [entry.name]),
			cancel: __("Cancelled {0}", [entry.name]),
		};
		entry.notice = { tone: "pass", title: titles[action] };
		area.refresh();
		area.reloadCounts();
	}

	back() {
		this.stack.pop();
		const entry = this.top();
		if (entry) {
			if (this.dirty && entry.kind === "list") return this.load(entry);
			return this.area.refresh();
		}
		const changed = this.dirty;
		this.dirty = false;
		this.area.animate = true;
		const panel = this.area.panel();
		if (changed && panel && panel.load) {
			this.area.refresh();
			return panel.load(this.area, this.area.st());
		}
		return this.area.refresh();
	}

	excel(entry) {
		const args = {
			cmd: "frappe.desk.query_report.export_query",
			report_name: entry.report,
			file_format_type: "Excel",
			filters: JSON.stringify(entry.values || {}),
			applied_filters: JSON.stringify(entry.values || {}),
			custom_columns: "[]",
			visible_idx: "[]",
			include_indentation: 0,
			include_filters: 0,
			export_in_background: 0,
			include_hidden_columns: 0,
		};
		if (typeof open_url_post === "function") open_url_post(TC_KSNK_FORM.exportReport, args);
	}

	act(action, el) {
		const entry = this.top();
		if (!entry) return;
		if (action === "sf-back") return this.back();
		if (action === "sf-retry") return this.load(entry).then(() => null);
		if (action === "sf-save") return this.save(entry, "save");
		if (action === "sf-ask") {
			entry.confirm = el.dataset.do || null;
			return this.area.refresh();
		}
		if (action === "sf-do") return this.save(entry, el.dataset.do);
		if (action === "sf-new")
			return this.push({
				kind: "form",
				slug: entry.slug,
				meta: entry.meta,
				name: null,
				values: entry.filters || {},
			});
		if (action === "sf-open")
			return this.push({
				kind: "form",
				slug: entry.slug,
				meta: entry.meta,
				name: el.dataset.name,
			});
		if (action === "sf-search") {
			const box = el.querySelector("[data-sf-q]");
			entry.q = box ? box.value : entry.q;
			return this.load(entry);
		}
		if (action === "sf-run") {
			entry.notice = null;
			return this.load(entry);
		}
		if (action === "sf-excel") return this.excel(entry);
		if (action === "sf-row-add") {
			const rows = (entry.doc[el.dataset.table] = entry.doc[el.dataset.table] || []);
			const field = entry.meta.fields.find((row) => row.fieldname === el.dataset.table);
			const row = {};
			((field && field.child && field.child.fields) || []).forEach((sub) => {
				row[sub.fieldname] = TcKsnkFormKit.initial(
					sub,
					frappe.datetime.get_today(),
					frappe.datetime.now_datetime(),
					frappe.session.user
				);
			});
			rows.push(row);
			return this.area.refresh();
		}
		if (action === "sf-row-del") {
			(entry.doc[el.dataset.table] || []).splice(Number(el.dataset.idx), 1);
			return this.area.refresh();
		}
		if (action === "sf-unfile") {
			const { doc, key } = this.target(entry, el.dataset.path);
			doc[key] = "";
			return this.area.refresh();
		}
		return null;
	}
}

window.TcKsnkFormKit = TcKsnkFormKit;
window.TcKsnkSheet = TcKsnkSheet;
