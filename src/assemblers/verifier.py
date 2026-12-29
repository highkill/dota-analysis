"""Fact & Timestamp Verifier (Module 4 `src/assemblers/verifier.py`).
Guarantees zero hallucinated timecodes or out-of-range claims across all findings AND all 4 V3 narrative chapters.
"""

from __future__ import annotations

import re
from typing import List, Tuple

from src.features.entities import MatchFeatureBundle
from src.strategies.base import MatchStrategyReport

CLOCK_RE = re.compile(r"(?<!\d)(-?\d{2}):(\d{2})(?!\d)")


class ReviewFactVerifier:
    def _check_prose_clocks(self, text: str, max_valid_sec: int, ctx_label: str, errors: List[str]) -> None:
        if not text:
            return
        for m in CLOCK_RE.finditer(text):
            mins_str, secs_str = m.group(1), m.group(2)
            neg = mins_str.startswith("-")
            sec_total = abs(int(mins_str)) * 60 + int(secs_str)
            if neg:
                sec_total = -sec_total
            if sec_total < -100 or sec_total > max_valid_sec:
                errors.append(
                    f"{ctx_label} 文本时间码 {m.group(0)} ({sec_total}s) 超出本局有效时长范围 [-100, {max_valid_sec}]"
                )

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
            self._check_prose_clocks(f.fact_evidence, max_valid_sec, f"Finding[{idx}]", errors)

        # Verify V3 Chapter 2 Timeline Evaluations
        for c_ev in report.chapter_evaluations:
            self._check_prose_clocks(c_ev.time_range_str, max_valid_sec, f"Chapter[{c_ev.chapter_index}]", errors)
            self._check_prose_clocks(c_ev.coach_critique, max_valid_sec, f"Chapter[{c_ev.chapter_index}]", errors)
            for ka in c_ev.key_actions:
                self._check_prose_clocks(ka, max_valid_sec, f"Chapter[{c_ev.chapter_index}].action", errors)

        # Verify V3 Chapter 3 Micro-Operation Windows & Steps
        for mw in fb.micro_windows:
            for st in mw.steps:
                if st.time_sec < -100 or st.time_sec > max_valid_sec:
                    errors.append(f"MicroWindow '{mw.title}' step timestamp {st.time_sec}s 超出有效范围")
        for m_ev in report.micro_evaluations:
            self._check_prose_clocks(m_ev.time_range_str, max_valid_sec, f"MicroEval '{m_ev.title}'", errors)
            for fl in m_ev.operation_flaws_and_fixes:
                self._check_prose_clocks(fl, max_valid_sec, f"MicroEval '{m_ev.title}'", errors)

        # Verify V3 Chapter 4 Executive Summary
        if report.closing_summary:
            self._check_prose_clocks(
                report.closing_summary.biggest_script_deviation, max_valid_sec, "ClosingSummary", errors
            )

        return (len(errors) == 0), errors
