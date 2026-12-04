/* global TcFlow, TcFlowKsnk */
// Khu Giám sát NKBV trên trang home (FEAT-118, A-173; demo v2 docs/design-refs/A-173/demo-ksnk-v2.html).
// Thay SCR-56 (Ca NKBV & kỳ báo cáo), SCR-57 (Giám sát NKVM), SCR-58 (Báo cáo NKBV, cảnh báo cụm ca, điều tra cắt
// ngang) và màn nhập mẫu số ngày. Mỗi màn một việc: ca NKBV xác định theo bước (thông tin → kiểm thời gian → quyết định
// → gắn chủng), ghi kết quả theo dõi NKVM một màn với 3 nút lớn, báo cáo số lớn + thanh theo khoa, nhập file theo bước
// (chọn file → kiểm từng dòng → lưu). Gọi RPC Desk hiện có: tracecore.v1.hai_case.*, ssi.*, hai_prevalence.*,
// outbreak.cluster_alerts / dismiss_alert, exports.*, imports.*, patient_code.reveal. Mã người bệnh luôn che.

const TCK_HAI = {
	screen: "tracecore.v1.hai_case.screen",
	detail: "tracecore.v1.hai_case.detail",
	decide: "tracecore.v1.hai_case.decide",
	isolates: "tracecore.v1.hai_case.isolate_options",
	link: "tracecore.v1.hai_case.link_isolate",
	lock: "tracecore.v1.hai_case.lock_period",
	unlock: "tracecore.v1.hai_case.unlock_period",
	report: "tracecore.v1.hai_case.report",
	reveal: "tracecore.v1.patient_code.reveal",
};
const TCK_SSI = {
	screen: "tracecore.v1.ssi.screen",
	save: "tracecore.v1.ssi.save",
	followup: "tracecore.v1.ssi.record_followup",
	createCase: "tracecore.v1.ssi.create_case",
	close: "tracecore.v1.ssi.close",
	summary: "tracecore.v1.ssi.summary",
};
const TCK_PPS = {
	overview: "tracecore.v1.hai_prevalence.overview",
	candidates: "tracecore.v1.hai_prevalence.candidates",
	record: "tracecore.v1.hai_prevalence.record",
};
const TCK_CLUSTER = {
	alerts: "tracecore.v1.outbreak.cluster_alerts",
	dismiss: "tracecore.v1.outbreak.dismiss_alert",
};
const TCK_EXPORT = {
	kinds: "tracecore.v1.exports.kinds",
	download: "/api/method/tracecore.v1.exports.download",
};
const TCK_IMPORT = {
	profiles: "tracecore.v1.imports.profiles",
	check: "tracecore.v1.imports.check",
	run: "tracecore.v1.imports.run",
	batch: "tracecore.v1.imports.batch",
	template: "/api/method/tracecore.v1.imports.template",
};
const TCK_HAI_CASE = "HAI Case";
const TCK_SSI_DOC = "Surgical Surveillance";
const TCK_SSI_RESULTS = [
	["Negative", "yes", "✓"],
	["SSI suspected", "no", "✕"],
	["Unreachable", "na", "—"],
];
const TCK_SSI_WOUNDS = ["Clean", "Clean-Contaminated", "Contaminated", "Dirty"];
const TCK_HAI_STATUS = { Suspected: "warn", Confirmed: "fail", Excluded: "neutral" };
// ô lý do / ô bắt buộc: gõ vào thì bỏ báo "Cần nhập …" cũ (dismiss:<cảnh báo> theo tiền tố)
const TCK_HAI_REASONS = [
	"reveal_reason",
	"exclude_reason",
	"exception_reason",
	"unlock_reason",
	"dismiss:",
	"pps_code",
	"c_onset",
	"s_patient_code",
];

const TcKsnkHai = {
	text(value) {
		return String(value === null || value === undefined ? "" : value).trim();
	},

	month(value) {
		return value ? TcFlowKsnk.monthLabel(value) : "—";
	},

	// ngày giờ dd/mm/yyyy hh:mm (24 giờ)
	stamp(area, value) {
		if (!value) return "—";
		const time = String(value).slice(11, 16);
		return time ? `${area.day(value)} ${time}` : area.day(value);
	},

	// tỷ suất ‰: mẫu số 0 (null) → "Không tính", không bao giờ 0
	rate(value) {
		if (value === null || value === undefined || value === "") return __("Not calculated");
		return `${TcFlowKsnk.number(value)} ‰`;
	},

	pct(value) {
		if (value === null || value === undefined || value === "") return __("Not calculated");
		return TcFlowKsnk.percent(value);
	},

	statusDot(area, status) {
		return area.dot(TCK_HAI_STATUS[status] || "neutral", __(status || "", null, TCK_HAI_CASE));
	},

	outcomeDot(area, outcome) {
		const value = outcome || "Under Surveillance";
		const tone =
			{ "No SSI": "pass", SSI: "fail", "Lost to Follow-up": "neutral" }[value] || "info";
		return area.dot(tone, __(value, null, TCK_SSI_DOC));
	},

	timingDot(area, timing) {
		const tone = { "On time": "pass", Late: "warn", "Too early": "warn" }[timing] || "neutral";
		return area.dot(tone, __(timing || "Not assessed", null, TCK_SSI_DOC));
	},

	// done: bước cuối đã xong (vd. ca đã quyết định) — bước đó có ✓ dù đang đứng ở đó
	stepsHtml(area, names, current, done = 0) {
		return `<ol class="tck-steps">${names
			.map((name, index) => {
				const number = index + 1;
				const finished = number < current || number <= done;
				const cls = [number === current ? "tck-cur" : "", finished ? "tck-done" : ""]
					.filter(Boolean)
					.join(" ");
				return `<li class="${cls}"><i>${finished ? "✓" : number}</i>${area.esc(
					name
				)}</li>`;
			})
			.join("")}</ol>`;
	},

	// nút mở form / danh sách Desk ngay trong khu: không có href Desk nên mở tab mới hay bấm giữa không sang Desk
	openBtn(area, href, label, primary = false) {
		return `<button type="button" class="tcf-btn${
			primary ? "" : " tcf-btn-secondary"
		}" data-k="hai-open" data-href="${area.esc(href)}">${area.esc(label)}</button>`;
	},

	// true khi đã xử lý nút mở trong khu
	openAct(area, action, el) {
		if (action !== "hai-open") return false;
		area.openDesk(el.dataset.href);
		return true;
	},

	// tải file ngay trên trang (không mở tab mới); lỗi của server hiện thành thông báo của màn
	async download(area, st, url) {
		let response;
		try {
			response = await fetch(url, { credentials: "same-origin" });
		} catch (error) {
			st.notice = {
				title: __("File not downloaded"),
				reason: __("The server could not be reached."),
				action: __("Check the connection and try again."),
			};
			return area.refresh();
		}
		const type = (response.headers.get("content-type") || "").toLowerCase();
		if (!response.ok || type.includes("json") || type.includes("text/html")) {
			const body = await response.json().catch(() => ({}));
			let reason = "";
			try {
				reason =
					JSON.parse(JSON.parse(body._server_messages || "[]")[0] || "{}").message || "";
			} catch (error) {
				reason = "";
			}
			st.notice = {
				title: __("File not downloaded"),
				reason:
					(frappe.utils.html2text ? frappe.utils.html2text(reason) : reason) ||
					__("The server refused the request (HTTP {0}).", [response.status]),
				action: __("Check the choices, then download again."),
			};
			return area.refresh();
		}
		const match = /filename="?([^";]+)"?/i.exec(
			response.headers.get("content-disposition") || ""
		);
		const link = document.createElement("a");
		link.href = URL.createObjectURL(await response.blob());
		link.download = match ? match[1] : "download";
		link.style.display = "none";
		document.body.appendChild(link);
		link.click();
		link.remove();
		setTimeout(() => URL.revokeObjectURL(link.href), 1000);
	},

	// gõ vào ô lý do: bỏ báo "Cần nhập …" cũ ngay (không vẽ lại màn để ô giữ focus)
	typed(area, event) {
		const el = event && event.target;
		const name = el && el.dataset && el.dataset.f;
		if (!name || !TCK_HAI_REASONS.some((key) => name === key || name.startsWith(key))) return;
		const st = area.st();
		if (!st || !st.notice || !st.notice.required) return;
		st.notice = null;
		const body = area.body;
		const box =
			body && body.querySelector && body.querySelector('.tlw-msg[data-tone="error"]');
		if (box) box.remove();
	},

	// gắn một lần cho khu: sự kiện input của các ô lý do
	watch(area) {
		if (area.haiWatch || !area.pane || !area.pane.addEventListener) return;
		area.haiWatch = true;
		area.pane.addEventListener("input", (event) => TcKsnkHai.typed(area, event));
	},

	fact(area, label, valueHtml) {
		return `<div class="tlw-field"><span>${area.esc(label)}</span><b>${valueHtml}</b></div>`;
	},

	mono(area, value) {
		return `<span class="tcf-mono">${area.esc(value || "—")}</span>`;
	},

	// thanh theo giá trị lớn nhất (‰, số ca): thanh rỗng khi không tính
	bar(area, label, width, value, note) {
		return `<div class="tck-bar"><span>${area.esc(
			label
		)}</span><div class="tck-track"><span style="width:${Math.max(
			0,
			Math.min(100, Math.round(Number(width) || 0))
		)}%"></span></div><b>${area.esc(value)}</b>${note || ""}</div>`;
	},

	scale(rows, key) {
		return Math.max(
			0,
			...rows.map((row) =>
				row[key] === null || row[key] === undefined ? 0 : Number(row[key]) || 0
			)
		);
	},

	hint(area, text) {
		return `<span class="tlw-hint">${area.esc(text)}</span>`;
	},

	departments(area) {
		return area.departments().map((row) => [row.name, row.label || row.name]);
	},

	departmentLabel(area, name) {
		const row = area.departments().find((item) => item.name === name);
		return row ? row.label || row.name : name || "";
	},

	required(title, reason, action) {
		return { title, reason, action, required: true };
	},

	// ngày hôm nay yyyy-mm-dd (giới hạn ô ngày)
	today() {
		return frappe.datetime.get_today();
	},

	// ---- xem mã người bệnh đầy đủ (R01/R11): lý do bắt buộc nhập tại chỗ, kết quả hiện tại chỗ, không lưu ----
	revealHtml(area, st, name) {
		const shown = st.revealed && st.revealed.name === name ? st.revealed.code : null;
		if (shown)
			return `<p class="tlw-hint">${area.esc(
				__("Full patient code")
			)}: <b class="tcf-mono">${area.esc(shown)}</b> · ${area.esc(
				__("Shown only on this screen; the view is recorded in the audit log.")
			)}</p>`;
		if (!st.revealAsk)
			return `<button type="button" class="tck-link" data-k="reveal-ask">${area.esc(
				__("View full patient code")
			)}</button>`;
		// form một ô chữ: Enter trong ô lý do gửi form (submit → data-k="reveal"); các nút là type="button" để bấm
		// không chạy hai lần
		return `<form class="tck-decide" data-k="reveal" autocomplete="off"><div class="tck-task-t"><b>${area.esc(
			__("Why do you need the full patient code?")
		)}</b><small>${area.esc(
			__(
				"Only the head of infection control and the infection control supervisors; the reason is recorded in the audit log."
			)
		)}</small><div class="tlw-row">${area.input(
			"reveal_reason",
			(st.form || {}).reveal_reason,
			`type="text" data-autofocus placeholder="${area.esc(__("Reason (required)"))}"`
		)}</div></div><button type="button" class="tcf-btn tcf-btn-secondary" data-k="reveal-back">${area.esc(
			__("Back")
		)}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="reveal">${area.esc(
			__("Show the code")
		)}</button></form>`;
	},

	async reveal(area, st, doctype, name) {
		const reason = TcKsnkHai.text((st.form || {}).reveal_reason);
		if (!reason) {
			st.notice = TcKsnkHai.required(
				__("Reason required"),
				__("No reason was given for viewing the full patient code."),
				__("Enter why you need the full code, then choose Show the code.")
			);
			return area.refresh();
		}
		const outcome = await area.desk(TCK_HAI.reveal, { doctype, name, reason }, true);
		if (!outcome.ok) {
			st.notice = outcome.error;
			return area.refresh();
		}
		st.revealAsk = false;
		st.revealed = { name, code: outcome.data.patient_code || "—" };
		st.form.reveal_reason = "";
		area.refresh();
	},

	revealAct(area, action, st, doctype, name) {
		st.form = st.form || {};
		if (action === "reveal-ask") {
			st.revealAsk = true;
			area.refresh();
			return true;
		}
		if (action === "reveal-back") {
			st.revealAsk = false;
			area.refresh();
			return true;
		}
		if (action === "reveal") {
			TcKsnkHai.reveal(area, st, doctype, name);
			return true;
		}
		return false;
	},

	forget(st) {
		st.revealAsk = false;
		st.revealed = null;
	},
};

// ================= Nhập file theo bước (mẫu số ngày, danh sách mổ): chọn file → kiểm từng dòng → lưu =================
const TcKsnkHaiImport = {
	async profiles(area, st, kind) {
		if (st.profilesKind === kind) return;
		st.profilesKind = kind;
		const outcome = await area.desk(TCK_IMPORT.profiles, { kind });
		st.profiles = outcome.ok ? outcome.data.profiles || [] : [];
		st.profilesLoaded = outcome.ok ? kind : null; // chỉ kết luận "chưa có hồ sơ" khi đã tải được danh sách
		area.refresh();
	},

	// A-176 b: chưa có hồ sơ ánh xạ cột cho loại này → dòng hướng dẫn + nút tạo hồ sơ bằng form riêng trong khu
	noProfileHtml(area, st, kind) {
		if (st.profilesLoaded !== kind || (st.profiles || []).length || area.readOnly()) return "";
		return `<p class="tlw-hint">${area.esc(
			__(
				"No column mapping profile for this file type yet. Create one that maps the columns of the HIS file to the import fields, then choose it here."
			)
		)}</p><div class="tlw-actions">${area.deskLink(
			`/app/import-mapping-profile/new?import_kind=${encodeURIComponent(kind)}`,
			__("Create mapping profile")
		)}</div>`;
	},

	profile(st) {
		return (st.form || {}).i_profile || "";
	},

	html(area, st, kind) {
		const imp = st.imp || {};
		const check = imp.check;
		const issues = (check && check.issues) || [];
		const existing = check
			? Array.isArray(check.existing)
				? check.existing.length
				: Number(check.existing) || 0
			: 0;
		const profiles = (st.profiles || []).map((row) => [
			row.name,
			row.file_format ? `${row.name} (${row.file_format})` : row.name,
		]);
		const steps = TcKsnkHai.stepsHtml(
			area,
			[__("Choose file"), __("Check each row"), __("Save")],
			check ? 3 : imp.file_url ? 2 : 1
		);
		const result = check
			? `<div class="tck-kpi3"><div class="tck-kpi"><b>${area.esc(
					check.valid
			  )}</b><span>${area.esc(
					__("valid rows of {0}", [check.total])
			  )}</span></div><div class="tck-kpi"><b>${area.esc(existing)}</b><span>${area.esc(
					check.upsert
						? __("already in the system, will be updated")
						: __("already imported, skipped")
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
								.join("")}</tbody></table>${
								issues.length > 50
									? `<p class="tlw-hint">${area.esc(
											__("Only the first 50 errors are shown.")
									  )}</p>`
									: ""
						  }`
						: ""
			  }`
			: "";
		const batch = st.lastBatch
			? `<div class="tck-decide"><div class="tck-task-t"><b>${area.esc(
					__("Import {0} is still running", [st.lastBatch])
			  )}</b><small>${area.esc(
					__("More than 200 rows are saved in the background.")
			  )}</small></div><button type="button" class="tcf-btn tcf-btn-secondary" data-k="i-batch">${area.esc(
					__("Check again")
			  )}</button></div>`
			: "";
		return `${steps}${batch}
			<div class="tck-box"><div class="tlw-row">${area.field(
				__("Column mapping profile"),
				area.select(
					"i_profile",
					profiles,
					TcKsnkHaiImport.profile(st),
					__("Excel template (no mapping profile)")
				)
			)}${area.field(
			__("File", null, "KSNK"),
			`<input class="tcf-input" type="file" data-k-file="import" accept=".csv,.xlsx">${
				imp.file_name ? `<small class="tcf-mono">${area.esc(imp.file_name)}</small>` : ""
			}`
		)}</div>${TcKsnkHaiImport.noProfileHtml(area, st, kind)}${
			imp.uploading ? `<p class="tlw-hint">${area.esc(__("Uploading the file..."))}</p>` : ""
		}${result}</div>
			<div class="tck-bottom"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="i-template" data-kind="${area.esc(
				kind
			)}">${area.esc(__("Download the template file"))}</button>${
			check
				? `<button type="button" class="tck-link" data-k="i-reset">${area.esc(
						__("Choose another file")
				  )}</button>`
				: ""
		}<span class="tck-sp"></span>${
			check
				? `<button type="button" class="tcf-btn" data-k="i-run"${
						check.valid && !st.busy ? "" : " disabled"
				  }>${area.esc(__("Save {0} valid rows", [check.valid]))}</button>`
				: `<button type="button" class="tcf-btn" data-k="i-check"${
						imp.file_url && !st.busy ? "" : " disabled"
				  }>${area.esc(__("Check the file"))}</button>`
		}</div>`;
	},

	batchNotice(batch) {
		if (batch.status === "Done")
			return {
				tone: "pass",
				title: __("Import {0}: {1} saved, {2} updated, {3} already existed, {4} errors.", [
					batch.name,
					batch.created || 0,
					batch.updated || 0,
					batch.skipped || 0,
					batch.failed || 0,
				]),
			};
		if (batch.status === "Failed")
			return {
				title: __("Import {0} failed", [batch.name]),
				reason: batch.error || __("The server could not save the rows."),
				action: __("Check the file, then import it again."),
			};
		return {
			tone: "warn",
			title: __("Import {0} is running in the background; check again in a moment.", [
				batch.name,
			]),
		};
	},

	// true khi đã xử lý hành động nhập file; done(): sau khi lưu xong (nạp lại màn)
	async act(area, action, el, st, kind, done) {
		if (action === "i-template") {
			await TcKsnkHai.download(
				area,
				st,
				`${TCK_IMPORT.template}?kind=${encodeURIComponent(kind)}`
			);
			return true;
		}
		if (action === "i-reset") {
			st.imp = null;
			area.refresh();
			return true;
		}
		if (action === "i-check") {
			const imp = st.imp || {};
			if (!imp.file_url) return true;
			st.busy = true;
			area.refresh();
			const outcome = await area.desk(
				TCK_IMPORT.check,
				{
					kind,
					file_url: imp.file_url,
					profile: TcKsnkHaiImport.profile(st) || undefined,
				},
				true
			);
			st.busy = false;
			if (!outcome.ok) st.notice = outcome.error;
			else st.imp = { ...imp, check: outcome.data };
			area.refresh();
			return true;
		}
		if (action === "i-run") {
			const imp = st.imp || {};
			if (st.busy || !imp.file_url) return true;
			st.busy = true;
			area.refresh();
			const outcome = await area.send(st, TCK_IMPORT.run, {
				kind,
				file_url: imp.file_url,
				profile: TcKsnkHaiImport.profile(st),
			});
			st.busy = false;
			if (!outcome.ok) {
				st.notice = outcome.error;
				area.refresh();
				return true;
			}
			st.imp = null;
			await TcKsnkHaiImport.batch(area, st, outcome.data.batch, outcome.data.status);
			if (done) await done();
			area.reloadCounts();
			return true;
		}
		if (action === "i-batch") {
			await TcKsnkHaiImport.batch(area, st, st.lastBatch);
			return true;
		}
		return false;
	},

	async batch(area, st, name, status) {
		const outcome = await area.desk(TCK_IMPORT.batch, { name });
		const batch = outcome.ok ? outcome.data : { name, status: status || "Queued" };
		st.lastBatch = batch.status === "Done" || batch.status === "Failed" ? null : name;
		st.notice = TcKsnkHaiImport.batchNotice(batch);
		area.refresh();
	},

	// tải lên riêng tư bằng /api/method/upload_file của phiên Desk (không dùng dialog của Frappe)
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

// ================= 1. Ca NKBV & kỳ báo cáo (SCR-56): danh sách → xác định ca theo bước; khóa / mở khóa kỳ =================
window.TcKsnkPanels["ca-nkbv"] = {
	async load(area, st, keepNotice) {
		TcKsnkHai.watch(area);
		st.state = "loading";
		st.form = st.form || {};
		if (!keepNotice) st.notice = null;
		area.refresh();
		const args = {};
		if (st.period) args.period = st.period;
		if (st.department) args.department = st.department;
		const outcome = await area.desk(TCK_HAI.screen, args);
		if (!outcome.ok) {
			st.state = "error";
			st.error = outcome.error;
			return area.refresh();
		}
		st.state = "ready";
		st.data = outcome.data;
		area.refresh();
	},

	// nạp lại danh sách ngầm (sau quyết định), giữ màn đang mở
	async reloadList(area, st) {
		const args = {};
		if (st.period) args.period = st.period;
		if (st.department) args.department = st.department;
		const outcome = await area.desk(TCK_HAI.screen, args);
		if (outcome.ok) st.data = outcome.data;
		area.refresh();
	},

	canDecide(area, st, d) {
		return Boolean(
			d && d.docstatus === 0 && !d.period_locked && st.data.can_decide && !area.readOnly()
		);
	},

	canLink(area, st, d) {
		return Boolean(
			d && d.docstatus < 2 && !d.period_locked && st.data.can_decide && !area.readOnly()
		);
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error, "retry");
		if (st.state !== "ready") return area.loadingHtml();
		if (st.view === "periods") return this.periodsHtml(area, st);
		if (st.selected) return this.caseHtml(area, st);
		return this.listHtml(area, st);
	},

	// kỳ của danh sách: kỳ đang lọc (kèm trạng thái khóa) hoặc "Tất cả các kỳ" — không ghi kỳ hiện tại khi danh sách
	// có ca mọi kỳ
	periodLine(area, data, st) {
		const month = (st && st.period) || "";
		if (!month) return area.dot("info", __("All periods"));
		const row = (data.periods || []).find((item) => item.month === month);
		const locked = row ? Boolean(Number(row.locked)) : false;
		return area.dot(
			locked ? "pass" : "info",
			locked
				? __("Period {0} · Locked", [TcKsnkHai.month(month)])
				: __("Period {0} · Open", [TcKsnkHai.month(month)])
		);
	},

	// tháng chưa kết thúc (tháng hiện tại hoặc sau): chưa khóa được
	notOver(month) {
		return String(month || "") >= String(TcKsnkHai.today()).slice(0, 7);
	},

	// kỳ đã qua chưa khóa gần nhất (nhắc R01 khóa kỳ)
	unlockedPast(st) {
		const data = st.data || {};
		return (data.periods || []).find(
			(row) =>
				row.month !== data.current_period &&
				!Number(row.locked) &&
				!this.notOver(row.month)
		);
	},

	listHtml(area, st) {
		const data = st.data;
		const rows = data.cases || [];
		const count = (status) => rows.filter((row) => row.status === status).length;
		const filter = st.status || "";
		const shown = filter ? rows.filter((row) => row.status === filter) : rows;
		const chips = [
			["", __("All", null, "KSNK")],
			["Suspected", __("Suspected", null, TCK_HAI_CASE)],
			["Confirmed", __("Confirmed", null, TCK_HAI_CASE)],
			["Excluded", __("Excluded", null, TCK_HAI_CASE)],
		]
			.map(
				([key, label]) =>
					`<button type="button" class="tck-chip" data-k="status" data-value="${area.esc(
						key
					)}" aria-pressed="${String(filter === key)}">${area.esc(label)}</button>`
			)
			.join("");
		const list = shown
			.map(
				(row) =>
					`<button type="button" class="tck-rowbtn" data-k="case" data-name="${area.esc(
						row.name
					)}"><span class="tck-task-t"><b><span class="tcf-mono">${area.esc(
						row.name
					)}</span>${row.def_code ? ` · ${area.esc(row.def_code)}` : ""}</b><small>${[
						TcKsnkHai.mono(area, row.patient_code_masked),
						area.esc(row.department_name || row.department || ""),
						row.onset_date
							? area.esc(__("onset {0}", [area.day(row.onset_date)]))
							: "",
						row.mdro_flags ? area.esc(row.mdro_flags) : "",
					]
						.filter(Boolean)
						.join(" · ")}</small></span>${TcKsnkHai.statusDot(
						area,
						row.status
					)}<span aria-hidden="true">›</span></button>`
			)
			.join("");
		const pending = data.can_lock && !area.readOnly() ? this.unlockedPast(st) : null;
		const periods = (data.periods || []).map((row) => [row.month, TcKsnkHai.month(row.month)]);
		const filtered = Boolean(st.status || st.period || st.department);
		// lọc ra rỗng: nói rõ là do bộ lọc và cho bỏ lọc ngay
		const empty = filtered
			? `<div class="tck-rowbtn"><span class="tck-task-t"><b>${area.esc(
					__("No HAI case matches the filters.")
			  )}</b><small>${area.esc(
					__("Clear the filters to see the cases of every period and department.")
			  )}</small></span><button type="button" class="tcf-btn tcf-btn-secondary" data-k="clear-filters">${area.esc(
					__("Clear filters", null, "KSNK")
			  )}</button></div>`
			: area.emptyHtml(__("No HAI cases yet."));
		return `${area.msgHtml(st.notice)}
		<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			__("HAI cases")
		)}</h2><p class="tck-lead">${this.periodLine(area, data, st)} · ${area.esc(
			__("The patient code is always masked.")
		)}</p></div>${
			data.can_create && !area.readOnly()
				? TcKsnkHai.openBtn(area, "/app/hai-case/new", __("New suspected case"))
				: ""
		}</div>
		<div class="tck-kpi3">
			<div class="tck-kpi"><b>${area.esc(count("Suspected"))}</b><span>${area.esc(
			__("waiting for a decision")
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(count("Confirmed"))}</b><span>${area.esc(
			__("confirmed")
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(count("Excluded"))}</b><span>${area.esc(
			__("excluded")
		)}</span></div>
		</div>
		<div class="tck-chips">${chips}</div>
		<div class="tck-rows">${list || empty}</div>
		<details class="tck-more"${st.more || filtered ? " open" : ""}><summary data-k="more">${area.esc(
			__("Filter: reporting period, department")
		)}</summary><div class="tlw-row">${area.field(
			__("Reporting period"),
			area.select("f_period", periods, st.period, __("All periods"))
		)}${area.field(
			__("Department"),
			area.select(
				"f_department",
				TcKsnkHai.departments(area),
				st.department,
				__("All departments")
			)
		)}</div></details>
		<div class="tck-bottom"><button type="button" class="tck-link" data-k="periods">${area.esc(
			__("Reporting periods")
		)} ›</button><span class="tck-sp"></span>${
			pending
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="lock-ask" data-month="${area.esc(
						pending.month
				  )}">${area.esc(
						__("Lock period {0}", [TcKsnkHai.month(pending.month)])
				  )}</button>`
				: ""
		}</div>`;
	},

	// ---- màn xác định ca theo bước ----
	caseHtml(area, st) {
		const back = `<button type="button" class="tck-link" data-k="back">‹ ${area.esc(
			__("HAI cases")
		)}</button>`;
		if (st.detailState === "error") return back + area.errorHtml(st.detailError, "case-retry");
		if (st.detailState !== "ready" || !st.detail) return back + area.loadingHtml();
		const d = st.detail;
		const step = st.step || 1;
		const head = `<div class="tck-headrow"><div><h2 class="tck-h2"><span class="tcf-mono">${area.esc(
			d.name
		)}</span>${d.def_code ? ` · ${area.esc(d.def_code)}` : ""}</h2><p class="tck-lead">${[
			TcKsnkHai.mono(area, d.patient_code_masked),
			area.esc(d.department_name || d.department || ""),
		]
			.filter(Boolean)
			.join(" · ")} · ${TcKsnkHai.statusDot(area, d.status)}</p></div></div>`;
		const steps = TcKsnkHai.stepsHtml(
			area,
			[__("Case information"), __("Time check"), __("Decision"), __("Link isolate")],
			step,
			// ca đã Xác định / Loại trừ: bước Quyết định xong (✓) dù đang đứng ở bước đó
			d.docstatus !== 0 || d.status !== "Suspected" ? 3 : 0
		);
		const body =
			step === 1
				? this.infoHtml(area, st, d)
				: step === 2
				? this.timeHtml(area, st, d)
				: step === 3
				? this.decideHtml(area, st, d)
				: this.isolateHtml(area, st, d);
		return `${back}${head}${steps}${area.msgHtml(st.notice)}${body}${this.navHtml(
			area,
			st,
			d,
			step
		)}`;
	},

	infoHtml(area, st, d) {
		const ep = d.episode;
		const episode = ep
			? `${area.esc(__(ep.device_type || ""))} · ${area.esc(
					__("inserted {0}", [area.day(ep.inserted_on)])
			  )} · ${area.esc(__("{0} device days", [ep.device_days || 0]))}`
			: "—";
		const isolates = (d.isolates || []).length
			? d.isolates
					.map(
						(row) =>
							`${TcKsnkHai.mono(area, row.isolate)} ${area.esc(row.organism || "")}${
								row.mdro_flags ? ` ${area.dot("fail", row.mdro_flags)}` : ""
							}`
					)
					.join("<br>")
			: "—";
		const sex = d.sex ? __(d.sex, null, TCK_HAI_CASE) : "—";
		return `<div class="tck-box"><div class="tlw-row">
			${TcKsnkHai.fact(area, __("Patient code"), TcKsnkHai.mono(area, d.patient_code_masked))}
			${TcKsnkHai.fact(area, __("Birth year · Sex"), area.esc(`${d.birth_year || "—"} · ${sex}`))}
			${TcKsnkHai.fact(area, __("Department"), area.esc(d.department_name || d.department || "—"))}
		</div><div class="tlw-row">
			${TcKsnkHai.fact(area, __("Admitted at"), area.esc(TcKsnkHai.stamp(area, d.admission_at)))}
			${TcKsnkHai.fact(area, __("Onset date"), area.esc(area.day(d.onset_date) || "—"))}
			${TcKsnkHai.fact(
				area,
				__("Infection site"),
				area.esc(d.infection_site ? __(d.infection_site) : "—")
			)}
		</div><div class="tlw-row">
			${TcKsnkHai.fact(
				area,
				__("Case definition (version used)"),
				TcKsnkHai.mono(area, d.case_definition)
			)}
			${TcKsnkHai.fact(area, __("Device episode"), episode)}
			${TcKsnkHai.fact(area, __("Related isolates"), isolates)}
		</div>${
			d.outcome
				? `<div class="tlw-row">${TcKsnkHai.fact(
						area,
						__("Outcome"),
						area.esc(__(d.outcome, null, TCK_HAI_CASE))
				  )}</div>`
				: ""
		}</div>
		${st.data.can_reveal ? TcKsnkHai.revealHtml(area, st, d.name) : ""}
		<div class="tlw-actions">${
			d.case_definition
				? TcKsnkHai.openBtn(
						area,
						`/app/hai-case-definition/${encodeURIComponent(d.case_definition)}`,
						__("View case definition criteria")
				  )
				: ""
		}${TcKsnkHai.openBtn(
			area,
			`/app/hai-case/${encodeURIComponent(d.name)}`,
			__("Open the case form")
		)}</div>`;
	},

	timeHtml(area, st, d) {
		const thresholds = d.thresholds || {};
		const rules = [];
		if (
			thresholds.min_hours_after_admission !== null &&
			thresholds.min_hours_after_admission !== undefined
		)
			rules.push(
				__("Onset at least {0} hours after admission", [
					thresholds.min_hours_after_admission,
				])
			);
		if (
			thresholds.min_device_days_before_onset !== null &&
			thresholds.min_device_days_before_onset !== undefined
		)
			rules.push(
				__("Device in place at least {0} days before onset", [
					thresholds.min_device_days_before_onset,
				])
			);
		let check;
		if (d.time_check === "Met")
			check = area.msgHtml({
				tone: "pass",
				title: __("Time check by {0}: met.", [d.case_definition]),
			});
		else if (d.time_check === "Not met")
			check = area.msgHtml({
				tone: "warn",
				title: __("Time check by {0}: not met.", [d.case_definition]),
				reason: d.time_check_note,
				action: __("Exclude the case, or enter an exception reason to confirm it."),
			});
		else
			check = area.msgHtml({
				tone: "warn",
				title: __("Time check not applicable"),
				reason: d.time_check_note,
			});
		const facts = `<div class="tck-box"><h3 class="tck-h">${area.esc(
			__("Thresholds of the case definition")
		)}</h3>${
			rules.length
				? rules.map((rule) => `<p>${area.esc(rule)}</p>`).join("")
				: area.emptyHtml(__("This case definition has no time threshold."))
		}<div class="tlw-row">
			${TcKsnkHai.fact(area, __("Admitted at"), area.esc(TcKsnkHai.stamp(area, d.admission_at)))}
			${TcKsnkHai.fact(area, __("Onset date"), area.esc(area.day(d.onset_date) || "—"))}
			${
				d.episode
					? TcKsnkHai.fact(
							area,
							__("Device days of the episode"),
							area.esc(d.episode.device_days || 0)
					  )
					: ""
			}
		</div>${
			d.time_check === "Met" && d.time_check_note
				? `<p class="tlw-hint">${area.esc(d.time_check_note)}</p>`
				: ""
		}${
			d.exception_reason
				? `<p class="tlw-hint">${area.esc(__("Exception reason"))}: ${area.esc(
						d.exception_reason
				  )}</p>`
				: ""
		}</div>`;
		return `${check}${this.lockedHtml(area, d)}${facts}`;
	},

	lockedHtml(area, d) {
		if (!d.period_locked) return "";
		return area.msgHtml({
			tone: "warn",
			title: __("Reporting period {0} is locked", [TcKsnkHai.month(d.reporting_period)]),
			reason: __(
				"The case cannot be changed until the head of infection control unlocks the period."
			),
		});
	},

	decideHtml(area, st, d) {
		const form = st.form || {};
		const outcome = [];
		if (d.status === "Confirmed")
			outcome.push(
				__("Confirmed by {0} on {1}", [
					d.confirmed_by || "—",
					TcKsnkHai.stamp(area, d.confirmed_on),
				])
			);
		if (d.exception_reason) outcome.push(`${__("Exception reason")}: ${d.exception_reason}`);
		if (d.exclusion_reason) outcome.push(`${__("Exclusion reason")}: ${d.exclusion_reason}`);
		const current = `<div class="tck-box"><h3 class="tck-h">${area.esc(
			__("Current status", null, "KSNK")
		)}</h3><p>${TcKsnkHai.statusDot(area, d.status)}</p>${outcome
			.map((line) => `<p class="tlw-hint">${area.esc(line)}</p>`)
			.join("")}</div>`;
		if (!this.canDecide(area, st, d)) {
			const why = d.period_locked
				? __("The reporting period is locked.")
				: d.docstatus !== 0
				? __("The case has already been decided.")
				: __(
						"Only the infection control supervisors and the head of infection control can confirm or exclude a case."
				  );
			return `${current}<p class="tlw-hint">${area.esc(why)}</p>`;
		}
		// form một ô chữ: Enter trong ô lý do = Xác nhận loại trừ
		if (st.deciding === "exclude")
			return `${current}<form class="tck-decide" data-k="exclude" autocomplete="off"><div class="tck-task-t"><b>${area.esc(
				__("Exclude case {0}", [d.name])
			)}</b><small>${area.esc(
				__("The reason is kept with the case and in the audit log.")
			)}</small><div class="tlw-row">${area.input(
				"exclude_reason",
				form.exclude_reason,
				`type="text" data-autofocus placeholder="${area.esc(
					__("Exclusion reason (required)")
				)}"`
			)}</div></div><button type="button" class="tcf-btn tcf-btn-secondary" data-k="decide-back">${area.esc(
				__("Back")
			)}</button><button type="button" class="tcf-btn" data-k="exclude"${
				st.busy ? " disabled" : ""
			}>${area.esc(__("Confirm exclusion"))}</button></form>`;
		const notMet = d.time_check === "Not met";
		// form: Enter trong ô lý do ngoại lệ = Xác định ca (chỉ một ô chữ nên trình duyệt gửi form)
		return `${current}<form class="tck-box" data-k="confirm" autocomplete="off"><h3 class="tck-h">${area.esc(
			__("Your decision")
		)}</h3><p class="tlw-hint">${area.esc(
			__(
				"Read the case definition criteria (button at step 1, Case information), then decide."
			)
		)}</p>${
			notMet
				? area.field(
						__("Exception reason (required: the time check is not met)"),
						area.input(
							"exception_reason",
							form.exception_reason,
							'type="text" data-autofocus'
						),
						true
				  )
				: ""
		}<div class="tlw-actions"><button type="button" class="tcf-btn" data-k="confirm"${
			st.busy ? " disabled" : ""
		}>${area.esc(
			__("Confirm HAI case")
		)}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="exclude-ask">${area.esc(
			__("Exclude…")
		)}</button></div></form>`;
	},

	isolateHtml(area, st, d) {
		const linked = (d.isolates || []).length
			? `<div class="tck-rows">${d.isolates
					.map(
						(row) =>
							`<div class="tck-rowbtn"><span class="tck-task-t"><b>${TcKsnkHai.mono(
								area,
								row.isolate
							)} ${area.esc(row.organism || "")}</b><small>${area.esc(
								__("collected {0}", [area.day(row.collected_on)])
							)}</small></span>${
								row.mdro_flags ? area.dot("fail", row.mdro_flags) : ""
							}</div>`
					)
					.join("")}</div>`
			: area.emptyHtml(__("No isolate linked to this case yet."));
		if (!this.canLink(area, st, d))
			return `<h3 class="tck-h">${area.esc(__("Linked isolates"))}</h3>${linked}`;
		let options;
		if (st.isoState === "error") options = area.errorHtml(st.isoError, "iso-retry");
		else if (st.isoState !== "ready") options = area.loadingHtml();
		else if (!(st.isolates || []).length)
			options = area.emptyHtml(__("No other isolate of this patient was found."));
		else
			options = `<div class="tck-tiles">${st.isolates
				.map(
					(row) =>
						`<button type="button" class="tck-tile" data-k="iso-pick" data-name="${area.esc(
							row.name
						)}" aria-pressed="${String(st.isolate === row.name)}"><b>${
							st.isolate === row.name ? "✓ " : ""
						}<span class="tcf-mono">${area.esc(row.name)}</span> ${area.esc(
							row.organism_name || ""
						)}</b><small>${area.esc(
							[
								row.specimen_type ? __(row.specimen_type) : "",
								__("collected {0}", [area.day(row.collected_on)]),
								row.mdro_flags || "",
							]
								.filter(Boolean)
								.join(" · ")
						)}</small></button>`
				)
				.join("")}</div>`;
		return `<h3 class="tck-h">${area.esc(
			__("Linked isolates")
		)}</h3>${linked}<h3 class="tck-h">${area.esc(
			__("Isolates of the same patient")
		)}</h3>${options}`;
	},

	navHtml(area, st, d, step) {
		const prev =
			step > 1
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="step" data-step="${
						step - 1
				  }">‹ ${area.esc(__("Previous step"))}</button>`
				: "";
		let main = "";
		if (step === 1)
			main = `<button type="button" class="tcf-btn" data-k="step" data-step="2">${area.esc(
				__("Next: time check")
			)} ›</button>`;
		else if (step === 2)
			main = `<button type="button" class="tcf-btn" data-k="step" data-step="3">${area.esc(
				__("Next: decision")
			)} ›</button>`;
		else if (step === 3)
			main = this.canDecide(area, st, d)
				? `<button type="button" class="tck-link" data-k="step" data-step="4">${area.esc(
						__("Link isolate")
				  )} ›</button>`
				: `<button type="button" class="tcf-btn" data-k="step" data-step="4">${area.esc(
						__("Next: link isolate")
				  )} ›</button>`;
		else if (this.canLink(area, st, d) && (st.isolates || []).length)
			main = `<button type="button" class="tcf-btn" data-k="iso-link"${
				st.isolate && !st.busy ? "" : " disabled"
			}>${area.esc(
				st.isolate ? __("Link isolate {0}", [st.isolate]) : __("Choose an isolate")
			)}</button>`;
		return `<div class="tck-bottom">${prev}<span class="tck-sp"></span>${main}</div>`;
	},

	// ---- kỳ báo cáo: khóa (xác nhận 2 bước tại chỗ) / mở khóa (lý do bắt buộc) ----
	periodsHtml(area, st) {
		const data = st.data;
		const can = data.can_lock && !area.readOnly();
		const form = st.form || {};
		const note = (row) => {
			if (Number(row.locked) && row.unlock_count)
				return __("Unlocked {0} time(s) — last reason: {1}", [
					row.unlock_count,
					row.unlock_reason || "—",
				]);
			if (Number(row.locked))
				return row.locked_by_name
					? __("Locked by {0} on {1}", [
							row.locked_by_name,
							TcKsnkHai.stamp(area, row.locked_on),
					  ])
					: __("Indicators saved for the month");
			if (row.missing_wards)
				return __("{0} department(s) without a full census", [row.missing_wards]);
			return __("Census complete");
		};
		const line = (row) => {
			const month = TcKsnkHai.month(row.month);
			const locked = Boolean(Number(row.locked));
			if (can && st.lockAsk === row.month)
				return `<div class="tck-decide"><div class="tck-task-t"><b>${area.esc(
					__("Lock period {0}?", [month])
				)}</b><small>${area.esc(
					__(
						"Census and cases of the month can no longer change; the month's indicators are calculated and saved."
					)
				)}</small>${
					row.missing_wards
						? area.dot(
								"warn",
								__("{0} department(s) without a full census", [row.missing_wards])
						  )
						: ""
				}</div><button type="button" class="tcf-btn tcf-btn-secondary" data-k="period-back">${area.esc(
					__("Back")
				)}</button><button type="button" class="tcf-btn" data-k="lock" data-month="${area.esc(
					row.month
				)}"${st.busy ? " disabled" : ""}>${area.esc(__("Confirm lock"))}</button></div>`;
			// form một ô chữ: Enter trong ô lý do = Xác nhận mở khóa
			if (can && st.unlockAsk === row.month)
				return `<form class="tck-decide" data-k="unlock" data-month="${area.esc(
					row.month
				)}" autocomplete="off"><div class="tck-task-t"><b>${area.esc(
					__("Unlock period {0}", [month])
				)}</b><small>${area.esc(
					__(
						"The reason is recorded in the audit log; locking again recalculates the indicators."
					)
				)}</small><div class="tlw-row">${area.input(
					"unlock_reason",
					form.unlock_reason,
					`type="text" data-autofocus placeholder="${area.esc(__("Reason (required)"))}"`
				)}</div></div><button type="button" class="tcf-btn tcf-btn-secondary" data-k="period-back">${area.esc(
					__("Back")
				)}</button><button type="button" class="tcf-btn" data-k="unlock" data-month="${area.esc(
					row.month
				)}"${st.busy ? " disabled" : ""}>${area.esc(
					__("Confirm unlock")
				)}</button></form>`;
			// tháng chưa kết thúc: chưa khóa được (các khoa còn nhập mẫu số những ngày còn lại)
			const button = !can
				? ""
				: locked
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="unlock-ask" data-month="${area.esc(
						row.month
				  )}">${area.esc(__("Unlock…"))}</button>`
				: this.notOver(row.month)
				? TcKsnkHai.hint(area, __("Can be locked after the month ends"))
				: `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="lock-ask" data-month="${area.esc(
						row.month
				  )}">${area.esc(__("Lock period"))}</button>`;
			return `<div class="tck-rowbtn"><span class="tck-task-t"><b>${area.esc(
				__("Period {0}", [month])
			)}</b><small>${area.esc(note(row))}</small></span>${area.dot(
				locked ? "pass" : "info",
				locked ? __("Locked") : __("Open", null, "IC Reporting Period")
			)}${button}</div>`;
		};
		return `<button type="button" class="tck-link" data-k="back">‹ ${area.esc(
			__("HAI cases")
		)}</button>
		<div><h2 class="tck-h2">${area.esc(__("Reporting periods"))}</h2><p class="tck-lead">${area.esc(
			can
				? __(
						"Lock a month after it ends, when its census and cases are final; only the head of infection control locks and unlocks."
				  )
				: __("Only the head of infection control locks and unlocks reporting periods.")
		)}</p></div>${area.msgHtml(st.notice)}
		<div class="tck-rows">${
			(data.periods || []).map(line).join("") ||
			area.emptyHtml(__("No reporting period yet."))
		}</div>`;
	},

	async open(area, st, name) {
		st.selected = name;
		st.step = 1;
		st.detail = null;
		st.detailState = "loading";
		st.deciding = null;
		st.isolate = null;
		st.isolates = null;
		st.isoState = null;
		st.form = {};
		TcKsnkHai.forget(st);
		area.animate = true;
		area.refresh();
		const outcome = await area.desk(TCK_HAI.detail, { name });
		if (st.selected !== name) return;
		if (!outcome.ok) {
			st.detailState = "error";
			st.detailError = outcome.error;
			return area.refresh();
		}
		st.detail = outcome.data.detail;
		st.detailState = "ready";
		area.refresh();
	},

	async loadIsolates(area, st) {
		const d = st.detail;
		if (!d) return;
		st.isoState = "loading";
		area.refresh();
		const outcome = await area.desk(TCK_HAI.isolates, { name: d.name });
		if (!outcome.ok) {
			st.isoState = "error";
			st.isoError = outcome.error;
		} else {
			st.isoState = "ready";
			st.isolates = outcome.data.isolates || [];
		}
		area.refresh();
	},

	field(area, name, el, st) {
		if (name === "f_period") {
			st.period = el.value || "";
			return this.load(area, st);
		}
		if (name === "f_department") {
			st.department = el.value || "";
			return this.load(area, st);
		}
	},

	async act(area, action, el, st) {
		if (action === "more") {
			st.more = !st.more;
			return;
		}
		if (action === "retry") return this.load(area, st);
		if (TcKsnkHai.openAct(area, action, el)) return;
		st.notice = null;
		st.form = st.form || {};
		const d = st.detail;
		if (d && st.selected && TcKsnkHai.revealAct(area, action, st, TCK_HAI_CASE, d.name))
			return;
		if (action === "clear-filters") {
			st.status = "";
			st.period = "";
			st.department = "";
			return this.load(area, st);
		}
		if (action === "status") {
			st.status = el.dataset.value || "";
			return area.refresh();
		}
		if (action === "case") return this.open(area, st, el.dataset.name);
		if (action === "case-retry") return this.open(area, st, st.selected);
		if (action === "back") {
			st.selected = null;
			st.view = null;
			st.lockAsk = null;
			st.unlockAsk = null;
			TcKsnkHai.forget(st);
			return area.refresh();
		}
		if (action === "periods") {
			st.view = "periods";
			return area.refresh();
		}
		if (action === "step") {
			st.step = Number(el.dataset.step) || 1;
			st.deciding = null;
			area.animate = true;
			if (st.step === 4 && this.canLink(area, st, d) && !st.isoState)
				return this.loadIsolates(area, st);
			return area.refresh();
		}
		if (action === "exclude-ask") {
			st.deciding = "exclude";
			return area.refresh();
		}
		if (action === "decide-back") {
			st.deciding = null;
			return area.refresh();
		}
		if (action === "confirm" || action === "exclude") return this.decide(area, st, action);
		if (action === "iso-retry") return this.loadIsolates(area, st);
		if (action === "iso-pick") {
			st.isolate = st.isolate === el.dataset.name ? null : el.dataset.name;
			return area.refresh();
		}
		if (action === "iso-link") return this.link(area, st);
		if (action === "lock-ask") {
			st.view = "periods";
			st.lockAsk = el.dataset.month;
			st.unlockAsk = null;
			return area.refresh();
		}
		if (action === "unlock-ask") {
			st.unlockAsk = el.dataset.month;
			st.lockAsk = null;
			st.form.unlock_reason = "";
			return area.refresh();
		}
		if (action === "period-back") {
			st.lockAsk = null;
			st.unlockAsk = null;
			return area.refresh();
		}
		if (action === "lock" || action === "unlock")
			return this.period(area, st, action, el.dataset.month);
		area.refresh();
	},

	async decide(area, st, action) {
		const d = st.detail;
		if (!d || st.busy) return;
		const args = { name: d.name };
		if (action === "exclude") {
			const reason = TcKsnkHai.text(st.form.exclude_reason);
			if (!reason) {
				st.notice = TcKsnkHai.required(
					__("Exclusion reason required"),
					__("No reason was given for excluding the case."),
					__("Enter why the case is excluded, then confirm.")
				);
				return area.refresh();
			}
			Object.assign(args, { decision: "Excluded", reason });
		} else {
			const exception = TcKsnkHai.text(st.form.exception_reason);
			if (d.time_check === "Not met" && !exception) {
				st.notice = TcKsnkHai.required(
					__("Exception reason required"),
					__("The time check of the case definition is not met."),
					__("Enter why the case is confirmed anyway, or exclude the case.")
				);
				return area.refresh();
			}
			Object.assign(args, { decision: "Confirmed", exception_reason: exception });
		}
		st.busy = true;
		area.refresh();
		const outcome = await area.desk(TCK_HAI.decide, args, true);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error;
			return area.refresh();
		}
		st.detail = outcome.data.detail || d;
		st.deciding = null;
		st.form.exclude_reason = "";
		st.form.exception_reason = "";
		st.notice = {
			tone: "pass",
			title:
				args.decision === "Excluded"
					? __("Case {0} excluded; the reason is in the audit log", [d.name])
					: __("Case {0} confirmed", [d.name]),
		};
		if (args.decision === "Confirmed" && this.canLink(area, st, st.detail)) {
			st.step = 4;
			area.animate = true;
			this.loadIsolates(area, st);
		}
		this.reloadList(area, st);
		area.reloadCounts();
	},

	async link(area, st) {
		const d = st.detail;
		if (!d || !st.isolate || st.busy) return;
		st.busy = true;
		area.refresh();
		const isolate = st.isolate;
		const outcome = await area.desk(TCK_HAI.link, { name: d.name, isolate }, true);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error;
			return area.refresh();
		}
		st.detail = outcome.data.detail || d;
		st.isolate = null;
		st.notice = {
			tone: "pass",
			title: __("Isolate {0} linked to case {1}", [isolate, d.name]),
		};
		this.loadIsolates(area, st);
		this.reloadList(area, st);
	},

	async period(area, st, action, month) {
		if (st.busy) return;
		const args = { month };
		if (action === "unlock") {
			const reason = TcKsnkHai.text(st.form.unlock_reason);
			if (!reason) {
				st.notice = TcKsnkHai.required(
					__("Reason required"),
					__("No reason was given for unlocking the period."),
					__("Enter why the period is unlocked, then confirm.")
				);
				return area.refresh();
			}
			args.reason = reason;
		}
		st.busy = true;
		area.refresh();
		const outcome = await area.desk(
			action === "lock" ? TCK_HAI.lock : TCK_HAI.unlock,
			args,
			true
		);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error;
			return area.refresh();
		}
		st.lockAsk = null;
		st.unlockAsk = null;
		st.form.unlock_reason = "";
		await this.load(area, st, true);
		st.notice = {
			tone: "pass",
			title:
				action === "lock"
					? __("Period {0} locked; the indicators of the month are saved", [
							TcKsnkHai.month(month),
					  ])
					: __("Period {0} unlocked; the reason is in the audit log", [
							TcKsnkHai.month(month),
					  ]),
		};
		area.refresh();
		area.reloadCounts();
	},
};

// ================= 2. Theo dõi NKVM (SCR-57): ca đến hạn → ghi kết quả một màn; đăng ký ca mổ; nhập danh sách mổ =================
window.TcKsnkPanels["nkvm"] = {
	async load(area, st, keepNotice) {
		TcKsnkHai.watch(area);
		st.state = st.data ? "refresh" : "loading";
		st.form = st.form || {};
		if (!keepNotice) st.notice = null;
		if (!st.data) area.refresh();
		const outcome = await area.desk(TCK_SSI.screen, st.selected ? { name: st.selected } : {});
		if (!outcome.ok) {
			st.state = "error";
			st.error = outcome.error;
			return area.refresh();
		}
		st.state = "ready";
		st.data = outcome.data;
		st.detail = outcome.data.detail || null;
		area.refresh();
	},

	canWrite(area, st) {
		return Boolean(st.data && st.data.can_write && !area.readOnly());
	},

	canCreate(area, st) {
		return Boolean(st.data && st.data.can_create && !area.readOnly());
	},

	html(area, st) {
		// lỗi khi mở một ca mổ (vd. 403): giữ nút quay về danh sách, không kẹt ở màn lỗi
		if (st.state === "error")
			return `${
				st.view ? this.backHtml(area, "back", __("SSI follow-up")) : ""
			}${area.errorHtml(st.error, "retry")}`;
		if (!st.data) return area.loadingHtml();
		if (st.view === "import") return this.importHtml(area, st);
		if (st.view === "form") return this.formHtml(area, st);
		if (st.view && st.state !== "ready") return area.loadingHtml();
		if (st.view === "record") return this.recordHtml(area, st);
		if (st.view === "case") return this.caseHtml(area, st);
		if (st.view === "surgery") return this.surgeryHtml(area, st);
		return this.mainHtml(area, st);
	},

	dueDot(area, due) {
		const today = frappe.datetime.get_today();
		const day = String(due || "").slice(0, 10);
		if (day < today) return area.dot("fail", __("Overdue"));
		if (day === today) return area.dot("warn", __("Due today"));
		return area.dot("neutral", __("Not yet due"));
	},

	mainHtml(area, st) {
		const data = st.data;
		const k = data.kpis || {};
		const due = data.due || [];
		// danh sách "đến hạn" gồm cả quá hạn: đếm riêng hạn hôm nay và quá hạn (server gộp cả hai vào due_today)
		const today = frappe.datetime.get_today();
		const dueToday = due.filter(
			(row) => String(row.due_date || "").slice(0, 10) === today
		).length;
		const overdue = due.filter(
			(row) => String(row.due_date || "").slice(0, 10) < today
		).length;
		const rows = due
			.map(
				(row) =>
					`<button type="button" class="tck-rowbtn" data-k="due" data-name="${area.esc(
						row.name
					)}" data-row="${area.esc(
						row.row
					)}"><span class="tck-task-t"><b><span class="tcf-mono">${area.esc(
						row.name
					)}</span> · ${area.esc(row.group_name || "")}</b><small>${[
						TcKsnkHai.mono(area, row.patient_code_masked),
						area.esc(row.department_name || ""),
						area.esc(__("due {0}", [area.day(row.due_date)])),
						area.esc(__(row.method || "", null, TCK_SSI_DOC)),
						row.is_final ? area.esc(__("last follow-up")) : "",
					]
						.filter(Boolean)
						.join(" · ")}</small></span>${this.dueDot(
						area,
						row.due_date
					)}<span aria-hidden="true">›</span></button>`
			)
			.join("");
		const recent = (data.recent || [])
			.map(
				(row) =>
					`<button type="button" class="tck-rowbtn" data-k="surgery" data-name="${area.esc(
						row.name
					)}"><span class="tck-task-t"><b><span class="tcf-mono">${area.esc(
						row.name
					)}</span> · ${area.esc(row.group_name || "")}</b><small>${[
						TcKsnkHai.mono(area, row.patient_code_masked),
						area.esc(row.department_name || ""),
						area.esc(__("surgery {0}", [area.day(row.surgery_date)])),
						row.nnis_index === null ||
						row.nnis_index === undefined ||
						row.nnis_index === ""
							? ""
							: area.esc(__("NNIS {0}", [row.nnis_index])),
					]
						.filter(Boolean)
						.join(" · ")}</small></span>${TcKsnkHai.timingDot(
						area,
						row.prophylaxis_timing
					)}${TcKsnkHai.outcomeDot(
						area,
						row.outcome
					)}<span aria-hidden="true">›</span></button>`
			)
			.join("");
		const links = [];
		if (this.canCreate(area, st))
			links.push(
				`<button type="button" class="tck-link" data-k="new">${area.esc(
					__("Register a surgery")
				)} ›</button>`,
				`<button type="button" class="tck-link" data-k="import">${area.esc(
					__("Import surgery list (file)")
				)} ›</button>`
			);
		return `${area.msgHtml(st.notice)}
		<div><h2 class="tck-h2">${area.esc(
			__("SSI follow-up after discharge")
		)}</h2><p class="tck-lead">${area.esc(
			__("Tap a surgery that is due to record the result of the follow-up.")
		)}</p></div>
		<div class="tck-kpi3">
			<div class="tck-kpi"><b>${area.esc(dueToday)}</b><span>${area.esc(
			__("follow-ups due today")
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(overdue)}</b><span>${area.esc(
			__("overdue follow-ups")
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(k.under_surveillance || 0)}</b><span>${area.esc(
			__("surgeries under surveillance")
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(TcKsnkHai.pct(k.ssi_rate))}</b><span>${area.esc(
			__("SSI rate, month {0}", [TcKsnkHai.month(k.ssi_month)])
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(TcKsnkHai.pct(k.on_time_rate))}</b><span>${area.esc(
			__("prophylaxis on time")
		)}</span></div>
		</div>
		<h3 class="tck-h">${area.esc(__("Due today and overdue"))}</h3>
		<div class="tck-rows">${rows || area.emptyHtml(__("No follow-up due today."))}</div>
		<details class="tck-more"${st.more ? " open" : ""}><summary data-k="more">${area.esc(
			__("Recent surgeries under surveillance ({0})", [(data.recent || []).length])
		)}</summary><div class="tck-rows">${
			recent || area.emptyHtml(__("No surgery under surveillance yet."))
		}</div></details>
		${links.length ? `<div class="tck-bottom">${links.join("")}</div>` : ""}`;
	},

	backHtml(area, action, label) {
		return `<button type="button" class="tck-link" data-k="${action}">‹ ${area.esc(
			label
		)}</button>`;
	},

	followup(st) {
		return (
			((st.detail && st.detail.followups) || []).find((row) => row.name === st.row) || null
		);
	},

	// ---- ghi kết quả một lần theo dõi: 3 nút lớn + ngày + ghi chú ----
	recordHtml(area, st) {
		const d = st.detail;
		const row = this.followup(st);
		const back = this.backHtml(
			area,
			st.from === "surgery" ? "to-surgery" : "back",
			__("SSI follow-up")
		);
		if (!d || !row) return back + area.emptyHtml(__("This follow-up is no longer open."));
		const form = st.form || {};
		const chosen = form.f_result || "";
		const answers = TCK_SSI_RESULTS.map(
			([value, cls, mark]) =>
				`<button type="button" class="${cls}" data-k="result" data-value="${area.esc(
					value
				)}" aria-pressed="${String(chosen === value)}"${
					this.canWrite(area, st) ? "" : " disabled"
				}><span aria-hidden="true">${mark}</span>${area.esc(
					__(value, null, TCK_SSI_DOC)
				)}</button>`
		).join("");
		// ghi trước hạn (nhất là lần cuối): cảnh báo trước khi lưu, vì người bệnh còn trong cửa sổ theo dõi
		const due = String(row.due_date || "").slice(0, 10);
		const early =
			due && due > TcKsnkHai.today()
				? area.msgHtml({
						tone: "warn",
						title: row.is_final
							? __("The last follow-up is not due until {0}", [area.day(due)])
							: __("This follow-up is not due until {0}", [area.day(due)]),
						reason: __(
							"An infection can still appear before that day; record the result early only if the patient was really reached."
						),
				  })
				: "";
		return `${back}${area.msgHtml(st.notice)}${early}
		<div class="tck-q1"><span class="tck-q1-count">${[
			TcKsnkHai.mono(area, d.name),
			TcKsnkHai.mono(area, d.patient_code_masked),
			area.esc(d.group_name || ""),
			area.esc(__("due {0}", [area.day(row.due_date)])),
			area.esc(__(row.method || "", null, TCK_SSI_DOC)),
			row.is_final ? area.esc(__("last follow-up")) : "",
		]
			.filter(Boolean)
			.join(" · ")}</span>
			<div class="tck-q1-text">${area.esc(__("Result of the follow-up"))}</div>
			<div class="tck-ans">${answers}</div>
			<div class="tlw-row">${area.field(
				__("Done on"),
				area.input(
					"f_done_on",
					form.f_done_on || frappe.datetime.get_today(),
					`type="date" max="${area.esc(TcKsnkHai.today())}"`
				)
			)}${area.field(
			__("Note", null, "KSNK"),
			area.input(
				"f_note",
				form.f_note,
				`type="text" placeholder="${area.esc(__("For example: wound dry, no fever"))}"`
			),
			true
		)}</div>
			${
				chosen === "SSI suspected"
					? `<p class="tlw-hint">${area.esc(
							__("After saving, create the suspected HAI case on the next screen.")
					  )}</p>`
					: ""
			}</div>
		<div class="tck-bottom"><span class="tck-sp"></span>${
			this.canWrite(area, st)
				? `<button type="button" class="tcf-btn" data-k="save-result"${
						chosen && !st.busy ? "" : " disabled"
				  }>${area.esc(chosen ? __("Save result") : __("Choose a result first"))}</button>`
				: ""
		}</div>`;
	},

	// ---- tạo ca NKBV nghi ngờ từ ca mổ (khi có kết quả Nghi ngờ NKVM) ----
	caseHtml(area, st) {
		const d = st.detail;
		const form = st.form || {};
		const back = this.backHtml(area, "to-surgery", __("Surgery"));
		if (!d) return back + area.loadingHtml();
		const definitions = (st.data.definitions || []).map((row) => [
			row.def_code,
			row.title ? `${row.def_code} — ${row.title}` : row.def_code,
		]);
		return `${back}<div><h2 class="tck-h2">${area.esc(
			__("Create suspected HAI case")
		)}</h2><p class="tck-lead">${TcKsnkHai.mono(area, d.name)} · ${TcKsnkHai.mono(
			area,
			d.patient_code_masked
		)} · ${area.esc(d.group_name || "")}</p></div>${area.msgHtml(st.notice)}
		<div class="tck-box"><div class="tlw-row">${area.field(
			__("Case definition"),
			area.select("c_def", definitions, form.c_def, "")
		)}${area.field(
			__("Onset date"),
			area.input(
				"c_onset",
				form.c_onset,
				`type="date" min="${area.esc(
					String(d.surgery_date || "").slice(0, 10)
				)}" max="${area.esc(TcKsnkHai.today())}"`
			)
		)}</div><p class="tlw-hint">${area.esc(
			__(
				"Patient code, birth year, sex and department are copied from the surgery; an infection control supervisor or the head of infection control then confirms the case under HAI cases."
			)
		)}</p></div>
		<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="create-case"${
			st.busy ? " disabled" : ""
		}>${area.esc(__("Create HAI case"))}</button></div>`;
	},

	// ---- một ca mổ: thông tin, lịch theo dõi, ca NKBV, đóng giám sát ----
	surgeryHtml(area, st) {
		const d = st.detail;
		const back = this.backHtml(area, "back", __("SSI follow-up"));
		if (!d) return back + area.emptyHtml(__("This surgery was not found."));
		const data = st.data;
		const rows = d.followups || [];
		const write = this.canWrite(area, st);
		const nnis =
			d.nnis_index === null || d.nnis_index === undefined || d.nnis_index === ""
				? area.esc(d.nnis_note || __("Not calculated"))
				: `${area.esc(d.nnis_index)}${
						d.nnis_note ? ` <small>${area.esc(d.nnis_note)}</small>` : ""
				  }`;
		const minutes =
			d.prophylaxis_minutes_before_incision === null ||
			d.prophylaxis_minutes_before_incision === undefined ||
			d.prophylaxis_minutes_before_incision === ""
				? ""
				: `${area.esc(
						__("{0} min before incision", [d.prophylaxis_minutes_before_incision])
				  )} `;
		const follow = rows
			.map((row) => {
				const head = `<span class="tck-task-t"><b>${area.esc(
					`${area.day(row.due_date)} · ${__(row.method || "", null, TCK_SSI_DOC)}`
				)}${
					row.is_final ? ` · ${area.esc(__("last follow-up"))}` : ""
				}</b><small>${area.esc(
					row.done_on
						? [__("done {0}", [area.day(row.done_on)]), row.note || ""]
								.filter(Boolean)
								.join(" · ")
						: __("not done yet")
				)}</small></span>`;
				if (row.done_on) {
					const tone =
						{ Negative: "pass", "SSI suspected": "fail" }[row.result] || "neutral";
					return `<div class="tck-rowbtn">${head}${area.dot(
						tone,
						__(row.result || "", null, TCK_SSI_DOC)
					)}</div>`;
				}
				return write
					? `<button type="button" class="tck-rowbtn" data-k="record" data-row="${area.esc(
							row.name
					  )}">${head}${this.dueDot(
							area,
							row.due_date
					  )}<span aria-hidden="true">›</span></button>`
					: `<div class="tck-rowbtn">${head}${this.dueDot(area, row.due_date)}</div>`;
			})
			.join("");
		const emptyNote = d.discharge_date
			? __(
					"Discharged after the window end: follow up as an inpatient, then close the surgery."
			  )
			: __("The follow-up schedule is created when the discharge date is entered.");
		const suspected = rows.some((row) => row.result === "SSI suspected");
		const canCase = write && suspected && !d.hai_case && (data.definitions || []).length;
		const canClose =
			write &&
			d.window_over &&
			!rows.length &&
			(d.outcome || "Under Surveillance") === "Under Surveillance";
		const actions = [];
		if (canCase)
			actions.push(
				`<button type="button" class="tcf-btn" data-k="case-new">${area.esc(
					__("Create HAI case")
				)}</button>`
			);
		if (canClose)
			actions.push(
				`<button type="button" class="tcf-btn tcf-btn-secondary" data-k="close" data-outcome="No SSI">${area.esc(
					__("Close: No SSI")
				)}</button>`,
				`<button type="button" class="tcf-btn tcf-btn-secondary" data-k="close" data-outcome="Lost to Follow-up">${area.esc(
					__("Close: Lost to Follow-up")
				)}</button>`
			);
		if (write)
			actions.push(
				`<button type="button" class="tcf-btn tcf-btn-secondary" data-k="edit">${area.esc(
					__("Edit surgery")
				)}</button>`
			);
		actions.push(
			TcKsnkHai.openBtn(
				area,
				`/app/surgical-surveillance/${encodeURIComponent(d.name)}`,
				__("Open the form")
			)
		);
		return `${back}
		<div class="tck-headrow"><div><h2 class="tck-h2"><span class="tcf-mono">${area.esc(
			d.name
		)}</span> · ${area.esc(d.group_name || "")}</h2><p class="tck-lead">${[
			TcKsnkHai.mono(area, d.patient_code_masked),
			area.esc(d.department_name || ""),
			area.esc(__("surgery {0}", [area.day(d.surgery_date)])),
		].join(" · ")} · ${TcKsnkHai.outcomeDot(area, d.outcome)}</p></div></div>
		${area.msgHtml(st.notice)}
		${
			d.period_locked
				? area.msgHtml({
						tone: "warn",
						title: __("The reporting period of this surgery is locked"),
						reason: __("Only the discharge date and the follow-ups can change."),
				  })
				: ""
		}${
			d.data_complete === 0
				? area.msgHtml({
						tone: "warn",
						title: __("NNIS index not calculated"),
						reason: __("ASA score, wound class or duration is missing."),
						action: __("Edit the surgery and complete them."),
				  })
				: ""
		}
		<div class="tck-box"><div class="tlw-row">
			${TcKsnkHai.fact(area, __("NNIS index"), nnis)}
			${TcKsnkHai.fact(
				area,
				__("Surveillance window end"),
				`${area.esc(area.day(d.window_end) || "—")}${
					d.window_days
						? ` <small>${area.esc(__("({0} days)", [d.window_days]))}</small>`
						: ""
				}`
			)}
			${TcKsnkHai.fact(
				area,
				__("Prophylaxis timing"),
				`${minutes}${TcKsnkHai.timingDot(area, d.prophylaxis_timing)}`
			)}
		</div><div class="tlw-row">
			${TcKsnkHai.fact(area, __("ASA score"), area.esc(d.asa_score || "—"))}
			${TcKsnkHai.fact(
				area,
				__("Wound class"),
				area.esc(d.wound_class ? __(d.wound_class, null, TCK_SSI_DOC) : "—")
			)}
			${TcKsnkHai.fact(
				area,
				__("Duration", null, "KSNK"),
				area.esc(d.duration_min ? __("{0} minutes", [d.duration_min]) : "—")
			)}
			${TcKsnkHai.fact(area, __("Discharge date"), area.esc(area.day(d.discharge_date) || "—"))}
		</div></div>
		${data.can_reveal ? TcKsnkHai.revealHtml(area, st, d.name) : ""}
		<h3 class="tck-h">${area.esc(__("Follow-up after discharge"))}</h3>
		<div class="tck-rows">${follow || area.emptyHtml(emptyNote)}</div>
		${
			d.hai_case
				? `<div class="tck-rowbtn"><span class="tck-task-t"><b>${area.esc(
						__("HAI case")
				  )} ${TcKsnkHai.mono(area, d.hai_case)}</b><small>${area.esc(
						__("Created from this surgery")
				  )}</small></span>${
						d.case_status ? TcKsnkHai.statusDot(area, d.case_status.status) : ""
				  }${TcKsnkHai.openBtn(
						area,
						`/app/hai-case/${encodeURIComponent(d.hai_case)}`,
						__("Open")
				  )}</div>`
				: ""
		}
		<div class="tck-bottom"><span class="tck-sp"></span>${actions.join("")}</div>`;
	},

	// ---- đăng ký / sửa ca mổ giám sát ----
	formValues(d) {
		if (!d) return { s_prophylaxis_given: true };
		const out = {};
		[
			"birth_year",
			"sex",
			"department",
			"procedure_group",
			"surgery_date",
			"wound_class",
			"duration_min",
			"prophylaxis_agent",
			"prophylaxis_minutes_before_incision",
			"discharge_date",
		].forEach((key) => {
			out[`s_${key}`] =
				d[key] === null || d[key] === undefined
					? ""
					: String(d[key]).slice(0, key.endsWith("date") ? 10 : undefined);
		});
		out.s_asa_score = d.asa_score ? String(d.asa_score) : "";
		out.s_has_implant = Boolean(Number(d.has_implant));
		out.s_prophylaxis_given = Boolean(Number(d.prophylaxis_given));
		out.s_patient_code = "";
		return out;
	},

	formHtml(area, st) {
		const data = st.data;
		const form = st.form || {};
		const d = st.editing ? st.detail : null;
		const back = this.backHtml(
			area,
			d ? "to-surgery" : "back",
			d ? __("Surgery") : __("SSI follow-up")
		);
		const groups = (data.groups || []).map((row) => [row.name, row.group_name || row.name]);
		const check = (name, label) =>
			`<label class="tlw-check"><input type="checkbox" data-f="${name}"${
				form[name] ? " checked" : ""
			}> ${area.esc(label)}</label>`;
		const code = area.input(
			"s_patient_code",
			form.s_patient_code,
			// mã người bệnh là trường Password: ô che như form Ca NKBV (NFR-PRIV-01)
			`type="password" autocomplete="new-password" placeholder="${area.esc(
				d ? d.patient_code_masked || "" : __("Patient code (no name)")
			)}"`,
			"tcf-mono"
		);
		const threshold =
			data.threshold === null || data.threshold === undefined
				? __("No on-time threshold set")
				: __("On time: 0 to {0} min before incision", [data.threshold]);
		return `${back}<div><h2 class="tck-h2">${area.esc(
			d ? __("Edit surgery {0}", [d.name]) : __("Register a surgery under surveillance")
		)}</h2><p class="tck-lead">${area.esc(
			__("NNIS index, surveillance window and prophylaxis timing are calculated when saved.")
		)}</p></div>${area.msgHtml(st.notice)}
		<div class="tck-box"><h3 class="tck-h">${area.esc(
			__("Patient", null, "KSNK")
		)}</h3><div class="tlw-row">${area.field(
			d ? __("New patient code (leave empty to keep)") : __("Patient code (required)"),
			code
		)}${area.field(
			__("Birth year"),
			area.input("s_birth_year", form.s_birth_year, 'type="number" min="1900"')
		)}<div class="tlw-field"><span>${area.esc(__("Sex"))}</span>${area.seg(
			"s_sex",
			[
				["Male", __("Male", null, TCK_HAI_CASE)],
				["Female", __("Female", null, TCK_HAI_CASE)],
				["Other", __("Other", null, TCK_HAI_CASE)],
			],
			form.s_sex
		)}</div></div></div>
		<div class="tck-box"><h3 class="tck-h">${area.esc(
			__("Surgery")
		)}</h3><div class="tlw-row">${area.field(
			__("Department (required)"),
			area.select("s_department", TcKsnkHai.departments(area), form.s_department, "")
		)}${area.field(
			__("Procedure group (required)"),
			area.select("s_procedure_group", groups, form.s_procedure_group, "")
		)}${area.field(
			__("Surgery date (required)"),
			area.input(
				"s_surgery_date",
				form.s_surgery_date,
				`type="date" max="${area.esc(TcKsnkHai.today())}"`
			)
		)}</div>
		<div class="tlw-field"><span>${area.esc(__("ASA score (required)"))}</span>${area.seg(
			"s_asa_score",
			["1", "2", "3", "4", "5"].map((value) => [value, value]),
			form.s_asa_score
		)}</div>
		<div class="tlw-field"><span>${area.esc(__("Wound class"))}</span>${area.seg(
			"s_wound_class",
			TCK_SSI_WOUNDS.map((value) => [value, __(value, null, TCK_SSI_DOC)]),
			form.s_wound_class
		)}</div>
		<div class="tlw-row">${area.field(
			__("Duration (minutes)"),
			area.input("s_duration_min", form.s_duration_min, 'type="number" min="1"')
		)}${area.field(
			__("Discharge date"),
			area.input("s_discharge_date", form.s_discharge_date, 'type="date"')
		)}</div>${check("s_has_implant", __("Implant"))}</div>
		<div class="tck-box"><h3 class="tck-h">${area.esc(__("Antibiotic prophylaxis"))}</h3>${check(
			"s_prophylaxis_given",
			__("Prophylaxis given")
		)}<div class="tlw-row">${area.field(
			__("Antibiotic"),
			area.input("s_prophylaxis_agent", form.s_prophylaxis_agent, 'type="text"')
		)}${area.field(
			__("Minutes before incision"),
			area.input(
				"s_prophylaxis_minutes_before_incision",
				form.s_prophylaxis_minutes_before_incision,
				'type="number"'
			)
		)}</div><p class="tlw-hint">${area.esc(threshold)}</p></div>
		<div class="tck-bottom"><button type="button" class="tcf-btn tcf-btn-secondary" data-k="${
			d ? "to-surgery" : "back"
		}">${area.esc(
			__("Cancel", null, "KSNK")
		)}</button><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="save"${
			st.busy ? " disabled" : ""
		}>${area.esc(__("Save surgery"))}</button></div>`;
	},

	importHtml(area, st) {
		return `${this.backHtml(
			area,
			"back",
			__("SSI follow-up")
		)}<div><h2 class="tck-h2">${area.esc(
			__("Import surgery list")
		)}</h2><p class="tck-lead">${area.esc(
			__("Surgery lists from HIS come in only as files through a column mapping profile.")
		)}</p></div>${area.msgHtml(st.notice)}${TcKsnkHaiImport.html(area, st, "surgical_list")}`;
	},

	async openSurgery(area, st, name, view) {
		st.selected = name;
		st.view = view || "surgery";
		st.detail = null;
		TcKsnkHai.forget(st);
		area.animate = true;
		await this.load(area, st);
	},

	upload(area, st, input) {
		return TcKsnkHaiImport.upload(area, st, input);
	},

	field(area, name, el, st) {
		if (name === "i_profile") st.imp = { ...(st.imp || {}), check: null };
		if (name === "i_profile") area.refresh();
	},

	async act(area, action, el, st) {
		if (action === "more") {
			st.more = !st.more;
			return;
		}
		if (action === "retry") return this.load(area, st);
		if (TcKsnkHai.openAct(area, action, el)) return;
		st.notice = null;
		st.form = st.form || {};
		if (st.view === "import") {
			const handled = await TcKsnkHaiImport.act(area, action, el, st, "surgical_list", () =>
				this.load(area, st, true)
			);
			if (handled) return;
		}
		const d = st.detail;
		if (
			d &&
			st.view === "surgery" &&
			TcKsnkHai.revealAct(area, action, st, TCK_SSI_DOC, d.name)
		)
			return;
		if (action === "back") {
			st.view = null;
			st.selected = null;
			st.detail = null;
			st.editing = false;
			st.imp = null;
			TcKsnkHai.forget(st);
			return this.load(area, st, true);
		}
		if (action === "to-surgery") {
			st.view = "surgery";
			st.editing = false;
			return area.refresh();
		}
		if (action === "surgery") return this.openSurgery(area, st, el.dataset.name);
		if (action === "due") {
			st.row = el.dataset.row;
			st.from = "list";
			st.form = {
				...st.form,
				f_result: "",
				f_note: "",
				f_done_on: frappe.datetime.get_today(),
			};
			return this.openSurgery(area, st, el.dataset.name, "record");
		}
		if (action === "record") {
			st.row = el.dataset.row;
			st.from = "surgery";
			st.form = {
				...st.form,
				f_result: "",
				f_note: "",
				f_done_on: frappe.datetime.get_today(),
			};
			st.view = "record";
			area.animate = true;
			return area.refresh();
		}
		if (action === "result") {
			st.form.f_result = el.dataset.value;
			return area.refresh();
		}
		if (action === "save-result") return this.saveResult(area, st);
		if (action === "case-new") {
			st.view = "case";
			st.form = { ...st.form, c_def: "", c_onset: "" };
			return area.refresh();
		}
		if (action === "create-case") return this.createCase(area, st);
		if (action === "close") return this.close(area, st, el.dataset.outcome);
		if (action === "new") {
			st.view = "form";
			st.editing = false;
			st.selected = null;
			st.detail = null;
			st.form = { ...st.form, ...this.formValues(null) };
			return area.refresh();
		}
		if (action === "edit") {
			st.view = "form";
			st.editing = true;
			st.form = { ...st.form, ...this.formValues(st.detail) };
			return area.refresh();
		}
		if (action === "save") return this.save(area, st);
		if (action === "import") {
			st.view = "import";
			st.imp = null;
			area.refresh();
			return TcKsnkHaiImport.profiles(area, st, "surgical_list");
		}
		area.refresh();
	},

	async saveResult(area, st) {
		const d = st.detail;
		const form = st.form;
		if (!d || st.busy) return;
		if (!form.f_result) {
			st.notice = TcKsnkHai.required(
				__("Result required"),
				__("No result was chosen for the follow-up."),
				__("Choose Negative, SSI suspected or Unreachable, then save.")
			);
			return area.refresh();
		}
		if (!form.f_done_on) {
			st.notice = TcKsnkHai.required(
				__("Date required"),
				__("The date of the follow-up is empty."),
				__("Enter the day the follow-up was done, then save.")
			);
			return area.refresh();
		}
		st.busy = true;
		area.refresh();
		const result = form.f_result;
		const outcome = await area.desk(
			TCK_SSI.followup,
			{
				name: d.name,
				row: st.row,
				done_on: form.f_done_on,
				result,
				note: form.f_note || "",
			},
			true
		);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error;
			return area.refresh();
		}
		st.detail = outcome.data.detail || d;
		st.form.f_result = "";
		st.form.f_note = "";
		area.animate = true;
		area.reloadCounts();
		if (
			result === "SSI suspected" &&
			!st.detail.hai_case &&
			(st.data.definitions || []).length &&
			this.canWrite(area, st)
		) {
			st.view = "case";
			st.form.c_def = "";
			st.form.c_onset = form.f_done_on;
			st.notice = {
				tone: "warn",
				title: __("Result saved: SSI suspected"),
				reason: __(
					"Create the suspected HAI case now so that it is confirmed under HAI cases."
				),
			};
			return area.refresh();
		}
		const notice = {
			tone: "pass",
			title: __("Result saved for {0}: {1}", [d.name, __(result, null, TCK_SSI_DOC)]),
		};
		if (st.from === "surgery") {
			st.view = "surgery";
			st.notice = notice;
			return this.load(area, st, true);
		}
		st.view = null;
		st.selected = null;
		await this.load(area, st, true);
		st.notice = notice;
		area.refresh();
	},

	async createCase(area, st) {
		const d = st.detail;
		const form = st.form;
		if (!d || st.busy) return;
		if (!form.c_def || !form.c_onset) {
			st.notice = TcKsnkHai.required(
				__("Case definition and onset date required"),
				__("The case has no case definition or no onset date."),
				__("Choose the case definition and enter the onset date, then create the case.")
			);
			return area.refresh();
		}
		st.busy = true;
		area.refresh();
		const outcome = await area.desk(
			TCK_SSI.createCase,
			{ name: d.name, def_code: form.c_def, onset_date: form.c_onset },
			true
		);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error;
			return area.refresh();
		}
		st.detail = outcome.data.detail || d;
		st.view = "surgery";
		st.notice = {
			tone: "pass",
			title: __("Suspected HAI case {0} created", [outcome.data.case]),
			reason: __("Confirm or exclude it under HAI cases."),
		};
		area.animate = true;
		area.refresh();
		area.reloadCounts();
	},

	async close(area, st, outcomeValue) {
		const d = st.detail;
		if (!d || st.busy) return;
		st.busy = true;
		const outcome = await area.desk(
			TCK_SSI.close,
			{ name: d.name, outcome: outcomeValue },
			true
		);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error;
			return area.refresh();
		}
		st.detail = outcome.data.detail || d;
		st.notice = {
			tone: "pass",
			title: __("Surveillance of {0} closed: {1}", [
				d.name,
				__(outcomeValue, null, TCK_SSI_DOC),
			]),
		};
		area.refresh();
		area.reloadCounts();
	},

	async save(area, st) {
		if (st.busy) return;
		const form = st.form;
		const creating = !st.editing;
		const missing = [];
		if (creating && !TcKsnkHai.text(form.s_patient_code)) missing.push(__("Patient code"));
		if (!form.s_department) missing.push(__("Department"));
		if (!form.s_procedure_group) missing.push(__("Procedure group"));
		if (!form.s_surgery_date) missing.push(__("Surgery date"));
		// ca nhập tay bắt buộc ASA (server chặn "Nhập điểm ASA từ 1 đến 5"): báo cùng các ô khác trước khi gửi
		if (creating && !form.s_asa_score) missing.push(__("ASA score"));
		if (missing.length) {
			st.notice = TcKsnkHai.required(
				__("Required fields missing"),
				__("{0} empty.", [missing.join(", ")]),
				__("Fill them in, then save the surgery.")
			);
			return area.refresh();
		}
		const values = {};
		[
			"patient_code",
			"birth_year",
			"sex",
			"department",
			"procedure_group",
			"surgery_date",
			"asa_score",
			"wound_class",
			"duration_min",
			"prophylaxis_agent",
			"prophylaxis_minutes_before_incision",
			"discharge_date",
		].forEach((key) => {
			const value = TcKsnkHai.text(form[`s_${key}`]);
			values[key] = value === "" ? null : value;
		});
		if (!creating && !values.patient_code) delete values.patient_code;
		values.has_implant = form.s_has_implant ? 1 : 0;
		values.prophylaxis_given = form.s_prophylaxis_given ? 1 : 0;
		const args = { values: JSON.stringify(values) };
		if (!creating && st.detail) args.name = st.detail.name;
		st.busy = true;
		area.refresh();
		const outcome = await area.desk(TCK_SSI.save, args, true);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error;
			return area.refresh();
		}
		const detail = outcome.data.detail || {};
		st.form.s_patient_code = "";
		st.editing = false;
		st.selected = detail.name;
		st.view = "surgery";
		await this.load(area, st, true);
		st.notice = { tone: "pass", title: __("Surgery {0} saved", [detail.name]) };
		area.refresh();
		area.reloadCounts();
	},
};

// ================= 3. Báo cáo NKBV (SCR-58): số lớn, thanh theo khoa, xu hướng, NKVM, cảnh báo cụm, xuất file,
// điều tra cắt ngang =================
window.TcKsnkPanels["bao-cao-nkbv"] = {
	async load(area, st, keepNotice) {
		TcKsnkHai.watch(area);
		st.state = "loading";
		st.form = st.form || {};
		if (!keepNotice) st.notice = null;
		area.refresh();
		// mọi khối gọi cùng lúc; tỷ suất hiện ngay khi có, NKVM và điều tra cắt ngang điền sau (lần đầu từng treo
		// "Đang tải..." hơn 3 giây vì chờ tuần tự) — lỗi hai khối này không làm hỏng phần tỷ suất
		const seq = (st.seq = (st.seq || 0) + 1);
		const month = st.period || String(TcKsnkHai.today()).slice(0, 7);
		const ssiCall = area.desk(TCK_SSI.summary, { period_from: month });
		const ppsCall = area.desk(TCK_PPS.overview, st.ppsDay ? { date: st.ppsDay } : {});
		const [report, alerts, kinds] = await Promise.all([
			area.desk(TCK_HAI.report, st.period ? { period: st.period } : {}),
			area.desk(TCK_CLUSTER.alerts, {}),
			st.kinds ? Promise.resolve(null) : area.desk(TCK_EXPORT.kinds, {}),
		]);
		if (seq !== st.seq) return;
		if (!report.ok) {
			st.state = "error";
			st.error = report.error;
			return area.refresh();
		}
		st.report = report.data;
		st.period = report.data.period;
		st.alerts = alerts.ok ? alerts.data : null;
		if (kinds) st.kinds = kinds.ok ? kinds.data.kinds || [] : [];
		st.ssi = null;
		st.state = "ready";
		area.refresh();
		ssiCall.then((ssi) => {
			if (seq !== st.seq) return;
			st.ssi = ssi && ssi.ok ? ssi.data : null;
			area.refresh();
		});
		ppsCall.then((pps) => {
			if (seq !== st.seq) return;
			st.pps = pps && pps.ok ? pps.data : null;
			if (st.pps) st.ppsDay = String(st.pps.date || "").slice(0, 10);
			area.refresh();
		});
	},

	async loadPps(area, st) {
		st.ppsState = "loading";
		area.refresh();
		const outcome = await area.desk(TCK_PPS.overview, st.ppsDay ? { date: st.ppsDay } : {});
		st.ppsState = null;
		if (!outcome.ok) st.notice = outcome.error;
		else {
			st.pps = outcome.data;
			st.ppsDay = String(st.pps.date || "").slice(0, 10);
		}
		area.refresh();
	},

	html(area, st) {
		if (st.state === "error") return area.errorHtml(st.error, "retry");
		if (st.state !== "ready") return area.loadingHtml();
		if (st.view === "export") return this.exportHtml(area, st);
		if (st.view === "pps") return this.ppsHtml(area, st);
		if (st.view === "pps-rec") return this.recordHtml(area, st);
		return this.mainHtml(area, st);
	},

	alertsHtml(area, st) {
		const b = st.alerts;
		if (!b) return "";
		const can = b.can_review && !area.readOnly();
		if (!b.configured)
			return can
				? `<div class="tck-rowbtn"><span class="tck-task-t"><b>${area.esc(
						__("No cluster alert threshold is configured")
				  )}</b><small>${area.esc(
						__("No cluster of cases can be detected until thresholds are set.")
				  )}</small></span>${TcKsnkHai.openBtn(
						area,
						b.rule_form || "/app/cluster-alert-rule",
						__("Set thresholds")
				  )}</div>`
				: "";
		return (b.alerts || [])
			.map((alert) => {
				const asking = st.dismiss === alert.name;
				const text = __(
					"{0} cases of {1} in {2} days (threshold {3} cases / {2} days), {4} – {5}.",
					[
						alert.case_count,
						alert.key_label,
						alert.window_days,
						alert.min_cases,
						area.day(alert.window_start),
						area.day(alert.window_end),
					]
				);
				const buttons = !can
					? ""
					: asking
					? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="alert-back">${area.esc(
							__("Back")
					  )}</button><button type="button" class="tcf-btn" data-k="alert-dismiss" data-name="${area.esc(
							alert.name
					  )}"${st.busy ? " disabled" : ""}>${area.esc(__("Confirm"))}</button>`
					: `<button type="button" class="tcf-btn" data-k="alert-open" data-name="${area.esc(
							alert.name
					  )}">${area.esc(
							__("Open outbreak investigation")
					  )}</button><button type="button" class="tcf-btn tcf-btn-secondary" data-k="alert-ask" data-name="${area.esc(
							alert.name
					  )}">${area.esc(__("Mark as reviewed…"))}</button>`;
				// đang hỏi lý do: form một ô chữ, Enter = Xác nhận
				const tag = asking && can ? "form" : "div";
				const attrs =
					tag === "form"
						? ` data-k="alert-dismiss" data-name="${area.esc(
								alert.name
						  )}" autocomplete="off"`
						: "";
				return `<${tag} class="tck-decide"${attrs}><div class="tck-task-t"><b>⚠ ${area.esc(
					__("Cluster alert — {0}", [alert.department_name || alert.department || ""])
				)}</b><small>${area.esc(text)}</small>${
					asking
						? `<div class="tlw-row">${area.input(
								`dismiss:${alert.name}`,
								(st.form || {})[`dismiss:${alert.name}`],
								`type="text" data-autofocus placeholder="${area.esc(
									__("Why no investigation is needed (required)")
								)}"`
						  )}</div>`
						: ""
				}</div>${buttons}</${tag}>`;
			})
			.join("");
	},

	mainHtml(area, st) {
		const data = st.report;
		const h = data.hospital || {};
		const depts = data.departments || [];
		const trend = data.trend || [];
		const months = (data.months || []).map((row) => [
			row.month,
			Number(row.locked)
				? __("Month {0} (locked)", [TcKsnkHai.month(row.month)])
				: __("Month {0} (open)", [TcKsnkHai.month(row.month)]),
		]);
		const deptMax = TcKsnkHai.scale(depts, "hai");
		const trendMax = TcKsnkHai.scale(trend, "value");
		const casesNote = (count) =>
			`<span class="tlw-hint">${area.esc(__("{0} cases", [count || 0]))}</span>`;
		const deptBars = depts.length
			? `<div class="tck-bars">${depts
					.map((row) =>
						TcKsnkHai.bar(
							area,
							row.department_name || row.department,
							deptMax && row.hai !== null && row.hai !== undefined
								? (Number(row.hai) * 100) / deptMax
								: 0,
							TcKsnkHai.rate(row.hai),
							casesNote(row.cases)
						)
					)
					.join("")}</div>`
			: area.emptyHtml(__("No census or HAI case in this month."));
		const trendBars = trend.length
			? `<div class="tck-bars">${trend
					.map((row) =>
						TcKsnkHai.bar(
							area,
							TcKsnkHai.month(row.month),
							trendMax && row.value !== null && row.value !== undefined
								? (Number(row.value) * 100) / trendMax
								: 0,
							TcKsnkHai.rate(row.value),
							casesNote(row.cases)
						)
					)
					.join("")}</div>`
			: "";
		const pps = st.pps;
		const ppsRow = pps
			? `<button type="button" class="tck-rowbtn" data-k="pps"><span class="tck-task-t"><b>${area.esc(
					__("Point prevalence survey")
			  )}</b><small>${area.esc(
					(pps.dates || []).length
						? __("Day {0} · {1} patients surveyed · {2} with HAI", [
								area.day(pps.date),
								(pps.hospital || {}).surveyed || 0,
								TcKsnkHai.pct((pps.hospital || {}).rate),
						  ])
						: __("No survey recorded yet")
			  )}</small></span><span aria-hidden="true">›</span></button>`
			: "";
		return `${this.alertsHtml(area, st)}${area.msgHtml(st.notice)}
		<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			__("HAI report: month {0}", [TcKsnkHai.month(data.period)])
		)}</h2><p class="tck-lead">${area.dot(
			data.locked ? "pass" : "info",
			data.locked ? __("Locked") : __("Open — figures may still change")
		)} ${area.esc(
			__("Rates per 1,000 patient days or device days; only confirmed cases count.")
		)}</p></div><div class="tlw-actions">${area.field(
			__("Period", null, "KSNK"),
			area.select("period", months, data.period)
		)}${
			(st.kinds || []).length
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="export">${area.esc(
						__("Export Excel/CSV")
				  )}</button>`
				: ""
		}</div></div>
		<div class="tck-kpi3">
			<div class="tck-kpi"><b>${area.esc(TcKsnkHai.rate(h.hai))}</b><span>${area.esc(
			__("HAI per 1,000 patient days")
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(TcKsnkHai.rate(h.vap))}</b><span>${area.esc(
			__("VAP per 1,000 ventilator days")
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(TcKsnkHai.rate(h.clabsi))}</b><span>${area.esc(
			__("CLABSI per 1,000 central line days")
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(TcKsnkHai.rate(h.cauti))}</b><span>${area.esc(
			__("CAUTI per 1,000 urinary catheter days")
		)}</span></div>
		</div>
		<h3 class="tck-h">${area.esc(__("HAI rate by department (‰)"))}</h3>${deptBars}
		${
			trendBars
				? `<h3 class="tck-h">${area.esc(
						__("HAI per 1,000 patient days — 12 months")
				  )}</h3>${trendBars}`
				: ""
		}
		${this.ssiHtml(area, st)}
		${ppsRow ? `<div class="tck-rows">${ppsRow}</div>` : ""}
		<details class="tck-more"${st.more ? " open" : ""}><summary data-k="more">${area.esc(
			__("Details: table by department, SSI by NNIS risk index")
		)}</summary>${this.deptTableHtml(area, st)}${this.ssiTableHtml(area, st)}</details>`;
	},

	ssiHtml(area, st) {
		const s = st.ssi;
		if (!s) return "";
		const groups = s.groups || [];
		const t = s.totals || {};
		const range =
			s.period_from === s.period_to
				? TcKsnkHai.month(s.period_from)
				: `${TcKsnkHai.month(s.period_from)} – ${TcKsnkHai.month(s.period_to)}`;
		return `<h3 class="tck-h">${area.esc(
			__("Surgical site infection by procedure group — {0}", [range])
		)}</h3>${
			groups.length
				? `<div class="tck-bars">${groups
						.map((row) =>
							TcKsnkHai.bar(
								area,
								row.group_name,
								row.ssi_rate,
								TcKsnkHai.pct(row.ssi_rate),
								`<span class="tlw-hint">${area.esc(
									__("{0}/{1} surgeries", [row.ssi || 0, row.surgeries || 0])
								)}</span>`
							)
						)
						.join("")}</div>`
				: area.emptyHtml(__("No surgery under surveillance in this period."))
		}<p class="tlw-hint">${area.esc(
			__("Hospital-wide: {0} surgeries, SSI {1}, prophylaxis {2}, on time {3}.", [
				t.surgeries || 0,
				TcKsnkHai.pct(t.ssi_rate),
				TcKsnkHai.pct(t.prophylaxis_rate),
				TcKsnkHai.pct(t.on_time_rate),
			])
		)}</p>`;
	},

	deptTableHtml(area, st) {
		const rows = st.report.departments || [];
		if (!rows.length) return "";
		return `<h3 class="tck-h">${area.esc(
			__("By department — month {0}", [TcKsnkHai.month(st.report.period)])
		)}</h3><table class="tlw-table"><thead><tr><th>${area.esc(
			__("Department")
		)}</th><th class="tck-num">${area.esc(
			__("Patient days")
		)}</th><th class="tck-num">${area.esc(
			__("HAI cases")
		)}</th><th class="tck-num">‰</th><th class="tck-num">VAP ‰</th><th class="tck-num">CLABSI ‰</th><th class="tck-num">CAUTI ‰</th><th class="tck-num">${area.esc(
			__("Ventilator use")
		)}</th></tr></thead><tbody>${rows
			.map(
				(row) =>
					`<tr><td>${area.esc(
						row.department_name || row.department
					)}</td><td class="tck-num">${area.esc(
						row.patient_days || 0
					)}</td><td class="tck-num">${area.esc(row.cases || 0)}</td>${[
						"hai",
						"vap",
						"clabsi",
						"cauti",
					]
						.map(
							(key) =>
								`<td class="tck-num">${area.esc(
									row[key] === null || row[key] === undefined
										? __("Not calculated")
										: TcFlowKsnk.number(row[key])
								)}</td>`
						)
						.join("")}<td class="tck-num">${area.esc(
						TcKsnkHai.pct(row.vent_utilization)
					)}</td></tr>`
			)
			.join("")}</tbody></table><p class="tlw-hint">${area.esc(
			__(
				'"Not calculated" = the denominator (patient days or device days) is 0. Only confirmed cases are counted; device rates follow the device of the case definition.'
			)
		)}</p>`;
	},

	ssiTableHtml(area, st) {
		const s = st.ssi;
		const groups = (s && s.groups) || [];
		if (!groups.length) return "";
		const nnis = (row, band) =>
			row[`nnis_${band}`] ? `${row[`ssi_nnis_${band}`] || 0}/${row[`nnis_${band}`]}` : "—";
		return `<h3 class="tck-h">${area.esc(
			__("SSI by procedure group and NNIS risk index")
		)}</h3><table class="tlw-table"><thead><tr><th>${area.esc(
			__("Procedure group")
		)}</th><th class="tck-num">${area.esc(__("Surgeries"))}</th><th class="tck-num">${area.esc(
			__("SSI cases")
		)}</th><th class="tck-num">${area.esc(
			__("SSI rate")
		)}</th><th class="tck-num">NNIS 0</th><th class="tck-num">NNIS 1</th><th class="tck-num">NNIS 2</th><th class="tck-num">NNIS 3</th><th class="tck-num">${area.esc(
			__("Prophylaxis")
		)}</th><th class="tck-num">${area.esc(__("On time"))}</th></tr></thead><tbody>${groups
			.map(
				(row) =>
					`<tr><td>${area.esc(row.group_name)}</td><td class="tck-num">${area.esc(
						row.surgeries || 0
					)}</td><td class="tck-num">${area.esc(
						row.ssi || 0
					)}</td><td class="tck-num">${area.esc(TcKsnkHai.pct(row.ssi_rate))}</td>${[
						0, 1, 2, 3,
					]
						.map((band) => `<td class="tck-num">${area.esc(nnis(row, band))}</td>`)
						.join("")}<td class="tck-num">${area.esc(
						TcKsnkHai.pct(row.prophylaxis_rate)
					)}</td><td class="tck-num">${area.esc(
						TcKsnkHai.pct(row.on_time_rate)
					)}</td></tr>`
			)
			.join("")}</tbody></table><p class="tlw-hint">${area.esc(
			__("NNIS columns show SSI cases / surgeries of that risk index.")
		)}</p>`;
	},

	// ---- xuất file theo hồ sơ ánh xạ cột (chỉ mã BN che) ----
	exportHtml(area, st) {
		const kinds = st.kinds || [];
		const form = st.form || {};
		const kind = kinds.find((row) => row.key === form.e_kind) || kinds[0] || {};
		const profiles = (kind.profiles || []).map((row) => [
			row.name,
			row.file_format ? `${row.name} (${row.file_format})` : row.name,
		]);
		const from = form.e_from || (st.ssi && st.ssi.period_from) || st.period;
		const to = form.e_to || from;
		// tháng hiện dạng mm/yyyy (ô type="month" hiện 2026-11 trên một số trình duyệt)
		const months = ((st.report && st.report.months) || []).map((row) => [
			row.month,
			TcKsnkHai.month(row.month),
		]);
		[from, to].forEach((month) => {
			if (month && !months.some((row) => row[0] === month))
				months.push([month, TcKsnkHai.month(month)]);
		});
		return `<button type="button" class="tck-link" data-k="back">‹ ${area.esc(
			__("HAI report")
		)}</button><div><h2 class="tck-h2">${area.esc(
			__("Export SSI / ICU infection report")
		)}</h2><p class="tck-lead">${area.esc(
			__(
				"Files carry only the masked patient code; mapping profiles shape the columns to the requested template."
			)
		)}</p></div>${area.msgHtml(st.notice)}
		<div class="tck-box"><div class="tlw-row">${area.field(
			__("Report"),
			area.select(
				"e_kind",
				kinds.map((row) => [row.key, row.label]),
				kind.key
			)
		)}${area.field(
			__("Mapping profile"),
			area.select("e_profile", profiles, form.e_profile, __("Default columns (Excel)"))
		)}</div><div class="tlw-row">${area.field(
			__("From month"),
			area.select("e_from", months, from)
		)}${area.field(__("To month"), area.select("e_to", months, to))}</div></div>
		<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="download">${area.esc(
			__("Download")
		)}</button></div>`;
	},

	// ---- điều tra cắt ngang: tổng hợp theo ngày ----
	ppsHtml(area, st) {
		const back = `<button type="button" class="tck-link" data-k="back">‹ ${area.esc(
			__("HAI report")
		)}</button>`;
		if (st.ppsState === "loading") return back + area.loadingHtml();
		const p = st.pps;
		if (!p) return back + area.emptyHtml(__("The survey data could not be read."));
		const h = p.hospital || {};
		const current = String(p.date || "").slice(0, 10);
		const days = (p.dates || []).map((day) => String(day).slice(0, 10));
		if (current && !days.includes(current)) days.unshift(current);
		const rows = p.departments || [];
		const canRecord = p.can_record && !area.readOnly();
		const table = rows.length
			? `<table class="tlw-table"><thead><tr><th>${area.esc(
					__("Department")
			  )}</th><th class="tck-num">${area.esc(
					__("Patients surveyed")
			  )}</th><th class="tck-num">${area.esc(
					__("With HAI")
			  )}</th><th class="tck-num">${area.esc(
					__("Prevalence")
			  )}</th><th class="tck-num">${area.esc(
					__("Antibiotic use")
			  )}</th></tr></thead><tbody>${[
					...rows.map((row) => [row.department_name || row.department, row, ""]),
					[__("Hospital total"), h, "tck-total"],
			  ]
					.map(
						([label, row, cls]) =>
							`<tr${cls ? ` class="${cls}"` : ""}><td>${area.esc(
								label
							)}</td><td class="tck-num">${area.esc(
								row.surveyed || 0
							)}</td><td class="tck-num">${area.esc(
								row.hai || 0
							)}</td><td class="tck-num">${area.esc(
								TcKsnkHai.pct(row.rate)
							)}</td><td class="tck-num">${area.esc(
								TcKsnkHai.pct(row.antibiotic_rate)
							)}</td></tr>`
					)
					.join("")}</tbody></table>`
			: "";
		let action = "";
		if (canRecord && !p.template)
			action =
				area.msgHtml({
					tone: "warn",
					title: __("Survey template not approved"),
					reason: __(
						"No approved point prevalence survey template is in effect on this day."
					),
					action: __(
						"Approve the template under compliance audit templates before recording."
					),
				}) +
				// đi thẳng tới mục Mẫu phiếu của khu Giám sát tuân thủ (trong trang home, không sang Desk)
				`<div class="tlw-actions">${TcKsnkHai.openBtn(
					area,
					TcFlowKsnk.path("compliance", "mau-phieu"),
					__("Open audit templates")
				)}</div>`;
		return `${back}${area.msgHtml(st.notice)}
		<div class="tck-headrow"><div><h2 class="tck-h2">${area.esc(
			__("Point prevalence survey")
		)}</h2><p class="tck-lead">${area.esc(
			__("Day {0}. Prevalence = patients with HAI / patients surveyed.", [area.day(current)])
		)}</p></div><div class="tlw-actions">${
			days.length
				? area.field(
						__("Survey day"),
						area.select(
							"pps_day",
							days.map((day) => [day, area.day(day)]),
							current
						)
				  )
				: ""
		}${
			canRecord
				? area.field(
						__("New survey day"),
						area.input(
							"pps_new",
							"",
							`type="date" max="${area.esc(TcKsnkHai.today())}"`
						)
				  )
				: ""
		}</div></div>
		${action}
		<div class="tck-kpi3">
			<div class="tck-kpi"><b>${area.esc(h.surveyed || 0)}</b><span>${area.esc(
			__("patients surveyed")
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(TcKsnkHai.pct(h.rate))}</b><span>${area.esc(
			__("with HAI ({0} patients)", [h.hai || 0])
		)}</span></div>
			<div class="tck-kpi"><b>${area.esc(TcKsnkHai.pct(h.antibiotic_rate))}</b><span>${area.esc(
			__("receiving antibiotics")
		)}</span></div>
		</div>
		${
			rows.length
				? `<h3 class="tck-h">${area.esc(
						__("Prevalence by department")
				  )}</h3><div class="tck-bars">${rows
						.map((row) =>
							TcKsnkHai.bar(
								area,
								row.department_name || row.department,
								row.rate,
								TcKsnkHai.pct(row.rate),
								`<span class="tlw-hint">${area.esc(
									__("{0}/{1} patients", [row.hai || 0, row.surveyed || 0])
								)}</span>`
							)
						)
						.join("")}</div><details class="tck-more"${
						st.ppsMore ? " open" : ""
				  }><summary data-k="pps-more">${area.esc(
						__("Table by department")
				  )}</summary>${table}</details>`
				: area.emptyHtml(__("No patient surveyed on this day."))
		}
		<p class="tlw-hint">${area.esc(
			__("Each patient is recorded by an encrypted patient code, never by name.")
		)}</p>
		${
			canRecord && p.template
				? `<div class="tck-bottom"><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="pps-start">${area.esc(
						__("Record a patient")
				  )}</button></div>`
				: ""
		}`;
	},

	// ---- ghi một người bệnh: khoa → người bệnh → có NKBV? dùng kháng sinh? → lưu ----
	recordHtml(area, st) {
		const rec = st.rec || { step: 1 };
		const form = st.form || {};
		const back = `<button type="button" class="tck-link" data-k="pps">‹ ${area.esc(
			__("Point prevalence survey")
		)}</button>`;
		const steps = TcKsnkHai.stepsHtml(
			area,
			[__("Department"), __("Patient", null, "KSNK"), __("Answers")],
			rec.step
		);
		const head = `<div><h2 class="tck-h2">${area.esc(
			__("Record a patient — day {0}", [area.day(st.ppsDay)])
		)}</h2>${
			rec.department
				? `<p class="tck-lead">${area.esc(
						TcKsnkHai.departmentLabel(area, rec.department)
				  )}${
						rec.step === 3
							? ` · ${
									rec.episode
										? TcKsnkHai.mono(area, rec.masked)
										: area.esc(__("patient code entered"))
							  }`
							: ""
				  }</p>`
				: ""
		}</div>`;
		let body = "";
		let bottom = "";
		if (rec.step === 1) {
			const tiles = area
				.departments()
				.map(
					(row) =>
						`<button type="button" class="tck-tile" data-k="pps-dept" data-dept="${area.esc(
							row.name
						)}"><b>${area.esc(row.label || row.name)}</b></button>`
				)
				.join("");
			body = `<h3 class="tck-h">${area.esc(__("Which department?"))}</h3>${
				tiles
					? `<div class="tck-tiles">${tiles}</div>`
					: area.emptyHtml(__("No department."))
			}`;
		} else if (rec.step === 2) {
			let list;
			if (st.candState === "error") list = area.errorHtml(st.candError, "pps-cands");
			else if (st.candState !== "ready") list = area.loadingHtml();
			else if (!(st.cands || []).length)
				list = area.emptyHtml(
					__(
						"No open device episode left to survey in this department; enter other patients by code."
					)
				);
			else
				list = `<div class="tck-tiles">${st.cands
					.map((row) => {
						const ep = (row.episodes || [])[0] || {};
						const on = rec.episode === ep.name;
						return `<button type="button" class="tck-tile" data-k="pps-ep" data-episode="${area.esc(
							ep.name
						)}" data-masked="${area.esc(
							row.patient_code_masked
						)}" aria-pressed="${String(on)}"><b>${
							on ? "✓ " : ""
						}<span class="tcf-mono">${area.esc(
							row.patient_code_masked
						)}</span></b><small>${area.esc(
							(row.episodes || [])
								.map((item) => __(item.device_type || ""))
								.join(", ")
						)}</small></button>`;
					})
					.join("")}</div>`;
			body = `<h3 class="tck-h">${area.esc(
				__("Patients with an open device episode, not yet surveyed")
			)}</h3>${list}${area.field(
				__("Or enter the patient code (no name)"),
				area.input(
					"pps_code",
					form.pps_code,
					'type="text" autocomplete="off"',
					"tcf-mono"
				),
				true
			)}`;
			bottom = `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="pps-step" data-step="1">‹ ${area.esc(
				__("Change department")
			)}</button><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="pps-next">${area.esc(
				__("Next", null, "KSNK")
			)} ›</button>`;
		} else {
			const yesNo = (name) =>
				area.seg(
					name,
					[
						["Yes", __("Yes", null, "KSNK")],
						["No", __("No")],
					],
					form[name]
				);
			body = `<div class="tck-box"><div class="tlw-field"><span>${area.esc(
				__("Healthcare-associated infection?")
			)}</span>${yesNo("pps_hai")}</div><div class="tlw-field"><span>${area.esc(
				__("Receiving antibiotics?")
			)}</span>${yesNo("pps_abx")}</div>${area.field(
				__("Note", null, "KSNK"),
				area.input("pps_note", form.pps_note, 'type="text"'),
				true
			)}</div>`;
			bottom = `<button type="button" class="tcf-btn tcf-btn-secondary" data-k="pps-step" data-step="2">‹ ${area.esc(
				__("Change patient")
			)}</button><span class="tck-sp"></span><button type="button" class="tcf-btn" data-k="pps-save"${
				st.busy ? " disabled" : ""
			}>${area.esc(__("Save patient"))}</button>`;
		}
		return `${back}${head}${steps}${area.msgHtml(st.notice)}${body}${
			bottom ? `<div class="tck-bottom">${bottom}</div>` : ""
		}`;
	},

	async loadCands(area, st) {
		const rec = st.rec || {};
		st.candState = "loading";
		area.refresh();
		const outcome = await area.desk(TCK_PPS.candidates, {
			date: st.ppsDay,
			department: rec.department,
		});
		if (!outcome.ok) {
			st.candState = "error";
			st.candError = outcome.error;
		} else {
			st.candState = "ready";
			st.cands = outcome.data.candidates || [];
		}
		area.refresh();
	},

	field(area, name, el, st) {
		if (name === "period") {
			st.period = el.value;
			return this.load(area, st);
		}
		if (name === "e_kind") {
			st.form.e_profile = "";
			return area.refresh();
		}
		if (name === "pps_day" || name === "pps_new") {
			if (!el.value) return;
			// ngày điều tra ở tương lai: chặn ngay (server cũng chặn khi ghi)
			if (String(el.value).slice(0, 10) > TcKsnkHai.today()) {
				st.notice = TcKsnkHai.required(
					__("Survey day not valid"),
					__("The survey day {0} is in the future.", [area.day(el.value)]),
					__("Choose today or an earlier day.")
				);
				return area.refresh();
			}
			st.ppsDay = el.value;
			return this.loadPps(area, st);
		}
		if (name === "pps_code" && el.value && st.rec && st.rec.episode) {
			st.rec.episode = "";
			st.rec.masked = "";
			area.refresh();
		}
	},

	async act(area, action, el, st) {
		if (action === "more") {
			st.more = !st.more;
			return;
		}
		if (action === "pps-more") {
			st.ppsMore = !st.ppsMore;
			return;
		}
		if (action === "retry") return this.load(area, st);
		if (TcKsnkHai.openAct(area, action, el)) return;
		st.notice = null;
		st.form = st.form || {};
		if (action === "back") {
			st.view = null;
			return area.refresh();
		}
		if (action === "export") {
			st.view = "export";
			return area.refresh();
		}
		if (action === "download") {
			const kinds = st.kinds || [];
			const kind = kinds.find((row) => row.key === st.form.e_kind) || kinds[0];
			if (!kind) return;
			const from = st.form.e_from || (st.ssi && st.ssi.period_from) || st.period;
			const to = st.form.e_to || from;
			if (from && to && from > to) {
				st.notice = TcKsnkHai.required(
					__("Month range not valid"),
					__("The from month {0} is after the to month {1}.", [
						TcKsnkHai.month(from),
						TcKsnkHai.month(to),
					]),
					__("Choose a from month that is not after the to month.")
				);
				return area.refresh();
			}
			const args = new URLSearchParams({
				kind: kind.key,
				profile: st.form.e_profile || "",
				period_from: from || "",
				period_to: to || "",
			});
			// tải ngay trên trang (không mở tab mới); lỗi server hiện thành thông báo
			return TcKsnkHai.download(area, st, `${TCK_EXPORT.download}?${args.toString()}`);
		}
		if (action === "alert-open") {
			area.openDesk(
				`${TcFlowKsnk.path("micro", "o-dich")}&alert=${encodeURIComponent(
					el.dataset.name
				)}`
			);
			return;
		}
		if (action === "alert-ask") {
			st.dismiss = el.dataset.name;
			return area.refresh();
		}
		if (action === "alert-back") {
			st.dismiss = null;
			return area.refresh();
		}
		if (action === "alert-dismiss") return this.dismiss(area, st, el.dataset.name);
		if (action === "pps") {
			st.view = "pps";
			area.animate = true;
			return area.refresh();
		}
		if (action === "pps-start") {
			st.view = "pps-rec";
			st.rec = { step: 1 };
			area.animate = true;
			return area.refresh();
		}
		if (action === "pps-dept") {
			st.rec = { step: 2, department: el.dataset.dept, episode: "", masked: "" };
			st.form.pps_code = "";
			area.animate = true;
			return this.loadCands(area, st);
		}
		if (action === "pps-cands") return this.loadCands(area, st);
		if (action === "pps-ep") {
			const same = st.rec.episode === el.dataset.episode;
			st.rec.episode = same ? "" : el.dataset.episode;
			st.rec.masked = same ? "" : el.dataset.masked;
			if (!same) st.form.pps_code = "";
			return area.refresh();
		}
		if (action === "pps-step") {
			st.rec.step = Number(el.dataset.step) || 1;
			return area.refresh();
		}
		if (action === "pps-next") {
			if (!st.rec.episode && !TcKsnkHai.text(st.form.pps_code)) {
				st.notice = TcKsnkHai.required(
					__("Patient required"),
					__("No patient was chosen and no patient code was entered."),
					__("Choose a patient with a device episode, or enter the patient code.")
				);
				return area.refresh();
			}
			st.rec.step = 3;
			st.form.pps_hai = "";
			st.form.pps_abx = "";
			st.form.pps_note = "";
			area.animate = true;
			return area.refresh();
		}
		if (action === "pps-save") return this.record(area, st);
		area.refresh();
	},

	async dismiss(area, st, name) {
		const reason = TcKsnkHai.text(st.form[`dismiss:${name}`]);
		if (!reason) {
			st.notice = TcKsnkHai.required(
				__("Reason required"),
				__("No reason was given for not opening an outbreak investigation."),
				__("Enter why no investigation is needed, then confirm.")
			);
			return area.refresh();
		}
		st.busy = true;
		area.refresh();
		const outcome = await area.send(st, TCK_CLUSTER.dismiss, { alert: name, reason });
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error;
			return area.refresh();
		}
		st.dismiss = null;
		await this.load(area, st, true);
		st.notice = {
			tone: "pass",
			title: __("Cluster alert {0} marked as reviewed; the reason is in the audit log", [
				name,
			]),
		};
		area.refresh();
		area.reloadCounts();
	},

	async record(area, st) {
		const rec = st.rec || {};
		const form = st.form;
		if (st.busy) return;
		if (!form.pps_hai) {
			st.notice = TcKsnkHai.required(
				__("Answer required"),
				__("The question about healthcare-associated infection has no answer."),
				__("Choose Yes or No, then save the patient.")
			);
			return area.refresh();
		}
		const args = {
			date: st.ppsDay,
			department: rec.department,
			hai: form.pps_hai,
			antibiotic: form.pps_abx || "",
			note: form.pps_note || "",
		};
		if (rec.episode) args.device_episode = rec.episode;
		else args.patient_code = TcKsnkHai.text(form.pps_code);
		st.busy = true;
		area.refresh();
		const outcome = await area.desk(TCK_PPS.record, args, true);
		st.busy = false;
		if (!outcome.ok) {
			st.notice = outcome.error;
			return area.refresh();
		}
		// người kế tiếp cùng khoa: về bước chọn người bệnh
		st.rec = { step: 2, department: rec.department, episode: "", masked: "" };
		Object.assign(st.form, { pps_code: "", pps_hai: "", pps_abx: "", pps_note: "" });
		area.animate = true;
		const day = st.ppsDay;
		await this.loadCands(area, st);
		const overview = await area.desk(TCK_PPS.overview, { date: day });
		if (overview.ok) st.pps = overview.data;
		st.notice = {
			tone: "pass",
			title: __("Patient {0} recorded for day {1}", [
				outcome.data.patient_code_masked || "",
				area.day(day),
			]),
			reason: __("Choose the next patient of the department."),
		};
		area.refresh();
	},
};

// ================= 4. Thiết lập — Mẫu số ngày (nhập file ward_census): chọn file → kiểm từng dòng → lưu =================
window.TcKsnkPanels["mau-so"] = {
	load(area, st) {
		st.form = st.form || {};
		area.refresh();
		if (!area.readOnly()) TcKsnkHaiImport.profiles(area, st, "ward_census");
	},

	html(area, st) {
		const links = `<h3 class="tck-h">${area.esc(
			__("Other ways")
		)}</h3><div class="tlw-actions">${TcKsnkHai.openBtn(
			area,
			"/app/ward-daily-census",
			__("Daily census list")
		)}${TcKsnkHai.openBtn(
			area,
			"/app/device-episode",
			__("Device episodes")
		)}<a class="tcf-btn tcf-btn-secondary" href="/ksnk-khoa/mau-so">${area.esc(
			// Cổng khoa là trang riêng (không phải form Desk): mở ngay tab này, không mở tab mới
			__("Department portal: enter by hand")
		)}</a></div><p class="tlw-hint">${area.esc(
			__(
				"Departments enter the daily census and open or close device episodes on the department portal; the file import is for data exported from HIS."
			)
		)}</p>`;
		return `<div><h2 class="tck-h2">${area.esc(
			__("Patient-day census")
		)}</h2><p class="tck-lead">${area.esc(
			__("Import the daily census of the wards: choose the file, check each row, then save.")
		)}</p></div>${area.msgHtml(st.notice)}${
			area.readOnly() ? "" : TcKsnkHaiImport.html(area, st, "ward_census")
		}${links}`;
	},

	upload(area, st, input) {
		return TcKsnkHaiImport.upload(area, st, input);
	},

	field(area, name, el, st) {
		if (name === "i_profile") {
			st.imp = { ...(st.imp || {}), check: null };
			area.refresh();
		}
	},

	async act(area, action, el, st) {
		if (TcKsnkHai.openAct(area, action, el)) return;
		st.notice = null;
		st.form = st.form || {};
		const handled = await TcKsnkHaiImport.act(area, action, el, st, "ward_census");
		if (!handled) area.refresh();
	},
};

window.TcKsnkHai = TcKsnkHai;
window.TcKsnkHaiImport = TcKsnkHaiImport;
