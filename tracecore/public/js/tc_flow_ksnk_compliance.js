/* global TcFlow, TcFlowKsnk */
// Khu Giám sát tuân thủ trên trang home (FEAT-116, A-173; AC-116-5..9). Năm màn của khu, giữ đủ chức năng của màn trạm
// SCR-52 (phiếu giám sát), SCR-51 (vệ sinh tay theo cơ hội) và màn tc-ksnk SCR-50 (mẫu phiếu & lịch), SCR-53 (báo cáo
// tuân thủ & NC), SCR-54 (hóa chất & thuê ngoài). Ghi phiếu qua RPC trạm AUDIT bằng phiên thẻ trong khu; màn văn phòng
// gọi RPC Desk hiện có (tracecore.v1.audit.*, tracecore.v1.ic_chemical.*, tracecore.v1.imports.*).

const TCK_AUDIT = {
	context: "tracecore.v1.audit.context",
	submit: "tracecore.v1.audit.submit_session",
	record: "tracecore.v1.audit.record_opportunity",
	templates: "tracecore.v1.audit.template_board",
	saveTemplate: "tracecore.v1.audit.save_template",
	approve: "tracecore.v1.audit.approve_template",
	newVersion: "tracecore.v1.audit.new_version",
	schedules: "tracecore.v1.audit.schedule_board",
	saveSchedule: "tracecore.v1.audit.save_schedule",
	board: "tracecore.v1.audit.compliance_board",
	openNc: "tracecore.v1.audit.open_nc",
	dismissNc: "tracecore.v1.audit.dismiss_nc",
};
const TCK_CHEM = {
	overview: "tracecore.v1.ic_chemical.overview",
	preview: "tracecore.v1.ic_chemical.manual_preview",
	entry: "tracecore.v1.ic_chemical.manual_entry",
	choose: "tracecore.v1.ic_chemical.choose_source",
	check: "tracecore.v1.imports.check",
	run: "tracecore.v1.imports.run",
	batch: "tracecore.v1.imports.batch",
};
const TCK_COMPLIANCE_REPORT = "Compliance by Department";
const TCK_PROFESSIONS = [
	"Doctor",
	"Nurse",
	"Midwife",
	"Technician",
	"Orderly",
	"Student",
	"Other",
];
const TCK_HH_ACTIONS = ["Hand Rub", "Hand Wash", "Missed"];
const TCK_CHEM_TYPES = [
	["Hand Rub", "Hand Rub (L)"],
	["Soap", "Soap (L)"],
	["Surface Disinfectant", "Surface Disinfectant (L)"],
	["Instrument Disinfectant", "Instrument Disinfectant (L)"],
	["Other", "Other (L)"],
];
const TCK_TEMPLATE_STATUS = {
	Draft: ["neutral", "Draft"],
	Approved: ["pass", "Approved"],
	Scheduled: ["warn", "Not yet effective"],
	Superseded: ["info", "Superseded"],
	Cancelled: ["neutral", "Cancelled"],
};

const TcKsnkCompliance = {
	professionLabel(value) {
		return __(value);
	},

	actionLabel(action) {
		if (action === "Missed") return __("Missed", null, "Hand Hygiene Opportunity");
		return __(action);
	},

	sourceLabel(source) {
		return __(source, null, "IC Chemical Consumption");
	},

	// ---- ngữ cảnh phiếu (mẫu đã duyệt, khoa, đợt thiết bị, vùng, đơn vị suất ăn) dùng chung hai màn ghi phiếu ----
	async loadContext(area, force) {
		const shared = area.store.__audit || (area.store.__audit = {});
		if (!area.card.session) return;
		if (shared.state === "ready" && !force) return;
		shared.state = "loading";
		area.refresh();
		try {
			const result = await area.card.rpc(TCK_AUDIT.context, {
				client_ts: TcFlow.clientTs(),
			});
			if (result && result.ok === false) {
				shared.state = "error";
				shared.error = result.error;
			} else {
				shared.state = "ready";
				shared.context = result;
			}
		} catch (error) {
			if (error.sessionEnded) shared.state = "idle";
			else {
				shared.state = "error";
				shared.error = null;
				shared.failure = error;
			}
		}
		area.refresh();
	},

	context(area) {
		return (area.store.__audit || {}).context || null;
	},

	// khối đầu của hai màn ghi phiếu: thẻ → ngữ cảnh → khoa; trả HTML khi còn thiếu bước, null khi đã đủ
	gateHtml(area, st, intro) {
		if (!area.card.session)
			return `<p class="tlw-hint">${area.esc(intro)}</p>${area.cardHtml(st)}`;
		const shared = area.store.__audit || {};
		const who = area.whoHtml();
		if (shared.state === "error")
			return who + area.errorHtml(shared.error || shared.failure, "ctx-reload");
		if (shared.state !== "ready") return who + area.loadingHtml();
		return null;
	},

	departmentTiles(area, st, context) {
		const rows = context.departments || [];
		if (!rows.length)
			return area.emptyHtml(
				__("No department you can audit. Ask R10 to set your departments.")
			);
		return `<div class="tlw-tiles">${rows
			.map(
				(row) =>
					`<button type="button" class="tlw-tile" data-k="dept" data-dept="${area.esc(
						row.name
					)}" aria-pressed="${String(st.department === row.name)}"><b>${area.esc(
						row.department_name || row.name
					)}</b></button>`
			)
			.join("")}</div>`;
	},

	departmentName(context, name) {
		const row = ((context && context.departments) || []).find((dept) => dept.name === name);
		return row ? row.department_name || row.name : name || "";
	},

	sessionEnded(area, st) {
		st.notice = {
			title: __("Station session ended"),
			reason: __("The card session of the audit station has ended."),
			action: __(
				"Scan your employee card again; the audit you filled is kept on this screen."
			),
		};
		area.refresh();
	},
};

// ================= 1. Ghi phiếu giám sát (SCR-52; AC-116-5) =================
window.TcKsnkPanels["ghi-phieu"] = {
	load(area) {
		TcKsnkCompliance.loadContext(area);
	},

	template(area, st) {
		const context = TcKsnkCompliance.context(area) || {};
		return (context.templates || []).find((row) => row.name === st.template) || null;
	},

	html(area, st) {
		const gate = TcKsnkCompliance.gateHtml(
			area,
			st,
			__(
				"Choose the department, then an approved template. Posted audits count toward the schedule coverage."
			)
		);
		if (gate) return gate + area.msgHtml(st.notice);
		const context = TcKsnkCompliance.context(area);
		const head = area.whoHtml() + area.msgHtml(st.notice);
		if (!st.department)
			return `${head}<h3 class="tck-h">${area.esc(
				__("Department")
			)}</h3>${TcKsnkCompliance.departmentTiles(area, st, context)}`;
		const template = this.template(area, st);
		if (!template) return head + this.pickHtml(area, st, context);
		return head + this.formHtml(area, st, context, template);
	},

	pickHtml(area, st, context) {
		const tile = (row, by) =>
			`<button type="button" class="tlw-tile" data-k="${
				by ? "tpl-hh" : "tpl"
			}" data-tpl="${area.esc(row.name)}"><b>${area.esc(
				row.title
			)}</b><small><span class="tcf-mono">${area.esc(
				row.template_code
			)}</span> · V${area.esc(row.version_no)} · ${area.esc(
				by
					? __("By opportunity")
					: row.scoring_method === "All or None"
					? __("All or none")
					: __("Weighted score")
			)}</small></button>`;
		const scored = (context.templates || []).map((row) => tile(row, false));
		const hygiene = (context.opportunity_templates || []).map((row) => tile(row, true));
		return `<div class="tck-chosen"><span>${area.esc(__("Department"))}: <b>${area.esc(
			TcKsnkCompliance.departmentName(context, st.department)
		)}</b></span><button type="button" class="tcf-btn tcf-btn-secondary" data-k="back-dept">${area.esc(
			__("Change department")
		)}</button></div>
			<h3 class="tck-h">${area.esc(__("Approved templates"))}</h3>
			${
				scored.length || hygiene.length
					? `<div class="tlw-tiles">${scored.join("")}${hygiene.join("")}</div>`
					: area.emptyHtml(
							__(
								"No approved template is in effect. R01 approves templates in Templates and schedules."
							)
					  )
			}`;
	},

	choicesHtml(area, rows, name, value) {
		return `<div class="tck-choices">${rows
			.map(
				([key, label]) =>
					`<button type="button" class="tcf-btn tcf-btn-secondary" data-k="choose" data-name="${area.esc(
						name
					)}" data-value="${area.esc(key)}" aria-pressed="${String(key === value)}">${
						key === value ? "✓ " : ""
					}${label}</button>`
			)
			.join("")}</div>`;
	},

	extrasHtml(area, st, context, template) {
		const form = st.form || {};
		const out = [];
		const device = TcFlowKsnk.bundleDevice(template);
		if (device) {
			const rows = (context.episodes || [])
				.filter((row) => row.department === st.department && row.device_type === device)
				.map((row) => [
					row.name,
					`<span class="tcf-mono">${area.esc(
						row.patient_code_masked || ""
					)}</span> · ${area.esc(
						__(row.device_type)
					)} · <span class="tcf-mono">${area.esc(row.name)}</span>`,
				]);
			out.push(
				`<h3 class="tck-h">${area.esc(__("Device episode"))}</h3>${
					rows.length
						? this.choicesHtml(area, rows, "device_episode", form.device_episode)
						: area.emptyHtml(
								__(
									"No open {0} episode in this department. Open the episode on the census screen first.",
									[__(device).toLowerCase()]
								)
						  )
				}`
			);
		}
		if (TcFlowKsnk.zoneAudit(template)) {
			const rows = (context.zones || [])
				.filter((row) => row.department === st.department)
				.map((row) => [
					row.name,
					area.esc(
						[
							row.area_name,
							row.risk_level,
							row.awaiting_resample ? __("Awaiting resample") : "",
						]
							.filter(Boolean)
							.join(" · ")
					),
				]);
			out.push(
				`<h3 class="tck-h">${area.esc(__("Cleaning zone"))}</h3>${
					rows.length
						? this.choicesHtml(area, rows, "environment_zone", form.environment_zone)
						: area.emptyHtml(__("This department has no cleaning zone."))
				}${
					template.audit_type === "Infrastructure"
						? `<div class="tlw-row">${area.field(
								__("Next inspection due (empty = template interval)"),
								area.input("next_due", form.next_due, 'type="date"')
						  )}</div>`
						: ""
				}`
			);
		}
		if (TcFlowKsnk.foodAudit(template)) {
			const rows = (context.caterers || []).map((row) => [
				row.name,
				area.esc(row.supplier_name || row.name),
			]);
			rows.push(["", area.esc(__("Hospital kitchen"))]);
			out.push(
				`<h3 class="tck-h">${area.esc(
					__("Catering vendor or kitchen")
				)}</h3>${this.choicesHtml(
					area,
					rows,
					"supplier",
					form.supplier_chosen ? form.supplier || "" : null
				)}`
			);
		}
		return out.join("");
	},

	itemHtml(area, st, item) {
		const answers = st.answers || {};
		const value = answers[item.item_code];
		const scored = item.answer_type === "Pass/Fail";
		const note = (st.form || {})[`note:${item.item_code}`] || "";
		const button = (answer, label) =>
			`<button type="button" data-k="answer" data-item="${area.esc(
				item.item_code
			)}" data-answer="${answer}" aria-pressed="${String(
				value === answer
			)}">${label}</button>`;
		return `<div class="tck-q${item.is_critical ? " tck-q-crit" : ""}">
			<div class="tck-q-text"><span>${area.esc(item.question)}</span>${
			item.is_critical ? area.dot("warn", __("Critical")) : ""
		}</div>
			${item.guidance ? `<p class="tlw-hint">${area.esc(item.guidance)}</p>` : ""}
			${
				scored
					? `<div class="tck-answer">${button(
							"Pass",
							`✓ ${area.esc(__("Pass", null, "Audit Session"))}`
					  )}${button(
							"Fail",
							`✕ ${area.esc(__("Fail", null, "Audit Session"))}`
					  )}${button("N/A", area.esc(__("N/A", null, "Audit Answer")))}</div>`
					: ""
			}
			${
				value === "Fail" || !scored
					? area.input(
							`note:${item.item_code}`,
							note,
							`type="text" placeholder="${area.esc(
								value === "Fail" ? __("Note (required)") : __("Note")
							)}"`
					  )
					: ""
			}</div>`;
	},

	formHtml(area, st, context, template) {
		const form = st.form || {};
		const state = TcFlowKsnk.provisional(template, st.answers || {});
		const label = TcFlowKsnk.resultLabel(state);
		const method =
			template.scoring_method === "All or None" ? __("all-or-none") : __("weighted score");
		return `<div class="tck-chosen"><span><b>${area.esc(
			template.title
		)}</b> · <span class="tcf-mono">${area.esc(template.template_code)}</span> V${area.esc(
			template.version_no
		)} · ${area.esc(
			TcKsnkCompliance.departmentName(context, st.department)
		)}</span><button type="button" class="tcf-btn tcf-btn-secondary" data-k="back-tpl">${area.esc(
			__("Change template")
		)}</button></div>
		<div class="tlw-row">
			<div class="tlw-field"><span>${area.esc(__("Audit mode"))}</span>${area.seg(
			"mode",
			[
				["Announced", __("Announced")],
				["Unannounced", __("Unannounced")],
			],
			form.mode || "Announced"
		)}</div>
			${area.field(
				__("Location"),
				area.input(
					"location",
					form.location,
					`type="text" placeholder="${area.esc(__("For example: room 3"))}"`
				)
			)}
		</div>
		<div class="tlw-field"><span>${area.esc(__("Profession of the observed person"))}</span>${area.seg(
			"subject_role",
			(context.professions || TCK_PROFESSIONS || []).map((role) => [
				role,
				TcKsnkCompliance.professionLabel(role),
			]),
			form.subject_role || ""
		)}</div>
		<div class="tlw-row">${area.field(
			__("Employee ID of the observed person (optional)"),
			area.input(
				"subject_employee",
				form.subject_employee,
				'type="text" placeholder="HR-EMP-…"',
				"tcf-mono"
			)
		)}</div>
		${this.extrasHtml(area, st, context, template)}
		<h3 class="tck-h">${area.esc(__("Items"))}</h3>
		<div class="tck-qs">${(template.items || [])
			.map((item) => this.itemHtml(area, st, item))
			.join("")}</div>
		<div class="tck-sticky"><span>${area.esc(__("Result ({0})", [method]))}: ${area.dot(
			label.tone,
			label.label
		)}${
			state.score === null ? "" : ` · <b>${area.esc(TcFlowKsnk.percent(state.score))}</b>`
		}</span><div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="cancel">${area.esc(
			__("Cancel")
		)}</button><button type="button" class="tcf-btn" data-k="post"${
			st.busy ? " disabled" : ""
		}>${area.esc(st.busy ? __("Posting...") : __("Post the audit"))}</button></div></div>`;
	},

	notes(st) {
		const notes = {};
		Object.entries(st.form || {}).forEach(([key, value]) => {
			if (key.startsWith("note:")) notes[key.slice(5)] = value;
		});
		return notes;
	},

	reset(st) {
		st.template = null;
		st.answers = {};
		st.form = {};
		st.pending = null;
	},

	act(area, action, el, st) {
		if (action === "card-login")
			return area.cardLogin(el, st, () => TcKsnkCompliance.loadContext(area, true));
		if (action === "card-logout") {
			area.card.logout();
			area.store.__audit = {};
			return area.refresh();
		}
		if (action === "ctx-reload") return TcKsnkCompliance.loadContext(area, true);
		st.notice = null;
		if (action === "dept") st.department = el.dataset.dept;
		else if (action === "back-dept") {
			st.department = null;
			this.reset(st);
		} else if (action === "tpl") {
			this.reset(st);
			st.template = el.dataset.tpl;
			st.form = { mode: "Announced", started_at: TcFlow.clientTs() };
		} else if (action === "tpl-hh") {
			// mẫu "Theo cơ hội" chấm ở màn Vệ sinh tay (SCR-51) với cùng khoa
			const hh = area.st("ve-sinh-tay");
			hh.department = st.department;
			hh.template = el.dataset.tpl;
			return area.go("ve-sinh-tay");
		} else if (action === "back-tpl" || action === "cancel") this.reset(st);
		else if (action === "answer") {
			st.answers = st.answers || {};
			const code = el.dataset.item;
			st.answers[code] =
				st.answers[code] === el.dataset.answer ? undefined : el.dataset.answer;
		} else if (action === "choose") {
			st.form = st.form || {};
			const name = el.dataset.name;
			const value = el.dataset.value;
			if (name === "supplier") {
				st.form.supplier = value;
				st.form.supplier_chosen = true;
			} else st.form[name] = st.form[name] === value ? "" : value;
		} else if (action === "post") return this.post(area, st);
		area.refresh();
	},

	async post(area, st) {
		if (st.busy) return;
		const context = TcKsnkCompliance.context(area) || {};
		const template = this.template(area, st);
		const form = st.form || {};
		const notes = this.notes(st);
		const answers = st.answers || {};
		const problem = TcFlowKsnk.auditProblem(
			context,
			template,
			st.department,
			form,
			answers,
			notes
		);
		if (problem) {
			st.notice = problem;
			return area.refresh();
		}
		const args = TcFlowKsnk.auditPayload(
			area.card.station,
			template,
			st.department,
			form,
			answers,
			notes
		);
		const sig = JSON.stringify(args);
		if (!st.pending || st.pending.sig !== sig)
			st.pending = { sig, key: TcFlow.uuid(), ts: TcFlow.clientTs() };
		st.busy = true;
		area.refresh();
		let response = null;
		try {
			response = await area.card.rpc(
				TCK_AUDIT.submit,
				{ ...args, session_uuid: st.pending.key, client_ts: st.pending.ts },
				st.pending.key
			);
		} catch (error) {
			st.busy = false;
			if (error.sessionEnded) return TcKsnkCompliance.sessionEnded(area, st);
			st.notice = error.offline
				? {
						title: __("Audit not sent yet"),
						reason: __(
							"There was no answer from the server; the audit may not be saved."
						),
						action: __(
							"Post the audit again: the same audit is sent, so it is not saved twice."
						),
				  }
				: {
						title: __("Server error"),
						reason: __("The server could not process the request ({0}).", [
							error.status || "?",
						]),
						action: __("Retry, or call R02 if it happens again."),
				  };
			if (!error.offline) st.pending = null;
			return area.refresh();
		}
		st.busy = false;
		if (response && response.ok === false) {
			st.pending = null;
			st.notice = response.error;
			return area.refresh();
		}
		const label = TcFlowKsnk.resultLabel({
			result: response.result,
			critical: response.critical_failed,
		});
		st.notice = {
			tone: response.result === "Fail" ? "warn" : "pass",
			title: __("Audit {0} posted: {1}", [response.name, label.label]),
			reason:
				response.score_pct === null || response.score_pct === undefined
					? __("Feedback was sent to the department.")
					: __("Score {0}. Feedback was sent to the department.", [
							TcFlowKsnk.percent(response.score_pct),
					  ]),
			action: response.critical_failed
				? __(
						"A critical item failed: the head of infection control decides on a non-conformance in the compliance report."
				  )
				: "",
		};
		this.reset(st);
		area.refresh();
		area.reloadCounts();
	},
};

// ================= 2. Vệ sinh tay theo cơ hội (SCR-51; AC-116-6) =================
window.TcKsnkPanels["ve-sinh-tay"] = {
	load(area) {
		TcKsnkCompliance.loadContext(area);
	},

	templates(area) {
		return (TcKsnkCompliance.context(area) || {}).opportunity_templates || [];
	},

	template(area, st) {
		const rows = this.templates(area);
		return (
			rows.find((row) => row.name === st.template) || (rows.length === 1 ? rows[0] : null)
		);
	},

	html(area, st) {
		const gate = TcKsnkCompliance.gateHtml(
			area,
			st,
			__(
				"Each opportunity: tap the profession, the moment, then the action; it is sent at once."
			)
		);
		if (gate) return gate + area.msgHtml(st.notice);
		const context = TcKsnkCompliance.context(area);
		const head = area.whoHtml() + area.msgHtml(st.notice);
		if (!st.department)
			return `${head}<h3 class="tck-h">${area.esc(
				__("Department")
			)}</h3>${TcKsnkCompliance.departmentTiles(area, st, context)}`;
		const template = this.template(area, st);
		if (!template) {
			const rows = this.templates(area);
			return `${head}<h3 class="tck-h">${area.esc(__("Hand hygiene template"))}</h3>${
				rows.length
					? `<div class="tlw-tiles">${rows
							.map(
								(row) =>
									`<button type="button" class="tlw-tile" data-k="tpl" data-tpl="${area.esc(
										row.name
									)}"><b>${area.esc(
										row.title
									)}</b><small><span class="tcf-mono">${area.esc(
										row.template_code
									)}</span> · V${area.esc(row.version_no)}</small></button>`
							)
							.join("")}</div>`
					: area.emptyHtml(__("No approved hand hygiene template is in effect."))
			}`;
		}
		return head + this.formHtml(area, st, context, template);
	},

	formHtml(area, st, context, template) {
		const form = st.form || {};
		const rows = st.rows || [];
		const stats = TcFlowKsnk.hygiene(rows);
		const waiting = rows.filter((row) => row.state !== "sent").length;
		const moments = template.moments || [];
		const stateDot = (row) => {
			if (row.state === "sent")
				return area.dot(
					row.action === "Missed" ? "fail" : "pass",
					TcKsnkCompliance.actionLabel(row.action)
				);
			if (row.state === "retry") return area.dot("warn", __("Not sent"));
			return area.dot("info", __("Sending"));
		};
		return `<div class="tck-chosen"><span><b>${area.esc(
			template.title
		)}</b> · <span class="tcf-mono">${area.esc(template.template_code)}</span> V${area.esc(
			template.version_no
		)} · ${area.esc(TcKsnkCompliance.departmentName(context, st.department))}</span>${
			rows.length
				? ""
				: `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="back-dept">${area.esc(
						__("Change department")
				  )}</button>`
		}</div>
		<div class="tck-kpis"><span class="tck-kpi"><b>${area.esc(stats.total)}</b> ${area.esc(
			__("opportunities")
		)}</span><span class="tck-kpi"><b>${area.esc(
			TcFlowKsnk.percent(stats.rate)
		)}</b> ${area.esc(__("compliance (hand rub + hand wash) / opportunities"))}</span></div>
		<div class="tlw-row">
			<div class="tlw-field"><span>${area.esc(__("Audit mode"))}</span>${area.seg(
			"mode",
			[
				["Announced", __("Announced")],
				["Unannounced", __("Unannounced")],
			],
			form.mode || "Announced"
		)}</div>
			${area.field(
				__("Location"),
				area.input(
					"location",
					form.location,
					`type="text" placeholder="${area.esc(__("For example: room 3"))}"`
				)
			)}
		</div>
		<div class="tlw-field"><span>${area.esc(
			__("Profession (kept for the next opportunity)")
		)}</span>${area.seg(
			"role",
			(context.professions || TCK_PROFESSIONS || []).map((role) => [
				role,
				TcKsnkCompliance.professionLabel(role),
			]),
			form.role || ""
		)}</div>
		<div class="tlw-field"><span>${area.esc(
			__("Moment — tap a moment, then the action")
		)}</span><div class="tck-moments">${moments
			.map(
				(row) =>
					`<button type="button" data-k="moment" data-moment="${area.esc(
						row.moment
					)}" aria-pressed="${String(form.moment === row.moment)}"><b>${area.esc(
						row.moment
					)}</b><small>${area.esc(row.label || "")}</small></button>`
			)
			.join("")}</div></div>
		<div class="tlw-row">
			<div class="tlw-field"><span>${area.esc(__("Technique"))}</span>${area.seg(
			"technique",
			[
				["1", __("Correct technique")],
				["0", __("Not correct")],
			],
			form.technique || "0"
		)}</div>
			<div class="tlw-field"><span>${area.esc(__("Gloves instead of hand hygiene"))}</span>${area.seg(
			"glove",
			[
				["0", __("No", null, "Hand Hygiene Opportunity")],
				["1", __("Yes", null, "Hand Hygiene Opportunity")],
			],
			form.glove || "0"
		)}</div>
			${area.field(
				__("Employee ID of the observed person (optional)"),
				area.input(
					"subject",
					form.subject,
					'type="text" placeholder="HR-EMP-…"',
					"tcf-mono"
				)
			)}
		</div>
		<div class="tck-acts">${TCK_HH_ACTIONS.map(
			(key) =>
				`<button type="button" class="tcf-btn${
					key === "Missed" ? " tcf-btn-secondary" : ""
				}" data-k="hh" data-action-value="${area.esc(key)}">${area.esc(
					TcKsnkCompliance.actionLabel(key)
				)}</button>`
		).join("")}</div>
		<h3 class="tck-h">${area.esc(__("Just recorded"))}</h3>
		${
			rows.length
				? `<ul class="tck-list">${rows
						.slice(-6)
						.reverse()
						.map(
							(row) =>
								`<li><span><b>${area.esc(
									__("Moment {0}", [row.moment])
								)}</b><small>${area.esc(
									TcKsnkCompliance.professionLabel(row.role)
								)}</small></span>${stateDot(row)}</li>`
						)
						.join("")}</ul>`
				: area.emptyHtml(__("No opportunity yet."))
		}
		<div class="tck-sticky"><span>${area.esc(
			waiting
				? __("{0} opportunities not sent yet", [waiting])
				: __("{0} opportunities, each sent at once", [rows.length])
		)}</span><div class="tlw-actions">${
			rows.some((row) => row.state === "retry")
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="resend">${area.esc(
						__("Send again")
				  )}</button>`
				: ""
		}<button type="button" class="tcf-btn" data-k="hh-post"${
			st.busy ? " disabled" : ""
		}>${area.esc(
			__("Post the audit ({0} opportunities)", [rows.length])
		)}</button></div></div>`;
	},

	baseArgs(area, st, template) {
		const form = st.form || {};
		if (!st.sessionUuid) st.sessionUuid = TcFlow.uuid();
		if (!st.startedAt) st.startedAt = TcFlow.clientTs();
		return {
			audit_template: template.name,
			department: st.department,
			session_uuid: st.sessionUuid,
			mode: form.mode || "Announced",
			location: form.location || "",
			started_at: st.startedAt,
		};
	},

	act(area, action, el, st) {
		if (action === "card-login")
			return area.cardLogin(el, st, () => TcKsnkCompliance.loadContext(area, true));
		if (action === "card-logout") {
			area.card.logout();
			area.store.__audit = {};
			return area.refresh();
		}
		if (action === "ctx-reload") return TcKsnkCompliance.loadContext(area, true);
		st.notice = null;
		st.form = st.form || {};
		if (action === "dept") st.department = el.dataset.dept;
		else if (action === "back-dept") {
			st.department = null;
			st.template = null;
		} else if (action === "tpl") st.template = el.dataset.tpl;
		else if (action === "moment")
			st.form.moment = st.form.moment === el.dataset.moment ? "" : el.dataset.moment;
		else if (action === "hh") return this.record(area, st, el.dataset.actionValue);
		else if (action === "resend") return this.resend(area, st);
		else if (action === "hh-post") return this.post(area, st);
		area.refresh();
	},

	record(area, st, action) {
		const context = TcKsnkCompliance.context(area) || {};
		const template = this.template(area, st);
		const form = st.form || {};
		if (!form.role || !form.moment) {
			st.notice = {
				title: __("Profession and moment required"),
				reason: __("The opportunity has no profession or no moment."),
				action: __("Tap the profession and the moment, then tap the action."),
			};
			return area.refresh();
		}
		const subject = String(form.subject || "").trim();
		if (subject && subject === context.observer) {
			st.notice = {
				title: __("Cannot audit yourself"),
				reason: __("The observed person is the observer."),
				action: __(
					"Choose another observed person, or ask another auditor to observe you."
				),
			};
			return area.refresh();
		}
		if (!TCK_HH_ACTIONS.includes(action)) return;
		const row = {
			uuid: TcFlow.uuid(),
			ts: TcFlow.clientTs(),
			role: form.role,
			moment: form.moment,
			action,
			technique_ok: action !== "Missed" && form.technique === "1" ? 1 : 0,
			glove_instead: form.glove === "1" ? 1 : 0,
			subject,
			state: "pending",
			args: null,
		};
		row.args = {
			...this.baseArgs(area, st, template),
			opportunity: JSON.stringify({
				uuid: row.uuid,
				subject_role: row.role,
				subject_employee: row.subject,
				moment: row.moment,
				action: row.action,
				technique_ok: row.technique_ok,
				glove_instead: row.glove_instead,
			}),
		};
		st.rows = st.rows || [];
		st.rows.push(row);
		// thời điểm chọn lại cho cơ hội kế; nghề nghiệp giữ nguyên để cơ hội kế chỉ còn 2 chạm
		Object.assign(st.form, { moment: "", technique: "0", glove: "0", subject: "" });
		area.refresh();
		st.chain = (st.chain || Promise.resolve()).then(() => this.deliver(area, st, row));
	},

	async deliver(area, st, row) {
		row.state = "pending";
		let response = null;
		try {
			response = await area.card.rpc(
				TCK_AUDIT.record,
				{ ...row.args, client_ts: row.ts },
				row.uuid
			);
		} catch (error) {
			if (error.sessionEnded) {
				row.state = "retry";
				return TcKsnkCompliance.sessionEnded(area, st);
			}
			if (error.offline) row.state = "retry"; // giữ cơ hội, gửi lại cùng khóa
			else {
				st.rows = st.rows.filter((item) => item !== row);
				st.notice = {
					title: __("Server error"),
					reason: __("The server could not process the request ({0}).", [
						error.status || "?",
					]),
					action: __("Retry, or call R02 if it happens again."),
				};
			}
			return area.refresh();
		}
		if (response && response.ok === false) {
			st.rows = st.rows.filter((item) => item !== row);
			st.notice = response.error;
		} else row.state = "sent";
		area.refresh();
	},

	resend(area, st) {
		(st.rows || [])
			.filter((row) => row.state === "retry")
			.forEach((row) => {
				st.chain = (st.chain || Promise.resolve()).then(() => this.deliver(area, st, row));
			});
		area.refresh();
	},

	async post(area, st) {
		if (st.busy) return;
		const rows = st.rows || [];
		const template = this.template(area, st);
		if (!rows.length) {
			st.notice = {
				title: __("No opportunity recorded"),
				reason: __("The audit has no opportunity."),
				action: __("Record at least one opportunity, then post the audit."),
			};
			return area.refresh();
		}
		await (st.chain || Promise.resolve());
		if (rows.some((row) => row.state !== "sent")) {
			st.notice = {
				title: __("Opportunities not sent yet"),
				reason: __("{0} opportunities have not reached the server.", [
					rows.filter((row) => row.state !== "sent").length,
				]),
				action: __("Choose Send again, then post the audit."),
			};
			return area.refresh();
		}
		const args = { ...this.baseArgs(area, st, template), station: area.card.station };
		if (!st.submitKey) st.submitKey = { key: TcFlow.uuid(), ts: TcFlow.clientTs() };
		st.busy = true;
		area.refresh();
		let response = null;
		try {
			response = await area.card.rpc(
				TCK_AUDIT.submit,
				{ ...args, client_ts: st.submitKey.ts },
				st.submitKey.key
			);
		} catch (error) {
			st.busy = false;
			if (error.sessionEnded) return TcKsnkCompliance.sessionEnded(area, st);
			st.notice = {
				title: __("Audit not sent yet"),
				reason: __("There was no answer from the server; the audit may not be saved."),
				action: __(
					"Post the audit again: the same audit is sent, so it is not saved twice."
				),
			};
			if (!error.offline) st.submitKey = null;
			return area.refresh();
		}
		st.busy = false;
		if (response && response.ok === false) {
			st.submitKey = null;
			st.notice = response.error;
			return area.refresh();
		}
		const stats = TcFlowKsnk.hygiene(rows);
		st.notice = {
			tone: "pass",
			title: __("Audit {0} posted", [response.name]),
			reason: __("{0} opportunities, compliance {1}. Feedback was sent to the department.", [
				stats.total,
				TcFlowKsnk.percent(
					response.score_pct === null || response.score_pct === undefined
						? stats.rate
						: response.score_pct
				),
			]),
		};
		Object.assign(st, {
			rows: [],
			sessionUuid: null,
			startedAt: null,
			submitKey: null,
			chain: null,
		});
		area.refresh();
		area.reloadCounts();
	},
};

// ================= 3. Mẫu phiếu & lịch giám sát (SCR-50; AC-116-7) =================
window.TcKsnkPanels["mau-phieu"] = {
	async load(area, st, keepNotice) {
		st.state = "loading";
		if (!keepNotice) st.notice = null;
		area.refresh();
		const [templates, schedules] = await Promise.all([
			area.get(TCK_AUDIT.templates, st.selected ? { template: st.selected } : {}),
			area.get(TCK_AUDIT.schedules, {}),
		]);
		if (!templates.ok) {
			st.state = "error";
			st.error = templates.error;
			return area.refresh();
		}
		st.state = "ready";
		st.board = templates.data;
		st.schedules = schedules.ok ? schedules.data : { schedules: [], can_create: false };
		st.edit = this.editOf(st.board.selected);
		st.selected = st.board.selected ? st.board.selected.name : null;
		area.refresh();
	},

	editOf(detail) {
		if (!detail)
			return {
				name: null,
				template_code: "",
				title: "",
				audit_type: "",
				scoring_method: "",
				bundle_type: "",
				effective_from: "",
				min_sample: "",
				pass_threshold: "",
				legal_ref: "",
				items: [],
			};
		return JSON.parse(JSON.stringify({ ...detail, items: detail.items || [] }));
	},

	statusDot(area, status) {
		const [tone, label] = TCK_TEMPLATE_STATUS[status] || ["neutral", status];
		return area.dot(tone, __(label));
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		return `${area.msgHtml(st.notice)}<div class="tck-two">${this.libraryHtml(
			area,
			st
		)}${this.detailHtml(area, st)}</div>${this.scheduleHtml(area, st)}`;
	},

	libraryHtml(area, st) {
		const board = st.board;
		const rows = board.templates || [];
		return `<section class="tck-sec"><h3 class="tck-h">${area.esc(
			__("Template library")
		)}</h3>${
			rows.length
				? `<table class="tlw-table tck-pick"><thead><tr><th>${area.esc(
						__("Template")
				  )}</th><th>${area.esc(__("Version"))}</th><th>${area.esc(
						__("Status")
				  )}</th></tr></thead><tbody>${rows
						.map(
							(row) =>
								`<tr${
									row.name === st.selected ? ' class="tlw-sel"' : ""
								}><td><button type="button" class="tlw-link" data-k="tpl-pick" data-name="${area.esc(
									row.name
								)}">${area.esc(
									row.title
								)}</button><br><small class="tcf-mono">${area.esc(
									row.template_code
								)}</small></td><td>V${area.esc(
									row.version_no
								)}</td><td>${this.statusDot(area, row.status)}</td></tr>`
						)
						.join("")}</tbody></table>`
				: area.emptyHtml(__("No template yet."))
		}
		<p class="tlw-hint">${area.esc(
			__(
				"Starter templates come with the application as drafts; updates never overwrite a template the hospital edited."
			)
		)}</p>
		${
			board.can_create
				? `<div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="tpl-new">+ ${area.esc(
						__("New template")
				  )}</button></div>`
				: ""
		}</section>`;
	},

	detailHtml(area, st) {
		const board = st.board;
		const detail = board.selected;
		const edit = st.edit || this.editOf(null);
		const creating = !edit.name;
		if (!detail && !creating) return "";
		const can = creating ? board.can_create : detail.can_edit;
		const off = can ? "" : " disabled";
		const options = board.options || {};
		const opt = (list) => (list || []).map((value) => [value, __(value)]);
		const sel = (name, list) =>
			`<select class="tcf-select" data-f="tf:${name}"${off}><option value=""></option>${opt(
				list
			)
				.map(
					([key, label]) =>
						`<option value="${area.esc(key)}"${
							key === edit[name] ? " selected" : ""
						}>${area.esc(label)}</option>`
				)
				.join("")}</select>`;
		const inp = (name, type) =>
			`<input class="tcf-input" data-f="tf:${name}" type="${type}" value="${area.esc(
				edit[name] || ""
			)}"${name === "template_code" && !creating ? " disabled" : off}>`;
		const items = (edit.items || [])
			.map(
				(item, index) => `<tr>
				<td><input class="tcf-input tcf-mono" data-f="it:${index}:item_code" value="${area.esc(
					item.item_code || ""
				)}"${off}></td>
				<td><input class="tcf-input" data-f="it:${index}:section" value="${area.esc(
					item.section || ""
				)}"${off}></td>
				<td><input class="tcf-input" data-f="it:${index}:question" value="${area.esc(
					item.question || ""
				)}"${off}></td>
				<td><select class="tcf-select" data-f="it:${index}:answer_type"${off}>${opt(options.answer_types)
					.map(
						([key, label]) =>
							`<option value="${area.esc(key)}"${
								key === item.answer_type ? " selected" : ""
							}>${area.esc(label)}</option>`
					)
					.join("")}</select></td>
				<td><input class="tcf-input" type="number" step="any" data-f="it:${index}:weight" value="${area.esc(
					item.weight === null || item.weight === undefined ? "" : item.weight
				)}"${off}></td>
				<td><label class="tlw-check"><input type="checkbox" data-f="it:${index}:is_critical"${
					item.is_critical ? " checked" : ""
				}${off}> ${area.esc(__("Critical"))}</label></td>
				<td>${
					can
						? `<button type="button" class="tlw-link" data-k="it-remove" data-index="${index}">${area.esc(
								__("Remove")
						  )}</button>`
						: ""
				}</td></tr>`
			)
			.join("");
		const actions = [];
		if (can)
			actions.push(
				`<button type="button" class="tcf-btn${
					detail && detail.can_approve ? " tcf-btn-secondary" : ""
				}" data-k="tpl-save">${area.esc(__("Save draft"))}</button>`
			);
		if (detail && detail.can_approve)
			actions.push(
				`<button type="button" class="tcf-btn" data-k="tpl-approve">${area.esc(
					__("Approve version {0}", [detail.version_no])
				)}</button>`
			);
		if (detail && detail.can_revise)
			actions.push(
				`<button type="button" class="tcf-btn tcf-btn-secondary" data-k="tpl-revise">${area.esc(
					__("Create version V{0}", [Number(detail.version_no) + 1])
				)}</button>`
			);
		return `<section class="tck-sec"><h3 class="tck-h">${area.esc(
			creating ? __("New template") : `${detail.title} · V${detail.version_no}`
		)} ${creating ? "" : this.statusDot(area, detail.status)}</h3>
			${
				!creating && detail.docstatus === 1
					? `<p class="tlw-hint">${area.esc(
							__(
								"Version {0} is approved and locked; create a new version to change it. Audits already filled keep version {0}.",
								[detail.version_no]
							)
					  )}</p>`
					: ""
			}
			<div class="tlw-row">${area.field(__("Template code"), inp("template_code", "text"))}${area.field(
			__("Title"),
			inp("title", "text")
		)}</div>
			<div class="tlw-row">${area.field(
				__("Audit type"),
				sel("audit_type", options.audit_types)
			)}${area.field(__("Scoring method"), sel("scoring_method", options.scoring_methods))}${
			edit.audit_type === "Prevention Bundle"
				? area.field(__("Bundle type"), sel("bundle_type", options.bundle_types))
				: ""
		}</div>
			<div class="tlw-row">${area.field(
				__("Minimum sample per department per month"),
				inp("min_sample", "number")
			)}${area.field(__("Pass threshold (%)"), inp("pass_threshold", "number"))}${area.field(
			__("Effective from"),
			inp("effective_from", "date")
		)}${area.field(__("Legal reference"), inp("legal_ref", "text"))}</div>
			<table class="tlw-table tck-items"><thead><tr><th>${area.esc(__("Code"))}</th><th>${area.esc(
			__("Section")
		)}</th><th>${area.esc(__("Question"))}</th><th>${area.esc(
			__("Answer type")
		)}</th><th>${area.esc(__("Weight"))}</th><th>${area.esc(
			__("Critical")
		)}</th><th></th></tr></thead><tbody>${items}</tbody></table>
			${
				can
					? `<div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="it-add">+ ${area.esc(
							__("Add item")
					  )}</button></div>`
					: ""
			}
			<p class="tlw-hint">${area.esc(
				__(
					"Only the head of infection control approves templates; one failed critical item fails the whole audit."
				)
			)}</p>
			${actions.length ? `<div class="tlw-actions tck-end">${actions.join("")}</div>` : ""}</section>`;
	},

	scheduleHtml(area, st) {
		const data = st.schedules || {};
		const rows = data.schedules || [];
		const form = st.sched;
		return `<section class="tck-sec"><h3 class="tck-h">${area.esc(
			__("Audit schedules this period")
		)}</h3>${
			rows.length
				? `<table class="tlw-table"><thead><tr><th>${area.esc(
						__("Code")
				  )}</th><th>${area.esc(__("Template"))}</th><th>${area.esc(
						__("Frequency")
				  )}</th><th class="tck-num">${area.esc(__("Target"))}</th><th>${area.esc(
						__("Assignee")
				  )}</th><th>${area.esc(__("Coverage"))}</th><th></th></tr></thead><tbody>${rows
						.map(
							(row) =>
								`<tr><td class="tcf-mono">${area.esc(row.name)}</td><td>${area.esc(
									row.template_title || row.template_code
								)}</td><td>${area.esc(__(row.frequency))}<br><small>${area.esc(
									row.period || ""
								)}</small></td><td class="tck-num">${area.esc(
									row.target_count
								)}</td><td>${area.esc(
									row.assignee_name || row.assignee || ""
								)}</td><td><div class="tck-bar"><span style="width:${Math.min(
									100,
									Number(row.coverage_pct) || 0
								)}%"></span></div><small>${area.esc(
									`${row.coverage_pct} % · ${(row.coverage || [])
										.map((cell) => `${cell.department} ${cell.label}`)
										.join(", ")}`
								)}</small></td><td>${
									data.can_create
										? `<button type="button" class="tlw-link" data-k="sched-edit" data-name="${area.esc(
												row.name
										  )}">${area.esc(__("Edit"))}</button>`
										: ""
								}</td></tr>`
						)
						.join("")}</tbody></table>`
				: area.emptyHtml(__("No active audit schedule."))
		}
		${form ? this.scheduleFormHtml(area, st, form) : ""}
		${
			!form && data.can_create
				? `<div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="sched-new">+ ${area.esc(
						__("New audit schedule")
				  )}</button></div>`
				: ""
		}</section>`;
	},

	scheduleFormHtml(area, st, form) {
		const approved = (st.board.templates || []).filter((row) => row.status === "Approved");
		const departments = area.page.departments || [];
		return `<div class="tck-box"><h3 class="tck-h">${area.esc(
			form.name ? __("Edit schedule {0}", [form.name]) : __("New audit schedule")
		)}</h3>
			<div class="tlw-row">${area.field(
				__("Approved template"),
				`<select class="tcf-select" data-f="sf:audit_template"><option value=""></option>${approved
					.map(
						(row) =>
							`<option value="${area.esc(row.name)}"${
								row.name === form.audit_template ? " selected" : ""
							}>${area.esc(`${row.title} · V${row.version_no}`)}</option>`
					)
					.join("")}</select>`
			)}${area.field(
			__("Frequency"),
			`<select class="tcf-select" data-f="sf:frequency">${["Weekly", "Monthly", "Quarterly"]
				.map(
					(value) =>
						`<option value="${value}"${
							value === form.frequency ? " selected" : ""
						}>${area.esc(__(value))}</option>`
				)
				.join("")}</select>`
		)}${area.field(
			__("Target per department"),
			`<input class="tcf-input" type="number" min="1" data-f="sf:target_count" value="${area.esc(
				form.target_count || ""
			)}">`
		)}${area.field(
			__("Assignee (employee ID)"),
			`<input class="tcf-input tcf-mono" data-f="sf:assignee" value="${area.esc(
				form.assignee || ""
			)}" placeholder="HR-EMP-…">`
		)}</div>
			<div class="tlw-field"><span>${area.esc(
				__("Departments")
			)}</span><div class="tck-checks">${departments
			.map(
				(row) =>
					`<label class="tlw-check"><input type="checkbox" data-f="sd:${area.esc(
						row.name
					)}"${
						(form.departments || []).includes(row.name) ? " checked" : ""
					}> ${area.esc(row.label || row.name)}</label>`
			)
			.join("")}</div></div>
			<div class="tlw-actions tck-end"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="sched-cancel">${area.esc(
				__("Cancel")
			)}</button><button type="button" class="tcf-btn" data-k="sched-save">${area.esc(
			__("Save schedule")
		)}</button></div></div>`;
	},

	field(area, name, el, st) {
		const value = el.type === "checkbox" ? el.checked : el.value;
		if (name.startsWith("tf:")) {
			st.edit[name.slice(3)] = value;
			if (name === "tf:audit_type") area.refresh();
		} else if (name.startsWith("it:")) {
			const [, index, field] = name.split(":");
			st.edit.items[Number(index)][field] =
				field === "is_critical" ? (value ? 1 : 0) : value;
		} else if (name.startsWith("sf:")) st.sched[name.slice(3)] = value;
		else if (name.startsWith("sd:")) {
			const dept = name.slice(3);
			const list = new Set(st.sched.departments || []);
			if (value) list.add(dept);
			else list.delete(dept);
			st.sched.departments = [...list];
		}
	},

	async act(area, action, el, st) {
		st.notice = null;
		if (action === "tpl-pick") {
			st.selected = el.dataset.name;
			return this.load(area, st);
		}
		if (action === "tpl-new") {
			st.selected = null;
			st.board.selected = null;
			st.edit = this.editOf(null);
			st.edit.items = [
				{
					item_code: "",
					section: "",
					question: "",
					answer_type: "Pass/Fail",
					weight: 1,
					is_critical: 0,
				},
			];
			return area.refresh();
		}
		if (action === "it-add") {
			st.edit.items.push({
				item_code: "",
				section: "",
				question: "",
				answer_type: "Pass/Fail",
				weight: 1,
				is_critical: 0,
			});
			return area.refresh();
		}
		if (action === "it-remove") {
			st.edit.items.splice(Number(el.dataset.index), 1);
			return area.refresh();
		}
		if (action === "tpl-save") {
			const values = { ...st.edit };
			[
				"name",
				"template_code",
				"title",
				"audit_type",
				"scoring_method",
				"bundle_type",
				"effective_from",
				"min_sample",
				"pass_threshold",
				"legal_ref",
			].forEach((key) => {
				if (values[key] === "" || values[key] === undefined) delete values[key];
			});
			values.items = (st.edit.items || []).map((item) => ({ ...item }));
			return this.write(
				area,
				st,
				TCK_AUDIT.saveTemplate,
				{ values: JSON.stringify(values) },
				__("Draft saved")
			);
		}
		if (action === "tpl-approve")
			return this.write(
				area,
				st,
				TCK_AUDIT.approve,
				{ template: st.selected },
				__("Template approved and locked")
			);
		if (action === "tpl-revise")
			return this.write(
				area,
				st,
				TCK_AUDIT.newVersion,
				{ template: st.selected },
				__("New draft version created")
			);
		if (action === "sched-new") {
			st.sched = {
				name: null,
				frequency: "Monthly",
				target_count: "",
				assignee: "",
				audit_template: "",
				departments: [],
			};
			return area.refresh();
		}
		if (action === "sched-edit") {
			const row =
				(st.schedules.schedules || []).find((item) => item.name === el.dataset.name) || {};
			const template = (st.board.templates || []).find(
				(item) => item.template_code === row.template_code && item.status === "Approved"
			);
			st.sched = {
				name: row.name,
				frequency: row.frequency,
				target_count: row.target_count,
				assignee: row.assignee || "",
				audit_template: template ? template.name : "",
				departments: (row.coverage || []).map((cell) => cell.department),
			};
			return area.refresh();
		}
		if (action === "sched-cancel") {
			st.sched = null;
			return area.refresh();
		}
		if (action === "sched-save") {
			const values = {
				...st.sched,
				active: 1,
				departments: (st.sched.departments || []).map((department) => ({ department })),
			};
			if (!values.name) delete values.name;
			const ok = await this.write(
				area,
				st,
				TCK_AUDIT.saveSchedule,
				{ values: JSON.stringify(values) },
				__("Schedule saved")
			);
			if (ok) st.sched = null;
			return area.refresh();
		}
	},

	async write(area, st, method, args, done) {
		const outcome = await area.send(st, method, args);
		if (!outcome.ok) {
			st.notice = outcome.error;
			area.refresh();
			return false;
		}
		if (outcome.data.name)
			st.selected = method === TCK_AUDIT.saveSchedule ? st.selected : outcome.data.name;
		st.notice = {
			tone: "pass",
			title: outcome.data.name ? `${done}: ${outcome.data.name}` : done,
		};
		await this.load(area, st, true);
		area.reloadCounts();
		return true;
	},
};

// ================= 4. Báo cáo tuân thủ & NC (SCR-53; AC-116-8) =================
window.TcKsnkPanels["tuan-thu"] = {
	async load(area, st) {
		st.filters = st.filters || {};
		st.state = "loading";
		area.refresh();
		const args = {};
		Object.entries(st.filters).forEach(([key, value]) => {
			if (value) args[key] = value;
		});
		const [board, options] = await Promise.all([
			area.get(TCK_AUDIT.board, args),
			st.options ? Promise.resolve(null) : area.get(TCK_AUDIT.templates, {}),
		]);
		if (options && options.ok) st.options = options.data;
		if (!board.ok) {
			st.state = "error";
			st.error = board.error;
			return area.refresh();
		}
		st.state = "ready";
		st.board = board.data;
		area.refresh();
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		const board = st.board;
		const filters = board.filters || {};
		const cards = board.cards || {};
		const options = (st.options && st.options.options) || {};
		const codes = [
			...new Map(
				((st.options && st.options.templates) || []).map((row) => [
					row.template_code,
					row.title,
				])
			).entries(),
		];
		return `${area.msgHtml(st.notice)}
		<form class="tlw-row tck-filters" data-k="filter">
			${area.field(
				__("From"),
				`<input class="tcf-input" type="date" name="from_date" value="${area.esc(
					String(filters.from_date || "").slice(0, 10)
				)}">`
			)}
			${area.field(
				__("To"),
				`<input class="tcf-input" type="date" name="to_date" value="${area.esc(
					String(filters.to_date || "").slice(0, 10)
				)}">`
			)}
			${area.field(
				__("Audit type"),
				`<select class="tcf-select" name="audit_type"><option value="">${area.esc(
					__("All")
				)}</option>${(options.audit_types || [])
					.map(
						(value) =>
							`<option value="${area.esc(value)}"${
								value === filters.audit_type ? " selected" : ""
							}>${area.esc(__(value))}</option>`
					)
					.join("")}</select>`
			)}
			${area.field(
				__("Template"),
				`<select class="tcf-select" name="template_code"><option value="">${area.esc(
					__("All")
				)}</option>${codes
					.map(
						([code, title]) =>
							`<option value="${area.esc(code)}"${
								code === filters.template_code ? " selected" : ""
							}>${area.esc(title)}</option>`
					)
					.join("")}</select>`
			)}
			${area.field(
				__("Profession"),
				`<select class="tcf-select" name="profession"><option value="">${area.esc(
					__("All")
				)}</option>${TCK_PROFESSIONS.map(
					(value) =>
						`<option value="${value}"${
							value === filters.profession ? " selected" : ""
						}>${area.esc(TcKsnkCompliance.professionLabel(value))}</option>`
				).join("")}</select>`
			)}
			<div class="tlw-actions"><button type="submit" class="tcf-btn tcf-btn-secondary">${area.esc(
				__("Apply")
			)}</button></div>
		</form>
		<div class="tck-kpis">
			<span class="tck-kpi"><b>${area.esc(TcFlowKsnk.percent(cards.pass_rate))}</b> ${area.esc(
			__("pass rate ({0}/{1} audits)", [cards.passed || 0, cards.scored || 0])
		)}</span>
			<span class="tck-kpi"><b>${area.esc(cards.posted || 0)}</b> ${area.esc(
			__("audits posted in {0} departments", [cards.departments || 0])
		)}</span>
			<span class="tck-kpi"><b>${area.esc(cards.critical || 0)}</b> ${area.esc(
			__("audits with a failed critical item")
		)}</span>
			${
				cards.feedback_pct === null || cards.feedback_pct === undefined
					? ""
					: `<span class="tck-kpi"><b>${area.esc(
							TcFlowKsnk.percent(cards.feedback_pct)
					  )}</b> ${area.esc(__("feedback sent to departments"))}</span>`
			}
		</div>
		${this.pendingHtml(area, st)}
		<section class="tck-sec"><h3 class="tck-h">${area.esc(
			__("Compliance by template and department")
		)}</h3>${this.rowsHtml(area, board.rows || [])}
		<p class="tlw-hint">${area.esc(
			__("Pass rate = passed audits / scored audits; only posted audits count.")
		)}</p></section>
		${this.hygieneHtml(area, board.hand_hygiene || {})}
		${this.recentHtml(area, board.recent || [])}
		<div class="tlw-actions"><a class="tcf-btn tcf-btn-secondary" href="/app/query-report/${encodeURIComponent(
			TCK_COMPLIANCE_REPORT
		)}" target="_blank" rel="noopener">${area.esc(
			__("Open the report to export Excel / PDF")
		)}</a></div>`;
	},

	rowsHtml(area, rows) {
		if (!rows.length) return area.emptyHtml(__("No posted audit in this period."));
		return `<table class="tlw-table"><thead><tr><th>${area.esc(
			__("Template")
		)}</th><th>${area.esc(__("Department"))}</th><th class="tck-num">${area.esc(
			__("Audits")
		)}</th><th class="tck-num">${area.esc(__("Passed"))}</th><th>${area.esc(
			__("Pass rate")
		)}</th><th class="tck-num">${area.esc(
			__("Average score")
		)}</th><th class="tck-num">${area.esc(
			__("Critical failed")
		)}</th></tr></thead><tbody>${rows
			.map(
				(row) =>
					`<tr><td>${area.esc(
						row.template_title || row.template_code
					)}</td><td>${area.esc(row.department)}</td><td class="tck-num">${area.esc(
						row.sessions
					)}</td><td class="tck-num">${area.esc(row.passed)}</td><td>${area.dot(
						row.pass_rate === null || row.pass_rate === undefined
							? "neutral"
							: row.sample_note
							? "warn"
							: "pass",
						row.rate_label || ""
					)}</td><td class="tck-num">${area.esc(
						TcFlowKsnk.number(row.avg_score)
					)}</td><td class="tck-num">${area.esc(row.critical_failed)}</td></tr>`
			)
			.join("")}</tbody></table>`;
	},

	hygieneHtml(area, data) {
		if (!data.total) return "";
		const table = (title, rows, head) =>
			`<section class="tck-sec"><h3 class="tck-h">${area.esc(
				title
			)}</h3><table class="tlw-table"><thead><tr><th>${area.esc(
				head
			)}</th><th class="tck-num">${area.esc(__("Opportunities"))}</th><th>${area.esc(
				__("Compliance")
			)}</th><th class="tck-num">${area.esc(
				__("Correct technique")
			)}</th></tr></thead><tbody>${rows
				.map(
					(row) =>
						`<tr><td>${area.esc(
							head === __("Profession")
								? TcKsnkCompliance.professionLabel(row.key)
								: row.key
						)}</td><td class="tck-num">${area.esc(row.total)}</td><td>${area.dot(
							row.sample_note ? "warn" : "pass",
							row.rate_label || ""
						)}</td><td class="tck-num">${area.esc(
							TcFlowKsnk.percent(row.technique_rate)
						)}</td></tr>`
				)
				.join("")}</tbody></table></section>`;
		return `<div class="tck-two">${table(
			__("Hand hygiene by moment"),
			data.moment || [],
			__("Moment")
		)}${table(
			__("Hand hygiene by profession"),
			data.profession || [],
			__("Profession")
		)}</div>`;
	},

	// đề nghị mở NC: bảng gọn, mỗi phiếu một dòng có chấm trạng thái (không khối đỏ — đây không phải lỗi chặn)
	pendingHtml(area, st) {
		const board = st.board;
		const rows = board.pending || [];
		if (!board.can_decide || !rows.length) return "";
		const failed = (row) =>
			(row.failed_items || [])
				.map((item) => `${item.question}${item.note ? ` (${item.note})` : ""}`)
				.join("; ");
		const body = rows
			.map((row) => {
				const asking = st.dismiss === row.name;
				const actions = asking
					? ""
					: `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="nc-open" data-name="${area.esc(
							row.name
					  )}">${area.esc(__("Open non-conformance"))}</button>
					<button type="button" class="tlw-link" data-k="nc-ask" data-name="${area.esc(
						row.name
					)}">${area.esc(__("Do not open (give reason)"))}</button>`;
				const reason = asking
					? `<tr class="tlw-sel"><td colspan="5"><div class="tlw-row">${area.input(
							`reason:${row.name}`,
							(st.form || {})[`reason:${row.name}`],
							`type="text" placeholder="${area.esc(
								__("Reason for not opening a non-conformance")
							)}"`
					  )}<div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="nc-back">${area.esc(
							__("Back")
					  )}</button><button type="button" class="tcf-btn" data-k="nc-dismiss" data-name="${area.esc(
							row.name
					  )}">${area.esc(__("Confirm"))}</button></div></div></td></tr>`
					: "";
				return `<tr><td><span class="tcf-mono">${area.esc(
					row.name
				)}</span><br><small>${area.esc(
					area.day(row.audit_date)
				)}</small></td><td>${area.esc(row.department)}<br><small>${area.esc(
					row.template_title || row.template_code
				)}</small></td><td>${area.dot(
					"fail",
					__("Critical item failed")
				)}<br><small>${area.esc(failed(row))}</small></td><td>${area.dot(
					"warn",
					__("Waiting for a decision")
				)}</td><td class="tck-row-actions">${actions}</td></tr>${reason}`;
			})
			.join("");
		return `<section class="tck-sec"><h3 class="tck-h">${area.esc(
			__("Suggested non-conformances ({0})", [rows.length])
		)}</h3><table class="tlw-table tck-nc"><thead><tr><th>${area.esc(
			__("Audit")
		)}</th><th>${area.esc(__("Department"))}</th><th>${area.esc(
			__("Reason")
		)}</th><th>${area.esc(
			__("Status")
		)}</th><th></th></tr></thead><tbody>${body}</tbody></table>
		<p class="tlw-hint">${area.esc(
			__(
				"Only the head of infection control and IC staff decide. Score and failed items are sent to the department automatically when the audit is posted."
			)
		)}</p></section>`;
	},

	recentHtml(area, rows) {
		if (!rows.length) return "";
		return `<section class="tck-sec"><h3 class="tck-h">${area.esc(
			__("Latest posted audits")
		)}</h3><table class="tlw-table"><thead><tr><th>${area.esc(__("Audit"))}</th><th>${area.esc(
			__("Date")
		)}</th><th>${area.esc(__("Department"))}</th><th>${area.esc(
			__("Template")
		)}</th><th>${area.esc(__("Result"))}</th><th>${area.esc(
			__("Non-conformance")
		)}</th></tr></thead><tbody>${rows
			.map((row) => {
				const label = TcFlowKsnk.resultLabel({
					result: row.result,
					critical: row.critical_failed,
				});
				return `<tr><td class="tcf-mono">${area.esc(row.name)}</td><td>${area.esc(
					area.day(row.audit_date)
				)}</td><td>${area.esc(row.department)}</td><td>${area.esc(
					row.template_title || row.template_code
				)}</td><td>${area.dot(label.tone, label.label)}${
					row.score_pct === null || row.score_pct === undefined
						? ""
						: ` · ${area.esc(TcFlowKsnk.percent(row.score_pct))}`
				}</td><td>${
					row.nc_name
						? `<span class="tcf-mono">${area.esc(row.nc_name)}</span>`
						: area.esc(row.nc_status ? __(row.nc_status, null, "Audit Session") : "")
				}</td></tr>`;
			})
			.join("")}</tbody></table></section>`;
	},

	async act(area, action, el, st) {
		if (action === "filter") {
			const data = new FormData(el);
			st.filters = Object.fromEntries(data.entries());
			return this.load(area, st);
		}
		st.notice = null;
		if (action === "nc-ask") st.dismiss = el.dataset.name;
		else if (action === "nc-back") st.dismiss = null;
		else if (action === "nc-open" || action === "nc-dismiss") {
			const name = el.dataset.name;
			const reason = String((st.form || {})[`reason:${name}`] || "").trim();
			if (action === "nc-dismiss" && !reason) {
				st.notice = {
					title: __("Reason required"),
					reason: __("No reason was given for not opening a non-conformance."),
					action: __("Enter why no non-conformance is needed."),
				};
				return area.refresh();
			}
			const outcome =
				action === "nc-open"
					? await area.send(st, TCK_AUDIT.openNc, { session: name })
					: await area.send(st, TCK_AUDIT.dismissNc, { session: name, reason });
			if (!outcome.ok) {
				st.notice = outcome.error;
				return area.refresh();
			}
			st.dismiss = null;
			await this.load(area, st);
			st.notice = {
				tone: "pass",
				title:
					action === "nc-open"
						? __("Non-conformance {0} opened for audit {1}", [
								outcome.data.incident,
								name,
						  ])
						: __("No non-conformance for audit {0}; the reason is in the audit log", [
								name,
						  ]),
			};
			area.reloadCounts();
		}
		area.refresh();
	},
};

// ================= 5. Hóa chất & thuê ngoài (SCR-54; AC-116-9) =================
window.TcKsnkPanels["hoa-chat"] = {
	async load(area, st, keepNotice) {
		st.state = "loading";
		if (!keepNotice) st.notice = null;
		area.refresh();
		const args = {};
		if (st.year) args.year = st.year;
		if (st.quarter) args.quarter = st.quarter;
		const outcome = await area.get(TCK_CHEM.overview, args);
		if (!outcome.ok) {
			st.state = "error";
			st.error = outcome.error;
			return area.refresh();
		}
		st.state = "ready";
		st.data = outcome.data;
		st.year = st.data.year;
		st.quarter = st.data.quarter;
		area.refresh();
	},

	quarters(st) {
		const now = new Date();
		let year = now.getFullYear();
		let quarter = Math.floor(now.getMonth() / 3) + 1;
		const out = [];
		for (let index = 0; index < 8; index += 1) {
			out.push([`${year}-${quarter}`, __("Quarter {0}/{1}", [quarter, year])]);
			quarter -= 1;
			if (!quarter) {
				quarter = 4;
				year -= 1;
			}
		}
		return out;
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		const data = st.data;
		return `${area.msgHtml(st.notice)}
		<div class="tlw-row tck-filters">${area.field(
			__("Period"),
			`<select class="tcf-select" data-f="quarter">${this.quarters(st)
				.map(
					([key, label]) =>
						`<option value="${key}"${
							key === `${st.year}-${st.quarter}` ? " selected" : ""
						}>${area.esc(label)}</option>`
				)
				.join("")}</select>`
		)}<div class="tlw-actions">${
			data.can_import
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="panel" data-panel="import" aria-pressed="${String(
						st.panel === "import"
				  )}">${area.esc(__("Import pharmacy file"))}</button>`
				: ""
		}${
			data.can_write
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="panel" data-panel="manual" aria-pressed="${String(
						st.panel === "manual"
				  )}">${area.esc(__("Manual entry (with source)"))}</button>`
				: ""
		}</div></div>
		${st.panel === "manual" ? this.manualHtml(area, st) : ""}
		${st.panel === "import" ? this.importHtml(area, st) : ""}
		${this.awaitingHtml(area, st)}
		${this.summaryHtml(area, data.summary || {})}
		${this.vendorsHtml(area, data)}
		<div class="tlw-actions"><a class="tcf-btn tcf-btn-secondary" href="${area.esc(
			data.report
		)}" target="_blank" rel="noopener">${area.esc(
			__("Open the report to export Excel / PDF")
		)}</a></div>`;
	},

	summaryHtml(area, summary) {
		const rows = summary.departments || [];
		const total = summary.total || { litres: {} };
		const cells = (litres) =>
			TCK_CHEM_TYPES.map(
				([key]) =>
					`<td class="tck-num">${area.esc(
						TcFlowKsnk.number((litres || {})[key]) || "0"
					)}</td>`
			).join("");
		const per = (value) =>
			value === null || value === undefined ? __("No census") : TcFlowKsnk.number(value);
		return `<section class="tck-sec"><h3 class="tck-h">${area.esc(
			__("IC chemicals by department (litres)")
		)}</h3>${
			rows.length
				? `<table class="tlw-table"><thead><tr><th>${area.esc(
						__("Department")
				  )}</th>${TCK_CHEM_TYPES.map(
						([, label]) => `<th class="tck-num">${area.esc(__(label))}</th>`
				  ).join("")}<th class="tck-num">${area.esc(
						__("Hand rub per 1,000 patient-days")
				  )}</th><th>${area.esc(__("Source"))}</th></tr></thead><tbody>${rows
						.map(
							(row) =>
								`<tr><td>${area.esc(row.department_name)}</td>${cells(
									row.litres
								)}<td class="tck-num">${area.esc(
									per(row.hand_rub_per_1000)
								)}</td><td>${(row.sources || [])
									.map((source) =>
										area.dot("info", TcKsnkCompliance.sourceLabel(source))
									)
									.join(" ")}${
									row.awaiting ? ` ${area.dot("warn", __("Choose source"))}` : ""
								}</td></tr>`
						)
						.join("")}<tr class="tck-total"><td>${area.esc(
						__("Whole hospital")
				  )}</td>${cells(total.litres)}<td class="tck-num">${area.esc(
						per(total.hand_rub_per_1000)
				  )}</td><td></td></tr></tbody></table>`
				: area.emptyHtml(__("No chemical consumption in this quarter."))
		}</section>`;
	},

	awaitingHtml(area, st) {
		const rows = [];
		(((st.data || {}).summary || {}).departments || []).forEach((dept) =>
			(dept.awaiting_items || []).forEach((item) => rows.push({ dept, item }))
		);
		if (!rows.length) return "";
		const can = st.data.can_write;
		return `<section class="tck-sec"><h3 class="tck-h">${area.esc(
			__("Items with two sources are not counted yet")
		)}</h3>${rows
			.map(({ dept, item }, index) => {
				const sources = item.sources || [];
				return `<div class="tlw-msg" data-tone="warn"><p class="tlw-msg-title">${area.esc(
					`${dept.department_name} · ${TcFlowKsnk.monthLabel(item.period)} · ${
						item.item_name || item.item
					}`
				)}</p><p>${area.esc(
					__("Sources: {0}", [
						sources.map((source) => TcKsnkCompliance.sourceLabel(source)).join(", "),
					])
				)}</p>${
					can
						? `<div class="tlw-row">${area.field(
								__("Keep source"),
								`<select class="tcf-select" data-f="keep:${index}">${sources
									.map(
										(source) =>
											`<option value="${area.esc(source)}">${area.esc(
												TcKsnkCompliance.sourceLabel(source)
											)}</option>`
									)
									.join("")}</select>`
						  )}${area.field(
								__("Reason"),
								area.input(
									`why:${index}`,
									(st.form || {})[`why:${index}`],
									'type="text"'
								)
						  )}</div>
						<div class="tlw-actions"><button type="button" class="tcf-btn" data-k="choose" data-index="${index}">${area.esc(
								__("Keep this source")
						  )}</button></div>`
						: ""
				}</div>`;
			})
			.join("")}</section>`;
	},

	awaitingRows(st) {
		const rows = [];
		(((st.data || {}).summary || {}).departments || []).forEach((dept) =>
			(dept.awaiting_items || []).forEach((item) => rows.push({ dept, item }))
		);
		return rows;
	},

	manualHtml(area, st) {
		const data = st.data;
		const form = st.form || {};
		const months = TcFlowKsnk.quarterPeriods(data.year, data.quarter).map((period) => [
			period,
			TcFlowKsnk.monthLabel(period),
		]);
		const departments = (area.page.departments || []).map((row) => [
			row.name,
			row.label || row.name,
		]);
		const items = (data.items || []).map((row) => [
			row.name,
			`${row.item_name} (${row.stock_uom})`,
		]);
		const preview = st.preview;
		return `<div class="tck-box"><h3 class="tck-h">${area.esc(
			__("Manual entry (with source)")
		)}</h3>
			<div class="tlw-row">${area.field(
				__("Month"),
				area.select("m_period", months, form.m_period || months[0][0])
			)}${area.field(
			__("Department"),
			area.select("m_department", departments, form.m_department, "")
		)}${area.field(__("Chemical"), area.select("m_item", items, form.m_item, ""))}${area.field(
			__("Quantity"),
			area.input("m_qty", form.m_qty, 'type="number" min="0" step="any"')
		)}</div>
			${area.field(
				__("Source of the figure"),
				area.input(
					"m_note",
					form.m_note,
					`type="text" placeholder="${area.esc(
						__("For example: pharmacy stock book of December")
					)}"`
				),
				true
			)}
			${
				preview
					? `<div class="tlw-msg" data-tone="${
							(preview.other_sources || []).length ? "warn" : "pass"
					  }"><p class="tlw-msg-title">${area.esc(
							__("Check before saving")
					  )}: ${area.esc(
							`${preview.department_name} · ${TcFlowKsnk.monthLabel(
								preview.period
							)} · ${preview.item_name} · ${TcFlowKsnk.number(preview.qty)} ${
								preview.uom
							}`
					  )} = ${area.esc(
							preview.litres === null || preview.litres === undefined
								? __("No litre conversion")
								: `${TcFlowKsnk.number(preview.litres)} L`
					  )}</p>${
							(preview.other_sources || []).length
								? `<p>${area.esc(
										__(
											"This month already has data from {0}; after saving, the item waits for a source to be chosen.",
											[
												preview.other_sources
													.map((source) =>
														TcKsnkCompliance.sourceLabel(source)
													)
													.join(", "),
											]
										)
								  )}</p>`
								: ""
					  }</div>`
					: ""
			}
			<div class="tlw-actions tck-end">${
				preview
					? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="m-edit">${area.esc(
							__("Edit")
					  )}</button><button type="button" class="tcf-btn" data-k="m-save">${area.esc(
							__("Confirm and save")
					  )}</button>`
					: `<button type="button" class="tcf-btn" data-k="m-check">${area.esc(
							__("Check the entry")
					  )}</button>`
			}</div></div>`;
	},

	importHtml(area, st) {
		const data = st.data;
		const imp = st.imp || {};
		const profiles = (data.profiles || []).map((row) => [
			row.name,
			`${row.name} (${row.file_format || ""})`,
		]);
		const check = imp.check;
		return `<div class="tck-box"><h3 class="tck-h">${area.esc(__("Import pharmacy file"))}</h3>
			<ol class="tck-steps"><li class="${imp.file_url ? "tck-done" : "tck-cur"}">${area.esc(
			__("Choose file")
		)}</li><li class="${check ? "tck-done" : imp.file_url ? "tck-cur" : ""}">${area.esc(
			__("Check each row")
		)}</li><li class="${check ? "tck-cur" : ""}">${area.esc(__("Save"))}</li></ol>
			<div class="tlw-row">${area.field(
				__("Column mapping profile"),
				area.select(
					"i_profile",
					profiles,
					(st.form || {}).i_profile || (profiles[0] && profiles[0][0]),
					""
				)
			)}${area.field(
			__("File"),
			`<input class="tcf-input" type="file" data-k-file="import" accept=".csv,.xlsx">${
				imp.file_name ? `<small class="tcf-mono">${area.esc(imp.file_name)}</small>` : ""
			}`
		)}</div>
			${imp.uploading ? `<p class="tlw-hint">${area.esc(__("Uploading the file..."))}</p>` : ""}
			${
				check
					? `<div class="tck-kpis"><span class="tck-kpi"><b>${area.esc(
							check.total
					  )}</b> ${area.esc(__("rows"))}</span><span class="tck-kpi"><b>${area.esc(
							check.valid
					  )}</b> ${area.esc(__("valid"))}</span><span class="tck-kpi"><b>${area.esc(
							check.existing
					  )}</b> ${area.esc(
							__("already imported, skipped")
					  )}</span><span class="tck-kpi"><b>${area.esc(
							(check.issues || []).length
					  )}</b> ${area.esc(__("errors"))}</span></div>${
							(check.issues || []).length
								? `<table class="tlw-table"><thead><tr><th class="tck-num">${area.esc(
										__("Row")
								  )}</th><th>${area.esc(__("Column"))}</th><th>${area.esc(
										__("Reason")
								  )}</th></tr></thead><tbody>${check.issues
										.slice(0, 50)
										.map(
											(issue) =>
												`<tr><td class="tck-num">${area.esc(
													issue.row
												)}</td><td class="tcf-mono">${area.esc(
													issue.field || ""
												)}</td><td>${area.esc(issue.reason)}</td></tr>`
										)
										.join("")}</tbody></table>`
								: ""
					  }`
					: ""
			}
			<div class="tlw-actions tck-end">${
				check
					? `<button type="button" class="tcf-btn" data-k="i-run"${
							check.valid ? "" : " disabled"
					  }>${area.esc(__("Save {0} valid rows", [check.valid]))}</button>`
					: `<button type="button" class="tcf-btn" data-k="i-check"${
							imp.file_url ? "" : " disabled"
					  }>${area.esc(__("Check the file"))}</button>`
			}</div></div>`;
	},

	vendorsHtml(area, data) {
		const rows = data.vendors || [];
		const state = (row) => {
			if (row.state === "Expired") return area.dot("fail", __("License expired"));
			if (row.state === "Expiring")
				return area.dot("warn", __("{0} days left", [row.days_left]));
			if (row.state === "Valid")
				return area.dot("pass", __("{0} days left", [row.days_left]));
			return area.dot("neutral", __("No license date"));
		};
		const unaudited = new Set(data.unaudited || []);
		return `<section class="tck-sec"><h3 class="tck-h">${area.esc(
			__("Outsourced service vendors")
		)}</h3>${
			rows.length
				? `<table class="tlw-table"><thead><tr><th>${area.esc(
						__("Vendor")
				  )}</th><th>${area.esc(__("Service"))}</th><th>${area.esc(
						__("License")
				  )}</th><th>${area.esc(__("Contract"))}</th><th>${area.esc(
						__("Last evaluation")
				  )}</th><th>${area.esc(__("Status"))}</th></tr></thead><tbody>${rows
						.map(
							(row) =>
								`<tr><td>${area.esc(
									row.supplier_name || row.name
								)}</td><td>${area.esc(
									__(row.tc_ic_service_type || "")
								)}</td><td><span class="tcf-mono">${area.esc(
									row.tc_license_no || "—"
								)}</span><br><small>${area.esc(
									area.day(row.tc_license_expiry)
								)}</small></td><td>${area.esc(
									row.tc_contract_from || row.tc_contract_to
										? `${area.day(row.tc_contract_from)} – ${area.day(
												row.tc_contract_to
										  )}`
										: "—"
								)}</td><td>${
									row.last_session
										? `<span class="tcf-mono">${area.esc(
												row.last_session.name
										  )}</span> · ${area.esc(
												TcFlowKsnk.percent(row.last_session.score_pct)
										  )}`
										: ""
								}${
									unaudited.has(row.name)
										? ` ${area.dot("warn", __("Not evaluated this quarter"))}`
										: ""
								}</td><td>${state(row)}</td></tr>`
						)
						.join("")}</tbody></table>`
				: area.emptyHtml(__("No outsourced service vendor."))
		}<p class="tlw-hint">${area.esc(
			__(
				"The system only warns and logs; stopping a contract is the hospital's decision. A vendor is evaluated with an audit of type Outsourced Service."
			)
		)}</p></section>`;
	},

	field(area, name, el, st) {
		if (name === "quarter") {
			const [year, quarter] = String(el.value).split("-");
			st.year = year;
			st.quarter = quarter;
			return this.load(area, st);
		}
		if (name.startsWith("m_")) st.preview = null;
		if (name === "i_profile") st.imp = { ...(st.imp || {}), check: null };
	},

	manualValues(st) {
		const form = st.form || {};
		const months = TcFlowKsnk.quarterPeriods(st.data.year, st.data.quarter);
		return {
			period: form.m_period || months[0],
			department: form.m_department || "",
			item: form.m_item || "",
			qty: form.m_qty || "",
			source_note: form.m_note || "",
		};
	},

	async act(area, action, el, st) {
		st.notice = null;
		if (action === "panel") {
			st.panel = st.panel === el.dataset.panel ? null : el.dataset.panel;
			return area.refresh();
		}
		if (action === "m-check") {
			const outcome = await area.send(st, TCK_CHEM.preview, {
				values: JSON.stringify(this.manualValues(st)),
			});
			if (!outcome.ok) st.notice = outcome.error;
			else st.preview = outcome.data.preview;
			return area.refresh();
		}
		if (action === "m-edit") {
			st.preview = null;
			return area.refresh();
		}
		if (action === "m-save") {
			const outcome = await area.send(st, TCK_CHEM.entry, {
				values: JSON.stringify(this.manualValues(st)),
				confirm: 1,
				client_ts: TcFlow.clientTs(),
			});
			if (!outcome.ok) {
				st.notice = outcome.error;
				return area.refresh();
			}
			const preview = st.preview || {};
			st.preview = null;
			st.form = { ...(st.form || {}), m_qty: "", m_note: "" };
			st.notice = {
				tone: "pass",
				title: __("Saved {0}", [outcome.data.name]),
				reason:
					outcome.data.duplicate_status && outcome.data.duplicate_status !== "None"
						? __("This month has two sources; choose the source to keep below.")
						: `${preview.department_name || ""} · ${TcFlowKsnk.monthLabel(
								preview.period
						  )} · ${preview.item_name || ""}`,
			};
			await this.load(area, st, true);
			return area.reloadCounts();
		}
		if (action === "choose") {
			const index = Number(el.dataset.index);
			const row = this.awaitingRows(st)[index];
			const form = st.form || {};
			const source = form[`keep:${index}`] || (row.item.sources || [])[0];
			const reason = String(form[`why:${index}`] || "").trim();
			if (!reason) {
				st.notice = {
					title: __("Reason required"),
					reason: __("No reason was given for the source kept."),
					action: __("Type why this source is kept, then choose again."),
				};
				return area.refresh();
			}
			const outcome = await area.send(st, TCK_CHEM.choose, {
				period: row.item.period,
				department: row.dept.department,
				item: row.item.item,
				source,
				reason,
				client_ts: TcFlow.clientTs(),
			});
			if (!outcome.ok) {
				st.notice = outcome.error;
				return area.refresh();
			}
			st.notice = {
				tone: "pass",
				title: __("Source {0} kept for {1}, {2}", [
					TcKsnkCompliance.sourceLabel(source),
					row.dept.department_name,
					TcFlowKsnk.monthLabel(row.item.period),
				]),
			};
			await this.load(area, st, true);
			return area.reloadCounts();
		}
		if (action === "i-check") {
			const imp = st.imp || {};
			const outcome = await area.send(st, TCK_CHEM.check, {
				kind: st.data.import_kind,
				file_url: imp.file_url,
				profile: (st.form || {}).i_profile || ((st.data.profiles || [])[0] || {}).name,
			});
			if (!outcome.ok) st.notice = outcome.error;
			else st.imp = { ...imp, check: outcome.data };
			return area.refresh();
		}
		if (action === "i-run") {
			const imp = st.imp || {};
			const outcome = await area.send(st, TCK_CHEM.run, {
				kind: st.data.import_kind,
				file_url: imp.file_url,
				profile: (st.form || {}).i_profile || ((st.data.profiles || [])[0] || {}).name,
				client_ts: TcFlow.clientTs(),
			});
			if (!outcome.ok) {
				st.notice = outcome.error;
				return area.refresh();
			}
			const batch = await area.send(st, TCK_CHEM.batch, { name: outcome.data.batch });
			const b = batch.ok
				? batch.data
				: { name: outcome.data.batch, status: outcome.data.status };
			st.imp = null;
			st.panel = null;
			st.notice = {
				tone: "pass",
				title:
					b.status === "Done"
						? __("Import {0}: {1} saved, {2} already existed, {3} errors.", [
								b.name,
								b.created,
								b.skipped,
								b.failed,
						  ])
						: __(
								"Import {0} is running in the background; reload the screen in a moment.",
								[b.name]
						  ),
			};
			await this.load(area, st, true);
			return area.reloadCounts();
		}
	},

	// chọn file nhập: tải lên riêng tư bằng /api/method/upload_file của phiên Desk, không dùng dialog của Frappe
	async upload(area, st, input) {
		const file = input.files && input.files[0];
		if (!file) return;
		st.imp = { uploading: true, file_name: file.name };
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
			st.imp = { file_url: data.message.file_url, file_name: file.name, check: null };
		} catch (error) {
			st.imp = null;
			st.notice = {
				title: __("File not uploaded"),
				reason: __("The file could not be uploaded to the server."),
				action: __("Check the connection and choose the file again."),
			};
		}
		area.refresh();
	},
};

window.TcKsnkCompliance = TcKsnkCompliance;
