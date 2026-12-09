"""Module M6 phải import được độc lập, theo bất kỳ thứ tự nào (FEAT-105, FR-M6-10).

Hook ``before_validate`` của Stock Entry trỏ vào ``tracecore.inventory.receipt``: nếu module này chỉ import được khi
``alerts``/``consume`` đã nạp trước thì tiến trình mới lưu Stock Entry sẽ lỗi ``ImportError`` (import vòng).
"""

import subprocess
import sys
import unittest

MODULES = (
	"tracecore.inventory.receipt",
	"tracecore.inventory.alerts",
	"tracecore.inventory.consume",
	"tracecore.inventory.receipt_import",
)


class TestImportOrder(unittest.TestCase):
	def test_each_module_imports_first_in_a_fresh_process(self):
		for module in MODULES:
			result = subprocess.run(  # nosec B603 - lệnh cố định, không có đầu vào người dùng
				[sys.executable, "-c", f"import {module}"],
				capture_output=True,
				text=True,
				timeout=120,
			)
			self.assertEqual(result.returncode, 0, f"{module}: {result.stderr[-500:]}")
