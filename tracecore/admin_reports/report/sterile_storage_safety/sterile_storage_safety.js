/* global tracecore */
// An toàn lưu kho (FEAT-108, FR-M9-41): ngưỡng để trống thì theo TraceCore Settings.
frappe.query_reports["Sterile Storage Safety"] = {
	filters: [
		{
			fieldname: "place",
			label: __("Location Type"),
			fieldtype: "Select",
			options: [
				{ value: "", label: __("All") },
				{ value: "Sterile Store", label: __("Sterile store") },
				{ value: "Department", label: __("Department") },
			],
		},
		{
			fieldname: "problem",
			label: __("Problem"),
			fieldtype: "Select",
			options: [
				{ value: "", label: __("All") },
				{ value: "Expired", label: __("Expired") },
				{ value: "Expiring", label: __("Expiring soon") },
				{ value: "Stored Too Long", label: __("Stored too long") },
			],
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
			fieldname: "expiring_days",
			label: __("Expiring Within (Days)"),
			fieldtype: "Int",
			description: __("Empty: use the value in TraceCore Settings."),
		},
		{
			fieldname: "max_storage_days",
			label: __("Maximum Storage Days"),
			fieldtype: "Int",
			description: __("Empty: use the value in TraceCore Settings."),
		},
	],
	onload(report) {
		tracecore.report_export.setup(report, "storage_safety", { lockable: false });
	},
};
