/* global TcFlow, tracecore */
// Khu KSNK trên trang home — Page tc-flow (FEAT-116, A-173; FR-M9-48, FR-M9-48.1..48.3; SCR-83; mẫu duyệt
// docs/design-refs/A-173/demo-ksnk.html). Năm khu: KSNK toàn viện, Giám sát tuân thủ, Giám sát NKBV, Vi sinh – Cách ly,
// Môi trường – Nghề nghiệp. Khu và mục theo vai trò đọc từ tracecore.v1.ksnk.areas; mỗi mục là một màn của khu đăng ký
// vào window.TcKsnkPanels[slug] = { load(area, st), html(area, st), act(area, action, el, st), field(area, name, el, st) }.
// Màn mục gọi đúng RPC hiện có của từng module; RPC Desk ghi qua tracecore.codes (khóa idempotent giữ nguyên khi gửi lại);
// mục ghi phiếu dùng phiên thẻ trạm AUDIT trong khu (TcKsnkCard). Phần thuần ở TcFlowKsnk có test Node.

const TC_KSNK = {
	areas: "tracecore.v1.ksnk.areas",
	departments: "tracecore.v1.ksnk.departments",
	login: "tracecore.v1.station.login",
	logout: "tracecore.v1.station.logout",
};
const TC_KSNK_AUDIT_FUNCTION = "AUDIT";
const TC_KSNK_ANSWERS = ["Pass", "Fail", "N/A"];
// FEAT-062 (FR-M12-07): gói dự phòng gắn đợt thiết bị đang mở đúng loại
const TC_KSNK_BUNDLE_DEVICE = {
	VAP: "Ventilator",
	CLABSI: "Central Line",
	CAUTI: "Urinary Catheter",
};

window.TcKsnkPanels = window.TcKsnkPanels || {};

const TcFlowKsnk = {
	AREAS: ["program", "compliance", "hai", "micro", "env"],
	TODAY: "today",
	SETUP: "setup", // tab Thiết lập: các mục `setup` (việc ít làm)

	// hình vẽ nét (SVG nội tuyến, không font icon) của ô việc trên màn Hôm nay; mục chưa khai thì hình danh sách
	ICONS: {
		"ghi-phieu": '<path d="M9 4h6v3H9zM7 5H5v15h14V5h-2"/><path d="M8 12l2 2 4-4M8 17h8"/>',
		"ve-sinh-tay":
			'<path d="M8 13V5.5a1.5 1.5 0 0 1 3 0V11M11 10V4.5a1.5 1.5 0 0 1 3 0V11M14 10.5V6a1.5 1.5 0 0 1 3 0v7c0 4-2.5 7-6 7-2.5 0-4-1.5-5.5-3.5L3.8 13a1.5 1.5 0 0 1 2.4-1.8L8 13"/>',
		"tuan-thu": '<path d="M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-3"/>',
		card: '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="11" r="2"/><path d="M6 16c.7-1.5 1.8-2 3-2s2.3.5 3 2M14 10h4M14 13h3"/>',
		list: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
		"co-cau":
			'<circle cx="9" cy="8" r="3"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6M16 11a3 3 0 1 0 0-6M17 14c2.5.5 4 2.8 4 6"/>',
		"ke-hoach":
			'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
		"dao-tao": '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM4 19V5"/>',
		"ca-nkbv":
			'<circle cx="12" cy="13" r="5"/><path d="M12 8V4M7 13H3M21 13h-4M8 9 5 6M16 9l3-3M8 17l-3 3M16 17l3 3"/>',
		nkvm: '<path d="M5 4h4l2 5-3 2a11 11 0 0 0 5 5l2-3 5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>',
		"bao-cao-nkbv": '<path d="M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-3"/>',
		"vi-sinh": '<path d="M12 3s7 8 7 12a7 7 0 0 1-14 0c0-4 7-12 7-12"/>',
		"cach-ly":
			'<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
		"o-dich": '<path d="M12 3 2 20h20zM12 10v4M12 17h.01"/>',
		"phoi-nhiem": '<path d="M18 2l4 4M20 4l-9 9M14 7l3 3M9 12l-6 6 3 3 6-6"/>',
		"moi-truong": '<path d="M5 19c8 0 14-6 14-14-8 0-14 6-14 14zM5 19l7-7"/>',
		"nuoc-thai": '<path d="M12 3s7 8 7 12a7 7 0 0 1-14 0c0-4 7-12 7-12"/>',
		attp: '<path d="M4 3v8a3 3 0 0 0 6 0V3M7 3v18M17 3c-2 0-3 3-3 7h3v11"/>',
	},

	icon(key) {
		return `<svg class="tck-ic" viewBox="0 0 24 24">${
			TcFlowKsnk.ICONS[key] || TcFlowKsnk.ICONS.list
		}</svg>`;
	},

	// ?ksnk=<khu>&item=<mục>; không có ?ksnk thì null; khóa lạ để khung chọn khu đầu tiên được phép
	param(search) {
		const params = new URLSearchParams(search || "");
		if (!params.has("ksnk")) return null;
		return { area: params.get("ksnk") || "", item: params.get("item") || TcFlowKsnk.TODAY };
	},

	path(area, item) {
		const base = `${TcFlow.BASE}?ksnk=${encodeURIComponent(area)}`;
		return item && item !== TcFlowKsnk.TODAY
			? `${base}&item=${encodeURIComponent(item)}`
			: base;
	},

	// tên mục tiếng Việt của tab Thiết lập trong địa chỉ cũ / gõ tay
	ALIASES: { "thiet-lap": "setup" },

	// khu đang mở: khóa đúng thì giữ, sai thì khu đầu tiên; mục lạ thì về Việc hôm nay và ghi `lost` (mục đã xin)
	// để màn Hôm nay báo "không có mục này", không lặng lẽ đổi màn
	resolve(data, area, item) {
		const areas = (data && data.areas) || [];
		const found = areas.find((row) => row.key === area) || areas[0] || null;
		if (!found) return { area: null, item: TcFlowKsnk.TODAY };
		const wanted = TcFlowKsnk.ALIASES[item] || item;
		const known =
			(found.items || []).some((row) => row.slug === wanted) ||
			(wanted === TcFlowKsnk.SETUP && (found.items || []).some((row) => row.setup));
		const place = { area: found.key, item: known ? wanted : TcFlowKsnk.TODAY };
		if (!known && wanted && ![TcFlowKsnk.TODAY, TcFlowKsnk.SETUP].includes(wanted))
			place.lost = item;
		return place;
	},

	tone(severity) {
		if (severity === "error") return "fail";
		if (severity === "warn") return "warn";
		return "info";
	},

	severityLabel(severity) {
		if (severity === "error") return __("Urgent", null, "KSNK");
		if (severity === "warn") return __("Needs attention");
		return __("For information");
	},

	// tổng số việc chờ (cộng `count` của từng dòng; dòng không có số tính 1), không phải số nhóm việc
	todoCount(area) {
		return ((area && area.todos) || []).reduce(
			(sum, row) => sum + (Number(row.count) > 0 ? Number(row.count) : 1),
			0
		);
	},

	// số có dấu phẩy thập phân, bỏ ",0"
	number(value) {
		if (value === null || value === undefined || value === "" || isNaN(Number(value)))
			return "";
		const rounded = Math.round(Number(value) * 10) / 10;
		const [whole, fraction] = rounded.toFixed(1).split(".");
		return whole + (fraction === "0" ? "" : `,${fraction}`);
	},

	percent(value) {
		const text = TcFlowKsnk.number(value);
		return text === "" ? "—" : `${text} %`;
	},

	// thông báo server có HTML (<br>, <strong>, &nbsp;…) → chữ thường; <br> thành ". " để câu không dính nhau
	plain(value) {
		if (value === null || value === undefined) return "";
		const entities = { "&nbsp;": " ", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'" };
		const parts = String(value)
			.split(/<br\s*\/?>|<\/(?:p|div|li)>/i)
			.map((part) =>
				part
					.replace(/<[^>]*>/g, "")
					.replace(/&(nbsp|lt|gt|quot|#39);/g, (code) => entities[code])
					.replace(/&amp;/g, "&")
					.replace(/\s+/g, " ")
					.trim()
			)
			.filter(Boolean);
		return parts
			.map((part, index) =>
				index < parts.length - 1 && !/[.!?:;]$/.test(part) ? `${part}.` : part
			)
			.join(" ");
	},

	// ---- phiếu giám sát: tính tạm theo đúng luật server (compliance_audit/scoring.py) ----
	applicable(template, answers) {
		return ((template && template.items) || []).filter(
			(item) =>
				item.answer_type === "Pass/Fail" &&
				["Pass", "Fail"].includes(answers[item.item_code])
		);
	},

	provisional(template, answers) {
		const rows = TcFlowKsnk.applicable(template, answers);
		const critical = rows.some(
			(item) => item.is_critical && answers[item.item_code] === "Fail"
		);
		if (template.scoring_method === "All or None") {
			if (!rows.length) return { score: null, result: null, critical };
			return {
				score: null,
				result: rows.every((item) => answers[item.item_code] === "Pass") ? "Pass" : "Fail",
				critical,
			};
		}
		const total = rows.reduce((sum, item) => sum + Number(item.weight || 0), 0);
		if (!rows.length || total <= 0)
			return { score: null, result: critical ? "Fail" : null, critical };
		const passed = rows
			.filter((item) => answers[item.item_code] === "Pass")
			.reduce((sum, item) => sum + Number(item.weight || 0), 0);
		const score = Math.round((passed * 1000) / total) / 10;
		let result = "Pass";
		if (critical) result = "Fail";
		else if (
			template.pass_threshold !== null &&
			template.pass_threshold !== undefined &&
			template.pass_threshold !== ""
		)
			result = score >= Number(template.pass_threshold) ? "Pass" : "Fail";
		return { score, result, critical };
	},

	missing(template, answers) {
		return ((template && template.items) || [])
			.filter(
				(item) =>
					item.answer_type === "Pass/Fail" &&
					!TC_KSNK_ANSWERS.includes(answers[item.item_code])
			)
			.map((item) => item.item_code);
	},

	failWithoutNote(template, answers, notes) {
		return ((template && template.items) || [])
			.filter(
				(item) =>
					answers[item.item_code] === "Fail" &&
					!String(notes[item.item_code] || "").trim()
			)
			.map((item) => item.item_code);
	},

	resultLabel(state) {
		if (state.result === "Fail" && state.critical)
			return { tone: "fail", label: __("Fail — critical item") };
		if (state.result === "Fail")
			return { tone: "fail", label: __("Fail", null, "Audit Session") };
		if (state.result === "Pass")
			return { tone: "pass", label: __("Pass", null, "Audit Session") };
		return { tone: "neutral", label: __("Not scored yet") };
	},

	bundleDevice(template) {
		return template && template.audit_type === "Prevention Bundle"
			? TC_KSNK_BUNDLE_DEVICE[template.bundle_type] || null
			: null;
	},

	zoneAudit(template) {
		const type = (template || {}).audit_type;
		return type === "Environmental Hygiene" || type === "Infrastructure";
	},

	foodAudit(template) {
		return (template || {}).audit_type === "Food Safety";
	},

	// lỗi chặn trước khi gửi phiếu, đúng thứ tự của màn trạm (SCR-52); không lỗi thì null
	auditProblem(context, template, department, form, answers, notes) {
		const block = (code, title, reason, action) => ({ code, title, reason, action });
		const data = context || {};
		if (!template || !department)
			return block(
				"AUDIT_CONTEXT_MISSING",
				__("Template and department required"),
				__("The audit has no template or no department."),
				__("Choose the template and the department, then post again.")
			);
		if (form.subject_employee && form.subject_employee === data.observer)
			return block(
				"AUDIT_SELF_OBSERVATION",
				__("Cannot audit yourself"),
				__("The observed person is the observer."),
				__("Choose another observed person, or ask another auditor to observe you.")
			);
		if (TcFlowKsnk.bundleDevice(template) && !form.device_episode)
			return block(
				"AUDIT_EPISODE_REQUIRED",
				__("Device episode required"),
				__("A bundle audit must be linked to the patient's open device episode."),
				__("Choose the device episode above, then post the audit.")
			);
		const zones = (data.zones || []).filter((row) => row.department === department);
		if (TcFlowKsnk.zoneAudit(template) && zones.length && !form.environment_zone)
			return block(
				"ENV_ZONE_REQUIRED",
				__("Zone required"),
				__("This department has cleaning zones; this audit is not linked to a zone."),
				__("Choose the zone you audited, then post the audit.")
			);
		if (TcFlowKsnk.foodAudit(template) && !form.supplier_chosen)
			return block(
				"FOOD_AUDIT_UNIT_REQUIRED",
				__("Kitchen or vendor required"),
				__("A food safety audit must say which catering vendor or kitchen was audited."),
				__("Choose the catering vendor, or Hospital kitchen, then post the audit.")
			);
		const missing = TcFlowKsnk.missing(template, answers);
		if (missing.length)
			return block(
				"AUDIT_ANSWER_MISSING",
				__("Items not answered"),
				__("{0} item(s) have no answer.", [missing.length]),
				__("Choose Pass, Fail or N/A for every item, then post the audit.")
			);
		const noNote = TcFlowKsnk.failWithoutNote(template, answers, notes);
		if (noNote.length)
			return block(
				"AUDIT_FAIL_NOTE_REQUIRED",
				__("Note required for failed items"),
				__("Failed items {0} have no note.", [noNote.join(", ")]),
				__("Add a short note to each failed item.")
			);
		return null;
	},

	auditPayload(station, template, department, form, answers, notes) {
		return {
			station,
			audit_template: template.name,
			department,
			mode: form.mode || "Announced",
			subject_role: form.subject_role || "",
			subject_employee: form.subject_employee || "",
			location: form.location || "",
			started_at: form.started_at || "",
			device_episode: form.device_episode || "",
			environment_zone: form.environment_zone || "",
			next_due: form.next_due || "",
			supplier: form.supplier || "",
			answers: JSON.stringify(
				(template.items || [])
					.filter((item) => answers[item.item_code] || notes[item.item_code])
					.map((item) => ({
						item_code: item.item_code,
						answer: answers[item.item_code] || "",
						note: notes[item.item_code] || "",
					}))
			),
		};
	},

	// ---- vệ sinh tay theo cơ hội (BRU-AUD-002): tuân thủ = (sát khuẩn + rửa tay) / cơ hội ----
	hygiene(rows) {
		const list = rows || [];
		const actioned = list.filter((row) => row.action !== "Missed").length;
		return {
			total: list.length,
			actioned,
			rate: list.length ? Math.round((actioned * 1000) / list.length) / 10 : null,
		};
	},

	// ---- kỳ quý của màn hóa chất ----
	quarterPeriods(year, quarter) {
		const q = Number(quarter);
		return [q * 3 - 2, q * 3 - 1, q * 3].map(
			(month) => `${year}-${String(month).padStart(2, "0")}`
		);
	},

	monthLabel(period) {
		const [year, month] = String(period || "").split("-");
		return year && month ? `${month}/${year}` : String(period || "");
	},
};

// Phiên thẻ trạm AUDIT trong khu (FR-M9-48.3): người giám sát = nhân viên của thẻ; RPC trạm nhận token + X-TC-Station.
class TcKsnkCard {
	constructor() {
		this.session = null;
		this.station = "";
	}

	stations(catalog) {
		return TcFlow.sorted(
			(catalog || []).filter(
				(station) =>
					station.implemented !== false &&
					(station.functions || []).includes(TC_KSNK_AUDIT_FUNCTION)
			)
		);
	}

	async login(station, card) {
		const result = await this.call(TC_KSNK.login, {
			card_id: card,
			station,
			client_ts: TcFlow.clientTs(),
		});
		if (result && result.ok && result.session) {
			this.session = result.session;
			this.station = station;
		}
		return result;
	}

	logout() {
		const token = this.session && this.session.token;
		this.session = null;
		if (!token) return;
		this.call(TC_KSNK.logout, { token, client_ts: TcFlow.clientTs() }).catch(() => null);
	}

	// RPC trạm của phiếu: thêm station + token; hết phiên thì xóa phiên và ném lỗi sessionEnded
	async rpc(method, args, key) {
		if (!this.session) throw Object.assign(new Error("session"), { sessionEnded: true });
		const result = await this.call(
			method,
			{ ...args, station: this.station, token: this.session.token },
			key,
			true
		);
		return result;
	}

	async call(method, args, key, guarded = false) {
		const headers = {
			Accept: "application/json",
			"Content-Type": "application/json",
			"X-Frappe-CSRF-Token": frappe.csrf_token,
		};
		if (this.station || args.station) headers["X-TC-Station"] = this.station || args.station;
		if (key) headers["X-Idempotency-Key"] = key;
		let response;
		try {
			response = await fetch(`/api/method/${method}`, {
				method: "POST",
				headers,
				body: JSON.stringify(args),
				credentials: "same-origin",
			});
		} catch (error) {
			throw Object.assign(new Error(method), { offline: true });
		}
		const body = await response.json().catch(() => ({}));
		const message = body.message;
		const block = message && message.error;
		if (
			guarded &&
			(response.status === 401 || (block && String(block.code || "").startsWith("SESSION_")))
		) {
			this.session = null;
			throw Object.assign(new Error(method), { sessionEnded: true, block });
		}
		if (!response.ok) {
			if (response.status >= 400 && response.status < 500 && message && message.ok === false)
				return message;
			throw Object.assign(new Error(method), {
				status: response.status,
				offline: [502, 503, 504].includes(response.status),
			});
		}
		return message;
	}
}

class TcKsnkArea {
	constructor(page, pane) {
		this.page = page;
		this.pane = pane;
		this.body = pane.querySelector(".tcf-ksnk-body");
		this.data = null;
		this.state = "idle"; // idle | loading | ready | error
		this.error = "";
		this.area = null;
		this.item = TcFlowKsnk.TODAY;
		this.card = new TcKsnkCard();
		this.store = {}; // trạng thái từng mục: giữ khi đổi mục, xóa khi rời khu
		this.animate = false;
		// form / danh sách / báo cáo riêng trong khu thay màn Desk (FEAT-122, A-174)
		this.sheet = window.TcKsnkSheet ? new window.TcKsnkSheet(this) : null;
		pane.addEventListener("click", (event) => this.onClick(event));
		pane.addEventListener("input", (event) => this.onField(event, false));
		pane.addEventListener("change", (event) => this.onField(event, true));
		pane.addEventListener("submit", (event) => this.onSubmit(event));
		pane.addEventListener("keydown", (event) => this.onKey(event));
	}

	// Enter trong một ô của form chung (kể cả ô mã người bệnh dạng password): trình duyệt gửi form "ngầm" kèm nút
	// Lưu làm submitter, nên chặn ngay ở phím; ô nhiều dòng và nút vẫn nhận Enter như thường
	onKey(event) {
		if (event.key !== "Enter" || event.isComposing) return;
		const el = event.target;
		if (!el || el.tagName !== "INPUT" || ["button", "submit", "checkbox"].includes(el.type))
			return;
		const form = el.closest ? el.closest("form[data-k]") : null;
		if (form && form.dataset.k === "sf-save") event.preventDefault();
	}

	// ---- tiện ích dùng chung cho màn mục ----
	esc(value) {
		return frappe.utils.escape_html(
			value === null || value === undefined ? "" : String(value)
		);
	}

	day(value) {
		return value ? frappe.datetime.str_to_user(String(value).slice(0, 10)) : "";
	}

	dot(tone, text) {
		return `<span class="tcf-dot" data-tone="${this.esc(tone || "neutral")}">${this.esc(
			text
		)}</span>`;
	}

	field(label, inner, wide) {
		return `<label class="tlw-field${wide ? " tck-wide" : ""}"><span>${this.esc(
			label
		)}</span>${inner}</label>`;
	}

	seg(name, options, value) {
		return `<div class="tlw-seg" role="group">${options
			.map(
				([key, label]) =>
					`<button type="button" data-k="seg" data-name="${this.esc(
						name
					)}" data-value="${this.esc(key)}" aria-pressed="${String(
						key === value
					)}">${this.esc(label)}</button>`
			)
			.join("")}</div>`;
	}

	select(name, options, value, empty) {
		const blank = empty === undefined ? "" : `<option value="">${this.esc(empty)}</option>`;
		return `<select class="tcf-select" data-f="${this.esc(name)}">${blank}${options
			.map(
				([key, label]) =>
					`<option value="${this.esc(key)}"${
						String(key) === String(value || "") ? " selected" : ""
					}>${this.esc(label)}</option>`
			)
			.join("")}</select>`;
	}

	input(name, value, attrs = "", cls = "") {
		return `<input class="tcf-input${cls ? ` ${cls}` : ""}" data-f="${this.esc(
			name
		)}" value="${this.esc(value || "")}" ${attrs}>`;
	}

	// Ô ngày / ngày giờ / giờ dùng chung cho màn mục: chữ dd/mm/yyyy (hh:mm 24 h) có mặt nạ, thay <input type=date|
	// datetime-local|time> (trình duyệt hiện mm/dd/yyyy, AM/PM). `value` là giá trị server ("2026-12-03",
	// "2026-12-03 10:20:00"); st.form[name] nhận lại giá trị server, hoặc chữ đã gõ khi chưa hợp lệ — kiểm bằng
	// area.badDates(st) trước khi gửi.
	dateInput(name, value, fieldtype = "Date", attrs = "") {
		const kit = window.TcKsnkFormKit;
		const lengths = { Date: 10, Datetime: 16, Time: 5 };
		return `<input class="tcf-input" type="text" inputmode="numeric" maxlength="${
			lengths[fieldtype] || 16
		}" data-f="${this.esc(name)}" data-date="${this.esc(fieldtype)}" value="${this.esc(
			kit ? kit.toUser(fieldtype, value) : value || ""
		)}" placeholder="${this.esc(kit ? kit.placeholder(fieldtype) : "")}" ${attrs}>`;
	}

	// tên các ô ngày (dateInput) của màn mục đang có chữ không hợp lệ
	badDates(st) {
		return Object.keys((st && st.badDates) || {});
	}

	// khoa cho ô chọn Khoa của màn mục (A-175 đợt sửa 04/12): danh sách riêng của khu KSNK
	// (tracecore.v1.ksnk.departments: mọi khoa dùng TraceCore, kể cả khoa có buồng/phòng con như Hồi sức tích cực);
	// chưa nạp xong thì dùng danh sách của trang. Trả [{name, label}].
	departments() {
		return this.wards || this.page.departments || [];
	}

	async loadDepartments() {
		if (this.wards || this.wardsLoading) return;
		this.wardsLoading = true;
		try {
			const result = await this.page.get(TC_KSNK.departments);
			if (result && Array.isArray(result.departments)) this.wards = result.departments;
		} catch (error) {
			// giữ danh sách của trang
		}
		this.wardsLoading = false;
	}

	// màn mục có form riêng: hỏi trước khi bỏ thay đổi chưa lưu (cùng hộp hỏi với form chung của khu)
	confirmDiscard(dirty, go) {
		if (!dirty) return go();
		frappe.confirm(
			__("This form has changes that are not saved. Leave and discard them?"),
			() => go()
		);
		return null;
	}

	// thông báo của màn: lỗi chặn theo thứ tự kết quả → lý do → hành động; thành công / cảnh báo một dòng tiêu đề
	// thông báo của server có thể chứa HTML (lỗi quyền của Frappe): bỏ thẻ rồi mới escape, không hiện HTML thô
	msgHtml(notice) {
		if (!notice) return "";
		const tone = notice.tone || "error";
		const lines = [notice.reason, notice.action].map(TcFlowKsnk.plain).filter(Boolean);
		return `<div class="tlw-msg" data-tone="${this.esc(tone)}" role="${
			tone === "error" ? "alert" : "status"
		}">
			<p class="tlw-msg-title">${tone === "pass" ? "✓ " : ""}${this.esc(
			TcFlowKsnk.plain(notice.title)
		)}</p>
			${lines.map((line) => `<p>${this.esc(line)}</p>`).join("")}</div>`;
	}

	loadingHtml() {
		return this.page.loadingHtml();
	}

	errorHtml(error, retry = "reload") {
		const reason = error && error.reason ? error.reason : this.page.connectionReason(error);
		return `<div class="tcf-alert" role="alert">
			<p class="tcf-alert-title">${this.esc(
				TcFlowKsnk.plain((error && error.title) || __("Could not load the data"))
			)}</p>
			<p class="tcf-alert-reason">${this.esc(TcFlowKsnk.plain(reason))}</p>
			<p class="tcf-alert-action">${this.esc(
				TcFlowKsnk.plain(
					(error && error.action) || __("Check the connection and try again.")
				)
			)}</p>
			<button type="button" class="tcf-btn tcf-btn-secondary" data-k="${this.esc(retry)}">${this.esc(
			__("Retry")
		)}</button></div>`;
	}

	emptyHtml(text) {
		return `<p class="tlw-empty">${this.esc(text)}</p>`;
	}

	offline() {
		return typeof navigator !== "undefined" && navigator.onLine === false;
	}

	offlineHtml() {
		return `<div class="tlw-msg" data-tone="warn" role="status"><p class="tlw-msg-title">${this.esc(
			__("No connection")
		)}</p><p>${this.esc(
			__("The data below may be out of date; saving waits for the connection.")
		)}</p></div>`;
	}

	st(slug = this.item) {
		if (!this.store[slug]) this.store[slug] = {};
		return this.store[slug];
	}

	panel(slug = this.item) {
		return window.TcKsnkPanels[slug] || null;
	}

	current() {
		return ((this.data && this.data.areas) || []).find((row) => row.key === this.area) || null;
	}

	itemLabel(slug) {
		const area = this.current();
		const found = area && (area.items || []).find((row) => row.slug === slug);
		return found ? found.label : "";
	}

	readOnly() {
		return Boolean(this.data && this.data.read_only);
	}

	// ---- vòng đời ----
	// dữ liệu khu đã nạp cùng trang chọn vai trò: dùng lại, không gọi lần nữa
	// Khu đang chờ dữ liệu (mở thẳng bằng địa chỉ) thì vẽ tiếp ngay; lần nạp riêng đang chạy không còn hiệu lực.
	adopt(data) {
		const waiting = this.state !== "ready" && Boolean(this.page.ksnk);
		this.turn = (this.turn || 0) + 1;
		this.data = data;
		this.state = "ready";
		if (waiting) this.settle();
	}

	// đặt khu/mục theo dữ liệu đã có rồi vẽ cả khung
	settle() {
		const place = TcFlowKsnk.resolve(this.data, this.area, this.item);
		this.area = place.area;
		this.item = place.item;
		this.lost = place.lost || null;
		this.page.ksnk = this.area;
		this.page.setAddress(null);
		this.page.render();
		this.openItem();
	}

	async load() {
		const turn = (this.turn = (this.turn || 0) + 1);
		this.state = "loading";
		this.page.render(); // pane hiện ngay với trạng thái đang tải
		try {
			const result = await this.page.get(TC_KSNK.areas);
			if (turn !== this.turn) return;
			this.data = result || { areas: [] };
			this.state = "ready";
		} catch (error) {
			if (turn !== this.turn) return;
			this.state = "error";
			this.error = error;
			return this.page.render();
		}
		this.settle();
	}

	// số việc chờ và Việc hôm nay đổi sau mỗi thao tác ghi: nạp lại ngầm, không xóa màn
	async reloadCounts() {
		try {
			const result = await this.page.get(TC_KSNK.areas);
			if (result) this.data = result;
			if (this.page.ksnk) this.renderHead();
			if (this.item === TcFlowKsnk.TODAY) this.refresh();
		} catch (error) {
			// giữ số cũ; lần mở sau nạp lại
		}
	}

	enter(area, item) {
		this.area = area;
		this.item = item || TcFlowKsnk.TODAY;
		this.animate = true;
		if (this.sheet) this.sheet.clear();
		this.takeParams();
		if (this.state === "ready") {
			const place = TcFlowKsnk.resolve(this.data, this.area, this.item);
			this.area = place.area;
			this.item = place.item;
			this.lost = place.lost || null;
			this.page.ksnk = this.area;
			this.page.setAddress(null);
			this.page.render();
			this.openItem();
			this.reloadCounts();
		} else this.load();
	}

	// mở mục từ khu khác bằng địa chỉ: ?alert= (cảnh báo cụm ca), ?source_doctype=&source_name= (sự cố ngộ độc),
	// ?isolate= (chủng đa kháng) — chép vào trạng thái của mục để màn mở đúng việc
	takeParams() {
		const params = new URLSearchParams(window.location.search || "");
		const st = this.st(this.item);
		if (params.get("alert")) st.alert = params.get("alert");
		if (params.get("isolate")) st.isolate = params.get("isolate");
		if (params.get("source_doctype") && params.get("source_name"))
			st.source = { doctype: params.get("source_doctype"), name: params.get("source_name") };
	}

	leave() {
		if (this.sheet) this.sheet.clear();
		this.card.logout();
		this.store = {};
		this.area = null;
		this.item = TcFlowKsnk.TODAY;
	}

	go(item) {
		const sheet = this.sheet && this.sheet.active();
		if (this.sheet) this.sheet.clear();
		this.lost = null;
		if (item === this.item && !sheet) return;
		this.item = item;
		this.animate = true;
		this.page.setAddress(null);
		this.page.render();
		if (window.scrollTo) window.scrollTo(0, 0); // mục mới mở từ đầu trang, không giữ vị trí cuộn của mục cũ
		this.openItem();
	}

	openItem() {
		const panel = this.panel();
		if (this.state === "ready" && panel && panel.load) panel.load(this, this.st());
		if (this.state === "ready" && !this.wards)
			this.loadDepartments().then(() => {
				// vẽ lại để ô Khoa có đủ khoa; người dùng đang gõ trong một ô thì để lần vẽ sau
				const focused = typeof document !== "undefined" ? document.activeElement : null;
				const typing =
					focused && this.body && this.body.contains && this.body.contains(focused);
				if (this.wards && this.page.ksnk && !typing) this.refresh();
			});
	}

	// ---- vẽ (demo v2): thanh trên (Trang chủ, tên khu, người dùng) + tab; rail trái của Page ẩn ở khu KSNK ----
	render() {
		this.renderHead();
		this.refresh();
	}

	// tab đang sáng: mục Thiết lập (việc ít làm) sáng tab Thiết lập
	tabOf(item) {
		const area = this.current();
		const found = area && (area.items || []).find((row) => row.slug === item);
		return found && found.setup ? TcFlowKsnk.SETUP : item;
	}

	renderHead() {
		const head = this.pane.querySelector(".tck-top");
		if (!head) return;
		const area = this.current();
		const items = (area && area.items) || [];
		const tabs = [[TcFlowKsnk.TODAY, __("Today"), TcFlowKsnk.todoCount(area)]];
		items.filter((row) => !row.setup).forEach((row) => tabs.push([row.slug, row.tab, 0]));
		if (items.some((row) => row.setup))
			tabs.push([TcFlowKsnk.SETUP, __("Setup", null, "KSNK"), 0]);
		const active = this.tabOf(this.item);
		head.innerHTML = `<div class="tck-top-in"><button type="button" class="tck-back" data-k="home">‹ ${this.esc(
			__("Home")
		)}</button><h1>${this.esc(
			area ? area.label : this.state === "ready" ? __("Infection control") : ""
		)}</h1><span class="tck-me">${this.esc(frappe.session.user_fullname || "")}</span></div>${
			area
				? `<nav class="tck-tabs" aria-label="${this.esc(area.label)}">${tabs
						.map(
							([key, label, count]) =>
								`<button type="button" data-k="item" data-item="${this.esc(key)}"${
									key === active ? ' aria-current="page"' : ""
								}>${this.esc(label)}${
									count
										? ` <span class="tck-count">${this.esc(
												count
										  )}<span class="tcf-sr"> ${this.esc(
												__("items waiting")
										  )}</span></span>`
										: ""
								}</button>`
						)
						.join("")}</nav>`
				: ""
		}`;
	}

	refresh() {
		if (!this.body) return;
		const area = this.current();
		let html;
		if (this.state === "loading" || this.state === "idle") html = this.loadingHtml();
		else if (this.state === "error") html = this.errorHtml(this.error);
		else if (!area) {
			html = `<div class="tcf-alert" role="alert"><p class="tcf-alert-title">${this.esc(
				__("No infection control work for your account")
			)}</p><p class="tcf-alert-reason">${this.esc(
				__("Your roles do not include any infection control work item.")
			)}</p><p class="tcf-alert-action">${this.esc(
				__("Ask the system administrator for access.")
			)}</p></div>`;
		} else if (this.sheet && this.sheet.active()) html = this.sheet.html();
		else if (this.item === TcFlowKsnk.TODAY) html = this.todayHtml(area);
		else if (this.item === TcFlowKsnk.SETUP) html = this.setupHtml(area);
		else {
			const panel = this.panel();
			// màn mục tự có nút quay lại (panel.hasBack) thì không thêm "‹ Thiết lập" (hai link quay lại chồng nhau)
			const own = Boolean(panel && panel.hasBack && panel.hasBack(this.st()));
			const back =
				!own && this.tabOf(this.item) === TcFlowKsnk.SETUP
					? `<button type="button" class="tck-link" data-k="item" data-item="${
							TcFlowKsnk.SETUP
					  }">‹ ${this.esc(__("Setup", null, "KSNK"))}</button>`
					: "";
			html =
				back +
				(panel
					? panel.html(this, this.st())
					: this.emptyHtml(__("This work item is not available yet.")));
		}
		this.body.innerHTML = `${this.offline() ? this.offlineHtml() : ""}<div class="tck-flat${
			this.animate ? " tcf-anim" : ""
		}">${html}</div>`;
		this.animate = false;
		// ô quét thẻ luôn có focus khi màn có ô quét
		const auto = this.body.querySelector("[data-autofocus]");
		if (auto) auto.focus();
	}

	// màn Hôm nay: lời chào, ô việc chính có hình, rồi việc cần xử lý (số to, một câu, một nút)
	todayHtml(area) {
		const rows = area.todos || [];
		const main = (area.items || []).filter((row) => !row.setup); // mọi mục chính (khu có 4 mục: đủ thẻ ATTP)
		const tiles = main
			.map(
				(row) =>
					`<button type="button" class="tck-act" data-k="item" data-item="${this.esc(
						row.slug
					)}"><span class="tck-act-ic" aria-hidden="true">${TcFlowKsnk.icon(
						row.slug
					)}</span><b>${this.esc(row.label)}</b><span>${this.esc(
						row.hint
					)}</span></button>`
			)
			.join("");
		const tasks = rows
			.map(
				(row) => `<div class="tck-task"><span class="tck-task-n">${this.esc(
					row.count || ""
				)}</span>
				<div class="tck-task-t"><b>${this.esc(row.title)}</b><small>${this.esc(
					[row.detail, this.itemLabel(row.item)].filter(Boolean).join(" · ")
				)}</small></div>
				${this.dot(TcFlowKsnk.tone(row.severity), TcFlowKsnk.severityLabel(row.severity))}
				<button type="button" class="tcf-btn tcf-btn-secondary" data-k="item" data-item="${this.esc(
					row.item
				)}">${this.esc(__("Do it now"))}</button></div>`
			)
			.join("");
		return `<div><h2 class="tck-h2">${this.esc(
			__("Hello {0}", [frappe.session.user_fullname || ""], "KSNK")
		)}</h2><p class="tck-lead">${this.esc(
			rows.length
				? __("{0} tasks are waiting for you today.", [TcFlowKsnk.todoCount(area)])
				: __("No task to handle today.")
		)}</p></div>
			${
				this.lost
					? this.msgHtml({
							tone: "warn",
							title: __('Work item "{0}" does not exist in this area.', [this.lost]),
							reason: __("Showing Today; choose a tab above."),
					  })
					: ""
			}
			${tiles ? `<div class="tck-acts3">${tiles}</div>` : ""}
			${
				rows.length
					? `<h3 class="tck-h">${this.esc(
							__("Needs attention")
					  )}</h3><div class="tck-tasks">${tasks}</div>`
					: ""
			}`;
	}

	// tab Thiết lập: việc ít làm, mỗi dòng mở một màn riêng
	setupHtml(area) {
		const rows = (area.items || []).filter((row) => row.setup);
		return `<div><h2 class="tck-h2">${this.esc(
			__("Setup", null, "KSNK")
		)}</h2><p class="tck-lead">${this.esc(
			__("Work done now and then; each line opens its own screen.")
		)}</p></div>
			<div class="tck-rows">${rows
				.map(
					(row) =>
						`<button type="button" class="tck-rowbtn" data-k="item" data-item="${this.esc(
							row.slug
						)}"><span class="tck-task-t"><b>${this.esc(
							row.label
						)}</b><small>${this.esc(row.hint)}</small></span>${
							row.badge ? this.dot("warn", __("{0} items waiting", [row.badge])) : ""
						}<span aria-hidden="true">›</span></button>`
				)
				.join("")}</div>`;
	}

	// ---- sự kiện ----
	onClick(event) {
		// liên kết tới form / danh sách / báo cáo Desk mở ngay trong khu, không sang trang Desk
		const link = event.target.closest("a[href]");
		if (link && this.pane.contains(link) && this.openDesk(link.getAttribute("href"))) {
			event.preventDefault();
			return;
		}
		const button = event.target.closest("[data-k]");
		if (!button || button.disabled || !this.pane.contains(button)) return;
		// bấm vào ô trong <form data-k>: phần tử data-k gần nhất là chính form; form chỉ chạy qua sự kiện submit,
		// nếu không bấm vào một ô là đã lưu (vừa mở form đã báo "Còn ô bắt buộc chưa điền", chữ gõ bị mất)
		if (button.tagName === "FORM") return;
		this.dispatch(button.dataset.k, button);
	}

	// rail nằm ngoài pane của khu: Page chuyển nút data-k của rail vào đây
	dispatch(action, button) {
		// rời form chung đang có thay đổi chưa lưu (đổi tab, về Trang chủ): hỏi trước
		const leave = (go) => (this.sheet ? this.sheet.leave(go, true) : go());
		if (action === "item") return leave(() => this.go(button.dataset.item));
		if (action === "home") return leave(() => this.page.showLanding());
		if (action === "reload") return this.load();
		// nút mở form / danh sách / báo cáo trong khu (deskLink): không phải <a href>, nên không mở được Desk ở tab mới
		if (action === "sf-link") return this.openDesk(button.dataset.href);
		if (this.sheet && String(action).startsWith("sf-")) return this.sheet.act(action, button);
		const panel = this.panel();
		if (action === "seg") {
			const st = this.st();
			st.form = st.form || {};
			const value =
				st.form[button.dataset.name] === button.dataset.value && button.dataset.toggle
					? ""
					: button.dataset.value;
			st.form[button.dataset.name] = value;
			if (panel && panel.field) panel.field(this, button.dataset.name, button, this.st());
			return this.refresh();
		}
		if (panel && panel.act) panel.act(this, action, button, this.st());
	}

	onField(event, committed) {
		const el = event.target;
		if (this.sheet && this.sheet.active() && el.dataset) {
			if (committed && el.type === "file" && el.dataset.sfFile) return this.sheet.upload(el);
			if (el.dataset.sf || el.dataset.sfQ) return this.sheet.field(el, committed);
		}
		const panel = this.panel();
		// ô chọn file của màn mục (nhập file): màn tự tải lên
		if (committed && el.type === "file" && el.dataset.kFile && panel && panel.upload)
			return panel.upload(this, this.st(), el);
		const name = el.dataset && el.dataset.f;
		if (!name) return;
		const st = this.st();
		st.form = st.form || {};
		if (el.dataset.date && window.TcKsnkFormKit) {
			// ô ngày dùng chung (dateInput): mặt nạ khi gõ, st.form nhận giá trị server; chữ sai giữ nguyên + badDates
			const kit = window.TcKsnkFormKit;
			const type = el.dataset.date;
			if (!committed) {
				const masked = kit.mask(type, el.value);
				if (masked !== el.value) el.value = masked;
			}
			const value = kit.fromUser(type, el.value);
			st.badDates = st.badDates || {};
			if (value === null) st.badDates[name] = true;
			else delete st.badDates[name];
			st.form[name] = value === null ? el.value : value;
			if (el.setAttribute && (committed || value !== null))
				el.setAttribute("aria-invalid", value === null ? "true" : "false");
		} else st.form[name] = el.type === "checkbox" ? el.checked : el.value;
		if (committed && panel && panel.field) panel.field(this, name, el, st);
	}

	onSubmit(event) {
		const form = event.target.closest("form[data-k]");
		if (!form) return;
		event.preventDefault();
		// Enter trong một ô (hoặc máy quét gửi Enter) làm trình duyệt tự gửi form: form ghi chỉ lưu khi bấm nút Lưu thật,
		// nếu không vừa mở form đã báo "Còn ô bắt buộc chưa điền". Form tìm kiếm / quét thẻ vẫn chạy khi nhấn Enter.
		if (form.dataset.k === "sf-save" && !event.submitter) return;
		this.dispatch(form.dataset.k, form);
	}

	// ---- RPC Desk của màn mục ----
	async get(method, args) {
		return tracecore.codes.get(method, args);
	}

	// RPC Desk trả thẳng payload (nhiều RPC đọc không có cờ ok) hoặc RPC ghi không @idempotent:
	// trả {ok:true, data} | {ok:false, error:{title, reason, action}}; write=true gửi POST, false gửi GET.
	async desk(method, args = {}, write = false) {
		const clean = {};
		Object.entries(args || {}).forEach(([key, value]) => {
			if (value !== undefined && value !== null)
				clean[key] = typeof value === "object" ? JSON.stringify(value) : value;
		});
		const query = write ? "" : `?${new URLSearchParams(clean).toString()}`;
		let response;
		try {
			response = await fetch(`/api/method/${method}${query}`, {
				method: write ? "POST" : "GET",
				headers: {
					Accept: "application/json",
					"Content-Type": "application/json",
					"X-Frappe-CSRF-Token": frappe.csrf_token,
				},
				body: write ? JSON.stringify(clean) : undefined,
				credentials: "same-origin",
			});
		} catch (error) {
			return {
				ok: false,
				network: true,
				error: {
					title: __("Server not reachable"),
					reason: __("The server could not be reached."),
					action: __("Check the connection and try again."),
				},
			};
		}
		const body = await response.json().catch(() => ({}));
		const message = body.message;
		if (message && message.ok === false) return { ok: false, error: message.error || {} };
		if (response.ok) return { ok: true, data: message === undefined ? {} : message };
		let reason = "";
		try {
			reason =
				JSON.parse(JSON.parse(body._server_messages || "[]")[0] || "{}").message || "";
		} catch (error) {
			reason = "";
		}
		return {
			ok: false,
			error: {
				title: response.status === 403 ? __("Not permitted") : __("Request refused"),
				reason: TcFlowKsnk.plain(
					reason || __("The server refused the request (HTTP {0}).", [response.status])
				),
				action: __("Check the data or your permissions, then try again."),
			},
		};
	}

	// nút mở form / danh sách / báo cáo: mở ngay trong khu (FEAT-122, A-174) bằng nút (không có href: bấm chuột giữa /
	// mở tab mới không nhảy sang Desk); địa chỉ khác (trang trạm) mở tab mới
	deskLink(href, label, primary = false) {
		const cls = `tcf-btn${primary ? "" : " tcf-btn-secondary"}`;
		if (this.sheet && this.sheet.handles(href))
			return `<button type="button" class="${cls}" data-k="sf-link" data-href="${this.esc(
				href
			)}">${this.esc(label)}</button>`;
		return `<a class="${cls}" href="${this.esc(
			href
		)}" target="_blank" rel="noopener">${this.esc(label)} ↗</a>`;
	}

	// mở địa chỉ Desk trong khu; false khi không phải form / danh sách / báo cáo (để trình duyệt xử lý)
	openDesk(href) {
		return Boolean(this.sheet && this.sheet.open(href));
	}

	// RPC ghi: một request cố định cho mỗi lần bấm; lỗi mạng thì giữ request để Thử lại gửi đúng khóa cũ
	async send(st, method, args) {
		if (!st.pending || st.pending.method !== method || st.pending.sig !== JSON.stringify(args))
			st.pending = {
				method,
				sig: JSON.stringify(args),
				request: tracecore.codes.new_request(args),
			};
		const outcome = await tracecore.codes.send(method, st.pending.request);
		if (outcome.ok || !outcome.network) st.pending = null;
		return outcome;
	}

	// trạm AUDIT để ghi phiếu: danh sách của ksnk.areas (R01/R11 không có trạm trong danh sách của trang chọn vai trò)
	// gộp với trạm AUDIT trong danh sách của tài khoản, bỏ trùng
	auditStations() {
		const seen = new Set();
		return [
			...((this.data && this.data.audit_stations) || []),
			...this.card.stations(this.page.catalog),
		].filter((row) => !seen.has(row.name) && seen.add(row.name));
	}

	// phiên thẻ trạm AUDIT (demo v2): màn quét thẻ ở giữa, ô quét có focus; nhiều trạm thì chọn trạm dưới ô quét
	cardHtml(st) {
		const stations = this.auditStations();
		if (!stations.length)
			return `<div class="tcf-alert" role="alert"><p class="tcf-alert-title">${this.esc(
				__("No audit station for your account")
			)}</p><p class="tcf-alert-reason">${this.esc(
				__("Audits are recorded on a station with the AUDIT function.")
			)}</p><p class="tcf-alert-action">${this.esc(
				__("Ask the system administrator to give your account an audit station.")
			)}</p></div>`;
		const chosen = (st.form && st.form.cardStation) || st.cardStation || stations[0].name;
		const station =
			stations.length > 1
				? this.field(
						__("Station"),
						`<select class="tcf-select" data-f="cardStation">${stations
							.map(
								(row) =>
									`<option value="${this.esc(row.name)}"${
										row.name === chosen ? " selected" : ""
									}>${this.esc(TcFlow.stationLabel(row))}</option>`
							)
							.join("")}</select>`
				  )
				: `<p class="tlw-hint">${this.esc(__("Station"))}: ${this.esc(
						TcFlow.stationLabel(stations[0])
				  )}</p>`;
		return `<form class="tck-scan" data-k="card-login" autocomplete="off">
			<span class="tck-scan-ic" aria-hidden="true">${TcFlowKsnk.icon("card")}</span>
			<h2 class="tck-h2">${this.esc(__("Scan your employee card"))}</h2>
			<p class="tck-lead">${this.esc(
				__("The person who scans the card is the observer of the audit.")
			)}</p>
			<input class="tcf-input tck-card-input" type="password" name="card" autocomplete="off" data-autofocus
				aria-label="${this.esc(__("Employee card"))}" placeholder="${this.esc(
			__("Hold the card to the reader...")
		)}">
			<button type="submit" class="tcf-btn tcf-btn-wide"${st.cardBusy ? " disabled" : ""}>${this.esc(
			st.cardBusy ? __("Checking the card...") : __("Start")
		)}</button>
			${station}
			${this.msgHtml(st.cardNotice)}</form>`;
	}

	async cardLogin(form, st, after) {
		const box = form.querySelector(".tck-card-input");
		const card = String((box && box.value) || "").trim();
		const stations = this.auditStations();
		const station =
			(st.form && st.form.cardStation) ||
			st.cardStation ||
			(stations[0] && stations[0].name);
		st.cardStation = station;
		if (!card || !station) {
			st.cardNotice = {
				title: __("Card not read"),
				reason: __("No card number was read."),
				action: __("Scan the employee card again."),
			};
			return this.refresh();
		}
		st.cardBusy = true;
		st.cardNotice = null;
		this.refresh();
		let result = null;
		try {
			result = await this.card.login(station, card);
		} catch (error) {
			result = {
				ok: false,
				error: {
					title: __("Card not checked"),
					reason: this.page.connectionReason(error),
					action: __("Check the connection and scan again."),
				},
			};
		}
		st.cardBusy = false;
		if (!result || !result.ok) {
			st.cardNotice = (result && result.error) || {
				title: __("Card not accepted"),
				reason: __("The station did not accept the card."),
				action: __("Scan the employee card again."),
			};
			return this.refresh();
		}
		if (after) await after();
		this.refresh();
	}

	// người giám sát của phiên thẻ: một dòng nhỏ, đổi người bằng liên kết
	whoHtml() {
		const session = this.card.session;
		if (!session) return "";
		return `<p class="tck-who">${this.esc(__("Observer"))}: <b>${this.esc(
			[session.employee_name, session.employee].filter(Boolean).join(" · ")
		)}</b> <button type="button" class="tck-link" data-k="card-logout">${this.esc(
			__("Change observer")
		)}</button></p>`;
	}
}

window.TcFlowKsnk = TcFlowKsnk;
window.TcKsnkArea = TcKsnkArea;
