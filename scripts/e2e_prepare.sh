#!/usr/bin/env bash
# Chuẩn bị một site DEV/TEST cho e2e kiosk (KHÔNG dùng cho production):
#   1. Hoàn tất Setup Wizard ERPNext bằng dữ liệu test (Desk ép user về Setup Wizard nếu chưa xong)
#   2. Định dạng Việt Nam (System Settings)
#   3. User trạm cho smoke FEAT-001 (trạm tra cứu chung TR-090 không gán bước, devdata.ensure_smoke_station, vì các trạm bước T1..T7
#      dần có màn riêng) và user trạm T4 (TR-004); mật khẩu ngẫu nhiên
#      lưu trong file quyền 600
#      và user Desk TC R10 (r10-e2e@…, mật khẩu ngẫu nhiên riêng, khác mật khẩu kiosk) cho tests_e2e/test_desk_admin.py
#   4. Set Unit demo để quét (smoke) và dữ liệu demo T4 (devdata.ensure_t4_demo: bộ hấp/plasma/gate-fail,
#      lô chỉ thị, mã cuộn nhãn, máy in)
# Kết quả ghi vào $TC_E2E_ENV (mặc định ~/.tracecore-e2e.env): TC_E2E_USER, TC_E2E_PASSWORD, TC_E2E_SET_ID,
# TC_E2E_STATION/CARD_ID/EMPLOYEE (smoke), TC_E2E_R10_USER/PASSWORD và TC_E2E_T4_USER/PASSWORD/STATION/CARD_ID/EMPLOYEE
# + TC_E2E_T4_SECOND_STATION và TC_E2E_T4_<khóa của ensure_t4_demo>.
# Employee/card/competency demo được dùng lại; không tạo PIN cố định. Site phải bật developer_mode hoặc allow_tests.
# OTP App seed ngẫu nhiên riêng cho mỗi user demo chỉ ghi vào file env quyền 600; browser hoàn tất 2FA thật.
#   5. Máy và chương trình demo thiết bị (devdata.ensure_equipment_demo, FEAT-038) → TC_E2E_EQ_<khóa> cho tests_e2e/test_desk_equipment.py
#   6. In nhãn QR đối tượng (devdata.ensure_codes_demo, FEAT-005): máy in mạng demo tại TR-001, host 127.0.0.1, cổng
#      $TC_E2E_CODES_PRINTER_PORT (mặc định 19101; tests_e2e dựng socket TCP giả ở cổng này, worker của bench gửi ZPL tới)
#      và user r10-codes-e2e@… (TC R10 + Stock User: R10 không đọc được Item của ERPNext nên người cấp mã cuộn cần thêm
#      một role kho; cùng mật khẩu với user R10) → TC_E2E_CODES_USER/PASSWORD + TC_E2E_CODES_<khóa> cho
#      tests_e2e/test_desk_codes.py. Lệnh in đi đường server: cần worker (bench start / bench worker) đang chạy.
#      Bật `tracecore_allow_local_printers` trong site_config của site này (sau chốt chặn site test): core.print_server
#      (lúc gửi) từ chối máy in IP loopback nếu không có cờ này. CI dùng chính script này nên cũng có cờ.
#   7. Danh mục dụng cụ Desk (devdata.ensure_instrument_demo, FEAT-014): nhóm có ngưỡng, dụng cụ đủ dữ liệu có ảnh trong
#      BOM hiện hành của hai loại bộ demo (hấp/plasma, mỗi loại một bộ qua T1-T3 để mở ở T4), dụng cụ thiếu cơ số, dụng
#      cụ để ngừng sử dụng, dụng cụ để cấp mã GIAI; user r02-instr-e2e@… (TC R02, cùng mật khẩu với user R10)
#      → TC_E2E_INSTR_USER/PASSWORD + TC_E2E_INSTR_<khóa> cho tests_e2e/test_desk_instrument.py. Ngừng sử dụng và cấp
#      mã GIAI là một chiều: chạy lại script này trước mỗi lần chạy test đó (dụng cụ đã dùng được thay bằng dụng cụ mới).
#   8. Vật tư tiêu hao và nhập kho Desk (devdata.ensure_inventory_demo, FEAT-041): Company thử + kho, nhà cung cấp, bốn
#      vật tư mẫu (chỉ thị hóa học lớp 5, chỉ thị sinh học, bao gói, hóa chất) có tồn tối thiểu theo kho; user
#      r09-inv-e2e@… (TC R09, cùng mật khẩu với user R10) → TC_E2E_INV_USER/PASSWORD + TC_E2E_INV_<khóa> cho
#      tests_e2e/test_desk_inventory.py. Stock Entry và Item không xóa được: test tự sinh mã lô và số chứng từ duy nhất.
#   9. Loại bộ và BOM theo phiên bản Desk (devdata.ensure_set_type_demo, FEAT-015): loại gói có/không hạn lưu, dụng cụ hấp,
#      dụng cụ chỉ Plasma, dụng cụ đã ngừng sử dụng, loại bộ có phiên bản hiệu lực + đã lên lịch và ba ảnh bộ, bộ đang giữa
#      chu trình ghim phiên bản cũ, loại bộ để sửa BOM; user r02-settype-e2e@… (TC R02, cùng mật khẩu với user R10,
#      tạo qua ensure_desk_users có R10 tạm như các user Desk khác, OTP riêng)
#      → TC_E2E_SETTYPE_USER/PASSWORD/OTP_SECRET + TC_E2E_SETTYPE_<khóa> cho tests_e2e/test_desk_set_type.py.
#  10. Màn T2 lô rửa (devdata.ensure_t2_e2e_user + ensure_station_demo + ensure_t2_demo, FEAT-021): user kiosk
#      station-t2@… (TC R03, cùng mật khẩu kiosk, OTP riêng) có thẻ và năng lực tại $TC_E2E_T2_STATION (mặc định TR-002),
#      máy rửa, chương trình, lô hóa chất, 3 bộ đã qua T1, bộ chưa qua T1, bộ chờ rửa lại, một lô đang chạy
#      → TC_E2E_T2_USER/PASSWORD/STATION/CARD_ID/EMPLOYEE/OTP_SECRET + TC_E2E_T2_<khóa> (``sets`` nối bằng dấu phẩy)
#      cho tests_e2e/test_station_t2.py. Bộ demo bị tiêu thụ khi nạp lô: chạy lại script này trước mỗi lần chạy test đó.
#  11. Màn T6 kho vô khuẩn (devdata.ensure_t6_e2e_user + ensure_station_demo + ensure_t6_demo, FEAT-025): user kiosk
#      station-t6@… (TC R06, cùng mật khẩu kiosk, OTP riêng) có thẻ và năng lực tại $TC_E2E_T6_STATION (mặc định TR-006),
#      hai kệ KE-, gói đã giải phóng, gói chưa giải phóng, gói trong kho, gói sắp hết hạn
#      → TC_E2E_T6_USER/PASSWORD/STATION/CARD_ID/EMPLOYEE/OTP_SECRET + TC_E2E_T6_<khóa> cho tests_e2e/test_station_t6.py.
#      Gói demo bị tiêu thụ khi nhập kho/báo rách: chạy lại script này trước mỗi lần chạy test đó.
#  12. Màn T7 cấp phát (devdata.ensure_t7_e2e_user + ensure_station_demo + ensure_t7_demo, FEAT-026): user kiosk
#      station-t7@… (TC R06, cùng mật khẩu kiosk, OTP riêng) có thẻ và năng lực tại $TC_E2E_T7_STATION (mặc định TR-007),
#      user R02 duyệt vượt cơ số (thẻ + PIN), bốn khoa, nhân viên nhận, 8 gói trong kho, một gói chưa nhập kho
#      → TC_E2E_T7_USER/PASSWORD/STATION/CARD_ID/EMPLOYEE/OTP_SECRET + TC_E2E_T7_<khóa> cho tests_e2e/test_station_t7.py.
#      Gói demo bị cấp phát khi test chạy (và phiếu nháp cũ của khoa demo bị xóa): chạy lại script này trước mỗi lần chạy test đó.
#  12. Màn T5 nạp mẻ (devdata.ensure_t5_e2e_user + ensure_station_demo + ensure_t5_demo, FEAT-022): user kiosk
#      station-t5@… (TC R04 của khu sạch + TC R05, cùng mật khẩu kiosk, OTP riêng) có thẻ và năng lực tại $TC_E2E_T5_STATION
#      (mặc định TR-005), máy hấp (dung tích 12) và máy plasma, máy ngừng sử dụng, chương trình có tham số, 3 gói đã qua T4,
#      gói plasma, gói chưa qua T4, một mẻ đang chạy
#      → TC_E2E_T5_USER/PASSWORD/STATION/CARD_ID/EMPLOYEE/OTP_SECRET + TC_E2E_T5_<khóa> (``packs`` nối bằng dấu phẩy)
#      cho tests_e2e/test_station_t5.py. Gói demo bị tiêu thụ khi nạp mẻ: chạy lại script này trước mỗi lần chạy test đó.
#  12. Màn T3 kiểm đếm lắp ráp (devdata.ensure_t3_e2e_users + ensure_station_demo + ensure_t3_demo + ensure_t3_r02, FEAT-020):
#      user kiosk station-t3@… (TC R04, cùng mật khẩu kiosk, OTP riêng) có thẻ và năng lực tại $TC_E2E_T3_STATION (mặc định
#      TR-003); bộ đã qua T1-T2 để đếm đủ / đếm thiếu / rẽ nhánh, bộ chưa qua lô rửa; user R02 (r02-t3-e2e@…) có thẻ, năng
#      lực tại TR-003 và PIN 6 số ngẫu nhiên mới mỗi lần chạy
#      → TC_E2E_T3_USER/PASSWORD/STATION/CARD_ID/EMPLOYEE/OTP_SECRET + TC_E2E_T3_R02_CARD_ID/PIN + TC_E2E_T3_<khóa của
#      ensure_t3_demo> cho tests_e2e/test_station_t3.py. Bộ demo bị tiêu thụ khi đếm/ghi sổ: chạy lại script này trước mỗi lần
#      chạy test đó (cả tests_e2e/test_station_t4.py chạy sau nó).
#  12. Màn T1 tiếp nhận (devdata.ensure_t1_e2e_user + ensure_station_demo + ensure_t1_demo, FEAT-019): user kiosk
#      station-t1@… (TC R03, cùng mật khẩu kiosk, OTP riêng) có thẻ và năng lực tại $TC_E2E_T1_STATION (mặc định TR-001),
#      thẻ người giao thuộc khoa demo, 3 bộ Chờ tiếp nhận, bộ Mới tạo, 2 bộ cho PDA, bộ Vô khuẩn (bị từ chối), Set ID chưa cấp
#      → TC_E2E_T1_USER/PASSWORD/STATION/CARD_ID/EMPLOYEE/OTP_SECRET + TC_E2E_T1_<khóa> (``sets``, ``sets_pda`` nối bằng
#      dấu phẩy) cho tests_e2e/test_station_t1.py. Bộ demo bị tiêu thụ khi ghi sổ phiếu: chạy lại script này trước mỗi lần
#      chạy test đó.
# Bộ demo T4 bị tiêu thụ khi test đóng gói chạy (và cuộn nhãn của máy in demo bị test_desk_admin đổi): chạy lại script này trước mỗi lần chạy tests_e2e/test_station_t4.py.
#
# AN TOÀN: script tạo user, máy in, thiết bị, Set Unit demo mà test đơn vị không ngờ tới, nên TỪ CHỐI chạy trên site tên
# `test_site` hoặc site có `allow_tests` bật trong site_config.json hoặc sites/common_site_config.json (in lỗi, thoát mã 2): site test là nơi chạy
# `bench run-tests`, dữ liệu e2e rò vào đó làm hỏng test. Dùng site dev (vd tracecore-dev.local). Riêng CI, nơi site
# test_site được dựng mới và bỏ đi sau job, đặt TC_E2E_ALLOW_TEST_SITE=1 để bỏ qua kiểm tra.
# TC_E2E_CHECK_ONLY=1 chỉ chạy kiểm tra rồi thoát (dùng cho tracecore/tests/test_e2e_prepare_guard.py).
#
# Dùng: scripts/e2e_prepare.sh <site>    (BENCH_DIR mặc định ~/tracecore-dev)
set -euo pipefail

SITE="${1:?usage: scripts/e2e_prepare.sh <site>}"
BENCH_DIR="${BENCH_DIR:-$HOME/tracecore-dev}"
ENV_FILE="${TC_E2E_ENV:-$HOME/.tracecore-e2e.env}"
STATION="${TC_E2E_STATION:-TR-090}"
T4_STATION="${TC_E2E_T4_STATION:-TR-004}"
CODES_PORT="${TC_E2E_CODES_PRINTER_PORT:-19101}"
SECOND_STATION="${TC_E2E_T4_SECOND_STATION:-TR-005}"
T2_STATION="${TC_E2E_T2_STATION:-TR-002}"
T6_STATION="${TC_E2E_T6_STATION:-TR-006}"
T7_STATION="${TC_E2E_T7_STATION:-TR-007}"
T5_STATION="${TC_E2E_T5_STATION:-TR-005}"
T3_STATION="${TC_E2E_T3_STATION:-TR-003}"
T1_STATION="${TC_E2E_T1_STATION:-TR-001}"

# Từ chối site test: tên test_site hoặc site_config.json / common_site_config.json có allow_tests bật (1/true/"1").
allow_tests_in() {
	[ -f "$1" ] && python3 -c 'import json, sys; sys.exit(0 if json.load(open(sys.argv[1])).get("allow_tests") in (1, True, "1", "true") else 1)' "$1"
}
refuse_test_site() {
	local site="$1" config="$BENCH_DIR/sites/$1/site_config.json" common="$BENCH_DIR/sites/common_site_config.json"
	[ "${TC_E2E_ALLOW_TEST_SITE:-0}" = "1" ] && return 0
	if [ "$site" = "test_site" ]; then
		echo "error: e2e_prepare.sh refuses to run on test_site (it would leak e2e data into the unit-test site); use a dev site" >&2
		return 2
	fi
	if allow_tests_in "$config"; then
		echo "error: e2e_prepare.sh refuses to run on $site: allow_tests is enabled in its site_config.json (test site)" >&2
		return 2
	fi
	if allow_tests_in "$common"; then
		echo "error: e2e_prepare.sh refuses to run on $site: allow_tests is enabled in sites/common_site_config.json (applies to every site)" >&2
		return 2
	fi
}
refuse_test_site "$SITE" || exit 2
[ "${TC_E2E_CHECK_ONLY:-0}" = "1" ] && exit 0

cd "$BENCH_DIR"
bench_exec() { bench --site "$SITE" execute "$@" | tail -n 1; }

if [ "$(bench_exec frappe.is_setup_complete)" != "true" ]; then
	year=$(date +%Y)
	bench_exec frappe.desk.page.setup_wizard.setup_wizard.setup_complete --kwargs "{'args': {
		'language': 'English', 'country': 'Vietnam', 'timezone': 'Asia/Ho_Chi_Minh', 'currency': 'VND',
		'full_name': 'TraceCore Test', 'company_name': 'TraceCore Test', 'company_abbr': 'TCT',
		'chart_of_accounts': 'Standard', 'fy_start_date': '${year}-01-01', 'fy_end_date': '${year}-12-31',
		'setup_demo': 0}}" > /dev/null
	echo "setup wizard completed on $SITE"
fi
bench_exec tracecore.setup.install.apply_system_settings > /dev/null
# A-163 đặt OTP qua email; trình duyệt e2e hoàn tất 2FA thật bằng mã TOTP (pyotp) và site e2e không có Email Account
# gửi đi, nên site e2e dùng phương thức OTP App (vẫn bắt 2FA, không bỏ qua)
bench_exec tracecore.setup.devdata.use_totp_two_factor > /dev/null

umask 077
random_password() { echo "Tc-$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 16)-9!"; }
password=""
r10_password=""
if [ -s "$ENV_FILE" ]; then
	password=$(sed -n 's/^TC_E2E_PASSWORD=//p' "$ENV_FILE")
	r10_password=$(sed -n 's/^TC_E2E_R10_PASSWORD=//p' "$ENV_FILE")
fi
if [ -z "$password" ]; then
	password=$(random_password)
fi
# user Desk R10 có mật khẩu riêng (file env cũ dùng chung mật khẩu kiosk thì tạo mới)
if [ -z "$r10_password" ] || [ "$r10_password" = "$password" ]; then
	r10_password=$(random_password)
fi
bench_exec tracecore.setup.devdata.ensure_smoke_station --kwargs "{'station': '$STATION'}" > /dev/null
users=$(bench_exec tracecore.setup.devdata.ensure_e2e_users --kwargs "{'station': '$STATION', 't4_station': '$T4_STATION', 'password': '$password', 'r10_password': '$r10_password'}")
user=$(printf '%s' "$users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["user"])')
t4_user=$(printf '%s' "$users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["t4_user"])')
r10_user=$(printf '%s' "$users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["r10_user"])')
station_demo=$(bench_exec tracecore.setup.devdata.ensure_station_demo --kwargs "{'station': '$STATION', 'user': '$user'}")
t4_station_demo=$(bench_exec tracecore.setup.devdata.ensure_station_demo --kwargs "{'station': '$T4_STATION', 'user': '$t4_user', 'second_station': '$SECOND_STATION'}")
desk_users=$(bench_exec tracecore.setup.devdata.ensure_desk_users --kwargs "{'password': '$r10_password', 'specs': [{'key': 'codes', 'role': 'TC R10', 'name': 'r10-codes-e2e', 'extra_roles': ['Stock User']}, {'key': 'instr', 'role': 'TC R02', 'name': 'r02-instr-e2e'}, {'key': 'inv', 'role': 'TC R09', 'name': 'r09-inv-e2e'}, {'key': 'settype', 'role': 'TC R02', 'name': 'r02-settype-e2e'}]}")
codes_user=$(printf '%s' "$desk_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["codes_user"])')
instr_user=$(printf '%s' "$desk_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["instr_user"])')
inv_user=$(printf '%s' "$desk_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["inv_user"])')
settype_user=$(printf '%s' "$desk_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["settype_user"])')
set_id=$(bench_exec tracecore.setup.devdata.ensure_demo_set | tr -d '"')
t4_demo=$(bench_exec tracecore.setup.devdata.ensure_t4_demo)
eq_demo=$(bench_exec tracecore.setup.devdata.ensure_equipment_demo)
bench --site "$SITE" set-config tracecore_allow_local_printers 1 > /dev/null
codes_demo=$(bench_exec tracecore.setup.devdata.ensure_codes_demo --kwargs "{'port': '$CODES_PORT'}")
instr_demo=$(bench_exec tracecore.setup.devdata.ensure_instrument_demo)
inv_demo=$(bench_exec tracecore.setup.devdata.ensure_inventory_demo)
settype_demo=$(bench_exec tracecore.setup.devdata.ensure_set_type_demo)
t2_users=$(bench_exec tracecore.setup.devdata.ensure_t2_e2e_user --kwargs "{'station': '$T2_STATION', 'password': '$password'}")
t2_user=$(printf '%s' "$t2_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["t2_user"])')
t2_station_demo=$(bench_exec tracecore.setup.devdata.ensure_station_demo --kwargs "{'station': '$T2_STATION', 'user': '$t2_user'}")
t2_demo=$(bench_exec tracecore.setup.devdata.ensure_t2_demo)
t6_users=$(bench_exec tracecore.setup.devdata.ensure_t6_e2e_user --kwargs "{'station': '$T6_STATION', 'password': '$password'}")
t6_user=$(printf '%s' "$t6_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["t6_user"])')
t6_station_demo=$(bench_exec tracecore.setup.devdata.ensure_station_demo --kwargs "{'station': '$T6_STATION', 'user': '$t6_user'}")
t6_demo=$(bench_exec tracecore.setup.devdata.ensure_t6_demo)
t7_users=$(bench_exec tracecore.setup.devdata.ensure_t7_e2e_user --kwargs "{'station': '$T7_STATION', 'password': '$password'}")
t7_user=$(printf '%s' "$t7_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["t7_user"])')
t7_approver=$(printf '%s' "$t7_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["t7_approver_user"])')
t7_station_demo=$(bench_exec tracecore.setup.devdata.ensure_station_demo --kwargs "{'station': '$T7_STATION', 'user': '$t7_user'}")
t7_demo=$(bench_exec tracecore.setup.devdata.ensure_t7_demo --kwargs "{'approver_user': '$t7_approver'}")
t5_users=$(bench_exec tracecore.setup.devdata.ensure_t5_e2e_user --kwargs "{'station': '$T5_STATION', 'password': '$password'}")
t5_user=$(printf '%s' "$t5_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["t5_user"])')
t5_station_demo=$(bench_exec tracecore.setup.devdata.ensure_station_demo --kwargs "{'station': '$T5_STATION', 'user': '$t5_user'}")
t5_demo=$(bench_exec tracecore.setup.devdata.ensure_t5_demo)
t3_users=$(bench_exec tracecore.setup.devdata.ensure_t3_e2e_users --kwargs "{'station': '$T3_STATION', 'password': '$password'}")
t3_user=$(printf '%s' "$t3_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["t3_user"])')
t3_r02_user=$(printf '%s' "$t3_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["t3_r02_user"])')
t3_station_demo=$(bench_exec tracecore.setup.devdata.ensure_station_demo --kwargs "{'station': '$T3_STATION', 'user': '$t3_user'}")
t3_r02=$(bench_exec tracecore.setup.devdata.ensure_t3_r02 --kwargs "{'station': '$T3_STATION', 'user': '$t3_r02_user'}")
t3_demo=$(bench_exec tracecore.setup.devdata.ensure_t3_demo)
t1_users=$(bench_exec tracecore.setup.devdata.ensure_t1_e2e_user --kwargs "{'station': '$T1_STATION', 'password': '$password'}")
t1_user=$(printf '%s' "$t1_users" | python3 -c 'import json, sys; print(json.load(sys.stdin)["t1_user"])')
t1_station_demo=$(bench_exec tracecore.setup.devdata.ensure_station_demo --kwargs "{'station': '$T1_STATION', 'user': '$t1_user'}")
t1_demo=$(bench_exec tracecore.setup.devdata.ensure_t1_demo)

{
	printf 'TC_E2E_USER=%s\nTC_E2E_PASSWORD=%s\nTC_E2E_SET_ID=%s\nTC_E2E_STATION=%s\n' \
		"$user" "$password" "$set_id" "$STATION"
	printf 'TC_E2E_R10_USER=%s\nTC_E2E_R10_PASSWORD=%s\n' "$r10_user" "$r10_password"
	printf 'TC_E2E_T4_USER=%s\nTC_E2E_T4_PASSWORD=%s\nTC_E2E_T4_STATION=%s\n' "$t4_user" "$password" "$T4_STATION"
	printf 'TC_E2E_T4_SECOND_STATION=%s\n' "$SECOND_STATION"
	printf '%s' "$desk_users" | python3 -c 'import json, sys; [print("TC_E2E_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items() if k.endswith("otp_secret")]'
	printf '%s' "$users" | python3 -c 'import json, sys; [print("TC_E2E_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items() if k.endswith("otp_secret")]'
	printf '%s' "$station_demo" | python3 -c 'import json, sys; [print("TC_E2E_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf '%s' "$t4_station_demo" | python3 -c 'import json, sys; [print("TC_E2E_T4_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf '%s' "$t4_demo" | python3 -c 'import json, sys; [print("TC_E2E_T4_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf '%s' "$eq_demo" | python3 -c 'import json, sys; [print("TC_E2E_EQ_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf 'TC_E2E_CODES_USER=%s\nTC_E2E_CODES_PASSWORD=%s\n' "$codes_user" "$r10_password"
	printf '%s' "$codes_demo" | python3 -c 'import json, sys; [print("TC_E2E_CODES_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf 'TC_E2E_INSTR_USER=%s\nTC_E2E_INSTR_PASSWORD=%s\n' "$instr_user" "$r10_password"
	printf '%s' "$instr_demo" | python3 -c 'import json, sys; [print("TC_E2E_INSTR_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf 'TC_E2E_INV_USER=%s\nTC_E2E_INV_PASSWORD=%s\n' "$inv_user" "$r10_password"
	printf '%s' "$inv_demo" | python3 -c 'import json, shlex, sys; [print("TC_E2E_INV_%s=%s" % (k.upper(), shlex.quote(str(v)))) for k, v in json.load(sys.stdin).items()]'
	printf 'TC_E2E_SETTYPE_USER=%s\nTC_E2E_SETTYPE_PASSWORD=%s\n' "$settype_user" "$r10_password"
	# giá trị có khoảng trắng/ngoặc (tên khoa) → quote để `set -a; . file` đọc được
	printf '%s' "$settype_demo" | python3 -c 'import json, shlex, sys; [print("TC_E2E_SETTYPE_%s=%s" % (k.upper(), shlex.quote(str(v)))) for k, v in json.load(sys.stdin).items()]'
	printf 'TC_E2E_T2_USER=%s\nTC_E2E_T2_PASSWORD=%s\nTC_E2E_T2_STATION=%s\n' "$t2_user" "$password" "$T2_STATION"
	printf '%s' "$t2_users" | python3 -c 'import json, sys; print("TC_E2E_T2_OTP_SECRET=%s" % json.load(sys.stdin)["t2_otp_secret"])'
	printf '%s' "$t2_station_demo" | python3 -c 'import json, sys; [print("TC_E2E_T2_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf '%s' "$t2_demo" | python3 -c 'import json, sys; [print("TC_E2E_T2_%s=%s" % (k.upper(), ",".join(v) if isinstance(v, list) else v)) for k, v in json.load(sys.stdin).items()]'
	printf 'TC_E2E_T6_USER=%s\nTC_E2E_T6_PASSWORD=%s\nTC_E2E_T6_STATION=%s\n' "$t6_user" "$password" "$T6_STATION"
	printf '%s' "$t6_users" | python3 -c 'import json, sys; print("TC_E2E_T6_OTP_SECRET=%s" % json.load(sys.stdin)["t6_otp_secret"])'
	printf '%s' "$t6_station_demo" | python3 -c 'import json, sys; [print("TC_E2E_T6_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf '%s' "$t6_demo" | python3 -c 'import json, sys; [print("TC_E2E_T6_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf 'TC_E2E_T7_USER=%s\nTC_E2E_T7_PASSWORD=%s\nTC_E2E_T7_STATION=%s\n' "$t7_user" "$password" "$T7_STATION"
	printf '%s' "$t7_users" | python3 -c 'import json, sys; print("TC_E2E_T7_OTP_SECRET=%s" % json.load(sys.stdin)["t7_otp_secret"])'
	printf '%s' "$t7_station_demo" | python3 -c 'import json, sys; [print("TC_E2E_T7_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	# tên khoa có khoảng trắng → quote để `set -a; . file` đọc được
	printf '%s' "$t7_demo" | python3 -c 'import json, shlex, sys; [print("TC_E2E_T7_%s=%s" % (k.upper(), shlex.quote(str(v)))) for k, v in json.load(sys.stdin).items()]'
	printf 'TC_E2E_T5_USER=%s\nTC_E2E_T5_PASSWORD=%s\nTC_E2E_T5_STATION=%s\n' "$t5_user" "$password" "$T5_STATION"
	printf '%s' "$t5_users" | python3 -c 'import json, sys; print("TC_E2E_T5_OTP_SECRET=%s" % json.load(sys.stdin)["t5_otp_secret"])'
	printf '%s' "$t5_station_demo" | python3 -c 'import json, sys; [print("TC_E2E_T5_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf '%s' "$t5_demo" | python3 -c 'import json, sys; [print("TC_E2E_T5_%s=%s" % (k.upper(), ",".join(v) if isinstance(v, list) else v)) for k, v in json.load(sys.stdin).items()]'
	printf 'TC_E2E_T3_USER=%s
TC_E2E_T3_PASSWORD=%s
TC_E2E_T3_STATION=%s
' "$t3_user" "$password" "$T3_STATION"
	printf '%s' "$t3_users" | python3 -c 'import json, sys; print("TC_E2E_T3_OTP_SECRET=%s" % json.load(sys.stdin)["t3_otp_secret"])'
	printf '%s' "$t3_station_demo" | python3 -c 'import json, sys; [print("TC_E2E_T3_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf '%s' "$t3_r02" | python3 -c 'import json, sys; [print("TC_E2E_T3_R02_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items() if k != "employee"]'
	printf '%s' "$t3_demo" | python3 -c 'import json, sys; [print("TC_E2E_T3_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	printf 'TC_E2E_T1_USER=%s
TC_E2E_T1_PASSWORD=%s
TC_E2E_T1_STATION=%s
' "$t1_user" "$password" "$T1_STATION"
	printf '%s' "$t1_users" | python3 -c 'import json, sys; print("TC_E2E_T1_OTP_SECRET=%s" % json.load(sys.stdin)["t1_otp_secret"])'
	printf '%s' "$t1_station_demo" | python3 -c 'import json, sys; [print("TC_E2E_T1_%s=%s" % (k.upper(), v)) for k, v in json.load(sys.stdin).items()]'
	# tên người giao có khoảng trắng → quote để `set -a; . file` đọc được
	printf '%s' "$t1_demo" | python3 -c 'import json, shlex, sys; [print("TC_E2E_T1_%s=%s" % (k.upper(), shlex.quote(",".join(v) if isinstance(v, list) else str(v)))) for k, v in json.load(sys.stdin).items()]'
} > "$ENV_FILE"
chmod 600 "$ENV_FILE"
echo "e2e ready on $SITE: smoke user $user ($STATION), T4 user $t4_user ($T4_STATION), set $set_id (credentials in $ENV_FILE)"
