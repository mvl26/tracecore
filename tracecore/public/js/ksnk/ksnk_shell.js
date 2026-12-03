/* global tracecore */
// Màn quản lý KSNK toàn viện — Page tc-ksnk (FEAT-056; A-131 a–c, e; ux-foundations B1; design.md §4).
// Rail chia nhóm theo bản giao diện v1.12, router /app/tc-ksnk/<màn>, bộ lọc năm/kỳ/khoa dùng chung giữ trong URL,
// trạng thái màn: đang tải, rỗng, lỗi (có Thử lại), không có quyền, mất mạng. Màn từng SCR là file riêng nạp khi mở,
// tự đăng ký vào window.TcKsnkScreens[slug] = { render(el, ctx) }. Chữ hiển thị qua __(); mã định danh dùng font mono.

const TC_KSNK_NAV = "tracecore.v1.ksnk.nav";
// `tab`: tab trong màn (FEAT-058 SCR-48, A-131 a — tab giữ trong query string)
const TC_KSNK_FILTERS = ["period", "department", "year", "tab"];
// NAV-06: nhóm rail đang mở, nhớ trong localStorage của trình duyệt
const TC_KSNK_OPEN_GROUPS = "tc_ksnk_open_groups";

window.TcKsnkScreens = window.TcKsnkScreens || {};

const TcKsnk = {
	// FEAT-121 (A-173; FR-M9-48.4): trang này chỉ còn để xem; mỗi màn có lối sang khu làm việc trên trang home
	HOME: {
		"chi-so": ["program", "today"],
		"co-cau": ["program", "co-cau"],
		"ke-hoach": ["program", "ke-hoach"],
		"dao-tao": ["program", "dao-tao"],
		"mau-phieu": ["compliance", "mau-phieu"],
		"tuan-thu": ["compliance", "tuan-thu"],
		"hoa-chat": ["compliance", "hoa-chat"],
		"ca-nkbv": ["hai", "ca-nkbv"],
		nkvm: ["hai", "nkvm"],
		"bao-cao-nkbv": ["hai", "bao-cao-nkbv"],
		"vi-sinh": ["micro", "vi-sinh"],
		"cach-ly": ["micro", "cach-ly"],
		"o-dich": ["micro", "o-dich"],
		"phoi-nhiem": ["env", "phoi-nhiem"],
		"moi-truong": ["env", "moi-truong"],
		"nuoc-thai": ["env", "nuoc-thai"],
		attp: ["env", "attp"],
	},

	homeLink(slug) {
		const place = TcKsnk.HOME[slug];
		if (!place) return "/app/tracecore/home";
		const [area, item] = place;
		return `/app/tracecore/home?ksnk=${area}${
			item && item !== "today" ? `&item=${item}` : ""
		}`;
	},

	viewOnlyHtml(slug) {
		const esc = TcKsnk.esc;
		return `<div class="tc-ksnk-viewonly" role="note"><span>${esc(
			__(
				"This page is for viewing only. Work is done in the infection control areas on the home page."
			)
		)}</span><a class="btn btn-primary btn-sm" href="${esc(TcKsnk.homeLink(slug))}">${esc(
			__("Work on the home page")
		)} →</a></div>`;
	},

	// lệnh ghi gửi từ trang chỉ xem bị chặn tại máy, không lên máy chủ
	blockWrites() {
		if (TcKsnk.writesBlocked || typeof tracecore === "undefined") return;
		TcKsnk.writesBlocked = true;
		const onPage = () => (frappe.get_route() || [])[0] === "tc-ksnk";
		const blocked = () => ({
			title: __("View only"),
			reason: __("This page is for viewing only."),
			action: __("Open the work area on the home page to make changes."),
		});
		const deskCall = tracecore.desk_call;
		if (deskCall)
			tracecore.desk_call = function (opts) {
				if (!onPage()) return deskCall.apply(this, arguments);
				if (opts && opts.on_block) opts.on_block(blocked());
				else frappe.show_alert({ message: blocked().reason, indicator: "orange" });
			};
		const send = tracecore.codes && tracecore.codes.send;
		if (send)
			tracecore.codes.send = function (method, request, args) {
				if (!onPage() || !request) return send.apply(this, arguments);
				return Promise.resolve({ ok: false, error: blocked() });
			};
	},

	esc(value) {
		return String(value === null || value === undefined ? "" : value).replace(
			/[&<>"']/g,
			(char) =>
				({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char])
		);
	},

	// Hàng thao tác dùng chung cho khối hiển thị một bản ghi/chứng từ (A-131): luôn đủ thao tác hợp lệ theo
	// trạng thái và quyền, không bao giờ chỉ còn chữ. Quyền thật vẫn kiểm ở RPC/DocPerm; cờ chỉ quyết định hiện nút.
	// opts: doctype, name, docstatus (0/1/2, bỏ trống nếu không ghi sổ), can_write, can_create, create_label,
	// create_query, print_format, can_print (mặc định true), extra (mảng HTML bổ sung đặt trước nút In).
	recordActions(opts, wrap) {
		const esc = TcKsnk.esc;
		const slug = String(opts.doctype || "")
			.toLowerCase()
			.replace(/ /g, "-");
		const link = (cls, href, label, attrs) =>
			`<a class="btn ${cls}" href="${esc(href)}"${attrs || ""}>${esc(label)}</a>`;
		const out = [];
		if (opts.name) {
			const ds = opts.docstatus;
			let label = opts.can_write ? __("Open form") : __("View form");
			if (opts.can_write && ds === 1) label = __("Open form to cancel or amend");
			else if (opts.can_write && ds === 2) label = __("Open form to amend");
			out.push(
				link("btn-default btn-sm", `/app/${slug}/${encodeURIComponent(opts.name)}`, label)
			);
		}
		if (opts.can_create) {
			const query = opts.create_query ? `?${opts.create_query}` : "";
			out.push(
				link(
					"btn-default btn-sm",
					`/app/${slug}/new${query}`,
					opts.create_label || __("Create new")
				)
			);
		}
		(opts.extra || []).forEach((html) => out.push(html));
		if (opts.name && opts.can_print !== false && opts.docstatus !== 2) {
			const format = opts.print_format
				? `&format=${encodeURIComponent(opts.print_format)}`
				: "";
			out.push(
				link(
					"btn-default btn-sm",
					`/printview?doctype=${encodeURIComponent(
						opts.doctype
					)}&name=${encodeURIComponent(opts.name)}${format}`,
					__("Print"),
					' target="_blank"'
				)
			);
		}
		const html = out.join(" ");
		return wrap === false ? html : `<div class="tc-ksnk-actions">${html}</div>`;
	},

	parseRoute(route, search) {
		const params = new URLSearchParams(search || "");
		const filters = {};
		TC_KSNK_FILTERS.forEach((key) => {
			filters[key] = params.get(key) || "";
		});
		return { slug: (route && route[1]) || "", filters };
	},

	query(filters) {
		const params = new URLSearchParams();
		TC_KSNK_FILTERS.forEach((key) => {
			if (filters[key]) params.set(key, filters[key]);
		});
		return params.toString();
	},

	pick(nav, slug) {
		for (const group of (nav && nav.groups) || []) {
			for (const item of group.items) {
				if (item.slug === slug) return item;
			}
		}
		return null;
	},

	// nhóm chứa màn đang xem (NAV-06); không có thì chuỗi rỗng
	groupOf(nav, slug) {
		const group = ((nav && nav.groups) || []).find((g) =>
			g.items.some((item) => item.slug === slug)
		);
		return group ? group.key : "";
	},

	// NAV-06: mỗi nhóm mở/đóng độc lập; bấm nhóm đang mở thì đóng nhóm đó, bấm nhóm đang đóng thì mở thêm
	toggleGroup(open, clicked) {
		const list = open || [];
		return list.includes(clicked) ? list.filter((key) => key !== clicked) : [...list, clicked];
	},

	// nhóm đang mở = lựa chọn đã có của người dùng + nhóm chứa màn đang xem (không tự đóng nhóm nào)
	openGroupsFor(stored, nav, active) {
		const list = Array.isArray(stored) ? [...stored] : [];
		const group = TcKsnk.groupOf(nav, active);
		if (group && !list.includes(group)) list.push(group);
		return list;
	},

	// nhớ nhóm đang mở trong trình duyệt (chỉ tiện ích): không đọc/ghi được thì về mặc định
	loadOpenGroups(storage) {
		try {
			const list = JSON.parse(storage.getItem(TC_KSNK_OPEN_GROUPS));
			return Array.isArray(list) ? list.filter((key) => typeof key === "string") : null;
		} catch (error) {
			return null;
		}
	},

	saveOpenGroups(storage, list) {
		try {
			storage.setItem(TC_KSNK_OPEN_GROUPS, JSON.stringify(list));
		} catch (error) {
			/* chế độ riêng tư / chặn lưu trữ: chỉ mất phần nhớ nhóm */
		}
	},

	// Một nhóm của rail: tiêu đề là nút (ký hiệu ▸/▾ + aria-expanded), nhóm thu gọn hiện tổng việc chờ
	groupHtml(key, label, itemsHtml, open, pending) {
		const esc = TcKsnk.esc;
		const id = `tc-ksnk-group-${esc(key)}`;
		const count =
			!open && pending
				? `<span class="tc-ksnk-count tc-ksnk-group-count" title="${esc(
						__("Total pending: {0}", [pending], "IC Rail")
				  )}">${esc(pending)}</span>`
				: "";
		return (
			`<div class="tc-ksnk-group${open ? "" : " is-collapsed"}">` +
			`<button type="button" class="tc-ksnk-group-label tc-ksnk-group-toggle" data-group="${esc(
				key
			)}" aria-expanded="${open ? "true" : "false"}" aria-controls="${id}">` +
			`<span class="tc-ksnk-group-mark" aria-hidden="true">${open ? "▾" : "▸"}</span>` +
			`<span class="tc-ksnk-group-name">${esc(label)}</span>${count}</button>` +
			`<div class="tc-ksnk-group-items" id="${id}"${
				open ? "" : " hidden"
			}>${itemsHtml}</div></div>`
		);
	},

	// `open`: mảng key nhóm đang mở; bỏ trống (undefined) thì chỉ mở nhóm chứa màn đang xem
	railHtml(nav, active, open) {
		const esc = TcKsnk.esc;
		const opened = open === undefined ? [TcKsnk.groupOf(nav, active)] : open;
		// NAV-06: tạm ẩn nhóm "Bề mặt khác" theo yêu cầu người dùng (12/11/2026). Bật lại: nối
		//   + TcKsnk.otherSurfacesHtml(nav, opened)
		// vào sau .join("") ở cuối biểu thức return dưới đây.
		return ((nav && nav.groups) || [])
			.filter((group) => group.items.length)
			.map((group) => {
				const items = group.items
					.map((item) => {
						const on = item.slug === active;
						const badge = item.badge
							? `<span class="tc-ksnk-count" title="${esc(
									__("{0} pending", [item.badge])
							  )}">${esc(item.badge)}</span>`
							: "";
						return (
							`<a href="/app/tc-ksnk/${esc(item.slug)}" class="tc-ksnk-nav-item${
								on ? " is-active" : ""
							}"` +
							` data-slug="${esc(item.slug)}"${on ? ' aria-current="page"' : ""}>` +
							`<span>${esc(item.label)}</span>${badge}</a>`
						);
					})
					.join("");
				const pending = group.items.reduce(
					(sum, item) => sum + (Number(item.badge) || 0),
					0
				);
				return TcKsnk.groupHtml(
					group.key,
					group.label,
					items,
					opened.includes(group.key),
					pending
				);
			})
			.join("");
	},

	// Nhóm "Bề mặt khác" (ảnh SCR-66): lối sang Cổng khoa (DEPT) và PDA; ẩn với vai trò chỉ đọc. Quyền thật ở từng trang.
	otherSurfacesHtml(nav, opened) {
		const esc = TcKsnk.esc;
		if (!nav || nav.read_only || !(nav.groups || []).length) return "";
		const link = (href, label) =>
			`<a href="${esc(href)}" class="tc-ksnk-nav-item"><span>${esc(label)}</span></a>`;
		return TcKsnk.groupHtml(
			"other",
			__("Other surfaces", null, "IC Rail"),
			link("/ksnk-khoa/chi-so", __("Department portal (DEPT)", null, "IC Rail")) +
				link("/app/station", __("Supervision PDA", null, "IC Rail")),
			(opened || []).includes("other"),
			0
		);
	},

	stateHtml(kind, message) {
		const esc = TcKsnk.esc;
		if (kind === "loading") {
			return (
				`<div class="tc-ksnk-state is-loading" aria-busy="true">` +
				`<span class="tc-ksnk-skeleton"></span><span class="tc-ksnk-skeleton"></span>` +
				`<span class="tc-ksnk-skeleton"></span><span>${esc(__("Loading…"))}</span></div>`
			);
		}
		if (kind === "empty") {
			return `<div class="tc-ksnk-state is-empty">${esc(message || __("No data."))}</div>`;
		}
		if (kind === "forbidden") {
			return (
				`<div class="tc-ksnk-alert is-error" role="alert"><b>${esc(
					__("You are not allowed to open this screen.")
				)}</b> ` +
				`${esc(
					__("Ask the administrator (R10) to grant the infection control role you need.")
				)}</div>`
			);
		}
		if (kind === "offline") {
			return (
				`<div class="tc-ksnk-alert is-info" role="status">` +
				`${esc(
					__("You are offline. Connect to the network to see infection control data.")
				)}</div>`
			);
		}
		if (kind === "dept") {
			return (
				`<div class="tc-ksnk-alert is-info" role="status">` +
				`${esc(
					__(
						"Infection control network members work on the department portal, not on this screen."
					)
				)}` +
				// FEAT-065 (FR-M9-26): R12 mở Cổng khoa — chỉ số khoa cạnh toàn viện + việc cần làm
				` <a class="btn btn-default btn-sm" href="/ksnk-khoa/chi-so">${esc(
					__("Open the department portal")
				)}</a></div>`
			);
		}
		return (
			`<div class="tc-ksnk-alert is-error" role="alert"><b>${esc(
				__("Cannot load this screen.")
			)}</b> ` +
			`${esc(
				message || ""
			)} <button type="button" class="btn btn-default btn-sm" data-action="retry">` +
			`${esc(__("Retry"))}</button></div>`
		);
	},

	mount(wrapper) {
		const esc = TcKsnk.esc;
		TcKsnk.blockWrites();
		const page = frappe.ui.make_app_page({
			parent: wrapper,
			title: __("Hospital Infection Control"),
			single_column: true,
		});
		const root = $(
			`<div class="tc-ksnk" data-surface="WEB">` +
				`<div class="tc-ksnk-zonebar" aria-hidden="true"></div>` +
				`<div class="tc-ksnk-body">` +
				`<nav class="tc-ksnk-rail" aria-label="${esc(__("Infection control"))}"></nav>` +
				`<main class="tc-ksnk-main">` +
				`<div class="tc-ksnk-crumb"></div>` +
				`<div class="tc-ksnk-head"><h2 class="tc-ksnk-title"></h2><span class="tc-ksnk-tag"></span></div>` +
				`<div class="tc-ksnk-content"></div>` +
				`</main></div></div>`
		).appendTo(page.main);
		const rail = root.find(".tc-ksnk-rail");
		const content = root.find(".tc-ksnk-content");
		// openGroups: nhóm rail đang mở (NAV-06), railSlug: màn lúc vẽ rail; đổi màn thì mở thêm nhóm của màn đó
		const state = {
			nav: null,
			filters: {},
			request: 0,
			loading: null,
			openGroups: null,
			railSlug: null,
		};

		rail.on("click", ".tc-ksnk-nav-item", (event) => {
			event.preventDefault();
			frappe.set_route("tc-ksnk", $(event.currentTarget).attr("data-slug"));
		});
		const storage = () => {
			try {
				return window.localStorage;
			} catch (error) {
				return null;
			}
		};
		rail.on("click", ".tc-ksnk-group-toggle", (event) => {
			const key = $(event.currentTarget).attr("data-group");
			state.openGroups = TcKsnk.toggleGroup(state.openGroups, key);
			TcKsnk.saveOpenGroups(storage(), state.openGroups);
			rail.html(TcKsnk.railHtml(state.nav, state.railSlug, state.openGroups));
			// vẽ lại rail làm mất focus: trả focus về nút vừa bấm để dùng bàn phím tiếp được
			rail.find(`.tc-ksnk-group-toggle[data-group="${CSS.escape(key)}"]`).trigger("focus");
		});
		content.on("click", '[data-action="retry"]', () => {
			if (!state.nav) state.loading = null;
			show();
		});
		window.addEventListener("online", () => show());
		window.addEventListener("offline", () => show());
		frappe.router.on("change", () => {
			if (frappe.get_route()[0] === "tc-ksnk") show();
		});

		function loadNav() {
			if (!state.loading) {
				state.loading = tracecore.desk_get(TC_KSNK_NAV).then((nav) => {
					state.nav = nav;
					return nav;
				});
			}
			return state.loading;
		}

		function header(item) {
			root.find(".tc-ksnk-crumb").text(item ? `${__("Hospital IC")} › ${item.label}` : "");
			root.find(".tc-ksnk-title").text(item ? item.label : __("Hospital Infection Control"));
			root.find(".tc-ksnk-tag").text(item ? `${item.scr} · ${item.uc}` : "");
		}

		function writeUrl(slug) {
			const query = TcKsnk.query(state.filters);
			window.history.replaceState(
				null,
				"",
				`/app/tc-ksnk/${slug}${query ? `?${query}` : ""}`
			);
		}

		function show() {
			const route = TcKsnk.parseRoute(frappe.get_route(), window.location.search);
			TC_KSNK_FILTERS.forEach((key) => {
				if (route.filters[key]) state.filters[key] = route.filters[key];
			});
			if (!navigator.onLine) {
				content.html(TcKsnk.stateHtml("offline"));
				return;
			}
			if (!state.nav) {
				header(null);
				content.html(TcKsnk.stateHtml("loading"));
				loadNav().then(show, (error) => {
					state.loading = null;
					content.html(TcKsnk.stateHtml("error", (error && error.message) || ""));
				});
				return;
			}
			if (state.nav.dept_only) {
				rail.html("");
				header(null);
				content.html(TcKsnk.stateHtml("dept"));
				return;
			}
			const slug = route.slug || state.nav.home;
			const item = TcKsnk.pick(state.nav, slug);
			if (slug !== state.railSlug) {
				const stored = state.openGroups || TcKsnk.loadOpenGroups(storage());
				state.openGroups = TcKsnk.openGroupsFor(stored, state.nav, slug);
				TcKsnk.saveOpenGroups(storage(), state.openGroups);
				state.railSlug = slug;
			}
			rail.html(TcKsnk.railHtml(state.nav, slug, state.openGroups));
			header(item);
			if (!item) {
				content.html(TcKsnk.stateHtml("forbidden"));
				return;
			}
			writeUrl(slug);
			const token = ++state.request;
			content.html(TcKsnk.stateHtml("loading"));
			frappe.require(item.script, () => {
				if (token !== state.request) return;
				const screen = window.TcKsnkScreens[item.slug];
				if (!screen) {
					content.html(TcKsnk.stateHtml("error", __("The screen script did not load.")));
					return;
				}
				content.html(
					`${TcKsnk.viewOnlyHtml(item.slug)}<div class="tc-ksnk-screen-body"></div>`
				);
				screen.render(content.find(".tc-ksnk-screen-body").get(0), {
					item,
					filters: state.filters,
					departments: state.nav.departments || [],
					readOnly: true,
					esc,
					get: (method, args) => tracecore.desk_get(method, args),
					state: (kind, message) => TcKsnk.stateHtml(kind, message),
					isCurrent: () => token === state.request,
					setFilters(updates) {
						Object.assign(state.filters, updates);
						writeUrl(item.slug);
					},
				});
			});
		}

		return { show };
	},
};

window.TcKsnk = TcKsnk;
