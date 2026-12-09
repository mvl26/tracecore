/* global TcFlow, TcFlowKsnk */
// Khu Vi sinh – Cách ly trên trang home (FEAT-119, A-173; demo v2 docs/design-refs/A-173/demo-ksnk-v2-5khu.html).
// Thay màn SCR-59 (Vi sinh & đa kháng), SCR-60 (Lệnh cách ly & phòng cách ly), SCR-61 (Ổ dịch & khai báo bệnh truyền
// nhiễm) của Page tc-ksnk. Mỗi màn một việc: thẻ chủng đa kháng mới → lập lệnh cách ly (điền sẵn từ chủng), nhập file
// WHONET/CSV và nhập tay theo bước, kháng sinh đồ quý; cách ly theo 3 bước; ổ dịch: danh sách → chi tiết (đường cong
// dịch dạng ô, ca, biện pháp), khai báo bệnh truyền nhiễm. Gọi RPC hiện có (tracecore.v1.micro.*, isolation.*,
// outbreak.*, imports.*); ghi @idempotent qua area.send. Mã người bệnh luôn dạng che; R13 chỉ thấy số liệu tổng hợp.

const TCK_MICRO = {
	overview: "tracecore.v1.micro.overview",
	preview: "tracecore.v1.micro.manual_preview",
	entry: "tracecore.v1.micro.manual_entry",
	check: "tracecore.v1.imports.check",
	run: "tracecore.v1.imports.run",
	batch: "tracecore.v1.imports.batch",
};
const TCK_ISO = {
	overview: "tracecore.v1.isolation.overview",
	create: "tracecore.v1.isolation.create_order",
	close: "tracecore.v1.isolation.close_order",
	cancel: "tracecore.v1.isolation.cancel_order",
};
const TCK_OB = {
	overview: "tracecore.v1.outbreak.overview",
	candidates: "tracecore.v1.outbreak.candidates",
	dismiss: "tracecore.v1.outbreak.dismiss_alert",
	open: "tracecore.v1.outbreak.open_outbreak",
	addCase: "tracecore.v1.outbreak.add_case",
	removeCase: "tracecore.v1.outbreak.remove_case",
	addAction: "tracecore.v1.outbreak.add_action",
	linkNc: "tracecore.v1.outbreak.link_nc",
	controlled: "tracecore.v1.outbreak.set_controlled",
	end: "tracecore.v1.outbreak.end_outbreak",
	cancel: "tracecore.v1.outbreak.cancel_outbreak",
	createReport: "tracecore.v1.outbreak.create_report",
	reported: "tracecore.v1.outbreak.record_reported",
	cancelReport: "tracecore.v1.outbreak.cancel_report",
};
const TCK_REVEAL = "tracecore.v1.patient_code.reveal";
const TCK_REVEAL_ROLES = ["TC R01", "TC R11"];
const TCK_MICRO_SEXES = ["Male", "Female", "Other"];
const TCK_MICRO_RESULTS = ["S", "I", "R"];
const TCK_MICRO_ABX_ROWS = 4;
const TCK_MICRO_ISSUES = 50;
const TCK_MICRO_RECENT = 10;
const TCK_OB_ACTIVE = ["Investigating", "Controlled"];
const TCK_OB_CONTEXT = "Outbreak Investigation";
const TCK_ISO_CONTEXT = "Isolation Order";
const TCK_REPORT_DONE = ["Reported", "Reported late", "Cancelled"];

const TcKsnkMicro = {
	// thanh bước: ✓ cho bước đã qua, chữ đậm cho bước đang làm
	stepsHtml(area, names, current) {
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

	// các quý gần nhất, mới trước: [["2026-4", "Quý 4/2026"], …]
	quarters(count) {
		const now = new Date();
		let year = now.getFullYear();
		let quarter = Math.floor(now.getMonth() / 3) + 1;
		const out = [];
		for (let index = 0; index < count; index += 1) {
			out.push([`${year}-${quarter}`, __("Quarter {0}/{1}", [quarter, year])]);
			quarter -= 1;
			if (!quarter) {
				quarter = 4;
				year -= 1;
			}
		}
		return out;
	},

	text(st, key) {
		return String(((st && st.form) || {})[key] || "").trim();
	},

	block(area, st, title, reason, action) {
		st.notice = { title, reason, action };
		area.refresh();
	},

	off(st) {
		return st.busy ? " disabled" : "";
	},

	// ghi @idempotent: một request cố định cho mỗi thao tác; lỗi chặn hiện inline; trả data hoặc null
	async write(area, st, method, args) {
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.send(st, method, args);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error || {
				title: __("Not saved"),
				reason: __("The server did not accept the request."),
				action: __("Check the data, then try again."),
			};
			area.refresh();
			return null;
		}
		return outcome.data;
	},

	dateTime(area, value) {
		if (!value) return "";
		return `${area.day(value)} ${String(value).slice(11, 16)}`.trim();
	},

	nowLocal() {
		return String(frappe.datetime.now_datetime() || "")
			.slice(0, 16)
			.replace(" ", "T");
	},

	today() {
		return frappe.datetime.get_today();
	},

	mono(area, value) {
		return `<span class="tcf-mono">${area.esc(value || "")}</span>`;
	},

	back(area, action, label, extra = "") {
		return `<button type="button" class="tck-link" data-k="${area.esc(
			action
		)}"${extra}>‹ ${area.esc(label)}</button>`;
	},

	textarea(area, name, value, attrs = "") {
		return `<textarea class="tcf-input" data-f="${area.esc(
			name
		)}" rows="3" ${attrs}>${area.esc(value || "")}</textarea>`;
	},

	warningsHtml(area, warnings) {
		const list = (warnings || []).filter(Boolean);
		if (!list.length) return "";
		return area.msgHtml({
			tone: "warn",
			title: list[0],
			reason: list.slice(1).join(" "),
		});
	},

	info(area, rows) {
		return `<div class="tck-rows">${rows
			.filter(([, value]) => value !== "" && value !== null && value !== undefined)
			.map(
				([label, value]) =>
					`<div class="tck-rowbtn"><span class="tck-task-t"><small>${area.esc(
						label
					)}</small><b>${value}</b></span></div>`
			)
			.join("")}</div>`;
	},

	canReveal() {
		return (frappe.user_roles || []).some((role) => TCK_REVEAL_ROLES.includes(role));
	},

	// mã người bệnh đầy đủ (R01/R11): lý do bắt buộc nhập ngay trên màn, hiện tại chỗ, không lưu
	revealHtml(area, st, name) {
		if (!TcKsnkMicro.canReveal()) return "";
		if (st.revealed && st.revealed.name === name)
			return `<p class="tlw-hint">${area.esc(
				__("Full patient code")
			)}: <b class="tcf-mono">${area.esc(
				st.revealed.code
			)}</b> <button type="button" class="tck-link" data-k="reveal-hide">${area.esc(
				__("Hide", null, "KSNK")
			)}</button></p>`;
		if (st.revealAsk === name)
			return `<div class="tlw-row">${area.input(
				`reveal:${name}`,
				(st.form || {})[`reveal:${name}`],
				`type="text" data-autofocus placeholder="${area.esc(
					__("Reason for viewing the full patient code")
				)}"`
			)}<button type="button" class="tcf-btn tcf-btn-secondary" data-k="reveal-back">${area.esc(
				__("Back")
			)}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="reveal" data-name="${area.esc(
				name
			)}">${area.esc(__("Show", null, "KSNK"))}</button></div>`;
		return `<button type="button" class="tck-link" data-k="reveal-ask" data-name="${area.esc(
			name
		)}">${area.esc(__("View full patient code…"))}</button>`;
	},

	// nút xem mã đầy đủ; trả true khi đã xử lý action
	async revealAct(area, action, el, st, doctype) {
		if (action === "reveal-ask") {
			st.revealAsk = el.dataset.name;
			st.revealed = null;
			area.refresh();
			return true;
		}
		if (action === "reveal-back" || action === "reveal-hide") {
			st.revealAsk = null;
			st.revealed = null;
			area.refresh();
			return true;
		}
		if (action !== "reveal") return false;
		const name = el.dataset.name;
		const reason = TcKsnkMicro.text(st, `reveal:${name}`);
		if (!reason) {
			TcKsnkMicro.block(
				area,
				st,
				__("Reason required"),
				__(
					"Viewing the full patient code needs a reason; it is written to the audit log."
				),
				__("Type the reason, then choose Show.")
			);
			return true;
		}
		const outcome = await area.desk(
			TCK_REVEAL,
			{ doctype, name, reason, client_ts: TcFlow.clientTs() },
			true
		);
		if (!outcome.ok) st.notice = outcome.error;
		else {
			st.revealAsk = null;
			st.revealed = { name, code: outcome.data.patient_code };
			st.form = { ...(st.form || {}), [`reveal:${name}`]: "" };
		}
		area.refresh();
		return true;
	},
};

// ================= 1. Vi sinh & đa kháng (SCR-59): chủng đa kháng mới, nhập file / nhập tay, kháng sinh đồ =================
window.TcKsnkPanels["vi-sinh"] = {
	async load(area, st, keepNotice) {
		if (!keepNotice) st.notice = null;
		st.state = "loading";
		area.refresh();
		const args = {};
		if (st.year) args.year = st.year;
		if (st.quarter) args.quarter = st.quarter;
		if (st.organism) args.organism = st.organism;
		const [micro, iso] = await Promise.all([
			area.desk(TCK_MICRO.overview, args),
			area.desk(TCK_ISO.overview, {}),
		]);
		if (!micro.ok) {
			st.state = "error";
			st.error = micro.error;
			return area.refresh();
		}
		st.state = "ready";
		st.data = micro.data;
		st.year = st.data.year;
		st.quarter = st.data.quarter;
		st.organism = (st.data.antibiogram || {}).organism || "";
		st.iso = iso.ok ? iso.data : null;
		area.refresh();
	},

	// chủng đã có lệnh cách ly đang mở (đọc được danh sách lệnh thì mới biết)
	ordered(st) {
		const iso = st.iso || {};
		return new Set((iso.orders || []).map((row) => row.isolate).filter(Boolean));
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		if (st.view === "file") return this.importHtml(area, st);
		if (st.view === "manual") return this.manualHtml(area, st);
		return `<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			__("Microbiology and multidrug resistance")
		)}</h2><p class="tck-lead">${area.esc(
			__(
				"Statistics use only the first isolate of each patient and organism in the quarter."
			)
		)}</p></div></div>${area.msgHtml(st.notice)}${this.mdroHtml(area, st)}${this.tilesHtml(
			area,
			st
		)}${this.recentHtml(area, st)}${this.antibiogramHtml(area, st)}${this.rulesHtml(
			area,
			st
		)}`;
	},

	mdroHtml(area, st) {
		const data = st.data;
		if (!data.can_read_isolates) return "";
		const pending =
			data.pending && data.pending.count
				? `<div class="tlw-msg" data-tone="warn" role="status"><p class="tlw-msg-title">${area.esc(
						__("{0} new multidrug-resistant isolate(s) not handled yet", [
							data.pending.count,
						])
				  )}</p><p>${area.esc(
						__(
							"Infection control staff, the department and its network members were notified at {0}.",
							[TcKsnkMicro.dateTime(area, data.pending.first_sent)]
						)
				  )}</p><p>${area.deskLink(
						"/app/notifications",
						__("Open notifications")
				  )}</p></div>`
				: "";
		const known = Boolean(st.iso && st.iso.can_read_orders);
		const ordered = this.ordered(st);
		const rows = (data.recent || []).filter((row) => row.is_mdro && !ordered.has(row.name));
		if (!rows.length) return pending;
		const canOrder = !st.iso || st.iso.can_write;
		return `${pending}<h3 class="tck-h">${area.esc(
			__("New multidrug-resistant isolates — action needed")
		)}</h3>${rows
			.map(
				(row) =>
					`<div class="tck-decide"><div class="tck-task-t"><b>${area.esc(
						[
							row.mdro_flags,
							row.organism_name || row.organism,
							row.department_name || row.department,
						]
							.filter(Boolean)
							.join(" · ")
					)}</b><small>${TcKsnkMicro.mono(
						area,
						`${row.lab_sample_id || row.name} · ${row.patient_code_masked || ""}`
					)} · ${area.esc(
						[
							row.specimen_type,
							area.day(row.collected_on),
							known ? __("no isolation order yet") : "",
						]
							.filter(Boolean)
							.join(" · ")
					)}</small></div>${row.pending ? area.dot("warn", __("Not handled")) : ""}${
						canOrder
							? `<button type="button" class="tcf-btn" data-k="isolate" data-name="${area.esc(
									row.name
							  )}">${area.esc(__("Create isolation order"))}</button>`
							: ""
					}${area.deskLink(
						`/app/microbiology-isolate/${encodeURIComponent(row.name)}`,
						__("Open isolate")
					)}</div>`
			)
			.join("")}`;
	},

	tilesHtml(area, st) {
		const data = st.data;
		// người chỉ đọc (trưởng khoa KSNK): nói rõ ai nhập kết quả thay vì để thẻ "nhập" trống (FR-M14-01.3)
		if (!data.can_import && !data.can_manual)
			return data.can_read_isolates
				? `<p class="tlw-hint">${area.esc(
						__(
							"Microbiology results are entered by infection control staff: WHONET / CSV file or one result by hand. New isolates appear below."
						)
				  )}</p>`
				: "";
		const tile = (view, icon, label, hint) =>
			`<button type="button" class="tck-act" data-k="view" data-view="${view}"><span class="tck-act-ic" aria-hidden="true">${TcFlowKsnk.icon(
				icon
			)}</span><b>${area.esc(label)}</b><span>${area.esc(hint)}</span></button>`;
		return `<div class="tck-acts3">${
			data.can_import
				? tile(
						"file",
						"ghi-phieu",
						__("Import WHONET / CSV file"),
						__("Choose the file → check each row → save.")
				  )
				: ""
		}${
			data.can_manual
				? tile(
						"manual",
						"vi-sinh",
						__("Enter one result by hand"),
						__("Fill in → review with the multidrug-resistant label → confirm.")
				  )
				: ""
		}</div>`;
	},

	recentHtml(area, st) {
		const data = st.data;
		if (!data.can_read_isolates) return "";
		const all = data.recent || [];
		const rows = st.allRecent ? all : all.slice(0, TCK_MICRO_RECENT);
		const line = (row) =>
			`<div class="tck-rowbtn"><span class="tck-task-t"><b>${TcKsnkMicro.mono(
				area,
				row.lab_sample_id || row.name
			)} · ${area.esc(row.organism_name || row.organism)}</b><small>${TcKsnkMicro.mono(
				area,
				row.patient_code_masked
			)} · ${area.esc(
				[
					row.department_name || row.department,
					row.specimen_type,
					area.day(row.collected_on),
					row.is_first_isolate ? __("First isolate") : __("Repeat isolate"),
				]
					.filter(Boolean)
					.join(" · ")
			)}</small></span>${
				(row.history || []).length
					? area.dot("warn", __("Previously carried {0}", [row.history.join(", ")]))
					: ""
			}${
				row.is_mdro
					? area.dot("fail", row.mdro_flags || __("Multidrug resistant"))
					: area.dot("neutral", __("Not multidrug resistant"))
			}<a class="tck-link" href="/app/microbiology-isolate/${encodeURIComponent(
				row.name
			)}">${area.esc(__("Open"))} ›</a></div>`;
		return `<h3 class="tck-h">${area.esc(__("Isolates in the last 7 days"))}</h3>${
			all.length
				? `<div class="tck-rows">${rows.map(line).join("")}</div>${
						all.length > rows.length
							? `<button type="button" class="tck-link" data-k="recent-all">${area.esc(
									__("Show {0} more", [all.length - rows.length])
							  )}</button>`
							: ""
				  }`
				: area.emptyHtml(__("No isolate recorded in the last 7 days."))
		}`;
	},

	antibiogramHtml(area, st) {
		const data = st.data;
		const ab = data.antibiogram || {};
		const rows = ab.rows || [];
		const current = `${data.year}-${data.quarter}`;
		const chips = TcKsnkMicro.quarters(4)
			.map(
				([key, label]) =>
					`<button type="button" class="tck-chip" data-k="quarter" data-value="${key}" aria-pressed="${String(
						key === current
					)}">${area.esc(label)}</button>`
			)
			.join("");
		const organisms = (data.organisms || []).map((row) => [
			row.organism,
			`${row.organism_name || row.organism} (${row.first_isolates})`,
		]);
		const report = `${data.report}?year=${encodeURIComponent(
			data.year
		)}&quarter=${encodeURIComponent(data.quarter)}`;
		const bars = rows.length
			? `<div class="tck-bars">${rows
					.map(
						(row) =>
							`<div class="tck-bar"><span>${area.esc(
								row.antibiotic_name || row.antibiotic
							)}</span><div class="tck-track"><span style="width:${Math.min(
								100,
								Number(row.r_pct) || 0
							)}%"></span></div><b>${area.esc(TcFlowKsnk.percent(row.r_pct))}</b>${
								row.small_sample
									? area.dot(
											"warn",
											__("Small sample (n < {0})", [ab.threshold])
									  )
									: `<span class="tlw-hint">${area.esc(
											__("n = {0}", [row.tested])
									  )}</span>`
							}</div>`
					)
					.join("")}</div>`
			: area.emptyHtml(__("No first isolate in this quarter."));
		const table = rows.length
			? `<details class="tck-more"${
					st.more ? " open" : ""
			  }><summary data-k="more">${area.esc(
					__("Antibiogram table: S, I, R and isolates tested")
			  )}</summary><table class="tcf-table tlw-table"><thead><tr><th>${area.esc(
					__("Antibiotic")
			  )}</th><th class="tck-num">S %</th><th class="tck-num">I %</th><th class="tck-num">R %</th><th class="tck-num">${area.esc(
					__("Isolates tested")
			  )}</th></tr></thead><tbody>${rows
					.map(
						(row) =>
							`<tr><td>${
								row.antibiotic_name
									? `${area.esc(row.antibiotic_name)} ${TcKsnkMicro.mono(
											area,
											row.antibiotic
									  )}`
									: TcKsnkMicro.mono(area, row.antibiotic)
							}</td><td class="tck-num">${area.esc(
								TcFlowKsnk.percent(row.s_pct)
							)}</td><td class="tck-num">${area.esc(
								TcFlowKsnk.percent(row.i_pct)
							)}</td><td class="tck-num">${area.esc(
								TcFlowKsnk.percent(row.r_pct)
							)}</td><td class="tck-num">${area.esc(row.tested)}</td></tr>`
					)
					.join("")}</tbody></table></details>`
			: "";
		return `<h3 class="tck-h">${area.esc(
			__("Antibiogram {0} · resistance rate (R)", [ab.organism_name || "—"])
		)}</h3><div class="tck-headrow"><div class="tck-chips">${chips}</div>${
			organisms.length
				? `<div class="tlw-row">${area.field(
						__("Organism", null, "Microbiology Isolate"),
						area.select("organism", organisms, ab.organism)
				  )}</div>`
				: ""
		}</div><p class="tlw-hint">${area.esc(
			__("n = {0} first isolates", [ab.first_isolates || 0])
		)}</p>${bars}${table}<div class="tlw-actions">${area.deskLink(
			report,
			__("Export quarterly resistance report")
		)}</div>`;
	},

	rulesHtml(area, st) {
		const rules = st.data.rules || {};
		return `<div class="tck-headrow"><p class="tlw-hint">${area.esc(
			__("Approved multidrug resistance rules: {0}", [rules.approved || 0])
		)} ${
			rules.draft
				? area.dot(
						"warn",
						__("{0} draft(s) awaiting approval by the head of infection control", [
							rules.draft,
						])
				  )
				: ""
		}</p><div class="tlw-actions">${area.deskLink(
			"/app/mdro-rule",
			__("Multidrug resistance rules")
		)}${
			rules.can_create
				? area.deskLink("/app/mdro-rule/new", __("New multidrug resistance rule"))
				: ""
		}</div></div>`;
	},

	profile(st) {
		return (st.form || {}).i_profile || ((st.data.profiles || [])[0] || {}).name || "";
	},

	// hướng dẫn tạo hồ sơ ánh xạ: mỗi dòng hồ sơ ghép "Cột trong file" với một "Trường nhập" dưới đây
	profileGuideHtml(area, data) {
		const columns = data.import_columns || [];
		const rows = columns
			.map(
				(column) =>
					`<tr><td class="tcf-mono">${area.esc(column.field)}</td><td>${area.esc(
						column.label
					)}${column.required ? " *" : ""}</td><td>${area.esc(
						column.help || ""
					)}</td></tr>`
			)
			.join("");
		return `<div class="tck-box"><p class="tck-lead">${area.esc(
			__("How to create the profile")
		)}</p><ol><li>${area.esc(
			__(
				"Give the profile a name, keep the import type microbiology and choose the file format (CSV or Excel) of the laboratory file."
			)
		)}</li><li>${area.esc(
			__(
				"In Columns, add one line per file column: the column title as written in the file, and the import field it fills."
			)
		)}</li><li>${area.esc(
			__("Fields marked * must be mapped. Save the profile, then come back here to import.")
		)}</li></ol>${
			rows
				? `<table class="tcf-table tlw-table"><thead><tr><th>${area.esc(
						__("Import field")
				  )}</th><th>${area.esc(__("Meaning", null, "KSNK"))}</th><th>${area.esc(
						__("Note", null, "KSNK")
				  )}</th></tr></thead><tbody>${rows}</tbody></table>`
				: ""
		}${(data.import_guide || [])
			.map((line) => `<p class="tlw-hint">${area.esc(line)}</p>`)
			.join("")}${
			data.template
				? `<p class="tlw-hint"><a class="tck-link" href="${area.esc(
						data.template
				  )}" download>${area.esc(
						__("Download the Excel template with these columns")
				  )}</a></p>`
				: ""
		}</div>`;
	},

	// màn con nhập file: hồ sơ ánh xạ → chọn file → kiểm từng dòng → lưu dòng hợp lệ
	importHtml(area, st) {
		const data = st.data;
		const imp = st.imp || {};
		const profiles = data.profiles || [];
		const profile = this.profile(st);
		const chosen = profiles.find((row) => row.name === profile);
		const accept = chosen && chosen.file_format === "CSV" ? ".csv" : ".xlsx";
		const check = imp.check;
		const stage = check ? 4 : imp.file_url ? 3 : profile ? 2 : 1;
		const issues = (check && check.issues) || [];
		const count = (value) => (Array.isArray(value) ? value.length : Number(value) || 0);
		const noProfile = profiles.length
			? `<div class="tlw-actions">${area.deskLink(
					data.profile_list,
					__("Mapping profiles")
			  )}${area.deskLink(data.profile_form, __("Create mapping profile"))}</div>`
			: `${area.msgHtml({
					tone: "warn",
					title: __("No mapping profile for microbiology files yet."),
					reason: __("A mapping profile tells which file column is which field."),
					action: __("Create the profile, then come back to import."),
			  })}${this.profileGuideHtml(area, data)}<div class="tlw-actions">${area.deskLink(
					data.profile_form,
					__("Create mapping profile"),
					true
			  )}</div>`;
		const result = check
			? `<div class="tck-kpi3"><div class="tck-kpi"><b>${area.esc(
					check.valid
			  )}</b><span>${area.esc(
					__("valid rows of {0}", [check.total])
			  )}</span></div><div class="tck-kpi"><b>${area.esc(
					count(check.existing)
			  )}</b><span>${area.esc(
					__("duplicates (lab sample ID, organism) — skipped")
			  )}</span></div><div class="tck-kpi"><b>${area.esc(
					issues.length
			  )}</b><span>${area.esc(__("errors"))}</span></div></div>${TcKsnkMicro.warningsHtml(
					area,
					check.warnings
			  )}${
					issues.length
						? `<table class="tcf-table tlw-table"><thead><tr><th class="tck-num">${area.esc(
								__("Row", null, "KSNK")
						  )}</th><th>${area.esc(__("Column", null, "KSNK"))}</th><th>${area.esc(
								__("Reason", null, "KSNK")
						  )}</th></tr></thead><tbody>${issues
								.slice(0, TCK_MICRO_ISSUES)
								.map(
									(issue) =>
										`<tr><td class="tck-num">${area.esc(
											issue.row
										)}</td><td class="tcf-mono">${area.esc(
											issue.field || ""
										)}</td><td>${area.esc(issue.reason)}</td></tr>`
								)
								.join("")}</tbody></table>${
								issues.length > TCK_MICRO_ISSUES
									? `<p class="tlw-hint">${area.esc(
											__("Only the first {0} errors are listed.", [
												TCK_MICRO_ISSUES,
											])
									  )}</p>`
									: ""
						  }`
						: ""
			  }`
			: "";
		return `${TcKsnkMicro.back(area, "view", __("Microbiology"), ' data-view=""')}
			<h2 class="tck-h2">${area.esc(__("Import WHONET / CSV file"))}</h2>${TcKsnkMicro.stepsHtml(
			area,
			[
				__("Map columns"),
				__("Choose file"),
				__("Check each row"),
				__("Save", null, "Microbiology import"),
			],
			stage
		)}${area.msgHtml(st.notice)}${noProfile}
			<div class="tck-box"><div class="tlw-row">${area.field(
				__("Mapping profile"),
				area.select(
					"i_profile",
					profiles.map((row) => [row.name, `${row.name} (${row.file_format || ""})`]),
					profile,
					""
				)
			)}${area.field(
			__("File", null, "KSNK"),
			`<input class="tcf-input" type="file" data-k-file="import" accept="${accept}"${
				profile ? "" : " disabled"
			}>${imp.file_name ? `<small class="tcf-mono">${area.esc(imp.file_name)}</small>` : ""}`
		)}</div>${
			imp.uploading ? `<p class="tlw-hint">${area.esc(__("Uploading the file..."))}</p>` : ""
		}${result}</div>
			<div class="tck-bottom"><span class="tck-sp"></span>${
				check
					? `<button type="button" class="tcf-btn" data-k="i-run"${
							check.valid && !st.busy ? "" : " disabled"
					  }>${area.esc(__("Save {0} valid rows", [check.valid]))}</button>`
					: `<button type="button" class="tcf-btn" data-k="i-check"${
							imp.file_url && profile && !st.busy ? "" : " disabled"
					  }>${area.esc(__("Check each row"))}</button>`
			}</div>`;
	},

	manualValues(st) {
		const form = st.form || {};
		const value = (key) => String(form[key] || "").trim() || null;
		const values = {
			lab_sample_id: value("m_lab"),
			organism: value("m_organism"),
			patient_code: value("m_patient"),
			birth_year: value("m_birth"),
			sex: value("m_sex"),
			department: value("m_department"),
			specimen_type: value("m_specimen"),
			collected_on: value("m_collected"),
		};
		const susceptibility = [];
		for (let index = 0; index < (st.abx || TCK_MICRO_ABX_ROWS); index += 1) {
			const antibiotic = String(form[`a_ab:${index}`] || "").trim();
			const result = String(form[`a_res:${index}`] || "").trim();
			if (antibiotic || result)
				susceptibility.push({
					antibiotic,
					result,
					mic: String(form[`a_mic:${index}`] || "").trim() || null,
				});
		}
		return { values, susceptibility };
	},

	// màn con nhập tay: điền → xem lại (nhãn đa kháng theo quy tắc đã duyệt) → xác nhận
	manualHtml(area, st) {
		const data = st.data;
		const form = st.form || {};
		const preview = st.preview;
		const head = `${TcKsnkMicro.back(area, "view", __("Microbiology"), ' data-view=""')}
			<h2 class="tck-h2">${area.esc(__("Enter one result by hand"))}</h2>${TcKsnkMicro.stepsHtml(
			area,
			[__("Fill in the result"), __("Review", null, "KSNK"), __("Confirm")],
			preview ? 2 : 1
		)}${area.msgHtml(st.notice)}`;
		if (preview) {
			const labels = preview.mdro_labels || [];
			const abx = (preview.susceptibility || [])
				.map(
					(row) =>
						`${row.antibiotic_name || row.antibiotic} ${row.result}${
							row.mic ? ` (${row.mic})` : ""
						}`
				)
				.join(", ");
			return `${head}<div class="tlw-msg" data-tone="${
				labels.length ? "warn" : "pass"
			}" role="status"><p class="tlw-msg-title">${area.esc(
				__("Check before saving")
			)}: ${area.esc(
				[
					preview.lab_sample_id,
					preview.organism_name,
					preview.patient_code_masked,
					preview.department_name,
					area.day(preview.collected_on),
				]
					.filter(Boolean)
					.join(" · ")
			)}</p><p>${area.esc(abx || __("No antibiotic result"))}</p><p>${area.esc(
				labels.length
					? __(
							"Multidrug-resistant label from the approved rules: {0}. On saving, infection control, the department and its network members are notified.",
							[labels.join(", ")]
					  )
					: __("Not multidrug resistant by the approved rules.")
			)}</p></div>
			<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn tcf-btn-secondary" data-k="m-edit">${area.esc(
				__("Edit", null, "KSNK")
			)}</button><button type="button" class="tcf-btn" data-k="m-save"${TcKsnkMicro.off(
				st
			)}>${area.esc(__("Confirm and save"))}</button></div>`;
		}
		const catalog = (data.catalog || []).map((row) => [
			row.name,
			row.organism_name || row.name,
		]);
		const departments = area.departments().map((row) => [row.name, row.label || row.name]);
		const abxRows = Array.from({ length: st.abx || TCK_MICRO_ABX_ROWS })
			.map(
				(_, index) =>
					`<tr><td>${area.input(
						`a_ab:${index}`,
						form[`a_ab:${index}`],
						'type="text" autocomplete="off"',
						"tcf-mono"
					)}</td><td>${area.select(
						`a_res:${index}`,
						TCK_MICRO_RESULTS.map((value) => [value, value]),
						form[`a_res:${index}`],
						""
					)}</td><td>${area.input(
						`a_mic:${index}`,
						form[`a_mic:${index}`],
						'type="text"'
					)}</td></tr>`
			)
			.join("");
		return `${head}<div class="tck-box"><div class="tlw-row">${area.field(
			`${__("Lab Sample ID")} *`,
			area.input("m_lab", form.m_lab, 'type="text" autocomplete="off"', "tcf-mono")
		)}${area.field(
			`${__("Organism", null, "Microbiology Isolate")} *`,
			area.select("m_organism", catalog, form.m_organism, "")
		)}${area.field(
			`${__("Collection Date")} *`,
			area.input("m_collected", form.m_collected, 'type="date"')
		)}</div><div class="tlw-row">${area.field(
			`${__("Patient Code")} *`,
			area.input(
				"m_patient",
				form.m_patient,
				'type="text" autocomplete="off" maxlength="64"',
				"tcf-mono"
			)
		)}${area.field(
			__("Birth Year"),
			area.input("m_birth", form.m_birth, 'type="number" min="1900" step="1"')
		)}${area.field(
			__("Sex"),
			area.select(
				"m_sex",
				TCK_MICRO_SEXES.map((value) => [value, __(value)]),
				form.m_sex,
				""
			)
		)}</div><div class="tlw-row">${area.field(
			`${__("Department")} *`,
			area.select("m_department", departments, form.m_department, "")
		)}${area.field(
			__("Specimen Type"),
			area.input("m_specimen", form.m_specimen, 'type="text"')
		)}</div><p class="tlw-hint">${area.esc(
			__("The patient code is encrypted and shown masked. Do not enter the patient name.")
		)}</p>
			<table class="tcf-table tlw-table"><thead><tr><th>${area.esc(
				__("Antibiotic Code")
			)}</th><th>${area.esc(__("Result"))}</th><th>${area.esc(
			__("MIC or Zone")
		)}</th></tr></thead><tbody>${abxRows}</tbody></table><button type="button" class="tck-link" data-k="abx-add">+ ${area.esc(
			__("Add antibiotic")
		)}</button></div>
			<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="m-check"${TcKsnkMicro.off(
				st
			)}>${area.esc(__("Check the result"))}</button></div>`;
	},

	field(area, name, el, st) {
		if (name === "organism") {
			st.organism = el.value;
			return this.load(area, st);
		}
		if (name === "i_profile") {
			st.imp = null;
			return area.refresh();
		}
		if (name.startsWith("m_") || name.startsWith("a_")) st.preview = null;
	},

	async act(area, action, el, st) {
		if (action === "more") {
			st.more = !st.more;
			return;
		}
		if (action === "view") {
			st.view = el.dataset.view || null;
			st.notice = null;
			st.preview = null;
			return area.refresh();
		}
		if (action === "isolate") {
			area.st("cach-ly").isolate = el.dataset.name;
			return area.go("cach-ly");
		}
		if (action === "quarter") {
			const [year, quarter] = String(el.dataset.value).split("-");
			st.year = year;
			st.quarter = quarter;
			st.organism = "";
			return this.load(area, st);
		}
		if (action === "recent-all") {
			st.allRecent = true;
			return area.refresh();
		}
		if (action === "abx-add") {
			st.abx = (st.abx || TCK_MICRO_ABX_ROWS) + 1;
			return area.refresh();
		}
		st.notice = null;
		if (action === "m-check") return this.check(area, st);
		if (action === "m-edit") {
			st.preview = null;
			return area.refresh();
		}
		if (action === "m-save") return this.save(area, st);
		if (action === "i-check") return this.importCheck(area, st);
		if (action === "i-run") return this.importRun(area, st);
	},

	async check(area, st) {
		const args = this.manualValues(st);
		const labels = {
			lab_sample_id: __("Lab Sample ID"),
			organism: __("Organism", null, "Microbiology Isolate"),
			patient_code: __("Patient Code"),
			department: __("Department"),
			collected_on: __("Collection Date"),
		};
		const missing = Object.keys(labels).filter((key) => !args.values[key]);
		if (missing.length)
			return TcKsnkMicro.block(
				area,
				st,
				__("Result not complete"),
				__("Not filled in: {0}.", [missing.map((key) => labels[key]).join(", ")]),
				__("Fill in the fields marked *, then check again.")
			);
		st.busy = true;
		area.refresh();
		const outcome = await area.desk(TCK_MICRO.preview, args, true);
		st.busy = false;
		if (!outcome.ok) st.notice = outcome.error;
		else {
			st.preview = outcome.data.preview;
			st.saveArgs = { ...args, confirm: 1 };
		}
		area.refresh();
	},

	async save(area, st) {
		if (!st.saveArgs) return;
		const data = await TcKsnkMicro.write(area, st, TCK_MICRO.entry, st.saveArgs);
		if (!data) return;
		const keep = (st.form || {}).m_department;
		st.form = Object.fromEntries(
			Object.entries(st.form || {}).filter(
				([key]) => !key.startsWith("m_") && !key.startsWith("a_")
			)
		);
		st.form.m_department = keep;
		st.preview = null;
		st.saveArgs = null;
		st.abx = null;
		st.view = null;
		await this.load(area, st, true);
		st.notice = {
			tone: data.is_mdro ? "warn" : "pass",
			title: __("Isolate {0} saved.", [data.isolate]),
			reason: data.is_mdro
				? __("Multidrug resistant: {0}. Create the isolation order from the card below.", [
						data.mdro_flags,
				  ])
				: "",
		};
		area.refresh();
		area.reloadCounts();
	},

	async importCheck(area, st) {
		const imp = st.imp || {};
		st.busy = true;
		area.refresh();
		const outcome = await area.desk(
			TCK_MICRO.check,
			{ kind: st.data.import_kind, file_url: imp.file_url, profile: this.profile(st) },
			true
		);
		st.busy = false;
		if (!outcome.ok) st.notice = outcome.error;
		else st.imp = { ...imp, check: outcome.data };
		area.refresh();
	},

	async importRun(area, st) {
		const imp = st.imp || {};
		const data = await TcKsnkMicro.write(area, st, TCK_MICRO.run, {
			kind: st.data.import_kind,
			file_url: imp.file_url,
			profile: this.profile(st),
		});
		if (!data) return;
		const batch = await area.desk(TCK_MICRO.batch, { name: data.batch });
		const b = batch.ok ? batch.data : { name: data.batch, status: data.status };
		st.imp = null;
		st.view = null;
		await this.load(area, st, true);
		st.notice = {
			tone: "pass",
			title:
				b.status === "Done"
					? __("Import {0}: {1} saved, {2} already existed, {3} errors.", [
							b.name || data.batch,
							b.created,
							b.skipped,
							b.failed,
					  ])
					: __(
							"Import {0} is running in the background; reload the screen in a moment.",
							[b.name || data.batch]
					  ),
		};
		area.refresh();
		area.reloadCounts();
	},

	// chọn file nhập: tải lên riêng tư bằng /api/method/upload_file, không dùng dialog của Frappe
	async upload(area, st, input) {
		const file = input.files && input.files[0];
		if (!file) return;
		st.notice = null;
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

// ================= 2. Cách ly (SCR-60): đang cách ly → kết thúc / hủy; lập lệnh 3 bước; phòng cách ly theo khoa =================
window.TcKsnkPanels["cach-ly"] = {
	async load(area, st, keepNotice) {
		if (!keepNotice) st.notice = null;
		// đến từ thẻ chủng đa kháng (khu Vi sinh): mở thẳng bước 1 của lập lệnh, điền sẵn từ chủng
		if (st.isolate && st.isolate !== st.startedFor) {
			st.startedFor = st.isolate;
			st.view = "new";
			st.step = 1;
			st.room = null;
			st.roomChosen = false;
			st.warnings = null;
			st.form = {};
		}
		st.state = "loading";
		area.refresh();
		const [iso, micro] = await Promise.all([
			area.desk(TCK_ISO.overview, st.isolate ? { isolate: st.isolate } : {}),
			area.desk(TCK_MICRO.overview, {}),
		]);
		if (!iso.ok) {
			st.state = "error";
			st.error = iso.error;
			return area.refresh();
		}
		st.state = "ready";
		st.data = iso.data;
		st.micro = micro.ok ? micro.data : null;
		const prefill = st.data.prefill;
		if (st.isolate && !prefill) {
			st.notice = {
				tone: "warn",
				title: __("Isolate not filled in"),
				reason: __("Isolate {0} could not be read for the isolation order.", [st.isolate]),
				action: __("Enter the patient code instead."),
			};
			st.isolate = null;
		}
		if (st.view === "new" && prefill) {
			st.form = st.form || {};
			if (!st.form.n_precaution) st.form.n_precaution = prefill.precaution_type || "";
			if (!st.form.n_reason) st.form.n_reason = prefill.reason || "";
		}
		if (st.view === "order" && !(st.data.orders || []).some((row) => row.name === st.selected))
			st.view = null;
		area.refresh();
	},

	// chủng đa kháng 7 ngày chưa có lệnh cách ly đang mở; null khi không đọc được
	mdroWithout(st) {
		const micro = st.micro;
		if (!micro || !micro.can_read_isolates || !st.data.can_read_orders) return null;
		const ordered = new Set((st.data.orders || []).map((row) => row.isolate).filter(Boolean));
		return (micro.recent || []).filter((row) => row.is_mdro && !ordered.has(row.name)).length;
	},

	precaution(value) {
		return value ? __(value, null, TCK_ISO_CONTEXT) : "";
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		if (st.view === "new" && st.data.can_write) return this.newHtml(area, st);
		if (st.view === "order") return this.orderHtml(area, st);
		if (st.view === "rooms") return this.roomsHtml(area, st);
		return this.mainHtml(area, st);
	},

	mainHtml(area, st) {
		const data = st.data;
		const cov = data.coverage || {};
		const orders = data.orders || [];
		const without = this.mdroWithout(st);
		const kpis = [];
		if (data.can_read_orders) kpis.push([orders.length, __("patients in isolation")]);
		if (without !== null)
			kpis.push([
				without,
				__("multidrug-resistant isolates (7 days) without an isolation order"),
			]);
		kpis.push([
			cov.total === undefined ? "—" : `${cov.covered} / ${cov.total}`,
			__("clinical departments with an isolation room meeting the standard"),
		]);
		const list = data.can_read_orders
			? `<h3 class="tck-h">${area.esc(__("In isolation"))}</h3>${
					orders.length
						? `<div class="tck-rows">${orders
								.map((row) => this.orderRow(area, row))
								.join("")}</div>`
						: area.emptyHtml(__("No patient in isolation."))
			  }<p class="tlw-hint">${area.esc(
					__(
						"Departments create and end their isolation orders on the department portal; infection control follows all departments."
					)
			  )}</p>`
			: "";
		return `<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			__("Isolation")
		)}</h2><p class="tck-lead">${area.esc(
			__("Patients in isolation in the hospital.")
		)}</p></div>${
			data.can_write
				? `<button type="button" class="tcf-btn" data-k="new">+ ${area.esc(
						__("Create isolation order")
				  )}</button>`
				: ""
		}</div>${area.msgHtml(st.notice)}${TcKsnkMicro.warningsHtml(area, st.warnings)}
			<div class="tck-kpi3">${kpis
				.map(
					([value, label]) =>
						`<div class="tck-kpi"><b>${area.esc(value)}</b><span>${area.esc(
							label
						)}</span></div>`
				)
				.join("")}</div>${list}
			<div class="tlw-actions"><button type="button" class="tck-link" data-k="rooms">${area.esc(
				__("Isolation rooms by department")
			)} ›</button>${
			without
				? `<button type="button" class="tck-link" data-k="to-micro">${area.esc(
						__("Multidrug-resistant isolates")
				  )} ›</button>`
				: ""
		}</div>`;
	},

	mdroDot(area, row) {
		const history = row.mdro_history || [];
		if (history.length) return area.dot("fail", __("MDRO: {0}", [history.join(", ")]));
		return row.is_mdro ? area.dot("fail", __("MDRO")) : "";
	},

	orderRow(area, row) {
		return `<button type="button" class="tck-rowbtn" data-k="order" data-name="${area.esc(
			row.name
		)}" aria-label="${area.esc(
			__("Open isolation order of patient {0}, {1}", [
				row.patient_code_masked || "",
				row.department_name || row.department || "",
			])
		)}"><span class="tck-task-t"><b>${TcKsnkMicro.mono(
			area,
			row.patient_code_masked
		)} · ${area.esc(this.precaution(row.precaution_type))}</b><small>${area.esc(
			[
				row.department_name || row.department,
				row.room_code ? __("room {0}", [row.room_code]) : __("bedside isolation"),
				__("day {0}", [row.days]),
				row.reason ? __(row.reason, null, TCK_ISO_CONTEXT) : "",
			]
				.filter(Boolean)
				.join(" · ")
		)}</small></span>${this.mdroDot(area, row)}<span aria-hidden="true">›</span></button>`;
	},

	// màn chi tiết một lệnh: kết thúc (lý do bắt buộc) hoặc hủy nhập nhầm (lý do, R01/R11)
	orderHtml(area, st) {
		const data = st.data;
		const row = (data.orders || []).find((item) => item.name === st.selected);
		if (!row) return this.mainHtml(area, st);
		const form = st.form || {};
		const closable = data.can_write && (!row.is_mdro || data.mdro_close);
		const end = closable
			? `<h3 class="tck-h">${area.esc(
					__("End isolation")
			  )}</h3><div class="tck-box">${area.field(
					`${__("End Reason")} *`,
					area.input(
						`end:${row.name}`,
						form[`end:${row.name}`],
						`type="text" maxlength="500" placeholder="${area.esc(
							__("For example: three negative cultures, patient discharged")
						)}"`
					),
					true
			  )}</div>`
			: row.is_mdro && data.can_write
			? `<p class="tlw-hint">${area.esc(
					__(
						"Only infection control ends an isolation for a multidrug-resistant organism."
					)
			  )}</p>`
			: "";
		const asking = st.cancelAsk === row.name;
		const cancel = data.can_cancel
			? asking
				? `<div class="tck-decide"><div class="tck-task-t"><b>${area.esc(
						__("Cancel this isolation order")
				  )}</b><small>${area.esc(
						__("Use only for an order entered by mistake.")
				  )}</small><div class="tlw-row">${area.input(
						`cancel:${row.name}`,
						form[`cancel:${row.name}`],
						`type="text" data-autofocus placeholder="${area.esc(
							__("Reason for cancelling")
						)}"`
				  )}</div></div><button type="button" class="tcf-btn tcf-btn-secondary" data-k="cancel-back">${area.esc(
						__("Back")
				  )}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="cancel" data-name="${area.esc(
						row.name
				  )}"${TcKsnkMicro.off(st)}>${area.esc(__("Confirm cancel"))}</button></div>`
				: `<button type="button" class="tck-link" data-k="cancel-ask" data-name="${area.esc(
						row.name
				  )}">${area.esc(__("Cancel entry (entered by mistake)…"))}</button>`
			: "";
		return `${TcKsnkMicro.back(area, "back", __("Isolation"))}
			<div class="tck-headrow"><div><h2 class="tck-h2">${TcKsnkMicro.mono(
				area,
				row.patient_code_masked
			)} · ${area.esc(
			this.precaution(row.precaution_type)
		)}</h2><p class="tck-lead">${area.esc(
			[row.department_name || row.department, __("day {0}", [row.days])].join(" · ")
		)}</p></div>${this.mdroDot(area, row)}</div>${area.msgHtml(st.notice)}
			${TcKsnkMicro.revealHtml(area, st, row.name)}
			${TcKsnkMicro.info(area, [
				[
					__("Room"),
					area.esc(row.room_code ? row.room_code : __("No room — bedside isolation")),
				],
				[__("From"), area.esc(TcKsnkMicro.dateTime(area, row.start_at))],
				[
					__("Reason", null, "KSNK"),
					area.esc(
						[
							row.reason ? __(row.reason, null, TCK_ISO_CONTEXT) : "",
							row.reason_detail,
						]
							.filter(Boolean)
							.join(" · ")
					),
				],
				[
					__("Isolate"),
					row.isolate
						? `<a class="tck-link" href="/app/microbiology-isolate/${encodeURIComponent(
								row.isolate
						  )}">${area.esc(row.isolate)} ›</a>`
						: "",
				],
				[__("Isolation order no."), TcKsnkMicro.mono(area, row.name)],
			])}
			${end}
			<div class="tck-bottom">${cancel}${area.deskLink(
			`/app/isolation-order/${encodeURIComponent(row.name)}`,
			__("Open form")
		)}<span class="tck-sp"></span>${
			closable
				? `<button type="button" class="tcf-btn" data-k="close" data-name="${area.esc(
						row.name
				  )}"${TcKsnkMicro.off(st)}>${area.esc(__("End isolation"))}</button>`
				: ""
		}</div>`;
	},

	// người bệnh của lệnh đang lập: từ chủng (che mã) hoặc mã nhập tay (không hiện lại mã rõ)
	who(area, st) {
		const prefill = st.data.prefill;
		if (prefill)
			return `${TcKsnkMicro.mono(area, prefill.patient_code_masked)} · ${area.esc(
				[prefill.mdro_flags || prefill.organism_name, prefill.department_name]
					.filter(Boolean)
					.join(" · ")
			)}`;
		const dept = (st.data.departments || []).find(
			(row) => row.name === (st.form || {}).n_department
		);
		return area.esc(
			[__("Patient code entered"), dept ? dept.label : ""].filter(Boolean).join(" · ")
		);
	},

	// bước 1 "Người bệnh / chủng": gắn lệnh với một chủng đa kháng 7 ngày chưa có lệnh (điền sẵn người bệnh, khoa)
	pickIsolateHtml(area, st) {
		const micro = st.micro;
		if (!micro || !micro.can_read_isolates) return "";
		const ordered = new Set((st.data.orders || []).map((row) => row.isolate).filter(Boolean));
		const rows = (micro.recent || []).filter((row) => row.is_mdro && !ordered.has(row.name));
		if (!rows.length) return "";
		return `<h3 class="tck-h">${area.esc(
			__("Or choose a multidrug-resistant isolate")
		)}</h3><div class="tck-rows">${rows
			.map(
				(row) =>
					`<button type="button" class="tck-rowbtn" data-k="pick-isolate" data-name="${area.esc(
						row.name
					)}"><span class="tck-task-t"><b>${area.esc(
						[row.mdro_flags, row.organism_name || row.organism]
							.filter(Boolean)
							.join(" · ")
					)}</b><small>${TcKsnkMicro.mono(
						area,
						`${row.lab_sample_id || row.name} · ${row.patient_code_masked || ""}`
					)} · ${area.esc(
						[row.department_name || row.department, area.day(row.collected_on)]
							.filter(Boolean)
							.join(" · ")
					)}</small></span><span aria-hidden="true">›</span></button>`
			)
			.join("")}</div>`;
	},

	department(st) {
		const prefill = st.data.prefill;
		return prefill ? prefill.department : (st.form || {}).n_department || "";
	},

	newHtml(area, st) {
		const data = st.data;
		const prefill = data.prefill;
		const form = st.form || {};
		const step = st.step || 1;
		const head = `${TcKsnkMicro.back(area, "back", __("Isolation"))}
			<h2 class="tck-h2">${area.esc(__("Create isolation order"))}</h2>${TcKsnkMicro.stepsHtml(
			area,
			[__("Patient / isolate"), __("Precaution"), __("Room")],
			step
		)}${area.msgHtml(st.notice)}`;
		if (step === 1) {
			const body = prefill
				? `<div class="tck-box"><p class="tck-lead">${this.who(
						area,
						st
				  )}</p><p class="tlw-hint">${area.esc(
						__("From isolate {0}", [prefill.lab_sample_id || prefill.isolate])
				  )}</p></div><button type="button" class="tck-link" data-k="no-isolate">${area.esc(
						__("Enter another patient code")
				  )}</button>`
				: `<div class="tck-box"><div class="tlw-row">${area.field(
						`${__("Department")} *`,
						area.select(
							"n_department",
							(data.departments || []).map((row) => [row.name, row.label]),
							form.n_department,
							""
						)
				  )}${area.field(
						`${__("Patient Code")} *`,
						area.input(
							"n_patient",
							form.n_patient,
							'type="text" autocomplete="off" maxlength="64" data-autofocus',
							"tcf-mono"
						)
				  )}</div><p class="tlw-hint">${area.esc(
						__(
							"The patient code is encrypted and shown masked. Do not enter the patient name."
						)
				  )}</p></div>${this.pickIsolateHtml(area, st)}`;
			return `${head}${body}<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="step" data-step="2">${area.esc(
				__("Next", null, "KSNK")
			)}</button></div>`;
		}
		if (step === 2)
			return `${head}<p class="tck-lead">${this.who(
				area,
				st
			)}</p><div class="tck-box">${area.field(
				`${__("Precaution Type")} *`,
				area.seg(
					"n_precaution",
					(data.precautions || []).map((value) => [value, this.precaution(value)]),
					form.n_precaution
				),
				true
			)}${area.field(
				`${__("Reason", null, "KSNK")} *`,
				area.seg(
					"n_reason",
					(data.reasons || []).map((value) => [value, __(value, null, TCK_ISO_CONTEXT)]),
					form.n_reason
				),
				true
			)}<div class="tlw-row">${area.field(
				__("Reason Details"),
				area.input("n_detail", form.n_detail, 'type="text" maxlength="500"')
			)}${area.field(
				__("Start At"),
				area.input("n_start", form.n_start, 'type="datetime-local"')
			)}</div><p class="tlw-hint">${area.esc(
				__("Start time empty = now.")
			)}</p></div><div class="tck-bottom"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="step" data-step="1">${area.esc(
				__("Back")
			)}</button><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="step" data-step="3">${area.esc(
				__("Next", null, "KSNK")
			)}</button></div>`;
		const department = this.department(st);
		const rooms = (data.rooms || []).filter((row) => row.department === department);
		const tile = (value, title, detail, extra = "") => {
			const chosen = st.roomChosen && (st.room || "") === value;
			return `<button type="button" class="tck-tile" data-k="room" data-room="${area.esc(
				value
			)}" aria-pressed="${String(chosen)}"><b>${area.esc(title)}</b><small>${area.esc(
				detail
			)}</small>${extra}${chosen ? area.dot("pass", __("Chosen")) : ""}</button>`;
		};
		const tiles = rooms.map((room) =>
			tile(
				room.name,
				room.room_code,
				[
					room.free ? __("{0} free", [room.free]) : __("full"),
					room.has_hand_sink ? __("own hand-wash sink") : "",
					room.has_anteroom ? __("anteroom") : "",
					room.negative_pressure ? __("negative pressure") : "",
				]
					.filter(Boolean)
					.join(" · "),
				room.meets_standard
					? area.dot("pass", __("Meets standard"))
					: area.dot("warn", __("Does not meet standard"))
			)
		);
		tiles.push(
			tile("", __("No room — bedside isolation"), __("Isolate at the patient's bed."))
		);
		return `${head}<p class="tck-lead">${this.who(area, st)} · ${area.esc(
			this.precaution(form.n_precaution)
		)}</p>${
			rooms.length ? "" : area.emptyHtml(__("This department has no isolation room."))
		}<div class="tck-tiles">${tiles.join(
			""
		)}</div><div class="tck-bottom"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="step" data-step="2">${area.esc(
			__("Back")
		)}</button><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="create"${
			st.roomChosen && !st.busy ? "" : " disabled"
		}>${area.esc(__("Create isolation order"))}</button></div>`;
	},

	roomsHtml(area, st) {
		const data = st.data;
		const cov = data.coverage || {};
		const groups = new Map();
		(data.rooms || []).forEach((room) => {
			const key = room.department_name || room.department || "";
			if (!groups.has(key)) groups.set(key, []);
			groups.get(key).push(room);
		});
		const yes = (value, label) => (value ? label : "");
		const condition = (room) =>
			room.meets_standard
				? area.dot("pass", __("Meets standard"))
				: room.checked_on
				? area.dot("fail", __("Not met"))
				: area.dot("neutral", __("Not checked"));
		const line = (room) =>
			`<div class="tck-rowbtn"><span class="tck-task-t"><b class="tcf-mono">${area.esc(
				room.room_code
			)}</b><small>${area.esc(
				[
					room.room_type ? __(room.room_type, null, "Isolation Room") : "",
					__("{0} beds", [room.beds || 0]),
					yes(room.negative_pressure, __("negative pressure")),
					yes(room.has_hand_sink, __("own hand-wash sink")),
					yes(room.has_anteroom, __("anteroom")),
					room.occupied
						? __("in use ({0}/{1})", [room.occupied, room.beds])
						: __("room free"),
					room.standard_note && !room.meets_standard ? room.standard_note : "",
					room.checked_on ? __("checked {0}", [area.day(room.checked_on)]) : "",
				]
					.filter(Boolean)
					.join(" · ")
			)}</small></span>${condition(
				room
			)}<a class="tck-link" href="/app/isolation-room/${encodeURIComponent(
				room.name
			)}">${area.esc(__("Open"))} ›</a></div>`;
		const missing = cov.missing || [];
		return `${TcKsnkMicro.back(area, "back", __("Isolation"))}
			<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
				__("Isolation rooms by department")
			)}</h2><p class="tck-lead">${area.esc(
			__(
				"Whether a room meets the standard is set by the head of infection control against the hospital criteria."
			)
		)}</p></div>${
			data.can_edit_rooms ? area.deskLink(data.room_form, __("Add isolation room")) : ""
		}</div>
			<div class="tck-kpi3"><div class="tck-kpi"><b>${area.esc(
				cov.total === undefined ? "—" : `${cov.covered} / ${cov.total}`
			)}</b><span>${area.esc(
			__("clinical departments with at least 1 isolation room meeting the standard ({0})", [
				TcFlowKsnk.percent(cov.rate),
			])
		)}</span></div></div>
			${
				groups.size
					? [...groups.entries()]
							.map(
								([dept, rooms]) =>
									`<h3 class="tck-h">${area.esc(
										dept
									)}</h3><div class="tck-rows">${rooms.map(line).join("")}</div>`
							)
							.join("")
					: area.emptyHtml(__("No isolation room yet."))
			}
			${
				missing.length
					? `<h3 class="tck-h">${area.esc(
							__("Departments without a room meeting the standard")
					  )}</h3><div class="tck-log">${missing
							.map(
								(row) =>
									`<span class="m">${area.esc(
										row.department_name || row.department
									)}</span>`
							)
							.join("")}</div>`
					: ""
			}`;
	},

	nextStep(area, st, target) {
		const form = st.form || {};
		if (target >= 2 && !st.data.prefill) {
			if (!form.n_department || !String(form.n_patient || "").trim()) {
				st.step = 1;
				return TcKsnkMicro.block(
					area,
					st,
					__("Patient code required"),
					__("An isolation order needs the department and the patient code."),
					__("Choose the department and enter the patient code (not the patient name).")
				);
			}
		}
		if (target >= 3 && (!form.n_precaution || !form.n_reason)) {
			st.step = 2;
			return TcKsnkMicro.block(
				area,
				st,
				__("Isolation order not created"),
				__("The precaution type and the reason for isolation are required."),
				__("Choose the precaution type and the reason, then continue.")
			);
		}
		st.notice = null; // bước hợp lệ: bỏ khung lỗi cũ của bước trước
		st.step = target;
		area.refresh();
	},

	resetNew(st) {
		st.isolate = null;
		st.startedFor = null;
		st.room = null;
		st.roomChosen = false;
		st.step = 1;
		st.form = Object.fromEntries(
			Object.entries(st.form || {}).filter(([key]) => !key.startsWith("n_"))
		);
	},

	async create(area, st) {
		const form = st.form || {};
		const prefill = st.data.prefill;
		const args = {
			department: this.department(st),
			isolate: prefill ? prefill.isolate : "",
			isolation_room: st.room || "",
			precaution_type: form.n_precaution || "",
			reason: form.n_reason || "",
			reason_detail: form.n_detail || "",
			start_at: form.n_start || "",
		};
		if (!prefill) args.patient_code = String(form.n_patient || "").trim();
		const data = await TcKsnkMicro.write(area, st, TCK_ISO.create, args);
		if (!data) {
			const code = String((st.notice && st.notice.code) || "");
			if (code.includes("PATIENT")) st.step = 1;
			else if (
				code.includes("PRECAUTION") ||
				code.includes("REASON") ||
				code.includes("TIME")
			)
				st.step = 2;
			return area.refresh();
		}
		this.resetNew(st);
		st.view = null;
		st.warnings = data.warnings || [];
		await this.load(area, st, true);
		st.notice = {
			tone: "pass",
			title: __("Isolation order {0} created.", [(data.order || {}).name]),
		};
		area.refresh();
		area.reloadCounts();
	},

	async act(area, action, el, st) {
		if (await TcKsnkMicro.revealAct(area, action, el, st, TCK_ISO_CONTEXT)) return;
		if (action === "back") {
			if (st.view === "new") this.resetNew(st);
			st.view = null;
			st.notice = null;
			st.cancelAsk = null;
			st.revealAsk = null;
			st.revealed = null;
			if (st.data && st.data.prefill) return this.load(area, st);
			return area.refresh();
		}
		if (action === "new") {
			this.resetNew(st);
			st.view = "new";
			st.notice = null;
			st.warnings = null;
			if (st.data.prefill) return this.load(area, st);
			return area.refresh();
		}
		if (action === "no-isolate") {
			st.isolate = null;
			st.startedFor = null;
			st.form = {};
			st.view = "new";
			st.step = 1;
			return this.load(area, st);
		}
		if (action === "pick-isolate") {
			// load() thấy chủng mới: mở lại bước 1 với người bệnh, khoa, loại phòng ngừa điền sẵn từ chủng
			st.isolate = el.dataset.name;
			st.notice = null;
			return this.load(area, st);
		}
		if (action === "rooms") {
			st.view = "rooms";
			st.notice = null;
			return area.refresh();
		}
		if (action === "to-micro") return area.go("vi-sinh");
		if (action === "order") {
			st.view = "order";
			st.selected = el.dataset.name;
			st.notice = null;
			st.warnings = null;
			st.cancelAsk = null;
			st.revealAsk = null;
			st.revealed = null;
			return area.refresh();
		}
		if (action === "step") {
			st.notice = null;
			const target = Number(el.dataset.step);
			if (target < (st.step || 1)) {
				st.step = target;
				return area.refresh();
			}
			return this.nextStep(area, st, target);
		}
		if (action === "room") {
			st.room = el.dataset.room || null;
			st.roomChosen = true;
			return area.refresh();
		}
		if (action === "create") return this.create(area, st);
		if (action === "cancel-ask") {
			st.cancelAsk = el.dataset.name;
			st.notice = null;
			return area.refresh();
		}
		if (action === "cancel-back") {
			st.cancelAsk = null;
			return area.refresh();
		}
		if (action === "close" || action === "cancel") {
			const name = el.dataset.name;
			const key = action === "close" ? `end:${name}` : `cancel:${name}`;
			const reason = TcKsnkMicro.text(st, key);
			if (!reason)
				return TcKsnkMicro.block(
					area,
					st,
					__("Reason required"),
					action === "close"
						? __("No reason was given for ending the isolation.")
						: __("No reason was given for cancelling the order."),
					__("Type the reason, then confirm again.")
				);
			const data = await TcKsnkMicro.write(
				area,
				st,
				action === "close" ? TCK_ISO.close : TCK_ISO.cancel,
				action === "close" ? { order: name, end_reason: reason } : { order: name, reason }
			);
			if (!data) return;
			st.form[key] = "";
			st.view = null;
			st.cancelAsk = null;
			st.revealed = null;
			await this.load(area, st, true);
			st.notice = {
				tone: "pass",
				title:
					action === "close"
						? __("Isolation {0} ended.", [name])
						: __("Isolation order {0} cancelled.", [name]),
			};
			area.refresh();
			area.reloadCounts();
		}
	},
};

// ================= 3. Ổ dịch & khai báo (SCR-61): cảnh báo cụm ca, ổ dịch → chi tiết, bệnh truyền nhiễm phải khai báo =================
window.TcKsnkPanels["o-dich"] = {
	// mở từ nơi khác: st.alert = <cảnh báo> hoặc st.source = {doctype, name} (vd sự cố nghi ngộ độc thực phẩm)
	async load(area, st, keepNotice) {
		if (!keepNotice) st.notice = null;
		const key = st.alert
			? `alert:${st.alert}`
			: st.source
			? `source:${st.source.doctype}:${st.source.name}`
			: "";
		if (key && key !== st.startedFor) {
			st.startedFor = key;
			st.view = "open";
			st.filled = null;
		}
		st.state = "loading";
		area.refresh();
		const args = {};
		if (st.selected) args.outbreak = st.selected;
		if (st.view === "open" && st.alert) args.alert = st.alert;
		else if (st.view === "open" && st.source) {
			args.source_doctype = st.source.doctype;
			args.source_name = st.source.name;
		}
		const outcome = await area.desk(TCK_OB.overview, args);
		if (!outcome.ok) {
			st.state = "error";
			st.error = outcome.error;
			return area.refresh();
		}
		st.state = "ready";
		st.data = outcome.data;
		const data = st.data;
		if (st.view === "outbreak" && (!data.current || data.current.name !== st.selected)) {
			st.view = null;
			st.sub = null;
		}
		if (st.view === "report" && !(data.reports || []).some((row) => row.name === st.report))
			st.view = null;
		if (st.view === "open") this.fill(st);
		area.refresh();
	},

	// điền form mở ổ dịch một lần từ cảnh báo / bản ghi nguồn
	fill(st) {
		const prefill = st.data.prefill || {};
		const key = st.startedFor || "new";
		if (st.filled === key) return;
		st.filled = key;
		st.form = {
			...(st.form || {}),
			o_title: prefill.title || "",
			o_org: prefill.organism_or_disease || "",
			o_dept: prefill.department || "",
			o_start: prefill.start_date || TcKsnkMicro.today(),
			o_def: prefill.case_definition || "",
		};
	},

	statusDot(area, status) {
		const tone =
			{ Investigating: "fail", Controlled: "warn", Ended: "pass" }[status] || "neutral";
		return area.dot(tone, __(status || "", null, TCK_OB_CONTEXT));
	},

	caseDot(area, state) {
		if (state === "Confirmed")
			return area.dot("fail", `✓ ${__("Confirmed", null, TCK_OB_CONTEXT)}`);
		if (state === "Excluded")
			return area.dot("neutral", `× ${__("Excluded", null, TCK_OB_CONTEXT)}`);
		return area.dot("warn", `? ${__("Suspected", null, TCK_OB_CONTEXT)}`);
	},

	actionDot(area, state) {
		if (state === "Done") return area.dot("pass", __("Done", null, "KSNK"));
		if (state === "Overdue") return area.dot("fail", __("Overdue"));
		return area.dot("info", __("In progress"));
	},

	reportDot(area, row) {
		switch (row.state) {
			case "Awaiting report": {
				const minutes = Math.max(Number(row.remaining_minutes) || 0, 0);
				return area.dot(
					"warn",
					__("{0} h {1} min left", [Math.floor(minutes / 60), minutes % 60])
				);
			}
			case "Overdue":
				return area.dot("fail", __("Overdue — not reported"));
			case "Reference missing":
				return area.dot("warn", __("Report reference missing"));
			case "Reported":
				return area.dot("pass", __("Reported"));
			case "Reported late":
				return area.dot("fail", __("Reported late"));
			case "Cancelled":
				return area.dot("neutral", __("Cancelled", null, "KSNK"));
			default:
				return area.dot("neutral", __("No deadline configured"));
		}
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		const data = st.data;
		if (!data.can_work) return this.summaryHtml(area, st);
		if (st.view === "open") return this.openHtml(area, st);
		if (st.view === "outbreak" && data.current) return this.detailHtml(area, st);
		if (st.view === "report-new") return this.reportNewHtml(area, st);
		if (st.view === "report") return this.reportHtml(area, st);
		return this.mainHtml(area, st);
	},

	// R13: chỉ số liệu tổng hợp, không danh sách người bệnh
	summaryHtml(area, st) {
		const data = st.data;
		const rows = data.summary || [];
		const active = rows.filter((row) => TCK_OB_ACTIVE.includes(row.status));
		const counts = data.report_summary || {};
		return `<div><h2 class="tck-h2">${area.esc(
			__("Outbreaks and notifications")
		)}</h2><p class="tck-lead">${area.esc(__("Summary figures only."))}</p></div>
			<div class="tck-kpi3"><div class="tck-kpi"><b>${area.esc(active.length)}</b><span>${area.esc(
			__("outbreaks under investigation or control")
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(
				active.reduce((sum, row) => sum + (Number(row.case_count) || 0), 0)
			)}</b><span>${area.esc(__("cases in open outbreaks"))}</span></div>
			<div class="tck-kpi"><b>${area.esc(counts.Overdue || 0)}</b><span>${area.esc(
			__("notifiable cases overdue for reporting")
		)}</span></div></div>
			<h3 class="tck-h">${area.esc(__("Outbreak investigations"))}</h3>${
			rows.length
				? `<div class="tck-rows">${rows
						.map(
							(row) =>
								`<div class="tck-rowbtn"><span class="tck-task-t"><b>${area.esc(
									[row.organism_or_disease, row.department_name]
										.filter(Boolean)
										.join(" · ")
								)}</b><small>${area.esc(
									[
										__("{0} cases", [row.case_count]),
										__("since {0}", [area.day(row.start_date)]),
									].join(" · ")
								)}</small></span>${this.statusDot(area, row.status)}</div>`
						)
						.join("")}</div>`
				: area.emptyHtml(__("No outbreak investigation yet."))
		}
			<h3 class="tck-h">${area.esc(__("Notifiable communicable diseases"))}</h3>${
			Object.keys(counts).length
				? `<div class="tck-log">${Object.entries(counts)
						.map(
							([state, count]) =>
								`<span>${area.esc(__(state))}: <b>${area.esc(count)}</b></span>`
						)
						.join("")}</div>`
				: area.emptyHtml(__("No report."))
		}`;
	},

	mainHtml(area, st) {
		const data = st.data;
		return `<div><h2 class="tck-h2">${area.esc(
			__("Outbreaks and notifications")
		)}</h2></div>${area.msgHtml(st.notice)}${TcKsnkMicro.warningsHtml(
			area,
			st.warnings
		)}${this.alertsHtml(area, st)}${this.outbreaksHtml(area, st)}${this.reportsHtml(
			area,
			st
		)}<div class="tlw-actions">${area.deskLink(
			data.rule_form,
			__("Cluster alert thresholds")
		)}${area.deskLink(data.disease_form, __("Communicable disease list"))}</div>`;
	},

	alertsHtml(area, st) {
		const data = st.data;
		const config = data.rules_configured
			? ""
			: `${area.msgHtml({
					tone: "warn",
					title: __(
						"No cluster alert threshold is configured, so no cluster is detected."
					),
					action: __("Set the thresholds in Cluster alert thresholds."),
			  })}`;
		const rows = data.alerts || [];
		if (!rows.length) return config;
		const form = st.form || {};
		return `${config}<h3 class="tck-h">${area.esc(__("Cluster alerts"))}</h3>${rows
			.map((row) => {
				const asking = st.dismiss === row.name;
				const buttons = asking
					? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="alert-back">${area.esc(
							__("Back")
					  )}</button><button type="button" class="tcf-btn" data-k="alert-dismiss" data-name="${area.esc(
							row.name
					  )}"${TcKsnkMicro.off(st)}>${area.esc(__("Confirm"))}</button>`
					: `${
							data.can_own
								? `<button type="button" class="tcf-btn" data-k="alert-open" data-name="${area.esc(
										row.name
								  )}">${area.esc(__("Open outbreak investigation"))}</button>`
								: ""
					  }<button type="button" class="tcf-btn tcf-btn-secondary" data-k="alert-ask" data-name="${area.esc(
							row.name
					  )}">${area.esc(__("Mark as reviewed…"))}</button>`;
				return `<div class="tck-decide"><div class="tck-task-t"><b>${area.esc(
					[
						row.key_label,
						row.department_name,
						__("{0} cases in {1} days", [row.case_count, row.window_days]),
					]
						.filter(Boolean)
						.join(" · ")
				)}</b><small>${area.esc(
					__("Threshold {0} cases / {1} days", [row.min_cases, row.window_days])
				)}</small>${
					asking
						? `<div class="tlw-row">${area.input(
								`dismiss:${row.name}`,
								form[`dismiss:${row.name}`],
								`type="text" data-autofocus placeholder="${area.esc(
									__("Why no investigation is needed")
								)}"`
						  )}</div>`
						: ""
				}</div>${buttons}</div>`;
			})
			.join("")}`;
	},

	outbreakRow(area, row) {
		return `<button type="button" class="tck-rowbtn" data-k="outbreak" data-name="${area.esc(
			row.name
		)}"><span class="tck-task-t"><b>${TcKsnkMicro.mono(area, row.name)} · ${area.esc(
			[row.organism_or_disease, row.department_name].filter(Boolean).join(" · ")
		)}</b><small>${area.esc(
			[
				row.title,
				__("{0} cases", [row.case_count]),
				__("since {0}", [area.day(row.start_date)]),
				__("day {0}", [row.days]),
			]
				.filter(Boolean)
				.join(" · ")
		)}</small></span>${this.statusDot(
			area,
			row.status
		)}<span aria-hidden="true">›</span></button>`;
	},

	outbreaksHtml(area, st) {
		const data = st.data;
		const rows = data.summary || [];
		const active = rows.filter((row) => TCK_OB_ACTIVE.includes(row.status));
		const others = rows.filter((row) => !TCK_OB_ACTIVE.includes(row.status));
		return `<div class="tck-headrow"><h3 class="tck-h">${area.esc(__("Open outbreaks"))}</h3>${
			data.can_own
				? `<button type="button" class="tck-link" data-k="new-outbreak">+ ${area.esc(
						__("New outbreak investigation")
				  )}</button>`
				: ""
		}</div>${
			active.length
				? `<div class="tck-rows">${active
						.map((row) => this.outbreakRow(area, row))
						.join("")}</div>`
				: area.emptyHtml(__("No open outbreak."))
		}${
			others.length
				? `<details class="tck-more"${
						st.more ? " open" : ""
				  }><summary data-k="more">${area.esc(
						__("Ended outbreaks ({0})", [others.length])
				  )}</summary><div class="tck-rows">${others
						.map((row) => this.outbreakRow(area, row))
						.join("")}</div></details>`
				: ""
		}`;
	},

	reportsHtml(area, st) {
		const data = st.data;
		const rows = data.reports || [];
		const missing = (data.missing_groups || []).length
			? `${area.msgHtml({
					tone: "warn",
					title: __("No reporting deadline is configured for disease group {0}.", [
						data.missing_groups.join(", "),
					]),
					action: __("Set the deadline in IC Program Settings."),
			  })}<div class="tlw-actions">${area.deskLink(
					data.settings_form,
					__("IC Program Settings")
			  )}</div>`
			: "";
		return `<div class="tck-headrow"><h3 class="tck-h">${area.esc(
			__("Notifiable communicable diseases")
		)}</h3><button type="button" class="tcf-btn tcf-btn-secondary" data-k="report-new">+ ${area.esc(
			__("Record notifiable case")
		)}</button></div>${missing}${
			rows.length
				? `<div class="tck-rows">${rows
						.map(
							(row) =>
								`<button type="button" class="tck-rowbtn" data-k="report" data-name="${area.esc(
									row.name
								)}"><span class="tck-task-t"><b>${TcKsnkMicro.mono(
									area,
									row.name
								)} · ${area.esc(
									[row.disease_name || row.disease, row.department_name]
										.filter(Boolean)
										.join(" · ")
								)}</b><small>${TcKsnkMicro.mono(
									area,
									row.patient_code_masked
								)} · ${area.esc(
									[
										__("diagnosed {0}", [
											TcKsnkMicro.dateTime(area, row.diagnosed_on),
										]),
										row.due_by
											? __("report by {0}", [
													TcKsnkMicro.dateTime(area, row.due_by),
											  ])
											: "",
									]
										.filter(Boolean)
										.join(" · ")
								)}</small></span>${this.reportDot(
									area,
									row
								)}<span aria-hidden="true">›</span></button>`
						)
						.join("")}</div>`
				: area.emptyHtml(__("No report."))
		}<p class="tlw-hint">${area.esc(
			__(
				"The reporting deadline follows the disease group A/B/C set in IC Program Settings. Report on the national surveillance system; TraceCore only tracks whether it was reported."
			)
		)}</p>`;
	},

	// màn mở điều tra ổ dịch (điền sẵn từ cảnh báo cụm ca hoặc bản ghi nguồn)
	openHtml(area, st) {
		const data = st.data;
		const prefill = data.prefill || {};
		const form = st.form || {};
		const back = TcKsnkMicro.back(area, "back", __("Outbreaks"));
		if (!data.can_own)
			return `${back}${area.msgHtml({
				title: __("Not permitted"),
				reason: __(
					"Only the head of infection control opens and ends an outbreak investigation."
				),
				action: __("Ask the head of infection control to open the investigation."),
			})}`;
		const departments = (data.departments || []).map((row) => [row.name, row.label]);
		if (form.o_dept && !departments.some(([name]) => name === form.o_dept))
			departments.unshift([form.o_dept, prefill.department_name || form.o_dept]);
		const source = prefill.alert
			? __("From cluster alert {0} · {1}", [prefill.alert, prefill.source_label || ""])
			: prefill.source_label || "";
		return `${back}<h2 class="tck-h2">${area.esc(__("Open outbreak investigation"))}</h2>${
			source ? `<p class="tck-lead">${area.esc(source)}</p>` : ""
		}${area.msgHtml(st.notice)}
			<div class="tck-box"><div class="tlw-row">${area.field(
				`${__("Title")} *`,
				area.input("o_title", form.o_title, 'type="text" maxlength="140"')
			)}${area.field(
			`${__("Organism or Disease")} *`,
			area.input("o_org", form.o_org, 'type="text" maxlength="140"')
		)}</div><div class="tlw-row">${area.field(
			`${__("Department")} *`,
			area.select("o_dept", departments, form.o_dept, "")
		)}${area.field(
			`${__("Start Date")} *`,
			area.input("o_start", form.o_start, 'type="date"')
		)}</div>${area.field(
			__("Case Definition"),
			TcKsnkMicro.textarea(area, "o_def", form.o_def),
			true
		)}${
			(prefill.cases || []).length
				? `<p class="tlw-hint">${area.esc(
						__("{0} cases of the alert are linked when the investigation opens.", [
							prefill.cases.length,
						])
				  )}</p>`
				: ""
		}</div>
			<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="open"${TcKsnkMicro.off(
				st
			)}>${area.esc(__("Open outbreak investigation"))}</button></div>`;
	},

	// ca khởi phát trước ngày bắt đầu ổ dịch (thường là ca của cảnh báo cụm ca): nhắc kiểm lại ngày bắt đầu, không chặn
	earlyHtml(area, d) {
		if (!d || !d.early_cases) return "";
		return area.msgHtml({
			tone: "warn",
			title: __("{0} case(s) began before the outbreak start date {1}.", [
				d.early_cases,
				area.day(d.start_date),
			]),
			action: __("Check the start date of the outbreak or the onset date of these cases."),
		});
	},

	// đường cong dịch dạng ô: mỗi ngày có ca một ô, ✓ xác định / ? nghi ngờ / × loại trừ (một ký hiệu = một ca)
	curveHtml(area, curve) {
		const days = ((curve && curve.days) || []).filter(
			(day) => (day.confirmed || 0) + (day.suspected || 0) + (day.excluded || 0) > 0
		);
		if (!days.length) return area.emptyHtml(__("Link cases to draw the epidemic curve."));
		return `<div class="tck-log" role="list">${days
			.map((day) => {
				const date = String(day.date || "");
				const marks = `${"✓".repeat(day.confirmed || 0)}${"?".repeat(
					day.suspected || 0
				)}${"×".repeat(day.excluded || 0)}`;
				return `<span role="listitem" class="${
					day.confirmed ? "m" : day.suspected ? "w" : ""
				}">${area.esc(`${date.slice(8, 10)}/${date.slice(5, 7)} ${marks}`)}</span>`;
			})
			.join("")}</div><p class="tlw-hint">${area.esc(
			__(
				"✓ confirmed · ? suspected · × excluded — one mark = one case. Onset date axis {0} – {1}.",
				[area.day(curve.from), area.day(curve.to)]
			)
		)}</p>`;
	},

	detailHtml(area, st) {
		const data = st.data;
		const d = data.current;
		if (st.sub) return this.subHtml(area, st, d);
		const active = TCK_OB_ACTIVE.includes(d.status);
		const work = active && data.can_work;
		const form = st.form || {};
		const departments = [
			d.department_name,
			...(d.departments || []).filter((name) => name !== d.department),
		]
			.filter(Boolean)
			.join(", ");
		const cases = (d.cases || [])
			.map((row) => {
				const asking = st.removeAsk === row.row;
				return `<div class="tck-rowbtn"><span class="tck-task-t"><b>${TcKsnkMicro.mono(
					area,
					row.ref || __("Patient code")
				)} · ${TcKsnkMicro.mono(area, row.patient_code_masked)}</b><small>${area.esc(
					[
						__("onset {0}", [area.day(row.onset_date)]),
						row.label ? __(row.label) : "",
						row.excluded_at_source ? __("Case excluded in HAI surveillance") : "",
					]
						.filter(Boolean)
						.join(" · ")
				)}</small>${
					asking
						? `<span class="tlw-row">${area.input(
								`remove:${row.row}`,
								form[`remove:${row.row}`],
								`type="text" data-autofocus placeholder="${area.esc(
									__("Reason for removing the case")
								)}"`
						  )}<button type="button" class="tcf-btn tcf-btn-secondary" data-k="case-back">${area.esc(
								__("Back")
						  )}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="case-remove" data-row="${area.esc(
								row.row
						  )}"${TcKsnkMicro.off(st)}>${area.esc(
								__("Remove", null, "KSNK")
						  )}</button></span>`
						: ""
				}</span>${this.caseDot(area, row.state)}${
					work && !asking
						? `<button type="button" class="tck-link" data-k="case-ask" data-row="${area.esc(
								row.row
						  )}">${area.esc(__("Remove…"))}</button>`
						: ""
				}</div>`;
			})
			.join("");
		const actions = (d.actions || [])
			.map(
				(row) =>
					`<div class="tck-rowbtn"><span class="tck-task-t"><b>${area.esc(
						row.description
					)}</b><small>${area.esc(
						[
							row.responsible_name || row.responsible,
							row.due_date ? __("due {0}", [area.day(row.due_date)]) : "",
						]
							.filter(Boolean)
							.join(" · ")
					)}</small></span>${this.actionDot(area, row.state)}${
						row.incident
							? `<a class="tck-link" href="/app/incident-capa/${encodeURIComponent(
									row.incident
							  )}">${area.esc(row.incident)} ›</a>`
							: ""
					}</div>`
			)
			.join("");
		const incidents = (d.incidents || [])
			.map(
				(row) =>
					`<div class="tck-rowbtn"><span class="tck-task-t"><b>${TcKsnkMicro.mono(
						area,
						row.incident
					)}</b><small>${area.esc(row.open_reason || "")}</small></span>${area.dot(
						row.closed ? "pass" : "neutral",
						__(row.status || "New")
					)}<a class="tck-link" href="/app/incident-capa/${encodeURIComponent(
						row.incident
					)}">${area.esc(__("Open"))} ›</a></div>`
			)
			.join("");
		const sub = (key, label) =>
			`<button type="button" class="tcf-btn tcf-btn-secondary" data-k="sub" data-sub="${key}">${area.esc(
				label
			)}</button>`;
		const ended =
			d.status === "Ended"
				? area.msgHtml({
						tone: "pass",
						title: __("Ended on {0}", [area.day(d.end_date)]),
						reason: d.summary || "",
						action: d.external_report_ref
							? __("External report: {0}", [d.external_report_ref])
							: "",
				  })
				: "";
		return `${TcKsnkMicro.back(area, "back", __("Outbreaks"))}
			<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
				d.title
			)}</h2><p class="tck-lead">${TcKsnkMicro.mono(area, d.name)} · ${area.esc(
			[d.organism_or_disease, departments, __("since {0}", [area.day(d.start_date)])]
				.filter(Boolean)
				.join(" · ")
		)}</p></div>${this.statusDot(area, d.status)}</div>${area.msgHtml(
			st.notice
		)}${TcKsnkMicro.warningsHtml(area, st.warnings)}${ended}${this.earlyHtml(area, d)}
			<p class="tlw-hint">${area.esc(
				[
					__("Opened by {0}, {1}", [
						d.opened_by_name || d.opened_by || "—",
						area.day(d.opened_at),
					]),
					d.source ? __("Detected by: {0}", [__(d.source)]) : "",
				]
					.filter(Boolean)
					.join(" · ")
			)}</p>${
			d.case_definition
				? `<p class="tlw-hint">${area.esc(__("Case Definition"))}: ${area.esc(
						d.case_definition
				  )}</p>`
				: ""
		}
			<h3 class="tck-h">${area.esc(__("Epidemic curve by onset date"))}</h3>${this.curveHtml(
			area,
			d.curve
		)}
			<h3 class="tck-h">${area.esc(__("Cases ({0})", [(d.cases || []).length]))}</h3>${
			cases
				? `<div class="tck-rows">${cases}</div>`
				: area.emptyHtml(__("No case linked yet."))
		}${
			work
				? `<div class="tlw-actions">${sub(
						"add-case",
						__("Link cases from HAI surveillance / microbiology")
				  )}${sub("add-manual", __("Add case by patient code"))}</div>`
				: ""
		}
			<h3 class="tck-h">${area.esc(__("Control actions"))}</h3>${
			actions
				? `<div class="tck-rows">${actions}</div>`
				: area.emptyHtml(__("No control action yet."))
		}${
			incidents
				? `<h3 class="tck-h">${area.esc(
						__("Linked incidents")
				  )}</h3><div class="tck-rows">${incidents}</div>`
				: ""
		}${
			work
				? `<div class="tlw-actions">${sub("add-action", __("Add control action"))}${sub(
						"link-nc",
						__("Link existing incident")
				  )}</div>`
				: ""
		}
			<div class="tck-bottom">${
				data.can_own && active
					? `<button type="button" class="tck-link" data-k="sub" data-sub="cancel">${area.esc(
							__("Cancel entry…")
					  )}</button>`
					: ""
			}${area.deskLink(
			`${data.print_outbreak}${encodeURIComponent(d.name)}`,
			__("Export outbreak report form")
		)}${
			data.can_edit_outbreak
				? area.deskLink(
						`/app/outbreak-investigation/${encodeURIComponent(d.name)}`,
						__("Open form")
				  )
				: ""
		}<span class="tck-sp"></span>${
			data.can_own && d.status === "Investigating"
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="controlled"${TcKsnkMicro.off(
						st
				  )}>${area.esc(__("Mark as controlled"))}</button>`
				: ""
		}${
			data.can_own && active
				? `<button type="button" class="tcf-btn" data-k="sub" data-sub="end">${area.esc(
						__("End outbreak")
				  )}</button>`
				: ""
		}</div><p class="tlw-hint">${area.esc(
			__("Only the head of infection control opens and ends an outbreak investigation.")
		)}</p>`;
	},

	// màn con của một ổ dịch: thêm ca, thêm biện pháp, gắn sự cố, kết thúc, hủy
	subHtml(area, st, d) {
		const form = st.form || {};
		const head = (title, lead) =>
			`${TcKsnkMicro.back(
				area,
				"sub",
				d.title,
				' data-sub=""'
			)}<h2 class="tck-h2">${area.esc(title)}</h2>${
				lead ? `<p class="tck-lead">${area.esc(lead)}</p>` : ""
			}${area.msgHtml(st.notice)}`;
		const bottom = (action, label) =>
			`<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="${action}"${TcKsnkMicro.off(
				st
			)}>${area.esc(label)}</button></div>`;
		if (st.sub === "add-case") {
			const cand = st.cand || {};
			if (cand.state === "error")
				return head(__("Link cases")) + area.errorHtml(cand.error, "cand-reload");
			if (cand.state !== "ready") return head(__("Link cases")) + area.loadingHtml();
			const group = (title, type, rows) =>
				rows.length
					? `<h3 class="tck-h">${area.esc(title)}</h3><div class="tck-rows">${rows
							.map(
								(row) =>
									`<div class="tck-rowbtn"><span class="tck-task-t"><b>${TcKsnkMicro.mono(
										area,
										`${row.name} · ${row.patient_code_masked || ""}`
									)}</b><small>${area.esc(
										[area.day(row.date), row.label ? __(row.label) : ""]
											.filter(Boolean)
											.join(" · ")
									)}</small></span><button type="button" class="tcf-btn tcf-btn-secondary" data-k="case-link" data-type="${area.esc(
										type
									)}" data-ref="${area.esc(row.name)}"${TcKsnkMicro.off(
										st
									)}>${area.esc(__("Link", null, "KSNK"))}</button></div>`
							)
							.join("")}</div>`
					: "";
			const body =
				group(__("HAI cases"), "HAI Case", cand.hai || []) +
				group(__("Isolates"), "Microbiology Isolate", cand.iso || []);
			return (
				head(
					__("Link cases from HAI surveillance / microbiology"),
					__(
						"Cases and isolates of the outbreak departments from 60 days before the start, not linked yet."
					)
				) +
				(body ||
					area.emptyHtml(__("No unlinked HAI case or isolate of these departments.")))
			);
		}
		if (st.sub === "add-manual")
			return `${head(
				__("Add case by patient code")
			)}<div class="tck-box"><div class="tlw-row">${area.field(
				`${__("Patient Code")} *`,
				area.input(
					"c_patient",
					form.c_patient,
					'type="text" autocomplete="off" maxlength="64" data-autofocus',
					"tcf-mono"
				)
			)}${area.field(
				`${__("Onset Date")} *`,
				area.input("c_onset", form.c_onset, 'type="date"')
			)}</div>${area.field(
				__("Case Status"),
				area.seg(
					"c_status",
					(st.data.case_states || []).map((value) => [
						value,
						__(value, null, TCK_OB_CONTEXT),
					]),
					form.c_status || "Suspected"
				),
				true
			)}<p class="tlw-hint">${area.esc(
				__(
					"The patient code is encrypted and shown masked. Do not enter the patient name."
				)
			)}</p></div>${bottom("case-manual", __("Add case"))}`;
		if (st.sub === "add-action")
			return `${head(__("Add control action"))}<div class="tck-box">${area.field(
				`${__("Action", null, "KSNK")} *`,
				TcKsnkMicro.textarea(area, "x_desc", form.x_desc),
				true
			)}<div class="tlw-row">${area.field(
				`${__("Responsible", null, "KSNK")} *`,
				`${area.input(
					"x_user",
					form.x_user,
					`type="text" autocomplete="off" list="tck-ob-staff" placeholder="${area.esc(
						__("Type a name or choose from the list")
					)}"`
				)}<datalist id="tck-ob-staff">${((st.data || {}).staff || [])
					.map(
						(row) =>
							`<option value="${area.esc(row.name)}">${area.esc(
								row.full_name || row.name
							)}</option>`
					)
					.join("")}</datalist>`
			)}${area.field(
				`${__("Due Date", null, "KSNK")} *`,
				area.input("x_due", form.x_due, 'type="date"')
			)}</div><p class="tlw-hint">${area.esc(
				__("The action is added to the outbreak's incident (CAPA) and followed there.")
			)}</p></div>${bottom("action-add", __("Add action"))}`;
		if (st.sub === "link-nc")
			return `${head(__("Link existing incident"))}<div class="tck-box">${area.field(
				`${__("Incident")} *`,
				area.input(
					"l_incident",
					form.l_incident,
					`type="text" autocomplete="off" data-autofocus placeholder="${area.esc(
						__("Incident CAPA code")
					)}"`,
					"tcf-mono"
				)
			)}<div class="tlw-actions">${area.deskLink(
				"/app/incident-capa",
				__("Find in the incident list")
			)}</div></div>${bottom("nc-link", __("Link incident"))}`;
		if (st.sub === "end") {
			const open = (d.incidents || []).filter((row) => !row.closed);
			return `${head(__("End outbreak"), d.title)}<div class="tck-box">${area.field(
				`${__("Summary", null, "KSNK")} *`,
				TcKsnkMicro.textarea(area, "e_summary", form.e_summary),
				true
			)}<div class="tlw-row">${area.field(
				`${__("End Date")} *`,
				area.input("e_date", form.e_date || TcKsnkMicro.today(), 'type="date"')
			)}${area.field(
				__("External Report Reference"),
				area.input("e_ref", form.e_ref, 'type="text"')
			)}</div>${open
				.map((row) =>
					area.field(
						`${__("Why incident {0} stays open", [row.incident])} *`,
						area.input(`e_open:${row.row}`, form[`e_open:${row.row}`], 'type="text"'),
						true
					)
				)
				.join("")}</div>${bottom("end", __("End outbreak"))}`;
		}
		if (st.sub === "cancel")
			return `${head(
				__("Cancel this outbreak investigation"),
				__("Use only for an investigation opened by mistake.")
			)}<div class="tck-box">${area.field(
				`${__("Reason", null, "KSNK")} *`,
				area.input(
					"k_reason",
					form.k_reason,
					'type="text" data-autofocus maxlength="500"'
				),
				true
			)}</div>${bottom("cancel-outbreak", __("Cancel entry"))}`;
		st.sub = null;
		return this.detailHtml(area, st);
	},

	reportNewHtml(area, st) {
		const data = st.data;
		const form = st.form || {};
		// chưa có bệnh đang dùng: còn bệnh nháp nạp sẵn (A-176 a) thì chỉ chỗ rà và bật; trống hẳn thì chỉ chỗ thêm bệnh
		const drafts = Number(data.draft_diseases) || 0;
		const empty = (data.diseases || []).length
			? ""
			: drafts
			? `${area.msgHtml({
					tone: "warn",
					title: __("{0} communicable diseases are drafts, not enabled yet.", [drafts]),
					reason: __(
						"The list was loaded from the Law on Prevention and Control of Infectious Diseases; a draft is not offered when recording a case."
					),
					action: __(
						"Open the drafts, review each disease to report at this hospital, untick Disabled and save."
					),
			  })}<div class="tlw-actions">${area.deskLink(
					`${data.disease_form}?disabled=1`,
					__("Review draft diseases"),
					true
			  )}</div>`
			: `${area.msgHtml({
					tone: "warn",
					title: __("The communicable disease list is empty."),
					reason: __(
						"A notifiable case needs a disease from the hospital list, with its group A, B or C."
					),
					action: __(
						"Add the diseases to report (code, name, group A/B/C, legal reference), then come back."
					),
			  })}<div class="tlw-actions">${area.deskLink(
					`${data.disease_form}/new`,
					__("Add communicable disease"),
					true
			  )}</div>`;
		return `${TcKsnkMicro.back(area, "back", __("Outbreaks and notifications"))}
			<h2 class="tck-h2">${area.esc(__("Record notifiable case"))}</h2>${area.msgHtml(st.notice)}${empty}
			<div class="tck-box"><div class="tlw-row">${area.field(
				`${__("Department")} *`,
				area.select(
					"r_dept",
					(data.departments || []).map((row) => [row.name, row.label]),
					form.r_dept,
					""
				)
			)}${area.field(
			`${__("Patient Code")} *`,
			area.input(
				"r_patient",
				form.r_patient,
				'type="text" autocomplete="off" maxlength="64"',
				"tcf-mono"
			)
		)}</div><div class="tlw-row">${area.field(
			`${__("Disease", null, "KSNK")} *`,
			area.select(
				"r_disease",
				(data.diseases || []).map((row) => [
					row.name,
					`${row.disease_name} (${row.disease_group})`,
				]),
				form.r_disease,
				""
			)
		)}${area.field(
			`${__("Diagnosed On")} *`,
			area.input("r_diag", form.r_diag, 'type="datetime-local"')
		)}</div><p class="tlw-hint">${area.esc(
			__("The patient code is encrypted and shown masked. Do not enter the patient name.")
		)}</p><div class="tlw-actions">${area.deskLink(
			data.disease_form,
			__("Communicable disease list")
		)}</div></div>
			<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="report-create"${TcKsnkMicro.off(
				st
			)}>${area.esc(__("Record notifiable case"))}</button></div>`;
	},

	reportHtml(area, st) {
		const data = st.data;
		const row = (data.reports || []).find((item) => item.name === st.report);
		if (!row) return this.mainHtml(area, st);
		const form = st.form || {};
		const open = !TCK_REPORT_DONE.includes(row.state);
		const asking = st.cancelAsk === row.name;
		const record = open
			? `<h3 class="tck-h">${area.esc(
					__("Record as reported")
			  )}</h3><div class="tck-box"><div class="tlw-row">${area.field(
					`${__("Reported On")} *`,
					area.input(
						`p_on:${row.name}`,
						form[`p_on:${row.name}`] || TcKsnkMicro.nowLocal(),
						'type="datetime-local"'
					)
			  )}${area.field(
					__("Report Reference"),
					area.input(`p_ref:${row.name}`, form[`p_ref:${row.name}`], 'type="text"')
			  )}</div></div>`
			: "";
		const cancel =
			data.can_cancel_report && row.state !== "Cancelled"
				? asking
					? `<div class="tck-decide"><div class="tck-task-t"><b>${area.esc(
							__("Cancel this report")
					  )}</b><div class="tlw-row">${area.input(
							`r_cancel:${row.name}`,
							form[`r_cancel:${row.name}`],
							`type="text" data-autofocus placeholder="${area.esc(
								__("Reason for cancelling")
							)}"`
					  )}</div></div><button type="button" class="tcf-btn tcf-btn-secondary" data-k="cancel-back">${area.esc(
							__("Back")
					  )}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="report-cancel" data-name="${area.esc(
							row.name
					  )}"${TcKsnkMicro.off(st)}>${area.esc(__("Confirm cancel"))}</button></div>`
					: `<button type="button" class="tck-link" data-k="cancel-ask" data-name="${area.esc(
							row.name
					  )}">${area.esc(__("Cancel entry…"))}</button>`
				: "";
		return `${TcKsnkMicro.back(area, "back", __("Outbreaks and notifications"))}
			<div class="tck-headrow"><div><h2 class="tck-h2">${TcKsnkMicro.mono(area, row.name)} · ${area.esc(
			row.disease_name || row.disease
		)}</h2><p class="tck-lead">${TcKsnkMicro.mono(area, row.patient_code_masked)} · ${area.esc(
			[
				row.department_name || row.department,
				row.disease_group ? __("group {0}", [row.disease_group]) : "",
			]
				.filter(Boolean)
				.join(" · ")
		)}</p></div>${this.reportDot(area, row)}</div>${area.msgHtml(
			st.notice
		)}${TcKsnkMicro.warningsHtml(area, st.warnings)}
			${TcKsnkMicro.info(area, [
				[__("Diagnosed On"), area.esc(TcKsnkMicro.dateTime(area, row.diagnosed_on))],
				[__("Due By"), area.esc(TcKsnkMicro.dateTime(area, row.due_by))],
				[__("Reported On"), area.esc(TcKsnkMicro.dateTime(area, row.reported_on))],
				[
					__("Report Reference"),
					row.report_ref ? TcKsnkMicro.mono(area, row.report_ref) : "",
				],
			])}${record}
			<div class="tck-bottom">${cancel}${area.deskLink(
			`${data.print_report}${encodeURIComponent(row.name)}`,
			__("Print report form")
		)}<span class="tck-sp"></span>${
			open
				? `<button type="button" class="tcf-btn" data-k="report-reported" data-name="${area.esc(
						row.name
				  )}"${TcKsnkMicro.off(st)}>${area.esc(__("Record as reported"))}</button>`
				: ""
		}</div>`;
	},

	// ghi vào ổ dịch đang xem: trả về chi tiết mới, ở lại màn chi tiết
	async outbreakWrite(area, st, method, args, done, clear = []) {
		const d = st.data.current;
		const data = await TcKsnkMicro.write(area, st, method, { outbreak: d.name, ...args });
		if (!data) return;
		clear.forEach((key) => {
			st.form[key] = "";
		});
		st.sub = null;
		st.removeAsk = null;
		st.cand = null;
		await this.load(area, st, true);
		st.notice = { tone: "pass", title: done };
		area.refresh();
		area.reloadCounts();
	},

	async loadCandidates(area, st) {
		const d = st.data.current;
		st.cand = { state: "loading" };
		area.refresh();
		const [hai, iso] = await Promise.all([
			area.desk(TCK_OB.candidates, { outbreak: d.name, source_type: "HAI Case" }),
			area.desk(TCK_OB.candidates, {
				outbreak: d.name,
				source_type: "Microbiology Isolate",
			}),
		]);
		if (!hai.ok && !iso.ok) st.cand = { state: "error", error: hai.error };
		else
			st.cand = {
				state: "ready",
				hai: hai.ok ? hai.data.rows || [] : [],
				iso: iso.ok ? iso.data.rows || [] : [],
			};
		area.refresh();
	},

	missingNotice(area, st, labels) {
		return TcKsnkMicro.block(
			area,
			st,
			__("Not complete"),
			__("Not filled in: {0}.", [labels.join(", ")]),
			__("Fill in the fields marked *, then try again.")
		);
	},

	async act(area, action, el, st) {
		const form = (st.form = st.form || {});
		const text = (key) => TcKsnkMicro.text(st, key);
		if (action === "more") {
			st.more = !st.more;
			return;
		}
		if (action === "back") {
			st.view = null;
			st.sub = null;
			st.notice = null;
			st.warnings = null;
			st.cancelAsk = null;
			st.alert = null;
			st.source = null;
			st.startedFor = null;
			return area.refresh();
		}
		if (action === "outbreak") {
			st.selected = el.dataset.name;
			st.view = "outbreak";
			st.sub = null;
			st.warnings = null;
			return this.load(area, st);
		}
		if (action === "report") {
			st.report = el.dataset.name;
			st.view = "report";
			st.cancelAsk = null;
			st.notice = null;
			st.warnings = null;
			return area.refresh();
		}
		if (action === "report-new") {
			st.view = "report-new";
			st.notice = null;
			return area.refresh();
		}
		if (action === "new-outbreak") {
			st.alert = null;
			st.source = null;
			st.startedFor = "new";
			st.filled = null;
			st.view = "open";
			st.notice = null;
			this.fill(st);
			return area.refresh();
		}
		if (action === "alert-open") {
			st.alert = el.dataset.name;
			st.source = null;
			return this.load(area, st);
		}
		if (action === "alert-ask") {
			st.dismiss = el.dataset.name;
			st.notice = null;
			return area.refresh();
		}
		if (action === "alert-back") {
			st.dismiss = null;
			return area.refresh();
		}
		if (action === "sub") {
			st.sub = el.dataset.sub || null;
			st.notice = null;
			st.removeAsk = null;
			if (st.sub === "add-case") return this.loadCandidates(area, st);
			return area.refresh();
		}
		if (action === "cand-reload") return this.loadCandidates(area, st);
		if (action === "case-ask") {
			st.removeAsk = el.dataset.row;
			st.notice = null;
			return area.refresh();
		}
		if (action === "case-back") {
			st.removeAsk = null;
			return area.refresh();
		}
		if (action === "cancel-ask") {
			st.cancelAsk = el.dataset.name;
			st.notice = null;
			return area.refresh();
		}
		if (action === "cancel-back") {
			st.cancelAsk = null;
			return area.refresh();
		}
		st.notice = null;
		if (action === "alert-dismiss") {
			const name = el.dataset.name;
			const reason = text(`dismiss:${name}`);
			if (!reason)
				return TcKsnkMicro.block(
					area,
					st,
					__("Reason required"),
					__("No reason was given for not opening an investigation."),
					__("Type why no investigation is needed, then confirm.")
				);
			const data = await TcKsnkMicro.write(area, st, TCK_OB.dismiss, {
				alert: name,
				reason,
			});
			if (!data) return;
			st.dismiss = null;
			form[`dismiss:${name}`] = "";
			await this.load(area, st, true);
			st.notice = {
				tone: "pass",
				title: __("Alert {0} marked as reviewed; the reason is in the audit log.", [name]),
			};
			area.refresh();
			return area.reloadCounts();
		}
		if (action === "open") {
			const prefill = st.data.prefill || {};
			const labels = [
				["o_title", __("Title")],
				["o_org", __("Organism or Disease")],
				["o_dept", __("Department")],
				["o_start", __("Start Date")],
			]
				.filter(([key]) => !text(key))
				.map(([, label]) => label);
			if (labels.length) return this.missingNotice(area, st, labels);
			const alert = prefill.alert || "";
			const data = await TcKsnkMicro.write(area, st, TCK_OB.open, {
				title: text("o_title"),
				organism_or_disease: text("o_org"),
				department: text("o_dept"),
				start_date: text("o_start"),
				case_definition: text("o_def"),
				cluster_alert: alert,
				organism: prefill.organism || "",
				source: (!alert && prefill.source) || "",
				source_doctype: (!alert && prefill.source_doctype) || "",
				source_name: (!alert && prefill.source_name) || "",
			});
			if (!data) return;
			const name = (data.outbreak || {}).name;
			st.alert = null;
			st.source = null;
			st.filled = null;
			st.form = Object.fromEntries(
				Object.entries(form).filter(([key]) => !key.startsWith("o_"))
			);
			st.selected = name;
			st.view = "outbreak";
			st.sub = null;
			await this.load(area, st, true);
			st.notice = { tone: "pass", title: __("Outbreak investigation {0} opened.", [name]) };
			area.refresh();
			return area.reloadCounts();
		}
		if (action === "case-link")
			return this.outbreakWrite(
				area,
				st,
				TCK_OB.addCase,
				{ source_type: el.dataset.type, ref: el.dataset.ref },
				__("{0} linked to the outbreak.", [el.dataset.ref])
			);
		if (action === "case-manual") {
			const labels = [
				["c_patient", __("Patient Code")],
				["c_onset", __("Onset Date")],
			]
				.filter(([key]) => !text(key))
				.map(([, label]) => label);
			if (labels.length) return this.missingNotice(area, st, labels);
			const args = {
				source_type: "Manual",
				patient_code: text("c_patient"),
				onset_date: text("c_onset"),
				case_status: form.c_status || "Suspected",
			};
			return this.outbreakWrite(
				area,
				st,
				TCK_OB.addCase,
				args,
				__("Case added to the outbreak."),
				["c_patient", "c_onset"]
			);
		}
		if (action === "case-remove") {
			const row = el.dataset.row;
			const reason = text(`remove:${row}`);
			if (!reason)
				return TcKsnkMicro.block(
					area,
					st,
					__("Reason required"),
					__("No reason was given for removing the case."),
					__("Type the reason, then remove again.")
				);
			return this.outbreakWrite(
				area,
				st,
				TCK_OB.removeCase,
				{ row, reason },
				__("Case removed from the outbreak; the reason is in the audit log.")
			);
		}
		if (action === "action-add") {
			const labels = [
				["x_desc", __("Action", null, "KSNK")],
				["x_user", __("Responsible", null, "KSNK")],
				["x_due", __("Due Date", null, "KSNK")],
			]
				.filter(([key]) => !text(key))
				.map(([, label]) => label);
			if (labels.length) return this.missingNotice(area, st, labels);
			const args = {
				description: text("x_desc"),
				responsible: text("x_user"),
				due_date: text("x_due"),
			};
			return this.outbreakWrite(
				area,
				st,
				TCK_OB.addAction,
				args,
				__("Control action added.")
			);
		}
		if (action === "nc-link") {
			if (!text("l_incident")) return this.missingNotice(area, st, [__("Incident")]);
			return this.outbreakWrite(
				area,
				st,
				TCK_OB.linkNc,
				{ incident: text("l_incident") },
				__("Incident {0} linked.", [text("l_incident")])
			);
		}
		if (action === "controlled")
			return this.outbreakWrite(
				area,
				st,
				TCK_OB.controlled,
				{},
				__("Outbreak marked as controlled.")
			);
		if (action === "end") {
			const d = st.data.current;
			const open = (d.incidents || []).filter((row) => !row.closed);
			const endDate = text("e_date") || TcKsnkMicro.today();
			const labels = [];
			if (!text("e_summary")) labels.push(__("Summary", null, "KSNK"));
			open.forEach((row) => {
				if (!text(`e_open:${row.row}`))
					labels.push(__("Why incident {0} stays open", [row.incident]));
			});
			if (labels.length) return this.missingNotice(area, st, labels);
			const reasons = {};
			open.forEach((row) => {
				reasons[row.row] = text(`e_open:${row.row}`);
			});
			return this.outbreakWrite(
				area,
				st,
				TCK_OB.end,
				{
					summary: text("e_summary"),
					end_date: endDate,
					external_report_ref: text("e_ref"),
					open_reasons: JSON.stringify(reasons),
				},
				__("Outbreak {0} ended.", [d.name])
			);
		}
		if (action === "cancel-outbreak") {
			const d = st.data.current;
			const reason = text("k_reason");
			if (!reason) return this.missingNotice(area, st, [__("Reason", null, "KSNK")]);
			const data = await TcKsnkMicro.write(area, st, TCK_OB.cancel, {
				outbreak: d.name,
				reason,
			});
			if (!data) return;
			form.k_reason = "";
			st.sub = null;
			st.view = null;
			st.selected = null;
			await this.load(area, st, true);
			st.notice = {
				tone: "pass",
				title: __("Outbreak investigation {0} cancelled.", [d.name]),
			};
			area.refresh();
			return area.reloadCounts();
		}
		if (action === "report-create") {
			const labels = [
				["r_dept", __("Department")],
				["r_patient", __("Patient Code")],
				["r_disease", __("Disease", null, "KSNK")],
				["r_diag", __("Diagnosed On")],
			]
				.filter(([key]) => !text(key))
				.map(([, label]) => label);
			if (labels.length) return this.missingNotice(area, st, labels);
			const data = await TcKsnkMicro.write(area, st, TCK_OB.createReport, {
				department: text("r_dept"),
				patient_code: text("r_patient"),
				disease: text("r_disease"),
				diagnosed_on: text("r_diag"),
			});
			if (!data) return;
			const report = data.report || {};
			["r_patient", "r_disease", "r_diag"].forEach((key) => {
				form[key] = "";
			});
			st.view = "report";
			st.report = report.name;
			st.warnings = data.warnings || [];
			await this.load(area, st, true);
			st.notice = {
				tone: "pass",
				title: __("Notifiable case {0} recorded.", [report.name]),
			};
			area.refresh();
			return area.reloadCounts();
		}
		if (action === "report-reported" || action === "report-cancel") {
			const name = el.dataset.name;
			let method;
			let args;
			let done;
			if (action === "report-reported") {
				const on = text(`p_on:${name}`) || TcKsnkMicro.nowLocal();
				method = TCK_OB.reported;
				args = { report: name, reported_on: on, report_ref: text(`p_ref:${name}`) };
				done = __("Report {0} recorded as reported.", [name]);
			} else {
				const reason = text(`r_cancel:${name}`);
				if (!reason) return this.missingNotice(area, st, [__("Reason", null, "KSNK")]);
				method = TCK_OB.cancelReport;
				args = { report: name, reason };
				done = __("Report {0} cancelled.", [name]);
			}
			const data = await TcKsnkMicro.write(area, st, method, args);
			if (!data) return;
			st.cancelAsk = null;
			st.warnings = data.warnings || [];
			await this.load(area, st, true);
			st.notice = { tone: "pass", title: done };
			area.refresh();
			return area.reloadCounts();
		}
	},
};

window.TcKsnkMicro = TcKsnkMicro;
