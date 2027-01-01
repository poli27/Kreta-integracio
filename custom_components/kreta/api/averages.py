"""Weighted KRÉTA midyear averages; never infer missing weights."""
from __future__ import annotations
from decimal import Decimal, InvalidOperation
import re
from typing import Any
from .models import Grade

_MARK = re.compile(r"(?:^|\()([1-5])(?:\)|$)")
_PERCENT = re.compile(r"^([0-9]+(?:[.,][0-9]+)?)\s*%$")

def _weight(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        w = Decimal(str(value).strip().rstrip("%").strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        return None
    return w if w.is_finite() and w >= 0 else None

def weighted_grade_summary(grades: list[Grade]) -> list[dict[str, Any]]:
    """Compute grade and percentage averages separately; 0% counts zero."""
    subjects: dict[str, dict[str, Any]] = {}
    for grade in grades:
        subject = grade.subject_name
        row = subjects.setdefault(subject, {"marks": [], "percentages": []})
        if "évközi" not in str(grade.grade_type or "").casefold():
            continue
        label = str(grade.value or "").strip()
        match = _MARK.search(label)
        percent = _PERCENT.fullmatch(label)
        if match:
            row["marks"].append((Decimal(match.group(1)), _weight(grade.weight_percent)))
        elif percent:
            value = Decimal(percent.group(1).replace(",", "."))
            if 0 <= value <= 100:
                row["percentages"].append((value, _weight(grade.weight_percent)))
    def calculate(entries):
        unknown = any(w is None for _, w in entries)
        divisor = sum((w for _, w in entries if w is not None), Decimal(0))
        result = None if unknown or not divisor else float(sum((v*w for v,w in entries if w is not None), Decimal(0))/divisor)
        return result, unknown
    output = []
    for subject, row in sorted(subjects.items(), key=lambda item: item[0].casefold()):
        mark, mark_unknown = calculate(row["marks"])
        percentage, percentage_unknown = calculate(row["percentages"])
        output.append({"subject_name": subject, "grade_average": mark, "percent_average": percentage,
                       "grade_weight_unknown": mark_unknown, "percent_weight_unknown": percentage_unknown})
    return output
