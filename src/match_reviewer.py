"""Context-Aware Deep Match Reviewer.
Selects 4~5 high-teaching-value matches and generates chronological diagnostic breakdowns.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from src.benchmark_manager import BenchmarkManager
from src.constants_zh import get_item_cn


def _fmt_sec(sec: Optional[int]) -> str:
    if sec is None:
        return "--:--"
    neg = "-" if sec < 0 else ""
    s = abs(int(sec))
    return f"{neg}{s // 60:02d}:{s % 60:02d}"


class MatchReviewer:
    def __init__(self, benchmark_mgr: BenchmarkManager, profile_cfg: Dict[str, Any]) -> None:
        self.bm = benchmark_mgr
        self.profile_cfg = profile_cfg
        self.benchmark_hero_ids = {
            int(h["hero_id"]) for h in profile_cfg.get("benchmark_heroes", [])
        }

    def select_and_review(self, matches: List[Dict[str, Any]], max_reviews: int = 5) -> List[Dict[str, Any]]:
        if not matches:
            return []

        selected: List[tuple[str, str, Dict[str, Any]]] = []
        used_ids: set[int] = set()

        pos4_matches = [m for m in matches if m.get("detected_role") in (4, 5)]
        pool = pos4_matches if len(pos4_matches) >= 5 else matches

        # 1. High-Impact / Good-KDA Painful Loss (prefer parsed & benchmark hero)
        painful_losses = [
            m for m in pool
            if not m.get("win") and (m.get("kill_participation") or 0) >= 0.55 and (m.get("duration") or 0) >= 2000
        ]
        painful_losses.sort(
            key=lambda m: (
                m.get("is_parsed", 0) * 2
                + (1 if m["hero_id"] in self.benchmark_hero_ids else 0),
                m.get("kda_ratio", 0.0),
            ),
            reverse=True,
        )
        if painful_losses:
            m0 = painful_losses[0]
            selected.append(("优势/均势惜败复盘", "个人参战与数据尚可但中期未能终结比赛，适合复盘关键装选择与中后期阵亡", m0))
            used_ids.add(m0["match_id"])

        # 2. Early/Mid Collapse or High-Death Benchmark Hero Loss
        collapse_losses = [
            m for m in pool
            if not m.get("win") and m["match_id"] not in used_ids and (m.get("deaths") or 0) >= 8
        ]
        collapse_losses.sort(
            key=lambda m: (
                m.get("is_parsed", 0) * 2
                + (2 if m["hero_id"] in self.benchmark_hero_ids else 0),
                (m.get("deaths_before_10") or 0) * 3 + (m.get("deaths") or 0),
            ),
            reverse=True,
        )
        if collapse_losses:
            m1 = collapse_losses[0]
            selected.append(("高压抗压/崩盘止损局", "阵亡次数偏高，重点结合对线组合语境拆解前10分钟止损与站位问题", m1))
            used_ids.add(m1["match_id"])

        # 3. In-house / Pro League Match (对黑/职业联赛代表局)
        league_games = [
            m for m in matches
            if m["match_id"] not in used_ids and m.get("queue_category") == "inhouse_league"
        ]
        league_games.sort(key=lambda m: (m.get("is_parsed", 0), m.get("start_time", 0)), reverse=True)
        if league_games:
            m2 = league_games[0]
            selected.append(("对黑/联赛高强度代表局", "团队组织度更高的对黑/队长模式对局，检验正式体系下的视野博弈与技能协同", m2))
            used_ids.add(m2["match_id"])

        # 4 & 5. Benchmark Pos 4 Hero Showcase / Contrast Games (Dark Willow, Grimstroke, Hoodwink, Windranger)
        bench_games = [
            m for m in matches
            if m["match_id"] not in used_ids and m["hero_id"] in self.benchmark_hero_ids
        ]
        bench_games.sort(
            key=lambda m: (m.get("is_parsed", 0) * 3, m.get("start_time", 0)),
            reverse=True,
        )
        seen_bench_heroes = {m["hero_id"] for _, _, m in selected if m["hero_id"] in self.benchmark_hero_ids}
        # Pick distinct benchmark heroes first
        for bg in bench_games:
            if len(selected) >= max_reviews:
                break
            if bg["hero_id"] not in seen_bench_heroes:
                tag = "标杆英雄高分对标局"
                reason = f"主练标杆英雄【{bg.get('hero_cn_name')}】实战样本，直接对照高分段4号位命石、出装路线与Timing"
                selected.append((tag, reason, bg))
                used_ids.add(bg["match_id"])
                seen_bench_heroes.add(bg["hero_id"])

        # Fill up to max_reviews if needed
        for m in pool:
            if len(selected) >= max_reviews:
                break
            if m["match_id"] not in used_ids:
                selected.append(("近期典型实战样本", "近期代表性对局节奏与出装复盘", m))
                used_ids.add(m["match_id"])

        return [self._build_single_review(tag, reason, m) for tag, reason, m in selected]

    def _build_single_review(self, archetype: str, selection_reason: str, m: Dict[str, Any]) -> Dict[str, Any]:
        guide = self.bm.get_hero_guide(int(m["hero_id"]))
        try:
            lane_allies = json.loads(m.get("lane_allies_json") or "[]")
            lane_enemies = json.loads(m.get("lane_enemies_json") or "[]")
            timings = json.loads(m.get("purchase_timings_json") or "[]")
            final_items = json.loads(m.get("final_items_json") or "[]")
            deaths_detail = json.loads(m.get("deaths_detail_json") or "[]")
            benchmarks = json.loads(m.get("benchmarks_json") or "{}")
        except Exception:
            lane_allies, lane_enemies, timings, final_items, deaths_detail, benchmarks = [], [], [], [], [], {}

        ally_names = " + ".join([m.get("hero_cn_name", "")] + [a["hero_cn"] for a in lane_allies])
        enemy_names = " + ".join(e["hero_cn"] for e in lane_enemies) if lane_enemies else "未解析分路对手"

        # Context-aware diagnosis bullets
        notes: List[str] = []
        dur_min = round((m.get("duration") or 0) / 60.0, 1)

        # Laning context
        if m.get("is_parsed"):
            d10 = m.get("deaths_before_10") or 0
            lh10 = m.get("lh_at_10")
            if d10 == 0:
                notes.append(f"【对线期稳健】前10分钟 0 阵亡（10分钟补刀 {lh10 if lh10 is not None else '-'}），对阵（{enemy_names}）保住了早期等级与游走主动权。")
            elif d10 >= 2:
                notes.append(f"【对线期受损】前10分钟阵亡 {d10} 次（分路组合：{ally_names} vs {enemy_names}）。在1~4级连死会直接导致首件鞋/魔杖推迟并让敌方大哥无压力控线，遇到强势线应提前拉大野重置兵线或4/6分钟控符游中。")
            else:
                notes.append(f"【对线期正常交换】前10分钟阵亡 1 次（分路：{ally_names} vs {enemy_names}），整体节奏可控。")
        else:
            notes.append("【基础API记录】本局服务器录像未被OpenDota深度解析（无逐秒购买与阵亡坐标），以下基于结算面板、出装选择与分位表现进行诊断。")

        # Item timing & build check vs Guide
        f_core = m.get("first_core_item")
        f_core_sec = m.get("first_core_time_sec")
        target_sec = (guide or {}).get("pos4_benchmarks", {}).get("first_core_item_sec", 960)
        if f_core and f_core_sec:
            delta_min = round((f_core_sec - target_sec) / 60.0, 1)
            if delta_min > 2.5:
                notes.append(
                    f"【关键装滞后】首件核心装【{get_item_cn(f_core)}】在 {_fmt_sec(f_core_sec)} 才做出，比高分段4号位标杆（{_fmt_sec(target_sec)}）慢了 {delta_min} 分钟，导致14~18分钟最强团战期缺少关键救人/留人手段。"
                )
            else:
                notes.append(
                    f"【关键装达标】首件核心装【{get_item_cn(f_core)}】于 {_fmt_sec(f_core_sec)} 成型，符合高分段4号位时间窗口（标杆 {_fmt_sec(target_sec)}）。"
                )

        if guide:
            rec_utils = set(guide.get("recommended_utility_items", []))
            built_utils = [get_item_cn(it) for it in final_items if it in rec_utils]
            if not built_utils and not m.get("win"):
                notes.append(
                    f"【出装纠偏】对照高分【{m.get('hero_cn_name')}】4号位模板，本场失利局未做出任何推荐核心保命/功能装（如{'/'.join(get_item_cn(x) for x in list(rec_utils)[:3])}），中后期团战容错率偏低。"
                )
            elif built_utils:
                notes.append(f"【出装契合标杆】做出了符合版本4号位职责的功能装：{'、'.join(built_utils)}。")

        # Survival & Vision check
        deaths = m.get("deaths") or 0
        kp_pct = round((m.get("kill_participation") or 0.0) * 100, 1)
        if deaths >= 9:
            d_mid = m.get("deaths_10_to_25")
            d_late = m.get("deaths_after_25")
            phase_str = f"（10-25分钟死 {d_mid} 次，25分钟后死 {d_late} 次）" if d_mid is not None else ""
            notes.append(f"【生存警报】全场阵亡 {deaths} 次{phase_str}，喂给对手过多击杀经济与经验。需复盘是否有孤立排眼被抓或第一波技能交完未及时后撤。")
        elif deaths <= 4 and kp_pct >= 60:
            notes.append(f"【教科书式拉扯】全场仅死 {deaths} 次且参战率高达 {kp_pct}%，充分体现了4号位“高存活打多轮技能”的上限价值！")

        if m.get("obs_placed") is not None or m.get("sen_placed") is not None:
            obs = m.get("obs_placed") or 0
            sen = m.get("sen_placed") or 0
            obsk = m.get("obs_killed") or 0
            notes.append(f"【视野与辅助细节】插假眼 {obs} / 真眼 {sen}，成功反掉敌方假眼 {obsk} 个，囤野 {m.get('camps_stacked') or 0} 组。")

        return {
            "match_id": m["match_id"],
            "match_date": m.get("match_date"),
            "patch_name": m.get("patch_name"),
            "queue_label": m.get("queue_label"),
            "league_name": m.get("league_name"),
            "archetype": archetype,
            "selection_reason": selection_reason,
            "win": bool(m.get("win")),
            "duration_min": dur_min,
            "hero_id": m["hero_id"],
            "hero_cn": m.get("hero_cn_name"),
            "facet_name": m.get("facet_name"),
            "detected_role": m.get("detected_role"),
            "kda_str": f"{m.get('kills', 0)} / {m.get('deaths', 0)} / {m.get('assists', 0)}",
            "kda_ratio": m.get("kda_ratio"),
            "kp_pct": kp_pct,
            "gpm": m.get("gold_per_min"),
            "xpm": m.get("xp_per_min"),
            "hero_damage": m.get("hero_damage"),
            "damage_share_pct": round((m.get("damage_share") or 0) * 100, 1),
            "stuns": m.get("stuns"),
            "is_parsed": bool(m.get("is_parsed")),
            "matchup_str": f"{ally_names} vs {enemy_names}" if lane_enemies else "未记录分路明细",
            "timings": [
                {"item_cn": t["item_cn"], "time_str": _fmt_sec(t["time_sec"])}
                for t in timings
            ],
            "final_items_cn": [get_item_cn(it) for it in final_items],
            "deaths_timeline": [
                {"time_str": _fmt_sec(d["time"]), "killer_cn": d["killer_cn"]}
                for d in deaths_detail
            ],
            "opendota_gpm_pct": round((benchmarks.get("gold_per_min") or {}).get("pct", 0) * 100, 1) if benchmarks else None,
            "opendota_dmg_pct": round((benchmarks.get("hero_damage_per_min") or {}).get("pct", 0) * 100, 1) if benchmarks else None,
            "notes": notes,
        }
