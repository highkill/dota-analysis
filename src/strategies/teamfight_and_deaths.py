"""Phase 4 Teamfights, Death 5D Audit & Phase 6 Turning-Point Counterfactuals (`src/strategies/teamfight_and_deaths.py`).
Phase 5 Vision Lifecycle & Scenario E Dark-Map Safe Warding (`src/strategies/vision_and_darkmap.py`).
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


class TeamfightAndDeathsStrategy(AnalysisStrategy):
    strategy_id = "teamfight_and_deaths"
    phase_label = "4 & 6. 团战表现、死亡五维审计与关键胜负手反事实推演"

    def evaluate(
        self,
        fb: MatchFeatureBundle,
        guide: Optional[Dict[str, Any]] = None,
    ) -> tuple[Optional[int], List[StrategyFinding]]:
        if fb.data_tier == "L1_BASIC":
            return None, []

        findings: List[StrategyFinding] = []
        score = 72

        my_tfs = [tf for tf in fb.teamfights if tf.player_participated]
        first_deaths = [tf for tf in my_tfs if tf.player_died_first_on_team]
        zero_death_big_tfs = [tf for tf in my_tfs if not tf.player_died and sum(tf.player_spells_cast.values()) >= 3]

        unused_save_deaths = [d for d in fb.deaths_list if d.unused_owned_save_items_cn]
        pickoff_deaths = [d for d in fb.deaths_list if not d.in_teamfight and d.time_sec >= 600 and not d.traded_within_12s]

        # 1. First Allied Death in Teamfights (Frontline overextension check)
        if len(first_deaths) >= 2:
            score -= 13
            fd_ts = [tf.start_sec for tf in first_deaths[:3]]
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title=f"【团战站位越界】在 {len(first_deaths)} 波大团战中成为己方第一个暴毙的人",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence=(
                        f"全队共记录 {len(fb.teamfights)} 波大团（你参战 {len(my_tfs)} 波），"
                        f"你在 {', '.join(fmt_clock(t) for t in fd_ts)} 开打的团战中均是己方第一个阵亡者。"
                    ),
                    why_chain=(
                        f"第一层：开团对峙期站位越过了己方 3 号位，肉身暴露在敌方第一波跳刀/先手视野内；"
                        f"第二层：【{fb.hero_cn}】属于多轮技能控制/拉扯型 4 号位，开团秒死意味着少打至少两轮控制与救人装，团战瞬间沦为 4 打 5。"
                    ),
                    counterfactual_or_advice="开团前强制自己藏在侧翼树林或 3 号位身后 700~900 码雾区，等敌方第一波关键先手交到你家前排身上后，你再反手进场给控制！",
                    next_game_drill="团战开打前默念：看不见敌方跳刀位绝不露头站在兵线上，永远让3号位走在我前面一个身位。",
                    severity=9.0,
                    referenced_timestamps_sec=fd_ts,
                )
            )
        elif my_tfs and len(first_deaths) == 0 and len(zero_death_big_tfs) >= 2:
            score += 11
            zd_ts = [tf.start_sec for tf in zero_death_big_tfs[:3]]
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title=f"团战站位拉扯极佳：{len(my_tfs)} 波参战零首死，多次零阵亡打满多轮技能",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=(
                        f"参战 {len(my_tfs)} 波大团从未成为己方首死突破口，且在 {', '.join(fmt_clock(t) for t in zd_ts)} 等 {len(zero_death_big_tfs)} 波团战中存活到最后并高频释放多轮技能。"
                    ),
                    why_chain="4 号位活得越久，6~10 秒短 CD 控制就能打出第 2、第 3 套，创造远超自身面板经济的团战控制量。",
                    counterfactual_or_advice="继续保持“打完一套技能立刻往树林阴影横拉等 CD，CD 好了再回头给第二套”的节奏！",
                    severity=8.2,
                    referenced_timestamps_sec=zd_ts,
                )
            )

        # 2. Dying with unused active defensive/save items in inventory!
        if unused_save_deaths:
            score -= 8
            ud0 = unused_save_deaths[0]
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title="【装备死在包里】阵亡时身上已成型的保命/功能装未按出",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence=(
                        f"共有 {len(unused_save_deaths)} 次阵亡（如 {fmt_clock(ud0.time_sec)} 被【{ud0.killer_cn}】击杀）发生时，"
                        f"背包内已拥有的主动保命装【{'、'.join(ud0.unused_owned_save_items_cn)}】在该波交火中为 0 释放。"
                    ),
                    why_chain="要么是被先手连控到死（说明站位太靠前进入了敌方无预警先手圈），要么是团战注意力全在放进攻技能而忘了双击快捷键自救。",
                    counterfactual_or_advice="把最关键的保命装（微光/推推/吹风/绿杖）永远放在最顺手的固定快捷键（如空格或侧键）并开启“双击对自身施放”。",
                    next_game_drill="做出保命装的第一时间把格子拖到固定保命键位，挨打瞬间先按保命装再回头放技能。",
                    severity=7.7,
                    referenced_timestamps_sec=[ud0.time_sec],
                )
            )

        # 3. Mid/Late Isolated Pick-off Deaths outside Teamfights
        if len(pickoff_deaths) >= 3:
            score -= 11
            pk_ts = [d.time_sec for d in pickoff_deaths[:4]]
            iso_confirmed = sum(1 for d in pickoff_deaths if d.isolated_no_ally_1800 is True)
            iso_note = f"（其中 .dem 坐标证实 {iso_confirmed} 次身边1800码内无任何存活队友）" if iso_confirmed > 0 else ""
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title=f"中后期非团战单抓白给偏多（{len(pickoff_deaths)} 次无换命阵亡）",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence=(
                        f"10 分钟后有 {len(pickoff_deaths)} 次阵亡发生在大团战之外且 ±12 秒内未换掉任何敌方英雄或建筑"
                        f"（节点：{', '.join(fmt_clock(t) for t in pk_ts)}）{iso_note}。"
                    ),
                    why_chain="中期单抓阵亡不仅送钱，更致命的是读秒 40~70 秒期间敌方直接利用 5 打 4 控盾或拔掉二塔/高地。",
                    counterfactual_or_advice="15 分钟后看小地图若敌方 ≥3 名抓人英雄消失，立刻停止在河道外露头收第二波线，缩回树林或回到大哥身边。",
                    next_game_drill="中期带危险线严格遵守“只放一个远技能清一波就进树林回撤，绝不贪第二波露头补刀”。",
                    severity=8.5,
                    referenced_timestamps_sec=pk_ts,
                )
            )

        # 4. Phase 6: Key Match Turning Points & Counterfactual Reasoning
        for tp in fb.turning_points:
            t_sec = tp.start_min * 60
            ev_str = "；".join(tp.key_events) if tp.key_events else "爆发决定性团战交换"
            if tp.gold_swing <= -2500:
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.WEAKNESS if tp.player_deaths_in_window > 0 else FindingPolarity.INFO,
                        title=f"【全局胜负手拐点 {tp.start_min}:00–{tp.end_min}:00】3 分钟内团队经济断崖下跌 {tp.gold_swing} 金",
                        attribution=AttributionSource.TEAM_SYNC,
                        fact_evidence=(
                            f"团队经济差从 {tp.adv_before:+d} 骤变至 {tp.adv_after:+d}（期间关键事件：{ev_str}；"
                            f"你在此窗口内阵亡 {tp.player_deaths_in_window} 次，买活 {tp.buybacks_in_window} 次）。"
                        ),
                        why_chain="经济断崖通常源于“掉人后未果断放外塔/肉山，陆续赶去少打多连环送并丢掉地图核心目标”。",
                        counterfactual_or_advice=(
                            "【反事实决策复盘】当队友已被抓先减员时，4 号位最优解不是冲上去陪葬守必掉的塔，而是立刻去另一路用技能断掉兵线（让敌方赢团也推不了高地/二塔），把损失止血在一波击杀内！"
                        ),
                        severity=8.3 if tp.player_deaths_in_window > 0 else 6.0,
                        referenced_timestamps_sec=[t_sec],
                    )
                )
            elif tp.gold_swing >= 2500:
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.STRENGTH,
                        title=f"【全局黄金起势点 {tp.start_min}:00–{tp.end_min}:00】3 分钟打出 +{tp.gold_swing} 金节奏高潮",
                        attribution=AttributionSource.PROACTIVE,
                        fact_evidence=f"团队经济差从 {tp.adv_before:+d} 拉升至 {tp.adv_after:+d}（关键事件：{ev_str}；期间你阵亡仅 {tp.player_deaths_in_window} 次）。",
                        why_chain="通过高质量团战存活拉扯并顺势拿下建筑/肉山，一举奠定胜局或完成逆风翻盘。",
                        counterfactual_or_advice="复盘记住这波起势前的开雾路线与站位距离，正是你最标准的赢球模板。",
                        severity=7.4,
                        referenced_timestamps_sec=[t_sec],
                    )
                )

        return max(25, min(96, score)), findings
