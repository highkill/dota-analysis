"""Base contracts for pluggable Analysis Strategies (Module 3 `src/strategies/base.py`).
Integrates design invariants from:
  - AYUANSTUDIO/dota2-replay-analysis: Two-level Why causal chain, Three-source attribution, Counterfactual, Highlight extraction
  - atlonis/dota2-coach-skill: Strict timestamped fact evidence + single next-game actionable drill
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
import json
from typing import Any, Dict, List, Optional

from src.features.entities import MatchFeatureBundle


class FindingPolarity:
    STRENGTH = "STRENGTH"    # 做得好的优势高光 (继续保持)
    WEAKNESS = "WEAKNESS"    # 待改进的核心短板
    INFO = "INFO"            # 局势/阵容客观背景说明


class AttributionSource:
    PROACTIVE = "主动创造"
    EXECUTION_GAP = "个人执行偏差"
    STRUCTURAL = "阵容/对线天然优劣"
    OPPONENT_ERROR = "对手失误给机会"
    TEAM_SYNC = "团队协同与人数差"


def fmt_clock(sec: int) -> str:
    neg = "-" if sec < 0 else ""
    s = abs(int(sec))
    return f"{neg}{s // 60:02d}:{s % 60:02d}"


@dataclass
class StrategyFinding:
    strategy_id: str
    phase: str                          # e.g. "1. 对线期与弃线决策", "3B. 顺风压制", etc.
    polarity: str                       # STRENGTH / WEAKNESS / INFO
    title: str
    attribution: str
    fact_evidence: str
    why_chain: str                      # Two-level causal chain (Why it happened -> Why it mattered)
    counterfactual_or_advice: str       # Counterfactual reasoning or concrete tactical standard
    next_game_drill: str = ""           # Concrete micro-habit for next game
    score: Optional[int] = None
    severity: float = 5.0               # Used to rank top strengths / top weaknesses
    referenced_timestamps_sec: List[int] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DraftWinPlanEvaluation:
    """Chapter 1 Strategy Output: Lineup matchup analysis & how our team + Pos 4 must play to win."""
    draft_advantage_summary: str = ""
    team_win_conditions: List[str] = field(default_factory=list)
    pos4_match_mandates: List[str] = field(default_factory=list)
    script_execution_verdict: str = ""


@dataclass
class ChapterCoachEvaluation:
    """Chapter 2 Strategy Output: Chronological segment 'Should Do vs Actually Did vs Rationality Critique'."""
    chapter_index: int = 1
    label: str = ""
    time_range_str: str = ""
    macro_state: str = "EVEN"
    gold_delta_str: str = ""
    should_do: str = ""
    actually_did_summary: str = ""
    key_actions: List[str] = field(default_factory=list)
    objectives_summary: List[str] = field(default_factory=list)
    rating_tier: str = "EFFECTIVE"      # EFFECTIVE / MIXED / DEVIATED
    rating_label: str = "合理高效"
    coach_critique: str = ""


@dataclass
class MicroCoachEvaluation:
    """Chapter 3 Strategy Output: Second-by-second micro-operation critique for laning skirmishes & key teamfights."""
    window_type: str = "KEY_TEAMFIGHT"
    title: str = ""
    time_range_str: str = ""
    outcome_label: str = ""
    verdict_tier: str = "MIXED"         # EFFECTIVE / MIXED / DEVIATED
    verdict_badge: str = "操作有得有失"
    positioning_audit: str = ""
    team_exchange_note: str = ""
    operation_highlights: List[str] = field(default_factory=list)
    operation_flaws_and_fixes: List[str] = field(default_factory=list)


@dataclass
class ExecutiveClosingSummary:
    """Chapter 4 Strategy Output: Final match closing summary, grade, biggest deviation & next-game mandates."""
    overall_grade: str = "B+"
    grade_score: int = 76
    one_line_verdict: str = ""
    biggest_script_deviation: str = ""
    top_2_keep_highlights: List[str] = field(default_factory=list)
    top_2_next_game_mandates: List[str] = field(default_factory=list)


@dataclass
class MatchStrategyReport:
    match_id: int
    data_tier: str
    phase_scores: Dict[str, Optional[int]] = field(default_factory=dict)
    findings: List[StrategyFinding] = field(default_factory=list)
    draft_plan: Optional[DraftWinPlanEvaluation] = None
    chapter_evaluations: List[ChapterCoachEvaluation] = field(default_factory=list)
    micro_evaluations: List[MicroCoachEvaluation] = field(default_factory=list)
    closing_summary: Optional[ExecutiveClosingSummary] = None

    @property
    def strengths(self) -> List[StrategyFinding]:
        return sorted(
            [f for f in self.findings if f.polarity == FindingPolarity.STRENGTH],
            key=lambda x: x.severity,
            reverse=True,
        )

    @property
    def weaknesses(self) -> List[StrategyFinding]:
        return sorted(
            [f for f in self.findings if f.polarity == FindingPolarity.WEAKNESS],
            key=lambda x: x.severity,
            reverse=True,
        )

    def findings_by_phase(self) -> Dict[str, List[StrategyFinding]]:
        grouped: Dict[str, List[StrategyFinding]] = {}
        for f in self.findings:
            grouped.setdefault(f.phase, []).append(f)
        return grouped

    def to_tactical_db_row(self, fb: MatchFeatureBundle) -> Dict[str, Any]:
        obs_wards = [w for w in fb.wards if w.ward_type == "observer" and w.lifespan_sec is not None]
        avg_life = round(sum(w.lifespan_sec for w in obs_wards) / len(obs_wards), 1) if obs_wards else None
        early_dew = sum(1 for w in fb.wards if w.ward_type == "observer" and w.was_dewarded_early)
        first_d = sum(1 for tf in fb.teamfights if tf.player_died_first_on_team)
        iso_d = sum(1 for d in fb.deaths_list if not d.in_teamfight and not d.traded_within_12s)
        idle_m = sum(1 for s in fb.minute_slices if 10 <= s.minute <= 25 and s.activity == "IDLE_WANDER")
        farm_m = sum(1 for s in fb.minute_slices if 10 <= s.minute <= 25 and s.activity == "FARM_WAVE")

        return {
            "match_id": fb.match_id,
            "data_tier": fb.data_tier,
            "laning_score": self.phase_scores.get("laning"),
            "rotation_score": self.phase_scores.get("rotation"),
            "ahead_score": self.phase_scores.get("ahead"),
            "even_score": self.phase_scores.get("even"),
            "deficit_score": self.phase_scores.get("deficit"),
            "dark_vision_score": self.phase_scores.get("dark_vision"),
            "teamfight_score": self.phase_scores.get("teamfight"),
            "avg_obs_lifespan_sec": avg_life,
            "early_dewarded_obs_count": early_dew,
            "first_death_in_fight_count": first_d,
            "isolated_pickoff_deaths": iso_d,
            "idle_wander_minutes": idle_m,
            "farm_wave_minutes": farm_m,
            "lotus_count": fb.laning.lotus_used_count if fb.laning else None,
            "wisdom_7m_secured": (1 if fb.rotation.team_secured_7m_wisdom else 0) if fb.rotation else None,
            "watcher_captures": fb.rotation.watcher_captures if fb.rotation else None,
            "smoke_uses": fb.smoke_uses,
            "strengths_summary_json": json.dumps([s.title for s in self.strengths[:4]], ensure_ascii=False),
            "weaknesses_summary_json": json.dumps([w.title for w in self.weaknesses[:4]], ensure_ascii=False),
        }


class AnalysisStrategy(ABC):
    strategy_id: str = "base"
    phase_label: str = "通用"

    @abstractmethod
    def evaluate(
        self,
        fb: MatchFeatureBundle,
        guide: Optional[Dict[str, Any]] = None,
    ) -> tuple[Optional[int], List[StrategyFinding]]:
        """Return `(optional_phase_score_0_100, list_of_findings)`."""
        raise NotImplementedError
