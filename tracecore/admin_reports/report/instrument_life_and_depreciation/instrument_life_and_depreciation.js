/* global tracecore */
// Khấu hao và tuổi thọ (FEAT-108, FR-M9-40): lọc theo % chu trình còn lại và theo dụng cụ.
frappe.query_reports["Instrument Life and Depreciation"] = {
	filters: [
		{
			fieldname: "department",
			label: __("Department"),
			fieldtype: "Link",
			options: "Department",
		},
		{
			fieldname: "set_type",
			label: __("Set Type"),
			fieldtype: "Link",
			options: "Instrument Set Type",
		},
		{
			fieldname: "instrument",
			label: __("Instrument"),
			fieldtype: "Link",
			options: "Instrument",
		},
		{
			fieldname: "max_remaining_percent",
			label: __("Remaining at Most (%)"),
			fieldtype: "Percent",
		},
	],
	onload(report) {
		tracecore.report_export.setup(report, "life_depreciation", { lockable: false });
	},
};
