"""Three-Tier Benchmarking Manager:
Tier 1: Self historical baseline (from SQLite warehouse)
Tier 2: Rank-calibrated OpenDota hero percentiles (Peer ~55% vs Target Divine ~75%, calibrated for Pos 4)
Tier 3: High-MMR (7k-8.5k / D2PT) version meta templates in reference/hero_guides/
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


def interpolate_percentile(value: float, curve: List[Dict[str, float]]) -> float:
    """Interpolate percentile (0.0..1.0) of `value` against OpenDota benchmark curve [{'percentile': 0.1, 'value': ...}]."""
    if not curve:
        return 0.5
    pts = sorted(curve, key=lambda x: float(x["percentile"]))
    if value <= float(pts[0]["value"]):
        v0 = float(pts[0]["value"])
        p0 = float(pts[0]["percentile"])
        return round(max(0.01, p0 * (value / v0)) if v0 > 0 else p0, 3)
    if value >= float(pts[-1]["value"]):
        return round(float(pts[-1]["percentile"]), 3)

    for i in range(len(pts) - 1):
        v_low, v_high = float(pts[i]["value"]), float(pts[i + 1]["value"])
        p_low, p_high = float(pts[i]["percentile"]), float(pts[i + 1]["percentile"])
        if v_low <= value <= v_high:
            if v_high == v_low:
                return round(p_high, 3)
            ratio = (value - v_low) / (v_high - v_low)
            return round(p_low + ratio * (p_high - p_low), 3)
    return 0.5


def value_at_percentile(target_pct: float, curve: List[Dict[str, float]]) -> Optional[float]:
    """Lookup metric value corresponding to `target_pct` (e.g. 0.55 or 0.75)."""
    if not curve:
        return None
    pts = sorted(curve, key=lambda x: float(x["percentile"]))
    if target_pct <= float(pts[0]["percentile"]):
        return round(float(pts[0]["value"]), 2)
    if target_pct >= float(pts[-1]["percentile"]):
        return round(float(pts[-1]["value"]), 2)
    for i in range(len(pts) - 1):
        p_low, p_high = float(pts[i]["percentile"]), float(pts[i + 1]["percentile"])
        v_low, v_high = float(pts[i]["value"]), float(pts[i + 1]["value"])
        if p_low <= target_pct <= p_high:
            if p_high == p_low:
                return round(v_high, 2)
            ratio = (target_pct - p_low) / (p_high - p_low)
            return round(v_low + ratio * (v_high - v_low), 2)
    return None


class BenchmarkManager:
    def __init__(
        self,
        raw_dir: Path | str = "data/raw",
        guides_dir: Path | str = "reference/hero_guides",
    ) -> None:
        self.raw_dir = Path(raw_dir)
        self.guides_dir = Path(guides_dir)
        self.guides_dir.mkdir(parents=True, exist_ok=True)
        self._guides_by_hero_id: Dict[int, Dict[str, Any]] = {}
        self.reload_guides()

    def reload_guides(self) -> None:
        self._guides_by_hero_id.clear()
        for fp in sorted(self.guides_dir.glob("*.json")):
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                hid = int(data["hero_id"])
                self._guides_by_hero_id[hid] = data
            except Exception:
                continue

    def get_hero_guide(self, hero_id: int) -> Optional[Dict[str, Any]]:
        return self._guides_by_hero_id.get(hero_id)

    def get_all_guides(self) -> List[Dict[str, Any]]:
        return list(self._guides_by_hero_id.values())

    def load_opendota_benchmark(self, hero_id: int) -> Dict[str, List[Dict[str, float]]]:
        fp = self.raw_dir / "benchmarks" / f"hero_{hero_id}.json"
        if not fp.exists():
            return {}
        raw = json.loads(fp.read_text(encoding="utf-8"))
        return raw.get("result") or {}

    def load_item_popularity(self, hero_id: int) -> Dict[str, Any]:
        fp = self.raw_dir / "item_popularity" / f"hero_{hero_id}.json"
        if not fp.exists():
            return {}
        return json.loads(fp.read_text(encoding="utf-8"))

    def evaluate_hero_performance(
        self,
        hero_id: int,
        hero_matches: List[Dict[str, Any]],
        peer_pct: float = 0.55,
        target_pct: float = 0.75,
    ) -> Dict[str, Any]:
        """Compare player's matches on a hero against Tier 2 (OpenDota benchmarks) and Tier 3 (High-MMR Pos 4 guide)."""
        guide = self.get_hero_guide(hero_id)
        curves = self.load_opendota_benchmark(hero_id)
        if not hero_matches:
            return {
                "hero_id": hero_id,
                "matches_played": 0,
                "has_guide": guide is not None,
                "guide": guide,
            }

        n = len(hero_matches)
        wins = sum(1 for m in hero_matches if m.get("win"))
        avg_gpm = sum(m.get("gold_per_min") or 0 for m in hero_matches) / n
        avg_xpm = sum(m.get("xp_per_min") or 0 for m in hero_matches) / n
        avg_deaths = sum(m.get("deaths") or 0 for m in hero_matches) / n
        avg_assists = sum(m.get("assists") or 0 for m in hero_matches) / n
        avg_kp = sum(m.get("kill_participation") or 0.0 for m in hero_matches) / n
        avg_dmg_min = sum(
            (m.get("hero_damage") or 0) / max(1.0, (m.get("duration") or 1800) / 60.0)
            for m in hero_matches
        ) / n
        avg_stun_min = sum(
            (m.get("stuns") or 0.0) / max(1.0, (m.get("duration") or 1800) / 60.0)
            for m in hero_matches
        ) / n

        lh10_vals = [m["lh_at_10"] for m in hero_matches if m.get("lh_at_10") is not None]
        avg_lh10 = sum(lh10_vals) / len(lh10_vals) if lh10_vals else None

        core_times = [m["first_core_time_sec"] for m in hero_matches if m.get("first_core_time_sec")]
        avg_core_sec = sum(core_times) / len(core_times) if core_times else None

        # Flex-hero calibration: for Windranger (21) & Hoodwink (123), pub benchmarks mix core + support games
        is_flex_core_hero = bool(guide and guide.get("is_flex_core_in_pubs", False))
        econ_peer_pct = 0.35 if is_flex_core_hero else peer_pct
        econ_target_pct = 0.50 if is_flex_core_hero else target_pct

        tier2_comparison = {
            "gpm": {
                "player": round(avg_gpm, 1),
                "percentile": interpolate_percentile(avg_gpm, curves.get("gold_per_min", [])),
                "peer_target": value_at_percentile(econ_peer_pct, curves.get("gold_per_min", [])),
                "divine_target": value_at_percentile(econ_target_pct, curves.get("gold_per_min", [])),
            },
            "xpm": {
                "player": round(avg_xpm, 1),
                "percentile": interpolate_percentile(avg_xpm, curves.get("xp_per_min", [])),
                "peer_target": value_at_percentile(econ_peer_pct, curves.get("xp_per_min", [])),
                "divine_target": value_at_percentile(econ_target_pct, curves.get("xp_per_min", [])),
            },
            "damage_per_min": {
                "player": round(avg_dmg_min, 1),
                "percentile": interpolate_percentile(avg_dmg_min, curves.get("hero_damage_per_min", [])),
                "peer_target": value_at_percentile(peer_pct, curves.get("hero_damage_per_min", [])),
                "divine_target": value_at_percentile(target_pct, curves.get("hero_damage_per_min", [])),
            },
            "stuns_per_min": {
                "player": round(avg_stun_min, 2),
                "percentile": interpolate_percentile(avg_stun_min, curves.get("stuns_per_min", [])),
                "peer_target": value_at_percentile(peer_pct, curves.get("stuns_per_min", [])),
                "divine_target": value_at_percentile(target_pct, curves.get("stuns_per_min", [])),
            },
        }

        # Tier 3 evaluation against Pos 4 High-MMR Meta Guide
        tier3_findings: List[str] = []
        timing_delta_sec: Optional[float] = None
        facet_usage: Dict[str, int] = {}
        item_usage: Dict[str, int] = {}
        greedy_build_count = 0

        for m in hero_matches:
            fn = m.get("facet_name") or "未知"
            facet_usage[fn] = facet_usage.get(fn, 0) + 1
            try:
                fitems = json.loads(m.get("final_items_json") or "[]")
            except Exception:
                fitems = []
            for it in fitems:
                item_usage[it] = item_usage.get(it, 0) + 1

            if guide:
                discouraged = set(guide.get("discouraged_greedy_items_when_behind", []))
                save_utility = set(guide.get("recommended_utility_items", []))
                if not m.get("win") and (set(fitems) & discouraged) and not (set(fitems) & save_utility):
                    greedy_build_count += 1

        if guide:
            target_core_sec = guide.get("pos4_benchmarks", {}).get("first_core_item_sec", 960)
            if avg_core_sec is not None:
                timing_delta_sec = round(avg_core_sec - target_core_sec, 1)
                if timing_delta_sec > 150:
                    tier3_findings.append(
                        f"第一件核心装平均 {int(avg_core_sec // 60)}分{int(avg_core_sec % 60):02d}秒，比高分段4号位标杆（{int(target_core_sec // 60)}分{int(target_core_sec % 60):02d}秒）慢了 {round(timing_delta_sec / 60, 1)} 分钟。"
                    )
                else:
                    tier3_findings.append(
                        f"第一件核心装平均 {int(avg_core_sec // 60)}分{int(avg_core_sec % 60):02d}秒，与高分段4号位节奏（{int(target_core_sec // 60)}分{int(target_core_sec % 60):02d}秒）基本同步。"
                    )

            target_deaths = guide.get("pos4_benchmarks", {}).get("max_avg_deaths", 6.2)
            if avg_deaths > target_deaths + 1.0:
                tier3_findings.append(
                    f"场均死亡 {avg_deaths:.1f} 次偏高（高分段标杆 ≤ {target_deaths} 次），需重点检查放完第一套技能后的退场站位与救人装优先级。"
                )

            target_kp = guide.get("pos4_benchmarks", {}).get("target_kill_participation", 0.62)
            if avg_kp < target_kp - 0.06:
                tier3_findings.append(
                    f"参战率 {avg_kp * 100:.1f}% 偏低（高分4号位标杆 ≥ {target_kp * 100:.0f}%），前中期游走连接中路/控符或跟3号位压制节奏脱节。"
                )

            if greedy_build_count > 0:
                tier3_findings.append(
                    f"有 {greedy_build_count} 场失利局在劣势下直接裸输出/贪婪装而未补推推/微光/吹风等保命功能装，容错率过低。"
                )

        return {
            "hero_id": hero_id,
            "matches_played": n,
            "win_rate": round(wins / n, 4),
            "wins": wins,
            "losses": n - wins,
            "avg_deaths": round(avg_deaths, 2),
            "avg_assists": round(avg_assists, 2),
            "avg_kp": round(avg_kp, 4),
            "avg_lh10": round(avg_lh10, 1) if avg_lh10 is not None else None,
            "avg_first_core_sec": round(avg_core_sec, 1) if avg_core_sec is not None else None,
            "timing_delta_sec": timing_delta_sec,
            "facet_usage": facet_usage,
            "top_items": sorted(item_usage.items(), key=lambda kv: kv[1], reverse=True)[:8],
            "tier2_comparison": tier2_comparison,
            "tier3_findings": tier3_findings,
            "has_guide": guide is not None,
            "guide": guide,
        }
