"""Longitudinal Trend Tracker & Milestone Goal Evaluator."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional


def compute_rolling_series(
    matches_desc: List[Dict[str, Any]],
    window: int = 10,
) -> List[Dict[str, Any]]:
    """Compute chronological rolling averages (win_rate, deaths, kp, gpm, first_core_min)."""
    chronological = list(reversed(matches_desc))
    series: List[Dict[str, Any]] = []
    for idx, m in enumerate(chronological):
        start_i = max(0, idx - window + 1)
        chunk = chronological[start_i : idx + 1]
        c_len = len(chunk)

        core_mins = [
            (x["first_core_time_sec"] / 60.0)
            for x in chunk
            if x.get("first_core_time_sec")
        ]
        d10_vals = [
            x["deaths_before_10"]
            for x in chunk
            if x.get("deaths_before_10") is not None
        ]

        series.append(
            {
                "index": idx + 1,
                "match_id": m["match_id"],
                "match_date": (m.get("match_date") or "")[:10],
                "hero_cn": m.get("hero_cn_name", ""),
                "win": m.get("win", 0),
                "window_size": c_len,
                "rolling_win_rate": round(sum(x.get("win", 0) for x in chunk) / c_len * 100, 1),
                "rolling_deaths": round(sum(x.get("deaths", 0) for x in chunk) / c_len, 2),
                "rolling_kp": round(sum(x.get("kill_participation", 0.0) for x in chunk) / c_len * 100, 1),
                "rolling_gpm": round(sum(x.get("gold_per_min", 0) for x in chunk) / c_len, 1),
                "rolling_first_core_min": round(sum(core_mins) / len(core_mins), 2) if core_mins else None,
                "rolling_deaths_before_10": round(sum(d10_vals) / len(d10_vals), 2) if d10_vals else None,
            }
        )
    return series


def compare_halves(matches_desc: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Split match history into Earlier Half vs Recent Half to detect organic improvement or regression."""
    if len(matches_desc) < 6:
        return {"available": False}

    mid = len(matches_desc) // 2
    recent = matches_desc[:mid]      # Most recent N/2 matches
    earlier = matches_desc[mid:]     # Older N/2 matches

    def _agg(ms: List[Dict[str, Any]]) -> Dict[str, Optional[float]]:
        n = len(ms)
        d10 = [x["deaths_before_10"] for x in ms if x.get("deaths_before_10") is not None]
        core = [x["first_core_time_sec"] / 60.0 for x in ms if x.get("first_core_time_sec")]
        obs_k = [x["obs_killed"] for x in ms if x.get("obs_killed") is not None]
        return {
            "count": n,
            "win_rate": round(sum(x.get("win", 0) for x in ms) / n * 100, 1),
            "avg_deaths": round(sum(x.get("deaths", 0) for x in ms) / n, 2),
            "avg_kda": round(sum(x.get("kda_ratio", 0.0) for x in ms) / n, 2),
            "avg_kp": round(sum(x.get("kill_participation", 0.0) for x in ms) / n * 100, 1),
            "avg_gpm": round(sum(x.get("gold_per_min", 0) for x in ms) / n, 1),
            "avg_deaths_before_10": round(sum(d10) / len(d10), 2) if d10 else None,
            "avg_first_core_min": round(sum(core) / len(core), 2) if core else None,
            "avg_obs_killed": round(sum(obs_k) / len(obs_k), 2) if obs_k else None,
        }

    e_stats = _agg(earlier)
    r_stats = _agg(recent)

    diffs: Dict[str, Optional[float]] = {}
    for k in ("win_rate", "avg_deaths", "avg_kda", "avg_kp", "avg_gpm", "avg_deaths_before_10", "avg_first_core_min", "avg_obs_killed"):
        if e_stats[k] is not None and r_stats[k] is not None:
            diffs[k] = round(float(r_stats[k]) - float(e_stats[k]), 2)
        else:
            diffs[k] = None

    return {
        "available": True,
        "earlier": e_stats,
        "recent": r_stats,
        "diff": diffs,
    }


def segment_by_patch(matches_desc: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Group matches by Dota 2 patch version for patch-isolated longitudinal tracking."""
    by_patch: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for m in matches_desc:
        p = m.get("patch_name") or "未知版本"
        by_patch[p].append(m)

    result: List[Dict[str, Any]] = []
    for patch, ms in sorted(by_patch.items(), key=lambda kv: kv[0], reverse=True):
        n = len(ms)
        wins = sum(x.get("win", 0) for x in ms)
        result.append(
            {
                "patch": patch,
                "matches": n,
                "wins": wins,
                "win_rate": round(wins / n * 100, 1),
                "avg_deaths": round(sum(x.get("deaths", 0) for x in ms) / n, 2),
                "avg_kp": round(sum(x.get("kill_participation", 0.0) for x in ms) / n * 100, 1),
                "avg_gpm": round(sum(x.get("gold_per_min", 0) for x in ms) / n, 1),
            }
        )
    return result


def evaluate_training_goal(
    operator: str,
    baseline: float,
    target: float,
    current: float,
) -> str:
    """Evaluate training goal status: 'achieved', 'improving', or 'needs_work'."""
    if operator == "<=":
        if current <= target:
            return "achieved"
        if current < baseline - 0.05 * abs(baseline - target):
            return "improving"
        return "needs_work"
    elif operator == ">=":
        if current >= target:
            return "achieved"
        if current > baseline + 0.05 * abs(target - baseline):
            return "improving"
        return "needs_work"
    return "pending"
