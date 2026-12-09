// Danh sách Bệnh nhân (FEAT-104, A-167; FR-M9-37.1). R01/R10 bật/tắt cấu hình Lưu họ tên người bệnh ngay tại đây;
// server kiểm vai trò và ghi Audit Log.

const TC_PATIENT_STORE_NAME_ROLES = ["TC R01", "TC R10"];

frappe.listview_settings["Patient"] = {
	onload(listview) {
		if (!TC_PATIENT_STORE_NAME_ROLES.some((role) => frappe.user.has_role(role))) return;
		listview.page.add_inner_button(__("Patient name storage"), () => {
			frappe.db
				.get_single_value("TraceCore Settings", "store_patient_name")
				.then((current) => {
					frappe.prompt(
						[
							{
								fieldname: "enabled",
								fieldtype: "Check",
								label: __("Store patient names"),
								default: current ? 1 : 0,
								description: __(
									"Off by default. When on, names are stored encrypted and shown masked."
								),
							},
						],
						(values) => {
							frappe.call({
								method: "tracecore.v1.patient.set_store_name",
								args: { enabled: values.enabled },
								callback: (r) => {
									const on = r.message && r.message.enabled;
									frappe.show_alert({
										message: on
											? __("Patient names will be stored.")
											: __("Patient names will not be stored."),
										indicator: "green",
									});
								},
							});
						},
						__("Patient name storage"),
						__("Save")
					);
				});
		});
	},
};
