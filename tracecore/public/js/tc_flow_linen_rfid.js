// Khu Giặt là – mục RFID (A-177): Gán thẻ SCR-86 (FEAT-123) và phiên quét Thu gom / Nhập kho sạch / Cấp phát SCR-87
// (FEAT-125). Đối tượng con của TcLinenWork: dùng chung phiên thẻ, ô quét đầu màn, khung thông báo và `send` (khóa
// idempotency theo thao tác) của khu Giặt là.
// Chế độ bàn phím (A-177 D9): đầu đọc USB gõ EPC rồi Enter vào ô quét; các EPC gõ liên tiếp gom 300 ms rồi gửi một lần.
// Bộ đếm cập nhật theo sự kiện realtime `tc_rfid_scan` và hỏi lại mỗi 2 giây khi phiên đang mở (D14).

const TC_LINEN_RFID = {
	catalog: "tracecore.v1.linen_rfid.catalog",
	open: "tracecore.v1.linen_rfid.open",
	scan: "tracecore.v1.linen_rfid.scan",
	state: "tracecore.v1.linen_rfid.state",
	confirm: "tracecore.v1.linen_rfid.confirm",
	cancel: "tracecore.v1.linen_rfid.cancel",
};
const TC_LINEN_RFID_POLL_MS = 2000;
const TC_LINEN_RFID_BATCH_MS = 300;
const TC_LINEN_RFID_EVENT = "tc_rfid_scan";
// mục của khu → mục đích phiên
const TC_LINEN_RFID_PURPOSE = {
	"rfid-tag": "Tag",
	"rfid-collect": "Collect",
	"rfid-stockin": "Stock In",
	"rfid-issue": "Issue",
};

function tlrEsc(value) {
	return frappe.utils.escape_html(value == null ? "" : String(value));
}

class TcLinenRfid {
	// các mục của khu thuộc màn RFID
	static owns(step) {
		return String(step || "").startsWith("rfid");
	}

	// "e280 1191 …" hoặc nhiều EPC cách nhau bởi khoảng trắng/dấu phẩy/xuống dòng → danh sách chuỗi (máy chủ kiểm định dạng)
	static splitReads(text) {
		const parts = String(text || "")
			.split(/[\s,;]+/)
			.filter(Boolean);
		// một EPC gõ có khoảng trắng giữa các nhóm 4 ký tự: ghép lại nếu không phần nào đủ dài
		if (parts.length > 1 && parts.every((part) => part.length < 24)) return [parts.join("")];
		return parts;
	}

	static blankForms() {
		return {
			Tag: { linen_type: "", owner_dept: "" },
			Collect: {
				department: "",
				is_infectious: "0",
				delivered_by: "",
				weight_kg: "",
				note: "",
			},
			"Stock In": {},
			Issue: { department: "", kind: "Return", recipient_card: "", note: "" },
		};
	}

	constructor(work) {
		this.work = work;
		this.timer = null;
		this.batchTimer = null;
		this.pending = [];
		this.reset();
		if (typeof frappe !== "undefined" && frappe.realtime && frappe.realtime.on)
			frappe.realtime.on(TC_LINEN_RFID_EVENT, (data) => this.onRealtime(data));
	}

	reset() {
		this.stop();
		this.types = null;
		this.departments = [];
		this.forms = TcLinenRfid.blankForms();
		this.sessions = {}; // mục đích → state() của phiên Nháp đang mở
		this.pending = [];
	}

	get page() {
		return this.work.page;
	}

	get purpose() {
		return TC_LINEN_RFID_PURPOSE[this.work.step] || "Tag";
	}

	get form() {
		return this.forms[this.purpose];
	}

	get session() {
		return this.sessions[this.purpose] || null;
	}

	set session(value) {
		if (value) this.sessions[this.purpose] = value;
		else delete this.sessions[this.purpose];
	}

	get active() {
		return TcLinenRfid.owns(this.work.step) && this.page.mode() === "linen";
	}

	async load() {
		const work = this.work;
		if (this.types) {
			work.state = "ready";
			work.render();
			return this.poll();
		}
		work.state = "loading";
		work.render();
		try {
			const data = await work.read(TC_LINEN_RFID.catalog, {});
			if (data && data.ok === false)
				throw Object.assign(new Error("rejected"), { result: data });
			this.types = (data && data.types) || [];
			this.departments = (data && data.departments) || [];
			work.state = "ready";
		} catch (error) {
			if (error.sessionEnded) return;
			work.state = "error";
			work.loadError = work.host.failureCause(error, error.result);
		}
		work.render();
	}

	// ---- bộ đếm: realtime + hỏi lại 2 giây (D14) ----
	onRealtime(data) {
		const session = this.session;
		if (!data || !session || data.session !== session.session || !this.active) return;
		if (data.total === session.total) return;
		this.stop();
		this.refresh();
	}

	poll() {
		this.stop();
		if (!this.session || this.session.status !== "Draft") return;
		this.timer = setTimeout(() => this.refresh(), TC_LINEN_RFID_POLL_MS);
	}

	stop() {
		if (this.timer) clearTimeout(this.timer);
		this.timer = null;
	}

	async refresh() {
		this.timer = null;
		if (!this.active || !this.session || !this.work.ready) return;
		if (this.work.busy || this.work.host.isOffline()) return this.poll();
		const purpose = this.purpose;
		const name = this.session.session;
		try {
			const data = await this.work.read(TC_LINEN_RFID.state, { session: name });
			const current = this.sessions[purpose];
			if (!current || current.session !== name) return;
			if (data && data.ok !== false && data.session) {
				const changed =
					data.session.total !== current.total ||
					(data.session.warnings || []).length !== (current.warnings || []).length;
				if (data.session.status !== "Draft") delete this.sessions[purpose];
				else this.sessions[purpose] = data.session;
				if (changed || data.session.status !== "Draft") this.work.render();
			}
		} catch (error) {
			if (error.sessionEnded) return;
		}
		this.poll();
	}

	// ---- thao tác ----
	scan(text) {
		const work = this.work;
		if (!this.session) {
			work.msg = {
				tone: "error",
				title: __("No scan session open"),
				reason: __("Tags are only counted in an open scan session."),
				action: __("Fill in the form, press Start scanning, then read the tags."),
			};
			return work.render();
		}
		const reads = TcLinenRfid.splitReads(text);
		if (!reads.length) return;
		// đầu đọc bàn phím gõ nhiều EPC liên tiếp: gom 300 ms rồi gửi một lần (AC-125-7)
		this.pending.push(...reads);
		if (this.batchTimer) clearTimeout(this.batchTimer);
		this.batchTimer = setTimeout(() => this.flush(), TC_LINEN_RFID_BATCH_MS);
	}

	flush() {
		this.batchTimer = null;
		const work = this.work;
		const session = this.session;
		const reads = this.pending.splice(0);
		if (!reads.length || !session) return;
		if (work.busy) {
			this.pending.unshift(...reads);
			this.batchTimer = setTimeout(() => this.flush(), TC_LINEN_RFID_BATCH_MS);
			return;
		}
		work.send(
			`rfid-scan-${session.session}-${reads.join(",")}`,
			TC_LINEN_RFID.scan,
			{ station: work.station, session: session.session, reads },
			(res) => {
				Object.assign(session, res.summary || {});
				work.msg = null;
				this.stop();
				this.refresh(); // lấy lại danh sách thẻ cần chú ý
			}
		);
	}

	missing(reason, action) {
		this.work.msg = { tone: "error", title: __("Not started yet"), reason, action };
		this.work.render();
	}

	open() {
		const work = this.work;
		const purpose = this.purpose;
		const form = this.form;
		const args = { station: work.station, purpose };
		if (purpose === "Tag") {
			if (!form.linen_type)
				return this.missing(
					__("The linen type is missing."),
					__("Choose the linen type the tags are sewn on, then press Start tagging.")
				);
			args.linen_type = form.linen_type;
			if (form.owner_dept) args.owner_dept = form.owner_dept;
		} else if (purpose === "Collect" || purpose === "Issue") {
			if (!form.department)
				return this.missing(
					__("The department is missing."),
					__("Choose the department, then press Start scanning.")
				);
			args.department = form.department;
			if (purpose === "Collect") args.is_infectious = Number(form.is_infectious) ? 1 : 0;
		}
		work.send(`rfid-open-${purpose}`, TC_LINEN_RFID.open, args, (res) => {
			this.sessions[purpose] = res.session;
			work.msg = {
				tone: "info",
				title: __("Scan session {0} is open", [res.session.session]),
				reason: __("Read the tags with the reader. A tag read twice is counted once."),
				action: __("Press Confirm when every piece is read."),
			};
			this.poll();
		});
	}

	confirmArgs() {
		const form = this.form;
		const args = { station: this.work.station, session: this.session.session };
		if (this.purpose === "Collect") {
			args.delivered_by = String(form.delivered_by || "").trim();
			const weight = String(form.weight_kg || "")
				.trim()
				.replace(",", ".");
			if (weight) args.weight_kg = Number(weight);
			if (String(form.note || "").trim()) args.note = form.note.trim();
		} else if (this.purpose === "Issue") {
			args.kind = form.kind || "Return";
			args.recipient_card = String(form.recipient_card || "").trim();
			args.sign_method = "Card";
			if (String(form.note || "").trim()) args.note = form.note.trim();
		}
		return args;
	}

	confirmProblems() {
		const form = this.form;
		const items = [];
		if (this.purpose === "Collect" && !String(form.delivered_by || "").trim())
			items.push(__("Type the name of the person who hands the linen over."));
		if (this.purpose === "Collect" && String(form.weight_kg || "").trim()) {
			const weight = Number(String(form.weight_kg).trim().replace(",", "."));
			if (!(weight > 0)) items.push(__("The weight must be greater than 0."));
		}
		if (this.purpose === "Issue" && !String(form.recipient_card || "").trim())
			items.push(__("The recipient scans the employee card to sign."));
		return items;
	}

	confirm() {
		const work = this.work;
		if (!this.session) return;
		const problems = this.confirmProblems();
		if (problems.length) return work.problems(problems);
		const purpose = this.purpose;
		work.send(`rfid-confirm-${purpose}`, TC_LINEN_RFID.confirm, this.confirmArgs(), (res) => {
			this.stop();
			delete this.sessions[purpose];
			const done = this.forms[purpose];
			this.forms[purpose] = { ...TcLinenRfid.blankForms()[purpose] };
			if (purpose === "Tag" || purpose === "Collect" || purpose === "Issue")
				this.forms[purpose].department = done.department || "";
			if (purpose === "Tag") {
				this.forms.Tag.linen_type = done.linen_type;
				this.forms.Tag.owner_dept = done.owner_dept;
			}
			work.msg = this.resultMsg(purpose, res.result || {});
		});
	}

	resultMsg(purpose, result) {
		if (purpose === "Tag")
			return {
				tone: "pass",
				title: __("{0} pieces tagged", [result.created || 0]),
				reason: result.existing
					? __("{0} tags were already in use and were left unchanged.", [
							result.existing,
					  ])
					: __("Every new piece is in clean stock with 0 washes."),
				action: __("Start a new session for the next batch."),
			};
		const notes = [];
		if (result.wrong_department)
			notes.push(
				__("{0} pieces belong to another department and were included.", [
					result.wrong_department,
				])
			);
		const excluded = Object.values(result.excluded || {}).reduce((a, b) => a + b, 0);
		if (excluded)
			notes.push(
				__("{0} tags were left out (unknown, retired or in another session).", [excluded])
			);
		const near = (result.near_end_of_life || []).length;
		if (near)
			notes.push(
				__("{0} pieces are near the end of their wash life: plan to replace them.", [near])
			);
		const doc =
			(result.collection && result.collection.collection) ||
			(result.issue && result.issue.issue);
		const quota = result.issue && result.issue.quota_warning;
		if (quota) notes.push(quota);
		const title =
			purpose === "Collect"
				? __("{0} pieces collected", [result.items || 0])
				: purpose === "Issue"
				? __("{0} pieces issued", [result.items || 0])
				: __("{0} pieces back in clean stock", [result.items || 0]);
		return {
			tone: notes.length ? "warn" : "pass",
			title: doc ? `${title} (${doc})` : title,
			reason: notes.join(" ") || __("Every piece read was recorded."),
			action: __("Start a new session for the next batch."),
		};
	}

	cancel() {
		const work = this.work;
		const purpose = this.purpose;
		if (!this.session) return;
		work.send(
			`rfid-cancel-${purpose}`,
			TC_LINEN_RFID.cancel,
			{ station: work.station, session: this.session.session },
			() => {
				this.stop();
				delete this.sessions[purpose];
				work.msg = {
					tone: "info",
					title: __("Scan session cancelled"),
					reason: __("No piece was changed."),
					action: __("Start a new session when ready."),
				};
			}
		);
	}

	onClick(action) {
		if (action === "rfid-open") return this.open();
		if (action === "rfid-confirm") return this.confirm();
		if (action === "rfid-cancel") return this.cancel();
	}

	onInput(field, value) {
		if (field in this.form) this.form[field] = value;
	}

	// ---- giao diện ----
	departmentName(name) {
		if (!name) return "";
		const row = this.departments.find((item) => item.name === name);
		return (row && row.department_name) || name;
	}

	placeholder() {
		return this.session
			? __("Read tags with the reader, or type an EPC…")
			: __("Start a scan session, then read the tags…");
	}

	waitTitle() {
		return __("Tags read in this session");
	}

	// bảng bên phải: số thẻ theo nhóm của phiên đang mở
	waitRows() {
		const session = this.session;
		if (!session) return [];
		const results = session.results || {};
		const tone = {
			New: "pass",
			Valid: "pass",
			Existing: "warn",
			"Wrong Department": "warn",
			"Other Session": "warn",
			Unknown: "error",
			Retired: "error",
		};
		return Object.keys(results).map((key) => ({
			title: __(key, null, "RFID tag result"),
			detail: __("{0} tags", [results[key]]),
			tone: tone[key] || "info",
			text: String(results[key]),
		}));
	}

	departmentOptions() {
		return this.departments.map((row) => [row.name, row.department_name || row.name]);
	}

	startHtml() {
		const work = this.work;
		const form = this.form;
		const purpose = this.purpose;
		let fields = "";
		let hint = "";
		if (purpose === "Tag") {
			const types = (this.types || []).map((row) => [row.name, row.name]);
			if (!types.length)
				return `<p class="tcf-empty">${tlrEsc(
					__(
						"No linen type uses RFID yet. Ask the administrator to turn on RFID for a linen type."
					)
				)}</p>`;
			fields = `<label class="tlw-field"><span>${tlrEsc(
				__("Linen type")
			)}</span>${work.select(
				"rfid",
				"linen_type",
				types,
				form.linen_type,
				__("Choose the linen type")
			)}</label>
				<label class="tlw-field"><span>${tlrEsc(__("Owning department"))}</span>${work.select(
				"rfid",
				"owner_dept",
				this.departmentOptions(),
				form.owner_dept,
				__("Shared linen (no department)")
			)}</label>`;
			hint = __(
				"Each piece gets one tag. A tag already in use, or taken off a retired piece, is never given to a new piece."
			);
		} else if (purpose === "Collect" || purpose === "Issue") {
			fields = `<label class="tlw-field"><span>${tlrEsc(
				__("Department")
			)}</span>${work.select(
				"rfid",
				"department",
				this.departmentOptions(),
				form.department,
				__("Choose the department")
			)}</label>${
				purpose === "Collect"
					? `<div class="tlw-field"><span>${tlrEsc(__("Contaminated"))}</span>${work.seg(
							"rfid",
							"is_infectious",
							[
								["0", __("Not contaminated")],
								["1", __("Contaminated")],
							],
							form.is_infectious
					  )}</div>`
					: `<div class="tlw-field"><span>${tlrEsc(__("Kind"))}</span>${work.seg(
							"rfid",
							"kind",
							[
								["Return", __("Return after washing")],
								["New", __("New from stock")],
							],
							form.kind
					  )}</div>`
			}`;
			hint =
				purpose === "Collect"
					? __(
							"Read the whole bag. Pieces of another department are counted with a warning; unknown and retired tags are left out."
					  )
					: __(
							"Read the clean linen before handing it over. Each piece leaving the laundry counts one wash."
					  );
		} else {
			hint = __(
				"Read the washed linen as it goes back on the shelf. Each piece coming from the laundry counts one wash."
			);
		}
		return `${fields ? `<div class="tlw-row">${fields}</div>` : ""}
			<p class="tlw-hint">${tlrEsc(hint)}</p>
			<div class="tlw-submit"><button type="button" class="tcf-btn tcf-btn-wide" data-tlw="rfid-open"${
				work.busy ? " disabled" : ""
			}>${tlrEsc(
			purpose === "Tag" ? __("Start tagging") : __("Start scanning")
		)}</button></div>`;
	}

	html() {
		if (!this.session) return this.startHtml();
		const work = this.work;
		const purpose = this.purpose;
		const session = this.session;
		const results = session.results || {};
		const isTag = purpose === "Tag";
		const ready = isTag ? results.New || 0 : session.counted || 0;
		const cell = (label, value, num) =>
			`<div><dt>${tlrEsc(label)}</dt><dd${
				num ? ' class="tlw-rfid-num" aria-live="polite"' : ""
			}>${num ? tlrEsc(value) : value}</dd></div>`;
		const facts = [
			cell(__("Session"), `<span class="tcf-code">${tlrEsc(session.session)}</span>`),
			isTag
				? cell(__("Linen type"), tlrEsc(session.linen_type || ""))
				: session.department
				? cell(__("Department"), tlrEsc(this.departmentName(session.department)))
				: "",
			isTag
				? cell(
						__("Owning department"),
						tlrEsc(
							this.departmentName(session.owner_dept) ||
								__("Shared linen (no department)")
						)
				  )
				: "",
			cell(__("Tags read"), session.total || 0, true),
			isTag
				? cell(__("New pieces"), results.New || 0, true)
				: cell(__("Pieces counted"), session.counted || 0, true),
			isTag
				? cell(__("Already tagged"), results.Existing || 0, true)
				: cell(__("Need attention"), (session.total || 0) - (session.counted || 0), true),
		].join("");
		const types = isTag
			? ""
			: (session.types || []).length
			? `<table class="tcf-table tlw-table"><thead><tr><th>${tlrEsc(
					__("Linen type")
			  )}</th><th>${tlrEsc(__("Pieces"))}</th><th>${tlrEsc(
					__("Standard weight (kg)")
			  )}</th></tr></thead><tbody>${session.types
					.map(
						(row) =>
							`<tr><td>${tlrEsc(row.linen_type)}</td><td>${tlrEsc(
								row.qty
							)}</td><td>${tlrEsc(format_number(row.weight_kg, null, 1))}</td></tr>`
					)
					.join("")}</tbody></table>`
			: `<p class="tcf-empty">${tlrEsc(__("No tag read yet."))}</p>`;
		const warnings = (session.warnings || [])
			.map(
				(row) => `<tr><td><span class="tcf-code">${tlrEsc(row.epc)}</span></td>
					<td>${tlrEsc(__(row.result, null, "RFID tag result"))}</td>
					<td>${tlrEsc(row.linen_type || "")}</td></tr>`
			)
			.join("");
		return `<dl class="tlw-rfid-sum">${facts}</dl>
			${types}
			${
				warnings
					? `<h4 class="tlw-sub-title">${tlrEsc(
							isTag
								? __("Tags that will not be tagged")
								: __("Tags that need attention")
					  )}</h4><table class="tcf-table tlw-table"><thead><tr><th>${tlrEsc(
							__("EPC")
					  )}</th><th>${tlrEsc(__("Group"))}</th><th>${tlrEsc(
							__("Linen type")
					  )}</th></tr></thead><tbody>${warnings}</tbody></table>`
					: ""
			}
			${this.confirmFields()}
			<div class="tlw-submit tlw-actions">
				<button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="rfid-cancel"${
					work.busy ? " disabled" : ""
				}>${tlrEsc(__("Cancel session"))}</button>
				<button type="button" class="tcf-btn tcf-btn-wide" data-tlw="rfid-confirm"${
					work.busy || !ready ? " disabled" : ""
				}>${tlrEsc(
			isTag ? __("Confirm tagging ({0})", [ready]) : __("Confirm ({0} pieces)", [ready])
		)}</button>
			</div>`;
	}

	confirmFields() {
		const work = this.work;
		const form = this.form;
		if (this.purpose === "Collect")
			return `<div class="tlw-row">
				${work.input("rfid", "delivered_by", form.delivered_by, __("Handed over by"))}
				${work.input(
					"rfid",
					"weight_kg",
					form.weight_kg,
					__("Bag weight (kg), optional"),
					'inputmode="decimal"'
				)}
				${work.input("rfid", "note", form.note, __("Note (needed when the weight is far off)"))}
			</div>`;
		if (this.purpose === "Issue")
			return `<div class="tlw-row">
				${work.input(
					"rfid",
					"recipient_card",
					form.recipient_card,
					__("Recipient card"),
					'autocomplete="off"'
				)}
				${work.input("rfid", "note", form.note, __("Note"))}
			</div>`;
		return "";
	}
}

window.TcLinenRfid = TcLinenRfid;
