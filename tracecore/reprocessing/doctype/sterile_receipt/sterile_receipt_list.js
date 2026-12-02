// Danh sách Phiếu nhập kho vô khuẩn (FEAT-107): R01/R10 bật/tắt Nhập lại kho và đặt số giờ tối đa ở khoa.
frappe.listview_settings["Sterile Receipt"] = {
	onload(listview) {
		if (!frappe.user.has_role(["TC R01", "TC R10", "System Manager"])) return;
		listview.page.add_inner_button(__("Return to sterile stock settings"), () => {
			frappe.call("tracecore.v1.putaway.restock_settings").then(({ message: settings }) => {
				const dialog = new frappe.ui.Dialog({
					title: __("Return to sterile stock settings"),
					fields: [
						{
							fieldname: "allow_restock",
							fieldtype: "Check",
							label: __("Allow return to sterile stock"),
							default: settings.allow_restock,
						},
						{
							fieldname: "restock_max_hours",
							fieldtype: "Int",
							label: __("Maximum hours at the department"),
							default: settings.restock_max_hours || 24,
							reqd: 1,
						},
					],
					primary_action_label: __("Save"),
					primary_action(values) {
						frappe
							.call("tracecore.v1.putaway.set_restock", {
								enabled: values.allow_restock ? 1 : 0,
								max_hours: values.restock_max_hours,
							})
							.then(() => {
								dialog.hide();
								frappe.show_alert({ message: __("Saved"), indicator: "green" });
							});
					},
				});
				dialog.show();
			});
		});
	},
};
