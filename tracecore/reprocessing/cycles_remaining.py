"""Số chu trình còn lại của bộ khi quét ở T1/T5/T7/T8 (FEAT-105, FR-M9-10.2, AC-105-3).

M2 không import M8 (lint R1): gọi hook ``tracecore_cycles_remaining`` qua ``core.extension``. Chưa xác định cơ số
→ ``None`` (màn không hiện số). Chỉ đọc.
"""

from tracecore.core import extension

HOOK = "tracecore_cycles_remaining"


def of(set_unit):
	"""``{remaining, max_cycles, cycles_used, state, source, instrument}`` của bộ, hoặc None khi chưa có cơ số."""
	for result in extension.run(HOOK, {"set_unit": set_unit}):
		return result
	return None
