/* global TcFlow, tracecore */
// Khu KSNK trên trang home — Page tc-flow (FEAT-116, A-173; FR-M9-48, FR-M9-48.1..48.3; SCR-83; mẫu duyệt
// docs/design-refs/A-173/demo-ksnk.html). Năm khu: KSNK toàn viện, Giám sát tuân thủ, Giám sát NKBV, Vi sinh – Cách ly,
// Môi trường – Nghề nghiệp. Khu và mục theo vai trò đọc từ tracecore.v1.ksnk.areas; mỗi mục là một màn của khu đăng ký
// vào window.TcKsnkPanels[slug] = { load(area, st), html(area, st), act(area, action, el, st), field(area, name, el, st) }.
// Màn mục gọi đúng RPC hiện có của từng module; RPC Desk ghi qua tracecore.codes (khóa idempotent giữ nguyên khi gửi lại);
// mục ghi phiếu dùng phiên thẻ trạm AUDIT trong khu (TcKsnkCard). Phần thuần ở TcFlowKsnk có test Node.

const TC_KSNK = {
	areas: "tracecore.v1.ksnk.areas",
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

	// khu đang mở: khóa đúng thì giữ, sai thì khu đầu tiên; mục lạ thì về Việc hôm nay
	resolve(data, area, item) {
		const areas = (data && data.areas) || [];
		const found = areas.find((row) => row.key === area) || areas[0] || null;
		if (!found) return { area: null, item: TcFlowKsnk.TODAY };
		const known = (found.items || []).some((row) => row.slug === item);
		return { area: found.key, item: known ? item : TcFlowKsnk.TODAY };
	},

	tone(severity) {
		if (severity === "error") return "fail";
		if (severity === "warn") return "warn";
		return "info";
	},

	severityLabel(severity) {
		if (severity === "error") return __("Urgent");
		if (severity === "warn") return __("Needs attention");
		return __("For information");
	},

	todoCount(area) {
		return ((area && area.todos) || []).length;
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
		pane.addEventListener("click", (event) => this.onClick(event));
		pane.addEventListener("input", (event) => this.onField(event, false));
		pane.addEventListener("change", (event) => this.onField(event, true));
		pane.addEventListener("submit", (event) => this.onSubmit(event));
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

	// thông báo của màn: lỗi chặn theo thứ tự kết quả → lý do → hành động; thành công / cảnh báo một dòng tiêu đề
	msgHtml(notice) {
		if (!notice) return "";
		const tone = notice.tone || "error";
		const lines = [notice.reason, notice.action].filter(Boolean);
		return `<div class="tlw-msg" data-tone="${this.esc(tone)}" role="${
			tone === "error" ? "alert" : "status"
		}">
			<p class="tlw-msg-title">${tone === "pass" ? "✓ " : ""}${this.esc(notice.title)}</p>
			${lines.map((line) => `<p>${this.esc(line)}</p>`).join("")}</div>`;
	}

	loadingHtml() {
		return this.page.loadingHtml();
	}

	errorHtml(error, retry = "reload") {
		const reason = error && error.reason ? error.reason : this.page.connectionReason(error);
		return `<div class="tcf-alert" role="alert">
			<p class="tcf-alert-title">${this.esc((error && error.title) || __("Could not load the data"))}</p>
			<p class="tcf-alert-reason">${this.esc(reason)}</p>
			<p class="tcf-alert-action">${this.esc(
				(error && error.action) || __("Check the connection and try again.")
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
			if (this.page.ksnk) this.renderRail();
			if (this.item === TcFlowKsnk.TODAY) this.refresh();
		} catch (error) {
			// giữ số cũ; lần mở sau nạp lại
		}
	}

	enter(area, item) {
		this.area = area;
		this.item = item || TcFlowKsnk.TODAY;
		this.animate = true;
		if (this.state === "ready") {
			const place = TcFlowKsnk.resolve(this.data, this.area, this.item);
			this.area = place.area;
			this.item = place.item;
			this.page.ksnk = this.area;
			this.page.setAddress(null);
			this.page.render();
			this.openItem();
			this.reloadCounts();
		} else this.load();
	}

	leave() {
		this.card.logout();
		this.store = {};
		this.area = null;
		this.item = TcFlowKsnk.TODAY;
	}

	go(item) {
		if (item === this.item) return;
		this.item = item;
		this.animate = true;
		this.page.setAddress(null);
		this.page.render();
		this.openItem();
	}

	openItem() {
		const panel = this.panel();
		if (this.state === "ready" && panel && panel.load) panel.load(this, this.st());
	}

	// ---- vẽ ----
	render() {
		const area = this.current();
		const page = this.page;
		page.el(".tcf-who-name").textContent = frappe.session.user_fullname || "";
		page.el(".tcf-who-role").textContent = area ? area.label : __("Infection control");
		page.el(".tcf-net").textContent = "";
		this.renderRail();
		const crumbs = [__("Home"), __("Infection control")];
		if (area) crumbs.push(area.label);
		this.pane.querySelector(".tcf-crumb").textContent = crumbs.join(" › ");
		this.refresh();
	}

	renderRail() {
		const area = this.current();
		const nav = this.page.el(".tcf-nav");
		if (!area) {
			nav.innerHTML = "";
			return;
		}
		const count = (value) =>
			value
				? ` <span class="tcf-nav-count">${this.esc(value)}<span class="tcf-sr"> ${this.esc(
						__("items waiting")
				  )}</span></span>`
				: "";
		const button = (slug, mark, label, value) =>
			`<button type="button" class="tcf-nav-item tcf-nav-step" data-k="item" data-item="${this.esc(
				slug
			)}"${
				slug === this.item ? ' aria-current="page"' : ""
			}><span class="tcf-nav-num" aria-hidden="true">${this.esc(
				mark
			)}</span><span class="tcf-nav-text">${this.esc(label)}</span>${count(value)}</button>`;
		nav.innerHTML = `${button(
			TcFlowKsnk.TODAY,
			"★",
			__("Today's tasks"),
			TcFlowKsnk.todoCount(area)
		)}
			<p class="tcf-nav-group">${this.esc(__("Work items"))}</p>
			${(area.items || [])
				.map((row, index) => button(row.slug, index + 1, row.label, row.badge))
				.join("")}`;
		// rail là phần tử chung của Page: bấm mục ở rail đi qua khu này
		nav.dataset.owner = "ksnk";
	}

	refresh() {
		if (!this.body) return;
		const area = this.current();
		const title = this.pane.querySelector(".tcf-ksnk-title");
		const sub = this.pane.querySelector(".tcf-ksnk-sub");
		let html;
		if (this.state === "loading" || this.state === "idle") html = this.loadingHtml();
		else if (this.state === "error") html = this.errorHtml(this.error);
		else if (!area) {
			html = `<div class="tcf-alert" role="alert"><p class="tcf-alert-title">${this.esc(
				__("No infection control work for your account")
			)}</p><p class="tcf-alert-reason">${this.esc(
				__("Your roles do not include any infection control work item.")
			)}</p><p class="tcf-alert-action">${this.esc(__("Ask R10 for access."))}</p></div>`;
		} else if (this.item === TcFlowKsnk.TODAY) html = this.todayHtml(area);
		else {
			const panel = this.panel();
			html = panel
				? panel.html(this, this.st())
				: this.emptyHtml(__("This work item is not available yet."));
		}
		if (title)
			title.textContent =
				this.item === TcFlowKsnk.TODAY ? __("Today's tasks") : this.itemLabel(this.item);
		if (sub) {
			const count = TcFlowKsnk.todoCount(area);
			sub.textContent =
				area && this.item === TcFlowKsnk.TODAY
					? __("{0} tasks waiting in {1}; urgent tasks first.", [count, area.label])
					: "";
		}
		this.body.innerHTML = `${this.offline() ? this.offlineHtml() : ""}<div class="tck-flat${
			this.animate ? " tcf-anim" : ""
		}">${html}</div>`;
		this.animate = false;
	}

	todayHtml(area) {
		const rows = area.todos || [];
		if (!rows.length) return this.emptyHtml(__("No task to handle today."));
		return `<div class="tck-todo">${rows
			.map(
				(row) => `<div class="tck-todo-row">
				${this.dot(TcFlowKsnk.tone(row.severity), TcFlowKsnk.severityLabel(row.severity))}
				<div class="tck-todo-text"><b>${this.esc(row.title)}</b><small>${this.esc(
					[row.detail, this.itemLabel(row.item)].filter(Boolean).join(" · ")
				)}</small></div>
				<button type="button" class="tcf-btn tcf-btn-secondary" data-k="item" data-item="${this.esc(
					row.item
				)}">${this.esc(__("Do it now"))} →</button></div>`
			)
			.join("")}</div>`;
	}

	// ---- sự kiện ----
	onClick(event) {
		const button = event.target.closest("[data-k]");
		if (!button || button.disabled || !this.pane.contains(button)) return;
		this.dispatch(button.dataset.k, button);
	}

	// rail nằm ngoài pane của khu: Page chuyển nút data-k của rail vào đây
	dispatch(action, button) {
		if (action === "item") return this.go(button.dataset.item);
		if (action === "reload") return this.load();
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
		const panel = this.panel();
		// ô chọn file của màn mục (nhập file): màn tự tải lên
		if (committed && el.type === "file" && el.dataset.kFile && panel && panel.upload)
			return panel.upload(this, this.st(), el);
		const name = el.dataset && el.dataset.f;
		if (!name) return;
		const st = this.st();
		st.form = st.form || {};
		st.form[name] = el.type === "checkbox" ? el.checked : el.value;
		if (committed && panel && panel.field) panel.field(this, name, el, st);
	}

	onSubmit(event) {
		const form = event.target.closest("form[data-k]");
		if (!form) return;
		event.preventDefault();
		this.dispatch(form.dataset.k, form);
	}

	// ---- RPC Desk của màn mục ----
	async get(method, args) {
		return tracecore.codes.get(method, args);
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

	// phiên thẻ trạm AUDIT: khối chọn trạm + quét thẻ dùng chung cho Ghi phiếu và Vệ sinh tay
	cardHtml(st) {
		const stations = this.auditStations();
		if (!stations.length)
			return `<div class="tcf-alert" role="alert"><p class="tcf-alert-title">${this.esc(
				__("No audit station for your account")
			)}</p><p class="tcf-alert-reason">${this.esc(
				__("Audits are recorded on a station with the AUDIT function.")
			)}</p><p class="tcf-alert-action">${this.esc(
				__("Ask R10 to give your account an audit station.")
			)}</p></div>`;
		const chosen = st.cardStation || stations[0].name;
		return `<form class="tck-card" data-k="card-login" autocomplete="off">
			<p class="tlw-hint">${this.esc(
				__(
					"Scan your employee card: the observer of the audit is the employee of the card."
				)
			)}</p>
			<div class="tlw-row">${this.field(
				__("Station"),
				`<select class="tcf-select" data-f="cardStation">${stations
					.map(
						(row) =>
							`<option value="${this.esc(row.name)}"${
								row.name === chosen ? " selected" : ""
							}>${this.esc(TcFlow.stationLabel(row))}</option>`
					)
					.join("")}</select>`
			)}${this.field(
			__("Employee card"),
			`<input class="tcf-input tck-card-input" type="password" name="card" autocomplete="off" placeholder="${this.esc(
				__("Scan the card...")
			)}">`
		)}</div>
			<div class="tlw-actions"><button type="submit" class="tcf-btn"${
				st.cardBusy ? " disabled" : ""
			}>${this.esc(
			st.cardBusy ? __("Checking the card...") : __("Scan card to start")
		)}</button></div>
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

	whoHtml() {
		const session = this.card.session;
		if (!session) return "";
		return `<div class="tck-who"><span>${this.esc(__("Observer"))}: <b>${this.esc(
			[session.employee_name, session.employee].filter(Boolean).join(" · ")
		)}</b></span><button type="button" class="tcf-btn tcf-btn-secondary" data-k="card-logout">${this.esc(
			__("Change observer")
		)}</button></div>`;
	}
}

window.TcFlowKsnk = TcFlowKsnk;
window.TcKsnkArea = TcKsnkArea;
