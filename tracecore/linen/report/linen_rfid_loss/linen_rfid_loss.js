// Linen RFID Loss (FEAT-126, FR-M3-19, SCR-89): bộ lọc khoa và kỳ; mặc định từ đầu tháng đến hôm nay.
frappe.query_reports["Linen RFID Loss"] = {
	filters: [
		{
			fieldname: "department",
			label: __("Department"),
			fieldtype: "Link",
			options: "Department",
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.month_start(),
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
		},
	],
};
