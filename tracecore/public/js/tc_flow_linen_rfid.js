// Khu Giặt là – mục RFID (A-177): Gán thẻ SCR-86 (FEAT-123) và phiên quét Thu gom / Nhập kho sạch / Cấp phát SCR-87
// (FEAT-125), Kiểm kê tủ khoa SCR-87 và Tra cứu món (thay thẻ, ghi hủy) SCR-85, Hao hụt SCR-89 (FEAT-126, FEAT-127).
// Đối tượng con của TcLinenWork: dùng chung phiên thẻ, ô quét đầu màn, khung thông báo và `send` (khóa idempotency theo
// thao tác) của khu Giặt là.
// Chế độ bàn phím (A-177 D9): đầu đọc USB gõ EPC rồi Enter vào ô quét; các EPC gõ liên tiếp gom 300 ms rồi gửi một lần.
// Bộ đếm cập nhật theo sự kiện realtime `tc_rfid_scan` và hỏi lại mỗi 2 giây khi phiên đang mở (D14).

const TC_LINEN_RFID = {
	catalog: "tracecore.v1.linen_rfid.catalog",
	open: "tracecore.v1.linen_rfid.open",
	scan: "tracecore.v1.linen_rfid.scan",
	state: "tracecore.v1.linen_rfid.state",
	confirm: "tracecore.v1.linen_rfid.confirm",
	cancel: "tracecore.v1.linen_rfid.cancel",
	trace: "tracecore.v1.linen_rfid.trace",
	retag: "tracecore.v1.linen_rfid.retag",
	retire: "tracecore.v1.linen_rfid.retire",
	loss: "tracecore.v1.linen_rfid.loss",
};
const TC_LINEN_RFID_PHOTO_EDGE = 1600; // cạnh dài ảnh ghi hủy sau khi thu nhỏ (giới hạn 5 MB của server)
// mục Theo dõi của khu thuộc màn RFID (không mở phiên quét)
const TC_LINEN_RFID_VIEWS = { "rfid-trace": "trace", "rfid-loss": "loss" };
const TC_LINEN_RFID_POLL_MS = 2000;
const TC_LINEN_RFID_BATCH_MS = 300;
const TC_LINEN_RFID_EVENT = "tc_rfid_scan";
// mục của khu → mục đích phiên
const TC_LINEN_RFID_PURPOSE = {
	"rfid-tag": "Tag",
	"rfid-collect": "Collect",
	"rfid-stockin": "Stock In",
	"rfid-issue": "Issue",
	"rfid-inventory": "Inventory",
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
			Inventory: { department: "" },
		};
	}

	// màn Tra cứu món (SCR-85): món đang xem, thao tác đang mở (Thay thẻ / Ghi hủy) và dữ liệu ghi hủy
	static blankLookup() {
		return {
			code: "",
			data: null,
			mode: "",
			reason: "",
			department: "",
			photo: "",
			photoName: "",
		};
	}

	// ngày yyyy-mm-dd theo giờ máy, lùi `days` ngày
	static isoDay(days = 0) {
		const date = new Date();
		date.setDate(date.getDate() - days);
		const pad = (value) => String(value).padStart(2, "0");
		return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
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
		this.picks = { missing: {}, move: {} }; // món người dùng chọn đổi trạng thái khi xác nhận kiểm kê
		this.lookup = TcLinenRfid.blankLookup();
		this.loss = null;
		this.lossForm = { from_date: TcLinenRfid.isoDay(30), to_date: TcLinenRfid.isoDay(0) };
		this.lossText = {}; // chữ đã gõ chưa thành ngày hợp lệ (giữ để người dùng sửa)
	}

	// ô ngày dd/mm/yyyy có mặt nạ dùng chung của trang tc-flow (tc_flow_ksnk_form.js), thay <input type=date>
	// của trình duyệt (hiện mm/dd/yyyy theo ngôn ngữ máy)
	static dateKit() {
		return (typeof window !== "undefined" && window.TcKsnkFormKit) || null;
	}

	lossDateInput(field, value, el, committed) {
		const kit = TcLinenRfid.dateKit();
		if (!kit) {
			this.lossForm[field] = value;
			return;
		}
		let text = String(value || "");
		if (!committed) {
			text = kit.mask("Date", text);
			if (el && text !== el.value) el.value = text;
		}
		const day = kit.fromUser("Date", text);
		if (day) {
			this.lossForm[field] = day;
			delete this.lossText[field];
		} else this.lossText[field] = text;
		if (el && el.setAttribute && (committed || day))
			el.setAttribute("aria-invalid", day ? "false" : "true");
	}

	lossProblems() {
		const labels = { from_date: __("From"), to_date: __("To") };
		return Object.keys(this.lossText).map((field) =>
			__("Type the date {0} as dd/mm/yyyy.", [labels[field] || field])
		);
	}

	get view() {
		return TC_LINEN_RFID_VIEWS[this.work.step] || null;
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
			if (this.view === "loss" && !this.loss) return this.loadLoss();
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
		if (work.state === "ready" && this.view === "loss" && !this.loss) this.loadLoss();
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
		if (this.view === "trace") return this.lookupScan(text);
		if (this.view) return;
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
		} else if (purpose === "Collect" || purpose === "Issue" || purpose === "Inventory") {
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
			if (purpose === "Inventory") this.picks = { missing: {}, move: {} };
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
		} else if (this.purpose === "Inventory") {
			args.mark_missing = this.picked("missing");
			args.move_here = this.picked("move");
		}
		return args;
	}

	// tên món đang được chọn trong nhóm `group` (missing | move)
	picked(group) {
		const picks = this.picks[group] || {};
		return Object.keys(picks)
			.filter((name) => picks[name])
			.sort();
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
			if (purpose !== "Stock In") this.forms[purpose].department = done.department || "";
			this.picks = { missing: {}, move: {} };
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
		if (purpose === "Inventory") {
			const changes = [
				__("{0} pieces matched", [result.matched || 0]),
				result.found ? __("{0} missing pieces found again", [result.found]) : "",
				result.moved_here
					? __("{0} pieces moved to this department", [result.moved_here])
					: "",
				result.marked_missing
					? __("{0} pieces marked suspected missing", [result.marked_missing])
					: "",
			].filter(Boolean);
			const left = result.missing_left || 0;
			return {
				tone: left || result.wrong_department > (result.moved_here || 0) ? "warn" : "pass",
				title: __("Inventory recorded"),
				reason: changes.join(", ") + ".",
				action: left
					? __("{0} pieces were not read and kept their status.", [left])
					: __("Start a new session for the next cupboard."),
			};
		}
		const notes = [];
		if (result.wrong_department)
			notes.push(
				__("{0} pieces belong to another department and were included.", [
					result.wrong_department,
				])
			);
		// `excluded` của server theo nhóm cảnh báo, có cả "Wrong Department" (đã vào phiếu, báo ở dòng trên)
		const excluded = Object.entries(result.excluded || {})
			.filter(([group]) => group !== "Wrong Department")
			.reduce((sum, [, count]) => sum + count, 0);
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

	onClick(action, data = {}) {
		if (action === "rfid-open") return this.open();
		if (action === "rfid-confirm") return this.confirm();
		if (action === "rfid-cancel") return this.cancel();
		if (action === "rfid-pick") return this.togglePick(data.group, data.id);
		if (action === "rfid-pick-all") return this.pickAll(data.group);
		if (action === "rfid-lookup-mode") return this.lookupMode(data.value || "");
		if (action === "rfid-photo") return this.choosePhoto();
		if (action === "rfid-retire") return this.retire();
		if (action === "rfid-loss-load") return this.loadLoss();
	}

	onInput(field, value, el, committed) {
		if (this.view === "trace") {
			if (field === "photo") return committed && el ? this.readPhoto(el) : null;
			if (field === "reason" || field === "department") this.lookup[field] = value;
			return;
		}
		if (this.view === "loss") {
			if (field in this.lossForm) this.lossDateInput(field, value, el, committed);
			return;
		}
		if (field in this.form) this.form[field] = value;
	}

	// ---- kiểm kê tủ khoa (SCR-87, FR-M3-16): chỉ đổi trạng thái món được chọn ----
	togglePick(group, name) {
		if (!this.picks[group] || !name) return;
		this.picks[group][name] = !this.picks[group][name];
		this.work.render();
	}

	pickAll(group) {
		const inventory = (this.session && this.session.inventory) || {};
		const rows = (group === "missing" ? inventory.missing : inventory.wrong) || [];
		const all = rows.length && rows.every((row) => this.picks[group][row.linen_item]);
		this.picks[group] = {};
		if (!all) rows.forEach((row) => (this.picks[group][row.linen_item] = true));
		this.work.render();
	}

	// ---- tra cứu món, thay thẻ, ghi hủy (SCR-85, FR-M3-18, FR-M3-11.2, FR-M3-20) ----
	lookupScan(text) {
		const code = String(text || "").replace(/\s+/g, "");
		if (!code || this.work.busy) return;
		if (this.lookup.mode === "retag" && this.lookup.data) return this.retag(code);
		return this.trace(code);
	}

	offlineMsg() {
		this.work.msg = {
			tone: "error",
			title: __("Not recorded", null, "Linen Workspace"),
			reason: __("The station is offline."),
			action: __("Reconnect, then try again. Nothing was saved."),
		};
		this.work.render();
	}

	async trace(code, keep = null) {
		const work = this.work;
		if (work.host.isOffline()) return this.offlineMsg();
		work.busy = true;
		if (!keep) work.msg = null;
		work.render();
		try {
			const data = await work.read(TC_LINEN_RFID.trace, { code });
			if (!data || data.ok === false) {
				const error = (data && data.error) || {};
				this.lookup = TcLinenRfid.blankLookup();
				work.msg = {
					tone: "error",
					title: error.title || __("Linen piece not found"),
					reason: error.reason || "",
					action: error.action || __("Read the tag again."),
				};
			} else this.lookup = { ...TcLinenRfid.blankLookup(), code, data };
		} catch (error) {
			if (error.sessionEnded) return;
			work.msg = {
				tone: "error",
				title: __("Could not look up the piece"),
				reason: work.host.failureCause(error),
				action: __("Check the connection and try again."),
			};
		} finally {
			work.busy = false;
		}
		if (keep) work.msg = keep;
		work.render();
	}

	lookupMode(mode) {
		if (!this.lookup.data) return;
		this.lookup = { ...this.lookup, mode, reason: "", photo: "", photoName: "" };
		this.work.msg = null;
		this.work.render();
		// Thay thẻ: thẻ mới đọc vào ô quét đầu màn, nên đưa ô quét vào tầm nhìn và focus
		const input =
			mode === "retag" && this.work.body && this.work.body.querySelector("#tlw-scan-input");
		if (input) {
			input.focus({ preventScroll: true });
			if (input.scrollIntoView) input.scrollIntoView({ block: "nearest" });
		}
	}

	retag(epc) {
		const item = this.lookup.data.item;
		this.work.send(
			`rfid-retag-${item.name}-${epc}`,
			TC_LINEN_RFID.retag,
			{ station: this.work.station, item: item.name, epc },
			(res) => {
				const result = res.result || {};
				this.trace(result.epc || item.name, {
					tone: "pass",
					title: __("Tag replaced on {0}", [item.name]),
					reason: __("The old tag {0} can no longer be used.", [result.old_epc || ""]),
					action: __("The piece keeps its whole history."),
				});
			}
		);
	}

	choosePhoto() {
		const input = this.work.body && this.work.body.querySelector("#tlw-rfid-photo");
		if (input) input.click();
	}

	async readPhoto(el) {
		const file = el.files && el.files[0];
		el.value = "";
		if (!file) return;
		try {
			this.lookup.photo = await TcLinenRfid.shrink(file);
			this.lookup.photoName = file.name || "photo.jpg";
			this.work.msg = null;
		} catch (error) {
			this.lookup.photo = "";
			this.work.msg = {
				tone: "error",
				title: __("Photo is not valid"),
				reason: __("The file is not a JPEG, PNG or WebP image."),
				action: __("Take the photo again (JPEG, PNG or WebP, up to 5 MB)."),
			};
		}
		this.work.render();
	}

	// thu nhỏ ảnh chụp (cạnh dài ≤ 1600 px, JPEG) như ảnh bất thường T1; trả base64 không có tiền tố data:
	static shrink(file) {
		return new Promise((resolve, reject) => {
			const url = URL.createObjectURL(file);
			const image = new Image();
			image.onload = () => {
				const scale = Math.min(
					1,
					TC_LINEN_RFID_PHOTO_EDGE / Math.max(image.width, image.height)
				);
				const canvas = document.createElement("canvas");
				canvas.width = Math.max(1, Math.round(image.width * scale));
				canvas.height = Math.max(1, Math.round(image.height * scale));
				canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
				URL.revokeObjectURL(url);
				resolve(canvas.toDataURL("image/jpeg", 0.85).split(",")[1]);
			};
			image.onerror = () => {
				URL.revokeObjectURL(url);
				reject(new Error("unreadable"));
			};
			image.src = url;
		});
	}

	retireProblems() {
		const lookup = this.lookup;
		const item = lookup.data.item;
		const items = [];
		if (!String(lookup.reason || "").trim()) items.push(__("Type the reason for disposal."));
		if (!lookup.photo) items.push(__("Take a photo of the piece."));
		if (!item.last_dept && !item.owner_dept && !lookup.department)
			items.push(__("Choose the department the disposal is counted against."));
		return items;
	}

	retire() {
		const lookup = this.lookup;
		if (!lookup.data) return;
		const problems = this.retireProblems();
		if (problems.length) return this.work.problems(problems);
		const item = lookup.data.item;
		const args = {
			station: this.work.station,
			item: item.name,
			reason: lookup.reason.trim(),
			photo: lookup.photo,
		};
		if (lookup.department) args.department = lookup.department;
		this.work.send(`rfid-retire-${item.name}`, TC_LINEN_RFID.retire, args, (res) => {
			const result = res.result || {};
			this.trace(item.name, {
				tone: "pass",
				title: __("{0} retired", [item.name]),
				reason: __("Disposal {0} records one piece.", [result.issue || ""]),
				action: __("If the tag is read again it shows as retired."),
			});
		});
	}

	// ---- hao hụt RFID theo khoa (SCR-89, FR-M3-19) ----
	async loadLoss() {
		const work = this.work;
		if (work.host.isOffline()) return this.offlineMsg();
		const problems = this.lossProblems();
		if (problems.length) return work.problems(problems);
		work.msg = null; // bỏ thông báo của lần trước (vd ngày sai đã sửa)
		work.busy = true;
		work.render();
		try {
			const data = await work.read(TC_LINEN_RFID.loss, { ...this.lossForm });
			if (!data || data.ok === false) {
				const error = (data && data.error) || {};
				work.msg = {
					tone: "error",
					title: error.title || __("Could not load the report"),
					reason: error.reason || "",
					action: error.action || __("Check the dates and try again."),
				};
			} else this.loss = data.rows || [];
		} catch (error) {
			if (error.sessionEnded) return;
			work.msg = {
				tone: "error",
				title: __("Could not load the report"),
				reason: work.host.failureCause(error),
				action: __("Check the connection and try again."),
			};
		} finally {
			work.busy = false;
		}
		work.render();
	}

	// ---- giao diện ----
	departmentName(name) {
		if (!name) return "";
		const row = this.departments.find((item) => item.name === name);
		return (row && row.department_name) || name;
	}

	placeholder() {
		if (this.view === "trace")
			return this.lookup.mode === "retag"
				? __("Read the new tag for {0}…", [this.lookup.data.item.name])
				: __("Read a tag, or type the EPC or piece code (LI-...)…");
		if (this.view === "loss") return __("Choose the period below…");
		return this.session
			? __("Read tags with the reader, or type an EPC…")
			: __("Start a scan session, then read the tags…");
	}

	waitTitle() {
		if (this.view === "trace") return __("Latest events of this piece");
		if (this.view === "loss") return __("Departments with suspected missing linen");
		return __("Tags read in this session");
	}

	// bảng bên phải: số thẻ theo nhóm của phiên đang mở (Tra cứu: 5 sự kiện gần nhất; Hao hụt: khoa có món thất lạc)
	waitRows() {
		if (this.view === "trace") {
			const events = (this.lookup.data && this.lookup.data.events) || [];
			return events.slice(0, 5).map((row) => ({
				title: __(row.event_type, null, "Linen Item Event"),
				detail: `${this.formatTime(row.event_at)} ${this.departmentName(
					row.department
				)}`.trim(),
				tone:
					row.event_type === "Missing" || row.event_type === "Retire" ? "warn" : "info",
				text: "",
			}));
		}
		if (this.view === "loss")
			return (this.loss || [])
				.filter((row) => row.missing)
				.map((row) => ({
					title: this.departmentName(row.department) || __("No department"),
					detail: __("{0} of {1} pieces", [row.missing, row.items]),
					tone: "warn",
					text: String(row.missing),
				}));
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

	// "2026-12-08 07:05:00.123" → "08/12/2026 07:05" (dd/mm/yyyy, 24 h)
	formatTime(value) {
		const match = String(value || "").match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/);
		return match ? `${match[3]}/${match[2]}/${match[1]} ${match[4]}:${match[5]}` : "";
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
		} else if (purpose === "Inventory") {
			fields = `<label class="tlw-field"><span>${tlrEsc(
				__("Department")
			)}</span>${work.select(
				"rfid",
				"department",
				this.departmentOptions(),
				form.department,
				__("Choose the department")
			)}</label>`;
			hint = __(
				"Read every piece in the department cupboard. Nothing changes until you choose the pieces and confirm."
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
		if (this.view === "trace") return this.traceHtml();
		if (this.view === "loss") return this.lossHtml();
		if (!this.session) return this.startHtml();
		const work = this.work;
		const purpose = this.purpose;
		const session = this.session;
		const results = session.results || {};
		const isTag = purpose === "Tag";
		if (purpose === "Inventory") return this.inventoryHtml();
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

	// nơi món đang ghi nhận (nhóm Thừa / Sai khoa): khoa nếu đang ở khoa, ngược lại trạng thái
	whereText(row) {
		if (
			(row.status === "At Department" || row.status === "Suspected Missing") &&
			row.last_dept
		)
			return this.departmentName(row.last_dept);
		return __(row.status, null, "Linen Item");
	}

	inventoryGroup(key, rows, total, title, hint, pickLabel) {
		if (!rows.length) return "";
		const busy = this.work.busy ? " disabled" : "";
		const picks = this.picks[key];
		const body = rows
			.map((row) => {
				const on = Boolean(picks[row.linen_item]);
				return `<tr><td><button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="rfid-pick"
					data-group="${key}" data-id="${tlrEsc(row.linen_item)}" aria-pressed="${on}"${busy}>${tlrEsc(
					on ? `✓ ${__("Chosen")}` : pickLabel
				)}</button></td>
					<td><span class="tcf-code">${tlrEsc(row.linen_item)}</span></td>
					<td>${tlrEsc(row.linen_type || "")}</td>
					<td>${tlrEsc(
						key === "move"
							? this.whereText(row)
							: this.formatTime(row.last_seen_at) || __("Never read")
					)}</td></tr>`;
			})
			.join("");
		const more =
			total > rows.length
				? `<p class="tlw-hint">${tlrEsc(
						__("Showing {0} of {1} pieces.", [rows.length, total])
				  )}</p>`
				: "";
		return `<h4 class="tlw-sub-title">${tlrEsc(title)} (${tlrEsc(total)})</h4>
			<p class="tlw-hint">${tlrEsc(hint)}</p>
			<div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="rfid-pick-all"
				data-group="${key}"${busy}>${tlrEsc(__("Choose all / none"))}</button></div>
			<table class="tcf-table tlw-table"><thead><tr><th>${tlrEsc(__("Choose"))}</th><th>${tlrEsc(
			__("Piece")
		)}</th><th>${tlrEsc(__("Linen type"))}</th><th>${tlrEsc(
			key === "move" ? __("Recorded at") : __("Last seen")
		)}</th></tr></thead><tbody>${body}</tbody></table>${more}`;
	}

	// Kiểm kê tủ khoa (SCR-87, FR-M3-16): Khớp / Thiếu / Thừa hoặc Sai khoa; trạng thái chỉ đổi theo lựa chọn
	inventoryHtml() {
		const work = this.work;
		const session = this.session;
		const inventory = session.inventory || {};
		const counts = inventory.counts || {};
		const num = (label, value) =>
			`<div><dt>${tlrEsc(label)}</dt><dd class="tlw-rfid-num" aria-live="polite">${tlrEsc(
				value
			)}</dd></div>`;
		const facts = `<div><dt>${tlrEsc(__("Session"))}</dt><dd><span class="tcf-code">${tlrEsc(
			session.session
		)}</span></dd></div>
			<div><dt>${tlrEsc(__("Department"))}</dt><dd>${tlrEsc(
			this.departmentName(session.department)
		)}</dd></div>
			${num(__("Tags read"), session.total || 0)}
			${num(__("Matched"), counts.match || 0)}
			${num(__("Missing", null, "RFID inventory"), counts.missing || 0)}
			${num(__("Extra or wrong department"), counts.wrong || 0)}`;
		const warnings = (session.warnings || [])
			.filter((row) => row.result !== "Wrong Department")
			.map(
				(row) => `<tr><td><span class="tcf-code">${tlrEsc(row.epc)}</span></td>
					<td>${tlrEsc(__(row.result, null, "RFID tag result"))}</td></tr>`
			)
			.join("");
		const chosen = this.picked("missing").length + this.picked("move").length;
		const ready = (counts.match || 0) + (counts.wrong || 0) + this.picked("missing").length;
		return `<dl class="tlw-rfid-sum">${facts}</dl>
			${this.inventoryGroup(
				"missing",
				inventory.missing || [],
				counts.missing || 0,
				__("Missing: recorded at this department, not read"),
				__("Choose the pieces that are really gone: they become suspected missing."),
				__("Mark missing")
			)}
			${this.inventoryGroup(
				"move",
				inventory.wrong || [],
				counts.wrong || 0,
				__("Extra or wrong department: read here, recorded elsewhere"),
				__("Choose the pieces that stay here: they move to this department."),
				__("Move here")
			)}
			${
				warnings
					? `<h4 class="tlw-sub-title">${tlrEsc(
							__("Tags that need attention")
					  )}</h4><table class="tcf-table tlw-table"><thead><tr><th>${tlrEsc(
							__("EPC")
					  )}</th><th>${tlrEsc(
							__("Group")
					  )}</th></tr></thead><tbody>${warnings}</tbody></table>`
					: ""
			}
			<div class="tlw-submit tlw-actions">
				<button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="rfid-cancel"${
					work.busy ? " disabled" : ""
				}>${tlrEsc(__("Cancel session"))}</button>
				<button type="button" class="tcf-btn tcf-btn-wide" data-tlw="rfid-confirm"${
					work.busy || !ready ? " disabled" : ""
				}>${tlrEsc(__("Confirm inventory ({0} changes chosen)", [chosen]))}</button>
			</div>`;
	}

	// Tra cứu món (SCR-85, FR-M3-18): thông tin, nhật ký, Thay thẻ, Ghi hủy
	traceHtml() {
		const work = this.work;
		const lookup = this.lookup;
		if (!lookup.data)
			return `<p class="tcf-empty">${tlrEsc(
				__("Read the tag of a linen piece to see where it is and its history.")
			)}</p>`;
		const item = lookup.data.item;
		const events = lookup.data.events || [];
		const retired = item.status === "Retired";
		const cell = (label, value) => `<div><dt>${tlrEsc(label)}</dt><dd>${value}</dd></div>`;
		const facts = [
			cell(__("Piece"), `<span class="tcf-code">${tlrEsc(item.name)}</span>`),
			cell(__("EPC"), `<span class="tcf-code">${tlrEsc(item.epc)}</span>`),
			cell(__("Linen type"), tlrEsc(item.linen_type)),
			cell(__("Status"), tlrEsc(__(item.status, null, "Linen Item"))),
			cell(__("Department"), tlrEsc(this.departmentName(item.last_dept) || "-")),
			cell(
				__("Owning department"),
				tlrEsc(this.departmentName(item.owner_dept) || __("Shared linen (no department)"))
			),
			cell(
				__("Washes"),
				tlrEsc(
					item.max_wash_cycles
						? __("{0} of {1}", [item.wash_count || 0, item.max_wash_cycles])
						: item.wash_count || 0
				)
			),
			cell(__("Last seen"), tlrEsc(this.formatTime(item.last_seen_at) || "-")),
			item.missed_read ? cell(__("Missed read at collection"), tlrEsc(__("Yes"))) : "",
			retired
				? cell(
						__("Retired"),
						tlrEsc(
							`${this.formatTime(item.retired_at)} · ${item.retired_reason || ""}`
						)
				  )
				: "",
		].join("");
		const history = events.length
			? `<table class="tcf-table tlw-table"><thead><tr><th>${tlrEsc(
					__("Time")
			  )}</th><th>${tlrEsc(__("Event"))}</th><th>${tlrEsc(
					__("Department")
			  )}</th><th>${tlrEsc(__("Details"))}</th></tr></thead><tbody>${events
					.map(
						(row) => `<tr><td>${tlrEsc(this.formatTime(row.event_at))}</td>
							<td>${tlrEsc(__(row.event_type, null, "Linen Item Event"))}</td>
							<td>${tlrEsc(this.departmentName(row.department))}</td>
							<td>${tlrEsc(
								[
									row.old_epc ? __("Old tag {0}", [row.old_epc]) : "",
									row.ref_name || "",
									row.note || "",
								]
									.filter(Boolean)
									.join(" · ")
							)}</td></tr>`
					)
					.join("")}</tbody></table>`
			: `<p class="tcf-empty">${tlrEsc(__("No event yet."))}</p>`;
		const busy = work.busy ? " disabled" : "";
		let actions = "";
		if (retired)
			actions = `<p class="tlw-hint">${tlrEsc(
				__("A retired piece cannot be changed; its tag is never used again.")
			)}</p>`;
		else if (lookup.mode === "retag")
			actions = `<p class="tlw-hint">${tlrEsc(
				__("Read the new tag in the scan box above. The old tag can no longer be used.")
			)}</p>
				<div class="tlw-submit tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary"
					data-tlw="rfid-lookup-mode" data-value=""${busy}>${tlrEsc(__("Cancel"))}</button></div>`;
		else if (lookup.mode === "retire")
			actions = `<div class="tlw-row">
					${work.input("rfid", "reason", lookup.reason, __("Reason for disposal"))}
					${
						item.last_dept || item.owner_dept
							? ""
							: `<label class="tlw-field"><span>${tlrEsc(
									__("Department")
							  )}</span>${work.select(
									"rfid",
									"department",
									this.departmentOptions(),
									lookup.department,
									__("Choose the department")
							  )}</label>`
					}
				</div>
				<input id="tlw-rfid-photo" class="tcf-sr" type="file" accept="image/*" capture="environment"
					data-form="rfid" data-field="photo" tabindex="-1">
				<div class="tlw-actions">
					<button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="rfid-photo"${busy}>${tlrEsc(
				lookup.photo ? __("Take the photo again") : __("Take a photo")
			)}</button>
					<span class="tlw-hint">${tlrEsc(
						lookup.photo ? `✓ ${__("Photo attached")}` : __("No photo yet")
					)}</span>
				</div>
				<div class="tlw-submit tlw-actions">
					<button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="rfid-lookup-mode"
						data-value=""${busy}>${tlrEsc(__("Cancel"))}</button>
					<button type="button" class="tcf-btn tcf-btn-wide" data-tlw="rfid-retire"${busy}>${tlrEsc(
				__("Retire this piece")
			)}</button>
				</div>`;
		else
			actions = `<div class="tlw-submit tlw-actions">
					<button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="rfid-lookup-mode"
						data-value="retag"${busy}>${tlrEsc(__("Replace tag"))}</button>
					<button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="rfid-lookup-mode"
						data-value="retire"${busy}>${tlrEsc(__("Retire piece"))}</button>
				</div>`;
		return `<dl class="tlw-rfid-sum">${facts}</dl>
			${actions}
			<h4 class="tlw-sub-title">${tlrEsc(__("History"))}</h4>
			${history}`;
	}

	// Hao hụt RFID theo khoa (SCR-89, FR-M3-19): bản đầy đủ và Excel ở report Linen RFID Loss
	lossHtml() {
		const work = this.work;
		const form = this.lossForm;
		const kit = TcLinenRfid.dateKit();
		const date = (field, label) => {
			const bad = field in this.lossText;
			const shown = bad
				? this.lossText[field]
				: kit
				? kit.toUser("Date", form[field])
				: form[field];
			return `<label class="tlw-field"><span>${tlrEsc(
				label
			)}</span><input class="tcf-input" type="text" inputmode="numeric" maxlength="10"
				data-form="rfid" data-field="${field}" value="${tlrEsc(shown)}" placeholder="${tlrEsc(
				kit ? kit.placeholder("Date") : ""
			)}" aria-invalid="${bad ? "true" : "false"}"></label>`;
		};
		const filters = `<div class="tlw-row">${date("from_date", __("From"))}${date(
			"to_date",
			__("To")
		)}</div>
			<div class="tlw-submit"><button type="button" class="tcf-btn" data-tlw="rfid-loss-load"${
				work.busy ? " disabled" : ""
			}>${tlrEsc(__("Show"))}</button></div>`;
		if (this.loss === null)
			return `${filters}<p class="tcf-empty">${tlrEsc(__("Loading…"))}</p>`;
		if (!this.loss.length)
			return `${filters}<p class="tcf-empty">${tlrEsc(
				__("No linen piece with an RFID tag yet.")
			)}</p>`;
		const number = (value) => tlrEsc(format_number(value || 0, null, 1));
		const rows = this.loss
			.map(
				(row) => `<tr><td>${tlrEsc(
					this.departmentName(row.department) || __("No department")
				)}</td>
					<td>${tlrEsc(row.items)}</td><td>${tlrEsc(row.missing)}</td><td>${number(row.loss_pct)}</td>
					<td>${tlrEsc(row.missing_in_period)}</td><td>${tlrEsc(row.retired_in_period)}</td>
					<td>${number(row.avg_washes)}</td><td>${tlrEsc(row.near_eol)}</td></tr>`
			)
			.join("");
		const heads = [
			__("Department"),
			__("Pieces in use"),
			__("Suspected missing"),
			__("Loss (%)"),
			__("Missing in period"),
			__("Retired in period"),
			__("Average washes"),
			__("Near end of life"),
		]
			.map((label) => `<th>${tlrEsc(label)}</th>`)
			.join("");
		return `${filters}<table class="tcf-table tlw-table"><thead><tr>${heads}</tr></thead>
			<tbody>${rows}</tbody></table>
			<p class="tlw-hint">${tlrEsc(
				__("The full report with Excel export is Linen RFID Loss on the Desk.")
			)}</p>`;
	}
}

window.TcLinenRfid = TcLinenRfid;
