"""Pluggable Strategy Registry & Cross-Match Strengths/Weaknesses Aggregator (Module 3)."""

from __future__ import annotations

from collections import Counter
import json
from typing import Any, Dict, List, Optional

from src.analyzer import DotaAnalyzer
from src.benchmark_manager import BenchmarkManager
from src.features.entities import MatchFeatureBundle
from src.strategies.base import AnalysisStrategy, MatchStrategyReport
from src.strategies.laning_and_pivot import LaningAndPivotStrategy
from src.strategies.macro_states import (
    AheadSuppressionStrategy,
    DeficitMacroStrategy,
    EvenWindowStrategy,
)
from src.strategies.narrative_coach import NarrativeCoachSynthesizer
from src.strategies.rotation_and_runes import RotationAndRunesStrategy
from src.strategies.teamfight_and_deaths import TeamfightAndDeathsStrategy
from src.strategies.vision_and_darkmap import VisionAndDarkMapStrategy


class StrategyRegistry:
    def __init__(self, benchmark_mgr: Optional[BenchmarkManager] = None) -> None:
        self.bm = benchmark_mgr or BenchmarkManager()
        self.narrative_coach = NarrativeCoachSynthesizer()
        self._strategies: List[tuple[str, AnalysisStrategy]] = [
            ("laning", LaningAndPivotStrategy()),
            ("rotation", RotationAndRunesStrategy()),
            ("ahead", AheadSuppressionStrategy()),
            ("even", EvenWindowStrategy()),
            ("deficit", DeficitMacroStrategy()),
            ("dark_vision", VisionAndDarkMapStrategy()),
            ("teamfight", TeamfightAndDeathsStrategy()),
        ]

    def register(self, score_key: str, strategy: AnalysisStrategy) -> None:
        self._strategies.append((score_key, strategy))

    def evaluate_match(self, fb: MatchFeatureBundle) -> MatchStrategyReport:
        guide = self.bm.get_hero_guide(fb.hero_id)
        phase_scores: Dict[str, Optional[int]] = {}
        all_findings = []
        for skey, strat in self._strategies:
            sc, f_list = strat.evaluate(fb, guide=guide)
            phase_scores[skey] = sc
            all_findings.extend(f_list)
        rep = MatchStrategyReport(
            match_id=fb.match_id,
            data_tier=fb.data_tier,
            phase_scores=phase_scores,
            findings=all_findings,
        )
        self.narrative_coach.synthesize(fb, rep)
        return rep


def aggregate_global_strengths_and_tactical_summary(
    matches: List[Dict[str, Any]],
    tactical_rows: Dict[int, Dict[str, Any]],
    base_analysis: Dict[str, Any],
) -> Dict[str, Any]:
    """Synthesize symmetric `global_strengths` (things done well to keep!) alongside `bottlenecks`
    plus longitudinal tactical averages across Ahead / Even / Deficit / Vision / Teamfights.
    """
    strengths: List[Dict[str, Any]] = []

    # 1. Queue & Role strengths from 60-match sample
    for q in base_analysis.get("queue_breakdown", []):
        if q["category"] == "inhouse_league" and q["matches"] >= 3 and q["win_rate"] >= 65.0:
            strengths.append(
                {
                    "title": f"正式团队体系/对黑联赛统治力极强（{q['matches']}场胜率 {q['win_rate']}%，场均死亡仅 {q['avg_deaths']}）",
                    "evidence": f"在“阿哇杯”等高组织度对黑联赛中战绩 {q['wins']}胜{q['losses']}负，平均 KDA 高达 {q['avg_kda']}。",
                    "keep_doing": "证明你在有明确沟通、有人喊开雾与退撤纪律的对局中完全具备超凡（Divine）水准；把对黑时的站位克制感迁移到路人组排即可大幅提分。",
                }
            )

    pos4_wr = base_analysis.get("pos4_win_rate", 0.0)
    pos4_cnt = base_analysis.get("pos4_count", 0)
    if pos4_cnt >= 10 and pos4_wr >= 56.0:
        comfort_str = "、".join(
            f"{c['hero_cn']}({c['wins']}胜{c['losses']}负/{c['win_rate']}%)"
            for c in base_analysis.get("comfort_heroes", [])[:3]
        )
        strengths.append(
            {
                "title": f"主修 4 号位胜率坚实（{pos4_cnt} 场高达 {pos4_wr}% 胜率），参战连接活跃",
                "evidence": f"4 号位场均参战率高达 {base_analysis.get('metrics', {}).get('avg_kp_pct')}%（高于超凡门槛 63%）"
                + (f"，绝活代表：{comfort_str}。" if comfort_str else "。"),
                "keep_doing": "继续锁定小花仙、天涯墨客、风行者等高上限远距离控制4号位作为天梯主力上分池，停止跨位置客串1/2号位。",
            }
        )

    # 2. Tactical deep-metric strengths & scenario averages from parsed/L3 matches
    t_list = [tactical_rows[m["match_id"]] for m in matches if m["match_id"] in tactical_rows]
    strength_titles_counter: Counter[str] = Counter()
    weakness_titles_counter: Counter[str] = Counter()

    def _avg_col(col: str) -> Optional[float]:
        vals = [float(r[col]) for r in t_list if r.get(col) is not None]
        return round(sum(vals) / len(vals), 1) if vals else None

    for r in t_list:
        for st in json.loads(r.get("strengths_summary_json") or "[]"):
            strength_titles_counter[st] += 1
        for wk in json.loads(r.get("weaknesses_summary_json") or "[]"):
            weakness_titles_counter[wk] += 1

    wis_vals = [int(r["wisdom_7m_secured"]) for r in t_list if r.get("wisdom_7m_secured") is not None]
    wis_rate = round(sum(wis_vals) / len(wis_vals) * 100, 1) if wis_vals else None
    avg_watchers = _avg_col("watcher_captures")
    avg_smokes = _avg_col("smoke_uses")
    avg_lotus = _avg_col("lotus_count")

    if (wis_rate is not None and wis_rate >= 60.0) or (avg_watchers is not None and avg_watchers >= 5.0):
        strengths.append(
            {
                "title": "现代地图资源意识领先同分段（7分钟经验符、侦查灯台与主动开雾高频执行）",
                "evidence": (
                    f"在深度解析样本中：7分钟首颗智慧神符控下率 {wis_rate if wis_rate is not None else '-'}%，"
                    f"场均点亮侦查灯台 {avg_watchers if avg_watchers is not None else '-'} 次，"
                    f"场均个人开雾 {avg_smokes if avg_smokes is not None else '-'} 次，场均控莲花 {avg_lotus if avg_lotus is not None else '-'} 颗。"
                ),
                "keep_doing": "抢7分钟智慧神符、随手翻灯台和主动买雾破局是你非常突出的高分辅助底子，务必继续保持！",
            }
        )

    corr = base_analysis.get("win_correlations", {})
    ld = corr.get("low_death_le_6", {})
    if ld.get("games", 0) >= 5 and (ld.get("win_rate") or 0) >= 75.0:
        strengths.append(
            {
                "title": f"一旦控制住阵亡（≤6次），终结比赛能力极强（{ld['games']}场高达 {ld['win_rate']}% 胜率）",
                "evidence": f"只要不进入中期连死雪崩节奏，你的技能释放准确度与团战助攻转化率极高（胜局场均死 {base_analysis['metrics']['avg_deaths_win']} 次）。",
                "keep_doing": "把“单场死亡不超过6次”当作局内头号KPI，每少死2次就能直接把胜率拉高一个档次。",
            }
        )

    tactical_summary = {
        "deep_evaluated_count": len(t_list),
        "avg_laning_score": _avg_col("laning_score"),
        "avg_rotation_score": _avg_col("rotation_score"),
        "avg_ahead_score": _avg_col("ahead_score"),
        "avg_even_score": _avg_col("even_score"),
        "avg_deficit_score": _avg_col("deficit_score"),
        "avg_dark_vision_score": _avg_col("dark_vision_score"),
        "avg_teamfight_score": _avg_col("teamfight_score"),
        "avg_obs_lifespan_sec": _avg_col("avg_obs_lifespan_sec"),
        "avg_idle_wander_minutes": _avg_col("idle_wander_minutes"),
        "avg_farm_wave_minutes": _avg_col("farm_wave_minutes"),
        "wisdom_7m_rate_pct": wis_rate,
        "avg_watcher_captures": avg_watchers,
        "avg_lotus_count": avg_lotus,
        "recurring_tactical_strengths": strength_titles_counter.most_common(5),
        "recurring_tactical_weaknesses": weakness_titles_counter.most_common(5),
    }

    enriched = dict(base_analysis)
    enriched["global_strengths"] = strengths
    enriched["tactical_summary"] = tactical_summary
    return enriched


__all__ = [
    "AheadSuppressionStrategy",
    "AnalysisStrategy",
    "DeficitMacroStrategy",
    "EvenWindowStrategy",
    "LaningAndPivotStrategy",
    "MatchStrategyReport",
    "RotationAndRunesStrategy",
    "StrategyRegistry",
    "TeamfightAndDeathsStrategy",
    "VisionAndDarkMapStrategy",
    "aggregate_global_strengths_and_tactical_summary",
    "DotaAnalyzer",
]
