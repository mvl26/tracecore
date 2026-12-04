/* global TcFlow, TcFlowKsnk */
// Khu Môi trường – Nghề nghiệp trên trang home (FEAT-120, A-173; demo v2 docs/design-refs/A-173/demo-ksnk-v2-5khu.html).
// Thay SCR-64 (phơi nhiễm & tiêm chủng nhân viên), SCR-62 (vệ sinh môi trường), SCR-67 (nước thải y tế), SCR-65 (ATTP &
// truyền thông) bằng màn khuôn v2: số lớn + thanh, thẻ quyết định NC có ô lý do inline, việc nhiều bước theo tck-steps,
// bảng chi tiết gom trong <details>. Gọi đúng RPC hiện có: tracecore.v1.exposure.* (ghi KHÔNG idempotent → area.desk),
// tracecore.v1.environment.*, wastewater.*, food_safety.* (ghi @idempotent → area.send). Tạo/sửa chưa có RPC → form Desk.
// M16: không có ô kết quả xét nghiệm/chẩn đoán nhân viên; M17: khám sức khỏe chỉ Đủ/Không đủ + hạn; R13 chỉ số tổng hợp.

const TCK_EXP = {
	dashboard: "tracecore.v1.exposure.dashboard_data",
	detail: "tracecore.v1.exposure.detail",
	handling: "tracecore.v1.exposure.record_handling",
	step: "tracecore.v1.exposure.followup_done",
	cancel: "tracecore.v1.exposure.cancel",
	reveal: "tracecore.v1.exposure.reveal_source_code",
	templates: "tracecore.v1.exposure.followup_templates",
	saveTemplate: "tracecore.v1.exposure.save_template",
	newTemplate: "tracecore.v1.exposure.new_template_version",
	approveTemplate: "tracecore.v1.exposure.approve_template",
	approveRequirement: "tracecore.v1.exposure.approve_requirement",
};
const TCK_EXP_CONTEXT = "Occupational Exposure";
const TCK_EXP_REPORT = "/app/query-report/Occupational Exposure by Period";
const TCK_ENV = {
	overview: "tracecore.v1.environment.overview",
	openNc: "tracecore.v1.environment.open_nc",
	dismissNc: "tracecore.v1.environment.dismiss_nc",
};
const TCK_WW = {
	overview: "tracecore.v1.wastewater.overview",
	parameters: "tracecore.v1.wastewater.parameters",
	record: "tracecore.v1.wastewater.record_round",
	newVersion: "tracecore.v1.wastewater.new_permit_version",
	openNc: "tracecore.v1.wastewater.open_nc",
	dismissNc: "tracecore.v1.wastewater.dismiss_nc",
	exportUrl: "/api/method/tracecore.v1.wastewater.export_report",
};
// ô lưới điểm × kỳ: trạng thái server → [tông, nhãn]; nhãn luôn có chữ
const TCK_WW_CELL = {
	done: ["pass", "Pass"],
	fail: ["fail", "Exceeded"],
	miss: ["warn", "Missing"],
	due: ["warn", "Due"],
	over: ["fail", "Overdue"],
	future: ["neutral", "Not yet due"],
	na: ["neutral", "Automatic"],
	none: ["neutral", "Point not in a permit in effect"],
};
const TCK_WW_CELL_CONTEXT = "Wastewater period";
const TCK_FS = {
	overview: "tracecore.v1.food_safety.overview",
	openNc: "tracecore.v1.food_safety.open_nc",
	dismissNc: "tracecore.v1.food_safety.dismiss_nc",
	dismissOutbreak: "tracecore.v1.food_safety.dismiss_outbreak",
	publish: "tracecore.v1.food_safety.publish_material",
	withdraw: "tracecore.v1.food_safety.withdraw_material",
};
const TCK_FS_REPORT = "/app/query-report/Food Safety and Communication by Quarter";

// ---- phần dùng chung của bốn màn ----
const TcKsnkEnv = {
	// nạp dữ liệu GET của màn: trạng thái loading → ready | error
	async fetch(area, st, method, args, keepNotice) {
		if (!keepNotice) st.notice = null;
		st.state = "loading";
		area.refresh();
		const outcome = await area.desk(method, args || {});
		if (!outcome.ok) {
			st.state = "error";
			st.error = outcome.error;
			return area.refresh();
		}
		st.state = "ready";
		st.data = outcome.data || {};
		area.refresh();
	},

	// nạp lại ngầm sau thao tác ghi: giữ màn đang xem, lỗi thì giữ số cũ
	async quiet(area, st, method, args) {
		const outcome = await area.desk(method, args || {});
		if (outcome.ok) st.data = outcome.data || st.data;
		area.refresh();
	},

	// ghi @idempotent qua area.send: chặn bấm hai lần; lỗi hiện tại chỗ; trả data hoặc null
	async send(area, st, method, args) {
		if (st.busy) return null;
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.send(st, method, args);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error || {};
			area.refresh();
			return null;
		}
		return outcome.data || {};
	},

	gate(area, st) {
		if (st.state === "error") return area.errorHtml(st.error, "retry");
		if (st.state !== "ready" || !st.data) return area.loadingHtml();
		return null;
	},

	// nút dùng chung: mở/đóng <details>, thử lại, hỏi lý do inline
	common(area, action, el, st, panel) {
		if (action === "more") {
			st.open = st.open || {};
			const sec = el.dataset.sec || "more";
			st.open[sec] = !st.open[sec];
			return true;
		}
		if (action === "retry") {
			panel.load(area, st);
			return true;
		}
		if (action === "ask") {
			st.notice = null;
			st.askNotice = null;
			st.ask = el.dataset.key;
			area.refresh();
			return true;
		}
		if (action === "ask-back") {
			st.ask = null;
			st.askNotice = null;
			area.refresh();
			return true;
		}
		return false;
	},

	head(area, title, lead, right = "") {
		return `<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(title)}</h2>${
			lead ? `<p class="tck-lead">${area.esc(lead)}</p>` : ""
		}</div>${right ? `<div class="tck-chips">${right}</div>` : ""}</div>`;
	},

	h3(area, text) {
		return `<h3 class="tck-h">${area.esc(text)}</h3>`;
	},

	back(area, action, label) {
		return `<button type="button" class="tck-link" data-k="${area.esc(action)}">‹ ${area.esc(
			label
		)}</button>`;
	},

	kpis(area, rows) {
		return `<div class="tck-kpi3">${rows
			.map(
				([value, label]) =>
					`<div class="tck-kpi"><b>${area.esc(value)}</b><span>${area.esc(
						label
					)}</span></div>`
			)
			.join("")}</div>`;
	},

	rate(passed, total) {
		return Number(total) ? Math.round((Number(passed) * 1000) / Number(total)) / 10 : null;
	},

	bar(area, label, rate, note, low) {
		const width = rate === null || rate === undefined ? 0 : Math.min(100, Math.max(0, rate));
		return `<div class="tck-bar"><span>${area.esc(label)}</span><div class="tck-track"><span${
			low ? ' class="low"' : ""
		} style="width:${width}%"></span></div><b>${area.esc(TcFlowKsnk.percent(rate))}</b>${
			note || ""
		}</div>`;
	},

	// bước của việc: ✓ bước đã xong, bước đang làm là bước đầu chưa xong
	steps(area, names, done) {
		const current = done.findIndex((flag) => !flag);
		return `<ol class="tck-steps">${names
			.map((name, index) => {
				const cls = done[index] ? "tck-done" : index === current ? "tck-cur" : "";
				return `<li class="${cls}"><i>${done[index] ? "✓" : index + 1}</i>${area.esc(
					name
				)}</li>`;
			})
			.join("")}</ol>`;
	},

	stepsAt(area, names, current) {
		return TcKsnkEnv.steps(
			area,
			names,
			names.map((_name, index) => index + 1 < current)
		);
	},

	more(area, st, sec, label, inner) {
		return `<details class="tck-more"${
			(st.open || {})[sec] ? " open" : ""
		}><summary data-k="more" data-sec="${area.esc(sec)}">${area.esc(
			label
		)}</summary>${inner}</details>`;
	},

	// bảng chi tiết: heads = [nhãn | [nhãn, số]]; ô đã escape sẵn
	table(area, heads, rows, empty) {
		if (!rows.length) return area.emptyHtml(empty);
		const cols = heads.map((head) => (Array.isArray(head) ? head : [head, false]));
		return `<table class="tlw-table"><thead><tr>${cols
			.map(([label, num]) => `<th${num ? ' class="tck-num"' : ""}>${area.esc(label)}</th>`)
			.join("")}</tr></thead><tbody>${rows
			.map(
				(cells) =>
					`<tr>${cells
						.map(
							(cell, index) =>
								`<td${
									cols[index] && cols[index][1] ? ' class="tck-num"' : ""
								}>${cell}</td>`
						)
						.join("")}</tr>`
			)
			.join("")}</tbody></table>`;
	},

	// mã chứng từ mở form Desk ở tab mới
	code(area, doctypeSlug, name, label) {
		return `<a class="tcf-mono" href="/app/${doctypeSlug}/${encodeURIComponent(
			name
		)}">${area.esc(label || name)}</a>`;
	},

	actions(parts) {
		const html = parts.filter(Boolean).join("");
		return html ? `<div class="tlw-actions">${html}</div>` : "";
	},

	askButton(area, key, label) {
		return `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="ask" data-key="${area.esc(
			key
		)}">${area.esc(label)}</button>`;
	},

	// thẻ quyết định: các nút thường; đang hỏi lý do (st.ask === key) thì ô lý do + Quay lại + Xác nhận
	card(area, st, { title, small, buttons = "", asks = [], extra = "" }) {
		const ask = asks.find((row) => row.key === st.ask);
		const tail = ask
			? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="ask-back">${area.esc(
					__("Back")
			  )}</button><button type="button" class="tcf-btn" data-k="${area.esc(
					ask.action
			  )}" data-name="${area.esc(ask.name)}" data-key="${area.esc(ask.key)}"${
					st.busy ? " disabled" : ""
			  }>${area.esc(__("Confirm"))}</button>`
			: buttons;
		// lý do trống khi bấm Xác nhận: báo ngay trong thẻ, cạnh ô lý do (thông báo đầu trang nằm ngoài tầm nhìn)
		return `<div class="tck-decide"><div class="tck-task-t"><b>${area.esc(
			title
		)}</b><small>${area.esc(small || "")}</small>${extra}${
			ask
				? `<div class="tlw-row">${area.input(
						`reason:${ask.key}`,
						(st.form || {})[`reason:${ask.key}`],
						`type="text" data-autofocus placeholder="${area.esc(ask.placeholder)}"`
				  )}</div>${area.msgHtml(st.askNotice)}`
				: ""
		}</div>${tail}</div>`;
	},

	reason(st, key) {
		return String((st.form || {})[`reason:${key}`] || "").trim();
	},

	clearReason(st, key) {
		st.form = st.form || {};
		st.form[`reason:${key}`] = "";
		st.ask = null;
		st.askNotice = null;
	},

	// Xác nhận khi chưa có lý do: thông báo hiện trong thẻ đang hỏi
	askMissing(area, st, reason) {
		st.askNotice = TcKsnkEnv.reasonMissing(reason);
		area.refresh();
	},

	// ---- ngày giờ người dùng gõ: dd/mm/yyyy, 24 giờ (không dùng ô date/datetime-local theo locale trình duyệt) ----
	userDay(value) {
		const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(value || ""));
		return m ? `${m[3]}/${m[2]}/${m[1]}` : "";
	},

	isoDay(text) {
		const m = /^\s*(\d{1,2})\/(\d{1,2})\/(\d{4})\s*$/.exec(String(text || ""));
		if (!m) return null;
		const [day, month, year] = [Number(m[1]), Number(m[2]), Number(m[3])];
		const date = new Date(Date.UTC(year, month - 1, day));
		if (
			date.getUTCFullYear() !== year ||
			date.getUTCMonth() !== month - 1 ||
			date.getUTCDate() !== day
		)
			return null;
		return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
	},

	userStamp(value) {
		const text = String(value || "");
		const day = TcKsnkEnv.userDay(text);
		const time = text.replace("T", " ").slice(11, 16);
		return day ? `${day}${/^\d{2}:\d{2}$/.test(time) ? ` ${time}` : ""}` : "";
	},

	isoStamp(text) {
		const m = /^\s*(\S+)\s+(\d{1,2}):(\d{2})\s*$/.exec(String(text || ""));
		if (!m || Number(m[2]) > 23 || Number(m[3]) > 59) return null;
		const day = TcKsnkEnv.isoDay(m[1]);
		return day ? `${day} ${String(m[2]).padStart(2, "0")}:${m[3]}:00` : null;
	},

	dayInput(area, name, value, label) {
		return area.input(
			name,
			value,
			`type="text" inputmode="numeric" maxlength="10" autocomplete="off" placeholder="dd/mm/yyyy"${
				label ? ` aria-label="${area.esc(label)}"` : ""
			}`
		);
	},

	stampInput(area, name, value) {
		return area.input(
			name,
			value,
			'type="text" inputmode="numeric" maxlength="16" autocomplete="off" placeholder="dd/mm/yyyy hh:mm"'
		);
	},

	badDate(label) {
		return {
			title: __("Date not valid"),
			reason: __("{0} must be written as dd/mm/yyyy (24-hour time as hh:mm).", [label]),
			action: __("Correct the date, then try again."),
		};
	},

	reasonMissing(reason) {
		return {
			title: __("Reason required"),
			reason,
			action: __("Type the reason in the box on the card, then confirm."),
		};
	},

	perm(data, doctype) {
		return ((data && data.perms) || {})[doctype] || {};
	},

	today() {
		return frappe.datetime.get_today();
	},

	thisMonth(now = new Date()) {
		return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
	},

	opt(value, context) {
		return value ? __(value, null, context) : "—";
	},

	// số đo: dấu phẩy thập phân, dấu chấm nghìn, giữ đủ chữ số
	num(value) {
		if (value === null || value === undefined || value === "") return "—";
		const [whole, fraction] = String(Number(value)).split(".");
		const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
		return fraction ? `${grouped},${fraction}` : grouped;
	},

	// số người dùng gõ: dấu phẩy là thập phân; có dấu phẩy thì dấu chấm là phân cách nghìn ("1.234,5" → 1234.5)
	parse(raw) {
		let text = String(raw === null || raw === undefined ? "" : raw).trim();
		if (!text) return NaN;
		if (text.includes(",")) text = text.replace(/\./g, "").replace(",", ".");
		return Number(text);
	},

	dayTime(area, value) {
		if (!value) return "—";
		const time = String(value).slice(11, 16);
		return `${area.day(value)}${time ? ` ${time}` : ""}`;
	},

	duration(minutes) {
		if (minutes === null || minutes === undefined || minutes === "") return "—";
		const value = Number(minutes);
		const hours = Math.floor(value / 60);
		const rest = value % 60;
		return hours ? __("{0} h {1} min", [hours, rest]) : __("{0} min", [rest]);
	},

	// "Đạt"/"Không đạt" theo context KSNK: bản dịch chung của "Pass" là "Vượt qua", dễ đọc thành "vượt ngưỡng"
	resultDot(area, result) {
		if (result === "Pass") return area.dot("pass", __("Pass", null, "KSNK"));
		if (result === "Fail") return area.dot("fail", __("Fail", null, "KSNK"));
		return area.dot("neutral", __("No result"));
	},
};

// ================= 1. Phơi nhiễm nghề nghiệp (SCR-64): danh sách → hồ sơ theo bước; tiêm chủng là màn con =================
window.TcKsnkPanels["phoi-nhiem"] = {
	async load(area, st, keepNotice) {
		await TcKsnkEnv.fetch(area, st, TCK_EXP.dashboard, {}, keepNotice);
		if (st.state === "ready" && st.view === "detail" && st.selected)
			this.openDetail(area, st, st.selected);
	},

	async openDetail(area, st, name) {
		Object.assign(st, {
			view: "detail",
			selected: name,
			dstate: "loading",
			detail: null,
			revealed: null,
			ask: null,
			notice: null,
		});
		area.animate = true;
		area.refresh();
		const outcome = await area.desk(TCK_EXP.detail, { name });
		if (st.selected !== name) return;
		if (!outcome.ok) {
			st.dstate = "error";
			st.derror = outcome.error;
			return area.refresh();
		}
		this.setDetail(st, outcome.data);
		area.refresh();
	},

	setDetail(st, detail) {
		st.dstate = "ready";
		st.detail = detail;
		st.editHandling = false;
		st.form = {
			...(st.form || {}),
			h_fa: Boolean(detail.first_aid_done),
			h_fa_at: TcKsnkEnv.userStamp(detail.first_aid_at),
			h_pep: detail.prophylaxis || "",
			h_pep_at: TcKsnkEnv.userStamp(detail.prophylaxis_started_at),
		};
	},

	html(area, st) {
		const gate = TcKsnkEnv.gate(area, st);
		if (gate) return gate;
		if (!st.data.is_manager) return this.summaryHtml(area, st);
		if (st.view === "detail") return this.detailHtml(area, st);
		if (st.view === "imm") return this.immHtml(area, st);
		if (st.view === "tpl") return this.tplHtml(area, st);
		return this.listHtml(area, st);
	},

	m16(area) {
		return `<p class="tlw-hint">${area.esc(
			__(
				"Only the head of infection control, the supervisor and the staff member can see a record; reports show totals without names. There is no field for the staff member's test results or diagnosis."
			)
		)}</p>`;
	},

	kpisHtml(area, kpis) {
		const k = kpis || {};
		const th = k.thresholds || {};
		const limits = [
			th.report_hours
				? __("report within {0} h", [th.report_hours])
				: __("report limit not set"),
			th.prophylaxis_hours
				? __("prophylaxis within {0} h", [th.prophylaxis_hours])
				: __("prophylaxis limit not set"),
		].join(" · ");
		return `${TcKsnkEnv.kpis(area, [
			[k.year_total || 0, __("exposures in {0}", [k.year || ""])],
			[k.late || 0, __("reported or treated late")],
			[k.following || 0, __("being followed up")],
			[
				TcFlowKsnk.percent((k.immunization || {}).rate),
				__("staff with all required vaccines"),
			],
		])}<p class="tlw-hint">${area.esc(__("Time limits in use"))}: ${area.esc(limits)}</p>`;
	},

	// báo cáo theo kỳ mở trong khu; trang khai báo của khoa (Cổng khoa) là surface khác, không đặt ở đây
	links(area) {
		return TcKsnkEnv.actions([area.deskLink(TCK_EXP_REPORT, __("Exposure report by period"))]);
	},

	// R13 và người không quản lý: chỉ số liệu tổng hợp
	summaryHtml(area, st) {
		return `${TcKsnkEnv.head(
			area,
			__("Occupational exposure"),
			__("Totals only; records without names.")
		)}${this.kpisHtml(area, st.data.kpis)}${this.links(area)}`;
	},

	statusDot(area, status) {
		if (status === "New") return area.dot("fail", __("New — awaiting handling"));
		const tone =
			{ "Following Up": "info", Completed: "pass", Cancelled: "neutral" }[status] ||
			"neutral";
		return area.dot(tone, TcKsnkEnv.opt(status, TCK_EXP_CONTEXT));
	},

	pepHtml(area, alerts) {
		if (!alerts || !alerts.length) return "";
		const lines = alerts
			.map((row) =>
				row.kind === "below_min"
					? __("{0} at {1}: {2} left, minimum {3}", [
							row.item,
							row.warehouse,
							row.qty,
							row.level,
					  ])
					: __("{0} batch {1}: {2} days to expiry", [row.item, row.batch, row.days])
			)
			.map((text) => `<p>${area.esc(text)}</p>`)
			.join("");
		return `<div class="tlw-msg" data-tone="warn" role="status"><p class="tlw-msg-title">${area.esc(
			__("Post-exposure prophylaxis drugs")
		)}</p>${lines}${TcKsnkEnv.actions([
			area.deskLink("/app/query-report/Stock Balance", __("View stock")),
		])}</div>`;
	},

	rowHtml(area, row) {
		const line = [
			row.employee_name,
			row.department_name,
			row.occurred_at ? area.day(row.occurred_at) : "",
			row.minutes_to_report === null || row.minutes_to_report === undefined
				? ""
				: __("reported after {0}", [TcKsnkEnv.duration(row.minutes_to_report)]),
		]
			.filter(Boolean)
			.join(" · ");
		const late = row.report_late || row.prophylaxis_late ? area.dot("warn", __("Late")) : "";
		return `<button type="button" class="tck-rowbtn" data-k="open" data-name="${area.esc(
			row.name
		)}"><span class="tck-task-t"><b><span class="tcf-mono">${area.esc(
			row.name
		)}</span> · ${area.esc(
			TcKsnkEnv.opt(row.exposure_type, TCK_EXP_CONTEXT)
		)}</b><small>${area.esc(line)}</small></span>${late}${this.statusDot(
			area,
			row.status
		)}<span aria-hidden="true">›</span></button>`;
	},

	listHtml(area, st) {
		const data = st.data;
		const rows = data.records || [];
		const overdue = (data.immunizations || []).filter((row) => row.state === "Overdue").length;
		const create = TcKsnkEnv.perm(data, TCK_EXP_CONTEXT).create
			? area.deskLink("/app/occupational-exposure/new", __("Record exposure"))
			: "";
		return `${TcKsnkEnv.head(
			area,
			__("Occupational exposure"),
			__("Tap a record to see its handling and follow-up steps."),
			create
		)}${area.msgHtml(st.notice)}${this.kpisHtml(area, data.kpis)}${this.pepHtml(
			area,
			data.pep_alerts
		)}${TcKsnkEnv.h3(area, __("Exposure records"))}${
			rows.length
				? `<div class="tck-rows">${rows
						.map((row) => this.rowHtml(area, row))
						.join("")}</div>`
				: area.emptyHtml(__("No exposure records yet."))
		}<div class="tck-rows"><button type="button" class="tck-rowbtn" data-k="imm"><span class="tck-task-t"><b>${area.esc(
			__("Staff vaccination")
		)}</b><small>${area.esc(__("Vaccines, doses and next due dates"))}</small></span>${
			overdue ? area.dot("fail", __("{0} overdue", [overdue])) : ""
		}<span aria-hidden="true">›</span></button><button type="button" class="tck-rowbtn" data-k="tpl"><span class="tck-task-t"><b>${area.esc(
			__("Follow-up templates")
		)}</b><small>${area.esc(
			__(
				"Steps after an exposure, by exposure type; approved by the head of infection control"
			)
		)}</small></span><span aria-hidden="true">›</span></button></div>${this.m16(
			area
		)}${this.links(area)}`;
	},

	detailHtml(area, st) {
		const back = TcKsnkEnv.back(area, "list", __("Occupational exposure"));
		if (st.dstate === "error") return back + area.errorHtml(st.derror, "detail-retry");
		if (st.dstate !== "ready" || !st.detail) return back + area.loadingHtml();
		const d = st.detail;
		const open = d.status === "New" || d.status === "Following Up";
		const canWrite = open && d.can_write !== false;
		const followups = d.followups || [];
		const names = [
			__("First aid"),
			__("Post-exposure prophylaxis"),
			...followups.map((row) => row.step),
		];
		const done = [
			Boolean(d.first_aid_done),
			Boolean(d.prophylaxis),
			...followups.map((row) => Boolean(row.done_on)),
		];
		const lead = [
			d.employee_name,
			d.department_name || d.department,
			d.minutes_to_report === null || d.minutes_to_report === undefined
				? ""
				: __("reported after {0}", [TcKsnkEnv.duration(d.minutes_to_report)]),
		]
			.filter(Boolean)
			.join(" · ");
		const handled = d.first_aid_done && d.prophylaxis;
		const form = canWrite && (!handled || st.editHandling);
		return `${back}${TcKsnkEnv.head(
			area,
			`${d.name} · ${TcKsnkEnv.opt(d.exposure_type, TCK_EXP_CONTEXT)}`,
			lead,
			this.statusDot(area, d.status) + (d.report_late ? area.dot("warn", __("Late")) : "")
		)}${TcKsnkEnv.steps(area, names, done)}${area.msgHtml(st.notice)}${
			form ? this.handlingHtml(area, st) : this.handledHtml(area, d, canWrite)
		}${TcKsnkEnv.h3(area, __("Follow-up schedule"))}${this.followupsHtml(
			area,
			st,
			d,
			canWrite
		)}${this.infoHtml(area, st, d)}${this.m16(area)}${
			canWrite
				? st.ask === "cancel"
					? TcKsnkEnv.card(area, st, {
							title: __("Cancel record (reported by mistake)"),
							small: __(
								"The record is kept and marked cancelled; the reason is in the audit log."
							),
							asks: [
								{
									key: "cancel",
									action: "cancel",
									name: d.name,
									placeholder: __("Why is this record cancelled?"),
								},
							],
					  })
					: `<button type="button" class="tck-link" data-k="ask" data-key="cancel">${area.esc(
							__("Cancel record (reported by mistake)")
					  )}</button>`
				: ""
		}`;
	},

	handlingHtml(area, st) {
		const form = st.form || {};
		const options = ["Given", "Not Indicated", "Refused"].map((value) => [
			value,
			TcKsnkEnv.opt(value, TCK_EXP_CONTEXT),
		]);
		return `<div class="tck-box"><h3 class="tck-h">${area.esc(
			__("First aid and prophylaxis")
		)}</h3><div class="tlw-row"><label class="tlw-check"><input type="checkbox" data-f="h_fa"${
			form.h_fa ? " checked" : ""
		}> ${area.esc(__("First aid done"))}</label>${area.field(
			__("First aid at"),
			TcKsnkEnv.stampInput(area, "h_fa_at", form.h_fa_at)
		)}</div><div class="tlw-field"><span>${area.esc(__("Prophylaxis"))}</span>${area.seg(
			"h_pep",
			options,
			form.h_pep
		)}</div>${
			form.h_pep === "Given"
				? area.field(
						__("Prophylaxis started at"),
						TcKsnkEnv.stampInput(area, "h_pep_at", form.h_pep_at)
				  )
				: ""
		}<div class="tck-bottom">${
			st.editHandling
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="h-cancel">${area.esc(
						__("Back")
				  )}</button>`
				: ""
		}<span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="handling"${
			st.busy ? " disabled" : ""
		}>${area.esc(
			st.busy ? __("Saving...", null, "KSNK") : __("Record first aid and prophylaxis")
		)}</button></div></div>`;
	},

	handledHtml(area, d, canWrite) {
		const firstAid = d.first_aid_done
			? __("Recorded {0}", [TcKsnkEnv.dayTime(area, d.first_aid_at)])
			: __("Not recorded");
		const pep = `${TcKsnkEnv.opt(d.prophylaxis, TCK_EXP_CONTEXT)}${
			d.prophylaxis_started_at
				? ` · ${TcKsnkEnv.dayTime(area, d.prophylaxis_started_at)}`
				: ""
		}${
			d.minutes_to_prophylaxis === null || d.minutes_to_prophylaxis === undefined
				? ""
				: ` · ${__("after {0}", [TcKsnkEnv.duration(d.minutes_to_prophylaxis)])}`
		}`;
		return `<div class="tck-tasks"><div class="tck-task"><div class="tck-task-t"><b>${area.esc(
			__("First aid")
		)}</b><small>${area.esc(firstAid)}</small></div>${
			d.first_aid_done
				? area.dot("pass", __("Done", null, "KSNK"))
				: area.dot("warn", __("Not recorded"))
		}</div><div class="tck-task"><div class="tck-task-t"><b>${area.esc(
			__("Post-exposure prophylaxis")
		)}</b><small>${area.esc(pep)}</small></div>${
			d.prophylaxis_late ? area.dot("warn", __("Late")) : ""
		}${
			d.prophylaxis ? area.dot("pass", __("Decided")) : area.dot("warn", __("Not recorded"))
		}</div></div>${
			canWrite
				? `<button type="button" class="tck-link" data-k="h-edit">${area.esc(
						__("Edit first aid and prophylaxis")
				  )}</button>`
				: ""
		}`;
	},

	followupsHtml(area, st, d, canWrite) {
		const rows = d.followups || [];
		if (!rows.length) {
			if (d.has_template)
				return `<p class="tlw-hint">${area.esc(
					__(
						"Record first aid and the prophylaxis decision to create the follow-up schedule."
					)
				)}</p>`;
			// người duyệt mẫu (Trưởng khoa KSNK) mở màn duyệt mẫu ngay trong khu; người khác được nhắc đề nghị duyệt
			const canApprove = Boolean((st.data || {}).can_approve);
			return `${area.msgHtml({
				tone: "warn",
				title: __("No follow-up template"),
				reason: canApprove
					? __(
							"No approved follow-up template for this exposure type. Approve one; the schedule of this record is created as soon as it is approved."
					  )
					: __(
							"No approved follow-up template for this exposure type. Ask the head of infection control to approve one."
					  ),
			})}${
				canApprove
					? TcKsnkEnv.actions([
							`<button type="button" class="tcf-btn" data-k="tpl">${area.esc(
								__("Follow-up templates")
							)}</button>`,
					  ])
					: ""
			}`;
		}
		const today = TcKsnkEnv.today();
		const soon = frappe.datetime.add_days(today, 7);
		const form = st.form || {};
		return `<div class="tck-tasks">${rows
			.map((row) => {
				let state;
				if (row.done_on) state = area.dot("pass", __("Done {0}", [area.day(row.done_on)]));
				else if (row.due_date && row.due_date < today)
					state = area.dot("fail", __("Overdue"));
				else if (row.due_date && row.due_date <= soon) state = area.dot("warn", __("Due"));
				else state = area.dot("neutral", __("Not yet due"));
				const control =
					!row.done_on && canWrite
						? `${TcKsnkEnv.dayInput(
								area,
								`done:${row.name}`,
								form[`done:${row.name}`] || TcKsnkEnv.userDay(today),
								__("Date done")
						  )}<button type="button" class="tcf-btn tcf-btn-secondary" data-k="step-done" data-row="${area.esc(
								row.name
						  )}"${st.busy ? " disabled" : ""}>${area.esc(__("Mark done"))}</button>`
						: "";
				return `<div class="tck-task"><div class="tck-task-t"><b>${area.esc(
					row.step
				)}</b><small>${area.esc(
					__("Due {0}", [area.day(row.due_date)])
				)}</small></div>${state}${control}</div>`;
			})
			.join("")}</div><p class="tlw-hint">${area.esc(
			__(
				"Steps come from the approved follow-up template; only the date done is recorded, never a result."
			)
		)}</p>`;
	},

	infoHtml(area, st, d) {
		let source;
		if (d.source_patient_code_masked) {
			source = `<span class="tcf-mono">${area.esc(
				st.revealed || d.source_patient_code_masked
			)}</span>`;
			if (!st.revealed && st.ask !== "reveal")
				source += ` <button type="button" class="tck-link" data-k="ask" data-key="reveal">${area.esc(
					__("View full code")
				)}</button>`;
		} else source = area.esc(TcKsnkEnv.opt(d.source_known, TCK_EXP_CONTEXT));
		const row = (label, value) => `<tr><th>${area.esc(label)}</th><td>${value}</td></tr>`;
		const table = `<table class="tlw-table"><tbody>${row(
			__("Employee"),
			area.esc([d.employee_name, d.occupation].filter(Boolean).join(" · ") || "—")
		)}${row(__("Occurred At"), area.esc(TcKsnkEnv.dayTime(area, d.occurred_at)))}${row(
			__("Reported At"),
			area.esc(
				`${TcKsnkEnv.dayTime(area, d.reported_at)} (${TcKsnkEnv.duration(
					d.minutes_to_report
				)})`
			)
		)}${row(
			__("Reported Via"),
			area.esc(TcKsnkEnv.opt(d.report_channel, TCK_EXP_CONTEXT))
		)}${row(__("Activity"), area.esc(d.activity || "—"))}${row(
			__("Device"),
			area.esc(d.device || "—")
		)}${row(__("Source Patient Code"), source)}</tbody></table>`;
		const reveal =
			st.ask === "reveal"
				? TcKsnkEnv.card(area, st, {
						title: __("View the full source patient code"),
						small: __(
							"The full code is shown here only, not saved; the view is written to the audit log."
						),
						asks: [
							{
								key: "reveal",
								action: "reveal",
								name: d.name,
								placeholder: __("Why do you need the full patient code?"),
							},
						],
				  })
				: "";
		if (st.ask === "reveal" || st.revealed) {
			st.open = st.open || {};
			st.open.info = true;
		}
		return TcKsnkEnv.more(
			area,
			st,
			"info",
			__("Record details: time, activity, source patient"),
			table + reveal
		);
	},

	immDot(area, row) {
		if (row.state === "Overdue") return area.dot("fail", __("Overdue"));
		if (row.state === "Due Soon")
			return area.dot("warn", __("{0} days left", [row.days_left]));
		if (row.state === "Complete") return area.dot("pass", __("All doses"));
		// vaccine chưa có yêu cầu đã duyệt (chưa biết số mũi): không kết luận đủ mũi
		if (row.state === "No Requirement") return area.dot("warn", __("No approved requirement"));
		return area.dot("neutral", __("Scheduled", null, "KSNK"));
	},

	immHtml(area, st) {
		const data = st.data;
		const rows = data.immunizations || [];
		const filter = (st.form || {}).imm_state || "";
		const states = [
			["", __("All", null, "KSNK")],
			["Overdue", __("Overdue")],
			["Due Soon", __("Due soon")],
			["Scheduled", __("Scheduled", null, "KSNK")],
			["No Requirement", __("No approved requirement")],
			["Complete", __("All doses")],
		];
		const chips = states
			.map(([key, label]) => {
				const count = key ? rows.filter((row) => row.state === key).length : rows.length;
				return `<button type="button" class="tck-chip" data-k="seg" data-name="imm_state" data-value="${area.esc(
					key
				)}" aria-pressed="${String(filter === key)}">${area.esc(
					`${label} (${count})`
				)}</button>`;
			})
			.join("");
		const shown = rows.filter((row) => !filter || row.state === filter);
		const perm = TcKsnkEnv.perm(data, "Staff Immunization");
		const rate = ((data.kpis || {}).immunization || {}).rate;
		return `${TcKsnkEnv.back(area, "list", __("Occupational exposure"))}${TcKsnkEnv.head(
			area,
			__("Staff vaccination"),
			__("{0} of staff have all required vaccines.", [TcFlowKsnk.percent(rate)]),
			perm.create
				? area.deskLink("/app/staff-immunization/new", __("Record vaccination"), true)
				: ""
		)}${area.msgHtml(st.notice)}<div class="tck-chips">${chips}</div>${
			shown.length
				? `<div class="tck-rows">${shown
						.map(
							(row) =>
								`<a class="tck-rowbtn" href="/app/staff-immunization/${encodeURIComponent(
									row.name
								)}"><span class="tck-task-t"><b>${area.esc(
									row.employee_name || "—"
								)}</b><small>${area.esc(
									[
										row.vaccine,
										__("dose {0}/{1}", [
											row.dose_no,
											row.doses_required || "—",
										]),
										row.next_due
											? __("next due {0}", [area.day(row.next_due)])
											: "",
									]
										.filter(Boolean)
										.join(" · ")
								)}</small></span>${this.immDot(
									area,
									row
								)}<span aria-hidden="true">›</span></a>`
						)
						.join("")}</div>`
				: area.emptyHtml(
						filter
							? __("No staff member in this group.")
							: __("No vaccinations recorded yet.")
				  )
		}${this.requirementsHtml(area, st)}${TcKsnkEnv.actions([
			area.deskLink("/app/staff-immunization", __("Open the vaccination list")),
		])}`;
	},

	// yêu cầu tiêm chủng (số mũi, khoảng cách, nhóm nguy cơ): chỉ bản đã duyệt được dùng để chấm "Đủ mũi" và tỷ lệ
	requirementsHtml(area, st) {
		const rows = st.data.requirements || [];
		if (!rows.length) return "";
		const canApprove = Boolean(st.data.can_approve);
		const list = rows
			.map((row) => {
				const approved = row.status === "Approved";
				const rule = Number(row.doses_required)
					? __("{0} doses", [row.doses_required])
					: __("number of doses not set");
				return `<div class="tck-task"><div class="tck-task-t"><b>${area.esc(
					row.name
				)}</b><small>${area.esc(rule)}</small></div>${
					approved
						? area.dot("pass", __("Approved"))
						: area.dot("warn", __("Draft — not used yet"))
				}${
					canApprove && !approved
						? `<button type="button" class="tcf-btn" data-k="req-approve" data-name="${area.esc(
								row.name
						  )}"${st.busy ? " disabled" : ""}>${area.esc(
								__("Approve", null, "KSNK")
						  )}</button>`
						: ""
				}${area.deskLink(
					`/app/immunization-requirement/${encodeURIComponent(row.name)}`,
					approved ? __("View") : __("Edit", null, "KSNK")
				)}</div>`;
			})
			.join("");
		return `${TcKsnkEnv.h3(
			area,
			__("Vaccine requirements")
		)}<div class="tck-tasks">${list}</div><p class="tlw-hint">${area.esc(
			__(
				"Only approved requirements count for “all doses” and the coverage rate. Changing an approved requirement returns it to draft."
			)
		)}</p>`;
	},

	// ---- mẫu theo dõi sau phơi nhiễm (FR-M16-04, BRU-OCC-004): bản đang dùng, bản Nháp sửa được, R01 duyệt ----
	async openTemplates(area, st) {
		st.view = "tpl";
		st.notice = null;
		st.tstate = "loading";
		area.animate = true;
		area.refresh();
		const outcome = await area.desk(TCK_EXP.templates, {});
		if (!outcome.ok) {
			st.tstate = "error";
			st.terror = outcome.error;
			return area.refresh();
		}
		st.tstate = "ready";
		st.templates = outcome.data || {};
		area.refresh();
	},

	stepsText(area, steps) {
		return steps && steps.length
			? steps.map((row) => __("{0} (day {1})", [row.step, row.days_after])).join(" · ")
			: __("No step yet");
	},

	// bắt đầu sửa bản Nháp của một loại: chép các bước vào ô của form
	editTemplate(st, type) {
		const row = ((st.templates || {}).types || []).find((item) => item.exposure_type === type);
		const steps = (row && row.draft && row.draft.steps) || [];
		st.form = st.form || {};
		Object.keys(st.form)
			.filter((key) => /^t[sd]:\d+$/.test(key))
			.forEach((key) => delete st.form[key]);
		steps.forEach((step, index) => {
			st.form[`ts:${index}`] = step.step;
			st.form[`td:${index}`] = String(step.days_after);
		});
		st.tplType = type;
		st.tplRows = steps.length;
		st.notice = null;
	},

	tplStepsForm(area, st, draft) {
		const form = st.form || {};
		const rows = [];
		for (let index = 0; index < (st.tplRows || 0); index++)
			rows.push(
				`<div class="tlw-row">${area.field(
					__("Step {0}", [index + 1]),
					area.input(`ts:${index}`, form[`ts:${index}`], 'type="text" maxlength="140"')
				)}${area.field(
					__("Days after exposure"),
					area.input(
						`td:${index}`,
						form[`td:${index}`],
						'type="text" inputmode="numeric" maxlength="4"'
					)
				)}<button type="button" class="tcf-btn tcf-btn-secondary" data-k="tpl-del" data-row="${index}">${area.esc(
					__("Remove", null, "KSNK")
				)}</button></div>`
			);
		return `<div class="tck-box"><h3 class="tck-h">${area.esc(
			__("{0} · version {1} (draft)", [
				TcKsnkEnv.opt(st.tplType, TCK_EXP_CONTEXT),
				draft.version_no,
			])
		)}</h3>${
			rows.join("") || area.emptyHtml(__("No step yet"))
		}<button type="button" class="tck-link" data-k="tpl-add">＋ ${area.esc(
			__("Add step")
		)}</button><p class="tlw-hint">${area.esc(
			__(
				"Each step is a follow-up task due a number of days after the exposure; only the date done is recorded, never a result."
			)
		)}</p><div class="tck-bottom"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="tpl-close">${area.esc(
			__("Back")
		)}</button><span class="tck-sp"></span><button type="button" class="tcf-btn tcf-btn-secondary" data-k="tpl-save" data-name="${area.esc(
			draft.name
		)}"${st.busy ? " disabled" : ""}>${area.esc(
			__("Save draft")
		)}</button><button type="button" class="tcf-btn" data-k="tpl-approve" data-name="${area.esc(
			draft.name
		)}"${st.busy ? " disabled" : ""}>${area.esc(__("Save and approve"))}</button></div></div>`;
	},

	tplHtml(area, st) {
		const back = TcKsnkEnv.back(area, "list", __("Occupational exposure"));
		const head = TcKsnkEnv.head(
			area,
			__("Follow-up templates"),
			__(
				"Steps to follow after an exposure, by exposure type. The hospital's version is approved by the head of infection control; an approved version is not changed — a new version is drafted instead."
			)
		);
		if (st.tstate === "error") return back + head + area.errorHtml(st.terror, "tpl");
		if (st.tstate !== "ready" || !st.templates) return back + head + area.loadingHtml();
		const data = st.templates;
		const canApprove = Boolean(data.can_approve);
		const editing = ((data.types || []).find((row) => row.exposure_type === st.tplType) || {})
			.draft;
		const items = (data.types || [])
			.map((row) => {
				const current = row.approved;
				const draft = row.draft;
				const lines = [
					current
						? __("In use: version {0} — {1}", [
								current.version_no,
								this.stepsText(area, current.steps),
						  ])
						: __("No approved version"),
					draft
						? __("Draft version {0} — {1}", [
								draft.version_no,
								this.stepsText(area, draft.steps),
						  ])
						: "",
					row.waiting
						? __("{0} record(s) waiting for this template to create their schedule", [
								row.waiting,
						  ])
						: "",
				].filter(Boolean);
				const button = !canApprove
					? ""
					: draft
					? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="tpl-edit" data-type="${area.esc(
							row.exposure_type
					  )}">${area.esc(__("Edit draft"))}</button>`
					: `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="tpl-new" data-type="${area.esc(
							row.exposure_type
					  )}"${st.busy ? " disabled" : ""}>${area.esc(__("New version"))}</button>`;
				return `<div class="tck-task"><div class="tck-task-t"><b>${area.esc(
					TcKsnkEnv.opt(row.exposure_type, TCK_EXP_CONTEXT)
				)}</b>${lines.map((line) => `<small>${area.esc(line)}</small>`).join("")}</div>${
					current
						? area.dot("pass", __("Approved"))
						: area.dot("warn", __("Not approved"))
				}${button}</div>`;
			})
			.join("");
		return `${back}${head}${area.msgHtml(st.notice)}${
			editing && canApprove ? this.tplStepsForm(area, st, editing) : ""
		}<div class="tck-tasks">${items}</div>${
			canApprove
				? ""
				: `<p class="tlw-hint">${area.esc(
						__("Only the head of infection control approves follow-up templates.")
				  )}</p>`
		}`;
	},

	// đọc các bước trong form; lỗi → thông báo (kết quả → lý do → hành động), không gửi
	tplSteps(st) {
		const form = st.form || {};
		const steps = [];
		for (let index = 0; index < (st.tplRows || 0); index++) {
			const step = String(form[`ts:${index}`] || "").trim();
			const raw = String(
				form[`td:${index}`] === undefined ? "" : form[`td:${index}`]
			).trim();
			if (!step && !raw) continue;
			const days = Number(raw);
			if (!step || !/^\d+$/.test(raw))
				return {
					error: {
						title: __("Follow-up steps not saved"),
						reason: !step
							? __("Step {0} has no name.", [index + 1])
							: __("Step {0}: days after exposure must be a whole number from 0.", [
									index + 1,
							  ]),
						action: __("Correct the steps, then save again."),
					},
				};
			steps.push({ step, days_after: days });
		}
		return { steps };
	},

	async tplAct(area, action, el, st) {
		if (action === "tpl") return this.openTemplates(area, st);
		if (action === "tpl-close") {
			st.tplType = null;
			st.notice = null;
			return area.refresh();
		}
		if (action === "tpl-edit") {
			this.editTemplate(st, el.dataset.type);
			return area.refresh();
		}
		if (action === "tpl-add" || action === "tpl-del") {
			const form = st.form || {};
			if (action === "tpl-add") {
				form[`ts:${st.tplRows || 0}`] = "";
				form[`td:${st.tplRows || 0}`] = "";
				st.tplRows = (st.tplRows || 0) + 1;
			} else {
				const at = Number(el.dataset.row);
				for (let index = at; index < (st.tplRows || 0) - 1; index++) {
					form[`ts:${index}`] = form[`ts:${index + 1}`];
					form[`td:${index}`] = form[`td:${index + 1}`];
				}
				st.tplRows = Math.max(0, (st.tplRows || 0) - 1);
				delete form[`ts:${st.tplRows}`];
				delete form[`td:${st.tplRows}`];
			}
			st.form = form;
			return area.refresh();
		}
		if (st.busy) return;
		let method;
		let args;
		let done;
		if (action === "tpl-new") {
			[method, args] = [TCK_EXP.newTemplate, { exposure_type: el.dataset.type }];
			done = (name) => __("Draft {0} is ready to edit", [name]);
		} else if (action === "tpl-save" || action === "tpl-approve") {
			const parsed = this.tplSteps(st);
			if (parsed.error) {
				st.notice = parsed.error;
				return area.refresh();
			}
			[method, args] = [
				TCK_EXP.saveTemplate,
				{ name: el.dataset.name, steps: JSON.stringify(parsed.steps) },
			];
			done = (name) => __("Draft {0} saved", [name]);
		} else return;
		st.busy = true;
		st.notice = null;
		area.refresh();
		let outcome = await area.desk(method, args, true);
		if (outcome.ok && action === "tpl-approve")
			outcome = await area.desk(TCK_EXP.approveTemplate, { name: el.dataset.name }, true);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error || {};
			return area.refresh();
		}
		const name = (outcome.data && outcome.data.name) || el.dataset.name;
		const type = action === "tpl-new" ? el.dataset.type : st.tplType;
		await this.openTemplates(area, st);
		if (action === "tpl-approve") {
			st.tplType = null;
			st.notice = {
				tone: "pass",
				title: __("Template {0} approved; waiting records now have their schedule", [
					el.dataset.name,
				]),
			};
		} else {
			this.editTemplate(st, type);
			st.notice = { tone: "pass", title: done(name) };
		}
		area.refresh();
		TcKsnkEnv.quiet(area, st, TCK_EXP.dashboard, {});
	},

	// ghi phơi nhiễm: RPC Desk KHÔNG @idempotent → area.desk(..., true); trả {ok, detail}
	async write(area, st, method, args, done, askKey) {
		if (st.busy) return;
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.desk(method, args, true);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error || {};
			return area.refresh();
		}
		if (outcome.data && outcome.data.detail) this.setDetail(st, outcome.data.detail);
		if (askKey) TcKsnkEnv.clearReason(st, askKey);
		st.notice = { tone: "pass", title: done };
		area.refresh();
		TcKsnkEnv.quiet(area, st, TCK_EXP.dashboard, {});
		area.reloadCounts();
	},

	async act(area, action, el, st) {
		if (TcKsnkEnv.common(area, action, el, st, this)) return;
		if (action === "open") return this.openDetail(area, st, el.dataset.name);
		if (action === "detail-retry") return this.openDetail(area, st, st.selected);
		if (action === "list") {
			Object.assign(st, {
				view: null,
				selected: null,
				detail: null,
				revealed: null,
				ask: null,
				notice: null,
			});
			area.animate = true;
			return area.refresh();
		}
		if (action === "imm") {
			st.view = "imm";
			st.notice = null;
			area.animate = true;
			return area.refresh();
		}
		if (String(action).startsWith("tpl")) return this.tplAct(area, action, el, st);
		if (action === "req-approve") {
			if (st.busy) return;
			st.busy = true;
			st.notice = null;
			area.refresh();
			const outcome = await area.desk(
				TCK_EXP.approveRequirement,
				{ name: el.dataset.name },
				true
			);
			st.busy = false;
			st.notice = outcome.ok
				? {
						tone: "pass",
						title: __("Vaccine requirement {0} approved", [el.dataset.name]),
				  }
				: outcome.error || {};
			area.refresh();
			if (outcome.ok) await TcKsnkEnv.quiet(area, st, TCK_EXP.dashboard, {});
			return;
		}
		const d = st.detail;
		if (!d) return;
		if (action === "h-edit") {
			st.editHandling = true;
			return area.refresh();
		}
		if (action === "h-cancel") {
			this.setDetail(st, d);
			return area.refresh();
		}
		if (action === "handling") {
			const form = st.form || {};
			if (!form.h_fa && !form.h_pep) {
				st.notice = {
					title: __("Nothing to record"),
					reason: __("First aid is not ticked and no prophylaxis decision is chosen."),
					action: __("Tick first aid or choose the prophylaxis decision, then record."),
				};
				return area.refresh();
			}
			// giờ gõ dd/mm/yyyy hh:mm → "YYYY-MM-DD HH:MM:00"; trống thì server lấy giờ hiện tại (sơ cứu)
			const when = (flag, text, label) => {
				if (!flag || !String(text || "").trim()) return "";
				return TcKsnkEnv.isoStamp(text) || { label };
			};
			const faAt = when(form.h_fa, form.h_fa_at, __("First aid at"));
			const pepAt = when(
				form.h_pep === "Given",
				form.h_pep_at,
				__("Prophylaxis started at")
			);
			const bad = [faAt, pepAt].find((value) => value && value.label);
			if (bad) {
				st.notice = TcKsnkEnv.badDate(bad.label);
				return area.refresh();
			}
			return this.write(
				area,
				st,
				TCK_EXP.handling,
				{
					name: d.name,
					first_aid_done: form.h_fa ? 1 : 0,
					first_aid_at: faAt,
					prophylaxis: form.h_pep || "",
					prophylaxis_started_at: pepAt,
				},
				__("First aid and prophylaxis recorded for {0}", [d.name])
			);
		}
		if (action === "step-done") {
			const row = el.dataset.row;
			const typed = (st.form || {})[`done:${row}`];
			const doneOn = typed ? TcKsnkEnv.isoDay(typed) : TcKsnkEnv.today();
			if (!doneOn) {
				st.notice = TcKsnkEnv.badDate(__("Date done"));
				return area.refresh();
			}
			return this.write(
				area,
				st,
				TCK_EXP.step,
				{ name: d.name, row, done_on: doneOn },
				__("Step marked done on {0}", [area.day(doneOn)])
			);
		}
		if (action === "cancel") {
			const reason = TcKsnkEnv.reason(st, "cancel");
			if (!reason)
				return TcKsnkEnv.askMissing(
					area,
					st,
					__("No reason was given for cancelling the record.")
				);
			return this.write(
				area,
				st,
				TCK_EXP.cancel,
				{ name: d.name, reason },
				__("Record {0} cancelled; the reason is in the audit log", [d.name]),
				"cancel"
			);
		}
		if (action === "reveal") {
			const reason = TcKsnkEnv.reason(st, "reveal");
			if (!reason)
				return TcKsnkEnv.askMissing(
					area,
					st,
					__("No reason was given for viewing the full patient code.")
				);
			if (st.busy) return;
			st.busy = true;
			st.notice = null;
			area.refresh();
			const outcome = await area.desk(TCK_EXP.reveal, { name: d.name, reason }, true);
			st.busy = false;
			if (!outcome.ok) {
				st.notice = outcome.error || {};
				return area.refresh();
			}
			// hiện tại chỗ, không lưu: mất khi rời hồ sơ
			st.revealed = (outcome.data && outcome.data.source_patient_code) || "—";
			TcKsnkEnv.clearReason(st, "reveal");
			return area.refresh();
		}
	},
};

// ================= 2. Vệ sinh môi trường (SCR-62): tháng → quyết định NC → số lớn, thanh theo khoa, kết quả xét nghiệm =================
window.TcKsnkPanels["moi-truong"] = {
	load(area, st, keepNotice) {
		st.month = st.month || TcKsnkEnv.thisMonth();
		return TcKsnkEnv.fetch(area, st, TCK_ENV.overview, { month: st.month }, keepNotice);
	},

	monthOptions() {
		const now = new Date();
		const out = [];
		for (let back = 0; back < 12; back++) {
			const key = TcKsnkEnv.thisMonth(new Date(now.getFullYear(), now.getMonth() - back, 1));
			out.push([key, __("Month {0}", [TcFlowKsnk.monthLabel(key)])]);
		}
		return out;
	},

	html(area, st) {
		const gate = TcKsnkEnv.gate(area, st);
		if (gate) return gate;
		const data = st.data;
		const k = data.kpis || {};
		const month = TcFlowKsnk.monthLabel(data.month || st.month);
		const create =
			!data.summary_only && TcKsnkEnv.perm(data, "Environmental Sample").create
				? area.deskLink("/app/environmental-sample/new", __("Record test result"))
				: "";
		const head = TcKsnkEnv.head(
			area,
			__("Environmental hygiene {0}", [month]),
			data.summary_only ? __("Totals only.") : "",
			area.select("month", this.monthOptions(), data.month || st.month) + create
		);
		const kpis = TcKsnkEnv.kpis(area, [
			[
				TcFlowKsnk.percent(TcKsnkEnv.rate(k.high_risk_passed, k.high_risk_total)),
				__("high-risk surfaces passed ({0}/{1})", [
					k.high_risk_passed || 0,
					k.high_risk_total || 0,
				]),
			],
			[
				`${k.samples_failed || 0}/${k.samples_total || 0}`,
				__("environmental samples failed"),
			],
			[k.samples_overdue || 0, __("samples behind plan")],
		]);
		if (data.summary_only) return head + kpis + this.barsHtml(area, data);
		return `${head}${area.msgHtml(st.notice)}${this.pendingHtml(
			area,
			st,
			data
		)}${kpis}${this.barsHtml(area, data)}${this.samplesHtml(
			area,
			st,
			data,
			month
		)}${this.detailsHtml(area, st, data)}${TcKsnkEnv.actions([
			// phiếu giám sát vệ sinh ghi ở mục Ghi phiếu của khu Giám sát tuân thủ (mở trong trang, không tab mới — env C5)
			area.deskLink(
				"/app/tracecore/home?ksnk=compliance&item=ghi-phieu",
				__("Record a cleaning audit")
			),
			area.deskLink(
				"/app/query-report/Environmental Hygiene",
				__("Monthly/quarterly environment report")
			),
		])}`;
	},

	barsHtml(area, data) {
		const rows = ((data.rates || {}).by_department || [])
			.filter((row) => Number(row.total))
			.map((row) => ({ ...row, rate: TcKsnkEnv.rate(row.passed, row.total) }))
			.sort((a, b) => b.rate - a.rate);
		return `${TcKsnkEnv.h3(area, __("Pass rate by department"))}${
			rows.length
				? `<div class="tck-bars">${rows
						.map((row) =>
							TcKsnkEnv.bar(
								area,
								row.label || row.key,
								row.rate,
								`<span class="tlw-hint">${area.esc(
									__("{0}/{1} audits", [row.passed, row.total])
								)}</span>`
							)
						)
						.join("")}</div>`
				: area.emptyHtml(__("No posted cleaning audit linked to a zone this month."))
		}`;
	},

	// mẫu Không đạt chờ quyết định NC: chỉ R01/R11 (can_decide)
	pendingHtml(area, st, data) {
		const rows = data.can_decide ? data.pending_nc || [] : [];
		if (!rows.length) return "";
		return `${TcKsnkEnv.h3(area, __("Failed samples — your decision is needed"))}${rows
			.map((row) => {
				const key = `nc:${row.name}`;
				return TcKsnkEnv.card(area, st, {
					title: [row.name, row.environment_zone_name, __(row.sample_type || "")]
						.filter(Boolean)
						.join(" · "),
					small: [
						__("Result {0} {1} · limit {2}", [
							TcKsnkEnv.num(row.result_value),
							row.unit || "",
							row.limit_applied || "—",
						]),
						__("sampled {0}", [area.day(row.sampled_on)]),
						row.resolved_by
							? __("Resample {0} passed; the zone flag was cleared.", [
									row.resolved_by,
							  ])
							: __("The zone stays flagged until a resample passes."),
					].join(" · "),
					buttons: `<button type="button" class="tcf-btn" data-k="nc-open" data-name="${area.esc(
						row.name
					)}">${area.esc(__("Open NC"))}</button>${TcKsnkEnv.askButton(
						area,
						key,
						__("No NC needed…")
					)}${
						row.resolved_by
							? ""
							: area.deskLink(
									`/app/environmental-sample/new?is_resample_of=${encodeURIComponent(
										row.name
									)}&environment_zone=${encodeURIComponent(
										row.environment_zone || ""
									)}`,
									__("Record resample")
							  )
					}`,
					asks: [
						{
							key,
							action: "nc-dismiss",
							name: row.name,
							placeholder: __("Reason for not opening a non-conformance"),
						},
					],
				});
			})
			.join("")}`;
	},

	samplesHtml(area, st, data, month) {
		const rows = data.samples || [];
		const shown = st.allSamples ? rows : rows.slice(0, 8);
		const list = shown
			.map(
				(row) =>
					`<a class="tck-rowbtn" href="/app/environmental-sample/${encodeURIComponent(
						row.name
					)}"><span class="tck-task-t"><b><span class="tcf-mono">${area.esc(
						row.name
					)}</span> · ${area.esc(
						row.environment_zone_name || row.environment_zone || ""
					)}</b><small>${area.esc(
						[
							__(row.sample_type || ""),
							area.day(row.sampled_on),
							`${TcKsnkEnv.num(row.result_value)} ${row.unit || ""}`.trim(),
							row.limit_applied ? __("limit {0}", [row.limit_applied]) : "",
						]
							.filter(Boolean)
							.join(" · ")
					)}</small></span>${
						row.is_resample_of
							? area.dot("info", __("Resample of {0}", [row.is_resample_of]))
							: ""
					}${TcKsnkEnv.resultDot(area, row.result)}<span aria-hidden="true">›</span></a>`
			)
			.join("");
		return `${TcKsnkEnv.h3(area, __("Test results — month {0}", [month]))}${
			rows.length
				? `<div class="tck-rows">${list}</div>${
						rows.length > shown.length
							? `<button type="button" class="tck-link" data-k="samples-all">${area.esc(
									__("Show {0} more", [rows.length - shown.length])
							  )}</button>`
							: ""
				  }`
				: area.emptyHtml(__("No environmental sample posted this month."))
		}`;
	},

	detailsHtml(area, st, data) {
		const k = data.kpis || {};
		const esc = (value) => area.esc(value);
		const zones = data.zones || [];
		const zoneRows = zones.map((row) => [
			TcKsnkEnv.code(area, "environment-zone", row.zone, row.area_name || row.zone),
			esc(row.department_name || ""),
			esc(row.risk_level || ""),
			esc(
				row.responsible_party === "Outsourced Vendor"
					? row.supplier_name || ""
					: __("Department")
			),
			esc(`${row.done}/${row.required}`),
			(row.short ? area.dot("warn", __("Short")) : area.dot("pass", __("Enough"))) +
				(row.awaiting_resample ? ` ${area.dot("fail", __("Awaiting resample"))}` : ""),
		]);
		const zonesHtml =
			TcKsnkEnv.table(
				area,
				[
					__("Zone"),
					__("Department"),
					__("Risk Level"),
					__("Responsible Party"),
					[__("Audits / minimum"), true],
					__("Status"),
				],
				zoneRows,
				__("No cleaning zone yet.")
			) +
			TcKsnkEnv.actions([
				TcKsnkEnv.perm(data, "Environment Zone").create
					? area.deskLink("/app/environment-zone/new", __("New zone"))
					: "",
				area.deskLink("/app/environment-risk-level", __("Risk levels")),
			]);
		const infraDot = (row) =>
			row.status === "Overdue"
				? area.dot("fail", __("Overdue"))
				: row.status === "Due Soon"
				? area.dot("warn", __("{0} days left", [row.days_left]))
				: area.dot("pass", __("In date"));
		const infra = TcKsnkEnv.table(
			area,
			[__("Item"), __("Location"), __("Last", null, "KSNK"), __("Next Due"), __("Status")],
			(data.infrastructure || []).map((row) => [
				esc(row.title || row.template_code || ""),
				esc(row.area_name || row.zone || ""),
				esc(area.day(row.last_on)),
				esc(area.day(row.next_due)),
				infraDot(row),
			]),
			__("No infrastructure inspection posted yet.")
		);
		const limits =
			(data.limit_drafts
				? area.msgHtml({
						tone: "warn",
						title: __(
							"{0} draft limit(s) — awaiting approval by the head of infection control.",
							[data.limit_drafts]
						),
				  })
				: "") +
			TcKsnkEnv.table(
				area,
				[
					__("Version"),
					__("Title"),
					__("Sample Type"),
					__("Risk Level"),
					__("Limit"),
					__("Effective From"),
				],
				(data.limits || []).map((row) => [
					TcKsnkEnv.code(area, "environmental-limit", row.name),
					esc(row.title || ""),
					esc(__(row.sample_type || "")),
					esc(row.applies_to_risk_level || __("All levels")),
					`<span class="tcf-mono">${esc(row.snapshot || "")}</span>`,
					esc(area.day(row.effective_from)),
				]),
				__("No approved limit yet.")
			) +
			TcKsnkEnv.actions([
				area.deskLink("/app/environmental-limit", __("All limits")),
				TcKsnkEnv.perm(data, "Environmental Limit").create
					? area.deskLink("/app/environmental-limit/new", __("New limit"))
					: "",
			]);
		const planRows = [];
		(data.plans || []).forEach((plan) =>
			(plan.zones || []).forEach((zone) =>
				planRows.push([
					TcKsnkEnv.code(area, "sampling-plan", plan.name, plan.title || plan.name),
					esc(__(plan.sample_type || "")),
					esc(zone.environment_zone_name || zone.environment_zone || ""),
					esc(__(plan.frequency || "")),
					esc(plan.assignee_name || ""),
					esc(area.day(zone.next_due)),
				])
			)
		);
		const plans =
			TcKsnkEnv.table(
				area,
				[
					__("Plan"),
					__("Sample Type"),
					__("Zone"),
					__("Frequency"),
					__("Assignee"),
					__("Next Due"),
				],
				planRows,
				__("No active sampling plan.")
			) +
			TcKsnkEnv.actions([
				TcKsnkEnv.perm(data, "Sampling Plan").create
					? area.deskLink("/app/sampling-plan/new", __("New sampling plan"))
					: "",
			]);
		const overdue = TcKsnkEnv.table(
			area,
			[__("Zone"), __("Plan"), __("Next Due"), __("Status")],
			(data.overdue_samples || []).map((row) => [
				esc(row.area_name || row.zone || ""),
				esc(row.title || ""),
				esc(area.day(row.next_due)),
				area.dot("fail", __("{0} days late", [row.days_late])),
			]),
			__("No sample behind plan.")
		);
		return [
			TcKsnkEnv.more(
				area,
				st,
				"zones",
				__("Cleaning zones: {0} zones, {1} short of audits", [
					zones.length,
					k.zones_short || 0,
				]),
				zonesHtml
			),
			TcKsnkEnv.more(
				area,
				st,
				"infra",
				__("Infrastructure inspections: {0} due within 7 days, {1} overdue", [
					k.infra_due_soon || 0,
					k.infra_overdue || 0,
				]),
				infra
			),
			TcKsnkEnv.more(
				area,
				st,
				"limits",
				__("Environmental limits in effect: {0}", [(data.limits || []).length]),
				limits
			),
			TcKsnkEnv.more(
				area,
				st,
				"plans",
				__("Sampling plans: {0}", [(data.plans || []).length]),
				plans
			),
			TcKsnkEnv.more(
				area,
				st,
				"overdue",
				__("Samples behind plan: {0}", [(data.overdue_samples || []).length]),
				overdue
			),
		].join("");
	},

	field(area, name, el, st) {
		if (name === "month") {
			st.month = el.value;
			st.allSamples = false;
			this.load(area, st);
		}
	},

	async act(area, action, el, st) {
		if (TcKsnkEnv.common(area, action, el, st, this)) return;
		if (action === "samples-all") {
			st.allSamples = true;
			return area.refresh();
		}
		if (action !== "nc-open" && action !== "nc-dismiss") return;
		const sample = el.dataset.name;
		const key = `nc:${sample}`;
		const reason = TcKsnkEnv.reason(st, key);
		if (action === "nc-dismiss" && !reason)
			return TcKsnkEnv.askMissing(
				area,
				st,
				__("No reason was given for not opening a non-conformance.")
			);
		const result =
			action === "nc-open"
				? await TcKsnkEnv.send(area, st, TCK_ENV.openNc, { sample })
				: await TcKsnkEnv.send(area, st, TCK_ENV.dismissNc, { sample, reason });
		if (!result) return;
		TcKsnkEnv.clearReason(st, key);
		st.notice = {
			tone: "pass",
			title:
				action === "nc-open"
					? __("Non-conformance {0} opened for sample {1}", [result.incident, sample])
					: __("No non-conformance for sample {0}; the reason is in the audit log", [
							sample,
					  ]),
		};
		await TcKsnkEnv.quiet(area, st, TCK_ENV.overview, { month: st.month });
		area.reloadCounts();
	},
};

// ================= 3. Nước thải y tế (SCR-67): năm → điểm vượt → lưới điểm × kỳ → ghi đợt theo bước, xuất báo cáo =================
window.TcKsnkPanels["nuoc-thai"] = {
	load(area, st, keepNotice) {
		st.year = st.year || new Date().getFullYear();
		return TcKsnkEnv.fetch(area, st, TCK_WW.overview, { year: st.year }, keepNotice);
	},

	html(area, st) {
		const gate = TcKsnkEnv.gate(area, st);
		if (gate) return gate;
		if (st.view === "record" && st.rec) return this.recordHtml(area, st);
		if (st.view === "export") return this.exportHtml(area, st);
		const data = st.data;
		const k = data.kpis || {};
		const kpis = TcKsnkEnv.kpis(area, [
			[
				TcFlowKsnk.percent(TcKsnkEnv.rate(k.on_time, k.total_periods)),
				__("periods monitored on time ({0}/{1})", [k.on_time || 0, k.total_periods || 0]),
			],
			[k.overdue || 0, __("periods overdue")],
			[k.flagged || 0, __("points exceeded – awaiting re-monitoring")],
			[
				k.days_left_period === null || k.days_left_period === undefined
					? "—"
					: k.days_left_period,
				__("days left in the current period"),
			],
		]);
		const head = TcKsnkEnv.head(
			area,
			__("Medical wastewater {0}", [data.year]),
			// điểm không có dòng trong GPMT hiệu lực vẫn hiện trên lịch (ô "Điểm chưa có trong GPMT") — nói rõ số nào là số nào
			__("{0} of {1} points are monitored periodically under the permit", [
				k.points || 0,
				(data.schedule || []).length,
			]),
			this.yearChips(area, data.year)
		);
		if (data.summary_only)
			return `${head}${kpis}<p class="tlw-hint">${area.esc(
				__(
					"Summary view. Round details and result reports are managed by the infection control department."
				)
			)}</p>`;
		return `${head}${area.msgHtml(st.notice)}${
			st.lastDraft
				? TcKsnkEnv.actions([
						area.deskLink(
							`/app/wastewater-monitoring/${encodeURIComponent(st.lastDraft)}`,
							__("Open draft {0}", [st.lastDraft])
						),
				  ])
				: ""
		}${this.resultHtml(area, st)}${this.flaggedHtml(area, st, data)}${kpis}${TcKsnkEnv.h3(
			area,
			__("Monitoring schedule {0}", [data.year])
		)}${this.gridHtml(area, data)}${this.permitHtml(area, st, data)}${this.latestHtml(
			area,
			st,
			data
		)}${this.labsHtml(area, data)}${this.bottomHtml(area, st, data)}`;
	},

	yearChips(area, current) {
		const now = new Date().getFullYear();
		const years = [now - 3, now - 2, now - 1, now];
		if (!years.includes(Number(current))) years.unshift(Number(current));
		return years
			.map(
				(year) =>
					`<button type="button" class="tck-chip" data-k="year" data-value="${year}" aria-pressed="${String(
						year === Number(current)
					)}">${area.esc(year)}</button>`
			)
			.join("");
	},

	overallDot(area, result) {
		if (result === "Pass") return area.dot("pass", __("Pass", null, "KSNK"));
		if (result === "Fail") return area.dot("fail", __("Fail", null, "KSNK"));
		if (result === "Incomplete") return area.dot("warn", __("Missing parameters"));
		if (result === "Reference Only") return area.dot("neutral", __("Reference only"));
		return "";
	},

	overallLabel(result) {
		return (
			{
				Pass: __("Pass", null, "KSNK"),
				Fail: __("Fail", null, "KSNK"),
				Incomplete: __("Missing parameters"),
				"Reference Only": __("Reference only"),
			}[result] || ""
		);
	},

	ncButtons(area, monitoring) {
		return `<button type="button" class="tcf-btn" data-k="nc-open" data-name="${area.esc(
			monitoring
		)}">${area.esc(__("Open NC"))}</button>${TcKsnkEnv.askButton(
			area,
			`nc:${monitoring}`,
			__("No NC needed…")
		)}`;
	},

	ncAsk(monitoring) {
		return {
			key: `nc:${monitoring}`,
			action: "nc-dismiss",
			name: monitoring,
			placeholder: __("Reason for not opening a non-conformance"),
		};
	},

	// đợt vừa ghi sổ Không đạt: thẻ quyết định NC (R01) hoặc báo đã gửi đề xuất
	resultHtml(area, st) {
		const result = st.result;
		if (!result) return "";
		const close = `<button type="button" class="tck-link" data-k="result-close">${area.esc(
			__("Close")
		)}</button>`;
		return TcKsnkEnv.card(area, st, {
			title: __("Round {0} failed", [result.name]),
			small: __(
				"Exceeded: {0}. The point is flagged as exceeded – awaiting re-monitoring; the head of infection control, the infection control supervisors and the responsible person were notified.",
				[(result.failed || []).join(", ") || "—"]
			),
			extra: result.can_decide
				? ""
				: `<p class="tlw-hint">${area.esc(
						__(
							"Opening a non-conformance is decided by the head of infection control; the suggestion was sent to them."
						)
				  )}</p>`,
			buttons: (result.can_decide ? this.ncButtons(area, result.name) : "") + close,
			asks: result.can_decide ? [this.ncAsk(result.name)] : [],
		});
	},

	flaggedHtml(area, st, data) {
		const rows = (data.flagged || []).filter(
			(row) => !(st.result && st.result.name === row.monitoring)
		);
		if (!rows.length) return "";
		return `${TcKsnkEnv.h3(area, __("Points exceeded – awaiting re-monitoring"))}${rows
			.map((row) => {
				const decide = data.can_decide && row.nc_status === "Suggested";
				return TcKsnkEnv.card(area, st, {
					title: [row.point, row.point_name].filter(Boolean).join(" · "),
					small: [
						__("Round {0} sampled {1}", [row.monitoring, area.day(row.sampled_on)]),
						__("exceeded: {0}", [(row.failed || []).join(", ") || "—"]),
						row.nc_name
							? __("Non-conformance {0} is open.", [row.nc_name])
							: decide
							? __("A non-conformance is suggested.")
							: "",
					]
						.filter(Boolean)
						.join(" · "),
					buttons: `${decide ? this.ncButtons(area, row.monitoring) : ""}${
						data.can_record
							? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="rec-start" data-point="${area.esc(
									row.point
							  )}" data-remonitor="${area.esc(row.monitoring)}">${area.esc(
									__("Record re-monitoring")
							  )}</button>`
							: ""
					}`,
					asks: decide ? [this.ncAsk(row.monitoring)] : [],
				});
			})
			.join("")}`;
	},

	cellHtml(area, cell) {
		const [tone, label] = TCK_WW_CELL[cell.status] || TCK_WW_CELL.none;
		let text = __(label, null, TCK_WW_CELL_CONTEXT);
		if (cell.status === "due" && cell.days_left !== null && cell.days_left !== undefined)
			text = __("{0} days left", [cell.days_left]);
		return area.dot(tone, cell.label ? `${cell.label}: ${text}` : text);
	},

	gridHtml(area, data) {
		const rows = data.schedule || [];
		if (!rows.length) return area.emptyHtml(__("No monitoring point yet."));
		// mỗi điểm một dòng: tên điểm, rồi các ô kỳ trong khối xuống dòng (màn hẹp không chồng chữ — báo cáo env D4)
		return `<div class="tck-tasks">${rows
			.map(
				(row) =>
					`<div class="tck-task"><span class="tck-task-t"><b><span class="tcf-mono">${area.esc(
						row.point
					)}</span> ${area.esc(row.point_name || "")}</b><small>${area.esc(
						[
							row.point_type ? __(row.point_type, null, "Wastewater Point") : "",
							row.responsible_name,
							row.auto_only
								? __("Automatic")
								: row.frequency
								? __("Every {0} months", [row.frequency])
								: "",
						]
							.filter(Boolean)
							.join(" · ")
					)}</small>${
						row.awaiting_remonitor
							? area.dot("fail", __("Exceeded – awaiting re-monitoring"))
							: ""
					}<span class="tck-chips">${(row.periods || [])
						.map((cell) => this.cellHtml(area, cell))
						.join("")}</span></span></div>`
			)
			.join("")}</div><p class="tlw-hint">${area.esc(
			__("Each cell is one monitoring period; the status always has text, not only colour.")
		)}</p>`;
	},

	permitHtml(area, st, data) {
		const permits = data.permits || [];
		const rows = permits
			.map((permit) => {
				const state = permit.expiring
					? area.dot(
							permit.days_to_expiry < 0 ? "fail" : "warn",
							permit.days_to_expiry < 0
								? __("Expired")
								: __("{0} days left", [permit.days_to_expiry])
					  )
					: area.dot("pass", __("In effect"));
				return `<div class="tck-task"><div class="tck-task-t"><b><span class="tcf-mono">${area.esc(
					permit.permit_no || permit.permit_code || permit.name
				)}</span> · V${area.esc(permit.version_no || 1)}</b><small>${area.esc(
					[
						[permit.standard, permit.standard_column].filter(Boolean).join(" · "),
						__("valid until {0}", [area.day(permit.valid_until)]),
						permit.previous ? __("Previous version: {0}", [permit.previous]) : "",
					]
						.filter(Boolean)
						.join(" · ")
				)}</small></div>${state}${area.deskLink(
					`/app/wastewater-permit/${encodeURIComponent(permit.name)}`,
					__("Open")
				)}</div>`;
			})
			.join("");
		let update = "";
		// "Cập nhật GPMT" tạo bản Nháp V(n+1): hỏi lại trước khi tạo để không để lại nháp thừa (báo cáo env D8)
		if (data.can_permit && permits.length && st.ask === "permit")
			update = TcKsnkEnv.card(area, st, {
				title: __("Create a new permit version?"),
				small: __(
					"A draft of the next version is created from the current one (or the existing draft is opened). The current version stays in effect until the draft is posted."
				),
				buttons: "",
				extra: `<div class="tck-bottom"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="ask-back">${area.esc(
					__("Back")
				)}</button><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="permit"${
					st.busy ? " disabled" : ""
				}>${area.esc(__("Create the draft"))}</button></div>`,
			});
		else if (data.can_permit)
			update = permits.length
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="ask" data-key="permit"${
						st.busy ? " disabled" : ""
				  }>${area.esc(__("Update permit"))}</button>`
				: area.deskLink("/app/wastewater-permit/new", __("Declare the permit"));
		return `${TcKsnkEnv.h3(area, __("Environmental permit in effect today"))}${
			rows
				? `<div class="tck-tasks">${rows}</div>`
				: area.emptyHtml(
						__(
							"No approved environmental permit yet. Monitoring schedule and limits come from the hospital's environmental permit."
						)
				  )
		}${
			data.drafts
				? `<p class="tlw-hint">${area.esc(
						__(
							"{0} draft permit version(s) — awaiting approval by the head of infection control.",
							[data.drafts]
						)
				  )}</p>`
				: ""
		}${TcKsnkEnv.actions([
			update,
			st.permitDraft
				? area.deskLink(
						`/app/wastewater-permit/${encodeURIComponent(st.permitDraft)}`,
						__("Open draft {0}", [st.permitDraft]),
						true
				  )
				: "",
		])}`;
	},

	valueCell(area, row, inlet) {
		if (!row) return "—";
		// A-176: 0 đã nhập (value_entered) là kết quả, hiện "0"; chỉ ô trống là Thiếu
		const value = row.below_detection
			? __("Not detected")
			: row.value_entered || Number(row.value)
			? TcKsnkEnv.num(row.value || 0)
			: "";
		if (!value) return area.esc(inlet ? "—" : __("Missing"));
		if (!inlet && row.result === "Fail")
			return `${area.esc(value)} ${area.dot("fail", __("Exceeded"))}`;
		return area.esc(value);
	},

	latestHtml(area, st, data) {
		const rounds = data.latest || [];
		const title = TcKsnkEnv.h3(area, __("Latest round by point"));
		if (!rounds.length) return title + area.emptyHtml(__("No monitoring round posted yet."));
		const pointOf = (round) => round.wastewater_point || round.point || "";
		const list = rounds
			.map((round) => {
				const buttons = [];
				if (round.overall_result === "Fail" && data.can_record)
					buttons.push(
						`<button type="button" class="tcf-btn tcf-btn-secondary" data-k="rec-start" data-point="${area.esc(
							pointOf(round)
						)}" data-remonitor="${area.esc(round.name)}">${area.esc(
							__("Record re-monitoring")
						)}</button>`
					);
				if (
					round.overall_result === "Incomplete" &&
					(round.missing || []).length &&
					data.can_record
				)
					buttons.push(
						`<button type="button" class="tcf-btn tcf-btn-secondary" data-k="rec-start" data-point="${area.esc(
							pointOf(round)
						)}">${area.esc(__("Supplement {0}", [round.missing.join(", ")]))}</button>`
					);
				return `<div class="tck-task"><div class="tck-task-t"><b>${area.esc(
					[pointOf(round), round.point_name].filter(Boolean).join(" · ")
				)}</b><small>${area.esc(
					[
						area.day(round.sampled_on),
						round.period_label,
						round.supplier_name,
						round.report_no,
						round.nc_name ? __("NC {0}", [round.nc_name]) : "",
					]
						.filter(Boolean)
						.join(" · ")
				)}</small></div>${this.overallDot(area, round.overall_result)}${buttons.join(
					""
				)}${area.deskLink(
					`/app/wastewater-monitoring/${encodeURIComponent(round.name)}`,
					__("Open")
				)}</div>`;
			})
			.join("");
		const params = [];
		rounds.forEach((round) =>
			(round.results || []).forEach((row) => {
				if (!params.some((item) => item.parameter === row.parameter)) params.push(row);
			})
		);
		const table = TcKsnkEnv.table(
			area,
			[
				__("Parameter"),
				__("Unit"),
				__("Limit"),
				...rounds.map((round) => [
					`${pointOf(round)} ${area.day(round.sampled_on)}`,
					true,
				]),
			],
			params.map((param) => [
				area.esc(param.parameter),
				area.esc(param.unit || ""),
				area.esc(param.limit_text || "—"),
				...rounds.map((round) =>
					this.valueCell(
						area,
						(round.results || []).find((row) => row.parameter === param.parameter),
						round.point_type === "Inlet"
					)
				),
			]),
			__("No monitoring round posted yet.")
		);
		return `${title}<div class="tck-tasks">${list}</div>${TcKsnkEnv.more(
			area,
			st,
			"values",
			__("Values by parameter of the latest rounds"),
			`${table}<p class="tlw-hint">${area.esc(
				__(
					"Not detected passes against an upper limit. Inlet values are for reference only. Each round keeps a snapshot of the permit limits in effect on its sampling date."
				)
			)}</p>`
		)}`;
	},

	labsHtml(area, data) {
		const rows = (data.labs || []).filter((lab) => lab.expired || lab.expiring);
		if (!rows.length) return "";
		return `${TcKsnkEnv.h3(area, __("Monitoring laboratories"))}<div class="tck-tasks">${rows
			.map(
				(lab) =>
					`<div class="tck-task"><div class="tck-task-t"><b>${area.esc(
						lab.supplier_name || lab.supplier
					)}</b><small>${area.esc(
						[
							lab.vimcerts_no ? `VIMCERTS ${lab.vimcerts_no}` : "",
							__("valid until {0}", [area.day(lab.valid_until)]),
						]
							.filter(Boolean)
							.join(" · ")
					)}</small></div>${
						lab.expired
							? area.dot("fail", __("Expired"))
							: area.dot("warn", __("Expires soon"))
					}</div>`
			)
			.join("")}</div><p class="tlw-hint">${area.esc(
			__("An expired laboratory cannot be chosen for samples taken after its expiry date.")
		)}</p>`;
	},

	bottomHtml(area, st, data) {
		const canRecord = data.can_record && (data.points || []).length > 0;
		let hint = "";
		if (!data.can_record) hint = __("This role can only view.");
		else if (!canRecord) hint = __("No approved permit yet — declare the permit first.");
		return `<div class="tck-bottom"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="export-open">${area.esc(
			__("Export report")
		)}</button><span class="tck-sp"></span>${
			hint ? `<span class="tlw-hint">${area.esc(hint)}</span>` : ""
		}<button type="button" class="tcf-btn" data-k="rec-start"${
			canRecord ? "" : " disabled"
		}>＋ ${area.esc(__("Record monitoring round"))}</button></div>`;
	},

	// ---- Ghi đợt quan trắc theo bước: điểm + ngày → thông số → phòng thí nghiệm, số phiếu, file ----
	recordHtml(area, st) {
		const rec = st.rec;
		const names = [__("Point and date"), __("Enter parameters"), __("Laboratory and report")];
		const head = `${TcKsnkEnv.back(
			area,
			"rec-close",
			__("Medical wastewater")
		)}<h2 class="tck-h2">${area.esc(
			rec.remonitor
				? __("Record re-monitoring round")
				: __("Record wastewater monitoring round")
		)}</h2>${
			rec.remonitor
				? `<p class="tck-lead">${area.esc(
						__("Re-monitoring of failed round {0}.", [rec.remonitor])
				  )}</p>`
				: ""
		}${TcKsnkEnv.stepsAt(area, names, rec.step)}${area.msgHtml(st.notice)}`;
		if (rec.step === 1) return head + this.recPointHtml(area, st);
		if (rec.step === 2) return head + this.recValuesHtml(area, st);
		return head + this.recLabHtml(area, st);
	},

	recPointHtml(area, st) {
		const rec = st.rec;
		const data = st.data;
		const form = st.form || {};
		const today = data.today || TcKsnkEnv.today();
		const chips = (data.points || [])
			.map(
				(point) =>
					`<button type="button" class="tck-chip" data-k="rec-point" data-point="${area.esc(
						point.point
					)}" aria-pressed="${String(point.point === rec.point)}">${area.esc(
						`${point.point} · ${point.point_name || ""}`
					)}</button>`
			)
			.join("");
		return `<div class="tck-box"><div class="tlw-field"><span>${area.esc(
			__("Monitoring point")
		)}</span><div class="tck-chips">${chips}</div></div>${area.field(
			__("Sampling date"),
			TcKsnkEnv.dayInput(area, "rec_date", form.rec_date || TcKsnkEnv.userDay(today))
		)}<p class="tlw-hint">${area.esc(
			__(
				"Parameters and limits load from the permit in effect on the sampling date. Each result keeps a snapshot of the limit."
			)
		)}</p></div><div class="tck-bottom"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="rec-close">${area.esc(
			__("Cancel", null, "KSNK")
		)}</button><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="rec-params"${
			st.busy ? " disabled" : ""
		}>${area.esc(st.busy ? __("Loading...") : __("Next", null, "KSNK"))} ›</button></div>`;
	},

	verdict(st, index) {
		const form = st.form || {};
		const limit = ((st.rec.params || {}).results || [])[index] || {};
		return this.judge(limit, form[`v:${index}`], form[`k:${index}`]);
	},

	// chấm tạm theo luật server (BRU-ENV-005): không phát hiện → Vượt nếu có ngưỡng dưới; trống → chưa nhập;
	// chỉ cần phát hiện → Vượt nếu > 0; còn lại Vượt khi > ngưỡng trên hoặc < ngưỡng dưới.
	// Ô gõ sai báo tại chỗ, không bỏ qua: chữ → "invalid", số âm → "negative". 0 là kết quả hợp lệ (A-176).
	judge(limit, raw, kph) {
		const low = Number(limit.min_value) || 0;
		const high = Number(limit.max_value) || 0;
		if (kph) return low ? "fail" : "pass";
		if (!String(raw === null || raw === undefined ? "" : raw).trim()) return "none";
		const value = TcKsnkEnv.parse(raw);
		if (!Number.isFinite(value)) return "invalid";
		if (value < 0) return "negative";
		if (limit.detect_only) return value > 0 ? "fail" : "pass";
		if (high && value > high) return "fail";
		if (low && value < low) return "fail";
		return "pass";
	},

	verdictHtml(area, verdict) {
		if (verdict === "fail") return area.dot("fail", __("Fail", null, "KSNK"));
		if (verdict === "pass") return area.dot("pass", __("Pass", null, "KSNK"));
		if (verdict === "negative") return area.dot("fail", __("Value cannot be negative"));
		if (verdict === "invalid") return area.dot("fail", __("Not a number"));
		return area.dot("neutral", __("Not entered"));
	},

	counts(st) {
		const counts = { pass: 0, fail: 0, missing: 0, bad: 0 };
		((st.rec.params || {}).results || []).forEach((_row, index) => {
			const verdict = this.verdict(st, index);
			if (verdict === "fail") counts.fail += 1;
			else if (verdict === "pass") counts.pass += 1;
			else if (verdict === "none") counts.missing += 1;
			else counts.bad += 1;
		});
		return counts;
	},

	// thông số gõ sai: chặn sang bước sau / lưu, nói rõ thông số nào
	badValues(st) {
		const results = (st.rec.params || {}).results || [];
		const bad = results.filter((_row, index) =>
			["negative", "invalid"].includes(this.verdict(st, index))
		);
		if (!bad.length) return null;
		return {
			title: __("Some values cannot be used"),
			reason: __("Check the values of: {0}.", [bad.map((row) => row.parameter).join(", ")]),
			action: __(
				"Type a number of 0 or more with a decimal comma; for a not-detected result, tick Not detected."
			),
		};
	},

	summaryHtml(area, st) {
		const counts = this.counts(st);
		const note = counts.bad
			? __("Correct the values marked in the Result column.")
			: counts.fail
			? __(
					"The round will fail: the point is flagged, people are notified and a non-conformance is suggested."
			  )
			: counts.missing
			? __(
					"Not all parameters entered: the round has missing parameters and the period does not count as monitored."
			  )
			: __("The round passes.");
		return `${area.dot("pass", __("{0} parameters passed", [counts.pass]))} ${area.dot(
			"fail",
			__("{0} parameters exceeded", [counts.fail])
		)} ${area.dot("warn", __("{0} parameters not entered", [counts.missing]))} ${area.esc(
			note
		)}`;
	},

	recValuesHtml(area, st) {
		const params = st.rec.params || {};
		const form = st.form || {};
		const rows = (params.results || []).map((row, index) => {
			const kph = Boolean(form[`k:${index}`]);
			return [
				area.esc(row.parameter),
				area.esc(row.unit || ""),
				area.esc(row.limit_text || "—"),
				area.input(
					`v:${index}`,
					kph ? "" : form[`v:${index}`],
					`type="text" inputmode="decimal" aria-label="${area.esc(
						__("Value of {0}", [row.parameter])
					)}"${kph ? " disabled" : ""}`
				),
				`<label class="tlw-check"><input type="checkbox" data-f="k:${index}"${
					kph ? " checked" : ""
				}> ${area.esc(__("Not detected"))}</label>`,
				`<span data-ww-res="${index}">${this.verdictHtml(
					area,
					this.verdict(st, index)
				)}</span>`,
			];
		});
		return `<p class="tck-lead">${area.esc(
			[
				__("Applies {0} · {1}", [params.permit, params.standard || ""]),
				params.period_label ? __("period {0}", [params.period_label]) : "",
				st.rec.point,
				area.day(st.rec.date),
			]
				.filter(Boolean)
				.join(" · ")
		)}</p>${TcKsnkEnv.table(
			area,
			[
				__("Parameter"),
				__("Unit"),
				__("Limit"),
				__("Value"),
				__("Not detected"),
				__("Result"),
			],
			rows,
			__("The permit has no periodic parameter for this point.")
		)}<p class="tlw-hint" data-ww-sum>${this.summaryHtml(
			area,
			st
		)}</p><p class="tlw-hint">${area.esc(
			__("Type values with a decimal comma, for example 12,5.")
		)}</p><div class="tck-bottom"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="rec-step" data-step="1">‹ ${area.esc(
			__("Back")
		)}</button><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="rec-step" data-step="3">${area.esc(
			__("Next", null, "KSNK")
		)} ›</button></div>`;
	},

	recLabHtml(area, st) {
		const rec = st.rec;
		const form = st.form || {};
		const options = (st.data.labs || [])
			.map((lab) => {
				const expired = lab.valid_until && String(lab.valid_until) < String(rec.date);
				return `<option value="${area.esc(lab.supplier)}"${expired ? " disabled" : ""}${
					lab.supplier === form.rec_lab ? " selected" : ""
				}>${area.esc(
					`${lab.supplier_name || lab.supplier} · ${lab.vimcerts_no || ""} · ${__(
						"until {0}",
						[area.day(lab.valid_until)]
					)}${expired ? ` (${__("expired")})` : ""}`
				)}</option>`;
			})
			.join("");
		const file = `<input class="tcf-input" type="file" data-k-file="ww" accept=".pdf,image/*">${
			rec.file_name ? `<small class="tcf-mono">${area.esc(rec.file_name)}</small>` : ""
		}${
			rec.uploading
				? `<p class="tlw-hint">${area.esc(__("Uploading the file..."))}</p>`
				: rec.file_url
				? area.dot("pass", __("File attached"))
				: ""
		}`;
		return `<div class="tck-box"><div class="tlw-row">${area.field(
			__("Monitoring unit (VIMCERTS)"),
			`<select class="tcf-select" data-f="rec_lab"><option value="">${area.esc(
				__("Choose")
			)}</option>${options}</select>`
		)}${area.field(
			__("Result report no"),
			area.input(
				"rec_report",
				form.rec_report,
				`type="text" placeholder="${area.esc(__("e.g. 2611/KQ-QTMT"))}"`
			)
		)}</div>${area.field(
			__("Result report file (PDF or image)"),
			file,
			true
		)}<p class="tlw-hint">${area.esc(
			__("Required to post; a draft can be saved without it.")
		)}</p><p class="tlw-hint">${this.summaryHtml(
			area,
			st
		)}</p></div><div class="tck-bottom"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="rec-step" data-step="2">‹ ${area.esc(
			__("Back")
		)}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="rec-save" data-submit="0"${
			st.busy || rec.uploading ? " disabled" : ""
		}>${area.esc(
			__("Save draft")
		)}</button><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="rec-save" data-submit="1"${
			st.busy || rec.uploading ? " disabled" : ""
		}>${area.esc(st.busy ? __("Saving...", null, "KSNK") : __("Post round"))}</button></div>`;
	},

	exportHtml(area, st) {
		const data = st.data;
		const year = data.year;
		const form = st.form || {};
		const scope = form.ex_scope || String(year);
		const point = form.ex_point || "";
		const fmt = form.ex_fmt || "xlsx";
		const chip = (name, value, label, current) =>
			`<button type="button" class="tck-chip" data-k="seg" data-name="${name}" data-value="${area.esc(
				value
			)}" aria-pressed="${String(value === current)}">${area.esc(label)}</button>`;
		const scopes = [[String(year), __("Year {0}", [year])]].concat(
			[1, 2, 3, 4].map((q) => [`${year}-Q${q}`, __("Quarter {0}/{1}", [q, year])])
		);
		return `${TcKsnkEnv.back(
			area,
			"export-close",
			__("Medical wastewater")
		)}<h2 class="tck-h2">${area.esc(
			__("Export wastewater report")
		)}</h2><p class="tck-lead">${area.esc(
			__(
				"Point × parameter × round with limits and number of exceedances — an annex for the yearly environmental protection report. TraceCore only exports the data; it does not submit it."
			)
		)}</p><div class="tck-box"><div class="tlw-field"><span>${area.esc(
			__("Scope")
		)}</span><div class="tck-chips">${scopes
			.map(([key, label]) => chip("ex_scope", key, label, scope))
			.join("")}</div></div><div class="tlw-field"><span>${area.esc(
			__("Point")
		)}</span><div class="tck-chips">${chip("ex_point", "", __("All points"), point)}${(
			data.points || []
		)
			.map((row) => chip("ex_point", row.point, row.point, point))
			.join("")}</div></div><div class="tlw-field"><span>${area.esc(
			__("Format", null, "KSNK")
		)}</span><div class="tck-chips">${chip("ex_fmt", "xlsx", __("Excel (.xlsx)"), fmt)}${chip(
			"ex_fmt",
			"pdf",
			__("PDF"),
			fmt
		)}</div></div></div><div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="export">${area.esc(
			__("Export")
		)}</button></div>`;
	},

	field(area, name, el, st) {
		if (!/^[vk]:\d+$/.test(name) || !st.rec) return;
		// cập nhật tại chỗ, không vẽ lại cả màn (giữ con trỏ ở ô đang gõ)
		const index = name.slice(2);
		if (name[0] === "k") {
			const input = area.body.querySelector(`[data-f="v:${index}"]`);
			if (input) {
				input.disabled = el.checked;
				if (el.checked) {
					input.value = "";
					st.form[`v:${index}`] = "";
				}
			}
		}
		const cell = area.body.querySelector(`[data-ww-res="${index}"]`);
		if (cell) cell.innerHTML = this.verdictHtml(area, this.verdict(st, Number(index)));
		const sum = area.body.querySelector("[data-ww-sum]");
		if (sum) sum.innerHTML = this.summaryHtml(area, st);
	},

	startRecord(st, point, remonitor) {
		st.form = st.form || {};
		Object.keys(st.form)
			.filter((key) => /^[vk]:\d+$/.test(key) || key.startsWith("rec_"))
			.forEach((key) => delete st.form[key]);
		st.rec = { step: 1, point: point || "", remonitor: remonitor || "" };
		st.view = "record";
		st.notice = null;
		st.pending = null;
	},

	async act(area, action, el, st) {
		if (TcKsnkEnv.common(area, action, el, st, this)) return;
		const data = st.data || {};
		if (action === "year") {
			st.year = Number(el.dataset.value);
			st.result = null;
			st.lastDraft = null;
			return this.load(area, st);
		}
		if (action === "result-close") {
			st.result = null;
			return area.refresh();
		}
		if (action === "export-open" || action === "export-close") {
			st.view = action === "export-open" ? "export" : null;
			st.notice = null;
			area.animate = true;
			return area.refresh();
		}
		if (action === "export") {
			const form = st.form || {};
			const query = new URLSearchParams({
				scope: form.ex_scope || String(data.year),
				point: form.ex_point || "",
				fmt: form.ex_fmt || "xlsx",
			});
			window.open(`${TCK_WW.exportUrl}?${query.toString()}`, "_blank");
			return;
		}
		if (action === "rec-start") {
			this.startRecord(st, el.dataset.point, el.dataset.remonitor);
			area.animate = true;
			return area.refresh();
		}
		if (action === "rec-close") {
			st.view = null;
			st.rec = null;
			st.notice = null;
			area.animate = true;
			return area.refresh();
		}
		if (action === "rec-point") {
			st.rec.point = el.dataset.point;
			st.notice = null;
			return area.refresh();
		}
		if (action === "rec-params") return this.loadParameters(area, st);
		if (action === "rec-step") {
			const next = Number(el.dataset.step) || 1;
			const bad = next > st.rec.step ? this.badValues(st) : null;
			if (bad) {
				st.notice = bad;
				return area.refresh();
			}
			st.rec.step = next;
			st.notice = null;
			area.animate = true;
			return area.refresh();
		}
		if (action === "rec-save") return this.save(area, st, el.dataset.submit === "1");
		if (action === "permit") return this.newPermit(area, st);
		if (action === "nc-open" || action === "nc-dismiss") {
			const monitoring = el.dataset.name;
			const key = `nc:${monitoring}`;
			const reason = TcKsnkEnv.reason(st, key);
			if (action === "nc-dismiss" && !reason)
				return TcKsnkEnv.askMissing(
					area,
					st,
					__("No reason was given for not opening a non-conformance.")
				);
			const result =
				action === "nc-open"
					? await TcKsnkEnv.send(area, st, TCK_WW.openNc, { monitoring })
					: await TcKsnkEnv.send(area, st, TCK_WW.dismissNc, { monitoring, reason });
			if (!result) return;
			TcKsnkEnv.clearReason(st, key);
			if (st.result && st.result.name === monitoring) st.result = null;
			st.notice = {
				tone: "pass",
				title:
					action === "nc-open"
						? __("Non-conformance {0} opened for round {1}", [
								result.incident,
								monitoring,
						  ])
						: __("No non-conformance for round {0}; the reason is in the audit log", [
								monitoring,
						  ]),
			};
			await TcKsnkEnv.quiet(area, st, TCK_WW.overview, { year: st.year });
			area.reloadCounts();
		}
	},

	async loadParameters(area, st) {
		const rec = st.rec;
		const form = st.form || {};
		const today = String(st.data.today || TcKsnkEnv.today()).slice(0, 10);
		if (st.busy) return;
		if (!rec.point) {
			st.notice = {
				title: __("Choose the monitoring point"),
				reason: __("No monitoring point is chosen."),
				action: __("Tap a point, then Next."),
			};
			return area.refresh();
		}
		const sampled = form.rec_date ? TcKsnkEnv.isoDay(form.rec_date) : today;
		if (!sampled || sampled > today) {
			st.notice = sampled
				? {
						title: __("Sampling date in the future"),
						reason: __("Sampling date {0} is after today.", [form.rec_date]),
						action: __("Enter the day the sample was taken."),
				  }
				: TcKsnkEnv.badDate(__("Sampling date"));
			return area.refresh();
		}
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.desk(TCK_WW.parameters, {
			point: rec.point,
			sampled_on: sampled,
		});
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error || {};
			return area.refresh();
		}
		const params = outcome.data || {};
		if (!params.permit) {
			st.notice = {
				title: __("No permit in effect"),
				reason: __(
					"No approved environmental permit covers this point on the sampling date."
				),
				action: __(
					"Ask the head of infection control to approve the permit for this point."
				),
			};
			return area.refresh();
		}
		// thông số đổi theo điểm/ngày: xóa giá trị cũ; không tick sẵn "Không phát hiện" — ô chưa nhập là "Chưa nhập"
		// (tick sẵn làm đợt chưa ai nhập vẫn chấm Đạt — báo cáo env D1)
		st.form = st.form || {};
		Object.keys(st.form)
			.filter((key) => /^[vk]:\d+$/.test(key))
			.forEach((key) => delete st.form[key]);
		Object.assign(rec, { params, date: sampled, step: 2 });
		area.animate = true;
		area.refresh();
	},

	async save(area, st, submit) {
		const rec = st.rec;
		const form = st.form || {};
		const report = String(form.rec_report || "").trim();
		const bad = this.badValues(st);
		if (bad) {
			st.notice = bad;
			rec.step = 2;
			return area.refresh();
		}
		if (submit && (!form.rec_lab || !report)) {
			st.notice = {
				title: __("Laboratory and report number required"),
				reason: __("The round has no monitoring unit or no result report number."),
				action: __("Choose the monitoring unit and type the report number, then post."),
			};
			return area.refresh();
		}
		if (submit && !rec.file_url) {
			st.notice = {
				title: __("Result report file required"),
				reason: __("A round is posted only with the result report file attached."),
				action: __("Attach the result report (PDF or image), then post the round."),
			};
			return area.refresh();
		}
		const results = ((rec.params || {}).results || []).map((row, index) => {
			const kph = Boolean(form[`k:${index}`]);
			const value = TcKsnkEnv.parse(form[`v:${index}`]);
			// A-176: value_entered = 1 khi ô có số, kể cả 0; trống hoặc KPH = 0
			const entered = !kph && Number.isFinite(value);
			return {
				parameter: row.parameter,
				below_detection: kph ? 1 : 0,
				value: entered ? value : 0,
				value_entered: entered ? 1 : 0,
			};
		});
		const result = await TcKsnkEnv.send(area, st, TCK_WW.record, {
			point: rec.point,
			sampled_on: rec.date,
			supplier: form.rec_lab || "",
			report_no: report,
			attachment: rec.file_url || "",
			results: JSON.stringify(results),
			is_remonitor_of: rec.remonitor || "",
			submit: submit ? 1 : 0,
		});
		if (!result) return;
		st.view = null;
		st.rec = null;
		st.result =
			submit && result.docstatus === 1 && result.overall_result === "Fail" ? result : null;
		st.lastDraft = submit ? null : result.name;
		st.notice = {
			tone: "pass",
			title: submit
				? __("Round {0} posted: {1}", [
						result.name,
						this.overallLabel(result.overall_result),
				  ])
				: __("Draft round {0} saved", [result.name]),
		};
		area.animate = true;
		await TcKsnkEnv.quiet(area, st, TCK_WW.overview, { year: st.year });
		area.reloadCounts();
	},

	// Cập nhật giấy phép (R01): tạo/mở phiên bản Nháp kế tiếp rồi mở form Desk; chưa có giấy phép → form mới
	async newPermit(area, st) {
		const permit = (st.data.permits || [])[0];
		if (!permit) {
			area.openDesk("/app/wastewater-permit/new");
			return;
		}
		const result = await TcKsnkEnv.send(area, st, TCK_WW.newVersion, { permit: permit.name });
		if (!result) return;
		st.ask = null;
		st.permitDraft = result.name;
		st.notice = {
			tone: "pass",
			title: __("Permit draft {0} is ready to edit", [result.name]),
			reason: __(
				"Edit the draft in the permit form, then post it to approve; the current version stays in effect until then."
			),
		};
		area.openDesk(`/app/wastewater-permit/${encodeURIComponent(result.name)}`);
	},

	// file phiếu kết quả: tải lên riêng tư bằng /api/method/upload_file của phiên Desk
	async upload(area, st, input) {
		const file = input.files && input.files[0];
		if (!file || !st.rec) return;
		Object.assign(st.rec, { uploading: true, file_name: file.name, file_url: "" });
		st.notice = null;
		area.refresh();
		const body = new FormData();
		body.append("file", file, file.name);
		body.append("is_private", "1");
		body.append("folder", "Home");
		try {
			const response = await fetch("/api/method/upload_file", {
				method: "POST",
				headers: { "X-Frappe-CSRF-Token": frappe.csrf_token },
				body,
				credentials: "same-origin",
			});
			const data = await response.json().catch(() => ({}));
			if (!response.ok || !data.message || !data.message.file_url)
				throw new Error(String(response.status));
			if (st.rec)
				Object.assign(st.rec, { uploading: false, file_url: data.message.file_url });
		} catch (error) {
			if (st.rec) Object.assign(st.rec, { uploading: false, file_name: "", file_url: "" });
			st.notice = {
				title: __("File not uploaded"),
				reason: __("The file could not be uploaded to the server."),
				action: __("Check the connection and choose the file again."),
			};
		}
		area.refresh();
	},
};

// ================= 4. ATTP & truyền thông (SCR-65): sự cố chờ quyết định → khám sức khỏe → truyền thông → tài liệu =================
window.TcKsnkPanels["attp"] = {
	load(area, st, keepNotice) {
		return TcKsnkEnv.fetch(area, st, TCK_FS.overview, {}, keepNotice);
	},

	html(area, st) {
		const gate = TcKsnkEnv.gate(area, st);
		if (gate) return gate;
		const data = st.data;
		const k = data.kpis || {};
		const q = data.quarter || {};
		const kpis = TcKsnkEnv.kpis(area, [
			[
				`${k.handlers_overdue || 0}/${k.handlers_total || 0}`,
				__("food handlers overdue for a health check"),
			],
			[k.events_pending || 0, __("food poisoning events to decide")],
			[
				q.sessions || 0,
				__("education sessions in {0} · {1} attendees", [q.label || "", q.attendees || 0]),
			],
		]);
		if (data.summary_only)
			return `${TcKsnkEnv.head(
				area,
				__("Food safety and communication"),
				__("Totals only.")
			)}${kpis}${this.quarterHtml(area, data)}`;
		return `${TcKsnkEnv.head(
			area,
			__("Food safety and communication"),
			"",
			area.deskLink(TCK_FS_REPORT, __("Quarterly report"))
		)}${area.msgHtml(st.notice)}${this.eventsHtml(area, st, data)}${kpis}${this.handlersHtml(
			area,
			st,
			data
		)}${this.sessionsHtml(area, st, data)}${this.materialsHtml(area, st, data)}${this.foodHtml(
			area,
			st,
			data
		)}`;
	},

	eventsHtml(area, st, data) {
		const rows = data.pending_events || [];
		const create = TcKsnkEnv.perm(data, "Foodborne Event").create
			? area.deskLink("/app/foodborne-event/new", __("Record food poisoning event"))
			: "";
		const cards = rows
			.map((row) => {
				const decideNc = data.can_decide && row.nc_status === "Suggested";
				const decideOutbreak = data.can_decide && row.outbreak_status === "Suggested";
				const outbreak =
					row.outbreak_status === "Suggested"
						? __("At or above {0} people: an outbreak investigation is suggested.", [
								row.threshold_applied,
						  ])
						: row.threshold_applied
						? ""
						: __("No people threshold set: only a non-conformance is suggested.");
				const buttons = [
					decideNc
						? `<button type="button" class="tcf-btn" data-k="nc-open" data-name="${area.esc(
								row.name
						  )}">${area.esc(__("Open NC"))}</button>${TcKsnkEnv.askButton(
								area,
								`nc:${row.name}`,
								__("No NC needed…")
						  )}`
						: "",
					decideOutbreak && data.outbreak_ready
						? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="outbreak" data-name="${area.esc(
								row.name
						  )}">${area.esc(__("Open outbreak investigation"))}</button>`
						: "",
					decideOutbreak
						? TcKsnkEnv.askButton(
								area,
								`ob:${row.name}`,
								__("No investigation needed…")
						  )
						: "",
					area.deskLink(
						`/app/foodborne-event/${encodeURIComponent(row.name)}`,
						__("Open")
					),
				].join("");
				return TcKsnkEnv.card(area, st, {
					title: __("{0} · {1} people · {2}", [
						row.name,
						row.affected_count,
						row.location || "",
					]),
					small: [
						__("Suspected food poisoning on {0}", [area.day(row.event_date)]),
						row.suspected_food ? __("suspected food: {0}", [row.suspected_food]) : "",
						row.supplier_name,
						outbreak,
					]
						.filter(Boolean)
						.join(" · "),
					buttons,
					asks: [
						{
							key: `nc:${row.name}`,
							action: "nc-dismiss",
							name: row.name,
							placeholder: __("Reason for not opening a non-conformance"),
						},
						{
							key: `ob:${row.name}`,
							action: "ob-dismiss",
							name: row.name,
							placeholder: __("Reason for not opening an outbreak investigation"),
						},
					],
				});
			})
			.join("");
		return `${
			rows.length
				? TcKsnkEnv.h3(area, __("Suspected food poisoning — your decision is needed")) +
				  cards
				: ""
		}${TcKsnkEnv.actions([create])}`;
	},

	handlerDots(area, row) {
		const state =
			row.state === "Overdue"
				? area.dot("fail", __("Overdue"))
				: row.state === "Due Soon"
				? area.dot("warn", __("{0} days left", [row.days_left]))
				: area.dot("pass", __("Valid", null, "Food Handler Health Check"));
		return (
			state +
			(row.fit_for_work === "Unfit"
				? area.dot("fail", __("Unfit", null, "Food Handler Health Check"))
				: "")
		);
	},

	handlersHtml(area, st, data) {
		const rows = data.handlers || [];
		const filter = (st.form || {}).h_state || "";
		const states = [
			["", __("All", null, "KSNK")],
			["Overdue", __("Overdue")],
			["Due Soon", __("Due soon")],
			["Valid", __("Valid", null, "Food Handler Health Check")],
		];
		const chips = states
			.map(([key, label]) => {
				const count = key ? rows.filter((row) => row.state === key).length : rows.length;
				return `<button type="button" class="tck-chip" data-k="seg" data-name="h_state" data-value="${area.esc(
					key
				)}" aria-pressed="${String(filter === key)}">${area.esc(
					`${label} (${count})`
				)}</button>`;
			})
			.join("");
		const shown = rows.filter((row) => !filter || row.state === filter);
		return `${TcKsnkEnv.h3(
			area,
			__("Food handler health checks")
		)}<div class="tck-chips">${chips}</div>${
			shown.length
				? `<div class="tck-rows">${shown
						.map(
							(row) =>
								`<a class="tck-rowbtn" href="/app/food-handler-health-check/${encodeURIComponent(
									row.name
								)}"><span class="tck-task-t"><b>${area.esc(
									row.full_name || "—"
								)}</b><small>${area.esc(
									[
										row.unit || row.supplier_name,
										row.checked_on
											? __("last check {0}", [area.day(row.checked_on)])
											: "",
										row.next_due
											? __("next due {0}", [area.day(row.next_due)])
											: "",
									]
										.filter(Boolean)
										.join(" · ")
								)}</small></span>${this.handlerDots(
									area,
									row
								)}<span aria-hidden="true">›</span></a>`
						)
						.join("")}</div>`
				: area.emptyHtml(__("No health checks recorded yet."))
		}<p class="tlw-hint">${area.esc(
			__(
				"Only the conclusion (fit or unfit) and the next due date are kept; there is no field for a diagnosis or test result."
			)
		)}</p>${TcKsnkEnv.actions([
			TcKsnkEnv.perm(data, "Food Handler Health Check").create
				? area.deskLink("/app/food-handler-health-check/new", __("Record a health check"))
				: "",
		])}`;
	},

	quarterHtml(area, data) {
		const q = data.quarter || {};
		return `${TcKsnkEnv.h3(
			area,
			__("{0}: {1} sessions · {2} attendees", [
				q.label || "",
				q.sessions || 0,
				q.attendees || 0,
			])
		)}${TcKsnkEnv.table(
			area,
			[
				__("Audience"),
				__("Topic"),
				[__("Sessions", null, "KSNK"), true],
				[__("Attendees", null, "IC Education Session"), true],
			],
			(q.rows || []).map((row) => [
				area.esc(TcKsnkEnv.opt(row.audience, "IC Education Session")),
				area.esc(TcKsnkEnv.opt(row.topic)),
				area.esc(TcKsnkEnv.num(row.sessions)),
				area.esc(TcKsnkEnv.num(row.attendees)),
			]),
			__("No education sessions this quarter.")
		)}`;
	},

	sessionsHtml(area, st, data) {
		const rows = data.sessions || [];
		const list = TcKsnkEnv.table(
			area,
			[
				__("Date"),
				__("Department"),
				__("Audience"),
				__("Topic"),
				__("Title"),
				[__("Attendees", null, "IC Education Session"), true],
			],
			rows.map((row) => [
				TcKsnkEnv.code(area, "ic-education-session", row.name, area.day(row.session_date)),
				area.esc(row.department_name || row.department || "—"),
				area.esc(TcKsnkEnv.opt(row.audience, "IC Education Session")),
				area.esc(TcKsnkEnv.opt(row.topic, "IC Education Session")),
				area.esc(row.title || ""),
				area.esc(TcKsnkEnv.num(row.attendee_count)),
			]),
			__("No education sessions recorded yet.")
		);
		return `${this.quarterHtml(area, data)}${TcKsnkEnv.more(
			area,
			st,
			"sessions",
			__("Sessions this quarter ({0})", [rows.length]),
			list
		)}${TcKsnkEnv.actions([
			TcKsnkEnv.perm(data, "IC Education Session").create
				? area.deskLink("/app/ic-education-session/new", __("Record a session"))
				: "",
		])}`;
	},

	materialsHtml(area, st, data) {
		const rows = data.materials || [];
		const items = rows
			.map((row) => {
				const current = row.status === "Effective" || row.status === "Review Needed";
				const key = `wd:${row.name}`;
				if (st.ask === key)
					return TcKsnkEnv.card(area, st, {
						title: __("Withdraw {0}", [row.title]),
						small: __(
							"After withdrawal, the QR code shows that the document was withdrawn."
						),
						asks: [
							{
								key,
								action: "withdraw",
								name: row.name,
								placeholder: __("Why is the document withdrawn?"),
							},
						],
					});
				const status = current
					? area.dot("pass", __("Current v{0}", [row.version_no]))
					: row.status === "Draft"
					? area.dot("neutral", __("Draft"))
					: area.dot("fail", __("Withdrawn"));
				const note = current
					? __(
							"The QR code always opens the current version; print and post it in the ward."
					  ) +
					  (row.issued_on ? ` ${__("Issued on {0}.", [area.day(row.issued_on)])}` : "")
					: row.status === "Draft"
					? __("Not issued — the QR code is not active yet.")
					: __("Withdrawn — the QR code shows that the document was withdrawn.");
				const buttons = [
					current
						? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="qr" data-name="${area.esc(
								row.name
						  )}">${area.esc(__("Print QR"))}</button>`
						: "",
					data.can_publish && row.status === "Draft"
						? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="publish" data-name="${area.esc(
								row.name
						  )}"${st.busy ? " disabled" : ""}>${area.esc(
								__("Issue", null, "IC Procedure Document")
						  )}</button>`
						: "",
					data.can_publish && current
						? TcKsnkEnv.askButton(area, key, __("Withdraw…"))
						: "",
					area.deskLink(
						`/app/ic-procedure-document/${encodeURIComponent(row.name)}`,
						__("Open")
					),
				].join("");
				return `<div class="tck-task"><div class="tck-task-t"><b>${area.esc(
					row.title
				)} · <span class="tcf-mono">${area.esc(
					row.doc_code || ""
				)}</span></b><small>${area.esc(note)}</small></div>${status}${buttons}</div>`;
			})
			.join("");
		return `${TcKsnkEnv.h3(area, __("Communication materials for patients and families"))}${
			items
				? `<div class="tck-tasks">${items}</div>`
				: area.emptyHtml(
						__(
							"No communication material yet. Add one as a procedure document of type Communication Material."
						)
				  )
		}${TcKsnkEnv.actions([
			area.deskLink(
				"/app/ic-procedure-document/new?doc_type=Communication%20Material&status=Draft",
				__("New communication material")
			),
		])}`;
	},

	foodHtml(area, st, data) {
		const k = data.kpis || {};
		const audits = TcKsnkEnv.table(
			area,
			[__("Unit"), __("Last audit"), __("Result"), [__("Passed (90 days)"), true]],
			(data.food_audits || []).map((row) => [
				area.esc(row.unit || "—"),
				area.esc(area.day(row.last_date)),
				`${TcKsnkEnv.resultDot(area, row.last_result)}${
					row.last_score === null || row.last_score === undefined
						? ""
						: ` ${area.esc(TcFlowKsnk.percent(row.last_score))}`
				}`,
				area.esc(row.total === undefined ? "" : `${row.passed || 0}/${row.total || 0}`),
			]),
			__("No food safety audit in the last 90 days.")
		);
		const samples = TcKsnkEnv.table(
			area,
			[__("Code"), __("Zone"), __("Sampled On"), [__("Result Value"), true], __("Result")],
			(data.food_samples || []).map((row) => [
				TcKsnkEnv.code(area, "environmental-sample", row.name),
				area.esc(row.environment_zone_name || "—"),
				area.esc(area.day(row.sampled_on)),
				area.esc(`${TcKsnkEnv.num(row.result_value)} ${row.unit || ""}`.trim()),
				TcKsnkEnv.resultDot(area, row.result),
			]),
			__("No food samples yet.")
		);
		return TcKsnkEnv.more(
			area,
			st,
			"food",
			__("Kitchen audits and food samples: {0} audits failed, {1} samples failed", [
				k.food_audits_failed || 0,
				k.food_samples_failed || 0,
			]),
			`${TcKsnkEnv.h3(area, __("Kitchen and catering audits"))}${audits}${TcKsnkEnv.h3(
				area,
				__("Food samples")
			)}${samples}<p class="tlw-hint">${area.esc(
				__(
					"Kitchen audits use the infection control audit template of type Food Safety; food samples are handled like environmental samples."
				)
			)}</p>${TcKsnkEnv.actions([
				area.deskLink(
					"/app/audit-template?audit_type=Food%20Safety",
					__("Audit templates")
				),
				area.deskLink("/app/environmental-sample?sample_type=Food", __("Food samples")),
			])}`
		);
	},

	// In QR: cửa sổ mới có ảnh QR + URL cố định rồi mở hộp thoại In
	printQr(area, st, name) {
		const doc = (st.data.materials || []).find((row) => row.name === name);
		if (!doc) return;
		const win = window.open("", "_blank");
		if (!win) {
			st.notice = {
				title: __("Print window blocked"),
				reason: __("The browser blocked the new window for printing."),
				action: __("Allow pop-ups for this site, then choose Print QR again."),
			};
			return area.refresh();
		}
		win.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>${area.esc(
			doc.title
		)}</title><link rel="stylesheet" href="/assets/tracecore/css/tokens.css"></head>
			<body class="tc-ksnk-qr-print"><h1>${area.esc(doc.title)}</h1><img src="${area.esc(
			doc.qr
		)}" alt="${area.esc(__("QR code of {0}", [doc.title]))}"><p>${area.esc(
			__("Scan to read the current version")
		)}</p><p class="tcf-mono">${area.esc(doc.url)}</p></body></html>`);
		win.document.close();
		win.focus();
		win.print();
	},

	async act(area, action, el, st) {
		if (TcKsnkEnv.common(area, action, el, st, this)) return;
		const name = el.dataset.name;
		if (action === "qr") return this.printQr(area, st, name);
		if (action === "outbreak") {
			// điều tra ổ dịch mở ở khu Vi sinh – Cách ly, mục Ổ dịch, điền sẵn từ sự cố
			area.openDesk(
				"/app/tracecore/home?ksnk=micro&item=o-dich&source_doctype=Foodborne%20Event&source_name=" +
					encodeURIComponent(name)
			);
			return;
		}
		const asks = {
			"nc-dismiss": [
				`nc:${name}`,
				TCK_FS.dismissNc,
				{ event: name },
				__("No reason was given for not opening a non-conformance."),
				__("No non-conformance for event {0}; the reason is in the audit log", [name]),
			],
			"ob-dismiss": [
				`ob:${name}`,
				TCK_FS.dismissOutbreak,
				{ event: name },
				__("No reason was given for not opening an outbreak investigation."),
				__("No outbreak investigation for event {0}; the reason is in the audit log", [
					name,
				]),
			],
			withdraw: [
				`wd:${name}`,
				TCK_FS.withdraw,
				{ name },
				__("No reason was given for withdrawing the document."),
				__("Document {0} withdrawn", [name]),
			],
		};
		let method;
		let args;
		let done;
		let key = null;
		if (asks[action]) {
			const [askKey, askMethod, askArgs, missing, title] = asks[action];
			const reason = TcKsnkEnv.reason(st, askKey);
			if (!reason) return TcKsnkEnv.askMissing(area, st, missing);
			[key, method, args, done] = [askKey, askMethod, { ...askArgs, reason }, () => title];
		} else if (action === "nc-open") {
			method = TCK_FS.openNc;
			args = { event: name };
			done = (result) =>
				__("Non-conformance {0} opened for event {1}", [result.result, name]);
		} else if (action === "publish") {
			method = TCK_FS.publish;
			args = { name };
			done = () => __("Document {0} issued; its QR code is active", [name]);
		} else return;
		const result = await TcKsnkEnv.send(area, st, method, args);
		if (!result) return;
		if (key) TcKsnkEnv.clearReason(st, key);
		st.notice = { tone: "pass", title: done(result) };
		await TcKsnkEnv.quiet(area, st, TCK_FS.overview, {});
		area.reloadCounts();
	},
};

window.TcKsnkEnv = TcKsnkEnv;
