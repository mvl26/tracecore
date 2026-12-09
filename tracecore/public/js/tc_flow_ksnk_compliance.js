/* global TcFlow, TcFlowKsnk */
// Khu Giám sát tuân thủ trên trang home (FEAT-116, A-173; AC-116-5..9; demo v2 docs/design-refs/A-173/demo-ksnk-v2.html).
// Mỗi màn một việc, làm theo bước: Ghi phiếu (thẻ → khoa → mẫu → chấm từng câu → kết quả), Vệ sinh tay (nghề → thời điểm
// → hành động, 2 chạm), Báo cáo (số lớn, thanh theo khoa, quyết định NC), Thiết lập (mẫu phiếu & lịch, hóa chất & thuê
// ngoài). Giữ đủ chức năng của SCR-52, SCR-51, SCR-50, SCR-53, SCR-54: ghi phiếu qua RPC trạm AUDIT bằng phiên thẻ trong
// khu; màn văn phòng gọi RPC Desk hiện có (tracecore.v1.audit.*, tracecore.v1.ic_chemical.*, tracecore.v1.imports.*).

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
	exportReport: "tracecore.v1.audit.export_compliance",
};
const TCK_CHEM = {
	overview: "tracecore.v1.ic_chemical.overview",
	preview: "tracecore.v1.ic_chemical.manual_preview",
	entry: "tracecore.v1.ic_chemical.manual_entry",
	choose: "tracecore.v1.ic_chemical.choose_source",
	cancel: "tracecore.v1.ic_chemical.cancel_entry", // A-176 (d)
	amend: "tracecore.v1.ic_chemical.amend_entry",
	check: "tracecore.v1.imports.check",
	run: "tracecore.v1.imports.run",
	batch: "tracecore.v1.imports.batch",
	exportReport: "tracecore.v1.ic_chemical.export_consumption",
};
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

	statusLabel(status) {
		const [tone, label] = TCK_TEMPLATE_STATUS[status] || ["neutral", status];
		return [tone, __(label, null, "Audit Template")];
	},

	// ---- A-176 (c): ngưỡng câu dạng số ----
	// số gõ theo quy ước Việt Nam: "8,5" = 8.5, "1.234,5" = 1234.5; trống → null; không đọc được → NaN
	decimal(text) {
		if (text === null || text === undefined) return null;
		if (typeof text === "number") return text;
		let value = String(text).replace(/\s/g, "");
		if (!value) return null;
		if (value.includes(",")) value = value.replace(/\./g, "").replace(",", ".");
		return /^[-+]?(\d+\.?\d*|\.\d+)$/.test(value) ? Number(value) : NaN;
	},

	// ngưỡng đã lưu (ô Data, số chuẩn "8.5"): rỗng = không đặt ngưỡng phía đó; "0" là ngưỡng bằng 0 thật
	bound(value) {
		const number = TcKsnkCompliance.decimal(value);
		return number === null || isNaN(number) ? null : number;
	},

	numText(value) {
		return String(value).replace(".", ",");
	},

	// dòng "khoảng hợp lệ" dưới câu số; không đặt ngưỡng → ""
	rangeText(item) {
		const low = TcKsnkCompliance.bound(item && item.min_value);
		const high = TcKsnkCompliance.bound(item && item.max_value);
		const text = TcKsnkCompliance.numText;
		if (low !== null && high !== null)
			return __("Valid range: {0} to {1}", [text(low), text(high)]);
		if (low !== null) return __("Valid range: at least {0}", [text(low)]);
		if (high !== null) return __("Valid range: at most {0}", [text(high)]);
		return "";
	},

	// ghép giá trị câu số (st.form["value:<mã>"]) vào danh sách câu trả lời gửi server
	withValues(template, answersJson, form) {
		const rows = JSON.parse(answersJson || "[]");
		((template && template.items) || []).forEach((item) => {
			if (item.answer_type !== "Number") return;
			const value = String((form || {})[`value:${item.item_code}`] || "").trim();
			if (!value) return;
			const row = rows.find((one) => one.item_code === item.item_code);
			if (row) row.value = value;
			else rows.push({ item_code: item.item_code, answer: "", note: "", value });
		});
		return JSON.stringify(rows);
	},

	// thanh bước của Ghi phiếu: ✓ cho bước đã qua, chữ đậm cho bước đang làm
	stepsHtml(area, current) {
		const names = [
			__("Department"),
			__("Template"),
			__("Answer questions"),
			__("Done", null, "KSNK"),
		];
		return `<ol class="tck-steps">${names
			.map((name, index) => {
				const number = index + 1;
				const cls = number < current ? "tck-done" : number === current ? "tck-cur" : "";
				return `<li class="${cls}"><i>${number < current ? "✓" : number}</i>${area.esc(
					name
				)}</li>`;
			})
			.join("")}</ol>`;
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

	// độ phủ kỳ này theo khoa (lịch giám sát) cho thanh dưới ô khoa; không đọc được thì không vẽ thanh
	async loadCoverage(area) {
		const shared = area.store.__coverage || (area.store.__coverage = {});
		if (shared.state) return;
		shared.state = "loading";
		const outcome = await area.get(TCK_AUDIT.schedules, {});
		const cells = {};
		if (outcome.ok)
			(outcome.data.schedules || []).forEach((row) =>
				(row.coverage || []).forEach((cell) => {
					const sum =
						cells[cell.department] ||
						(cells[cell.department] = { done: 0, target: 0 });
					sum.done += Math.min(Number(cell.done) || 0, Number(cell.target) || 0);
					sum.target += Number(cell.target) || 0;
				})
			);
		shared.state = "ready";
		shared.cells = cells;
		area.refresh();
	},

	context(area) {
		return (area.store.__audit || {}).context || null;
	},

	// khối đầu của hai màn ghi phiếu: thẻ → ngữ cảnh; trả HTML khi còn thiếu bước, null khi đã đủ
	gateHtml(area, st) {
		if (!area.card.session) return area.cardHtml(st);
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
		const cells = (area.store.__coverage || {}).cells || {};
		return `<div class="tck-tiles">${rows
			.map((row) => {
				const cell = cells[row.name];
				const meter =
					cell && cell.target
						? `<small>${area.esc(
								cell.done < cell.target
									? __("{0}/{1} audits this period · still missing", [
											cell.done,
											cell.target,
									  ])
									: __("{0}/{1} audits this period · complete", [
											cell.done,
											cell.target,
									  ])
						  )}</small><span class="tck-meter"><span style="width:${Math.round(
								(cell.done * 100) / cell.target
						  )}%"></span></span>`
						: "";
				return `<button type="button" class="tck-tile" data-k="dept" data-dept="${area.esc(
					row.name
				)}"><b>${area.esc(row.department_name || row.name)}</b>${meter}</button>`;
			})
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

	ownerLeft(area) {
		area.card.logout();
		area.store.__audit = {};
		area.refresh();
	},
};

// ================= 1. Ghi phiếu giám sát (SCR-52; AC-116-5): thẻ → khoa → mẫu → từng câu → kết quả =================
window.TcKsnkPanels["ghi-phieu"] = {
	load(area) {
		TcKsnkCompliance.loadContext(area);
		TcKsnkCompliance.loadCoverage(area);
	},

	template(area, st) {
		const context = TcKsnkCompliance.context(area) || {};
		return (context.templates || []).find((row) => row.name === st.template) || null;
	},

	html(area, st) {
		const gate = TcKsnkCompliance.gateHtml(area, st);
		if (gate) return gate + area.msgHtml(st.notice);
		const context = TcKsnkCompliance.context(area);
		const head = area.whoHtml();
		if (st.result)
			return head + TcKsnkCompliance.stepsHtml(area, 4) + this.resultHtml(area, st);
		if (!st.department)
			return `${head}${TcKsnkCompliance.stepsHtml(area, 1)}${area.msgHtml(
				st.notice
			)}<div><h2 class="tck-h2">${area.esc(
				__("Which department are you auditing?")
			)}</h2><p class="tck-lead">${area.esc(
				__(
					"The bar under each department is the number of audits done this period against the target."
				)
			)}</p></div>${TcKsnkCompliance.departmentTiles(area, st, context)}`;
		const template = this.template(area, st);
		if (!template)
			return head + TcKsnkCompliance.stepsHtml(area, 2) + this.pickHtml(area, st, context);
		return (
			head + TcKsnkCompliance.stepsHtml(area, 3) + this.formHtml(area, st, context, template)
		);
	},

	pickHtml(area, st, context) {
		const tile = (row, by) =>
			`<button type="button" class="tck-tile" data-k="${
				by ? "tpl-hh" : "tpl"
			}" data-tpl="${area.esc(row.name)}"><b>${area.esc(row.title)}</b><small>${area.esc(
				by
					? __("By opportunity — opens Hand hygiene")
					: __("{0} questions · {1}", [
							(row.items || []).length,
							row.scoring_method === "All or None"
								? __("All or none")
								: __("Weighted score"),
					  ])
			)}</small></button>`;
		const scored = (context.templates || []).map((row) => tile(row, false));
		const hygiene = (context.opportunity_templates || []).map((row) => tile(row, true));
		return `${area.msgHtml(
			st.notice
		)}<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			__("Choose the template")
		)}</h2><p class="tck-lead">${area.esc(
			TcKsnkCompliance.departmentName(context, st.department)
		)}</p></div>
			<button type="button" class="tck-link" data-k="back-dept">${area.esc(
				__("Change department")
			)}</button></div>
			${
				scored.length || hygiene.length
					? `<div class="tck-tiles">${scored.join("")}${hygiene.join("")}</div>`
					: area.emptyHtml(
							__(
								"No approved template is in effect. R01 approves templates in Templates and schedules."
							)
					  )
			}`;
	},

	// đợt thiết bị / vùng vệ sinh / đơn vị suất ăn: bắt buộc với một số loại mẫu, hỏi ngay trên câu hỏi
	extrasHtml(area, st, context, template) {
		const form = st.form || {};
		const choices = (rows, name, value) =>
			`<div class="tck-chips">${rows
				.map(
					([key, label]) =>
						`<button type="button" class="tck-chip" data-k="choose" data-name="${area.esc(
							name
						)}" data-value="${area.esc(key)}" aria-pressed="${String(
							key === value
						)}">${label}</button>`
				)
				.join("")}</div>`;
		const out = [];
		const device = TcFlowKsnk.bundleDevice(template);
		if (device) {
			const rows = (context.episodes || [])
				.filter((row) => row.department === st.department && row.device_type === device)
				.map((row) => [
					row.name,
					`<span class="tcf-mono">${area.esc(
						row.patient_code_masked || ""
					)}</span> · ${area.esc(__(row.device_type))}`,
				]);
			out.push(
				`<div class="tck-ask"><b>${area.esc(__("Device episode"))}</b>${
					rows.length
						? choices(rows, "device_episode", form.device_episode)
						: area.emptyHtml(
								__(
									"No open {0} episode in this department. Open the episode on the census screen first.",
									[__(device).toLowerCase()]
								)
						  )
				}</div>`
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
				`<div class="tck-ask"><b>${area.esc(__("Cleaning zone"))}</b>${
					rows.length
						? choices(rows, "environment_zone", form.environment_zone)
						: area.emptyHtml(__("This department has no cleaning zone."))
				}${
					template.audit_type === "Infrastructure"
						? area.field(
								__("Next inspection due (empty = template interval)"),
								area.input("next_due", form.next_due, 'type="date"')
						  )
						: ""
				}</div>`
			);
		}
		if (TcFlowKsnk.foodAudit(template)) {
			const rows = (context.caterers || []).map((row) => [
				row.name,
				area.esc(row.supplier_name || row.name),
			]);
			rows.push(["", area.esc(__("Hospital kitchen"))]);
			out.push(
				`<div class="tck-ask"><b>${area.esc(
					__("Catering vendor or kitchen")
				)}</b>${choices(
					rows,
					"supplier",
					form.supplier_chosen ? form.supplier || "" : null
				)}</div>`
			);
		}
		return out.join("");
	},

	// một câu một màn: 3 nút lớn, chọn xong tự sang câu sau; Không đạt thì ghi chú ngay dưới
	questionHtml(area, st, template, context) {
		const items = template.items || [];
		const index = Math.min(st.qi || 0, items.length - 1);
		const item = items[index];
		if (!item) return area.emptyHtml(__("This template has no question."));
		const answers = st.answers || {};
		const value = answers[item.item_code];
		const scored = item.answer_type === "Pass/Fail";
		const note = (st.form || {})[`note:${item.item_code}`] || "";
		const button = (answer, cls, mark, label) =>
			`<button type="button" class="${cls}" data-k="answer" data-item="${area.esc(
				item.item_code
			)}" data-answer="${answer}" aria-pressed="${String(
				value === answer
			)}"><span aria-hidden="true">${mark}</span>${area.esc(label)}</button>`;
		const dots = items
			.map((row, at) => {
				const a = answers[row.item_code];
				const cls = a === "Pass" ? "p" : a === "Fail" ? "f" : a === "N/A" ? "x" : "";
				return `<button type="button" class="${cls}${
					at === index ? " on" : ""
				}" data-k="go" data-index="${at}" aria-label="${area.esc(
					__("Question {0}", [at + 1])
				)}">${at + 1}</button>`;
			})
			.join("");
		return `<div class="tck-q1">
			<span class="tck-q1-count">${area.esc(
				__("Question {0} of {1} · {2} · {3}", [
					index + 1,
					items.length,
					template.title,
					TcKsnkCompliance.departmentName(context, st.department),
				])
			)}</span>
			<div class="tck-q1-text">${area.esc(item.question)}</div>
			${
				item.is_critical
					? `<div><span class="tck-crit">⚠ ${area.esc(__("Critical item"))}</span></div>`
					: ""
			}
			${item.guidance ? `<p class="tlw-hint">${area.esc(item.guidance)}</p>` : ""}
			${item.answer_type === "Number" ? this.numberHtml(area, st, item) : ""}
			${
				scored
					? `<div class="tck-ans">${button(
							"Pass",
							"yes",
							"✓",
							__("Pass", null, "Audit Session")
					  )}${button("Fail", "no", "✕", __("Fail", null, "Audit Session"))}${button(
							"N/A",
							"na",
							"—",
							__("N/A", null, "Audit Answer")
					  )}</div>`
					: ""
			}
			${
				value === "Fail" || !scored
					? area.input(
							`note:${item.item_code}`,
							note,
							`type="text" placeholder="${area.esc(
								value === "Fail"
									? __("Why it failed (required)")
									: __("Note", null, "KSNK")
							)}"`,
							value === "Fail" ? "tck-note-fail" : ""
					  )
					: ""
			}
			<div class="tck-dots">${dots}</div></div>`;
	},

	// A-176 (c): câu dạng số có ô giá trị (nhận dấu phẩy thập phân) và dòng khoảng hợp lệ nếu mẫu đặt ngưỡng
	numberHtml(area, st, item) {
		const range = TcKsnkCompliance.rangeText(item);
		return `${area.field(
			__("Value", null, "Audit Answer"),
			area.input(
				`value:${item.item_code}`,
				(st.form || {})[`value:${item.item_code}`],
				`type="text" inputmode="decimal" autocomplete="off" placeholder="${area.esc(
					__("For example: 8,5")
				)}"`
			)
		)}${range ? `<p class="tlw-hint">${area.esc(range)}</p>` : ""}`;
	},

	formHtml(area, st, context, template) {
		const form = st.form || {};
		const items = template.items || [];
		const answers = st.answers || {};
		const missing = TcFlowKsnk.missing(template, answers).length;
		const done = items.length - missing;
		const index = st.qi || 0;
		const isLast = index >= items.length - 1;
		const current = items[index];
		const freeText = current && current.answer_type !== "Pass/Fail";
		return `<div class="tck-progress"><span style="width:${
			items.length ? Math.round((done * 100) / items.length) : 0
		}%"></span></div>
		${this.extrasHtml(area, st, context, template)}
		${this.questionHtml(area, st, template, context)}
		<details class="tck-more"${st.more ? " open" : ""}><summary data-k="more">${area.esc(
			__("More details (optional): audit mode, location, observed person")
		)}</summary>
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
				${area.field(
					__("Employee ID of the observed person (optional)"),
					area.input(
						"subject_employee",
						form.subject_employee,
						'type="text" placeholder="HR-EMP-…"',
						"tcf-mono"
					)
				)}
			</div>
			<div class="tlw-field"><span>${area.esc(
				__("Profession of the observed person")
			)}</span><div class="tck-chips">${(context.professions || TCK_PROFESSIONS)
			.map(
				(role) =>
					`<button type="button" class="tck-chip" data-k="seg" data-name="subject_role" data-value="${area.esc(
						role
					)}" aria-pressed="${String(form.subject_role === role)}">${area.esc(
						TcKsnkCompliance.professionLabel(role)
					)}</button>`
			)
			.join("")}</div></div></details>
		${area.msgHtml(st.notice)}
		<div class="tck-bottom">
			<button type="button" class="tcf-btn tcf-btn-secondary" data-k="prev"${
				index ? "" : " disabled"
			}>‹ ${area.esc(__("Previous question"))}</button>
			<button type="button" class="tck-link" data-k="cancel">${area.esc(__("Change template"))}</button>
			<span class="tck-sp"></span>
			${
				!missing
					? `<button type="button" class="tcf-btn" data-k="post"${
							st.busy ? " disabled" : ""
					  }>${area.esc(st.busy ? __("Posting...") : __("Post the audit"))}</button>`
					: freeText && !isLast
					? `<button type="button" class="tcf-btn" data-k="next">${area.esc(
							__("Next question")
					  )} ›</button>`
					: `<span class="tlw-hint">${area.esc(
							__("{0}/{1} answered — choose an answer to go to the next question", [
								done,
								items.length,
							])
					  )}</span>`
			}</div>`;
	},

	resultHtml(area, st) {
		const result = st.result;
		const label = TcFlowKsnk.resultLabel({
			result: result.result,
			critical: result.critical_failed,
		});
		const tone =
			result.result === "Fail" ? "fail" : result.result === "Pass" ? "pass" : "neutral";
		return `<div class="tck-result"><div class="tck-ring" data-tone="${tone}">${area.esc(
			result.score_pct === null || result.score_pct === undefined
				? "—"
				: TcFlowKsnk.percent(result.score_pct)
		)}</div>
			<div class="tck-result-t"><h2 class="tck-h2">${area.esc(label.label)}</h2>
			<p class="tck-lead">${area.esc(
				__("Audit {0} posted · {1}", [result.name, result.department_name])
			)}</p>
			<p class="tlw-hint">${area.esc(
				result.critical_failed
					? __(
							"Feedback was sent to the department. A critical item failed: the head of infection control decides on a non-conformance."
					  )
					: __(
							"Feedback was sent to the department head and the department network member."
					  )
			)}</p>
			<div class="tlw-actions"><button type="button" class="tcf-btn" data-k="next-same">${area.esc(
				__("Next audit — same department")
			)}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="next-other">${area.esc(
			__("Another department")
		)}</button></div></div></div>`;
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
		st.qi = 0;
		st.more = false;
	},

	act(area, action, el, st) {
		if (action === "card-login")
			return area.cardLogin(el, st, () => TcKsnkCompliance.loadContext(area, true));
		if (action === "card-logout") return TcKsnkCompliance.ownerLeft(area);
		if (action === "ctx-reload") return TcKsnkCompliance.loadContext(area, true);
		if (action === "more") {
			st.more = !st.more;
			return;
		}
		st.notice = null;
		const template = this.template(area, st);
		const items = (template && template.items) || [];
		if (action === "dept") st.department = el.dataset.dept;
		else if (action === "back-dept") {
			st.department = null;
			this.reset(st);
		} else if (action === "tpl") {
			this.reset(st);
			st.template = el.dataset.tpl;
			st.form = { mode: "Announced", started_at: TcFlow.clientTs() };
		} else if (action === "tpl-hh") {
			// mẫu "Theo cơ hội" chấm ở tab Vệ sinh tay (SCR-51) với cùng khoa
			const hh = area.st("ve-sinh-tay");
			hh.department = st.department;
			hh.template = el.dataset.tpl;
			return area.go("ve-sinh-tay");
		} else if (action === "cancel") this.reset(st);
		else if (action === "answer") {
			st.answers = st.answers || {};
			st.answers[el.dataset.item] = el.dataset.answer;
			// Đạt / Không áp dụng: sang câu sau; Không đạt: ở lại để ghi chú
			if (el.dataset.answer !== "Fail" && (st.qi || 0) < items.length - 1) {
				st.qi = (st.qi || 0) + 1;
				area.animate = true;
			}
		} else if (action === "go") st.qi = Number(el.dataset.index) || 0;
		else if (action === "prev") st.qi = Math.max(0, (st.qi || 0) - 1);
		else if (action === "next") st.qi = Math.min(items.length - 1, (st.qi || 0) + 1);
		else if (action === "choose") {
			st.form = st.form || {};
			const name = el.dataset.name;
			const value = el.dataset.value;
			if (name === "supplier") {
				st.form.supplier = value;
				st.form.supplier_chosen = true;
			} else st.form[name] = st.form[name] === value ? "" : value;
		} else if (action === "next-same") {
			st.result = null;
			this.reset(st);
		} else if (action === "next-other") {
			st.result = null;
			st.department = null;
			this.reset(st);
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
			// đưa người dùng tới đúng câu cần sửa
			const codes = ((template && template.items) || []).map((item) => item.item_code);
			const target =
				problem.code === "AUDIT_FAIL_NOTE_REQUIRED"
					? TcFlowKsnk.failWithoutNote(template, answers, notes)[0]
					: problem.code === "AUDIT_ANSWER_MISSING"
					? TcFlowKsnk.missing(template, answers)[0]
					: null;
			if (target) st.qi = codes.indexOf(target);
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
		args.answers = TcKsnkCompliance.withValues(template, args.answers, form); // A-176 (c)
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
		st.result = {
			...response,
			department_name: TcKsnkCompliance.departmentName(context, st.department),
		};
		this.reset(st);
		area.animate = true;
		area.refresh();
		area.reloadCounts();
		area.store.__coverage = null;
		TcKsnkCompliance.loadCoverage(area);
	},
};

// ================= 2. Vệ sinh tay theo cơ hội (SCR-51; AC-116-6): nghề → thời điểm → hành động =================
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
		const gate = TcKsnkCompliance.gateHtml(area, st);
		if (gate) return gate + area.msgHtml(st.notice);
		const context = TcKsnkCompliance.context(area);
		const head = area.whoHtml() + area.msgHtml(st.notice);
		if (!st.department)
			return `${head}<div><h2 class="tck-h2">${area.esc(
				__("Hand hygiene in which department?")
			)}</h2></div>${TcKsnkCompliance.departmentTiles(area, st, context)}`;
		const template = this.template(area, st);
		if (!template) {
			const rows = this.templates(area);
			return `${head}<div><h2 class="tck-h2">${area.esc(
				__("Hand hygiene template")
			)}</h2></div>${
				rows.length
					? `<div class="tck-tiles">${rows
							.map(
								(row) =>
									`<button type="button" class="tck-tile" data-k="tpl" data-tpl="${area.esc(
										row.name
									)}"><b>${area.esc(
										row.title
									)}</b><small class="tcf-mono">${area.esc(
										`${row.template_code} · V${row.version_no}`
									)}</small></button>`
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
		const chosen = Boolean(form.moment);
		const role = form.role || "Nurse";
		const toggle = (name, label) =>
			`<button type="button" class="tck-chip" data-k="toggle" data-name="${name}" aria-pressed="${String(
				form[name] === "1"
			)}">${area.esc(label)}</button>`;
		const recorded = rows
			.slice()
			.reverse()
			.map((row) => {
				const tail =
					row.state === "retry"
						? ` · ${__("Not sent")}`
						: row.state === "pending"
						? ` · ${__("Sending", null, "KSNK")}`
						: "";
				return `<span class="${row.action === "Missed" ? "m" : ""}${
					row.state === "sent" ? "" : " w"
				}">${area.esc(
					`${row.moment} · ${TcKsnkCompliance.professionLabel(
						row.role
					)} · ${TcKsnkCompliance.actionLabel(row.action)}${tail}`
				)}</span>`;
			})
			.join("");
		return `<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			__("Hand hygiene")
		)}</h2><p class="tck-lead">${area.esc(
			`${TcKsnkCompliance.departmentName(context, st.department)} · ${template.title}`
		)}${
			rows.length
				? ""
				: ` · <button type="button" class="tck-link" data-k="back-dept">${area.esc(
						__("Change department")
				  )}</button>`
		}</p></div>
			<div class="tck-tally"><span><b>${area.esc(stats.total)}</b> ${area.esc(
			__("opportunities")
		)}</span><span><b>${area.esc(TcFlowKsnk.percent(stats.rate))}</b> ${area.esc(
			__("compliance")
		)}</span></div></div>
		<div><h3 class="tck-h">1 · ${area.esc(__("Who is observed?"))}</h3><div class="tck-chips">${(
			context.professions || TCK_PROFESSIONS
		)
			.map(
				(value) =>
					`<button type="button" class="tck-chip" data-k="seg" data-name="role" data-value="${area.esc(
						value
					)}" aria-pressed="${String(role === value)}">${area.esc(
						TcKsnkCompliance.professionLabel(value)
					)}</button>`
			)
			.join("")}</div></div>
		<div><h3 class="tck-h">2 · ${area.esc(__("Which moment?"))}</h3><div class="tck-moments">${moments
			.map(
				(row) =>
					`<button type="button" data-k="moment" data-moment="${area.esc(
						row.moment
					)}" aria-pressed="${String(form.moment === row.moment)}"><b>${area.esc(
						row.moment
					)}</b><small>${area.esc(row.label || "")}</small></button>`
			)
			.join("")}</div></div>
		<div><h3 class="tck-h">3 · ${area.esc(__("What did they do?"))}</h3>
			<div class="tck-chips">${toggle("technique", __("Correct technique"))}${toggle(
			"glove",
			__("Gloves instead of hand hygiene")
		)}</div>
			<div class="tck-hhact">${TCK_HH_ACTIONS.map(
				(key) =>
					`<button type="button" class="${
						key === "Missed" ? "miss" : "ok"
					}" data-k="hh" data-action-value="${area.esc(key)}"${
						chosen ? "" : " disabled"
					}>${area.esc(TcKsnkCompliance.actionLabel(key))}</button>`
			).join("")}</div>
			<p class="tlw-hint">${area.esc(
				chosen
					? __("Tapping the action records it at once; then choose the next moment.")
					: __("Choose the moment first.")
			)}</p></div>
		${
			rows.length
				? `<div><h3 class="tck-h">${area.esc(
						__("Recorded")
				  )}</h3><div class="tck-log">${recorded}</div></div>`
				: ""
		}
		<details class="tck-more"${st.more ? " open" : ""}><summary data-k="more">${area.esc(
			__("More details (optional): audit mode, location, observed person")
		)}</summary><div class="tlw-row">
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
			${area.field(
				__("Employee ID of the observed person (optional)"),
				area.input(
					"subject",
					form.subject,
					'type="text" placeholder="HR-EMP-…"',
					"tcf-mono"
				)
			)}</div></details>
		<div class="tck-bottom"><span class="tck-sp"></span>${
			rows.some((row) => row.state === "retry")
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="resend">${area.esc(
						__("Send again ({0})", [waiting])
				  )}</button>`
				: ""
		}<button type="button" class="tcf-btn" data-k="hh-post"${
			st.busy || !rows.length ? " disabled" : ""
		}>${area.esc(__("Finish and post ({0} opportunities)", [rows.length]))}</button></div>`;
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
		if (action === "card-logout") return TcKsnkCompliance.ownerLeft(area);
		if (action === "ctx-reload") return TcKsnkCompliance.loadContext(area, true);
		if (action === "more") {
			st.more = !st.more;
			return;
		}
		st.notice = null;
		st.form = st.form || {};
		if (!st.form.role) st.form.role = "Nurse";
		if (action === "dept") st.department = el.dataset.dept;
		else if (action === "back-dept") {
			st.department = null;
			st.template = null;
		} else if (action === "tpl") st.template = el.dataset.tpl;
		else if (action === "moment")
			st.form.moment = st.form.moment === el.dataset.moment ? "" : el.dataset.moment;
		else if (action === "toggle")
			st.form[el.dataset.name] = st.form[el.dataset.name] === "1" ? "0" : "1";
		else if (action === "hh") return this.record(area, st, el.dataset.actionValue);
		else if (action === "resend") return this.resend(area, st);
		else if (action === "hh-post") return this.post(area, st);
		area.refresh();
	},

	record(area, st, action) {
		const context = TcKsnkCompliance.context(area) || {};
		const template = this.template(area, st);
		const form = st.form || {};
		if (!TCK_HH_ACTIONS.includes(action)) return;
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
		// thời điểm, kỹ thuật, găng chọn lại cho cơ hội kế; nghề nghiệp giữ nguyên để cơ hội kế chỉ còn 2 chạm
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

// ================= 3. Báo cáo tuân thủ & NC (SCR-53; AC-116-8): số lớn, thanh theo khoa, quyết định NC =================
const TcKsnkReport = {
	pad: (value) => String(value).padStart(2, "0"),

	iso(date) {
		return `${date.getFullYear()}-${TcKsnkReport.pad(date.getMonth() + 1)}-${TcKsnkReport.pad(
			date.getDate()
		)}`;
	},

	// kỳ nhanh: tháng này, tháng trước, quý này (theo ngày của máy người dùng)
	period(key, now = new Date()) {
		const y = now.getFullYear();
		const m = now.getMonth();
		if (key === "last")
			return {
				from_date: TcKsnkReport.iso(new Date(y, m - 1, 1)),
				to_date: TcKsnkReport.iso(new Date(y, m, 0)),
			};
		if (key === "quarter")
			return {
				from_date: TcKsnkReport.iso(new Date(y, m - (m % 3), 1)),
				to_date: TcKsnkReport.iso(now),
			};
		return { from_date: TcKsnkReport.iso(new Date(y, m, 1)), to_date: TcKsnkReport.iso(now) };
	},

	// tỷ lệ đạt theo khoa gộp mọi mẫu: phiếu đạt / phiếu có kết quả; "chưa đủ mẫu" khi một mẫu của khoa thiếu cỡ mẫu.
	// Dòng vệ sinh tay đếm theo cơ hội (BRU-AUD-002) nên không cộng vào số phiếu; vệ sinh tay có thanh riêng.
	byDepartment(rows) {
		const out = {};
		(rows || []).forEach((row) => {
			if (row.unit === "opportunity") return;
			const cell =
				out[row.department] ||
				(out[row.department] = {
					department: row.department,
					passed: 0,
					scored: 0,
					short: false,
				});
			cell.passed += Number(row.passed) || 0;
			cell.scored += Number(row.scored) || 0;
			if (row.sample_note && row.scored) cell.short = true;
		});
		const rate = (cell) =>
			cell.scored ? Math.round((cell.passed * 1000) / cell.scored) / 10 : null;
		return Object.values(out)
			.map((cell) => ({ ...cell, rate: rate(cell) }))
			.sort((a, b) => (b.rate === null ? -1 : b.rate) - (a.rate === null ? -1 : a.rate));
	},

	// Xuất Excel ngay trong khu: RPC GET trả file .xlsx theo kỳ và bộ lọc đang xem (không mở báo cáo Desk)
	exportUrl(st, now) {
		const args = new URLSearchParams(TcKsnkReport.period(st.period, now));
		Object.entries(st.filters || {}).forEach(([key, value]) => {
			if (value) args.append(key, value);
		});
		return `/api/method/${TCK_AUDIT.exportReport}?${args.toString()}`;
	},

	hygieneRate(moments) {
		const total = (moments || []).reduce((sum, row) => sum + (Number(row.total) || 0), 0);
		const done = (moments || []).reduce((sum, row) => sum + (Number(row.actioned) || 0), 0);
		return { total, rate: total ? Math.round((done * 1000) / total) / 10 : null };
	},
};

window.TcKsnkPanels["tuan-thu"] = {
	async load(area, st) {
		st.period = st.period || "month";
		st.filters = st.filters || {};
		st.state = "loading";
		area.refresh();
		const args = { ...TcKsnkReport.period(st.period) };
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

	periodLabel(key) {
		if (key === "last") return __("Last month");
		if (key === "quarter") return __("This quarter");
		return __("This month");
	},

	bar(area, label, rate, note) {
		return `<div class="tck-bar"><span>${area.esc(
			label
		)}</span><div class="tck-track"><span style="width:${
			rate === null || rate === undefined ? 0 : Math.min(100, rate)
		}%"></span></div><b>${area.esc(TcFlowKsnk.percent(rate))}</b>${note}</div>`;
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		const board = st.board;
		const cards = board.cards || {};
		const hh = TcKsnkReport.hygieneRate((board.hand_hygiene || {}).moment);
		const pending = board.can_decide ? board.pending || [] : [];
		const depts = TcKsnkReport.byDepartment(board.rows);
		const chips = ["month", "last", "quarter"]
			.map(
				(key) =>
					`<button type="button" class="tck-chip" data-k="period" data-value="${key}" aria-pressed="${String(
						st.period === key
					)}">${area.esc(this.periodLabel(key))}</button>`
			)
			.join("");
		return `${area.msgHtml(st.notice)}
		<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			__("Results: {0}", [this.periodLabel(st.period)])
		)}</h2><p class="tck-lead">${area.esc(
			__("Only posted audits count.")
		)}</p></div><div class="tck-chips">${chips}<a class="tcf-btn tcf-btn-secondary" href="${area.esc(
			TcKsnkReport.exportUrl(st)
		)}" download>${area.esc(__("Export Excel"))}</a></div></div>
		<div class="tck-kpi3">
			<div class="tck-kpi"><b>${area.esc(TcFlowKsnk.percent(cards.pass_rate))}</b><span>${area.esc(
			__("hospital pass rate ({0}/{1} audits)", [cards.passed || 0, cards.scored || 0])
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(TcFlowKsnk.percent(hh.rate))}</b><span>${area.esc(
			__("hand hygiene compliance ({0} opportunities)", [hh.total])
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(pending.length)}</b><span>${area.esc(
			__("audits waiting for a non-conformance decision")
		)}</span></div>
		</div>
		${
			pending.length
				? `<h3 class="tck-h">${area.esc(__("Your decision is needed"))}</h3>${pending
						.slice(0, st.allNc ? pending.length : 3)
						.map((row) => this.decideHtml(area, st, row))
						.join("")}${
						pending.length > 3 && !st.allNc
							? `<button type="button" class="tck-link" data-k="nc-all">${area.esc(
									__("Show {0} more", [pending.length - 3])
							  )}</button>`
							: ""
				  }`
				: ""
		}
		<h3 class="tck-h">${area.esc(__("Pass rate by department"))}</h3>
		${
			depts.length
				? `<div class="tck-bars">${depts
						.map((cell) =>
							this.bar(
								area,
								cell.department,
								cell.rate,
								cell.short
									? area.dot(
											"warn",
											__("sample not complete ({0})", [cell.scored])
									  )
									: `<span class="tlw-hint">${area.esc(
											__("{0} audits", [cell.scored])
									  )}</span>`
							)
						)
						.join("")}</div>`
				: area.emptyHtml(__("No posted audit in this period."))
		}${
			hh.total
				? `<p class="tlw-hint">${area.esc(
						__(
							"Hand hygiene is counted by opportunity, not by audit, so it is shown separately."
						)
				  )}</p>`
				: ""
		}
		${
			hh.total
				? `<h3 class="tck-h">${area.esc(
						__("Hand hygiene by moment")
				  )}</h3><div class="tck-bars">${(board.hand_hygiene.moment || [])
						.map((row) =>
							this.bar(
								area,
								__("Moment {0}", [row.key]),
								row.rate,
								`<span class="tlw-hint">${area.esc(
									__("{0} opportunities", [row.total])
								)}</span>`
							)
						)
						.join("")}</div>`
				: ""
		}
		<details class="tck-more"${st.more ? " open" : ""}><summary data-k="more">${area.esc(
			__(
				"Filter and details: audit type, template, profession, table by template, latest audits"
			)
		)}</summary>${this.filterHtml(area, st)}${this.rowsHtml(
			area,
			board.rows || []
		)}${this.recentHtml(area, board.recent || [])}</details>`;
	},

	decideHtml(area, st, row) {
		const failed = (row.failed_items || [])
			.map((item) => `${item.question}${item.note ? ` (${item.note})` : ""}`)
			.join("; ");
		const asking = st.dismiss === row.name;
		const opening = st.confirmNc === row.name;
		const back = `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="nc-back">${area.esc(
			__("Back")
		)}</button>`;
		// mở NC tạo sự không phù hợp mới, không hoàn tác được: hỏi lại một bước trước khi tạo
		const buttons = opening
			? `${back}<button type="button" class="tcf-btn" data-k="nc-open-yes" data-name="${area.esc(
					row.name
			  )}">${area.esc(__("Confirm opening the non-conformance"))}</button>`
			: asking
			? `${back}<button type="button" class="tcf-btn" data-k="nc-dismiss" data-name="${area.esc(
					row.name
			  )}">${area.esc(__("Confirm"))}</button>`
			: `<button type="button" class="tcf-btn" data-k="nc-open" data-name="${area.esc(
					row.name
			  )}">${area.esc(
					__("Open NC")
			  )}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="nc-ask" data-name="${area.esc(
					row.name
			  )}">${area.esc(__("Do not open…"))}</button>`;
		return `<div class="tck-decide"><div class="tck-task-t"><span><b>${area.esc(
			row.department
		)}</b> · <span class="tcf-mono">${area.esc(row.name)}</span></span><small>${area.esc(
			__("Critical item failed")
		)}: ${area.esc(failed)}</small>${
			asking
				? `<form data-k="nc-dismiss" data-name="${area.esc(
						row.name
				  )}" class="tlw-row">${area.input(
						`reason:${row.name}`,
						(st.form || {})[`reason:${row.name}`],
						`type="text" data-autofocus placeholder="${area.esc(
							__("Reason for not opening a non-conformance")
						)}" aria-label="${area.esc(
							__("Reason for not opening a non-conformance")
						)}"`
				  )}</form>`
				: ""
		}</div><div class="tlw-actions" style="flex: none">${buttons}</div></div>`;
	},

	filterHtml(area, st) {
		const filters = st.filters || {};
		const options = (st.options && st.options.options) || {};
		const codes = [
			...new Map(
				((st.options && st.options.templates) || []).map((row) => [
					row.template_code,
					row.title,
				])
			).entries(),
		];
		const select = (name, rows) =>
			`<select class="tcf-select" name="${name}"><option value="">${area.esc(
				__("All", null, "KSNK")
			)}</option>${rows
				.map(
					([key, label]) =>
						`<option value="${area.esc(key)}"${
							key === filters[name] ? " selected" : ""
						}>${area.esc(label)}</option>`
				)
				.join("")}</select>`;
		return `<form class="tlw-row tck-filters" data-k="filter">
			${area.field(
				__("Audit type"),
				select(
					"audit_type",
					(options.audit_types || []).map((value) => [value, __(value)])
				)
			)}
			${area.field(__("Template"), select("template_code", codes))}
			${area.field(
				__("Profession"),
				select(
					"profession",
					TCK_PROFESSIONS.map((value) => [
						value,
						TcKsnkCompliance.professionLabel(value),
					])
				)
			)}
			<div class="tlw-actions"><button type="submit" class="tcf-btn tcf-btn-secondary">${area.esc(
				__("Apply", null, "KSNK")
			)}</button></div></form>`;
	},

	rowsHtml(area, rows) {
		if (!rows.length) return "";
		return `<h3 class="tck-h">${area.esc(
			__("Compliance by template and department")
		)}</h3><table class="tlw-table"><thead><tr><th>${area.esc(
			__("Template")
		)}</th><th>${area.esc(__("Department"))}</th><th class="tck-num">${area.esc(
			__("Audits")
		)}</th><th>${area.esc(__("Pass rate"))}</th><th class="tck-num">${area.esc(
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
					)}</td><td>${area.dot(
						row.pass_rate === null || row.pass_rate === undefined
							? "neutral"
							: row.sample_note
							? "warn"
							: "pass",
						row.rate_label || ""
					)}${
						row.unit === "opportunity"
							? ` <span class="tlw-hint">${area.esc(
									__("{0} opportunities", [row.scored])
							  )}</span>`
							: ""
					}</td><td class="tck-num">${area.esc(
						TcFlowKsnk.percent(row.avg_score)
					)}</td><td class="tck-num">${area.esc(row.critical_failed)}</td></tr>`
			)
			.join("")}</tbody></table><p class="tlw-hint">${area.esc(
			__(
				"Pass rate = passed audits / scored audits; hand hygiene rows count opportunities. Average score only applies to weighted templates. Only posted audits count."
			)
		)}</p>`;
	},

	recentHtml(area, rows) {
		if (!rows.length) return "";
		return `<h3 class="tck-h">${area.esc(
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
				const score =
					row.score_pct === null || row.score_pct === undefined
						? ""
						: ` · ${area.esc(TcFlowKsnk.percent(row.score_pct))}`;
				// NC mở ngay trong khu (form riêng Incident CAPA), không sang trang Desk
				const nc = row.nc_name
					? `<a class="tck-link tcf-mono" href="/app/incident-capa/${encodeURIComponent(
							row.nc_name
					  )}">${area.esc(row.nc_name)}</a>`
					: area.esc(row.nc_status ? __(row.nc_status, null, "Audit Session") : "");
				return `<tr><td class="tcf-mono">${area.esc(row.name)}</td><td>${area.esc(
					area.day(row.audit_date)
				)}</td><td>${area.esc(row.department)}</td><td>${area.esc(
					row.template_title || row.template_code
				)}</td><td>${area.dot(label.tone, label.label)}${score}</td><td>${nc}</td></tr>`;
			})
			.join("")}</tbody></table>`;
	},

	async act(area, action, el, st) {
		if (action === "more") {
			st.more = !st.more;
			return;
		}
		if (action === "period") {
			st.period = el.dataset.value;
			return this.load(area, st);
		}
		if (action === "filter") {
			st.filters = Object.fromEntries(new FormData(el).entries());
			st.more = true;
			return this.load(area, st);
		}
		st.notice = null;
		if (action === "nc-all") st.allNc = true;
		else if (action === "nc-ask") {
			st.dismiss = el.dataset.name;
			st.confirmNc = null;
		} else if (action === "nc-open") {
			st.confirmNc = el.dataset.name;
			st.dismiss = null;
		} else if (action === "nc-back") {
			st.dismiss = null;
			st.confirmNc = null;
		} else if (action === "nc-open-yes" || action === "nc-dismiss") {
			if (action === "nc-open-yes") action = "nc-open";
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
			st.confirmNc = null;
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
				reason:
					action === "nc-open"
						? __(
								"Follow it from the latest posted audits under Filter and details: select the non-conformance code."
						  )
						: "",
			};
			area.reloadCounts();
		}
		area.refresh();
	},
};

// ================= 4. Thiết lập — Mẫu phiếu & lịch giám sát (SCR-50; AC-116-7): danh sách → một màn chi tiết =================
window.TcKsnkPanels["mau-phieu"] = {
	async load(area, st, keepNotice) {
		st.state = "loading";
		st.view = st.view || "templates";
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
		if (st.selected) st.edit = this.editOf(st.board.selected);
		area.refresh();
	},

	blankItem() {
		return {
			item_code: "",
			section: "",
			question: "",
			answer_type: "Pass/Fail",
			weight: 1,
			is_critical: 0,
		};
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
				items: [this.blankItem()],
			};
		return JSON.parse(JSON.stringify({ ...detail, items: detail.items || [] }));
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		if (st.edit) return area.msgHtml(st.notice) + this.detailHtml(area, st);
		if (st.sched) return area.msgHtml(st.notice) + this.scheduleFormHtml(area, st, st.sched);
		const tabs = [
			["templates", __("Audit templates")],
			["schedules", __("Audit schedules")],
		]
			.map(
				([key, label]) =>
					`<button type="button" class="tck-chip" data-k="view" data-value="${key}" aria-pressed="${String(
						st.view === key
					)}">${area.esc(label)}</button>`
			)
			.join("");
		return `<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			__("Templates and schedules")
		)}</h2></div><div class="tck-chips">${tabs}</div></div>${area.msgHtml(st.notice)}${
			st.view === "schedules" ? this.scheduleListHtml(area, st) : this.libraryHtml(area, st)
		}`;
	},

	libraryHtml(area, st) {
		const board = st.board;
		const rows = (board.templates || [])
			.map((row) => {
				const [tone, label] = TcKsnkCompliance.statusLabel(row.status);
				return `<button type="button" class="tck-rowbtn" data-k="tpl-pick" data-name="${area.esc(
					row.name
				)}"><span class="tck-task-t"><b>${area.esc(
					row.title
				)}</b><small class="tcf-mono">${area.esc(
					`${row.template_code} · V${row.version_no}`
				)}</small></span>${area.dot(
					tone,
					label
				)}<span aria-hidden="true">›</span></button>`;
			})
			.join("");
		return `<div class="tck-rows">${rows || area.emptyHtml(__("No template yet."))}</div>
		<div class="tck-bottom"><p class="tlw-hint">${area.esc(
			__(
				"Starter templates come with the application as drafts; updates never overwrite a template the hospital edited."
			)
		)}</p><span class="tck-sp"></span>${
			board.can_create
				? `<button type="button" class="tcf-btn" data-k="tpl-new">+ ${area.esc(
						__("New template")
				  )}</button>`
				: ""
		}</div>`;
	},

	detailHtml(area, st) {
		const board = st.board;
		const detail = st.selected ? board.selected : null;
		const edit = st.edit;
		const creating = !edit.name;
		const can = creating ? board.can_create : detail && detail.can_edit;
		const off = can ? "" : " disabled";
		const options = board.options || {};
		const opt = (list) => (list || []).map((value) => [value, __(value)]);
		const options_ = (list, value) =>
			opt(list)
				.map(
					([key, label]) =>
						`<option value="${area.esc(key)}"${
							key === value ? " selected" : ""
						}>${area.esc(label)}</option>`
				)
				.join("");
		const sel = (name, list) =>
			`<select class="tcf-select" data-f="tf:${name}"${off}><option value=""></option>${options_(
				list,
				edit[name]
			)}</select>`;
		const inp = (name, type) =>
			`<input class="tcf-input" data-f="tf:${name}" type="${type}" value="${area.esc(
				edit[name] || ""
			)}"${name === "template_code" && !creating ? " disabled" : off}>`;
		const items = (edit.items || [])
			.map(
				(item, index) => `<div class="tck-qedit"><span class="tck-qedit-n">${
					index + 1
				}</span><div class="tck-qedit-main">
					<input class="tcf-input" data-f="it:${index}:question" value="${area.esc(
					item.question || ""
				)}" placeholder="${area.esc(__("Question"))}" aria-label="${area.esc(
					__("Question {0}", [index + 1])
				)}"${off}>
					<div class="tlw-row">
						<input class="tcf-input tcf-mono" data-f="it:${index}:item_code" value="${area.esc(
					item.item_code || ""
				)}" placeholder="${area.esc(__("Question code"))}" aria-label="${area.esc(
					__("Question code")
				)}"${off}>
						<input class="tcf-input" data-f="it:${index}:section" value="${area.esc(
					item.section || ""
				)}" placeholder="${area.esc(__("Section"))}" aria-label="${area.esc(
					__("Section")
				)}"${off}>
						<select class="tcf-select" data-f="it:${index}:answer_type" aria-label="${area.esc(
					__("Answer type")
				)}"${off}>${options_(options.answer_types, item.answer_type)}</select>
						<input class="tcf-input" type="number" step="any" data-f="it:${index}:weight" value="${area.esc(
					item.weight === null || item.weight === undefined ? "" : item.weight
				)}" placeholder="${area.esc(__("Weight", null, "KSNK"))}" aria-label="${area.esc(
					__("Weight", null, "KSNK")
				)}"${off}>
						<label class="tlw-check"><input type="checkbox" data-f="it:${index}:is_critical"${
					item.is_critical ? " checked" : ""
				}${off}> ${area.esc(__("Critical", null, "KSNK"))}</label>
					</div>${
						item.answer_type === "Choice" && edit.scoring_method !== "By Opportunity"
							? `<textarea class="tcf-input" rows="3" data-f="it:${index}:options" placeholder="${area.esc(
									__("Choices, one per line")
							  )}" aria-label="${area.esc(
									__("Choices, one per line")
							  )}"${off}>${area.esc(item.options || "")}</textarea>`
							: ""
					}${
					item.answer_type === "Number" ? this.boundsHtml(area, item, index, off) : ""
				}</div>${
					can
						? `<button type="button" class="tck-link" data-k="it-remove" data-index="${index}">${area.esc(
								__("Remove", null, "KSNK")
						  )}</button>`
						: ""
				}</div>`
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
				`<button type="button" class="tcf-btn" data-k="tpl-revise">${area.esc(
					__("Create version V{0}", [Number(detail.version_no) + 1])
				)}</button>`
			);
		const status = detail ? TcKsnkCompliance.statusLabel(detail.status) : null;
		const sub = creating
			? ""
			: `<span class="tcf-mono">${area.esc(
					`${detail.template_code} · V${detail.version_no}`
			  )}</span> · ${area.dot(status[0], status[1])}`;
		const locked =
			!creating && detail.docstatus === 1
				? `<p class="tlw-hint">${area.esc(
						__(
							"Version {0} is approved and locked; create a new version to change it. Audits already filled keep version {0}.",
							[detail.version_no]
						)
				  )}</p>`
				: "";
		return `<button type="button" class="tck-link" data-k="tpl-list">‹ ${area.esc(
			__("Audit templates")
		)}</button>${this.askHtml(area, st, detail)}
			<div><h2 class="tck-h2">${area.esc(
				creating ? __("New template") : detail.title
			)}</h2><p class="tck-lead">${sub}</p></div>${locked}
			<div class="tck-box"><h3 class="tck-h">${area.esc(__("General", null, "KSNK"))}</h3>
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
		)}${area.field(__("Legal reference"), inp("legal_ref", "text"))}</div></div>
			<div class="tck-box"><h3 class="tck-h">${area.esc(
				__("Questions ({0})", [(edit.items || []).length])
			)}</h3>${items}
			${
				can
					? `<div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="it-add">+ ${area.esc(
							__("Add question")
					  )}</button></div>`
					: ""
			}</div>
			<div class="tck-bottom"><p class="tlw-hint">${area.esc(
				__(
					"Only the head of infection control approves templates; one failed critical item fails the whole audit."
				)
			)}</p><span class="tck-sp"></span>${actions.join("")}</div>`;
	},

	// A-176 (c): ngưỡng câu dạng số (không bắt buộc); ngoài khoảng thì câu chấm Không đạt
	boundsHtml(area, item, index, off) {
		const box = (field, label) => {
			const raw =
				item[field] === null || item[field] === undefined ? "" : String(item[field]);
			const number = TcKsnkCompliance.bound(raw);
			// số chuẩn của server ("8.5") hiện theo quy ước Việt Nam ("8,5"); chữ đang gõ dở giữ nguyên
			const shown =
				number !== null && !raw.includes(",") ? TcKsnkCompliance.numText(number) : raw;
			return `<input class="tcf-input" type="text" inputmode="decimal" autocomplete="off" data-f="it:${index}:${field}" value="${area.esc(
				shown
			)}" placeholder="${area.esc(label)}" aria-label="${area.esc(
				`${label} · ${__("Question {0}", [index + 1])}`
			)}"${off}>`;
		};
		return `<div class="tlw-row">${box("min_value", __("Minimum value"))}${box(
			"max_value",
			__("Maximum value")
		)}</div><p class="tlw-hint">${area.esc(
			__(
				"Optional. An answer outside the range fails the question; leave empty for no limit."
			)
		)}</p>`;
	},

	// kiểm ngưỡng trước khi lưu: đọc dấu phẩy thập phân; trả {items} đã đổi sang số hoặc {problem} để hiện inline
	itemsForSave(items) {
		const out = [];
		for (let index = 0; index < (items || []).length; index += 1) {
			const item = { ...items[index] };
			if (item.answer_type === "Number") {
				const label = `${__("Question {0}", [index + 1])}${
					item.question ? ` (${item.question})` : ""
				}`;
				for (const field of ["min_value", "max_value"]) {
					const value = TcKsnkCompliance.decimal(item[field]);
					if (value !== null && isNaN(value))
						return {
							problem: {
								title: __("Number limits not valid"),
								reason: __("{0}: the limit {1} is not a number.", [
									label,
									item[field],
								]),
								action: __("Type a number, for example 8,5, or leave it empty."),
							},
						};
					// ô Data của server: rỗng = không đặt ngưỡng, "0" là ngưỡng bằng 0; gửi số chuẩn "8.5"
					item[field] = value === null ? "" : String(value);
				}
				const low = TcKsnkCompliance.bound(item.min_value);
				const high = TcKsnkCompliance.bound(item.max_value);
				if (low !== null && high !== null && low > high)
					return {
						problem: {
							title: __("Number limits not valid"),
							reason: __("{0}: the minimum {1} is greater than the maximum {2}.", [
								label,
								TcKsnkCompliance.numText(low),
								TcKsnkCompliance.numText(high),
							]),
							action: __("Correct the limits, then save again."),
						},
					};
			} else {
				delete item.min_value;
				delete item.max_value;
			}
			out.push(item);
		}
		return { items: out };
	},

	// hỏi lại trước thao tác khó quay lui: rời form khi còn thay đổi chưa lưu, duyệt (khóa) phiên bản
	askHtml(area, st, detail) {
		if (st.leaveAsk)
			return `<div class="tlw-msg" data-tone="warn" role="alert"><p class="tlw-msg-title">${area.esc(
				__("Changes not saved")
			)}</p><p>${area.esc(
				__("Leaving now discards the changes to this template.")
			)}</p><div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="tpl-stay">${area.esc(
				__("Keep editing")
			)}</button><button type="button" class="tcf-btn" data-k="tpl-discard">${area.esc(
				__("Discard changes")
			)}</button></div></div>`;
		if (st.approveAsk && detail)
			return `<div class="tlw-msg" data-tone="warn" role="alert"><p class="tlw-msg-title">${area.esc(
				__("Approve version {0}?", [detail.version_no])
			)}</p><p>${area.esc(
				__(
					"An approved version is locked: it can no longer be edited, only replaced by a new version."
				)
			)}</p><div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="tpl-stay">${area.esc(
				__("Back")
			)}</button><button type="button" class="tcf-btn" data-k="tpl-approve-yes">${area.esc(
				__("Approve and lock")
			)}</button></div></div>`;
		return "";
	},

	scheduleListHtml(area, st) {
		const data = st.schedules || {};
		const rows = (data.schedules || [])
			.map(
				(row) =>
					`<button type="button" class="tck-rowbtn" data-k="sched-edit" data-name="${area.esc(
						row.name
					)}"${
						data.can_create ? "" : " disabled"
					}><span class="tck-task-t"><b>${area.esc(
						row.template_title || row.template_code
					)}</b><small>${area.esc(
						[
							__(row.frequency),
							__("target {0} per department", [row.target_count]),
							row.assignee_name || row.assignee || "",
						]
							.filter(Boolean)
							.join(" · ")
					)}</small><span class="tck-meter"><span style="width:${Math.min(
						100,
						Number(row.coverage_pct) || 0
					)}%"></span></span></span><b>${area.esc(
						`${row.coverage_pct} %`
					)}</b><span aria-hidden="true">›</span></button>`
			)
			.join("");
		return `<div class="tck-rows">${
			rows || area.emptyHtml(__("No active audit schedule."))
		}</div>${
			data.can_create
				? `<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="sched-new">+ ${area.esc(
						__("New audit schedule")
				  )}</button></div>`
				: ""
		}`;
	},

	scheduleFormHtml(area, st, form) {
		const approved = (st.board.templates || []).filter((row) => row.status === "Approved");
		const departments = area.departments();
		return `<button type="button" class="tck-link" data-k="sched-cancel">‹ ${area.esc(
			__("Audit schedules")
		)}</button>
			<h2 class="tck-h2">${area.esc(
				form.name ? __("Edit schedule {0}", [form.name]) : __("New audit schedule")
			)}</h2>
			<div class="tck-box"><div class="tlw-row">${area.field(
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
			)}</span><div class="tck-chips">${departments
			.map(
				(row) =>
					`<button type="button" class="tck-chip" data-k="sched-dept" data-dept="${area.esc(
						row.name
					)}" aria-pressed="${String((form.departments || []).includes(row.name))}">${
						(form.departments || []).includes(row.name) ? "✓ " : ""
					}${area.esc(row.label || row.name)}</button>`
			)
			.join("")}</div></div></div>
			<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn tcf-btn-secondary" data-k="sched-cancel">${area.esc(
				__("Cancel", null, "KSNK")
			)}</button><button type="button" class="tcf-btn" data-k="sched-save">${area.esc(
			__("Save schedule")
		)}</button></div>`;
	},

	field(area, name, el, st) {
		const value = el.type === "checkbox" ? el.checked : el.value;
		if (name.startsWith("tf:")) {
			st.edit[name.slice(3)] = value;
			st.dirty = true;
			if (name === "tf:audit_type" || name === "tf:scoring_method") area.refresh();
		} else if (name.startsWith("it:")) {
			const [, index, field] = name.split(":");
			st.edit.items[Number(index)][field] =
				field === "is_critical" ? (value ? 1 : 0) : value;
			st.dirty = true;
			if (field === "answer_type") area.refresh(); // hiện / ẩn ô các lựa chọn, ô ngưỡng câu số
		} else if (name.startsWith("sf:")) st.sched[name.slice(3)] = value;
	},

	async act(area, action, el, st) {
		st.notice = null;
		if (action === "view") {
			st.view = el.dataset.value;
			return area.refresh();
		}
		if (action === "tpl-stay") {
			st.leaveAsk = false;
			st.approveAsk = false;
			return area.refresh();
		}
		if (action === "tpl-list" && st.dirty) {
			st.leaveAsk = true; // còn thay đổi chưa lưu: hỏi trước, không bỏ ngay
			return area.refresh();
		}
		if (action === "tpl-list" || action === "tpl-discard") {
			Object.assign(st, {
				selected: null,
				edit: null,
				dirty: false,
				leaveAsk: false,
				approveAsk: false,
			});
			return area.refresh();
		}
		if (action === "tpl-pick") {
			st.selected = el.dataset.name;
			st.dirty = false;
			return this.load(area, st);
		}
		if (action === "tpl-new") {
			st.selected = null;
			st.edit = this.editOf(null);
			st.dirty = false;
			return area.refresh();
		}
		if (action === "it-add") {
			st.edit.items.push(this.blankItem());
			st.dirty = true;
			return area.refresh();
		}
		if (action === "it-remove") {
			st.edit.items.splice(Number(el.dataset.index), 1);
			st.dirty = true;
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
				if (values[key] === "" || values[key] === undefined || values[key] === null)
					delete values[key];
			});
			const checked = this.itemsForSave(st.edit.items); // A-176 (c): ngưỡng câu số
			if (checked.problem) {
				st.notice = checked.problem;
				return area.refresh();
			}
			values.items = checked.items;
			return this.write(
				area,
				st,
				TCK_AUDIT.saveTemplate,
				{ values: JSON.stringify(values) },
				__("Draft saved")
			);
		}
		if (action === "tpl-approve") {
			st.approveAsk = true; // duyệt khóa phiên bản: hỏi lại một bước
			return area.refresh();
		}
		if (action === "tpl-approve-yes")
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
		if (action === "sched-dept") {
			const list = new Set(st.sched.departments || []);
			if (list.has(el.dataset.dept)) list.delete(el.dataset.dept);
			else list.add(el.dataset.dept);
			st.sched.departments = [...list];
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
			if (ok) {
				st.sched = null;
				st.view = "schedules";
			}
			return area.refresh();
		}
	},

	async write(area, st, method, args, done) {
		st.approveAsk = false;
		const outcome = await area.send(st, method, args);
		if (outcome.ok) st.dirty = false;
		if (!outcome.ok) {
			st.notice = outcome.error;
			area.refresh();
			return false;
		}
		if (outcome.data.name && method !== TCK_AUDIT.saveSchedule)
			st.selected = outcome.data.name;
		st.notice = {
			tone: "pass",
			title: outcome.data.name ? `${done}: ${outcome.data.name}` : done,
		};
		await this.load(area, st, true);
		area.reloadCounts();
		return true;
	},
};

// ================= 5. Thiết lập — Hóa chất & thuê ngoài (SCR-54; AC-116-9) =================
window.TcKsnkPanels["hoa-chat"] = {
	async load(area, st, keepNotice) {
		st.state = "loading";
		st.view = st.view || "chemicals";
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

	quarters() {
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
		if (st.panel === "manual") return area.msgHtml(st.notice) + this.manualHtml(area, st);
		if (st.panel === "import") return area.msgHtml(st.notice) + this.importHtml(area, st);
		const tabs = [
			["chemicals", __("IC chemicals")],
			["vendors", __("Outsourced vendors")],
		]
			.map(
				([key, label]) =>
					`<button type="button" class="tck-chip" data-k="view" data-value="${key}" aria-pressed="${String(
						st.view === key
					)}">${area.esc(label)}</button>`
			)
			.join("");
		const tools = `<div class="tlw-actions">${
			data.can_import
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="panel" data-panel="import">${area.esc(
						__("Import pharmacy file")
				  )}</button>`
				: ""
		}${
			data.can_write
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="panel" data-panel="manual">${area.esc(
						__("Manual entry (with source)")
				  )}</button>`
				: ""
		}</div>`;
		const period = area.field(
			__("Period", null, "KSNK"),
			`<select class="tcf-select" data-f="quarter">${this.quarters()
				.map(
					([key, label]) =>
						`<option value="${key}"${
							key === `${st.year}-${st.quarter}` ? " selected" : ""
						}>${area.esc(label)}</option>`
				)
				.join("")}</select>`
		);
		const body =
			st.view === "vendors"
				? this.vendorsHtml(area, data)
				: `<div class="tck-headrow"><div class="tlw-row">${period}</div>${tools}</div>${this.awaitingHtml(
						area,
						st
				  )}${this.summaryHtml(area, data.summary || {})}${this.entriesHtml(
						area,
						st
				  )}<div class="tlw-actions"><a class="tcf-btn tcf-btn-secondary" href="${area.esc(
						`/api/method/${TCK_CHEM.exportReport}?${new URLSearchParams({
							year: st.year,
							quarter: st.quarter,
						}).toString()}`
				  )}" download>${area.esc(__("Export Excel"))}</a></div>`;
		return `<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			__("Chemicals and outsourcing")
		)}</h2></div><div class="tck-chips">${tabs}</div></div>${area.msgHtml(st.notice)}${body}`;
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
		if (!rows.length) return area.emptyHtml(__("No chemical consumption in this quarter."));
		return `<table class="tlw-table"><thead><tr><th>${area.esc(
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
					)}</td><td>${area.esc(
						(row.sources || [])
							.map((source) => TcKsnkCompliance.sourceLabel(source))
							.join(", ")
					)}${row.awaiting ? ` ${area.dot("warn", __("Choose source"))}` : ""}</td></tr>`
			)
			.join("")}<tr class="tck-total"><td>${area.esc(__("Whole hospital"))}</td>${cells(
			total.litres
		)}<td class="tck-num">${area.esc(
			per(total.hand_rub_per_1000)
		)}</td><td></td></tr></tbody></table>`;
	},

	// A-176 (d): nguồn của một dòng = loại nguồn + chứng từ nguồn + ghi chú nguồn (không chỉ "Nhập tay")
	sourceText(row) {
		return [TcKsnkCompliance.sourceLabel(row.source), row.source_ref, row.source_note]
			.filter(Boolean)
			.join(" · ");
	},

	// A-176 (d): dòng đã ghi sổ của quý; người có quyền hủy thấy nút Sửa / Hủy (Hủy hỏi lý do ngay dưới dòng)
	entriesHtml(area, st) {
		const rows = st.data.entries || [];
		if (!rows.length) return "";
		const can = st.data.can_cancel;
		const body = rows
			.map((row) => {
				const actions = can
					? `<td><div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="c-amend" data-name="${area.esc(
							row.name
					  )}">${area.esc(
							__("Edit", null, "KSNK")
					  )}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="c-ask" data-name="${area.esc(
							row.name
					  )}">${area.esc(__("Cancel", null, "KSNK"))}</button></div></td>`
					: "";
				const ask =
					can && st.cancelAsk === row.name
						? `<tr><td colspan="${
								can ? 7 : 6
						  }"><div class="tlw-msg" data-tone="warn" role="alert"><p class="tlw-msg-title">${area.esc(
								__("Cancel row {0}?", [row.name])
						  )}</p><p>${area.esc(
								__(
									"A cancelled row no longer counts in the totals. It stays in the history with its reason."
								)
						  )}</p>${area.field(
								__("Reason for cancelling"),
								area.input(
									"c_reason",
									(st.form || {}).c_reason,
									'type="text" autocomplete="off"'
								)
						  )}<div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="c-no">${area.esc(
								__("Back")
						  )}</button><button type="button" class="tcf-btn" data-k="c-yes" data-name="${area.esc(
								row.name
						  )}">${area.esc(__("Cancel this row"))}</button></div></div></td></tr>`
						: "";
				return `<tr><td class="tcf-mono">${area.esc(row.name)}</td><td>${area.esc(
					TcFlowKsnk.monthLabel(row.period)
				)}</td><td>${area.esc(row.department_name || row.department)}</td><td>${area.esc(
					row.item_name || row.item
				)}</td><td class="tck-num">${area.esc(
					`${TcFlowKsnk.number(row.qty)} ${__(row.uom || "", null, "UOM")}`
				)}</td><td>${area.esc(this.sourceText(row))}</td>${actions}</tr>${ask}`;
			})
			.join("");
		return `<h3 class="tck-h">${area.esc(
			__("Posted rows ({0})", [rows.length])
		)}</h3><table class="tlw-table"><thead><tr><th>${area.esc(
			__("Code", null, "KSNK")
		)}</th><th>${area.esc(__("Month"))}</th><th>${area.esc(
			__("Department")
		)}</th><th>${area.esc(__("Chemical", null, "KSNK"))}</th><th class="tck-num">${area.esc(
			__("Quantity")
		)}</th><th>${area.esc(__("Source"))}</th>${
			can ? `<th>${area.esc(__("Actions", null, "KSNK"))}</th>` : ""
		}</tr></thead><tbody>${body}</tbody></table>`;
	},

	awaitingRows(st) {
		const rows = [];
		(((st.data || {}).summary || {}).departments || []).forEach((dept) =>
			(dept.awaiting_items || []).forEach((item) => rows.push({ dept, item }))
		);
		return rows;
	},

	awaitingHtml(area, st) {
		const rows = this.awaitingRows(st);
		if (!rows.length) return "";
		const can = st.data.can_write;
		return `<h3 class="tck-h">${area.esc(
			__("Items with two sources are not counted yet")
		)}</h3>${rows
			.map(({ dept, item }, index) => {
				const sources = item.sources || [];
				const labels = sources
					.map((source) => TcKsnkCompliance.sourceLabel(source))
					.join(", ");
				const choose = can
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
							__("Reason", null, "KSNK"),
							area.input(
								`why:${index}`,
								(st.form || {})[`why:${index}`],
								'type="text"'
							)
					  )}</div>`
					: "";
				return `<div class="tck-decide"><div class="tck-task-t"><b>${area.esc(
					`${dept.department_name} · ${TcFlowKsnk.monthLabel(item.period)}`
				)}</b><small>${area.esc(
					`${item.item_name || item.item} · ${__("Sources: {0}", [labels])}`
				)}</small>${choose}</div>${
					can
						? `<button type="button" class="tcf-btn" data-k="choose" data-index="${index}">${area.esc(
								__("Keep this source")
						  )}</button>`
						: ""
				}</div>`;
			})
			.join("")}`;
	},

	manualHtml(area, st) {
		const data = st.data;
		const form = st.form || {};
		const months = TcFlowKsnk.quarterPeriods(data.year, data.quarter).map((period) => [
			period,
			TcFlowKsnk.monthLabel(period),
		]);
		const departments = area.departments().map((row) => [row.name, row.label || row.name]);
		const items = (data.items || []).map((row) => [
			row.name,
			`${row.item_name} (${__(row.stock_uom, null, "UOM")})`,
		]);
		const preview = st.preview;
		const others = preview ? preview.other_sources || [] : [];
		const litres =
			preview && (preview.litres === null || preview.litres === undefined)
				? __("No litre conversion")
				: preview
				? `${TcFlowKsnk.number(preview.litres)} L`
				: "";
		const previewHtml = preview
			? `<div class="tlw-msg" data-tone="${
					others.length ? "warn" : "pass"
			  }"><p class="tlw-msg-title">${area.esc(__("Check before saving"))}: ${area.esc(
					`${preview.department_name} · ${TcFlowKsnk.monthLabel(preview.period)} · ${
						preview.item_name
					} · ${TcFlowKsnk.number(preview.qty)} ${__(preview.uom, null, "UOM")}${
						preview.uom === "Litre" ? "" : ` = ${litres}`
					}`
			  )}</p>${
					others.length
						? `<p>${area.esc(
								__(
									"This month already has data from {0}; after saving, the item waits for a source to be chosen.",
									[
										others
											.map((source) => TcKsnkCompliance.sourceLabel(source))
											.join(", "),
									]
								)
						  )}</p>`
						: ""
			  }</div>`
			: "";
		return `<button type="button" class="tck-link" data-k="panel" data-panel="">‹ ${area.esc(
			__("IC chemicals")
		)}</button>
			<h2 class="tck-h2">${area.esc(
				st.amend ? __("Edit row {0}", [st.amend]) : __("Manual entry (with source)")
			)}</h2>${
			st.amend
				? `<p class="tlw-hint">${area.esc(
						__(
							"Saving cancels row {0} and posts a corrected row that refers to it; the old row stays in the history.",
							[st.amend]
						)
				  )}</p>`
				: ""
		}
			<form data-k="m-check"><div class="tck-box"><div class="tlw-row">${area.field(
				__("Month"),
				area.select("m_period", months, form.m_period || months[0][0])
			)}${area.field(
			__("Department"),
			area.select("m_department", departments, form.m_department, "")
		)}${area.field(
			__("Chemical", null, "KSNK"),
			area.select("m_item", items, form.m_item, "")
		)}${area.field(
			__("Quantity"),
			// ô chữ, không type=number: nhận dấu phẩy thập phân "8,5"; server đọc theo quy ước Việt Nam
			area.input(
				"m_qty",
				form.m_qty,
				`type="text" inputmode="decimal" autocomplete="off" placeholder="${area.esc(
					__("For example: 8,5")
				)}"`
			)
		)}</div>${area.field(
			__("Source of the figure"),
			area.input(
				"m_note",
				form.m_note,
				`type="text" placeholder="${area.esc(
					__("For example: pharmacy stock book of December")
				)}"`
			),
			true
		)}${
			st.amend
				? area.field(
						__("Reason for editing"),
						area.input("m_reason", form.m_reason, 'type="text" autocomplete="off"'),
						true
				  )
				: ""
		}</div>${previewHtml}
			<div class="tck-bottom"><span class="tck-sp"></span>${
				preview
					? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="m-edit">${area.esc(
							__("Edit", null, "KSNK")
					  )}</button><button type="button" class="tcf-btn" data-k="m-save">${area.esc(
							__("Confirm and save")
					  )}</button>`
					: `<button type="submit" class="tcf-btn">${area.esc(
							__("Check the entry")
					  )}</button>`
			}</div></form>`;
	},

	importHtml(area, st) {
		const data = st.data;
		const imp = st.imp || {};
		const profiles = (data.profiles || []).map((row) => [
			row.name,
			`${row.name} (${row.file_format || ""})`,
		]);
		const check = imp.check;
		const issues = (check && check.issues) || [];
		const steps = `<ol class="tck-steps"><li class="${
			imp.file_url ? "tck-done" : "tck-cur"
		}"><i>${imp.file_url ? "✓" : "1"}</i>${area.esc(__("Choose file"))}</li><li class="${
			check ? "tck-done" : imp.file_url ? "tck-cur" : ""
		}"><i>${check ? "✓" : "2"}</i>${area.esc(__("Check each row"))}</li><li class="${
			check ? "tck-cur" : ""
		}"><i>3</i>${area.esc(__("Save"))}</li></ol>`;
		const result = check
			? `<div class="tck-kpi3"><div class="tck-kpi"><b>${area.esc(
					check.valid
			  )}</b><span>${area.esc(
					__("valid rows of {0}", [check.total])
			  )}</span></div><div class="tck-kpi"><b>${area.esc(
					check.existing
			  )}</b><span>${area.esc(
					__("already imported, skipped")
			  )}</span></div><div class="tck-kpi"><b>${area.esc(
					issues.length
			  )}</b><span>${area.esc(__("errors"))}</span></div></div>${
					issues.length
						? `<table class="tlw-table"><thead><tr><th class="tck-num">${area.esc(
								__("Row", null, "KSNK")
						  )}</th><th>${area.esc(__("Column", null, "KSNK"))}</th><th>${area.esc(
								__("Reason", null, "KSNK")
						  )}</th></tr></thead><tbody>${issues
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
			: "";
		return `<button type="button" class="tck-link" data-k="panel" data-panel="">‹ ${area.esc(
			__("IC chemicals")
		)}</button>
			<h2 class="tck-h2">${area.esc(__("Import pharmacy file"))}</h2>${steps}${this.noProfileHtml(
			area,
			data
		)}
			<div class="tck-box"><div class="tlw-row">${area.field(
				__("Column mapping profile"),
				area.select(
					"i_profile",
					profiles,
					(st.form || {}).i_profile || (profiles[0] && profiles[0][0]),
					""
				)
			)}${area.field(
			__("File", null, "KSNK"),
			`<input class="tcf-input" type="file" data-k-file="import" accept=".csv,.xlsx">${
				imp.file_name ? `<small class="tcf-mono">${area.esc(imp.file_name)}</small>` : ""
			}`
		)}</div>${
			imp.uploading ? `<p class="tlw-hint">${area.esc(__("Uploading the file..."))}</p>` : ""
		}${result}</div>
			<div class="tck-bottom"><span class="tck-sp"></span>${
				check
					? `<button type="button" class="tcf-btn" data-k="i-run"${
							check.valid ? "" : " disabled"
					  }>${area.esc(__("Save {0} valid rows", [check.valid]))}</button>`
					: `<button type="button" class="tcf-btn" data-k="i-check"${
							imp.file_url ? "" : " disabled"
					  }>${area.esc(__("Check the file"))}</button>`
			}</div>`;
	},

	// chưa có hồ sơ ánh xạ cột cho file khoa Dược: nói rõ phải làm gì; người có quyền tạo mở form riêng ngay trong khu
	noProfileHtml(area, data) {
		if ((data.profiles || []).length) return "";
		// A-176 (b): nút mở form riêng Import Mapping Profile ngay trong khu (area.deskLink), không sang Desk
		const create = data.can_create_profile
			? `<div class="tlw-actions">${area.deskLink(
					`/app/import-mapping-profile/new?import_kind=${encodeURIComponent(
						data.import_kind || ""
					)}`,
					`+ ${__("New column mapping profile")}`,
					true
			  )}</div>`
			: "";
		return `<div class="tlw-msg" data-tone="warn" role="status"><p class="tlw-msg-title">${area.esc(
			__("No column mapping profile for pharmacy files yet")
		)}</p><p>${area.esc(
			__(
				"A column mapping profile tells the system which column of the pharmacy file holds the month, department, item and quantity. The file cannot be checked without one."
			)
		)}</p><p>${area.esc(
			data.can_create_profile
				? __("Create a profile for the pharmacy file, then come back to choose the file.")
				: __(
						"Ask the infection control nurse in charge or the system administrator to create one, or use Manual entry."
				  )
		)}</p>${create}</div>`;
	},

	vendorsHtml(area, data) {
		const rows = data.vendors || [];
		const unaudited = new Set(data.unaudited || []);
		const state = (row) => {
			if (row.state === "Expired") return area.dot("fail", __("License expired"));
			if (row.state === "Expiring")
				return area.dot("warn", __("{0} days left", [row.days_left]));
			if (row.state === "Valid")
				return area.dot("pass", __("{0} days left", [row.days_left]));
			return area.dot("neutral", __("No license date"));
		};
		const line = (row) =>
			[
				__(row.tc_ic_service_type || ""),
				row.tc_license_no ? `${__("License", null, "KSNK")} ${row.tc_license_no}` : "",
				row.tc_contract_from || row.tc_contract_to
					? `${__("Contract")} ${area.day(row.tc_contract_from)} – ${area.day(
							row.tc_contract_to
					  )}`
					: "",
				row.last_session
					? `${__("Last evaluation")} ${row.last_session.name} · ${TcFlowKsnk.percent(
							row.last_session.score_pct
					  )}`
					: "",
			]
				.filter(Boolean)
				.join(" · ");
		return `<div class="tck-rows">${
			rows.length
				? rows
						.map(
							(row) =>
								`<div class="tck-rowbtn"><span class="tck-task-t"><b>${area.esc(
									row.supplier_name || row.name
								)}</b><small>${area.esc(line(row))}</small></span>${
									unaudited.has(row.name)
										? area.dot("warn", __("Not evaluated this quarter"))
										: ""
								}${state(row)}</div>`
						)
						.join("")
				: area.emptyHtml(__("No outsourced service vendor."))
		}</div><p class="tlw-hint">${area.esc(
			__(
				"The system only warns and logs; stopping a contract is the hospital's decision. A vendor is evaluated with an audit of type {0}.",
				[__("Outsourced Service")]
			)
		)}</p><p class="tlw-hint">${area.esc(
			__(
				"Vendors, licenses and contracts are kept in the supplier list of the purchasing department; this list only reads them."
			)
		)}</p>`;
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

	importProfile(st) {
		return (st.form || {}).i_profile || ((st.data.profiles || [])[0] || {}).name;
	},

	async act(area, action, el, st) {
		st.notice = null;
		if (action === "view") {
			st.view = el.dataset.value;
			return area.refresh();
		}
		if (action === "panel") {
			st.panel = el.dataset.panel || null;
			if (st.amend) {
				// rời form sửa: không giữ số đã điền sẵn của dòng cũ
				st.amend = null;
				st.preview = null;
				st.form = { ...(st.form || {}), m_qty: "", m_note: "", m_reason: "" };
			}
			return area.refresh();
		}
		// ---- A-176 (d): hủy / sửa dòng đã ghi sổ ----
		if (action === "c-ask") {
			st.cancelAsk = el.dataset.name;
			st.form = { ...(st.form || {}), c_reason: "" };
			return area.refresh();
		}
		if (action === "c-no") {
			st.cancelAsk = null;
			return area.refresh();
		}
		if (action === "c-yes") {
			const name = el.dataset.name;
			const reason = String((st.form || {}).c_reason || "").trim();
			if (!reason) {
				st.notice = {
					title: __("Reason required"),
					reason: __("No reason was given for cancelling row {0}.", [name]),
					action: __("Type why the row is cancelled, then cancel again."),
				};
				return area.refresh();
			}
			const outcome = await area.send(st, TCK_CHEM.cancel, {
				name,
				reason,
				client_ts: TcFlow.clientTs(),
			});
			if (!outcome.ok) {
				st.notice = outcome.error;
				return area.refresh();
			}
			st.cancelAsk = null;
			st.form = { ...(st.form || {}), c_reason: "" };
			await this.load(area, st, true);
			st.notice = { tone: "pass", title: __("Row {0} cancelled", [name]) };
			area.refresh();
			return area.reloadCounts();
		}
		if (action === "c-amend") {
			const row = (st.data.entries || []).find((one) => one.name === el.dataset.name);
			if (!row) return area.refresh();
			st.amend = row.name;
			st.cancelAsk = null;
			st.preview = null;
			st.panel = "manual";
			st.form = {
				...(st.form || {}),
				m_period: row.period,
				m_department: row.department,
				m_item: row.item,
				m_qty: TcKsnkCompliance.numText(row.qty),
				m_note: row.source_note || row.source_ref || "",
				m_reason: "",
			};
			return area.refresh();
		}
		if (action === "m-save" && st.amend) {
			const reason = String((st.form || {}).m_reason || "").trim();
			if (!reason) {
				st.notice = {
					title: __("Reason required"),
					reason: __("No reason was given for editing row {0}.", [st.amend]),
					action: __("Type why the row is edited, then save again."),
				};
				return area.refresh();
			}
			const name = st.amend;
			const outcome = await area.send(st, TCK_CHEM.amend, {
				name,
				values: JSON.stringify(this.manualValues(st)),
				reason,
				confirm: 1,
				client_ts: TcFlow.clientTs(),
			});
			if (!outcome.ok) {
				st.notice = outcome.error;
				return area.refresh();
			}
			st.amend = null;
			st.preview = null;
			st.panel = null;
			st.form = { ...(st.form || {}), m_qty: "", m_note: "", m_reason: "" };
			await this.load(area, st, true);
			st.notice = {
				tone: "pass",
				title: __("Row {0} edited: new row {1}", [name, outcome.data.name]),
			};
			area.refresh();
			return area.reloadCounts();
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
			st.panel = null;
			st.form = { ...(st.form || {}), m_qty: "", m_note: "" };
			await this.load(area, st, true);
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
			area.refresh();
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
			await this.load(area, st, true);
			st.notice = {
				tone: "pass",
				title: __("Source {0} kept for {1}, {2}", [
					TcKsnkCompliance.sourceLabel(source),
					row.dept.department_name,
					TcFlowKsnk.monthLabel(row.item.period),
				]),
			};
			area.refresh();
			return area.reloadCounts();
		}
		if (action === "i-check") {
			const imp = st.imp || {};
			const outcome = await area.send(st, TCK_CHEM.check, {
				kind: st.data.import_kind,
				file_url: imp.file_url,
				profile: this.importProfile(st),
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
				profile: this.importProfile(st),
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
			await this.load(area, st, true);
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
			area.refresh();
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
window.TcKsnkReport = TcKsnkReport;
