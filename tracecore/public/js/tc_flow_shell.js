/* global TcStationUrl */
// Page tc-flow (A-158): phần thuần của khung giao diện người dùng cho luồng xử lý dụng cụ.
// Khung chỉ điều hướng và hiển thị; mọi thao tác của trạm chạy bằng mã của Page station (lớp TraceCoreStation và các màn
// T1–T8), nạp trong phạm vi riêng nên không khai báo lại biến toàn cục của Page station. Test: tracecore/tests/js_harness.py.

// chức năng trạm thuộc luồng xử lý dụng cụ (kỹ thuật viên) và chức năng của khoa sử dụng
const TC_FLOW_KTV_FUNCTIONS = [
	"RECEIVE",
	"MANUAL_WASH",
	"WASH_LOAD",
	"WASH_UNLOAD",
	"ASSEMBLE",
	"PACK",
	"STERI_LOAD",
	"STERI_UNLOAD",
	"PUTAWAY",
	"ISSUE",
];
const TC_FLOW_DEPT_FUNCTION = "USE";
const TC_FLOW_LINEN_FUNCTION = "LINEN"; // trạm đồ vải (khu Giặt là – Đồ vải, FEAT-114)
const TC_FLOW_WASTE_FUNCTION = "WASTE"; // trạm chất thải (khu Chất thải y tế, FEAT-115)

const TcFlow = {
	// cổng khoa mang thêm ?department=<khoa>; trạm (nếu đang mở) ở ?station=<mã>
	// địa chỉ của giao diện mới: đường dẫn con "home" của trang chủ /app/tracecore (người dùng chọn 13/11/2026);
	// Page tc-flow vẫn là nơi chứa giao diện, /app/tc-flow cũ chuyển về đây
	BASE: "/app/tracecore/home",
	OLD_ROUTE: "tc-flow",

	// khu Giặt là – Đồ vải (FEAT-114, A-171): ba bước theo UC-16/17/18, mỗi bước là một màn của LinenStation
	// (mode = chế độ "linen-mode" của trạm); bên giao, bên nhận, chứng từ là chữ tiếng Anh, dịch lúc hiển thị
	LINEN_STEPS: [
		{
			key: "collect",
			label: "Collect dirty linen",
			giver: ["Ward aide or nurse", "brings dirty linen to the laundry"],
			taker: ["Linen staff (R07)", "counts, weighs, separates contaminated linen"],
			doc: "Linen collection and printed receipt",
		},
		{
			key: "laundry",
			label: "Laundry batch",
			giver: ["Laundry room", "dirty linen, contaminated and clean kept apart"],
			taker: [
				"Washer and dryer, or outsourced laundry",
				"washes, dries, checks clean and dry",
			],
			doc: "Laundry batch (Running, then Passed or Failed)",
		},
		{
			key: "issue",
			label: "Issue linen",
			giver: ["Linen staff (R07)", "hands clean linen to the department"],
			taker: ["Department receiver", "scans the card or signs on screen"],
			doc: "Linen issue and printed receipt",
		},
	],
	// mục RFID (A-177), ngoài stepper: quản lý từng chiếc đồ vải gắn thẻ UHF
	LINEN_RFID: [
		{
			key: "rfid-tag",
			label: "Tag linen (RFID)",
			giver: ["New linen", "a UHF tag sewn on each piece"],
			taker: ["Linen staff (R07)", "reads the tags, confirms the session"],
			doc: "Linen items in clean stock",
		},
		{
			key: "rfid-collect",
			label: "Collect by RFID",
			giver: ["Ward aide or nurse", "brings the bag of dirty linen"],
			taker: ["Linen staff (R07)", "reads the bag, weighs it, confirms"],
			doc: "Linen collection (RFID lines)",
		},
		{
			key: "rfid-stockin",
			label: "Stock in clean linen (RFID)",
			giver: ["Laundry room", "washed and dried linen"],
			taker: ["Clean linen store", "reads the linen onto the shelf"],
			doc: "Pieces back in clean stock, one wash counted",
		},
		{
			key: "rfid-issue",
			label: "Issue by RFID",
			giver: ["Linen staff (R07)", "reads the clean linen for the department"],
			taker: ["Department receiver", "scans the employee card"],
			doc: "Linen issue (RFID lines)",
		},
		{
			key: "rfid-inventory",
			label: "Department cupboard inventory (RFID)",
			giver: ["Department cupboard", "the linen kept at the department"],
			taker: ["Linen staff (R07) or R02", "reads the cupboard, chooses what to change"],
			doc: "Matched, missing and wrong-department pieces",
		},
	],
	// mục Theo dõi của RFID (A-177, FEAT-127): tra cứu món, thay thẻ, ghi hủy (SCR-85); hao hụt theo khoa (SCR-89)
	LINEN_RFID_SIDE: [
		{
			key: "rfid-trace",
			label: "Look up a linen piece (RFID)",
			giver: ["A linen piece with a tag", "read the tag or type its code"],
			taker: ["Linen staff (R07)", "sees the history, replaces the tag or retires it"],
			doc: "Piece history; disposal recorded for a retired piece",
		},
		{
			key: "rfid-loss",
			label: "RFID linen loss",
			giver: ["Pieces by department", "in use, suspected missing, retired"],
			taker: ["Linen staff and KSNK", "follow the loss rate"],
			doc: "Loss table (Excel from the report)",
		},
	],
	// mục Theo dõi, ngoài stepper: chỉ đọc
	LINEN_SIDE: {
		key: "reconcile",
		label: "Collected – returned – disposed",
		giver: ["Linen collections", "by department and month"],
		taker: ["Linen issues and disposals", "variance above 5 % is flagged"],
		doc: "Variance table (Excel from the report)",
	},

	// khu Chất thải y tế (FEAT-115, A-172): ba bước theo UC-34/35/36, mỗi bước là một màn của WasteStation
	// (mode = chế độ "waste-mode" của trạm); biên nhận với khoa nằm ngay dưới kết quả thu gom của bước 1
	WASTE_STEPS: [
		{
			key: "collect",
			label: "Collect at the department",
			giver: [
				"Department staff (R08)",
				"scans the employee card; the department comes from the card",
			],
			taker: [
				"Waste staff (R07)",
				"records type, bags and weight; the department scans again for the receipt",
			],
			doc: "Waste collection, bag codes and receipt",
		},
		{
			key: "store",
			label: "Temporary waste store",
			giver: ["Waste staff (R07)", "brings the bags to the waste store"],
			taker: [
				"Waste store",
				"location for the waste type; storage time counted from collection",
			],
			doc: "Bags stored with location and storage deadline",
		},
		{
			key: "handover",
			label: "Hand over to the treatment vendor",
			giver: ["Waste store (R07)", "hands bags over oldest first and weighs them"],
			taker: ["Licensed treatment vendor", "representative writes the name and signs"],
			doc: "Waste handover and treatment cost",
		},
	],
	// mục Theo dõi, ngoài stepper: chỉ đọc, xử lý trên Desk
	WASTE_SIDE: [
		{
			key: "held",
			label: "Bags on hold",
			giver: ["Misclassified bags", "held, with a non-conformance for the department"],
			taker: ["Supervisor (R02) on the Desk", "confirms the department sorted them again"],
			doc: "Bag back to collected, weight added to the collection",
		},
		{
			key: "documents",
			label: "Waiting for hazardous waste documents",
			giver: ["Waste treatment vendor", "sends the hazardous waste document later"],
			taker: [
				"Waste staff or accountant on the Desk",
				"enters the number and attaches the scan",
			],
			doc: "Handover no longer waiting for documents",
		},
	],

	wasteStep(key) {
		return (
			[...TcFlow.WASTE_STEPS, ...TcFlow.WASTE_SIDE].find((step) => step.key === key) ||
			TcFlow.WASTE_STEPS[0]
		);
	},

	// stepper ba bước: bước trước bước đang mở là done; đang ở mục Theo dõi thì không bước nào current
	wasteSteps(current) {
		const at = TcFlow.WASTE_STEPS.findIndex((step) => step.key === current);
		return TcFlow.WASTE_STEPS.map((step, index) => ({
			key: step.key,
			label: step.label,
			state: at < 0 ? "todo" : index < at ? "done" : index === at ? "current" : "todo",
		}));
	},

	linenStep(key) {
		if (key === TcFlow.LINEN_SIDE.key) return TcFlow.LINEN_SIDE;
		const rfid = [...TcFlow.LINEN_RFID, ...TcFlow.LINEN_RFID_SIDE].find(
			(step) => step.key === key
		);
		if (rfid) return rfid;
		return TcFlow.LINEN_STEPS.find((step) => step.key === key) || TcFlow.LINEN_STEPS[0];
	},

	// stepper ba bước: bước trước bước đang mở là done; đang ở Đối chiếu thì không bước nào current
	linenSteps(current) {
		const at = TcFlow.LINEN_STEPS.findIndex((step) => step.key === current);
		return TcFlow.LINEN_STEPS.map((step, index) => ({
			key: step.key,
			label: step.label,
			state: at < 0 ? "todo" : index < at ? "done" : index === at ? "current" : "todo",
		}));
	},

	// khu Trưởng khoa KSNK (FEAT-102, A-162): 7 mục theo prototype #17, địa chỉ ?lead=<mục>
	LEAD_PANES: ["overview", "overrides", "recalls", "costs", "equipment", "staff", "log"],

	path(station, department, manage, lead) {
		const query = [];
		if (lead) return `${TcFlow.BASE}?lead=${encodeURIComponent(lead)}`;
		if (manage) return `${TcFlow.BASE}?manage=${encodeURIComponent(manage)}`;
		if (department) query.push(`department=${encodeURIComponent(department)}`);
		if (station) query.push(`station=${encodeURIComponent(station)}`);
		return query.length ? `${TcFlow.BASE}?${query.join("&")}` : TcFlow.BASE;
	},

	stationParam(search) {
		return new URLSearchParams(search || "").get("station") || null;
	},

	manageParam(search) {
		return new URLSearchParams(search || "").get("manage") || null;
	},

	// mục của khu Trưởng khoa trong địa chỉ; tên lạ thì về Tổng quan hôm nay, không có ?lead thì null
	leadParam(search) {
		const params = new URLSearchParams(search || "");
		if (!params.has("lead")) return null;
		const pane = params.get("lead");
		return TcFlow.LEAD_PANES.includes(pane) ? pane : TcFlow.LEAD_PANES[0];
	},

	// tông badge của khu Trưởng khoa: trạng thái luôn kèm chữ, tông chỉ để phân nhóm
	leadTone(state) {
		if (["within", "ok", "Ready", "Pass", "Released", "Confirmed"].includes(state))
			return "pass";
		if (
			[
				"blocked",
				"expired",
				"Locked",
				"Fail",
				"Failed",
				"High",
				"below",
				"above",
				"none",
			].includes(state)
		)
			return "fail";
		if (["warn", "expiring", "Repair", "Quarantine", "Medium", "Pending"].includes(state))
			return "warn";
		return "info";
	},

	// VND không lẻ, dấu chấm ngăn nghìn: 184500 → "184.500 ₫"
	vnd(value) {
		const amount = Math.round(Number(value) || 0);
		const digits = String(Math.abs(amount)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
		return `${amount < 0 ? "−" : ""}${digits} ₫`;
	},

	// phần trăm một chữ số thập phân, dấu phẩy thập phân, có dấu: -4.2 → "−4,2%"; null → "—"
	signedPct(value) {
		if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
		const number = Number(value);
		const sign = number > 0 ? "+" : number < 0 ? "−" : "";
		return `${sign}${Math.abs(number).toFixed(1).replace(".", ",")}%`;
	},

	// tháng liền kề của "YYYY-MM"
	monthShift(month, delta) {
		const [year, index] = String(month).split("-").map(Number);
		const at = new Date(Date.UTC(year, index - 1 + delta, 1));
		return `${at.getUTCFullYear()}-${String(at.getUTCMonth() + 1).padStart(2, "0")}`;
	},

	// "T1, T2" của năng lực trạm; trạm chưa có số thì dùng tên
	stationCodes(stations) {
		return (stations || [])
			.map((row) =>
				row.station_no ? `T${row.station_no}` : row.station_name || row.station
			)
			.filter((text, index, all) => text && all.indexOf(text) === index)
			.join(", ");
	},

	departmentParam(search) {
		return new URLSearchParams(search || "").get("department") || null;
	},

	mode(station) {
		const functions = (station && station.functions) || [];
		if (functions.includes(TC_FLOW_DEPT_FUNCTION)) return "dept";
		if (functions.includes(TC_FLOW_WASTE_FUNCTION)) return "waste";
		return functions.includes(TC_FLOW_LINEN_FUNCTION) ? "linen" : "ktv";
	},

	sorted(stations) {
		const number = (station) => parseInt(station.station_no, 10) || 0;
		return stations.slice().sort((a, b) => {
			if (!number(a) !== !number(b)) return number(a) ? -1 : 1;
			return number(a) - number(b) || String(a.name).localeCompare(String(b.name));
		});
	},

	ktvStations(stations) {
		return TcFlow.sorted(
			(stations || []).filter(
				(station) =>
					station.implemented !== false &&
					TcFlow.mode(station) === "ktv" &&
					(station.functions || []).some((name) => TC_FLOW_KTV_FUNCTIONS.includes(name))
			)
		);
	},

	// trạm đồ vải của tài khoản: thẻ Giặt là – Đồ vải chỉ hiện khi có ít nhất một trạm (FR-M9-46.1)
	linenStations(stations) {
		return TcFlow.sorted(
			(stations || []).filter(
				(station) => station.implemented !== false && TcFlow.mode(station) === "linen"
			)
		);
	},

	// trạm chất thải của tài khoản: thẻ Chất thải y tế chỉ hiện khi có ít nhất một trạm (FR-M9-47.1)
	wasteStations(stations) {
		return TcFlow.sorted(
			(stations || []).filter(
				(station) => station.implemented !== false && TcFlow.mode(station) === "waste"
			)
		);
	},

	deptStations(stations) {
		return TcFlow.sorted(
			(stations || []).filter(
				(station) => station.implemented !== false && TcFlow.mode(station) === "dept"
			)
		);
	},

	// mọi trạm của luồng dụng cụ T1–T8 theo số trạm: rail của kỹ thuật viên và stepper dùng chung
	flowStations(stations) {
		return TcFlow.sorted([...TcFlow.ktvStations(stations), ...TcFlow.deptStations(stations)]);
	},

	// "T1 Tiếp nhận": tên trạm đã có số thì không lặp số (cùng quy tắc hàng nút trạm của Page station)
	stationLabel(station) {
		const full = __(station.label || station.name || "");
		const number = parseInt(station.station_no, 10) || 0;
		return !number || full.startsWith(`T${number}`) ? full : `T${number} ${full}`;
	},

	// thứ tự bước T1–T8: mỗi số trạm một ô; state done / current / todo theo trạm đang mở
	stepper(stations, currentName) {
		const flow = TcFlow.flowStations(stations);
		const current = flow.find((station) => station.name === currentName);
		const at = current ? parseInt(current.station_no, 10) || 0 : 0;
		const steps = [];
		for (const station of flow) {
			const number = parseInt(station.station_no, 10) || 0;
			if (!number || steps.some((step) => step.no === number)) continue;
			const shown = current && number === at ? current : station;
			steps.push({
				no: number,
				label: TcFlow.stationLabel(shown),
				state: !at ? "todo" : number < at ? "done" : number === at ? "current" : "todo",
			});
		}
		return steps;
	},

	// 4 số liệu của màn Bộ tại khoa và cơ số; máy chủ đếm (counts), thiếu thì đếm từ danh sách
	stockCounts(overview) {
		const held = (overview && overview.at_department) || [];
		const waiting = (overview && overview.waiting_return) || [];
		const counts = (overview && overview.counts) || {};
		const number = (value, fallback) => (Number.isFinite(value) ? value : fallback);
		const par = overview && overview.par;
		return {
			held: number(counts.held, held.length),
			reprocessing: number(counts.reprocessing, 0),
			recall: number(counts.recall_pending, 0),
			waiting: number(counts.waiting_return, waiting.length),
			par: par ? [par.min, par.max] : null,
		};
	},

	// số chạy từ 0 tới giá trị thật khi mở màn Bộ tại khoa và cơ số (theo yêu cầu người dùng, A-158)
	COUNT_MS: 450,

	// giá trị hiện ở thời điểm progress (0..1): chậm dần về cuối, làm tròn, không vượt đích
	countAt(target, progress) {
		const to = Number.isFinite(target) && target > 0 ? Math.round(target) : 0;
		const at = Math.min(Math.max(Number(progress) || 0, 0), 1);
		return Math.round(to * (1 - Math.pow(1 - at, 2)));
	},

	// client_ts của RPC ghi: ISO 8601 giờ máy kèm offset (vd 2026-11-13T15:20:00+07:00)
	clientTs(date) {
		const at = date || new Date();
		const offset = -at.getTimezoneOffset();
		const pad = (value) => String(value).padStart(2, "0");
		const local = new Date(at.getTime() + offset * 60000).toISOString().slice(0, 19);
		const size = Math.abs(offset);
		return `${local}${offset < 0 ? "-" : "+"}${pad(Math.floor(size / 60))}:${pad(size % 60)}`;
	},

	// X-Idempotency-Key: UUID v4; `bytes` (16 số 0..255) chỉ truyền trong test
	uuid(bytes) {
		const source =
			bytes ||
			(typeof crypto !== "undefined" && crypto.getRandomValues
				? Array.from(crypto.getRandomValues(new Uint8Array(16)))
				: Array.from({ length: 16 }, () => Math.floor(Math.random() * 256)));
		const hex = source.map((value, index) => {
			let byte = value & 255;
			if (index === 6) byte = (byte & 15) | 64;
			if (index === 8) byte = (byte & 63) | 128;
			return byte.toString(16).padStart(2, "0");
		});
		return [
			hex.slice(0, 4).join(""),
			hex.slice(4, 6).join(""),
			hex.slice(6, 8).join(""),
			hex.slice(8, 10).join(""),
			hex.slice(10).join(""),
		].join("-");
	},

	// trạng thái yêu cầu lấy đồ bẩn → tông badge và có kèm số bộ đã nhận hay không
	returnTone(status) {
		if (status === "Received" || status === "Issued" || status === "Completed") return "pass";
		if (status === "Cancelled") return "neutral";
		return status === "Waiting" ? "warn" : "info";
	},

	// mã gói CY-… tra theo Cycle ID, còn lại tra theo Set ID
	traceArgs(raw) {
		const code = String(raw || "").trim();
		return /^CY-/i.test(code) ? { cycle_id: code.toUpperCase() } : { set_id: code };
	},

	traceRows(chain) {
		return ((chain && chain.events) || []).map((event) => ({
			at: event.at || null,
			step: event.step || "",
			detail: [
				event.label,
				event.ref_name,
				event.result && __(event.result, null, "Step Gate Result"),
			]
				.filter(Boolean)
				.join(" · "),
			who: [event.equipment, event.user_name || event.user].filter(Boolean).join(" / "),
		}));
	},

	// Lớp TraceCoreStation khi Page station đã nạp trong phiên Desk này (script Page chạy ở phạm vi toàn cục)
	globalStation() {
		// eslint-disable-next-line no-undef
		return typeof TraceCoreStation !== "undefined" ? TraceCoreStation : null;
	},

	// Lớp đọc cân của Page station (tc_weigh_line.js): toàn cục khi Page station đã nạp, hoặc lấy từ kit (FEAT-114)
	weighReader: null,

	weighLine() {
		// eslint-disable-next-line no-undef
		return typeof TcWeighLine !== "undefined" ? TcWeighLine : TcFlow.weighReader;
	},

	// Chạy script của Page station trong phạm vi riêng để lấy lớp TraceCoreStation. Script kết thúc bằng gán
	// frappe.pages["station"].on_page_*: cho nó một đối tượng tạm rồi trả frappe.pages về như cũ, để lần mở Page station
	// sau đó vẫn nạp như thường và không gặp lỗi khai báo trùng.
	kit(source) {
		const pages = frappe.pages;
		const had = Object.prototype.hasOwnProperty.call(pages, "station");
		const before = pages.station;
		pages.station = {};
		try {
			// eslint-disable-next-line no-new-func
			return new Function(
				`${source}\n;return { TraceCoreStation, TcWeighLine: typeof TcWeighLine === "undefined" ? null : TcWeighLine };`
			)();
		} finally {
			if (had) pages.station = before;
			else delete pages.station;
		}
	},

	// Lớp con của TraceCoreStation cho khung tc-flow: giữ địa chỉ ở /app/tracecore/home và báo trạng thái cho khung.
	// shell: { address(name), applied(host, station), replaced(host), stations(host, list), net(host), session(host), covered() }
	hostClass(Base, shell) {
		return class TcFlowStation extends Base {
			adoptStationAddress(station) {
				this.station = station.name;
				this.stationNo = station.station_no || null;
				TcStationUrl.remember(TcStationUrl.storage(), station.station_no, station.name);
				shell.address(station.name);
			}

			applyStation(station) {
				super.applyStation(station);
				shell.applied(this, station);
			}

			// đổi trạm không tải lại trang: bỏ instance cũ, dựng instance mới trên cùng wrapper, địa chỉ vẫn ở tc-flow
			openStation(station, label, notice) {
				if (notice) this.storeNotice(notice);
				this.session = null;
				this.restoreCandidate = null;
				shell.address(station);
				const next = new this.constructor(this.wrapper, this.dispose());
				frappe.tc_station = next;
				if (label) next.root.querySelector(".tc-station-name").textContent = label;
				shell.replaced(next);
				next.show();
				return next;
			}

			renderStationPills(stations) {
				super.renderStationPills(stations);
				shell.stations(this, stations);
			}

			renderNetStatus(queued) {
				super.renderNetStatus(queued);
				shell.net(this);
			}

			activateSession(session) {
				super.activateSession(session);
				shell.session(this);
			}

			clearSession(...args) {
				super.clearSession(...args);
				shell.session(this);
			}

			// khung đang phủ màn trạm (Gói tại khoa, Tra cứu gói): ô quét của trạm không giành focus
			focus(force) {
				if (shell.covered()) return;
				super.focus(force);
			}
		};
	},
};

window.TcFlow = TcFlow;
