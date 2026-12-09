/* global tracecore */
// Form Khoa (Department, HRMS) — FEAT-103 (A-167 P4, FR-M9-34): cây Khoa → Buồng → Phòng.
// Ô khoa cha cho chọn thêm Khoa/Buồng (ERPNext chỉ cho nhóm); nút thêm đơn vị con; in nhãn QR mã KP-####.
// Server (`admin_reports.care_units`) kiểm vị trí trong cây, chặn vô hiệu và cấp mã; JS chỉ trình bày.

const TC_UNIT_PARENTS = ["Hospital Department", "Ward"];

frappe.ui.form.on("Department", {
	onload(frm) {
		frm.set_query("parent_department", () => ({
			filters: { disabled: 0, name: ["!=", frm.doc.name || ""] },
			or_filters: [
				["is_group", "=", 1],
				["tc_unit_type", "in", TC_UNIT_PARENTS],
			],
		}));
	},

	refresh(frm) {
		if (frm.is_new() || !frm.doc.parent_department) return;
		if (TC_UNIT_PARENTS.includes(frm.doc.tc_unit_type) && !frm.doc.disabled) {
			frm.add_custom_button(__("Add ward or room"), () => {
				frappe.new_doc("Department", {
					parent_department: frm.doc.name,
					company: frm.doc.company,
					tc_unit_type: frm.doc.tc_unit_type === "Ward" ? "Patient Room" : "Ward",
				});
			});
		}
		if (frm.doc.tc_unit_code && window.tracecore && tracecore.codes) {
			tracecore.codes.add_print_button(
				frm,
				"Care Unit",
				frm.doc.department_name,
				[__(frm.doc.tc_unit_type, null, "Care Unit"), frm.doc.parent_department]
					.filter(Boolean)
					.join(" - "),
				null,
				frm.doc.tc_unit_code
			);
		}
	},
});
