# UX Foundations: TraceCore

> Status: Draft (chờ chủ đầu tư duyệt) · Last updated: 2026-11-03 (A-113)
> Sources: docs/srs.md v1.12 (§1.2, §2.3, §2.5, §3.1, §3.2.1, §3.3) · docs/use-cases.md v1.12 (57 UC) · BA v1.12 SRS-lite (A-113, M11–M17 + M9 mở rộng) · docs/architecture.md (**chưa tồn tại tại thời điểm viết** — surface lấy từ `.architecture-inputs.md`, cần đối chiếu lại khi có) · input/ba_md/d09.md (#09) · #17 HTML · docs/design-refs (21 ảnh)
> Design system: **docs/design.md + docs/tokens.json** (nguồn sự thật duy nhất cho mọi giá trị thiết kế — tài liệu này chỉ tham chiếu, không lặp lại)

## Revision History

| Ngày | Thay đổi |
| --- | --- |
| 23/10/2026 | Amendment HOME-01, người dùng yêu cầu thay Home mẫu bằng chức năng TraceCore: tài khoản TC/System Manager vào Home hoặc Workspace sẽ chuyển tới `/app/tracecore`; các List/Form ERPNext dùng trong nghiệp vụ được giữ nguyên, không thay quyền. Tài khoản khác giữ Workspace sẵn có. |
| 23/10/2026 | Amendment NAV-01, người dùng duyệt trong chat: Home có liên kết “Mở TraceCore” tới Page `/app/tracecore`, chọn không gian quản lý / trạm / khoa theo quyền. Trang chỉ điều hướng; xác thực thẻ/PIN vẫn tại đích. Các màn chưa triển khai hiển thị trạng thái và không có đích giả. Không hiện thực SCR-44..46. Kế hoạch: `superpowers/plans/tracecore-launcher.md`. |
| 29/10/2026 | Amendment PIN-01, người dùng duyệt trong chat (FR-M9-09, FR-M9-09.1, UC-33 A3): PIN trạm do R10/R02 đặt trên Desk là PIN tạm. Trên STN/PDA (Page `station`), quét thẻ mà phiên báo `pin_change_required` thì mở modal §4.13 **bắt buộc** (không Esc, không Hủy): PIN tạm · PIN mới · nhập lại PIN mới; lỗi là alert-error trong modal; lối ra duy nhất là Đăng xuất. Đổi xong mới vào màn trạm. RPC `tracecore.v1.account.change_pin` (token trong body, không `@idempotent` vì băm tham số lộ PIN, giống `station.verify_pin`). Không thêm SCR mới. |
| 30/10/2026 | Amendment A-64, người dùng duyệt trong chat: số trạm T1…Tn và chức năng trạm do cấu hình. Stepper, gate panel và thông báo hiện tên chức năng, không hiện mã cổng; “nhãn T1–T8” ở mục 8 và mục Consistency đọc là “số trạm và tên chức năng theo cấu hình”. Trạm nhiều màn hiện tab, nút ≥ 48 px. |
| 31/10/2026 | Amendment NAV-02, người dùng duyệt trong chat (bản xem trước): tài khoản `Administrator` và `System Manager` vào `/app/tracecore` thấy sidebar theo phân hệ (thứ tự: Tổng quan, Trạm; các phân hệ nghiệp vụ; Báo cáo quản trị, Thông báo, không hiện tiền tố M1–M10). Mỗi phân hệ hiện ô chức năng theo Danh mục / Chứng từ / Báo cáo; bấm mục Trạm vào thẳng trạm đầu tiên (NAV-03), không có màn chọn trạm riêng. Chỉ đổi điều hướng, không đổi quyền; đích vẫn kiểm quyền. Các role khác giữ launcher cũ cho tới bước phân quyền giao diện theo role. Không thêm SCR mới. |
| 31/10/2026 | Amendment NAV-03, người dùng duyệt trong chat (bản xem trước): tài khoản Desk `System Manager` mở Page `station` có cột trạm bên trái, đường dẫn và hàng nút trạm, thao tác như kiosk, không có nút Đăng xuất ở thanh phiên. Vẫn phải quét thẻ nhân viên; chuyển trạm dùng RPC `tracecore.v1.station.switch_station` (giữ người và hạn phiên, vẫn kiểm năng lực tại trạm đích, thiếu năng lực thì báo lỗi và giữ phiên cũ). Kiosk thường không đổi. Không thêm SCR mới. |
| 31/10/2026 | Amendment DASH-01, người dùng duyệt trong chat (bản xem trước): SCR-32 `tc-dashboard` chia theo mục ở sidebar (Cần xử lý, Bộ dụng cụ, Mẻ không đạt, Kho vô khuẩn, Chất thải y tế, Sản lượng), mỗi lần hiện một mục; bộ lọc dùng chung. Mục không có khối nào theo role thì ẩn. Không thêm số liệu, không thêm SCR. |
| 31/10/2026 | Amendment NAV-04, người dùng duyệt trong chat (bản xem trước): `/app/tracecore` theo role. R01, R02, R09, R10 có sidebar theo luồng công việc, chỉ gồm màn có sẵn; R03–R08 vào thẳng trạm đầu tiên của role, Page `station` có cột trạm của role đó và vẫn có nút Đăng xuất. Trạm theo chức năng của role: R01, R09, R10 không có trạm; R02 chỉ có trạm giải phóng mẻ. RPC `switch_station` mở cho role có chức năng ở trạm đích, vẫn kiểm năng lực trên thẻ. Chỉ đổi điều hướng; ma trận quyền không đổi, riêng R10 được thêm quyền chỉ đọc `Department` và `Print Job` (người dùng duyệt 31/10/2026) để mở hai màn này từ menu. Không thêm SCR mới. |
| 01/11/2026 | Amendment A-108: T5 mở trạm có chức năng nạp luôn ở bước 1, không tự nhảy theo mẻ đang mở (số mẻ chờ hiện trên thanh bước); chỉ tự chuyển bước sau thao tác; sửa A-103 |
| 01/11/2026 | Người dùng chốt (#1830 G-03, thay phần Tổng quan của A-98): bấm Tổng quan ở trang chủ mở thẳng Page `tc-dashboard`, không hiện ô số liệu trên trang chủ; trang chủ mặc định mở mô-đun kế tiếp để nút Back không lặp |
| 01/11/2026 | SCR-09, SCR-10, người dùng duyệt trong chat: quét hoặc chọn mẻ đã giải phóng ở T5 (tab Dỡ mẻ / giải phóng, Dữ liệu chu trình) hiện thông báo, không phải lỗi: mẻ đã giải phóng, gói đã sang kho vô khuẩn, người và giờ giải phóng; không mã lỗi, không nút Hướng dẫn xử lý, Gọi giám sát. Mẻ đóng khác giữ lỗi QT-001; mọi thao tác ghi vẫn bị từ chối |
| 01/11/2026 | Amendment A-90 (#1822, thay phần đổi trạm của NAV-03/NAV-04): mọi role, kể cả `System Manager`, đổi sang trạm khác khu phải quét lại thẻ, phiên cũ đóng ngay. Cùng khu giữ phiên nếu có năng lực ở trạm đích; thiếu năng lực thì báo lỗi, giữ phiên cũ và yêu cầu người được phân công quét thẻ. Tải lại trang kiểm lại năng lực như bấm nút |
| 01/11/2026 | Amendment A-91 (#1831): Page `station` bỏ cột trạm và đường dẫn, chỉ còn hàng nút trạm; danh sách trạm theo thẻ đã quét (KTV: cùng khu và có năng lực; thẻ R01, R02, R10, `System Manager`: đủ trạm, khác NAV-04 theo ticket). Đổi trạm tại chỗ có khung xương. Banner khẩn có Xử lý, Đã xem, người cần xử lý và lọc theo khu. Dòng phiên: tên, vai trò chính, chi tiết mở bằng nút |
| 01/11/2026 | Amendment A-92 (#1828, sửa B3): ở ≤ 768 px, hàng nút trạm và dòng phiên nằm trong menu mở bằng nút, ô quét ở đầu màn và giữ focus; áp cho mọi trạm. 375×667 thấy ô quét không cần cuộn |
| 01/11/2026 | Amendment A-93 (#1835, sửa FR-M9-14): lỗi nghiệp vụ có mã có nút mở trạm của bước phải làm lại và Gọi giám sát CSSD; Thử lại, Chuyển ngoại tuyến chỉ ở lỗi mạng, lỗi máy chủ. Hàng đợi Bộ chờ đóng gói trên màn T4 |
| 01/11/2026 | Amendment A-94 (#1814, sửa SCR-05): thành phần bộ ở T1 là bảng STT, Tên dụng cụ, Số lượng trong bộ, Số lượng thực tế; số thực tế điền sẵn theo BOM, sửa được; bỏ ô tick và Xác nhận tất cả |
| 01/11/2026 | Amendment A-95 (#1837, SCR T6, T7): T6 có Gói chờ nhập kho, bảng vị trí trống có câu báo; T7 có Cơ số thiếu theo khoa, chọn khoa từ đó |
| 01/11/2026 | Amendment A-96 (#1838, SCR-37): T8 ghi tên khoa, có Gói tại khoa với hạn dùng và Đã dùng, chờ trả; ô quét ghi Quét mã trên gói; banner khẩn bỏ cảnh báo nội bộ CSSD |
| 01/11/2026 | SCR-10: phiên không có role giám sát CSSD hoặc trưởng khoa KSNK không thấy ô PIN, ô lý do khẩn và nút Giải phóng mẻ, chỉ thấy thông báo mời đăng xuất để giám sát CSSD đăng nhập thẻ (máy chủ vốn đã từ chối các phiên này; không đổi quy tắc máy chủ, FR-M2-11.4) |
| 01/11/2026 | Amendment A-104 (#1847, SCR-17, SCR-21): Đồ vải có mục Thiết bị giặt là (danh sách `Equipment` lọc sẵn). Form máy giặt, sấy có khối Sử dụng theo ngày và lịch sử lô; form chương trình có khối Chi phí định mức. SCR-17: bước hoàn tất ở trạm có chọn chương trình sấy, điện, nước thực tế và lý do lệch định mức; Desk có form lô giặt tự điền theo định mức và nút Hoàn tất lô. Báo cáo Định mức thiết bị giặt là. Không thêm màn SCR. |
| 01/11/2026 | Amendment DASH-02, người dùng duyệt trong chat (bản xem trước; sửa phần "không thêm số liệu" của DASH-01): SCR-32 thêm mục Đồ vải cho R01, R02, R07 và mở rộng mục Chất thải y tế; mỗi mục có Tổng quan, Cần xử lý, Chi tiết. Đồ vải: kg thu gom, kg cấp trả, lô đang giặt, chi phí mỗi kg; lô Không đạt chờ giặt lại, lô lệch định mức vượt ngưỡng, khoa vượt định mức; bảng theo khoa, theo máy. Chất thải: thêm kg theo kỳ và loại, túi tồn, tỷ lệ đúng hạn, khoa phân loại sai lặp lại; chịu bộ lọc kỳ, khoa. Số liệu tính từ chứng từ có sẵn. Không thêm DocType, không thêm SCR. |
| 01/11/2026 | Amendment A-107 (SCR-06, SCR-08, SCR-09): thẻ kết quả có nút chính In nhãn, in xong thành In lại; đổi cuộn và phát lại offline có nút In n nhãn chờ; trạm chưa có máy in không có nút. |
| 03/11/2026 | Amendment A-112 (SCR-06, SCR-09, SCR-10, SCR-23, SCR-24, SCR-25), người dùng chốt trong chat: khối "Vật tư của chương trình" (A-111) có thêm cột Lô: ô chữ Courier New (≥ 48 px) điền sẵn lô hết hạn trước, gõ, quét mã trên hộp hoặc chọn trong danh sách gợi ý (lô · hạn · tồn); dưới ô là hạn dùng và nhãn chữ "! Sắp hết hạn", "! Hết tồn" hoặc "! Ngoài danh sách gợi ý: kiểm khi lưu" (không chỉ bằng màu, không chặn). Lô bị server từ chối khi Hoàn thành nạp / Bắt đầu test: `alert-error` như các lỗi chặn khác, theo thứ tự kết quả → lý do (không có trong kho, hết hạn ngày …, khác vật tư, khác bệnh viện) → hành động. Một vật tư một lô. Test đầu ngày và kết quả chỉ thị (SCR-10, SCR-23): ô lô giữ như cũ; lô trùng lô trong kho thì hạn lấy theo lô; test đầu ngày để trống lô thì dùng lô của dòng gói test. Desk: Wash Batch và Sterilization Load có nút "Hủy lô rửa" / "Hủy mẻ" cho R02, hộp nhập lý do bắt buộc, bị từ chối thì nêu bộ/gói đã đi tiếp; form Item có khối chỉ xem "Dùng trong chương trình". Không thêm SCR. |
| 03/11/2026 | Amendment A-111 (SCR-06, SCR-09, SCR-23, Desk Process Program), người dùng chốt trong chat: dưới khối Chương trình của T2, T5 có khối "Vật tư của chương trình": mỗi dòng gồm tên, vai trò, nhãn chữ "Bắt buộc" nếu có, số theo mẻ (định mức theo số bộ/gói đang quét) và ô số thực dùng (ô số ≥ 48 px); cuối khối một ô tick "Đã chuẩn bị đủ vật tư". Chương trình có vật tư bắt buộc mà chưa tick thì nút Hoàn thành nạp khóa, dòng Thiếu ghi "xác nhận vật tư". Đổi chương trình thì danh sách đổi theo, bỏ số đã sửa và ô tick. Test đầu ngày (SCR-23): chọn loại test chạy máy thì khối vật tư của chương trình test tương ứng hiện trên nút Bắt đầu test, cùng quy tắc. Chỉ thị hóa học, sinh học hiện nhãn "Chỉ nhắc, không trừ kho". Desk Process Program: cột Vai trò, Bắt buộc; nút "Áp vật tư sang chương trình cùng loại" mở hộp chọn chương trình đích. Không thêm SCR. |
| 03/11/2026 | Amendment A-110 (#1865, SCR-02, SCR-06, SCR-09), người dùng duyệt phạm vi trong chat: form Loại bộ có bảng con "Chương trình theo máy" (chương trình, máy, công đoạn chỉ đọc, cờ Mặc định); form Chương trình có khối chỉ xem các loại bộ dùng chương trình. T2 và T5: quét máy chọn sẵn chương trình mặc định của máy; bộ/gói đầu tiên có mặc định cho máy thì tự chuyển sang chương trình đó khi người dùng chưa tự đổi, có một dòng thông báo; mỗi dòng bộ/gói có nhãn chữ Mặc định / Cho phép / Ngoài danh sách / Chưa khai (không chỉ bằng màu); các bộ có mặc định khác nhau thì `alert-warn` một dòng kèm nút "Dùng <chương trình chung>" hoặc gợi ý tách lô/mẻ. Mức Chặn: lỗi inline như các lỗi quét khác. Mức Ghi đè có lý do: ô lý do bắt buộc ngay trên nút Hoàn thành nạp, chỉ hiện khi có bộ ngoài danh sách. Không thêm SCR. |
| 03/11/2026 | Amendment A-109 (SCR-08): nhãn gói và bản xem trước chỉ còn DataMatrix, tên bộ, khoa, hạn sử dụng và dòng THIẾU khi có |
| 01/11/2026 | Amendment A-106 (SCR-09, SCR-10), thay ghi chú SCR-10 về phiên không có role giám sát: dữ liệu trong dải thì KTV, R02, R01 có nút chính Giải phóng mẻ, không ô PIN; mẻ Cần xem xét do sự cố máy: KTV thấy thông báo và Hoàn thành kiểm tra; ngoài dải: form cảnh báo cần trưởng khoa duyệt, ô tick Vẫn chấp nhận; R01 có ô lý do, PIN, nút Giải phóng mẻ; R02, KTV thấy `Cần trưởng khoa duyệt vì dữ liệu chu trình ngoài dải: <tên thông số>`. R01 có thêm ô lý do khẩn và PIN khi trong dải. |
| 01/11/2026 | Amendment A-103 (#1846, SCR-09, SCR-10): T5 thành luồng ba bước Nạp máy, Dỡ mẻ / giải phóng, Đọc BI, thanh bước ở đầu vùng kết quả ngay dưới ô quét, bước mặc định suy từ trạng thái mẻ, tự chuyển bước theo đúng mẻ, quay lại hoặc chọn mẻ khác được. Dữ liệu chu trình nằm trong bước 2, Kiểm tra hằng ngày là liên kết phụ. Mỗi trạng thái một dòng hướng dẫn và một nút chính. Đọc BI chỉ báo chưa chọn kết quả sau khi bấm Ghi |
| 01/11/2026 | Amendment A-102: SCR-07 có lại Xác nhận tất cả thành phần (đảo A-79); SCR-10 khối Loại mẻ chỉ R02, R01, tách Mẻ chờ dỡ và Mẻ chờ giải phóng, màn hẹp dạng thẻ; SCR-11 chặn ngay khi quét gói chưa giải phóng; SCR-12 gói khoa khác hỏi xác nhận kèm lý do; mở trạm bằng URL cùng tab như nút chuyển trạm |
| 01/11/2026 | Amendment A-101 (thay nút của A-99, A-100; đổi SCR-06, SCR-08, SCR-09): bỏ nút Lưu PDF nhãn. Trạm có máy in thì nhãn tự lưu thành file `<mã>.pdf` ngay sau Hoàn thành nạp, sau khi sinh Cycle ID và sau In lại có lý do, báo Đã in nhãn ra file PDF; lỗi thì cảnh báo inline, mã vẫn giữ, có nút In lại. Quét cuộn phát hành nhiều nhãn chỉ tải một file nhiều trang. Chưa có máy in thì chỉ có mã và cảnh báo |
| 01/11/2026 | Amendment A-100 (đảo một phần A-99): nút Lưu PDF nhãn ở SCR-09, SCR-06 chỉ có khi trạm có máy in hoạt động; chưa có máy in thì thẻ chỉ hiện mã và cảnh báo như trước A-99 |
| 01/11/2026 | Amendment A-99: thẻ Hoàn thành nạp T5 (SCR-09) và T2 (SCR-06) có nút Lưu PDF nhãn cạnh mã mẻ/lô, chạy được khi không có máy in; T4 giữ nguyên |
| 01/11/2026 | Amendment A-98 (#1830, sửa NAV-02): Tổng quan hiện số liệu ngay, tab trình duyệt có tên trạm và TraceCore |
| 03/11/2026 | Amendment T4-BOM-01, người dùng duyệt trong chat: SCR-08 T4, thành phần bộ hiển thị một cột, mỗi dụng cụ một dòng (ảnh, tên, vị trí · số lượng, checkbox) xếp dọc như danh sách gói T5, thay lưới auto-fill ≥ 210 của design.md §4.11. Ảnh bộ đã sắp xếp vẫn ở cột trái khi có. Không đổi dữ liệu, không thêm SCR. |
| 03/11/2026 | **Amendment A-113 — SRS v1.12 "Mở rộng KSNK toàn viện"** (Miyano dev lead + Claude Code; người dùng duyệt D1–D11 ngày 03/11/2026; chủ đầu tư chưa xác nhận). Thêm **20 màn SCR-47..66** cho 7 phân hệ mới M11 Chương trình KSNK, M12 Giám sát tuân thủ, M13 Giám sát NKBV, M14 Vi sinh–cách ly–ổ dịch, M15 Vệ sinh môi trường, M16 An toàn nghề nghiệp, M17 ATTP & truyền thông, và M9 mở rộng (bảng chỉ số KSNK toàn viện, nhập file ngoài). Thêm 3 vai trò **R11** Giám sát viên KSNK (PDA + Desk), **R12** Mạng lưới viên KSNK (PDA + Cổng khoa, chỉ khoa mình), **R13** Hội đồng KSNK & Ban Giám đốc (Desk, chỉ số tổng hợp). PDA thêm nhóm chức năng "Giám sát KSNK" (phiếu vệ sinh tay theo cơ hội SCR-51, phiếu theo mục SCR-52, mẫu số/đợt thiết bị SCR-55, báo phơi nhiễm SCR-63) chạy offline ≥ 4 giờ (NFR-AVAIL-05). DEPT thêm mẫu số ngày & đợt thiết bị (SCR-55), phiếu gói dự phòng (SCR-52 view khoa), lệnh cách ly (SCR-60), báo phơi nhiễm (SCR-63), chỉ số khoa mình (SCR-66 view DEPT). WEB thêm 7 module sidebar + Workspace "KSNK toàn viện". Một engine phiếu giám sát (ADR-015) dùng chung PDA/DEPT/WEB; **không SPA mới** (ADR-002, D9). SCR-43 tái dùng cho hồ sơ ánh xạ cột (FR-M9-28). SCR-44..46 vẫn là đề xuất chưa duyệt, không hiện thực. N_SCR 43 → 63. |
| 05/11/2026 | Amendment A-121 (SCR-07, SCR-08; thay T4-BOM-01 và ticket 1827): thành phần bộ ở T4 và T3 là bảng như T1 (T4: STT, Vị trí, Dụng cụ có ảnh nhỏ, Số lượng trong bộ, Xác nhận; T3: STT, Tên dụng cụ, Số lượng trong bộ, Số lượng thực tế là ô nhập thay nút −/+, Thao tác Đủ/Thiếu/Hỏng); hành vi tick, Xác nhận tất cả, đếm n/n, dòng thiếu R02 đã xác nhận, nhắc bảo dưỡng giữ nguyên. Không đổi dữ liệu, không thêm SCR. |
| 06/11/2026 | Gộp A-113 vào `develop`: FR M9 mở rộng đổi số FR-M9-22..28 → FR-M9-24..30 (FR-M9-22/23 đã dùng cho A-117/A-119). Không đổi SCR. |
| 06/11/2026 | **Amendment A-131** (người dùng yêu cầu trong chat kèm bản giao diện v1.12): các màn WEB SCR-47, 48, 49, 50, 53, 54, 56..62, 64, 65, 66 nằm chung **một màn quản lý** — Page `tc_ksnk` (`/app/tc-ksnk/<màn>`) với rail riêng chia 5 nhóm, badge việc chờ, bộ lọc năm/kỳ/khoa dùng chung. PDA (SCR-51, 52, 63) và DEPT (SCR-55, view khoa SCR-66) không đổi. Không thêm/bớt SCR. |
| 10/11/2026 | **Amendment A-138** (Miyano dev lead + Claude Code; người dùng giao đối chiếu TT 16/2018 Điều 16–22; chủ đầu tư chưa xác nhận): SCR-47 bảng thành phần thêm cột **Lý do** liệt kê từng người chưa đạt yêu cầu vai trò (bằng chữ), thêm trạng thái chữ **Chưa xác minh** (badge cảnh báo, có chữ, không chỉ màu), tách hai dòng "Người phụ trách (toàn thời gian)" và "Giám sát viên chuyên trách" khi < 150 giường, dòng Trưởng khoa và Điều dưỡng trưởng khi ≥ 150 giường, và thông báo "Chưa duyệt bộ tiêu chí cơ cấu" kèm lối mở bộ tiêu chí cho R01. Form IC Program Settings thêm `director`, `surveillance_rounding`. Không thêm SCR: bộ tiêu chí (`IC Structure Profile`) là DocType Desk trong cùng Page `tc_ksnk`, hiện hành vi như các form khác của M11. Chỉ dùng token `--tc-*` sẵn có. |
| 12/11/2026 | **Amendment NAV-05** (người dùng duyệt trong chat, ticket truy cập nhanh trên navbar): Desk WEB có thanh truy cập nhanh ở navbar, bên trái ô tìm kiếm, gồm tối đa 4 ô Dụng cụ → `/app/tracecore/instruments`, Đồ vải → `/app/tracecore/linen`, Chất thải → `/app/tracecore/waste`, KSNK → `/app/tc-ksnk`. Chỉ tài khoản có role `TC Rxx` thấy (System Manager không có role TC thì không thấy, tránh hiện trên app khác của site dùng chung); mỗi tài khoản chỉ thấy ô mở được theo NAV-02/NAV-04 và quyền Page `tc-ksnk` (server tính trong boot), không có ô nào thì không hiện thanh. Chỉ hiện từ 992 px (PDA, kiosk không có). Ô đang mở nền `--tc-primary` chữ `--tc-on-primary`, kèm `aria-current` (không chỉ bằng màu); hover nền `--tc-primary-soft`. Trang chủ `/app/tracecore/<key>` mở thẳng phân hệ đó nếu tài khoản có, ngược lại về phân hệ mặc định; chọn phân hệ ở sidebar thì URL đổi theo (không thêm lịch sử) để tải lại / chia sẻ link mở đúng chỗ. Phân hệ Đồ vải giữ cho quản trị như NAV-02 (không thêm luồng cho role). CSS ở file viết tay `tracecore/public/css/tc_desk.css` qua `app_include_css`. Chỉ đổi điều hướng; quyền không đổi, không thêm SCR, không DocType mới. |
| 12/11/2026 | **Amendment NAV-06** (người dùng yêu cầu trong chat, sửa rail của A-131): rail trái Page `tc-ksnk` thu gọn theo nhóm (KSNK toàn viện · Giám sát tuân thủ · Giám sát NKBV · Vi sinh – cách ly · Môi trường – nghề nghiệp · Bề mặt khác). Tên nhóm là nút bấm có ký hiệu ▸/▾ và `aria-expanded`; mỗi nhóm mở/đóng độc lập, chỉ đóng khi người dùng bấm đóng (người dùng sửa trong chat cùng ngày: không tự đóng nhóm khác). Lần đầu mở trang chỉ nhóm chứa màn đang xem mở; nhóm đã mở được nhớ trong trình duyệt (localStorage, chỉ tiện ích; không đọc được thì về mặc định); chuyển sang màn thuộc nhóm đang đóng thì nhóm đó tự mở, nhóm khác giữ nguyên. Nhóm thu gọn hiện tổng số việc chờ của các mục trong nhóm (badge có chữ số), để không mất cảnh báo. Cùng ngày người dùng yêu cầu **tạm ẩn nhóm "Bề mặt khác"** (lối sang Cổng khoa và PDA) khỏi rail; mã giữ lại, bật lại khi người dùng yêu cầu. Chỉ đổi cách hiện rail; mục, quyền, URL không đổi, không thêm SCR. |
| 12/11/2026 | **Amendment NAV-07** (người dùng duyệt trong chat): địa chỉ Page trạm theo **Số trạm** — `/app/station/<số>` (vd `/app/station/1` = trạm có Số trạm 1, T1 Tiếp nhận) thay cho `/app/station?station=TR-001`. Link cũ vẫn mở đúng trạm và thanh địa chỉ tự đổi sang dạng mới sau khi bắt tay với máy chủ; trạm chưa có Số trạm giữ dạng `?station=`. RPC `tracecore.v1.ping` nhận thêm `station_no` (máy chủ đổi số → mã trạm; không có hoặc trùng số thì báo lỗi chặn "Chưa cấu hình trạm"). Trình duyệt kiosk nhớ cặp số ↔ mã trạm để mở được khi mất mạng. Mã trạm (TR-…) vẫn là khóa trong RPC, hàng đợi offline và phiên; service worker vẫn phạm vi `/app/station`. Không đổi quyền, không thêm SCR, không DocType mới. |
| 12/11/2026 | **Amendment A-153** (Miyano (dev lead, người dùng duyệt W1–W8 của đề xuất A-153 và 5 điểm bổ sung trong chat ngày 12/11/2026; chủ đầu tư chưa) + Claude Code): thêm **SCR-67 Nước thải y tế** (WEB, Page `tc-ksnk` slug `nuoc-thai`, nhóm rail Môi trường – nghề nghiệp, UC-58, FR-M15-08..13). Bản mẫu giao diện người dùng gửi kèm ticket (12/11/2026) là mẫu bố cục. 3 khối: thẻ GPMT hiện hành (số, quy chuẩn/cột, hạn, badge "Còn N ngày" khi ≤ 90 ngày) + khối Cần xử lý; lưới lịch điểm × kỳ 12 tháng (trạng thái có chữ: Đã quan trắc / Không đạt / Thiếu thông số / Đến hạn / Quá hạn / Chưa đến kỳ / Không áp dụng; kỳ hiện tại viền); bảng đợt gần nhất từng điểm (thông số vượt có chữ "Vượt", đầu vào ghi "Tham khảo"). Thanh thao tác cố định ở đáy màn, luôn đủ 3 nút (bổ sung 12/11/2026, người dùng yêu cầu làm giống bản mẫu): **Ghi đợt quan trắc** mở cửa sổ ngay trên màn (điểm, ngày lấy mẫu, kỳ tự tính, đơn vị quan trắc kèm VIMCERTS, số phiếu, file phiếu kết quả; bảng thông số tự nạp theo GPMT với ô giá trị, ô KPH và cột kết quả tự tính Đạt / Vượt / Chưa nhập; Lưu nháp · Ghi sổ; đợt Không đạt thì hỏi tiếp mở NC với R01 hoặc báo đã gửi đề nghị với R11) · **Xuất báo cáo** mở cửa sổ chọn phạm vi (năm / quý), điểm, định dạng Excel hoặc PDF rồi tải file · **Cập nhật GPMT** mở cửa sổ cảnh báo tạo phiên bản mới (R01) rồi mở bản Nháp. Nút không dùng được thì mờ và có lý do bằng chữ ở cuối thanh (Chỉ R01 cập nhật GPMT · Vai trò này chỉ xem · Chưa có GPMT). Bảng đợt gần nhất có dòng NC / việc tiếp theo (Ghi đợt quan trắc lại, Bổ sung thông số thiếu). Không hiện mã tài liệu nội bộ trên giao diện. R02 chỉ xem, R13 chỉ thẻ tóm tắt. Đủ 4 trạng thái loading / empty (chưa có GPMT) / error / offline. Inventory 63 → 64. |
| 12/11/2026 | Amendment A-154, người dùng duyệt trong chat (FR-M1-03.9, FR-M1-06.5): SCR-03 form Set Unit tab Thông tin thêm khối "Thành phần bộ" (bảng thứ tự, mã dụng cụ Courier New, tên, số lượng, tổng) theo phiên bản BOM ghim và dòng "Loại chỉ thị hóa học"; SCR-02 loại bộ có trường loại chỉ thị (Không cần / Loại 4 / 5 / 6); SCR-08 T4 lọc lô theo loại của bộ, bộ Không cần thay ô quét lô bằng dòng chữ "Bộ này không cần chỉ thị hóa học trong gói". |
| 12/11/2026 | Amendment A-155, người dùng yêu cầu trong chat (FR-M6-02.5): SCR-24 Item nhóm Packaging có nhóm vật liệu Hộp hấp / Túi ép / Vải bọc / Giấy bọc, Túi ép có ô Kích thước (mm), Giấy bọc có ô Số lớp (1 lớp / 2 lớp); SCR-08 T4 droplist loại gói thêm nhóm Giấy bọc và ghi kích thước hoặc số lớp trên mỗi dòng. SCR-03 form Set Unit thêm nút "Sao chép bộ dụng cụ" (R02/R10) mở hộp thoại Cấp Set ID điền sẵn từ bộ đang xem (FR-M1-05.6). |
| 12/11/2026 | Amendment A-156, người dùng yêu cầu trong chat (FR-M1-03.10): SCR-02 loại bộ, trường phương pháp tiệt khuẩn đổi nhãn thành "Quy trình xử lý" với 3 giá trị Tiệt khuẩn nhiệt độ cao (hấp) / Tiệt khuẩn nhiệt độ thấp (plasma) / Khử khuẩn; SCR-08 T4 báo `alert-error` khi quét bộ Khử khuẩn; SCR-03 form Set Unit tab Thông tin thêm dòng "Quy trình xử lý" lấy theo loại bộ (người dùng yêu cầu thấy trên form bộ dụng cụ). Không đổi màn khác. |
| 12/11/2026 | Amendment A-157, người dùng yêu cầu trong chat (FR-M1-06.6): SCR-03 form Set Unit tab Thông tin — nút "Sửa" (chỉ người có quyền sửa loại bộ) cạnh dòng Quy trình xử lý và Loại chỉ thị hóa học, mở hộp thoại 2 ô chọn, dòng cảnh báo áp cho mọi bộ cùng loại (số bộ, số bộ đang trong chu trình); lỗi kiểm tra hiện `alert-error` trong hộp thoại. Không đổi màn khác. |
| 13/11/2026 | Amendment A-158, người dùng gửi video demo và yêu cầu trong chat (FR-M9-31): thêm **SCR-68** Luồng xử lý dụng cụ theo vai trò ở `/app/tc-flow` — trang chọn vai trò (3 thẻ), khung rail trái + vạch màu khu + breadcrumb + stepper T1–T8 theo prototype #17; phần thân mỗi trạm là màn SCR-05..12 và SCR-37 hiện có; cổng khoa có Gói tại khoa, Quét sử dụng, Tra cứu gói. Lỗi chặn vẫn là `alert-error` inline; đủ loading / empty / error / offline. Màn Bộ tại khoa và cơ số của cổng khoa: khi mở, 4 số liệu chạy từ 0 tới giá trị thật trong 450 ms (người dùng yêu cầu trong chat 13/11/2026; ngoại lệ duy nhất của quy tắc motion 120/200 ms), ô số liệu và dòng bảng hiện dần 200 ms; tắt hết khi `prefers-reduced-motion`. Không đổi màn khác. Địa chỉ đổi thành `/app/tracecore/home` ngày 13/11/2026 theo yêu cầu người dùng; `/app/tc-flow` cũ tự chuyển về đó. |
| 13/11/2026 | Amendment A-160, người dùng gửi ảnh prototype #17 và yêu cầu trong chat (FR-M2-26): thêm **SCR-69** Cổng khoa — Gửi trả đồ bẩn về KSNK trong Page `tc-flow`: bảng Bộ có thể trả (ô chọn, Set ID, Loại bộ, Trạng thái, Tình trạng khi trả), nút Gửi yêu cầu lấy đồ bẩn, câu ghi chú yêu cầu chỉ là thông báo, và bên dưới là bảng Yêu cầu đã gửi hôm nay liệt kê từng bộ đã gửi theo Set ID (loại bộ, tình trạng khi trả, giờ gửi, người gửi, trạng thái). Bố cục theo prototype #17 R08 "ret"; lỗi chặn `alert-error` inline; đủ loading / empty / error / offline. Phần "Đề nghị cấp" của đề xuất SCR-46 không làm. |
| 13/11/2026 | Amendment A-161, người dùng gửi ảnh 3 màn của prototype #17 và yêu cầu trong chat (FR-M2-27, FR-M9-32): thêm **SCR-70** Xác nhận thu hồi (dải thông báo lệnh thu hồi, bảng Cycle ID – Trạng thái – Xác nhận, số chờ xác nhận ở thanh bên), **SCR-71** Đề nghị cấp bộ dụng cụ (Loại bộ, Số lượng, Cần trước, Cơ số khoa, nút Gửi đề nghị, bên dưới là Đề nghị đã gửi hôm nay), **SCR-72** Đồ vải đã nhận theo tháng (Ngày, Loại, Thu gom, Trả về, Chênh lệch; dòng định mức và tỷ lệ chênh lệch). Thứ tự mục cổng khoa theo prototype. Lỗi chặn `alert-error` inline; đủ loading / empty / error / offline. |
| 13/11/2026 | Amendment A-162, người dùng gửi ảnh 7 màn Trưởng khoa KSNK của prototype #17 (FR-M9-33): thêm **SCR-73** Khu Trưởng khoa KSNK trong Page `tc-flow` (thanh bên 7 mục có số việc chờ, mỗi mục một màn: Tổng quan hôm nay với khối Cần quyết định, 8 ô số liệu, bảng sản lượng theo trạm và tồn bộ tại khoa so với cơ số; Ghi đè cơ số; Thu hồi và sự cố; Giá thành tái xử lý theo tháng; Thiết bị và test hằng ngày; Nhân sự, chứng chỉ và năng lực trạm; Sổ tiệt khuẩn điện tử theo máy và ngày). Thẻ Trưởng khoa KSNK mở khu này thay vì `/app/tracecore`. Số liệu chạy từ 0 như A-158; lỗi chặn `alert-error` inline; đủ loading / empty / error / offline. |
| 30/11/2026 | Amendment A-167, hồ sơ thầu "Phần số 2": thêm **SCR-74** cây Khoa/Buồng/Phòng và loại hình phẫu thuật (WEB), **SCR-75** danh mục Bệnh nhân và Bác sĩ/PTV (WEB), **SCR-76** T6 nhập kho vô khuẩn / nhập lại kho (STN + PDA), **SCR-77** 4 báo cáo quản trị CSSD (WEB, đợt 2), **SCR-78** trình thiết kế tem nhãn (WEB, đợt 2), **SCR-79** license và cập nhật (WEB, đợt 3), **SCR-80** nhật ký tích hợp HIS (WEB, đợt 3); SCR-69 mở rộng thành Phiếu yêu cầu tiệt trùng. Chưa có ảnh tham chiếu: bố cục theo màn cùng loại đã duyệt và `docs/design.md`. |
| 02/12/2026 | Amendment A-171, người dùng duyệt demo HTML "Giặt là – Đồ vải" (`docs/design-refs/A-171/demo-do-vai.html`) trong chat (FR-M9-46): thêm **SCR-81** Khu Giặt là – Đồ vải trong Page `tc-flow` — trang chọn vai trò (SCR-68) có thêm thẻ thứ tư Giặt là – Đồ vải (chỉ hiện khi tài khoản có trạm LINEN); rail "Luồng công việc" ba bước Thu gom đồ bẩn → Lô giặt → Cấp phát và nhóm "Theo dõi" Đối chiếu thu – trả – hủy, mỗi mục kèm số việc đang chờ (chỉ con số); stepper ba bước; thẻ giao nhận (bên giao → chứng từ → bên nhận); khung "Đang chờ" bên phải; thân bước là form riêng theo đúng mẫu duyệt (bổ sung 02/12/2026: không dùng thân màn trạm cũ vì có mã QR và dòng phiên; vẫn ghi qua RPC trạm bằng phiên thẻ), chân rail có nút Thông báo. Trạng thái dạng chấm nhỏ kèm chữ, một nút chính đặc mỗi màn, chuyển động 120/200 ms. |
| 02/12/2026 | Amendment A-172, người dùng duyệt demo HTML "Chất thải y tế" (`docs/design-refs/A-172/demo-chat-thai.html`) và chốt "giao diện tách ra trang chọn vai trò, không tạo trong trạm nữa" trong chat (FR-M9-47): thêm **SCR-82** Khu Chất thải y tế trong Page `tc-flow` — trang chọn vai trò (SCR-68) có thêm thẻ Chất thải y tế (chỉ hiện khi tài khoản có trạm WASTE); rail "Luồng công việc" ba bước Thu gom tại khoa → Nhập kho lưu giữ tạm → Bàn giao đơn vị xử lý và nhóm "Theo dõi" Túi bị giữ, Chờ chứng từ CTNH, mỗi mục kèm số việc đang chờ (chỉ con số); stepper ba bước; thẻ giao nhận (bên giao → chứng từ → bên nhận); khung "Đang chờ" bên phải; thân bước là màn trạm chất thải SCR-38/39/40 hiện có (biên nhận với khoa nằm ngay dưới kết quả thu gom), thanh tab riêng của trạm ẩn trong khung. Cùng ngôn ngữ nhìn với SCR-81: trạng thái dạng chấm nhỏ kèm chữ, màu chất thải luôn kèm chữ, một nút chính đặc mỗi màn, chuyển động 120/200 ms. |
| 02/12/2026 | Amendment A-173, người dùng duyệt demo HTML "Khu KSNK trên trang home" (`docs/design-refs/A-173/demo-ksnk.html`) và nói "Chốt, bắt đầu code" trong chat (FR-M9-48): thêm **SCR-83** Khu KSNK trong Page `tc-flow` — trang chọn vai trò (SCR-68) có nhóm "Kiểm soát nhiễm khuẩn" với năm thẻ khu (KSNK toàn viện, Giám sát tuân thủ, Giám sát NKBV, Vi sinh – Cách ly, Môi trường – Nghề nghiệp); trong khu, rail "★ Việc hôm nay" rồi "Mục làm việc" kèm số việc chờ (chỉ con số); "Việc hôm nay" là danh sách việc gộp, việc gấp trên cùng, nút "Làm ngay"; màn mục phẳng (không khung ngoài, không lặp tiêu đề), ô số liệu gọn một hàng, dải "Cần xử lý" trên cùng; ghi phiếu giám sát và vệ sinh tay có thanh chọn trạm AUDIT + quét thẻ. **SCR-84** Page `tc-ksnk` thành dashboard chỉ xem, mỗi màn có nút "Làm việc ở trang home". Cùng ngôn ngữ nhìn với SCR-81/82: một nút chính đặc mỗi màn, chấm nhỏ kèm chữ, chuyển động 120/200 ms. |
| 02/12/2026 | Bổ sung A-173 (người dùng: "giao diện quá rối, khó dùng", duyệt demo v2 `docs/design-refs/A-173/demo-ksnk-v2.html`, "Chốt, sửa code"): SCR-83 đổi rail trái thành thanh tab trên cùng (Hôm nay · mục chính · Thiết lập); Hôm nay có lời chào, ô việc lớn có hình và danh sách Cần xử lý (số to, một câu, một nút); Ghi phiếu theo 4 bước (khoa có thanh độ phủ → mẫu → chấm từng câu một màn với 3 nút lớn, tự sang câu sau → vòng điểm kết quả), thông tin phụ gộp trong "Thêm thông tin"; Vệ sinh tay 2 chạm (nghề → thời điểm → hành động) với số cơ hội và tỷ lệ to; Báo cáo bằng 3 số lớn, thanh tỷ lệ theo khoa và thẻ quyết định NC, bảng chi tiết gộp trong "Lọc và chi tiết"; việc ít làm (mẫu phiếu & lịch, hóa chất & thuê ngoài) gom vào tab Thiết lập, mỗi dòng một màn riêng. |
| 03/12/2026 | Bổ sung A-173 (người dùng: "tao đồng ý với bản v2 của 5 phân hệ, code đi"): khuôn v2 áp dụng cho cả 5 khu theo `docs/design-refs/A-173/demo-ksnk-v2-5khu.html` — KSNK toàn viện (Cơ cấu · Kế hoạch · Đào tạo · Thiết lập), Giám sát NKBV (Ca NKBV xác định theo bước · Theo dõi NKVM · Báo cáo · Thiết lập), Vi sinh – Cách ly (Vi sinh · Cách ly · Ổ dịch), Môi trường – Nghề nghiệp (Phơi nhiễm · Môi trường · Nước thải · ATTP · Thiết lập). |
| 03/12/2026 | Amendment A-174 (người dùng thử khu KSNK: "những màn hình tạo này tạo kia thì phải là màn hình mày tạo, không được sử dụng màn hình của frappe"; nội dung chỉ chiếm nửa màn): SCR-83 thêm màn form / danh sách / báo cáo riêng trong khu thay form Desk — tiêu đề + chấm trạng thái chữ, nhóm trường theo mục, lưới trường trải hết chiều rộng, ô bắt buộc có *, bảng con là các thẻ dòng có Thêm dòng / Xóa dòng, nút Lưu (chính) / Lưu và ghi sổ / Hủy chứng từ có bước xác nhận, nút Quay lại về màn mục; nội dung khu trải hết chiều rộng khung. |
| 03/12/2026 | Bổ sung A-174 (người dùng: "phần khoa KSNK này không sửa gì, trả về lại như cũ"): rút SCR-84 — Page `tc-ksnk` giữ nguyên như trước A-173 (không dải "chỉ để xem", không nút "Làm việc ở trang home", đủ nút thao tác theo vai trò). |
| 08/12/2026 | Amendment A-177 (người dùng gửi BA "Bổ sung RFID cho phân hệ Đồ vải (M3)" và nói "ok làm đi"): thêm **SCR-85..89** (mã BA SCR-RF-01..05). SCR-86 Gán thẻ và SCR-87 Phiên quét RFID (Thu gom / Nhập kho sạch / Cấp phát / Kiểm kê) là mục của rail khu Giặt là – Đồ vải trong Page `tc-flow` (form riêng, ô quét trên cùng có focus, bộ đếm tổng thẻ cỡ lớn, bảng theo loại, khung cảnh báo có chữ, một nút chính); SCR-85 Tra cứu món (thay thẻ, ghi hủy) và SCR-89 Hao hụt RFID ở nhóm Theo dõi của cùng khu; SCR-88 Điểm đọc là form Desk của R10. SCR-16 / SCR-18 (form thu gom / cấp phát của khu) thêm nút "Quét RFID". Màn Lô giặt (SCR-17) không đổi. |

## 1. Overview

TraceCore là phần mềm quản lý vận hành khoa Kiểm soát nhiễm khuẩn (CSSD) trên Frappe v15/ERPNext: truy xuất dụng cụ hai tầng mã (Set ID vĩnh viễn + Cycle ID một lần) qua 8 trạm T1–T8 với cổng kiểm soát 5 bước, quản lý đồ vải, [v1.11] chất thải y tế rắn, ERP nội bộ khoa (nhân sự, thiết bị, kho, chi phí, cơ số), và [v1.12, A-113] **KSNK toàn viện**: chương trình KSNK, giám sát tuân thủ, giám sát NKBV, vi sinh–cách ly–ổ dịch, vệ sinh môi trường, an toàn nghề nghiệp, an toàn thực phẩm (M11–M17) với bảng chỉ số cho Hội đồng KSNK (M9 mở rộng) — SRS §1.2. **17 phân hệ, 13 vai trò, 63 màn hình đã duyệt** (SCR-01..43 + SCR-47..66; SCR-44..46 đề xuất). Tài liệu này định nghĩa cấu trúc UI cho **4 surface** (mã surface là thuộc tính của màn hình; ID màn hình giữ nguyên `SCR-NN` theo quyết định 2026-10-17; v1.12 không thêm surface — ADR-002, D9):

| Mã | Surface | Dành cho | Nền tảng |
| :-- | :-- | :-- | :-- |
| `WEB` | Web desktop quản trị | R01, R02, R09, R10 — quản trị, danh mục, kho, chi phí, dashboard, báo cáo (EI-UI-001); [v1.12] R11 cấu hình/hồ sơ ca, R13 bảng chỉ số (chỉ đọc) | Frappe Desk tùy biến + Frappe page |
| `STN` | Trạm quét cảm ứng (kiosk) | R03–R07 tại T1–T7, trạm đồ vải, trạm/kho chất thải; R02 khi giải phóng mẻ (EI-UI-002) | Frappe page full-screen, Chromium kiosk 15–22", máy quét HID, in nhãn, cân |
| `PDA` | PDA Android (PWA) | R03/R05/R06/R07 di động tại T1/T5/T7, thu gom; R08 tại T8 (EI-UI-003); [v1.12] R11/R12 phiếu giám sát, mẫu số, báo phơi nhiễm (NFR-USAB-03, NFR-AVAIL-05) | Frappe PWA, offline queue IndexedDB |
| `DEPT` | Cổng khoa | R08 — xem phiếu cấp phát, cơ số khoa, thông báo thu hồi, đồ vải, chất thải khoa mình (EI-UI-004); [v1.12] R08/R12/trưởng khoa — mẫu số ngày, đợt thiết bị, gói dự phòng, cách ly, báo phơi nhiễm, chỉ số khoa mình | Frappe Website/Portal page |

Design-source mode: **Ingest #09 + Extract CSS #17 + ảnh** (fidelity `mapped`) — chi tiết design.md §9.

---

## Part A — Shared Core (tóm tắt; thẩm quyền ở design.md)

### A1. Brand and visual direction

Tin cậy – lâm sàng – một chiều: nền xám xanh nhạt, card trắng phẳng, navy làm chủ đạo, và **màu là mã khu/trạng thái** (đỏ bẩn, cam sạch, xanh lá vô khuẩn, navy khoa) chứ không trang trí. Zonebar 8 px trên cùng mọi màn cho biết đang ở khu nào. Provenance: #09 §3 + #17 CSS, kiểm chứng ảnh → design.md §1, §9.

### A2. Voice and tone

Ngắn, mệnh lệnh nhẹ, thuật ngữ QĐ 3671/QĐ-BYT, không "bạn". Lỗi chặn: kết quả → lý do → hành động kế tiếp, đỏ toàn khối, không modal. STN/PDA ngắn nhất; WEB cho phép câu dài hơn; DEPT thân thiện hơn một chút với người ngoài KSNK. Quy tắc microcopy: design.md §6.

### A3. Design language summary

Palette 7 màu thô + tint; Arial/Segoe UI với mã ở Courier New; thang 2/4 px; bán kính 4–8 px; không bóng. Mật độ: WEB dày (13–15 px), STN/PDA thưa và lớn (≥ 16 px, nút 48–56 px). Token: design.md §2 / tokens.json; component và trạng thái: design.md §4.

### A4. Accessibility standard

- **NFR-ACC-01** (Should, Active): WEB đạt WCAG 2.1 AA; STN/PDA tương phản ≥ 4,5:1, chữ ≥ 16 px, Đạt/Không đạt không chỉ bằng màu.
- **NFR-USAB-01** (Must): nút ≥ 48 px, dùng được khi đeo găng/màn ướt, thao tác chính ≤ 3 chạm sau quét.
- **NFR-USAB-02** (Must) + EI-UI-006: 100 % tiếng Việt QĐ 3671, nhãn có tiếng Anh phụ, 0 chuỗi chưa dịch trên 63 SCR.
- **NFR-USAB-03** (Must, [v1.12]): phiếu giám sát trên PDA — mỗi cơ hội vệ sinh tay ≤ 3 chạm, nút ≥ 48 px, chữ ≥ 16 px, dùng được một tay (SCR-51, SCR-52).
- **NFR-AVAIL-05** (Must, [v1.12]): phiếu giám sát, mẫu số, báo phơi nhiễm hoạt động offline ≥ 4 giờ và đồng bộ idempotent (SCR-51, 52, 55, 63).
- **NFR-PRIV-01** (Must, [v1.12]): mã người bệnh che trên mọi danh sách, báo cáo, file xuất của M13/M14; xem đầy đủ chỉ R01/R11 có lý do, ghi Audit Log (SCR-56..61, SCR-66).
- **NFR-L10N-01** (Must): định dạng ngày/giờ/số/tiền VN, múi giờ Asia/Ho_Chi_Minh.
- **FR-M9-14** (Must): mọi màn trạm/PDA có trạng thái loading/empty/error/offline rõ ràng kèm hành động.
Các NFR này **ưu tiên cao hơn nguồn ingest**; 5 cặp màu gốc không đạt AA đã được điều chỉnh (design.md §2.1). Quy tắc cơ học: design.md §5.

### A5. Cross-surface principles

1. **Quét trước – gõ sau**: màn thao tác luôn mở với ô quét có focus; gõ tay chỉ là ngoại lệ có đánh dấu nguồn (FR-M2-10, FR-M10-02.1).
2. **Chặn rõ ràng, không im lặng**: mọi từ chối quét hiển thị đỏ toàn khối với lý do + trạm hiện tại/bước còn thiếu và không ghi giao dịch (EI-UI-007, BRU-FLOW-002/004).
3. **Trạng thái luôn thấy**: badge + stepper trên mọi chứng từ; gate panel 5 cổng ở T3–T7 và truy xuất.
4. **Hành động hủy không xóa**: chứng từ đã ghi sổ chỉ Hủy (bản ghi hủy) hoặc lập phiếu điều chỉnh; xác nhận bằng PIN/thẻ khi nghiệp vụ yêu cầu (R02 giải phóng, R01 duyệt ghi đè — PIN 6 số, NFR-SEC-01).
5. **Offline minh bạch**: chỉ báo mạng + số giao dịch chờ ở foot rail/footer PDA; Ghi sổ vẫn bật khi offline (FR-M9-06, NFR-AVAIL-02); xung đột đồng bộ đưa R02 (SCR-33).
6. **Thiết bị ngoại vi không chặn nghiệp vụ**: in → hàng đợi; cân → nhập tay ghi nguồn (NFR-AVAIL-04).
7. **Một chiều theo khu**: rail STN chỉ liệt kê trạm thuộc khu của máy; R08 chỉ thấy dữ liệu khoa mình (NFR-SEC-07).
8. **Thuật ngữ và mã nhất quán**: cùng tên trạng thái, cùng nhãn T1–T8, mã luôn mono trên mọi surface và nhãn in.
9. **[v1.12] Một engine phiếu, nhiều nơi ghi**: mọi phiếu giám sát (vệ sinh tay, phòng ngừa chuẩn, gói dự phòng, VSMT, đơn vị thuê ngoài, ATTP, tự đánh giá) là cùng `Audit Session` trên cùng `Audit Template` có phiên bản (ADR-015); PDA/DEPT ghi, WEB cấu hình và xem; R13 chỉ xem số liệu tổng hợp.
10. **[v1.12] Dữ liệu sức khỏe tối thiểu**: không có ô họ tên người bệnh ở bất kỳ màn nào; mã BN hiện dạng che (`***1234`) mặc định; M16 không có ô kết quả xét nghiệm/chẩn đoán nhân viên (FR-M16-06).

---

## Part B — Surfaces

### B1. Web desktop quản trị — surface code `WEB`

**Users & jobs** (SRS §2.3): **R01** Trưởng khoa KSNK — duyệt ghi đè cơ số trong 5 phút, theo dõi thu hồi/sự cố, xem giá thành, báo cáo, duyệt bảng giá, cấu hình cơ số (UC-30, UC-32, UC-37). **R02** Điều dưỡng trưởng — master data M1/M3/M4/M5, giải phóng mẻ, NC-CAPA, kiểm kê, xử lý xung đột offline (UC-01..04, 10, 14, 15, 19, 20, 22, 31). **R09** Kế toán/Vật tư — chi phí, bảng giá, nhập kho theo lô/hạn, giá thành, hợp đồng đơn vị xử lý (UC-24, 27, 28, 29, 36-A1). **R10** Quản trị — khu/trạm/thiết bị/người dùng/mẫu nhãn, audit, import danh mục (UC-21, 33, 39); [v1.12] cài đặt chương trình KSNK (số giường, tuyến), hồ sơ ánh xạ cột nhập file (UC-40, UC-57). **[v1.12] R01** thêm: cơ cấu KSNK, kế hoạch năm, văn bản nội bộ, họp Hội đồng, duyệt mẫu phiếu, định nghĩa ca, khóa kỳ, điều tra ổ dịch, vùng vệ sinh (UC-40..43, 48, 53, 54). **[v1.12] R11** Giám sát viên KSNK — Desk: lịch giám sát, hồ sơ ca NKBV, NKVM, import vi sinh, mẫu môi trường, hồ sơ phơi nhiễm, báo cáo (UC-43, 45, 47..51, 54, 55); PDA khi đi khoa. **[v1.12] R13** Hội đồng KSNK & Ban Giám đốc — Desk **chỉ đọc**: bảng chỉ số, báo cáo Hội đồng, ghi sổ kế hoạch năm (UC-41, UC-57); không thấy từng người bệnh. Bối cảnh: văn phòng, chuột + bàn phím, 25–40 người đồng thời, ưu tiên mật độ và tốc độ.

**IA & navigation**: Frappe Desk với sidebar module theo 17 phân hệ (M1–M10 + [v1.12] M11–M17) + Workspace "Tổng quan hôm nay" cho R01/R02 (ảnh 02) và [v1.12] Workspace **"KSNK toàn viện"** cho R01/R11/R13 (bảng chỉ số SCR-66, việc cần làm: phiếu chưa làm, mẫu số thiếu, cách ly đang mở, phơi nhiễm đang theo dõi, mẫu môi trường trễ). Zonebar web (blue) dưới navbar. Mỗi DocType có List View (filter bar, badge, hành động hàng loạt) và Form; các màn Dashboard/Report là Frappe page/Insights. Trung tâm thông báo (SCR-42) là chuông trên navbar + trang danh sách. [v1.12] 7 module mới trong sidebar theo tên Module Def: Infection Program, Compliance Audit, HAI Surveillance, Microbiology, Environmental Hygiene, Occupational Safety, Food Safety (nhãn hiển thị tiếng Việt qua `_()`; thứ tự sau M10, trước Báo cáo quản trị — theo NAV-02 không hiện tiền tố M11–M17). **[A-131]** Đường vào chính của các màn WEB M11–M17 và M9 mở rộng là **một màn quản lý** — Page `tc_ksnk` (`/app/tc-ksnk/<màn>`): rail trái 250 px chia nhóm KSNK toàn viện · Giám sát tuân thủ · Giám sát NKBV · Vi sinh – cách ly · Môi trường – nghề nghiệp (mục theo vai trò, badge số việc chờ), crumb, tiêu đề + tag SCR/UC + badge, bộ lọc năm/kỳ/khoa dùng chung giữa các màn (giữ trong URL), actions bar đáy. Workspace "KSNK toàn viện" và sidebar module chỉ còn là lối tắt; List/Form Desk của DocType M11–M17 dành cho R10 quản trị. R13 vào Page thấy SCR-66 làm trang chủ (chỉ đọc); R12 được chuyển sang Cổng khoa.

```mermaid
graph TD
    root["WEB · Frappe Desk"]
    root --> home["Tổng quan hôm nay (SCR-32)"]
    root --> m1["M1 Danh mục dụng cụ & bộ"]
    root --> m2["M2 Chuỗi tái xử lý & truy xuất"]
    root --> m3["M3 Đồ vải"]
    root --> m4["M4 Nhân sự & chứng chỉ"]
    root --> m5["M5 Thiết bị & bảo trì"]
    root --> m6["M6 Kho vật tư tiêu hao"]
    root --> m7["M7 Chi phí & giá thành"]
    root --> m8["M8 Cơ số & vượt ngưỡng"]
    root --> m9["M9 Báo cáo, quản trị"]
    root --> m10["M10 Chất thải y tế"]
    root --> m11["M11 Chương trình KSNK (v1.12)"]
    root --> m12["M12 Giám sát tuân thủ (v1.12)"]
    root --> m13["M13 Giám sát NKBV (v1.12)"]
    root --> m14["M14 Vi sinh, cách ly, ổ dịch (v1.12)"]
    root --> m15["M15 Vệ sinh môi trường (v1.12)"]
    root --> m16["M16 An toàn nghề nghiệp (v1.12)"]
    root --> m17["M17 ATTP & truyền thông (v1.12)"]
    root --> ksnk["Page tc_ksnk — màn quản lý KSNK toàn viện (A-131)"]
    root --> notif["Thông báo (SCR-42)"]
    m1 --> s01["SCR-01 Dụng cụ"] 
    m1 --> s02["SCR-02 Loại bộ & BOM"]
    m1 --> s03["SCR-03 Set ID & thẻ"]
    m1 --> s04["SCR-04 Loaner"]
    m2 --> s14["SCR-14 Truy xuất & thu hồi"]
    m2 --> s15["SCR-15 NC / CAPA"]
    m2 --> s2v["Xem chứng từ trạm (SCR-05..12, read-only)"]
    m3 --> s3v["Xem phiếu đồ vải (SCR-16..18)"]
    m4 --> s19["SCR-19 Hồ sơ nhân sự"]
    m4 --> s20["SCR-20 Ma trận năng lực & ca"]
    m5 --> s21["SCR-21 Thiết bị & chương trình"]
    m5 --> s22["SCR-22 Bảo trì, kiểm định, sự cố"]
    m6 --> s24["SCR-24 Nhập kho"]
    m6 --> s25["SCR-25 Xuất kho / tiêu hao"]
    m6 --> s26["SCR-26 Kiểm kê"]
    m7 --> s27["SCR-27 Chi phí"]
    m7 --> s28["SCR-28 Bảng định giá"]
    m7 --> s29["SCR-29 Giá thành"]
    m8 --> s30["SCR-30 Cấu hình cơ số"]
    m8 --> s31["SCR-31 Ghi đè có phê duyệt"]
    m9 --> s32["SCR-32 Dashboard & sổ tiệt khuẩn"]
    m9 --> s33["SCR-33 Khu, trạm, người dùng, audit"]
    m9 --> s43["SCR-43 Import / Export"]
    m10 --> s40b["SCR-40 Đơn vị xử lý & hợp đồng (phần danh mục)"]
    m10 --> s41["SCR-41 Báo cáo chất thải & sự cố"]
    m11 --> s47["SCR-47 Cơ cấu KSNK: cài đặt, Hội đồng, mạng lưới"]
    m11 --> s48["SCR-48 Kế hoạch năm, họp Hội đồng, văn bản nội bộ"]
    m11 --> s49["SCR-49 Đào tạo, thực tập, cải tiến (báo cáo)"]
    m12 --> s50["SCR-50 Mẫu phiếu & lịch giám sát"]
    m12 --> s53["SCR-53 Báo cáo tuân thủ & phản hồi khoa"]
    m12 --> s54["SCR-54 Hóa chất KSNK, đơn vị thuê ngoài"]
    m13 --> s56["SCR-56 Ca NKBV & kỳ báo cáo"]
    m13 --> s57["SCR-57 Giám sát NKVM"]
    m13 --> s58["SCR-58 Báo cáo NKBV/NKVM, cụm ca, cắt ngang"]
    m14 --> s59["SCR-59 Import vi sinh, đa kháng, kháng thuốc"]
    m14 --> s60["SCR-60 Lệnh cách ly & phòng cách ly"]
    m14 --> s61["SCR-61 Ổ dịch & khai báo bệnh truyền nhiễm"]
    m15 --> s62["SCR-62 Vùng, ngưỡng, mẫu môi trường, hạ tầng"]
    m15 --> s67["SCR-67 Nước thải y tế"]
    m16 --> s64["SCR-64 Hồ sơ phơi nhiễm, tiêm chủng, báo cáo"]
    m17 --> s65["SCR-65 ATTP & truyền thông người bệnh"]
    ksnk --> s66["SCR-66 Bảng chỉ số KSNK, báo cáo Hội đồng, QĐ 38"]
    m9 --> s43b["SCR-43 Hồ sơ ánh xạ cột nhập file (tái dùng, FR-M9-28)"]
```

**Key flows**

*[v1.12] Duyệt mẫu phiếu → lịch giám sát → phản hồi khoa [UC-43, UC-45]* — R01 duyệt phiên bản mẫu trên SCR-50 (khóa nội dung; sửa = phiên bản mới) → R01/R02 lập lịch (mẫu, khoa, tần suất, cỡ mẫu tối thiểu, người phụ trách) → hệ thống sinh việc theo kỳ → phiếu ghi trên PDA (SCR-51/52) → ghi sổ → SCR-53 hiện điểm, mục không đạt, phản hồi gửi trưởng khoa/mạng lưới viên; mục trọng yếu không đạt → nút "Mở NC" tới SCR-15 (Incident CAPA loại Compliance). Tỷ lệ dưới `min_sample` hiện nhãn chữ "Chưa đủ mẫu" (không chỉ màu).

*[v1.12] Ca NKBV → khóa kỳ → bảng chỉ số [UC-48, UC-57]*:

```mermaid
flowchart LR
    a(["R11 tạo ca Nghi ngờ (SCR-56)"]) --> b["Đối chiếu định nghĩa ca phiên bản hiệu lực tại ngày khởi phát"]
    b --> c{"Xác định?"}
    c -->|"Loại trừ + lý do"| x["Ca Loại trừ · Audit Log"]
    c -->|"Xác định (R11/R01)"| d["Ca Xác định · mã BN che"]
    d --> e["R01 khóa kỳ tháng (SCR-56)"]
    e --> f["Tính & lưu IC Indicator Value (locked)"]
    f --> g["SCR-66 bảng chỉ số · báo cáo 1 trang PDF cho R13 (ngày làm việc thứ 5)"]
    g --> h["SCR-66 view DEPT: chỉ số khoa cạnh toàn viện"]
    e -->|"Mở khóa chỉ R01 có lý do"| e
```

*Duyệt ghi đè cơ số [UC-31, UC-38]* — R01 nhận thông báo → mở đề nghị → PIN → T4 được sinh Cycle ID.

```mermaid
flowchart LR
    n(["Thông báo: Đề nghị ghi đè"]) --> d["SCR-32 alert 'Xem và duyệt'"]
    d --> o["SCR-31 chi tiết: chu trình/cơ số, lý do R04"]
    o --> q{"Duyệt?"}
    q -->|"Duyệt + PIN"| a["Ghi số chu trình thêm, thời hạn; audit"]
    q -->|"Từ chối + lý do"| r["Set Unit → Hết vòng đời, chờ thanh lý"]
    a --> t["T4 SCR-08 mở khóa sinh Cycle ID"]
    r --> done(["Kết thúc"])
    t --> done
```

*Thu hồi theo Load ID [UC-14, UC-38]* — xem Part C (liên surface).

*Giải phóng mẻ có BI [UC-10]* — R02 tại WEB hoặc STN T5b: xem tổng hợp chỉ thị → PIN → Cách ly (đặt giờ đọc BI) → BI âm tính → Đã giải phóng → gói vào kho.

*Import danh mục ban đầu [UC-39]* — chọn loại → tải mẫu → tải lên → xem trước lỗi theo dòng → ghi sổ dòng hợp lệ → import ảnh zip → báo mã không khớp.

**Screen inventory** — xem bảng hợp nhất §B5 (lọc cột Surface = WEB: 22 màn v1.11 + [v1.12] 16 màn SCR-47..50, 53, 54, 56..62, 64..66 + SCR-42 chung).

**Surface-specific components**: Frappe List View/Report View với indicator màu token; Filter bar (ngày/khu/máy/khoa/trạng thái, #09); Workspace cards; Insights chart; Print Format (sổ tiệt khuẩn điện tử, báo cáo BYT/TT 20; [v1.12] báo cáo Hội đồng 1 trang, báo cáo NKVM/NK hồi sức/kháng thuốc theo ánh xạ cột); Data Import wizard (SCR-43; [v1.12] + hồ sơ ánh xạ cột lưu được, xem trước lỗi theo dòng cho mẫu số, phẫu thuật, vi sinh WHONET/CSV, hóa chất); Audit timeline (SCR-33); Tabs Thông tin / Chi tiết / Lịch sử (Master Form); [v1.12] **template builder** mẫu phiếu (bảng con mục: nhóm, trọng số, trọng yếu, "Không áp dụng" được, phiên bản chỉ đọc sau duyệt — SCR-50); **epi curve** (biểu đồ cột theo ngày khởi phát, Insights/Frappe chart, SCR-61); **ô mã BN che** (`***1234`, nút "Xem đầy đủ" mở hộp lý do, chỉ R01/R11); **bảng chỉ số** (KPI tile: giá trị kỳ gần nhất · mục tiêu · xu hướng 12 tháng dạng sparkline · cỡ mẫu; mẫu số 0 hiện chữ "Không tính" — BRU-RPT-001).

**Token overrides**: row-height 34 px và `button-table` trong bảng; font body 15 px trong page tùy biến, Desk chuẩn giữ 13 px. Dark mode tùy chọn. (design.md §2.2, §4.20)

### B2. Trạm quét cảm ứng — surface code `STN`

**Users & jobs**: **R03** khu bẩn — T1 tiếp nhận (quét thẻ giao + Set ID, xác nhận thành phần, ghi chú bất thường), T2 nạp/dỡ máy rửa (UC-05, UC-06). **R04** khu sạch — T3 kiểm đếm theo BOM có ảnh, T4 đóng gói (tick dụng cụ, quét lô chỉ thị, nhắc tra dầu, sinh Cycle ID, in nhãn đúng loại), đề nghị ghi đè (UC-07, UC-08, UC-31). **R05** tiệt khuẩn — test ngày, T5 nạp mẻ, T5b dỡ/nhập kết quả (UC-23, UC-09, UC-10, UC-25). **R06** kho vô khuẩn — T6 nhập kệ FEFO, T7 cấp phát + ký (UC-11, UC-12, UC-26). **R07** đồ vải & chất thải — cân, lô giặt, cấp phát đồ vải; [v1.11] thu gom, kho lưu giữ tạm, bàn giao chất thải (UC-16..18, UC-34..36). **R02** — giải phóng mẻ bằng PIN tại T5b. Bối cảnh (SRS §2.3 "đặc điểm chung R03–R07"): theo ca, **đeo găng, màn ướt**, 120–200 bộ/ngày, phản hồi quét ≤ 1 s (NFR-PERF-01), cảnh báo đỏ toàn màn khi chặn, ≤ 3 chạm, phiên thẻ 8 giờ tự khóa 10 phút.

**IA & navigation**: full-screen kiosk; rail trái liệt kê **chỉ các trạm thuộc khu của máy** (#17 `STATIONS`: khu bẩn T1–T2 · khu sạch T3–T5 · khu vô khuẩn T5b–T7; trạm đồ vải và trạm chất thải là khu riêng). Mỗi trạm = một màn chính theo archetype Form chứng từ (header mã + badge + stepper · scan box · kết quả · actions bar). Không breadcrumb sâu: Trang chủ › Trạm Tn › tên màn.

```mermaid
graph TD
    root["STN · Kiosk theo khu"]
    root --> login["Quét thẻ vào trạm (năng lực + chứng chỉ, EI-UI-005)"]
    login --> dirty["Khu bẩn (zonebar đỏ)"]
    login --> clean["Khu sạch (zonebar cam)"]
    login --> sterile["Khu vô khuẩn (zonebar xanh lá)"]
    login --> linen["Trạm đồ vải"]
    login --> waste["Trạm / kho chất thải (zonebar đen)"]
    dirty --> s05["SCR-05 T1 Tiếp nhận đồ bẩn"]
    dirty --> s06["SCR-06 T2 Lô rửa: nạp · dỡ"]
    clean --> s07["SCR-07 T3 Kiểm tra – lắp ráp"]
    clean --> s08["SCR-08 T4 Đóng gói & Cycle ID"]
    clean --> s09["SCR-09 T5 Nạp mẻ"]
    clean --> s23["SCR-23 Test hằng ngày"]
    sterile --> s10["SCR-10 T5b Giải phóng mẻ / cách ly"]
    sterile --> s11["SCR-11 T6 Kho vô khuẩn"]
    sterile --> s12["SCR-12 T7 Cấp phát"]
    linen --> s16["SCR-16 Thu gom đồ vải"]
    linen --> s17["SCR-17 Lô giặt"]
    linen --> s18["SCR-18 Cấp phát đồ vải"]
    waste --> s38["SCR-38 Thu gom chất thải"]
    waste --> s39["SCR-39 Kho lưu giữ tạm"]
    waste --> s40["SCR-40 Bàn giao đơn vị xử lý"]
    root --> notif["SCR-42 Thông báo (badge trên rail)"]
```

**Key flows**

*T1 Tiếp nhận nhiều bộ có kiểm đếm [UC-05]* (ảnh 07, 08):

```mermaid
flowchart LR
    s(["Quét thẻ NV khoa giao"]) --> v{"Thẻ hợp lệ?"}
    v -->|"không"| e1["alert-error: Thẻ không đăng ký"] --> s
    v -->|"có"| b["Hiện tên + khoa trả (1 lần/phiếu)"]
    b --> q["Quét Set ID"]
    q --> c{"Trạng thái hợp lệ? (BRU-FLOW-002)"}
    c -->|"không"| e2["alert-error: đang ở <trạm>, R02 có thể cưỡng bức"] --> q
    c -->|"có"| bom["BOM + ảnh thực tế · tick từng dòng / Xác nhận tất cả · ghi chú bất thường"]
    bom --> ok["Xác nhận bộ → Chờ rửa (cờ Cần xem xét nếu có ghi chú)"]
    ok --> q
    ok --> g["Ghi sổ phiếu (n bộ) · In biên nhận"]
    g --> done(["Về ô quét"])
```

*T2 Lô rửa: quét máy → quét bộ → Hoàn thành nạp → dỡ (tự động / nhập tay có xác nhận) [UC-06]* (ảnh 09, 10): máy phải Sẵn sàng (test ngày, kiểm định) trước khi ô quét bộ mở khóa; mã lô `LR-YYMMDD-NN` tự sinh khi Hoàn thành nạp; khi dỡ phải quét đủ QR máy + QR lô; Không đạt → mọi bộ về Xử lý lại, NC tự tạo.

*T4 Đóng gói & sinh Cycle ID [UC-08, UC-31]* (ảnh 12, 13):

```mermaid
flowchart LR
    s(["Quét Set ID đã lắp ráp"]) --> g{"Cổng T1–T3 Đạt?"}
    g -->|"không"| e["alert-error: bước còn thiếu"] --> s
    g -->|"có"| p["BOM ảnh thực tế · tick từng dụng cụ · nhắc tra dầu (Đã bảo dưỡng / Hoãn)"]
    p --> ci["Quét lô chỉ thị hóa học (khớp phương pháp, còn hạn)"]
    ci --> pk["Chọn loại gói · hạn lưu · loại nhãn theo phương pháp"]
    pk --> par{"Cơ số? (M8)"}
    par -->|"vượt"| ov["Chặn sinh mã · Đề nghị ghi đè (lý do) → R01/R02"] --> done
    par -->|"OK"| cy["Xác nhận hoàn thành → Cycle ID tự sinh"]
    cy --> pr{"Máy in đúng loại nhãn?"}
    pr -->|"lỗi"| qp["Giữ Cycle ID · hàng đợi in · chặn in sai loại"] --> done
    pr -->|"OK"| lb["In nhãn hấp/plasma · Label preview"] --> done(["Về ô quét"])
```

*T5 → T5b Mẻ tiệt khuẩn và giải phóng [UC-09, UC-10]* (ảnh 14, 15): quét QR máy → chương trình → quét Cycle ID từng gói (cổng T4 Đạt) → Hoàn thành nạp → `ME-YYMMDD-NN`; dỡ tại T5b: quét máy + mã mẻ → kết quả tự động hoặc nhập tay có xác nhận → chỉ thị hóa học/Bowie-Dick → R02 PIN giải phóng → có BI: Cách ly đặt giờ đọc → âm tính → Đã giải phóng.

*T6/T7 Kho và cấp phát [UC-11, UC-12]* (ảnh 16, 17): quét Cycle ID → gate panel đủ 5 cổng → quét mã kệ; cấp phát: chọn khoa (tồn/cơ số) → quét gói (FEFO) → quét thẻ người nhận / ký → in phiếu.

*Thu gom → lưu giữ → bàn giao chất thải [UC-34, UC-35, UC-36]*: quét thẻ người giao → chọn/quét loại (mã màu lớn + chữ) → số túi + cân (hoặc nhập tay xác nhận) → QR `CT-` từng túi, in nhãn, biên nhận ký; kho: quét vị trí `KE-` → quét túi (khớp loại) → thời gian còn lại, nhiệt độ; bàn giao: chọn đơn vị (giấy phép còn hiệu lực) → FIFO → cân → chênh lệch > 5 % cần R02 → chứng từ CTNH → ký hai bên → chi phí M7.

**Screen inventory** — §B5, Surface = STN: 15 màn.

**Surface-specific components** (design.md §4): scan-box với chips; stepper T1–T8; gate panel 5 cổng; BOM checklist ảnh thực tế + tray; label preview hấp/plasma; manual-entry form có tick xác nhận (FR-M2-10); zonebar; actions bar 56 px; offline banner; nhắc bảo dưỡng; signature pad; màn **trợ giúp theo trạm** (FR-M9-15, Could) mở từ rail.

**Token overrides**: chữ sàn 16 px, body 19 px, ô quét 24 px, nút 48/56 px, checkbox 32 px, row 48 px, gap nút 12 px (tokens.json `surface-override.STN`).

### B3. PDA Android (PWA) — surface code `PDA`

**Users & jobs**: R03 (T1 tiếp nhận tại xe trả, SCR-34), R05 (T5 quét gói vào mẻ, SCR-35), R06 (T7 cấp phát tại khoa, SCR-36), R08 (T8 quét sử dụng trước rạch da — 1 chạm, SCR-37), R07 (thu gom chất thải tại khoa với cân di động, SCR-38). **[v1.12] R11** Giám sát viên KSNK (mọi khoa) và **R12** Mạng lưới viên KSNK (chỉ khoa mình) — đi buồng ghi phiếu giám sát: cơ hội vệ sinh tay (SCR-51), phiếu theo mục (SCR-52), mẫu số ngày & đợt thiết bị (SCR-55); mọi nhân viên có thẻ — báo phơi nhiễm ≤ 3 bước (SCR-63). Bối cảnh: di chuyển, **một tay**, găng; màn 5–6"; mất Wi-Fi giữa khoa → **offline queue bắt buộc** (EI-UI-003, FR-M9-06; [v1.12] NFR-AVAIL-05 ≥ 4 giờ cho phiếu, mẫu số, báo phơi nhiễm; đồng bộ idempotent qua `tracecore.v1.audit.record_opportunity` / `audit.submit_session` / `hai.census_upsert` / `hai.device_episode` / `exposure.report`). [v1.12] NFR-USAB-03: mỗi cơ hội vệ sinh tay ≤ 3 chạm, nút ≥ 48 px, chữ ≥ 16 px.

**IA & navigation**: không rail; sau quét thẻ vào app là **màn chọn chức năng 2×2 nút lớn** theo vai trò ([v1.12] R11/R12 thấy nhóm **"Giám sát KSNK"**: Phiếu giám sát · Mẫu số & đợt thiết bị · Báo phơi nhiễm · Hàng đợi; R12 có thêm ô "Khoa của tôi" cố định, không chọn khoa khác); mỗi chức năng là một màn PDA Mobile (#09 archetype): top bar (giờ · người · mạng · số chờ) · zonebar ([v1.12] zonebar dept navy khi ở khoa) · ô quét toàn rộng ([v1.12] phiếu giám sát không có ô quét; thay bằng **thanh ngữ cảnh** khoa · vị trí · mẫu phiên bản, cố định trên cùng) · thẻ kết quả · 1–2 nút lớn · footer. Luồng 3 chạm theo #09 §8.

```mermaid
graph TD
    root["PDA · PWA"]
    root --> login["Quét thẻ / PIN"]
    login --> menu["Chọn chức năng (2×2 theo vai trò)"]
    menu --> s34["SCR-34 Tiếp nhận (T1): chọn khoa → quét liên tục → Xác nhận"]
    menu --> s35["SCR-35 Nạp mẻ (T5): quét QR máy → quét gói → Bắt đầu"]
    menu --> s36["SCR-36 Cấp phát (T7): chọn khoa → quét gói → quét thẻ nhận"]
    menu --> s37["SCR-37 Sử dụng (T8): quét gói → mã BN → Xác nhận"]
    menu --> s38["SCR-38 Thu gom chất thải (thẻ giao → loại → cân)"]
    menu --> rc["Xác nhận thu hồi tại khoa (UC-14 bước 5)"]
    menu --> q["Hàng đợi offline & đồng bộ"]
    menu --> ic["Giám sát KSNK (v1.12, R11/R12)"]
    ic --> s51["SCR-51 Vệ sinh tay: chọn khoa → mẫu → ghi cơ hội → Ghi sổ"]
    ic --> s52["SCR-52 Phiếu theo mục: chọn khoa → mẫu → chấm mục → Ghi sổ"]
    ic --> s55["SCR-55 Mẫu số ngày & đợt thiết bị"]
    ic --> s63["SCR-63 Báo phơi nhiễm (3 bước)"]
    root --> notif["SCR-42 Thông báo (badge)"]
```

**Key flows**

*Quét sử dụng cho bệnh nhân [UC-13]* (ảnh 19):

```mermaid
flowchart LR
    s(["Quét Cycle ID"]) --> v{"Hiệu lực? (BRU-ID-003, FR-M2-18)"}
    v -->|"Đã dùng / Quá hạn / Thu hồi"| e["alert-error toàn khối: lý do + ngày · Trả về KSNK"] --> s
    v -->|"khoa khác"| w["alert-warn: tiếp tục có lý do"] --> f
    v -->|"OK"| f["Nhập mã BN · ca mổ · PTV · phòng (không HIS)"]
    f --> c["Xác nhận (1 chạm)"]
    c --> o{"Mạng?"}
    o -->|"offline"| q["Lưu hàng đợi · badge số chờ"] --> done
    o -->|"online"| ok["Usage Record · Cycle ID hết hiệu lực · tạo yêu cầu trả đồ bẩn"] --> done(["Toast 'Đã ghi' · về ô quét"])
```

*Tiếp nhận di động [UC-05]*: như SCR-05 nhưng BOM hiển thị dạng danh sách dọc cuộn, ảnh 64 px, "Xác nhận tất cả" nổi trên cùng; ghi chú bất thường bằng ô text + chụp ảnh camera PDA.

*Đồng bộ sau offline*: màn hàng đợi liệt kê giao dịch theo thời gian, trạng thái Chờ/Đang gửi/Lỗi; xung đột → gắn cờ, báo R02 (SCR-33); [v1.12] phiếu giám sát/mẫu số/phơi nhiễm chờ đồng bộ hiện cùng hàng đợi, xung đột (mẫu số trùng ngày–khoa) báo R11.

*[v1.12] Ghi cơ hội vệ sinh tay [UC-44]* (SCR-51; FR-M12-04, FR-M12-10, BRU-AUD-002/004):

```mermaid
flowchart LR
    s(["Chọn khoa · vị trí · mẫu (1 lần/phiếu)"]) --> o["Cơ hội mới: thời điểm (5 nút lớn) → nghề nghiệp (chip) → hành động (Rửa nước · Chà cồn · Không) = 3 chạm"]
    o --> v{"Người được quan sát = người giám sát?"}
    v -->|"có"| e["alert-error toàn khối: Không tự đánh giá (BRU-AUD-004) · không lưu"] --> o
    v -->|"không"| k["Lưu cục bộ · bộ đếm cơ hội + tỷ lệ tạm trên thanh ngữ cảnh"]
    k --> o
    k --> g["Ghi sổ phiếu (n cơ hội)"]
    g --> n{"Mạng?"}
    n -->|"offline"| q["Hàng đợi · badge số chờ"] --> done
    n -->|"online"| ok["submit_session idempotent · tỷ lệ tuân thủ · phản hồi khoa"] --> done(["Toast 'Đã ghi' · phiếu mới"])
```

*[v1.12] Phiếu theo mục [UC-44, UC-54, UC-56]* (SCR-52): danh sách mục cuộn dọc, mỗi mục một hàng 48 px với 3 nút chữ **Đạt / Không đạt / Không áp dụng** (không chỉ màu; mục trọng yếu có nhãn chữ "Trọng yếu"); gói dự phòng chấm tất-cả-hoặc-không gắn đợt thiết bị đang mở (chọn từ danh sách đợt của khoa); mục Không đạt bắt buộc ghi chú ngắn hoặc ảnh; nút Ghi sổ full-width 56 px cố định dưới cùng.

*[v1.12] Mẫu số ngày & đợt thiết bị [UC-47]* (SCR-55): form 1 cột, ô số lớn (số BN nằm viện, số BN thở máy, CVC, thông tiểu) điền sẵn giá trị hôm qua; một bản ghi mỗi (ngày, khoa) — trùng thì hiện bản đã có để sửa; đợt thiết bị: nút "Mở đợt" / "Đóng đợt" theo mã BN che, ngày đặt/rút.

*[v1.12] Báo phơi nhiễm [UC-55]* (SCR-63, FR-M16-01): 3 bước cố định, nhãn chip "1 Loại & thời điểm / 2 Hoàn cảnh / 3 Xác nhận" [A-137] — (1) loại phơi nhiễm (5 nút lớn) + thời điểm (mặc định bây giờ, sửa được), (2) hoạt động / thiết bị gây phơi nhiễm, nguồn đã biết? (Có / Không / Chưa rõ) và mã BN nguồn tùy chọn (ô mật khẩu, không hiện lại dạng rõ), (3) xác nhận và Gửi; PDA ở Page `station`, DEPT ở trang Portal riêng `/ksnk-khoa/bao-phoi-nhiem` (nhân viên báo cho mình; R08/R12 báo thay nhân viên cùng khoa) [A-137]; sau gửi hiện quy trình xử trí ban đầu của bệnh viện (văn bản cấu hình) và thông báo R01/R11 ngay; không có ô kết quả xét nghiệm hay chẩn đoán (FR-M16-06).

**Screen inventory** — §B5, Surface = PDA: 4 màn chính (SCR-34..37) + SCR-38 dùng chung với STN; [v1.12] + SCR-51 (PDA), SCR-52, SCR-55, SCR-63 (PDA + DEPT), SCR-57 (view PDA theo dõi sau ra viện).

**Surface-specific components**: top bar PDA; menu 2×2; sheet full-screen thay modal; camera capture; rung/âm khi quét; hàng đợi offline; nút full-width 56 px; chip current thay stepper đầy đủ; [v1.12] **thanh ngữ cảnh phiếu** (khoa · vị trí · mẫu v.n · đếm cơ hội/mục), **bộ nút thời điểm** 5 ô lớn (5 thời điểm vệ sinh tay), hàng **Đạt / Không đạt / Không áp dụng** 3 nút chữ, ô số lớn kiểu numpad.

**Token overrides**: body 21 px, nút 56 px full-width, padding 12, safe-area (tokens.json `surface-override.PDA`).

### B4. Cổng khoa — surface code `DEPT`

**Users & jobs**: **R08** Nhân viên khoa sử dụng (phòng mổ/khoa lâm sàng) — người ngoài KSNK, ít thời gian, chỉ thấy khoa mình (NFR-SEC-07): xem bộ tại khoa so với cơ số, phiếu cấp phát đã nhận, **xác nhận gói thu hồi**, gửi trả đồ bẩn / đề nghị cấp, đồ vải đã nhận, kg chất thải và NC phân loại sai của khoa (FR-M10-07.3), tra cứu gói theo chuỗi 8 trạm (ảnh 21), và quét sử dụng khi dùng máy tính phòng mổ (SCR-13). **[v1.12]** R08 (điều dưỡng khoa), **R12** Mạng lưới viên KSNK và **trưởng khoa** dùng Cổng khoa để: nhập **mẫu số ngày** và mở/đóng **đợt thiết bị** (SCR-55), chấm **phiếu gói dự phòng** hằng ngày cho đợt đang mở (SCR-52 view khoa), tạo **lệnh cách ly** và xem danh sách cách ly đang mở của khoa (SCR-60), **báo phơi nhiễm** (SCR-63), xem **chỉ số KSNK của khoa mình** cạnh trung bình toàn viện và danh sách việc cần làm (SCR-66 view DEPT, FR-M9-26), nhận phản hồi phiếu giám sát của khoa (SCR-53 view DEPT). **Quy tắc phạm vi:** R08 và R12 chỉ thấy khoa mình qua User Permission `Department` (NFR-SEC-07, NFR-SEC-09); không có ô chọn khoa khác; mã BN hiện dạng che. Thiết bị: trình duyệt trên máy tính phòng mổ (có thể cảm ứng) hoặc PDA.

**IA & navigation**: trang web đơn giản (Frappe Portal page), rail 7 mục theo #17 R08 (ảnh 18–21) + [v1.12] nhóm **"KSNK khoa"** (Mẫu số hôm nay · Gói dự phòng · Cách ly · Báo phơi nhiễm · Chỉ số khoa · Phản hồi giám sát), zonebar dept (navy). Không có form phức tạp; ưu tiên bảng đọc và nút xác nhận lớn; [v1.12] mục "Mẫu số hôm nay" có badge chữ "Thiếu" khi chưa nhập đến 10:00 (FR-M13-03).

```mermaid
graph TD
    root["DEPT · Cổng khoa (R08)"]
    root --> stock["Bộ tại khoa & cơ số (đề xuất SCR-44)"]
    root --> use["SCR-13 Quét sử dụng (khung PDA trên web)"]
    root --> ret["Gửi trả đồ bẩn / Đề nghị cấp (đề xuất SCR-46)"]
    root --> rc["Xác nhận thu hồi (đề xuất SCR-45) — badge số"]
    root --> linen["Đồ vải đã nhận (view SCR-18)"]
    root --> waste["Chất thải khoa: kg & NC (view SCR-41, FR-M10-07.3)"]
    root --> trace["Tra cứu gói – chuỗi 8 trạm (view SCR-14)"]
    root --> ksnk["KSNK khoa (v1.12: R08, R12, trưởng khoa)"]
    ksnk --> s55["SCR-55 Mẫu số hôm nay & đợt thiết bị"]
    ksnk --> s52["SCR-52 Phiếu gói dự phòng (view khoa)"]
    ksnk --> s60["SCR-60 Lệnh cách ly của khoa"]
    ksnk --> s63["SCR-63 Báo phơi nhiễm"]
    ksnk --> s66["SCR-66 Chỉ số khoa mình (view DEPT)"]
    ksnk --> s53["SCR-53 Phản hồi giám sát (view DEPT)"]
    root --> notif["SCR-42 Thông báo"]
```

**Key flow** — *Xác nhận thu hồi tại khoa [UC-14 bước 5, UC-38]* (ảnh 20): thông báo thu hồi → danh sách gói của khoa (Trong kho tự khóa · Đã cấp chờ thu · Đã dùng báo bác sĩ, mã BN ẩn 4 ký tự) → quét/tick từng gói → Xác nhận → KSNK thấy tiến độ 2/4 trên SCR-14; quá 2 giờ chưa xác nhận → nhắc lại và báo R01.

**[v1.12] Key flow** — *Mẫu số ngày tại khoa [UC-47]* (SCR-55): 10:00 chưa có mẫu số hôm qua → SCR-42 nhắc R12 và R11, badge "Thiếu" trên rail → R12 mở SCR-55, ô số điền sẵn giá trị hôm qua, sửa → Lưu (một bản ghi mỗi ngày–khoa; trùng thì mở bản đã có) → kỳ đã khóa thì form chỉ đọc kèm dòng "Kỳ đã khóa — liên hệ Trưởng khoa KSNK". *Lệnh cách ly [UC-52]* (SCR-60): R08 chọn mã BN che + loại phòng ngừa (bắt buộc) + lý do → danh sách cách ly đang mở của khoa với ngày bắt đầu, phòng; chủng đa kháng mới từ M14 hiện cảnh báo chữ "Đa kháng" trên dòng tương ứng (FR-M14-04/05).

**Screen inventory**: SCR-13 là màn DEPT chính thức duy nhất trong 43 của v1.11; [v1.12] thêm SCR-55 (DEPT + PDA), SCR-60 (WEB + DEPT), SCR-63 (PDA + DEPT) và view khoa của SCR-52, SCR-53, SCR-66; các mục rail còn lại là **view giới hạn theo khoa** của SCR-14/18/41 hoặc màn đề xuất SCR-44..46 (§B5.2).

**Surface-specific components**: bảng tồn khoa vs cơ số với badge "Đạt / Dưới tối thiểu / Vượt"; danh sách thu hồi có checkbox lớn; khung phone (SCR-13) khi mở trên desktop; chuỗi 8 trạm dạng timeline đọc; [v1.12] KPI tile khoa vs toàn viện (hai số cạnh nhau, nhãn chữ "Cao hơn / Thấp hơn / Chưa đủ mẫu"), danh sách việc cần làm của khoa, form mẫu số ô số lớn.

**Token overrides**: body 16 px, touch 48 px (tokens.json `surface-override.DEPT`).

### B5. Screen inventory hợp nhất (63 màn hình, ID giữ nguyên; [A-153] + SCR-67 = 64)

> **Ảnh tham chiếu v1.12 (03/11/2026):** 20 màn SCR-47..66 có ảnh tại `docs/design-refs/v1.12/` (bảng ánh xạ SCR → UC → FEAT trong README của thư mục). Ảnh là mẫu bố cục; giá trị giao diện vẫn lấy từ `tokens.json` / `design.md`.

Cột **Trạng thái nguồn**: `#17` = có prototype chạy được trong #17; `ảnh NN` = có ảnh design-refs; `—` = chưa có prototype/ảnh (chỉ đặc tả #09 hoặc SRS/UC v1.11); `— (v1.12, BA SRS-lite)` = màn mới A-113, chỉ có đặc tả BA v1.12 (luồng chính + FR + AC), chưa có prototype/ảnh. FR chính theo use-cases.md Phụ lục A. Archetype theo #09 §5; màn mới gán theo cùng 5 archetype. [v1.12] **SCR-43 tái dùng** cho hồ sơ ánh xạ cột nhập file (mẫu số, phẫu thuật, vi sinh WHONET/CSV, hóa chất — FR-M9-28): không tạo màn import riêng; SCR-66 chỉ liên kết sang SCR-43.

| SCR | Tên màn hình | Surface | Archetype #09 | UC | FR chính | Trạng thái nguồn |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| SCR-01 | Quản lý danh mục dụng cụ đơn lẻ | WEB | Master Form | UC-01 | FR-M1-01, FR-M1-02, FR-M1-09 | — (#09 đặc tả) |
| SCR-02 | Quản lý bộ dụng cụ và cấu trúc BOM | WEB | Master Form | UC-02 | FR-M1-03, FR-M1-04 | — |
| SCR-03 | Cấp Set ID vĩnh viễn và in thẻ định danh | WEB | Master Form | UC-03 | FR-M1-05, FR-M1-06 | — |
| SCR-04 | Quản lý dụng cụ mượn (loaner) | WEB | Form chứng từ | UC-04 | FR-M1-07, FR-M1-08 | — |
| SCR-05 | T1 Tiếp nhận đồ bẩn tại khu bẩn | STN | Form chứng từ | UC-05 | FR-M2-01, FR-M2-02, FR-M2-23 | #17 · ảnh 07, 08 |
| SCR-06 | T2 Làm sạch – khử khuẩn và lô rửa (nạp · dỡ) | STN | Form chứng từ | UC-06 | FR-M2-03, FR-M2-04, FR-M2-24, FR-M2-25 | #17 · ảnh 09, 10 |
| SCR-07 | T3 Kiểm tra – lắp ráp theo BOM | STN | Form chứng từ | UC-07 | FR-M2-05, FR-M2-06 | #17 · ảnh 11 |
| SCR-08 | T4 Đóng gói và sinh Cycle ID | STN | Form chứng từ | UC-08 | FR-M2-07, FR-M2-08 | #17 · ảnh 12, 13 |
| SCR-09 | T5 Tạo và vận hành mẻ tiệt khuẩn | STN | Form chứng từ | UC-09 | FR-M2-09, FR-M2-10 | #17 · ảnh 14 |
| SCR-10 | T5b Giải phóng mẻ và cách ly chờ BI | STN (R02 cũng dùng WEB) | Form chứng từ | UC-10 | FR-M2-11, FR-M2-12 | #17 · ảnh 15 |
| SCR-11 | T6 Nhập và quản lý kho vô khuẩn | STN | List View | UC-11 | FR-M2-13, FR-M2-14 | #17 · ảnh 16 |
| SCR-12 | T7 Cấp phát bộ dụng cụ cho khoa | STN | Form chứng từ | UC-12 | FR-M2-15, FR-M2-16 | #17 · ảnh 17 |
| SCR-13 | Quét sử dụng cho bệnh nhân (web/khung PDA tại khoa) | DEPT | PDA Mobile | UC-13 | FR-M2-17, FR-M2-18 | #17 · ảnh 19 |
| SCR-14 | Truy xuất nguồn gốc và thu hồi | WEB (view DEPT) | List View | UC-14 | FR-M2-19, FR-M2-20 | #17 (R01 recall, R08 trace) · ảnh 04, 20, 21 |
| SCR-15 | Ghi nhận sự cố, không phù hợp và CAPA | WEB | Form chứng từ | UC-15, UC-37 | FR-M2-21, FR-M2-22, FR-M10-06 | #17 (một phần trong recall) |
| SCR-16 | Thu gom đồ vải theo khoa | STN | Form chứng từ | UC-16 | FR-M3-01, FR-M3-02 | — |
| SCR-17 | Tạo lô giặt | STN | Form chứng từ | UC-17 | FR-M3-03, FR-M3-04 | — |
| SCR-18 | Cấp phát đồ vải và đối chiếu thu – trả | STN (view DEPT) | Form chứng từ | UC-18 | FR-M3-05, FR-M3-06 | — (#17 R08 "Đồ vải đã nhận" là view) |
| SCR-19 | Quản lý hồ sơ nhân sự và chứng chỉ | WEB | Master Form | UC-19 | FR-M4-01, FR-M4-02 | #17 (R01 hr, read-only) |
| SCR-20 | Ma trận năng lực và phân ca | WEB | List View | UC-20 | FR-M4-03, FR-M4-04 | #17 (R01 hr, read-only) |
| SCR-21 | Hồ sơ thiết bị và chương trình xử lý | WEB | Master Form | UC-21 | FR-M5-01, FR-M5-02 | #17 (R01 equip, read-only) |
| SCR-22 | Bảo trì, kiểm định, hiệu chuẩn và sự cố thiết bị | WEB | Form chứng từ | UC-22 | FR-M5-03, FR-M5-04 | #17 (R01 equip, một phần) |
| SCR-23 | Test hằng ngày và khóa máy tự động | STN | Form chứng từ | UC-23 | FR-M5-05, FR-M5-06 | #17 (R01 equip hiển thị trạng thái) |
| SCR-24 | Nhập kho vật tư tiêu hao theo lô/hạn | WEB | Form chứng từ | UC-24 | FR-M6-01, FR-M6-02 | — |
| SCR-25 | Xuất kho và tiêu hao tự động theo mẻ | WEB | Form chứng từ | UC-25 | FR-M6-03, FR-M6-04 | — |
| SCR-26 | Kiểm kê và cảnh báo tồn tối thiểu | WEB | Form chứng từ | UC-26 | FR-M6-05, FR-M6-06 | — |
| SCR-27 | Nhập chi phí thiết bị, vận hành, điện nước, sửa chữa | WEB | Form chứng từ | UC-27 | FR-M7-01, FR-M7-02 | — |
| SCR-28 | Bảng định giá vật tư tái xử lý | WEB | Master Form | UC-28 | FR-M7-03, FR-M7-04 | — |
| SCR-29 | Tính giá thành mẻ và giá thành bộ dụng cụ | WEB | Dashboard | UC-29 | FR-M7-05, FR-M7-06 | #17 · ảnh 05 |
| SCR-30 | Cấu hình cơ số và ngưỡng cảnh báo | WEB | Master Form | UC-30 | FR-M8-01, FR-M8-02 | — |
| SCR-31 | Kiểm soát vượt cơ số và ghi đè có phê duyệt | WEB (đề nghị từ STN T4) | Form chứng từ | UC-31 | FR-M8-03, FR-M8-04 | #17 · ảnh 03 |
| SCR-32 | Dashboard và báo cáo vận hành (+ sổ tiệt khuẩn điện tử, khối chất thải) | WEB | Dashboard | UC-32, UC-37 | FR-M9-01, FR-M9-02, FR-M9-13, FR-M10-07.1 | #17 · ảnh 02, 06 |
| SCR-33 | Quản trị khu vực, trạm, người dùng và audit trail | WEB | Master Form | UC-33 | FR-M9-03..09, FR-M9-16 | — |
| SCR-34 | PDA – Quét tiếp nhận đồ bẩn | PDA | PDA Mobile | UC-05 | FR-M2-01, FR-M2-02, FR-M2-23 | — (#09 §8 luồng 3 chạm) |
| SCR-35 | PDA – Quét gói vào mẻ | PDA | PDA Mobile | UC-09 | FR-M2-09, FR-M2-10 | — |
| SCR-36 | PDA – Cấp phát cho khoa | PDA | PDA Mobile | UC-12 | FR-M2-15, FR-M2-16 | — |
| SCR-37 | PDA – Quét sử dụng cho bệnh nhân | PDA | PDA Mobile | UC-13 | FR-M2-17, FR-M2-18 | #17 (khung phone trong cổng khoa) · ảnh 19 |
| SCR-38 | Trạm / PDA thu gom chất thải theo khoa | STN + PDA | Form chứng từ / PDA Mobile | UC-34 | FR-M10-01, FR-M10-02 | — (v1.11) |
| SCR-39 | Kho lưu giữ tạm chất thải (tồn theo loại/vị trí, thời gian còn lại, nhiệt độ) | STN (view WEB cho R02) | List View | UC-35 | FR-M10-03 | — (v1.11) |
| SCR-40 | Bàn giao chất thải & danh mục đơn vị xử lý / hợp đồng | STN (bàn giao) + WEB (danh mục, R09) | Form chứng từ + Master Form | UC-36 | FR-M10-04, FR-M10-05 | — (v1.11) |
| SCR-41 | Báo cáo / dashboard chất thải & sự cố, định mức | WEB (view DEPT) | Dashboard | UC-37 | FR-M10-06, FR-M10-07, FR-M10-08 | — (v1.11) |
| SCR-42 | Trung tâm thông báo (web, trạm, PDA) | WEB + STN + PDA + DEPT | List View | UC-38 | FR-M9-10 | — (v1.11) |
| SCR-43 | Import / Export danh mục & hồ sơ lưu trữ; [v1.12] hồ sơ ánh xạ cột nhập file ngoài | WEB | List View + Form (wizard) | UC-39, UC-57 | FR-M9-11, FR-M9-12, FR-M9-28 | — (v1.11) |
| SCR-47 | Cơ cấu KSNK: cài đặt chương trình, Hội đồng, mạng lưới [A-138: kiểm điều kiện TT 16/2018, cột Lý do, bộ tiêu chí] | WEB | Master Form | UC-40 | FR-M11-01, FR-M11-02, FR-M11-03 | — (v1.12, BA SRS-lite) |
| SCR-48 | Kế hoạch KSNK năm & hoạt động; biên bản họp Hội đồng; sổ văn bản nội bộ | WEB | Form chứng từ | UC-41 | FR-M11-04, FR-M11-05, FR-M11-06, FR-M11-07, FR-M11-08 | — (v1.12, BA SRS-lite) |
| SCR-49 | Đào tạo, sinh viên thực tập, cải tiến chất lượng (báo cáo) | WEB | Dashboard | UC-42 | FR-M11-09, FR-M11-10, FR-M11-11, FR-M11-12, FR-M11-13 | — (v1.12, BA SRS-lite); [A-149] FEAT-072 thêm thẻ KPI dự án cải tiến, khối "Cải tiến chất lượng & đề tài" (giai đoạn PDCA có chữ) và khối tự đánh giá hai năm liền theo mục vào màn `dao-tao` |
| SCR-50 | Mẫu phiếu giám sát (builder có phiên bản) & lịch giám sát | WEB | Master Form | UC-43 | FR-M12-01, FR-M12-02, FR-M12-03 | — (v1.12, BA SRS-lite) |
| SCR-51 | PDA — Phiếu vệ sinh tay theo cơ hội (≤ 3 chạm, offline) | PDA | Form chứng từ (station-like) | UC-44 | FR-M12-04, FR-M12-05, FR-M12-10 | — (v1.12, BA SRS-lite) |
| SCR-52 | PDA — Phiếu giám sát theo mục (điểm %, gói dự phòng, VSMT, ATTP, tự đánh giá) | PDA + DEPT | Form chứng từ | UC-44, UC-54, UC-56 | FR-M12-06, FR-M12-07, FR-M15-02, FR-M17-01 | — (v1.12, BA SRS-lite) |
| SCR-53 | Báo cáo tuân thủ & phản hồi khoa; danh sách phiếu | WEB (view DEPT) | Dashboard | UC-45 | FR-M12-08, FR-M12-09, FR-M12-11, FR-M12-14 | — (v1.12, BA SRS-lite) |
| SCR-54 | Hóa chất KSNK theo khoa–tháng; đơn vị thuê ngoài & giấy phép | WEB | List View | UC-46 | FR-M12-12, FR-M12-13 | — (v1.12, BA SRS-lite); [A-142] màn `hoa-chat` của Page `tc-ksnk`, vai trò R01, R02, R09, R10, R11, R13 (R02, R10, R13 chỉ xem) |
| SCR-55 | Cổng khoa — Mẫu số ngày & đợt thiết bị | DEPT + PDA | Form chứng từ | UC-47 | FR-M13-02, FR-M13-03, FR-M13-04 | — (v1.12, BA SRS-lite) |
| SCR-56 | Ca NKBV (danh sách + hồ sơ ca, che mã BN) & kỳ báo cáo | WEB | Form chứng từ | UC-48 | FR-M13-01, FR-M13-05, FR-M13-06, FR-M13-11, FR-M13-15 | — (v1.12, BA SRS-lite); [A-144] Page `tc-ksnk` màn `ca-nkbv`, tạo ca Nghi ngờ trên Desk form `HAI Case` |
| SCR-57 | Giám sát NKVM: đăng ký phẫu thuật, lịch theo dõi sau ra viện, kháng sinh dự phòng | WEB + PDA | Form chứng từ | UC-49 | FR-M13-07, FR-M13-08, FR-M13-09 | — (v1.12, BA SRS-lite); [A-147] WEB trong Page `tc-ksnk` slug `nkvm` (R01, R11); PDA = chức năng trạm `SSI_FOLLOWUP` (màn `ssi`, chỉ online) |
| SCR-58 | Báo cáo NKBV / NKVM / NK hồi sức, cảnh báo cụm ca, điều tra cắt ngang | WEB | Dashboard | UC-48, UC-49, UC-50 | FR-M13-10, FR-M13-12, FR-M13-13, FR-M13-14 | — (v1.12, BA SRS-lite); [A-144] màn `bao-cao-nkbv`: FEAT-063 làm phần tỷ suất (kỳ, xu hướng 12 tháng, bảng theo khoa); [A-147] FEAT-064 thêm NKVM theo nhóm phẫu thuật & NNIS, KSDP và khối xuất NKVM / NK hồi sức theo `Report Export Profile` (R01, R11); [A-149] FEAT-072 thêm khối "Điều tra cắt ngang" (chọn ngày, bảng theo khoa: khảo sát, có NKBV, tỷ lệ hiện mắc, % dùng kháng sinh; R01/R11 ghi từng người bệnh bằng mã BN che hoặc đợt thiết bị); [A-150] FEAT-069 thêm banner cảnh báo cụm ca (nút "Mở điều tra ổ dịch", "Đánh dấu đã xem xét" có lý do; nhắc khi chưa cấu hình ngưỡng) |
| SCR-59 | Import vi sinh & danh sách chủng, quy tắc đa kháng, báo cáo kháng thuốc | WEB | List View + wizard | UC-51 | FR-M14-01, FR-M14-02, FR-M14-03, FR-M14-04, FR-M14-05, FR-M14-08 | — (v1.12, BA SRS-lite); [A-136] trong Page `tc_ksnk` slug `vi-sinh`: card nhập file (chọn hồ sơ ánh xạ, kiểm từng dòng, ghi sổ dòng hợp lệ) + nhập tay có bước xác nhận, banner chủng đa kháng chưa xử lý, bảng chủng mới, kháng sinh đồ quý theo vi khuẩn, link danh sách MDRO Rule (Desk); không có nút "Tạo lệnh cách ly" (FEAT-068) và "Xuất định dạng WHONET" |
| SCR-60 | Lệnh cách ly & phòng cách ly | WEB + DEPT | Form chứng từ | UC-52 | FR-M14-06, FR-M14-07 | — (v1.12, BA SRS-lite); [A-146] WEB trong Page `tc_ksnk` slug `cach-ly` (R01, R11; R13 chỉ phòng và tỷ lệ), DEPT `/ksnk-khoa/cach-ly` (R08/R12 khoa mình); link thông báo đa kháng mở form điền sẵn (`?isolate=`) |
| SCR-61 | Điều tra ổ dịch (đường cong dịch) & khai báo bệnh truyền nhiễm | WEB, DEPT [A-150] | Form chứng từ + Dashboard | UC-53 | FR-M14-09, FR-M14-10 | — (v1.12, BA SRS-lite); [A-150] màn `o-dich` (R01, R11; R13 chỉ số liệu tổng hợp); DEPT: Cổng khoa `/ksnk-khoa/khai-bao` cho R08/R12 ghi và theo dõi khai báo khoa mình |
| SCR-62 | Vùng vệ sinh, ngưỡng, kế hoạch lấy mẫu, mẫu môi trường, hạ tầng, báo cáo môi trường | WEB | Master Form + Dashboard | UC-54 | FR-M15-01, FR-M15-03, FR-M15-04, FR-M15-05, FR-M15-06, FR-M15-07 | — (v1.12, BA SRS-lite); [A-148] Page `tc-ksnk` slug `moi-truong` (R01, R02, R11; R13 chỉ số liệu tổng hợp): tab Tổng quan, Vùng vệ sinh, Mẫu môi trường, Hạ tầng, Ngưỡng & kế hoạch; tạo/sửa vùng, ngưỡng, kế hoạch, mẫu trên Desk form |
| SCR-63 | PDA/DEPT — Báo phơi nhiễm (≤ 3 bước) | PDA + DEPT | Form chứng từ | UC-55 | FR-M16-01, FR-M16-02 | — (v1.12, BA SRS-lite) |
| SCR-64 | Hồ sơ phơi nhiễm & theo dõi; tiêm chủng nhân viên; báo cáo phơi nhiễm | WEB | Form chứng từ + Dashboard | UC-55 | FR-M16-03, FR-M16-04, FR-M16-05, FR-M16-06, FR-M16-07, FR-M16-08, FR-M16-09 | — (v1.12, BA SRS-lite) |
| SCR-65 | An toàn thực phẩm (sức khỏe người chế biến, sự cố) & truyền thông người bệnh (QR) | WEB | List View | UC-56 | FR-M17-02, FR-M17-03, FR-M17-04, FR-M17-05, FR-M17-06 | — (v1.12, BA SRS-lite); [A-151] FEAT-073 màn `attp` trong Page `tc-ksnk`: sự cố ngộ độc chờ quyết định (Mở NC / Mở điều tra ổ dịch / bỏ qua có lý do), hạn khám người chế biến (nhãn Còn hạn / Còn N ngày / Quá hạn, Không đủ sức khỏe), buổi truyền thông và tổng hợp quý, giám sát bếp ăn theo đơn vị, mẫu thực phẩm, tài liệu truyền thông có QR (Nháp → Ban hành, Thu hồi, In QR); R13 chỉ số liệu tổng hợp |
| SCR-66 | Bảng chỉ số KSNK toàn viện; báo cáo Hội đồng; view Cổng khoa; tự đánh giá QĐ 38; nhập file & hồ sơ ánh xạ cột (→ SCR-43); gói hồ sơ KSNK | WEB + DEPT | Dashboard | UC-57 | FR-M9-24, FR-M9-25, FR-M9-26, FR-M9-27, FR-M9-28, FR-M9-29, FR-M9-30 | — (v1.12, BA SRS-lite) |
| SCR-67 | Nước thải y tế: GPMT có phiên bản, lịch quan trắc 12 tháng điểm × kỳ, kết quả đợt gần nhất, vượt chuẩn → cờ + NC, VIMCERTS, báo cáo PDF/Excel | WEB | Dashboard + Form chứng từ | UC-58 | FR-M15-08, FR-M15-09, FR-M15-10, FR-M15-11, FR-M15-12, FR-M15-13 | bản mẫu HTML ticket A-153 (12/11/2026); Page `tc-ksnk` slug `nuoc-thai` (R01, R02, R11, R13 tổng hợp) |
| SCR-68 | Luồng xử lý dụng cụ theo vai trò: chọn vai trò, rail trạm, stepper T1–T8, thân là màn trạm hiện có; cổng khoa: gói tại khoa, quét sử dụng, tra cứu gói [A-158] | STN (+ PDA, DEPT) | Khung điều hướng + màn trạm | UC-05..13 | FR-M9-31, FR-M9-14 |
| SCR-69 | Cổng khoa — Gửi trả đồ bẩn về KSNK: bộ có thể trả, tình trạng khi trả, gửi yêu cầu lấy đồ bẩn, yêu cầu đã gửi hôm nay [A-160] | DEPT (trong Page `tc-flow`) | Form chứng từ | UC-05 (R08 secondary) | FR-M2-26, FR-M9-14 |
| SCR-70 | Cổng khoa — Xác nhận thu hồi: lệnh thu hồi đang mở, gói của khoa, xác nhận từng gói [A-161] | DEPT (trong Page `tc-flow`) | Form chứng từ | UC-14 bước 5 | FR-M9-32, FR-M2-20 |
| SCR-71 | Cổng khoa — Đề nghị cấp bộ dụng cụ: loại bộ, số lượng, cần trước, cơ số khoa, đề nghị đã gửi hôm nay [A-161] | DEPT (trong Page `tc-flow`) | Form chứng từ | UC-12 (R08 secondary) | FR-M2-27 |
| SCR-72 | Cổng khoa — Đồ vải đã nhận theo tháng: thu gom, trả về, chênh lệch theo ngày và loại, định mức [A-161] | DEPT (trong Page `tc-flow`) | List View | UC-18 (R08 secondary) | FR-M9-32, FR-M3-06 |
| SCR-73 | Khu Trưởng khoa KSNK: tổng quan hôm nay, ghi đè cơ số, thu hồi và sự cố, giá thành, thiết bị, nhân sự, sổ tiệt khuẩn [A-162] | WEB (trong Page `tc-flow`) | Dashboard | UC-19..23, UC-29, UC-31, UC-32, UC-14, UC-15 | FR-M9-33, FR-M9-01, FR-M9-02, FR-M8-04 |
| SCR-74 | Cây Khoa → Buồng → Phòng, loại hình phẫu thuật kèm bộ tiêu chuẩn, chuyên khoa của loại bộ [A-167] | WEB | Form + Tree | UC-33, UC-13 | FR-M9-34, FR-M9-35, FR-M1-03.11 | FEAT-103 |
| SCR-75 | Danh mục Bệnh nhân (mã che, họ tên theo cấu hình) và Bác sĩ/PTV [A-167] | WEB | List + Form | UC-13 | FR-M9-36, FR-M9-37 | FEAT-104 |
| SCR-76 | T6 Nhập kho vô khuẩn và Nhập lại kho (checklist) [A-167] | STN, PDA | Scan | UC-11 | FR-M2-28, FR-M2-29 | FEAT-107 |
| SCR-77 | Báo cáo quản trị CSSD: tồn kho thời gian thực, tần suất, khấu hao và tuổi thọ, an toàn lưu kho [A-167] | WEB | Report | UC-32 | FR-M9-38..41 | FEAT-108 |
| SCR-78 | Trình thiết kế tem nhãn (xuất PDF) [A-167] | WEB | Editor | UC-33 | FR-M9-42 | FEAT-110 |
| SCR-79 | License theo thiết bị, cập nhật và vá lỗi [A-167] | WEB | Settings | UC-33 | FR-M9-43, FR-M9-44 | FEAT-111, FEAT-112 |
| SCR-80 | Nhật ký tích hợp HIS/EMR/OR, gửi lại giao dịch lỗi [A-167] | WEB | List | UC-13 | FR-M9-45 | FEAT-113 |
| SCR-81 | Khu Giặt là – Đồ vải: thẻ vai trò, rail ba bước + Theo dõi, thẻ giao nhận, việc đang chờ, đối chiếu thu – trả – hủy [A-171] | STN, PDA (trong Page `tc-flow`) | Khung điều hướng + màn trạm | UC-16, UC-17, UC-18 | FR-M9-46, FR-M3-01..06 | FEAT-114 |
| SCR-82 | Khu Chất thải y tế: thẻ vai trò, rail ba bước + Theo dõi (túi bị giữ, chờ chứng từ CTNH), thẻ giao nhận, việc đang chờ [A-172] | STN, PDA (trong Page `tc-flow`) | Khung điều hướng + màn trạm | UC-34, UC-35, UC-36 | FR-M9-47, FR-M10-01..05 | FEAT-115 |
| SCR-83 | Khu KSNK: năm thẻ khu trên trang chọn vai trò, rail Việc hôm nay + mục làm việc, màn mục phẳng [A-173] | WEB, PDA (trong Page `tc-flow`) | Khung điều hướng + màn mục | UC-40..57 | FR-M9-48, FR-M9-48.1..48.3 | FEAT-116..120 |
| ~~SCR-84~~ | Dashboard KSNK chỉ xem (Page `tc-ksnk`), nút "Làm việc ở trang home" [A-173] | WEB | Dashboard | UC-57 | FR-M9-48.4 | FEAT-121 (rút 03/12/2026, revert FEAT-121) |
| SCR-85 | Tra cứu đồ vải gắn thẻ: ô quét/nhập EPC, thông tin món, nhật ký sự kiện, Thay thẻ, Ghi hủy (lý do + ảnh) [A-177] | STN, PDA (trong Page `tc-flow`) | Scan + Detail | UC-59 | FR-M3-11.2, FR-M3-18, FR-M3-20 | FEAT-127 |
| SCR-86 | Gán thẻ hàng loạt: loại đồ vải, khoa sở hữu, bộ đếm lớn, nhóm Mới / Đã tồn tại, Lưu [A-177] | STN (đầu đọc để bàn / cầm tay) | Scan | UC-59 | FR-M3-11 | FEAT-123 |
| SCR-87 | Phiên quét RFID: mục đích (Thu gom / Nhập kho sạch / Cấp phát / Kiểm kê), khoa, cờ nhiễm, người giao/nhận, Lấy cân, bộ đếm tổng thẻ, bảng theo loại, khung cảnh báo, dòng nhập tay, Xác nhận / Hủy phiên [A-177] | STN, PDA (trong Page `tc-flow`) | Scan | UC-59, UC-16, UC-18 | FR-M3-12.4, FR-M3-13, FR-M3-14, FR-M3-16 | FEAT-125, FEAT-127 |
| SCR-88 | Điểm đọc RFID: danh sách Hoạt động / Ngừng / Mất kết nối và lần tín hiệu cuối; form loại thiết bị, mục đích mặc định, trạm, min_rssi; Cấp lại khóa API [A-177] | WEB (Desk, R10) | List + Form | UC-59 | FR-M3-17 | FEAT-124 |
| SCR-89 | Hao hụt đồ vải RFID: kỳ, khoa, tỷ lệ thất lạc, vòng giặt bình quân, Thất lạc nghi ngờ / Sắp hết tuổi thọ, xuất Excel [A-177] | STN (trong Page `tc-flow`), WEB (Script Report) | Report | UC-59 | FR-M3-15, FR-M3-19 | FEAT-126 |

**Đếm theo surface chính**: WEB 22 (01–04, 14, 15, 19–22, 24–33, 41, 43) · STN 15 (05–12, 16–18, 23, 38–40) · PDA 4 (34–37) · DEPT 1 (13) · đa surface 1 (42) → **43** (v1.11); [v1.12] + WEB 14 (47–50, 53, 54, 56, 58, 59, 61, 62, 64, 65 và 57 WEB + PDA) · PDA 1 (51) · PDA + DEPT 3 (52, 55, 63) · WEB + DEPT 2 (60, 66) → **63**; [A-153] + WEB 1 (67) → **64**. Có prototype #17: 20 màn (05–15, 19–23, 29, 31, 32, 37); có ảnh: 16 màn; chưa có nguồn hình ảnh: 23 màn v1.11 (toàn bộ M1, M3, M6, M7 nhập liệu, M8 cấu hình, M9 quản trị/import, M10, PDA 34–36, SCR-42) + 20 màn v1.12 (SCR-47..66, chỉ có đặc tả BA SRS-lite — bước ui-design dựng từ archetype và anchor Part D).

**[v1.12] Nội dung chuyên môn là dữ liệu cấu hình** (D10, NFR-MAINT-04): mục phiếu, định nghĩa ca, quy tắc đa kháng, ngưỡng môi trường, bước theo dõi phơi nhiễm hiển thị từ fixtures có phiên bản — màn hình không hard-code tiêu chí; mẫu khởi tạo ở trạng thái Nháp hiện nhãn chữ "Nháp — cần R01 duyệt".

**Trạng thái màn hình bắt buộc** (FR-M9-14): mọi SCR trên STN/PDA có loading · empty · error · offline; mọi List View có empty/error; chi tiết design.md §4.19.

#### B5.2 Màn hình đề xuất (chưa tính vào 63 — cần amendment SRS/UC trước khi cấp ID chính thức)

#17 và EI-UI-004 mô tả Cổng khoa với các chức năng không có SCR riêng trong #09. Đề xuất giữ ID **SCR-44..46** (đã dành chỗ; [v1.12] A-113 cấp màn mới từ SCR-47 để không đụng) chờ chủ đầu tư duyệt; nếu không duyệt, các chức năng này là view giới hạn theo khoa của SCR hiện có. Không hiện thực (CLAUDE.md).

| ID đề xuất | Tên | Surface | Archetype | UC/FR liên quan | Nguồn |
| :-- | :-- | :-- | :-- | :-- | :-- |
| SCR-44 (đề xuất) | Cổng khoa — Bộ tại khoa so với cơ số & phiếu cấp phát đã nhận | DEPT | List View | UC-12 (view), FR-M2-16, EI-UI-004 | #17 R08 "stock" · ảnh 18 |
| SCR-45 (đề xuất) | Cổng khoa — Xác nhận thu hồi tại khoa | DEPT + PDA | Form chứng từ | UC-14 bước 5, FR-M2-20, UC-38 | #17 R08 "recallc" · ảnh 20 |
| SCR-46 (đề xuất) | Cổng khoa — Gửi trả đồ bẩn & đề nghị cấp | DEPT | Form chứng từ | FR-M2-17 (yêu cầu trả đồ bẩn), UC-05 (secondary R08) | #17 R08 "ret", "req" (không có FR cho Đề nghị cấp — OQ) |

---

## Part C — Cross-Surface Reconciliation

**Shared vs. surface-specific** (được thúc đẩy vào core vì ≥ 2 surface dùng): scan-box, stepper/badge, gate panel, alert 4 mức, card/res, KPI tile (WEB + STN T6 dashboard kho + DEPT), BOM checklist (STN + PDA), label preview (STN + WEB SCR-03/08 xem lại), PIN modal (WEB + STN), toast, offline indicator (STN + PDA + DEPT), zonebar (tất cả), data table (WEB + STN + DEPT). Chỉ riêng một surface: Frappe List/Report/Import wizard/Print Format (WEB); tray SVG, signature pad, nhắc bảo dưỡng, manual-entry xác nhận (STN); menu 2×2, sheet, camera, hàng đợi offline (PDA); timeline 8 trạm đọc (DEPT).

**Flows that span surfaces**

*Thu hồi theo Load ID [UC-14, UC-38]*:

```mermaid
flowchart TB
    subgraph web["WEB (R01/R02)"]
        a["SCR-14: chọn Load ID / lô BI → Lập lệnh thu hồi"] --> b["Hệ thống liệt kê gói: Trong kho (tự khóa) · Đã cấp · Đã dùng"]
        b --> c["SCR-32 alert 'Thu hồi TH-… 2/4 chưa xác nhận'"]
    end
    subgraph stn["STN (T6/T7)"]
        k["Gói trong kho bị khóa: quét → alert-error 'Thu hồi'"]
    end
    subgraph dept["DEPT / PDA (R08)"]
        d["SCR-42 thông báo → Xác nhận thu hồi (badge số)"] --> e["Quét/tick từng gói → Xác nhận"]
        f["Đã dùng: mã BN ẩn → báo bác sĩ"]
    end
    b --> k
    b --> d
    b --> f
    e -->|"cập nhật tiến độ"| c
    c -->|"> 2 giờ chưa xác nhận"| g["Nhắc lại + báo R01 (email/SMS)"]
```

*Ghi đè cơ số*: STN T4 (đề nghị, lý do) → SCR-42 thông báo → WEB SCR-31 (PIN duyệt) → STN T4 mở khóa (toast + badge). *Mẻ tiệt khuẩn*: STN T5 nạp → T5b dỡ (STN hoặc R02 trên WEB SCR-10) → kho T6. *Chất thải*: PDA/STN SCR-38 tại khoa → STN SCR-39 kho → STN SCR-40 bàn giao → WEB SCR-41/M7 chi phí → DEPT xem kg khoa mình. *Thông báo* (SCR-42) hiện trên cả 4 surface: WEB chuông navbar, STN badge rail + banner khi khẩn, PDA badge top bar, DEPT badge rail.

**[v1.12] Flows that span surfaces (A-113)**

*Phiếu giám sát — một engine, ba surface [UC-43..45, UC-54, UC-56; ADR-015]*:

```mermaid
flowchart TB
    subgraph web["WEB (R01/R02/R11)"]
        t["SCR-50: duyệt mẫu v.n (khóa) · lập lịch giám sát"] --> j["Việc theo kỳ → SCR-42"]
        r["SCR-53: điểm, mục không đạt, Chưa đủ mẫu · Mở NC → SCR-15"]
        k["SCR-66: tỷ lệ tuân thủ vào bảng chỉ số khi khóa kỳ (R13 chỉ đọc)"]
    end
    subgraph pda["PDA (R11/R12)"]
        p["SCR-51 cơ hội VST · SCR-52 theo mục — offline ≥ 4 giờ"]
    end
    subgraph dept["DEPT (R08/R12/trưởng khoa)"]
        g["SCR-52 view khoa: gói dự phòng theo đợt thiết bị (SCR-55)"]
        f["SCR-53 view DEPT: phản hồi khoa mình"]
    end
    j --> p
    j --> g
    p -->|"submit_session idempotent"| r
    g --> r
    r --> f
    r --> k
```

*Phơi nhiễm nghề nghiệp [UC-55]*: PDA/DEPT SCR-63 báo (3 bước) hoặc STN SCR-38 sự cố chất thải sắc nhọn (hook `tracecore_exposure_incident`) → SCR-42 báo ngay R01/R11 → WEB SCR-64 R11 ghi sơ cứu, dự phòng, lịch theo dõi → PDA/DEPT nhân viên nhận nhắc mốc theo dõi; hồ sơ chỉ R01, R11 và chính nhân viên thấy. *Mẫu số → ca → chỉ số*: DEPT/PDA SCR-55 → WEB SCR-56 (ca, khóa kỳ) → WEB SCR-66 (R13) → DEPT SCR-66 view khoa. *Đa kháng → cách ly*: WEB SCR-59 import vi sinh → hook `tracecore_mdro_detected` → SCR-42 R11 + khoa trong 15 phút → DEPT/WEB SCR-60 lệnh cách ly; mã BN đã từng đa kháng xuất hiện lại ở SCR-55/56/60 hiện nhãn chữ "Đa kháng" (FR-M14-05).

**[v1.12] Quy tắc riêng A-113** (áp cho mọi surface):
- (a) **Phiếu giám sát**: cùng `Audit Template` phiên bản và `Audit Session` ở PDA/DEPT/WEB; PDA/DEPT là nơi ghi, WEB cấu hình và xem; R13 chỉ xem tổng hợp, không mở từng phiếu; phiếu đã ghi sổ hiện bản chụp phiên bản mẫu (BRU-AUD-001).
- (b) **Che mã người bệnh**: mọi danh sách, báo cáo, file xuất của M13/M14 (và mã BN nguồn phơi nhiễm của M16 [A-137]) hiện mã BN dạng che (`***` + 4 ký tự cuối) trên **mọi** surface; "Xem đầy đủ" chỉ có trên WEB cho R01/R11, mở hộp lý do bắt buộc và ghi Audit Log (FR-M13-15, NFR-PRIV-01, ADR-010). DEPT/PDA không có nút xem đầy đủ. Không surface nào có ô họ tên người bệnh.
- (c) **Trạng thái không chỉ bằng màu**: Đạt / Không đạt / Không áp dụng / Chưa đủ mẫu / Không tính / Đa kháng / Nghi ngờ / Xác định / Loại trừ / Thiếu luôn là badge có chữ (design.md §4), cùng tên trên PDA, DEPT, WEB và trên PDF/Excel xuất ra.
- (d) **Kỳ đã khóa**: mẫu số, ca, giá trị chỉ số thuộc kỳ khóa hiển thị chỉ đọc kèm dòng "Kỳ đã khóa" ở mọi surface; mở khóa chỉ R01 trên WEB với lý do.

**Consistency rules** — Phải giống nhau: tên trạng thái và màu badge; nhãn T1–T8; cấu trúc lỗi chặn (kết quả → lý do → hành động); định dạng mã mono, ngày/giờ/số (NFR-L10N-01); zonebar theo khu; ô quét luôn trên cùng và có focus ([v1.12] màn phiếu giám sát không có ô quét: thanh ngữ cảnh khoa · vị trí · mẫu cố định trên cùng thay thế); offline indicator cùng câu chữ. Được phép khác: mật độ và cỡ chữ (override §2.2 design.md); điều hướng (Desk sidebar / rail trạm / menu 2×2 / rail cổng khoa); modal (WEB/STN) vs sheet (PDA); stepper đầy đủ (WEB/STN/DEPT) vs chip (PDA); bảng (WEB/STN/DEPT) vs card list (PDA).

---

## Part D — Anchor screens đề xuất (cho bước ui-design chế độ anchor)

Ba màn đại diện cho ba surface thao tác và bao phủ nhiều component core nhất; mỗi màn đã có prototype #17 và ảnh để đối chiếu.

| Anchor | Màn | Surface | Vì sao | Component kiểm chứng | Nguồn đối chiếu |
| :-- | :-- | :-- | :-- | :-- | :-- |
| A1 | **SCR-05** T1 Tiếp nhận đồ bẩn | STN (khu bẩn) | Màn đầu chuỗi, tần suất cao nhất (120–200 bộ/ngày), có quét 2 loại mã, BOM có ảnh, ghi chú bất thường, lặp nhiều bộ trong một phiếu, offline | rail theo khu, zonebar dirty, stepper, scan-box 2 pha (thẻ → Set ID), alert ok/error, BOM table + photo, textarea, button-ok, actions bar với nhãn đếm, offline foot | #17 `t1*` · ảnh 07, 08 |
| A2 | **SCR-08** T4 Đóng gói & sinh Cycle ID | STN (khu sạch) | Màn phức tạp nhất: gate panel, progress cơ số, nhắc bảo dưỡng (ins due), quét lô chỉ thị qua ô quét duy nhất ở đầu màn, khối Lô chỉ thị chỉ hiển thị kết quả (A-02, D10), form grid, chặn có lý do, label preview hấp/plasma, ghi đè → WEB | gate panel, par bar, ins (due/done), chips, form grid, alert warn/error, button disabled có lý do, label preview, PIN/lý do modal, hàng đợi in | #17 `t4*` · ảnh 12, 13 |
| A3 | **SCR-37** PDA Quét sử dụng cho bệnh nhân | PDA (khoa) | Surface PDA, người dùng ngoài KSNK (R08), 1 chạm, nhập mã BN mã hóa, lỗi chặn FR-M2-18, offline queue | top bar PDA, zonebar dept, scan-box PDA, res card, alert-error toàn khối, form 1 cột, nút 56 px full-width, toast, badge số chờ | #17 `deptUse/useScan/useConfirm` · ảnh 19 |

Bổ sung tùy chọn nếu ui-design cần một anchor WEB: **SCR-32** Tổng quan hôm nay (KPI tile 3 biến thể, alert có nút hành động, 2 bảng, Frappe Workspace) — ảnh 02.

**[v1.12] Anchor bổ sung cho A-113** (chưa có prototype/ảnh — ui-design dựng từ archetype, token và anchor A1–A3; đối chiếu BA v1.12 luồng chính và AC):

| Anchor | Màn | Surface | Vì sao | Component kiểm chứng | Nguồn đối chiếu |
| :-- | :-- | :-- | :-- | :-- | :-- |
| A4 | **SCR-51** PDA Phiếu vệ sinh tay theo cơ hội | PDA (khoa) | Màn tần suất cao nhất của v1.12 (hàng trăm cơ hội/tuần/giám sát viên), không có ô quét, ≤ 3 chạm/cơ hội (NFR-USAB-03), một tay, offline ≥ 4 giờ (NFR-AVAIL-05), chặn tự đánh giá (BRU-AUD-004) | thanh ngữ cảnh phiếu, bộ nút 5 thời điểm, chip nghề nghiệp, hàng 3 nút hành động, bộ đếm + tỷ lệ tạm, alert-error toàn khối, nút Ghi sổ 56 px, hàng đợi offline, toast | BA v1.12 §5.1, FR-M12-04/05/10, D9 |
| A5 | **SCR-55** Cổng khoa Mẫu số ngày & đợt thiết bị | DEPT (+ PDA) | Người dùng ngoài KSNK (R08/R12) nhập liệu hằng ngày; ràng buộc một bản ghi/ngày–khoa, kỳ khóa chỉ đọc, mã BN che trên đợt thiết bị, badge "Thiếu" 10:00 | form 1 cột ô số lớn điền sẵn, nhãn chữ Thiếu/Kỳ đã khóa, danh sách đợt thiết bị với mã BN che, nút Mở/Đóng đợt, nhãn "Đa kháng" | BA v1.12 §6.1, FR-M13-02..04, FR-M14-05 |
| A6 | **SCR-66** Bảng chỉ số KSNK toàn viện | WEB (+ view DEPT) | Màn đọc của R13 (chỉ đọc, không thấy người bệnh), 24 tháng dữ liệu mở ≤ 3 giây (NFR-PERF-05, đọc IC Indicator Value), lọc theo khoa, hai biến thể WEB/DEPT cùng component | KPI tile chỉ số (giá trị · mục tiêu · xu hướng 12 tháng · cỡ mẫu), nhãn chữ "Không tính" (BRU-RPT-001) / "Chưa đủ mẫu" / "Tạm", filter bar khoa–kỳ, nút Báo cáo Hội đồng PDF, danh sách việc cần làm (view DEPT), liên kết SCR-43 | BA v1.12 §11, FR-M9-24..27, 27 |

Mỗi anchor phải chứng minh: contrast theo tokens (kể cả `warn-fill`/`neutral-fill` điều chỉnh), chữ ≥ 16 px và nút ≥ 48 px trên STN/PDA, ≤ 3 chạm sau quét, 4 trạng thái màn hình, và không trạng thái nào chỉ phân biệt bằng màu.

---

## Part E — Open Questions and Risks

1. **architecture.md chưa có**: tên container/surface và quyết định Frappe page vs Desk cho STN có thể khác 4 surface ở đây → đối chiếu lại B1–B4 và cột Surface khi tài liệu kiến trúc ra.
2. **Tool Projects không khả dụng trong phiên**: #17 được lấy từ bản nhúng trong `input/BA_v1_10.html` (cùng phiên bản v1.10 · 20/09/2026). Nếu file "17 Giao dien theo vai tro v1_10 20260920.html" trong Project khác bản nhúng, cần rà lại CSS.
3. **Cổng khoa chưa có SCR riêng**: đề xuất SCR-44..46 (B5.2) cần chủ đầu tư duyệt; "Đề nghị cấp" của R08 không có FR tương ứng (OQ mới).
4. **5 cặp màu gốc không đạt AA** đã điều chỉnh trong design.md — cần Medcons/BA xác nhận chấp nhận sắc cam `#B85A00` và xám `#6B6B6B` trong badge, vì khác bảng màu #09.
5. **Icon set** chưa chọn; ảnh thực tế chưa có; kích thước nhãn in thật (mm/DPI) chưa chốt — ảnh hưởng anchor A2.
6. **PDA thu gom chất thải (SCR-38)** cần in nhãn QR túi: máy in cầm tay hay in trước tại trạm (UC-34 open issue) — quyết định đổi bố cục màn.
7. **Dark mode** chỉ phác cho WEB; nếu bệnh viện yêu cầu kiosk ban đêm giảm sáng, cần token riêng thay vì dark mode.
8. **Kiosk timeout 10 phút** (NFR-SEC-01) vs phiếu tiếp nhận dài nhiều bộ: cần banner cảnh báo 60 s và lưu nháp cục bộ để không mất phiếu.
9. **Frappe v15 variable names** trong ánh xạ design.md §2.3 cần xác nhận khi scaffold (khác biệt nhỏ giữa 15.x).
10. **UAT với 5 KTV đeo găng** (NFR-USAB-01) là phép đo cuối cùng cho kích thước nút/chip 48 px và số chạm — giá trị hiện tại là thiết kế, chưa đo.
11. **[v1.12] OQ-V12-08 — nội dung chuyên môn khởi tạo** (mẫu phiếu, định nghĩa ca, quy tắc đa kháng, ngưỡng môi trường) chưa có người soạn/duyệt (Medcons + chuyên gia KSNK): SCR-50/56/59/62 chỉ dựng được từ fixtures mẫu ở trạng thái Nháp; số mục và nhóm mục của phiếu quyết định chiều dài màn SCR-52 và bố cục 5 thời điểm của SCR-51 — nếu mẫu vệ sinh tay khác 5 thời điểm WHO, bộ nút thời điểm phải sinh từ mẫu, không cố định.
12. **[v1.12] OQ-V12-09 — ngưỡng cảnh báo mặc định** (cụm ca N ngày, giờ báo phơi nhiễm, thời điểm kháng sinh dự phòng, `min_sample`) chưa chốt: ảnh hưởng nhãn "Chưa đủ mẫu" (SCR-53, 66), banner cảnh báo cụm ca (SCR-58) và cờ quá hạn (SCR-64); màn hiển thị ngưỡng đang áp dụng cạnh cảnh báo để người dùng hiểu vì sao.
13. **[v1.12] Thiết bị PDA cho R12** (mạng lưới viên ở mọi khoa lâm sàng) chưa rõ bệnh viện cấp PDA hay dùng điện thoại cá nhân (PWA trên trình duyệt di động): ảnh hưởng camera, quét thẻ vào app và offline storage; nếu điện thoại cá nhân, SCR-51/52/63 phải chạy được trên viewport 360×640 và đăng nhập bằng PIN thay thẻ.
14. **[v1.12] R13 trên Desk**: Ban Giám đốc ít dùng Frappe Desk; cân nhắc Workspace "KSNK toàn viện" mở thẳng SCR-66 làm trang chủ cho R13 (như NAV-04 cho R03–R08), tránh sidebar đầy đủ.
