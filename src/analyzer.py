"""Five-Dimension Quantitative Analyzer & Empirical Win-Condition Miner."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

from src.benchmark_manager import BenchmarkManager
from src.constants_zh import get_hero_cn, get_item_cn


def _clamp_score(val: float) -> int:
    return int(round(max(25.0, min(98.0, val))))


def _safe_avg(vals: List[float]) -> Optional[float]:
    if not vals:
        return None
    return sum(vals) / len(vals)


class DotaAnalyzer:
    def __init__(self, benchmark_mgr: BenchmarkManager, profile_cfg: Dict[str, Any]) -> None:
        self.bm = benchmark_mgr
        self.profile_cfg = profile_cfg
        self.primary_role = int(profile_cfg.get("primary_role", 4))

    def analyze(self, matches: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not matches:
            return {"match_count": 0}

        n = len(matches)
        wins = sum(1 for m in matches if m.get("win"))
        parsed_matches = [m for m in matches if m.get("is_parsed")]
        pos4_matches = [m for m in matches if m.get("detected_role") == self.primary_role]
        pos4_parsed = [m for m in pos4_matches if m.get("is_parsed")]

        # If fewer than 5 games detected as exact Pos 4, fallback to support games (role 4 or 5) or all games for sub-metrics
        focus_matches = pos4_matches if len(pos4_matches) >= 5 else matches
        focus_parsed = pos4_parsed if len(pos4_parsed) >= 3 else parsed_matches

        # 1. Queue Category Breakdown (Solo Ranked / Party Ranked / Normal / In-house League)
        by_queue: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for m in matches:
            by_queue[m.get("queue_category") or "other"].append(m)

        queue_labels_map = {
            "solo_ranked": "单排天梯",
            "party_ranked": "组排天梯 (开黑)",
            "inhouse_league": "房间对黑 / 职业联赛 / 队长模式",
            "party_normal": "普通匹配 (开黑)",
            "solo_normal": "普通匹配 (单排)",
        }
        queue_breakdown = []
        for qcat, ms in sorted(by_queue.items(), key=lambda kv: len(kv[1]), reverse=True):
            qn = len(ms)
            qw = sum(1 for x in ms if x.get("win"))
            queue_breakdown.append(
                {
                    "category": qcat,
                    "label": queue_labels_map.get(qcat, qcat),
                    "matches": qn,
                    "wins": qw,
                    "losses": qn - qw,
                    "win_rate": round(qw / qn * 100, 1),
                    "avg_deaths": round(sum(x.get("deaths", 0) for x in ms) / qn, 2),
                    "avg_kp": round(sum(x.get("kill_participation", 0.0) for x in ms) / qn * 100, 1),
                    "avg_kda": round(sum(x.get("kda_ratio", 0.0) for x in ms) / qn, 2),
                }
            )

        # 2. Role Distribution
        role_names = {
            1: "1号位 (优势路核心)",
            2: "2号位 (中单)",
            3: "3号位 (劣势路核心)",
            4: "4号位 (游走/软辅)",
            5: "5号位 (纯辅助/硬辅)",
        }
        by_role: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
        for m in matches:
            by_role[int(m.get("detected_role") or 4)].append(m)

        role_breakdown = []
        for r_id in sorted(by_role.keys()):
            ms = by_role[r_id]
            rn = len(ms)
            rw = sum(1 for x in ms if x.get("win"))
            role_breakdown.append(
                {
                    "role": r_id,
                    "role_name": role_names.get(r_id, f"{r_id}号位"),
                    "matches": rn,
                    "wins": rw,
                    "win_rate": round(rw / rn * 100, 1),
                    "avg_deaths": round(sum(x.get("deaths", 0) for x in ms) / rn, 2),
                    "avg_kp": round(sum(x.get("kill_participation", 0.0) for x in ms) / rn * 100, 1),
                }
            )

        # 3. Hero Pool Matrix & Benchmark Heroes Evaluation
        by_hero: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
        for m in matches:
            by_hero[int(m["hero_id"])].append(m)

        hero_matrix = []
        comfort_heroes = []
        trap_heroes = []
        for hid, ms in sorted(by_hero.items(), key=lambda kv: len(kv[1]), reverse=True):
            hn = len(ms)
            hw = sum(1 for x in ms if x.get("win"))
            wr = round(hw / hn * 100, 1)
            h_cn = get_hero_cn(hid)
            roles_counter = Counter(x.get("detected_role", 4) for x in ms)
            main_r = roles_counter.most_common(1)[0][0]
            entry = {
                "hero_id": hid,
                "hero_cn": h_cn,
                "matches": hn,
                "wins": hw,
                "losses": hn - hw,
                "win_rate": wr,
                "primary_role": main_r,
                "avg_kda": round(sum(x.get("kda_ratio", 0.0) for x in ms) / hn, 2),
                "avg_deaths": round(sum(x.get("deaths", 0) for x in ms) / hn, 2),
                "avg_kp": round(sum(x.get("kill_participation", 0.0) for x in ms) / hn * 100, 1),
                "avg_gpm": round(sum(x.get("gold_per_min", 0) for x in ms) / hn, 1),
            }
            hero_matrix.append(entry)
            if hn >= 3 and wr >= 58.0:
                comfort_heroes.append(entry)
            elif hn >= 3 and wr <= 42.0:
                trap_heroes.append(entry)

        benchmark_hero_evals = []
        peer_pct = float(self.profile_cfg.get("peer_benchmark_percentile", 0.55))
        target_pct = float(self.profile_cfg.get("target_benchmark_percentile", 0.75))
        for bh in self.profile_cfg.get("benchmark_heroes", []):
            bh_id = int(bh["hero_id"])
            # Prefer Pos 4 games on this hero if available, otherwise all games on this hero
            bh_pos4 = [x for x in by_hero.get(bh_id, []) if x.get("detected_role") in (4, 5)]
            bh_games = bh_pos4 if bh_pos4 else by_hero.get(bh_id, [])
            ev = self.bm.evaluate_hero_performance(
                bh_id, bh_games, peer_pct=peer_pct, target_pct=target_pct
            )
            ev["hero_cn"] = bh.get("cn_name", get_hero_cn(bh_id))
            ev["en_name"] = bh.get("en_name", "")
            benchmark_hero_evals.append(ev)

        # 4. Pos 4 Quantitative Metrics & Win/Loss Contrast
        fn = len(focus_matches)
        fwins = [m for m in focus_matches if m.get("win")]
        flosses = [m for m in focus_matches if not m.get("win")]

        avg_deaths_focus = sum(m.get("deaths", 0) for m in focus_matches) / fn
        avg_deaths_win = _safe_avg([m.get("deaths", 0) for m in fwins]) or 0.0
        avg_deaths_loss = _safe_avg([m.get("deaths", 0) for m in flosses]) or 0.0
        avg_kp_focus = sum(m.get("kill_participation", 0.0) for m in focus_matches) / fn
        avg_kda_focus = sum(m.get("kda_ratio", 0.0) for m in focus_matches) / fn
        avg_gpm_focus = sum(m.get("gold_per_min", 0) for m in focus_matches) / fn
        avg_xpm_focus = sum(m.get("xp_per_min", 0) for m in focus_matches) / fn
        avg_dmg_share = sum(m.get("damage_share", 0.0) for m in focus_matches) / fn
        avg_stuns = sum(m.get("stuns", 0.0) for m in focus_matches) / fn
        avg_healing = sum(m.get("hero_healing", 0) for m in focus_matches) / fn
        avg_tower_dmg = sum(m.get("tower_damage", 0) for m in focus_matches) / fn

        # Parsed-only detailed metrics (Laning, Timings, Vision, Death Phases)
        lh10_list = [m["lh_at_10"] for m in focus_parsed if m.get("lh_at_10") is not None]
        xp10_list = [m["xp_at_10"] for m in focus_parsed if m.get("xp_at_10") is not None]
        gold10_list = [m["gold_at_10"] for m in focus_parsed if m.get("gold_at_10") is not None]
        d_b10_list = [m["deaths_before_10"] for m in focus_parsed if m.get("deaths_before_10") is not None]
        d_10_25_list = [m["deaths_10_to_25"] for m in focus_parsed if m.get("deaths_10_to_25") is not None]
        d_a25_list = [m["deaths_after_25"] for m in focus_parsed if m.get("deaths_after_25") is not None]

        obs_list = [m["obs_placed"] for m in focus_parsed if m.get("obs_placed") is not None]
        sen_list = [m["sen_placed"] for m in focus_parsed if m.get("sen_placed") is not None]
        obsk_list = [m["obs_killed"] for m in focus_parsed if m.get("obs_killed") is not None]
        stack_list = [m["camps_stacked"] for m in focus_parsed if m.get("camps_stacked") is not None]
        tf_list = [m["teamfight_participation"] for m in focus_parsed if m.get("teamfight_participation") is not None]

        boots_sec_list = [m["boots_time_sec"] for m in focus_parsed if m.get("boots_time_sec")]
        core_sec_list = [m["first_core_time_sec"] for m in focus_parsed if m.get("first_core_time_sec")]
        shard_sec_list = [m["shard_time_sec"] for m in focus_parsed if m.get("shard_time_sec")]

        avg_lh10 = _safe_avg(lh10_list)
        avg_xp10 = _safe_avg(xp10_list)
        avg_gold10 = _safe_avg(gold10_list)
        avg_d_b10 = _safe_avg(d_b10_list)
        avg_d_10_25 = _safe_avg(d_10_25_list)
        avg_d_a25 = _safe_avg(d_a25_list)
        avg_obs = _safe_avg(obs_list)
        avg_sen = _safe_avg(sen_list)
        avg_obsk = _safe_avg(obsk_list)
        avg_stacks = _safe_avg(stack_list)
        avg_tf = _safe_avg(tf_list)
        avg_boots_sec = _safe_avg(boots_sec_list)
        avg_core_sec = _safe_avg(core_sec_list)
        avg_shard_sec = _safe_avg(shard_sec_list)

        deward_per_sentry = (avg_obsk / max(0.5, avg_sen)) if (avg_obsk is not None and avg_sen is not None) else None

        # Empirical Win-Condition Correlations from player's own games!
        low_death_games = [m for m in focus_matches if (m.get("deaths") or 0) <= 6]
        high_death_games = [m for m in focus_matches if (m.get("deaths") or 0) >= 7]
        wr_low_death = round(sum(1 for m in low_death_games if m.get("win")) / len(low_death_games) * 100, 1) if low_death_games else None
        wr_high_death = round(sum(1 for m in high_death_games if m.get("win")) / len(high_death_games) * 100, 1) if high_death_games else None

        fast_core_games = [m for m in focus_parsed if m.get("first_core_time_sec") and m["first_core_time_sec"] <= 1020]
        slow_core_games = [m for m in focus_parsed if m.get("first_core_time_sec") and m["first_core_time_sec"] > 1020]
        wr_fast_core = round(sum(1 for m in fast_core_games if m.get("win")) / len(fast_core_games) * 100, 1) if fast_core_games else None
        wr_slow_core = round(sum(1 for m in slow_core_games if m.get("win")) / len(slow_core_games) * 100, 1) if slow_core_games else None

        high_kp_games = [m for m in focus_matches if (m.get("kill_participation") or 0) >= 0.60]
        low_kp_games = [m for m in focus_matches if (m.get("kill_participation") or 0) < 0.60]
        wr_high_kp = round(sum(1 for m in high_kp_games if m.get("win")) / len(high_kp_games) * 100, 1) if high_kp_games else None
        wr_low_kp = round(sum(1 for m in low_kp_games if m.get("win")) / len(low_kp_games) * 100, 1) if low_kp_games else None

        # First core item frequency on Pos 4
        core_item_counter = Counter(m["first_core_item"] for m in focus_parsed if m.get("first_core_item"))
        top_first_cores = [
            {"item": k, "item_cn": get_item_cn(k), "count": c}
            for k, c in core_item_counter.most_common(6)
        ]

        # 5. Five-Dimension Scores (calibrated where 65 = Peer Ancient 1, 80 = Target Divine 1)
        unique_heroes = len(by_hero)
        pos4_wr = sum(1 for m in focus_matches if m.get("win")) / fn * 100
        # Dim 1: Hero Pool & Meta Fit
        pool_focus_bonus = 8.0 if unique_heroes <= 18 else (-6.0 if unique_heroes >= 28 else 0.0)
        score_hero_pool = _clamp_score(55.0 + (pos4_wr - 50.0) * 0.9 + pool_focus_bonus - len(trap_heroes) * 3.0)

        # Dim 2: 0-10m Laning & Roam Survival (Divine target: deaths_before_10 <= 0.9, xp10 >= 2700)
        d10_val = avg_d_b10 if avg_d_b10 is not None else (avg_deaths_focus * 0.22)
        xp10_val = avg_xp10 if avg_xp10 is not None else 2550.0
        score_laning = _clamp_score(78.0 - max(0.0, d10_val - 0.85) * 16.0 + (xp10_val - 2550.0) / 70.0)

        # Dim 3: Mid-Game Tempo & Core Item Timing (Divine Pos 4 target: first core ~15.5m = 930s, GPM ~345)
        core_sec_val = avg_core_sec if avg_core_sec is not None else 1050.0
        score_tempo = _clamp_score(80.0 - max(0.0, core_sec_val - 930.0) / 14.0 + (avg_gpm_focus - 330.0) / 12.0)

        # Dim 4: Teamfight Impact & Survivability (Divine Pos 4 target: KP >= 63%, avg_deaths <= 6.2)
        score_teamfight = _clamp_score(
            68.0
            + (avg_kp_focus - 0.58) * 95.0
            - max(0.0, avg_deaths_focus - 6.0) * 5.2
            + (avg_dmg_share - 0.13) * 70.0
        )

        # Dim 5: Vision Efficiency & Map Resources (Divine Pos 4 target: obs_killed >= 2.3, deward_hit_rate >= 0.32, stacks >= 1.5)
        sen_val = avg_sen if avg_sen is not None else 6.0
        obsk_val = avg_obsk if avg_obsk is not None else 1.7
        hit_rate = obsk_val / max(1.0, sen_val)
        stack_val = avg_stacks if avg_stacks is not None else 0.7
        score_vision = _clamp_score(
            44.0
            + min(20.0, obsk_val * 7.5)
            + min(18.0, hit_rate * 48.0)
            + min(14.0, stack_val * 8.0)
        )

        dimension_scores = {
            "hero_pool": score_hero_pool,
            "laning": score_laning,
            "tempo_timing": score_tempo,
            "teamfight_survival": score_teamfight,
            "vision_objective": score_vision,
        }

        # 6. Automated Bottleneck Ranking & Concrete 2-Week Training Goals
        core_offrole = [m for m in matches if m.get("detected_role") in (1, 2)]
        sup_mainrole = [m for m in matches if m.get("detected_role") in (4, 5)]
        bottlenecks, goals = self._derive_bottlenecks_and_goals(
            all_matches_count=n,
            core_offrole=core_offrole,
            sup_mainrole=sup_mainrole,
            focus_matches=focus_matches,
            focus_parsed=focus_parsed,
            avg_deaths=avg_deaths_focus,
            avg_deaths_win=avg_deaths_win,
            avg_deaths_loss=avg_deaths_loss,
            avg_d_b10=avg_d_b10,
            avg_d_10_25=avg_d_10_25,
            avg_kp=avg_kp_focus,
            avg_gpm=avg_gpm_focus,
            avg_core_sec=avg_core_sec,
            avg_sen=avg_sen,
            avg_obsk=avg_obsk,
            avg_stacks=avg_stacks,
            trap_heroes=trap_heroes,
            unique_heroes=unique_heroes,
            wr_low_death=wr_low_death,
            wr_high_death=wr_high_death,
            wr_fast_core=wr_fast_core,
            wr_slow_core=wr_slow_core,
        )

        return {
            "match_count": n,
            "parsed_count": len(parsed_matches),
            "wins": wins,
            "losses": n - wins,
            "win_rate": round(wins / n * 100, 1),
            "pos4_count": len(pos4_matches),
            "pos4_win_rate": round(sum(1 for m in pos4_matches if m.get("win")) / max(1, len(pos4_matches)) * 100, 1),
            "focus_label": "4号位专精样本" if len(pos4_matches) >= 5 else "全样本",
            "focus_count": fn,
            "focus_parsed_count": len(focus_parsed),
            "queue_breakdown": queue_breakdown,
            "role_breakdown": role_breakdown,
            "hero_matrix": hero_matrix,
            "unique_heroes": unique_heroes,
            "comfort_heroes": comfort_heroes,
            "trap_heroes": trap_heroes,
            "benchmark_hero_evals": benchmark_hero_evals,
            "metrics": {
                "avg_kda": round(avg_kda_focus, 2),
                "avg_deaths": round(avg_deaths_focus, 2),
                "avg_deaths_win": round(avg_deaths_win, 2),
                "avg_deaths_loss": round(avg_deaths_loss, 2),
                "avg_kp_pct": round(avg_kp_focus * 100, 1),
                "avg_gpm": round(avg_gpm_focus, 1),
                "avg_xpm": round(avg_xpm_focus, 1),
                "avg_damage_share_pct": round(avg_dmg_share * 100, 1),
                "avg_stuns_sec": round(avg_stuns, 1),
                "avg_healing": round(avg_healing, 0),
                "avg_tower_damage": round(avg_tower_dmg, 0),
                "avg_lh10": round(avg_lh10, 1) if avg_lh10 is not None else None,
                "avg_xp10": round(avg_xp10, 0) if avg_xp10 is not None else None,
                "avg_gold10": round(avg_gold10, 0) if avg_gold10 is not None else None,
                "avg_deaths_before_10": round(avg_d_b10, 2) if avg_d_b10 is not None else None,
                "avg_deaths_10_to_25": round(avg_d_10_25, 2) if avg_d_10_25 is not None else None,
                "avg_deaths_after_25": round(avg_d_a25, 2) if avg_d_a25 is not None else None,
                "avg_obs_placed": round(avg_obs, 2) if avg_obs is not None else None,
                "avg_sen_placed": round(avg_sen, 2) if avg_sen is not None else None,
                "avg_obs_killed": round(avg_obsk, 2) if avg_obsk is not None else None,
                "deward_per_sentry": round(deward_per_sentry, 2) if deward_per_sentry is not None else None,
                "avg_camps_stacked": round(avg_stacks, 2) if avg_stacks is not None else None,
                "avg_teamfight_pct": round(avg_tf * 100, 1) if avg_tf is not None else None,
                "avg_boots_min": round(avg_boots_sec / 60.0, 2) if avg_boots_sec is not None else None,
                "avg_first_core_min": round(avg_core_sec / 60.0, 2) if avg_core_sec is not None else None,
                "avg_first_core_sec": round(avg_core_sec, 1) if avg_core_sec is not None else None,
                "avg_shard_min": round(avg_shard_sec / 60.0, 2) if avg_shard_sec is not None else None,
                "top_first_cores": top_first_cores,
            },
            "win_correlations": {
                "low_death_le_6": {"games": len(low_death_games), "win_rate": wr_low_death},
                "high_death_ge_7": {"games": len(high_death_games), "win_rate": wr_high_death},
                "fast_core_le_17m": {"games": len(fast_core_games), "win_rate": wr_fast_core},
                "slow_core_gt_17m": {"games": len(slow_core_games), "win_rate": wr_slow_core},
                "high_kp_ge_60": {"games": len(high_kp_games), "win_rate": wr_high_kp},
                "low_kp_lt_60": {"games": len(low_kp_games), "win_rate": wr_low_kp},
            },
            "dimension_scores": dimension_scores,
            "bottlenecks": bottlenecks,
            "recommended_goals": goals,
        }

    def _derive_bottlenecks_and_goals(
        self,
        all_matches_count: int,
        core_offrole: List[Dict[str, Any]],
        sup_mainrole: List[Dict[str, Any]],
        focus_matches: List[Dict[str, Any]],
        focus_parsed: List[Dict[str, Any]],
        avg_deaths: float,
        avg_deaths_win: float,
        avg_deaths_loss: float,
        avg_d_b10: Optional[float],
        avg_d_10_25: Optional[float],
        avg_kp: float,
        avg_gpm: float,
        avg_core_sec: Optional[float],
        avg_sen: Optional[float],
        avg_obsk: Optional[float],
        avg_stacks: Optional[float],
        trap_heroes: List[Dict[str, Any]],
        unique_heroes: int,
        wr_low_death: Optional[float],
        wr_high_death: Optional[float],
        wr_fast_core: Optional[float],
        wr_slow_core: Optional[float],
    ) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        candidates: List[Dict[str, Any]] = []
        goals: List[Dict[str, Any]] = []

        # Candidate 1: Death control & loss-game feeding spiral
        if avg_deaths > 6.0 or (avg_deaths_loss - avg_deaths_win) >= 2.8:
            severity = round((avg_deaths - 5.8) * 12 + max(0.0, avg_deaths_loss - avg_deaths_win) * 4, 1)
            corr_note = ""
            if wr_low_death is not None and wr_high_death is not None:
                corr_note = f"实证数据：当你单局死亡 ≤ 6 次时胜率高达 {wr_low_death}%，而死亡 ≥ 7 次时胜率骤降至 {wr_high_death}%。"
            candidates.append(
                {
                    "severity": severity,
                    "title": "逆风局与中期站位阵亡偏多（放完第一套技能后缺乏退场纪律）",
                    "evidence": f"场均死亡 {avg_deaths:.2f} 次（胜局 {avg_deaths_win:.1f} 次 vs 败局 {avg_deaths_loss:.1f} 次）。{corr_note}",
                    "fix": "小花仙/墨客/松鼠/风行均为高机动或远施法4号位，严禁在无视野高坡肉身排眼或顶前排吃第一波先手；放完首轮控制后立刻横向拉出战场等第二轮6~10秒CD。",
                }
            )
            target_d = round(max(5.5, avg_deaths - 1.2), 1)
            goals.append(
                {
                    "category": "团战生存与拉扯",
                    "metric_key": "avg_deaths",
                    "operator": "<=",
                    "baseline_value": round(avg_deaths, 2),
                    "target_value": target_d,
                    "current_value": round(avg_deaths, 2),
                    "description": f"将4号位场均死亡从 {avg_deaths:.2f} 压低至 ≤ {target_d} 次",
                    "action_plan": "1) 12分钟后绝不独自踏入河道/敌方三角区无视野黑区插排眼；2) 团战站位保持在3号位侧后方 600-900 码，打完第一套技能立刻进树林/阴影拉扯等第二套CD。",
                }
            )

        # Candidate 2: Early Laning (0-10m) Deaths & Lane Tempo
        if avg_d_b10 is not None and avg_d_b10 > 0.95:
            severity = round((avg_d_b10 - 0.8) * 26, 1)
            candidates.append(
                {
                    "severity": severity,
                    "title": "前10分钟对线期阵亡偏高，易送出敌方1号位无解肥节奏",
                    "evidence": f"已解析对局前10分钟场均死亡 {avg_d_b10:.2f} 次（超凡分段4号位标杆 ≤ 0.85 次）。",
                    "fix": "1~3级换血前先看双方小兵数量（不顶远程兵平A强换），利用小花仙W/松鼠树林闪避/风行E规避反打；每到 1:15/2:15 封敌方小野、拉己方大野重置兵线，劣势线 4/6 分钟果断控中路水符/动符止损。",
                }
            )
            target_db10 = round(max(0.8, avg_d_b10 - 0.35), 2)
            goals.append(
                {
                    "category": "对线期换血与止损",
                    "metric_key": "avg_deaths_before_10",
                    "operator": "<=",
                    "baseline_value": round(avg_d_b10, 2),
                    "target_value": target_db10,
                    "current_value": round(avg_d_b10, 2),
                    "description": f"前10分钟场均死亡从 {avg_d_b10:.2f} 降至 ≤ {target_db10} 次",
                    "action_plan": "出门必带真眼封敌方5号位小野+带足补给/榴弹；3分钟抢莲花前不盲目越兵线硬拼；若边路组合天然劣势，利用拉大野和6分钟控符游中破局。",
                }
            )

        # Candidate 3: First Core Item Timing
        if avg_core_sec is not None and avg_core_sec > 975:
            core_min = round(avg_core_sec / 60.0, 2)
            severity = round((avg_core_sec - 930) / 10.0, 1)
            corr_note = ""
            if wr_fast_core is not None and wr_slow_core is not None:
                corr_note = f"当你 17 分钟内做出首件核心装时胜率 {wr_fast_core}%，晚于 17 分钟时胜率 {wr_slow_core}%。"
            candidates.append(
                {
                    "severity": severity,
                    "title": "第一件核心功能/先手装成型偏慢，错过4号位最强节奏窗口",
                    "evidence": f"首件核心装平均 {core_min:.1f} 分钟成型（高分段4号位标杆 14.5~16.0 分钟）。{corr_note}",
                    "fix": "10~16分钟在非开雾空窗期主动接管队友离开的危险线/塔前线（用墨客Q、小花仙Q+W、风行W、松鼠Q+W远距离安全清波），逆风优先低平滑度救人装（推推/微光/以太/阿托斯）而非憋昂贵大件。",
                }
            )
            target_cmin = round(max(15.5, core_min - 1.5), 1)
            goals.append(
                {
                    "category": "中期经济与关键装Timing",
                    "metric_key": "avg_first_core_min",
                    "operator": "<=",
                    "baseline_value": core_min,
                    "target_value": target_cmin,
                    "current_value": core_min,
                    "description": f"第一件核心装平均成型时间从 {core_min:.1f} 分钟提前至 ≤ {target_cmin} 分钟",
                    "action_plan": "固定“鞋子+魔杖 -> 首件2100~2700金功能装（推推/微光/吹风/阿托斯/以太）”平滑路线，10~15分钟利用远距离技能顺路收无人吃的一塔前兵线，减少买活死或频繁阵亡断存款。",
                }
            )

        # Candidate 4: Kill Participation / Active Tempo Connection
        if avg_kp < 0.61:
            kp_pct = round(avg_kp * 100, 1)
            severity = round((0.63 - avg_kp) * 180, 1)
            candidates.append(
                {
                    "severity": severity,
                    "title": "前中期参战连接率仍有提升空间（与中单/3号位开雾联动不足）",
                    "evidence": f"场均参战率 {kp_pct}%（超凡分段活跃4号位标杆 ≥ 62%~65%）。",
                    "fix": "盯紧3个黄金游走节点：6:00 中路神符、7:00 经验神龛争夺、以及己方中单/3号位拿到跳刀或到6级的第一时间主动买雾发信号抓人。",
                }
            )
            target_kp = round(min(65.0, kp_pct + 4.0), 1)
            goals.append(
                {
                    "category": "地图节奏与开雾联动",
                    "metric_key": "avg_kp_pct",
                    "operator": ">=",
                    "baseline_value": kp_pct,
                    "target_value": target_kp,
                    "current_value": kp_pct,
                    "description": f"将场均参战率从 {kp_pct}% 提升至 ≥ {target_kp}%",
                    "action_plan": "每局主动包揽前两颗诡计之雾：第1颗在 6~8 分钟配合中单动符/7分钟经验符出击，第2颗在3号位关键装（跳刀/团队装）刚到手的30秒内立刻发起进攻。",
                }
            )

        # Candidate 5: Pos 4 "5.5 Poverty Mentality" — Blind Sentry Spam + Low Deward Hit Rate + Low Stacking
        if (avg_obsk is not None and avg_obsk < 2.3) or (avg_stacks is not None and avg_stacks < 1.2):
            obsk_v = avg_obsk if avg_obsk is not None else 0.0
            sen_v = avg_sen if avg_sen is not None else 0.0
            hit_pct = round(obsk_v / max(1.0, sen_v) * 100, 1) if sen_v > 0 else 0.0
            stk_v = avg_stacks if avg_stacks is not None else 0.0
            severity = round(max(6.0, (2.4 - obsk_v) * 9 + max(0.0, 0.30 - obsk_v / max(1.0, sen_v)) * 35 + (1.5 - stk_v) * 5), 1)
            candidates.append(
                {
                    "severity": severity,
                    "title": "“4号位打成贫民5.5号位”：真眼盲排空耗经济 + 顺路囤野偏少，拖慢首件救人装",
                    "evidence": f"场均购买并插下 {sen_v:.1f} 个真眼，但仅反到 {obsk_v:.2f} 个假眼（真眼命中率仅 {hit_pct}%，超凡标杆 ≥ 32%），且场均囤野仅 {stk_v:.2f} 组、4号位GPM仅 {avg_gpm:.0f}。",
                    "fix": "戒掉“看高台就随手插真眼盲猜”的习惯（每局空耗500~800金且排眼时极易被抓）；先观察敌方辅助走位/物品栏变化或利用高坡技能视野确认后再反眼；路过三角区在 xx:53 用墨客Q/风行W/松鼠Q顺手远程囤野。",
                }
            )
            goals.append(
                {
                    "category": "视野命中率与顺路囤野",
                    "metric_key": "avg_obs_killed",
                    "operator": ">=",
                    "baseline_value": round(obsk_v, 2),
                    "target_value": round(max(2.3, obsk_v + 0.6), 2),
                    "current_value": round(obsk_v, 2),
                    "description": f"减少无效盲插真眼，将场均反掉假眼从 {obsk_v:.2f} 提升至 ≥ {max(2.3, round(obsk_v + 0.6, 1))} 个（囤野 ≥ 1.5 组）",
                    "action_plan": "真眼只插在“确认敌方刚路过/团战必争口/封关键野点”位置，拒绝孤身去暗区排眼；每分钟45秒看一眼表，顺路远程囤大野/远古。",
                }
            )

        # Candidate 6: Off-role Pos 1/2 MMR Bleed & Hero Pool Focus
        if len(core_offrole) >= 6:
            c_wins = sum(1 for m in core_offrole if m.get("win"))
            c_wr = round(c_wins / len(core_offrole) * 100, 1)
            s_wins = sum(1 for m in sup_mainrole if m.get("win"))
            s_wr = round(s_wins / max(1, len(sup_mainrole)) * 100, 1)
            if s_wr - c_wr >= 15.0:
                trap_names = "、".join(f"{t['hero_cn']}({t['wins']}胜{t['losses']}负)" for t in trap_heroes[:3])
                severity = round((s_wr - c_wr) * 0.75, 1)
                candidates.append(
                    {
                        "severity": severity,
                        "title": "跨位置客串 1/2 号位严重回吐辅助位净胜分（上分最大隐形漏斗）",
                        "evidence": f"全样本 {all_matches_count} 场共使用 {unique_heroes} 个英雄：打 4/5 号位辅助时 {len(sup_mainrole)} 场高达 {s_wr}% 胜率（净胜 +{s_wins - (len(sup_mainrole)-s_wins)} 场），但客串 1/2 号位 {len(core_offrole)} 场胜率仅 {c_wr}%（{c_wins}胜{len(core_offrole)-c_wins}负" + (f"，如{trap_names}" if trap_names else "") + "），几乎把辅助挣的分数亏回去了。",
                        "fix": "天梯单双排冲超凡期间严格锁定 4 号位（缺票被迫补位也优先选熟悉的墨客/小花仙打 5 号位，绝不轻易补 1/2 号位核心），将英雄池聚焦在墨客、小花仙、风行、小松鼠四大标杆上。",
                    }
                )
                goals.append(
                    {
                        "category": "位置与英雄池纪律",
                        "metric_key": "avg_gpm",
                        "operator": ">=",
                        "baseline_value": round(avg_gpm, 1),
                        "target_value": round(max(340.0, avg_gpm + 22.0), 1),
                        "current_value": round(avg_gpm, 1),
                        "description": f"聚焦4/5号位主修池，同时通过收危险塔前线+少死将4号位GPM从 {avg_gpm:.0f} 提至 ≥ {round(max(340.0, avg_gpm + 22.0), 0):.0f}",
                        "action_plan": "天梯排位只勾4/5号位（攒定位票场次也全部用墨客/花仙完成），10~18分钟利用远施法技能安全接管无人吃的塔前兵线。",
                    }
                )

        candidates.sort(key=lambda x: x["severity"], reverse=True)
        # Ensure we always have 3~4 crisp goals
        return candidates[:4], goals[:4]
