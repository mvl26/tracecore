// Form Bệnh nhân (FEAT-104, A-167 P7; FR-M9-37, FR-M9-37.1). Mã và họ tên luôn che; xem đầy đủ chỉ R01/R11 kèm lý do.
// Ô họ tên chỉ hiện khi bệnh viện bật "Lưu họ tên người bệnh" (server báo qua __onload, mặc định Tắt).

const TC_PATIENT_REVEAL_ROLES = ["TC R01", "TC R11"];

function tc_patient_reveal(frm, field, title) {
	frappe.prompt(
		[{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }],
		(values) => {
			frappe.call({
				method: "tracecore.v1.patient.reveal",
				args: { name: frm.doc.name, field, reason: values.reason },
				callback: (r) => {
					const value = (r.message && r.message.value) || __("Not entered");
					frappe.msgprint({
						title,
						message: frappe.utils.escape_html(value),
						indicator: "blue",
					});
				},
			});
		},
		title,
		__("View")
	);
}

frappe.ui.form.on("Patient", {
	refresh(frm) {
		const store = Boolean(frm.doc.__onload && frm.doc.__onload.store_patient_name);
		frm.toggle_display(["patient_name", "patient_name_masked"], store);
		if (frm.is_new()) return;
		const allowed = TC_PATIENT_REVEAL_ROLES.some((role) => frappe.user.has_role(role));
		if (!allowed) return;
		frm.add_custom_button(__("View full patient code"), () =>
			tc_patient_reveal(frm, "patient_code", __("Full patient code"))
		);
		if (store)
			frm.add_custom_button(__("View full patient name"), () =>
				tc_patient_reveal(frm, "patient_name", __("Full patient name"))
			);
	},
});
