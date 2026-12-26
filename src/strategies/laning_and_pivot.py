"""Phase 1 Laning Mechanics & Scenario A (When to Abandon a Losing Lane) Strategy (`src/strategies/laning_and_pivot.py`).
Evaluates: starting regen/grenade/sentry, camp blocking & pulling, wave dragging, 3/6/9m lotus control,
2v2 trading damage & core economy diff, and exact lane-abandon / pivot execution.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from src.features.entities import MatchFeatureBundle
from src.strategies.base import (
    AnalysisStrategy,
    AttributionSource,
    FindingPolarity,
    StrategyFinding,
    fmt_clock,
)


class LaningAndPivotStrategy(AnalysisStrategy):
    strategy_id = "laning_and_pivot"
    phase_label = "1. 对线期细节与弃线游走决策 (00:00–10:00)"

    def evaluate(
        self,
        fb: MatchFeatureBundle,
        guide: Optional[Dict[str, Any]] = None,
    ) -> tuple[Optional[int], List[StrategyFinding]]:
        if fb.laning is None:
            return None, []

        ln = fb.laning
        rot = fb.rotation
        findings: List[StrategyFinding] = []
        score = 72

        matchup_str = (
            f"{fb.hero_cn}+{'/'.join(ln.ally_heroes_cn) or '队友'} vs {'/'.join(ln.enemy_heroes_cn) or '敌方边路'}"
        )

        # 1. Starting items, camp blocking, pulls, wave drags & Lotus control
        if ln.camp_block_or_unblock_sentry_3m:
            score += 5
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title="对线期封野/反封野真眼执行到位",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=f"前 3 分半内在大小野封拉区布置了封野/反封野真眼（出门装：{'、'.join(ln.starting_items_cn[:6]) or '常规出门'}），前 8 分钟补充补给/榴弹共 {ln.regen_items_bought_8m} 件。",
                    why_chain="封死敌方5号位小野能阻止敌方消兵控线，迫使兵线自然推向己方劣势路塔前，保障3号位安全吃线。",
                    counterfactual_or_advice="继续保持出门至少1真眼封敌方小野（或秒反敌方封大野真眼）的标准开局习惯。",
                    severity=5.5,
                )
            )
        else:
            score -= 6
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title="前 3 分钟缺少野点封野/反封野真眼博弈",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence=f"前 3:30 未检测到在边路大小野区落真眼（前8分钟补给购买 {ln.regen_items_bought_8m} 件）。",
                    why_chain="未封敌方小野会让敌方5号位在 1:15 / 2:15 自由拉野消兵 → 兵线长期停在敌方一塔前，你和3号位不得不越河道吃经验，极易被绕后击杀。",
                    counterfactual_or_advice="若 00:40 在敌方小野刷新框边缘树林藏一颗封野真眼（或肉身卡 01:00 第一波野），前 3 分钟兵线态势会主动很多。",
                    next_game_drill="出门固定买 1 颗真眼 + 血腥榴弹，00:45 准时封死敌方优势路小野或抢开己方大野。",
                    severity=6.0,
                )
            )

        # Lotus control (3:00 / 6:00 / 9:00)
        if ln.lotus_used_count >= 2:
            score += 6
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title=f"边路疗伤莲花控制出色（共夺取使用 {ln.lotus_used_count} 颗）",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=f"本局成功控下并使用疗伤莲花 {ln.lotus_used_count} 次，配合拉野/控线动作 {ln.pull_events_count} 次"
                    + (f"、断兵/勾兵 {ln.wave_drag_events_count} 次。" if ln.wave_drag_events_count > 0 else "。"),
                    why_chain="每 3 分钟的莲花等于免费 125 血+125 蓝瞬回，抢到即多打一套技能换血优势，还能断绝敌方1号位无伤赖线的资本。",
                    counterfactual_or_advice="继续卡 02:50 / 05:50 提前推线抢占莲花池外侧身位。",
                    severity=6.2,
                )
            )
        elif ln.lotus_used_count == 0 and fb.duration_sec >= 1200:
            score -= 4
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title="对线期疗伤莲花（3/6/9分钟）零获取",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence=f"整场 `famango`（疗伤莲花）使用次数为 0（对线期拉野/野区交互 {ln.pull_events_count} 次）。",
                    why_chain="放弃 3:00 / 6:00 莲花相当于白送敌方 1+5 额外 250~500 点血蓝续航 → 换血必然进入慢性亏空。",
                    counterfactual_or_advice="每逢 2:45 与 5:45 提前用 AOE 技能帮 3 号位推线进敌方塔，趁敌方大哥塔下补刀时顺手摘走莲花。",
                    next_game_drill="看到游戏时钟 02:45 立刻往莲花池靠拢推线抢第一颗莲花。",
                    severity=5.2,
                )
            )

        # Trading & Positioning Dwell Summary
        top_zones = "、".join(f"{z}({pct}%)" for z, pct in list(ln.zone_dwell_pct.items())[:3])
        dealt_str = " / ".join(f"打{k} {v}" for k, v in ln.damage_dealt_to_lane_enemies.items()) or "未细分对线目标伤害"
        taken_str = " / ".join(f"吃{k} {v}" for k, v in ln.damage_taken_from_lane_enemies.items()) or "未细分承伤"

        # 2. Scenario A: Lane Deficit & When to Pivot / Abandon Lane
        lane_losing_at_6m = (
            ln.deaths_before_6m >= 2
            or (ln.core_gold_diff_6m is not None and ln.core_gold_diff_6m <= -650)
            or (ln.core_xp_diff_6m is not None and ln.core_xp_diff_6m <= -550)
        )
        side_lane_dwell = sum(
            pct for z, pct in ln.zone_dwell_pct.items() if "上路" in z or "下路" in z
        )
        rotated_actively = bool(
            rot and (rot.early_other_lane_kills_assists >= 1 or rot.twin_gate_uses >= 1 or len(rot.river_runes_12m) >= 1)
        )

        if lane_losing_at_6m:
            early_d_ts = [fmt_clock(t) for t in ln.first_two_deaths_sec]
            if (not rotated_actively) and ln.deaths_before_10m > ln.deaths_before_6m and side_lane_dwell >= 68.0:
                score -= 14
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.WEAKNESS,
                        title="【弃线决策失误：死赖坐牢】边路已触发止损红线仍强留线上连死分经验",
                        attribution=AttributionSource.EXECUTION_GAP,
                        fact_evidence=(
                            f"分路（{matchup_str}）在 6 分钟前已处于明显劣势（前6分钟阵亡 {ln.deaths_before_6m} 次 {early_d_ts}，"
                            f"6分钟己方核经济差 {ln.core_gold_diff_6m if ln.core_gold_diff_6m is not None else '落后'}），"
                            f"但前10分钟边路驻留仍高达 {side_lane_dwell:.0f}%（热区：{top_zones}），6~10分钟又继续阵亡至 {ln.deaths_before_10m} 次，10分钟己方核经济差扩大至 {ln.core_gold_diff_10m}。"
                        ),
                        why_chain=(
                            "第一层原因：敌方1+5已形成等级与装备击杀线，2v2 正面换血已无胜算；"
                            "第二层原因：你继续留在线上既救不了3号位，又分走了他宝贵的单人塔下经验，同时没去控 6 分钟中路符或走双生门逼敌方5号位TP，导致一路崩变全局被动。"
                        ),
                        counterfactual_or_advice=(
                            "【反事实弃线标准】当 5 分钟前已连死 2 次或敌方大哥领先 1.5 级时，立刻执行“弃线三步法”："
                            "1) 先拉一波己方大野或断一波兵把线拽回塔前；2) 05:45 直接离开边路去控 6:00 中路神符游中，或钻双生门抓敌方优势路逼敌方辅助TP回防；3) 06:50 回拿智慧神符保自身到6级。"
                        ),
                        next_game_drill="边路连死 2 次后严禁复活直接 TP 回原路硬拼，改为走中控符或拉大野后钻双生门破局。",
                        severity=9.2,
                        referenced_timestamps_sec=list(ln.first_two_deaths_sec),
                    )
                )
            elif rotated_actively:
                score += 6
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.STRENGTH,
                        title="【弃线止损果断】高压劣势线及时通过控符/双生门游走换取外路节奏",
                        attribution=AttributionSource.PROACTIVE,
                        fact_evidence=(
                            f"面对高压对线（{matchup_str}，6分钟经济差 {ln.core_gold_diff_6m}），没有盲目死磕，"
                            f"而是通过跨路游走收获 {rot.early_other_lane_kills_assists if rot else 0} 次外路击杀/助攻、双生门使用 {rot.twin_gate_uses if rot else 0} 次、控符 {len(rot.river_runes_12m) if rot else 0} 次（热区：{top_zones}）。"
                        ),
                        why_chain="天然劣势组合强打只会连送；主动游走中路/下路能逼迫敌方5号位离开优势路TP支援，反而给自家3号位创造出安全的 1v1 补经济空间。",
                        counterfactual_or_advice="注意弃线离开前最好先帮3号位拉一波大野把兵线重置回塔前，避免3号位被控线。",
                        severity=7.4,
                    )
                )
            else:
                score -= 7
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.WEAKNESS,
                        title="对线期受压制，需提前规划拉大野重置与 6 分钟游走窗口",
                        attribution=AttributionSource.STRUCTURAL,
                        fact_evidence=f"对线组合（{matchup_str}），前10分钟阵亡 {ln.deaths_before_10m} 次，6/10分钟核心经济差 {ln.core_gold_diff_6m} / {ln.core_gold_diff_10m}（伤害交换：{dealt_str}；{taken_str}）。",
                        why_chain="边路换血落入下风后未拉开兵线位置，导致敌方1号位无压力发育。",
                        counterfactual_or_advice="遇到线霸组合，1~3级避免顶小兵平A硬换，优先用大野拉扯兵线或勾敌方后排兵绕塔后。",
                        next_game_drill="劣势线每逢 xx:17 / xx:47 优先去拉大野破坏敌方控线。",
                        severity=6.8,
                        referenced_timestamps_sec=list(ln.first_two_deaths_sec),
                    )
                )
        else:
            # Even or winning lane
            if ln.deaths_before_10m == 0 or (ln.core_gold_diff_10m is not None and ln.core_gold_diff_10m >= 350):
                score += 10
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.STRENGTH,
                        title="对线期压制与站位拉扯稳健，成功帮 3 号位打出优势线",
                        attribution=AttributionSource.PROACTIVE,
                        fact_evidence=(
                            f"分路（{matchup_str}）前10分钟阵亡 {ln.deaths_before_10m} 次、参与击杀 {ln.kills_or_assists_before_10m} 次，"
                            f"10分钟等级 {ln.level_at_10m} 级（补刀 {ln.lh_at_10}/{ln.dn_at_10}），帮己方核心【{ln.ally_core_cn}】在10分钟建立 {ln.core_gold_diff_10m or 0:+d} 经济差（走位热区：{top_zones}）。"
                        ),
                        why_chain="利用树林侧翼站位消耗敌方血量且自身不死，不仅压低了敌方1号位补刀效率，还保住了自己准时拿绿鞋/秘法的节奏。",
                        counterfactual_or_advice="对线打出优势后，可在 7~9 分钟配合 3 号位压掉敌方优势路一塔，尽早解放自己去钻敌方野区做深眼。",
                        severity=7.8,
                    )
                )
            elif (not rotated_actively) and ln.core_gold_diff_10m is not None and ln.core_gold_diff_10m <= -900:
                score -= 8
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.WEAKNESS,
                        title="【裸奔弃线或线上低效】前6分钟未崩但10分钟己方3号位大幅落后且外路无斩获",
                        attribution=AttributionSource.EXECUTION_GAP,
                        fact_evidence=f"6分钟核心经济差尚可({ln.core_gold_diff_6m})，但10分钟跌至 {ln.core_gold_diff_10m}，且外路游走击杀为 0（热区：{top_zones}）。",
                        why_chain="6~10分钟离开边路时兵线停在敌方塔前未拉回，导致3号位独自坐牢，而游走又未卡准中单大招或加速符时间白跑一趟。",
                        counterfactual_or_advice="离开优势/均势边路去控符前，务必先把兵线推进敌方塔内（弹回己方方向）或拉一波大野。",
                        next_game_drill="每次离开边路游走前先问自己：兵线是在往我家推，还是卡在对面塔前？",
                        severity=6.6,
                    )
                )

        final_score = max(25, min(96, score))
        return final_score, findings
