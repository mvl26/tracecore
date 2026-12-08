app_name = "tracecore"
app_title = "TraceCore"
app_publisher = "Miyano Vietnam"
app_description = "Instrument traceability and CSSD / infection control management on Frappe v15"
app_email = "info@miyano.com.vn"
app_license = "gpl-3.0"

# Apps
# ------------------

required_apps = ["erpnext", "hrms"]

# Fixtures (F-7: 10 vai trò TC R01..R10 + TC Agent; A-113: + TC R11..R13;
# FEAT-018: Custom Field Item-tc_* cho nhóm CSSD, phương pháp, chỉ thị hóa học, hạn lưu loại gói;
# FEAT-041: thêm Stock Entry-tc_*, Stock Entry Detail-tc_* cho nhập kho theo lô/hạn).
# Khung khu-trạm KHÔNG là fixtures (migrate nhập lại với force, xóa sửa của R10): tracecore.setup.seed
# ------------------
fixtures = [
	{"dt": "Role", "filters": [["name", "like", "TC %"]]},
	{"dt": "Custom DocPerm", "filters": [["role", "like", "TC R%"]]},
	{
		"dt": "Custom Field",
		"or_filters": [
			["name", "like", "Item-tc_%"],
			["name", "like", "Item Reorder-tc_%"],  # FEAT-105 (A-167 P10): tồn tối đa theo kho
			["name", "like", "Stock Entry-tc_%"],
			["name", "like", "Stock Entry Detail-tc_%"],
			["name", "like", "Employee-tc_%"],
			["name", "like", "Department-tc_%"],
			["name", "like", "Shift Assignment-tc_%"],  # FEAT-037: Khu làm việc của ca
			["name", "like", "Stock Reconciliation Item-tc_%"],  # FEAT-043: lý do chênh lệch kiểm kê
			["name", "like", "Stock Reconciliation-tc_%"],  # FEAT-043: phiếu kiểm kê bỏ dở
			["name", "like", "Help Article-tc_%"],  # FEAT-013: hướng dẫn theo bước trạm
			["name", "like", "Issue-tc_%"],  # FEAT-013: phản hồi / báo lỗi từ trạm
			["name", "like", "Training Program-tc_%"],  # FEAT-059 (A-135): loại đào tạo KSNK
			["name", "like", "Training Result Employee-tc_%"],  # FEAT-059 (A-135 a): Đạt
			["name", "like", "Supplier-tc_%"],  # FEAT-066 (A-142 Q1): đơn vị thuê ngoài, giấy phép, hợp đồng
			["name", "like", "Warehouse-tc_%"],  # FEAT-066 (A-142 Q2): kho thuộc khoa
		],
	},
	# FEAT-036: nhân viên mới đặt tên theo series NV- (giữ HR-EMP- trong danh sách để nhân viên cũ vẫn lưu được)
	{"dt": "Property Setter", "filters": [["name", "like", "Employee-naming_series-%"]]},
	# Phân ca: ẩn Shift Location (chấm công GPS của HRMS); khu của ca là tc_zone
	{"dt": "Property Setter", "filters": [["name", "=", "Shift Assignment-shift_location-hidden"]]},
]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "tracecore",
# 		"logo": "/assets/tracecore/logo.png",
# 		"title": "TraceCore",
# 		"route": "/tracecore",
# 		"has_permission": "tracecore.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# Biến --tc-* sinh từ docs/tokens.json (scripts/build_tokens.py) + ánh xạ biến Frappe Desk
# tc_desk.bundle.css: CSS viết tay của thành phần TraceCore trên Desk (thanh truy cập nhanh NAV-05), chỉ biến --tc-*
app_include_css = [
	"tracecore.bundle.css",
	"tc_desk.bundle.css",
]  # bundle có hash: tokens.css + tracecore-theme.css
# Hàm dùng chung tracecore.codes.* (in nhãn QR đối tượng, cấp mã cuộn — FEAT-005): bundle có hash nhập tc_codes.js
app_include_js = ["tracecore.bundle.js"]

# include js, css files in header of web template
# web_include_css = "/assets/tracecore/css/tracecore.css"
# web_include_js = "/assets/tracecore/js/tracecore.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "tracecore/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# Màn T4 đóng gói (SCR-08, FEAT-018), T6 kho vô khuẩn (SCR-11, FEAT-025), T2 lô rửa (SCR-06, FEAT-021),
# T1 tiếp nhận (SCR-05, SCR-34, FEAT-019), T3 kiểm đếm (SCR-07, FEAT-020), T5 nạp mẻ (SCR-09, SCR-35, FEAT-022),
# T5b dỡ mẻ, giải phóng (SCR-10, FEAT-023), T7 cấp phát (SCR-12/SCR-36, FEAT-026) và T8 quét sử dụng (SCR-37,
# FEAT-027): Frappe nối các file này sau station.js trong script của Page station
# mã trạm đổi thì bỏ script Page trạm trong localStorage của trình duyệt (tc_page_cache.js)
# tên bệnh viện cạnh logo trên thanh điều hướng lấy theo Website Settings của site (tc_launcher.js)
# ô truy cập nhanh tài khoản mở được trên navbar (NAV-05, tc_launcher.js)
extend_bootinfo = [
	"tracecore.ui.page_cache.extend_bootinfo",
	"tracecore.ui.branding.extend_bootinfo",
	"tracecore.ui.quick_nav.extend_bootinfo",
	# FEAT-124 (A-177): cờ giả lập đầu đọc RFID cho form RFID Read Point
	"tracecore.linen.rfid_device.extend_bootinfo",
]

page_js = {
	"station": [
		# A-126: nhận diện luồng quét, ô quét tự gửi khi máy quét gõ xong mã (shell station.js dùng)
		"public/js/tc_scan_burst.js",
		# FEAT-052 A-71: tiêu đề mã lỗi và Hướng dẫn xử lý dùng chung, nạp trước các màn
		"public/js/station_error.js",
		# FEAT-105 T5: số chu trình còn lại khi quét bộ, dùng chung T1/T5/T7/T8
		"public/js/station_cycles.js",
		"public/js/station_t4.js",
		"public/js/station_t6.js",
		# A-110: chương trình theo máy của loại bộ, dùng chung cho T2 và T5
		"public/js/station_program_match.js",
		# A-111: vật tư của chương trình, dùng chung cho T2, T5 và test đầu ngày
		"public/js/station_consumables.js",
		# A-159: tải ảnh qua phiên thẻ, dùng chung cho T2, T3, T5 và test đầu ngày
		"public/js/station_photo.js",
		"public/js/station_t2.js",
		"public/js/station_t1.js",
		# A-68: chọn tay thiết bị và bộ/gói khi máy quét hỏng (shell gọi qua TcPicker)
		"public/js/station_picker.js",
		"public/js/station_t3.js",
		"public/js/station_t5.js",
		"public/js/station_t5b.js",
		"public/js/station_daily_test.js",
		"public/js/station_t7.js",
		"public/js/station_t8.js",
		# FEAT-033: thu gom đồ vải (SCR-16) và component dòng cân dùng chung (FEAT-047 dùng lại)
		"public/js/tc_weigh_line.js",
		"public/js/station_linen.js",
		# FEAT-034: lô giặt theo kg (SCR-17) trong trạm đồ vải
		"public/js/station_laundry.js",
		# FEAT-035: cấp phát đồ vải (SCR-18), lớp con của LinenCollect nên nạp sau station_linen.js
		"public/js/station_linen_issue.js",
		# FEAT-013: trợ giúp theo trạm và báo sự cố kèm ảnh màn hình (mọi bước trạm, cả trước khi quét thẻ)
		"public/js/station_help.js",
		# FEAT-047: thu gom chất thải (SCR-38), trạm bước WST; dùng tc_weigh_line.js
		"public/js/station_waste.js",
		# FEAT-048: tab Kho lưu giữ tạm (SCR-39) và thanh chuyển tab của trạm chất thải
		"public/js/station_waste_store.js",
		# FEAT-049: tab Bàn giao (SCR-40)
		"public/js/station_waste_handover.js",
		# FEAT-060: phiếu giám sát KSNK theo mục trên PDA (SCR-52), chức năng trạm AUDIT
		"public/js/station_audit.js",
		# FEAT-071: báo phơi nhiễm nghề nghiệp (SCR-63) trên PDA của khoa, chức năng trạm EXPOSURE
		"public/js/station_exposure.js",
		# FEAT-061: phiếu vệ sinh tay theo cơ hội (SCR-51), mở từ màn phiếu giám sát khi mẫu là "Theo cơ hội"
		"public/js/station_hand_hygiene.js",
		# FEAT-062: mẫu số ngày & đợt thiết bị (SCR-55) trên PDA của khoa, chức năng trạm CENSUS
		"public/js/station_census.js",
		# FEAT-064: theo dõi NKVM sau ra viện (SCR-57 PDA), chức năng trạm SSI_FOLLOWUP
		"public/js/station_ssi.js",
		# FEAT-009: hàng đợi offline IndexedDB + phát lại theo client_ts (TcOutbox, tcSync)
		"public/js/tc_outbox.js",
	],
	# A-113/A-131 (FEAT-056): màn quản lý KSNK toàn viện — shell (rail, router, 4 trạng thái); màn từng SCR nạp khi mở
	"tc-ksnk": ["public/js/ksnk/ksnk_shell.js"],
	# A-158 (FEAT-099): khung giao diện người dùng cho luồng xử lý dụng cụ (Page tc-flow), phần thuần có test Node
	# FEAT-102 (A-162): tc_flow_lead.js dựng 7 màn của khu Trưởng khoa KSNK
	"tc-flow": [
		"public/js/tc_flow_shell.js",
		"public/js/tc_flow_lead.js",
		"public/js/tc_flow_linen.js",
		# FEAT-123 (A-177): mục RFID của khu Giặt là (gán thẻ SCR-86)
		"public/js/tc_flow_linen_rfid.js",
		"public/js/tc_flow_waste.js",
		# FEAT-116 (A-173): khu KSNK trên trang home — khung (Việc hôm nay, rail, phiên thẻ AUDIT) và khu Giám sát tuân thủ
		"public/js/tc_flow_ksnk.js",
		"public/js/tc_flow_ksnk_form.js",
		"public/js/tc_flow_ksnk_compliance.js",
		# FEAT-117..120 (A-173): khu KSNK toàn viện, Giám sát NKBV, Vi sinh - Cách ly, Môi trường - Nghề nghiệp
		"public/js/tc_flow_ksnk_program.js",
		"public/js/tc_flow_ksnk_hai.js",
		"public/js/tc_flow_ksnk_micro.js",
		"public/js/tc_flow_ksnk_env.js",
	],
}

# include js in doctype views
# Form Item (ERPNext): nút "Cấp mã cuộn" cho Item nhóm Nhãn (FEAT-005, A-05 R3) và khai báo vật tư CSSD (FEAT-041);
# Stock Entry: phiếu nhập kho vật tư theo lô/hạn và nhập từ Excel (FEAT-041, SCR-24);
# Employee (HRMS): nút "Đặt PIN trạm" cho R10/R02 (FR-M9-09.1)
doctype_js = {
	"Item": "public/js/item.js",
	"Stock Entry": "public/js/stock_entry.js",
	"Wash Batch": "public/js/wash_batch.js",
	"Sterilization Load": "public/js/sterilization_load.js",
	"Laundry Batch": "public/js/laundry_batch.js",
	"Employee": "public/js/employee.js",
	"Batch": "public/js/batch.js",
	"Zone Station": "public/js/zone_station.js",
	# FEAT-103 (A-167): cây Khoa → Buồng → Phòng, nút thêm đơn vị con và in nhãn QR KP-####
	"Department": "public/js/department.js",
	# Đổi nhân viên không xóa Khoa đã nhập (thay fetch_from employee.department)
	"Occupational Exposure": "public/js/occupational_exposure.js",
}
doctype_list_js = {"Stock Entry": "public/js/stock_entry_list.js", "Batch": "public/js/batch_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "tracecore/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# FEAT-071 (A-137 Q4): Cổng khoa báo phơi nhiễm; file ở www/ksnk_khoa (package Python không có dấu gạch ngang)
website_route_rules = [
	{"from_route": "/ksnk-khoa/bao-phoi-nhiem", "to_route": "ksnk_khoa/bao_phoi_nhiem"},
	# FEAT-062 (SCR-55 DEPT): Cổng khoa — mẫu số ngày & đợt thiết bị
	{"from_route": "/ksnk-khoa/mau-so", "to_route": "ksnk_khoa/mau_so"},
	# FEAT-068 (SCR-60 DEPT, A-146 Q4): Cổng khoa — lệnh cách ly; link thông báo đa kháng mở trang này
	{"from_route": "/ksnk-khoa/cach-ly", "to_route": "ksnk_khoa/cach_ly"},
	# FEAT-069 (SCR-61 DEPT, A-150 Q4): Cổng khoa — khai báo bệnh truyền nhiễm của khoa
	{"from_route": "/ksnk-khoa/khai-bao", "to_route": "ksnk_khoa/khai_bao"},
	# FEAT-073 (A-151 Q3, FR-M17-06): mã QR tài liệu truyền thông trỏ URL cố định theo mã tài liệu, không cần đăng nhập
	{"from_route": "/tai-lieu/<code>", "to_route": "tai_lieu"},
]

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# Print Format "TC Count Sheet" (FEAT-015 S9) gọi tc_count_sheet_context(doc.name) khi in từ Desk. Chỉ trỏ tới MỘT hàm
# (không cả module) để không đưa hàm khác của count_sheet vào môi trường Jinja chung của site.
jinja = {
	"methods": [
		"tracecore.instrument.count_sheet.tc_count_sheet_context",
		# Print Format "TC Issue Note" (FEAT-026 C10): phiếu cấp phát T7
		"tracecore.ui.issue_print.tc_issue_note_context",
		# Print Format "TC Loaner Receipt" / "TC Loaner Return" (FEAT-017, A-38): biên bản nhận / trả bộ mượn
		"tracecore.instrument.loaner.tc_loaner_context",
		# Print Format "TC Linen Receipt" (FEAT-033, FR-M3-01.5): biên nhận thu gom đồ vải
		"tracecore.ui.linen_print.tc_linen_receipt_context",
		# Print Format "TC Linen Issue Receipt" (FEAT-035, FR-M3-05.1): biên nhận cấp phát đồ vải
		"tracecore.ui.linen_print.tc_linen_issue_context",
		# Print Format "TC Waste Receipt" (FEAT-047, FR-M10-02.6): biên nhận thu gom chất thải
		"tracecore.ui.waste_print.tc_waste_receipt_context",
		# Print Format "TC Waste Handover" (FEAT-049, FR-M10-04.5): phiếu bàn giao chất thải
		"tracecore.ui.waste_print.tc_waste_handover_context",
		# Print Format "TC Dirty Return Request" (FEAT-106, FR-M2-26.4): phiếu yêu cầu tiệt trùng kèm QR
		"tracecore.ui.return_request_print.tc_return_request_context",
		# Print Format "TC Sterile Receipt" (FEAT-107): phiếu nhập kho vô khuẩn / phiếu nhập lại kho
		"tracecore.ui.sterile_receipt_print.tc_sterile_receipt_context",
		# Print Format "TC Stock Count Sheet" (FEAT-043, FR-M6-05): phiếu kiểm kê kho
		"tracecore.ui.stock_count_print.tc_stock_count_context",
		# Print Format "TC IC Annual Plan" / "TC IC Annual Summary" (FEAT-058, FR-M11-04, FR-M11-06)
		"tracecore.infection_program.plan_print.tc_ic_plan_context",
		# FEAT-065 (FR-M9-25, FR-M9-29): "TC IC Council Report" (báo cáo Hội đồng 1 trang), "TC IC Self Assessment"
		"tracecore.admin_reports.council_report.tc_ic_council_context",
		"tracecore.admin_reports.self_assessment.tc_ic_self_assessment_context",
	]
}

# Installation
# ------------

# before_install = "tracecore.install.before_install"
after_install = "tracecore.setup.install.after_install"
# Quyền R09/R06/R10/R02 cho Item, Batch, Stock Entry (FEAT-041, A-07 V11): Custom DocPerm idempotent
after_migrate = [
	"tracecore.inventory.permissions.ensure_permissions",
	"tracecore.setup.install.apply_system_settings",
	# A-113 (FEAT-056): Role Profile cho R11-R13; không làm fixtures vì mỗi lần import lại Role Profile xếp hàng job
	# cập nhật người dùng và khóa bản ghi (DocumentLockedError khi chưa có worker)
	"tracecore.setup.install.ensure_role_profiles",
	# FEAT-010: Notification Rule mặc định cho mọi loại sự kiện (không ghi đè chỉnh sửa của R10)
	"tracecore.core.notification.ensure_default_rules",
	# FEAT-037: quyền R02/R10/R01 cho HRMS Shift Assignment và Shift Type
	"tracecore.hr.permissions.ensure_permissions",
	# FEAT-013: hướng dẫn mặc định theo trạm (Help Article), không ghi đè bài R10 đã sửa
	"tracecore.ui.station_help.ensure_station_help",
	# FEAT-013: quyền R10 cho Issue / Help Article và Issue Type phản hồi phần mềm
	"tracecore.ui.permissions.ensure_permissions",
	"tracecore.ui.feedback.ensure_issue_type",
	# FEAT-052: danh mục mã lỗi mặc định, không ghi đè nội dung viện đã sửa
	"tracecore.setup.error_codes.ensure_error_codes",
	# FEAT-067 (A-136): danh mục Organism tối thiểu + quy tắc đa kháng Nháp, không ghi đè bản bệnh viện (NFR-MAINT-04)
	"tracecore.microbiology.seed.ensure_seed",
	# FEAT-059 (A-135 e): quyền R01/R02 cho HRMS Training Program / Event / Result
	"tracecore.infection_program.permissions.ensure_permissions",
	# FEAT-071 (A-137): mẫu theo dõi phơi nhiễm, vaccine mẫu ở trạng thái Nháp; không ghi đè bản R01 đã sửa
	"tracecore.occupational_safety.config.ensure_default_config",
	# FEAT-061 (A-140; FR-M12-02): 8 mẫu phiếu giám sát khởi tạo ở trạng thái Nháp, không ghi đè bản bệnh viện (NFR-MAINT-04)
	"tracecore.compliance_audit.seed.ensure_seed",
	# FEAT-066 (A-142 Q4): R09 sửa Supplier thuê ngoài, R09/R10 gán khoa cho kho (sao chép quyền chuẩn trước)
	"tracecore.compliance_audit.permissions.ensure_permissions",
	# FEAT-094 (A-138 a): bộ tiêu chí cơ cấu KSNK TT 16/2018 ở trạng thái Nháp, chỉ chèn khi chưa có bản nào (NFR-MAINT-04)
	"tracecore.infection_program.structure_seed.ensure_seed",
	# FEAT-063 (A-144 a): 6 định nghĩa ca NKBV khởi tạo ở trạng thái Nháp, không ghi đè bản bệnh viện (NFR-MAINT-04)
	"tracecore.hai_surveillance.seed.ensure_seed",
	# FEAT-065 (A-145 Q1): chỉ tiêu QĐ 38 cho tự đánh giá năm — chỉ chèn mã còn thiếu, không ghi đè (NFR-MAINT-04)
	"tracecore.admin_reports.self_assessment_seed.ensure_seed",
	# FEAT-064 (A-147 a): 6 nhóm phẫu thuật QĐ 1526 chưa bật giám sát, chỉ chèn mã còn thiếu (NFR-MAINT-04)
	"tracecore.hai_surveillance.ssi_seed.ensure_seed",
	# FEAT-070 (A-148): 4 mức nguy cơ QĐ 3916, ngưỡng môi trường Nháp, mẫu phiếu hạ tầng/ATTP Nháp — chỉ chèn bản còn thiếu
	"tracecore.environmental_hygiene.seed.ensure_seed",
]

# Uninstallation
# ------------

# before_uninstall = "tracecore.uninstall.before_uninstall"
# after_uninstall = "tracecore.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "tracecore.utils.before_app_install"
# after_app_install = "tracecore.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "tracecore.utils.before_app_uninstall"
# after_app_uninstall = "tracecore.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "tracecore.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "tracecore.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "tracecore.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["tracecore.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# Thông báo (FEAT-010): mỗi người chỉ thấy thông báo của mình; R10 và System Manager thấy tất cả
permission_query_conditions = {
	"Notification Delivery": "tracecore.core.notification.delivery_query_conditions",
	# FEAT-060 FR-M12-08.1: R08/R12 chỉ thấy phiếu giám sát của khoa có User Permission
	"Audit Session": "tracecore.compliance_audit.sessions.query_conditions",
	# FEAT-071 (FR-M16-05, BRU-OCC-003): hồ sơ phơi nhiễm chỉ R01, R11; nhân viên xem hồ sơ của mình qua RPC
	"Occupational Exposure": "tracecore.occupational_safety.exposure.query_conditions",
	# FEAT-062 (NFR-SEC-09, A-141 g): R08/R12 chỉ thấy mẫu số và đợt thiết bị của khoa có User Permission
	"Ward Daily Census": "tracecore.hai_surveillance.permissions.census_query",
	"Device Episode": "tracecore.hai_surveillance.permissions.episode_query",
	"HAI Case": "tracecore.hai_surveillance.permissions.case_query",  # FEAT-063 (A-144 j)
	# FEAT-068 (NFR-SEC-09, A-146 Q5): R08/R12 chỉ thấy lệnh cách ly và phòng cách ly của khoa có User Permission
	"Isolation Order": "tracecore.microbiology.permissions.order_query",
	"Isolation Room": "tracecore.microbiology.permissions.room_query",
	# FEAT-070 (FR-M15-01.2, NFR-SEC-09): R08/R12 chỉ thấy vùng vệ sinh và mẫu môi trường của khoa có User Permission
	"Environment Zone": "tracecore.environmental_hygiene.zones.query_conditions",
	"Environmental Sample": "tracecore.environmental_hygiene.zones.sample_query_conditions",
	# FEAT-069 (NFR-SEC-09, A-150 Q5): R08/R12 chỉ thấy khai báo bệnh truyền nhiễm của khoa có User Permission
	"Notifiable Disease Report": "tracecore.microbiology.permissions.notifiable_query",
	# FEAT-073 (FR-M17-01.2, NFR-SEC-09): R12 chỉ thấy buổi truyền thông của khoa có User Permission
	"IC Education Session": "tracecore.food_safety.education.query_conditions",
}

has_permission = {
	"Notification Delivery": "tracecore.core.notification.delivery_has_permission",
	"Audit Session": "tracecore.compliance_audit.sessions.has_permission",
	"Occupational Exposure": "tracecore.occupational_safety.exposure.has_permission",
	# FEAT-062
	"Ward Daily Census": "tracecore.hai_surveillance.permissions.has_permission",
	"Device Episode": "tracecore.hai_surveillance.permissions.has_permission",
	"HAI Case": "tracecore.hai_surveillance.permissions.has_permission",  # FEAT-063 (A-144 j)
	# FEAT-068
	"Isolation Order": "tracecore.microbiology.permissions.has_permission",
	"Isolation Room": "tracecore.microbiology.permissions.has_permission",
	# FEAT-070
	"Environment Zone": "tracecore.environmental_hygiene.zones.has_permission",
	"Environmental Sample": "tracecore.environmental_hygiene.zones.has_permission",
	# FEAT-069
	"Notifiable Disease Report": "tracecore.microbiology.permissions.has_permission",
	# FEAT-073
	"IC Education Session": "tracecore.food_safety.education.has_permission",
}

# DocType Class
# ---------------
# Override standard doctype classes

# File: kiểm ảnh/IFU của dụng cụ và ảnh bộ đã xếp của loại bộ trước khi Frappe đọc nội dung (SVG đổi đuôi .jpg, HTML
# đổi đuôi .pdf → lỗi sạch thay vì HTTP 500; FEAT-014 A-06 I11, FEAT-015 S6). Chỉ File đính vào đích của
# media.TARGETS bị kiểm; File khác đi nguyên đường của Frappe. Chưa app nào khác trong bench ghi đè File.
override_doctype_class = {"File": "tracecore.instrument.media.InstrumentMediaFile"}

# Document Events
# ---------------
# Hook on document methods and events

_AUDIT_EVENTS = {
	"after_insert": "tracecore.core.audit.on_document_event",
	"on_update": "tracecore.core.audit.on_document_event",
	"on_submit": "tracecore.core.audit.on_document_event",
	"on_cancel": "tracecore.core.audit.on_document_event",
	"on_trash": "tracecore.core.audit.block_delete",
}

doc_events = {
	# A-65: Frappe v15 không báo mã sai ở Link có fetch_from
	"*": {"validate": "tracecore.core.link_guard.validate_fetched_links"},
	# FEAT-013 (A-56 D4): bài hướng dẫn gắn trạm có 3 đến 5 bước, ảnh chỉ là file công khai
	"Help Article": {"validate": "tracecore.ui.station_help.validate_article"},
	"User": {
		"before_validate": "tracecore.core.account.validate_user",
		"after_insert": "tracecore.core.account.user_updated",
		"on_update": "tracecore.core.account.user_updated",
		# A-170: chỉ chặn xóa khi tài khoản đã đăng nhập hoặc đã có dữ liệu; còn lại Frappe xử lý như thường
		"on_trash": "tracecore.core.account.on_user_trash",
		# A-175: vai trò toàn viện (R01, R10, R11) không bị User Permission Employee (HRMS) / khoa (mạng lưới) thu hẹp
		"on_change": [
			"tracecore.core.data_scope.on_user_change",
			"tracecore.infection_program.network.on_user_change",
		],
	},
	# FEAT-103 (A-167 P4): loại đơn vị, vị trí trong cây, chặn vô hiệu khi còn đơn vị con / gói tại khoa, mã KP-
	"Department": {
		"validate": "tracecore.admin_reports.care_units.validate",
		"on_update": "tracecore.admin_reports.care_units.on_update",
	},
	"Employee": {
		"onload": "tracecore.core.account.employee_onload",
		# FEAT-036: mã NV- vào Code Registry, thẻ mặc định, đặt lại mức nhắc khi đổi ngày hạn
		"after_insert": "tracecore.hr.employees.after_insert",
		"before_save": "tracecore.hr.employees.before_save",
		"before_validate": "tracecore.core.account.validate_employee",
		"validate": "tracecore.core.data_scope.employee_validate",  # A-175: user toàn viện không có UP Employee
		"on_update": ["tracecore.core.account.employee_updated", "tracecore.hr.employees.on_update"],
		"on_trash": "tracecore.core.audit.block_delete",
	},
	"Set Unit": dict(_AUDIT_EVENTS),
	"Patient": dict(_AUDIT_EVENTS),  # FEAT-104 (A-167): tạo/sửa ghi Audit, mã/họ tên Password không vào log
	"Instrument": dict(_AUDIT_EVENTS),
	"Instrument Group": dict(_AUDIT_EVENTS),
	# loại bộ: Create/Update có old/new (ảnh, hạn lưu, phương pháp, GTIN), không xóa (FEAT-015 S14)
	"Instrument Set Type": dict(_AUDIT_EVENTS),
	"Set BOM Item": dict(_AUDIT_EVENTS),
	# bộ mượn (FEAT-017, A-38): nhận/trả/gia hạn ghi Audit Update kèm lý do, không hủy, không xóa
	"Loaner Set": dict(_AUDIT_EVENTS),
	# chứng chỉ nhân viên (FEAT-036): Create/Update có old/new, không xóa (giữ lịch sử gia hạn)
	"Certificate": dict(_AUDIT_EVENTS),
	# ca làm việc (FEAT-037): xếp ca vào khu cần năng lực trạm của khu đó (FR-M4-04.1); ghi sổ/hủy có Audit
	"Shift Assignment": {"validate": "tracecore.hr.shifts.validate_assignment", **_AUDIT_EVENTS},
	# cơ số: Create/Update có old/new, không xóa (FEAT-031, FR-M8-01.3)
	"Par Level": dict(_AUDIT_EVENTS),
	# ghi đè cơ số (FEAT-032, WF-08): quyết định và bộ đếm đổi sau khi ghi sổ (on_update_after_submit), không xóa
	"Par Override": {**_AUDIT_EVENTS, "on_update_after_submit": "tracecore.core.audit.on_document_event"},
	"Instrument Maintenance": dict(_AUDIT_EVENTS),
	"Step Gate Result": dict(_AUDIT_EVENTS),
	"Assembly Record": dict(_AUDIT_EVENTS),
	# sự cố / NC / CAPA (FEAT-030, WF-06): chuyển trạng thái có old/new, không xóa (FR-M2-21.4)
	"Incident CAPA": dict(_AUDIT_EVENTS),
	# lệnh thu hồi (FEAT-029, WF-05): xác nhận từng gói có old/new, không xóa
	"Recall Order": dict(_AUDIT_EVENTS),
	# lô rửa T2 (FEAT-021): tạo khi Hoàn thành nạp, ghi sổ khi có kết luận
	"Wash Batch": dict(_AUDIT_EVENTS),
	# mẻ tiệt khuẩn T5 (FEAT-022): tạo khi Hoàn thành nạp, cập nhật khi nhập tay dữ liệu chu trình
	"Sterilization Load": dict(_AUDIT_EVENTS),
	# phiếu tiếp nhận T1 (FEAT-019): nháp tạo khi quét thẻ người giao, ghi sổ khi hoàn tất; không xóa
	"Dirty Receipt": dict(_AUDIT_EVENTS),
	# Pack đổi status/void_reason/label_print_count sau khi ghi sổ (on_update_after_submit)
	"Pack": {**_AUDIT_EVENTS, "on_update_after_submit": "tracecore.core.audit.on_document_event"},
	# kho vô khuẩn (FEAT-025): kệ KE- và chứng từ nhập kho / chuyển vị trí
	"Sterile Location": dict(_AUDIT_EVENTS),
	"Sterile Putaway": dict(_AUDIT_EVENTS),
	# FEAT-107: phiếu nhập kho vô khuẩn / nhập lại kho; lý do hủy sửa sau ghi sổ cũng ghi Audit Log
	"Sterile Receipt": {**_AUDIT_EVENTS, "on_update_after_submit": "tracecore.core.audit.on_document_event"},
	# phiếu cấp phát T7 (FEAT-026): nháp đổi danh sách gói/người nhận, ghi sổ khi xác nhận; không xóa
	"Issue Note": dict(_AUDIT_EVENTS),
	# quét sử dụng T8 (FEAT-027): mã bệnh nhân (Password) bị bỏ khỏi Audit; bổ sung mã sau ghi sổ (ca cấp cứu)
	"Usage Record": {**_AUDIT_EVENTS, "on_update_after_submit": "tracecore.core.audit.on_document_event"},
	# yêu cầu lấy đồ bẩn khoa gửi KSNK (FEAT-100, A-160): ghi sổ một lần, không hủy, không xóa
	"Dirty Return Request": dict(_AUDIT_EVENTS),
	# đề nghị cấp bộ dụng cụ khoa gửi KSNK (FEAT-101, A-161): ghi sổ một lần, không hủy, không xóa
	"Set Issue Request": dict(_AUDIT_EVENTS),
	"Printer": dict(_AUDIT_EVENTS),
	"Label Template": dict(_AUDIT_EVENTS),
	"Zone Station": dict(_AUDIT_EVENTS),
	"Equipment": dict(_AUDIT_EVENTS),
	# test hằng ngày (FEAT-040): ghi một lần, không sửa, không xóa
	"Daily Test": dict(_AUDIT_EVENTS),
	# nhật ký môi trường khu (FEAT-008, A-55): ghi sổ/hủy có old/new, không xóa
	"Environment Log": dict(_AUDIT_EVENTS),
	# hồ sơ bảo trì/kiểm định/hiệu chuẩn/sự cố (FEAT-039, A-43): ghi sổ có old/new, không xóa
	"Maintenance Record": dict(_AUDIT_EVENTS),
	# chi phí theo kỳ (FEAT-044, A-47): ghi sổ có old/new, không xóa; khóa kỳ và danh mục khoản mục cũng ghi vết
	"Cost Entry": dict(_AUDIT_EVENTS),
	"Cost Category": dict(_AUDIT_EVENTS),
	"Cost Settings": dict(_AUDIT_EVENTS),
	# đồ vải (FEAT-033, A-49): loại đồ vải và phiếu thu gom ghi vết, không xóa
	"Linen Type": dict(_AUDIT_EVENTS),
	"Linen Collection": dict(_AUDIT_EVENTS),
	"Laundry Batch": dict(_AUDIT_EVENTS),  # FEAT-034, A-50: lô giặt ghi vết, không xóa
	"Linen Issue": dict(_AUDIT_EVENTS),  # FEAT-035, A-51
	# A-177: đồ vải RFID — món, điểm đọc, phiên quét, cài đặt ghi vết, không xóa; nhật ký món chỉ thêm (controller chặn)
	"Linen Item": {"on_trash": "tracecore.core.audit.block_delete"},
	"RFID Read Point": dict(_AUDIT_EVENTS),
	"RFID Scan Session": {"on_trash": "tracecore.core.audit.block_delete"},
	"Linen RFID Settings": dict(_AUDIT_EVENTS),
	# chất thải (FEAT-047, A-60): loại, phiếu thu gom và túi/thùng ghi vết, không xóa
	"Waste Type": dict(_AUDIT_EVENTS),
	"Waste Collection": dict(_AUDIT_EVENTS),
	"Waste Container": dict(_AUDIT_EVENTS),
	"Waste Storage Location": dict(_AUDIT_EVENTS),  # FEAT-048, A-61
	"Waste Treatment Vendor": dict(_AUDIT_EVENTS),  # FEAT-049, A-62
	"Waste Handover": dict(_AUDIT_EVENTS),
	"Waste Quota": dict(_AUDIT_EVENTS),  # FEAT-050, A-63
	"Process Program": dict(_AUDIT_EVENTS),
	"Equipment Type Norm": dict(_AUDIT_EVENTS),
	# A-113 (FEAT-056): cài đặt chương trình, danh mục chỉ số, giá trị chỉ số (tính lại sau mở khóa có old/new —
	# FR-M9-27.1), hồ sơ ánh xạ cột: Audit Log, không xóa
	# FEAT-057 (A-132): validate hook cơ cấu KSNK `infection_program.structure.check` (BRU-ICP-001..003)
	"IC Program Settings": {**_AUDIT_EVENTS, "validate": "tracecore.infection_program.structure.check"},
	"IC Indicator": dict(_AUDIT_EVENTS),
	"IC Indicator Value": dict(_AUDIT_EVENTS),
	"Import Mapping Profile": dict(_AUDIT_EVENTS),
	# FEAT-057: Hội đồng KSNK (ghi sổ, cảnh báo thiếu khối đại diện ghi sau ghi sổ) và mạng lưới viên; không xóa
	"IC Committee": {
		**_AUDIT_EVENTS,
		"validate": "tracecore.infection_program.structure.check",
		"on_update_after_submit": "tracecore.core.audit.on_document_event",
	},
	"IC Network Member": {**_AUDIT_EVENTS, "validate": "tracecore.infection_program.structure.check"},
	# FEAT-094 (A-138 a): bộ tiêu chí cơ cấu KSNK có phiên bản — Audit Log, không xóa
	"IC Structure Profile": dict(_AUDIT_EVENTS),
	# FEAT-058 (A-133): kế hoạch năm, văn bản nội bộ, biên bản họp — ghi vết cả cập nhật sau ghi sổ, không xóa;
	# đóng ToDo của kết luận họp → kết luận Xong
	"IC Annual Plan": {**_AUDIT_EVENTS, "on_update_after_submit": "tracecore.core.audit.on_document_event"},
	"IC Procedure Document": dict(_AUDIT_EVENTS),
	"IC Committee Meeting": {
		**_AUDIT_EVENTS,
		"on_update_after_submit": "tracecore.core.audit.on_document_event",
	},
	"ToDo": {"on_update": "tracecore.infection_program.meetings.on_todo_update"},
	# FEAT-060 (ADR-015): mẫu phiếu, lịch, phiếu giám sát ghi Audit Log, không xóa
	"Audit Template": dict(_AUDIT_EVENTS),
	"Audit Schedule": dict(_AUDIT_EVENTS),
	"Audit Session": dict(_AUDIT_EVENTS),
	# FEAT-067 (A-136): vi sinh — danh mục loài, chủng phân lập (mã BN Password không vào Audit), quy tắc đa kháng có
	# phiên bản (ghi sổ = R01 duyệt; superseded_by đổi sau ghi sổ); không xóa
	"Organism": dict(_AUDIT_EVENTS),
	"Microbiology Isolate": dict(_AUDIT_EVENTS),
	"MDRO Rule": {**_AUDIT_EVENTS, "on_update_after_submit": "tracecore.core.audit.on_document_event"},
	# FEAT-059 (A-135 c): sinh viên thực tập; không xóa
	"Trainee Induction": dict(_AUDIT_EVENTS),
	# FEAT-062 (A-141 a): mẫu số ngày, đợt thiết bị (mã BN Password không vào Audit Log); không xóa
	"Ward Daily Census": dict(_AUDIT_EVENTS),
	"Device Episode": dict(_AUDIT_EVENTS),
	# FEAT-065 (A-145): báo cáo Hội đồng, chỉ tiêu QĐ 38, tự đánh giá năm — Audit Log, không xóa
	"IC Council Report": dict(_AUDIT_EVENTS),
	"IC QD38 Criterion": dict(_AUDIT_EVENTS),
	"IC Self Assessment": dict(_AUDIT_EVENTS),
	# FEAT-068 (A-146): lệnh cách ly (mã BN Password không vào Audit Log; đóng = sửa sau ghi sổ), phòng cách ly
	"Isolation Order": {**_AUDIT_EVENTS, "on_update_after_submit": "tracecore.core.audit.on_document_event"},
	"Isolation Room": dict(_AUDIT_EVENTS),
	# FEAT-072 (A-149 Q2): dự án cải tiến chất lượng / đề tài nghiên cứu — Audit Log, không xóa (dùng Hủy)
	"IC Improvement Project": dict(_AUDIT_EVENTS),
	# cờ tính năng toàn site (FEAT-014 A-06 I7): đổi cờ ghi Audit Log, không xóa
	# đổi chế độ test hằng ngày mở ngay máy đang khóa mà không còn thuộc diện (A-70)
	"TraceCore Settings": {
		**_AUDIT_EVENTS,
		"on_update": [
			"tracecore.core.audit.on_document_event",
			"tracecore.equipment.daily_test.on_settings_update",
		],
	},
	# vật tư tiêu hao CSSD trên Item ERPNext (FEAT-041, A-07): chặn trùng mã; nhóm, nhãn, hạn dùng, tồn tối thiểu
	"Item": {
		"before_insert": "tracecore.inventory.items.check_duplicate_code",
		"validate": "tracecore.inventory.items.validate_item",
		"after_insert": "tracecore.inventory.audit.on_cssd_event",
		"on_update": [
			"tracecore.inventory.audit.on_cssd_event",
			# nhóm Packaging đổi hạn lưu loại gói qua form Item → Audit Log Update, không chặn (FEAT-015 S7)
			"tracecore.instrument.shelf_life.audit_item_change",
		],
		# A-166 (FR-M9-16): chỉ R10/Administrator xóa vật tư chưa có giao dịch; ghi Audit Delete
		"on_trash": "tracecore.core.audit.block_delete",
	},
	# A-166: kho và nhà cung cấp chưa dùng do R10/Administrator xóa (FR-M9-16)
	"Warehouse": {"on_trash": "tracecore.core.audit.block_delete"},
	"Supplier": {"on_trash": "tracecore.core.audit.block_delete"},
	# Batch và phiếu nhập kho vật tư: Audit Log chỉ khi liên quan Item CSSD; xóa bị chặn ở permission (không on_trash)
	"Batch": {
		"after_insert": "tracecore.inventory.audit.on_cssd_event",
		"on_update": "tracecore.inventory.audit.on_cssd_event",
	},
	# phiếu kiểm kê: lý do khi lệch > 10 %, một kho một phiếu mở (FEAT-043, FR-M6-05)
	"Stock Reconciliation": {
		"validate": "tracecore.inventory.count.validate",
		"before_submit": "tracecore.inventory.count.before_submit",
	},
	# đề nghị mua tạo từ cảnh báo tồn: chỉ bản Nháp xóa được (FEAT-043, A-52 C12)
	"Material Request": {"on_trash": "tracecore.inventory.count.only_draft_deletable"},
	"Stock Entry": {
		# nhập kho vật tư theo lô/hạn (FEAT-041, FR-M6-01): kiểm dòng, tạo Batch khi ghi sổ
		"before_validate": "tracecore.inventory.receipt.prepare_receipt",
		# khóa xuất nhập thủ công khi kho đang kiểm kê (FEAT-043, FR-M6-05.2)
		"validate": "tracecore.inventory.count.check_warehouse_lock",
		"after_insert": "tracecore.inventory.audit.on_cssd_event",
		"on_update": "tracecore.inventory.audit.on_cssd_event",
		"on_submit": "tracecore.inventory.audit.on_cssd_event",
		"on_cancel": "tracecore.inventory.audit.on_cssd_event",
	},
	# ảnh/IFU của dụng cụ, ảnh khay loại bộ (media.TARGETS): kiểm nội dung, giới hạn cỡ, luôn riêng tư; File có sẵn đính
	# lại cũng kiểm (FEAT-014 A-06 I11, FEAT-015 S6)
	"File": {
		"before_insert": "tracecore.instrument.media.check_upload",
		"validate": "tracecore.instrument.media.validate_file",
	},
	"Station Competency": dict(_AUDIT_EVENTS),
	# FEAT-071: hồ sơ phơi nhiễm không xóa được; lịch sử sửa bằng track_changes (chỉ người đọc được hồ sơ mới xem), không
	# chép nội dung vào Audit Log để giữ BRU-OCC-003
	"Occupational Exposure": {"on_trash": "tracecore.core.audit.block_delete"},
	"Staff Immunization": dict(_AUDIT_EVENTS),
	# FEAT-066 (A-142): hóa chất KSNK theo khoa-tháng; không xóa, hủy phải có lý do
	"IC Chemical Consumption": dict(_AUDIT_EVENTS),
	# FEAT-063 (A-144): định nghĩa ca có phiên bản, ca NKBV; kỳ báo cáo ghi Audit Log trong dịch vụ periods
	"HAI Case Definition": dict(_AUDIT_EVENTS),
	"HAI Case": dict(_AUDIT_EVENTS),
	# FEAT-064 (A-147): nhóm phẫu thuật (danh mục, xóa được khi chưa dùng), ca phẫu thuật giám sát NKVM (không xóa),
	# hồ sơ xuất báo cáo theo ánh xạ cột
	"Surgical Procedure Group": {k: v for k, v in _AUDIT_EVENTS.items() if k != "on_trash"},
	"Surgical Surveillance": dict(_AUDIT_EVENTS),
	"Report Export Profile": dict(_AUDIT_EVENTS),
}
# FEAT-066 (A-142 Q2, ADR-009): Stock Entry ghi sổ/hủy → hóa chất KSNK xuất tới kho khoa (M12 không import M6);
# phiếu giám sát gắn đơn vị thuê ngoài hết hạn giấy phép chỉ cảnh báo (BRU-AUD-006)
doc_events["Stock Entry"]["on_submit"] = [
	doc_events["Stock Entry"]["on_submit"],
	"tracecore.compliance_audit.chemicals.on_stock_entry_submit",
]
doc_events["Stock Entry"]["on_cancel"] = [
	doc_events["Stock Entry"]["on_cancel"],
	"tracecore.compliance_audit.chemicals.on_stock_entry_cancel",
]
doc_events["Audit Session"]["validate"] = "tracecore.compliance_audit.vendors.warn_expired_license"
# FEAT-064 (A-147 e, f, Q3): ca NKBV gắn ca phẫu thuật xác định/loại trừ/hủy → kết cục NKVM; đổi ngưỡng phút KSDP →
# tính lại ca thuộc kỳ chưa khóa (FR-M13-09.2)
for _event in ("on_submit", "on_cancel"):
	doc_events["HAI Case"][_event] = [
		doc_events["HAI Case"][_event],
		"tracecore.hai_surveillance.ssi.on_case_change",
	]
doc_events["IC Program Settings"]["on_update"] = [
	doc_events["IC Program Settings"]["on_update"],
	"tracecore.hai_surveillance.ssi.on_settings_update",
]
# FEAT-070 (A-148 e, FR-M15-02, FR-M15-06): phiếu VSMT/hạ tầng gắn vùng cùng khoa, hạn kiểm tra hạ tầng kế tiếp (M12 không
# import M15); vùng, ngưỡng, kế hoạch, mẫu môi trường không xóa, có Audit Log
doc_events["Audit Session"]["validate"] = [
	doc_events["Audit Session"]["validate"],
	"tracecore.environmental_hygiene.audits.validate_session",
]
doc_events.update(
	{
		"Environment Risk Level": dict(_AUDIT_EVENTS),
		"Environment Zone": dict(_AUDIT_EVENTS),
		"Environmental Limit": dict(_AUDIT_EVENTS),
		"Sampling Plan": dict(_AUDIT_EVENTS),
		"Environmental Sample": dict(_AUDIT_EVENTS),
	}
)
# FEAT-095 (A-153): điểm quan trắc, GPMT có phiên bản, đợt quan trắc nước thải — Audit Log, không xóa
doc_events.update(
	{
		"Wastewater Point": dict(_AUDIT_EVENTS),
		"Wastewater Permit": dict(_AUDIT_EVENTS),
		"Wastewater Monitoring": dict(_AUDIT_EVENTS),
	}
)
# FEAT-069 (A-150): ổ dịch, khai báo bệnh truyền nhiễm (sửa sau ghi sổ qua dịch vụ), danh mục bệnh, ngưỡng và cảnh báo
# cụm ca — Audit Log, không xóa (mã BN Password không vào Audit Log)
doc_events.update(
	{
		"Outbreak Investigation": {
			**_AUDIT_EVENTS,
			"on_update_after_submit": "tracecore.core.audit.on_document_event",
		},
		"Notifiable Disease Report": {
			**_AUDIT_EVENTS,
			"on_update_after_submit": "tracecore.core.audit.on_document_event",
		},
		"Communicable Disease": dict(_AUDIT_EVENTS),
		"Cluster Alert Rule": dict(_AUDIT_EVENTS),
		"Cluster Alert": dict(_AUDIT_EVENTS),
	}
)
# FEAT-073 (A-151): người chế biến, sự cố ngộ độc, buổi truyền thông không xóa, có Audit Log; ổ dịch M14 mở từ sự cố
# ngộ độc (nguồn source_doctype/source_name) → M17 ghi ngược tên ổ dịch (Q1, liên kết hai chiều; M14 không import M17)
doc_events.update(
	{
		"Food Handler Health Check": dict(_AUDIT_EVENTS),
		"Foodborne Event": dict(_AUDIT_EVENTS),
		"IC Education Session": dict(_AUDIT_EVENTS),
	}
)
_outbreak_events = doc_events.setdefault("Outbreak Investigation", {})
for _event in ("after_insert", "on_update"):
	_previous = _outbreak_events.get(_event) or []
	_outbreak_events[_event] = (_previous if isinstance(_previous, list) else [_previous]) + [
		"tracecore.food_safety.events.on_outbreak_saved"
	]

# Hook mở rộng giữa các phân hệ (ADR-001, FEAT-018 D9)
# ---------------
# M2 đóng gói gọi tracecore.core.extension.run("<hook>", …) và không import M1/M8:
#  - context:   (ctx) -> dict gộp vào ngữ cảnh T4 (BOM, nhắc bảo dưỡng, mức dùng cơ số)
#  - prechecks: (ctx) -> Block | None, chạy trước kiểm tra bảo dưỡng (cơ số)
#  - checks:    (ctx) -> Block | None (bảo dưỡng)
#  - after:     (pack_doc, ctx) -> None, chạy sau khi sinh Cycle ID (cập nhật bộ đếm bảo dưỡng)
#  - release:   (ctx) -> None, sau khi mẻ giải phóng Đạt (FEAT-014 I16; +1 chu trình kể từ lần bảo dưỡng)

tracecore_pack_context = [
	"tracecore.instrument.bom.pack_context",
	"tracecore.instrument.maintenance.pack_context",
	"tracecore.par.check.pack_context",
]
tracecore_pack_prechecks = ["tracecore.par.check.check_pack"]
# FEAT-105, FR-M9-10.2: số chu trình còn lại khi quét bộ ở T1/T5/T7/T8; ctx {set_unit} -> dict | None
tracecore_cycles_remaining = ["tracecore.par.check.remaining_hook"]
# FEAT-037, FR-M4-03.1: chứng chỉ bắt buộc của năng lực trạm còn thiếu/hết hạn khi đăng nhập trạm (core không import hr)
tracecore_competency_missing_certificates = ["tracecore.hr.competency.missing_certificate_types"]
tracecore_pack_checks = ["tracecore.instrument.maintenance.check_pack"]
tracecore_after_cycle_id = [
	"tracecore.instrument.maintenance.apply_pack",
	# FEAT-032: Cycle ID sinh dưới ghi đè cơ số trừ một chu trình của ghi đè (A-18 Q9)
	"tracecore.par.override.consume",
]
# M2 (FEAT-023) gọi ĐÚNG MỘT LẦN cho mỗi lần giải phóng Đạt: (ctx {set_unit, set_type, bom_version, cycle_id}) -> None,
# +1 bộ đếm bảo dưỡng. cycle_id bắt buộc theo hợp đồng: cùng cycle_id gọi lại không đếm thêm (last_release_cycle);
# thiếu cycle_id thì không chống trùng.
tracecore_after_release = [
	"tracecore.instrument.maintenance.on_set_released",
	"tracecore.par.alerts.on_set_released",  # FEAT-105 T6: bộ sắp hết cơ số → chuông PDA R02 (chạy sau step_gate.count_cycle)
]
# core.step_gate.start_cycle (FEAT-015 S3): (ctx {set_unit, set_type, cycle_no, on}) -> int | None, phiên bản BOM ghim
# cho chu trình mới (số nguyên đầu tiên được ghi vào Set Unit.cycle_bom_version; không có → 0)
tracecore_cycle_bom_version = ["tracecore.instrument.bom_versions.pin_cycle_version"]
# M2 tiếp nhận T1 (FEAT-019, A-32): (ctx {set_unit, set_type, on}) -> {bom_version, bom, tray_images}, BOM + ảnh áp dụng
# tại ngày tiếp nhận (cùng phiên bản `tracecore_cycle_bom_version` sẽ ghim); M2 không import M1
tracecore_receipt_context = ["tracecore.instrument.bom.receipt_context"]
# M2 (FEAT-019, A-33) gọi sau khi R02 tiếp nhận cưỡng bức một bộ: (ctx {receipt, set_unit, reason, by}) -> None.
# FEAT-030 đăng ký để tự tạo NC (FR-M2-02.2).
tracecore_after_force_receive = []
# core.step_gate gọi sau mỗi lần Set Unit.status thực sự đổi (FEAT-016, A-13 G13): (payload {set_unit, old_status,
# new_status, event, client_ts, ref_doctype, ref_name}) -> None.
# FEAT-017 (A-38 e): bộ mượn trả hãng → M2 hủy gói còn trong kho của chu trình hiện hành.
tracecore_after_set_status = ["tracecore.reprocessing.storage.on_set_status"]
# M1 trả bộ mượn thiếu dụng cụ (FEAT-017, A-38 e): (ctx {loaner, set_unit, missing[{instrument, name, qty}], note})
# -> tên Incident CAPA; M2 tạo NC Missing Instrument (M1 không import M2).
tracecore_loaner_returned = ["tracecore.reprocessing.incidents.on_loaner_returned"]
# M10 phân loại sai (FEAT-047, A-60 W3): (ctx {container, waste_type, department, employee, station, note}) -> tên NC.
tracecore_waste_nc = ["tracecore.reprocessing.incidents.on_waste_nc"]
# M10 sự cố phơi nhiễm vật sắc nhọn (FEAT-071, FR-M10-06.1, FR-M16-02, A-137): (incident doc) -> tên Occupational
# Exposure; M16 tạo hồ sơ, gọi lại cùng sự cố không tạo trùng (BRU-OCC-002). Incident CAPA không import M16.
tracecore_exposure_incident = ["tracecore.occupational_safety.exposure.from_incident"]
# M10 ghi sổ / hủy phiếu bàn giao (FEAT-049, A-62): (doc) -> tên Cost Entry | None; M7 lập chi phí thuê ngoài, M10 không import M7
tracecore_after_waste_handover = ["tracecore.costing.from_waste.on_handover"]
tracecore_after_waste_handover_cancel = ["tracecore.costing.from_waste.on_handover_cancel"]
# M1 cấp Set ID (FEAT-016, A-13 G5): (ctx {set_type}) -> {value, source} | None, cơ số tối đa nguồn của loại bộ;
# M8 trả Par Level riêng của loại bộ, nếu không thì cơ số thấp nhất của dụng cụ trong BOM (không import chéo M1 ↔ M8).
tracecore_set_type_cap = ["tracecore.par.config.set_type_cap"]
# M1 đọc cơ số tái xử lý hiệu lực của dụng cụ (FEAT-105, FR-M8-01.5): (ctx {codes}) -> {mã: {value, source}};
# M8 trả cơ số riêng, nếu chưa có thì Par Level của nhóm dụng cụ (không import chéo M1 ↔ M8).
tracecore_instrument_limits = ["tracecore.par.config.instrument_limits_hook"]
# M2 (FEAT-021) gọi khi lô rửa đóng: (ctx {batch, equipment, program, sets, chemicals, result}) -> None.
#  - wash_complete: sau khi kết luận Đạt (FEAT-042 trừ hóa chất theo định mức, FEAT-046 chi phí lô)
#  - wash_failed:   sau khi kết luận Không đạt (FEAT-030 tự tạo NC)
tracecore_after_wash_complete = [
	"tracecore.inventory.consume.on_wash_complete",
	# FEAT-046: chi phí lô rửa
	"tracecore.costing.sheet.on_wash_complete",
]
tracecore_after_wash_failed = ["tracecore.reprocessing.incidents.on_wash_failed"]
# lô giặt hoàn tất (FEAT-034, A-50): M6 trừ hóa chất, M7 tính chi phí/kg; M3 không import hai module này
tracecore_after_laundry_complete = [
	"tracecore.inventory.consume.on_laundry_complete",
	"tracecore.costing.from_laundry.on_laundry_complete",
]
# M2 (FEAT-026, A-17 C5) gọi khi cấp phát T7: (ctx {department, set_type, stock, adding}) -> dict, so tồn khoa + số
# gói cấp với cơ số khoa (Par Level Department Stock); không hàm nào trả dict → coi như khoa chưa cấu hình cơ số
tracecore_issue_par_check = ["tracecore.par.stock.issue_par"]
# M8 (FEAT-105 T4, FR-M8-05.1) hỏi M2, không import: gói đang cấp cho khoa (tồn khoa C4) và khoa nhận phiếu gần nhất
#  - department_issued_packs: (set_type) -> [{department, set_type, pack, set_unit}]
#  - last_issue_department:   (set_units) -> {set_unit: department}
tracecore_department_issued_packs = ["tracecore.reprocessing.issuing.issued_packs"]
tracecore_last_issue_department = ["tracecore.reprocessing.issuing.last_issue_departments"]
# M2 T5 nạp mẻ (FEAT-022, UC-09):
#  - load_equipment_checks: (equipment) -> Block | None, điều kiện chọn máy tiệt khuẩn (FEAT-040: test ngày, kiểm định)
#  - after_load_complete:   (ctx) sau khi Hoàn thành nạp (ctx: load, equipment, program, packs, sets)
# M5 (FEAT-040): test hằng ngày và kiểm định chặn tạo mẻ/lô; M2 không import M5
tracecore_load_equipment_checks = ["tracecore.equipment.daily_test.equipment_block"]
#  - wash_equipment_checks: (equipment) -> Block | None, như load_equipment_checks cho máy rửa (T2)
tracecore_wash_equipment_checks = ["tracecore.equipment.daily_test.equipment_block"]
# FEAT-052 A-71: lô hóa chất khai trên máy; hạ mức TB-002 mở ngay máy đã khóa; chứng chỉ sắp hết hạn khi đăng nhập trạm
tracecore_equipment_chemical_lots = ["tracecore.equipment.chemical_lots.default_rows"]
tracecore_error_rules_changed = ["tracecore.equipment.maintenance.release_downgraded"]
tracecore_competency_expiring_certificates = ["tracecore.hr.competency.expiring_certificates"]
#  - load_daily_indicator: (equipment, indicator, on) -> dict | None, chỉ thị của mẻ lấy từ test hằng ngày của máy trong
#    ngày chạy mẻ (A-23: Bowie-Dick không nhập lại ở T5b)
tracecore_load_daily_indicator = ["tracecore.equipment.daily_test.load_indicator"]
#  - load_optional_indicators: (equipment) -> [indicator], chỉ thị không bắt buộc để giải phóng mẻ vì máy ngoài diện test
#    hằng ngày (A-70)
tracecore_load_optional_indicators = ["tracecore.equipment.daily_test.optional_indicators"]
# M5 (FEAT-039, A-43 M8) gọi khi lưu hồ sơ sự cố thiết bị: (equipment, record) -> [{load_doctype, load}], M2 đánh dấu mẻ/lô
# chưa dỡ trên máy `needs_review` và trả danh sách để ghi vào hồ sơ (FR-M5-04.2); M5 không import M2
tracecore_equipment_incident = ["tracecore.reprocessing.equipment_incident.flag_open_on"]
# M5 (FEAT-039) gọi sau khi ghi sổ hồ sơ bảo trì: (record) -> None; M7 lập Cost Entry Nháp từ chi phí hồ sơ (FEAT-044,
# A-47 C9, FR-M5-04.3); M5 không import M7
tracecore_after_maintenance_submit = ["tracecore.costing.from_maintenance.on_maintenance_submit"]
tracecore_after_load_complete = []
# M2 T5b dỡ mẻ và giải phóng (FEAT-023, UC-10); ctx là dict, mọi hook chạy trong cùng transaction:
#  - after_release:       (ctx {set_unit, set_type, bom_version, cycle_id}) mỗi bộ khi giải phóng Đạt (đã khai báo ở trên)
#  - after_load_release:  (ctx {load, equipment, program, sets, packs}) sau khi mẻ giải phóng (FEAT-042 tiêu hao, FEAT-046 chi phí)
#  - after_load_failed:   (ctx {load, equipment, program, sets, redo_from}) mẻ Không đạt (FEAT-030 NC)
#  - bi_positive:         (ctx {load, equipment, packs[{cycle_id, set_unit, status}]}) BI dương tính (FEAT-029 thu hồi, FEAT-010 thông báo)
tracecore_after_load_release = [
	"tracecore.inventory.consume.on_load_release",
	# FEAT-046 (A-53 h): Cost Sheet mẻ, job sau commit
	"tracecore.costing.sheet.on_load_release",
]
tracecore_after_load_failed = [
	"tracecore.reprocessing.incidents.on_load_failed",
	# FEAT-029: chỉ lập lệnh khi mẻ có gói đã giải phóng trở đi (sau NC để lệnh dùng lại NC của mẻ)
	"tracecore.reprocessing.recall.on_load_failed",
	# FEAT-046 (FR-M7-05.1): mẻ Không đạt vẫn ghi chi phí, tính vào chi phí chất lượng
	"tracecore.costing.sheet.on_load_failed",
]
tracecore_bi_positive = ["tracecore.reprocessing.recall.on_bi_positive"]
# R02 hủy lô rửa / mẻ nhập sai (A-112 D10, D11; reprocessing.run_cancel), cùng transaction, trước khi đóng chứng từ:
#  - wash_cancel:    (ctx {batch, equipment, program, sets, reason}) M6 hủy phiếu xuất, M7 hủy Cost Sheet
#  - load_cancel:    (ctx {load, equipment, program, packs, reason}) như trên
#  - release_cancel: (ctx {set_unit, cycle_id}) mỗi bộ của mẻ đã giải phóng: M1 trừ lại bộ đếm bảo dưỡng
tracecore_after_wash_cancel = [
	"tracecore.inventory.consume.on_wash_cancel",
	"tracecore.costing.sheet.on_wash_cancel",
]
tracecore_after_load_cancel = [
	"tracecore.inventory.consume.on_load_cancel",
	"tracecore.costing.sheet.on_load_cancel",
]
tracecore_after_release_cancel = ["tracecore.instrument.maintenance.on_release_cancelled"]
# M5 test đầu ngày ghi kết quả (A-111 D2): ctx {daily_test, equipment, lot}; M6 trừ vật tư đã xác nhận lúc Bắt đầu test
tracecore_after_daily_test_record = ["tracecore.inventory.consume.on_daily_test_record"]
# A-113 (FEAT-056): hàm tính chỉ số KSNK của module M11-M17 — mỗi hàm trả {source_method: hàm(period, department)}
# (core.indicators); engine M9 gọi khi khóa kỳ. Các module đăng ký ở FEAT của mình.
tracecore_ic_indicators = [
	# FEAT-058 (A-133 Q4, FR-M11-07.1): tỷ lệ văn bản nội bộ còn hạn rà soát
	"tracecore.infection_program.procedure_documents.register",
	"tracecore.compliance_audit.indicators.register",  # FEAT-060: tỷ lệ phiếu giám sát Đạt
	# FEAT-059: tỷ lệ đào tạo KSNK cơ bản, chuyên trách/Hội đồng/mạng lưới, sinh viên thực tập (FR-M11-09..11)
	"tracecore.infection_program.training.register",
	# FEAT-071: báo phơi nhiễm đúng hạn, hoàn thành theo dõi, bao phủ tiêm chủng
	"tracecore.occupational_safety.indicators.register",
	# FEAT-066 (A-142): lít dung dịch VST nhanh / 1.000 ngày nằm viện (FR-M12-12)
	"tracecore.compliance_audit.chemicals.register_indicators",
	# FEAT-063 (A-144 d): tỷ suất NKBV, VAP, CLABSI, CAUTI / 1.000 ngày; tỷ lệ sử dụng thiết bị (FR-M13-10)
	"tracecore.hai_surveillance.indicators.register",
	# FEAT-068 (FR-M14-07, QĐ 38): tỷ lệ khoa lâm sàng có ≥ 1 phòng cách ly đạt
	"tracecore.microbiology.indicators.register",
	# FEAT-064 (A-147 h): tỷ lệ NKVM, tỷ lệ có KSDP, tỷ lệ KSDP đúng thời điểm (FR-M13-09)
	"tracecore.hai_surveillance.ssi_indicators.register",
	# FEAT-070 (FR-M15-02, FR-M15-06, QĐ 38): vệ sinh bề mặt khu nguy cơ cao, mẫu môi trường Đạt, thông khí/nước đúng hạn
	"tracecore.environmental_hygiene.indicators.register",
	# FEAT-072 (A-149): số dự án cải tiến hoàn thành/năm (FR-M11-12.1); tỷ lệ hiện mắc điều tra cắt ngang (FR-M13-14)
	"tracecore.infection_program.improvement.register_indicators",
	"tracecore.hai_surveillance.prevalence.register",
]
# FEAT-073 (FR-M17-02): tỷ lệ người chế biến thực phẩm Đủ sức khỏe và còn hạn khám
tracecore_ic_indicators += ["tracecore.food_safety.indicators.register"]
# A-131 (FEAT-056): số việc chờ trên rail màn quản lý KSNK — mỗi hàm nhận user, trả {slug màn: số} (ui.ksnk)
tracecore_ksnk_badges = [
	# FEAT-057: số thành phần cơ cấu KSNK còn thiếu (SCR-47)
	"tracecore.infection_program.structure.badges",
	# FEAT-058: hoạt động kế hoạch quá hạn + văn bản cần rà soát (SCR-48)
	"tracecore.infection_program.annual_plan.badges",
	"tracecore.compliance_audit.nc.badges",  # FEAT-060: phiếu chờ quyết định NC
	# FEAT-067: chủng đa kháng có thông báo chưa đọc của người dùng (SCR-59)
	"tracecore.microbiology.alerts.badges",
	# FEAT-071: số hồ sơ phơi nhiễm mới chờ xử trí (SCR-64)
	"tracecore.occupational_safety.exposure.badges",
	# FEAT-066: hóa chất chờ chọn nguồn + giấy phép thuê ngoài đã hết hạn (SCR-54)
	"tracecore.compliance_audit.chemicals.badges",
	# FEAT-063: số ca NKBV Nghi ngờ chờ xác định (SCR-56)
	"tracecore.hai_surveillance.cases.badges",
	# FEAT-064: lần theo dõi NKVM sau ra viện đến hạn/quá hạn (SCR-57)
	"tracecore.hai_surveillance.ssi.badges",
	# FEAT-070: mẫu môi trường chờ quyết định NC + vùng chờ lấy mẫu lại (SCR-62)
	"tracecore.environmental_hygiene.samples.badges",
	# FEAT-069: cảnh báo cụm ca chờ xem xét + khai báo bệnh truyền nhiễm quá hạn (SCR-61)
	"tracecore.microbiology.clusters.badges",
]
# FEAT-073: người chế biến quá hạn khám + sự cố ngộ độc chờ quyết định NC/ổ dịch (SCR-65)
tracecore_ksnk_badges += ["tracecore.food_safety.dashboard.badges"]
# FEAT-095 (A-153): điểm nước thải đang cờ vượt chuẩn + kỳ quan trắc quá hạn (SCR-67)
tracecore_ksnk_badges += ["tracecore.environmental_hygiene.wastewater.badges"]
# FEAT-065 (A-145 Q3): việc cần xử lý của bảng chỉ số KSNK (SCR-66) và Cổng khoa — mỗi hàm nhận (user, department; trống
# = toàn viện), trả [{key, severity error/warn/info, title, count, detail, link}] (admin_reports.ic_board.todos).
# FEAT-068 đăng ký cách ly đang mở, FEAT-063 cảnh báo cụm ca.
tracecore_ksnk_todos = [
	"tracecore.hai_surveillance.todos.todos",  # mẫu số ngày thiếu
	"tracecore.compliance_audit.todos.todos",  # phiếu theo lịch còn thiếu kỳ này
	"tracecore.infection_program.todos.todos",  # hoạt động kế hoạch quá hạn
	"tracecore.occupational_safety.todos.todos",  # bước theo dõi phơi nhiễm đến hạn (chỉ đếm)
	"tracecore.admin_reports.council_report.todos",  # báo cáo Hội đồng mới nhất
	"tracecore.microbiology.clusters.todos",  # FEAT-069: cảnh báo cụm ca, khai báo chưa xong của khoa
]
# FEAT-065 (A-145 Q1, D8): dòng tự động của tự đánh giá QĐ 38 — mỗi hàm trả {check_method: fn(year) -> {status, source_ref}}
# (admin_reports.self_assessment); FEAT-068 đăng ký `isolation_rooms`.
tracecore_ic_self_checks = [
	"tracecore.infection_program.self_checks.register",
	"tracecore.compliance_audit.self_checks.register",
	"tracecore.hai_surveillance.self_checks.register",
	"tracecore.microbiology.self_checks.register",
	# FEAT-072 (A-149 Q4): QD38-QI — năm có ≥ 1 dự án cải tiến hoàn thành
	"tracecore.infection_program.improvement.register_self_checks",
]
# FEAT-067 (A-136; FR-M14-04): chủng đa kháng mới vừa ghi — (isolate Document); M13 đăng ký gắn nhãn ở FEAT-063
tracecore_mdro_detected = []
# FEAT-063 (A-144 h): cộng nhãn đa kháng vào ca NKBV cùng người bệnh
tracecore_mdro_detected += ["tracecore.hai_surveillance.cases.on_mdro_detected"]
# FEAT-060 (A-134 c, FR-M12-09): R01/R11 mở NC từ phiếu giám sát → M2 tạo Incident Compliance; ctx {session,
# department, description}, trả tên Incident
tracecore_compliance_nc = ["tracecore.reprocessing.incidents.on_compliance_nc"]
# FEAT-070 (A-148 d, FR-M15-04): R01/R11 mở NC từ mẫu môi trường Không đạt → M2 tạo Incident Environment; ctx {sample,
# department, description}, trả tên Incident
tracecore_environment_nc = ["tracecore.reprocessing.incidents.on_environment_nc"]
# FEAT-069 (A-150 Q3, FR-M14-09): hành động kiểm soát ổ dịch → M2 tạo Incident Outbreak Control (một NC/ổ dịch) và thêm
# CAPA Action; ctx {outbreak, department, description, action: {description, responsible, due_date}}, trả tên Incident
tracecore_outbreak_nc = ["tracecore.reprocessing.incidents.on_outbreak_nc"]
# FEAT-073 (A-151, FR-M17-04): R01/R11 mở NC từ sự cố nghi ngộ độc thực phẩm → M2 tạo Incident Food Safety; ctx {event,
# department, description}, trả tên Incident (M17 không import M2)
tracecore_food_safety_nc = ["tracecore.reprocessing.incidents.on_food_safety_nc"]
# merge FEAT-069 + FEAT-073 (A-151 Q1): SCR-61 điền sẵn form mở ổ dịch từ sự cố nghi ngộ độc thực phẩm (M14 không import M17)
tracecore_outbreak_source_prefill = ["tracecore.food_safety.events.outbreak_source_prefill"]
# core.importer (FEAT-011, A-41): mỗi hàm trả list `importer.ImportKind` (loại import danh mục từ Excel của module)
tracecore_import_kinds = [
	"tracecore.admin_reports.imports.import_kinds",
	"tracecore.instrument.imports.import_kinds",
	"tracecore.equipment.imports.import_kinds",
	"tracecore.inventory.imports.import_kinds",
	"tracecore.par.imports.import_kinds",
	# FEAT-067: kết quả nuôi cấy và kháng sinh đồ (WHONET/CSV) qua Import Mapping Profile
	"tracecore.microbiology.imports.import_kinds",
	# FEAT-062: mẫu số ngày theo khoa xuất từ HIS (upsert, A-141 Q2)
	"tracecore.hai_surveillance.imports.import_kinds",
	# FEAT-066 (A-142): hóa chất KSNK từ file khoa Dược qua Import Mapping Profile
	"tracecore.compliance_audit.chemical_import.import_kinds",
]
# FEAT-064 (A-147 i): danh sách phẫu thuật xuất từ HIS/phòng mổ qua Import Mapping Profile
tracecore_import_kinds += ["tracecore.hai_surveillance.ssi_imports.import_kinds"]
# FEAT-064 (A-147 Q1, j): loại báo cáo xuất theo Report Export Profile (core.exporter) — mỗi hàm trả list ExportKind
tracecore_export_kinds = ["tracecore.hai_surveillance.exports.export_kinds"]
# FEAT-074 (A-152): phần của gói hồ sơ KSNK cho đoàn kiểm tra (core.dossier) — mỗi hàm trả list DossierSection; M9 gom,
# không import M11-M16. M17 (FEAT-073) đăng ký thêm khi có.
tracecore_ic_dossier_sections = [
	"tracecore.admin_reports.ic_dossier.register",
	"tracecore.infection_program.dossier.register",
	"tracecore.compliance_audit.dossier.register",
	"tracecore.hai_surveillance.dossier.register",
	"tracecore.microbiology.dossier.register",
	"tracecore.environmental_hygiene.dossier.register",
	"tracecore.occupational_safety.dossier.register",
]
# core.sync (FEAT-009, A-40 Q2) gọi khi phát lại offline bị từ chối: (Sync Conflict doc) -> tên Incident NC
tracecore_after_sync_conflict = ["tracecore.reprocessing.incidents.on_sync_conflict"]
# M2 (FEAT-020, A-35) kiểm đếm tại T3:
#  - assembly_context: (ctx {set_unit, set_type, station, receipt_notes}) -> dict gộp vào ngữ cảnh T3 (BOM + ảnh từ M1,
#                      mức dùng cơ số từ M8; khóa receipt_notes do FEAT-019 đóng góp)
#  - assembly_nc:      (ctx {assembly, set_unit, kind, items}) -> None, khi bản nháp lần đầu có dòng thiếu hoặc quét
#                      dụng cụ lạ (FEAT-030 tạo Incident CAPA thật, idempotent theo assembly)
#  - after_assembly:   (ctx {assembly, set_unit, result, branch, branch_reason, station, shortage, damaged}) -> None,
#                      sau khi ghi sổ (dụng cụ hỏng sang Sửa chữa/Thanh lý ở M1/FEAT-032)
tracecore_assembly_context = [
	"tracecore.instrument.bom.pack_context",
	"tracecore.par.check.pack_context",
]
tracecore_assembly_nc = ["tracecore.reprocessing.incidents.on_assembly_nc"]
tracecore_after_assembly = []

# Scheduled Tasks
# ---------------

scheduler_events = {
	"cron": {
		# FEAT-105 T3, FR-M8-05: so tồn kho vô khuẩn với cơ số min/max từng loại bộ; không báo lặp khi cảnh báo đang mở
		"0 * * * *": ["tracecore.par.sterile.run_hourly"],
		# A-114: bỏ cron gửi ZPL `print_server.dispatch_pending`; nhãn in ra PDF qua hộp thoại In của trình duyệt
		# FEAT-010, FR-M9-10.1, UC-38 E1/E3: gửi lại email/SMS lỗi (tối đa 3 lần), leo thang thông báo khẩn chưa đọc
		"*/5 * * * *": [
			"tracecore.core.notification.retry_failed",
			"tracecore.core.notification.escalate_unread",
		],
		# FEAT-029, UC-14 E3: lệnh thu hồi chưa xác nhận quá 2 giờ → nhắc khoa và R01
		"*/15 * * * *": [
			"tracecore.reprocessing.recall.remind_pending",
			# FEAT-008, FR-M9-04.2: khu theo dõi chưa có lần đo môi trường trước mốc giờ nhắc → nhắc R02
			"tracecore.admin_reports.environment.remind_missing",
			# FEAT-048, FR-M10-03.2-.4: nhiệt độ kho lạnh và hạn lưu chất thải
			"tracecore.waste.storage.run_checks",
			# FEAT-062, FR-M13-03, FR-M12-07.2: nhắc mẫu số thiếu và gói dự phòng chưa chấm sau giờ cấu hình
			"tracecore.hai_surveillance.reminders.run",
			# FEAT-064 (A-147 l): lần theo dõi NKVM sau ra viện đến hạn → R11, một lần mỗi ngày
			"tracecore.hai_surveillance.ssi.remind",
			# FEAT-069 (FR-M14-10, A-150 Q6): nhắc khai báo bệnh truyền nhiễm nửa hạn, quá hạn, rồi mỗi ngày
			"tracecore.microbiology.notifiable.remind",
			# FEAT-106 (A-167 P8, FR-M2-26.6/.7): phiếu yêu cầu tiệt trùng Gấp quá hạn → R02 (một lần mỗi phiếu)
			"tracecore.reprocessing.dirty_return.run_overdue",
		],
		# FEAT-043, FR-M6-06: 06:00 cảnh báo tồn dưới tối thiểu và lô sắp hết hạn (email R09)
		"0 6 * * *": ["tracecore.inventory.alerts.run_daily"],
		# FEAT-065 (FR-M9-25, A-145 D6): 07:00 ngày làm việc thứ N → báo cáo Hội đồng KSNK kỳ tháng trước
		"0 7 * * *": ["tracecore.admin_reports.council_report.run_daily"],
		# 00:00 giờ hệ thống (Asia/Ho_Chi_Minh): một khóa cron nên mọi việc nửa đêm nằm chung một danh sách
		"0 0 * * *": [
			# FEAT-015 S2: kích hoạt phiên bản BOM đã lên lịch
			"tracecore.instrument.bom_versions.roll_effective_versions",
			# FEAT-025, FR-M2-14: gói trong kho vô khuẩn quá hạn (hết ngày `expiry`) → Hết hiệu lực, bộ Chờ tiếp nhận
			"tracecore.reprocessing.storage.run_expiry",
			# FEAT-032, FR-M8-04.2: ghi đè cơ số quá thời hạn → Hết hiệu lực
			"tracecore.par.override.expire_overdue",
			# FEAT-039, FR-M5-03.1: máy Sẵn sàng quá hạn kiểm định/hiệu chuẩn → Khóa, báo R02 và R10
			"tracecore.equipment.maintenance.lock_overdue",
			# FEAT-036, FR-M4-02.1/.2, FR-M4-01.4: chứng chỉ hết hạn, nhắc 60/30/7 ngày, khám sức khỏe, tiêm chủng
			"tracecore.hr.reminders.run_daily",
			# FEAT-035, FR-M3-06.1: đồ vải chênh lệch tháng > 5 % hoặc tồn khoa dưới tối thiểu → báo R02
			"tracecore.linen.reconcile.run_daily",
			# FEAT-126 (A-177, FR-M3-15): đồ vải RFID không được đọc quá số ngày cài đặt → Nghi thất lạc, báo R02
			"tracecore.linen.rfid.run_missing",
		],
	},
	"daily": [
		"tracecore.core.idempotency.purge_expired",
		# FEAT-039, FR-M5-03: nhắc R02 và R10 trước 30 và 7 ngày khi hồ sơ bảo trì/kiểm định/hiệu chuẩn đến hạn
		"tracecore.equipment.maintenance.remind_due",
		# FEAT-049, FR-M10-05.2, .3: giấy phép/hợp đồng đơn vị xử lý 60/30/7 ngày, chứng từ CTNH chờ quá 7 ngày
		"tracecore.waste.vendors.run_daily",
		# FEAT-050, FR-M10-06.2: khoa phân loại sai lặp lại → báo R01
		"tracecore.waste.analysis.run_daily",
		# FEAT-030, FR-M2-22.1: nhắc hành động CAPA quá hạn (người phụ trách + R02)
		"tracecore.reprocessing.incidents.remind_overdue",
		# FEAT-017, FR-M1-07.4: bộ mượn quá ngày trả → nhắc R02 mỗi ngày
		"tracecore.instrument.loaner.remind_overdue",
		# FEAT-058, FR-M11-05, FR-M11-07, FR-M11-08: hoạt động kế hoạch, kết luận họp tới hạn/quá hạn; văn bản cần rà soát
		"tracecore.infection_program.reminders.run_daily",
		# FEAT-060, FR-M12-03: giao việc giám sát ngày đầu kỳ, nhắc khoa chưa đạt mục tiêu tuần cuối kỳ
		"tracecore.compliance_audit.schedule.run_daily",
		# FEAT-071, FR-M16-04.1, 07, 08, NFR-PRIV-02: nhắc mốc theo dõi phơi nhiễm, tiêm chủng, thuốc dự phòng, xóa định danh
		"tracecore.occupational_safety.jobs.run_daily",
		# FEAT-066, FR-M12-13: giấy phép đơn vị thuê ngoài 60/30/7 ngày, hết hạn; đơn vị chưa giám sát trong quý
		"tracecore.compliance_audit.vendors.run_daily",
		# FEAT-063, NFR-PRIV-02 (A-144 Q3): xóa định danh ca NKBV, đợt thiết bị quá thời hạn lưu
		"tracecore.hai_surveillance.retention.run",
		# FEAT-064 (FR-M13-08, 08.1): ca hết cửa sổ theo dõi → Không NKVM / Mất theo dõi
		"tracecore.hai_surveillance.ssi.run_daily",
		# FEAT-070, FR-M15-05, .1, FR-M15-06: giao việc lấy mẫu đến kỳ, nhắc R01 mẫu quá hạn 7 ngày, nhắc hạ tầng trước 7 ngày
		"tracecore.environmental_hygiene.plans.run_daily",
		"tracecore.environmental_hygiene.audits.run_daily",
		# FEAT-069 (FR-M13-13, A-150 Q2): đếm cụm ca theo ngưỡng, cảnh báo R01, R11
		"tracecore.microbiology.clusters.run_daily",
		# FEAT-073, FR-M17-02: nhắc R11 hạn khám sức khỏe người chế biến còn 30 ngày / quá hạn
		"tracecore.food_safety.handlers.run_daily",
		# FEAT-095, FR-M15-09.1 (A-153): nhắc kỳ quan trắc nước thải đến hạn (15 ngày) / quá hạn, mỗi điểm mỗi kỳ một lần
		"tracecore.environmental_hygiene.wastewater_schedule.run_daily",
	],
	"monthly": [
		# FEAT-032, FR-M8-04.3: báo R01 báo cáo ghi đè tháng trước
		"tracecore.par.override.notify_monthly_report",
	],
}

on_login = "tracecore.core.account.on_login"
override_whitelisted_methods = {
	"frappe.core.doctype.user.user.update_password": "tracecore.core.account.update_web_password",
	"frappe.core.doctype.user.user.reset_password": "tracecore.core.account.reject_email_reset",
}

# scheduler_events = {
# 	"all": [
# 		"tracecore.tasks.all"
# 	],
# 	"daily": [
# 		"tracecore.tasks.daily"
# 	],
# 	"hourly": [
# 		"tracecore.tasks.hourly"
# 	],
# 	"weekly": [
# 		"tracecore.tasks.weekly"
# 	],
# 	"monthly": [
# 		"tracecore.tasks.monthly"
# 	],
# }

# Testing
# -------

before_tests = "tracecore.setup.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "tracecore.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "tracecore.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# Audit Log (lịch sử) và Code Registry (sổ mã, mã bị vô hiệu chứ không xóa) không phải giao dịch: không chặn R10 xóa
# danh mục chưa dùng (FEAT-004, A-37 d, FR-M9-16)
ignore_links_on_delete = ["Audit Log", "Code Registry"]

# Request Events
# ----------------
# before_request = ["tracecore.utils.before_request"]
# after_request = ["tracecore.utils.after_request"]

# Job Events
# ----------
# before_job = ["tracecore.utils.before_job"]
# after_job = ["tracecore.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"tracecore.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
