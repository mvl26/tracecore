/* global TcFlow, TcFlowKsnk */
// Khu KSNK toàn viện trên trang home (FEAT-117, A-173; khuôn v2 docs/design-refs/A-173/demo-ksnk-v2.html).
// Thay SCR-47 (Cơ cấu), SCR-48 (Kế hoạch, sổ văn bản, họp Hội đồng), SCR-49 (Đào tạo, sinh viên, cải tiến) và phần
// tự đánh giá QĐ 38 + gói hồ sơ của SCR-66. Mỗi màn một việc: số lớn + thanh, danh sách → màn chi tiết có "‹ Quay lại".
// Gọi đúng RPC Desk hiện có (tracecore.v1.ksnk_structure.*, ksnk_plan.*, ksnk_training.*, ksnk_improvement.*,
// indicator.self_assessment*, archive.ic_dossier*); không RPC nào ở đây là @idempotent. Màn tạo/sửa chưa có RPC ghi
// mở form Desk ở tab mới.

const TCK_STRUCT = {
	status: "tracecore.v1.ksnk_structure.status",
	save: "tracecore.v1.ksnk_structure.save_settings",
	submit: "tracecore.v1.ksnk_structure.submit_committee",
	approveProfile: "tracecore.v1.ksnk_structure.approve_profile",
};
const TCK_PLAN = {
	status: "tracecore.v1.ksnk_plan.status",
	approve: "tracecore.v1.ksnk_plan.approve_plan",
	amend: "tracecore.v1.ksnk_plan.make_amendment",
	activity: "tracecore.v1.ksnk_plan.update_activity",
};
const TCK_TRAINING = {
	status: "tracecore.v1.ksnk_training.status",
	remind: "tracecore.v1.ksnk_training.remind",
	improvement: "tracecore.v1.ksnk_improvement.status",
};
const TCK_SELF = {
	view: "tracecore.v1.indicator.self_assessment",
	prepare: "tracecore.v1.indicator.self_assessment_prepare",
	set: "tracecore.v1.indicator.self_assessment_set",
	submit: "tracecore.v1.indicator.self_assessment_submit",
};
const TCK_DOSSIER = {
	sections: "tracecore.v1.archive.ic_dossier_sections",
	list: "tracecore.v1.archive.ic_dossiers",
	export: "tracecore.v1.archive.ic_dossier_export",
};
const TCK_FACILITY_LEVELS = ["Specialized Level", "Basic Level", "Primary Level"];
const TCK_PLAN_PROGRESS = ["Planned", "In Progress", "Completed"];
const TCK_SELF_STATUSES = ["Met", "Not met", "Needs confirmation", "Not assessed"];
const TCK_ACTIVITY_ORDER = ["overdue", "due_soon", "in_progress", "planned", "completed"];

const TcKsnkProgram = {
	// tiền VND không lẻ, dấu chấm ngăn nghìn
	vnd(value) {
		return String(Math.round(Number(value) || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
	},

	// chip năm (năm trước, năm đang xem, năm sau)
	yearChips(area, year) {
		const now = Number(year) || new Date().getFullYear();
		return `<div class="tck-chips">${[now - 1, now, now + 1]
			.map(
				(value) =>
					`<button type="button" class="tck-chip" data-k="year" data-value="${value}" aria-pressed="${String(
						value === now
					)}">${area.esc(value)}</button>`
			)
			.join("")}</div>`;
	},

	back(area, label) {
		return `<button type="button" class="tck-link" data-k="back">‹ ${area.esc(
			label
		)}</button>`;
	},

	head(area, title, lead, right = "") {
		return `<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(title)}</h2>${
			lead ? `<p class="tck-lead">${area.esc(lead)}</p>` : ""
		}</div>${right}</div>`;
	},

	kpi(area, big, text) {
		return `<div class="tck-kpi"><b>${area.esc(big)}</b><span>${area.esc(text)}</span></div>`;
	},

	// một dòng chỉ đọc (không bấm được): chữ đậm, dòng nhỏ, nhãn trạng thái
	line(area, title, small, badge = "") {
		return `<div class="tck-task"><div class="tck-task-t"><b>${area.esc(title)}</b>${
			small ? `<small>${area.esc(small)}</small>` : ""
		}</div>${badge}</div>`;
	},

	// một dòng mở form Desk ở tab mới
	linkLine(area, href, title, small, badge = "") {
		return `<a class="tck-rowbtn" href="${area.esc(
			href
		)}"><span class="tck-task-t"><b>${area.esc(title)}</b>${
			small ? `<small>${area.esc(small)}</small>` : ""
		}</span>${badge}<span aria-hidden="true">›</span></a>`;
	},

	// thanh tỷ lệ: rate (0..100), mark = vạch chỉ tiêu, low = dưới chỉ tiêu
	bar(area, label, rate, text, note, mark, low) {
		const width =
			rate === null || rate === undefined || rate === ""
				? 0
				: Math.min(100, Math.max(0, Number(rate)));
		const line =
			mark === null || mark === undefined || mark === "" || isNaN(Number(mark))
				? ""
				: `<i style="left:${Math.min(100, Math.max(0, Number(mark)))}%"></i>`;
		return `<div class="tck-bar"><span>${area.esc(label)}</span><div class="tck-track"><span${
			low ? ' class="low"' : ""
		} style="width:${width}%"></span>${line}</div><b>${area.esc(text)}</b>${
			note || "<span></span>"
		}</div>`;
	},

	// lỗi thường gặp khi nút ghi trả {ok:false}
	failed(st, outcome) {
		st.busy = false;
		st.notice = outcome.error || {
			title: __("Not saved"),
			reason: __("The server refused the request."),
			action: __("Check the data or your permissions, then try again."),
		};
	},

	structureTone(status) {
		return (
			{ ok: "pass", missing: "fail", warning: "warn", unverified: "warn" }[status] ||
			"neutral"
		);
	},

	activityTone(key) {
		return (
			{ completed: "pass", overdue: "fail", due_soon: "warn", in_progress: "info" }[key] ||
			"neutral"
		);
	},

	documentTone(key) {
		return { effective: "pass", review: "warn", overdue: "fail" }[key] || "neutral";
	},

	selfTone(status) {
		return (
			{ Met: "pass", "Not met": "fail", "Needs confirmation": "warn" }[status] || "neutral"
		);
	},

	selfLabel(status) {
		if (status === "Needs confirmation")
			return __("Needs confirmation by the head of infection control");
		if (status === "Not assessed") return __("Not assessed");
		if (status === "Not met") return __("Not met");
		if (status === "Met") return __("Met");
		return __(status || "");
	},

	dossierTone(status) {
		return { Completed: "pass", Failed: "fail", Running: "warn" }[status] || "neutral";
	},

	// giá trị chỉ số theo loại: tỷ lệ % có dấu %; tỷ suất / 1.000 (ngày nằm viện, ngày thở máy…) không phải phần nghìn
	// nên không gắn ‰ — đơn vị đã nằm trong tên chỉ số
	indicatorValue(value, kind) {
		if (value === null || value === undefined || value === "") return "—";
		const text = TcFlowKsnk.number(value);
		return kind === "Rate per 1000" ? text : `${text} %`;
	},

	// thanh của chỉ số: % vẽ thẳng 0..100; tỷ suất / 1.000 vẽ theo thang max(giá trị, mục tiêu) × 1,25
	indicatorScale(value, target, kind) {
		const has = (v) => v !== null && v !== undefined && v !== "" && !isNaN(Number(v));
		if (kind !== "Rate per 1000")
			return { rate: has(value) ? value : null, mark: has(target) ? target : null };
		const top =
			Math.max(has(value) ? Number(value) : 0, has(target) ? Number(target) : 0) * 1.25;
		if (!top) return { rate: null, mark: null };
		const pct = (v) => Math.round((Number(v) / top) * 1000) / 10;
		return { rate: has(value) ? pct(value) : null, mark: has(target) ? pct(target) : null };
	},

	// "2026-10" → "10/2026"
	monthLabel(period) {
		const match = /^(\d{4})-(\d{2})/.exec(String(period || ""));
		return match ? `${match[2]}/${match[1]}` : "";
	},

	// dải tháng của gói hồ sơ "2026-01..2026-12" → "01/2026 – 12/2026"
	monthRange(text) {
		const parts = String(text || "").split("..");
		if (parts.length !== 2) return TcKsnkProgram.monthLabel(text) || String(text || "");
		const [from, to] = parts.map((part) => TcKsnkProgram.monthLabel(part) || part);
		return from === to ? from : `${from} – ${to}`;
	},

	indicatorTarget(row) {
		const sign = { "Higher is better": "≥ ", "Lower is better": "≤ " }[row.direction] || "";
		return sign + TcKsnkProgram.indicatorValue(row.target, row.kind);
	},
};

// ================= 1. Cơ cấu (SCR-47; FR-M11-01..03; BRU-ICP-001..003) =================
window.TcKsnkPanels["co-cau"] = {
	async load(area, st, keepNotice) {
		st.state = st.data ? "ready" : "loading";
		if (!keepNotice) st.notice = null;
		if (!st.data) area.refresh();
		const outcome = await area.desk(TCK_STRUCT.status, {});
		if (!outcome.ok) {
			st.state = "error";
			st.error = outcome.error;
			return area.refresh();
		}
		st.state = "ready";
		st.data = outcome.data;
		area.refresh();
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		const data = st.data;
		if (st.view === "network") return this.networkHtml(area, st, data);
		if (st.view === "committee") return this.committeeHtml(area, st, data);
		if (st.view === "settings") return this.settingsHtml(area, st, data);
		if (st.view) return this.componentHtml(area, st, data);
		return this.mainHtml(area, st, data);
	},

	viewOf(key) {
		if (key === "committee") return "committee";
		if (key === "network") return "network";
		return `component:${key}`;
	},

	mainHtml(area, st, data) {
		const components = (data.components || []).filter((row) => row.status !== "na");
		const ok = components.filter((row) => row.status === "ok").length;
		const departments = data.departments || [];
		const deptOk = departments.filter((row) => row.status === "ok").length;
		const committee = data.committee;
		const summary = data.missing_total
			? area.dot("fail", __("Missing {0} components", [data.missing_total]))
			: area.dot("pass", __("Required structure complete"));
		const profile = data.profile_notice
			? area.msgHtml({
					tone: "warn",
					title: data.profile_notice,
					reason: __(
						"Only counts are checked until the head of infection control reviews and approves the draft criteria (TT 16/2018)."
					),
			  })
			: "";
		// R01 duyệt bộ tiêu chí Nháp ngay trong khu (AC-094-01; UC-40 A5)
		const approveProfile =
			data.draft_profile && data.can_approve_profile && !area.readOnly()
				? `<div class="tck-decide"><div class="tck-task-t"><b>${area.esc(
						__("Draft structure criteria {0} is waiting for your approval", [
							data.draft_profile,
						])
				  )}</b><small>${area.esc(
						__(
							"Approving puts it in force and replaces the previous version; an approved version cannot be changed."
						)
				  )}</small></div>${area.deskLink(
						`/app/ic-structure-profile/${encodeURIComponent(data.draft_profile)}`,
						__("Review criteria")
				  )}<button type="button" class="tcf-btn" data-k="approve-profile"${
						st.busy ? " disabled" : ""
				  }>${area.esc(
						st.busy ? __("Approving...") : __("Approve criteria")
				  )}</button></div>`
				: "";
		const rows = (data.components || [])
			.map(
				(row) =>
					`<button type="button" class="tck-rowbtn" data-k="open" data-view="${area.esc(
						this.viewOf(row.key)
					)}"><span class="tck-task-t"><b>${area.esc(row.label)}</b><small>${area.esc(
						[row.requirement, row.current].filter(Boolean).join(" · ")
					)}</small></span>${area.dot(
						TcKsnkProgram.structureTone(row.status),
						row.status_label || "—"
					)}<span aria-hidden="true">›</span></button>`
			)
			.join("");
		const settings = data.settings || {};
		const settingsRow = `<button type="button" class="tck-rowbtn" data-k="open" data-view="settings"><span class="tck-task-t"><b>${area.esc(
			__("Program settings")
		)}</b><small>${area.esc(
			__("Planned beds {0} · {1}", [
				settings.bed_count === null || settings.bed_count === undefined
					? "—"
					: settings.bed_count,
				settings.facility_level ? __(settings.facility_level) : "—",
			])
		)}</small></span><span aria-hidden="true">›</span></button>`;
		const profileLine = data.profile
			? `<p class="tlw-hint">${area.esc(
					__("Structure criteria {0} · version {1} · effective from {2}", [
						data.profile.profile_name || data.profile.name,
						data.profile.version_no,
						area.day(data.profile.effective_from),
					])
			  )}</p>`
			: "";
		return `${TcKsnkProgram.head(
			area,
			__("IC structure"),
			__(
				"Required components under Circular 16/2018. Open a line that is missing to complete it."
			),
			`<div class="tck-chips">${summary}</div>`
		)}
		${area.msgHtml(st.notice)}${profile}${approveProfile}
		<div class="tck-kpi3">
			${TcKsnkProgram.kpi(area, `${ok} / ${components.length}`, __("components sufficient"))}
			${TcKsnkProgram.kpi(
				area,
				`${deptOk} / ${departments.length}`,
				__("departments with a full IC network")
			)}
			${TcKsnkProgram.kpi(
				area,
				committee
					? `${area.day(committee.valid_from)} – ${area.day(committee.valid_to) || "…"}`
					: "—",
				committee ? __("committee term") : __("no committee in force")
			)}
		</div>
		<div class="tck-rows">${rows}${settingsRow}</div>${profileLine}
		<div class="tck-bottom"><p class="tlw-hint">${area.esc(
			__(
				"The infection control department edits; the IC committee views; network members see only their own department."
			)
		)}</p><span class="tck-sp"></span>${
			data.can_open_profile
				? area.deskLink("/app/ic-structure-profile", __("Open structure criteria"))
				: ""
		}</div>`;
	},

	networkHtml(area, st, data) {
		const rows = (data.departments || [])
			.map((row) =>
				TcKsnkProgram.line(
					area,
					row.department_name || row.department,
					__("Doctors: {0} · Nurses / midwives / technicians: {1}", [
						row.doctors,
						row.nurses,
					]),
					area.dot(row.status === "ok" ? "pass" : "fail", row.status_label || "—")
				)
			)
			.join("");
		const missing = (data.departments || []).filter((row) => row.status !== "ok").length;
		return `${TcKsnkProgram.back(area, __("IC structure"))}
		${TcKsnkProgram.head(
			area,
			__("IC network by department"),
			missing
				? __("{0} departments are missing network members.", [missing])
				: __("Every department has its network members.")
		)}
		${
			rows
				? `<div class="tck-tasks">${rows}</div>`
				: area.emptyHtml(
						__(
							"No department is marked as requiring a network. Mark clinical and paraclinical departments in the Department form."
						)
				  )
		}
		<p class="tlw-hint">${area.esc(
			__(
				"Deactivating the last member of a group puts the department on the missing list and alerts the head of infection control."
			)
		)}</p>
		<div class="tck-bottom"><span class="tck-sp"></span>${area.deskLink(
			"/app/ic-network-member",
			__("Open network members")
		)}${
			data.can_create_member === false || area.readOnly()
				? ""
				: area.deskLink("/app/ic-network-member/new", __("Add network member"), true)
		}</div>`;
	},

	committeeHtml(area, st, data) {
		const committee = data.committee;
		const canSubmit = !area.readOnly() && data.can_submit_committee && data.draft_committee;
		const submit = canSubmit
			? `<button type="button" class="tcf-btn" data-k="submit-committee"${
					st.busy ? " disabled" : ""
			  }>${area.esc(
					st.busy
						? __("Recording...")
						: __("Submit committee composition {0}", [data.draft_committee])
			  )}</button>`
			: "";
		const draft = data.draft_committee
			? area.deskLink(
					`/app/ic-committee/${encodeURIComponent(data.draft_committee)}`,
					__("Open draft {0}", [data.draft_committee])
			  )
			: "";
		if (!committee)
			return `${TcKsnkProgram.back(area, __("IC structure"))}
			${TcKsnkProgram.head(area, __("IC Committee"), __("No committee in force."))}
			${area.msgHtml(st.notice)}
			<div class="tck-bottom"><span class="tck-sp"></span>${draft}${
				area.readOnly()
					? ""
					: area.deskLink("/app/ic-committee/new", __("Create committee"), !canSubmit)
			}${submit}</div>`;
		const problems = (committee.problems || []).map((row) => row.text);
		if (!committee.problems && (committee.missing_representatives || []).length)
			problems.push(
				__("Missing representative: {0}", [
					committee.missing_representatives.map((group) => __(group)).join(", "),
				])
			);
		const blocking = (committee.problems || []).some((row) => row.blocking);
		const warning = problems.length
			? area.msgHtml({
					tone: blocking ? "error" : "warn",
					title: __("Committee composition needs attention"),
					reason: problems.join(" "),
					action: __(
						"The committee is still recorded; the warning is kept in the Audit Log."
					),
			  })
			: "";
		const members = (committee.members || [])
			.map((row) =>
				TcKsnkProgram.line(
					area,
					row.employee_name || row.employee,
					[__(row.committee_role || ""), __(row.representing || "")]
						.filter(Boolean)
						.join(" · ")
				)
			)
			.join("");
		return `${TcKsnkProgram.back(area, __("IC structure"))}
		${TcKsnkProgram.head(
			area,
			__("IC Committee"),
			__("Decision {0} · valid {1} – {2} · {3} members", [
				committee.decision_no || "—",
				area.day(committee.valid_from),
				area.day(committee.valid_to) || "…",
				(committee.members || []).length,
			]),
			`<div class="tck-chips">${area.dot(
				"pass",
				__("Submitted", null, "IC Structure")
			)}</div>`
		)}
		${area.msgHtml(st.notice)}${warning}
		${members ? `<div class="tck-tasks">${members}</div>` : area.emptyHtml(__("No member recorded."))}
		<div class="tck-bottom"><p class="tlw-hint">${area.esc(
			__(
				"A recorded committee is changed by Cancel and Amend on the form; a new term is a new committee."
			)
		)}</p><span class="tck-sp"></span>${area.deskLink(
			`/app/ic-committee/${encodeURIComponent(committee.name)}`,
			__("Open committee")
		)}${draft}${
			area.readOnly() ? "" : area.deskLink("/app/ic-committee/new", __("New committee term"))
		}${submit}</div>`;
	},

	componentHtml(area, st, data) {
		const key = String(st.view).replace(/^component:/, "");
		const row = (data.components || []).find((item) => item.key === key);
		if (!row) {
			st.view = null;
			return this.mainHtml(area, st, data);
		}
		const people = (row.people || [])
			.map((person) =>
				TcKsnkProgram.line(
					area,
					person.employee_name || person.employee,
					Array.isArray(person.reasons)
						? person.reasons.join(", ")
						: person.reasons || "",
					area.dot(
						person.status === "ok"
							? "pass"
							: person.status === "unverified"
							? "warn"
							: "fail",
						person.status === "ok"
							? __("Qualified")
							: person.status === "unverified"
							? __("Not verified")
							: __("Not qualified")
					)
				)
			)
			.join("");
		const facts = [
			[__("Requirement"), row.requirement],
			[__("Current", null, "IC Structure"), row.current],
		]
			.filter(([, value]) => value)
			.map(([label, value]) => TcKsnkProgram.line(area, value, label))
			.join("");
		return `${TcKsnkProgram.back(area, __("IC structure"))}
		${TcKsnkProgram.head(
			area,
			row.label,
			"",
			`<div class="tck-chips">${area.dot(
				TcKsnkProgram.structureTone(row.status),
				row.status_label || "—"
			)}</div>`
		)}
		<div class="tck-tasks">${facts}</div>
		${
			row.reasons && !people
				? area.msgHtml({
						tone: "warn",
						title: __("Reason", null, "IC Structure"),
						reason: row.reasons,
				  })
				: ""
		}
		${
			people
				? `<h3 class="tck-h">${area.esc(
						__("People")
				  )}</h3><div class="tck-tasks">${people}</div>`
				: ""
		}
		<div class="tck-bottom"><p class="tlw-hint">${area.esc(
			__("Infection control unit and surveillance staff are edited in the settings form.")
		)}</p><span class="tck-sp"></span>${
			data.can_open_profile
				? area.deskLink("/app/ic-structure-profile", __("Open structure criteria"))
				: ""
		}${area.deskLink("/app/ic-program-settings", __("Open program settings"))}</div>`;
	},

	settingsHtml(area, st, data) {
		const s = data.settings || {};
		const form = st.form || {};
		const editable = data.can_edit_settings && !area.readOnly();
		const off = editable ? "" : " disabled";
		const inpatient = String(form["set:has_inpatient"]);
		const facts = [
			[__("Head of the facility"), s.director_name || s.director || "—"],
			[__("Infection control department"), s.ic_department || "—"],
			[
				__("Rounding of surveillance staff"),
				s.surveillance_rounding ? __(s.surveillance_rounding) : "—",
			],
			[
				__("Document review cycle"),
				s.doc_review_months ? __("{0} months", [s.doc_review_months]) : "—",
			],
		]
			.map(([label, value]) => TcKsnkProgram.line(area, value, label))
			.join("");
		return `${TcKsnkProgram.back(area, __("IC structure"))}
		${TcKsnkProgram.head(
			area,
			__("Program settings"),
			__(
				"Planned beds and facility level decide how many surveillance staff and which components are required."
			)
		)}
		${area.msgHtml(st.notice)}
		<div class="tck-box"><div class="tlw-row">
			${area.field(
				__("Planned Beds"),
				area.input(
					"set:bed_count",
					form["set:bed_count"],
					`type="number" min="0" step="1"${off}`
				)
			)}
			${area.field(
				__("Facility Level"),
				`<select class="tcf-select" data-f="set:facility_level"${off}>${TCK_FACILITY_LEVELS.map(
					(level) =>
						`<option value="${area.esc(level)}"${
							level === form["set:facility_level"] ? " selected" : ""
						}>${area.esc(__(level))}</option>`
				).join("")}</select>`
			)}
			${area.field(
				__("Beds per Surveillance Officer"),
				area.input(
					"set:surveillance_ratio_beds",
					form["set:surveillance_ratio_beds"],
					`type="number" min="1" step="1"${off}`
				)
			)}
		</div>
		${area.field(
			__("Has Inpatient Care"),
			editable
				? area.seg(
						"set:has_inpatient",
						[
							["1", __("Yes", null, "KSNK")],
							["0", __("No")],
						],
						inpatient
				  )
				: `<span>${area.esc(
						inpatient === "1" ? __("Yes", null, "KSNK") : __("No")
				  )}</span>`
		)}</div>
		<h3 class="tck-h">${area.esc(__("Edited in the settings form"))}</h3>
		<div class="tck-tasks">${facts}</div>
		<div class="tck-bottom"><span class="tck-sp"></span>${area.deskLink(
			"/app/ic-program-settings",
			__("Open settings form")
		)}${
			editable
				? `<button type="button" class="tcf-btn" data-k="save-settings"${
						st.busy ? " disabled" : ""
				  }>${area.esc(
						st.busy ? __("Saving...", null, "KSNK") : __("Save settings")
				  )}</button>`
				: ""
		}</div>`;
	},

	openSettings(st) {
		const s = (st.data && st.data.settings) || {};
		st.form = st.form || {};
		st.form["set:bed_count"] =
			s.bed_count === null || s.bed_count === undefined ? "" : String(s.bed_count);
		st.form["set:facility_level"] = s.facility_level || TCK_FACILITY_LEVELS[0];
		st.form["set:has_inpatient"] = Number(s.has_inpatient) ? "1" : "0";
		st.form["set:surveillance_ratio_beds"] =
			s.surveillance_ratio_beds === null || s.surveillance_ratio_beds === undefined
				? ""
				: String(s.surveillance_ratio_beds);
	},

	async act(area, action, el, st) {
		if (action === "open") {
			st.notice = null;
			st.view = el.dataset.view;
			if (st.view === "settings") this.openSettings(st);
			area.animate = true;
			return area.refresh();
		}
		if (action === "back") {
			st.notice = null;
			st.view = null;
			area.animate = true;
			return area.refresh();
		}
		if (action === "save-settings") return this.saveSettings(area, st);
		if (action === "submit-committee") return this.submitCommittee(area, st);
		if (action === "approve-profile") return this.approveProfile(area, st);
	},

	async approveProfile(area, st) {
		const name = st.data && st.data.draft_profile;
		if (!name) return;
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.desk(TCK_STRUCT.approveProfile, { name }, true);
		if (!outcome.ok) {
			TcKsnkProgram.failed(st, outcome);
			return area.refresh();
		}
		st.busy = false;
		if (outcome.data && outcome.data.status) st.data = outcome.data.status;
		st.notice = { tone: "pass", title: __("Structure criteria {0} approved", [name]) };
		area.refresh();
		area.reloadCounts();
	},

	async saveSettings(area, st) {
		const form = st.form || {};
		const beds = String(form["set:bed_count"] || "").trim();
		const ratio = String(form["set:surveillance_ratio_beds"] || "").trim();
		if (beds === "" || isNaN(Number(beds)) || Number(beds) < 0) {
			st.notice = {
				title: __("Planned beds required"),
				reason: __("The number of planned beds is empty or not a number."),
				action: __("Enter the planned beds (0 or more), then save."),
			};
			return area.refresh();
		}
		if (ratio !== "" && (isNaN(Number(ratio)) || Number(ratio) < 1)) {
			st.notice = {
				title: __("Beds per surveillance officer not valid"),
				reason: __("The number of beds per surveillance officer must be 1 or more."),
				action: __("Correct the number, then save."),
			};
			return area.refresh();
		}
		const values = {
			bed_count: Number(beds),
			facility_level: form["set:facility_level"] || TCK_FACILITY_LEVELS[0],
			has_inpatient: form["set:has_inpatient"] === "1" ? 1 : 0,
		};
		if (ratio !== "") values.surveillance_ratio_beds = Number(ratio);
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.desk(TCK_STRUCT.save, { values }, true);
		if (!outcome.ok) {
			TcKsnkProgram.failed(st, outcome);
			return area.refresh();
		}
		st.busy = false;
		if (outcome.data && outcome.data.status) st.data = outcome.data.status;
		st.notice = { tone: "pass", title: __("Settings saved successfully") };
		area.refresh();
		area.reloadCounts();
	},

	async submitCommittee(area, st) {
		const name = st.data && st.data.draft_committee;
		if (!name) return;
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.desk(TCK_STRUCT.submit, { name }, true);
		if (!outcome.ok) {
			TcKsnkProgram.failed(st, outcome);
			return area.refresh();
		}
		st.busy = false;
		if (outcome.data && outcome.data.status) st.data = outcome.data.status;
		const warnings = (outcome.data && outcome.data.warnings) || [];
		st.notice = warnings.length
			? {
					tone: "warn",
					title: __("Committee {0} recorded with warnings", [outcome.data.name || name]),
					reason: warnings.join(" "),
					action: __(
						"The warning is kept in the Audit Log; add the missing members later."
					),
			  }
			: { tone: "pass", title: __("Committee composition recorded") };
		area.refresh();
		area.reloadCounts();
	},
};

// ================= 2. Kế hoạch (SCR-48; FR-M11-04..08; BRU-ICP-004/005) =================
window.TcKsnkPanels["ke-hoach"] = {
	async load(area, st, keepNotice) {
		const turn = (st.turn = (st.turn || 0) + 1);
		st.state = "loading";
		if (!keepNotice) st.notice = null;
		area.refresh();
		const outcome = await area.desk(TCK_PLAN.status, st.year ? { year: st.year } : {});
		if (turn !== st.turn) return;
		if (!outcome.ok) {
			st.state = "error";
			st.error = outcome.error;
			return area.refresh();
		}
		st.state = "ready";
		st.data = outcome.data;
		st.year = outcome.data.year;
		area.refresh();
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		const data = st.data;
		if (st.view === "activity") return this.activityHtml(area, st, data);
		if (st.view === "documents") return this.documentsHtml(area, st, data);
		if (st.view === "meeting") return this.meetingHtml(area, st, data);
		if (st.view === "summary") return this.summaryHtml(area, st, data);
		return this.mainHtml(area, st, data);
	},

	planLead(plan) {
		if (!plan) return ""; // màn trống đã nói "Chưa có kế hoạch KSNK năm …": không lặp câu
		if (plan.docstatus === 1)
			return __("Approved on {0} by {1}", [
				frappe.datetime.str_to_user(String(plan.approved_on || "").slice(0, 10)) || "—",
				plan.approved_by || "—",
			]);
		return __("Draft, waiting for approval");
	},

	mainHtml(area, st, data) {
		const plan = data.plan;
		const readOnly = area.readOnly();
		const head = TcKsnkProgram.head(
			area,
			__("Infection control plan {0}", [data.year]),
			this.planLead(plan),
			TcKsnkProgram.yearChips(area, data.year)
		);
		const links = `<div class="tck-bottom"><button type="button" class="tck-link" data-k="view" data-view="documents">${area.esc(
			data.documents_attention
				? __("Internal document register ({0} due for review)", [data.documents_attention])
				: __("Internal document register")
		)} ›</button><button type="button" class="tck-link" data-k="view" data-view="meeting">${area.esc(
			(data.open_resolutions || []).length
				? __("Committee meetings ({0} open conclusions)", [data.open_resolutions.length])
				: __("Committee meetings")
		)} ›</button>${
			plan
				? `<button type="button" class="tck-link" data-k="view" data-view="summary">${area.esc(
						__("Year-end summary")
				  )} ›</button>`
				: ""
		}</div>`;
		// form tạo kế hoạch điền sẵn năm đang xem
		const createHref = `/app/ic-annual-plan/new?year=${encodeURIComponent(data.year)}`;
		if (!plan)
			return `${head}${area.msgHtml(st.notice)}${area.emptyHtml(
				__("No annual plan for {0} yet.", [data.year])
			)}${links}<div class="tck-bottom"><span class="tck-sp"></span>${
				!readOnly && data.can_create_plan
					? area.deskLink(createHref, __("Create annual plan"), true)
					: ""
			}</div>`;
		const activities = (plan.activities || []).slice();
		const order = (row) => {
			const index = TCK_ACTIVITY_ORDER.indexOf(row.display_status);
			return index < 0 ? TCK_ACTIVITY_ORDER.length : index;
		};
		activities.sort(
			(a, b) =>
				order(a) - order(b) ||
				String(a.due_date || "").localeCompare(String(b.due_date || ""))
		);
		const open = activities.filter((row) => row.display_status !== "completed");
		const done = activities.filter((row) => row.display_status === "completed");
		const activityRow = (row) =>
			`<button type="button" class="tck-rowbtn" data-k="activity" data-row="${area.esc(
				row.name
			)}"><span class="tck-task-t"><b>${area.esc(row.activity)}</b><small>${area.esc(
				[
					row.responsible ? __("Responsible: {0}", [row.responsible]) : "",
					row.due_date ? __("due {0}", [area.day(row.due_date)]) : "",
					row.evidence ? "" : __("no evidence yet"),
				]
					.filter(Boolean)
					.join(" · ")
			)}</small></span>${area.dot(
				TcKsnkProgram.activityTone(row.display_status),
				row.status_label || "—"
			)}<span aria-hidden="true">›</span></button>`;
		const decide = [];
		if (plan.docstatus === 0 && data.can_approve)
			decide.push(
				`<div class="tck-decide"><div class="tck-task-t"><b>${area.esc(
					__("Plan {0} is waiting for your approval", [plan.name])
				)}</b><small>${area.esc(
					__("Approving records the plan; later changes go through an amendment.")
				)}</small></div><button type="button" class="tcf-btn" data-k="approve"${
					st.busy ? " disabled" : ""
				}>${area.esc(__("Approve (submit)"))}</button></div>`
			);
		const amend =
			plan.docstatus === 1 && !readOnly && data.can_amend && !plan.pending_amendment
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="amend"${
						st.busy ? " disabled" : ""
				  }>${area.esc(__("Create amendment"))}</button>`
				: "";
		const pending = plan.pending_amendment
			? `<p class="tlw-hint">${area.esc(
					__("Amendment waiting for approval")
			  )}: <a class="tck-link" href="/app/ic-annual-plan/${encodeURIComponent(
					plan.pending_amendment
			  )}"><span class="tcf-mono">${area.esc(plan.pending_amendment)}</span> ›</a></p>`
			: "";
		const indicators = (plan.indicators || [])
			.map((row) => {
				const value =
					row.latest === null || row.latest === undefined ? row.value : row.latest;
				const scale = TcKsnkProgram.indicatorScale(value, row.target, row.kind);
				const status = row.latest_status;
				// giá trị là của tháng gần nhất đã tính (IC Indicator Value, FR-M11-06.1), nêu rõ tháng
				const month =
					row.latest !== null && row.latest !== undefined
						? TcKsnkProgram.monthLabel(row.latest_period)
						: "";
				const target = [
					__("target {0}", [TcKsnkProgram.indicatorTarget(row)]),
					month ? __("month {0}", [month]) : "",
				]
					.filter(Boolean)
					.join(" · ");
				return TcKsnkProgram.bar(
					area,
					row.indicator_name || row.indicator,
					scale.rate,
					TcKsnkProgram.indicatorValue(value, row.kind),
					status
						? area.dot(status === "Met" ? "pass" : "fail", `${__(status)} · ${target}`)
						: `<span class="tlw-hint">${area.esc(target)}</span>`,
					scale.mark,
					status === "Not met"
				);
			})
			.join("");
		return `${head}${area.msgHtml(st.notice)}${decide.join("")}
		<div class="tck-kpi3">
			${TcKsnkProgram.kpi(
				area,
				`${plan.activities_completed || 0} / ${plan.activities_total || 0}`,
				__("activities completed")
			)}
			${TcKsnkProgram.kpi(area, plan.overdue || 0, __("activities overdue"))}
			${TcKsnkProgram.kpi(area, data.documents_attention || 0, __("documents due for review"))}
		</div>
		${
			plan.provisional
				? `<p class="tlw-hint">${area.esc(
						__("Indicator values are provisional until the period is locked.")
				  )}</p>`
				: ""
		}
		<h3 class="tck-h">${area.esc(__("Activities to update"))}</h3>
		${
			open.length
				? `<div class="tck-rows">${open.map(activityRow).join("")}</div>`
				: area.emptyHtml(__("Every activity of this plan is completed."))
		}
		${
			done.length
				? `<details class="tck-more"${
						st.more ? " open" : ""
				  }><summary data-k="more">${area.esc(
						__("Completed activities ({0})", [done.length])
				  )}</summary><div class="tck-rows">${done
						.map(activityRow)
						.join("")}</div></details>`
				: ""
		}
		<h3 class="tck-h">${area.esc(__("Indicators and targets"))}</h3>
		${
			indicators
				? `<div class="tck-bars">${indicators}</div><p class="tlw-hint">${area.esc(
						__(
							"Each value is the latest month calculated; the training screen counts up to today, so its rate can differ."
						)
				  )}</p>`
				: area.emptyHtml(__("No indicator in this plan."))
		}
		${pending}${links}
		<div class="tck-bottom"><p class="tlw-hint">${area.esc(
			__("Responsible people are reminded 7 days before the due date and when overdue.")
		)}</p><span class="tck-sp"></span>${area.deskLink(
			`/app/ic-annual-plan/${encodeURIComponent(plan.name)}`,
			__("Open plan")
		)}${
			!readOnly && data.can_create_plan
				? area.deskLink(createHref, __("Create annual plan"))
				: ""
		}${amend}</div>`;
	},

	activityHtml(area, st, data) {
		const plan = data.plan;
		const row = plan && (plan.activities || []).find((item) => item.name === st.selected);
		if (!row) {
			st.view = null;
			return this.mainHtml(area, st, data);
		}
		const form = st.form || {};
		const facts = [
			[__("Measure Group"), row.measure_group],
			[__("Responsible", null, "IC Plan"), row.responsible],
			[__("Department"), row.department],
			[__("Due Date", null, "IC Plan"), area.day(row.due_date)],
			[
				__("Budget", null, "IC Plan"),
				row.budget_vnd ? `${TcKsnkProgram.vnd(row.budget_vnd)} VND` : "",
			],
		]
			.filter(([, value]) => value)
			.map(([label, value]) => TcKsnkProgram.line(area, value, label))
			.join("");
		const edit = row.can_update
			? `<div class="tck-box"><h3 class="tck-h">${area.esc(__("Update progress"))}</h3>
				${area.field(
					__("Status"),
					area.seg(
						"act:status",
						TCK_PLAN_PROGRESS.map((value) => [value, __(value, null, "IC Plan")]),
						form["act:status"]
					)
				)}
				${area.field(
					__("Evidence", null, "IC Plan"),
					area.input(
						"act:evidence",
						form["act:evidence"],
						`type="text" placeholder="${area.esc(
							__("Minutes, attendance list, report number...")
						)}"`
					),
					true
				)}</div>
				<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="save-activity"${
					st.busy ? " disabled" : ""
				}>${area.esc(st.busy ? __("Saving...", null, "KSNK") : __("Save"))}</button></div>`
			: `${TcKsnkProgram.line(
					area,
					row.evidence || "—",
					__("Evidence", null, "IC Plan")
			  )}<p class="tlw-hint">${area.esc(
					__(
						"Only the responsible person or the head of infection control updates this activity."
					)
			  )}</p>`;
		return `${TcKsnkProgram.back(area, __("Infection control plan {0}", [data.year]))}
		${TcKsnkProgram.head(
			area,
			row.activity,
			"",
			`<div class="tck-chips">${area.dot(
				TcKsnkProgram.activityTone(row.display_status),
				row.status_label || "—"
			)}</div>`
		)}
		${area.msgHtml(st.notice)}
		<div class="tck-tasks">${facts}</div>
		${edit}`;
	},

	documentsHtml(area, st, data) {
		const label = (row) => {
			if (row.status_key === "overdue") return __("Review overdue");
			if (row.status_key === "review")
				return __("{0} days left", [Math.max(row.days_left || 0, 0)]);
			return __(row.status || "");
		};
		const rank = { overdue: 0, review: 1, effective: 2, superseded: 3 };
		const rows = (data.documents || [])
			.slice()
			.sort(
				(a, b) =>
					(a.status_key in rank ? rank[a.status_key] : 4) -
					(b.status_key in rank ? rank[b.status_key] : 4)
			)
			.map((row) =>
				TcKsnkProgram.linkLine(
					area,
					`/app/ic-procedure-document/${encodeURIComponent(row.name)}`,
					[row.doc_code, row.title].filter(Boolean).join(" · "),
					[
						row.name,
						row.version_no ? __("Version {0}", [row.version_no]) : "",
						row.review_due ? __("review by {0}", [area.day(row.review_due)]) : "",
					]
						.filter(Boolean)
						.join(" · "),
					area.dot(TcKsnkProgram.documentTone(row.status_key), label(row))
				)
			)
			.join("");
		return `${TcKsnkProgram.back(area, __("Infection control plan {0}", [data.year]))}
		${TcKsnkProgram.head(
			area,
			__("Internal document register"),
			__(
				"Documents within 30 days of the review date move to Review needed and the head of infection control is notified."
			)
		)}
		${rows ? `<div class="tck-rows">${rows}</div>` : area.emptyHtml(__("No internal document yet."))}
		<div class="tck-bottom"><span class="tck-sp"></span>${area.deskLink(
			"/app/ic-procedure-document",
			__("Open document list")
		)}${
			!area.readOnly() && data.can_create_document !== false
				? area.deskLink("/app/ic-procedure-document/new", __("Add document"), true)
				: ""
		}</div>`;
	},

	meetingHtml(area, st, data) {
		const meeting = data.meeting;
		const resolutions = meeting
			? (meeting.resolutions || [])
					.map((row) =>
						TcKsnkProgram.line(
							area,
							row.content,
							[
								row.responsible,
								row.due_date ? __("due {0}", [area.day(row.due_date)]) : "",
							]
								.filter(Boolean)
								.join(" · "),
							area.dot(
								TcKsnkProgram.activityTone(row.display_status),
								row.status_label || "—"
							)
						)
					)
					.join("")
			: "";
		const open = (data.open_resolutions || [])
			.map((row) =>
				TcKsnkProgram.line(
					area,
					row.content,
					[
						row.meeting,
						row.responsible,
						row.due_date ? __("due {0}", [area.day(row.due_date)]) : "",
					]
						.filter(Boolean)
						.join(" · "),
					row.status_label
						? area.dot(
								TcKsnkProgram.activityTone(row.display_status),
								row.status_label
						  )
						: ""
				)
			)
			.join("");
		return `${TcKsnkProgram.back(area, __("Infection control plan {0}", [data.year]))}
		${TcKsnkProgram.head(
			area,
			__("Committee meetings"),
			meeting
				? __("Latest meeting {0} · {1}", [area.day(meeting.meeting_date), meeting.name])
				: __("No committee meeting recorded yet.")
		)}
		${
			meeting
				? `<h3 class="tck-h">${area.esc(__("Conclusion → follow-up task"))}</h3>${
						resolutions
							? `<div class="tck-tasks">${resolutions}</div>`
							: area.emptyHtml(__("No conclusion recorded in this meeting."))
				  }`
				: ""
		}
		${
			open
				? `<h3 class="tck-h">${area.esc(
						__("Open conclusions from previous meetings")
				  )}</h3><div class="tck-tasks">${open}</div>`
				: ""
		}
		<div class="tck-bottom"><span class="tck-sp"></span>${
			meeting
				? area.deskLink(
						`/app/ic-committee-meeting/${encodeURIComponent(meeting.name)}`,
						__("Open meeting minutes")
				  )
				: ""
		}${
			!area.readOnly() && data.can_record_meeting
				? area.deskLink(
						"/app/ic-committee-meeting/new",
						__("Record meeting minutes"),
						true
				  )
				: ""
		}</div>`;
	},

	summaryHtml(area, st, data) {
		const plan = data.plan;
		if (!plan) {
			st.view = null;
			return this.mainHtml(area, st, data);
		}
		const print = `/printview?doctype=${encodeURIComponent(
			"IC Annual Plan"
		)}&name=${encodeURIComponent(plan.name)}&format=${encodeURIComponent(
			"TC IC Annual Summary"
		)}`;
		const excel = `/app/query-report/${encodeURIComponent(
			"IC Annual Summary"
		)}?plan=${encodeURIComponent(plan.name)}`;
		return `${TcKsnkProgram.back(area, __("Infection control plan {0}", [data.year]))}
		${TcKsnkProgram.head(
			area,
			__("Year-end summary {0}", [data.year]),
			__("Activities, budget and indicators of plan {0} against their targets.", [plan.name])
		)}
		<div class="tck-kpi3">
			${TcKsnkProgram.kpi(
				area,
				`${plan.activities_completed || 0} / ${plan.activities_total || 0}`,
				__("activities completed")
			)}
			${TcKsnkProgram.kpi(area, `${TcKsnkProgram.vnd(plan.total_budget_vnd)} VND`, __("planned budget"))}
			${TcKsnkProgram.kpi(
				area,
				`${
					(plan.indicators || []).filter((row) => row.latest_status === "Met").length
				} / ${(plan.indicators || []).length}`,
				__("indicators meeting the target")
			)}
		</div>
		<div class="tck-bottom"><span class="tck-sp"></span>${area.deskLink(
			excel,
			__("Summary (Excel)")
		)}${area.deskLink(print, __("Print year-end summary"), true)}</div>`;
	},

	async act(area, action, el, st) {
		if (action === "more") {
			st.more = !st.more;
			return;
		}
		if (action === "year") {
			st.year = Number(el.dataset.value);
			st.view = null;
			return this.load(area, st);
		}
		if (action === "view") {
			st.notice = null;
			st.view = el.dataset.view;
			area.animate = true;
			return area.refresh();
		}
		if (action === "back") {
			st.notice = null;
			st.view = null;
			st.selected = null;
			area.animate = true;
			return area.refresh();
		}
		if (action === "activity") {
			const plan = st.data && st.data.plan;
			const row =
				plan && (plan.activities || []).find((item) => item.name === el.dataset.row);
			if (!row) return;
			st.notice = null;
			st.view = "activity";
			st.selected = row.name;
			st.form = st.form || {};
			st.form["act:status"] = TCK_PLAN_PROGRESS.includes(row.status)
				? row.status
				: "Planned";
			st.form["act:evidence"] = row.evidence || "";
			area.animate = true;
			return area.refresh();
		}
		if (action === "save-activity") return this.saveActivity(area, st);
		if (action === "approve") return this.approve(area, st);
		if (action === "amend") return this.amend(area, st);
	},

	async saveActivity(area, st) {
		const plan = st.data && st.data.plan;
		const form = st.form || {};
		if (!plan || !st.selected) return;
		if (!form["act:status"]) {
			st.notice = {
				title: __("Status required"),
				reason: __("No progress status was chosen."),
				action: __("Choose Planned, In Progress or Completed, then save."),
			};
			return area.refresh();
		}
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.desk(
			TCK_PLAN.activity,
			{
				plan: plan.name,
				row: st.selected,
				status: form["act:status"],
				evidence: String(form["act:evidence"] || "").trim(),
			},
			true
		);
		if (!outcome.ok) {
			TcKsnkProgram.failed(st, outcome);
			return area.refresh();
		}
		st.busy = false;
		st.view = null;
		st.selected = null;
		await this.load(area, st);
		st.notice = { tone: "pass", title: __("Progress saved") };
		area.refresh();
		area.reloadCounts();
	},

	async approve(area, st) {
		const plan = st.data && st.data.plan;
		if (!plan) return;
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.desk(TCK_PLAN.approve, { name: plan.name }, true);
		if (!outcome.ok) {
			TcKsnkProgram.failed(st, outcome);
			return area.refresh();
		}
		st.busy = false;
		if (outcome.data.status) {
			st.data = outcome.data.status;
			st.year = st.data.year;
		} else await this.load(area, st);
		st.notice = { tone: "pass", title: __("Plan {0} approved", [plan.name]) };
		area.refresh();
		area.reloadCounts();
	},

	async amend(area, st) {
		const plan = st.data && st.data.plan;
		if (!plan) return;
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.desk(TCK_PLAN.amend, { name: plan.name }, true);
		if (!outcome.ok) {
			TcKsnkProgram.failed(st, outcome);
			return area.refresh();
		}
		st.busy = false;
		const href = `/app/ic-annual-plan/${encodeURIComponent(outcome.data.name)}`;
		await this.load(area, st);
		st.notice = {
			tone: "pass",
			title: __("Amendment {0} created; edit it on the form, then send it for approval", [
				outcome.data.name,
			]),
		};
		area.openDesk(href);
	},
};

// ================= 3. Đào tạo (SCR-49; FR-M11-09..13; A-135, A-149) =================
window.TcKsnkPanels["dao-tao"] = {
	async load(area, st, keepNotice) {
		const turn = (st.turn = (st.turn || 0) + 1);
		st.state = "loading";
		if (!keepNotice) st.notice = null;
		area.refresh();
		const args = {};
		if (st.year) args.year = st.year;
		const department = (st.form || {}).department;
		const [training, improvement] = await Promise.all([
			area.desk(TCK_TRAINING.status, department ? { ...args, department } : args),
			area.desk(TCK_TRAINING.improvement, args),
		]);
		if (turn !== st.turn) return;
		if (!training.ok) {
			st.state = "error";
			st.error = training.error;
			return area.refresh();
		}
		st.state = "ready";
		st.data = training.data;
		st.year = training.data.year;
		st.improvement = improvement.ok ? improvement.data : null;
		area.refresh();
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		if (st.view === "core") return this.coreHtml(area, st, st.data);
		if (st.view === "trainees") return this.traineesHtml(area, st, st.data);
		if (st.view === "improvement") return this.improvementHtml(area, st, st.improvement);
		return this.mainHtml(area, st, st.data);
	},

	mainHtml(area, st, data) {
		const basic = data.basic || { departments: [], total: {} };
		const total = basic.total || {};
		const core = (data.core && data.core.total) || {};
		const trainees = data.trainees || {};
		const pendingTrainees = (trainees.late || 0) + (trainees.not_trained || 0);
		const target = data.target;
		const hasTarget = target !== null && target !== undefined && target !== "";
		const canRemind = data.can_remind && !area.readOnly();
		const bars = (basic.departments || [])
			.map((row) => {
				const count = (row.untrained || []).length;
				let note;
				if (canRemind && count)
					note = `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="remind" data-dept="${area.esc(
						row.department
					)}"${st.busy ? " disabled" : ""}>${area.esc(
						__("Remind {0} people", [count])
					)}</button>`;
				else if (count)
					note = area.dot(
						row.status === "below" ? "warn" : "neutral",
						__("{0} not trained", [count])
					);
				else
					note = area.dot(
						row.status === "below" ? "warn" : "pass",
						row.status_label || __("All trained")
					);
				return TcKsnkProgram.bar(
					area,
					row.department_name || row.department,
					row.rate,
					row.rate_label || TcFlowKsnk.percent(row.rate),
					note,
					hasTarget ? target : null,
					row.status === "below"
				);
			})
			.join("");
		const untagged = basic.untagged_events
			? area.msgHtml({
					tone: "warn",
					title: __("{0} training events have no IC category and are not counted.", [
						basic.untagged_events,
					]),
					reason: __("Set the IC training category on the training program."),
			  })
			: "";
		// khoa để lọc: đúng các khoa trên biểu đồ (lần tải không lọc), thêm khoa của trang nếu chưa có
		if (!(st.form || {}).department && (basic.departments || []).length)
			st.departments = basic.departments.map((row) => [
				row.department,
				row.department_name || row.department,
			]);
		const options = (st.departments || []).slice();
		area.departments().forEach((row) => {
			if (!options.some(([name]) => name === row.name))
				options.push([row.name, row.label || row.name]);
		});
		const filter = `<details class="tck-more"${
			st.more ? " open" : ""
		}><summary data-k="more">${area.esc(
			__("Filter by department")
		)}</summary><div class="tlw-row">${area.field(
			__("Department"),
			area.select("department", options, (st.form || {}).department, __("All departments"))
		)}</div></details>`;
		const imp = st.improvement && st.improvement.improvement;
		const corePending = ((data.core && data.core.people) || []).filter(
			(row) => !row.passed
		).length;
		return `${TcKsnkProgram.head(
			area,
			__("IC training {0}", [data.year]),
			hasTarget
				? __(
						"Share of staff trained by department · the vertical mark is the target {0} %",
						[TcFlowKsnk.number(target)]
				  )
				: __("Share of staff trained by department"),
			TcKsnkProgram.yearChips(area, data.year)
		)}
		${area.msgHtml(st.notice)}
		<div class="tck-kpi3">
			${TcKsnkProgram.kpi(
				area,
				total.rate_label || TcFlowKsnk.percent(total.rate),
				__("staff trained in basic infection control ({0}/{1})", [
					total.trained || 0,
					total.employees || 0,
				])
			)}
			${TcKsnkProgram.kpi(
				area,
				core.rate_label || "—",
				__("full-time staff, committee and network trained ({0}/{1})", [
					core.passed || 0,
					core.people || 0,
				])
			)}
			${TcKsnkProgram.kpi(area, pendingTrainees, __("trainees not trained before the start date"))}
		</div>
		${untagged}
		<h3 class="tck-h">${area.esc(__("Training rate by department"))}</h3>
		${filter}
		${
			bars
				? `<div class="tck-bars">${bars}</div>`
				: area.emptyHtml(__("No department has staff in service."))
		}
		<p class="tlw-hint">${area.esc(
			__(
				"Numerator: staff with a passed training result of a basic infection control program in the year; denominator: active employees of the department."
			)
		)}</p>
		<div class="tck-bottom"><button type="button" class="tck-link" data-k="view" data-view="core">${area.esc(
			__("Core staff not yet trained ({0})", [corePending])
		)} ›</button><button type="button" class="tck-link" data-k="view" data-view="trainees">${area.esc(
			__("Student interns ({0} not trained before start)", [pendingTrainees])
		)} ›</button>${
			st.improvement
				? `<button type="button" class="tck-link" data-k="view" data-view="improvement">${area.esc(
						__("Quality improvement ({0} projects)", [(imp && imp.total) || 0])
				  )} ›</button>`
				: ""
		}</div>
		<div class="tck-bottom"><span class="tck-sp"></span>${area.deskLink(
			`/app/query-report/${encodeURIComponent(
				"IC Training by Department"
			)}?year=${encodeURIComponent(data.year)}`,
			__("Export training report (Excel)")
		)}${area.deskLink("/app/training-event", __("Open training schedule (HRMS)"))}</div>`;
	},

	coreHtml(area, st, data) {
		const pending = ((data.core && data.core.people) || []).filter((row) => !row.passed);
		const rows = pending
			.map((row) =>
				TcKsnkProgram.line(
					area,
					row.employee_name || row.employee,
					[
						row.department_name,
						(row.group_labels || row.groups || [])
							.map((group) => __(group))
							.join(", "),
						row.basis,
					]
						.filter(Boolean)
						.join(" · "),
					area.dot("fail", __("Not trained as required"))
				)
			)
			.join("");
		return `${TcKsnkProgram.back(area, __("IC training {0}", [data.year]))}
		${TcKsnkProgram.head(
			area,
			__("Full-time staff, committee and network not yet trained"),
			__(
				"Passed: a class of their group's category in the year, or a valid certificate of an accepted IC type."
			)
		)}
		${
			rows
				? `<div class="tck-tasks">${rows}</div>`
				: area.emptyHtml(
						__("All full-time staff, committee and network members are trained.")
				  )
		}
		<div class="tck-bottom"><span class="tck-sp"></span>${area.deskLink(
			"/app/ic-program-settings",
			__("Accepted certificate types")
		)}${area.deskLink("/app/training-event", __("Open training schedule (HRMS)"))}</div>`;
	},

	traineesHtml(area, st, data) {
		const trainees = data.trainees || {};
		const list = trainees.rows || [];
		const late = list
			.filter((row) => row.status === "Trained After Start")
			.map((row) => row.name);
		const rows = list
			.map((row) =>
				TcKsnkProgram.linkLine(
					area,
					`/app/trainee-induction/${encodeURIComponent(row.name)}`,
					`${row.school || "—"} · ${row.department_name || row.department || "—"}`,
					[
						row.name,
						row.period_from ? __("starts {0}", [area.day(row.period_from)]) : "",
						row.trained_on
							? __("IC training {0}", [area.day(row.trained_on)])
							: __("no IC training yet"),
					]
						.filter(Boolean)
						.join(" · "),
					area.dot(
						row.status === "Valid" ? "pass" : "fail",
						row.status_label || __(row.status || "")
					)
				)
			)
			.join("");
		const warning = late.length
			? area.msgHtml({
					tone: "warn",
					title: __("{0} trainees were trained after the internship start date", [
						late.length,
					]),
					reason: late.join(", "),
					action: __("Move the training date or the start date."),
			  })
			: "";
		return `${TcKsnkProgram.back(area, __("IC training {0}", [data.year]))}
		${TcKsnkProgram.head(
			area,
			__("Student interns"),
			__("{0} late · {1} not trained", [trainees.late || 0, trainees.not_trained || 0])
		)}
		${warning}
		${rows ? `<div class="tck-rows">${rows}</div>` : area.emptyHtml(__("No trainees in this year."))}
		<div class="tck-bottom"><span class="tck-sp"></span>${area.deskLink(
			"/app/trainee-induction",
			__("Open trainee list")
		)}${
			!area.readOnly() && data.can_create_trainee !== false
				? area.deskLink("/app/trainee-induction/new", __("Add trainee"), true)
				: ""
		}</div>`;
	},

	improvementHtml(area, st, imp) {
		if (!imp) {
			st.view = null;
			return this.mainHtml(area, st, st.data);
		}
		const data = imp.improvement || {};
		const tone = (status) => ({ Completed: "pass", Cancelled: "neutral" }[status] || "info");
		const rows = (data.projects || [])
			.map((row) =>
				TcKsnkProgram.linkLine(
					area,
					`/app/ic-improvement-project/${encodeURIComponent(row.name)}`,
					row.title || row.name,
					[
						row.project_type_label,
						row.measure_group_label ||
							(row.measure_group ? __(row.measure_group) : ""),
						row.lead_name,
						row.start_date
							? `${area.day(row.start_date)} – ${area.day(row.end_date) || "…"}`
							: "",
						row.result_summary,
					]
						.filter(Boolean)
						.join(" · "),
					area.dot(tone(row.status), row.status_label || __(row.status || ""))
				)
			)
			.join("");
		const sa = imp.self_assessment || {};
		const score = (row) =>
			!row || row.score_pct === null || row.score_pct === undefined
				? "—"
				: TcFlowKsnk.percent(row.score_pct);
		const selfBlock =
			sa.current || sa.previous
				? `<h3 class="tck-h">${area.esc(
						__("Quality self-assessment {0} vs {1}", [sa.year, sa.previous_year])
				  )}</h3><div class="tck-kpi3">${TcKsnkProgram.kpi(
						area,
						score(sa.previous),
						__("score {0}", [sa.previous_year])
				  )}${TcKsnkProgram.kpi(
						area,
						score(sa.current),
						__("score {0}", [sa.year])
				  )}${TcKsnkProgram.kpi(
						area,
						(sa.items || []).filter((row) => row.changed).length,
						__("items changed")
				  )}</div>`
				: "";
		return `${TcKsnkProgram.back(area, __("IC training {0}", [st.data.year]))}
		${TcKsnkProgram.head(
			area,
			__("Quality improvement and research"),
			__("{0} completed · {1} in progress", [data.completed || 0, data.in_progress || 0])
		)}
		${
			rows
				? `<div class="tck-rows">${rows}</div>`
				: area.emptyHtml(__("No improvement projects in this year."))
		}
		${selfBlock}
		<div class="tck-bottom"><span class="tck-sp"></span>${
			imp.template
				? area.deskLink(
						`/app/audit-session/new?audit_template=${encodeURIComponent(
							imp.template
						)}`,
						__("Open quality self-assessment form")
				  )
				: `<p class="tlw-hint">${area.esc(
						__(
							"No approved self-assessment template yet: approve it on the audit template screen."
						)
				  )}</p>`
		}${
			imp.can_edit && !area.readOnly()
				? area.deskLink(
						"/app/ic-improvement-project/new",
						__("Add improvement project"),
						true
				  )
				: ""
		}</div>`;
	},

	field(area, name, el, st) {
		if (name === "department") {
			st.more = true;
			this.load(area, st);
		}
	},

	async act(area, action, el, st) {
		if (action === "more") {
			st.more = !st.more;
			return;
		}
		if (action === "year") {
			st.year = Number(el.dataset.value);
			st.view = null;
			return this.load(area, st);
		}
		if (action === "view") {
			st.notice = null;
			st.view = el.dataset.view;
			area.animate = true;
			return area.refresh();
		}
		if (action === "back") {
			st.notice = null;
			st.view = null;
			area.animate = true;
			return area.refresh();
		}
		if (action === "remind") return this.remind(area, st, el.dataset.dept);
	},

	async remind(area, st, department) {
		if (!department) return;
		const row = ((st.data.basic || {}).departments || []).find(
			(item) => item.department === department
		);
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.desk(
			TCK_TRAINING.remind,
			{ department, year: st.data.year },
			true
		);
		if (!outcome.ok) {
			TcKsnkProgram.failed(st, outcome);
			return area.refresh();
		}
		st.busy = false;
		const result = outcome.data || {};
		st.notice = {
			tone: result.without_account ? "warn" : "pass",
			title: __("{0}: reminder sent to {1} people", [
				(row && row.department_name) || department,
				result.sent || 0,
			]),
			reason: result.without_account
				? __("{0} people have no user account and were not reminded.", [
						result.without_account,
				  ])
				: "",
		};
		area.refresh();
	},
};

// ================= 4. Thiết lập — Tự đánh giá QĐ 38 (SCR-66; FR-M9-29) =================
window.TcKsnkPanels["tu-danh-gia"] = {
	async load(area, st, keepNotice) {
		const turn = (st.turn = (st.turn || 0) + 1);
		st.state = "loading";
		if (!keepNotice) st.notice = null;
		area.refresh();
		const outcome = await area.desk(TCK_SELF.view, st.year ? { year: st.year } : {});
		if (turn !== st.turn) return;
		if (!outcome.ok) {
			st.state = "error";
			st.error = outcome.error;
			return area.refresh();
		}
		st.state = "ready";
		st.data = outcome.data;
		st.year = outcome.data.year;
		area.refresh();
	},

	// màn chi tiết tiêu chí có lối "‹ Tự đánh giá…" riêng: khung khu không cần thêm "‹ Thiết lập" chồng lên
	hasBack(st) {
		return Boolean(st && st.selected);
	},

	editable(data) {
		return Boolean(data.editable || (data.can_manage && data.name && data.docstatus === 0));
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		if (st.selected) return this.criterionHtml(area, st, st.data);
		return this.mainHtml(area, st, st.data);
	},

	mainHtml(area, st, data) {
		const rows = data.rows || [];
		const editable = this.editable(data);
		const count = (status) => rows.filter((row) => row.status === status).length;
		const waiting = count("Needs confirmation") + count("Not assessed");
		const state =
			data.docstatus === 1
				? area.dot("pass", __("Submitted", null, "IC Self Assessment"))
				: data.name
				? area.dot("neutral", __("Draft"))
				: area.dot("neutral", __("Not prepared"));
		const list = rows
			.map(
				(row) =>
					`<button type="button" class="tck-rowbtn" data-k="crit" data-code="${area.esc(
						row.criterion
					)}"><span class="tck-task-t"><b>${area.esc(
						row.criterion_text || row.criterion
					)}</b><small>${area.esc(
						[
							row.source === "Auto" ? __("automatic") : __("manual"),
							row.source_hint ? __(row.source_hint) : "",
							row.source_ref,
						]
							.filter(Boolean)
							.join(" · ")
					)}</small></span>${area.dot(
						TcKsnkProgram.selfTone(row.status),
						TcKsnkProgram.selfLabel(row.status)
					)}<span aria-hidden="true">›</span></button>`
			)
			.join("");
		const buttons = [];
		if (data.name)
			buttons.push(
				area.deskLink(
					`/printview?doctype=${encodeURIComponent(
						"IC Self Assessment"
					)}&name=${encodeURIComponent(data.name)}&format=${encodeURIComponent(
						"TC IC Self Assessment"
					)}`,
					__("Print")
				)
			);
		if (editable)
			buttons.push(
				`<button type="button" class="tcf-btn tcf-btn-secondary" data-k="prepare"${
					st.busy ? " disabled" : ""
				}>${area.esc(__("Refresh automatic rows"))}</button>`
			);
		if (data.can_manage && !data.name)
			buttons.push(
				`<button type="button" class="tcf-btn" data-k="prepare"${
					st.busy ? " disabled" : ""
				}>${area.esc(__("Prepare self-assessment"))}</button>`
			);
		if (editable && !st.confirm)
			buttons.push(
				`<button type="button" class="tcf-btn" data-k="submit-ask"${
					st.busy ? " disabled" : ""
				}>${area.esc(__("Submit self-assessment"))}</button>`
			);
		const confirm =
			editable && st.confirm
				? `<div class="tck-decide"><div class="tck-task-t"><b>${area.esc(
						__("Submit the self-assessment {0}?", [data.year])
				  )}</b><small>${area.esc(
						waiting
							? __(
									"{0} criteria are not assessed or need confirmation by the head of infection control. A submitted self-assessment is locked.",
									[waiting]
							  )
							: __("A submitted self-assessment is locked.")
				  )}</small></div><button type="button" class="tcf-btn tcf-btn-secondary" data-k="submit-back">${area.esc(
						__("Back")
				  )}</button><button type="button" class="tcf-btn" data-k="submit"${
						st.busy ? " disabled" : ""
				  }>${area.esc(__("Confirm"))}</button></div>`
				: "";
		return `${TcKsnkProgram.head(
			area,
			__("Self-assessment Decision 38/QD-BYT — {0}", [data.year]),
			__("2025–2030 criteria: automatic rows read the data, manual rows are assessed here."),
			`<div class="tck-chips">${state}</div>${TcKsnkProgram.yearChips(area, data.year)}`
		)}
		${area.msgHtml(st.notice)}
		<div class="tck-kpi3">
			${TcKsnkProgram.kpi(area, count("Met"), __("criteria met"))}
			${TcKsnkProgram.kpi(area, count("Not met"), __("criteria not met"))}
			${TcKsnkProgram.kpi(area, waiting, __("not assessed or waiting for confirmation"))}
		</div>
		${confirm}
		${
			list
				? `<div class="tck-rows">${list}</div>`
				: area.emptyHtml(
						__("The self-assessment of {0} is not prepared yet.", [data.year])
				  )
		}
		<div class="tck-bottom"><p class="tlw-hint">${area.esc(
			data.can_manage
				? __(
						"Only the head of infection control assesses manual criteria and submits the self-assessment."
				  )
				: __(
						"You can view the self-assessment; only the head of infection control changes it."
				  )
		)}</p><span class="tck-sp"></span>${buttons.join("")}</div>`;
	},

	criterionHtml(area, st, data) {
		const row = (data.rows || []).find((item) => item.criterion === st.selected);
		if (!row) {
			st.selected = null;
			return this.mainHtml(area, st, data);
		}
		const editable = this.editable(data);
		const form = st.form || {};
		const facts = [
			[
				__("Data Source"),
				[
					row.source === "Auto" ? __("automatic") : __("manual"),
					row.source_hint ? __(row.source_hint) : "",
				]
					.filter(Boolean)
					.join(" · "),
			],
			[__("Reference", null, "KSNK"), row.source_ref],
			[__("Evidence"), editable ? "" : row.evidence],
			[__("Note", null, "KSNK"), row.note],
		]
			.filter(([, value]) => value)
			.map(([label, value]) => TcKsnkProgram.line(area, value, label))
			.join("");
		const edit = editable
			? `<div class="tck-box"><h3 class="tck-h">${area.esc(__("Assess by hand"))}</h3>
				${area.field(
					__("Status"),
					area.seg(
						"sa:status",
						TCK_SELF_STATUSES.map((value) => [value, TcKsnkProgram.selfLabel(value)]),
						form["sa:status"]
					)
				)}
				${area.field(
					__("Evidence"),
					area.input(
						"sa:evidence",
						form["sa:evidence"],
						`type="text" placeholder="${area.esc(
							__("Document number, minutes, report...")
						)}"`
					),
					true
				)}</div>
				<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="save"${
					st.busy ? " disabled" : ""
				}>${area.esc(st.busy ? __("Saving...", null, "KSNK") : __("Save"))}</button></div>`
			: "";
		return `${TcKsnkProgram.back(
			area,
			__("Self-assessment Decision 38/QD-BYT — {0}", [data.year])
		)}
		${TcKsnkProgram.head(
			area,
			row.criterion_text || row.criterion,
			row.criterion,
			`<div class="tck-chips">${area.dot(
				TcKsnkProgram.selfTone(row.status),
				TcKsnkProgram.selfLabel(row.status)
			)}</div>`
		)}
		${area.msgHtml(st.notice)}
		${facts ? `<div class="tck-tasks">${facts}</div>` : ""}
		${edit}`;
	},

	async act(area, action, el, st) {
		if (action === "year") {
			st.year = Number(el.dataset.value);
			st.selected = null;
			st.confirm = false;
			return this.load(area, st);
		}
		if (action === "crit") {
			const row = ((st.data && st.data.rows) || []).find(
				(item) => item.criterion === el.dataset.code
			);
			if (!row) return;
			st.notice = null;
			st.selected = row.criterion;
			st.form = st.form || {};
			st.form["sa:status"] = row.status || "Not assessed";
			st.form["sa:evidence"] = row.evidence || "";
			area.animate = true;
			return area.refresh();
		}
		if (action === "back") {
			st.notice = null;
			st.selected = null;
			area.animate = true;
			return area.refresh();
		}
		if (action === "submit-ask") {
			st.notice = null;
			st.confirm = true;
			return area.refresh();
		}
		if (action === "submit-back") {
			st.confirm = false;
			return area.refresh();
		}
		if (action === "prepare")
			return this.write(
				area,
				st,
				TCK_SELF.prepare,
				{ year: st.data.year },
				st.data.name ? __("Automatic rows refreshed") : __("Self-assessment prepared")
			);
		if (action === "submit") {
			st.confirm = false;
			return this.write(
				area,
				st,
				TCK_SELF.submit,
				{ year: st.data.year },
				__("Self-assessment submitted")
			);
		}
		if (action === "save") {
			const form = st.form || {};
			if (!form["sa:status"]) {
				st.notice = {
					title: __("Status required"),
					reason: __("No assessment was chosen for this criterion."),
					action: __("Choose an assessment, then save."),
				};
				return area.refresh();
			}
			const done = await this.write(
				area,
				st,
				TCK_SELF.set,
				{
					year: st.data.year,
					criterion: st.selected,
					status: form["sa:status"],
					evidence: String(form["sa:evidence"] || "").trim(),
				},
				__("Criterion saved")
			);
			if (done) {
				st.selected = null;
				area.refresh();
			}
		}
	},

	async write(area, st, method, args, done) {
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.desk(method, args, true);
		if (!outcome.ok) {
			TcKsnkProgram.failed(st, outcome);
			area.refresh();
			return false;
		}
		st.busy = false;
		if (outcome.data && outcome.data.rows) {
			st.data = outcome.data;
			st.year = outcome.data.year || st.year;
		} else await this.load(area, st, true);
		st.notice = { tone: "pass", title: done };
		area.refresh();
		area.reloadCounts();
		return true;
	},
};

// ================= 5. Thiết lập — Gói hồ sơ cho đoàn kiểm tra (SCR-66; FR-M9-30; chỉ R01) =================
window.TcKsnkPanels["ho-so"] = {
	async load(area, st, keepNotice) {
		const turn = (st.turn = (st.turn || 0) + 1);
		st.state = st.dossiers ? "ready" : "loading";
		if (!keepNotice) st.notice = null;
		area.refresh();
		const [sections, list] = await Promise.all([
			st.sections ? Promise.resolve(null) : area.desk(TCK_DOSSIER.sections, {}),
			area.desk(TCK_DOSSIER.list, {}),
		]);
		if (turn !== st.turn) return;
		if (sections && !sections.ok) {
			st.state = "error";
			st.error = sections.error;
			return area.refresh();
		}
		if (!list.ok) {
			st.state = "error";
			st.error = list.error;
			return area.refresh();
		}
		if (sections) {
			st.sections = sections.data.sections || [];
			st.chosen = st.sections.map((row) => row.key);
		}
		st.dossiers = list.data.dossiers || [];
		st.form = st.form || {};
		const now = new Date();
		const month = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
		if (!st.form.from) st.form.from = `${now.getFullYear()}-01`;
		if (!st.form.to) st.form.to = month;
		st.state = "ready";
		area.refresh();
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error);
		if (st.state !== "ready") return area.loadingHtml();
		const form = st.form || {};
		const chosen = new Set(st.chosen || []);
		const chips = (st.sections || [])
			.map(
				(row) =>
					`<button type="button" class="tck-chip" data-k="section" data-key="${area.esc(
						row.key
					)}" aria-pressed="${String(chosen.has(row.key))}">${area.esc(row.label)}${
						row.in_pdf ? "" : ` (${area.esc(__("Excel only"))})`
					}</button>`
			)
			.join("");
		const running = (st.dossiers || []).some((row) =>
			["Queued", "Running"].includes(row.status)
		);
		const rows = (st.dossiers || [])
			.map((row) => {
				const status = `${area.dot(
					TcKsnkProgram.dossierTone(row.status),
					__(row.status || "")
				)}${row.provisional ? ` ${area.dot("warn", __("Provisional"))}` : ""}`;
				const small = [
					TcKsnkProgram.monthRange(row.months),
					row.generated_at ? frappe.datetime.str_to_user(row.generated_at) : "",
					row.sha256 ? `SHA-256 ${row.sha256.slice(0, 12)}…` : "",
					row.status === "Failed" && row.error ? row.error : "",
				]
					.filter(Boolean)
					.join(" · ");
				const file = row.file
					? `<a class="tcf-btn tcf-btn-secondary" href="${area.esc(
							row.file
					  )}" target="_blank" rel="noopener">${area.esc(__("Download ZIP"))} ↗</a>`
					: "";
				return `<div class="tck-task"><div class="tck-task-t"><b class="tcf-mono">${area.esc(
					row.name
				)}</b><small>${area.esc(small)}</small></div>${status}${file}</div>`;
			})
			.join("");
		return `${TcKsnkProgram.head(
			area,
			__("Infection control dossier for an inspection team"),
			__(
				"PDF + Excel of the chosen months with SHA-256 checksums. Patient codes are masked; exposures are aggregated only. A month that is not locked yet makes the dossier Provisional."
			)
		)}
		${area.msgHtml(st.notice)}
		<div class="tck-box"><div class="tlw-row">
			${area.field(__("From month"), area.input("from", form.from, 'type="month"'))}
			${area.field(__("To month"), area.input("to", form.to, 'type="month"'))}
		</div>
		<div class="tlw-field"><span>${area.esc(
			__("Sections ({0} of {1} chosen)", [chosen.size, (st.sections || []).length])
		)}</span><div class="tck-chips">${chips}</div></div></div>
		<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="export"${
			st.busy ? " disabled" : ""
		}>${area.esc(st.busy ? __("Creating...") : __("Create dossier"))}</button></div>
		<div class="tck-headrow"><h3 class="tck-h">${area.esc(
			__("Latest dossiers")
		)}</h3><button type="button" class="tcf-btn tcf-btn-secondary" data-k="refresh">${area.esc(
			__("Refresh")
		)}</button></div>
		${
			running
				? `<p class="tlw-hint">${area.esc(
						__("A dossier is being prepared; press Refresh to see when it is ready.")
				  )}</p>`
				: ""
		}
		${rows ? `<div class="tck-tasks">${rows}</div>` : area.emptyHtml(__("No dossier exported yet."))}`;
	},

	async act(area, action, el, st) {
		if (action === "refresh") return this.load(area, st);
		if (action === "section") {
			const chosen = new Set(st.chosen || []);
			if (chosen.has(el.dataset.key)) chosen.delete(el.dataset.key);
			else chosen.add(el.dataset.key);
			st.chosen = (st.sections || []).map((row) => row.key).filter((key) => chosen.has(key));
			st.notice = null;
			return area.refresh();
		}
		if (action === "export") return this.export(area, st);
	},

	async export(area, st) {
		const form = st.form || {};
		const from = String(form.from || "");
		const to = String(form.to || "");
		const month = /^\d{4}-\d{2}$/;
		if (!month.test(from) || !month.test(to)) {
			st.notice = {
				title: __("Months required"),
				reason: __("The from month or the to month is empty."),
				action: __("Choose both months, then create the dossier."),
			};
			return area.refresh();
		}
		if (from > to) {
			st.notice = {
				title: __("Month range not valid"),
				reason: __("The from month is after the to month."),
				action: __("Choose a from month before or equal to the to month."),
			};
			return area.refresh();
		}
		if (!(st.chosen || []).length) {
			st.notice = {
				title: __("No section chosen"),
				reason: __("The dossier has no section to export."),
				action: __("Choose at least one section, then create the dossier."),
			};
			return area.refresh();
		}
		st.busy = true;
		st.notice = null;
		area.refresh();
		const outcome = await area.desk(
			TCK_DOSSIER.export,
			{ from_month: from, to_month: to, sections: JSON.stringify(st.chosen) },
			true
		);
		if (!outcome.ok) {
			TcKsnkProgram.failed(st, outcome);
			return area.refresh();
		}
		st.busy = false;
		await this.load(area, st, true);
		st.notice = {
			tone: "pass",
			title: __(
				"Dossier {0} is being prepared; press Refresh to download it when it is completed",
				[outcome.data.name || ""]
			),
		};
		area.refresh();
	},
};

window.TcKsnkProgram = TcKsnkProgram;
