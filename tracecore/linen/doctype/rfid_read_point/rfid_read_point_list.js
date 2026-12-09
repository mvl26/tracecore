// Danh sách điểm đọc (SCR-88): Ngừng / Mất kết nối / Đã kết nối theo `heartbeat_timeout_min` (FR-M3-17, A-177 D13).
frappe.listview_settings["RFID Read Point"] = {
	add_fields: ["status", "last_heartbeat"],
	onload() {
		frappe
			.xcall("tracecore.v1.linen_rfid.points")
			.then((data) => {
				this.tc_timeout = data.timeout_min;
				cur_list && cur_list.refresh();
			})
			.catch(() => {});
	},
	get_indicator(doc) {
		if (doc.status === "Inactive") return [__("Inactive"), "gray", "status,=,Inactive"];
		const timeout = this.tc_timeout || 5;
		const seen = doc.last_heartbeat ? frappe.datetime.str_to_obj(doc.last_heartbeat) : null;
		if (!seen || Date.now() - seen.getTime() > timeout * 60 * 1000)
			return [__("Disconnected"), "red", "status,=,Active"];
		return [__("Connected"), "green", "status,=,Active"];
	},
};
