// RFID Read Point (SCR-88, FEAT-124, A-177): trạng thái kết nối, cấp lại khóa API (R10), giả lập đầu đọc khi bật.
frappe.ui.form.on("RFID Read Point", {
	refresh(frm) {
		if (frm.is_new()) return;
		frappe
			.xcall("tracecore.v1.linen_rfid.points")
			.then((data) => {
				const row = (data.points || []).find((point) => point.name === frm.doc.name);
				if (!row) return;
				frm.dashboard.clear_headline();
				frm.dashboard.set_headline_alert(
					row.connected
						? `<span class="indicator-pill green">${__("Connected")}</span>`
						: `<span class="indicator-pill red">${__("Disconnected")}</span> ${__(
								"No heartbeat in the last {0} minutes.",
								[data.timeout_min]
						  )}`
				);
			})
			.catch(() => {});
		if (!frappe.user.has_role("TC R10")) return;
		frm.add_custom_button(__("Reissue API key"), () => {
			frappe.confirm(__("Issue a new API key? The current key stops working at once."), () =>
				frappe
					.xcall("tracecore.v1.linen_rfid.reissue_key", { point: frm.doc.name })
					.then((keys) => {
						frappe.msgprint({
							title: __("Read point API key"),
							indicator: "orange",
							message: __(
								"API key: {0}; API secret: {1}. Copy them into the reader now: the secret is shown only once.",
								[
									`<code>${frappe.utils.escape_html(keys.api_key)}</code>`,
									`<code>${frappe.utils.escape_html(keys.api_secret)}</code>`,
								]
							),
						});
					})
			);
		});
		if (frappe.boot.tc_rfid_simulator)
			frm.add_custom_button(__("Simulate reads"), () => {
				const dialog = new frappe.ui.Dialog({
					title: __("Simulate reads"),
					fields: [
						{
							fieldname: "purpose",
							fieldtype: "Select",
							label: __("Purpose"),
							options: "Tag\nCollect\nStock In\nIssue\nInventory",
							default: frm.doc.default_purpose || "Collect",
						},
						{ fieldname: "count", fieldtype: "Int", label: __("Tags"), default: 10 },
						{
							fieldname: "department",
							fieldtype: "Link",
							label: __("Department"),
							options: "Department",
						},
						{
							fieldname: "linen_type",
							fieldtype: "Link",
							label: __("Linen Type"),
							options: "Linen Type",
						},
						{
							fieldname: "use_items",
							fieldtype: "Check",
							label: __("Read tagged items"),
						},
					],
					primary_action_label: __("Send"),
					primary_action(values) {
						frappe
							.xcall("tracecore.v1.linen_rfid.simulate", {
								point: frm.doc.name,
								...values,
							})
							.then((res) => {
								dialog.hide();
								if (res.ok === false) {
									frappe.msgprint({
										title: res.error.title,
										message: `${res.error.reason} ${res.error.action}`,
										indicator: "red",
									});
									return;
								}
								frappe.show_alert({
									message: __("Session {0}: {1} tags", [
										res.summary.session,
										res.summary.total,
									]),
									indicator: "green",
								});
							});
					},
				});
				dialog.show();
			});
	},
});
