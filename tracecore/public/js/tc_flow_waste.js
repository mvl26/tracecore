/* global TcFlow, TcFlowLinen */
// FEAT-115 (A-172, AC-115-9, SCR-82): form riêng của ba bước khu Chất thải y tế trên Page tc-flow, cùng khuôn với
// khu Giặt là (tc_flow_linen.js, nạp trước file này): ghi qua RPC trạm chất thải bằng phiên thẻ của trạm trong khung
// (host.rpc), nên phiên thẻ, năng lực trạm và @idempotent giữ nguyên. Phần đầu là hàm thuần
// (test: tracecore/tests/test_tc_flow_waste.py); lớp TcWasteWork dựng form.

const TC_WASTE = {
	catalog: "tracecore.v1.waste.catalog",
	giver: "tracecore.v1.waste.giver",
	collect: "tracecore.v1.waste.collect",
	acknowledge: "tracecore.v1.waste.acknowledge",
	labels: "tracecore.v1.waste.label_pdf",
	stock: "tracecore.v1.waste.stock",
	location: "tracecore.v1.waste.check_location",
	store: "tracecore.v1.waste.store",
	temperature: "tracecore.v1.waste.record_temperature",
	vendors: "tracecore.v1.waste.handover_vendors",
	create: "tracecore.v1.waste.handover_create",
	add: "tracecore.v1.waste.handover_add",
	remove: "tracecore.v1.waste.handover_remove",
	sign: "tracecore.v1.waste.handover_sign",
	submit: "tracecore.v1.waste.handover_submit",
	approver: "tracecore.v1.station.verify_approver",
};
const TC_WASTE_VARIANCE = 5; // % chênh lệch kg thu gom – bàn giao cần R02 duyệt (BRU-WST-004, mặc định của máy chủ)
const TC_WASTE_PAD = { width: 600, height: 200 };

const TcFlowWaste = {
	blankLine(id, type = "") {
		return {
			id: String(id),
			type,
			qty: "",
			kg: "",
			source: "",
			confirmed: false,
			mis: false,
			misNote: "",
		};
	},

	blankCollect() {
		return {
			card: "",
			giver: null,
			cart: false,
			total_kg: "",
			note: "",
			lines: [TcFlowWaste.blankLine(1)],
			seq: 1,
		};
	},

	// tên loại đúng (không phân biệt hoa thường) hoặc phần đầu duy nhất
	findType(types, text) {
		const wanted = String(text || "")
			.trim()
			.toLowerCase();
		if (!wanted) return null;
		const list = types || [];
		const exact = list.find((row) => String(row.name).toLowerCase() === wanted);
		if (exact) return exact;
		const prefix = list.filter((row) => String(row.name).toLowerCase().startsWith(wanted));
		return prefix.length === 1 ? prefix[0] : null;
	},

	// điền vào dòng trống đầu tiên, không có thì thêm dòng; trả tên loại hoặc null
	addType(form, types, text) {
		const type = TcFlowWaste.findType(types, text);
		if (!type) return null;
		let line = form.lines.find((row) => !row.type && !row.qty && !row.kg);
		if (!line) {
			form.seq += 1;
			line = TcFlowWaste.blankLine(form.seq);
			form.lines.push(line);
		}
		line.type = type.name;
		return type.name;
	},

	filled(lines) {
		return (lines || []).filter((line) => line.type || line.qty || line.kg);
	},

	bags(text) {
		const value = String(text == null ? "" : text).trim();
		return /^\d+$/.test(value) && Number(value) > 0 ? Number(value) : null;
	},

	collectProblems(form, types) {
		const L = TcFlowLinen;
		const items = [];
		const lines = TcFlowWaste.filled(form.lines);
		if (!lines.length) items.push(__("Add at least one waste type with its bags."));
		if (form.cart && !(L.num(form.total_kg) > 0))
			items.push(__("Enter the total weight of the cart."));
		for (const line of lines) {
			if (!(types || []).some((row) => row.name === line.type)) {
				items.push(__("Choose a waste type for every line."));
				continue;
			}
			if (!TcFlowWaste.bags(line.qty)) items.push(__("Enter the bags of {0}.", [line.type]));
			if (
				!form.cart &&
				line.source === "Manual" &&
				L.num(line.kg) != null &&
				!line.confirmed
			)
				items.push(__("Confirm the typed weight of {0}.", [line.type]));
			if (line.mis && !String(line.misNote || "").trim())
				items.push(__("Describe what is misclassified in {0}.", [line.type]));
		}
		return items;
	},

	collectPayload(form, station) {
		const L = TcFlowLinen;
		const lines = TcFlowWaste.filled(form.lines).map((line) => {
			const row = { waste_type: line.type, qty: Number(line.qty) };
			const kg = L.num(line.kg);
			if (!form.cart && kg != null) {
				row.weight_kg = kg;
				row.weight_source = line.source === "Scale" ? "Scale" : "Manual";
				row.weight_confirmed = line.confirmed ? 1 : 0;
			}
			if (line.mis) {
				row.misclassified = 1;
				row.misclass_note = String(line.misNote || "").trim();
			}
			return row;
		});
		const args = { station, card: form.card, lines };
		if (String(form.note || "").trim()) args.note = form.note.trim();
		if (form.cart) args.total_kg = L.num(form.total_kg);
		return args;
	},

	// ---- Nhập kho: KE- vị trí, CT- túi, TG- cả phiếu thu gom ----
	route(raw) {
		const code = String(raw || "")
			.trim()
			.toUpperCase();
		if (code.startsWith("KE-")) return ["location", code];
		if (code.startsWith("CT-")) return ["container", code];
		if (code.startsWith("TG-")) return ["collection", code];
		return [null, code];
	},

	timeLeft(minutes) {
		if (minutes == null || !Number.isFinite(Number(minutes))) return "—";
		const total = Math.abs(Math.round(Number(minutes)));
		const text = __("{0} h {1} min", [Math.floor(total / 60), total % 60]);
		return Number(minutes) < 0 ? __("Late by {0}", [text]) : text;
	},

	// ---- Bàn giao ----
	blankHandover() {
		return {
			vendor: "",
			weights: {},
			pending: false,
			hazard_document_no: "",
			transporter: "",
			contract_no: "",
			vehicle_plate: "",
			vendor_signer: "",
			variance_reason: "",
			fifo_reason: "",
			r02_card: "",
			r02_pin: "",
		};
	},

	// kg đã lưu trên phiếu nháp điền sẵn (coi như đã xác nhận); kg đang gõ dở giữ nguyên
	prefill(form, doc) {
		for (const line of (doc && doc.lines) || []) {
			if (form.weights[line.waste_type]) continue;
			form.weights[line.waste_type] =
				line.handover_kg != null && line.handover_kg > 0
					? { kg: TcFlowLinen.fmt(line.handover_kg), source: "Manual", confirmed: true }
					: { kg: "", source: "", confirmed: false };
		}
	},

	handoverRows(doc, form) {
		const over = new Set((doc && doc.over_limit) || []);
		return ((doc && doc.lines) || []).map((line) => {
			const weight = form.weights[line.waste_type] || {
				kg: "",
				source: "",
				confirmed: false,
			};
			const kg = TcFlowLinen.num(weight.kg);
			const diff =
				kg != null && line.collected_kg
					? Math.round((Math.abs(kg - line.collected_kg) / line.collected_kg) * 1000) /
					  10
					: null;
			return {
				type: line.waste_type,
				qty: line.qty,
				collected: line.collected_kg,
				kg: weight.kg,
				source: weight.source,
				confirmed: weight.confirmed,
				diff,
				over: (diff != null && diff > TC_WASTE_VARIANCE) || over.has(line.waste_type),
			};
		});
	},

	needsApproval(rows) {
		return rows.some((row) => row.over);
	},

	// kiểm đủ trước khi ký và xin mã duyệt R02: mã duyệt dùng một lần, không để phiếu thiếu làm mất mã
	signProblems(doc, form, rows, strokes, hasSignature = false) {
		const L = TcFlowLinen;
		const items = [];
		for (const row of rows) {
			if (!(L.num(row.kg) > 0))
				items.push(__("Enter the handed-over weight of {0}.", [row.type]));
			else if (row.source === "Manual" && !row.confirmed)
				items.push(__("Confirm the typed weight of {0}.", [row.type]));
		}
		if ((doc.fifo_skipped || []).length && !String(form.fifo_reason || "").trim())
			items.push(__("Give the reason for leaving older bags in the store."));
		if (
			doc.needs_document &&
			!form.pending &&
			!(form.hazard_document_no.trim() && form.transporter.trim() && form.contract_no.trim())
		)
			items.push(
				__(
					"Enter the hazardous waste document, transporter and contract, or tick Document comes later."
				)
			);
		if (!String(form.vendor_signer || "").trim())
			items.push(__("Type the name of the vendor representative."));
		if (!strokes && !hasSignature)
			items.push(__("The vendor representative signs in the box."));
		if (TcFlowWaste.needsApproval(rows)) {
			if (!String(form.variance_reason || "").trim())
				items.push(__("Give the reason for the weight difference."));
			if (!String(form.r02_card || "").trim())
				items.push(__("R02 scans or types their card."));
			if (!String(form.r02_pin || "").trim()) items.push(__("R02 enters their PIN."));
		}
		return items;
	},

	signPayload(doc, form, station, signature) {
		const weights = TcFlowWaste.handoverRows(doc, form)
			.filter((row) => TcFlowLinen.num(row.kg) != null)
			.map((row) => ({
				waste_type: row.type,
				handover_kg: TcFlowLinen.num(row.kg),
				weight_source: row.source === "Scale" ? "Scale" : "Manual",
				weight_confirmed: row.confirmed ? 1 : 0,
			}));
		const values = {};
		for (const key of [
			"hazard_document_no",
			"transporter",
			"contract_no",
			"vehicle_plate",
			"vendor_signer",
			"variance_reason",
			"fifo_reason",
		])
			values[key] = String(form[key] || "").trim();
		if (signature) values.vendor_signature = signature;
		return {
			station,
			handover_name: doc.name,
			weights,
			values,
			document_pending: form.pending ? 1 : 0,
		};
	},
};

function twEsc(value) {
	return frappe.utils.escape_html(value == null ? "" : String(value));
}

// Thân ba bước của khu Chất thải: dựng form vào `body`, ghi qua `page.host.rpc` (phiên thẻ của trạm trong khung).
class TcWasteWork {
	constructor(page, body) {
		this.page = page;
		this.body = body;
		this.attempts = new TcFlowLinen.Attempts(
			() => TcFlow.uuid(),
			() => TcFlow.clientTs()
		);
		this.reset();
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
		return this.page.wasteStep;
	}

	get ready() {
		return Boolean(this.host && this.host.session);
	}

	// phiên thẻ mới: bỏ dữ liệu của người trước
	reset() {
		this.types = null;
		this.stock = null;
		this.options = null; // handover_vendors
		this.state = "idle";
		this.msg = null;
		this.busy = false;
		this.collect = TcFlowWaste.blankCollect();
		this.done = null; // phiếu thu gom vừa ghi
		this.acknowledged = false;
		this.location = null;
		this.temps = {};
		this.doc = null; // phiếu bàn giao Nháp
		this.handover = TcFlowWaste.blankHandover();
		this.handed = null; // phiếu bàn giao vừa ghi sổ
		this.strokes = 0;
	}

	async read(method, args) {
		return this.host.rpcRead(method, {
			station: this.station,
			client_ts: TcFlow.clientTs(),
			...(args || {}),
		});
	}

	async load() {
		if (!this.ready) return this.render();
		try {
			if (this.step === "collect" && !this.types) {
				this.state = "loading";
				this.render();
				const data = await this.read(TC_WASTE.catalog);
				if (data && data.ok === false)
					throw Object.assign(new Error("rejected"), { result: data });
				this.types = (data && data.types) || [];
			}
			if (this.step === "store" && !this.stock) {
				this.state = "loading";
				this.render();
				const data = await this.read(TC_WASTE.stock);
				if (data && data.ok === false)
					throw Object.assign(new Error("rejected"), { result: data });
				this.stock = data || {};
			}
			if (this.step === "handover" && !this.options) {
				this.state = "loading";
				this.render();
				const data = await this.read(TC_WASTE.vendors);
				if (data && data.ok === false)
					throw Object.assign(new Error("rejected"), { result: data });
				this.options = data || {};
			}
			this.state = "ready";
		} catch (error) {
			if (error.sessionEnded) return;
			this.state = "error";
			this.loadError = this.host.failureCause(error, error.result);
		}
		this.render();
	}

	// ---- ghi ----
	async send(op, method, args, onDone, onReject) {
		if (this.busy) return null;
		if (this.host.isOffline()) {
			this.msg = {
				tone: "error",
				title: __("Not recorded"),
				reason: __("The station is offline."),
				action: __("Reconnect, then record again. Nothing was saved."),
			};
			this.render();
			return null;
		}
		const { key, args: body } = this.attempts.body(op, args);
		this.busy = true;
		this.msg = null;
		this.render();
		let res = null;
		try {
			res = await this.host.rpc(method, body, key);
			this.busy = false;
			this.attempts.done(op);
			if (!res || res.ok === false) {
				const error = (res && res.error) || {};
				this.msg = {
					tone: "error",
					title: error.title || __("Not recorded"),
					reason: error.reason || "",
					action: error.action || __("Fix the values, then record again."),
					items: error.items,
					code: error.error_code,
				};
				if (onReject) onReject(error);
			} else {
				await onDone(res);
				this.page.loadWasteBoard();
			}
		} catch (error) {
			this.busy = false;
			if (error.sessionEnded) return null;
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
		return res;
	}

	problems(items, title) {
		this.msg = {
			tone: "error",
			title: title || __("Not recorded yet"),
			reason: __("Some values are missing or need confirmation."),
			items,
			action: __("Fix the values, then press the button again."),
		};
		this.render();
	}

	// ---- Thu gom tại khoa (UC-34) ----
	async scanGiver(card) {
		const res = await this.send(
			"giver",
			TC_WASTE.giver,
			{ station: this.station, card },
			(data) => {
				this.collect.card = card;
				this.collect.giver = data.giver;
				this.msg = null;
			}
		);
		return res;
	}

	recordCollect() {
		const items = TcFlowWaste.collectProblems(this.collect, this.types);
		if (!this.collect.giver)
			items.unshift(__("Scan the card of the person handing over the waste."));
		if (items.length) return this.problems(items, __("The collection is not complete"));
		this.send(
			"collect",
			TC_WASTE.collect,
			TcFlowWaste.collectPayload(this.collect, this.station),
			(res) => {
				this.done = res.collection || {};
				this.acknowledged = false;
				const held = (this.done.containers || []).filter(
					(row) => row.status === "Held"
				).length;
				this.msg = {
					tone: this.done.label_warning ? "warn" : "pass",
					title: __("Collection {0} recorded", [this.done.name]),
					reason: __("{0} bags, {1} kg from {2}.", [
						this.done.total_containers,
						TcFlowLinen.fmt(this.done.total_weight_kg),
						this.collect.giver ? this.collect.giver.department : this.done.department,
					]),
					action: [
						held
							? __("{0} misclassified bags are on hold until R02 releases them.", [
									held,
							  ])
							: "",
						this.done.label_warning || "",
					]
						.filter(Boolean)
						.join(" "),
				};
			}
		);
	}

	acknowledge(card) {
		if (!this.done) return;
		this.send(
			"acknowledge",
			TC_WASTE.acknowledge,
			{ station: this.station, collection: this.done.name, card },
			() => {
				this.acknowledged = true;
				this.msg = {
					tone: "pass",
					title: __("The department acknowledged collection {0}", [this.done.name]),
					reason: __("Print the receipt for the department if needed."),
					next: "store",
				};
			}
		);
	}

	async printLabels() {
		if (!this.done || typeof window.tcPrintLabelPdf !== "function") return;
		this.msg = { tone: "info", title: __("Creating the label PDF...") };
		this.render();
		const result = await window.tcPrintLabelPdf(this.host, TC_WASTE.labels, {
			collection: this.done.name,
			station: this.station,
		});
		if (result && result.ended) return;
		if (result && result.ok && typeof window.tcPrintedNote === "function") {
			const note = window.tcPrintedNote(result);
			this.msg = {
				tone: note.variant === "warn" ? "warn" : "pass",
				title: note.title,
				reason: note.reason || "",
				action: note.action || "",
			};
		} else
			this.msg = {
				tone: "warn",
				title: __("Label PDF was not created; code {0} is kept.", [this.done.name]),
				reason: (result && result.reason) || "",
			};
		this.render();
	}

	newCollection() {
		this.collect = TcFlowWaste.blankCollect();
		this.done = null;
		this.acknowledged = false;
		this.msg = null;
	}

	// ---- Nhập kho lưu giữ tạm (UC-35) ----
	checkLocation(code) {
		this.send(
			"location",
			TC_WASTE.location,
			{ station: this.station, location: code },
			(res) => {
				this.location = res.location;
				this.msg = null;
			}
		);
	}

	storeCode(kind, code) {
		const args = { station: this.station };
		if (kind === "collection") args.collection = code;
		else {
			if (!this.location)
				return (
					(this.msg = {
						tone: "error",
						title: __("Scan the location first"),
						reason: __("Bag {0} has no location yet.", [code]),
						action: __("Scan the KE- code of the location, then scan the bag again."),
					}),
					this.render()
				);
			args.location = this.location.name;
			args.container = code;
		}
		this.send("store", TC_WASTE.store, args, (res) => {
			this.stock = null;
			this.msg =
				kind === "collection"
					? {
							tone: "pass",
							title: __("{0} bags stored", [res.stored]),
							reason: __("Location {0}.", [(res.locations || []).join(", ")]),
					  }
					: {
							tone: "pass",
							title: __("Bag {0} stored", [res.container.name]),
							reason: __("Location {0}.", [res.container.location]),
					  };
			return this.load();
		});
	}

	recordTemperature(room) {
		const value = String(this.temps[room] || "").trim();
		if (!value)
			return (
				(this.msg = {
					tone: "error",
					title: __("Temperature is not valid"),
					reason: __("The temperature must be a number."),
					action: __("Type the temperature read on the thermometer."),
				}),
				this.render()
			);
		this.send(
			"temp",
			TC_WASTE.temperature,
			{ station: this.station, location: room, temperature: value },
			() => {
				this.temps[room] = "";
				this.stock = null;
				this.msg = { tone: "pass", title: __("Temperature recorded") };
				return this.load();
			}
		);
	}

	// ---- Bàn giao đơn vị xử lý (UC-36) ----
	vendorName(code) {
		const row = ((this.options && this.options.vendors) || []).find(
			(item) => item.name === code
		);
		return (row && row.vendor_name) || code || "";
	}

	setDoc(doc) {
		this.doc = doc;
		TcFlowWaste.prefill(this.handover, doc);
	}

	startHandover() {
		if (!this.handover.vendor)
			return this.problems(
				[__("Choose the treatment vendor.")],
				__("The handover is not started")
			);
		this.send(
			"create",
			TC_WASTE.create,
			{ station: this.station, vendor: this.handover.vendor },
			(res) => {
				this.setDoc(res.handover);
				this.msg = null;
			}
		);
	}

	addToHandover(args) {
		if (!this.doc) return;
		this.send(
			"add",
			TC_WASTE.add,
			{ station: this.station, handover_name: this.doc.name, ...args },
			(res) => {
				this.setDoc(res.handover);
				this.msg = null;
			}
		);
	}

	removeFromHandover(container) {
		this.send(
			"remove",
			TC_WASTE.remove,
			{ station: this.station, handover_name: this.doc.name, container },
			(res) => {
				this.setDoc(res.handover);
				this.msg = null;
			}
		);
	}

	async recordHandover() {
		const doc = this.doc;
		const form = this.handover;
		const rows = TcFlowWaste.handoverRows(doc, form);
		if (!(doc.containers || []).length)
			return this.problems(
				[__("Add at least one bag to the handover.")],
				__("The handover is not complete")
			);
		const items = TcFlowWaste.signProblems(
			doc,
			form,
			rows,
			this.strokes,
			Boolean(doc.vendor_signature)
		);
		if (items.length) return this.problems(items, __("The handover is not complete"));
		const pad = this.body.querySelector(".tlw-pad");
		const signature = this.strokes && pad ? pad.toDataURL("image/png") : null;
		const signed = await this.send(
			"sign",
			TC_WASTE.sign,
			TcFlowWaste.signPayload(doc, form, this.station, signature),
			(res) => this.setDoc(res.handover)
		);
		if (!signed || signed.ok === false) return;
		let proof = null;
		if (TcFlowWaste.needsApproval(TcFlowWaste.handoverRows(this.doc, form))) {
			const approved = await this.send(
				"approver",
				TC_WASTE.approver,
				{
					token: this.host.session.token,
					card_id: form.r02_card.trim(),
					pin: form.r02_pin,
					role: "TC R02",
				},
				() => {}
			);
			form.r02_pin = "";
			if (!approved || approved.ok === false) return this.render();
			proof = approved.proof;
		}
		const args = { station: this.station, handover_name: this.doc.name };
		if (proof) args.approver_proof = proof;
		this.send("submit", TC_WASTE.submit, args, (res) => {
			this.handed = res.handover || this.doc;
			this.msg = {
				tone: "pass",
				title: __("Handover {0} recorded", [this.handed.name]),
				reason: __("Treatment cost: {0}.", [TcFlow.vnd(this.handed.total_cost)]),
				print: {
					doctype: "Waste Handover",
					name: this.handed.name,
					format: "TC Waste Handover",
				},
			};
			this.doc = null;
			this.handover = TcFlowWaste.blankHandover();
			this.options = null;
			this.strokes = 0;
		});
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

	async weigh(apply) {
		const reader = TcFlow.weighLine && TcFlow.weighLine();
		const result = reader ? await reader.read() : { ok: false };
		if (result.ok) apply(TcFlowLinen.fmt(result.kg));
		else
			this.msg = {
				tone: "warn",
				title: __("The scale did not answer"),
				reason: __("Type the weight by hand and tick the confirmation."),
			};
		this.render();
	}

	// ---- ô quét đầu màn ----
	scan(raw) {
		const text = String(raw || "").trim();
		if (!text) return;
		if (this.step === "collect") {
			if (this.done && !this.acknowledged) return this.acknowledge(text);
			if (this.done) return;
			if (!this.collect.giver) return this.scanGiver(text);
			if (!TcFlowWaste.addType(this.collect, this.types, text))
				this.msg = {
					tone: "error",
					title: __("Waste type not found"),
					reason: __("No waste type in use is called {0}.", [text]),
					action: __("Choose the waste type from the list on the line."),
				};
			else this.msg = null;
			return this.render();
		}
		const [kind, code] = TcFlowWaste.route(text);
		if (this.step === "store") {
			if (kind === "location") return this.checkLocation(code);
			if (kind) return this.storeCode(kind, code);
			this.msg = {
				tone: "error",
				title: __("Code not recognised"),
				reason: __("{0} is not a location, a waste bag or a collection.", [code]),
				action: __("Scan a KE-, CT- or TG- code."),
			};
			return this.render();
		}
		if (this.step === "handover") {
			if (this.doc && kind === "container") return this.addToHandover({ container: code });
			this.msg = {
				tone: "error",
				title: __("Waste bag code expected"),
				reason: this.doc
					? __("{0} is not a location, a waste bag or a collection.", [code])
					: __("Choose the treatment vendor"),
				action: __("Scan a CT- bag code."),
			};
			return this.render();
		}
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
		const button = event.target.closest("[data-tww]");
		if (!button || button.disabled) return;
		const action = button.dataset.tww;
		const id = button.dataset.id;
		const value = button.dataset.value;
		const line = id ? this.collect.lines.find((row) => row.id === id) : null;
		if (action === "seg") {
			const target = { collect: this.collect, handover: this.handover }[button.dataset.form];
			if (target) target[button.dataset.field] = value === "1";
		} else if (action === "add-line") {
			this.collect.seq += 1;
			this.collect.lines.push(TcFlowWaste.blankLine(this.collect.seq));
		} else if (action === "remove-line") {
			this.collect.lines = this.collect.lines.filter((row) => row.id !== id);
			if (!this.collect.lines.length)
				this.collect.lines = [TcFlowWaste.blankLine((this.collect.seq += 1))];
		} else if (action === "mis" && line) line.mis = !line.mis;
		else if (action === "weigh" && line)
			return this.weigh((kg) =>
				Object.assign(line, { kg, source: "Scale", confirmed: false })
			);
		else if (action === "other-card") {
			this.collect.card = "";
			this.collect.giver = null;
		} else if (action === "record-collect") return this.recordCollect();
		else if (action === "labels") return this.printLabels();
		else if (action === "receipt" && this.done)
			return this.print({
				doctype: "Waste Collection",
				name: this.done.name,
				format: "TC Waste Receipt",
			});
		else if (action === "new-collection") this.newCollection();
		else if (action === "other-location") this.location = null;
		else if (action === "temperature") return this.recordTemperature(value);
		else if (action === "start-handover") return this.startHandover();
		else if (action === "add-type") return this.addToHandover({ waste_type: value });
		else if (action === "remove-bag") return this.removeFromHandover(value);
		else if (action === "weigh-handover")
			return this.weigh(
				(kg) => (this.handover.weights[value] = { kg, source: "Scale", confirmed: false })
			);
		else if (action === "record-handover") return this.recordHandover();
		else if (action === "clear-pad") this.clearPad();
		else if (action === "new-handover") {
			this.handed = null;
			this.msg = null;
			return this.load();
		} else if (action === "print" && this.msg && this.msg.print)
			return this.print(this.msg.print);
		else if (action === "next" && this.msg && this.msg.next) {
			const next = this.msg.next;
			this.msg = null;
			return this.page.setWasteStep(next);
		} else if (action === "retry-load") return this.load();
		else return;
		this.render();
	}

	onInput(event, committed) {
		const el = event.target;
		const form = el.dataset && el.dataset.form;
		const field = el.dataset && el.dataset.field;
		if (!form || !field) return;
		const value = el.type === "checkbox" ? el.checked : el.value;
		if (form === "line") {
			const line = this.collect.lines.find((row) => row.id === el.dataset.id);
			if (!line) return;
			if (field === "kg")
				Object.assign(line, {
					kg: value,
					source: value ? "Manual" : "",
					confirmed: false,
				});
			else line[field] = value;
		} else if (form === "weight") {
			const type = el.dataset.type;
			const row = this.handover.weights[type] || { kg: "", source: "", confirmed: false };
			if (field === "kg")
				Object.assign(row, { kg: value, source: value ? "Manual" : "", confirmed: false });
			else row[field] = value;
			this.handover.weights[type] = row;
		} else if (form === "temp") this.temps[el.dataset.room] = value;
		else if (form === "collect") this.collect[field] = value;
		else if (form === "handover") this.handover[field] = value;
		if (committed) this.render();
	}

	// ---- ký cảm ứng của đại diện đơn vị xử lý ----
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
	input(form, field, value, label, extra = "") {
		return `<label class="tlw-field"><span>${twEsc(
			label
		)}</span><input class="tcf-input" type="text"
			data-form="${form}" data-field="${field}" value="${twEsc(value)}" ${extra}></label>`;
	}

	seg(form, field, options, current) {
		return `<div class="tlw-seg" role="group">${options
			.map(
				([
					value,
					label,
				]) => `<button type="button" data-tww="seg" data-form="${form}" data-field="${field}"
					data-value="${value}" aria-pressed="${value === current}">${twEsc(label)}</button>`
			)
			.join("")}</div>`;
	}

	msgHtml() {
		const msg = this.msg;
		if (!msg) return "";
		const items = (msg.items || []).length
			? `<ul>${msg.items.map((item) => `<li>${twEsc(item)}</li>`).join("")}</ul>`
			: "";
		const buttons = [
			msg.print
				? `<button type="button" class="tcf-btn tcf-btn-secondary" data-tww="print">${twEsc(
						__("Print handover")
				  )}</button>`
				: "",
			msg.next
				? `<button type="button" class="tcf-btn" data-tww="next">${twEsc(
						__("Go to step: {0}", [__(TcFlow.wasteStep(msg.next).label)])
				  )} →</button>`
				: "",
		].join("");
		const error = msg.tone === "error";
		return `<div class="tlw-msg" data-tone="${msg.tone}" role="${error ? "alert" : "status"}">
			<p class="tlw-msg-title">${msg.tone === "pass" ? "✓ " : ""}${twEsc(msg.title)}</p>
			${
				msg.reason
					? `<p>${
							error ? twEsc(__("Reason", null, "Linen Workspace")) + ": " : ""
					  }${twEsc(msg.reason)}</p>`
					: ""
			}
			${items}
			${
				msg.action
					? `<p>${
							error ? twEsc(__("Action", null, "Linen Workspace")) + ": " : ""
					  }${twEsc(msg.action)}</p>`
					: ""
			}
			${
				msg.code
					? `<p class="tlw-hint">${twEsc(
							__("Error code")
					  )}: <span class="tcf-code">${twEsc(msg.code)}</span></p>`
					: ""
			}
			${buttons ? `<div class="tlw-actions">${buttons}</div>` : ""}</div>`;
	}

	scanPlaceholder() {
		if (this.step === "store")
			return this.location
				? __("Scan a waste bag, or another location...")
				: __("Scan a KE- location or a TG- collection...");
		if (this.step === "handover")
			return this.doc
				? __("Scan a waste bag to add it...")
				: __("Choose the treatment vendor");
		if (this.done && !this.acknowledged) return __("Scan the ward card to acknowledge...");
		if (!this.collect.giver) return __("Scan the card of the ward staff...");
		return __("Type or scan a waste type name to add a line...");
	}

	render() {
		const body = this.body;
		if (!body) return;
		const shown = this.page.mode() === "waste" && !this.page.wasteOnSide();
		body.hidden = !shown;
		if (!shown) return;
		const step = TcFlow.wasteStep(this.step);
		const hand = `<div class="tcf-linen-hand">${this.page.wasteHandHtml(step)}</div>`;
		if (!this.ready) {
			body.innerHTML = `${hand}<p class="tcf-empty">${twEsc(
				__("Scan your employee card in the box above to start.")
			)}</p>`;
			return;
		}
		const scan = `<form class="tlw-scan" autocomplete="off">
			<label class="tcf-sr" for="tww-scan-input">${twEsc(__("Scan"))}</label>
			<input id="tww-scan-input" class="tcf-scan-input" type="text" autocomplete="off" autocapitalize="off"
				spellcheck="false" placeholder="${twEsc(this.scanPlaceholder())}" />
			<button type="submit" class="tcf-btn">${twEsc(__("Scan"))}</button></form>`;
		let panel;
		const missing =
			(this.step === "collect" && !this.types) ||
			(this.step === "store" && !this.stock) ||
			(this.step === "handover" && !this.options);
		if (this.state === "error")
			panel =
				this.page.alertHtml(
					__("Could not load the form"),
					this.loadError,
					__("Check the connection and try again."),
					null
				) +
				`<button type="button" class="tcf-btn tcf-btn-secondary" data-tww="retry-load">${twEsc(
					__("Retry")
				)}</button>`;
		else if (missing) panel = this.page.loadingHtml();
		else if (this.step === "store") panel = this.storeHtml();
		else if (this.step === "handover") panel = this.handoverHtml();
		else panel = this.collectHtml();
		const focused =
			document.activeElement && body.contains(document.activeElement)
				? document.activeElement
				: null;
		const keep = focused && focused.dataset && focused.dataset.field ? focused.dataset : null;
		const number = TcFlow.WASTE_STEPS.indexOf(step) + 1;
		body.innerHTML = `${scan}${hand}${this.msgHtml()}<section class="tlw-panel" aria-busy="${
			this.busy
		}">
			<h3>${twEsc(`${number}. ${__(step.label)}`)}</h3>${panel}</section>`;
		this.bindPad();
		let target = null;
		if (keep)
			target = [...body.querySelectorAll(`[data-field="${keep.field}"]`)].find(
				(el) =>
					el.dataset.form === keep.form &&
					(el.dataset.id || "") === (keep.id || "") &&
					(el.dataset.type || "") === (keep.type || "") &&
					(el.dataset.room || "") === (keep.room || "")
			);
		target = target || body.querySelector("#tww-scan-input");
		if (target) target.focus({ preventScroll: true });
	}

	colorText(type) {
		const row = (this.types || []).find((item) => item.name === type);
		return row && row.color_code ? __(row.color_code, null, "Waste Type") : "";
	}

	collectHtml() {
		const L = TcFlowLinen;
		const form = this.collect;
		if (this.done) return this.doneHtml();
		if (!form.giver)
			return `<p class="tcf-note">${twEsc(
				__("Scan the employee card of the person handing over the waste.")
			)}</p><p class="tcf-note">${twEsc(__("The department is taken from the card."))}</p>`;
		const types = (this.types || []).map((row) => row.name);
		const lines = form.lines
			.map((line) => {
				const type = (this.types || []).find((row) => row.name === line.type);
				const qty = TcFlowWaste.bags(line.qty);
				const kg = L.num(line.kg);
				const converted = type && qty && kg == null ? L.fmt(type.std_weight_kg * qty) : "";
				const source = form.cart
					? __("Shared from the cart weight")
					: line.source === "Scale"
					? __("From the scale")
					: line.source === "Manual"
					? __("Typed by hand")
					: converted
					? __("Converted from bags")
					: "";
				return `<tr>
					<td><select class="tcf-select" data-form="line" data-field="type" data-id="${line.id}">
						<option value="">${twEsc(__("Choose the waste type"))}</option>
						${types
							.map(
								(name) =>
									`<option value="${twEsc(name)}"${
										name === line.type ? " selected" : ""
									}>${twEsc(name)}</option>`
							)
							.join("")}</select>
						${
							type
								? `<small class="tlw-hint">${twEsc(
										this.colorText(line.type)
								  )} · ${twEsc(
										__("standard {0} kg per bag", [L.fmt(type.std_weight_kg)])
								  )}</small>`
								: ""
						}</td>
					<td><input class="tcf-input" type="text" inputmode="numeric" data-form="line" data-field="qty"
						data-id="${line.id}" value="${twEsc(line.qty)}" aria-label="${twEsc(__("Bags or Bins"))}"></td>
					<td>${
						form.cart
							? `<small class="tlw-hint">${twEsc(source)}</small>`
							: `<input class="tcf-input" type="text" inputmode="decimal" data-form="line" data-field="kg"
						data-id="${line.id}" value="${twEsc(line.kg)}" placeholder="${twEsc(converted)}"
						aria-label="${twEsc(__("Weight (kg)"))}">`
					}</td>
					<td>${
						form.cart
							? ""
							: `<span class="tcf-dot" data-tone="neutral">${twEsc(
									source || "—"
							  )}</span>
						<button type="button" class="tcf-btn tcf-btn-secondary tlw-small" data-tww="weigh" data-id="${
							line.id
						}">${twEsc(__("Read scale"))}</button>${
									line.source === "Manual" && kg != null
										? `<label class="tlw-check"><input type="checkbox" data-form="line" data-field="confirmed"
									data-id="${line.id}"${line.confirmed ? " checked" : ""}> ${twEsc(
												__("Confirm typed weight")
										  )}</label>`
										: ""
							  }`
					}</td>
					<td><button type="button" class="tcf-btn tcf-btn-secondary tlw-small" data-tww="mis" data-id="${
						line.id
					}"
						aria-pressed="${line.mis}">${twEsc(
					line.mis ? "✓ " + __("Misclassified") : __("Correctly sorted")
				)}</button></td>
					<td><button type="button" class="tlw-link" data-tww="remove-line" data-id="${line.id}">${twEsc(
					__("Remove", null, "Linen Workspace")
				)}</button></td></tr>${
					line.mis
						? `<tr class="tlw-sub"><td colspan="6"><div class="tlw-msg" data-tone="warn"><p class="tlw-msg-title">${twEsc(
								__(
									"Misclassified bags are held until R02 releases them; a nonconformity is opened for the department."
								)
						  )}</p><input class="tcf-input" type="text" data-form="line" data-field="misNote" data-id="${
								line.id
						  }"
								value="${twEsc(line.misNote)}" placeholder="${twEsc(
								__("What is misclassified, e.g. a battery in the yellow bag")
						  )}"></div></td></tr>`
						: ""
				}`;
			})
			.join("");
		return `<div class="tlw-msg" data-tone="pass"><p class="tlw-msg-title">${twEsc(
			__("Handed over by {0} · {1}", [form.giver.employee_name, form.giver.department])
		)}</p><p class="tlw-hint">${twEsc(__("The department is taken from the card."))}</p>
			<div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary tlw-small" data-tww="other-card">${twEsc(
				__("Scan another card")
			)}</button></div></div>
			<div class="tlw-field"><span>${twEsc(__("Weighing"))}</span>${this.seg(
			"collect",
			"cart",
			[
				["0", __("Weigh each line")],
				["1", __("Only the total weight of the cart is known")],
			],
			form.cart ? "1" : "0"
		)}</div>
			${
				form.cart
					? `${this.input(
							"collect",
							"total_kg",
							form.total_kg,
							__("Total weight of the cart (kg)"),
							'inputmode="decimal"'
					  )}
				<p class="tcf-note">${twEsc(
					__("The weight is shared between the lines by the standard weight.")
				)}</p>`
					: ""
			}
			<table class="tcf-table tlw-table"><thead><tr><th>${twEsc(__("Waste Type"))}</th><th>${twEsc(
			__("Bags or Bins")
		)}</th><th>${twEsc(__("Weight (kg)"))}</th><th>${twEsc(
			__("Weight source")
		)}</th><th>${twEsc(
			__("Sorting")
		)}</th><th></th></tr></thead><tbody>${lines}</tbody></table>
			<div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary" data-tww="add-line">+ ${twEsc(
				__("Add line")
			)}</button></div>
			${this.input("collect", "note", form.note, __("Note", null, "Linen Workspace"))}
			<div class="tlw-submit"><button type="button" class="tcf-btn tcf-btn-wide" data-tww="record-collect"${
				this.busy ? " disabled" : ""
			}>${twEsc(__("Record collection"))}</button></div>`;
	}

	doneHtml() {
		const done = this.done;
		const rows = (done.containers || [])
			.map(
				(row) => `<tr><td class="tcf-code">${twEsc(row.name)}</td><td>${twEsc(
					row.waste_type
				)}</td>
				<td class="tcf-num">${twEsc(TcFlowLinen.fmt(row.weight_kg))}</td>
				<td><span class="tcf-dot" data-tone="${row.status === "Held" ? "fail" : "pass"}">${twEsc(
					row.status === "Held" ? __("On hold") : __("Collected")
				)}</span></td></tr>`
			)
			.join("");
		return `<table class="tcf-table tlw-table"><thead><tr><th>${twEsc(
			__("Container Code")
		)}</th><th>${twEsc(__("Waste Type"))}</th><th class="tcf-num">${twEsc(
			__("Weight (kg)")
		)}</th><th>${twEsc(
			__("Status", null, "Linen Workspace")
		)}</th></tr></thead><tbody>${rows}</tbody></table>
			<div class="tlw-field"><span>${twEsc(__("Acknowledgement by the department"))}</span>${
			this.acknowledged
				? `<span class="tcf-dot" data-tone="pass">${twEsc(
						__("The ward acknowledged this collection.")
				  )}</span>`
				: `<span class="tcf-dot" data-tone="warn">${twEsc(
						__("Ask the ward staff to scan their card in the box at the top.")
				  )}</span>`
		}</div>
			<div class="tlw-actions">
				${
					done.label_jobs > 0
						? `<button type="button" class="tcf-btn tcf-btn-secondary" data-tww="labels">${twEsc(
								__("Print {0} bag label(s)", [done.label_jobs])
						  )}</button>`
						: ""
				}
				<button type="button" class="tcf-btn tcf-btn-secondary" data-tww="receipt">${twEsc(
					__("Print receipt")
				)}</button>
				<button type="button" class="tcf-btn" data-tww="new-collection">${twEsc(
					__("New collection")
				)}</button>
			</div>`;
	}

	storeHtml() {
		const stock = this.stock || {};
		const location = this.location
			? `<div class="tlw-msg" data-tone="info"><p class="tlw-msg-title">${twEsc(
					__("Storage location: {0} {1}", [
						this.location.name,
						this.location.location_name || "",
					])
			  )}${this.location.is_cold ? ` · ${twEsc(__("Cold room"))}` : ""}</p>
				<p>${twEsc(__("Scan each bag (CT-) to store it here."))}</p>
				<div class="tlw-actions"><button type="button" class="tcf-btn tcf-btn-secondary tlw-small" data-tww="other-location">${twEsc(
					__("Scan another location")
				)}</button></div></div>`
			: `<p class="tcf-note">${twEsc(
					__(
						"Scan the location (KE-), then scan each bag (CT-). Scanning a collection (TG-) stores all its bags at their default location."
					)
			  )}</p>`;
		const tone = (state) =>
			state === "Overdue" ? "fail" : state === "Due Soon" ? "warn" : "pass";
		const label = (state) =>
			state === "Overdue"
				? __("Past the limit")
				: state === "Due Soon"
				? __("Close to the limit")
				: __("Within the limit");
		const rooms = (stock.cold_rooms || [])
			.map(
				(room) => `<div class="tlw-room">
				<b>${twEsc(room.location_name || room.location)}</b> <span class="tcf-code">${twEsc(
					room.location
				)}</span>
				<p class="tlw-hint">${twEsc(
					__("Last temperature: {0}", [
						room.temperature != null
							? `${TcFlowLinen.fmt(room.temperature, 1)} °C`
							: "—",
					])
				)}${
					room.in_breach
						? ` <span class="tcf-dot" data-tone="fail">${twEsc(
								__("Above the limit")
						  )}</span>`
						: ""
				}</p>
				<div class="tlw-actions"><input class="tcf-input tlw-temp" type="text" inputmode="decimal" data-form="temp"
					data-field="temperature" data-room="${twEsc(room.location)}" value="${twEsc(
					this.temps[room.location] || ""
				)}"
					aria-label="${twEsc(__("Temperature (°C)"))}" placeholder="°C">
				<button type="button" class="tcf-btn tcf-btn-secondary" data-tww="temperature" data-value="${twEsc(
					room.location
				)}">${twEsc(__("Record temperature"))}</button></div></div>`
			)
			.join("");
		const summary = (stock.summary || []).length
			? `<table class="tcf-table tlw-table"><thead><tr><th>${twEsc(
					__("Waste Type")
			  )}</th><th>${twEsc(__("Storage Location"))}</th><th class="tcf-num">${twEsc(
					__("Bags or Bins")
			  )}</th><th class="tcf-num">${twEsc(__("Weight (kg)"))}</th><th>${twEsc(
					__("Time Left")
			  )}</th><th>${twEsc(
					__("Status", null, "Linen Workspace")
			  )}</th></tr></thead><tbody>${stock.summary
					.map(
						(row) => `<tr><td>${twEsc(row.waste_type)}</td><td>${twEsc(
							row.location
								? `${row.location_name || row.location}`
								: __("Not stored yet")
						)}</td><td class="tcf-num">${twEsc(
							row.bags
						)}</td><td class="tcf-num">${twEsc(
							TcFlowLinen.fmt(row.weight_kg)
						)}</td><td>${twEsc(TcFlowWaste.timeLeft(row.remaining_minutes))}</td>
						<td><span class="tcf-dot" data-tone="${tone(row.state)}">${twEsc(
							label(row.state)
						)}</span></td></tr>`
					)
					.join("")}</tbody></table>`
			: `<p class="tcf-empty">${twEsc(__("No collected bag is waiting or stored."))}</p>`;
		const urgent = (stock.containers || []).filter((row) => row.state !== "OK");
		const urgentTable = urgent.length
			? `<h4 class="tlw-sub-title">${twEsc(__("Bags close to the limit"))}</h4>
			<table class="tcf-table tlw-table"><thead><tr><th>${twEsc(__("Container Code"))}</th><th>${twEsc(
					__("Waste Type")
			  )}</th><th>${twEsc(__("Time Left"))}</th><th>${twEsc(
					__("Status", null, "Linen Workspace")
			  )}</th></tr></thead><tbody>${urgent
					.map(
						(row) => `<tr><td class="tcf-code">${twEsc(row.name)}</td><td>${twEsc(
							row.waste_type
						)}</td>
						<td>${twEsc(TcFlowWaste.timeLeft(row.remaining_minutes))}</td>
						<td><span class="tcf-dot" data-tone="${tone(row.state)}">${twEsc(
							label(row.state)
						)}</span></td></tr>`
					)
					.join("")}</tbody></table>`
			: "";
		return `${location}
			${
				rooms
					? `<h4 class="tlw-sub-title">${twEsc(
							__("Cold rooms")
					  )}</h4><div class="tlw-rooms">${rooms}</div>`
					: ""
			}
			<h4 class="tlw-sub-title">${twEsc(__("Waste in the store"))}</h4>${summary}${urgentTable}`;
	}

	handoverHtml() {
		if (this.handed && !this.doc)
			return `<div class="tlw-actions"><button type="button" class="tcf-btn" data-tww="new-handover">${twEsc(
				__("New handover")
			)}</button></div>`;
		const options = this.options || {};
		if (!this.doc) {
			const vendors = options.vendors || [];
			if (!vendors.length)
				return `<div class="tlw-msg" data-tone="info"><p class="tlw-msg-title">${twEsc(
					__("No valid vendor")
				)}</p><p>${twEsc(__("No vendor has a valid license and contract."))}</p><p>${twEsc(
					__("Ask R09 to update the vendors.")
				)}</p></div>`;
			return `<label class="tlw-field"><span>${twEsc(__("Treatment Vendor"))}</span>
				<select class="tcf-select" data-form="handover" data-field="vendor">
					<option value="">${twEsc(__("Choose the treatment vendor"))}</option>
					${vendors
						.map(
							(row) =>
								`<option value="${twEsc(row.name)}"${
									row.name === this.handover.vendor ? " selected" : ""
								}>${twEsc(
									`${row.vendor_name || row.name} — ${__(
										"license valid to {0}",
										[
											row.license_valid_to
												? frappe.datetime.str_to_user(row.license_valid_to)
												: "—",
										]
									)} — ${(row.waste_types || []).join(", ")}`
								)}</option>`
						)
						.join("")}
				</select></label>
				<p class="tcf-note">${twEsc(
					__("Only vendors with a valid license and contract can be chosen.")
				)}</p>
				<div class="tlw-submit"><button type="button" class="tcf-btn tcf-btn-wide" data-tww="start-handover"${
					this.busy ? " disabled" : ""
				}>${twEsc(__("Start handover"))}</button></div>`;
		}
		const doc = this.doc;
		const form = this.handover;
		const inDoc = new Set(doc.containers || []);
		const fifo = (doc.waste_types || [])
			.map((type) => {
				const bags = ((options.fifo || {})[type] || []).filter(
					(row) => !inDoc.has(row.name) && !row.on_handover
				);
				if (!bags.length) return "";
				return `<tr><td>${twEsc(type)}</td><td>${twEsc(
					bags
						.slice(0, 5)
						.map((row) => row.name)
						.join(", ") + (bags.length > 5 ? " …" : "")
				)}</td><td class="tcf-num">${twEsc(
					bags.length
				)}</td><td><button type="button" class="tcf-btn tcf-btn-secondary tlw-small"
					data-tww="add-type" data-value="${twEsc(type)}">${twEsc(
					__("Add all of {0}", [type])
				)}</button></td></tr>`;
			})
			.join("");
		const bags = (doc.containers || [])
			.map(
				(code) => `<li><span class="tcf-code">${twEsc(code)}</span>
				<button type="button" class="tlw-link" data-tww="remove-bag" data-value="${twEsc(code)}">${twEsc(
					__("Remove", null, "Linen Workspace")
				)}</button></li>`
			)
			.join("");
		const rows = TcFlowWaste.handoverRows(doc, form);
		const approval = TcFlowWaste.needsApproval(rows);
		const weights = rows
			.map(
				(row) => `<tr><td>${twEsc(row.type)}</td><td class="tcf-num">${twEsc(row.qty)}</td>
				<td class="tcf-num">${twEsc(TcFlowLinen.fmt(row.collected))}</td>
				<td><input class="tcf-input" type="text" inputmode="decimal" data-form="weight" data-field="kg"
					data-type="${twEsc(row.type)}" value="${twEsc(row.kg)}" aria-label="${twEsc(
					__("Handed over (kg)")
				)}">
					<button type="button" class="tcf-btn tcf-btn-secondary tlw-small" data-tww="weigh-handover" data-value="${twEsc(
						row.type
					)}">${twEsc(__("Read scale"))}</button>
					${
						row.source === "Manual" && row.kg
							? `<label class="tlw-check"><input type="checkbox" data-form="weight" data-field="confirmed"
							data-type="${twEsc(row.type)}"${row.confirmed ? " checked" : ""}> ${twEsc(
									__("Confirm typed weight")
							  )}</label>`
							: row.source === "Scale"
							? `<span class="tcf-dot" data-tone="neutral">${twEsc(
									__("From the scale")
							  )}</span>`
							: ""
					}</td>
				<td>${
					row.diff == null
						? "—"
						: `<span class="tcf-dot" data-tone="${row.over ? "fail" : "pass"}">${twEsc(
								`${TcFlowLinen.fmt(row.diff, 1)} % · ${
									row.over
										? __("Above the difference limit")
										: __("Within the limit")
								}`
						  )}</span>`
				}</td></tr>`
			)
			.join("");
		const documents = doc.needs_document
			? `<div class="tlw-row">
					${this.input(
						"handover",
						"hazard_document_no",
						form.hazard_document_no,
						__("Hazardous Waste Document No")
					)}
					${this.input(
						"handover",
						"transporter",
						form.transporter,
						__("Transporter", null, "Waste Handover")
					)}
					${this.input("handover", "contract_no", form.contract_no, __("Contract No"))}
					${this.input("handover", "vehicle_plate", form.vehicle_plate, __("Vehicle Plate"))}
				</div>
				<div class="tlw-field"><span>${twEsc(__("Hazardous waste document"))}</span>${this.seg(
					"handover",
					"pending",
					[
						["0", __("Document is here")],
						["1", __("Document comes later")],
					],
					form.pending ? "1" : "0"
			  )}</div>
				<p class="tcf-note">${twEsc(
					__("The document scan and the minutes photo are attached on the Desk form.")
				)}</p>`
			: `<div class="tlw-row">${this.input(
					"handover",
					"vehicle_plate",
					form.vehicle_plate,
					__("Vehicle Plate")
			  )}</div>`;
		const variance = approval
			? `<div class="tlw-msg" data-tone="warn"><p class="tlw-msg-title">${twEsc(
					__("The weight differs by more than {0} %: R02 approves on this station.", [
						TC_WASTE_VARIANCE,
					])
			  )}</p><div class="tlw-row">
					${this.input("handover", "variance_reason", form.variance_reason, __("Weight Difference Reason"))}
					${this.input("handover", "r02_card", form.r02_card, __("R02 card"))}
					<label class="tlw-field"><span>${twEsc(
						__("R02 PIN")
					)}</span><input class="tcf-input" type="password"
						inputmode="numeric" autocomplete="off" data-form="handover" data-field="r02_pin" value="${twEsc(
							form.r02_pin
						)}"></label>
				</div></div>`
			: "";
		const skipped = (doc.fifo_skipped || []).length
			? `<div class="tlw-msg" data-tone="warn"><p class="tlw-msg-title">${twEsc(
					__("Older bags were skipped")
			  )}</p><p>${twEsc(
					__("Older bags stay in the store: {0}.", [doc.fifo_skipped.join(", ")])
			  )}</p>
				${this.input(
					"handover",
					"fifo_reason",
					form.fifo_reason,
					__("Reason for Skipping Older Bags")
				)}</div>`
			: "";
		return `<div class="tlw-msg" data-tone="info"><p class="tlw-msg-title">${twEsc(
			__("Handover {0} to {1}", [doc.name, this.vendorName(doc.vendor)])
		)}</p><p>${twEsc(__("Scan each bag (CT-) or add the oldest bags of a type."))}</p></div>
			${
				fifo
					? `<h4 class="tlw-sub-title">${twEsc(
							__("Suggested first (oldest first)")
					  )}</h4>
			<table class="tcf-table tlw-table"><thead><tr><th>${twEsc(__("Waste Type"))}</th><th>${twEsc(
							__("Oldest bags")
					  )}</th><th class="tcf-num">${twEsc(
							__("Bags or Bins")
					  )}</th><th></th></tr></thead><tbody>${fifo}</tbody></table>`
					: ""
			}
			<h4 class="tlw-sub-title">${twEsc(__("Bags on this handover"))} (${twEsc(
			(doc.containers || []).length
		)})</h4>
			${
				bags
					? `<ul class="tlw-bags">${bags}</ul>`
					: `<p class="tcf-empty">${twEsc(__("No bag yet."))}</p>`
			}
			${skipped}
			${
				rows.length
					? `<h4 class="tlw-sub-title">${twEsc(__("Weight handed over"))}</h4>
			<table class="tcf-table tlw-table"><thead><tr><th>${twEsc(
				__("Waste Type")
			)}</th><th class="tcf-num">${twEsc(
							__("Bags or Bins")
					  )}</th><th class="tcf-num">${twEsc(__("Collected (kg)"))}</th><th>${twEsc(
							__("Handed over (kg)")
					  )}</th><th>${twEsc(
							__("Difference")
					  )}</th></tr></thead><tbody>${weights}</tbody></table>
			${variance}${documents}
			<div class="tlw-row">${this.input(
				"handover",
				"vendor_signer",
				form.vendor_signer,
				__("Vendor Representative")
			)}</div>
			<div class="tlw-field"><span>${twEsc(__("Vendor representative signs here"))}</span>
				<canvas class="tlw-pad" width="${TC_WASTE_PAD.width}" height="${TC_WASTE_PAD.height}"></canvas>
				<button type="button" class="tlw-link" data-tww="clear-pad">${twEsc(
					__("Clear signature")
				)}</button></div>
			<p class="tcf-note">${twEsc(
				__("You sign for the hospital with the card of this station session.")
			)}</p>
			<div class="tlw-submit"><button type="button" class="tcf-btn tcf-btn-wide" data-tww="record-handover"${
				this.busy ? " disabled" : ""
			}>${twEsc(approval ? __("Approve and record") : __("Record handover"))}</button></div>`
					: ""
			}`;
	}
}

window.TcFlowWaste = TcFlowWaste;
window.TcWasteWork = TcWasteWork;
