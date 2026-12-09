"""A-176 (a)(b): nạp một lần danh mục bệnh truyền nhiễm nháp và hồ sơ ánh xạ cột mẫu của khu KSNK.

Cài mới không chạy patch (Frappe đánh dấu mọi patch đã chạy) nên ``setup/install.after_install`` gọi cùng hàm.
"""

from tracecore.setup.ksnk_seed import ensure_seed


def execute():
	ensure_seed()
