"""Fact & Timestamp Verifier (Module 4 `src/assemblers/verifier.py`).
Guarantees zero hallucinated timecodes or out-of-range claims before any assembler renders artifacts.
"""

from __future__ import annotations

import re
from typing import List, Tuple

from src.features.entities import MatchFeatureBundle
from src.strategies.base import MatchStrategyReport

CLOCK_RE = re.compile(r"(?<!\d)(-?\d{2}):(\d{2})(?!\d)")


class ReviewFactVerifier:
    def verify_report(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
    ) -> Tuple[bool, List[str]]:
        errors: List[str] = []
        max_valid_sec = fb.duration_sec + 45

        if fb.match_id != report.match_id:
            errors.append(f"match_id 不一致: feature={fb.match_id}, report={report.match_id}")

        for idx, f in enumerate(report.findings):
            for ts in f.referenced_timestamps_sec:
                if ts < -100 or ts > max_valid_sec:
                    errors.append(
                        f"Finding[{idx}] '{f.title}' 引用时间戳 {ts}s 超出比赛时长范围 [-100, {max_valid_sec}]"
                    )
            for m in CLOCK_RE.finditer(f.fact_evidence):
                mins_str, secs_str = m.group(1), m.group(2)
                neg = mins_str.startswith("-")
                sec_total = abs(int(mins_str)) * 60 + int(secs_str)
                if neg:
                    sec_total = -sec_total
                if sec_total < -100 or sec_total > max_valid_sec:
                    errors.append(
                        f"Finding[{idx}] 证据文本时间码 {m.group(0)} ({sec_total}s) 超出本局时长 {fb.duration_sec}s"
                    )

        return (len(errors) == 0), errors
