/* global esc */
// Số chu trình còn lại của bộ khi quét ở T1/T5/T7/T8 (FEAT-105 T5, FR-M9-10.2, AC-105-3), dùng chung các màn trạm.
// `info` là `cycles_remaining` server trả (`par.check.remaining`): null → bộ chưa có cơ số, không hiện gì.
// Trạng thái luôn có chữ và ký hiệu, không chỉ bằng màu; chữ cỡ thường của trạm (≥ 16 px).
const TC_CYCLES_STATES = {
	ok: { badge: "g", icon: "&#10003;", label: "Within par" },
	warn: { badge: "o", icon: "!", label: "Near par" },
	blocked: { badge: "r", icon: "&#10005;", label: "Out of par" },
	override: { badge: "o", icon: "!", label: "Par override" },
};

function tcCyclesRemainingHtml(info) {
	if (!info) return "";
	const state = TC_CYCLES_STATES[info.state] ? info.state : "ok";
	const look = TC_CYCLES_STATES[state];
	let text;
	if (state === "override") {
		const override = info.override || {};
		text = __("{0} extra cycles left on override {1}", [info.remaining, override.name || ""]);
	} else {
		text = __("{0} of {1} cycles left", [info.remaining, info.max_cycles]);
	}
	const source =
		info.source === "instrument" && info.instrument
			? ` <span class="tc-cycles-source">${esc(
					__("limit of instrument {0}", [info.instrument])
			  )}</span>`
			: "";
	return `<p class="tc-cycles-left" data-state="${esc(state)}"><span class="tc-badge tc-badge-${
		look.badge
	}"><span aria-hidden="true">${look.icon}</span> ${esc(__(look.label))}</span> ${esc(
		text
	)}${source}</p>`;
}
