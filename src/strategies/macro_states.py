"""Scenario B (Ahead Suppression >= +3k) & Scenario C (Even-Game Window Exploitation) & Scenario D (Deficit Macro <= -3k)
(`src/strategies/macro_states.py`).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from src.constants_zh import get_item_cn
from src.features.entities import MacroState, MatchFeatureBundle
from src.strategies.base import (
    AnalysisStrategy,
    AttributionSource,
    FindingPolarity,
    StrategyFinding,
    fmt_clock,
)

# Enemy hero threat classification sets for Deficit Dynamic Itemization
MAGIC_BURST_HEROES = {22, 25, 26, 31, 34, 36, 39, 45, 52, 64, 68, 74, 86, 101, 119, 121, 126, 128, 138}
MELEE_JUMP_SLOW_HEROES = {2, 4, 14, 18, 19, 28, 32, 40, 51, 54, 60, 69, 70, 71, 77, 85, 93, 96, 99, 100, 104, 129, 136, 137}
SILENCE_OR_CHANNEL_HEROES = {3, 13, 17, 27, 30, 33, 56, 60, 75, 79, 87, 88, 106, 112}
HEAVY_PHYS_BURST_HEROES = {6, 8, 11, 12, 35, 41, 44, 46, 48, 56, 70, 81, 95, 109, 114, 145}


class AheadSuppressionStrategy(AnalysisStrategy):
    """专项 B：顺风局下的压制情况 (Team Gold Lead >= +3,000)."""
    strategy_id = "ahead_suppression"
    phase_label = "3B. 顺风局压制：侵略视野、占图窒息与赢团转化"

    def evaluate(
        self,
        fb: MatchFeatureBundle,
        guide: Optional[Dict[str, Any]] = None,
    ) -> tuple[Optional[int], List[StrategyFinding]]:
        ahead_slices = [s for s in fb.minute_slices if s.minute >= 10 and s.macro_state == MacroState.AHEAD]
        if len(ahead_slices) < 3:
            return None, []

        findings: List[StrategyFinding] = []
        score = 70

        ahead_obs = [w for w in fb.wards if w.ward_type == "observer" and w.macro_state == MacroState.AHEAD and w.placed_sec >= 600]
        aggr_obs = [w for w in ahead_obs if w.is_enemy_territory]
        aggr_ratio = (len(aggr_obs) / len(ahead_obs)) if ahead_obs else 0.0

        eh_vals = [s.enemy_half_pct for s in ahead_slices if s.enemy_half_pct is not None]
        avg_eh_pct = (sum(eh_vals) / len(eh_vals)) if eh_vals else None

        ahead_won_tfs = [tf for tf in fb.teamfights if tf.macro_state == MacroState.AHEAD and tf.won_fight]
        converted_tfs = [tf for tf in ahead_won_tfs if tf.objectives_converted_65s]
        hg_throws = [tf for tf in fb.teamfights if tf.high_ground_siege_without_aegis]

        # 1. Aggressive Vision & Enemy-Half Map Choke
        if (ahead_obs and aggr_ratio >= 0.55) or (avg_eh_pct is not None and avg_eh_pct >= 42.0):
            score += 12
            eh_note = f"，且你在敌方半场驻留压制占比达 {avg_eh_pct:.1f}%" if avg_eh_pct is not None else ""
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title="顺风期视野前压与半场窒息控图执行到位",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=f"本局共处于顺风期（经济领先≥3k）{len(ahead_slices)} 分钟，期间插下假眼 {len(ahead_obs)} 颗，其中 {len(aggr_obs)} 颗（{aggr_ratio*100:.0f}%）直接压进敌方野区/三角区腹地{eh_note}。",
                    why_chain="顺风把假眼插进敌方主野区与三角区能彻底剥夺敌方1号位打野发育空间，迫使对手要么缩高地坐以待毙、要么露头被抓，迅速将3k优势滚成10k胜势。",
                    counterfactual_or_advice="继续保持“拔掉外塔立刻把眼线推进到敌方二塔后与野区入口”的进攻压制节奏。",
                    severity=7.6,
                )
            )
        elif ahead_obs and aggr_ratio < 0.35:
            score -= 10
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title="【顺风压制不足】领先期眼位仍退缩在自家半场，给对手留出刷钱喘息空间",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence=f"顺风期（{len(ahead_slices)} 分钟）插下的 {len(ahead_obs)} 颗假眼中，仅 {len(aggr_obs)} 颗（{aggr_ratio*100:.0f}%）落入敌方半场"
                    + (f"，敌方半场驻留率仅 {avg_eh_pct:.1f}%。" if avg_eh_pct is not None else "。"),
                    why_chain="第一层：打赢团或领先后习惯性退回自家野区插防守眼；第二层：敌方大哥得以在无压力的野区与边线安稳补出 BKB/关键装，把本该 26 分钟平推的局拖成后期翻盘隐患。",
                    counterfactual_or_advice="团队领先超 3k 时，严禁再把假眼插在自家河道高台！买雾叫上 2/3 号位直接住进敌方主野区，把眼插在敌方二塔与高地台阶口，刷对面的野、收两路兵线。",
                    next_game_drill="顺风破掉敌方一塔后，下一颗假眼必须跨过河道插进敌方野区深处。",
                    severity=7.8,
                )
            )

        # 2. Post-Fight Objective Conversion (65s window)
        if ahead_won_tfs:
            conv_rate = len(converted_tfs) / len(ahead_won_tfs)
            if conv_rate >= 0.60:
                score += 8
                conv_ts = [tf.end_sec for tf in converted_tfs[:3]]
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.STRENGTH,
                        title="顺风赢团后 60 秒推塔/控盾/魔方转化果断",
                        attribution=AttributionSource.TEAM_SYNC,
                        fact_evidence=f"顺风期打赢 {len(ahead_won_tfs)} 波团战，其中 {len(converted_tfs)} 波（{conv_rate*100:.0f}%）在 65 秒内立刻转化为防御塔/肉山/魔方资源。",
                        why_chain="击杀只是手段，拔掉外塔与拿盾才是不可逆的地图控制权转化。",
                        counterfactual_or_advice="20 分钟后顺风赢团若兵线不好上高，第一时间发信号打掉魔方白拿 1400 金魔晶。",
                        severity=6.8,
                        referenced_timestamps_sec=conv_ts,
                    )
                )
            elif conv_rate < 0.35 and len(ahead_won_tfs) >= 2:
                score -= 9
                wasted_ts = [tf.end_sec for tf in ahead_won_tfs if not tf.objectives_converted_65s][:3]
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.WEAKNESS,
                        title="【赢团散步综合征】顺风打赢团战后 60 秒未转化塔/肉山/魔方",
                        attribution=AttributionSource.EXECUTION_GAP,
                        fact_evidence=f"顺风期打赢 {len(ahead_won_tfs)} 波团战（如 {', '.join(fmt_clock(t) for t in wasted_ts)} 结束），仅 {len(converted_tfs)} 波转化为实质建筑或肉山。",
                        why_chain="打赢团残血回城或全队散开回野区打钱 → 敌方复活后外塔与肉山还在，刚才那波团等于白打。",
                        counterfactual_or_advice="赢团瞬间立刻看三件事优先级：1) 能不能顺手推塔；2) 能不能控肉山/20分钟魔方；3) 最次也要把敌方野区灯台全灭并封死远古！",
                        next_game_drill="每次打赢团战立刻按 Alt 发信号点最近的敌方外塔、肉山或魔方，绝不回头刷自家小野。",
                        severity=8.0,
                        referenced_timestamps_sec=wasted_ts,
                    )
                )

        # 3. High-Ground Siege Discipline (No-Aegis Throw Check)
        if hg_throws:
            score -= 16
            t0 = hg_throws[0]
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title="【致命防翻盘警报】无不朽盾强冲敌方高地导致团灭回吐优势",
                    attribution=AttributionSource.TEAM_SYNC,
                    fact_evidence=f"在 {fmt_clock(t0.start_sec)}（团队领先 +{t0.our_gold_adv_before} 金）无不朽盾情况下冲击敌方高地失利，己方阵亡 {t0.our_deaths} 人，单波经济净亏 {t0.our_gold_swing} 金。",
                    why_chain="7.42 高地塔护甲光环+买活距离优势极大，无盾无减员硬上高地一旦被先手秒掉前排或辅助，瞬间送出巨额终结赏金直接葬送好局。",
                    counterfactual_or_advice="【反事实最优解】领先 4k~8k 但肉山未刷/无盾时，正确做法是锁死敌方高地外三路兵线+刷光全图资源等二代盾，用阿托斯/跳刀抓下高地收线的落单人后再破高地。",
                    next_game_drill="顺风准备跨上敌方高地台阶前强制问一句：我们有盾吗？对面有人读秒吗？两个都没有就退回来控盾封野！",
                    severity=9.5,
                    referenced_timestamps_sec=[t0.start_sec],
                )
            )

        return max(25, min(96, score)), findings


class EvenWindowStrategy(AnalysisStrategy):
    """专项 C：均势局下的机会把握情况 (Team Gold Diff within -3,000 .. +3,000)."""
    strategy_id = "even_window"
    phase_label = "3C. 均势局机会把握：强势期开雾响应与人数差破局"

    def evaluate(
        self,
        fb: MatchFeatureBundle,
        guide: Optional[Dict[str, Any]] = None,
    ) -> tuple[Optional[int], List[StrategyFinding]]:
        even_slices = [s for s in fb.minute_slices if s.minute >= 8 and s.macro_state == MacroState.EVEN]
        even_spikes = [sp for sp in fb.power_spikes if sp.macro_state == MacroState.EVEN]
        even_tfs = [tf for tf in fb.teamfights if tf.macro_state == MacroState.EVEN and tf.player_participated]

        if len(even_slices) < 3 and not even_spikes and not even_tfs:
            return None, []

        findings: List[StrategyFinding] = []
        score = 70

        # 1. Key Item Power-Spike Smoke / Play Response Latency
        fast_spikes = [sp for sp in even_spikes if sp.response_latency_sec is not None and sp.response_latency_sec <= 70]
        slow_spikes = [sp for sp in even_spikes if sp.response_latency_sec is not None and sp.response_latency_sec >= 165]

        if fast_spikes:
            score += 11
            sp0 = fast_spikes[0]
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title="均势期关键装到手第一时间开雾抓信息差（强势期捕捉敏锐）",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=(
                        f"在 {fmt_clock(sp0.acquired_sec)} 【{sp0.owner_cn}】刚做出【{sp0.item_cn}】后，"
                        f"仅隔 {sp0.response_latency_sec} 秒即迅速开雾/发起进攻"
                        + ("并成功打赢团战破局！" if sp0.converted_objective_or_kill else "抢占先机。")
                    ),
                    why_chain="均势局最大的破局利器就是“对手还不知道你们刚拿到第一把跳刀/BKB/关键装”的那 45 秒信息差窗口。",
                    counterfactual_or_advice="继续保持盯紧己方3号位/中单快递运送状态，关键装上鸟瞬间你身上就备好诡计之雾贴过去。",
                    severity=7.8,
                    referenced_timestamps_sec=[sp0.acquired_sec],
                )
            )
        elif slow_spikes:
            score -= 9
            sp0 = slow_spikes[0]
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title="【均势错失强势窗】队友/自身关键装成型后迟迟未开雾，浪费第一波信息差",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence=(
                        f"均势期 {fmt_clock(sp0.acquired_sec)} 【{sp0.owner_cn}】已做出关键装【{sp0.item_cn}】，"
                        f"但直到 {sp0.response_latency_sec} 秒（{round(sp0.response_latency_sec/60,1)} 分钟）后才发起开雾或团战。"
                    ),
                    why_chain="关键装到手后继续和平刷线露头 → 对手点开面板看到跳刀/BKB后立刻缩回安全区或也补出保命装，你们最强的破局窗口随之消失。",
                    counterfactual_or_advice=f"在 {fmt_clock(sp0.acquired_sec)} 【{sp0.item_cn}】合出来的前 20 秒就该提前买好雾站到【{sp0.owner_cn}】身边，落地直接开雾抓敌方核心。",
                    next_game_drill="10~22分钟每分钟按一次记分板看己方3号位/中单差几百块出跳刀/BKB，提前买雾去他身边等快递！",
                    severity=7.9,
                    referenced_timestamps_sec=[sp0.acquired_sec],
                )
            )

        # 2. Numbers Advantage in Even Fights (`几打几` from qianhaoq/dota2.ai)
        if even_tfs:
            outnumbered_losses = [tf for tf in even_tfs if tf.numbers_advantage <= -1 and not tf.won_fight]
            man_up_wins = [tf for tf in even_tfs if tf.numbers_advantage >= 1 and tf.won_fight]
            if man_up_wins:
                score += 8
                w0 = man_up_wins[0]
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.STRENGTH,
                        title="均势期成功利用兵线牵制制造“多打少”局部胜势",
                        attribution=AttributionSource.TEAM_SYNC,
                        fact_evidence=f"均势期在 {fmt_clock(w0.start_sec)} 抓住人数差打出 {w0.our_participants}打{w0.enemy_participants} 并获胜（净赚 {w0.our_gold_swing:+d} 金）。",
                        why_chain="实证统计表明均势局参战人数多1~2人的一方团战胜率高达 74%，推线逼一人回防再开团是最稳健的破僵手段。",
                        counterfactual_or_advice="继续用远程技能先把边路线推过河道，看到敌方有人TP收线立刻在另一侧开团。",
                        severity=7.0,
                        referenced_timestamps_sec=[w0.start_sec],
                    )
                )
            if outnumbered_losses:
                score -= 10
                l0 = outnumbered_losses[0]
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.WEAKNESS,
                        title="【均势少人硬接团】在大哥未到齐时强接劣势人数团打破天平",
                        attribution=AttributionSource.TEAM_SYNC,
                        fact_evidence=f"均势期 {fmt_clock(l0.start_sec)} 在己方仅 {l0.our_participants} 人到场、敌方 {l0.enemy_participants} 人抱团（{l0.our_participants}打{l0.enemy_participants}）情况下爆发团战失利，阵亡 {l0.our_deaths} 人。",
                        why_chain="己方核心还在另一路收线或无TP时，辅助在河道/一塔前站位过深被留 → 队友被迫葫芦娃救爷爷陆续赶来送团灭，均势瞬间转逆风。",
                        counterfactual_or_advice="开团或守外塔前先扫一眼小地图己方1/2/3号位位置与TP冷却；少人时4号位只用超远技能清兵拖延，绝不肉身吃先手逼队友接少人团。",
                        next_game_drill="均势对峙前先点一下小地图确认身边至少有 3 名队友再往前迈步。",
                        severity=8.2,
                        referenced_timestamps_sec=[l0.start_sec],
                    )
                )

        return max(25, min(96, score)), findings


class DeficitMacroStrategy(AnalysisStrategy):
    """专项 D：劣势局面下的中期决策与装备选择 (Team Gold Deficit <= -3,000)."""
    strategy_id = "deficit_macro"
    phase_label = "3D. 逆风局运营与出装：抠钱断线、蹲核避团与保命装动态转型"

    def evaluate(
        self,
        fb: MatchFeatureBundle,
        guide: Optional[Dict[str, Any]] = None,
    ) -> tuple[Optional[int], List[StrategyFinding]]:
        def_slices = [s for s in fb.minute_slices if s.minute >= 10 and s.macro_state == MacroState.DEFICIT]
        mid_slices = [s for s in fb.minute_slices if 10 <= s.minute <= 25]

        findings: List[StrategyFinding] = []
        score = 70

        # Check midgame dead-time vs wave-farming economy supplementation (even if game wasn't -3k whole time, user cares deeply about economy supplementation!)
        idle_mins = [s.minute for s in mid_slices if s.activity == "IDLE_WANDER"]
        farm_mins = [s.minute for s in mid_slices if s.activity == "FARM_WAVE"]

        if len(idle_mins) >= 4:
            score -= 11
            idle_str = "、".join(f"{m}分" for m in idle_mins[:5])
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title=f"中期存在 {len(idle_mins)} 分钟“无效逛街空窗期”，直接拖慢首件关键装",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence=(
                        f"10–25 分钟内有 {len(idle_mins)} 个分钟切片（如第 {idle_str}）处于 0 补刀、极低伤害、0 囤野、低经验状态；"
                        f"同期收线抠钱分钟仅 {len(farm_mins)} 分钟，首件核心装【{fb.first_core_item_cn or '未成型'}】成型时间 {fmt_clock(fb.first_core_time_sec) if fb.first_core_time_sec else '未完成'}。"
                    ),
                    why_chain=(
                        "第一层：中期跟在队友后面无目的来回跑图或死盯河道对峙，路过无人吃的塔前兵线与野点没有顺手用技能清掉；"
                        "第二层：4号位少吃 3~4 波无人要的危险线就等于少 700~900 金，首件救人装从 15 分钟拖到 19+ 分钟，导致中期关键团毫无自保与救人能力。"
                    ),
                    counterfactual_or_advice=(
                        f"你的【{fb.hero_cn}】拥有极安全的远距离清兵技能：在没有明确开雾目标的空窗分钟，立刻看小地图哪座己方外塔前有兵线没人收，走过去两个技能收掉既守塔又补出关键装！"
                    ),
                    next_game_drill="10~20分钟只要发现自己连续 20 秒没开雾也没目标，立刻看小地图找最近的一波无人塔前线用技能收掉。",
                    severity=8.6,
                )
            )
        elif len(farm_mins) >= 4 and (fb.first_core_time_sec is not None and fb.first_core_time_sec <= 980):
            score += 9
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title="中期补经济节奏紧凑，安全收危险线准时做出首件核心装",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=f"10–25 分钟有效利用 {len(farm_mins)} 个分钟窗口收线补发育（闲逛空窗仅 {len(idle_mins)} 分钟），在 {fmt_clock(fb.first_core_time_sec)} 准时掏出【{fb.first_core_item_cn}】。",
                    why_chain="在不抢大哥安全区农场的前提下接管危险塔前线，既缓解了敌方推进压力又保证了 16 分钟团战装备领先。",
                    counterfactual_or_advice="继续保持“大哥去野区安全刷，我去塔后树林用远技能断/收危险线”的分工！",
                    severity=7.3,
                    referenced_timestamps_sec=[fb.first_core_time_sec],
                )
            )

        if len(def_slices) < 2:
            return max(25, min(96, score)), findings

        # Deficit-specific checks: Core babysitting (L3) & Dynamic Defensive Itemization vs Enemy Lineup
        bs_vals = [s.babysit_core_pct for s in def_slices if s.babysit_core_pct is not None]
        if bs_vals:
            avg_bs = sum(bs_vals) / len(bs_vals)
            if avg_bs >= 35.0:
                score += 7
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.STRENGTH,
                        title="逆风期蹲守己方核心破雾反打站位意识好",
                        attribution=AttributionSource.PROACTIVE,
                        fact_evidence=f"在经济落后 ≥3k 的 {len(def_slices)} 分钟逆风期内，你有 {avg_bs:.1f}% 的存活时间保持在己方头号核心侧后方 400–1400 码掩护圈内。",
                        why_chain="逆风局敌方必然高频开雾抓你们唯一能刷钱的大哥，4号位提前蹲在侧后树林替大哥破雾+给救人装是翻盘的核心保障。",
                        counterfactual_or_advice="蹲大哥时注意不要站进同一个AOE圈，保持一屏半施法极限距离最佳。",
                        severity=6.9,
                    )
                )

        # Recommend exact counter-save item against THIS match's enemy 5-hero lineup
        e_set = set(fb.enemy_hero_ids)
        recommended_saves: List[tuple[str, str, str]] = []
        if len(e_set & SILENCE_OR_CHANNEL_HEROES) >= 1:
            recommended_saves.append(("cyclone", "吹风(或墨客1400金魔晶)", "敌方存在沉默/持续施法控制威胁"))
        if len(e_set & MELEE_JUMP_SLOW_HEROES) >= 2:
            recommended_saves.append(("force_staff", "原力法杖(推推)", "敌方多近战冲脸/减速留人"))
        if len(e_set & MAGIC_BURST_HEROES) >= 2:
            recommended_saves.append(("glimmer_cape", "微光披风", "敌方高法系爆发秒人"))
        if len(e_set & HEAVY_PHYS_BURST_HEROES) >= 2:
            recommended_saves.append(("ghost", "绿杖/圣化裹布/长盾", "敌方高物理切后排爆发"))
        if not recommended_saves:
            recommended_saves.append(("force_staff", "原力法杖/微光披风", "通用逆风救人位移"))

        owned_set = set(fb.final_items) | {kt["item"] for kt in fb.key_item_timings}
        protective_set = {"glimmer_cape", "force_staff", "hurricane_pike", "cyclone", "ghost", "pavise", "solar_crest", "consecrated_wraps", "aeon_disk", "lotus_orb"}
        greedy_set = {"ultimate_scepter", "gungir", "maelstrom", "octarine_core", "sheepstick", "desolator", "greater_crit"}

        if not (owned_set & protective_set):
            score -= 13
            rec_item_cn = recommended_saves[0][1]
            rec_reason = recommended_saves[0][2]
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title=f"【逆风出装僵化】经济落后局面未转型低成本保命救人装（本局最优：{rec_item_cn}）",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence=f"本局经历 {len(def_slices)} 分钟逆风期（敌方阵容：{'、'.join(fb.enemy_lineup_cn)}），但你的装备栏（{'、'.join(fb.final_items_cn) or '基础散件'}）缺少任何 2000 金级主动保命救人装"
                    + ("，反而憋了昂贵高阶装。" if (owned_set & greedy_set) else "。"),
                    why_chain=f"{rec_reason} → 逆风没保命装意味着每次被先手或去断线都必死无疑，且攒大件途中频繁阵亡掉不可靠金钱，陷入“越穷越死、越死越出不来装备”的死循环。",
                    counterfactual_or_advice=f"【针对本局阵容最优转型】一旦 12~15 分钟发现团队落后超 3k，立刻停掉跳刀/A杖/大件计划，利用 500~1000 金平滑小件优先合出【{rec_item_cn}】保大哥和自己多活一轮技能！",
                    next_game_drill="逆风落后 3k 金时立刻检查装备预购栏：把 >3000 金大件换成推推/微光/吹风/绿杖中的克制款。",
                    severity=8.9,
                )
            )
        else:
            score += 8
            built_prot = "、".join(get_item_cn(x) for x in (owned_set & protective_set))
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title="逆风期保命功能装选型务实，契合敌方阵容威胁",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=f"面对敌方（{'、'.join(fb.enemy_lineup_cn)}），在逆风压力下务实做出了【{built_prot}】提升团队容错率。",
                    why_chain="2000 金档救人装配件极其平滑，能在逆风团战救下核心一次即可直接打赢翻盘团。",
                    counterfactual_or_advice="注意做出救人装后站在核心身后施法距离内，确保敌方先手瞬间能第一时间给上。",
                    severity=6.7,
                )
            )

        return max(25, min(96, score)), findings
