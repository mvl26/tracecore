// Khu Giặt là – mục RFID (A-177): màn Gán thẻ SCR-86 (FEAT-123, FR-M3-11). Đối tượng con của TcLinenWork: dùng chung
// phiên thẻ, ô quét đầu màn, khung thông báo và `send` (khóa idempotency theo thao tác) của khu Giặt là.
// Chế độ bàn phím (A-177 D9): đầu đọc USB gõ EPC rồi Enter vào ô quét; trạng thái phiên đọc lại mỗi 2 giây (D14) để
// thấy thẻ do điểm đọc gửi lên.

const TC_LINEN_RFID = {
	catalog: "tracecore.v1.linen_rfid.catalog",
	open: "tracecore.v1.linen_rfid.open",
	scan: "tracecore.v1.linen_rfid.scan",
	state: "tracecore.v1.linen_rfid.state",
	confirm: "tracecore.v1.linen_rfid.confirm",
	cancel: "tracecore.v1.linen_rfid.cancel",
};
const TC_LINEN_RFID_POLL_MS = 2000;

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

	constructor(work) {
		this.work = work;
		this.timer = null;
		this.reset();
	}

	reset() {
		this.stop();
		this.types = null;
		this.departments = [];
		this.form = { linen_type: "", owner_dept: "" };
		this.session = null; // state() của phiên Nháp đang mở
		this.last = null; // kết quả xác nhận gần nhất
	}

	get page() {
		return this.work.page;
	}

	get active() {
		return TcLinenRfid.owns(this.work.step) && this.page.mode() === "linen";
	}

	async load() {
		const work = this.work;
		if (this.types) {
			work.state = "ready";
			return work.render();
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

	// ---- đọc lại trạng thái phiên (D14) ----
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
		const name = this.session.session;
		try {
			const data = await this.work.read(TC_LINEN_RFID.state, { session: name });
			if (!this.session || this.session.session !== name) return;
			if (data && data.ok !== false && data.session) {
				const changed = data.session.total !== this.session.total;
				this.session = data.session;
				if (changed || data.session.status !== "Draft") this.work.render();
				if (data.session.status !== "Draft") this.session = null;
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
				title: __("No tag session open"),
				reason: __("Tags are only counted in an open tag session."),
				action: __("Choose the linen type, press Start tagging, then read the tags."),
			};
			return work.render();
		}
		const reads = TcLinenRfid.splitReads(text);
		if (!reads.length) return;
		work.send(
			`rfid-scan-${reads.join(",")}`,
			TC_LINEN_RFID.scan,
			{ station: work.station, session: this.session.session, reads },
			(res) => {
				Object.assign(this.session, res.summary || {});
				work.msg = null;
				this.stop();
				this.refresh(); // lấy lại danh sách thẻ cần chú ý
			}
		);
	}

	open() {
		const work = this.work;
		if (!this.form.linen_type) {
			work.msg = {
				tone: "error",
				title: __("Not started yet"),
				reason: __("The linen type is missing."),
				action: __(
					"Choose the linen type the tags are sewn on, then press Start tagging."
				),
			};
			return work.render();
		}
		const args = { station: work.station, purpose: "Tag", linen_type: this.form.linen_type };
		if (this.form.owner_dept) args.owner_dept = this.form.owner_dept;
		work.send("rfid-open", TC_LINEN_RFID.open, args, (res) => {
			this.session = res.session;
			this.last = null;
			work.msg = {
				tone: "info",
				title: __("Tag session {0} is open", [res.session.session]),
				reason: __("Read the tags with the reader. A tag read twice is counted once."),
				action: __("Press Confirm tagging when every piece is read."),
			};
			this.poll();
		});
	}

	confirm() {
		const work = this.work;
		if (!this.session) return;
		const name = this.session.session;
		work.send(
			"rfid-confirm",
			TC_LINEN_RFID.confirm,
			{ station: work.station, session: name },
			(res) => {
				const result = res.result || {};
				this.stop();
				this.session = null;
				this.last = { ...result, linen_type: this.form.linen_type };
				work.msg = {
					tone: "pass",
					title: __("{0} pieces tagged", [result.created || 0]),
					reason: result.existing
						? __("{0} tags were already in use and were left unchanged.", [
								result.existing,
						  ])
						: __("Every new piece is in clean stock with 0 washes."),
					action: __("Start a new session for the next batch."),
				};
			}
		);
	}

	cancel() {
		const work = this.work;
		if (!this.session) return;
		work.send(
			"rfid-cancel",
			TC_LINEN_RFID.cancel,
			{ station: work.station, session: this.session.session },
			() => {
				this.stop();
				this.session = null;
				work.msg = {
					tone: "info",
					title: __("Tag session cancelled"),
					reason: __("No piece was tagged."),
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
			: __("Start a tag session, then read the tags…");
	}

	waitTitle() {
		return __("Tags read in this session");
	}

	// bảng bên phải: số thẻ theo nhóm của phiên đang mở
	waitRows() {
		const session = this.session;
		if (!session) return [];
		const results = session.results || {};
		const tone = { New: "pass", Existing: "warn", "Other Session": "warn" };
		return Object.keys(results).map((key) => ({
			title: __(key, null, "RFID tag result"),
			detail: __("{0} tags", [results[key]]),
			tone: tone[key] || "info",
			text: String(results[key]),
		}));
	}

	html() {
		const work = this.work;
		const types = (this.types || []).map((row) => [row.name, row.name]);
		const departments = this.departments.map((row) => [
			row.name,
			row.department_name || row.name,
		]);
		if (!types.length)
			return `<p class="tcf-empty">${tlrEsc(
				__(
					"No linen type uses RFID yet. Ask the administrator to turn on RFID for a linen type."
				)
			)}</p>`;
		if (!this.session) {
			return `<div class="tlw-row">
					<label class="tlw-field"><span>${tlrEsc(__("Linen type"))}</span>${work.select(
				"rfid",
				"linen_type",
				types,
				this.form.linen_type,
				__("Choose the linen type")
			)}</label>
					<label class="tlw-field"><span>${tlrEsc(__("Owning department"))}</span>${work.select(
				"rfid",
				"owner_dept",
				departments,
				this.form.owner_dept,
				__("Shared linen (no department)")
			)}</label>
				</div>
				<p class="tlw-hint">${tlrEsc(
					__(
						"Each piece gets one tag. A tag already in use, or taken off a retired piece, is never given to a new piece."
					)
				)}</p>
				<div class="tlw-submit"><button type="button" class="tcf-btn tcf-btn-wide" data-tlw="rfid-open"${
					work.busy ? " disabled" : ""
				}>${tlrEsc(__("Start tagging"))}</button></div>`;
		}
		const session = this.session;
		const results = session.results || {};
		const fresh = results.New || 0;
		const warnings = (session.warnings || [])
			.map(
				(row) => `<tr><td><span class="tcf-code">${tlrEsc(row.epc)}</span></td>
					<td>${tlrEsc(__(row.result, null, "RFID tag result"))}</td>
					<td>${tlrEsc(row.linen_type || "")}</td></tr>`
			)
			.join("");
		return `<dl class="tlw-rfid-sum">
				<div><dt>${tlrEsc(__("Session"))}</dt><dd><span class="tcf-code">${tlrEsc(
			session.session
		)}</span></dd></div>
				<div><dt>${tlrEsc(__("Linen type"))}</dt><dd>${tlrEsc(session.linen_type || "")}</dd></div>
				<div><dt>${tlrEsc(__("Owning department"))}</dt><dd>${tlrEsc(
			this.departmentName(session.owner_dept) || __("Shared linen (no department)")
		)}</dd></div>
				<div><dt>${tlrEsc(__("Tags read"))}</dt><dd class="tlw-rfid-num" aria-live="polite">${tlrEsc(
			session.total || 0
		)}</dd></div>
				<div><dt>${tlrEsc(__("New pieces"))}</dt><dd class="tlw-rfid-num">${tlrEsc(fresh)}</dd></div>
				<div><dt>${tlrEsc(__("Already tagged"))}</dt><dd class="tlw-rfid-num">${tlrEsc(
			results.Existing || 0
		)}</dd></div>
			</dl>
			${
				warnings
					? `<h4 class="tlw-sub-title">${tlrEsc(
							__("Tags that will not be tagged")
					  )}</h4><table class="tcf-table tlw-table"><thead><tr><th>${tlrEsc(
							__("EPC")
					  )}</th><th>${tlrEsc(__("Group"))}</th><th>${tlrEsc(
							__("Linen type")
					  )}</th></tr></thead><tbody>${warnings}</tbody></table>`
					: ""
			}
			<div class="tlw-submit tlw-actions">
				<button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="rfid-cancel"${
					work.busy ? " disabled" : ""
				}>${tlrEsc(__("Cancel session"))}</button>
				<button type="button" class="tcf-btn tcf-btn-wide" data-tlw="rfid-confirm"${
					work.busy || !fresh ? " disabled" : ""
				}>${tlrEsc(__("Confirm tagging ({0})", [fresh]))}</button>
			</div>`;
	}
}

window.TcLinenRfid = TcLinenRfid;
