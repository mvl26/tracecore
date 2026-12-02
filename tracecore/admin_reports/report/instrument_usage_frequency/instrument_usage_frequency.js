/* global tracecore */
// Tần suất sử dụng / xử lý (FEAT-108, FR-M9-39): mặc định tháng hiện tại, Top 10 dùng nhiều nhất.
frappe.query_reports["Instrument Usage Frequency"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.month_start(),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.month_end(),
			reqd: 1,
		},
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
			fieldname: "order",
			label: __("Ranking"),
			fieldtype: "Select",
			options: [
				{ value: "Most Used", label: __("Most used") },
				{ value: "Least Used", label: __("Least used") },
			],
			default: "Most Used",
		},
		{ fieldname: "top_n", label: __("Top N (0 = all)"), fieldtype: "Int", default: 10 },
	],
	onload(report) {
		tracecore.report_export.setup(report, "usage_frequency", { lockable: false });
	},
};
