/* global tracecore */
// Tồn kho thời gian thực (FEAT-108, FR-M9-38): tự làm mới 60 giây khi báo cáo đang mở.
const TC_STOCK_REPORT = "CSSD Real-time Stock";
const TC_STOCK_REFRESH_MS = 60000;

frappe.query_reports[TC_STOCK_REPORT] = {
	filters: [
		{
			fieldname: "place_kind",
			label: __("Location Type"),
			fieldtype: "Select",
			options: [
				{ value: "", label: __("All") },
				{ value: "Sterile Store", label: __("Sterile store") },
				{ value: "Processing", label: __("Processing station") },
				{ value: "Awaiting Receipt", label: __("Awaiting receipt") },
				{ value: "Department", label: __("Department") },
			],
		},
		{
			fieldname: "set_type",
			label: __("Set Type"),
			fieldtype: "Link",
			options: "Instrument Set Type",
		},
		{
			fieldname: "department",
			label: __("Department"),
			fieldtype: "Link",
			options: "Department",
		},
	],
	onload(report) {
		tracecore.report_export.setup(report, "cssd_stock", { lockable: false });
		const settings = frappe.query_reports[TC_STOCK_REPORT];
		clearInterval(settings.tc_timer);
		settings.tc_timer = setInterval(() => {
			const route = frappe.get_route() || [];
			if (route[0] === "query-report" && route[1] === TC_STOCK_REPORT && !document.hidden) {
				report.refresh();
			}
		}, TC_STOCK_REFRESH_MS);
	},
};
