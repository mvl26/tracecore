/* global tcPackLabel, tcPackLabelHtml, tcErrorTitle, tcGuideButton */
/* global uuid4, clientTs, esc */
// Màn T6 kho vô khuẩn (SCR-11, FEAT-025) trên Page station.
// Frappe nối file này sau station.js (hook page_js) nên dùng chung uuid4/clientTs/esc.
// TraceCoreStation giao cho T6Storage khi trạm là bước T6: một ô quét duy nhất; quét Cycle ID mở thẻ gói (kèm năm
// cổng), quét mã kệ KE- thì nhập kho hoặc chuyển vị trí. Lỗi chặn = alert-error inline (kết quả → lý do → hành động).

const T6_SCAN = "tracecore.v1.putaway.scan";
const T6_OVERVIEW = "tracecore.v1.putaway.overview";
const T6_DAMAGED = "tracecore.v1.pack.mark_damaged";
// FEAT-107: phiếu nhập kho vô khuẩn, nhập lại kho có checklist; SCR-76 trên PDA (màn ≤ 480 px)
const T6_RECEIPT_SUBMIT = "tracecore.v1.putaway.receipt_submit";
const T6_REJECT = "tracecore.v1.putaway.restock_reject";
const T6_PDA_QUERY = "(max-width: 480px)";
// từ chối của lần quét kệ không làm gói đang mở hết ý nghĩa: giữ thẻ gói để quét lại kệ khác
const T6_KEEP_PACK_CODES = [
	"LOCATION_NOT_FOUND",
	"LOCATION_INACTIVE",
	"PACK_ALREADY_ON_LOCATION",
	"SCAN_INVALID",
	"RESTOCK_CHECKLIST_FAILED",
];
const T6_PACK_BADGE = {
	Released: "g",
	"In Sterile Stock": "g",
	Packed: "",
	"In Load": "",
	Quarantine: "o",
	Void: "x",
	Recalled: "r",
};

function t6Date(value) {
	const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(value || "");
	return m ? `${m[3]}/${m[2]}/${m[1]}` : "";
}

function t6GateLabel(step) {
	return (window.tcGateLabels || {})[step] || step;
}

class T6Storage {
	constructor(station) {
		this.station = station;
		this.result = station.result;
		this.input = station.input;
		this.pending = null; // yêu cầu chưa có câu trả lời dứt khoát: Thử lại gửi lại y nguyên key + client_ts
		this.offline = false;
		this.busy = null;
		this.overview = null;
		this.pack = null; // thẻ gói đang mở (pack.scan kind=pack)
		this.notice = null;
		this.damaging = false; // đang nhập lý do báo rách/ướt
		this.reasonError = false;
		this.ticks = new Set(); // mục checklist nhập lại kho đã tick của gói đang mở
		this.watchSurface();
	}

	// SCR-76: cùng màn trên PDA; bề rộng ≤ 480 px đặt surface PDA (một cột, nút full-width)
	watchSurface() {
		if (!window.matchMedia) return;
		const query = window.matchMedia(T6_PDA_QUERY);
		const apply = () => {
			this.station.root.dataset.surface = query.matches ? "PDA" : "STN";
		};
		apply();
		if (query.addEventListener) query.addEventListener("change", apply);
	}

	get dialogOpen() {
		return this.damaging; // ô lý do giữ focus, ô quét không giành lại
	}

	// Hết phiên trạm (rút thẻ, idle 10 phút, đổi người): xóa gói đang mở, tồn kho và yêu cầu dở của người trước
	clearSession() {
		this.pending = null;
		this.busy = null;
		this.offline = false;
		this.overview = null;
		this.pack = null;
		this.notice = null;
		this.damaging = false;
		this.reasonError = false;
		this.ticks = new Set();
		this.input.placeholder = __("Scan the pack code (post-sterilization label)...");
		this.input.setAttribute(
			"aria-label",
			__("Scan the pack code (post-sterilization label)...")
		);
	}

	openPack() {
		return this.pack ? this.pack.cycle_id : null;
	}

	// A-120: đang mở một gói thì panel Chọn tay có thêm loại Kệ (chọn kệ thay cho quét KE-)
	pickLocation() {
		return Boolean(this.pack);
	}

	// ---- quét và gọi RPC ----
	async scan(raw) {
		raw = (raw || "").trim();
		this.input.value = "";
		if (!raw) return this.station.focus();
		if (this.station.isOffline()) return this.station.setOffline(true);
		this.damaging = false;
		const args = { raw, station: this.station.station, open_pack: this.openPack() };
		if (this.pack && this.pack.restock) args.checklist = JSON.stringify([...this.ticks]);
		await this.request(T6_SCAN, args, (res) => this.onScan(res));
	}

	async request(method, args, onOk) {
		if (this.busy || !this.station.session) return;
		const version = this.station.sessionVersion;
		const sig = method + JSON.stringify(args);
		if (!this.pending || this.pending.sig !== sig) {
			this.pending = { sig, method, args, onOk, key: uuid4(), ts: clientTs() };
		}
		const pending = this.pending;
		this.busy = method;
		let response = null;
		let failure = null;
		const started = performance.now();
		try {
			response = await this.station.rpc(
				method,
				{ ...args, client_ts: pending.ts },
				pending.key
			);
		} catch (error) {
			failure = error;
		}
		// phiên đã kết thúc hoặc đổi người trong lúc chờ: clearSession đã xóa màn, bỏ câu trả lời cũ
		if (version !== this.station.sessionVersion || (failure && failure.sessionEnded)) return;
		if (!failure) {
			this.pending = null;
			this.result.dataset.ms = String(Math.round(performance.now() - started));
		}
		this.busy = null;
		if (!failure) this.markOnline();
		if (failure) this.failure(failure);
		else if (response && response.ok === false) this.reject(response.error);
		else onOk(response);
		this.station.focus();
	}

	markOnline() {
		if (!this.offline) return;
		this.offline = false;
		this.station.manualOffline = false;
		this.station.banner.hidden = true;
		this.station.root.dataset.offline = "0";
	}

	retry() {
		this.station.manualOffline = false;
		if (!navigator.onLine) return this.station.setOffline(true);
		this.station.setOffline(false);
		const pending = this.pending;
		if (pending) return this.request(pending.method, pending.args, pending.onOk);
		this.notice = null;
		this.show();
	}

	failure(error) {
		if (error.offline && navigator.onLine === false) return this.station.setOffline(true);
		if (error.status >= 400 && error.status < 500) this.pending = null;
		let notice;
		if (error.offline) {
			notice = {
				title: __("No answer from the server"),
				reason: __(
					"The request got no answer in time; the server may already have recorded it."
				),
				action: __("Retry: the same request is sent again and is never recorded twice."),
			};
		} else if (error.status === 403) {
			notice = {
				title: __("Not permitted"),
				reason: __("This account cannot store packs at this station."),
				action: __("Log in with the station account or call R10."),
			};
		} else {
			notice = {
				title: __("Server error"),
				reason: __("The server could not process the request ({0}).", [
					error.status || "?",
				]),
				action: __("Retry, or call R02 if it happens again."),
			};
		}
		this.notice = { variant: "error", technical: true, ...notice };
		this.show();
	}

	reject(error) {
		if (!T6_KEEP_PACK_CODES.includes(error.code)) this.pack = null;
		this.notice = { variant: "error", ...error };
		this.show();
	}

	onScan(res) {
		this.notice = null;
		if (res.kind === "pack") {
			this.pack = res.pack;
			this.ticks = new Set();
		} else if (res.kind === "stored") {
			const done = res.stored;
			const titles = {
				Move: __("Pack {0} moved to {1}", [this.packName(done), done.location]),
				Return: __("Pack {0} returned to stock on {1}", [
					this.packName(done),
					done.location,
				]),
			};
			const receipt = done.receipt
				? " · " + __("Receipt {0}: {1} packs", [done.receipt, done.receipt_count])
				: "";
			this.notice = {
				variant: "ok",
				title:
					titles[done.action] ||
					__("Pack {0} stored on {1}", [this.packName(done), done.location]),
				reason: __("Use-by date {0}", [t6Date(done.expiry)]) + receipt,
				action: __("Scan the next pack."),
			};
			this.pack = null;
		}
		this.show();
		if (res.kind === "stored") this.loadOverview(); // tồn và danh sách hết hạn đã đổi
		if (res.kind === "stored") this.station.offerNextStation("PUTAWAY"); // A-117: cất kho xong → mã vạch sang cấp phát
	}

	// ---- thao tác trên màn ----
	onAction(action, button) {
		const handlers = {
			retry: () => this.retry(),
			tick: () => this.toggleTick(button && button.dataset.key),
			"restock-reject": () => this.rejectRestock(),
			"receipt-submit": () => this.submitReceipt(button && button.dataset.receipt),
			damaged: () => this.startDamaged(),
			"damaged-cancel": () => this.cancelDamaged(),
			"damaged-submit": () => this.submitDamaged(),
			"close-pack": () => {
				this.pack = null;
				this.notice = null;
				this.show();
			},
		};
		if (!handlers[action]) return false; // offline, call-r02: TraceCoreStation xử lý
		handlers[action]();
		return true;
	}

	// ---- nhập lại kho (FEAT-107) ----
	toggleTick(key) {
		if (!key || !this.pack || !this.pack.restock) return;
		if (this.ticks.has(key)) this.ticks.delete(key);
		else this.ticks.add(key);
		this.show();
	}

	rejectRestock() {
		if (!this.pack || !this.pack.restock) return;
		const cycleId = this.openPack();
		const failed = this.pack.restock.checklist
			.map((item) => item.key)
			.filter((key) => !this.ticks.has(key));
		this.request(
			T6_REJECT,
			{ cycle_id: cycleId, station: this.station.station, failed: JSON.stringify(failed) },
			() => {
				this.notice = {
					variant: "ok",
					title: __("Pack {0} was not taken back into stock", [cycleId]),
					reason: __("The Cycle ID is voided; the set is waiting for receipt."),
					action: __("Take the set to the dirty zone."),
				};
				this.pack = null;
				this.show();
				this.loadOverview();
			}
		);
	}

	submitReceipt(receipt) {
		if (!receipt) return;
		this.request(T6_RECEIPT_SUBMIT, { receipt, station: this.station.station }, (res) => {
			this.notice = {
				variant: "ok",
				title: __("Receipt {0} booked", [res.receipt.name]),
				reason: __("{0} packs", [res.receipt.pack_count]),
				action: __("The print dialog opens; scan the next pack to start a new receipt."),
			};
			if (res.print_url) window.open(res.print_url, "_blank", "noopener");
			this.loadOverview();
		});
	}

	startDamaged() {
		if (!this.pack || this.pack.status !== "In Sterile Stock") return;
		this.damaging = true;
		this.reasonError = false;
		this.show();
		const box = this.result.querySelector("#tc-t6-reason");
		if (box) box.focus();
	}

	cancelDamaged() {
		this.damaging = false;
		this.show();
		this.station.focus();
	}

	submitDamaged() {
		const box = this.result.querySelector("#tc-t6-reason");
		const reason = box ? box.value.trim() : "";
		if (!reason) {
			this.reasonError = true;
			this.show();
			const again = this.result.querySelector("#tc-t6-reason");
			if (again) again.focus();
			return;
		}
		const cycleId = this.openPack();
		this.damaging = false;
		this.request(
			T6_DAMAGED,
			{ cycle_id: cycleId, reason, station: this.station.station },
			() => {
				this.notice = {
					variant: "ok",
					title: __("Pack {0} is no longer valid", [cycleId]),
					reason: __("The set is waiting to go back to the dirty zone."),
					action: __("Take the pack to the dirty zone."),
				};
				this.pack = null;
				this.show();
				this.loadOverview();
			}
		);
	}

	// ---- trạng thái mạng ----
	setOffline(offline) {
		this.offline = offline;
		this.show();
	}

	// ---- render ----
	show() {
		this.updatePlaceholder();
		if (this.offline && !this.pack) {
			return this.station.setState("offline", this.offlineHtml());
		}
		if (!this.pack && !this.overview && !this.notice && !this.busy) {
			this.loadOverview();
			return this.station.renderLoading();
		}
		const state = this.notice && this.notice.variant === "error" ? "error" : "result";
		this.station.setState(
			state,
			`<div class="tc-t6">
				<div data-region="notice">${this.noticeHtml()}</div>
				${this.pack ? this.packHtml() : this.overviewHtml()}
			</div>`
		);
		this.station.form.classList.toggle("is-error", state === "error");
		if (this.damaging) {
			const box = this.result.querySelector("#tc-t6-reason");
			if (box) box.focus();
		}
	}

	loadOverview() {
		if (this.busy) return;
		this.request(T6_OVERVIEW, { station: this.station.station }, (res) => {
			this.overview = res;
			this.show();
		});
	}

	updatePlaceholder() {
		const text = this.pack
			? __("Scan the shelf code (KE-)...")
			: __("Scan the pack code (post-sterilization label)...");
		this.input.placeholder = text;
		this.input.setAttribute("aria-label", text);
	}

	alertHtml(notice, buttons = "") {
		const variant = notice.variant || "error";
		const icon = { error: "&#10005;", warn: "!", ok: "&#10003;", info: "i" }[variant];
		const items = (notice.items || []).map((item) => `<li>${esc(item)}</li>`).join("");
		return `<div class="tc-alert tc-alert-${variant}" role="${
			variant === "error" ? "alert" : "status"
		}">
			<p class="tc-alert-title"><span aria-hidden="true">${icon}</span> ${esc(tcErrorTitle(notice))}</p>
			${notice.reason ? `<p class="tc-alert-reason">${esc(notice.reason)}</p>` : ""}
			${items ? `<ul class="tc-alert-items">${items}</ul>` : ""}
			${notice.action ? `<p class="tc-alert-action">${esc(notice.action)}</p>` : ""}
			${tcGuideButton(notice)}
			${buttons}
		</div>`;
	}

	standardButtons() {
		return `<div class="tc-actions">
			<button type="button" class="tc-btn tc-btn-primary" data-action="retry">${esc(
				__("Retry")
			)}</button>
			<button type="button" class="tc-btn tc-btn-secondary" data-action="offline">${esc(
				__("Switch to offline")
			)}</button>
			<button type="button" class="tc-btn tc-btn-secondary" data-action="call-r02">${esc(
				__("Call R02")
			)}</button>
		</div>`;
	}

	offlineHtml() {
		return this.alertHtml(
			{
				variant: "info",
				title: __("Station offline"),
				reason: __("Storing packs needs a network connection."),
				action: __("Retry when the connection returns."),
			},
			`<div class="tc-actions">
				<button type="button" class="tc-btn tc-btn-primary" data-action="retry">${esc(
					__("Retry")
				)}</button>
				<button type="button" class="tc-btn tc-btn-secondary" data-action="call-r02">${esc(
					__("Call R02")
				)}</button>
			</div>`
		);
	}

	noticeHtml() {
		let html = "";
		if (this.offline) html += this.offlineHtml();
		if (this.busy) {
			html += `<p class="tc-loading" role="status" aria-busy="true">${esc(
				__("Loading...")
			)}</p>`;
		}
		if (this.notice) {
			html += this.alertHtml(
				this.notice,
				this.notice.technical
					? this.standardButtons()
					: this.station.businessButtons(this.notice)
			);
		}
		return html;
	}

	gateHtml(gate) {
		let cls = "";
		let mark = "&#9675; ";
		let text = __("Pending", null, "Step Gate Result");
		if (gate.result === "Pass") {
			[cls, mark, text] = ["ok", "&#10003; ", __("Pass", null, "Step Gate Result")];
		} else if (gate.result === "Fail") {
			[cls, mark, text] = ["bad", "&#10005; ", __("Fail", null, "Step Gate Result")];
		}
		return `<div class="tc-gate${cls ? " tc-gate-" + cls : ""}">
			<small>${esc(t6GateLabel(gate.step))}</small>
			<b><span aria-hidden="true">${mark}</span>${esc(text)}</b>
		</div>`;
	}

	packHtml() {
		const pack = this.pack;
		const variant = T6_PACK_BADGE[pack.status] || "";
		const stored = pack.status === "In Sterile Stock";
		const hint = stored
			? __("Pack is on {0}. Scan another shelf to move it.", [pack.location])
			: __("Scan the shelf code (KE-) to store the pack.");
		return `<section class="tc-t6-block" aria-label="${esc(__("Pack"))}">
			<div class="tc-res-head">
				<b class="tc-code">${esc(pack.cycle_id)}</b>
				<span class="tc-badge${variant ? " tc-badge-" + variant : ""}">${esc(
			__(pack.status, null, "Pack")
		)}</span>
			</div>
			<dl class="tc-res-grid">
				<dt>${esc(__("Set ID"))}</dt><dd class="tc-mono">${esc(pack.set_id)}</dd>
				<dt>${esc(__("Pack"))}</dt><dd>${tcPackLabelHtml(pack)}</dd>
				<dt>${esc(__("Use-by date"))}</dt><dd><b>${esc(t6Date(pack.expiry))}</b></dd>
				<dt>${esc(__("Storage Location"))}</dt><dd class="tc-mono">${esc(pack.location || "-")}</dd>
			</dl>
			<div class="tc-gates" aria-label="${esc(__("Step gates"))}">${(pack.gates || [])
			.map((gate) => this.gateHtml(gate))
			.join("")}</div>
			${pack.restock ? this.restockHtml(pack.restock) : `<p class="tc-t6-hint">${esc(hint)}</p>`}
			${this.damaging ? this.damagedFormHtml() : this.packActionsHtml(stored)}
		</section>`;
	}

	// SCR-76: checklist nhập lại kho; mục giờ ở khoa và hạn dùng do hệ thống tính, không tick tay
	restockHtml(restock) {
		const mark = (ok) =>
			ok
				? `<span aria-hidden="true">&#10003; </span>${esc(
						__("Pass", null, "Step Gate Result")
				  )}`
				: `<span aria-hidden="true">&#10005; </span>${esc(
						__("Fail", null, "Step Gate Result")
				  )}`;
		const items = restock.checklist
			.map((item) => {
				const on = this.ticks.has(item.key);
				return `<button type="button" class="tc-t6-check${
					on ? " is-on" : ""
				}" data-action="tick"
					data-key="${esc(item.key)}" aria-pressed="${on ? "true" : "false"}">
					<span aria-hidden="true">${on ? "&#9745;" : "&#9744;"}</span> ${esc(item.label)}
				</button>`;
			})
			.join("");
		const hours =
			restock.hours_at_department === null || restock.hours_at_department === undefined
				? "-"
				: String(restock.hours_at_department).replace(".", ",");
		return `<div class="tc-t6-restock" aria-label="${esc(__("Return to sterile stock"))}">
			<h3>${esc(__("Returned by {0}", [restock.department_name || restock.department || "-"]))}</h3>
			<div class="tc-t6-checks">${items}</div>
			<dl class="tc-res-grid">
				<dt>${esc(__("At the department {0} h (max {1} h)", [hours, restock.max_hours]))}</dt>
				<dd>${mark(restock.hours_ok)}</dd>
				<dt>${esc(__("Within the use-by date"))}</dt><dd>${mark(!restock.expired)}</dd>
			</dl>
			<p class="tc-t6-hint">${esc(
				__("Tick every item that passes, then scan the shelf code (KE-).")
			)}</p>
		</div>`;
	}

	packActionsHtml(stored) {
		return `<div class="tc-actions">
			${
				this.pack && this.pack.restock
					? `<button type="button" class="tc-btn tc-btn-danger" data-action="restock-reject">${esc(
							__("Refuse return: void the Cycle ID")
					  )}</button>`
					: ""
			}
			${
				stored
					? `<button type="button" class="tc-btn tc-btn-danger" data-action="damaged">${esc(
							__("Report torn / wet pack")
					  )}</button>`
					: ""
			}
			<button type="button" class="tc-btn tc-btn-secondary" data-action="close-pack">${esc(
				__("Close")
			)}</button>
		</div>`;
	}

	damagedFormHtml() {
		return `<div class="tc-field">
			<label for="tc-t6-reason">${esc(__("What is wrong with the pack?"))} *</label>
			<textarea id="tc-t6-reason" rows="3" aria-describedby="tc-t6-reason-err"${
				this.reasonError ? ' class="is-error"' : ""
			}></textarea>
			<p class="tc-field-error" id="tc-t6-reason-err"${this.reasonError ? "" : " hidden"}>${esc(
			__("Required")
		)}</p>
		</div>
		<div class="tc-actions">
			<button type="button" class="tc-btn tc-btn-danger" data-action="damaged-submit">${esc(
				__("Confirm: pack is no longer valid")
			)}</button>
			<button type="button" class="tc-btn tc-btn-secondary" data-action="damaged-cancel">${esc(
				__("Cancel")
			)}</button>
		</div>`;
	}

	overviewHtml() {
		const data = this.overview;
		if (!data) {
			return `<p class="tc-empty">${esc(
				__("Scan the pack code (post-sterilization label).")
			)}</p>`;
		}
		const empty = !data.by_set_type.length;
		return `<p class="tc-empty">${esc(
			__("Scan the pack code (post-sterilization label).")
		)}</p>
			${this.receiptsHtml(data.receipts)}
			${this.pendingHtml(data.pending)}
			<section class="tc-t6-block">
				<h3>${esc(__("Sterile stock by set type"))}</h3>
				${
					empty
						? `<p class="tc-t6-hint">${esc(__("No packs in the sterile store."))}</p>`
						: this.tableHtml(
								[__("Set Type"), __("Packs"), __("Earliest use-by")],
								data.by_set_type.map((row) => [
									`${row.set_name || ""} <span class="tc-tag">${esc(
										row.set_type
									)}</span>`,
									String(row.count),
									t6Date(row.nearest_expiry),
								])
						  )
				}
			</section>
			<section class="tc-t6-block">
				<h3>${esc(__("Stock by location"))}</h3>
				${
					data.by_location.length
						? this.tableHtml(
								[__("Location"), __("Packs")],
								data.by_location.map((row) => [
									`<span class="tc-mono">${esc(row.location)}</span> ${esc(
										row.location_name || ""
									)}`,
									String(row.count),
								])
						  )
						: `<p class="tc-t6-hint">${esc(__("No pack in storage yet."))}</p>`
				}
			</section>
			<section class="tc-t6-block">
				<h3>${esc(__("Packs expiring within 7 days"))}</h3>
				${
					data.expiring.length
						? this.tableHtml(
								[__("Pack"), __("Use-by date"), __("Days left"), __("Location")],
								data.expiring.map((row) => [
									tcPackLabelHtml(row),
									t6Date(row.expiry),
									String(row.days_left),
									`<span class="tc-mono">${esc(row.location || "-")}</span>`,
								])
						  )
						: `<p class="tc-t6-hint">${esc(
								__("No packs expire in the next 7 days.")
						  )}</p>`
				}
			</section>
			<section class="tc-t6-block">
				<h3>${esc(__("Packs to return to the dirty zone"))}</h3>
				${
					data.return_list.length
						? this.tableHtml(
								[__("Pack"), __("Void Reason"), __("Location")],
								data.return_list.map((row) => [
									tcPackLabelHtml(row),
									esc(__(row.void_reason, null, "Pack")),
									`<span class="tc-mono">${esc(row.location || "-")}</span>`,
								])
						  )
						: `<p class="tc-t6-hint">${esc(__("No packs are waiting to return."))}</p>`
				}
			</section>`;
	}

	// nhãn gói vừa cất: dữ liệu tên, khoa lấy từ thẻ gói đang mở (A-88)
	packName(done) {
		const pack = this.pack && this.pack.cycle_id === done.cycle_id ? this.pack : {};
		return tcPackLabel({ ...pack, cycle_id: done.cycle_id });
	}

	// FEAT-107: phiếu nhập kho / nhập lại kho Nháp của trạm và người dùng, ghi sổ và in ngay trên T6
	receiptsHtml(receipts) {
		if (!receipts || !receipts.length) return "";
		const kinds = {
			Putaway: __("Sterile stock receipt"),
			Return: __("Sterile stock return note"),
		};
		return `<section class="tc-t6-block" aria-label="${esc(__("Open receipts"))}">
			<h3>${esc(__("Open receipts"))}</h3>
			${receipts
				.map(
					(row) => `<div class="tc-t6-receipt">
					<p><b>${esc(kinds[row.receipt_type] || row.receipt_type)}</b>
						<span class="tc-code">${esc(row.name)}</span> · ${esc(__("{0} packs", [row.pack_count]))}</p>
					<button type="button" class="tc-btn tc-btn-primary" data-action="receipt-submit"
						data-receipt="${esc(row.name)}">${esc(__("Book and print receipt"))}</button>
				</div>`
				)
				.join("")}
		</section>`;
	}

	// #1837 T6-03: gói đã giải phóng, chưa nhập kho
	pendingHtml(pending) {
		const items = (pending && pending.items) || [];
		const title = __("Packs waiting for storage ({0})", [(pending && pending.total) || 0]);
		return `<section class="tc-t6-block" aria-label="${esc(title)}">
			<h3>${esc(title)}</h3>
			${
				items.length
					? this.tableHtml(
							[__("Pack"), __("Department")],
							items.map((row) => [
								`<b class="tc-code">${esc(row.id)}</b> ${esc(row.name || "")}`,
								esc(row.department_name || ""),
							])
					  )
					: `<p class="tc-t6-hint">${esc(__("No pack is waiting for storage."))}</p>`
			}
		</section>`;
	}

	// ô bảng nhận HTML đã escape ở nơi gọi; tiêu đề cột là chuỗi thường
	tableHtml(headers, rows) {
		return `<table class="tc-t6-table">
			<thead><tr>${headers.map((h) => `<th scope="col">${esc(h)}</th>`).join("")}</tr></thead>
			<tbody>${rows
				.map((row) => `<tr>${row.map((cell) => `<td>${cell}</td>`).join("")}</tr>`)
				.join("")}</tbody>
		</table>`;
	}
}
