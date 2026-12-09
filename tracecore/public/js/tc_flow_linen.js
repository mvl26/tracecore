/* global TcFlow, TcLinenRfid */
// FEAT-114 (A-171, AC-114-9, SCR-81): form riêng của ba bước khu Giặt là – Đồ vải trên Page tc-flow, theo đúng mẫu
// người dùng duyệt (docs/design-refs/A-171/demo-do-vai.html). Khung không tự xác thực: phiên thẻ, token, X-TC-Station
// do lớp trạm của khung (host.rpc) gửi, nên quy tắc của RPC trạm (phiên thẻ, năng lực trạm, @idempotent) giữ nguyên.
// Phần đầu là hàm thuần (test trong Node: tracecore/tests/test_tc_flow_linen.py); lớp TcLinenWork dựng form.

const TC_LINEN = {
	catalog: "tracecore.v1.linen.catalog",
	balance: "tracecore.v1.linen.balance",
	collect: "tracecore.v1.linen.collect",
	issue: "tracecore.v1.linen.issue",
	context: "tracecore.v1.laundry.context",
	start: "tracecore.v1.laundry.start",
	complete: "tracecore.v1.laundry.complete",
};
const TC_LINEN_TOLERANCE = 0.15; // FR-M3-01.4: lệch quá 15 % so với kg quy đổi thì cần ghi chú
const TC_LINEN_PAD = { width: 480, height: 160 }; // khung ký cảm ứng (điểm ảnh của canvas)

const TcFlowLinen = {
	// "12,5" hoặc "12.5" → 12.5; rỗng, âm, chữ → null
	num(text) {
		const value = String(text == null ? "" : text)
			.trim()
			.replace(",", ".");
		if (!value || !/^\d+(\.\d+)?$/.test(value)) return null;
		return Number(value);
	},

	// 12.5 → "12,5"; tối đa `digits` chữ số lẻ, bỏ số 0 thừa
	fmt(value, digits = 3) {
		if (value == null || value === "" || !Number.isFinite(Number(value))) return "";
		const scale = Math.pow(10, digits);
		return String(Math.round(Number(value) * scale) / scale).replace(".", ",");
	},

	// quy đổi theo khối lượng chuẩn/chiếc (FR-M3-01.3): thiếu một trong hai thì tính từ cái còn lại
	convert(std, qty, kg) {
		if (qty != null && kg == null && std > 0)
			return { qty, kg: Math.round(qty * std * 1000) / 1000, converted: "kg" };
		if (kg != null && qty == null && std > 0)
			return { qty: Math.round(kg / std), kg, converted: "qty" };
		return { qty, kg, converted: null };
	},

	overTolerance(std, qty, kg) {
		if (!std || !qty || kg == null) return false;
		const expected = std * qty;
		return Math.round((Math.abs(kg - expected) / expected) * 1e9) / 1e9 > TC_LINEN_TOLERANCE;
	},

	typeOf(types, name) {
		return (types || []).find((row) => row.name === name) || null;
	},

	// ---- Thu gom đồ bẩn (UC-16) ----
	blankLine(id, type = "") {
		return {
			id: String(id),
			type,
			qty: "",
			kg: "",
			source: "",
			confirmed: false,
			inf: true,
			note: "",
		};
	},

	blankCollect() {
		return {
			department: "",
			delivered_by: "",
			cart: false,
			total_kg: "",
			note: "",
			lines: [],
			seq: 0,
		};
	},

	// quét hoặc gõ tên loại đồ vải: thêm dòng loại đó, trả tên loại hoặc null nếu không có
	addType(form, types, text) {
		const wanted = String(text || "")
			.trim()
			.toLowerCase();
		const type = (types || []).find((row) => String(row.name).toLowerCase() === wanted);
		if (!type) return null;
		form.seq += 1;
		form.lines.push(TcFlowLinen.blankLine(form.seq, type.name));
		return type.name;
	},

	filled(lines) {
		return (lines || []).filter((line) => line.type || line.qty || line.kg);
	},

	collectProblems(form, types) {
		const L = TcFlowLinen;
		const items = [];
		if (!form.department) items.push(__("Choose the department."));
		if (!String(form.delivered_by || "").trim())
			items.push(__("Type the name of the person who hands the linen over."));
		const lines = L.filled(form.lines);
		if (!lines.length) items.push(__("Add at least one linen type with pieces or weight."));
		if (form.cart && !(L.num(form.total_kg) > 0))
			items.push(__("Enter the total weight of the cart."));
		for (const line of lines) {
			const type = L.typeOf(types, line.type);
			if (!type) {
				items.push(__("Choose a linen type for every line."));
				continue;
			}
			const qty = L.num(line.qty);
			const kg = L.num(line.kg);
			if (form.cart) {
				if (!qty) items.push(__("Enter the pieces of {0}.", [type.name]));
				continue;
			}
			if (!qty && kg == null)
				items.push(__("Enter the pieces or the weight of {0}.", [type.name]));
			if (line.source === "Manual" && kg != null && !line.confirmed)
				items.push(__("Confirm the typed weight of {0}.", [type.name]));
			if (L.overTolerance(type.std_weight_kg, qty, kg) && !String(line.note || "").trim())
				items.push(
					__("{0}: the weight differs by more than 15 %, enter a note.", [type.name])
				);
		}
		return items;
	},

	collectPayload(form, station) {
		const L = TcFlowLinen;
		const lines = L.filled(form.lines).map((line) => {
			const row = { linen_type: line.type, contaminated: line.inf ? 1 : 0 };
			const qty = L.num(line.qty);
			const kg = L.num(line.kg);
			if (qty) row.qty = qty;
			if (!form.cart && kg != null) {
				row.weight_kg = kg;
				row.weight_source = line.source === "Scale" ? "Scale" : "Manual";
			}
			if (String(line.note || "").trim()) row.variance_note = line.note.trim();
			return row;
		});
		const args = {
			station,
			department: form.department,
			delivered_by: String(form.delivered_by || "").trim(),
			lines,
		};
		if (String(form.note || "").trim()) args.note = form.note.trim();
		if (form.cart) args.total_kg = L.num(form.total_kg);
		return args;
	},

	// ---- Lô giặt (UC-17) ----
	blankStart(redo) {
		return {
			batch_type: "In-house",
			contaminated: redo ? Boolean(redo.contaminated) : true,
			equipment: "",
			program: "",
			kg: redo ? TcFlowLinen.fmt(redo.weight_kg) : "",
			vendor: "",
			price: "",
			chemicals: [],
			redo_of: redo ? redo.name : "",
			note: "",
		};
	},

	// hóa chất theo định mức chương trình: qty_per_kg × kg + qty_per_load (FR-M3-09)
	chemicalsFor(program, kg) {
		return ((program && program.norms) || []).map((row) => ({
			item: row.item,
			qty: TcFlowLinen.fmt(
				(Number(row.qty_per_kg) || 0) * (Number(kg) || 0) + (Number(row.qty_per_load) || 0)
			),
		}));
	},

	startProblems(form) {
		const items = [];
		if (form.batch_type === "Outsourced") {
			if (!String(form.vendor || "").trim()) items.push(__("Type the outsourced laundry."));
			if (!(TcFlowLinen.num(form.price) > 0)) items.push(__("Enter the price per kg."));
		} else {
			if (!form.equipment) items.push(__("Choose a washer that is ready."));
			if (!form.program) items.push(__("Choose the wash program."));
		}
		if (!(TcFlowLinen.num(form.kg) > 0)) items.push(__("Enter the load weight in kg."));
		return items;
	},

	startPayload(form, station) {
		const L = TcFlowLinen;
		const args = {
			station,
			batch_type: form.batch_type,
			loads: [{ kg: L.num(form.kg), contaminated: form.contaminated ? 1 : 0 }],
		};
		if (form.batch_type === "Outsourced") {
			args.vendor = form.vendor.trim();
			args.price_per_kg = L.num(form.price);
		} else {
			args.equipment = form.equipment;
			args.program = form.program;
			args.chemicals = form.chemicals
				.filter((row) => row.item)
				.map((row) => ({ item: row.item, qty: L.num(row.qty) || 0 }));
		}
		if (form.redo_of) args.redo_of = form.redo_of;
		if (String(form.note || "").trim()) args.note = form.note.trim();
		return args;
	},

	blankFinish(batch = "") {
		return {
			batch,
			dryer: "",
			dry_program: "",
			dry_temp: "",
			dry_minutes: "",
			actual_kwh: "",
			actual_water: "",
			deviation_reason: "",
			clean_ok: "",
			dry_ok: "",
			note: "",
		};
	},

	running(ctx, name) {
		return ((ctx && ctx.running) || []).find((row) => row.name === name) || null;
	},

	// lệch định mức quá ngưỡng (mặc định 10 %, FR-M3-09.1) thì phải có lý do
	overNorm(norm, actual, percent) {
		if (!norm || actual == null) return false;
		return (Math.abs(actual - norm) / norm) * 100 > (Number(percent) || 10);
	},

	finishProblems(finish, ctx) {
		const L = TcFlowLinen;
		const items = [];
		const batch = L.running(ctx, finish.batch);
		if (!finish.batch) items.push(__("Choose the running batch."));
		if (!batch || batch.batch_type !== "Outsourced") {
			if (!finish.dryer) items.push(__("Choose the dryer."));
			if (!(L.num(finish.dry_temp) > 0))
				items.push(__("Enter the drying temperature in C."));
			if (!(L.num(finish.dry_minutes) > 0))
				items.push(__("Enter the drying time in minutes."));
			const percent = ctx && ctx.deviation_percent;
			const over =
				(batch && L.overNorm(batch.norm_kwh, L.num(finish.actual_kwh), percent)) ||
				(batch && L.overNorm(batch.norm_water_l, L.num(finish.actual_water), percent));
			if (over && !String(finish.deviation_reason || "").trim())
				items.push(
					__("Actual use differs from the norm by more than {0} %, enter the reason.", [
						percent || 10,
					])
				);
		}
		if (finish.clean_ok === "") items.push(__("Record whether the linen is clean."));
		if (finish.dry_ok === "") items.push(__("Record whether the linen is dry."));
		return items;
	},

	finishPayload(finish, station) {
		const L = TcFlowLinen;
		const args = {
			station,
			batch: finish.batch,
			clean_ok: Number(finish.clean_ok),
			dry_ok: Number(finish.dry_ok),
		};
		if (finish.dryer) {
			args.dryer = finish.dryer;
			args.dry_temp_c = L.num(finish.dry_temp);
			args.dry_minutes = L.num(finish.dry_minutes);
			if (finish.dry_program) args.dry_program = finish.dry_program;
			if (L.num(finish.actual_kwh) != null) args.actual_kwh = L.num(finish.actual_kwh);
			if (L.num(finish.actual_water) != null)
				args.actual_water_l = L.num(finish.actual_water);
			if (String(finish.deviation_reason || "").trim())
				args.deviation_reason = finish.deviation_reason.trim();
		}
		if (String(finish.note || "").trim()) args.note = finish.note.trim();
		return args;
	},

	// ---- Cấp phát (UC-18) ----
	blankIssue() {
		return { kind: "Return", department: "", qty: {}, note: "", method: "Card", card: "" };
	},

	// dòng bảng cấp phát: vượt tối đa = tồn khoa + số cấp - max (chỉ cảnh báo, FR-M3-05.2)
	issueRows(balance, qty, types) {
		const L = TcFlowLinen;
		return (balance || []).map((row) => {
			const count = L.num((qty || {})[row.linen_type]) || 0;
			const type = L.typeOf(types, row.linen_type);
			const over =
				row.max_qty != null && count ? Math.max(0, row.stock + count - row.max_qty) : 0;
			return {
				type: row.linen_type,
				unreturned: row.unreturned,
				stock: row.stock,
				min: row.min_qty,
				max: row.max_qty,
				count,
				kg: type ? L.fmt(count * type.std_weight_kg) : "",
				over,
				below: row.min_qty != null && row.stock < row.min_qty,
			};
		});
	},

	issueLines(form) {
		return Object.entries(form.qty || {})
			.map(([type, value]) => ({ linen_type: type, qty: TcFlowLinen.num(value) }))
			.filter((row) => row.qty > 0);
	},

	issueProblems(form) {
		const items = [];
		if (!form.department) items.push(__("Choose the department."));
		if (!TcFlowLinen.issueLines(form).length) items.push(__("Enter the pieces to issue."));
		if (!String(form.card || "").trim())
			items.push(__("The receiver scans the employee card."));
		return items;
	},

	issuePayload(form, station, signature) {
		const args = {
			station,
			department: form.department,
			kind: form.kind,
			recipient_card: String(form.card || "").trim(),
			sign_method: form.method,
			lines: TcFlowLinen.issueLines(form),
		};
		if (signature) args.signature = signature;
		if (String(form.note || "").trim()) args.note = form.note.trim();
		return args;
	},

	// Khóa X-Idempotency-Key và client_ts theo từng thao tác: gửi lại đúng nội dung cũ (mất mạng) thì giữ nguyên khóa
	// và giờ máy; nội dung đổi hoặc đã ghi xong thì khóa mới.
	Attempts: class {
		constructor(keyFn, tsFn) {
			this.keyFn = keyFn;
			this.tsFn = tsFn;
			this.open = {};
		}

		body(op, args) {
			const sign = JSON.stringify(args);
			const last = this.open[op];
			if (last && last.sign === sign) return last.out;
			const out = { key: this.keyFn(), args: { ...args, client_ts: this.tsFn() } };
			this.open[op] = { sign, out };
			return out;
		}

		done(op) {
			delete this.open[op];
		}
	},
};

function tlwEsc(value) {
	return frappe.utils.escape_html(value == null ? "" : String(value));
}

// Thân ba bước của khu Giặt là: dựng form vào `body`, ghi qua `page.host.rpc` (phiên thẻ của trạm trong khung).
class TcLinenWork {
	constructor(page, body) {
		this.page = page;
		this.body = body;
		this.types = null; // catalog: loại đồ vải
		this.departments = [];
		this.ctx = null; // laundry.context
		this.balance = null;
		this.state = "idle";
		this.msg = null;
		this.busy = false;
		this.collect = TcFlowLinen.blankCollect();
		this.laundryMode = "start";
		this.start = TcFlowLinen.blankStart();
		this.finish = TcFlowLinen.blankFinish();
		this.issue = TcFlowLinen.blankIssue();
		this.strokes = 0;
		this.rfid = new TcLinenRfid(this); // mục RFID của khu (A-177, SCR-86)
		this.attempts = new TcFlowLinen.Attempts(
			() => TcFlow.uuid(),
			() => TcFlow.clientTs()
		);
		body.addEventListener("click", (event) => this.onClick(event));
		body.addEventListener("input", (event) => this.onInput(event, false));
		body.addEventListener("change", (event) => this.onInput(event, true));
		body.addEventListener("submit", (event) => this.onSubmit(event));
	}

	get host() {
		return this.page.host;
	}

	get station() {
		return this.host && this.host.station;
	}

	get step() {
		return this.page.linenStep;
	}

	get ready() {
		return Boolean(this.host && this.host.session);
	}

	// phiên thẻ mới: bỏ dữ liệu của người trước
	reset() {
		this.types = null;
		this.ctx = null;
		this.balance = null;
		this.msg = null;
		this.collect = TcFlowLinen.blankCollect();
		this.start = TcFlowLinen.blankStart();
		this.finish = TcFlowLinen.blankFinish();
		this.issue = TcFlowLinen.blankIssue();
		this.laundryMode = "start";
		this.rfid.reset();
	}

	async read(method, args) {
		return this.host.rpcRead(method, {
			station: this.station,
			client_ts: TcFlow.clientTs(),
			...args,
		});
	}

	async load() {
		if (!this.ready) return this.render();
		if (TcLinenRfid.owns(this.step)) return this.rfid.load();
		try {
			if (!this.types) {
				this.state = "loading";
				this.render();
				const data = await this.read(TC_LINEN.catalog, {});
				if (data && data.ok === false)
					throw Object.assign(new Error("rejected"), { result: data });
				this.types = (data && data.types) || [];
				this.departments = (data && data.departments) || [];
			}
			if (this.step === "laundry" && !this.ctx) {
				this.state = "loading";
				this.render();
				const data = await this.read(TC_LINEN.context, {});
				if (data && data.ok === false)
					throw Object.assign(new Error("rejected"), { result: data });
				this.ctx = data || {};
			}
			this.state = "ready";
		} catch (error) {
			if (error.sessionEnded) return;
			this.state = "error";
			this.loadError = this.host.failureCause(error, error.result);
		}
		this.render();
	}

	async loadBalance() {
		const department = this.issue.department;
		this.balance = null;
		if (!department) return this.render();
		this.render();
		try {
			const data = await this.read(TC_LINEN.balance, { department });
			if (department !== this.issue.department) return;
			this.balance = (data && data.balance) || [];
		} catch (error) {
			if (error.sessionEnded) return;
			this.msg = {
				tone: "error",
				title: __("Could not load the department balance"),
				reason: this.host.failureCause(error),
				action: __("Check the connection and choose the department again."),
			};
		}
		this.render();
	}

	// ---- ghi ----
	async send(op, method, args, onDone) {
		if (this.busy) return;
		if (this.host.isOffline()) {
			this.msg = {
				tone: "error",
				title: __("Not recorded", null, "Linen Workspace"),
				reason: __("The station is offline."),
				action: __("Reconnect, then record again. Nothing was saved."),
			};
			return this.render();
		}
		const { key, args: body } = this.attempts.body(op, args);
		this.busy = true;
		this.msg = null;
		this.render();
		try {
			const res = await this.host.rpc(method, body, key);
			this.busy = false;
			if (!res || res.ok === false) {
				this.attempts.done(op);
				const error = (res && res.error) || {};
				this.msg = {
					tone: "error",
					title: error.title || __("Not recorded", null, "Linen Workspace"),
					reason: error.reason || "",
					action: error.action || __("Fix the values, then record again."),
					items: error.items,
				};
			} else {
				this.attempts.done(op);
				onDone(res);
				this.page.loadLinenBoard();
			}
		} catch (error) {
			this.busy = false;
			if (error.sessionEnded) return;
			// khóa giữ nguyên: bấm lại gửi đúng nội dung cũ, máy chủ không ghi hai lần
			this.msg = {
				tone: "error",
				title: __("Not sure it was recorded"),
				reason: this.host.failureCause(error),
				action: __(
					"Press the button again: the same request is sent, nothing is recorded twice."
				),
			};
		}
		this.render();
	}

	problems(items) {
		this.msg = {
			tone: "error",
			title: __("Not recorded yet", null, "Linen Workspace"),
			reason: __("Some values are missing or need confirmation."),
			items,
			action: __("Fix the values, then press the button again."),
		};
		this.render();
	}

	recordCollect() {
		const items = TcFlowLinen.collectProblems(this.collect, this.types);
		if (items.length) return this.problems(items);
		this.send(
			"collect",
			TC_LINEN.collect,
			TcFlowLinen.collectPayload(this.collect, this.station),
			(res) => {
				const done = res.collection || {};
				this.msg = {
					tone: "pass",
					title: __("Collection {0} recorded", [done.collection]),
					reason: __("{0} pieces · {1} kg", [
						done.total_qty,
						TcFlowLinen.fmt(done.total_weight_kg),
					]),
					print: {
						doctype: "Linen Collection",
						name: done.collection,
						format: "TC Linen Receipt",
					},
					next: "laundry",
				};
				this.collect = TcFlowLinen.blankCollect();
			}
		);
	}

	startBatch() {
		const items = TcFlowLinen.startProblems(this.start);
		if (items.length) return this.problems(items);
		this.send(
			"start",
			TC_LINEN.start,
			TcFlowLinen.startPayload(this.start, this.station),
			(res) => {
				const batch = res.batch || {};
				this.msg = {
					tone: "pass",
					title: __("Batch {0} started", [batch.name]),
					reason: __("{0} kg is washing.", [TcFlowLinen.fmt(batch.weight_kg)]),
					action: __("When washing and drying are done, choose Complete batch."),
				};
				this.start = TcFlowLinen.blankStart();
				this.ctx = null;
				this.load();
			}
		);
	}

	completeBatch() {
		const items = TcFlowLinen.finishProblems(this.finish, this.ctx);
		if (items.length) return this.problems(items);
		const running = TcFlowLinen.running(this.ctx, this.finish.batch);
		this.send(
			"complete",
			TC_LINEN.complete,
			TcFlowLinen.finishPayload(this.finish, this.station),
			(res) => {
				const batch = res.batch || {};
				const failed = batch.status === "Failed";
				this.msg = {
					tone: failed ? "warn" : "pass",
					title: failed
						? __("Batch {0} recorded as Failed", [batch.name])
						: __("Batch {0} passed", [batch.name]),
					reason: __("Chemicals deducted · cost {0} · {1} per kg", [
						TcFlow.vnd(batch.cost_total),
						TcFlow.vnd(batch.cost_per_kg),
					]),
					redo: failed ? { ...(running || {}), ...batch } : null,
					next: failed ? null : "issue",
				};
				this.finish = TcFlowLinen.blankFinish();
				this.ctx = null;
				this.load();
			}
		);
	}

	recordIssue() {
		const items = TcFlowLinen.issueProblems(this.issue);
		if (this.issue.method === "Touch" && this.strokes < 1)
			items.push(__("The receiver signs in the box."));
		if (items.length) return this.problems(items);
		const pad = this.body.querySelector(".tlw-pad");
		const signature = this.issue.method === "Touch" && pad ? pad.toDataURL("image/png") : null;
		this.send(
			"issue",
			TC_LINEN.issue,
			TcFlowLinen.issuePayload(this.issue, this.station, signature),
			(res) => {
				const done = res.issue || {};
				this.msg = {
					tone: "pass",
					title: __("Linen issue {0} recorded", [done.issue]),
					reason: __("{0} pieces to {1}, received by {2}", [
						done.total_qty,
						this.departmentName(done.department),
						done.recipient_name || done.recipient || "",
					]),
					print: {
						doctype: "Linen Issue",
						name: done.issue,
						format: "TC Linen Issue Receipt",
					},
				};
				const department = this.issue.department;
				this.issue = { ...TcFlowLinen.blankIssue(), department };
				this.balance = done.balance || this.balance;
				this.strokes = 0;
			}
		);
	}

	print(target) {
		const query = new URLSearchParams({
			doctype: target.doctype,
			name: target.name,
			format: target.format,
			trigger_print: "1",
			no_letterhead: "1",
		});
		window.open(`/printview?${query}`, "_blank", "noopener");
	}

	async weigh(id) {
		const line = this.collect.lines.find((row) => row.id === id);
		const reader = TcFlow.weighLine && TcFlow.weighLine();
		const result = reader ? await reader.read() : { ok: false };
		if (!line) return;
		if (result.ok) {
			line.kg = TcFlowLinen.fmt(result.kg);
			line.source = "Scale";
			line.confirmed = false;
		} else {
			this.msg = {
				tone: "warn",
				title: __("The scale did not answer"),
				reason: __("Type the weight by hand and tick the confirmation."),
				action: "",
			};
		}
		this.render();
	}

	// ---- ô quét đầu màn: tên loại đồ vải (thu gom), mã máy (lô giặt), thẻ người nhận (cấp phát) ----
	scan(raw) {
		const text = String(raw || "").trim();
		if (!text) return;
		if (TcLinenRfid.owns(this.step)) return this.rfid.scan(text);
		if (this.step === "collect") {
			if (!TcFlowLinen.addType(this.collect, this.types, text))
				this.msg = {
					tone: "error",
					title: __("Not a linen type"),
					reason: __("{0} is not an active linen type.", [text]),
					action: __(
						"Scan or type the name of a linen type, or choose it in the table."
					),
				};
			else this.msg = null;
		} else if (this.step === "laundry") {
			const washer = ((this.ctx && this.ctx.washers) || []).find(
				(row) => row.name.toLowerCase() === text.toLowerCase()
			);
			if (washer) {
				this.start.batch_type = "In-house";
				this.start.equipment = washer.name;
				this.start.program = "";
				this.msg = null;
			} else
				this.msg = {
					tone: "error",
					title: __("Washer not available"),
					reason: __("{0} is not a washer that is ready.", [text]),
					action: __("Scan a washer that is ready, or choose it below."),
				};
		} else if (this.step === "issue") {
			this.issue.card = text;
			this.msg = null;
		}
		this.render();
	}

	// ---- sự kiện ----
	onSubmit(event) {
		if (!event.target.classList.contains("tlw-scan")) return;
		event.preventDefault();
		const input = event.target.querySelector("input");
		const value = input.value;
		input.value = "";
		this.scan(value);
	}

	onClick(event) {
		const button = event.target.closest("[data-tlw]");
		if (!button || button.disabled) return;
		const action = button.dataset.tlw;
		const value = button.dataset.value;
		const id = button.dataset.id;
		if (action.startsWith("rfid-")) return this.rfid.onClick(action, button.dataset);
		if (action === "seg") {
			this.setField(button.dataset.form, button.dataset.field, value);
			return this.render();
		}
		if (action === "add-line") {
			this.collect.seq += 1;
			this.collect.lines.push(TcFlowLinen.blankLine(this.collect.seq));
		} else if (action === "remove-line")
			this.collect.lines = this.collect.lines.filter((line) => line.id !== id);
		else if (action === "inf") {
			const line = this.collect.lines.find((row) => row.id === id);
			if (line) line.inf = !line.inf;
		} else if (action === "weigh") return this.weigh(id);
		else if (action === "record-collect") return this.recordCollect();
		else if (action === "washer") {
			this.start.equipment = value;
			this.start.program = "";
			this.start.chemicals = [];
		} else if (action === "start") return this.startBatch();
		else if (action === "pick-batch") this.pickBatch(value);
		else if (action === "complete") return this.completeBatch();
		else if (action === "redo") {
			const redo = this.msg && this.msg.redo;
			this.start = TcFlowLinen.blankStart(redo);
			this.laundryMode = "start";
			this.msg = null;
		} else if (action === "record-issue") return this.recordIssue();
		else if (action === "clear-pad") this.clearPad();
		else if (action === "print" && this.msg && this.msg.print)
			return this.print(this.msg.print);
		else if (action === "next" && this.msg && this.msg.next) {
			const next = this.msg.next;
			this.msg = null;
			return this.page.setLinenStep(next);
		} else if (action === "retry-load") return this.load();
		else return;
		this.render();
	}

	setField(form, field, value) {
		if (form === "rfid") return this.rfid.onInput(field, value);
		if (form === "laundry") {
			this.laundryMode = value;
			this.msg = null;
			return;
		}
		const target = {
			collect: this.collect,
			start: this.start,
			finish: this.finish,
			issue: this.issue,
		}[form];
		if (!target) return;
		if (field === "cart") target.cart = value === "1";
		else if (field === "contaminated") target.contaminated = value === "1";
		else target[field] = value;
		if (form === "issue" && field === "method") this.strokes = 0;
	}

	pickBatch(name) {
		const row = TcFlowLinen.running(this.ctx, name);
		this.finish = TcFlowLinen.blankFinish(name);
		if (row && row.dryer) this.finish.dryer = row.dryer;
		if (row && row.dry_program) this.pickDryProgram(row.dry_program);
	}

	pickDryProgram(name) {
		this.finish.dry_program = name;
		const program = ((this.ctx && this.ctx.dry_programs) || []).find(
			(row) => row.name === name
		);
		if (program) {
			if (program.temperature) this.finish.dry_temp = String(program.temperature);
			if (program.duration_min) this.finish.dry_minutes = String(program.duration_min);
		}
	}

	onInput(event, committed) {
		const el = event.target;
		const form = el.dataset && el.dataset.form;
		const field = el.dataset && el.dataset.field;
		if (!form || !field) return;
		const value = el.type === "checkbox" ? el.checked : el.value;
		if (form === "rfid") return this.rfid.onInput(field, value, el, committed);
		if (form === "line") {
			const line = this.collect.lines.find((row) => row.id === el.dataset.id);
			if (!line) return;
			if (field === "kg") {
				line.kg = value;
				line.source = value ? "Manual" : "";
				line.confirmed = false;
			} else line[field] = value;
		} else if (form === "qty") this.issue.qty[el.dataset.type] = value;
		else if (form === "chem") {
			const row = this.start.chemicals[Number(el.dataset.index)];
			if (row) row.qty = value;
		} else {
			const target = {
				collect: this.collect,
				start: this.start,
				finish: this.finish,
				issue: this.issue,
			}[form];
			if (!target) return;
			target[field] = value;
		}
		if (!committed) return;
		if (form === "start" && (field === "program" || field === "kg")) {
			const program = ((this.ctx && this.ctx.programs) || []).find(
				(row) => row.name === this.start.program
			);
			this.start.chemicals = TcFlowLinen.chemicalsFor(
				program,
				TcFlowLinen.num(this.start.kg)
			);
		}
		if (form === "finish" && field === "batch") this.pickBatch(value);
		if (form === "finish" && field === "dry_program") this.pickDryProgram(value);
		if (form === "issue" && field === "department") return this.loadBalance();
		this.render();
	}

	// ---- ký cảm ứng ----
	bindPad() {
		const pad = this.body.querySelector(".tlw-pad");
		if (!pad || pad.dataset.bound) return;
		pad.dataset.bound = "1";
		const ctx = pad.getContext("2d");
		ctx.lineWidth = 2;
		ctx.lineCap = "round";
		ctx.strokeStyle = getComputedStyle(pad).color;
		let drawing = false;
		const at = (event) => {
			const box = pad.getBoundingClientRect();
			return [
				((event.clientX - box.left) * pad.width) / box.width,
				((event.clientY - box.top) * pad.height) / box.height,
			];
		};
		pad.addEventListener("pointerdown", (event) => {
			drawing = true;
			pad.setPointerCapture(event.pointerId);
			ctx.beginPath();
			ctx.moveTo(...at(event));
		});
		pad.addEventListener("pointermove", (event) => {
			if (!drawing) return;
			ctx.lineTo(...at(event));
			ctx.stroke();
		});
		const stop = () => {
			if (drawing) this.strokes += 1;
			drawing = false;
		};
		pad.addEventListener("pointerup", stop);
		pad.addEventListener("pointercancel", stop);
	}

	clearPad() {
		const pad = this.body.querySelector(".tlw-pad");
		if (pad) pad.getContext("2d").clearRect(0, 0, pad.width, pad.height);
		this.strokes = 0;
	}

	// ---- render ----
	departmentName(name) {
		const row = this.departments.find((item) => item.name === name);
		return (row && row.department_name) || name || "";
	}

	seg(form, field, options, current) {
		return `<div class="tlw-seg" role="group">${options
			.map(
				([
					value,
					label,
				]) => `<button type="button" data-tlw="seg" data-form="${form}" data-field="${field}"
					data-value="${tlwEsc(value)}" aria-pressed="${String(value) === String(current)}">${tlwEsc(
					label
				)}</button>`
			)
			.join("")}</div>`;
	}

	select(form, field, options, current, placeholder) {
		return `<select class="tcf-select" data-form="${form}" data-field="${field}">
			<option value="">${tlwEsc(placeholder)}</option>
			${options
				.map(
					([value, label]) =>
						`<option value="${tlwEsc(value)}"${
							value === current ? " selected" : ""
						}>${tlwEsc(label)}</option>`
				)
				.join("")}</select>`;
	}

	input(form, field, value, label, extra = "") {
		return `<label class="tlw-field"><span>${tlwEsc(
			label
		)}</span><input class="tcf-input" type="text"
			data-form="${form}" data-field="${field}" value="${tlwEsc(value)}" ${extra}></label>`;
	}

	msgHtml() {
		const msg = this.msg;
		if (!msg) return "";
		const items = (msg.items || []).length
			? `<ul>${msg.items.map((item) => `<li>${tlwEsc(item)}</li>`).join("")}</ul>`
			: "";
		const buttons = [
			msg.print
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="print">${tlwEsc(
						__("Print receipt")
				  )}</button>`
				: "",
			msg.redo
				? `<button type="button" class="tcf-btn" data-tlw="redo">${tlwEsc(
						__("Wash this batch again")
				  )}</button>`
				: "",
			msg.next
				? `<button type="button" class="tcf-btn" data-tlw="next">${tlwEsc(
						__("Go to step: {0}", [__(TcFlow.linenStep(msg.next).label)])
				  )} →</button>`
				: "",
		].join("");
		const role = msg.tone === "error" ? "alert" : "status";
		return `<div class="tlw-msg" data-tone="${msg.tone}" role="${role}">
			<p class="tlw-msg-title">${msg.tone === "pass" ? "✓ " : ""}${tlwEsc(msg.title)}</p>
			${
				msg.reason
					? `<p>${
							msg.tone === "error"
								? tlwEsc(__("Reason", null, "Linen Workspace")) + ": "
								: ""
					  }${tlwEsc(msg.reason)}</p>`
					: ""
			}
			${items}
			${
				msg.action
					? `<p>${
							msg.tone === "error"
								? tlwEsc(__("Action", null, "Linen Workspace")) + ": "
								: ""
					  }${tlwEsc(msg.action)}</p>`
					: ""
			}
			${buttons ? `<div class="tlw-actions">${buttons}</div>` : ""}</div>`;
	}

	scanPlaceholder() {
		if (TcLinenRfid.owns(this.step)) return this.rfid.placeholder();
		if (this.step === "laundry") return __("Scan a washer code…");
		if (this.step === "issue") return __("Receiver scans the employee card…");
		return __("Scan or type a linen type to add a line…");
	}

	render() {
		const body = this.body;
		if (!body) return;
		const linen = this.page.mode() === "linen" && this.step !== "reconcile";
		body.hidden = !linen;
		if (!linen) return;
		const step = TcFlow.linenStep(this.step);
		const hand = `<div class="tcf-linen-hand">${this.page.linenHandHtml(step)}</div>`;
		if (!this.ready) {
			body.innerHTML = `${hand}<p class="tcf-empty">${tlwEsc(
				__("Scan your employee card in the box above to start.")
			)}</p>`;
			return;
		}
		const scan = `<form class="tlw-scan" autocomplete="off">
			<label class="tcf-sr" for="tlw-scan-input">${tlwEsc(__("Scan"))}</label>
			<input id="tlw-scan-input" class="tcf-scan-input" type="text" autocomplete="off" autocapitalize="off"
				spellcheck="false" placeholder="${tlwEsc(this.scanPlaceholder())}" />
			<button type="submit" class="tcf-btn">${tlwEsc(__("Scan"))}</button></form>`;
		let panel;
		if (this.state === "loading" && (!this.types || (this.step === "laundry" && !this.ctx)))
			panel = this.page.loadingHtml();
		else if (this.state === "error")
			panel =
				this.page.alertHtml(
					__("Could not load the form"),
					this.loadError,
					__("Check the connection and try again."),
					null
				) +
				`<button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="retry-load">${tlwEsc(
					__("Retry")
				)}</button>`;
		else if (TcLinenRfid.owns(this.step)) panel = this.rfid.html();
		else if (this.step === "laundry") panel = this.laundryHtml();
		else if (this.step === "issue") panel = this.issueHtml();
		else panel = this.collectHtml();
		const focused =
			document.activeElement && body.contains(document.activeElement)
				? document.activeElement.id
				: null;
		body.innerHTML = `${scan}${hand}${this.msgHtml()}<section class="tlw-panel" aria-busy="${
			this.busy
		}">
			<h3>${tlwEsc(
				TcFlow.LINEN_STEPS.includes(step)
					? `${TcFlow.LINEN_STEPS.indexOf(step) + 1}. ${__(step.label)}`
					: __(step.label)
			)}</h3>${panel}</section>`;
		this.bindPad();
		const target =
			(focused && body.querySelector(`#${CSS.escape(focused)}`)) ||
			body.querySelector("#tlw-scan-input");
		if (
			target &&
			(!document.activeElement || document.activeElement === document.body || focused)
		)
			target.focus({ preventScroll: true });
		// khung bên phải của mục RFID lấy dữ liệu của màn RFID (phiên, món, hao hụt): vẽ lại cùng màn
		if (TcLinenRfid.owns(this.step) && this.page.renderLinenWait) this.page.renderLinenWait();
	}

	collectHtml() {
		const L = TcFlowLinen;
		const form = this.collect;
		const departments = this.departments.map((row) => [
			row.name,
			row.department_name || row.name,
		]);
		const types = (this.types || []).map((row) => [row.name, row.name]);
		const lines = form.lines.length
			? form.lines
					.map((line) => {
						const type = L.typeOf(this.types, line.type);
						const qty = L.num(line.qty);
						const kg = L.num(line.kg);
						const conv = type ? L.convert(type.std_weight_kg, qty, kg) : { qty, kg };
						const over = type && L.overTolerance(type.std_weight_kg, qty, kg);
						const source = form.cart
							? __("Shared from the cart weight")
							: line.source === "Scale"
							? __("From the scale")
							: line.source === "Manual"
							? __("Typed by hand")
							: conv.converted === "kg"
							? __("Converted from pieces")
							: "";
						return `<tr>
							<td>${this.select("line", "type", types, line.type, __("Choose linen type")).replace(
								'data-form="line"',
								`data-form="line" data-id="${line.id}"`
							)}${
							type
								? `<small class="tlw-hint">${tlwEsc(
										__("standard {0} kg per piece", [
											L.fmt(type.std_weight_kg),
										])
								  )}</small>`
								: ""
						}</td>
							<td><input class="tcf-input" type="text" inputmode="numeric" data-form="line" data-field="qty"
								data-id="${line.id}" value="${tlwEsc(line.qty)}" aria-label="${tlwEsc(
							__("Pieces", null, "Linen Workspace")
						)}"
								placeholder="${tlwEsc(conv.converted === "qty" ? String(conv.qty) : "")}"></td>
							<td>${
								form.cart
									? `<small class="tlw-hint">${tlwEsc(source)}</small>`
									: `<input class="tcf-input" type="text" inputmode="decimal" data-form="line" data-field="kg"
								data-id="${line.id}" value="${tlwEsc(line.kg)}" aria-label="${tlwEsc(__("Weight (kg)"))}"
								placeholder="${tlwEsc(conv.converted === "kg" ? L.fmt(conv.kg) : "")}">`
							}</td>
							<td>${
								form.cart
									? ""
									: `<span class="tcf-dot" data-tone="neutral">${tlwEsc(
											source || "—"
									  )}</span>
								<button type="button" class="tcf-btn tcf-btn-secondary tlw-small" data-tlw="weigh" data-id="${
									line.id
								}">${tlwEsc(__("Read scale"))}</button>
								${
									line.source === "Manual" && kg != null
										? `<label class="tlw-check"><input type="checkbox" data-form="line" data-field="confirmed" data-id="${
												line.id
										  }"${line.confirmed ? " checked" : ""}> ${tlwEsc(
												__("Confirm typed weight")
										  )}</label>`
										: ""
								}`
							}</td>
							<td><button type="button" class="tcf-btn tcf-btn-secondary tlw-small" data-tlw="inf" data-id="${
								line.id
							}"
								aria-pressed="${line.inf}">${tlwEsc(
							line.inf
								? "✓ " + __("Contaminated", null, "Linen Workspace")
								: __("Not contaminated")
						)}</button></td>
							<td><button type="button" class="tlw-link" data-tlw="remove-line" data-id="${line.id}">${tlwEsc(
							__("Remove", null, "Linen Workspace")
						)}</button></td>
						</tr>${
							over && !form.cart
								? `<tr class="tlw-sub"><td colspan="6"><div class="tlw-msg" data-tone="warn"><p class="tlw-msg-title">${tlwEsc(
										__(
											"Differs by more than 15 % from the converted weight ({0} kg).",
											[L.fmt(type.std_weight_kg * qty)]
										)
								  )}</p><input class="tcf-input" type="text" data-form="line" data-field="note" data-id="${
										line.id
								  }"
									value="${tlwEsc(line.note)}" placeholder="${tlwEsc(
										__("Reason to keep the weight, e.g. wet linen")
								  )}"></div></td></tr>`
								: ""
						}`;
					})
					.join("")
			: `<tr><td colspan="6" class="tlw-empty">${tlwEsc(
					__("Scan or type a linen type above, or add a line.")
			  )}</td></tr>`;
		return `<div class="tlw-row">
				<label class="tlw-field"><span>${tlwEsc(__("Department handing over"))}</span>${this.select(
			"collect",
			"department",
			departments,
			form.department,
			__("Choose department")
		)}</label>
				${this.input(
					"collect",
					"delivered_by",
					form.delivered_by,
					__("Handed over by", null, "Linen Workspace")
				)}
				<label class="tlw-field"><span>${tlwEsc(
					__("Received by", null, "Linen Workspace")
				)}</span><input class="tcf-input" type="text" disabled
					value="${tlwEsc((this.host.session && this.host.session.employee_name) || "")}"></label>
			</div>
			<div class="tlw-field"><span>${tlwEsc(__("Weighing"))}</span>${this.seg(
			"collect",
			"cart",
			[
				["0", __("Weigh each type")],
				["1", __("Weigh the whole cart")],
			],
			form.cart ? "1" : "0"
		)}</div>
			${
				form.cart
					? this.input(
							"collect",
							"total_kg",
							form.total_kg,
							__("Cart total weight (kg)"),
							'inputmode="decimal"'
					  )
					: ""
			}
			<table class="tcf-table tlw-table"><thead><tr><th>${tlwEsc(__("Linen type"))}</th><th>${tlwEsc(
			__("Pieces", null, "Linen Workspace")
		)}</th><th>${tlwEsc(__("Weight (kg)"))}</th><th>${tlwEsc(
			__("Weight source")
		)}</th><th>${tlwEsc(
			__("Contaminated or not")
		)}</th><th></th></tr></thead><tbody>${lines}</tbody></table>
			<div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-tlw="add-line">+ ${tlwEsc(
				__("Add line")
			)}</button></div>
			<p class="tcf-note">${tlwEsc(
				__(
					"Type pieces or weight, the other is converted from the standard weight. Mark contaminated linen per bag."
				)
			)}</p>
			${this.input("collect", "note", form.note, __("Note", null, "Linen Workspace"))}
			<div class="tlw-submit"><button type="button" class="tcf-btn tcf-btn-wide" data-tlw="record-collect"${
				this.busy ? " disabled" : ""
			}>${tlwEsc(__("Record and print receipt"))}</button></div>`;
	}

	laundryHtml() {
		const head = this.seg(
			"laundry",
			"mode",
			[
				["start", __("Start batch")],
				["finish", __("Complete batch")],
			],
			this.laundryMode
		);
		return `${head}${this.laundryMode === "finish" ? this.finishHtml() : this.startHtml()}`;
	}

	startHtml() {
		const L = TcFlowLinen;
		const form = this.start;
		const ctx = this.ctx || {};
		const outsourced = form.batch_type === "Outsourced";
		const washer = (ctx.washers || []).find((row) => row.name === form.equipment);
		const programs = (ctx.programs || []).filter((row) => row.equipment === form.equipment);
		const program = programs.find((row) => row.name === form.program);
		const redo = form.redo_of
			? `<div class="tlw-msg" data-tone="info"><p class="tlw-msg-title">${tlwEsc(
					__("Washing batch {0} again; the new batch is linked to it.", [form.redo_of])
			  )}</p></div>`
			: "";
		const tiles = (ctx.washers || []).length
			? `<div class="tlw-tiles">${ctx.washers
					.map(
						(
							row
						) => `<button type="button" class="tlw-tile" data-tlw="washer" data-value="${tlwEsc(
							row.name
						)}"
							aria-pressed="${row.name === form.equipment}"><b>${tlwEsc(row.equipment_name || row.name)}</b>
							<span class="tcf-dot" data-tone="pass">${tlwEsc(__("Ready", null, "Equipment"))}</span>
							<small>${tlwEsc(__("Load {0} kg", [L.fmt(row.capacity_kg)]))}</small></button>`
					)
					.join("")}</div>`
			: `<p class="tcf-empty">${tlwEsc(__("No washer is ready."))}</p>`;
		const chemicals = form.chemicals.length
			? `<table class="tcf-table tlw-table"><thead><tr><th>${tlwEsc(
					__("Chemical by the program norm")
			  )}</th><th>${tlwEsc(
					__("Quantity", null, "Linen Workspace")
			  )}</th></tr></thead><tbody>${form.chemicals
					.map((row, index) => {
						const item = (ctx.chemicals || []).find((chem) => chem.name === row.item);
						return `<tr><td>${tlwEsc(
							(item && item.item_name) || row.item
						)}</td><td><input class="tcf-input" type="text"
							inputmode="decimal" data-form="chem" data-field="qty" data-index="${index}" value="${tlwEsc(
							row.qty
						)}"></td></tr>`;
					})
					.join("")}</tbody></table>`
			: "";
		return `${redo}
			<div class="tlw-row">
				<div class="tlw-field"><span>${tlwEsc(__("Batch type"))}</span>${this.seg(
			"start",
			"batch_type",
			[
				["In-house", __("In house")],
				["Outsourced", __("Outsourced", null, "Linen Workspace")],
			],
			form.batch_type
		)}</div>
				<div class="tlw-field"><span>${tlwEsc(__("Linen", null, "Linen Workspace"))}</span>${this.seg(
			"start",
			"contaminated",
			[
				["0", __("Not contaminated")],
				["1", __("Contaminated", null, "Linen Workspace")],
			],
			form.contaminated ? "1" : "0"
		)}</div>
			</div>
			<p class="tcf-note">${tlwEsc(
				__("One batch holds one kind: contaminated and clean linen are never mixed.")
			)}</p>
			${
				outsourced
					? `<div class="tlw-row">${this.input(
							"start",
							"vendor",
							form.vendor,
							__("Outsourced laundry")
					  )}${this.input(
							"start",
							"price",
							form.price,
							__("Price per kg (VND)"),
							'inputmode="numeric"'
					  )}${this.input(
							"start",
							"kg",
							form.kg,
							__("Load weight (kg)"),
							'inputmode="decimal"'
					  )}</div>`
					: `<div class="tlw-field"><span>${tlwEsc(
							__("Washer", null, "Linen Workspace")
					  )}</span>${tiles}</div>
				<div class="tlw-row">
					<label class="tlw-field"><span>${tlwEsc(__("Wash program"))}</span>${this.select(
							"start",
							"program",
							programs.map((row) => [
								row.name,
								`${row.program_name || row.name}${
									row.temperature ? ` · ${row.temperature} °C` : ""
								}${row.max_load_kg ? ` · ≤ ${L.fmt(row.max_load_kg)} kg` : ""}`,
							]),
							form.program,
							washer ? __("Choose program") : __("Choose a washer first")
					  )}</label>
					${this.input("start", "kg", form.kg, __("Load weight (kg)"), 'inputmode="decimal"')}
				</div>
				${chemicals}
				${
					program
						? `<p class="tcf-note">${tlwEsc(
								__(
									"Chemicals are filled from the program norm; adjust if the real use differs."
								)
						  )}</p>`
						: ""
				}`
			}
			${this.input("start", "note", form.note, __("Note", null, "Linen Workspace"))}
			<div class="tlw-submit"><button type="button" class="tcf-btn tcf-btn-wide" data-tlw="start"${
				this.busy ? " disabled" : ""
			}>${tlwEsc(__("Start the laundry batch"))}</button></div>`;
	}

	finishHtml() {
		const L = TcFlowLinen;
		const ctx = this.ctx || {};
		const finish = this.finish;
		const running = ctx.running || [];
		if (!running.length)
			return `<p class="tcf-empty">${tlwEsc(__("No batch is running."))}</p>`;
		const rows = running
			.map(
				(row) => `<tr class="${row.name === finish.batch ? "tlw-sel" : ""}">
				<td><button type="button" class="tcf-btn tcf-btn-secondary tlw-small" data-tlw="pick-batch" data-value="${tlwEsc(
					row.name
				)}" aria-pressed="${row.name === finish.batch}">${tlwEsc(
					row.name === finish.batch
						? "✓ " + __("Chosen")
						: __("Choose", null, "Linen Workspace")
				)}</button></td>
				<td class="tcf-code">${tlwEsc(row.name)}</td><td>${tlwEsc(
					row.equipment || __("Outsourced", null, "Linen Workspace")
				)}</td>
				<td><span class="tcf-dot" data-tone="${row.contaminated ? "warn" : "info"}">${tlwEsc(
					row.contaminated
						? __("Contaminated", null, "Linen Workspace")
						: __("Not contaminated")
				)}</span></td><td class="tcf-num">${tlwEsc(L.fmt(row.weight_kg))}</td>
				<td>${tlwEsc(row.started_at ? String(row.started_at).slice(11, 16) : "")}</td></tr>`
			)
			.join("");
		const batch = L.running(ctx, finish.batch);
		const inHouse = batch && batch.batch_type !== "Outsourced";
		const dryPrograms = (ctx.dry_programs || []).filter(
			(row) => !finish.dryer || row.equipment === finish.dryer
		);
		const percent = ctx.deviation_percent || 10;
		const over =
			batch &&
			(L.overNorm(batch.norm_kwh, L.num(finish.actual_kwh), percent) ||
				L.overNorm(batch.norm_water_l, L.num(finish.actual_water), percent));
		const drying = inHouse
			? `<div class="tlw-row">
				<label class="tlw-field"><span>${tlwEsc(__("Dryer", null, "Linen Workspace"))}</span>${this.select(
					"finish",
					"dryer",
					(ctx.dryers || []).map((row) => [row.name, row.equipment_name || row.name]),
					finish.dryer,
					__("Choose dryer")
			  )}</label>
				<label class="tlw-field"><span>${tlwEsc(__("Drying program"))}</span>${this.select(
					"finish",
					"dry_program",
					dryPrograms.map((row) => [row.name, row.program_name || row.name]),
					finish.dry_program,
					__("Choose program")
			  )}</label>
				${this.input(
					"finish",
					"dry_temp",
					finish.dry_temp,
					__("Drying temperature (°C)"),
					'inputmode="decimal"'
				)}
				${this.input(
					"finish",
					"dry_minutes",
					finish.dry_minutes,
					__("Drying time (minutes)"),
					'inputmode="numeric"'
				)}
			</div>
			<table class="tcf-table tlw-table"><thead><tr><th>${tlwEsc(
				__("Use", null, "Linen Workspace")
			)}</th><th class="tcf-num">${tlwEsc(
					__("Norm", null, "Linen Workspace")
			  )}</th><th>${tlwEsc(__("Actual"))}</th></tr></thead><tbody>
				<tr><td>${tlwEsc(__("Washing power (kWh)"))}</td><td class="tcf-num">${tlwEsc(
					L.fmt(batch.norm_kwh)
			  )}</td>
					<td><input class="tcf-input" type="text" inputmode="decimal" data-form="finish" data-field="actual_kwh" value="${tlwEsc(
						finish.actual_kwh
					)}"></td></tr>
				<tr><td>${tlwEsc(__("Water (L)"))}</td><td class="tcf-num">${tlwEsc(
					L.fmt(batch.norm_water_l)
			  )}</td>
					<td><input class="tcf-input" type="text" inputmode="decimal" data-form="finish" data-field="actual_water" value="${tlwEsc(
						finish.actual_water
					)}"></td></tr></tbody></table>
			${
				over
					? `<div class="tlw-msg" data-tone="warn"><p class="tlw-msg-title">${tlwEsc(
							__("Actual use differs from the norm by more than {0} %.", [percent])
					  )}</p>${this.input(
							"finish",
							"deviation_reason",
							finish.deviation_reason,
							__("Reason", null, "Linen Workspace")
					  )}</div>`
					: ""
			}`
			: "";
		return `<table class="tcf-table tlw-table"><thead><tr><th></th><th>${tlwEsc(
			__("Batch", null, "Linen Workspace")
		)}</th><th>${tlwEsc(__("Washer", null, "Linen Workspace"))}</th><th>${tlwEsc(
			__("Linen", null, "Linen Workspace")
		)}</th><th class="tcf-num">kg</th><th>${tlwEsc(
			__("Started")
		)}</th></tr></thead><tbody>${rows}</tbody></table>
			${
				batch
					? `${drying}
			<div class="tlw-row">
				<div class="tlw-field"><span>${tlwEsc(__("Clean", null, "Linen Workspace"))}</span>${this.seg(
							"finish",
							"clean_ok",
							[
								["1", __("Passed", null, "Linen Workspace")],
								["0", __("Failed", null, "Linen Workspace")],
							],
							finish.clean_ok
					  )}</div>
				<div class="tlw-field"><span>${tlwEsc(__("Dry", null, "Linen Workspace"))}</span>${this.seg(
							"finish",
							"dry_ok",
							[
								["1", __("Passed", null, "Linen Workspace")],
								["0", __("Failed", null, "Linen Workspace")],
							],
							finish.dry_ok
					  )}</div>
			</div>
			${
				finish.clean_ok === "0" || finish.dry_ok === "0"
					? `<div class="tlw-msg" data-tone="warn"><p class="tlw-msg-title">${tlwEsc(
							__(
								"The batch will be recorded as Failed; you can wash it again right after."
							)
					  )}</p></div>`
					: ""
			}
			${this.input("finish", "note", finish.note, __("Note", null, "Linen Workspace"))}
			<div class="tlw-submit"><button type="button" class="tcf-btn tcf-btn-wide" data-tlw="complete"${
				this.busy ? " disabled" : ""
			}>${tlwEsc(__("Complete batch"))}</button></div>`
					: `<p class="tcf-note">${tlwEsc(
							__("Choose the batch that has finished washing.")
					  )}</p>`
			}`;
	}

	issueHtml() {
		const L = TcFlowLinen;
		const form = this.issue;
		const departments = this.departments.map((row) => [
			row.name,
			row.department_name || row.name,
		]);
		const rows = L.issueRows(this.balance, form.qty, this.types);
		const ret = form.kind === "Return";
		const table = !form.department
			? `<p class="tcf-note">${tlwEsc(
					__("Choose the department to see what it has not got back yet.")
			  )}</p>`
			: !this.balance
			? this.page.loadingHtml()
			: `<table class="tcf-table tlw-table"><thead><tr><th>${tlwEsc(__("Linen type"))}</th>${
					ret ? `<th class="tcf-num">${tlwEsc(__("Not returned"))}</th>` : ""
			  }<th class="tcf-num">${tlwEsc(__("At department"))}</th><th class="tcf-num">${tlwEsc(
					__("Par level")
			  )}</th><th>${tlwEsc(
					__("Issue (pieces)")
			  )}</th><th class="tcf-num">kg</th><th></th></tr></thead><tbody>${rows
					.map(
						(row) => `<tr><td>${tlwEsc(row.type)}</td>${
							ret ? `<td class="tcf-num">${tlwEsc(row.unreturned)}</td>` : ""
						}
						<td class="tcf-num">${tlwEsc(row.stock)}</td>
						<td class="tcf-num">${tlwEsc(
							row.min != null || row.max != null
								? `${row.min ?? "—"}–${row.max ?? "—"}`
								: "—"
						)}</td>
						<td><input class="tcf-input" type="text" inputmode="numeric" data-form="qty" data-field="qty"
							data-type="${tlwEsc(row.type)}" value="${tlwEsc(form.qty[row.type] || "")}"></td>
						<td class="tcf-num">${tlwEsc(row.kg)}</td>
						<td>${
							row.over
								? `<span class="tcf-dot" data-tone="warn">${tlwEsc(
										__("Over maximum by {0}", [row.over])
								  )}</span>`
								: row.below
								? `<span class="tcf-dot" data-tone="fail">${tlwEsc(
										__("Below minimum")
								  )}</span>`
								: row.max != null
								? `<span class="tcf-dot" data-tone="pass">${tlwEsc(
										__("Within par level")
								  )}</span>`
								: ""
						}</td></tr>`
					)
					.join("")}</tbody></table>
				${
					rows.some((row) => row.over)
						? `<div class="tlw-msg" data-tone="warn"><p class="tlw-msg-title">${tlwEsc(
								__(
									"Over the maximum par level: only a warning, the issue can still be recorded."
								)
						  )}</p></div>`
						: ""
				}`;
		const sign =
			form.method === "Touch"
				? `<div class="tlw-field"><span>${tlwEsc(__("Receiver signs here"))}</span>
					<canvas class="tlw-pad" width="${TC_LINEN_PAD.width}" height="${TC_LINEN_PAD.height}"></canvas>
					<button type="button" class="tlw-link" data-tlw="clear-pad">${tlwEsc(
						__("Clear signature")
					)}</button></div>`
				: "";
		return `<div class="tlw-row">
				<div class="tlw-field"><span>${tlwEsc(__("Issue type"))}</span>${this.seg(
			"issue",
			"kind",
			[
				["Return", __("Return after laundry")],
				["New", __("New from store")],
			],
			form.kind
		)}</div>
				<label class="tlw-field"><span>${tlwEsc(__("Receiving department"))}</span>${this.select(
			"issue",
			"department",
			departments,
			form.department,
			__("Choose department")
		)}</label>
			</div>
			${table}
			<div class="tlw-row">
				<div class="tlw-field"><span>${tlwEsc(__("Receiver confirms by"))}</span>${this.seg(
			"issue",
			"method",
			[
				["Card", __("Card scan")],
				["Touch", __("Signature on screen")],
			],
			form.method
		)}</div>
				<div class="tlw-field"><span>${tlwEsc(__("Receiver card"))}</span>${
			form.card
				? `<span class="tcf-dot" data-tone="pass">${tlwEsc(__("Card scanned"))}</span>`
				: `<span class="tcf-dot" data-tone="neutral">${tlwEsc(
						__("Scan the receiver card in the box at the top")
				  )}</span>`
		}</div>
			</div>
			${sign}
			${this.input("issue", "note", form.note, __("Note", null, "Linen Workspace"))}
			<p class="tcf-note">${tlwEsc(
				__("Disposal of damaged linen is recorded on the Desk with a reason and a photo.")
			)}</p>
			<div class="tlw-submit"><button type="button" class="tcf-btn tcf-btn-wide" data-tlw="record-issue"${
				this.busy ? " disabled" : ""
			}>${tlwEsc(__("Record and print receipt"))}</button></div>`;
	}
}

window.TcFlowLinen = TcFlowLinen;
window.TcLinenWork = TcLinenWork;
