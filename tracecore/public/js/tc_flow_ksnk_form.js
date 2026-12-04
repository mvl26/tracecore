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

	// ---- ngày giờ dd/mm/yyyy, 24 h (quy ước dự án) — ô chữ có mặt nạ thay <input type=date|datetime-local> của trình
	// duyệt (hiện mm/dd/yyyy, AM/PM theo ngôn ngữ máy). Dùng chung cho mọi ô ngày giờ của khu: area.dateInput(...).
	DATE_TYPES: ["Date", "Datetime", "Time"],

	pad(value) {
		return String(value).padStart(2, "0");
	},

	// giá trị server ("2026-12-03", "2026-12-03 10:20:00", "10:20:00") → chữ hiện trong ô
	toUser(fieldtype, value) {
		if (TcKsnkFormKit.empty(value)) return "";
		const text = String(value).trim();
		if (fieldtype === "Time") {
			const time = /^(\d{1,2}):(\d{2})/.exec(text);
			return time ? `${TcKsnkFormKit.pad(time[1])}:${time[2]}` : text;
		}
		const iso = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/.exec(text);
		if (!iso) return text;
		const day = `${iso[3]}/${iso[2]}/${iso[1]}`;
		if (fieldtype !== "Datetime") return day;
		return `${day} ${iso[4] || "00"}:${iso[5] || "00"}`;
	},

	// giờ "8:05", "0805", "08h05", "08:05:30" → "08:05:00"; sai → null
	time(text) {
		const match = /^(\d{1,2})[:h.]?(\d{2})(?::(\d{2}))?$/.exec(String(text || "").trim());
		if (!match) return null;
		const [hour, minute, second] = [Number(match[1]), Number(match[2]), Number(match[3] || 0)];
		if (hour > 23 || minute > 59 || second > 59) return null;
		return `${TcKsnkFormKit.pad(hour)}:${match[2]}:${TcKsnkFormKit.pad(second)}`;
	},

	// chữ người dùng gõ → giá trị server; "" khi trống, null khi sai / chưa đủ (vd ngày giờ thiếu giờ)
	fromUser(fieldtype, text) {
		const raw = String(text === null || text === undefined ? "" : text).trim();
		if (!raw) return "";
		if (fieldtype === "Time") return TcKsnkFormKit.time(raw);
		const vn = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?:[ T]+(.+))?$/.exec(raw);
		const iso = /^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T]+(.+))?$/.exec(raw);
		const parts = vn
			? [vn[3], vn[2], vn[1], vn[4]]
			: iso
			? [iso[1], iso[2], iso[3], iso[4]]
			: null;
		if (!parts) return null;
		const [year, month, day] = parts.slice(0, 3).map(Number);
		const check = new Date(Date.UTC(year, month - 1, day));
		if (
			check.getUTCFullYear() !== year ||
			check.getUTCMonth() !== month - 1 ||
			check.getUTCDate() !== day
		)
			return null;
		const date = `${year}-${TcKsnkFormKit.pad(month)}-${TcKsnkFormKit.pad(day)}`;
		if (fieldtype !== "Datetime") return parts[3] ? null : date;
		const time = TcKsnkFormKit.time(parts[3]);
		return time ? `${date} ${time}` : null;
	},

	// mặt nạ khi gõ: chỉ chữ số thì tự chèn "/", " " và ":" (03122026 → 03/12/2026); gõ dấu phân cách thì giữ nguyên
	mask(fieldtype, text) {
		const raw = String(text || "");
		if (!/^\d+$/.test(raw)) return raw;
		if (fieldtype === "Time") {
			const digits = raw.slice(0, 4);
			return digits.length > 2 ? `${digits.slice(0, 2)}:${digits.slice(2)}` : digits;
		}
		const digits = raw.slice(0, fieldtype === "Datetime" ? 12 : 8);
		let out = digits.slice(0, 2);
		if (digits.length > 2) out += `/${digits.slice(2, 4)}`;
		if (digits.length > 4) out += `/${digits.slice(4, 8)}`;
		if (digits.length > 8) out += ` ${digits.slice(8, 10)}`;
		if (digits.length > 10) out += `:${digits.slice(10, 12)}`;
		return out;
	},

	// số ngày từ ngày a tới ngày b ("2026-11-22", "2026-12-04" → 12); sai thì null
	daysBetween(from, to) {
		const parse = (text) => {
			const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(text || ""));
			return match
				? Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
				: null;
		};
		const [a, b] = [parse(from), parse(to)];
		if (a === null || b === null) return null;
		return Math.max(0, Math.round((b - a) / 86400000));
	},

	placeholder(fieldtype) {
		if (fieldtype === "Time") return __("hh:mm");
		return fieldtype === "Datetime" ? __("dd/mm/yyyy hh:mm") : __("dd/mm/yyyy", null, "KSNK");
	},

	// ---- số: dấu phẩy thập phân (quy ước dự án) — ô chữ inputmode=decimal thay <input type=number> (ô số của trình
	// duyệt bỏ dấu phẩy: "8,5" thành 85 hoặc rỗng tùy trình duyệt)
	// "8,5" / "8.5" / "1.234,5" → số; "" → ""; sai → null
	parseNumber(text) {
		const raw = String(text === null || text === undefined ? "" : text).replace(/\s/g, "");
		if (!raw) return "";
		let value = raw;
		if (value.includes(",") && value.includes("."))
			value = value.replace(/\./g, "").replace(",", ".");
		else if (value.includes(",")) {
			if ((value.match(/,/g) || []).length > 1) return null;
			value = value.replace(",", ".");
		}
		if (!/^[-+]?(\d+\.?\d*|\.\d+)$/.test(value)) return null;
		return Number(value);
	},

	// số → chữ trong ô / ô chỉ xem: dấu phẩy thập phân, không làm tròn
	numberText(value) {
		if (TcKsnkFormKit.empty(value) || isNaN(Number(value))) return "";
		return String(Number(value)).replace(".", ",");
	},

	// giá trị server → chữ trong ô nhập
	toInput(fieldtype, value) {
		if (TcKsnkFormKit.empty(value)) return "";
		if (TcKsnkFormKit.DATE_TYPES.includes(fieldtype))
			return TcKsnkFormKit.toUser(fieldtype, value);
		if (TC_KSNK_FORM_NUMBER.includes(fieldtype)) return TcKsnkFormKit.numberText(value);
		return String(value);
	},

	// chữ trong ô → giá trị server; null = không hợp lệ (ngày sai, số sai, số lẻ ở ô số nguyên)
	fromInput(fieldtype, value) {
		if (value === "" || value === undefined || value === null) return "";
		if (TcKsnkFormKit.DATE_TYPES.includes(fieldtype))
			return TcKsnkFormKit.fromUser(fieldtype, value);
		if (TC_KSNK_FORM_NUMBER.includes(fieldtype)) {
			const number = TcKsnkFormKit.parseNumber(value);
			if (number === null || number === "") return number;
			if (fieldtype === "Int" && !Number.isInteger(number)) return null;
			return number;
		}
		return value;
	},

	// lỗi của một giá trị đã đọc: "invalid" (gõ sai), "negative" (trường không được âm), null nếu được
	problem(field, text, value) {
		if (value === null) return String(text || "").trim() ? "invalid" : null;
		if (field.non_negative && typeof value === "number" && value < 0) return "negative";
		return null;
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

	// trường bắt buộc (reqd, hoặc mandatory_depends_on đang đúng)
	required(field, doc, parent) {
		return Boolean(
			field.reqd ||
				(field.mandatory_depends_on &&
					TcKsnkFormKit.visible(field.mandatory_depends_on, doc, parent))
		);
	},

	// trường bắt buộc còn trống (đang hiện), cả ô bắt buộc trong từng dòng bảng con; trả nhãn để báo lỗi chặn
	missing(fields, doc, parent) {
		const out = [];
		(fields || []).forEach((field) => {
			if (TC_KSNK_FORM_LAYOUT.includes(field.fieldtype)) return;
			if (!TcKsnkFormKit.visible(field.depends_on, doc, parent)) return;
			if (TC_KSNK_FORM_TABLES.includes(field.fieldtype) && field.child && !field.read_only) {
				(doc[field.fieldname] || []).forEach((row, index) => {
					TcKsnkFormKit.missing(field.child.fields, row, doc).forEach((label) =>
						out.push(
							__("{0}, row {1}: {2}", [
								field.label || field.fieldname,
								index + 1,
								label,
							])
						)
					);
				});
			}
			if (field.read_only || !TcKsnkFormKit.required(field, doc, parent)) return;
			if (field.fieldtype === "Check" || field.fieldtype === "Password") return;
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
	// index: vị trí cột trong dòng dạng mảng; cột hidden (vd mã trạng thái na/ok/below) không trả về để vẽ
	columns(columns) {
		return (columns || [])
			.map((column, index) => {
				if (typeof column === "string") {
					const [label, type] = column.split(":");
					return {
						label,
						fieldname: index,
						fieldtype: (type || "Data").split("/")[0],
						index,
					};
				}
				return {
					label: column.label || column.fieldname,
					fieldname: column.fieldname === undefined ? index : column.fieldname,
					fieldtype: column.fieldtype || "Data",
					index,
					hidden: Boolean(column.hidden),
				};
			})
			.filter((column) => !column.hidden)
			.map((column) => {
				delete column.hidden;
				return column;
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
		await this.loadChoices(entry.meta);
		if (entry.meta.issingle && entry.kind === "list") {
			entry.kind = "form";
			entry.name = entry.meta.doctype;
			entry.values = {};
		}
		if (entry.kind === "list") return this.loadList(entry);
		return this.loadForm(entry);
	}

	// ô chữ chọn từ RPC (meta.form.choices: {fieldname: method}), vd Mã định nghĩa ca từ hai_case.definition_codes;
	// nạp một lần theo meta; RPC lỗi thì ô vẫn là ô chữ
	async loadChoices(meta) {
		const choices = (meta.form && meta.form.choices) || {};
		meta.choiceRows = meta.choiceRows || {};
		await Promise.all(
			Object.entries(choices)
				.filter(([fieldname]) => !meta.choiceRows[fieldname])
				.map(async ([fieldname, method]) => {
					const result = await this.area.desk(method, {});
					if (!result.ok) return;
					const data = result.data || {};
					const rows = Array.isArray(data)
						? data
						: data.definitions || data.rows || data.options || [];
					meta.choiceRows[fieldname] = rows.map((row) =>
						typeof row === "object"
							? [
									String(row.def_code || row.value || row.name),
									[row.def_code || row.value || row.name, row.title || row.label]
										.filter(Boolean)
										.join(" — "),
							  ]
							: [String(row), String(row)]
					);
				})
		);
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
			entry.linkTitles = got.data.link_titles || {};
		} else {
			entry.linkTitles = {};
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
				// tham số địa chỉ (vd /app/ic-annual-plan/new?year=2027) là chữ: đổi theo kiểu trường (năm → số)
				const given = (entry.values || {})[field.fieldname];
				if (given !== undefined && given !== "") {
					const value = TC_KSNK_FORM_NUMBER.includes(field.fieldtype)
						? TcKsnkFormKit.fromInput(field.fieldtype, given)
						: given;
					doc[field.fieldname] = value === null ? given : value;
				}
			});
			entry.doc = doc;
			entry.docstatus = 0;
			entry.perms = entry.meta.perms;
			entry.passwords = [];
		}
		entry.typed = {};
		entry.raw = {}; // chữ đang gõ dở / gõ sai của ô ngày, ô số (giữ khi vẽ lại)
		entry.bad = {}; // path → "invalid" | "negative"
		entry.saved = this.snapshot(entry);
		entry.state = "ready";
		return true;
	}

	// ---- thay đổi chưa lưu ----
	snapshot(entry) {
		return JSON.stringify(entry.doc || {});
	}

	isDirty(entry) {
		if (!entry || entry.kind !== "form" || entry.state !== "ready" || !this.canEdit(entry))
			return false;
		return (
			this.snapshot(entry) !== entry.saved ||
			Object.values(entry.typed || {}).some(Boolean) ||
			Object.keys(entry.raw || {}).length > 0
		);
	}

	// rời form (Quay lại: chỉ form trên cùng; đổi tab, Trang chủ: mọi form đang mở) có thay đổi chưa lưu thì hỏi trước
	leave(go, all = false) {
		const entries = all ? this.stack : [this.top()];
		if (!entries.some((entry) => this.isDirty(entry))) return go();
		frappe.confirm(
			__("This form has changes that are not saved. Leave and discard them?"),
			() => go()
		);
		return null;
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
		// chứng từ đã ghi sổ chỉ xem trong khu (sửa sau ghi sổ, nếu có, làm ở màn nghiệp vụ của khu)
		if (entry.docstatus === 1) return false;
		if (field.read_only_depends_on && TcKsnkFormKit.visible(field.read_only_depends_on, doc))
			return false;
		return true;
	}

	formHtml(entry) {
		const area = this.area;
		const meta = entry.meta;
		const doc = entry.doc || {};
		// tiêu đề là ngày (vd biên bản họp theo ngày họp) thì hiện dd/mm/yyyy
		const title = /^\d{4}-\d{2}-\d{2}( \d{2}:\d{2}(:\d{2})?)?$/.test(String(entry.title || ""))
			? TcKsnkFormKit.toUser(
					String(entry.title).length > 10 ? "Datetime" : "Date",
					entry.title
			  )
			: entry.title;
		const heading = entry.name
			? meta.issingle
				? meta.label
				: `${meta.label}: ${title || entry.name}`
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
			<div data-sf-notice>${area.msgHtml(entry.notice)}</div>${this.draftHtml(entry, doc)}
			<form class="tck-sf" data-k="sf-save" autocomplete="off" novalidate>${sections}
			${this.confirmHtml(entry)}${this.actionsHtml(entry)}</form>`;
	}

	// A-176 a: bản nháp nạp sẵn (ô "Ngừng dùng" đang chọn) — ghi rõ chưa bật và cách bật ngay trên form này
	draftHtml(entry, doc) {
		const flag = (entry.meta.form || {}).draft_flag;
		if (!flag || !entry.name || !Number(doc[flag])) return "";
		const field = (entry.meta.fields || []).find((row) => row.fieldname === flag);
		return this.area.msgHtml({
			tone: "warn",
			title: __("Draft, not enabled"),
			reason: __(
				"This entry was loaded as a starting draft and is not offered for selection until it is enabled."
			),
			action: this.canEdit(entry)
				? __("Review it, untick {0} and save to enable it.", [field ? field.label : flag])
				: __("Ask the head of infection control to review and enable it."),
		});
	}

	actionsHtml(entry) {
		const area = this.area;
		const perms = entry.perms || {};
		const busy = entry.busy ? " disabled" : "";
		const parts = [];
		// còn ít nhất một ô sửa được thì mới có nút Lưu (form mọi ô chỉ đọc không có nút Lưu thừa)
		const writable = (entry.meta.fields || []).some(
			(field) =>
				!TC_KSNK_FORM_LAYOUT.includes(field.fieldtype) &&
				TcKsnkFormKit.visible(field.depends_on, entry.doc || {}) &&
				this.editable(entry, field, entry.doc || {})
		);
		if (this.canEdit(entry) && entry.docstatus !== 1 && writable)
			parts.push(
				`<button type="submit" class="tcf-btn"${busy}>${area.esc(
					entry.busy ? __("Saving...", null, "KSNK") : __("Save")
				)}</button>`
			);
		// form khai điều kiện ghi sổ (vd ca NKBV Nghi ngờ quyết định ở bước Quyết định): ẩn "Lưu và ghi sổ"
		const submitWhen = (entry.meta.form || {}).submit_when;
		if (
			entry.meta.is_submittable &&
			entry.docstatus === 0 &&
			perms.submit &&
			!area.readOnly() &&
			(!submitWhen || TcKsnkFormKit.visible(submitWhen, entry.doc || {}))
		)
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

	// dấu * cho ô bắt buộc, kể cả bắt buộc theo điều kiện (mandatory_depends_on) đang đúng
	label(field, doc, parent) {
		return `${this.area.esc(field.label || field.fieldname)}${
			TcKsnkFormKit.required(field, doc || {}, parent)
				? ` <b class="tck-req" aria-label="${this.area.esc(__("required"))}">*</b>`
				: ""
		}`;
	}

	wrap(field, inner, wide, doc, parent) {
		const hint = field.description
			? `<small class="tlw-hint">${this.area.esc(field.description)}</small>`
			: "";
		return `<label class="tlw-field${wide ? " tck-wide" : ""}"><span>${this.label(
			field,
			doc,
			parent
		)}</span>${inner}${hint}</label>`;
	}

	// nhãn tiếng Việt của một lựa chọn: server dịch theo ngữ cảnh KSNK → DocType (option_labels)
	optionLabel(field, value) {
		const labels = field.option_labels || {};
		return labels[value] || __(String(value), null, "KSNK");
	}

	display(entry, field, value, path) {
		const area = this.area;
		if (field.fieldtype === "Password")
			return (entry.passwords || []).includes(path) ? __("Saved (hidden)") : "—";
		// số ngày đang tính (đợt thiết bị chưa rút): tính tới hôm nay thay số 0 đã lưu
		const open = ((entry.meta && entry.meta.form && entry.meta.form.open_days) || {})[
			field.fieldname
		];
		if (open && path === field.fieldname && entry.doc) {
			const [start, end] = open;
			if (entry.doc[start] && !entry.doc[end]) {
				const days = TcKsnkFormKit.daysBetween(
					entry.doc[start],
					frappe.datetime.get_today()
				);
				return days === null ? "—" : __("{0} (to today)", [days]);
			}
		}
		if (TcKsnkFormKit.empty(value)) return "—";
		// ô Link có tiêu đề (vd việc theo dõi): hiện tiêu đề thay mã băm
		const title = ((entry && entry.linkTitles) || {})[path];
		if (title && field.fieldtype === "Link") return title;
		// kỳ báo cáo "2026-11" → 11/2026
		if (/^\d{4}-\d{2}$/.test(String(value)) && ["Data", "Link"].includes(field.fieldtype))
			return TcFlowKsnk.monthLabel(value);
		if (field.fieldtype === "Check") return Number(value) ? __("Yes", null, "KSNK") : __("No");
		if (TcKsnkFormKit.DATE_TYPES.includes(field.fieldtype))
			return TcKsnkFormKit.toUser(field.fieldtype, value);
		if (field.fieldtype === "Select") return this.optionLabel(field, value);
		if (TC_KSNK_FORM_NUMBER.includes(field.fieldtype)) return TcKsnkFormKit.numberText(value);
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
		const owner = parent || doc;
		if (!this.editable(entry, field, owner)) {
			return `<div class="tlw-field${wide ? " tck-wide" : ""}"><span>${this.label(
				field,
				owner
			)}</span><p class="tck-sf-val" data-sf-show="${area.esc(path)}">${area.esc(
				this.display(entry, field, value, path)
			)}</p></div>`;
		}
		const name = area.esc(path);
		const req = TcKsnkFormKit.required(field, owner) ? " required" : "";
		const wrap = (inner, wideField) => this.wrap(field, inner, wideField, owner);
		if (type === "Check")
			return `<label class="tck-sf-check${
				wide ? " tck-wide" : ""
			}"><input type="checkbox" data-sf="${name}"${
				Number(value) ? " checked" : ""
			}><span>${this.label(field, owner)}</span></label>`;
		// ô chữ có danh sách chọn từ RPC (meta.form.choices), vd Mã định nghĩa ca
		const choices = ((entry.meta && entry.meta.choiceRows) || {})[field.fieldname];
		if (choices && !path.includes(".")) {
			const known = choices.some(([key]) => key === String(value || ""));
			const rows = known || !value ? choices : [[String(value), String(value)], ...choices];
			return wrap(
				`<select class="tcf-select" data-sf="${name}"${req}><option value=""></option>${rows
					.map(
						([key, text]) =>
							`<option value="${area.esc(key)}"${
								key === String(value || "") ? " selected" : ""
							}>${area.esc(text)}</option>`
					)
					.join("")}</select>`
			);
		}
		if (type === "Select") {
			const options = (field.options || []).map((option) => [
				option,
				this.optionLabel(field, option),
			]);
			const blank = options.some(([key]) => key === "") ? "" : `<option value=""></option>`;
			return wrap(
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
			return wrap(
				`<textarea class="tcf-input tck-sf-text" data-sf="${name}" rows="3"${req}>${area.esc(
					type === "Text Editor" && frappe.utils.html2text
						? frappe.utils.html2text(value || "")
						: value || ""
				)}</textarea>`,
				true
			);
		if (type === "Password") {
			// mã người bệnh không bao giờ điền lại vào ô; mã vừa gõ (chưa lưu) vẫn giữ trong form khi vẽ lại
			// mã vừa gõ giữ lại trong ô khi vẽ lại (lưu lỗi, bật ô khác); mã đã lưu thì không bao giờ điền lại
			const saved = (entry.passwords || []).includes(path);
			const typed = Boolean((entry.typed || {})[path]);
			if (typed)
				return wrap(
					`<input class="tcf-input" type="password" autocomplete="off" data-sf="${name}" value="${area.esc(
						value || ""
					)}">`
				);
			const hint = typed
				? __("Entered (hidden); leave empty to keep it")
				: saved
				? __("Saved; leave empty to keep it")
				: "";
			return wrap(
				`<input class="tcf-input" type="password" autocomplete="off" data-sf="${name}" value="" placeholder="${area.esc(
					hint
				)}">`
			);
		}
		if (type === "Link" || type === "Dynamic Link") {
			const target = type === "Link" ? field.options : owner[field.options] || "";
			const list = `tck-sf-dl-${(this.seq += 1)}`;
			// tiêu đề của mã đang chọn (tên khoa, mã phòng…) hiện ngay dưới ô
			const title = value ? ((entry && entry.linkTitles) || {})[path] : "";
			return wrap(
				`<input class="tcf-input" data-sf="${name}" data-link="${area.esc(
					target
				)}" list="${list}" value="${area.esc(
					value || ""
				)}"${req}><datalist id="${list}"></datalist>${
					title
						? `<small class="tlw-hint" data-sf-title="${name}">${area.esc(
								title
						  )}</small>`
						: ""
				}`
			);
		}
		// ngày giờ: ô chữ dd/mm/yyyy (24 h) có mặt nạ; số: ô chữ inputmode, dấu phẩy thập phân (không dùng ô số /
		// ô ngày của trình duyệt: hiện kiểu Mỹ và bỏ dấu phẩy)
		const kinds = {
			Date: 'type="text" inputmode="numeric" maxlength="10"',
			Datetime: 'type="text" inputmode="numeric" maxlength="16"',
			Time: 'type="text" inputmode="numeric" maxlength="5"',
			Int: 'type="text" inputmode="numeric"',
			Float: 'type="text" inputmode="decimal"',
			Currency: 'type="text" inputmode="numeric"',
			Percent: 'type="text" inputmode="decimal"',
		};
		const raw = (entry.raw || {})[path];
		const bad = (entry.bad || {})[path];
		const extra = TcKsnkFormKit.DATE_TYPES.includes(type)
			? ` data-sf-date="${type}" placeholder="${area.esc(TcKsnkFormKit.placeholder(type))}"`
			: "";
		return wrap(
			`<input class="tcf-input${
				["Data", "Autocomplete"].includes(type) && /code|_no$|^name/.test(field.fieldname)
					? " tcf-mono"
					: ""
			}" ${kinds[type] || 'type="text"'} data-sf="${name}" value="${area.esc(
				raw !== undefined ? raw : TcKsnkFormKit.toInput(type, value)
			)}"${extra}${bad ? ' aria-invalid="true"' : ""}${req}>`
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
			field,
			parent || doc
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
			field,
			doc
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
		// A-176 a: danh mục có bản nháp nạp sẵn (ô Check "Ngừng dùng") ghi rõ bằng chữ dòng nào chưa bật
		const flag = (meta.form || {}).draft_flag;
		const head = `<tr><th>${area.esc(__("Code", null, "Document status"))}</th>${columns
			.map((column) => `<th>${area.esc(column.label)}</th>`)
			.join("")}${
			meta.is_submittable || flag ? `<th>${area.esc(__("Status"))}</th>` : ""
		}<th></th></tr>`;
		const status = (row) => {
			if (row.docstatus === 1)
				return area.dot("pass", __("Submitted", null, "Document status"));
			if (row.docstatus === 2)
				return area.dot("fail", __("Cancelled", null, "Document status"));
			return area.dot("neutral", __("Draft", null, "Document status"));
		};
		const draftDot = (row) =>
			Number(row[flag])
				? area.dot("warn", __("Draft, not enabled"))
				: area.dot("pass", __("In use", null, "KSNK"));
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
					.join("")}${
					meta.is_submittable
						? `<td>${status(row)}</td>`
						: flag
						? `<td>${draftDot(row)}</td>`
						: ""
				}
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
					: area.emptyHtml(
							entry.q
								? __('No record matches "{0}".', [entry.q])
								: __("No records yet.")
					  )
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
								? row[column.index]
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
		entry.raw = entry.raw || {};
		entry.bad = entry.bad || {};
		if (el.type === "checkbox") doc[key] = el.checked ? 1 : 0;
		else {
			const type = field.fieldtype;
			if (TcKsnkFormKit.DATE_TYPES.includes(type) && !committed) {
				const masked = TcKsnkFormKit.mask(type, el.value);
				if (masked !== el.value) el.value = masked;
			}
			const value = TcKsnkFormKit.fromInput(type, el.value);
			const problem = TcKsnkFormKit.problem(field, el.value, value);
			doc[key] = value === null ? "" : value;
			if (value === null) entry.raw[path] = el.value;
			else delete entry.raw[path];
			if (problem) entry.bad[path] = problem;
			else delete entry.bad[path];
			// đánh dấu ô sai khi rời ô (đang gõ dở thì chưa), bỏ dấu ngay khi đã đúng
			if (el.setAttribute && (committed || !problem))
				el.setAttribute("aria-invalid", problem ? "true" : "false");
		}
		if (field.fieldtype === "Password" && entry.typed) entry.typed[path] = Boolean(el.value);
		if (el.dataset.link !== undefined && entry.linkTitles && entry.linkTitles[path]) {
			// đổi mã thì tiêu đề cũ dưới ô không còn đúng
			delete entry.linkTitles[path];
			const body = this.area.body;
			const hint =
				body && body.querySelector
					? body.querySelector(`[data-sf-title="${path}"]`)
					: null;
			if (hint) hint.textContent = "";
		}
		if (el.dataset.link !== undefined && !committed) this.suggest(el);
		if (entry.kind === "form") this.renote(entry);
		if (
			committed &&
			entry.kind === "form" &&
			field.fieldtype === "Link" &&
			!path.includes(".")
		)
			this.fetchLinked(entry, key, doc[key], field.options);
		// đổi giá trị mà trường khác phụ thuộc → vẽ lại (hiện/ẩn trường)
		if (committed && entry.kind === "form" && this.drives(entry, key)) this.area.refresh();
	}

	// nhãn của một ô để báo lỗi (ô trong bảng con: "Bảng, dòng N: Ô")
	pathLabel(entry, path) {
		const parts = String(path).split(".");
		const field = this.fieldOf(entry, path) || {};
		const label = field.label || field.fieldname || path;
		if (parts.length !== 3) return label;
		const table = (entry.meta.fields || []).find((row) => row.fieldname === parts[0]) || {};
		return __("{0}, row {1}: {2}", [table.label || parts[0], Number(parts[1]) + 1, label]);
	}

	// lỗi chặn trước khi lưu: giá trị gõ sai / âm trước, rồi ô bắt buộc còn trống; không lỗi thì null
	check(entry) {
		const bad = Object.entries(entry.bad || {});
		if (bad.length)
			return {
				kind: "check",
				title: __("Some values are not valid"),
				reason: bad
					.map(([path, problem]) => {
						const label = this.pathLabel(entry, path);
						const field = this.fieldOf(entry, path) || {};
						if (problem === "negative")
							return __("{0}: must not be negative", [label]);
						if (TcKsnkFormKit.DATE_TYPES.includes(field.fieldtype))
							return __("{0}: not a valid date or time ({1})", [
								label,
								TcKsnkFormKit.placeholder(field.fieldtype),
							]);
						return __("{0}: not a valid number", [label]);
					})
					.join("; "),
				action: __("Correct these fields, then save again."),
			};
		const missing = TcKsnkFormKit.missing(entry.meta.fields, entry.doc);
		if (missing.length)
			return {
				kind: "check",
				title: __("Required fields are empty"),
				reason: missing.join(", "),
				action: __("Fill in the fields marked *, then save again."),
			};
		return null;
	}

	// thông báo cũ không còn đúng khi người dùng sửa ô: lỗi kiểm tra tính lại (hết lỗi thì mất), thông báo khác xóa;
	// sửa thẳng khối thông báo, không vẽ lại form (giữ ô đang gõ)
	renote(entry) {
		if (!entry.notice) return;
		entry.notice = entry.notice.kind === "check" ? this.check(entry) : null;
		const body = this.area.body;
		const box = body && body.querySelector ? body.querySelector("[data-sf-notice]") : null;
		if (box) box.innerHTML = this.area.msgHtml(entry.notice);
	}

	scrollToNotice() {
		const body = this.area.body;
		const box = body && body.querySelector ? body.querySelector("[data-sf-notice]") : null;
		if (box && box.scrollIntoView) box.scrollIntoView({ block: "center" });
	}

	// lưu bị chặn ở form: đưa ô lỗi đầu tiên (gõ sai, rồi ô bắt buộc còn trống) vào tầm nhìn và đặt con trỏ vào đó;
	// không tìm được ô thì cuộn tới khối lỗi. Trả ô đã chọn hoặc null.
	focusProblem() {
		const body = this.area.body;
		const fields =
			body && body.querySelectorAll ? Array.from(body.querySelectorAll("[data-sf]")) : [];
		const first =
			fields.find((el) => el.getAttribute && el.getAttribute("aria-invalid") === "true") ||
			fields.find((el) => el.required && !String(el.value || "").trim());
		if (!first) {
			this.scrollToNotice();
			return null;
		}
		if (first.scrollIntoView) first.scrollIntoView({ block: "center" });
		if (first.focus) first.focus({ preventScroll: true });
		return first;
	}

	// fetch_from: chọn xong ô Link thì điền ngay các ô lấy theo (tên khu, khoa, mức nguy cơ…), không chờ lưu
	async fetchLinked(entry, key, value, target) {
		const fields = (entry.meta.fields || []).filter(
			(field) => field.fetch_from && String(field.fetch_from).split(".")[0] === key
		);
		if (!fields.length || !target) return;
		const source = fields.map((field) => String(field.fetch_from).split(".")[1]);
		let values = {};
		if (value) {
			const result = await this.area.desk("frappe.client.get_value", {
				doctype: target,
				filters: value,
				fieldname: source,
			});
			if (!result.ok || !result.data) return;
			values = result.data;
		}
		if (entry.doc[key] !== value) return; // người dùng đã chọn giá trị khác trong lúc chờ
		const body = this.area.body;
		fields.forEach((field, index) => {
			const got = values[source[index]];
			entry.doc[field.fieldname] = got === undefined || got === null ? "" : got;
			const show =
				body && body.querySelector
					? body.querySelector(`[data-sf-show="${field.fieldname}"]`)
					: null;
			if (show)
				show.textContent = this.display(entry, field, entry.doc[field.fieldname], "");
		});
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

	// bộ lọc gợi ý ô Link theo meta.form.link_filters ({ô link: {trường đích: ô của form}}), chỉ ô đã có giá trị;
	// vd đợt thiết bị của đúng người bệnh (mã băm) và khoa của ca. Không lọc thì null.
	linkFilters(entry, path) {
		if (!entry || !entry.meta || String(path || "").includes(".")) return null;
		const spec = ((entry.meta.form || {}).link_filters || {})[path];
		if (!spec) return null;
		const out = {};
		Object.entries(spec).forEach(([target, source]) => {
			const value = (entry.doc || {})[source];
			if (!TcKsnkFormKit.empty(value)) out[target] = value;
		});
		return Object.keys(out).length ? out : null;
	}

	// gợi ý ô Link: tìm theo chữ đã gõ, đổ vào datalist (không vẽ lại để giữ con trỏ)
	suggest(el) {
		clearTimeout(this.timer);
		const doctype = el.dataset.link;
		if (!doctype) return;
		const filters = this.linkFilters(this.top(), el.dataset.sf);
		this.timer = setTimeout(async () => {
			const result = await this.area.desk(TC_KSNK_FORM.search, {
				doctype,
				txt: el.value || "",
				page_length: 10,
				filters: filters || undefined,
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
			const problem = this.check(entry);
			if (problem) {
				entry.notice = problem;
				entry.confirm = null;
				area.refresh();
				return this.focusProblem(); // nút Lưu ở cuối form: đưa ô lỗi đầu tiên vào tầm nhìn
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
			area.refresh();
			return this.scrollToNotice();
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
		if (action === "sf-back") return this.leave(() => this.back());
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
			// chữ gõ dở / lỗi của bảng theo số dòng cũ: bỏ để không báo nhầm dòng
			[entry.raw, entry.bad].forEach((map) =>
				Object.keys(map || {})
					.filter((path) => path.startsWith(`${el.dataset.table}.`))
					.forEach((path) => delete map[path])
			);
			if (entry.notice && entry.notice.kind === "check") entry.notice = this.check(entry);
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
