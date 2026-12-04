"""Chấm điểm phiếu giám sát theo `scoring_method` của mẫu (FEAT-060; ADR-015, FR-M12-06, BRU-AUD-003/005, A-134).

Sổ phương pháp ``SCORERS``: mỗi hàm nhận (phiếu, mẫu) và trả ``(score_pct | None, result | None, critical_failed)``.
FEAT-060 đăng ký "Weighted Score" và "All or None"; "By Opportunity" (vệ sinh tay, BRU-AUD-002) do FEAT-061 đăng ký.
Chỉ mục kiểu Pass/Fail được chấm; mục Không áp dụng (N/A) hoặc chưa trả lời loại khỏi mẫu số.
A-176 (c): câu dạng số có ngưỡng (template.number_bounds = {item_code: (min, max)}) cũng được chấm — giá trị ngoài
khoảng là Không đạt (number_verdict); câu số không đặt ngưỡng chấm như cũ (không vào mẫu số).
"""

import math

from frappe.utils import cint, flt

PASS, FAIL, NA = "Pass", "Fail", "N/A"
BINARY_ITEM = "Pass/Fail"
NUMBER_ITEM = "Number"
SCORERS = {}


def register(method):
	def decorator(fn):
		SCORERS[method] = fn
		return fn

	return decorator


def parse_number(text):
	"""Giá trị câu số theo quy ước Việt Nam ("8,5" = 8.5, "1.234,5" = 1234.5); trống → None; không đọc được → ValueError."""
	if text is None:
		return None
	if isinstance(text, int | float):
		return float(text)
	value = str(text).strip().replace(" ", "")
	if not value:
		return None
	if "," in value:
		value = value.replace(".", "").replace(",", ".")
	number = float(value)
	if not math.isfinite(number):
		raise ValueError(text)
	return number


def number_verdict(value, low, high):
	"""Đạt khi low ≤ giá trị ≤ high (ngưỡng None = không giới hạn phía đó)."""
	if low is not None and value < low:
		return FAIL
	if high is not None and value > high:
		return FAIL
	return PASS


def applicable(doc, template=None):
	"""Dòng trả lời được chấm: kiểu Pass/Fail, hoặc câu số có ngưỡng (A-176), đã có Đạt hoặc Không đạt."""
	bounded = (template or {}).get("number_bounds") or {}
	return [
		row
		for row in doc.answers or ()
		if row.answer in (PASS, FAIL)
		and (row.answer_type == BINARY_ITEM or (row.answer_type == NUMBER_ITEM and row.item_code in bounded))
	]


def critical_failed(rows):
	return any(cint(row.is_critical) and row.answer == FAIL for row in rows)


@register("Weighted Score")
def weighted(doc, template):
	rows = applicable(doc, template)
	critical = critical_failed(rows)
	total = sum(flt(row.weight) for row in rows)
	if not rows or total <= 0:
		return None, (FAIL if critical else None), critical
	score = round(sum(flt(row.weight) for row in rows if row.answer == PASS) * 100 / total, 1)
	if critical:
		return score, FAIL, True
	threshold = template.get("pass_threshold")
	if threshold not in (None, "") and score < flt(threshold):
		return score, FAIL, False
	return score, PASS, False


@register("All or None")
def all_or_none(doc, template):
	rows = applicable(doc, template)
	if not rows:
		return None, None, False
	return None, (PASS if all(row.answer == PASS for row in rows) else FAIL), critical_failed(rows)


def score(doc, template):
	scorer = SCORERS.get(doc.scoring_method)
	if not scorer:
		return None, None, False
	return scorer(doc, template)
